from __future__ import annotations

import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import team_execution_runtime


class TeamExecutionRuntimeTests(unittest.TestCase):
    def _runtime(self, *, gpu_options=None, initial_models=None, think_enabled=False):
        state = {
            "models": list(initial_models or []),
            "unload_calls": [],
            "options": [],
            "think_values": [],
            "memory_calls": 0,
        }

        def ps_reader():
            return {"models": list(state["models"])}

        def generate(model, messages, **kwargs):
            state["options"].append(dict(kwargs.get("options") or {}))
            state["think_values"].append(kwargs.get("think"))
            return {
                "content": "ok",
                "metrics": {
                    "prompt_eval_count": 24,
                    "prompt_eval_duration_ns": 200_000_000,
                    "prompt_eval_cached_count": 8,
                    "observed_prompt_tokens_per_second": 120.0,
                    "eval_count": 4,
                    "eval_duration_ns": 2_000_000_000,
                    "observed_output_tokens_per_second": 2.0,
                },
            }

        def memory_reader():
            state["memory_calls"] += 1
            return {
                "system_ram": {
                    "total_bytes": 16 * 1024**3,
                    "available_bytes": (8 - state["memory_calls"] // 2) * 1024**3,
                },
                "ollama_models": {"available": True, "count": len(state["models"])},
            }

        def unload(model):
            state["unload_calls"].append(model)
            state["models"] = [item for item in state["models"] if item.get("name") != model]

        runtime = team_execution_runtime.TeamExecutionRuntime(
            generate,
            gpu_snapshot_reader=lambda: {"detected": True, "gpu_busy_percent": 15},
            gpu_options_reader=gpu_options or (lambda _snapshot: {"num_gpu": -1}),
            ps_reader=ps_reader,
            placement_reader=lambda payload, model: (
                {"available": True, "model": model, "gpu_offload_percent": 58.0,
                 "model_vram_bytes": 5, "model_size_bytes": 9}
                if any(item.get("name") == model for item in payload.get("models", []))
                else {"available": False, "reason": "model_not_resident"}
            ),
            memory_snapshot_reader=memory_reader,
            unload_model=unload,
            think_enabled=think_enabled,
        )
        return runtime, state

    def test_think_flag_is_forwarded_to_every_sequential_inference(self):
        runtime, state = self._runtime(think_enabled=True)
        first = runtime.generate("qwen3:4b", [{"role": "user", "content": "plan"}], options={})
        second = runtime.generate("qwen3:4b", [{"role": "user", "content": "review"}], options={})
        self.assertEqual(state["think_values"], [True, True])
        self.assertEqual(first["metrics"]["eval_duration_ns"], 2_000_000_000)
        self.assertEqual(second["metrics"]["eval_count"], 4)

    def test_think_disabled_is_explicit_for_every_sequential_inference(self):
        runtime, state = self._runtime(think_enabled=False)
        runtime.generate("qwen3:4b", [{"role": "user", "content": "direct"}], options={})
        self.assertEqual(state["think_values"], [False])

    def test_partial_gpu_capacity_requests_offload_not_cpu_only(self):
        model = "qwen3.5:9b"
        runtime, state = self._runtime(
            initial_models=[{"name": model, "size": 9, "size_vram": 5}],
        )
        result = runtime.generate(
            model, [{"role": "user", "content": "test"}],
            options={"num_ctx": 8192, "num_predict": 512, "num_gpu": 0},
        )
        self.assertEqual(state["options"][0]["num_gpu"], -1)
        metrics = result["metrics"]["team_runtime"]
        self.assertTrue(metrics["gpu_offload_requested"])
        self.assertEqual(metrics["ollama_model_placement"]["gpu_offload_percent"], 58.0)
        self.assertEqual(metrics["keep_alive"], "5m")
        self.assertEqual(metrics["generation_metrics"]["prompt_eval_count"], 24)
        self.assertEqual(metrics["generation_metrics"]["observed_prompt_tokens_per_second"], 120.0)

    def test_thermal_policy_leaves_placement_automatic_without_cpu_override(self):
        runtime, state = self._runtime(
            gpu_options=lambda _snapshot: {},
            initial_models=[{"name": "qwen3:4b", "size": 9, "size_vram": 0}],
        )
        runtime.generate(
            "qwen3:4b", [{"role": "user", "content": "test"}],
            options={"num_ctx": 4096, "num_predict": 256, "num_gpu": 0},
        )
        self.assertNotIn("num_gpu", state["options"][0])

    def test_team_session_unloads_runner_and_verifies_absence(self):
        model = "qwen3:4b"
        runtime, state = self._runtime(
            initial_models=[{"name": model, "size": 9, "size_vram": 5}],
        )
        runtime.generate(model, [{"role": "user", "content": "test"}], options={})
        report = runtime.close()
        self.assertEqual(report["status"], "unloaded_verified")
        self.assertFalse(report["resident_after_unload"])
        self.assertEqual(state["unload_calls"], [model])
        self.assertEqual(report["inference_count"], 1)
        self.assertEqual(report["generation_summary"]["eval_count"], 4)
        self.assertEqual(report["generation_summary"]["eval_duration_ns"], 2_000_000_000)
        self.assertEqual(report["generation_summary"]["observed_output_tokens_per_second"], 2.0)
        self.assertEqual(report["generation_summary"]["prompt_eval_count"], 24)
        self.assertEqual(report["generation_summary"]["prompt_eval_duration_ns"], 200_000_000)
        self.assertEqual(report["generation_summary"]["prompt_eval_cached_count"], 8)
        self.assertEqual(report["generation_summary"]["observed_prompt_tokens_per_second"], 120.0)
        self.assertIn("memory_before_unload", report)
        self.assertIn("memory_after_unload", report)

    def test_one_shared_model_is_enforced_for_entire_sequence(self):
        runtime, _state = self._runtime()
        runtime.generate("qwen3:4b", [], options={})
        with self.assertRaisesRegex(
            team_execution_runtime.TeamExecutionRuntimeError,
            "team_runtime_shared_model_changed",
        ):
            runtime.generate("llama3.2:3b", [], options={})

    def test_controller_persists_resource_report_after_cancelled_or_failed_run(self):
        model = "qwen3:4b"
        state = {"models": [{"name": model, "size": 9, "size_vram": 5}], "reports": []}

        class Workspace:
            def run_team(self, message, **kwargs):
                kwargs["generate"](model, [], options={})
                raise RuntimeError("simulated_team_cancelled")

            def list_team_sessions(self, limit=50):
                return {"sessions": [{
                    "id": "a" * 32,
                    "conversation_id": "b" * 32,
                    "message": "cancel this run",
                    "created_at": "2099-01-01T00:00:00+00:00",
                }]}

            def record_team_resource_lifecycle(self, session_id, report):
                state["reports"].append((session_id, report))
                return {"session": {"id": session_id}}

        controller = team_execution_runtime.TeamExecutionController(
            generate=lambda *_args, **_kwargs: {"content": "unused", "metrics": {}},
            gpu_snapshot_reader=lambda: {"detected": True},
            gpu_options_reader=lambda _snapshot: {"num_gpu": -1},
            ps_reader=lambda: {"models": list(state["models"])},
            placement_reader=lambda payload, selected: {"available": False, "reason": "model_not_resident"},
            memory_snapshot_reader=lambda: {"system_ram": {"available_bytes": 6 * 1024**3}},
            unload_model=lambda selected: state["models"].clear(),
        )
        with self.assertRaisesRegex(RuntimeError, "simulated_team_cancelled"):
            controller.run(
                workspace=Workspace(),
                message="cancel this run",
                available_models=[{"name": model, "ready": True, "size_bytes": 2}],
            )
        self.assertEqual(len(state["reports"]), 1)
        self.assertEqual(state["reports"][0][0], "a" * 32)
        self.assertEqual(state["reports"][0][1]["status"], "unloaded_verified")

    def test_memory_reader_reports_cgroup_memory_without_mixing_metrics(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            proc = root / "proc"
            (proc / "123").mkdir(parents=True)
            (proc / "123" / "status").write_text("VmRSS:\t1024 kB\n", encoding="ascii")
            (proc / "123" / "cgroup").write_text("0::/system.slice/ollama.service\n", encoding="ascii")
            cgroup = root / "cgroup" / "system.slice" / "ollama.service"
            cgroup.mkdir(parents=True)
            (cgroup / "memory.current").write_text(str(900 * 1024**2), encoding="ascii")
            (cgroup / "memory.peak").write_text(str(1100 * 1024**2), encoding="ascii")
            (cgroup / "memory.stat").write_text("anon 600\nfile 200\nkernel 100\n", encoding="ascii")
            meminfo = root / "meminfo"
            meminfo.write_text("MemTotal: 16000000 kB\nMemAvailable: 8000000 kB\n", encoding="ascii")
            result = team_execution_runtime.read_system_memory_snapshot(
                server_environment_reader=lambda: {"pid": 123},
                ps_reader=lambda: {"models": [{
                    "name": "qwen3:4b", "size": 9 * 1024**3, "size_vram": 5 * 1024**3,
                }]},
                proc_root=proc,
                meminfo_path=meminfo,
                cgroup_root=root / "cgroup",
            )
        self.assertEqual(result["ollama_server_cgroup"]["current_bytes"], 900 * 1024**2)
        self.assertEqual(result["ollama_server_process"]["rss_bytes"], 1024 * 1024)
        self.assertEqual(result["ollama_models"]["host_resident_model_bytes"], 4 * 1024**3)
        self.assertTrue(result["memory_semantics"]["measurements_are_not_additive"])

    def test_close_is_idempotent(self):
        runtime, _state = self._runtime(
            initial_models=[{"name": "qwen3:4b", "size": 9, "size_vram": 5}],
        )
        runtime.generate("qwen3:4b", [], options={})
        self.assertEqual(runtime.close(), runtime.close())

    def test_memory_snapshot_separates_host_model_memory_from_ram_available(self):
        with tempfile.TemporaryDirectory() as temporary:
            proc = Path(temporary) / "proc"
            (proc / "123").mkdir(parents=True)
            (proc / "123" / "status").write_text(
                "Name:\tollama\nVmRSS:\t512 kB\nVmHWM:\t600 kB\n",
                encoding="ascii",
            )
            meminfo = Path(temporary) / "meminfo"
            meminfo.write_text(
                "MemTotal:       16384000 kB\nMemAvailable:   8192000 kB\nSReclaimable:    512000 kB\n",
                encoding="ascii",
            )
            result = team_execution_runtime.read_system_memory_snapshot(
                server_environment_reader=lambda: {"pid": 123},
                ps_reader=lambda: {"models": [{
                    "name": "qwen3:4b", "size": 9 * 1024**3, "size_vram": 5 * 1024**3,
                    "context_length": 8192,
                }]},
                proc_root=proc,
                meminfo_path=meminfo,
            )
        self.assertEqual(result["system_ram"]["available_bytes"], 8192000 * 1024)
        self.assertEqual(result["ollama_server_process"]["rss_bytes"], 512 * 1024)
        self.assertEqual(
            result["ollama_models"]["host_resident_model_bytes"],
            4 * 1024**3,
        )


    def test_concurrent_generate_calls_are_serialized_at_runtime_boundary(self):
        model = "qwen3:4b"
        state = {
            "models": [{"name": model, "size": 9, "size_vram": 5}],
            "active": 0,
            "max_active": 0,
            "calls": 0,
            "unload_calls": [],
        }
        guard = threading.Lock()
        first_started = threading.Event()
        release = threading.Event()

        def generate(_model, _messages, **_kwargs):
            with guard:
                state["active"] += 1
                state["calls"] += 1
                state["max_active"] = max(state["max_active"], state["active"])
            first_started.set()
            try:
                release.wait(timeout=3)
                return {
                    "content": "ok",
                    "metrics": {"eval_count": 2, "eval_duration_ns": 1_000_000_000},
                }
            finally:
                with guard:
                    state["active"] -= 1

        def unload(selected):
            state["unload_calls"].append(selected)
            state["models"] = []

        runtime = team_execution_runtime.TeamExecutionRuntime(
            generate,
            gpu_snapshot_reader=lambda: {"detected": True},
            gpu_options_reader=lambda _snapshot: {},
            ps_reader=lambda: {"models": list(state["models"])},
            placement_reader=lambda _payload, selected: {"available": True, "model": selected},
            memory_snapshot_reader=lambda: {"available": True},
            unload_model=unload,
        )
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(runtime.generate, model, [], options={})
            self.assertTrue(first_started.wait(timeout=1))
            second = executor.submit(runtime.generate, model, [], options={})
            time.sleep(0.05)
            with guard:
                self.assertEqual(state["calls"], 1)
                self.assertEqual(state["max_active"], 1)
            release.set()
            first.result(timeout=2)
            second.result(timeout=2)
        self.assertEqual(state["calls"], 2)
        self.assertEqual(state["max_active"], 1)
        runtime.close()

    def test_configured_server_parallelism_requires_readable_explicit_ollama_setting(self):
        reader = team_execution_runtime.TeamExecutionController._configured_server_parallelism
        self.assertEqual(reader(None)[0], 1)
        self.assertEqual(reader(lambda: {"readable": False, "environment": {}})[0], 1)
        self.assertEqual(reader(lambda: {"readable": True, "environment": {}})[0], 1)
        self.assertEqual(
            reader(lambda: {"readable": True, "environment": {"OLLAMA_NUM_PARALLEL": "0"}})[0],
            1,
        )
        self.assertEqual(
            reader(lambda: {"readable": True, "environment": {"OLLAMA_NUM_PARALLEL": "2"}})[0],
            2,
        )
        self.assertEqual(
            reader(lambda: {"readable": True, "environment": {"OLLAMA_NUM_PARALLEL": "9"}})[0],
            4,
        )

    def test_configured_parallel_generation_drains_all_slots_before_unload(self):
        model = "qwen3:4b"
        state = {
            "models": [{"name": model, "size": 9, "size_vram": 5}],
            "active": 0,
            "max_active": 0,
            "unload_calls": [],
        }
        guard = threading.Lock()
        both_started = threading.Event()
        release = threading.Event()
        unload_started = threading.Event()

        def generate(_model, _messages, **_kwargs):
            with guard:
                state["active"] += 1
                state["max_active"] = max(state["max_active"], state["active"])
                if state["active"] == 2:
                    both_started.set()
            try:
                release.wait(timeout=3)
                return {
                    "content": "ok",
                    "metrics": {"eval_count": 2, "eval_duration_ns": 1_000_000_000},
                }
            finally:
                with guard:
                    state["active"] -= 1

        def unload(selected):
            state["unload_calls"].append(selected)
            unload_started.set()
            state["models"] = []

        runtime = team_execution_runtime.TeamExecutionRuntime(
            generate,
            gpu_snapshot_reader=lambda: {"detected": True},
            gpu_options_reader=lambda _snapshot: {},
            ps_reader=lambda: {"models": list(state["models"])},
            placement_reader=lambda _payload, selected: {"available": True, "model": selected},
            memory_snapshot_reader=lambda: {"available": True},
            unload_model=unload,
            max_concurrent_generations=2,
        )
        with ThreadPoolExecutor(max_workers=3) as executor:
            first = executor.submit(runtime.generate, model, [], options={})
            second = executor.submit(runtime.generate, model, [], options={})
            self.assertTrue(both_started.wait(timeout=1), "both configured inference slots should run")
            with guard:
                self.assertEqual(state["max_active"], 2)
            close = executor.submit(runtime.close)

            deadline = time.monotonic() + 1
            closed_gate = False
            while time.monotonic() < deadline:
                with runtime._lock:
                    closed_gate = runtime._closed
                if closed_gate:
                    break
                time.sleep(0.005)
            self.assertTrue(closed_gate, "close must stop new inference admission immediately")
            with self.assertRaises(team_execution_runtime.TeamExecutionRuntimeError):
                runtime.generate(model, [], options={})
            release.set()
            first.result(timeout=2)
            second.result(timeout=2)
            report = close.result(timeout=2)

        self.assertEqual(report["status"], "unloaded_verified")
        self.assertEqual(report["max_concurrent_generations"], 2)
        self.assertEqual(report["inference_count"], 2)
        self.assertEqual(state["max_active"], 2)
        self.assertEqual(state["unload_calls"], [model])
        self.assertTrue(unload_started.is_set())

    def test_close_waits_for_active_generation_and_concurrent_close_unloads_once(self):
        model = "qwen3:4b"
        state = {
            "models": [{"name": model, "size": 9, "size_vram": 5}],
            "unload_calls": [],
        }
        generation_started = threading.Event()
        release_generation = threading.Event()
        unload_started = threading.Event()
        release_unload = threading.Event()

        def generate(_model, _messages, **_kwargs):
            generation_started.set()
            release_generation.wait(timeout=3)
            return {
                "content": "ok",
                "metrics": {"eval_count": 4, "eval_duration_ns": 2_000_000_000},
            }

        def unload(selected):
            state["unload_calls"].append(selected)
            unload_started.set()
            release_unload.wait(timeout=3)
            state["models"] = []

        runtime = team_execution_runtime.TeamExecutionRuntime(
            generate,
            gpu_snapshot_reader=lambda: {"detected": True},
            gpu_options_reader=lambda _snapshot: {},
            ps_reader=lambda: {"models": list(state["models"])},
            placement_reader=lambda _payload, selected: {"available": True, "model": selected},
            memory_snapshot_reader=lambda: {"available": True},
            unload_model=unload,
        )
        with ThreadPoolExecutor(max_workers=3) as executor:
            inference = executor.submit(runtime.generate, model, [], options={})
            self.assertTrue(generation_started.wait(timeout=1))
            first_close = executor.submit(runtime.close)

            deadline = time.monotonic() + 1
            closed_gate = False
            while time.monotonic() < deadline:
                with runtime._lock:
                    closed_gate = runtime._closed
                if closed_gate:
                    break
                time.sleep(0.005)
            self.assertTrue(closed_gate, "close must stop accepting new inference immediately")
            second_close = executor.submit(runtime.close)
            time.sleep(0.05)
            self.assertFalse(unload_started.is_set(), "runner must not unload during an active inference")
            self.assertEqual(state["unload_calls"], [])

            release_generation.set()
            inference.result(timeout=2)
            self.assertTrue(unload_started.wait(timeout=1))
            self.assertEqual(state["unload_calls"], [model])
            release_unload.set()
            first_report = first_close.result(timeout=2)
            second_report = second_close.result(timeout=2)

        self.assertEqual(first_report, second_report)
        self.assertEqual(first_report["status"], "unloaded_verified")
        self.assertEqual(first_report["inference_count"], 1)
        self.assertEqual(first_report["generation_summary"]["eval_count"], 4)
        self.assertEqual(state["unload_calls"], [model])



if __name__ == "__main__":
    unittest.main()
