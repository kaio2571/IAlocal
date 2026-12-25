import io
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import openai_compat


class FakeHandler:
    def __init__(self, payload=None, *, stream=False, origin=""):
        self.body = json.dumps(payload or {}).encode("utf-8")
        self.headers = {
            "Host": "127.0.0.1:47653",
            "Content-Length": str(len(self.body)),
            "Content-Type": "application/json",
            "Origin": origin,
            "Accept": "text/event-stream" if stream else "application/json",
        }
        self.rfile = io.BytesIO(self.body)
        self.wfile = io.BytesIO()
        self.status = None
        self.headers_out = []
        self.json_payload = None
        self._origin = origin

    def _host_allowed(self):
        return self.headers["Host"] == "127.0.0.1:47653"

    def _origin_allowed(self):
        return self._origin == ""

    def _json(self, status, payload, cors=True):
        self.status = status
        self.json_payload = payload

    def send_response(self, status):
        self.status = status

    def send_header(self, name, value):
        self.headers_out.append((name, value))

    def end_headers(self):
        pass

    def _cors_headers(self):
        pass


class FakeAgent:
    def __init__(self):
        self.calls = []

    def ollama_chat_models(self):
        return {
            "online": True,
            "models": [
                {"name": "qwen3:4b", "backend": "ollama", "ready": True},
                {"name": "qwen3:unavailable", "backend": "ollama", "ready": False},
                {"name": "llama.cpp:root:model.gguf", "backend": "llama.cpp", "ready": True},
                {"name": "rustingstrata:qwen", "backend": "rustingstrata", "ready": True},
                {"name": "agent-pack:development-five", "backend": "agent-pack", "ready": True},
            ],
        }

    def ollama_chat(self, model, messages, **kwargs):
        self.calls.append((model, messages, kwargs))
        callback = kwargs.get("on_chunk")
        if callback:
            callback("hello", None)
        return {
            "model": model,
            "content": "hello",
            "prompt_eval_count": 3,
            "eval_count": 1,
            "done_reason": "stop",
            "tool_calls": [],
        }


class OpenAICompatibilityTests(unittest.TestCase):
    def test_models_list_identifies_each_local_executor(self):
        result = openai_compat.format_models(FakeAgent().ollama_chat_models())
        owners = {item["id"]: item["owned_by"] for item in result["data"]}
        self.assertEqual(owners["qwen3:4b"], "ialocal-ollama")
        self.assertEqual(owners["llama.cpp:root:model.gguf"], "ialocal-llama-cpp")
        self.assertEqual(owners["rustingstrata:qwen"], "ialocal-rustingstrata")
        self.assertNotIn("qwen3:unavailable", owners)
        self.assertNotIn("agent-pack:development-five", owners)
        self.assertNotIn("llama.cpp:missing", owners)
        self.assertNotIn("qwen3:unavailable", owners)
        self.assertNotIn("agent-pack:development-five", owners)

    def test_tool_message_normalization_preserves_backend_tool_name(self):
        messages = openai_compat.normalize_messages([
            {"role": "user", "content": "run a tool"},
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "call_1", "type": "function", "function": {"name": "lookup", "arguments": "{\"id\":1}"}}
            ]},
            {"role": "tool", "tool_call_id": "call_1", "name": "lookup", "content": "{\"value\":1}"},
        ], tools_enabled=True)
        self.assertEqual(messages[1]["tool_calls"][0]["id"], "call_1")
        self.assertEqual(messages[2], {"role": "tool", "tool_name": "lookup", "content": "{\"value\":1}"})

    def test_llama_cpp_model_dispatches_to_llama_runtime_and_forwards_sampling(self):
        captured = {}

        class Manager:
            def __init__(self, root):
                captured["root"] = root

            def chat_completion(self, model, messages, **kwargs):
                captured.update({"model": model, "messages": messages, **kwargs})
                return {"model": model, "content": "ok", "eval_count": 1}

        agent = SimpleNamespace(
            llama_cpp_runtime=SimpleNamespace(LlamaCppRuntimeManager=Manager),
            ollama_chat=mock.Mock(side_effect=AssertionError("must not route GGUF via Ollama")),
            rustingstrata_runtime=SimpleNamespace(),
        )
        with mock.patch.dict(os.environ, {"IALOCAL_AI_ROOT": "/tmp/ialocal-test"}):
            result = openai_compat.dispatch_chat(
                agent,
                "llama.cpp:root:model.gguf",
                [{"role": "user", "content": "hi"}],
                options={"num_predict": 77, "temperature": 0.4, "top_p": 0.9},
                think=True,
            )
        self.assertEqual(result["content"], "ok")
        self.assertEqual(captured["max_tokens"], 77)
        self.assertEqual(captured["sampling_options"], {"temperature": 0.4, "top_p": 0.9})
        agent.ollama_chat.assert_not_called()

    def test_tool_result_requires_matching_tool_call_id_and_name(self):
        declared = [{"type": "function", "function": {
            "name": "lookup_item", "parameters": {"type": "object", "properties": {}}
        }}]
        names = {item["function"]["name"] for item in openai_compat.normalize_tools(declared)}
        valid = openai_compat.normalize_messages([
            {"role": "assistant", "content": "", "tool_calls": [{
                "id": "call_123", "type": "function",
                "function": {"name": "lookup_item", "arguments": "{}"},
            }]},
            {"role": "tool", "tool_call_id": "call_123", "name": "lookup_item", "content": "done"},
        ], tools_enabled=True, allowed_tool_names=names)
        self.assertEqual(valid[-1]["tool_name"], "lookup_item")
        with self.assertRaises(ValueError):
            openai_compat.normalize_messages([
                {"role": "assistant", "content": "", "tool_calls": [{
                    "id": "call_123", "type": "function",
                    "function": {"name": "lookup_item", "arguments": "{}"},
                }]},
                {"role": "tool", "tool_call_id": "call_wrong", "name": "lookup_item", "content": "done"},
            ], tools_enabled=True, allowed_tool_names=names)

    def test_non_streaming_chat_completion_returns_openai_response_shape(self):
        agent = FakeAgent()
        payload = {
            "model": "qwen3:4b",
            "messages": [{"role": "user", "content": "hello"}],
            "max_tokens": 120,
        }
        handler = FakeHandler(payload)
        with mock.patch.dict(os.environ, {"IALOCAL_API_KEY": ""}):
            openai_compat.handle_completions(handler, {}, agent)
        self.assertEqual(handler.status, 200)
        self.assertEqual(handler.json_payload["object"], "chat.completion")
        self.assertEqual(handler.json_payload["choices"][0]["message"]["content"], "hello")
        self.assertEqual(handler.json_payload["usage"]["total_tokens"], 4)

    def test_streaming_chat_completion_emits_sse_and_done_marker(self):
        agent = FakeAgent()
        payload = {
            "model": "qwen3:4b",
            "messages": [{"role": "user", "content": "hello"}],
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        handler = FakeHandler(payload, stream=True)
        with mock.patch.dict(os.environ, {"IALOCAL_API_KEY": ""}):
            openai_compat.handle_completions(handler, {}, agent)
        stream = handler.wfile.getvalue().decode("utf-8")
        self.assertEqual(handler.status, 200)
        self.assertIn("text/event-stream", dict(handler.headers_out)["Content-Type"])
        self.assertIn('"content":"hello"', stream)
        self.assertIn('"usage":{"prompt_tokens":3,"completion_tokens":1,"total_tokens":4}', stream)
        usage_chunk = [line for line in stream.splitlines() if '"usage":' in line][-1]
        self.assertIn('"choices":[]', usage_chunk)
        self.assertTrue(stream.rstrip().endswith("data: [DONE]"))

    def test_streaming_tool_calls_are_rejected_before_sse_headers(self):
        agent = FakeAgent()
        payload = {
            "model": "qwen3:4b",
            "messages": [{"role": "user", "content": "hello"}],
            "stream": True,
            "tools": [{"type": "function", "function": {"name": "lookup", "parameters": {"type": "object"}}}],
        }
        handler = FakeHandler(payload, stream=True)
        with mock.patch.dict(os.environ, {"IALOCAL_API_KEY": ""}):
            openai_compat.handle_completions(handler, {}, agent)
        self.assertEqual(handler.status, 400)
        self.assertEqual(handler.json_payload["error"]["code"], "streaming_tool_calls_not_supported")

    def test_unsupported_openai_parameters_are_rejected_instead_of_ignored(self):
        agent = FakeAgent()
        payload = {
            "model": "qwen3:4b",
            "messages": [{"role": "user", "content": "hello"}],
            "presence_penalty": 0.2,
        }
        handler = FakeHandler(payload)
        with mock.patch.dict(os.environ, {"IALOCAL_API_KEY": ""}):
            openai_compat.handle_completions(handler, {}, agent)
        self.assertEqual(handler.status, 400)
        self.assertEqual(handler.json_payload["error"]["code"], "unsupported_parameters:presence_penalty")

    def test_function_specific_tool_choice_is_rejected_instead_of_ignored(self):
        agent = FakeAgent()
        payload = {
            "model": "qwen3:4b",
            "messages": [{"role": "user", "content": "hello"}],
            "tools": [{"type": "function", "function": {"name": "lookup", "parameters": {"type": "object"}}}],
            "tool_choice": {"type": "function", "function": {"name": "lookup"}},
        }
        handler = FakeHandler(payload)
        with mock.patch.dict(os.environ, {"IALOCAL_API_KEY": ""}):
            openai_compat.handle_completions(handler, {}, agent)
        self.assertEqual(handler.status, 400)
        self.assertEqual(handler.json_payload["error"]["code"], "only_auto_or_none_tool_choice_supported")

    def test_api_key_is_required_when_configured_for_non_browser_clients(self):
        handler = FakeHandler({"model": "qwen3:4b"})
        with mock.patch.dict(os.environ, {"IALOCAL_API_KEY": "secret-token"}):
            allowed, status, error = openai_compat.authorize(handler)
        self.assertFalse(allowed)
        self.assertEqual(status, 401)
        self.assertEqual(error["error"]["code"], "invalid_api_key")


if __name__ == "__main__":
    unittest.main()
