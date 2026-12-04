import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import comfyui_runtime


class ComfyUIRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.home = Path(self.temporary.name)
        self.ai_root = self.home / "AI"
        self.ai_root.mkdir()
        self.root = self.ai_root / "Executors" / "ComfyUI"
        (self.root / "comfy").mkdir(parents=True)
        (self.root / "main.py").write_text("# ComfyUI entry point\n", encoding="utf-8")
        (self.root / "comfy" / "cli_args.py").write_text(
            '\n'.join(
                'parser.add_argument("' + flag + '")'
                for flag in (
                    "--listen", "--port", "--extra-model-paths-config",
                    "--disable-auto-launch",
                )
            ),
            encoding="utf-8",
        )
        python = self.root / ".venv" / "bin" / "python"
        python.parent.mkdir(parents=True)
        python.write_text("#!/bin/sh\n", encoding="utf-8")
        python.chmod(0o755)
        self.environ = {
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / ".config"),
            "XDG_DATA_HOME": str(self.home / ".local" / "share"),
            "IALOCAL_AI_ROOT": str(self.ai_root),
        }
        self.manager = comfyui_runtime.ComfyUIRuntimeManager(environ=self.environ)

    def tearDown(self):
        self.temporary.cleanup()

    def discovery(self):
        return {
            "found": True, "root": self.root,
            "python": self.root / ".venv" / "bin" / "python",
            "python_ready": True, "torch_version": "2.7.1",
            "supports_listen": True, "supports_port": True,
            "supports_extra_model_paths": True, "reason": "",
        }

    def test_discovers_comfyui_under_ialocal_workspace(self):
        with mock.patch.object(comfyui_runtime, "_probe_torch", return_value=(True, "2.7.1")):
            result = self.manager.discover()
        self.assertTrue(result["found"])
        self.assertTrue(result["python_ready"])
        self.assertEqual(result["root"], self.root.resolve())
        self.assertTrue(result["supports_extra_model_paths"])

    def test_configured_relative_root_is_not_accepted(self):
        manager = comfyui_runtime.ComfyUIRuntimeManager(
            environ={**self.environ, "IALOCAL_COMFYUI_ROOT": "ComfyUI"}
        )
        self.assertFalse(manager.discover()["found"])

    def test_discovery_reports_missing_installation_without_side_effects(self):
        manager = comfyui_runtime.ComfyUIRuntimeManager(
            ai_root=self.home / "empty-ai",
            environ={"HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / ".config")},
        )
        result = manager.discover()
        self.assertFalse(result["found"])
        self.assertEqual(result["reason"], "comfyui_installation_not_found")
        self.assertFalse(manager.unit_path.exists())

    def test_discovery_reports_missing_torch_in_selected_python(self):
        with mock.patch.object(comfyui_runtime, "_probe_torch", return_value=(False, "")):
            result = self.manager.discover()
        self.assertTrue(result["found"])
        self.assertFalse(result["python_ready"])
        self.assertEqual(result["reason"], "comfyui_python_torch_missing")

    def test_service_exec_uses_loopback_and_shared_model_config_without_copying(self):
        config = self.manager.managed_models_config
        config.parent.mkdir(parents=True)
        config.write_text("# generated paths\n", encoding="utf-8")
        values = self.manager._unit_values(self.discovery())
        self.assertEqual(values[2:6], ["--listen", "127.0.0.1", "--port", "8188"])
        self.assertIn("--disable-auto-launch", values)
        self.assertEqual(values[-2:], ["--extra-model-paths-config", str(config)])
        self.assertFalse(any("0.0.0.0" in value for value in values))

    def test_systemd_argument_quoting_escapes_percent_quotes_and_backslashes(self):
        value = 'folder with spaces/"percent"%/model'
        quoted = comfyui_runtime._systemd_quote(value)
        self.assertTrue(quoted.startswith('"') and quoted.endswith('"'))
        self.assertIn("%%", quoted)
        self.assertIn('\\"', quoted)
        with self.assertRaisesRegex(ValueError, "comfyui_invalid_service_argument"):
            comfyui_runtime._systemd_quote("bad\nvalue")

    def test_unit_is_written_atomically_with_private_permissions(self):
        with mock.patch.object(self.manager, "_unit_values", return_value=[
            str(self.root / ".venv" / "bin" / "python"), str(self.root / "main.py"),
            "--listen", "127.0.0.1", "--port", "8188",
        ]):
            self.manager._write_unit(self.discovery())
        self.assertTrue(self.manager._unit_owned())
        self.assertEqual(self.manager.unit_path.stat().st_mode & 0o777, 0o600)
        text = self.manager.unit_path.read_text(encoding="utf-8")
        self.assertIn(comfyui_runtime.UNIT_MARKER, text)
        self.assertIn('--listen', text)
        self.assertIn('127.0.0.1', text)
        self.assertIn("Restart=on-failure", text)
        self.assertFalse(any(item.name.startswith(".ialocal-comfyui-") for item in self.manager.service_dir.iterdir()))

    def test_existing_unmanaged_user_unit_is_never_overwritten(self):
        self.manager.service_dir.mkdir(parents=True)
        original = "[Service]\nExecStart=/usr/bin/custom\n"
        self.manager.unit_path.write_text(original, encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "comfyui_service_unit_conflict"):
            self.manager._write_unit(self.discovery())
        self.assertEqual(self.manager.unit_path.read_text(encoding="utf-8"), original)

    def test_symlinked_user_unit_is_never_overwritten(self):
        self.manager.service_dir.mkdir(parents=True)
        outside = self.home / "unmanaged.service"
        outside.write_text("custom", encoding="utf-8")
        self.manager.unit_path.symlink_to(outside)
        with self.assertRaisesRegex(RuntimeError, "comfyui_service_unit_conflict"):
            self.manager._write_unit(self.discovery())
        self.assertEqual(outside.read_text(encoding="utf-8"), "custom")

    def test_broken_symlink_unit_is_treated_as_conflict(self):
        self.manager.service_dir.mkdir(parents=True)
        self.manager.unit_path.symlink_to(self.home / "missing-target.service")
        self.assertTrue(self.manager._unit_conflict())
        with self.assertRaisesRegex(RuntimeError, "comfyui_service_unit_conflict"):
            self.manager._write_unit(self.discovery())

    def test_service_directory_outside_home_is_rejected(self):
        manager = comfyui_runtime.ComfyUIRuntimeManager(
            environ={
                **self.environ,
                "IALOCAL_SYSTEMD_USER_DIR": str(self.home.parent / "external" / "systemd" / "user"),
            }
        )
        with self.assertRaisesRegex(RuntimeError, "comfyui_systemd_user_dir_invalid"):
            manager._validate_service_dir()

    def test_start_installs_enables_and_starts_only_after_validation(self):
        commands = []

        def systemctl(*args, **_kwargs):
            commands.append(args)
            return subprocess.CompletedProcess(args, 0, "", "")

        with mock.patch.object(comfyui_runtime.image_generation.ImageGenerationManager, "status",
                               return_value={"available": False, "backend": "ComfyUI"}), \
             mock.patch.object(self.manager, "discover", return_value=self.discovery()), \
             mock.patch.object(self.manager, "_systemd_available", return_value=True), \
             mock.patch.object(self.manager, "_systemctl", side_effect=systemctl), \
             mock.patch.object(self.manager, "_write_unit") as write_unit, \
             mock.patch.object(self.manager, "status", return_value={"state": "starting", "managed": True}):
            result = self.manager.start()
        self.assertEqual(result["state"], "starting")
        write_unit.assert_called_once()
        self.assertEqual(commands, [
            ("daemon-reload",),
            ("enable", comfyui_runtime.UNIT_NAME),
            ("start", comfyui_runtime.UNIT_NAME),
        ])

    def test_running_external_backend_is_registered_for_future_logins_without_duplicate_start(self):
        commands = []

        def systemctl(*args, **_kwargs):
            commands.append(args)
            return subprocess.CompletedProcess(args, 0, "", "")

        with mock.patch.object(comfyui_runtime.image_generation.ImageGenerationManager, "status",
                               return_value={"available": True, "backend": "ComfyUI"}),              mock.patch.object(self.manager, "discover", return_value=self.discovery()),              mock.patch.object(self.manager, "_systemd_available", return_value=True),              mock.patch.object(self.manager, "_systemctl", side_effect=systemctl),              mock.patch.object(self.manager, "_write_unit") as write_unit,              mock.patch.object(self.manager, "status", return_value={
                 "state": "running_external", "available": True, "managed": True,
                 "autostart_enabled": True,
             }):
            result = self.manager.start()
        self.assertTrue(result["available"])
        self.assertTrue(result["autostart_enabled"])
        write_unit.assert_called_once()
        self.assertEqual(commands, [
            ("daemon-reload",),
            ("enable", comfyui_runtime.UNIT_NAME),
        ])
        self.assertNotIn(("start", comfyui_runtime.UNIT_NAME), commands)

    def test_start_refuses_when_torch_is_missing_without_writing_unit(self):
        discovery = {**self.discovery(), "python_ready": False, "reason": "comfyui_python_torch_missing"}
        with mock.patch.object(comfyui_runtime.image_generation.ImageGenerationManager, "status",
                               return_value={"available": False, "backend": "ComfyUI"}), \
             mock.patch.object(self.manager, "discover", return_value=discovery), \
             mock.patch.object(self.manager, "_write_unit") as write_unit:
            with self.assertRaisesRegex(RuntimeError, "comfyui_python_torch_missing"):
                self.manager.start()
        write_unit.assert_not_called()

    def test_start_does_not_create_second_instance_when_backend_is_already_running(self):
        with mock.patch.object(comfyui_runtime.image_generation.ImageGenerationManager, "status",
                               return_value={"available": True, "backend": "ComfyUI"}), \
             mock.patch.object(self.manager, "status", return_value={"state": "running_external"}) as status, \
             mock.patch.object(self.manager, "_write_unit") as write_unit:
            result = self.manager.start()
        status.assert_called_once()
        write_unit.assert_not_called()
        self.assertEqual(result["state"], "running_external")

    def test_stop_and_restart_require_an_ialocal_owned_unit(self):
        with mock.patch.object(self.manager, "_systemd_available", return_value=True), \
             mock.patch.object(self.manager, "_systemctl") as systemctl:
            with self.assertRaisesRegex(RuntimeError, "comfyui_service_not_managed"):
                self.manager.stop()
            with self.assertRaisesRegex(RuntimeError, "comfyui_service_not_managed"):
                self.manager.restart()
        systemctl.assert_not_called()

    def test_status_distinguishes_missing_installation_from_stopped_service(self):
        with mock.patch.object(comfyui_runtime.image_generation.ImageGenerationManager, "status",
                               return_value={"available": False, "backend": "ComfyUI"}), \
             mock.patch.object(self.manager, "discover", return_value={
                 "found": False, "python_ready": False, "reason": "comfyui_installation_not_found",
             }), \
             mock.patch.object(self.manager, "_systemd_available", return_value=True):
            result = self.manager.status()
        self.assertEqual(result["state"], "not_found")
        self.assertFalse(result["can_start"])
        self.assertEqual(result["reason"], "comfyui_installation_not_found")


if __name__ == "__main__":
    unittest.main()
