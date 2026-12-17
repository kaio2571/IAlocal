# SPDX-License-Identifier: GPL-2.0-only
from __future__ import annotations

import io
import json
import os
import socket
import stat
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import launcher_bridge


class LauncherBridgeProtocolTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime_dir = Path(self.temporary.name)
        self.socket_path = self.runtime_dir / "ialocal-agent" / "launcher.sock"
        self.server = launcher_bridge.LauncherBridgeServer(
            {
                "hardware.snapshot": lambda _params: {"cpu": {"name": "Test CPU"}},
                "resources.snapshot": lambda _params: {"memory": {"usage_percent": 25.0}},
                "storage.overview": lambda _params: {"volumes": []},
                "executors.snapshot": lambda _params: {"executors": []},
                "runtimes.snapshot": lambda _params: {"runtimes": []},
                "logs.recent": lambda params: {"limit": params.get("limit", 12), "entries": []},
            },
            socket_path=self.socket_path,
        )
        self.server.start()

    def tearDown(self):
        self.server.stop()
        self.temporary.cleanup()

    def request(self, payload):
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.settimeout(2.0)
        connection.connect(str(self.socket_path))
        connection.sendall(json.dumps(payload).encode("utf-8") + b"\n")
        response = b""
        while not response.endswith(b"\n"):
            chunk = connection.recv(4096)
            if not chunk:
                break
            response += chunk
        connection.close()
        return json.loads(response.decode("utf-8"))

    def valid_request(self, operation="hardware.snapshot", params=None):
        return {
            "protocol_version": launcher_bridge.PROTOCOL_VERSION,
            "request_id": "test-1",
            "operation": operation,
            "params": {} if params is None else params,
        }

    def test_socket_is_private_and_owned_by_current_user(self):
        details = self.socket_path.lstat()
        self.assertTrue(stat.S_ISSOCK(details.st_mode))
        self.assertEqual(details.st_uid, os.getuid())
        self.assertEqual(stat.S_IMODE(details.st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.socket_path.parent.stat().st_mode), 0o700)

    def test_current_user_can_request_allowlisted_read_only_snapshot(self):
        payload = self.request(self.valid_request())
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["request_id"], "test-1")
        self.assertEqual(payload["data"]["cpu"]["name"], "Test CPU")

    def test_unknown_or_mutating_operations_are_rejected(self):
        for operation in ("runtime.start", "runtime.stop", "models.delete", "shell.execute"):
            with self.subTest(operation=operation):
                payload = self.request(self.valid_request(operation))
                self.assertFalse(payload["ok"])
                self.assertEqual(payload["error"]["code"], "operation_not_allowed")

    def test_request_with_extra_fields_is_rejected(self):
        request = self.valid_request()
        request["command"] = "systemctl stop ialocal-agent"
        payload = self.request(request)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "request_fields_invalid")

    def test_unknown_protocol_version_is_rejected(self):
        request = self.valid_request()
        request["protocol_version"] = 99
        payload = self.request(request)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "protocol_version_unsupported")

    def test_dashboard_snapshot_isolates_non_finite_json_values(self):
        handlers = {
            "hardware.snapshot": lambda _params: {"cpu": "ok"},
            "resources.snapshot": lambda _params: {"temperature": float("nan")},
            "storage.overview": lambda _params: {"volumes": []},
            "executors.snapshot": lambda _params: {"executors": []},
            "runtimes.snapshot": lambda _params: {"runtimes": []},
            "logs.recent": lambda params: {"limit": params["limit"], "entries": []},
        }
        bridge = launcher_bridge.LauncherBridgeServer(handlers, socket_path=self.socket_path)
        payload = bridge.dispatch(self.valid_request("dashboard.snapshot"))
        sections = payload["data"]["sections"]
        self.assertTrue(sections["hardware"]["available"])
        self.assertFalse(sections["resources"]["available"])
        self.assertEqual(sections["resources"]["reason"], "ValueError")
        json.dumps(payload, allow_nan=False)

    def test_direct_operation_rejects_non_finite_json_values(self):
        self.server.handlers["resources.snapshot"] = lambda _params: {"temperature": float("inf")}
        payload = self.server.dispatch(self.valid_request("resources.snapshot"))
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "operation_result_invalid")

    def test_invalid_response_fallback_is_valid_json_line(self):
        handler = object.__new__(launcher_bridge._BridgeRequestHandler)
        handler.wfile = io.BytesIO()
        handler._write({
            "protocol_version": launcher_bridge.PROTOCOL_VERSION,
            "request_id": "test-1",
            "ok": True,
            "data": {"temperature": float("nan")},
        })

        encoded = handler.wfile.getvalue()
        self.assertTrue(encoded.endswith(b"\n"))
        payload = json.loads(encoded.decode("utf-8"))
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "response_invalid")

    def test_failed_bind_does_not_unlink_an_existing_agent_socket(self):
        competing = launcher_bridge.LauncherBridgeServer(
            {"hardware.snapshot": lambda _params: {"cpu": "second"}},
            socket_path=self.socket_path,
        )
        with mock.patch.object(competing, "_remove_stale_socket"), \
             mock.patch.object(launcher_bridge, "_ThreadedUnixServer", side_effect=OSError("address already in use")):
            with self.assertRaises(OSError):
                competing.start()

        self.assertTrue(self.socket_path.exists())
        payload = self.request(self.valid_request())
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["data"]["cpu"]["name"], "Test CPU")

    def test_thread_start_failure_closes_and_removes_only_its_socket(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "ialocal-agent" / "launcher.sock"
            bridge = launcher_bridge.LauncherBridgeServer(
                {"hardware.snapshot": lambda _params: {"cpu": "test"}},
                socket_path=path,
            )
            with mock.patch.object(launcher_bridge.threading.Thread, "start", side_effect=RuntimeError("thread limit")):
                with self.assertRaisesRegex(RuntimeError, "thread limit"):
                    bridge.start()
            self.assertFalse(path.exists())
            self.assertIsNone(bridge._server)
            self.assertIsNone(bridge._thread)

    def test_stop_does_not_unlink_a_replacement_socket(self):
        identity = self.server._socket_identity
        self.assertIsNotNone(identity)
        self.socket_path.unlink()
        replacement = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            replacement.bind(str(self.socket_path))
            replacement.listen(1)
            os.chmod(self.socket_path, 0o600)
            self.server.stop()
            self.assertTrue(self.socket_path.exists())
        finally:
            replacement.close()
            try:
                self.socket_path.unlink()
            except FileNotFoundError:
                pass

    def test_dashboard_snapshot_returns_partial_results_without_hiding_failures(self):
        handlers = {
            "hardware.snapshot": lambda _params: {"cpu": "ok"},
            "resources.snapshot": lambda _params: (_ for _ in ()).throw(OSError("private path")),
            "storage.overview": lambda _params: {"volumes": []},
            "executors.snapshot": lambda _params: {"executors": []},
            "runtimes.snapshot": lambda _params: {"runtimes": []},
            "logs.recent": lambda params: {"limit": params["limit"], "entries": []},
        }
        bridge = launcher_bridge.LauncherBridgeServer(handlers, socket_path=self.socket_path)
        payload = bridge.dispatch(self.valid_request("dashboard.snapshot"))
        self.assertTrue(payload["ok"])
        sections = payload["data"]["sections"]
        self.assertTrue(sections["hardware"]["available"])
        self.assertFalse(sections["resources"]["available"])
        self.assertEqual(sections["resources"]["error"], "section_unavailable")
        self.assertNotIn("private path", json.dumps(payload))

    def test_agent_bridge_exports_only_read_only_snapshot_operations(self):
        import ialocal_agent

        handlers = ialocal_agent._launcher_bridge_handlers()
        self.assertEqual(
            set(handlers),
            {
                "health.snapshot",
                "hardware.snapshot",
                "resources.snapshot",
                "storage.overview",
                "executors.snapshot",
                "runtimes.snapshot",
                "logs.recent",
                "environment.snapshot",
            },
        )
        with self.assertRaisesRegex(ValueError, "launcher_bridge_parameters_not_allowed"):
            handlers["hardware.snapshot"]({"path": "/etc/passwd"})
        with self.assertRaisesRegex(ValueError, "launcher_bridge_log_parameters_invalid"):
            handlers["logs.recent"]({"command": "journalctl --all"})

    def test_environment_snapshot_projects_read_only_report_without_commands(self):
        import ialocal_agent
        from unittest import mock

        with tempfile.TemporaryDirectory() as temporary:
            ai_root = Path(temporary) / "AI"
            ai_root.mkdir()
            fake_report = {
                "schema_version": 1,
                "manifest_version": "1.0.66",
                "agent_version": "0.31.58",
                "generated_at": "2026-12-16T12:00:00+00:00",
                "status": "incomplete",
                "summary": {
                    "required_checks": 2, "required_ready": 1,
                    "optional_checks": 3, "optional_ready": 1, "group_count": 1,
                },
                "platform": {
                    "system": "Linux", "machine": "x86_64",
                    "distribution": "Arch Linux", "package_manager": "arch",
                },
                "groups": [{
                    "id": "foundation", "label": "Base do Agent",
                    "description": "Requisitos essenciais", "required": True, "state": "blocked",
                    "checks": [{
                        "id": "python3", "label": "Python 3", "required": True,
                        "state": "missing", "version": "", "detail": "Executável ausente",
                        "reason": "Runtime do Agent",
                    }],
                }],
                "install_recommendations": [{
                    "group": "foundation", "label": "Base do Agent",
                    "package_manager": "arch", "packages": ["python"],
                    "command": "sudo pacman -S python",
                }],
                "executors": [{"private": "must not cross the launcher boundary"}],
            }
            with mock.patch.dict(os.environ, {"HOME": temporary, "IALOCAL_AI_ROOT": str(ai_root)}):
                with mock.patch.object(
                    ialocal_agent.environment_provisioner,
                    "inspect_environment",
                    return_value=fake_report,
                ) as inspect:
                    result = ialocal_agent._launcher_environment_snapshot({})

            inspect.assert_called_once_with(ai_root=ai_root, include_executors=False)
            self.assertEqual(result["status"], "incomplete")
            self.assertEqual(result["storage_root"]["state"], "ready")
            self.assertTrue(result["storage_root"]["writable"])
            self.assertEqual(result["groups"][0]["checks"][0]["state"], "missing")
            self.assertEqual(result["install_recommendations"][0]["packages"], ["python"])
            self.assertNotIn("command", result["install_recommendations"][0])
            self.assertNotIn("sudo pacman", json.dumps(result))
            self.assertNotIn("must not cross", json.dumps(result))
            self.assertEqual(result["scope"], "local-read-only")

    def test_environment_snapshot_rejects_arbitrary_parameters(self):
        import ialocal_agent
        with self.assertRaisesRegex(ValueError, "launcher_bridge_parameters_not_allowed"):
            ialocal_agent._launcher_environment_snapshot({"path": "/etc"})

    def test_dashboard_request_rejects_arbitrary_parameters(self):
        payload = self.server.dispatch(self.valid_request("dashboard.snapshot", {"command": "shell"}))
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "dashboard_parameters_not_allowed")

    def test_log_snapshot_uses_fixed_journal_query_and_redacts_secrets(self):
        import ialocal_agent
        from types import SimpleNamespace
        from unittest import mock

        raw = json.dumps({
            "__REALTIME_TIMESTAMP": "123456789",
            "PRIORITY": "4",
            "MESSAGE": "Authorization: Bearer abcdefghijklmnop api_key=hidden sk-abcdefghijklmnop",
        })
        with mock.patch.object(ialocal_agent.shutil, "which", return_value="/usr/bin/journalctl"), \
             mock.patch.object(ialocal_agent.subprocess, "run", return_value=SimpleNamespace(
                 returncode=0, stdout=raw + "\n", stderr=""
             )) as run:
            result = ialocal_agent._launcher_logs_snapshot({"limit": 3})

        command = run.call_args.args[0]
        self.assertEqual(command[:3], ["/usr/bin/journalctl", "--user", "--unit=ialocal-agent.service"])
        self.assertEqual(command[3], "--lines=3")
        self.assertFalse(run.call_args.kwargs.get("shell", False))
        message = result["entries"][0]["message"]
        self.assertNotIn("abcdefghijklmnop", message)
        self.assertNotIn("hidden", message)
        self.assertIn("[REDACTED]", message)

    def test_peer_uid_check_fails_closed(self):
        uid = os.getuid()
        self.assertTrue(launcher_bridge.peer_uid_is_authorized((123, uid, uid), uid))
        self.assertFalse(launcher_bridge.peer_uid_is_authorized((123, uid + 1, uid), uid))
        self.assertFalse(launcher_bridge.peer_uid_is_authorized(None, uid))


if __name__ == "__main__":
    unittest.main(verbosity=2)
