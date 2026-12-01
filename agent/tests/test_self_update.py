import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import self_update


class SelfUpdateTests(unittest.TestCase):
    def test_check_reports_update_when_no_commit_marker_exists(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit", return_value="a" * 40
        ):
            result = self_update.check_update(Path(temp), "0.21.0")
        self.assertTrue(result["update_available"])
        self.assertIsNone(result["installed_commit"])
        self.assertEqual(result["latest_commit"], "a" * 40)

    def test_check_reports_current_when_commit_matches(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit", return_value="b" * 40
        ):
            state = Path(temp) / "Agents" / "ialocal-agent" / "state"
            state.mkdir(parents=True)
            (state / "source_commit").write_text("b" * 40, encoding="ascii")
            result = self_update.check_update(Path(temp), "0.21.0")
        self.assertFalse(result["update_available"])

    def test_schedule_rejects_invalid_sha_before_network_or_process(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit"
        ) as latest:
            with self.assertRaises(ValueError):
                self_update.schedule_update(Path(temp), "main; rm -rf /")
            latest.assert_not_called()

    def test_schedule_rejects_stale_sha(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit", return_value="c" * 40
        ):
            with self.assertRaisesRegex(RuntimeError, "github_main_moved"):
                self_update.schedule_update(Path(temp), "d" * 40)

    def test_status_defaults_to_idle(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(self_update.read_status(Path(temp))["status"], "idle")


if __name__ == "__main__":
    unittest.main()
