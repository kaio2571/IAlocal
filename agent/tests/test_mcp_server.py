# SPDX-License-Identifier: GPL-2.0-only
"""Tests for the IAlocal MCP JSON-RPC 2.0 server (stdio and HTTP /v1/mcp)."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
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

import conversation_memory  # noqa: E402
import ialocal_agent  # noqa: E402
import mcp_server  # noqa: E402


class MCPServerTests(unittest.TestCase):
    def test_stdio_lifecycle_tools_and_resources(self) -> None:
        fake_models = {
            "online": True,
            "llama_cpp_online": False,
            "models": [{"name": "qwen2.5:7b", "ready": True, "family": "qwen2", "size_bytes": 1234}],
        }
        fake_hw = {"cpu": {"model": "Test CPU"}, "memory": {"total_bytes": 16_000_000_000}, "gpus": []}
        fake_chat = {"model": "qwen2.5:7b", "content": "Resposta MCP", "thinking": "", "prompt_eval_count": 4, "eval_count": 3}

        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "ping", "params": {}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "ialocal_health", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "ialocal_list_models", "arguments": {"ready_only": True}}},
            {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "ialocal_chat", "arguments": {"model": "qwen2.5:7b", "prompt": "Oi"}}},
            {"jsonrpc": "2.0", "id": 7, "method": "resources/list", "params": {}},
            {"jsonrpc": "2.0", "id": 8, "method": "resources/read", "params": {"uri": "ialocal://models"}},
            {"jsonrpc": "2.0", "id": 9, "method": "unknown/method", "params": {}},
        ]
        stdin = io.StringIO("\n".join(json.dumps(r) for r in requests) + "\n")
        stdout = io.StringIO()

        with (
            mock.patch.object(ialocal_agent, "ollama_chat_models", return_value=fake_models),
            mock.patch.object(ialocal_agent, "collect_hardware_snapshot", return_value=fake_hw),
            mock.patch.object(ialocal_agent, "ollama_chat", return_value=fake_chat),
        ):
            rc = mcp_server.run_stdio_server(ialocal_agent, stdin=stdin, stdout=stdout)

        self.assertEqual(rc, 0)
        responses = [json.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]
        # 10 requests minus 1 notification = 9 responses
        self.assertEqual(len(responses), 9)
        by_id = {r["id"]: r for r in responses}
        self.assertEqual(by_id[1]["result"]["serverInfo"]["name"], "ialocal-mcp")
        self.assertEqual(by_id[2]["result"], {})
        tool_names = [t["name"] for t in by_id[3]["result"]["tools"]]
        self.assertIn("ialocal_health", tool_names)
        self.assertIn("ialocal_chat", tool_names)
        self.assertIn("ialocal_search_memory", tool_names)
        health_payload = json.loads(by_id[4]["result"]["content"][0]["text"])
        self.assertEqual(health_payload["status"], "ok")
        models_payload = json.loads(by_id[5]["result"]["content"][0]["text"])
        self.assertEqual(models_payload["count"], 1)
        chat_payload = json.loads(by_id[6]["result"]["content"][0]["text"])
        self.assertEqual(chat_payload["content"], "Resposta MCP")
        resource_uris = [r["uri"] for r in by_id[7]["result"]["resources"]]
        self.assertIn("ialocal://status", resource_uris)
        self.assertIn("ialocal://models", resource_uris)
        read_models = json.loads(by_id[8]["result"]["contents"][0]["text"])
        self.assertEqual(read_models["models"][0]["name"], "qwen2.5:7b")
        self.assertEqual(by_id[9]["error"]["code"], mcp_server.ERR_METHOD_NOT_FOUND)

    def test_search_memory_tool_with_real_sqlite_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            ai_root = Path(tmpdir)
            store = conversation_memory.ConversationStore(ai_root)
            store.persist_messages(
                "conv_mcp_test_01",
                [
                    {"role": "user", "content": "Qual protocolo de interoperabilidade escolhemos?"},
                    {"role": "assistant", "content": "Escolhemos Model Context Protocol (MCP) com JSON-RPC 2.0."},
                ],
                model="qwen2.5:7b",
            )
            server = mcp_server.MCPServer(ialocal_agent)
            with mock.patch.dict(os.environ, {"IALOCAL_AI_ROOT": str(ai_root)}):
                resp = server.handle_message({
                    "jsonrpc": "2.0",
                    "id": 42,
                    "method": "tools/call",
                    "params": {
                        "name": "ialocal_search_memory",
                        "arguments": {"query": "Model Context Protocol", "conversation_id": "conv_mcp_test_01", "limit": 3},
                    },
                })
            self.assertIsNotNone(resp)
            assert resp is not None
            self.assertFalse(resp["result"]["isError"])
            body = json.loads(resp["result"]["content"][0]["text"])
            self.assertTrue(body)

    def test_http_mcp_endpoint_and_origin_guard(self) -> None:
        orig_port = ialocal_agent.PORT
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), ialocal_agent.AgentHandler)
        port = httpd.server_address[1]
        ialocal_agent.PORT = port
        thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{port}/v1/mcp"
            req = urllib.request.Request(
                url,
                data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {}}).encode("utf-8"),
                headers={"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(json.loads(resp.read().decode("utf-8"))["result"], {})

            evil_req = urllib.request.Request(
                url,
                data=json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping", "params": {}}).encode("utf-8"),
                headers={
                    "Host": f"127.0.0.1:{port}",
                    "Origin": "https://evil.example",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(evil_req, timeout=5)
            self.assertEqual(ctx.exception.code, 403)
        finally:
            ialocal_agent.PORT = orig_port
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
