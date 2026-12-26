from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import team_execution_runtime


class TeamExecutionRuntimeTests(unittest.TestCase):
    def _runtime(self, *, gpu_options=None, initial_models=None):
        state = {
            "models": list(initial_models or []),
            "unload_calls": [],
            "options": [],
            "memory_calls": 0,
        }

        def ps_reader():
            return {"models": list(state["models"])}

        def generate(model, messages, **kwargs):
            state["options"].append(dict(kwargs.get("options") or {}))
            return {"content": "ok", "metrics": {"eval_count": 4}}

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
        )
        return runtime, state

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
                "Name:\tollama\\nVmRSS:\t512 kB\\nVmHWM:\t600 kB\\n",
                encoding="ascii",
            )
            meminfo = Path(temporary) / "meminfo"
            meminfo.write_text(
                "MemTotal:       16384000 kB\\nMemAvailable:   8192000 kB\\nSReclaimable:    512000 kB\\n",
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


if __name__ == "__main__":
    unittest.main()
