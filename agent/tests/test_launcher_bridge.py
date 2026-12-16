# SPDX-License-Identifier: GPL-2.0-only
from __future__ import annotations

import json
import os
import socket
import stat
import tempfile
import unittest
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
            },
        )
        with self.assertRaisesRegex(ValueError, "launcher_bridge_parameters_not_allowed"):
            handlers["hardware.snapshot"]({"path": "/etc/passwd"})
        with self.assertRaisesRegex(ValueError, "launcher_bridge_log_parameters_invalid"):
            handlers["logs.recent"]({"command": "journalctl --all"})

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
            },
        )
        with self.assertRaisesRegex(ValueError, "launcher_bridge_parameters_not_allowed"):
            handlers["hardware.snapshot"]({"path": "/etc/passwd"})
        with self.assertRaisesRegex(ValueError, "launcher_bridge_log_parameters_invalid"):
            handlers["logs.recent"]({"command": "journalctl --all"})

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
