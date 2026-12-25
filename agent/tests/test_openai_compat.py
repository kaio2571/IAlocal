# SPDX-License-Identifier: GPL-2.0-only
"""Tests for the OpenAI-compatible API gateway (GET /v1/models, POST /v1/chat/completions)."""
from __future__ import annotations

import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

AGENT_DIR = Path(__file__).resolve().parents[1]
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

import ialocal_agent  # noqa: E402


class _LoopbackServerMixin:
    server: ThreadingHTTPServer
    thread: threading.Thread
    port: int

    def _start_server(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), ialocal_agent.AgentHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def _stop_server(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        url = f"http://127.0.0.1:{self.port}{path}"
        req_headers = {"Host": f"127.0.0.1:{ialocal_agent.PORT}"}
        if headers:
            req_headers.update(headers)
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, dict(resp.headers.items()), resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers.items()), exc.read()


class OpenAICompatTests(unittest.TestCase, _LoopbackServerMixin):
    def setUp(self) -> None:
        self._orig_port = ialocal_agent.PORT
        self._start_server()
        ialocal_agent.PORT = self.port

    def tearDown(self) -> None:
        ialocal_agent.PORT = self._orig_port
        self._stop_server()

    def test_list_models_openai_format(self) -> None:
        fake_models = {
            "online": True,
            "llama_cpp_online": False,
            "models": [
                {"name": "qwen2.5:7b", "size_bytes": 4_500_000_000, "family": "qwen2", "ready": True, "source": "ollama"},
                {"name": "local.gguf", "size_bytes": 2_000_000_000, "family": "llama", "ready": True, "backend": "llama_cpp"},
            ],
        }
        with mock.patch.object(ialocal_agent, "ollama_chat_models", return_value=fake_models):
            status, _, raw = self._request("GET", "/v1/models", headers={"Host": f"127.0.0.1:{self.port}"})
        self.assertEqual(status, 200)
        payload = json.loads(raw.decode("utf-8"))
        self.assertEqual(payload["object"], "list")
        self.assertEqual(len(payload["data"]), 2)
        self.assertEqual(payload["data"][0]["id"], "qwen2.5:7b")
        self.assertEqual(payload["data"][0]["owned_by"], "ialocal-ollama")
        self.assertEqual(payload["data"][1]["owned_by"], "ialocal-llama-cpp")

    def test_chat_completions_non_streaming(self) -> None:
        fake_result = {
            "model": "qwen2.5:7b",
            "content": "Olá do IAlocal!",
            "thinking": "pensando...",
            "tool_calls": [],
            "prompt_eval_count": 12,
            "eval_count": 8,
            "done_reason": "stop",
        }
        with mock.patch.object(ialocal_agent, "ollama_chat", return_value=fake_result) as mocked:
            status, _, raw = self._request(
                "POST",
                "/v1/chat/completions",
                body={
                    "model": "qwen2.5:7b",
                    "messages": [{"role": "user", "content": "Oi"}],
                    "temperature": 0.2,
                    "max_tokens": 128,
                },
                headers={"Host": f"127.0.0.1:{self.port}"},
            )
        self.assertEqual(status, 200)
        payload = json.loads(raw.decode("utf-8"))
        self.assertEqual(payload["object"], "chat.completion")
        self.assertTrue(payload["id"].startswith("chatcmpl-"))
        self.assertEqual(payload["choices"][0]["message"]["content"], "Olá do IAlocal!")
        self.assertEqual(payload["choices"][0]["message"]["reasoning_content"], "pensando...")
        self.assertEqual(payload["choices"][0]["finish_reason"], "stop")
        self.assertEqual(payload["usage"]["total_tokens"], 20)
        mocked.assert_called_once()

    def test_chat_completions_streaming_sse(self) -> None:
        def fake_stream(model, messages, **kwargs):
            cb = kwargs.get("on_chunk")
            if cb:
                cb("step 1", {"channel": "thinking"})
                cb("Olá ", {"channel": "content"})
                cb("mundo!", {"channel": "content"})
            return {
                "model": model,
                "content": "Olá mundo!",
                "thinking": "step 1",
                "prompt_eval_count": 5,
                "eval_count": 4,
                "done_reason": "stop",
            }

        with mock.patch.object(ialocal_agent, "ollama_chat", side_effect=fake_stream):
            status, headers, raw = self._request(
                "POST",
                "/v1/chat/completions",
                body={
                    "model": "qwen2.5:7b",
                    "messages": [{"role": "user", "content": "Diga olá"}],
                    "stream": True,
                    "stream_options": {"include_usage": True},
                },
                headers={"Host": f"127.0.0.1:{self.port}"},
            )
        self.assertEqual(status, 200)
        self.assertIn("text/event-stream", headers.get("Content-Type", ""))
        text = raw.decode("utf-8")
        events = [line[6:] for line in text.splitlines() if line.startswith("data: ")]
        self.assertEqual(events[-1], "[DONE]")
        parsed = [json.loads(item) for item in events[:-1]]
        self.assertEqual(parsed[0]["choices"][0]["delta"]["role"], "assistant")
        combined = "".join(c["choices"][0]["delta"].get("content", "") for c in parsed)
        self.assertEqual(combined, "Olá mundo!")
        self.assertEqual(parsed[-1]["choices"][0]["finish_reason"], "stop")
        self.assertEqual(parsed[-1]["usage"]["total_tokens"], 9)

    def test_evil_origin_rejected_and_api_key_enforced(self) -> None:
        status, _, raw = self._request(
            "GET",
            "/v1/models",
            headers={"Host": f"127.0.0.1:{self.port}", "Origin": "https://evil.example"},
        )
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(raw.decode("utf-8"))["error"]["code"], "origin_not_allowed")

        with mock.patch.dict(os.environ, {"IALOCAL_API_KEY": "secret-local-token"}):
            with mock.patch.object(ialocal_agent, "ollama_chat_models", return_value={"models": []}):
                st_missing, _, raw_missing = self._request(
                    "GET", "/v1/models", headers={"Host": f"127.0.0.1:{self.port}"}
                )
                self.assertEqual(st_missing, 401)
                self.assertEqual(json.loads(raw_missing.decode("utf-8"))["error"]["type"], "authentication_error")

                st_ok, _, _ = self._request(
                    "GET",
                    "/v1/models",
                    headers={
                        "Host": f"127.0.0.1:{self.port}",
                        "Authorization": "Bearer secret-local-token",
                    },
                )
                self.assertEqual(st_ok, 200)

    def test_validation_error_uses_openai_envelope(self) -> None:
        status, _, raw = self._request(
            "POST",
            "/v1/chat/completions",
            body={"model": "", "messages": []},
            headers={"Host": f"127.0.0.1:{self.port}"},
        )
        self.assertEqual(status, 400)
        err = json.loads(raw.decode("utf-8"))["error"]
        self.assertEqual(err["type"], "invalid_request_error")
        self.assertEqual(err["code"], "invalid_model")


if __name__ == "__main__":
    unittest.main()
