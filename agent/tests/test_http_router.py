# SPDX-License-Identifier: GPL-2.0-only
"""Tests for RouteRegistry and OpenAPI 3.1.0 generation (GET /v1/openapi.json)."""
from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parents[1]
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

import http_router  # noqa: E402
import ialocal_agent  # noqa: E402


class HttpRouterTests(unittest.TestCase):
    def test_exact_and_parameterized_matching(self) -> None:
        registry = http_router.RouteRegistry()
        captured: list[tuple[str, dict[str, str]]] = []

        @registry.get("/v1/ping", summary="Ping", tags=("System",))
        def _ping(handler, params):
            captured.append(("ping", params))

        @registry.get(
            "/v1/items/{item_id}",
            summary="Get item",
            tags=("Items",),
            param_patterns={"item_id": r"[a-f0-9]{8}"},
        )
        def _item(handler, params):
            captured.append(("item", params))

        self.assertTrue(registry.dispatch("GET", "/v1/ping", None))
        self.assertTrue(registry.dispatch("GET", "/v1/items/deadbeef", None))
        self.assertFalse(registry.dispatch("GET", "/v1/items/not-hex!", None))
        self.assertEqual(captured, [("ping", {}), ("item", {"item_id": "deadbeef"})])

        spec = registry.openapi_spec(version="1.2.3")
        self.assertEqual(spec["openapi"], "3.1.0")
        self.assertEqual(spec["info"]["version"], "1.2.3")
        self.assertIn("/v1/items/{item_id}", spec["paths"])
        self.assertEqual(spec["paths"]["/v1/items/{item_id}"]["get"]["parameters"][0]["name"], "item_id")

    def test_live_openapi_endpoint(self) -> None:
        orig_port = ialocal_agent.PORT
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), ialocal_agent.AgentHandler)
        port = httpd.server_address[1]
        ialocal_agent.PORT = port
        thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/openapi.json",
                headers={"Host": f"127.0.0.1:{port}"},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                spec = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(spec["openapi"], "3.1.0")
            self.assertIn("/v1/models", spec["paths"])
            self.assertIn("/v1/chat/completions", spec["paths"])
            self.assertIn("/v1/mcp", spec["paths"])
            self.assertIn("/v1/openapi.json", spec["paths"])
            self.assertIn("/health", spec["paths"])
            self.assertIn("BearerAuth", spec["components"]["securitySchemes"])
        finally:
            ialocal_agent.PORT = orig_port
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
