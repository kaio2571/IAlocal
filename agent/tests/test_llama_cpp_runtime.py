import json
import os
import subprocess
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import llama_cpp_runtime as runtime


class LlamaCppRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.home = Path(self.temporary.name)
        self.ai_root = self.home / "AI"
        self.ai_root.mkdir()
        self.environ = {
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / ".config"),
            "IALOCAL_AI_ROOT": str(self.ai_root),
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        }
        self.manager = runtime.LlamaCppRuntimeManager(ai_root=self.ai_root, environ=self.environ)

    def tearDown(self):
        self.temporary.cleanup()

    def test_write_state_clears_stale_failure_on_new_attempt(self):
        self.manager._write_state(
            "failed", error="old_failure", diagnostic="old systemd diagnostic",
        )
        self.manager._write_state("queued", message="Retry queued")
        state = self.manager._read_state()
        self.assertEqual(state["status"], "queued")
        self.assertNotIn("error", state)
        self.assertNotIn("diagnostic", state)

    def test_new_failure_without_diagnostic_does_not_reuse_old_diagnostic(self):
        self.manager._write_state(
            "failed", error="old_failure", diagnostic="stale diagnostic",
        )
        self.manager._write_state("failed", error="new_failure")
        state = self.manager._read_state()
        self.assertEqual(state["error"], "new_failure")
        self.assertNotIn("diagnostic", state)

    def test_status_hides_old_failure_when_systemd_reports_build_active(self):
        self.manager.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.manager.state_path.write_text(json.dumps({
            "status": "failed",
            "error": "llama_build_start_failed",
            "diagnostic": "old systemd bad unit setting",
        }), encoding="utf-8")
        self.manager.build_prerequisites = lambda: {
            "ready": True, "backend": "cpu", "vulkan_devices": [],
            "checks": [], "missing": [], "generator": "Ninja",
        }
        self.manager._systemd_available = lambda: True
        self.manager._unit_owned = lambda path, _marker: path == self.manager.build_unit_path
        self.manager._unit_conflict = lambda *_args: False
        self.manager._systemd_state = lambda name: (
            "active" if name == runtime.BUILD_UNIT_NAME else "inactive"
        )
        self.manager._server_health = lambda: False
        self.manager._memory_snapshot = lambda: {
            "available_bytes": 2 * 1024 ** 3, "total_bytes": 8 * 1024 ** 3,
        }
        result = self.manager.status()
        self.assertTrue(result["build_active"])
        self.assertEqual(result["build_error"], "")
        self.assertEqual(result["build_diagnostic"], "")
        self.assertEqual(result["reason"], "")

    def test_systemd_quote_escapes_paths_and_rejects_controls(self):
        value = 'path with space/"value"%/model'
        quoted = runtime._systemd_quote(value)
        self.assertTrue(quoted.startswith('"') and quoted.endswith('"'))
        self.assertIn("%%", quoted)
        self.assertIn(chr(92) + chr(34), quoted)
        with self.assertRaisesRegex(ValueError, "llama_invalid_service_argument"):
            runtime._systemd_quote("bad" + chr(10) + "value")

    def test_systemd_path_keeps_spaces_without_quotes_and_escapes_specifiers(self):
        path = "/mnt/AI Workspace/Models 100% Ready"
        self.assertEqual(runtime._systemd_path(path), "/mnt/AI Workspace/Models 100%% Ready")
        self.assertFalse(runtime._systemd_path(path).startswith('"'))
        with self.assertRaisesRegex(ValueError, "llama_invalid_service_path"):
            runtime._systemd_path("relative/path")
        with self.assertRaisesRegex(ValueError, "llama_invalid_service_path"):
            runtime._systemd_path("/mnt/AI/../escape")
        with self.assertRaisesRegex(ValueError, "llama_invalid_service_path"):
            runtime._systemd_path("/mnt/AI/bad\npath")

    def test_executor_marker_migrates_only_the_known_previous_pin(self):
        manager = self.manager
        manager.executor_root.mkdir(parents=True, exist_ok=True)
        legacy = "1579b02545274244eb159d204218d8dfab37baf0"
        manager.marker_path.write_text(legacy + "\n", encoding="ascii")
        self.assertEqual(manager._read_executor_marker(), legacy)
        manager._write_executor_marker()
        self.assertEqual(manager._read_executor_marker(), runtime.UPSTREAM_COMMIT)
        manager.marker_path.write_text("unrecognized-pin\n", encoding="ascii")
        with self.assertRaisesRegex(RuntimeError, "llama_executor_marker_mismatch"):
            manager._read_executor_marker()

    def test_build_prerequisites_accept_cpu_fallback_without_vulkan(self):
        def check(name, args, timeout=5.0, max_output=4096, cwd=None):
            if name == "cmake":
                return True, "cmake version 3.28.0"
            return (name in {"git", "cc", "c++", "make"}, "tool present" if name in {"git", "cc", "c++", "make"} else "")
        with mock.patch.object(self.manager, "_check_command", side_effect=check), \
             mock.patch.object(self.manager, "_vulkan_snapshot", return_value={
                 "ready": False, "headers": False, "loader": False, "glslc": False,
                 "vulkaninfo": False, "spirv_headers": False, "devices": [],
             }), \
             mock.patch.object(runtime.shutil, "which", return_value=None):
            result = self.manager.build_prerequisites()
        self.assertTrue(result["ready"])
        self.assertEqual(result["backend"], "cpu")
        self.assertFalse(result["vulkan_ready"])

    def test_build_prerequisites_select_vulkan_only_for_physical_device_and_toolchain(self):
        with mock.patch.object(self.manager, "_check_command", return_value=(True, "cmake version 3.28.0")), \
             mock.patch.object(self.manager, "_vulkan_snapshot", return_value={
                 "ready": True, "headers": True, "loader": True, "glslc": True,
                 "vulkaninfo": True, "spirv_headers": True, "devices": ["AMD Radeon RX 5700 XT"],
             }):
            result = self.manager.build_prerequisites()
        self.assertTrue(result["ready"])
        self.assertEqual(result["backend"], "vulkan")
        self.assertEqual(result["vulkan_devices"], ["AMD Radeon RX 5700 XT"])

    def test_check_command_forwards_explicit_working_directory(self):
        probe = self.ai_root / "state" / "cmake-probe"
        completed = subprocess.CompletedProcess([], 0, stdout="ok", stderr="")
        with mock.patch.object(runtime.shutil, "which", return_value="/usr/bin/cmake"), \
             mock.patch.object(runtime.subprocess, "run", return_value=completed) as run:
            result = self.manager._check_command("cmake", ["--version"], cwd=probe)

        self.assertEqual(result, (True, "ok"))
        self.assertEqual(run.call_args.kwargs["cwd"], str(probe))

    def test_vulkan_snapshot_uses_private_writable_cwd_for_cmake_probe(self):
        observed_cmake_cwds = []

        def check(name, args, timeout=5.0, max_output=4096, cwd=None):
            if name == "cmake":
                observed_cmake_cwds.append(Path(cwd))
            if name == "vulkaninfo":
                return True, "deviceName = AMD Radeon RX 5700 XT"
            return True, "tool present"

        with mock.patch.object(runtime.Path, "is_file", return_value=True), \
             mock.patch.object(runtime.ctypes.util, "find_library", return_value="libvulkan.so"), \
             mock.patch.object(self.manager, "_check_command", side_effect=check):
            snapshot = self.manager._vulkan_snapshot()

        expected = self.manager.state_path.parent / "cmake-probe"
        self.assertEqual(observed_cmake_cwds, [expected])
        self.assertTrue(expected.is_dir())
        self.assertEqual(expected.stat().st_mode & 0o777, 0o700)
        self.assertTrue(snapshot["spirv_headers"])
        self.assertTrue(snapshot["ready"])

    def test_vulkan_snapshot_recognizes_radv_and_gates_nogttspill_by_mesa_version(self):
        for mesa_version, supported in (("25.1", False), ("25.2", True)):
            with self.subTest(mesa_version=mesa_version):
                def check(name, args, timeout=5.0, max_output=4096, cwd=None):
                    if name == "vulkaninfo":
                        return True, "\n".join([
                            "deviceName = AMD Radeon RX 5700 XT",
                            "driverID = DRIVER_ID_MESA_RADV",
                            "driverName = radv",
                            f"driverInfo = Mesa {mesa_version}.0.0",
                        ])
                    return True, "tool present"

                with mock.patch.object(runtime.Path, "is_file", return_value=True), \
                     mock.patch.object(runtime.ctypes.util, "find_library", return_value="libvulkan.so"), \
                     mock.patch.object(self.manager, "_check_command", side_effect=check):
                    snapshot = self.manager._vulkan_snapshot()

                self.assertTrue(snapshot["ready"])
                self.assertEqual(snapshot["driver_name"], "radv")
                self.assertEqual(snapshot["mesa_version"], mesa_version)
                self.assertTrue(snapshot["radv"])
                self.assertEqual(snapshot["radv_nogttspill_supported"], supported)

    def test_build_prerequisites_reject_software_vulkan_device(self):
        with mock.patch.object(self.manager, "_check_command", return_value=(True, "cmake version 3.28.0")), \
             mock.patch.object(self.manager, "_vulkan_snapshot", return_value={
                 "ready": False, "headers": True, "loader": True, "glslc": True,
                 "vulkaninfo": True, "spirv_headers": False, "devices": [],
             }):
            result = self.manager.build_prerequisites()
        self.assertTrue(result["ready"])
        self.assertEqual(result["backend"], "cpu")

    def test_qwen3next_loader_patch_marks_lazy_experts_and_stages_direct_io_in_cpu_memory(self):
        manager = self.manager
        manager.source_dir.mkdir(parents=True, exist_ok=True)
        source_path = manager.source_dir / "src" / "models" / "qwen3next.cpp"
        source_path.parent.mkdir(parents=True)
        original = chr(10).join([
            '        layer.ffn_gate_inp  = create_tensor(tn(LLM_TENSOR_FFN_GATE_INP,  "weight", il), { n_embd, n_expert }, flags);',
            '        layer.ffn_down_exps = create_tensor(tn(LLM_TENSOR_FFN_DOWN_EXPS, "weight", il), { n_ff_exp, n_embd, n_expert }, flags);',
            '        create_tensor_gate_up_exps(layer, il, n_embd, n_ff_exp, n_expert, flags);',
        ])
        baseline_text = "void load_block() {" + chr(10) + original + chr(10) + "}" + chr(10)
        source_path.write_text(baseline_text, encoding="utf-8")

        # This fixture follows the b13792 Direct-I/O upload sequence, including
        # host-tier writes before the device upload and event bookkeeping after it.
        moe_baseline = chr(10).join([
            "#elif defined(_WIN32)",
            "#define WIN32_LEAN_AND_MEAN",
            "    struct slot {",
            "        uint8_t            * data;",
            "        ggml_backend_event_t event; // recorded after the upload from the slot, nullptr if the device has no events",
            "        bool                 busy;",
            "    };",
            "    struct stage {",
            "        ggml_backend_buffer_ptr buf;",
            "        std::vector<slot> slots;",
            "        size_t next = 0; // slot of the next piece",
            "    };",
            "            stage & st = stages[backend];",
            "                st.slots.push_back({ base + i*slot_size, ggml_backend_event_new(dev), false });",
            "        }",
            "#ifdef _WIN32",
            "        for (const file & f : files) {",
            "                pieces[n_disp].buf = s.data;",
            "            const uint8_t * data = p.buf != nullptr && state[i] == 1 ? p.buf + p.skew : p.src;",
            "            if (p.host_dst != nullptr) {",
            "                memcpy(p.host_dst, data, p.n);",
            "            }",
            "            ggml_backend_tensor_set_async(backend, p.dst, data, p.dst_offs, p.n);",
            "            if (p.buf != nullptr && state[i] == 1) {",
            "                slot & s = st.slots[(st.next + i) % st.slots.size()];",
            "                if (s.event) {",
            "                    ggml_backend_event_record(s.event, backend);",
            "                }",
            "                s.busy = true;",
            "                bytes += p.n;",
            "            }",
        ]) + chr(10)
        moe_path = manager.source_dir / "src" / "llama-moe-cache.cpp"
        moe_path.write_text(moe_baseline, encoding="utf-8")

        def git_show(command, **kwargs):
            output = moe_baseline if command[-1].endswith("llama-moe-cache.cpp") else baseline_text
            return subprocess.CompletedProcess(command, 0, stdout=output, stderr="")

        with mock.patch.object(runtime.subprocess, "run", side_effect=git_show):
            first = manager._prepare_qwen3next_source_patch()
            second = manager._prepare_qwen3next_source_patch()

        patched = source_path.read_text(encoding="utf-8")
        patched_moe = moe_path.read_text(encoding="utf-8")
        self.assertEqual(first, second)
        self.assertEqual(first["version"], runtime.QWEN3NEXT_PATCH_VERSION)
        self.assertIn("const int expert_flags = flags | TENSOR_READ_LAZY;", patched)
        self.assertIn("n_ff_exp, n_embd, n_expert }, expert_flags", patched)
        self.assertIn("create_tensor_gate_up_exps(layer, il, n_embd, n_ff_exp, n_expert, expert_flags)", patched)
        self.assertIn("{ n_embd, n_expert }, flags)", patched)
        self.assertIn("#include <malloc.h>", patched_moe)
        self.assertIn("uint8_t            * dio_data;", patched_moe)
        self.assertIn("posix_memalign(&dio_base, dio_align, n_slots * slot_size)", patched_moe)
        self.assertIn("pieces[n_disp].buf = s.dio_data;", patched_moe)
        self.assertIn("memcpy(slot_used->data, data, p.n);", patched_moe)
        self.assertIn("data = slot_used->data;", patched_moe)
        self.assertIn("memcpy(p.host_dst, data, p.n);", patched_moe)
        self.assertIn("_aligned_free(st.dio_buf);", patched_moe)
        self.assertIn("free(st.dio_buf);", patched_moe)
        self.assertIn("slot * slot_used = nullptr;", patched_moe)
        self.assertIn("ggml_backend_event_record(slot_used->event, backend);", patched_moe)
        self.assertNotIn("slot & s = st.slots[(st.next + i) % st.slots.size()];", patched_moe)

        # An interrupted build may have applied an exact subset of the patch.
        partial_moe = moe_baseline.replace(
            "                pieces[n_disp].buf = s.data;",
            "                pieces[n_disp].buf = s.dio_data;",
            1,
        )
        source_path.write_text(baseline_text, encoding="utf-8")
        moe_path.write_text(partial_moe, encoding="utf-8")
        with mock.patch.object(runtime.subprocess, "run", side_effect=git_show):
            manager._prepare_qwen3next_source_patch()
        self.assertEqual(moe_path.read_text(encoding="utf-8"), patched_moe)
        self.assertEqual(source_path.read_text(encoding="utf-8"), patched)

        # Unknown local edits must not be absorbed or partially mutate either file.
        source_path.write_text(baseline_text, encoding="utf-8")
        moe_path.write_text(partial_moe + "// unrelated local change\\n", encoding="utf-8")
        with mock.patch.object(runtime.subprocess, "run", side_effect=git_show):
            with self.assertRaisesRegex(RuntimeError, "llama_moe_cache_source_patch_state_unknown"):
                manager._prepare_qwen3next_source_patch()
        self.assertEqual(source_path.read_text(encoding="utf-8"), baseline_text)
        self.assertIn("its experts are read through mmap\\n", patched_moe)

    def test_qwen3next_source_tree_accepts_only_the_two_expected_patch_files(self):
        expected = " M src/llama-moe-cache.cpp\n M src/models/qwen3next.cpp\n"
        patch_paths = "src/models/qwen3next.cpp;src/llama-moe-cache.cpp"
        self.assertTrue(runtime.LlamaCppRuntimeManager._patch_worktree_matches_expected(
            expected, patch_paths
        ))
        self.assertFalse(runtime.LlamaCppRuntimeManager._patch_worktree_matches_expected(
            expected + "?? unexpected.cpp\n", patch_paths
        ))
        self.assertFalse(runtime.LlamaCppRuntimeManager._patch_worktree_matches_expected(
            " M src/models/qwen3next.cpp\n", patch_paths
        ))
        self.assertFalse(runtime.LlamaCppRuntimeManager._patch_worktree_matches_expected(
            expected, "src/models/qwen3next.cpp;src/models/qwen3next.cpp"
        ))

    def test_qwen3next_loader_patch_rejects_unrecognized_upstream_source(self):
        manager = self.manager
        manager.source_dir.mkdir(parents=True, exist_ok=True)
        source_path = manager.source_dir / "src" / "models" / "qwen3next.cpp"
        source_path.parent.mkdir(parents=True)
        source_path.write_text("unexpected source", encoding="utf-8")
        completed = subprocess.CompletedProcess([], 0, stdout="baseline without expected anchor", stderr="")
        with mock.patch.object(runtime.subprocess, "run", return_value=completed):
            with self.assertRaisesRegex(RuntimeError, "llama_qwen3next_upstream_patch_anchor_mismatch"):
                manager._prepare_qwen3next_source_patch()

    def test_preflight_rejects_chroma_image_gguf(self):
        inspection = {
            "status": "metadata_inspected",
            "total_size_bytes": 5 * 1024 ** 3,
            "header": {"architecture": "flux", "name": "Chroma1-HD"},
        }
        with mock.patch.object(
            runtime.gguf_inspector, "inspect_gguf_sharded_model", return_value=inspection
        ):
            with self.assertRaisesRegex(RuntimeError, "llama_model_not_chat_compatible"):
                self.manager.preflight(
                    self.ai_root / "Models" / "Chroma1-HD.gguf",
                    [self.ai_root / "Models"],
                )

    def test_preflight_keeps_qwen_text_architecture_eligible_for_capacity_check(self):
        self.manager.build_prerequisites = lambda: {
            "ready": True, "backend": "cpu", "vulkan_ready": False,
            "missing": [], "checks": [],
        }
        self.manager._read_state = lambda: {"build_backend": "cpu"}
        inspection = {
            "status": "metadata_inspected",
            "total_size_bytes": 148 * 1024 ** 3,
            "header": {"architecture": "qwen3next", "name": "Qwen3-Coder-Next"},
        }
        with mock.patch.object(
            runtime.gguf_inspector, "inspect_gguf_sharded_model", return_value=inspection
        ), mock.patch.object(
            self.manager, "_capacity_preflight",
            side_effect=RuntimeError("llama_insufficient_system_memory"),
        ):
            with self.assertRaisesRegex(RuntimeError, "llama_insufficient_system_memory"):
                self.manager.preflight(
                    self.ai_root / "Models" / "Qwen3-Coder-Next-00001-of-00004.gguf",
                    [self.ai_root / "Models"],
                )

    def test_start_requires_qwen3next_loader_patch_before_creating_unit(self):
        model_root = self.ai_root / "Models"
        model_root.mkdir(exist_ok=True)
        model_path = model_root / "Qwen3-Coder-Next-00001-of-00004.gguf"
        model_path.write_bytes(b"GGUF-fixture")
        for binary in (self.manager.server_binary, self.manager.cli_binary):
            binary.parent.mkdir(parents=True, exist_ok=True)
            binary.write_text("#!/bin/sh" + chr(10), encoding="utf-8")
            binary.chmod(0o755)
        inspection = {
            "status": "metadata_inspected",
            "first_shard": model_path.name,
            "total_size_bytes": 148 * 1024 ** 3,
            "header": {
                "architecture": "qwen3next", "name": "Qwen3-Coder-Next",
                "block_count": 48, "expert_count": 512, "expert_used_count": 10,
            },
            "shards": [{"name": model_path.name, "size_bytes": model_path.stat().st_size}],
        }
        with (
            mock.patch.object(self.manager, "_read_executor_marker", return_value=runtime.UPSTREAM_COMMIT),
            mock.patch.object(self.manager, "_systemd_available", return_value=True),
            mock.patch.object(self.manager, "_unit_conflict", return_value=False),
            mock.patch.object(self.manager, "_systemd_state", return_value="inactive"),
            mock.patch.object(self.manager, "_server_health", return_value=False),
            mock.patch.object(runtime.gguf_inspector, "inspect_gguf_sharded_model", return_value=inspection),
            mock.patch.object(
                self.manager, "_capacity_preflight", return_value={
                    "execution_profile": "qwen3next_mmap_cpu_moe_demand_paged",
                    "runtime_memory_max_bytes": 3 * 1024 ** 3,
                }
            ),
            mock.patch.object(self.manager, "_systemctl") as systemctl,
        ):
            with self.assertRaisesRegex(RuntimeError, "llama_qwen3next_patch_rebuild_required"):
                self.manager.start(model_path, [model_root], context_size=2048, gpu_layers=0)
        systemctl.assert_not_called()
    def test_start_rejects_chroma_before_writing_or_starting_systemd_unit(self):
        model_root = self.ai_root / "Models"
        model_root.mkdir(exist_ok=True)
        image_path = model_root / "Downloads" / "Image" / "chroma1-hd-gguf-q4-ks" / "Chroma1-HD-Q4_K_S.gguf"
        image_path.parent.mkdir(parents=True)
        inspection = {
            "status": "metadata_inspected",
            "total_size_bytes": 5 * 1024 ** 3,
            "header": {"architecture": "flux", "name": "Chroma1-HD"},
        }
        for binary in (self.manager.server_binary, self.manager.cli_binary):
            binary.parent.mkdir(parents=True, exist_ok=True)
            binary.write_text("#!/bin/sh" + chr(10), encoding="utf-8")
            binary.chmod(0o755)
        with (
            mock.patch.object(self.manager, "_read_executor_marker", return_value=runtime.UPSTREAM_COMMIT),
            mock.patch.object(self.manager, "_systemd_available", return_value=True),
            mock.patch.object(self.manager, "_unit_conflict", return_value=False),
            mock.patch.object(self.manager, "_systemd_state", return_value="inactive"),
            mock.patch.object(self.manager, "_server_health", return_value=False),
            mock.patch.object(
                runtime.gguf_inspector, "inspect_gguf_sharded_model", return_value=inspection
            ),
            mock.patch.object(self.manager, "_systemctl") as systemctl,
        ):
            with self.assertRaisesRegex(RuntimeError, "llama_model_not_chat_compatible"):
                self.manager.start(image_path, [model_root])
        systemctl.assert_not_called()

    def test_qwen3next_preflight_uses_sparse_mmap_plan_and_reports_pressure(self):
        gib = 1024 ** 3
        inspection = {
            "status": "metadata_inspected",
            "total_size_bytes": int(148.51 * gib),
            "header": {
                "architecture": "qwen3next",
                "name": "Qwen3-Coder-Next-F16",
                "parameter_count": 80_000_000_000,
                "file_type_label": "MOSTLY_F16",
                "block_count": 48,
                "expert_count": 512,
                "expert_used_count": 10,
                "attention_head_count_kv": 2,
            },
        }
        with mock.patch.object(self.manager, "_memory_snapshot", return_value={
            "available_bytes": 3 * gib,
            "total_bytes": int(15.44 * gib),
            "swap_available_bytes": 4 * gib,
            "swap_total_bytes": 4 * gib,
        }), mock.patch.object(self.manager, "_vram_snapshot", return_value={
            "available": False, "available_bytes": 0
        }):
            result = self.manager._capacity_preflight(
                inspection, 2048, 0, {"vulkan_ready": False}
            )

        self.assertEqual(result["status"], "pressure")
        self.assertEqual(result["kv_cache_ram_share"], 0.40)
        self.assertEqual(result["kv_cache_ram_placement"], "system_ram")
        self.assertLessEqual(result["kv_cache_ram_budget_bytes"], result["kv_cache_ram_target_bytes"])
        self.assertEqual(result["execution_profile"], "qwen3next_mmap_cpu_moe_demand_paged")
        self.assertEqual(result["active_parameter_estimate"], 3_000_000_000)
        self.assertEqual(result["active_parameter_scope"], "whole_forward_pass_compute_volume_not_resident_memory")
        self.assertEqual(result["active_weights_per_pass_estimate_bytes"], 3_000_000_000 * 2)
        self.assertEqual(result["active_parameters_per_layer_estimate"], 62_500_000)
        self.assertEqual(result["active_weights_per_layer_estimate_bytes"], 125_000_000)
        self.assertGreater(result["page_cache_budget_target_bytes"], 0)
        self.assertEqual(result["weight_precision"], "F16")
        self.assertEqual(result["load_mode"], "mmap")
        self.assertEqual(result["lazy_mode"], "on")
        self.assertEqual(result["moe_placement"], "cpu")
        self.assertEqual(result["attention_layers_estimate"], 12)
        self.assertEqual(result["recurrent_layers_estimate"], 36)
        self.assertLess(result["resident_working_set_estimate_bytes"], result["model_storage_bytes"])
        self.assertLessEqual(result["runtime_memory_max_bytes"], 6 * gib)
        self.assertGreater(result["runtime_memory_swap_max_bytes"], 0)
        self.assertLessEqual(
            result["runtime_memory_high_bytes"], result["runtime_memory_max_bytes"]
        )
        self.assertGreater(result["runtime_memory_max_bytes"], result["runtime_memory_high_bytes"])
        self.assertTrue(result["storage_paging_expected"])
        self.assertTrue(result["experimental"])

    def test_qwen3next_runtime_unit_uses_mmap_cpu_moe_and_bounded_swap(self):
        ai_root = self.home / "AI Workspace"
        ai_root.mkdir()
        manager = runtime.LlamaCppRuntimeManager(
            ai_root=ai_root,
            environ={**self.environ, "IALOCAL_AI_ROOT": str(ai_root)},
        )
        roots = [ai_root / "Models"]
        roots[0].mkdir()
        model = roots[0] / "Qwen3-Coder-Next-00001-of-00004.gguf"
        model.write_bytes(b"GGUF-fixture")
        plan = {
            "execution_profile": "qwen3next_mmap_cpu_moe_demand_paged",
            "batch_size": 128,
            "ubatch_size": 32,
            "lazy_mode": "on",
            "runtime_memory_high_bytes": 4 * 1024 ** 3,
            "runtime_memory_swap_max_bytes": 1024 * 1024 * 1024,
        }
        manager._write_runtime_unit(
            model, roots, 2048, 0, 5 * 1024 ** 3, execution_plan=plan
        )
        unit = manager.unit_path.read_text(encoding="utf-8")
        for option in (
            '"--load-mode" "mmap"',
            '"--lazy-mode" "on"',
            '"--cpu-moe"',
            '"--fit" "on"',
            '"--no-kv-offload"',
            '"--batch-size" "128"',
            '"--ubatch-size" "32"',
        ):
            self.assertIn(option, unit)
        self.assertIn("MemoryHigh=4096M", unit)
        self.assertIn("MemoryMax=5120M", unit)
        self.assertIn("MemorySwapMax=1024M", unit)
        self.assertNotIn('"--moe-cache-mib"', unit)
        self.assertNotIn('"--moe-cache-cpu-share"', unit)

    def test_qwen3next_gpu_runtime_unit_leaves_batch_and_ubatch_to_fit(self):
        roots = [self.ai_root / "Models"]
        roots[0].mkdir()
        model = roots[0] / "Qwen3-Coder-Next-00001-of-00004.gguf"
        model.write_bytes(b"GGUF-fixture")
        plan = {
            "execution_profile": "qwen3next_mmap_cpu_moe_demand_paged",
            "batch_size": 0,
            "ubatch_size": 0,
            "batch_strategy": "llama_cpp_fit",
            "lazy_mode": "on",
            "kv_cache_type": "q8_0",
            "flash_attention": "auto",
            "runtime_memory_high_bytes": 4 * 1024 ** 3,
            "runtime_memory_swap_max_bytes": 1024 * 1024 * 1024,
            "moe_cache_mib": 256,
            "moe_cache_cpu_share": 0.0,
        }
        self.manager._write_runtime_unit(
            model, roots, 4096, 4, 5 * 1024 ** 3, execution_plan=plan
        )
        unit = self.manager.unit_path.read_text(encoding="utf-8")
        for option in (
            '"--n-gpu-layers" "4"',
            '"--fit" "on"',
            '"--flash-attn" "auto"',
            '"--cache-type-k" "q8_0"',
            '"--cache-type-v" "q8_0"',
            '"--moe-cache-mib" "256"',
        ):
            self.assertIn(option, unit)
        self.assertNotIn('"--batch-size"', unit)
        self.assertNotIn('"--ubatch-size"', unit)

    def test_generic_vulkan_runtime_unit_uses_fit_flash_attention_q8_kv_and_radv(self):
        ai_root = self.home / "AI Workspace"
        ai_root.mkdir()
        manager = runtime.LlamaCppRuntimeManager(
            ai_root=ai_root,
            environ={**self.environ, "IALOCAL_AI_ROOT": str(ai_root)},
        )
        roots = [ai_root / "Models"]
        roots[0].mkdir()
        model = roots[0] / "generic.gguf"
        model.write_bytes(b"GGUF-fixture")
        plan = {
            "execution_profile": "generic_gguf_resident",
            "batch_size": 0,
            "ubatch_size": 0,
            "flash_attention": "auto",
            "kv_cache_type": "q8_0",
            "radv_perftest": "nogttspill",
        }
        manager._write_runtime_unit(
            model, roots, 4096, 4, 4 * 1024 ** 3, execution_plan=plan
        )
        unit = manager.unit_path.read_text(encoding="utf-8")
        for option in (
            '"--n-gpu-layers" "4"',
            '"--flash-attn" "auto"',
            '"--cache-type-k" "q8_0"',
            '"--cache-type-v" "q8_0"',
            '"--fit" "on"',
        ):
            self.assertIn(option, unit)
        self.assertIn('Environment=RADV_PERFTEST="nogttspill"', unit)
        self.assertNotIn('"--batch-size"', unit)
        self.assertNotIn('"--ubatch-size"', unit)

    def test_cpu_runtime_unit_does_not_enable_radv_perftest(self):
        ai_root = self.home / "AI Workspace"
        ai_root.mkdir()
        manager = runtime.LlamaCppRuntimeManager(
            ai_root=ai_root,
            environ={**self.environ, "IALOCAL_AI_ROOT": str(ai_root)},
        )
        roots = [ai_root / "Models"]
        roots[0].mkdir()
        model = roots[0] / "generic.gguf"
        model.write_bytes(b"GGUF-fixture")
        plan = {
            "execution_profile": "generic_gguf_resident",
            "batch_size": 512,
            "ubatch_size": 128,
            "flash_attention": "auto",
            "kv_cache_type": "f16",
            "radv_perftest": "",
        }
        manager._write_runtime_unit(
            model, roots, 2048, 0, 4 * 1024 ** 3, execution_plan=plan
        )
        unit = manager.unit_path.read_text(encoding="utf-8")
        self.assertNotIn("RADV_PERFTEST", unit)
        self.assertIn('"--batch-size" "512"', unit)
        self.assertIn('"--ubatch-size" "128"', unit)

    def test_speculative_mode_is_opt_in_and_validated(self):
        self.assertEqual(runtime._validate_speculative_mode("off"), "off")
        self.assertEqual(runtime._validate_speculative_mode("ngram-mod"), "ngram-mod")
        for value in (True, "draft-model", "mtp", "unknown", 1):
            with self.subTest(mode=value):
                with self.assertRaisesRegex(ValueError, "llama_invalid_speculative_mode"):
                    runtime._validate_speculative_mode(value)

    def test_ngram_speculation_reserves_host_memory_in_preflight(self):
        gib = 1024 ** 3
        original = {
            "runtime_memory_max_bytes": 4 * gib,
            "runtime_memory_high_bytes": 3 * gib,
            "memory_reserve_bytes": 512 * 1024 ** 2,
        }
        unchanged = runtime._apply_speculative_capacity_reserve(original, "off")
        self.assertEqual(unchanged["runtime_memory_max_bytes"], 4 * gib)
        self.assertEqual(unchanged["speculative_memory_reserve_bytes"], 0)
        selected = runtime._apply_speculative_capacity_reserve(original, "ngram-mod")
        self.assertEqual(
            selected["runtime_memory_max_bytes"],
            4 * gib - runtime.SPECULATIVE_NGRAM_MEMORY_RESERVE_BYTES,
        )
        self.assertEqual(
            selected["memory_reserve_bytes"],
            512 * 1024 ** 2 + runtime.SPECULATIVE_NGRAM_MEMORY_RESERVE_BYTES,
        )
        self.assertEqual(selected["speculative_settings"]["type"], "ngram-mod")
        self.assertLessEqual(
            selected["runtime_memory_high_bytes"],
            selected["runtime_memory_max_bytes"],
        )

    def test_ngram_speculation_requires_remaining_service_memory(self):
        with self.assertRaisesRegex(RuntimeError, "llama_memory_budget_below_safe_minimum"):
            runtime._apply_speculative_capacity_reserve({
                "runtime_memory_max_bytes": 1536 * 1024 ** 2,
                "runtime_memory_high_bytes": 1400 * 1024 ** 2,
            }, "ngram-mod")

    def test_generic_runtime_unit_enables_only_requested_ngram_speculation(self):
        roots = [self.ai_root / "Models"]
        roots[0].mkdir()
        model = roots[0] / "generic.gguf"
        model.write_bytes(b"GGUF-fixture")
        plan = {
            "execution_profile": "generic_gguf_resident",
            "batch_size": 512,
            "ubatch_size": 128,
            "speculative_mode": "ngram-mod",
        }
        self.manager._write_runtime_unit(
            model, roots, 2048, 0, 4 * 1024 ** 3, execution_plan=plan
        )
        unit = self.manager.unit_path.read_text(encoding="utf-8")
        for option in (
            '"--spec-type" "ngram-mod"',
            f'"--spec-ngram-mod-n-match" "{runtime.SPECULATIVE_MOD_N_MATCH}"',
            f'"--spec-ngram-mod-n-min" "{runtime.SPECULATIVE_MOD_N_MIN}"',
            f'"--spec-ngram-mod-n-max" "{runtime.SPECULATIVE_MOD_N_MAX}"',
        ):
            self.assertIn(option, unit)

    def test_generic_runtime_unit_keeps_speculative_decoding_disabled_by_default(self):
        roots = [self.ai_root / "Models"]
        roots[0].mkdir()
        model = roots[0] / "generic.gguf"
        model.write_bytes(b"GGUF-fixture")
        plan = {
            "execution_profile": "generic_gguf_resident",
            "batch_size": 512,
            "ubatch_size": 128,
        }
        self.manager._write_runtime_unit(
            model, roots, 2048, 0, 4 * 1024 ** 3, execution_plan=plan
        )
        unit = self.manager.unit_path.read_text(encoding="utf-8")
        self.assertNotIn("--spec-type", unit)

    def test_moe_cache_options_are_opt_in_bounded_and_require_gpu_layers(self):
        self.assertEqual(
            self.manager._validate_moe_cache_options(0, 0.0, 0),
            (0, 0.0),
        )
        self.assertEqual(
            self.manager._validate_moe_cache_options(256, 0.5, 4),
            (256, 0.5),
        )
        self.assertEqual(self.manager._validate_moe_cache_host_option(0, 0, 0), 0)
        self.assertEqual(self.manager._validate_moe_cache_host_option(256, 256, 4), 256)
        for value in (True, -1, 2049, 1.5):
            with self.subTest(moe_cache_host_mib=value):
                with self.assertRaisesRegex(ValueError, "llama_invalid_moe_cache_host_mib"):
                    self.manager._validate_moe_cache_host_option(value, 256, 4)
        with self.assertRaisesRegex(ValueError, "llama_moe_cache_host_mib_below_minimum"):
            self.manager._validate_moe_cache_host_option(32, 256, 4)
        with self.assertRaisesRegex(ValueError, "llama_moe_cache_host_requires_gpu_cache"):
            self.manager._validate_moe_cache_host_option(256, 0, 4)
        with self.assertRaisesRegex(ValueError, "llama_moe_cache_requires_gpu_layers"):
            self.manager._validate_moe_cache_host_option(256, 256, 0)
        for value in (True, -1, 4097, 1.5):
            with self.subTest(moe_cache_mib=value):
                with self.assertRaises(ValueError):
                    self.manager._validate_moe_cache_options(value, 0.0, 4)
        for value in (True, float("nan"), float("inf"), -0.1, 1.1, "0.5"):
            with self.subTest(moe_cache_cpu_share=value):
                with self.assertRaisesRegex(ValueError, "llama_invalid_moe_cache_cpu_share"):
                    self.manager._validate_moe_cache_options(256, value, 4)
        with self.assertRaisesRegex(ValueError, "llama_moe_cache_requires_gpu_layers"):
            self.manager._validate_moe_cache_options(256, 0.0, 0)
        with self.assertRaisesRegex(ValueError, "llama_moe_cache_share_requires_cache"):
            self.manager._validate_moe_cache_options(0, 0.5, 4)
        with self.assertRaisesRegex(ValueError, "llama_moe_cache_mib_below_minimum"):
            self.manager._validate_moe_cache_options(32, 0.0, 4)

    def test_qwen3next_preflight_accounts_for_moe_cache_and_vram_guard(self):
        gib = 1024 ** 3
        inspection = {
            "total_size_bytes": int(148.51 * gib),
            "header": {
                "architecture": "qwen3next",
                "name": "Qwen3-Coder-Next-F16",
                "parameter_count": 80_000_000_000,
                "file_type_label": "MOSTLY_F16",
                "block_count": 48,
                "expert_count": 512,
                "expert_used_count": 10,
                "attention_head_count_kv": 2,
            },
        }
        with mock.patch.object(self.manager, "_memory_snapshot", return_value={
            "available_bytes": 8 * gib,
            "total_bytes": 15 * gib,
            "swap_available_bytes": 4 * gib,
            "swap_total_bytes": 4 * gib,
        }), mock.patch.object(self.manager, "_vram_snapshot", return_value={
            "available": True, "available_bytes": 6 * gib,
        }):
            result = self.manager._capacity_preflight(
                inspection, 2048, 4, {"vulkan_ready": True},
                moe_cache_mib=256, moe_cache_cpu_share=0.5, moe_cache_host_mib=256,
            )
        self.assertTrue(result["moe_cache_enabled"])
        self.assertEqual(result["moe_cache_host_mib"], 256)
        self.assertEqual(result["moe_cache_host_bytes"], 256 * 1024 ** 2)
        self.assertEqual(result["system_ram_moe_cache_host_estimate_bytes"], 256 * 1024 ** 2)
        self.assertGreaterEqual(
            result["resident_working_set_estimate_bytes"],
            result["system_ram_moe_cache_host_estimate_bytes"],
        )
        self.assertEqual(result["moe_cache_mib"], 256)
        self.assertEqual(result["moe_cache_cpu_share"], 0.5)
        self.assertEqual(result["moe_cache_gpu_bytes"], 256 * 1024 ** 2)
        self.assertEqual(
            result["moe_cache_vram_guard_bytes"],
            runtime.MOE_CACHE_VRAM_GUARD_BYTES,
        )
        self.assertEqual(
            result["gpu_memory_required_estimate_bytes"],
            result["gpu_weight_estimate_bytes"]
            + result["moe_cache_gpu_bytes"]
            + result["moe_cache_vram_guard_bytes"],
        )

    def test_qwen3next_preflight_counts_pinned_host_tier_and_blocks_memory_pressure(self):
        gib = 1024 ** 3
        inspection = {
            "total_size_bytes": int(148.51 * gib),
            "header": {
                "architecture": "qwen3next",
                "parameter_count": 80_000_000_000,
                "file_type_label": "MOSTLY_F16",
                "block_count": 48,
                "expert_count": 512,
                "expert_used_count": 10,
                "attention_head_count_kv": 2,
            },
        }
        memory = {
            "available_bytes": int(4.4 * gib),
            "total_bytes": 15 * gib,
            "swap_available_bytes": 4 * gib,
            "swap_total_bytes": 4 * gib,
        }
        vram = {"available": True, "available_bytes": 6 * gib}
        with mock.patch.object(self.manager, "_memory_snapshot", return_value=memory), mock.patch.object(
            self.manager, "_vram_snapshot", return_value=vram
        ):
            baseline = self.manager._capacity_preflight(
                inspection, 512, 1, {"vulkan_ready": True},
                moe_cache_mib=64, moe_cache_cpu_share=0.0,
            )
            with_host_tier = self.manager._capacity_preflight(
                inspection, 512, 1, {"vulkan_ready": True},
                moe_cache_mib=64, moe_cache_cpu_share=0.0, moe_cache_host_mib=2048,
            )
        self.assertEqual(baseline["status"], "pass")
        self.assertEqual(with_host_tier["status"], "pressure")
        self.assertEqual(with_host_tier["moe_cache_host_bytes"], 2 * gib)
        self.assertGreater(
            with_host_tier["resident_working_set_estimate_bytes"],
            baseline["resident_working_set_estimate_bytes"],
        )
        self.assertGreater(
            with_host_tier["system_ram_required_estimate_bytes"],
            baseline["system_ram_required_estimate_bytes"],
        )

    def test_managed_source_reset_accepts_only_the_known_two_file_patch(self):
        manager = self.manager
        manager.source_dir.mkdir(parents=True, exist_ok=True)
        responses = [
            subprocess.CompletedProcess(["git"], 0, stdout=runtime.UPSTREAM_COMMIT + chr(10), stderr=""),
            subprocess.CompletedProcess(
                ["git"], 0,
                stdout=" M src/llama-moe-cache.cpp" + chr(10) + " M src/models/qwen3next.cpp" + chr(10),
                stderr="",
            ),
        ]
        with mock.patch.object(runtime.subprocess, "run", side_effect=responses) as run, mock.patch.object(
            manager, "_run_build_command"
        ) as reset:
            manager._reset_managed_source_checkout(runtime.UPSTREAM_COMMIT)
        self.assertEqual(run.call_count, 2)
        reset.assert_called_once_with(
            ["git", "-C", str(manager.source_dir), "reset", "--hard", "HEAD"],
            manager.log_path, "Resetting verified IAlocal upstream patch", manager.environ,
        )

    def test_managed_source_reset_accepts_known_legacy_head_after_interrupted_update(self):
        manager = self.manager
        manager.source_dir.mkdir(parents=True, exist_ok=True)
        responses = [
            subprocess.CompletedProcess(["git"], 0, stdout="2ed8d0971bdc7b488dd58d21fd6ce1a0dc2b5737" + chr(10), stderr=""),
            subprocess.CompletedProcess(["git"], 0, stdout="", stderr=""),
        ]
        with mock.patch.object(runtime.subprocess, "run", side_effect=responses) as run, mock.patch.object(
            manager, "_run_build_command"
        ) as reset:
            manager._reset_managed_source_checkout("1579b02545274244eb159d204218d8dfab37baf0")
        self.assertEqual(run.call_count, 2)
        reset.assert_called_once()

    def test_managed_source_reset_refuses_unknown_edits_without_resetting(self):
        manager = self.manager
        manager.source_dir.mkdir(parents=True, exist_ok=True)
        responses = [
            subprocess.CompletedProcess(["git"], 0, stdout=runtime.UPSTREAM_COMMIT + chr(10), stderr=""),
            subprocess.CompletedProcess(
                ["git"], 0,
                stdout=" M src/llama-moe-cache.cpp" + chr(10) + " M src/README.md" + chr(10),
                stderr="",
            ),
        ]
        with mock.patch.object(runtime.subprocess, "run", side_effect=responses) as run, mock.patch.object(
            manager, "_run_build_command"
        ) as reset:
            with self.assertRaisesRegex(RuntimeError, "llama_source_tree_dirty"):
                manager._reset_managed_source_checkout(runtime.UPSTREAM_COMMIT)
        self.assertEqual(run.call_count, 2)
        reset.assert_not_called()

    def test_managed_source_reset_rejects_an_unknown_head_without_resetting(self):
        manager = self.manager
        manager.source_dir.mkdir(parents=True, exist_ok=True)
        response = subprocess.CompletedProcess(
            ["git"], 0, stdout="deadbeef" + chr(10), stderr=""
        )
        with mock.patch.object(runtime.subprocess, "run", return_value=response) as run, mock.patch.object(
            manager, "_run_build_command"
        ) as reset:
            with self.assertRaisesRegex(RuntimeError, "llama_source_revision_unknown"):
                manager._reset_managed_source_checkout(runtime.UPSTREAM_COMMIT)
        run.assert_called_once()
        reset.assert_not_called()

    def test_qwen3next_preflight_rejects_moe_cache_when_vram_is_insufficient(self):
        gib = 1024 ** 3
        inspection = {
            "total_size_bytes": int(148.51 * gib),
            "header": {
                "architecture": "qwen3next",
                "parameter_count": 80_000_000_000,
                "file_type_label": "MOSTLY_F16",
                "block_count": 48,
                "expert_count": 512,
                "expert_used_count": 10,
                "attention_head_count_kv": 2,
            },
        }
        with mock.patch.object(self.manager, "_memory_snapshot", return_value={
            "available_bytes": 8 * gib,
            "total_bytes": 15 * gib,
            "swap_available_bytes": 4 * gib,
            "swap_total_bytes": 4 * gib,
        }), mock.patch.object(self.manager, "_vram_snapshot", return_value={
            "available": True, "available_bytes": 512 * 1024 ** 2,
        }):
            with self.assertRaisesRegex(RuntimeError, "llama_insufficient_vram"):
                self.manager._capacity_preflight(
                    inspection, 2048, 4, {"vulkan_ready": True},
                    moe_cache_mib=256, moe_cache_cpu_share=0.5,
                )

    def test_moe_cache_is_rejected_for_models_outside_qwen3next_profile(self):
        inspection = {
            "total_size_bytes": 400 * 1024 ** 2,
            "header": {"architecture": "llama", "block_count": 24},
        }
        with mock.patch.object(self.manager, "_memory_snapshot", return_value={
            "available_bytes": 8 * 1024 ** 3,
            "total_bytes": 16 * 1024 ** 3,
        }), mock.patch.object(self.manager, "_vram_snapshot", return_value={
            "available": True, "available_bytes": 6 * 1024 ** 3,
        }):
            with self.assertRaisesRegex(RuntimeError, "llama_moe_cache_model_unsupported"):
                self.manager._capacity_preflight(
                    inspection, 2048, 4, {"vulkan_ready": True},
                    moe_cache_mib=256, moe_cache_cpu_share=0.5,
                )

    def test_qwen3next_runtime_unit_adds_cache_flags_only_when_enabled(self):
        ai_root = self.home / "AI Workspace"
        ai_root.mkdir()
        manager = runtime.LlamaCppRuntimeManager(
            ai_root=ai_root,
            environ={**self.environ, "IALOCAL_AI_ROOT": str(ai_root)},
        )
        roots = [ai_root / "Models"]
        roots[0].mkdir()
        model = roots[0] / "Qwen3-Coder-Next-00001-of-00004.gguf"
        model.write_bytes(b"GGUF-fixture")
        plan = {
            "execution_profile": "qwen3next_mmap_cpu_moe_demand_paged",
            "batch_size": 128,
            "ubatch_size": 32,
            "lazy_mode": "on",
            "moe_cache_mib": 256,
            "moe_cache_cpu_share": 0.5,
            "moe_cache_host_mib": 256,
            "runtime_memory_high_bytes": 4 * 1024 ** 3,
            "runtime_memory_swap_max_bytes": 1024 * 1024 ** 3,
        }
        manager._write_runtime_unit(
            model, roots, 2048, 4, 5 * 1024 ** 3, execution_plan=plan
        )
        unit = manager.unit_path.read_text(encoding="utf-8")
        self.assertIn('"--moe-cache-mib" "256"', unit)
        self.assertIn('"--moe-cache-cpu-share" "0.5"', unit)
        self.assertIn('"--moe-cache-host-mib" "256"', unit)
        self.assertIn('"--n-gpu-layers" "4"', unit)

    def test_model_capacity_preflight_blocks_qwen_sized_weights(self):
        manager = self.manager
        inspection = {"total_size_bytes": int(148.51 * (1024 ** 3)), "header": {"block_count": 48}}
        with mock.patch.object(manager, "_memory_snapshot", return_value={
            "available_bytes": int(4.55 * (1024 ** 3)), "total_bytes": int(15.44 * (1024 ** 3))
        }):
            with self.assertRaisesRegex(RuntimeError, "llama_insufficient_system_memory"):
                manager._capacity_preflight(inspection, 4096, 0, {"vulkan_ready": False})

    def test_capacity_preflight_passes_small_cpu_model(self):
        inspection = {"total_size_bytes": 400 * 1024 ** 2, "header": {"block_count": 24}}
        with mock.patch.object(self.manager, "_memory_snapshot", return_value={
            "available_bytes": 4 * 1024 ** 3, "total_bytes": 15 * 1024 ** 3
        }), mock.patch.object(self.manager, "_vram_snapshot", return_value={"available": False, "available_bytes": 0}):
            result = self.manager._capacity_preflight(inspection, 2048, 0, {"vulkan_ready": False})
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["gpu_layers"], 0)

    def test_capacity_preflight_budgets_kv_cache_at_40_percent_of_available_ram(self):
        gib = 1024 ** 3
        inspection = {
            "total_size_bytes": 400 * 1024 ** 2,
            "header": {
                "block_count": 24,
                "embedding_length": 1024,
                "attention_head_count": 16,
                "attention_head_count_kv": 4,
            },
        }
        with mock.patch.object(self.manager, "_memory_snapshot", return_value={
            "available_bytes": 8 * gib, "total_bytes": 15 * gib
        }), mock.patch.object(self.manager, "_vram_snapshot", return_value={
            "available": False, "available_bytes": 0
        }):
            result = self.manager._capacity_preflight(inspection, 2048, 0, {"vulkan_ready": False})

        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["kv_cache_ram_share"], 0.40)
        self.assertEqual(result["kv_cache_ram_target_bytes"], 8 * gib * 40 // 100)
        self.assertLessEqual(result["kv_cache_ram_budget_bytes"], result["kv_cache_ram_target_bytes"])
        self.assertEqual(result["kv_cache_ram_placement"], "system_ram")
        self.assertFalse(result["kv_cache_ram_preallocated"])
        self.assertFalse(result["kv_cache_offload_enabled"])
        self.assertGreater(result["system_ram_kv_estimate_bytes"], 0)
        self.assertEqual(result["gpu_kv_estimate_bytes"], 0)

    def test_capacity_preflight_reports_pressure_when_kv_exceeds_40_percent_budget(self):
        gib = 1024 ** 3
        inspection = {
            "total_size_bytes": 100 * 1024 ** 2,
            "header": {
                "block_count": 32,
                "embedding_length": 8192,
                "attention_head_count": 64,
                "attention_head_count_kv": 32,
            },
        }
        with mock.patch.object(self.manager, "_memory_snapshot", return_value={
            "available_bytes": 6 * gib, "total_bytes": 15 * gib
        }), mock.patch.object(self.manager, "_vram_snapshot", return_value={
            "available": False, "available_bytes": 0
        }):
            result = self.manager._capacity_preflight(inspection, 8192, 0, {"vulkan_ready": False})

        self.assertEqual(result["status"], "pressure")
        self.assertTrue(result["kv_cache_ram_pressure"])
        self.assertGreater(result["system_ram_kv_estimate_bytes"], result["kv_cache_ram_budget_bytes"])
        self.assertLessEqual(result["kv_cache_ram_budget_bytes"], 6 * gib * 40 // 100)

    def test_capacity_preflight_requires_measured_vram_for_gpu_offload(self):
        inspection = {"total_size_bytes": 500 * 1024 ** 2, "header": {"block_count": 24}}
        with mock.patch.object(self.manager, "_memory_snapshot", return_value={
            "available_bytes": 4 * 1024 ** 3, "total_bytes": 15 * 1024 ** 3
        }), mock.patch.object(self.manager, "_vram_snapshot", return_value={"available": False, "available_bytes": 0}):
            with self.assertRaisesRegex(RuntimeError, "llama_gpu_free_memory_unavailable"):
                self.manager._capacity_preflight(inspection, 2048, 12, {"vulkan_ready": True})

    def test_build_unit_is_explicit_and_resource_bounded(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ai_root = root / "AI Workspace"
            manager = runtime.LlamaCppRuntimeManager(
                ai_root=ai_root,
                environ={
                    **self.environ,
                    "HOME": str(root),
                    "XDG_CONFIG_HOME": str(root / ".config"),
                    "IALOCAL_AI_ROOT": str(ai_root),
                },
            )
            with mock.patch.object(manager, "build_prerequisites", return_value={
                "ready": True, "backend": "cpu", "missing": [], "checks": [], "generator": "Unix Makefiles"
            }), \
                 mock.patch.object(manager, "_memory_snapshot", return_value={"available_bytes": 4 * 1024 ** 3, "total_bytes": 15 * 1024 ** 3}), \
                 mock.patch.object(manager, "_systemd_available", return_value=True), \
                 mock.patch.object(manager, "_systemctl", side_effect=lambda *args, **kwargs: subprocess.CompletedProcess([], 3 if args and args[0] == "is-active" else 0, "", "")), \
                 mock.patch.object(manager, "status", return_value={"build_status": "queued"}):
                manager.start_build()
            unit = manager.build_unit_path.read_text(encoding="utf-8")
            self.assertIn("MemoryHigh=2176M", unit)
            self.assertIn("MemoryMax=2560M", unit)
            self.assertIn("CPUQuota=200%", unit)
            self.assertIn("ExecStart=", unit)
            self.assertIn("WorkingDirectory=" + str(manager.executor_root), unit)
            self.assertNotIn('WorkingDirectory="', unit)
            self.assertNotIn("[Install]", unit)
            self.assertNotIn("sudo ", unit)
            if shutil.which("systemd-analyze"):
                verified = subprocess.run(
                    ["systemd-analyze", "verify", str(manager.build_unit_path)],
                    capture_output=True, text=True, check=False, timeout=10,
                )
                self.assertEqual(verified.returncode, 0, verified.stderr + verified.stdout)

    def test_runtime_unit_binds_only_loopback_and_never_enables_autostart(self):
        ai_root = self.home / "AI Workspace"
        ai_root.mkdir()
        manager = runtime.LlamaCppRuntimeManager(
            ai_root=ai_root,
            environ={**self.environ, "IALOCAL_AI_ROOT": str(ai_root)},
        )
        roots = [ai_root / "Models"]
        roots[0].mkdir()
        model = roots[0] / "small.gguf"
        model.write_bytes(b"GGUF-fixture")
        manager.server_binary.parent.mkdir(parents=True, exist_ok=True)
        manager.server_binary.write_text("#!/bin/sh" + chr(10), encoding="utf-8")
        manager.server_binary.chmod(0o755)
        manager._write_runtime_unit(model, roots, 2048, 0, 3 * 1024 ** 3)
        self.assertTrue(manager.unit_path.parent.is_dir())
        unit = manager.unit_path.read_text(encoding="utf-8")
        self.assertIn("--host", unit)
        self.assertIn(runtime.SERVER_HOST, unit)
        self.assertIn("Restart=no", unit)
        self.assertIn("WorkingDirectory=" + str(manager.build_dir), unit)
        self.assertNotIn('WorkingDirectory="', unit)
        self.assertNotIn("[Install]", unit)
        self.assertNotIn("--host 0.0.0.0", unit)
        if shutil.which("systemd-analyze"):
            verified = subprocess.run(
                ["systemd-analyze", "verify", str(manager.unit_path)],
                capture_output=True, text=True, check=False, timeout=10,
            )
            self.assertEqual(verified.returncode, 0, verified.stderr + verified.stdout)

    def test_status_migrates_legacy_starting_state_without_stale_build_error(self):
        for binary in (self.manager.server_binary, self.manager.cli_binary):
            binary.parent.mkdir(parents=True, exist_ok=True)
            binary.write_text("test executable", encoding="utf-8")
            binary.chmod(0o700)
        self.manager.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.manager.state_path.write_text(json.dumps({
            "status": "starting",
            "error": "llama_build_start_failed",
            "diagnostic": "Unit has a bad unit file setting.",
            "execution_profile": "qwen3next_mmap_cpu_moe_demand_paged",
        }), encoding="utf-8")

        prerequisites = {
            "ready": True, "backend": "cpu", "checks": [],
            "vulkan_devices": [], "missing": [],
        }
        with mock.patch.object(self.manager, "build_prerequisites", return_value=prerequisites), \
             mock.patch.object(self.manager, "_read_executor_marker", return_value=runtime.UPSTREAM_COMMIT), \
             mock.patch.object(self.manager, "_systemd_available", return_value=True), \
             mock.patch.object(self.manager, "_unit_owned", side_effect=lambda path, marker: path == self.manager.unit_path), \
             mock.patch.object(self.manager, "_unit_conflict", return_value=False), \
             mock.patch.object(self.manager, "_systemd_state", return_value="active"), \
             mock.patch.object(self.manager, "_server_health", return_value=True), \
             mock.patch.object(self.manager, "_memory_snapshot", return_value={
                 "available_bytes": 8 * 1024 ** 3, "total_bytes": 16 * 1024 ** 3,
                 "swap_available_bytes": 4 * 1024 ** 3, "swap_total_bytes": 4 * 1024 ** 3,
             }):
            result = self.manager.status()

        self.assertEqual(result["state"], "running")
        self.assertTrue(result["available"])
        self.assertTrue(result["can_smoke_test"])
        self.assertEqual(result["build_status"], "built")
        self.assertEqual(result["build_error"], "")
        self.assertEqual(result["build_diagnostic"], "")

    def test_runtime_transition_preserves_dedicated_build_status(self):
        self.manager._write_state("built", build_patch_version=runtime.QWEN3NEXT_PATCH_VERSION)
        self.manager._write_state("starting", model_relative_path="Model/model.gguf")
        state = self.manager._read_state()
        self.assertEqual(state["status"], "starting")
        self.assertEqual(state["build_status"], "built")

    def test_failed_build_status_keeps_its_diagnostic(self):
        self.manager._write_state(
            "failed",
            error="llama_build_start_failed",
            diagnostic="Unit has a bad unit file setting.",
        )
        state = self.manager._read_state()
        self.assertEqual(state["build_status"], "failed")
        self.assertEqual(state["error"], "llama_build_start_failed")
        self.assertIn("bad unit file setting", state["diagnostic"])

    def test_local_smoke_test_records_nonempty_inference_and_prompt_adherence_separately(self):
        manager = self.manager
        manager._read_state = lambda: {}
        manager._server_health = lambda: True
        manager._unit_owned = lambda *_args: True
        manager._systemd_state = lambda *_args: "active"
        fake_result = {"choices": [{"message": {"content": "OK"}}]}
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return None
            def read(self, _limit):
                return json.dumps(fake_result).encode()
        manager._opener = type("Opener", (), {"open": lambda *_args, **_kwargs: Response()})()
        result = manager.smoke_test()
        self.assertEqual(result["status"], "passed")
        self.assertTrue(result["local_only"])
        self.assertTrue(result["instruction_followed"])

    def test_qwen_smoke_test_uses_extended_timeout_and_minimal_prompt(self):
        manager = self.manager
        manager._server_health = lambda: True
        manager._unit_owned = lambda *_args: True
        manager._systemd_state = lambda *_args: "active"
        manager.state_path.parent.mkdir(parents=True, exist_ok=True)
        manager.state_path.write_text(json.dumps({
            "model_id": "qwen-model-id",
            "model_relative_path": "Qwen3-Coder-Next-F16/00001.gguf",
            "model_name": "Qwen3-Coder-Next-F16",
            "execution_profile": "qwen3next_mmap_cpu_moe_demand_paged",
        }), encoding="utf-8")

        captured = {}

        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return None
            def read(self, _limit):
                return json.dumps({
                    "choices": [{"message": {"content": "OK"}}]
                }).encode()

        class CapturingOpener:
            def open(self, request, timeout):
                captured["timeout"] = timeout
                captured["payload"] = json.loads(request.data.decode("utf-8"))
                return Response()

        manager._opener = CapturingOpener()
        result = manager.smoke_test()

        self.assertEqual(result["status"], "passed")
        self.assertTrue(result["instruction_followed"])
        self.assertEqual(captured["timeout"], runtime.QWEN3NEXT_SMOKE_TEST_TIMEOUT_SECONDS)
        self.assertEqual(captured["payload"]["messages"][0]["content"], "Responda somente: OK")
        self.assertEqual(captured["payload"]["max_tokens"], 2)

    def test_smoke_test_persists_http_failure_code_for_diagnostics(self):
        import io

        manager = self.manager
        manager._server_health = lambda: True
        manager._unit_owned = lambda *_args: True
        manager._systemd_state = lambda *_args: "active"
        manager.state_path.parent.mkdir(parents=True, exist_ok=True)
        manager.state_path.write_text(json.dumps({
            "model_id": "qwen-model-id",
            "model_relative_path": "Qwen3-Coder-Next-F16/00001.gguf",
            "model_name": "Qwen3-Coder-Next-F16",
        }), encoding="utf-8")

        class FailingOpener:
            def open(self, *_args, **_kwargs):
                raise runtime.urllib.error.HTTPError(
                    "http://127.0.0.1:8085/v1/chat/completions",
                    500, "Internal Server Error", None, io.BytesIO(b"server error"),
                )

        manager._opener = FailingOpener()
        with self.assertRaisesRegex(RuntimeError, "llama_smoke_test_http_500"):
            manager.smoke_test()

        state = json.loads(manager.state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["last_smoke_test"]["status"], "failed")
        self.assertEqual(state["last_smoke_test"]["error"], "llama_smoke_test_http_500")
        self.assertEqual(state["last_smoke_test"]["model_id"], "qwen-model-id")


    def test_smoke_test_refuses_an_unmanaged_server_on_the_loopback_port(self):
        manager = self.manager
        manager._server_health = lambda: True
        manager._unit_owned = lambda *_args: False
        manager._systemd_state = lambda *_args: "active"
        with self.assertRaisesRegex(RuntimeError, "llama_runtime_not_managed"):
            manager.smoke_test()

    def test_local_smoke_test_passes_valid_nonempty_response_without_prompt_echo(self):
        manager = self.manager
        manager._server_health = lambda: True
        manager._unit_owned = lambda *_args: True
        manager._systemd_state = lambda *_args: "active"
        fake_result = {"choices": [{"message": {"content": "Resposta local válida."}}]}
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return None
            def read(self, _limit):
                return json.dumps(fake_result).encode()
        manager._opener = type("Opener", (), {"open": lambda *_args, **_kwargs: Response()})()
        manager.state_path.parent.mkdir(parents=True, exist_ok=True)
        manager.state_path.write_text(json.dumps({"model_relative_path": "tiny.gguf", "model_name": "Tiny"}), encoding="utf-8")
        result = manager.smoke_test()
        self.assertEqual(result["status"], "passed")
        self.assertFalse(result["instruction_followed"])

    def test_chat_completion_requires_a_current_passed_smoke_test(self):
        manager = self.manager
        manager._server_health = lambda: True
        manager._read_state = lambda: {
            "model_relative_path": "tiny.gguf",
            "last_smoke_test": {"status": "not_run", "model_relative_path": "tiny.gguf"},
        }
        model_id = manager.model_id_for(self.ai_root / "Models", "tiny.gguf")
        manager._read_state = lambda: {
            "model_id": model_id,
            "model_relative_path": "tiny.gguf",
            "last_smoke_test": {"status": "not_run", "model_relative_path": "tiny.gguf", "model_id": model_id},
        }
        with self.assertRaisesRegex(RuntimeError, "llama_model_not_validated"):
            manager.chat_completion(model_id, [{"role": "user", "content": "oi"}])

    def test_chat_completion_parses_openai_sse_stream(self):
        manager = self.manager
        manager._server_health = lambda: True
        manager._unit_owned = lambda *_args: True
        manager._systemd_state = lambda *_args: "active"
        model_id = manager.model_id_for(self.ai_root / "Models", "tiny.gguf")
        manager._read_state = lambda: {
            "model_id": model_id,
            "model_relative_path": "tiny.gguf",
            "last_smoke_test": {"status": "passed", "model_relative_path": "tiny.gguf", "model_id": model_id},
        }
        events = [
            b'data: {"choices":[{"delta":{"reasoning_content":"Analisando."}}]}\n',
            b'data: {"choices":[{"delta":{"content":"Ol\xc3\xa1"}}]}\n',
            b'data: {"choices":[{"delta":{"content":" mundo"}}]}\n',
            b'data: {"choices":[],"usage":{"prompt_tokens":4,"completion_tokens":2}}\n',
            b'data: [DONE]\n',
        ]
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return None
            def readline(self, _limit):
                return events.pop(0) if events else b""
        captured = {}
        class Opener:
            def open(self, request, **_kwargs):
                captured["payload"] = json.loads(request.data.decode("utf-8"))
                return Response()
        manager._opener = Opener()
        chunks = []
        result = manager.chat_completion(
            model_id, [{"role": "user", "content": "oi"}],
            think=True, max_tokens=6144,
            on_chunk=lambda chunk, metadata: chunks.append((chunk, metadata)),
        )
        self.assertEqual(captured["payload"]["chat_template_kwargs"], {"enable_thinking": True})
        self.assertEqual(result["thinking"], "Analisando.")
        self.assertEqual(result["content"], "Olá mundo")
        self.assertEqual(
            [item[0] for item in chunks if item[0] and not (item[1] and item[1].get("channel") == "thinking")],
            ["Olá", " mundo"],
        )
        self.assertEqual(
            "".join(item[0] for item in chunks if item[0] and item[1] and item[1].get("channel") == "thinking"),
            "Analisando.",
        )
        self.assertEqual(result["prompt_eval_count"], 4)
        self.assertEqual(result["eval_count"], 2)
        self.assertEqual(chunks[0][1]["channel"], "thinking")
        self.assertEqual(chunks[0][1]["phase"], "first_activity")
        self.assertEqual(chunks[1][1]["phase"], "first_fragment")
        self.assertEqual(chunks[-1][1]["phase"], "complete")
        self.assertGreaterEqual(result["queue_wait_ms"], 0.0)
        self.assertGreaterEqual(result["first_fragment_ms"], 0.0)
        self.assertGreaterEqual(result["generation_duration_ms"], 0.0)
        self.assertGreaterEqual(result["request_duration_ms"], result["queue_wait_ms"])
        self.assertIsNotNone(result["observed_output_tokens_per_second"])

    def test_chat_completion_bounds_requested_output_to_active_runtime_context(self):
        manager = self.manager
        manager._server_health = lambda: True
        manager._unit_owned = lambda *_args: True
        manager._systemd_state = lambda *_args: "active"
        model_id = manager.model_id_for(self.ai_root / "Models", "tiny.gguf")
        manager._read_state = lambda: {
            "model_id": model_id,
            "model_relative_path": "tiny.gguf",
            "context_size": 4096,
            "last_smoke_test": {
                "status": "passed",
                "model_relative_path": "tiny.gguf",
                "model_id": model_id,
            },
        }
        captured = {}

        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return None
            def read(self, _limit):
                return json.dumps({
                    "choices": [{"message": {"content": "ok"}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 1},
                }).encode("utf-8")

        class Opener:
            def open(self, request, **_kwargs):
                captured["payload"] = json.loads(request.data.decode("utf-8"))
                return Response()

        manager._opener = Opener()
        result = manager.chat_completion(
            model_id,
            [{"role": "user", "content": "Use the attached context."}],
            max_tokens=4096,
        )

        self.assertEqual(result["content"], "ok")
        self.assertEqual(captured["payload"]["max_tokens"], 2048)
        self.assertEqual(captured["payload"]["messages"][0]["content"], "Use the attached context.")
        self.assertEqual(result["context_plan"]["context_window_tokens"], 4096)
        self.assertEqual(result["context_plan"]["output_reserve_tokens"], 2048)
        self.assertEqual(result["context_plan"]["status"], "accepted")

    def test_chat_completion_rejects_oversized_prompt_before_opening_upstream_connection(self):
        manager = self.manager
        manager._server_health = lambda: True
        manager._unit_owned = lambda *_args: True
        manager._systemd_state = lambda *_args: "active"
        model_id = manager.model_id_for(self.ai_root / "Models", "tiny.gguf")
        manager._read_state = lambda: {
            "model_id": model_id,
            "model_relative_path": "tiny.gguf",
            "context_size": 2048,
            "last_smoke_test": {
                "status": "passed",
                "model_relative_path": "tiny.gguf",
                "model_id": model_id,
            },
        }
        opener = mock.Mock()
        manager._opener = opener
        with self.assertRaises(runtime.chat_context_budget.ChatContextBudgetError) as raised:
            manager.chat_completion(
                model_id,
                [{"role": "user", "content": "B" * 6000}],
            )
        self.assertEqual(raised.exception.code, "chat_context_budget_exceeded")
        self.assertEqual(raised.exception.details["context_window_tokens"], 2048)
        opener.open.assert_not_called()

    def test_chat_completion_rejects_invalid_output_budget(self):
        manager = self.manager
        manager._server_health = lambda: True
        manager._unit_owned = lambda *_args: True
        manager._systemd_state = lambda *_args: "active"
        model_id = manager.model_id_for(self.ai_root / "Models", "tiny.gguf")
        manager._read_state = lambda: {
            "model_id": model_id,
            "model_relative_path": "tiny.gguf",
            "context_size": 4096,
            "last_smoke_test": {
                "status": "passed",
                "model_relative_path": "tiny.gguf",
                "model_id": model_id,
            },
        }
        for value in (True, 0, -1, 6145, "2048"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "llama_invalid_output_budget"):
                    manager.chat_completion(
                        model_id,
                        [{"role": "user", "content": "oi"}],
                        max_tokens=value,
                    )

    def test_chat_completion_queues_a_second_request_instead_of_rejecting_it(self):
        manager = self.manager
        manager._server_health = lambda: True
        manager._unit_owned = lambda *_args: True
        manager._systemd_state = lambda *_args: "active"
        model_id = manager.model_id_for(self.ai_root / "Models", "tiny.gguf")
        manager._read_state = lambda: {
            "model_id": model_id, "model_relative_path": "tiny.gguf",
            "last_smoke_test": {"status": "passed", "model_relative_path": "tiny.gguf", "model_id": model_id},
        }
        first_started = threading.Event()
        release_first = threading.Event()
        queued = threading.Event()
        calls_lock = threading.Lock()
        calls = {"count": 0}
        class Response:
            def __enter__(self): return self
            def __exit__(self, *_args): return None
            def read(self, _limit):
                return json.dumps({"choices": [{"message": {"content": "OK"}}]}).encode()
        class BlockingOpener:
            def open(self, *_args, **_kwargs):
                with calls_lock:
                    calls["count"] += 1
                    number = calls["count"]
                if number == 1:
                    first_started.set()
                    if not release_first.wait(5):
                        raise TimeoutError("test release timed out")
                return Response()
        manager._opener = BlockingOpener()
        results, errors = [], []
        def invoke(on_wait=None):
            try:
                results.append(manager.chat_completion(
                    model_id, [{"role": "user", "content": "oi"}], on_wait=on_wait
                ))
            except BaseException as exc:
                errors.append(exc)
        first = threading.Thread(target=invoke)
        second = threading.Thread(target=lambda: invoke(queued.set))
        try:
            first.start()
            self.assertTrue(first_started.wait(2))
            second.start()
            self.assertTrue(queued.wait(2))
            release_first.set()
            first.join(5)
            second.join(5)
        finally:
            release_first.set()
            first.join(5)
            if second.ident is not None:
                second.join(5)
        self.assertFalse(first.is_alive())
        self.assertFalse(second.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 2)
        self.assertEqual(calls["count"], 2)
        self.assertTrue(runtime._CHAT_SLOT.acquire(blocking=False))
        runtime._CHAT_SLOT.release()
        self.assertTrue(runtime._CHAT_ADMISSION.acquire(blocking=False))
        runtime._CHAT_ADMISSION.release()

    def test_chat_stream_propagates_client_disconnect_and_releases_slot(self):
        manager = self.manager
        manager._server_health = lambda: True
        manager._unit_owned = lambda *_args: True
        manager._systemd_state = lambda *_args: "active"
        model_id = manager.model_id_for(self.ai_root / "Models", "tiny.gguf")
        manager._read_state = lambda: {
            "model_id": model_id,
            "model_relative_path": "tiny.gguf",
            "last_smoke_test": {"status": "passed", "model_relative_path": "tiny.gguf", "model_id": model_id},
        }
        events = [b'data: {"choices":[{"delta":{"content":"Oi"}}]}\n']
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return None
            def readline(self, _limit):
                return events.pop(0) if events else b""
        manager._opener = type("Opener", (), {"open": lambda *_args, **_kwargs: Response()})()
        with self.assertRaises(BrokenPipeError):
            manager.chat_completion(
                model_id, [{"role": "user", "content": "oi"}],
                on_chunk=lambda _chunk, _metadata: (_ for _ in ()).throw(BrokenPipeError()),
            )
        self.assertTrue(runtime._CHAT_SLOT.acquire(blocking=False))
        runtime._CHAT_SLOT.release()

    def test_recommend_profile_searches_larger_contexts_before_falling_back(self):
        calls = []

        def preflight(_path, _roots, **kwargs):
            context = kwargs["context_size"]
            calls.append(context)
            if context == 8192:
                raise RuntimeError("llama_insufficient_system_memory")
            return {
                "capacity": {
                    "status": "pass",
                    "execution_profile": "generic_gguf_resident",
                    "context_size": context,
                    "gpu_layers": 0,
                    "moe_cache_mib": 0,
                    "moe_cache_cpu_share": 0.0,
                    "kv_cache_ram_share": 0.40,
                    "kv_cache_ram_budget_bytes": 512 * 1024 * 1024,
                    "system_ram_kv_estimate_bytes": 128 * 1024 * 1024,
                },
                "prerequisites": {"vulkan_ready": False},
            }

        with mock.patch.object(self.manager, "preflight", side_effect=preflight):
            result = self.manager.recommend_profile(
                "tiny.gguf", [self.ai_root / "Models"],
                context_size=2048, max_context_size=8192,
            )

        self.assertEqual(calls, [8192, 4096])
        self.assertEqual(result["recommendation"]["context_size"], 4096)
        self.assertEqual(result["recommendation"]["capacity_status"], "pass")
        self.assertTrue(result["recommendation"]["requires_host_measurement"])

    def test_recommend_profile_uses_gpu_moe_only_after_cpu_baseline_and_vulkan_preflight_pass(self):
        baseline = {
            "capacity": {
                "status": "pass",
                "execution_profile": "qwen3next_mmap_cpu_moe_demand_paged",
                "context_size": 2048,
                "gpu_layers": 0,
                "moe_cache_mib": 0,
                "moe_cache_cpu_share": 0.0,
                "vram_available_bytes": 4 * 1024 ** 3,
            },
            "prerequisites": {"vulkan_ready": True},
        }
        experimental = {
            "capacity": {
                "status": "pass",
                "execution_profile": "qwen3next_mmap_cpu_moe_demand_paged",
                "context_size": 2048,
                "gpu_layers": 4,
                "moe_cache_mib": 256,
                "moe_cache_cpu_share": 0.0,
                "vram_available_bytes": 4 * 1024 ** 3,
                "gpu_memory_required_estimate_bytes": 2 * 1024 ** 3,
            },
            "prerequisites": {"vulkan_ready": True},
        }
        with mock.patch.object(self.manager, "preflight", side_effect=[baseline, experimental]) as preflight:
            result = self.manager.recommend_profile("tiny.gguf", [self.ai_root / "Models"])

        self.assertEqual(preflight.call_count, 2)
        self.assertEqual(preflight.call_args_list[0].kwargs, {
            "context_size": 2048, "gpu_layers": 0, "moe_cache_mib": 0,
            "moe_cache_cpu_share": 0.0, "speculative_mode": "off",
        })
        self.assertEqual(preflight.call_args_list[1].kwargs, {
            "context_size": 2048, "gpu_layers": 4, "moe_cache_mib": 256,
            "moe_cache_cpu_share": 0.0, "speculative_mode": "off",
        })
        self.assertEqual(result["recommendation"]["profile_id"], "qwen3next-vulkan-moe-cache")
        self.assertEqual(result["recommendation"]["gpu_layers"], 4)
        self.assertEqual(result["recommendation"]["moe_cache_mib"], 256)
        self.assertTrue(result["recommendation"]["requires_host_measurement"])

    def test_recommend_profile_uses_maximum_preflight_approved_generic_vulkan_layers(self):
        def preflight(_path, _roots, *, context_size, gpu_layers, **_kwargs):
            if gpu_layers == 0:
                return {
                    "capacity": {
                        "status": "pass",
                        "execution_profile": "generic_gguf_resident",
                        "context_size": context_size,
                        "gpu_layers": 0,
                        "moe_cache_mib": 0,
                        "moe_cache_cpu_share": 0.0,
                        "vram_available_bytes": 2 * 1024 ** 3,
                    },
                    "prerequisites": {"vulkan_ready": True},
                }
            if gpu_layers > 5:
                raise RuntimeError("llama_insufficient_vram")
            return {
                "capacity": {
                    "status": "pass",
                    "execution_profile": "generic_gguf_resident",
                    "context_size": context_size,
                    "gpu_layers": gpu_layers,
                    "moe_cache_mib": 0,
                    "moe_cache_cpu_share": 0.0,
                    "vram_available_bytes": 2 * 1024 ** 3,
                    "gpu_memory_required_estimate_bytes": 1024 ** 3,
                    "batch_size": 0,
                    "ubatch_size": 0,
                    "kv_cache_type": "f16",
                    "flash_attention": "auto",
                    "radv_perftest": "",
                },
                "prerequisites": {"vulkan_ready": True},
            }

        inspection = {"header": {"architecture": "llama", "block_count": 24}}
        with mock.patch.object(runtime.gguf_inspector, "inspect_gguf_sharded_model", return_value=inspection), \
             mock.patch.object(self.manager, "preflight", side_effect=preflight):
            result = self.manager.recommend_profile(
                "tiny.gguf", [self.ai_root / "Models"], context_size=2048
            )

        recommendation = result["recommendation"]
        self.assertEqual(recommendation["profile_id"], "generic-vulkan-adaptive")
        self.assertEqual(recommendation["gpu_layers"], 5)
        self.assertEqual(recommendation["capacity_status"], "pass")
        self.assertEqual(result["capacity"]["batch_size"], 0)
        self.assertEqual(result["capacity"]["ubatch_size"], 0)
        self.assertTrue(recommendation["requires_host_measurement"])

    def test_recommend_profile_does_not_hide_non_capacity_configuration_errors(self):
        with mock.patch.object(
            self.manager,
            "preflight",
            side_effect=RuntimeError("llama_qwen3next_patch_rebuild_required"),
        ) as preflight:
            with self.assertRaisesRegex(RuntimeError, "llama_qwen3next_patch_rebuild_required"):
                self.manager.recommend_profile("tiny.gguf", [self.ai_root / "Models"])

        preflight.assert_called_once()

    def test_recommend_profile_keeps_cpu_when_vulkan_or_vram_is_unavailable(self):
        baseline = {
            "capacity": {
                "status": "pass",
                "execution_profile": "qwen3next_mmap_cpu_moe_demand_paged",
                "context_size": 2048,
                "gpu_layers": 0,
                "moe_cache_mib": 0,
                "moe_cache_cpu_share": 0.0,
                "vram_available_bytes": 0,
            },
            "prerequisites": {"vulkan_ready": False},
        }
        with mock.patch.object(self.manager, "preflight", return_value=baseline) as preflight:
            result = self.manager.recommend_profile("tiny.gguf", [self.ai_root / "Models"])

        preflight.assert_called_once()
        self.assertEqual(result["recommendation"]["profile_id"], "qwen3next-cpu-demand-paged")
        self.assertEqual(result["recommendation"]["gpu_layers"], 0)
        self.assertEqual(result["recommendation"]["moe_cache_mib"], 0)

    def test_recommend_profile_reduces_context_only_when_capacity_reports_pressure(self):
        def report(_path, _roots, context_size, **kwargs):
            capacity_status = "pressure" if context_size == 2048 else "pass"
            return {
                "capacity": {
                    "status": capacity_status,
                    "execution_profile": "qwen3next_mmap_cpu_moe_demand_paged",
                    "context_size": context_size,
                    "gpu_layers": 0,
                    "moe_cache_mib": 0,
                    "moe_cache_cpu_share": 0.0,
                    "vram_available_bytes": 0,
                },
                "prerequisites": {"vulkan_ready": False},
            }

        with mock.patch.object(self.manager, "preflight", side_effect=report) as preflight:
            result = self.manager.recommend_profile(
                "tiny.gguf", [self.ai_root / "Models"], context_size=2048
            )

        self.assertEqual(preflight.call_count, 2)
        self.assertEqual(preflight.call_args_list[0].kwargs["context_size"], 2048)
        self.assertEqual(preflight.call_args_list[1].kwargs["context_size"], 1024)
        self.assertEqual(result["recommendation"]["context_size"], 1024)
        self.assertEqual(result["recommendation"]["capacity_status"], "pass")

    def test_recommend_profile_preserves_pressure_at_minimum_context_without_hiding_it(self):
        def report(_path, _roots, context_size, **kwargs):
            return {
                "capacity": {
                    "status": "pressure",
                    "execution_profile": "qwen3next_mmap_cpu_moe_demand_paged",
                    "context_size": context_size,
                    "gpu_layers": 0,
                    "moe_cache_mib": 0,
                    "moe_cache_cpu_share": 0.0,
                    "vram_available_bytes": 0,
                },
                "prerequisites": {"vulkan_ready": False},
            }

        with mock.patch.object(self.manager, "preflight", side_effect=report) as preflight:
            result = self.manager.recommend_profile("tiny.gguf", [self.ai_root / "Models"])

        self.assertEqual(
            [call.kwargs["context_size"] for call in preflight.call_args_list],
            [2048, 1024, 512],
        )
        self.assertEqual(result["recommendation"]["context_size"], 512)
        self.assertEqual(result["recommendation"]["capacity_status"], "pressure")
        self.assertTrue(result["recommendation"]["estimate_only"])

    def test_model_identity_is_stable_for_same_root_and_distinct_between_roots(self):
        first = self.manager.model_id_for(self.ai_root / "Models", "tiny.gguf")
        same = self.manager.model_id_for(self.ai_root / "Models", "tiny.gguf")
        other = self.manager.model_id_for(self.ai_root / "OtherModels", "tiny.gguf")
        self.assertEqual(first, same)
        self.assertNotEqual(first, other)
        self.assertTrue(first.startswith("llama.cpp:"))

    def test_upstream_revision_is_immutable_and_versioned(self):
        self.assertEqual(runtime.UPSTREAM_TAG, "b13792")
        self.assertEqual(runtime.UPSTREAM_COMMIT, "4ce0974e706b419540b3b3e94d08210963761654")
        self.assertIn("2ed8d0971bdc7b488dd58d21fd6ce1a0dc2b5737", runtime.LEGACY_UPSTREAM_COMMITS)
        self.assertIn("1579b02545274244eb159d204218d8dfab37baf0", runtime.LEGACY_UPSTREAM_COMMITS)
        self.assertRegex(runtime.UPSTREAM_COMMIT, r"^[0-9a-f]{40}$")

    def test_start_rejects_legacy_upstream_binaries_before_managed_service_actions(self):
        self.manager.server_binary.parent.mkdir(parents=True, exist_ok=True)
        for binary in (self.manager.server_binary, self.manager.cli_binary):
            binary.write_text("#!/bin/sh" + chr(10), encoding="utf-8")
            binary.chmod(0o755)
        with mock.patch.object(
            self.manager,
            "_read_executor_marker",
            return_value="2ed8d0971bdc7b488dd58d21fd6ce1a0dc2b5737",
        ):
            with self.assertRaisesRegex(RuntimeError, "llama_runtime_revision_mismatch"):
                self.manager.start(
                    self.ai_root / "not-opened.gguf", [self.ai_root],
                    context_size=2048, gpu_layers=0,
                )

    def test_runtime_unit_can_opt_into_resident_user_session_start(self):
        model = self.ai_root / "small.gguf"
        model.write_bytes(b"GGUF-fixture")
        roots = [self.ai_root]
        self.manager.server_binary.parent.mkdir(parents=True, exist_ok=True)
        self.manager.server_binary.write_text("#!/bin/sh" + chr(10), encoding="utf-8")
        self.manager.server_binary.chmod(0o755)
        self.manager._write_runtime_unit(
            model, roots, 2048, 0, 3 * 1024 ** 3, resident_mode=True,
        )
        unit = self.manager.unit_path.read_text(encoding="utf-8")
        self.assertIn("Restart=on-failure", unit)
        self.assertIn("RestartSec=5", unit)
        self.assertIn("[Install]", unit)
        self.assertIn("WantedBy=default.target", unit)
        self.assertIn("RequiresMountsFor=", unit)
        self.assertNotIn("After=default.target", unit)
        self.assertIn("StartLimitBurst=3", unit)
        self.assertIn("ExecStartPre=", unit)
        self.assertIn("--resident-pre-start", unit)
        self.assertIn("ExecStartPost=", unit)
        self.assertIn("--resident-post-start", unit)
        if shutil.which("systemd-analyze"):
            verified = subprocess.run(
                ["systemd-analyze", "verify", str(self.manager.unit_path)],
                capture_output=True, text=True, check=False, timeout=10,
            )
            self.assertEqual(verified.returncode, 0, verified.stderr + verified.stdout)


    def test_warmup_records_first_fragment_and_never_persists_generated_content(self):
        state = {
            "model_id": "llama.cpp:test:model.gguf",
            "model_relative_path": "model.gguf",
            "resident_mode": False,
            "last_smoke_test": {
                "status": "passed",
                "model_id": "llama.cpp:test:model.gguf",
            },
        }
        self.manager._read_state = lambda: dict(state)
        self.manager._unit_owned = lambda *_args: True
        self.manager._systemd_state = lambda *_args: "active"
        self.manager._server_health = lambda: True

        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return None
            def __iter__(self):
                return iter([
                    b'data: {"choices":[{"delta":{"content":"def "}}]}\n',
                    b'data: {"choices":[{"delta":{"content":"soma(a,b):"}}]}\n',
                    b'data: [DONE]\n',
                ])

        class Opener:
            def open(self, *_args, **_kwargs):
                return Response()

        self.manager._opener = Opener()
        result = self.manager.warmup(timeout=5)
        self.assertEqual(result["status"], "passed")
        self.assertGreaterEqual(result["first_fragment_ms"], 0)
        self.assertGreaterEqual(result["duration_ms"], result["first_fragment_ms"])
        self.assertFalse(result["content_persisted"])
        persisted = json.loads(self.manager.state_path.read_text(encoding="utf-8"))
        self.assertEqual(persisted["last_warmup"]["status"], "passed")
        self.assertNotIn("response", persisted["last_warmup"])
        self.assertNotIn("prompt", persisted["last_warmup"])

    def test_warmup_enables_resident_session_only_after_successful_stream(self):
        state = {
            "model_id": "llama.cpp:test:resident.gguf",
            "model_relative_path": "resident.gguf",
            "resident_mode": True,
            "last_smoke_test": {
                "status": "passed",
                "model_id": "llama.cpp:test:resident.gguf",
            },
        }
        self.manager._read_state = lambda: dict(state)
        self.manager._unit_owned = lambda *_args: True
        self.manager._systemd_state = lambda *_args: "active"
        self.manager._server_health = lambda: True
        self.manager._enable_resident_unit = lambda: (True, "")

        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return None
            def __iter__(self):
                return iter([b'data: {"choices":[{"delta":{"content":"x"}}]}\n', b'data: [DONE]\n'])

        class Opener:
            def open(self, *_args, **_kwargs):
                return Response()

        self.manager._opener = Opener()
        result = self.manager.warmup(timeout=5)
        self.assertEqual(result["status"], "passed")
        self.assertTrue(result["resident_enabled"])
        persisted = json.loads(self.manager.state_path.read_text(encoding="utf-8"))
        self.assertTrue(persisted["resident_enabled"])
        self.assertTrue(persisted["autostart"])

    def test_start_rejects_non_boolean_resident_mode(self):
        with self.assertRaisesRegex(ValueError, "llama_invalid_resident_mode"):
            self.manager.start("unused.gguf", [], resident_mode="yes")

    def test_resident_pre_start_invalidates_readiness_from_previous_session(self):
        self.manager.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.manager._write_state(
            "running",
            resident_mode=True,
            last_smoke_test={"status": "passed", "model_id": "old"},
            last_warmup={"status": "passed", "model_id": "old"},
        )
        self.manager._unit_owned = lambda *_args: True
        self.manager._systemctl = lambda *_args, **_kwargs: type(
            "Result", (), {"returncode": 0, "stdout": "enabled", "stderr": ""}
        )()
        self.assertEqual(self.manager._resident_pre_start(), 0)
        state = self.manager._read_state()
        self.assertEqual(state["last_smoke_test"]["status"], "not_run")
        self.assertEqual(state["last_warmup"]["status"], "pending")
        self.assertTrue(state["resident_enabled"])

    def test_resident_post_start_runs_smoke_and_warmup_after_health(self):
        self.manager._read_state = lambda: {"resident_mode": True}
        self.manager._server_health = lambda: True
        called = []
        self.manager.smoke_test = lambda: called.append("smoke-warmup")
        self.assertEqual(self.manager._resident_post_start(), 0)
        self.assertEqual(called, ["smoke-warmup"])

    def test_enable_residency_requires_both_quality_gates(self):
        self.manager._read_state = lambda: {
            "resident_mode": True,
            "last_smoke_test": {"status": "passed"},
            "last_warmup": {"status": "failed"},
        }
        result = self.manager.enable_residency()
        self.assertFalse(result["resident_enabled"])
        self.assertEqual(result["error"], "llama_residency_quality_gates_not_passed")

    def test_enable_residency_persists_only_after_smoke_and_warmup_pass(self):
        self.manager.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.manager._write_state(
            "running", resident_mode=True,
            last_smoke_test={"status": "passed"},
            last_warmup={"status": "passed"},
        )
        self.manager._resident_unit_is_enabled = lambda: False
        self.manager._enable_resident_unit = lambda: (True, "")
        self.manager._server_health = lambda: True
        result = self.manager.enable_residency()
        self.assertTrue(result["resident_enabled"])
        self.assertTrue(result["resident_ready"])
        stored = self.manager._read_state()
        self.assertTrue(stored["resident_enabled"])
        self.assertTrue(stored["autostart"])



if __name__ == "__main__":
    unittest.main()
