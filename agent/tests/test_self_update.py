import datetime as dt
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import self_update


INSTALLED_SHA = "a" * 40
LATEST_SHA = "b" * 40
AGENT_VERSION = "0.31.10"


def package_manifest(version: str = AGENT_VERSION, modules: list[str] | None = None) -> dict:
    package_modules = list(modules or ["self_update.py", "llama_cpp_runtime.py", "environment_provisioner.py"])
    if "environment_provisioner.py" not in package_modules:
        package_modules.insert(1, "environment_provisioner.py")
    return {
        "schema_version": 1,
        "agent_version": version,
        "agent_python_modules": [name for name in package_modules if "/" not in name],
        "agent_python_package_modules": package_modules,
        "agent_support_files": ["configure-gpu-power-permissions.sh"],
    }


class SelfUpdateTests(unittest.TestCase):
    def _write_marker(self, root: Path, commit: str, version: str = AGENT_VERSION) -> None:
        agent_root = root / "Agents" / "ialocal-agent"
        state = agent_root / "state"
        app = agent_root / "app"
        state.mkdir(parents=True, exist_ok=True)
        app.mkdir(parents=True, exist_ok=True)
        (state / "source_commit").write_text(commit + "\n", encoding="ascii")
        (app / "ialocal_agent.py").write_text(f'VERSION = "{version}"\n', encoding="utf-8")
        (app / "environment-manifest.json").write_text(
            json.dumps(package_manifest(version)), encoding="utf-8"
        )

    @staticmethod
    def _compare_payload(*filenames: str) -> bytes:
        return json.dumps({
            "status": "ahead",
            "files": [{"filename": name, "status": "modified"} for name in filenames],
        }).encode("utf-8")

    def test_package_manifest_paths_accept_nested_python_packages(self):
        manifest = package_manifest(modules=[
            "self_update.py",
            "backend/__init__.py",
            "backend/chat/__init__.py",
            "backend/chat/service.py",
        ])
        paths = self_update._manifest_agent_package_paths(manifest)
        self.assertIn("agent/backend/chat/service.py", paths)
        self.assertIn("agent/backend/__init__.py", paths)

    def test_package_manifest_paths_reject_nested_modules_without_initializers(self):
        manifest = package_manifest(modules=["self_update.py", "backend/chat/service.py"])
        with self.assertRaisesRegex(RuntimeError, "package_initializer_missing"):
            self_update._manifest_agent_package_paths(manifest)

    def test_legacy_manifest_module_list_is_flat_while_package_list_can_be_nested(self):
        manifest = package_manifest(modules=[
            "self_update.py",
            "environment_provisioner.py",
            "backend/__init__.py",
            "backend/api/__init__.py",
            "backend/api/routes/__init__.py",
            "backend/api/routes/system.py",
        ])
        legacy = manifest["agent_python_modules"]
        self.assertEqual(legacy, ["self_update.py", "environment_provisioner.py"])
        self.assertTrue(all(self_update._LEGACY_MODULE_NAME_RE.fullmatch(name) for name in legacy))
        self.assertIn("backend/api/routes/system.py", manifest["agent_python_package_modules"])
        self.assertIn(
            "agent/backend/api/routes/system.py",
            self_update._manifest_agent_package_paths(manifest),
        )

    def test_old_nested_manifest_without_package_field_remains_supported(self):
        manifest = package_manifest(modules=[
            "self_update.py",
            "backend/__init__.py",
            "backend/api/__init__.py",
            "backend/api/routes/__init__.py",
            "backend/api/routes/system.py",
        ])
        manifest["agent_python_modules"] = manifest["agent_python_package_modules"]
        del manifest["agent_python_package_modules"]
        paths = self_update._manifest_agent_package_paths(manifest)
        self.assertIn("agent/backend/api/routes/system.py", paths)

    def test_installer_manifest_parser_supports_dual_and_previous_schemas(self):
        agent_root = Path(__file__).resolve().parents[1]
        installer_source = (agent_root / "install.sh").read_text(encoding="utf-8")
        manifest = json.loads((agent_root / "environment-manifest.json").read_text(encoding="utf-8"))
        start_marker = """python3 - "$STAGING_DIR/environment-manifest.json" "$EXPECTED_AGENT_VERSION" > "$MODULE_LIST" <<'PY'"""
        start = installer_source.index(start_marker)
        start = installer_source.index("\\n", start) + 1
        end = installer_source.index("\\nPY\\n", start)
        validator_source = installer_source[start:end]

        candidates = [json.loads(json.dumps(manifest))]
        previous_schema = json.loads(json.dumps(manifest))
        previous_schema["agent_python_modules"] = previous_schema["agent_python_package_modules"]
        del previous_schema["agent_python_package_modules"]
        candidates.append(previous_schema)

        for candidate in candidates:
            with tempfile.TemporaryDirectory() as temporary:
                manifest_path = Path(temporary) / "environment-manifest.json"
                manifest_path.write_text(json.dumps(candidate), encoding="utf-8")
                result = subprocess.run(
                    [sys.executable, "-c", validator_source, str(manifest_path), candidate["agent_version"]],
                    capture_output=True,
                    text=True,
                    check=False,
                )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("backend/api/routes/system.py", result.stdout.splitlines())

        invalid_legacy = json.loads(json.dumps(manifest))
        invalid_legacy["agent_python_modules"].append("backend/api/routes/system.py")
        with tempfile.TemporaryDirectory() as temporary:
            manifest_path = Path(temporary) / "environment-manifest.json"
            manifest_path.write_text(json.dumps(invalid_legacy), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-c", validator_source, str(manifest_path), invalid_legacy["agent_version"]],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertNotEqual(result.returncode, 0)

    def test_check_reports_update_when_no_commit_marker_exists(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit", return_value=LATEST_SHA
        ), mock.patch.object(self_update, "latest_agent_manifest", return_value=package_manifest()):
            result = self_update.check_update(Path(temp), AGENT_VERSION)
        self.assertTrue(result["update_available"])
        self.assertIsNone(result["installed_commit"])
        self.assertEqual(result["latest_agent_version"], AGENT_VERSION)
        self.assertIn("automatic_updates", result)

    def test_check_ignores_website_only_commits_when_agent_version_matches(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit", return_value=LATEST_SHA
        ), mock.patch.object(
            self_update, "latest_agent_manifest", return_value=package_manifest()
        ), mock.patch.object(
            self_update, "_request",
            return_value=self._compare_payload("pages/models.html", "assets/app.js", "docs/README.md"),
        ):
            root = Path(temp)
            self._write_marker(root, INSTALLED_SHA)
            result = self_update.check_update(root, AGENT_VERSION)
        self.assertFalse(result["update_available"])
        self.assertEqual(result["changed_agent_files"], [])
        self.assertNotEqual(result["installed_commit"], result["latest_commit"])

    def test_check_detects_agent_code_change_even_when_version_matches(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit", return_value=LATEST_SHA
        ), mock.patch.object(
            self_update, "latest_agent_manifest", return_value=package_manifest()
        ), mock.patch.object(
            self_update, "_request", return_value=self._compare_payload("agent/llama_cpp_runtime.py")
        ):
            root = Path(temp)
            self._write_marker(root, INSTALLED_SHA)
            result = self_update.check_update(root, AGENT_VERSION)
        self.assertTrue(result["update_available"])
        self.assertEqual(result["changed_agent_files"], ["agent/llama_cpp_runtime.py"])

    def test_check_detects_new_manifest_module(self):
        latest = package_manifest(modules=["self_update.py", "llama_cpp_runtime.py", "new_runtime.py"])
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit", return_value=LATEST_SHA
        ), mock.patch.object(
            self_update, "latest_agent_manifest", return_value=latest
        ), mock.patch.object(
            self_update, "_request", return_value=self._compare_payload("agent/new_runtime.py")
        ):
            root = Path(temp)
            self._write_marker(root, INSTALLED_SHA)
            result = self_update.check_update(root, AGENT_VERSION)
        self.assertTrue(result["update_available"])
        self.assertEqual(result["changed_agent_files"], ["agent/new_runtime.py"])

    def test_check_reports_agent_patch_release_when_installed_version_is_older(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit", return_value=LATEST_SHA
        ), mock.patch.object(
            self_update, "latest_agent_manifest", return_value=package_manifest("0.31.11")
        ):
            root = Path(temp)
            self._write_marker(root, INSTALLED_SHA, AGENT_VERSION)
            result = self_update.check_update(root, AGENT_VERSION)
        self.assertTrue(result["update_available"])
        self.assertEqual(result["installed_version"], AGENT_VERSION)
        self.assertEqual(result["latest_agent_version"], "0.31.11")

    def test_package_compare_fails_closed_when_github_omits_file_list(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "_request", return_value=b'{"status":"ahead"}'
        ):
            root = Path(temp)
            self._write_marker(root, INSTALLED_SHA)
            with self.assertRaisesRegex(RuntimeError, "github_compare_files_missing"):
                self_update.changed_agent_package_files(
                    root, INSTALLED_SHA, LATEST_SHA, package_manifest()
                )

    def test_package_compare_fails_closed_at_github_file_limit(self):
        payload = json.dumps({"files": [{"filename": "docs/file-" + str(i)} for i in range(300)]}).encode()
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "_request", return_value=payload
        ):
            root = Path(temp)
            self._write_marker(root, INSTALLED_SHA)
            with self.assertRaisesRegex(RuntimeError, "github_compare_file_limit_reached"):
                self_update.changed_agent_package_files(
                    root, INSTALLED_SHA, LATEST_SHA, package_manifest()
                )

    def test_schedule_rejects_invalid_sha_before_network_or_process(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit"
        ) as latest:
            with self.assertRaises(ValueError):
                self_update.schedule_update(Path(temp), "main; rm -rf /")
            latest.assert_not_called()

    def test_schedule_rejects_stale_sha(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit", return_value=LATEST_SHA
        ):
            with self.assertRaisesRegex(RuntimeError, "github_main_moved"):
                self_update.schedule_update(Path(temp), "c" * 40)

    def test_automatic_check_does_not_bootstrap_untracked_installation(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_commit"
        ) as latest, mock.patch.object(
            self_update, "latest_agent_manifest"
        ) as latest_manifest, mock.patch.object(self_update, "schedule_update") as schedule:
            result = self_update.automatic_check(Path(temp))
        self.assertEqual(result["status"], "bootstrap_required")
        latest.assert_not_called()
        latest_manifest.assert_not_called()
        schedule.assert_not_called()

    def test_automatic_check_does_not_reinstall_for_website_only_commit(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_agent_manifest", return_value=package_manifest()
        ), mock.patch.object(
            self_update, "latest_commit", return_value=LATEST_SHA
        ), mock.patch.object(
            self_update, "changed_agent_package_files", return_value=[]
        ), mock.patch.object(self_update, "schedule_update") as schedule:
            root = Path(temp)
            self._write_marker(root, INSTALLED_SHA)
            result = self_update.automatic_check(root)
            stored = self_update.read_status(root)
        self.assertEqual(result["status"], "up_to_date")
        self.assertEqual(result["commit"], INSTALLED_SHA)
        self.assertEqual(result["latest_commit"], LATEST_SHA)
        self.assertEqual(stored["commit"], INSTALLED_SHA)
        self.assertEqual(stored["latest_commit"], LATEST_SHA)
        schedule.assert_not_called()

    def test_automatic_check_schedules_agent_code_change_without_version_bump(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_agent_manifest", return_value=package_manifest()
        ), mock.patch.object(
            self_update, "latest_commit", return_value=LATEST_SHA
        ), mock.patch.object(
            self_update, "changed_agent_package_files",
            return_value=["agent/llama_cpp_runtime.py"],
        ), mock.patch.object(
            self_update, "schedule_update", return_value={
                "status": "scheduled", "commit": LATEST_SHA, "unit": "ialocal-self-update-bbbbbbbb"
            }
        ) as schedule:
            root = Path(temp)
            self._write_marker(root, INSTALLED_SHA)
            result = self_update.automatic_check(root)
        self.assertEqual(result["status"], "scheduled")
        self.assertTrue(result["automatic"])
        self.assertEqual(result["changed_agent_files"], ["agent/llama_cpp_runtime.py"])
        schedule.assert_called_once_with(root, LATEST_SHA)

    def test_automatic_check_schedules_new_agent_version(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_agent_manifest", return_value=package_manifest("0.31.11")
        ), mock.patch.object(
            self_update, "latest_commit", return_value=LATEST_SHA
        ), mock.patch.object(
            self_update, "schedule_update", return_value={
                "status": "scheduled", "commit": LATEST_SHA, "unit": "ialocal-self-update-bbbbbbbb"
            }
        ) as schedule:
            root = Path(temp)
            self._write_marker(root, INSTALLED_SHA)
            result = self_update.automatic_check(root)
        self.assertEqual(result["status"], "scheduled")
        self.assertEqual(result["version"], "0.31.11")
        schedule.assert_called_once_with(root, LATEST_SHA)

    def test_automatic_check_does_not_duplicate_recent_scheduled_update(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            self_update, "latest_agent_manifest", return_value=package_manifest("0.31.11")
        ), mock.patch.object(
            self_update, "latest_commit", return_value=LATEST_SHA
        ), mock.patch.object(self_update, "schedule_update") as schedule:
            root = Path(temp)
            self._write_marker(root, INSTALLED_SHA)
            self_update._write_status(
                root, "scheduled", commit=LATEST_SHA,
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
