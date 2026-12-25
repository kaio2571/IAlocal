import io
import json
import os
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mcp_server


class FakeAgent:
    VERSION = "0.31.85"

    def ollama_chat_models(self):
        return {"online": True, "llama_cpp_online": False, "models": [{"name": "qwen3:4b"}]}

    def collect_hardware_snapshot(self):
        return {"cpu": {"logical_threads": 12}, "memory": {"total_bytes": 15 * 1024**3}, "gpus": []}

    def collect_resource_telemetry(self):
        return {"cpu_percent": 12, "gpu_busy_percent": 55}


class FakeHttpHandler:
    def __init__(self, request):
        self.raw = json.dumps(request).encode("utf-8")
        self.rfile = io.BytesIO(self.raw)
        self.headers = {
            "Host": "127.0.0.1:47653",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Content-Length": str(len(self.raw)),
            "MCP-Protocol-Version": mcp_server.PROTOCOL_VERSION,
            "Mcp-Method": request.get("method", ""),
            "Origin": "",
        }
        if request.get("method") == "tools/call":
            self.headers["Mcp-Name"] = (request.get("params") or {}).get("name", "")
        if request.get("method") == "resources/read":
            self.headers["Mcp-Name"] = (request.get("params") or {}).get("uri", "")
        self.status = None
        self.payload = None

    def _host_allowed(self):
        return True

    def _origin_allowed(self):
        return True

    def _json(self, status, payload, cors=True):
        self.status = status
        self.payload = payload

    def send_response(self, status):
        self.status = status

    def send_header(self, name, value):
        pass

    def end_headers(self):
        pass

    def _cors_headers(self):
        pass


class McpServerTests(unittest.TestCase):
    def setUp(self):
        self.server = mcp_server.MCPServer(FakeAgent())

    def message(self, method, params=None, request_id=1):
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
            "params": {
                **(params or {}),
                "_meta": {
                    mcp_server._META_VERSION: mcp_server.PROTOCOL_VERSION,
                    mcp_server._META_CLIENT_CAPABILITIES: {},
                    mcp_server._META_CLIENT_INFO: {"name": "IAlocal-test-client", "version": "1.0"},
                },
            },
        }

    def test_modern_server_discover_is_stateless_and_reports_protocol(self):
        response = self.server.handle_message(self.message("server/discover"), transport="http", header_version=mcp_server.PROTOCOL_VERSION)
        self.assertEqual(response["result"]["resultType"], "complete")
        self.assertIn(mcp_server.PROTOCOL_VERSION, response["result"]["supportedVersions"])
        self.assertEqual(response["result"]["_meta"][mcp_server._META_SERVER_INFO]["name"], "ialocal-mcp")

    def test_modern_tool_list_and_call(self):
        listed = self.server.handle_message(self.message("tools/list"), transport="http", header_version=mcp_server.PROTOCOL_VERSION)
        names = {item["name"] for item in listed["result"]["tools"]}
        self.assertIn("ialocal_health", names)
        called = self.server.handle_message(
            self.message("tools/call", {"name": "ialocal_health", "arguments": {}}),
            transport="http",
            header_version=mcp_server.PROTOCOL_VERSION,
        )
        payload = json.loads(called["result"]["content"][0]["text"])
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(called["result"]["isError"], False)

    def test_modern_resource_read(self):
        response = self.server.handle_message(
            self.message("resources/read", {"uri": "ialocal://hardware"}),
            transport="http",
            header_version=mcp_server.PROTOCOL_VERSION,
        )
        resource = response["result"]["contents"][0]
        self.assertEqual(resource["uri"], "ialocal://hardware")
        payload = json.loads(resource["text"])
        self.assertEqual(payload["cpu"]["logical_threads"], 12)

    def test_modern_requests_require_client_capabilities(self):
        message = {
            "jsonrpc": "2.0", "id": 10, "method": "tools/list",
            "params": {"_meta": {mcp_server._META_VERSION: mcp_server.PROTOCOL_VERSION}},
        }
        response = self.server.handle_message(
            message, transport="http", header_version=mcp_server.PROTOCOL_VERSION
        )
        self.assertEqual(response["error"]["code"], mcp_server.ERR_INVALID_PARAMS)

    def test_protocol_version_header_must_match_meta(self):
        response = self.server.handle_message(
            self.message("tools/list"),
            transport="http",
            header_version=mcp_server.LEGACY_PROTOCOL_VERSION,
        )
        self.assertEqual(response["error"]["code"], mcp_server.ERR_HEADER_MISMATCH)

    def test_http_requires_protocol_meta_even_with_header(self):
        message = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
        response = self.server.handle_message(message, transport="http", header_version=mcp_server.PROTOCOL_VERSION)
        self.assertEqual(response["error"]["code"], mcp_server.ERR_UNSUPPORTED_VERSION)

    def test_invalid_jsonrpc_ids_are_rejected(self):
        for invalid_id in (None, True, float("inf"), [], {}):
            message = {
                "jsonrpc": "2.0", "id": invalid_id, "method": "tools/list",
                "params": {"_meta": {
                    mcp_server._META_VERSION: mcp_server.PROTOCOL_VERSION,
                    mcp_server._META_CLIENT_CAPABILITIES: {},
                }},
            }
            response = self.server.handle_message(
                message, transport="http", header_version=mcp_server.PROTOCOL_VERSION
            )
            self.assertEqual(response["error"]["code"], mcp_server.ERR_INVALID_REQUEST)

    def test_request_without_id_is_rejected_and_stdio_notifications_are_accepted(self):
        invalid = {"jsonrpc": "2.0", "method": "tools/list", "params": {"_meta": {mcp_server._META_VERSION: mcp_server.PROTOCOL_VERSION}}}
        rejected = self.server.handle_message(invalid, transport="http", header_version=mcp_server.PROTOCOL_VERSION)
        self.assertEqual(rejected["error"]["code"], mcp_server.ERR_INVALID_REQUEST)
        notification = {
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
            "params": {"_meta": {
                mcp_server._META_VERSION: mcp_server.PROTOCOL_VERSION,
                mcp_server._META_CLIENT_CAPABILITIES: {},
            }},
        }
        self.assertIsNone(self.server.handle_message(notification, transport="stdio"))

    def test_initialize_is_legacy_only_on_stdio(self):
        legacy = {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": mcp_server.LEGACY_PROTOCOL_VERSION},
        }
        response = self.server.handle_message(legacy, transport="stdio")
        self.assertEqual(response["result"]["protocolVersion"], mcp_server.LEGACY_PROTOCOL_VERSION)

    def test_modern_http_transport_validates_required_headers_and_accept(self):
        request = self.message("server/discover")
        handler = FakeHttpHandler(request)
        with mock.patch.dict(os.environ, {"IALOCAL_API_KEY": "test-secret"}):
            mcp_server.handle_http(handler, {}, FakeAgent())
        self.assertEqual(handler.status, 200)
        self.assertEqual(handler.payload["result"]["supportedVersions"], [mcp_server.PROTOCOL_VERSION])
        self.assertEqual(handler.payload["result"]["cacheScope"], "public")
        self.assertGreater(handler.payload["result"]["ttlMs"], 0)

    def test_modern_http_rejects_mismatched_method_header(self):
        request = self.message("server/discover")
        handler = FakeHttpHandler(request)
        handler.headers["Mcp-Method"] = "tools/list"
        with unittest.mock.patch.dict(os.environ, {"IALOCAL_API_KEY": "test-secret"}):
            mcp_server.handle_http(handler, {}, FakeAgent())
        self.assertEqual(handler.status, 400)
        self.assertEqual(handler.payload["error"]["code"], mcp_server.ERR_HEADER_MISMATCH)

    def test_modern_http_rejects_initialize_handshake(self):
        request = {
            "jsonrpc": "2.0", "id": 7, "method": "initialize",
            "params": {"_meta": {mcp_server._META_VERSION: mcp_server.PROTOCOL_VERSION}},
        }
        handler = FakeHttpHandler(request)
        with unittest.mock.patch.dict(os.environ, {"IALOCAL_API_KEY": "test-secret"}):
            mcp_server.handle_http(handler, {}, FakeAgent())
        self.assertEqual(handler.status, 404)
        self.assertEqual(handler.payload["error"]["code"], mcp_server.ERR_METHOD_NOT_FOUND)

    def test_legacy_http_supports_explicit_initialize_version(self):
        initialize = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": mcp_server.LEGACY_PROTOCOL_VERSION},
        }
        handler = FakeHttpHandler(initialize)
        handler.headers["MCP-Protocol-Version"] = mcp_server.LEGACY_PROTOCOL_VERSION
        handler.headers.pop("Mcp-Method", None)
        with unittest.mock.patch.dict(os.environ, {"IALOCAL_API_KEY": "test-secret"}):
            mcp_server.handle_http(handler, {}, FakeAgent())
        self.assertEqual(handler.status, 200)
        self.assertEqual(handler.payload["result"]["protocolVersion"], mcp_server.LEGACY_PROTOCOL_VERSION)

    def test_modern_http_rejects_client_notifications(self):
        notification = {
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
            "params": {"_meta": {
                mcp_server._META_VERSION: mcp_server.PROTOCOL_VERSION,
                mcp_server._META_CLIENT_CAPABILITIES: {},
            }},
        }
        handler = FakeHttpHandler(notification)
        with unittest.mock.patch.dict(os.environ, {"IALOCAL_API_KEY": "test-secret"}):
            mcp_server.handle_http(handler, {}, FakeAgent())
        self.assertEqual(handler.status, 400)
        self.assertEqual(handler.payload["error"]["code"], mcp_server.ERR_INVALID_REQUEST)

    def test_stdio_transport_handles_jsonrpc_line_messages(self):
        request = self.message("server/discover")
        input_stream = io.StringIO(json.dumps(request) + "\n")
        output_stream = io.StringIO()
        result = mcp_server.run_stdio_server(FakeAgent(), stdin=input_stream, stdout=output_stream)
        response = json.loads(output_stream.getvalue())
        self.assertEqual(result, 0)
        self.assertEqual(response["id"], 1)
        self.assertEqual(response["result"]["resultType"], "complete")


if __name__ == "__main__":
    unittest.main()
