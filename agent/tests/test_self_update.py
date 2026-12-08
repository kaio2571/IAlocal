import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import self_update


class SelfUpdateTests(unittest.TestCase):
    def _write_marker(self, root: Path, commit: str, version: str = "0.30.0") -> None:
        agent_root = root / "Agents" / "ialocal-agent"
        state = agent_root / "state"
        app = agent_root / "app"
        state.mkdir(parents=True, exist_ok=True)
        app.mkdir(parents=True, exist_ok=True)
        (state / "source_commit").write_text(commit + "\n", encoding="ascii")
        (app / "ialocal_agent.py").write_text(f'VERSION = "{version}"\n', encoding="utf-8")

    def test_check_reports_update_when_no_commit_marker_exists(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit", return_value="a" * 40
        ), mock.patch.object(self_update, "latest_agent_version", return_value="0.31.0"):
            result = self_update.check_update(Path(temp), "0.30.0")
        self.assertTrue(result["update_available"])
        self.assertIsNone(result["installed_commit"])
        self.assertEqual(result["latest_agent_version"], "0.31.0")
        self.assertIn("automatic_updates", result)

    def test_check_reports_current_when_version_matches_even_if_repo_commit_changed(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit", return_value="c" * 40
        ), mock.patch.object(self_update, "latest_agent_version", return_value="0.30.0"):
            self._write_marker(Path(temp), "b" * 40, "0.30.0")
            result = self_update.check_update(Path(temp), "0.30.0")
        self.assertFalse(result["update_available"])
        self.assertNotEqual(result["installed_commit"], result["latest_commit"])

    def test_check_reports_agent_patch_release_when_installed_version_is_older(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit", return_value="c" * 40
        ), mock.patch.object(self_update, "latest_agent_version", return_value="0.31.5"):
            self._write_marker(Path(temp), "b" * 40, "0.31.4")
            result = self_update.check_update(Path(temp), "0.31.4")

        self.assertTrue(result["update_available"])
        self.assertEqual(result["installed_version"], "0.31.4")
        self.assertEqual(result["latest_agent_version"], "0.31.5")
        self.assertNotEqual(result["installed_commit"], result["latest_commit"])

    def test_check_reports_agent_patch_release_for_0316(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit", return_value="d" * 40
        ), mock.patch.object(self_update, "latest_agent_version", return_value="0.31.6"):
            self._write_marker(Path(temp), "c" * 40, "0.31.5")
            result = self_update.check_update(Path(temp), "0.31.5")

        self.assertTrue(result["update_available"])
        self.assertEqual(result["installed_version"], "0.31.5")
        self.assertEqual(result["latest_agent_version"], "0.31.6")
        self.assertNotEqual(result["installed_commit"], result["latest_commit"])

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

    def test_automatic_check_does_not_bootstrap_untracked_installation(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit"
        ) as latest, mock.patch.object(
            self_update, "latest_agent_version"
        ) as latest_version, mock.patch.object(self_update, "schedule_update") as schedule:
            result = self_update.automatic_check(Path(temp))
        self.assertEqual(result["status"], "bootstrap_required")
        latest.assert_not_called()
        latest_version.assert_not_called()
        schedule.assert_not_called()

    def test_automatic_check_records_current_version_without_scheduling(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_agent_version", return_value="0.30.0"
        ), mock.patch.object(self_update, "schedule_update") as schedule:
            self._write_marker(Path(temp), "a" * 40, "0.30.0")
            result = self_update.automatic_check(Path(temp))
            status = self_update.read_status(Path(temp))
        self.assertEqual(result["status"], "up_to_date")
        self.assertEqual(status["commit"], "a" * 40)
        self.assertEqual(status["latest_agent_version"], "0.30.0")
        schedule.assert_not_called()

    def test_automatic_check_schedules_new_agent_version(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_agent_version", return_value="0.31.0"
        ), mock.patch.object(
            self_update, "latest_commit", return_value="b" * 40
        ), mock.patch.object(
            self_update, "schedule_update", return_value={
                "status": "scheduled", "commit": "b" * 40, "unit": "ialocal-self-update-bbbbbbbb"
            }
        ) as schedule:
            self._write_marker(Path(temp), "a" * 40, "0.30.0")
            result = self_update.automatic_check(Path(temp))
        self.assertEqual(result["status"], "scheduled")
        self.assertTrue(result["automatic"])
        self.assertEqual(result["version"], "0.31.0")
        schedule.assert_called_once_with(Path(temp), "b" * 40)

    def test_automatic_check_does_not_duplicate_recent_scheduled_update(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_agent_version", return_value="0.31.0"
        ), mock.patch.object(
            self_update, "latest_commit", return_value="b" * 40
        ), mock.patch.object(self_update, "schedule_update") as schedule:
            root = Path(temp)
            self._write_marker(root, "a" * 40, "0.30.0")
            self_update._write_status(
                root, "scheduled", commit="b" * 40,
                updated_at=dt.datetime.now(dt.timezone.utc).isoformat(),
            )
            result = self_update.automatic_check(root)
        self.assertEqual(result["status"], "scheduled")
        schedule.assert_not_called()

    def test_installer_self_update_mode_does_not_touch_ollama_or_model_download_setup(self):
        installer = (Path(__file__).resolve().parents[1] / "install.sh").read_text(encoding="utf-8")
        ollama_start = installer.index('if [[ "${IALOCAL_SELF_UPDATE:-0}" == "1" ]]; then')
        ollama_end = installer.index("# Create the shared workspace", ollama_start)
        ollama_block = installer[ollama_start:ollama_end]
        self.assertIn("Atualização automática: preservando o estado atual do Ollama", ollama_block)
        self.assertIn('elif [[ "$OLLAMA_MANAGER" == user* ]]; then', ollama_block)
        self.assertIn("systemctl --user start ollama.service", ollama_block)

        catalog_start = installer.index("# Catalog installed models only during initial/recovery setup, never during Agent-only updates.")
        catalog_end = installer.index("# Prepare optional model-download tooling", catalog_start)
        catalog_block = installer[catalog_start:catalog_end]
        self.assertIn('if [[ "${IALOCAL_SELF_UPDATE:-0}" == "1" ]]; then', catalog_block)
        self.assertIn("catálogo e metadados dos modelos existentes serão preservados", catalog_block)

        download_start = installer.index("# Prepare optional model-download tooling")
        download_end = installer.index('OLLAMA_AGENT_ENV=""', download_start)
        download_block = installer[download_start:download_end]
        self.assertIn('if [[ "${IALOCAL_SELF_UPDATE:-0}" != "1" ]]; then', download_block)
        self.assertIn("ambiente de download de modelos preservado", download_block)

    def test_status_defaults_to_idle(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(self_update.read_status(Path(temp))["status"], "idle")


if __name__ == "__main__":
    unittest.main()
