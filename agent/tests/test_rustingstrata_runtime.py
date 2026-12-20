import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rustingstrata_runtime as runtime


MODEL = "rustingstrata:Qwen3-30B-A3B-Instruct-2507-UD-Q2_K_XL"


class FakeManager:
    def __init__(self, *, running=True, runtime_installed=True, model_verified=True):
        self.runtime_installed = runtime_installed
        self.model_verified = model_verified
        self.running = running
        self.model_path = Path("/tmp/Qwen3-30B-A3B-Instruct-2507-UD-Q2_K_XL.gguf")

    def status(self):
        return {
            "runtime": {"installed": self.runtime_installed, "version": "1.8.5"},
            "model": {
                "verified": self.model_verified,
                "filename": self.model_path.name,
                "size_bytes": 11_787_538_848,
            },
            "server": {"running": self.running},
        }


class FakeResponse:
    def __init__(self, *, body=None, lines=None):
        self.body = body
        self.lines = list(lines or [])

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def read(self, _limit):
        return self.body

    def readline(self, _limit):
        return self.lines.pop(0) if self.lines else b""


class RustingStrataRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.manager = FakeManager()
        self.manager_patch = mock.patch.object(runtime, "_manager", return_value=self.manager)
        self.manager_patch.start()
        self.addCleanup(self.manager_patch.stop)
        self.models_patch = mock.patch.object(runtime, "_read_api_models", return_value=[{
            "id": "Qwen3-30B-A3B-Instruct-2507-UD-Q2_K_XL",
            "object": "model",
        }])
        self.models_patch.start()
        self.addCleanup(self.models_patch.stop)

    def test_chat_models_exposes_only_verified_model_when_managed_server_is_running(self):
        models = runtime.chat_models()
        self.assertEqual(len(models), 1)
        self.assertEqual(models[0]["name"], MODEL)
        self.assertEqual(models[0]["backend"], "rustingstrata")
        self.assertTrue(models[0]["ready"])
        self.assertEqual(models[0]["runtime_model_id"], "Qwen3-30B-A3B-Instruct-2507-UD-Q2_K_XL")

    def test_chat_models_stays_hidden_when_runtime_or_server_is_not_ready(self):
        self.manager.running = False
        with mock.patch.object(runtime, "_read_api_models") as read_models:
            self.assertEqual(runtime.chat_models(), [])
            read_models.assert_not_called()
        self.manager.running = True
        self.manager.model_verified = False
        self.assertEqual(runtime.chat_models(), [])

    def test_chat_models_requires_the_expected_model_when_server_lists_multiple(self):
        with mock.patch.object(runtime, "_read_api_models", return_value=[
            {"id": "another-model"}, {"id": "unrelated-model"},
        ]):
            self.assertEqual(runtime.chat_models(), [])

    def test_streaming_chat_uses_openai_sse_and_forwards_thinking_and_text(self):
        lines = [
            b'data: {"choices":[{"delta":{"reasoning_content":"Vou analisar."}}]}\n',
            b'data: {"choices":[{"delta":{"content":"Ol\xc3\xa1 do Strata."}}]}\n',
            b'data: {"choices":[],"usage":{"prompt_tokens":12,"completion_tokens":5},"timings":{"predicted_per_second":20.0}}\n',
            b'data: [DONE]\n',
        ]
        captured = {}

        class FakeOpener:
            def open(self, request, timeout):
                captured["url"] = request.full_url
                captured["headers"] = dict(request.header_items())
                captured["payload"] = json.loads(request.data.decode("utf-8"))
                captured["timeout"] = timeout
                return FakeResponse(lines=lines)

        with mock.patch.object(runtime, "_effective_context_tokens", return_value=16384), \
             mock.patch.object(runtime, "_opener", return_value=FakeOpener()):
            chunks = []
            result = runtime.chat_completion(
                MODEL,
                [{"role": "user", "content": "Olá"}],
                think=True,
                max_tokens=4096,
                on_chunk=lambda content, metadata: chunks.append((content, metadata)),
            )

        self.assertEqual(captured["url"], runtime.SERVER_URL + "/v1/chat/completions")
        self.assertEqual(captured["payload"]["model"], "Qwen3-30B-A3B-Instruct-2507-UD-Q2_K_XL")
        self.assertTrue(captured["payload"]["stream"])
        self.assertEqual(captured["payload"]["chat_template_kwargs"], {"enable_thinking": True})
        self.assertEqual(captured["payload"]["max_tokens"], 4096)
        self.assertEqual(result["content"], "Olá do Strata.")
        self.assertEqual(result["thinking"], "Vou analisar.")
        self.assertEqual(result["prompt_eval_count"], 12)
        self.assertEqual(result["eval_count"], 5)
        self.assertEqual([item[0] for item in chunks if item[0]], ["Vou analisar.", "Olá do Strata."])
        self.assertEqual(chunks[0][1]["channel"], "thinking")
        self.assertEqual(chunks[0][1]["phase"], "first_activity")
        self.assertEqual(chunks[1][1]["phase"], "first_fragment")
        self.assertEqual(chunks[-1][1]["phase"], "complete")

    def test_non_streaming_chat_parses_openai_response(self):
        body = json.dumps({
            "choices": [{
                "message": {
                    "content": "Resposta local.",
                    "reasoning_content": "Raciocínio interno.",
                },
                "finish_reason": "stop",
            }],
            "usage": {"prompt_tokens": 8, "completion_tokens": 4},
        }).encode("utf-8")
        captured = {}

        class FakeOpener:
            def open(self, request, timeout):
                captured["payload"] = json.loads(request.data.decode("utf-8"))
                return FakeResponse(body=body)

        with mock.patch.object(runtime, "_opener", return_value=FakeOpener()):
            result = runtime.chat_completion(
                MODEL, [{"role": "user", "content": "Teste"}], think=True
            )

        self.assertFalse(captured["payload"]["stream"])
        self.assertEqual(result["content"], "Resposta local.")
        self.assertEqual(result["thinking"], "Raciocínio interno.")
        self.assertEqual(result["done_reason"], "stop")
        self.assertEqual(result["eval_count"], 4)

    def test_chat_uses_context_persisted_by_the_active_server(self):
        with mock.patch.object(
            self.manager, "status",
            return_value={"server": {"running": True, "context_tokens": 2048}},
        ):
            self.assertEqual(runtime._effective_context_tokens(), 2048)

    def test_chat_uses_conservative_context_when_server_state_has_no_plan(self):
        with mock.patch.object(
            self.manager, "status",
            return_value={"server": {"running": True}},
        ):
            self.assertEqual(runtime._effective_context_tokens(), runtime.DEFAULT_CONTEXT_TOKENS)

    def test_chat_rejects_model_when_strata_api_does_not_list_it(self):
        with mock.patch.object(runtime, "_read_api_models", return_value=[]):
            with self.assertRaisesRegex(FileNotFoundError, "rustingstrata_model_not_ready"):
                runtime.chat_completion(MODEL, [{"role": "user", "content": "Teste"}])

    def test_chat_rejects_invalid_prefixed_model_id(self):
        with self.assertRaisesRegex(ValueError, "rustingstrata_invalid_model"):
            runtime.chat_completion("rustingstrata:../../outside", [{"role": "user", "content": "Teste"}])


if __name__ == "__main__":
    unittest.main()
