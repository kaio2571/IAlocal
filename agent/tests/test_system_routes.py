import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.api.routes import system


class FakeRequestHandler:
    def __init__(self):
        self.responses = []

    def _json(self, status, payload):
        self.responses.append((status, payload))


class SystemRouteTests(unittest.TestCase):
    def setUp(self):
        self.handler = FakeRequestHandler()

    def test_health_route_returns_the_existing_public_contract(self):
        handled = system.handle_get(
            self.handler,
            "/health",
            agent_version="0.31.96",
        )
        self.assertTrue(handled)
        self.assertEqual(
            self.handler.responses,
            [(200, {"status": "ok", "agent": "IAlocal Agent", "version": "0.31.96"})],
        )

    def test_update_check_uses_configured_ai_root_and_agent_version(self):
        with tempfile.TemporaryDirectory() as temporary, \
             mock.patch.dict(os.environ, {"IALOCAL_AI_ROOT": temporary}), \
             mock.patch.object(system.self_update, "check_update", return_value={"update_available": False}) as check:
            handled = system.handle_get(
                self.handler,
                "/v1/update/check",
                agent_version="0.31.96",
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, {"update_available": False})])
        check.assert_called_once_with(Path(temporary), "0.31.96")

    def test_update_check_preserves_service_unavailable_error_contract(self):
        logger = system.logging.getLogger("ialocal.updates")
        with mock.patch.object(system.self_update, "check_update", side_effect=RuntimeError("offline")), \
             mock.patch.object(logger, "exception") as log_error:
            handled = system.handle_get(
                self.handler,
                "/v1/update/check",
                agent_version="0.31.96",
            )
        self.assertTrue(handled)
        self.assertEqual(
            self.handler.responses,
            [(503, {"error": "update_check_failed", "message": "RuntimeError"})],
        )
        log_error.assert_called_once_with("GET /v1/update/check failed")

    def test_update_status_returns_persisted_status(self):
        expected = {"status": "up_to_date"}
        with tempfile.TemporaryDirectory() as temporary, \
             mock.patch.dict(os.environ, {"IALOCAL_AI_ROOT": temporary}), \
             mock.patch.object(system.self_update, "read_status", return_value=expected) as read:
            handled = system.handle_get(
                self.handler,
                "/v1/update/status",
                agent_version="0.31.96",
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, expected)])
        read.assert_called_once_with(Path(temporary))

    def test_environment_status_returns_read_only_provisioner_report(self):
        expected = {"scope": "local-read-only", "status": "ready"}
        with tempfile.TemporaryDirectory() as temporary, \
             mock.patch.dict(os.environ, {"IALOCAL_AI_ROOT": temporary}), \
             mock.patch.object(
                 system.environment_provisioner,
                 "inspect_environment",
                 return_value=expected,
             ) as inspect:
            handled = system.handle_get(
                self.handler,
                "/v1/environment/status",
                agent_version="0.31.96",
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, expected)])
        inspect.assert_called_once_with(Path(temporary), agent_version="0.31.96")

    def test_environment_status_preserves_manifest_error_contract(self):
        with mock.patch.object(
            system.environment_provisioner,
            "inspect_environment",
            side_effect=system.environment_provisioner.ManifestError("bad_manifest"),
        ):
            handled = system.handle_get(
                self.handler,
                "/v1/environment/status",
                agent_version="0.31.96",
            )
        self.assertTrue(handled)
        self.assertEqual(
            self.handler.responses,
            [(503, {"error": "environment_manifest_invalid", "reason": "bad_manifest"})],
        )

    def test_runtime_capabilities_reflects_local_systemd_environment(self):
        with mock.patch.object(system.shutil, "which", return_value="/usr/bin/systemd-run"), \
             mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": "/run/user/1000"}):
            handled = system.handle_get(
                self.handler,
                "/v1/runtime/capabilities",
                agent_version="0.31.96",
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, {"python": True})])

    def test_unknown_route_is_left_for_the_legacy_handler(self):
        handled = system.handle_get(
            self.handler,
            "/v1/not-owned-by-system",
            agent_version="0.31.96",
        )
        self.assertFalse(handled)
        self.assertEqual(self.handler.responses, [])


if __name__ == "__main__":
    unittest.main()
