from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import ollama_runtime_tuning as tuning


class VulkanDetectionTests(unittest.TestCase):
    def test_detects_radv_and_gates_nogttspill_at_mesa_25_2(self):
        result = SimpleNamespace(
            returncode=0,
            stdout=(
                "deviceName = AMD Radeon RX 5700 XT\n"
                "driverName = radv\n"
                "driverInfo = Mesa 25.2.1\n"
                "driverID = DRIVER_ID_MESA_RADV\n"
            ),
        )
        with mock.patch.object(tuning.shutil, "which", return_value="/usr/bin/vulkaninfo"):
            detected = tuning.detect_vulkan(runner=lambda *_args, **_kwargs: result)
        self.assertTrue(detected["available"])
        self.assertTrue(detected["radv"])
        self.assertEqual(detected["mesa_version"], "25.2")
        self.assertTrue(detected["nogttspill_supported"])

    def test_detects_radv_on_second_vulkan_device_and_uses_its_mesa_version(self):
        result = SimpleNamespace(
            returncode=0,
            stdout=(
                "GPU0:\n"
                "  deviceName = Intel UHD Graphics\n"
                "  driverName = intel\n"
                "  driverInfo = Mesa 26.0.0\n"
                "  driverID = DRIVER_ID_INTEL_OPEN_SOURCE_MESA\n"
                "GPU1:\n"
                "  deviceName = AMD Radeon RX 5700 XT\n"
                "  driverName = radv\n"
                "  driverInfo = Mesa 25.2.1\n"
                "  driverID = DRIVER_ID_MESA_RADV\n"
            ),
        )
        with mock.patch.object(tuning.shutil, "which", return_value="/usr/bin/vulkaninfo"):
            detected = tuning.detect_vulkan(runner=lambda *_args, **_kwargs: result)
        self.assertTrue(detected["available"])
        self.assertTrue(detected["radv"])
        self.assertEqual(detected["driver_name"], "radv")
        self.assertEqual(detected["mesa_version"], "25.2")
        self.assertTrue(detected["nogttspill_supported"])
        self.assertEqual(detected["devices"], ["Intel UHD Graphics", "AMD Radeon RX 5700 XT"])

    def test_old_mesa_does_not_enable_nogttspill(self):
        result = SimpleNamespace(
            returncode=0,
            stdout=(
                "deviceName = AMD Radeon RX 5700 XT\n"
                "driverName = radv\n"
                "driverInfo = Mesa 25.1.9\n"
                "driverID = DRIVER_ID_MESA_RADV\n"
            ),
        )
        with mock.patch.object(tuning.shutil, "which", return_value="/usr/bin/vulkaninfo"):
            detected = tuning.detect_vulkan(runner=lambda *_args, **_kwargs: result)
        self.assertTrue(detected["available"])
        self.assertFalse(detected["nogttspill_supported"])

    def test_software_vulkan_is_not_accepted_as_a_gpu(self):
        result = SimpleNamespace(
            returncode=0,
            stdout="deviceName = llvmpipe (LLVM 19.0.0)\ndriverName = llvmpipe\n",
        )
        with mock.patch.object(tuning.shutil, "which", return_value="/usr/bin/vulkaninfo"):
            detected = tuning.detect_vulkan(runner=lambda *_args, **_kwargs: result)
        self.assertFalse(detected["available"])
        self.assertFalse(detected["radv"])

    def test_missing_vulkaninfo_returns_explicit_unavailable_state(self):
        with mock.patch.object(tuning.shutil, "which", return_value=None):
            detected = tuning.detect_vulkan()
        self.assertEqual(detected["reason"], "vulkaninfo_missing")
        self.assertFalse(detected["available"])


class OllamaProfileTests(unittest.TestCase):
    def test_profile_pairs_q8_kv_with_flash_attention_and_single_runner(self):
        profile = tuning.recommend_environment({"available": False, "radv": False})
        self.assertEqual(profile["OLLAMA_FLASH_ATTENTION"], "1")
        self.assertEqual(profile["OLLAMA_KV_CACHE_TYPE"], "q8_0")
        self.assertEqual(profile["OLLAMA_NUM_PARALLEL"], "1")
        self.assertEqual(profile["OLLAMA_MAX_LOADED_MODELS"], "1")
        self.assertEqual(profile["OLLAMA_GPU_OVERHEAD"], str(512 * 1024 * 1024))
        self.assertNotIn("OLLAMA_VULKAN", profile)
        self.assertNotIn("RADV_PERFTEST", profile)

    def test_advanced_profile_options_are_bounded_and_validated(self):
        self.assertEqual(
            tuning.validate_profile_options(),
            {"kv_cache_type": "q8_0", "num_parallel": 1, "gpu_overhead_mib": 512},
        )
        self.assertEqual(
            tuning.validate_profile_options({
                "kv_cache_type": "q4_0",
                "num_parallel": 2,
                "gpu_overhead_mib": 768,
            }),
            {"kv_cache_type": "q4_0", "num_parallel": 2, "gpu_overhead_mib": 768},
        )
        invalid = [
            {"unknown": True},
            {"kv_cache_type": "q5_0"},
            {"num_parallel": True},
            {"num_parallel": 3},
            {"gpu_overhead_mib": 512.0},
            {"gpu_overhead_mib": 128},
        ]
        for options in invalid:
            with self.subTest(options=options):
                with self.assertRaises(ValueError):
                    tuning.validate_profile_options(options)

    def test_advanced_profile_options_change_only_the_selected_ollama_variables(self):
        profile = tuning.recommend_environment(
            {"available": True, "radv": True, "nogttspill_supported": False},
            {"RADV_PERFTEST": "wave32"},
            {"kv_cache_type": "f16", "num_parallel": 2, "gpu_overhead_mib": 768},
        )
        self.assertEqual(profile["OLLAMA_KV_CACHE_TYPE"], "f16")
        self.assertEqual(profile["OLLAMA_NUM_PARALLEL"], "2")
        self.assertEqual(profile["OLLAMA_GPU_OVERHEAD"], str(768 * 1024 * 1024))
        self.assertEqual(profile["OLLAMA_FLASH_ATTENTION"], "1")
        self.assertEqual(profile["OLLAMA_MAX_LOADED_MODELS"], "1")
        self.assertEqual(profile["RADV_PERFTEST"], "wave32")

    def test_profile_preserves_existing_radv_flags_and_adds_only_gated_flag(self):
        profile = tuning.recommend_environment(
            {"available": True, "radv": True, "nogttspill_supported": True},
            {"RADV_PERFTEST": "wave32,nircache"},
        )
        self.assertEqual(profile["OLLAMA_VULKAN"], "1")
        self.assertEqual(profile["RADV_PERFTEST"], "wave32,nircache,nogttspill")

    def test_profile_does_not_add_nogttspill_when_driver_is_not_eligible(self):
        profile = tuning.recommend_environment(
            {"available": True, "radv": True, "nogttspill_supported": False},
            {"RADV_PERFTEST": "wave32"},
        )
        self.assertEqual(profile["RADV_PERFTEST"], "wave32")

    def test_dropin_rejects_unknown_keys_and_unsafe_values(self):
        with self.assertRaisesRegex(ValueError, "ollama_profile_environment_invalid"):
            tuning.render_dropin({"OLLAMA_CONTEXT_LENGTH": "8192"})
        with self.assertRaisesRegex(ValueError, "ollama_profile_environment_value_invalid"):
            tuning.render_dropin({"OLLAMA_FLASH_ATTENTION": "1\nExecStart=/bin/false"})

    def test_dropin_has_ownership_marker_and_quoted_environment(self):
        rendered = tuning.render_dropin({
            "OLLAMA_FLASH_ATTENTION": "1",
            "OLLAMA_KV_CACHE_TYPE": "q8_0",
        })
        self.assertTrue(rendered.startswith(tuning.DROPIN_MARKER))
        self.assertIn('Environment="OLLAMA_FLASH_ATTENTION=1"', rendered)
        self.assertIn('Environment="OLLAMA_KV_CACHE_TYPE=q8_0"', rendered)


class OllamaProcessEnvironmentTests(unittest.TestCase):
    def test_reads_only_allowlisted_environment_from_ollama_serve(self):
        with tempfile.TemporaryDirectory() as temporary:
            process = Path(temporary) / "1234"
            process.mkdir()
            (process / "cmdline").write_bytes(b"/usr/bin/ollama\x00serve\x00")
            (process / "environ").write_bytes(
                b"OLLAMA_KV_CACHE_TYPE=q8_0\x00RADV_PERFTEST=nogttspill\x00LLAMA_ARG_FIT_TARGET=512\x00SECRET_TOKEN=never\x00"
            )
            found = tuning.read_server_environment(temporary)
        self.assertTrue(found["running"])
        self.assertTrue(found["readable"])
        self.assertEqual(found["pid"], 1234)
        self.assertEqual(found["environment"]["OLLAMA_KV_CACHE_TYPE"], "q8_0")
        self.assertEqual(found["environment"]["LLAMA_ARG_FIT_TARGET"], "512")
        self.assertNotIn("SECRET_TOKEN", found["environment"])

    def test_ignores_unrelated_processes(self):
        with tempfile.TemporaryDirectory() as temporary:
            process = Path(temporary) / "1234"
            process.mkdir()
            (process / "cmdline").write_bytes(b"/usr/bin/python\x00server.py\x00")
            (process / "environ").write_bytes(b"OLLAMA_KV_CACHE_TYPE=q8_0\x00")
            found = tuning.read_server_environment(temporary)
        self.assertFalse(found["running"])


class OllamaServiceDropinTests(unittest.TestCase):
    @staticmethod
    def _runner(*, fail_restart=False, fail_reload=False, active=True):
        calls = []

        def run(command, **_kwargs):
            calls.append(list(command))
            if command[2:4] == ["show", "ollama.service"]:
                active_state = "active" if active else "inactive"
                return SimpleNamespace(
                    returncode=0,
                    stdout=f"LoadState=loaded\\nActiveState={active_state}\\n",
                    stderr="",
                )
            if command[2:3] == ["daemon-reload"] and fail_reload:
                return SimpleNamespace(returncode=1, stdout="", stderr="reload failed")
            if command[2:4] == ["restart", "ollama.service"] and fail_restart:
                return SimpleNamespace(returncode=1, stdout="", stderr="failed")
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        return run, calls

    @staticmethod
    def _fake_proc(root: Path):
        process = root / "5678"
        process.mkdir()
        (process / "cmdline").write_bytes(b"/usr/bin/ollama\x00serve\x00")
        (process / "environ").write_bytes(b"RADV_PERFTEST=wave32\x00")
        return root

    def test_apply_writes_only_managed_dropin_and_restarts_user_unit(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            proc = Path(temporary) / "proc"
            proc.mkdir()
            self._fake_proc(proc)
            runner, calls = self._runner()
            result = tuning.apply_user_profile(
                home=home, proc_root=proc, runner=runner,
                vulkan_snapshot={
                    "available": True, "radv": True,
                    "nogttspill_supported": True, "devices": ["AMD Radeon RX 5700 XT"],
                },
            )
            path = home / ".config/systemd/user/ollama.service.d" / tuning.DROPIN_NAME
            self.assertTrue(path.is_file())
            content = path.read_text(encoding="utf-8")
            self.assertTrue(content.startswith(tuning.DROPIN_MARKER))
            self.assertIn("OLLAMA_KV_CACHE_TYPE=q8_0", content)
            self.assertIn("RADV_PERFTEST=wave32,nogttspill", content)
            self.assertTrue(result["applied"])
            self.assertTrue(result["restarted"])
            self.assertTrue(any(command[2:4] == ["restart", "ollama.service"] for command in calls))

    def test_apply_refuses_to_mutate_while_external_ollama_process_is_running(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            proc = Path(temporary) / "proc"
            proc.mkdir()
            self._fake_proc(proc)
            runner, _calls = self._runner(active=False)
            with self.assertRaisesRegex(RuntimeError, "ollama_external_process_active"):
                tuning.apply_user_profile(
                    home=home, proc_root=proc, runner=runner,
                    vulkan_snapshot={"available": False, "radv": False},
                )
            path = home / ".config/systemd/user/ollama.service.d" / tuning.DROPIN_NAME
            self.assertFalse(path.exists())

    def test_apply_writes_validated_advanced_profile_options(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            proc = Path(temporary) / "proc"
            proc.mkdir()
            self._fake_proc(proc)
            runner, _calls = self._runner()
            result = tuning.apply_user_profile(
                home=home, proc_root=proc, runner=runner,
                vulkan_snapshot={"available": False, "radv": False},
                profile_options={
                    "kv_cache_type": "q4_0",
                    "num_parallel": 2,
                    "gpu_overhead_mib": 768,
                },
            )
            path = home / ".config/systemd/user/ollama.service.d" / tuning.DROPIN_NAME
            content = path.read_text(encoding="utf-8")
            self.assertIn("OLLAMA_KV_CACHE_TYPE=q4_0", content)
            self.assertIn("OLLAMA_NUM_PARALLEL=2", content)
            self.assertIn(f"OLLAMA_GPU_OVERHEAD={768 * 1024 * 1024}", content)
            self.assertEqual(result["options"]["kv_cache_type"], "q4_0")
            self.assertEqual(result["options"]["num_parallel"], 2)

    def test_apply_refuses_to_overwrite_unmanaged_dropin(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            target = home / ".config/systemd/user/ollama.service.d" / tuning.DROPIN_NAME
            target.parent.mkdir(parents=True)
            target.write_text("[Service]\nEnvironment=USER_VALUE=1\n", encoding="utf-8")
            runner, _calls = self._runner()
            with self.assertRaisesRegex(RuntimeError, "ollama_profile_dropin_conflict"):
                tuning.apply_user_profile(home=home, runner=runner, vulkan_snapshot={})
            self.assertEqual(target.read_text(encoding="utf-8"), "[Service]\nEnvironment=USER_VALUE=1\n")

    def test_apply_rolls_back_dropin_if_restart_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            path = home / ".config/systemd/user/ollama.service.d" / tuning.DROPIN_NAME
            path.parent.mkdir(parents=True)
            original = tuning.DROPIN_MARKER + "\n[Service]\nEnvironment=OLLAMA_FLASH_ATTENTION=0\n"
            path.write_text(original, encoding="utf-8")
            runner, _calls = self._runner(fail_restart=True)
            with self.assertRaisesRegex(RuntimeError, "ollama_profile_restart_failed"):
                tuning.apply_user_profile(home=home, runner=runner, vulkan_snapshot={})
            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_restore_removes_only_owned_profile(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            path = home / ".config/systemd/user/ollama.service.d" / tuning.DROPIN_NAME
            path.parent.mkdir(parents=True)
            path.write_text(tuning.render_dropin({"OLLAMA_FLASH_ATTENTION": "1"}), encoding="utf-8")
            runner, calls = self._runner()
            result = tuning.restore_user_profile(home=home, runner=runner)
            self.assertTrue(result["restored"])
            self.assertTrue(result["removed"])
            self.assertTrue(result["restarted"])
            self.assertFalse(path.exists())
            self.assertTrue(any(command[2:4] == ["restart", "ollama.service"] for command in calls))

    def test_restore_rolls_back_dropin_when_daemon_reload_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            path = home / ".config/systemd/user/ollama.service.d" / tuning.DROPIN_NAME
            path.parent.mkdir(parents=True)
            original = tuning.render_dropin({"OLLAMA_FLASH_ATTENTION": "1"})
            path.write_text(original, encoding="utf-8")
            runner, _calls = self._runner(fail_reload=True)
            with self.assertRaisesRegex(RuntimeError, "ollama_profile_daemon_reload_failed"):
                tuning.restore_user_profile(home=home, runner=runner)
            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_restore_rolls_back_dropin_when_service_restart_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            path = home / ".config/systemd/user/ollama.service.d" / tuning.DROPIN_NAME
            path.parent.mkdir(parents=True)
            original = tuning.render_dropin({"OLLAMA_FLASH_ATTENTION": "1"})
            path.write_text(original, encoding="utf-8")
            runner, _calls = self._runner(fail_restart=True)
            with self.assertRaisesRegex(RuntimeError, "ollama_profile_restart_failed"):
                tuning.restore_user_profile(home=home, runner=runner)
            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_restore_refuses_unmanaged_dropin(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            path = home / ".config/systemd/user/ollama.service.d" / tuning.DROPIN_NAME
            path.parent.mkdir(parents=True)
            path.write_text("[Service]\n", encoding="utf-8")
            runner, _calls = self._runner()
            with self.assertRaisesRegex(RuntimeError, "ollama_profile_dropin_conflict"):
                tuning.restore_user_profile(home=home, runner=runner)
            self.assertTrue(path.exists())


if __name__ == "__main__":
    unittest.main()
