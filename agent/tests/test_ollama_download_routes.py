import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.api.routes import ollama_downloads as ollama_download_routes


class FakeRequestHandler:
    def __init__(self):
        self.responses = []

    def _json(self, status, payload):
        self.responses.append((status, payload))


class OllamaDownloadRoutesTests(unittest.TestCase):
    def setUp(self):
        self.ai_root = Path("/tmp/ialocal-ollama-download-routes-test")
        self.handler = FakeRequestHandler()
        self.models = [{"name": "qwen3:4b"}, {"name": "gemma4:e4b"}]
        self.inventory = mock.Mock(return_value=(self.models, True))
        self.manager_factory = mock.Mock()

    def _dispatch(self, route):
        return ollama_download_routes.handle_get(
            self.handler,
            route,
            ai_root=self.ai_root,
            model_inventory=self.inventory,
            pull_manager_factory=self.manager_factory,
        )

    def test_queue_list_uses_current_inventory_and_durable_manager(self):
        expected = {"jobs": [{"job_id": "job-1", "status": "downloading"}]}
        self.manager_factory.return_value.list.return_value = expected
        self.assertTrue(self._dispatch("/v1/models/pulls"))
        self.assertEqual(self.handler.responses, [(200, expected)])
        self.inventory.assert_called_once_with()
        self.manager_factory.assert_called_once_with(self.ai_root, self.models, True)
        self.manager_factory.return_value.list.assert_called_once_with()

    def test_queue_list_maps_inventory_failure_to_internal_error(self):
        self.inventory.side_effect = OSError("Ollama unavailable")
        self.assertTrue(self._dispatch("/v1/models/pulls"))
        self.assertEqual(self.handler.responses, [
            (500, {"error": "ollama_download_list_failed", "message": "OSError"})
        ])
        self.manager_factory.assert_not_called()

    def test_job_status_uses_durable_manager_and_exact_job_id(self):
        expected = {"job_id": "job-123", "status": "completed", "model": "qwen3:4b"}
        self.manager_factory.return_value.status.return_value = expected
        self.assertTrue(self._dispatch("/v1/models/pulls/job-123"))
        self.assertEqual(self.handler.responses, [(200, expected)])
        self.manager_factory.return_value.status.assert_called_once_with("job-123")

    def test_job_status_rejects_invalid_identifier(self):
        self.manager_factory.return_value.status.side_effect = ValueError("invalid id")
        self.assertTrue(self._dispatch("/v1/models/pulls/invalid"))
        self.assertEqual(self.handler.responses, [
            (400, {"error": "invalid_ollama_job_id"})
        ])

    def test_job_status_maps_missing_job_to_not_found(self):
        self.manager_factory.return_value.status.side_effect = FileNotFoundError("missing")
        self._dispatch("/v1/models/pulls/missing")
        self.assertEqual(self.handler.responses, [
            (404, {"error": "ollama_download_not_found"})
        ])

    def test_job_status_maps_unexpected_manager_error(self):
        self.manager_factory.return_value.status.side_effect = RuntimeError("ledger read failed")
        self._dispatch("/v1/models/pulls/job-123")
        self.assertEqual(self.handler.responses, [
            (500, {"error": "ollama_download_status_failed", "message": "RuntimeError"})
        ])

    def test_unrelated_route_is_not_claimed(self):
        self.assertFalse(self._dispatch("/v1/models/pull"))
        self.assertFalse(self._dispatch("/v1/models/media/downloads"))
        self.assertEqual(self.handler.responses, [])


if __name__ == "__main__":
    unittest.main()
