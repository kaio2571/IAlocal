import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ialocal_agent as agent


class UtilityTests(unittest.TestCase):
    def test_format_bytes(self):
        self.assertEqual(agent._format_bytes(0), "")
        self.assertEqual(agent._format_bytes(1024), "1 KB")
        self.assertEqual(agent._format_bytes(1024 ** 3), "1.0 GB")

    def test_ollama_manifest_is_discovered_without_server(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = root / "manifests" / "registry.ollama.ai" / "library" / "qwen3.5" / "9b"
            manifest.parent.mkdir(parents=True)
            manifest.write_text(json.dumps({
                "layers": [
                    {"mediaType": "application/vnd.ollama.image.model", "size": 123456},
                    {"mediaType": "application/vnd.ollama.image.template", "size": 100},
                ]
            }), encoding="utf-8")
            models = agent._ollama_manifest_models(root)
            self.assertEqual(len(models), 1)
            self.assertEqual(models[0]["name"], "qwen3.5:9b")
            self.assertEqual(models[0]["size_bytes"], 123456)

    def test_ollama_manifest_namespaced_model(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = root / "manifests-v2" / "ollama.com" / "library" / "example" / "latest"
            manifest.parent.mkdir(parents=True)
            manifest.write_text('{"layers": []}', encoding="utf-8")
            models = agent._ollama_manifest_models(root)
            self.assertEqual(models[0]["name"], "example:latest")

    def test_duplicate_ollama_and_huggingface_copies_are_grouped(self):
        models = agent._deduplicate_models([
            {"name": "qwen3.5:9b", "size_bytes": 100, "source": "ollama-manifest", "path": "/mnt/AI/ollama"},
            {"name": "qwen3.5:9b", "size_bytes": 100, "source": "ollama-manifest", "path": "/home/user/.ollama"},
            {"name": "org/model", "size_bytes": 50, "source": "huggingface-cache", "path": "/mnt/AI/hf"},
            {"name": "org/model", "size_bytes": 50, "source": "huggingface-cache", "path": "/home/user/.cache/huggingface"},
        ])
        self.assertEqual(len(models), 2)
        self.assertEqual(len(models[0]["locations"]), 2)
        self.assertEqual(len(models[1]["locations"]), 2)

    def test_duplicate_model_files_are_grouped_by_relative_path_and_size(self):
        models = agent._deduplicate_models([
            {"name": "model.safetensors", "size_bytes": 1024, "source": "model-file",
             "path": "/mnt/AI/Memory/models/all-MiniLM-L6-v2/model.safetensors",
             "relative_path": "all-MiniLM-L6-v2/model.safetensors"},
            {"name": "model.safetensors", "size_bytes": 1024, "source": "model-file",
             "path": "/home/user/.local/share/ai-memory/models/all-MiniLM-L6-v2/model.safetensors",
             "relative_path": "all-MiniLM-L6-v2/model.safetensors"},
        ])
        self.assertEqual(len(models), 1)
        self.assertEqual(len(models[0]["locations"]), 2)


class HttpSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer((agent.HOST, 0), agent.AgentHandler)
        cls.port = cls.server.server_port
        cls.port_patch = mock.patch.object(agent, "PORT", cls.port)
        cls.port_patch.start()
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.port_patch.stop()

    def request(self, method, path, headers=None):
        connection = http.client.HTTPConnection(agent.HOST, self.port, timeout=2)
        connection.request(method, path, headers=headers or {})
        response = connection.getresponse()
        body = response.read()
        result = (response.status, dict(response.getheaders()), body)
        connection.close()
        return result

    def test_health_requires_allowed_origin_and_client_header(self):
        status, headers, body = self.request("GET", "/health", {
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        })
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Access-Control-Allow-Origin"), agent.PUBLIC_ORIGIN)
        self.assertEqual(json.loads(body)["status"], "ok")

    def test_disallowed_origin_is_rejected(self):
        status, _, body = self.request("GET", "/health", {
            "Origin": "https://attacker.invalid",
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        })
        self.assertEqual(status, 403)
        self.assertIn(b"origin_or_host_not_allowed", body)

    def test_get_without_client_header_is_rejected(self):
        status, _, body = self.request("GET", "/health", {"Origin": agent.PUBLIC_ORIGIN})
        self.assertEqual(status, 403)
        self.assertIn(b"client_header_required", body)

    def test_preflight_allows_only_expected_client_header(self):
        status, headers, _ = self.request("OPTIONS", "/v1/inventory", {
            "Origin": agent.PUBLIC_ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": agent.CLIENT_HEADER,
        })
        self.assertEqual(status, 204)
        self.assertEqual(headers.get("Access-Control-Allow-Origin"), agent.PUBLIC_ORIGIN)

    def test_post_is_not_allowed(self):
        status, _, body = self.request("POST", "/v1/inventory")
        self.assertEqual(status, 405)
        self.assertIn(b"method_not_allowed", body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
