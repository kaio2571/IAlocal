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

    def test_ollama_uninstall_removes_model_and_only_unshared_blobs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest_root = root / "manifests" / "registry.ollama.ai" / "library"
            blobs = root / "blobs"
            blobs.mkdir(parents=True)
            shared = "sha256:" + ("a" * 64)
            unique = "sha256:" + ("b" * 64)
            for digest in (shared, unique):
                (blobs / ("sha256-" + digest.split(":", 1)[1])).write_bytes(b"model blob")
            model_manifest = manifest_root / "qwen3.5" / "9b"
            model_manifest.parent.mkdir(parents=True)
            model_manifest.write_text(json.dumps({
                "config": {"digest": shared}, "layers": [{"digest": unique}]
            }), encoding="utf-8")
            other_manifest = manifest_root / "other" / "latest"
            other_manifest.parent.mkdir(parents=True)
            other_manifest.write_text(json.dumps({"layers": [{"digest": shared}]}), encoding="utf-8")
            with mock.patch.object(agent, "_ollama_roots", return_value=[root]), \
                 mock.patch.object(agent, "_local_json_api", return_value=None):
                result = agent.uninstall_ollama_model("qwen3.5:9b")
            self.assertEqual(result["removed_manifests"], 1)
            self.assertEqual(result["deleted_blobs"], 1)
            self.assertEqual(result["preserved_shared_blobs"], 1)
            self.assertFalse(model_manifest.exists())
            self.assertTrue(other_manifest.exists())
            self.assertTrue((blobs / ("sha256-" + shared.split(":", 1)[1])).exists())
            self.assertFalse((blobs / ("sha256-" + unique.split(":", 1)[1])).exists())

    def test_uninstall_rejects_unsafe_model_name(self):
        with self.assertRaises(ValueError):
            agent.uninstall_ollama_model("../remove-everything")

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

    def request(self, method, path, headers=None, body=None):
        connection = http.client.HTTPConnection(agent.HOST, self.port, timeout=2)
        request_headers = dict(headers or {})
        if isinstance(body, dict):
            request_headers.setdefault("Content-Type", "application/json")
            body = json.dumps(body)
        connection.request(method, path, body=body, headers=request_headers)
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

    def test_preflight_allows_confirmed_uninstall_headers(self):
        status, headers, _ = self.request("OPTIONS", "/v1/models/uninstall", {
            "Origin": agent.PUBLIC_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": agent.CLIENT_HEADER + ", content-type",
        })
        self.assertEqual(status, 204)
        self.assertEqual(headers.get("Access-Control-Allow-Origin"), agent.PUBLIC_ORIGIN)
        self.assertIn("POST", headers.get("Access-Control-Allow-Methods", ""))

    def test_uninstall_requires_exact_confirmation(self):
        body = {"model": "qwen3.5:9b", "confirm_model": "qwen3.5:9b"}
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        expected = {"model": "qwen3.5:9b", "removed_manifests": 1, "deleted_blobs": 2}
        with mock.patch.object(agent, "uninstall_ollama_model", return_value=expected) as remove:
            status, response_headers, response_body = self.request("POST", "/v1/models/uninstall", headers, body)
        self.assertEqual(status, 200)
        self.assertEqual(response_headers.get("Access-Control-Allow-Origin"), agent.PUBLIC_ORIGIN)
        self.assertTrue(json.loads(response_body)["success"])
        remove.assert_called_once_with("qwen3.5:9b")

    def test_uninstall_rejects_confirmation_mismatch(self):
        body = {"model": "qwen3.5:9b", "confirm_model": "different-model"}
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with mock.patch.object(agent, "uninstall_ollama_model") as remove:
            status, _, response_body = self.request("POST", "/v1/models/uninstall", headers, body)
        self.assertEqual(status, 400)
        self.assertIn(b"model_confirmation_mismatch", response_body)
        remove.assert_not_called()

    def test_disallowed_origin_cannot_uninstall(self):
        body = {"model": "qwen3.5:9b", "confirm_model": "qwen3.5:9b"}
        headers = {"Origin": "https://attacker.invalid", agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with mock.patch.object(agent, "uninstall_ollama_model") as remove:
            status, _, response_body = self.request("POST", "/v1/models/uninstall", headers, body)
        self.assertEqual(status, 403)
        self.assertIn(b"origin_or_host_not_allowed", response_body)
        remove.assert_not_called()

    def test_post_is_not_allowed(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        status, _, body = self.request("POST", "/v1/inventory", headers)
        self.assertEqual(status, 405)
        self.assertIn(b"method_not_allowed", body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
