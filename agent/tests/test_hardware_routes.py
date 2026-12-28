import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.api.routes import hardware as hardware_routes


class FakeRequestHandler:
    def __init__(self):
        self.responses = []

    def _json(self, status, payload):
        self.responses.append((status, payload))


class HardwareRouteTests(unittest.TestCase):
    def setUp(self):
        self.handler = FakeRequestHandler()

    def test_hardware_route_returns_fresh_snapshot(self):
        expected = {
            "generated_at": "2026-12-01T12:00:00+00:00",
            "hardware": {"cpu": {"name": "CPU test"}, "memory": {"total_bytes": 16}},
            "scope": "local-read-only",
        }
        collect = mock.Mock(return_value=expected)
        handled = hardware_routes.handle_get(
            self.handler,
            "/v1/hardware",
            collect_hardware_snapshot=collect,
            collect_resource_telemetry=mock.Mock(),
        )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, expected)])
        collect.assert_called_once_with()

    def test_hardware_snapshot_failure_preserves_error_contract(self):
        collect = mock.Mock(side_effect=RuntimeError("snapshot unavailable"))
        hardware_routes.handle_get(
            self.handler,
            "/v1/hardware",
            collect_hardware_snapshot=collect,
            collect_resource_telemetry=mock.Mock(),
        )
        self.assertEqual(
            self.handler.responses,
            [(500, {
                "error": "hardware_snapshot_failed",
                "message": "RuntimeError",
            })],
        )

    def test_resource_telemetry_returns_lightweight_snapshot(self):
        expected = {
            "schema_version": 1,
            "cpu": {"usage_percent": 42.5},
            "memory": {"usage_percent": 61.0},
            "gpu": {"vendor": "AMD", "utilization_percent": 68},
            "scope": "local-read-only",
        }
        collect = mock.Mock(return_value=expected)
        handled = hardware_routes.handle_get(
            self.handler,
            "/v1/telemetry/resources",
            collect_hardware_snapshot=mock.Mock(),
            collect_resource_telemetry=collect,
        )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, expected)])
        collect.assert_called_once_with()

    def test_resource_telemetry_failure_preserves_error_contract(self):
        collect = mock.Mock(side_effect=OSError("telemetry unavailable"))
        hardware_routes.handle_get(
            self.handler,
            "/v1/telemetry/resources",
            collect_hardware_snapshot=mock.Mock(),
            collect_resource_telemetry=collect,
        )
        self.assertEqual(
            self.handler.responses,
            [(500, {
                "error": "resource_telemetry_failed",
                "message": "OSError",
            })],
        )

    def test_unrelated_route_is_not_claimed(self):
        handled = hardware_routes.handle_get(
            self.handler,
            "/v1/storage/overview",
            collect_hardware_snapshot=mock.Mock(),
            collect_resource_telemetry=mock.Mock(),
        )
        self.assertFalse(handled)
        self.assertEqual(self.handler.responses, [])


if __name__ == "__main__":
    unittest.main()
