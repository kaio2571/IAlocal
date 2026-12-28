import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.api.routes import storage as storage_routes


class FakeRequestHandler:
    def __init__(self, path="/v1/storage/overview"):
        self.path = path
        self.responses = []

    def _json(self, status, payload):
        self.responses.append((status, payload))


class StorageRouteTests(unittest.TestCase):
    def setUp(self):
        self.handler = FakeRequestHandler()

    def test_overview_preserves_read_only_payload(self):
        expected = {"disks": [], "volumes": [], "scope": "local-read-only"}
        collect = mock.Mock(return_value=expected)
        handled = storage_routes.handle_get(
            self.handler,
            "/v1/storage/overview",
            collect_storage_overview=collect,
            browse_storage_directory=mock.Mock(),
        )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, expected)])
        collect.assert_called_once_with()

    def test_browse_forwards_decoded_path_and_numeric_limit(self):
        self.handler.path = "/v1/storage/browse?path=%2Fmnt%2Ftest%20disk&limit=50"
        expected = {"path": "/mnt/test disk", "entries": []}
        browse = mock.Mock(return_value=expected)
        handled = storage_routes.handle_get(
            self.handler,
            "/v1/storage/browse",
            collect_storage_overview=mock.Mock(),
            browse_storage_directory=browse,
        )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, expected)])
        browse.assert_called_once_with("/mnt/test disk", 50)

    def test_browse_uses_default_path_and_limit(self):
        self.handler.path = "/v1/storage/browse"
        browse = mock.Mock(return_value={"entries": []})
        storage_routes.handle_get(
            self.handler,
            "/v1/storage/browse",
            collect_storage_overview=mock.Mock(),
            browse_storage_directory=browse,
        )
        browse.assert_called_once_with("", 250)

    def test_browse_maps_invalid_limit_to_bad_request(self):
        self.handler.path = "/v1/storage/browse?limit=not-a-number"
        storage_routes.handle_get(
            self.handler,
            "/v1/storage/browse",
            collect_storage_overview=mock.Mock(),
            browse_storage_directory=mock.Mock(),
        )
        self.assertEqual(
            self.handler.responses,
            [(400, {"error": "invalid_storage_path_or_limit"})],
        )

    def test_browse_maps_outside_mount_to_forbidden(self):
        browse = mock.Mock(side_effect=PermissionError("outside mounted volumes"))
        storage_routes.handle_get(
            self.handler,
            "/v1/storage/browse",
            collect_storage_overview=mock.Mock(),
            browse_storage_directory=browse,
        )
        self.assertEqual(
            self.handler.responses,
            [(403, {"error": "storage_path_outside_mounted_volume"})],
        )

    def test_browse_maps_missing_path_to_not_found(self):
        browse = mock.Mock(side_effect=FileNotFoundError("missing"))
        storage_routes.handle_get(
            self.handler,
            "/v1/storage/browse",
            collect_storage_overview=mock.Mock(),
            browse_storage_directory=browse,
        )
        self.assertEqual(
            self.handler.responses,
            [(404, {"error": "storage_path_not_found"})],
        )

    def test_browse_maps_file_as_directory_to_bad_request(self):
        browse = mock.Mock(side_effect=NotADirectoryError("not a directory"))
        storage_routes.handle_get(
            self.handler,
            "/v1/storage/browse",
            collect_storage_overview=mock.Mock(),
            browse_storage_directory=browse,
        )
        self.assertEqual(
            self.handler.responses,
            [(400, {"error": "storage_path_not_directory"})],
        )

    def test_unknown_route_is_left_for_the_http_handler(self):
        handled = storage_routes.handle_get(
            self.handler,
            "/v1/hardware",
            collect_storage_overview=mock.Mock(),
            browse_storage_directory=mock.Mock(),
        )
        self.assertFalse(handled)
        self.assertEqual(self.handler.responses, [])


if __name__ == "__main__":
    unittest.main()
