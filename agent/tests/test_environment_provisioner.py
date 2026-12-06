import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import environment_provisioner as provisioner


class EnvironmentManifestTests(unittest.TestCase):
    def test_checked_in_manifest_is_valid_and_covers_agent_runtime_imports(self):
        manifest = provisioner.load_manifest()
        agent_source = (Path(__file__).resolve().parents[1] / "ialocal_agent.py").read_text(encoding="utf-8")
        version_line = next((line for line in agent_source.splitlines() if line.startswith("VERSION = ")), "")
        self.assertTrue(version_line)
        self.assertEqual(manifest["agent_version"], version_line.split('"')[1])
        self.assertEqual(manifest["manifest_version"], "1.0.8")
        self.assertIn("environment_provisioner.py", manifest["agent_python_modules"])
        self.assertIn("image_model_compatibility.py", manifest["agent_python_modules"])
        self.assertIn("artifact_editing.py", manifest["agent_python_modules"])
        vulkaninfo = next(item for item in manifest["checks"] if item["id"] == "vulkaninfo")
        self.assertEqual(vulkaninfo["probe"], "command_exists")
        self.assertNotIn("args", vulkaninfo)
        report = provisioner.validate_package(Path(__file__).resolve().parents[1])
        self.assertTrue(report["valid"])
        self.assertGreaterEqual(report["python_modules_checked"], 20)
        self.assertIn("configure-gpu-power-permissions.sh", report["files"])

    def test_manifest_rejects_path_traversal_and_duplicate_modules(self):
        manifest = provisioner.load_manifest()
        invalid = dict(manifest)
        invalid["agent_python_modules"] = list(manifest["agent_python_modules"]) + ["../escape.py"]
        with self.assertRaisesRegex(provisioner.ManifestError, "module_path_invalid"):
            provisioner.validate_manifest(invalid)

        invalid = dict(manifest)
        invalid["agent_python_modules"] = list(manifest["agent_python_modules"]) + [manifest["agent_python_modules"][0]]
        with self.assertRaisesRegex(provisioner.ManifestError, "modules_duplicate"):
            provisioner.validate_manifest(invalid)

    def test_manifest_rejects_unhashable_entries_and_unsafe_package_names(self):
        manifest = provisioner.load_manifest()
        invalid = dict(manifest)
        invalid["agent_python_modules"] = list(manifest["agent_python_modules"]) + [{}]
        with self.assertRaisesRegex(provisioner.ManifestError, "modules_invalid"):
            provisioner.validate_manifest(invalid)

        invalid = json.loads(json.dumps(manifest))
        invalid["package_sets"]["arch"]["packages"]["development"] = ["cmake; touch /tmp/unsafe"]
        with self.assertRaisesRegex(provisioner.ManifestError, "package_name_invalid"):
            provisioner.validate_manifest(invalid)

    def test_package_validation_rejects_agent_and_manifest_version_drift(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = provisioner.load_manifest()
            (root / provisioner.MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")
            (root / "ialocal_agent.py").write_text('import dependency_manager\nVERSION = "0.28.0"\n', encoding="utf-8")
            (root / "environment_provisioner.py").write_text("# provisioner\n", encoding="utf-8")
            for filename in manifest["agent_python_modules"]:
                (root / filename).write_text("# valid python\n", encoding="utf-8")
            for filename in manifest["agent_support_files"]:
                (root / filename).write_text("#!/usr/bin/env bash\n", encoding="utf-8")
            with self.assertRaisesRegex(provisioner.ManifestError, "agent_version_mismatch"):
                provisioner.validate_package(root, expected_agent_version="0.29.1")

    def test_package_validation_requires_every_manifest_module(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = provisioner.load_manifest()
            (root / provisioner.MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")
            (root / "ialocal_agent.py").write_text('import dependency_manager\nVERSION = "0.30.0"\n', encoding="utf-8")
            (root / "environment_provisioner.py").write_text("# provisioner\n", encoding="utf-8")
            for filename in manifest["agent_python_modules"]:
                if filename != "dependency_manager.py":
                    (root / filename).write_text("# valid python\n", encoding="utf-8")
            for filename in manifest["agent_support_files"]:
                (root / filename).write_text("#!/usr/bin/env bash\n", encoding="utf-8")
            with self.assertRaisesRegex(provisioner.ManifestError, "module_missing:dependency_manager.py"):
                provisioner.validate_package(root)


class ToolchainProbeTests(unittest.TestCase):
    def test_command_exists_probe_detects_vulkaninfo_without_running_unsupported_flags(self):
        with tempfile.TemporaryDirectory() as temporary:
            bin_dir = Path(temporary) / "bin"
            bin_dir.mkdir()
            vulkaninfo = bin_dir / "vulkaninfo"
            vulkaninfo.write_text("#!/bin/sh\nprintf 'vulkaninfo usage: --summary\\n'\n", encoding="utf-8")
            vulkaninfo.chmod(0o755)
            spec = {
                "id": "vulkaninfo", "label": "Vulkaninfo", "group": "vulkan",
                "probe": "command_exists", "commands": ["vulkaninfo"], "required": False,
            }
            with mock.patch.object(provisioner.subprocess, "run", side_effect=AssertionError("must not execute vulkaninfo")):
                result = provisioner._probe_check(spec, environ={"PATH": str(bin_dir), "HOME": temporary})
        self.assertEqual(result["state"], "ready")
        self.assertTrue(result["command"].endswith("/vulkaninfo"))
        self.assertIn("Executável localizado", result["detail"])

    def test_command_probe_detects_unsupported_node_version(self):
        with tempfile.TemporaryDirectory() as temporary:
            bin_dir = Path(temporary) / "bin"
            bin_dir.mkdir()
            node = bin_dir / "node"
            node.write_text("#!/bin/sh\nprintf 'v16.19.0\\n'\n", encoding="utf-8")
            node.chmod(0o755)
            spec = {
                "id": "node", "label": "Node.js", "group": "development",
                "probe": "command", "commands": ["node"], "args": ["--version"],
                "version_regex": r"v?([0-9]+(?:\.[0-9]+){1,2})",
                "min_version": "18.0", "required": False,
            }
            result = provisioner._probe_check(spec, environ={"PATH": str(bin_dir), "HOME": temporary})
        self.assertEqual(result["state"], "unsupported_version")
        self.assertEqual(result["version"], "16.19.0")

    def test_curl_probe_rejects_versions_without_proto_support(self):
        with tempfile.TemporaryDirectory() as temporary:
            bin_dir = Path(temporary) / "bin"
            bin_dir.mkdir()
            curl = bin_dir / "curl"
            curl.write_text("#!/bin/sh\nprintf 'curl 7.19.0\\n'\n", encoding="utf-8")
            curl.chmod(0o755)
            spec = {
                "id": "curl", "label": "curl", "group": "foundation",
                "probe": "command", "commands": ["curl"], "args": ["--version"],
                "version_regex": r"curl\s+([0-9]+(?:\.[0-9]+){1,2})",
                "min_version": "7.20.0", "required": True,
            }
            result = provisioner._probe_check(spec, environ={"PATH": str(bin_dir), "HOME": temporary})
        self.assertEqual(result["state"], "unsupported_version")
        self.assertEqual(result["version"], "7.19.0")

    def test_command_probe_reports_missing_optional_tool_without_crashing(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = provisioner._probe_check({
                "id": "cmake", "label": "CMake", "group": "development",
                "probe": "command", "commands": ["cmake"], "args": ["--version"],
                "min_version": "3.16", "required": False,
            }, environ={"PATH": temporary, "HOME": temporary})
        self.assertEqual(result["state"], "missing")
        self.assertFalse(result["required"])

    def test_pkg_config_module_probe_does_not_spawn_package_installation(self):
        spec = {
            "id": "vulkan-pkg-config", "label": "pkg-config Vulkan", "group": "vulkan",
            "probe": "pkg_config_module", "module": "vulkan", "required": False,
        }
        with mock.patch.object(provisioner, "_command_result", return_value={
            "state": "ready", "command": "/usr/bin/pkg-config", "version": "1.8.1", "detail": ""
        }) as command:
            result = provisioner._probe_check(spec, environ={})
        self.assertEqual(result["state"], "ready")
        command.assert_called_once()

    def test_vulkan_gpu_probe_rejects_software_and_accepts_physical_gpu(self):
        spec = {
            "id": "vulkan-gpu", "label": "GPU Vulkan", "group": "vulkan",
            "probe": "vulkan_gpu", "command": "vulkaninfo", "args": ["--summary"],
            "required": False,
        }
        software = {
            "state": "ready", "command": "/usr/bin/vulkaninfo", "version": "",
            "detail": "deviceName = llvmpipe (LLVM 20.1.0)\n",
        }
        with mock.patch.object(provisioner, "_command_result", return_value=software):
            result = provisioner._probe_check(spec, environ={})
        self.assertEqual(result["state"], "missing")
        self.assertEqual(result["devices"], [])

        physical = {
            "state": "ready", "command": "/usr/bin/vulkaninfo", "version": "",
            "detail": "deviceName = llvmpipe (LLVM 20.1.0)\ndeviceName = AMD Radeon RX 5700 XT (RADV NAVI10)\n",
        }
        with mock.patch.object(provisioner, "_command_result", return_value=physical):
            result = provisioner._probe_check(spec, environ={})
        self.assertEqual(result["state"], "ready")
        self.assertEqual(result["devices"], ["AMD Radeon RX 5700 XT (RADV NAVI10)"])

    def test_report_separates_required_base_from_optional_toolchains(self):
        manifest = provisioner.load_manifest()
        with mock.patch.object(provisioner, "_probe_check", side_effect=lambda spec, **_: {
            "id": spec["id"], "label": spec["label"], "group": spec["group"],
            "required": spec["required"], "state": "ready" if spec["required"] else "missing",
            "version": "", "detail": "test", "command": "",
        }), mock.patch.object(provisioner, "_executor_status", return_value=[]):
            report = provisioner.inspect_environment(
                "/tmp/ialocal-test", environ={"HOME": "/tmp", "PATH": ""},
                manifest_path=Path(__file__).resolve().parents[1] / provisioner.MANIFEST_NAME,
                agent_version=manifest["agent_version"], include_executors=True,
            )
        self.assertEqual(report["status"], "ready")
        self.assertEqual(report["summary"]["required_checks"], report["summary"]["required_ready"])
        development = next(item for item in report["groups"] if item["id"] == "development")
        self.assertEqual(development["state"], "partial")
        self.assertTrue(any(item["state"] == "missing" for item in development["checks"]))

    def test_systemd_user_probe_receives_only_validated_user_bus_environment(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            runtime = root / "runtime"
            runtime.mkdir(mode=0o700)
            runtime.chmod(0o700)
            bus_path = runtime / "bus"
            bus = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            bus.bind(str(bus_path))
            try:
                bin_dir = root / "bin"
                bin_dir.mkdir()
                systemctl = bin_dir / "systemctl"
                systemctl.write_text(
                    "#!/bin/sh\n"
                    "case \"$DBUS_SESSION_BUS_ADDRESS\" in\n"
                    "  \"unix:path=$XDG_RUNTIME_DIR/bus\")\n"
                    "    test -S \"$XDG_RUNTIME_DIR/bus\" || exit 9\n"
                    "    printf 'SESSION_SECRET=must-not-leak\\n'\n"
                    "    exit 0\n"
                    "    ;;\n"
                    "esac\n"
                    "exit 9\n",
                    encoding="utf-8",
                )
                systemctl.chmod(0o755)
                spec = {
                    "id": "systemd-user", "label": "systemd do usuário", "group": "foundation",
                    "probe": "command", "commands": ["systemctl"], "args": ["--user", "show-environment"],
                    "required": True, "redact_output": True, "systemd_user_bus": True,
                    "success_detail": "Gerenciador systemd do usuário respondeu.",
                    "error_detail": "Gerenciador systemd do usuário não respondeu.",
                }
                result = provisioner._probe_check(spec, environ={
                    "PATH": str(bin_dir),
                    "HOME": temporary,
                    "XDG_RUNTIME_DIR": str(runtime),
                    "DBUS_SESSION_BUS_ADDRESS": "unix:path=/tmp/attacker-bus",
                })
            finally:
                bus.close()
        self.assertEqual(result["state"], "ready")
        self.assertEqual(result["detail"], "Gerenciador systemd do usuário respondeu.")
        self.assertNotIn("must-not-leak", result["detail"])

    def test_systemd_user_bus_environment_rejects_unowned_or_non_private_runtime_dirs(self):
        with tempfile.TemporaryDirectory() as temporary:
            runtime = Path(temporary) / "runtime"
            runtime.mkdir(mode=0o755)
            runtime.chmod(0o755)
            bus_path = runtime / "bus"
            bus = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            bus.bind(str(bus_path))
            try:
                result = provisioner._systemd_user_bus_environment({
                    "XDG_RUNTIME_DIR": str(runtime),
                })
            finally:
                bus.close()
        self.assertEqual(result, {})

    def test_systemd_user_bus_environment_rejects_relative_runtime_dir(self):
        self.assertEqual(
            provisioner._systemd_user_bus_environment({"XDG_RUNTIME_DIR": "relative/runtime"}),
            {},
        )

    def test_systemd_probe_redacts_session_environment_output(self):
        spec = {
            "id": "systemd-user", "label": "systemd do usuário", "group": "foundation",
            "probe": "command", "commands": ["systemctl"], "args": ["--user", "show-environment"],
            "required": True, "redact_output": True, "systemd_user_bus": True,
            "success_detail": "Gerenciador systemd do usuário respondeu.",
            "error_detail": "Gerenciador systemd do usuário não respondeu.",
        }
        with mock.patch.object(provisioner, "_command_result", return_value={
            "state": "ready", "command": "/usr/bin/systemctl", "version": "",
            "detail": "AWS_SECRET_ACCESS_KEY=do-not-leak",
        }):
            result = provisioner._probe_check(spec, environ={})
        self.assertEqual(result["state"], "ready")
        self.assertNotIn("do-not-leak", result["detail"])
        self.assertEqual(result["detail"], "Gerenciador systemd do usuário respondeu.")

    def test_comfyui_rejects_relative_configured_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = provisioner._detect_comfyui(
                Path(temporary), Path(temporary),
                {"HOME": temporary, "IALOCAL_COMFYUI_ROOT": "relative/comfyui"},
            )
        self.assertEqual(result["state"], "configuration_invalid")
        self.assertIn("absoluto", result["detail"])

    def test_local_probe_refuses_http_redirects(self):
        handler = provisioner._NoRedirectHandler()
        request = __import__("urllib.request", fromlist=["Request"]).Request("http://127.0.0.1:11434/api/tags")
        self.assertIsNone(handler.redirect_request(
            request, None, 302, "Found", {}, "https://example.invalid/"
        ))

    def test_recommendations_are_manual_and_use_detected_package_manager(self):
        manifest = provisioner.load_manifest()
        report = provisioner._recommendations(
            manifest,
            {"foundation": "ready", "development": "partial", "vulkan": "partial", "voice-native": "ready"},
            {"ID": "arch", "PRETTY_NAME": "Arch Linux"},
        )
        commands = {item["group"]: item["command"] for item in report}
        self.assertIn("sudo pacman -S --needed", commands["development"])
        self.assertIn("sudo pacman -S --needed", commands["vulkan"])
        self.assertNotIn("voice-native", commands)
        self.assertTrue(all(item["execution"] == "manual_user_approval_required" for item in report))


if __name__ == "__main__":
    unittest.main()
, agent_source, re.M)
        self.assertIsNotNone(match)
        self.assertEqual(manifest["agent_version"], match.group(1))
        self.assertEqual(manifest["manifest_version"], "1.0.8")
        self.assertIn("environment_provisioner.py", manifest["agent_python_modules"])
        self.assertIn("image_model_compatibility.py", manifest["agent_python_modules"])
        self.assertIn("artifact_editing.py", manifest["agent_python_modules"])
        vulkaninfo = next(item for item in manifest["checks"] if item["id"] == "vulkaninfo")
        self.assertEqual(vulkaninfo["probe"], "command_exists")
        self.assertNotIn("args", vulkaninfo)
        report = provisioner.validate_package(Path(__file__).resolve().parents[1])
        self.assertTrue(report["valid"])
        self.assertGreaterEqual(report["python_modules_checked"], 20)
        self.assertIn("configure-gpu-power-permissions.sh", report["files"])

    def test_manifest_rejects_path_traversal_and_duplicate_modules(self):
        manifest = provisioner.load_manifest()
        invalid = dict(manifest)
        invalid["agent_python_modules"] = list(manifest["agent_python_modules"]) + ["../escape.py"]
        with self.assertRaisesRegex(provisioner.ManifestError, "module_path_invalid"):
            provisioner.validate_manifest(invalid)

        invalid = dict(manifest)
        invalid["agent_python_modules"] = list(manifest["agent_python_modules"]) + [manifest["agent_python_modules"][0]]
        with self.assertRaisesRegex(provisioner.ManifestError, "modules_duplicate"):
            provisioner.validate_manifest(invalid)

    def test_manifest_rejects_unhashable_entries_and_unsafe_package_names(self):
        manifest = provisioner.load_manifest()
        invalid = dict(manifest)
        invalid["agent_python_modules"] = list(manifest["agent_python_modules"]) + [{}]
        with self.assertRaisesRegex(provisioner.ManifestError, "modules_invalid"):
            provisioner.validate_manifest(invalid)

        invalid = json.loads(json.dumps(manifest))
        invalid["package_sets"]["arch"]["packages"]["development"] = ["cmake; touch /tmp/unsafe"]
        with self.assertRaisesRegex(provisioner.ManifestError, "package_name_invalid"):
            provisioner.validate_manifest(invalid)

    def test_package_validation_rejects_agent_and_manifest_version_drift(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = provisioner.load_manifest()
            (root / provisioner.MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")
            (root / "ialocal_agent.py").write_text('import dependency_manager\nVERSION = "0.28.0"\n', encoding="utf-8")
            (root / "environment_provisioner.py").write_text("# provisioner\n", encoding="utf-8")
            for filename in manifest["agent_python_modules"]:
                (root / filename).write_text("# valid python\n", encoding="utf-8")
            for filename in manifest["agent_support_files"]:
                (root / filename).write_text("#!/usr/bin/env bash\n", encoding="utf-8")
            with self.assertRaisesRegex(provisioner.ManifestError, "agent_version_mismatch"):
                provisioner.validate_package(root, expected_agent_version="0.29.1")

    def test_package_validation_requires_every_manifest_module(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = provisioner.load_manifest()
            (root / provisioner.MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")
            (root / "ialocal_agent.py").write_text('import dependency_manager\nVERSION = "0.30.0"\n', encoding="utf-8")
            (root / "environment_provisioner.py").write_text("# provisioner\n", encoding="utf-8")
            for filename in manifest["agent_python_modules"]:
                if filename != "dependency_manager.py":
                    (root / filename).write_text("# valid python\n", encoding="utf-8")
            for filename in manifest["agent_support_files"]:
                (root / filename).write_text("#!/usr/bin/env bash\n", encoding="utf-8")
            with self.assertRaisesRegex(provisioner.ManifestError, "module_missing:dependency_manager.py"):
                provisioner.validate_package(root)


class ToolchainProbeTests(unittest.TestCase):
    def test_command_exists_probe_detects_vulkaninfo_without_running_unsupported_flags(self):
        with tempfile.TemporaryDirectory() as temporary:
            bin_dir = Path(temporary) / "bin"
            bin_dir.mkdir()
            vulkaninfo = bin_dir / "vulkaninfo"
            vulkaninfo.write_text("#!/bin/sh\nprintf 'vulkaninfo usage: --summary\\n'\n", encoding="utf-8")
            vulkaninfo.chmod(0o755)
            spec = {
                "id": "vulkaninfo", "label": "Vulkaninfo", "group": "vulkan",
                "probe": "command_exists", "commands": ["vulkaninfo"], "required": False,
            }
            with mock.patch.object(provisioner.subprocess, "run", side_effect=AssertionError("must not execute vulkaninfo")):
                result = provisioner._probe_check(spec, environ={"PATH": str(bin_dir), "HOME": temporary})
        self.assertEqual(result["state"], "ready")
        self.assertTrue(result["command"].endswith("/vulkaninfo"))
        self.assertIn("Executável localizado", result["detail"])

    def test_command_probe_detects_unsupported_node_version(self):
        with tempfile.TemporaryDirectory() as temporary:
            bin_dir = Path(temporary) / "bin"
            bin_dir.mkdir()
            node = bin_dir / "node"
            node.write_text("#!/bin/sh\nprintf 'v16.19.0\\n'\n", encoding="utf-8")
            node.chmod(0o755)
            spec = {
                "id": "node", "label": "Node.js", "group": "development",
                "probe": "command", "commands": ["node"], "args": ["--version"],
                "version_regex": r"v?([0-9]+(?:\.[0-9]+){1,2})",
                "min_version": "18.0", "required": False,
            }
            result = provisioner._probe_check(spec, environ={"PATH": str(bin_dir), "HOME": temporary})
        self.assertEqual(result["state"], "unsupported_version")
        self.assertEqual(result["version"], "16.19.0")

    def test_curl_probe_rejects_versions_without_proto_support(self):
        with tempfile.TemporaryDirectory() as temporary:
            bin_dir = Path(temporary) / "bin"
            bin_dir.mkdir()
            curl = bin_dir / "curl"
            curl.write_text("#!/bin/sh\nprintf 'curl 7.19.0\\n'\n", encoding="utf-8")
            curl.chmod(0o755)
            spec = {
                "id": "curl", "label": "curl", "group": "foundation",
                "probe": "command", "commands": ["curl"], "args": ["--version"],
                "version_regex": r"curl\s+([0-9]+(?:\.[0-9]+){1,2})",
                "min_version": "7.20.0", "required": True,
            }
            result = provisioner._probe_check(spec, environ={"PATH": str(bin_dir), "HOME": temporary})
        self.assertEqual(result["state"], "unsupported_version")
        self.assertEqual(result["version"], "7.19.0")

    def test_command_probe_reports_missing_optional_tool_without_crashing(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = provisioner._probe_check({
                "id": "cmake", "label": "CMake", "group": "development",
                "probe": "command", "commands": ["cmake"], "args": ["--version"],
                "min_version": "3.16", "required": False,
            }, environ={"PATH": temporary, "HOME": temporary})
        self.assertEqual(result["state"], "missing")
        self.assertFalse(result["required"])

    def test_pkg_config_module_probe_does_not_spawn_package_installation(self):
        spec = {
            "id": "vulkan-pkg-config", "label": "pkg-config Vulkan", "group": "vulkan",
            "probe": "pkg_config_module", "module": "vulkan", "required": False,
        }
        with mock.patch.object(provisioner, "_command_result", return_value={
            "state": "ready", "command": "/usr/bin/pkg-config", "version": "1.8.1", "detail": ""
        }) as command:
            result = provisioner._probe_check(spec, environ={})
        self.assertEqual(result["state"], "ready")
        command.assert_called_once()

    def test_vulkan_gpu_probe_rejects_software_and_accepts_physical_gpu(self):
        spec = {
            "id": "vulkan-gpu", "label": "GPU Vulkan", "group": "vulkan",
            "probe": "vulkan_gpu", "command": "vulkaninfo", "args": ["--summary"],
            "required": False,
        }
        software = {
            "state": "ready", "command": "/usr/bin/vulkaninfo", "version": "",
            "detail": "deviceName = llvmpipe (LLVM 20.1.0)\n",
        }
        with mock.patch.object(provisioner, "_command_result", return_value=software):
            result = provisioner._probe_check(spec, environ={})
        self.assertEqual(result["state"], "missing")
        self.assertEqual(result["devices"], [])

        physical = {
            "state": "ready", "command": "/usr/bin/vulkaninfo", "version": "",
            "detail": "deviceName = llvmpipe (LLVM 20.1.0)\ndeviceName = AMD Radeon RX 5700 XT (RADV NAVI10)\n",
        }
        with mock.patch.object(provisioner, "_command_result", return_value=physical):
            result = provisioner._probe_check(spec, environ={})
        self.assertEqual(result["state"], "ready")
        self.assertEqual(result["devices"], ["AMD Radeon RX 5700 XT (RADV NAVI10)"])

    def test_report_separates_required_base_from_optional_toolchains(self):
        manifest = provisioner.load_manifest()
        with mock.patch.object(provisioner, "_probe_check", side_effect=lambda spec, **_: {
            "id": spec["id"], "label": spec["label"], "group": spec["group"],
            "required": spec["required"], "state": "ready" if spec["required"] else "missing",
            "version": "", "detail": "test", "command": "",
        }), mock.patch.object(provisioner, "_executor_status", return_value=[]):
            report = provisioner.inspect_environment(
                "/tmp/ialocal-test", environ={"HOME": "/tmp", "PATH": ""},
                manifest_path=Path(__file__).resolve().parents[1] / provisioner.MANIFEST_NAME,
                agent_version=manifest["agent_version"], include_executors=True,
            )
        self.assertEqual(report["status"], "ready")
        self.assertEqual(report["summary"]["required_checks"], report["summary"]["required_ready"])
        development = next(item for item in report["groups"] if item["id"] == "development")
        self.assertEqual(development["state"], "partial")
        self.assertTrue(any(item["state"] == "missing" for item in development["checks"]))

    def test_systemd_user_probe_receives_only_validated_user_bus_environment(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            runtime = root / "runtime"
            runtime.mkdir(mode=0o700)
            runtime.chmod(0o700)
            bus_path = runtime / "bus"
            bus = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            bus.bind(str(bus_path))
            try:
                bin_dir = root / "bin"
                bin_dir.mkdir()
                systemctl = bin_dir / "systemctl"
                systemctl.write_text(
                    "#!/bin/sh\n"
                    "case \"$DBUS_SESSION_BUS_ADDRESS\" in\n"
                    "  \"unix:path=$XDG_RUNTIME_DIR/bus\")\n"
                    "    test -S \"$XDG_RUNTIME_DIR/bus\" || exit 9\n"
                    "    printf 'SESSION_SECRET=must-not-leak\\n'\n"
                    "    exit 0\n"
                    "    ;;\n"
                    "esac\n"
                    "exit 9\n",
                    encoding="utf-8",
                )
                systemctl.chmod(0o755)
                spec = {
                    "id": "systemd-user", "label": "systemd do usuário", "group": "foundation",
                    "probe": "command", "commands": ["systemctl"], "args": ["--user", "show-environment"],
                    "required": True, "redact_output": True, "systemd_user_bus": True,
                    "success_detail": "Gerenciador systemd do usuário respondeu.",
                    "error_detail": "Gerenciador systemd do usuário não respondeu.",
                }
                result = provisioner._probe_check(spec, environ={
                    "PATH": str(bin_dir),
                    "HOME": temporary,
                    "XDG_RUNTIME_DIR": str(runtime),
                    "DBUS_SESSION_BUS_ADDRESS": "unix:path=/tmp/attacker-bus",
                })
            finally:
                bus.close()
        self.assertEqual(result["state"], "ready")
        self.assertEqual(result["detail"], "Gerenciador systemd do usuário respondeu.")
        self.assertNotIn("must-not-leak", result["detail"])

    def test_systemd_user_bus_environment_rejects_unowned_or_non_private_runtime_dirs(self):
        with tempfile.TemporaryDirectory() as temporary:
            runtime = Path(temporary) / "runtime"
            runtime.mkdir(mode=0o755)
            runtime.chmod(0o755)
            bus_path = runtime / "bus"
            bus = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            bus.bind(str(bus_path))
            try:
                result = provisioner._systemd_user_bus_environment({
                    "XDG_RUNTIME_DIR": str(runtime),
                })
            finally:
                bus.close()
        self.assertEqual(result, {})

    def test_systemd_user_bus_environment_rejects_relative_runtime_dir(self):
        self.assertEqual(
            provisioner._systemd_user_bus_environment({"XDG_RUNTIME_DIR": "relative/runtime"}),
            {},
        )

    def test_systemd_probe_redacts_session_environment_output(self):
        spec = {
            "id": "systemd-user", "label": "systemd do usuário", "group": "foundation",
            "probe": "command", "commands": ["systemctl"], "args": ["--user", "show-environment"],
            "required": True, "redact_output": True, "systemd_user_bus": True,
            "success_detail": "Gerenciador systemd do usuário respondeu.",
            "error_detail": "Gerenciador systemd do usuário não respondeu.",
        }
        with mock.patch.object(provisioner, "_command_result", return_value={
            "state": "ready", "command": "/usr/bin/systemctl", "version": "",
            "detail": "AWS_SECRET_ACCESS_KEY=do-not-leak",
        }):
            result = provisioner._probe_check(spec, environ={})
        self.assertEqual(result["state"], "ready")
        self.assertNotIn("do-not-leak", result["detail"])
        self.assertEqual(result["detail"], "Gerenciador systemd do usuário respondeu.")

    def test_comfyui_rejects_relative_configured_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = provisioner._detect_comfyui(
                Path(temporary), Path(temporary),
                {"HOME": temporary, "IALOCAL_COMFYUI_ROOT": "relative/comfyui"},
            )
        self.assertEqual(result["state"], "configuration_invalid")
        self.assertIn("absoluto", result["detail"])

    def test_local_probe_refuses_http_redirects(self):
        handler = provisioner._NoRedirectHandler()
        request = __import__("urllib.request", fromlist=["Request"]).Request("http://127.0.0.1:11434/api/tags")
        self.assertIsNone(handler.redirect_request(
            request, None, 302, "Found", {}, "https://example.invalid/"
        ))

    def test_recommendations_are_manual_and_use_detected_package_manager(self):
        manifest = provisioner.load_manifest()
        report = provisioner._recommendations(
            manifest,
            {"foundation": "ready", "development": "partial", "vulkan": "partial", "voice-native": "ready"},
            {"ID": "arch", "PRETTY_NAME": "Arch Linux"},
        )
        commands = {item["group"]: item["command"] for item in report}
        self.assertIn("sudo pacman -S --needed", commands["development"])
        self.assertIn("sudo pacman -S --needed", commands["vulkan"])
        self.assertNotIn("voice-native", commands)
        self.assertTrue(all(item["execution"] == "manual_user_approval_required" for item in report))


if __name__ == "__main__":
    unittest.main()
