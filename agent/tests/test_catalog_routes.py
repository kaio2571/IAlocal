import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.api.routes import catalog as catalog_routes


class FakeRequestHandler:
    def __init__(self, path="/v1/catalog/status"):
        self.path = path
        self.responses = []

    def _json(self, status, payload):
        self.responses.append((status, payload))


class CatalogRouteTests(unittest.TestCase):
    def setUp(self):
        self.ai_root = Path("/tmp/ialocal-catalog-routes-test")
        self.handler = FakeRequestHandler()
        self.factory = mock.Mock()

    def _dispatch(self, route):
        return catalog_routes.handle_get(
            self.handler,
            route,
            ai_root=self.ai_root,
            catalog_factory=self.factory,
            db_root_label="/tmp/catalog-root",
        )

    def test_status_returns_local_catalog_summary(self):
        expected = {"models": 7, "sources": [], "recent_scans": []}
        self.factory.return_value.status.return_value = expected
        self.assertTrue(self._dispatch("/v1/catalog/status"))
        self.assertEqual(self.handler.responses, [(200, expected)])
        self.factory.assert_called_once_with(self.ai_root)
        self.factory.return_value.status.assert_called_once_with()

    def test_status_maps_database_error_without_exposing_exception_text(self):
        self.factory.side_effect = OSError("database file locked")
        self.assertTrue(self._dispatch("/v1/catalog/status"))
        self.assertEqual(self.handler.responses, [
            (500, {"error": "catalog_status_failed", "message": "OSError"})
        ])

    def test_model_listing_forwards_filters_and_pagination(self):
        self.handler.path = "/v1/catalog/models?q=Qwen&category=text-generation&limit=20&offset=40"
        expected = {"models": [{"id": "qwen3"}], "total": 1, "limit": 20, "offset": 40}
        self.factory.return_value.list_models.return_value = expected
        self.assertTrue(self._dispatch("/v1/catalog/models"))
        self.assertEqual(self.handler.responses, [(200, expected)])
        self.factory.return_value.list_models.assert_called_once_with(
            "Qwen", "text-generation", 20, 40
        )

    def test_model_listing_uses_default_filters_and_pagination(self):
        self.handler.path = "/v1/catalog/models"
        self.factory.return_value.list_models.return_value = {"models": [], "total": 0}
        self._dispatch("/v1/catalog/models")
        self.factory.return_value.list_models.assert_called_once_with("", "", 50, 0)

    def test_model_listing_rejects_non_numeric_pagination(self):
        self.handler.path = "/v1/catalog/models?limit=all"
        self.assertTrue(self._dispatch("/v1/catalog/models"))
        self.assertEqual(self.handler.responses, [
            (400, {"error": "invalid_catalog_query"})
        ])
        self.factory.assert_not_called()

    def test_model_listing_maps_catalog_errors(self):
        self.factory.return_value.list_models.side_effect = RuntimeError("catalog unavailable")
        self._dispatch("/v1/catalog/models")
        self.assertEqual(self.handler.responses, [
            (500, {"error": "catalog_models_failed", "message": "RuntimeError"})
        ])

    def test_job_lookup_returns_scan_job(self):
        expected = {"job_id": "scan-123", "status": "completed"}
        self.factory.return_value.scan_job.return_value = expected
        self.assertTrue(self._dispatch("/v1/catalog/jobs/scan-123"))
        self.assertEqual(self.handler.responses, [(200, expected)])
        self.factory.return_value.scan_job.assert_called_once_with("scan-123")

    def test_job_lookup_maps_invalid_identifier(self):
        self.factory.return_value.scan_job.side_effect = ValueError("invalid job")
        self._dispatch("/v1/catalog/jobs/invalid")
        self.assertEqual(self.handler.responses, [
            (400, {"error": "invalid_catalog_job_id"})
        ])

    def test_job_lookup_maps_missing_job(self):
        self.factory.return_value.scan_job.side_effect = FileNotFoundError("missing")
        self._dispatch("/v1/catalog/jobs/missing")
        self.assertEqual(self.handler.responses, [
            (404, {"error": "catalog_job_not_found"})
        ])

    def test_unrelated_routes_are_not_claimed(self):
        self.assertFalse(self._dispatch("/v1/catalog/scan"))
        self.assertFalse(self._dispatch("/v1/chat/models"))
        self.assertEqual(self.handler.responses, [])


if __name__ == "__main__":
    unittest.main()
