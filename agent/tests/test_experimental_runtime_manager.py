import tempfile
import unittest
import sys
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import experimental_runtime_manager as manager


class ExperimentalRuntimeManagerTests(unittest.TestCase):
    def test_pinned_artifacts_have_valid_sha256_and_expected_metadata(self):
        self.assertEqual(len(manager.RUNTIME_SHA256), 64)
        self.assertEqual(len(manager.MODEL_SHA256), 64)
        self.assertEqual(manager.RUNTIME_VERSION, "1.8.5")
        self.assertEqual(manager.MODEL_QUANT, "UD-Q2_K_XL")
        self.assertEqual(manager.MODEL_SIZE_BYTES, 11_787_538_848)
        self.assertIn("rustingstrata-linux-x86_64", manager.RUNTIME_URL)
        self.assertIn(manager.MODEL_FILENAME, manager.MODEL_URL)

    def test_manager_keeps_artifacts_inside_experimental_ai_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            ai_root = Path(temporary) / "AI"
            instance = manager.ExperimentalRuntimeManager(ai_root)
            state = instance.status()
            self.assertFalse(state["runtime"]["installed"])
            self.assertFalse(state["model"]["installed"])
            self.assertFalse(state["server"]["running"])
            self.assertTrue(state["storage"]["path"].startswith(str(ai_root.resolve())))
            self.assertEqual(
                instance.runtime_path,
                ai_root.resolve() / "Models" / "Experimental" / "RustingStrata" / "runtime" / "rustingstrata",
            )

    def test_server_refuses_to_start_without_verified_artifacts(self):
        with tempfile.TemporaryDirectory() as temporary:
            instance = manager.ExperimentalRuntimeManager(Path(temporary) / "AI")
            with self.assertRaisesRegex(RuntimeError, "experimental_runtime_not_installed"):
                instance.start_server()

    def test_server_uses_q8_kv_cache_to_reduce_gpu_memory_pressure(self):
        with tempfile.TemporaryDirectory() as temporary:
            instance = manager.ExperimentalRuntimeManager(Path(temporary) / "AI")

            class Process:
                pid = 12345
                def poll(self):
                    return None

            process = Process()
            capacity_plan = {
                "status": "approved",
                "selected_context_tokens": 4096,
                "kv_safe_budget_bytes": 512 * 1024 * 1024,
                "estimate_only": True,
            }
            with mock.patch.object(instance, "_runtime_installed", return_value=True), \
                 mock.patch.object(instance, "_model_installed", return_value=True), \
                 mock.patch.object(instance, "_adaptive_context_plan", return_value=capacity_plan), \
                 mock.patch.object(manager.socket, "create_connection", side_effect=OSError("not listening")), \
                 mock.patch.object(manager.subprocess, "Popen", return_value=process) as popen, \
                 mock.patch.object(manager.time, "sleep"):
                result = instance.start_server()

            command = popen.call_args.args[0]
            self.assertIn("--kv", command)
            self.assertEqual(command[command.index("--kv") + 1], "q8")
            self.assertEqual(command[command.index("--ctx") + 1], "4096")
            self.assertEqual(result["url"], manager.SERVER_URL)
            self.assertEqual(result["context_tokens"], 4096)
            self.assertEqual(result["capacity_plan"]["status"], "approved")
            if instance._log_handle is not None:
                instance._log_handle.close()

    def test_download_speed_is_sampled_and_smoothed_in_bytes_per_second(self):
        with tempfile.TemporaryDirectory() as temporary:
            instance = manager.ExperimentalRuntimeManager(Path(temporary) / "AI")
            instance._jobs["model"] = {
                "job_id": "test",
                "kind": "model",
                "status": "running",
                "downloaded_bytes": 0,
                "total_bytes": 20 * 1024 * 1024,
                "progress": 0.0,
                "speed_bytes_per_second": 0.0,
            }
            instance._reset_download_speed("model", 0, now=10.0)

            first_sample = 4 * 1024 * 1024
            self.assertTrue(instance._record_download_progress("model", first_sample, now=11.0))
            first_rate = instance._jobs["model"]["speed_bytes_per_second"]
            self.assertAlmostEqual(first_rate, 4 * 1024 * 1024)

            self.assertFalse(instance._record_download_progress("model", 5 * 1024 * 1024, now=11.4))
            second_sample = 6 * 1024 * 1024
            self.assertTrue(instance._record_download_progress("model", second_sample, now=12.0))
            expected = first_rate * 0.65 + 2 * 1024 * 1024 * 0.35
            self.assertAlmostEqual(instance._jobs["model"]["speed_bytes_per_second"], expected)

            state = instance.status()
            self.assertEqual(state["jobs"]["model"]["downloaded_bytes"], second_sample)
            self.assertGreater(state["jobs"]["model"]["speed_updated_at"], 0)

    def test_download_kind_is_allowlisted(self):
        with tempfile.TemporaryDirectory() as temporary:
            instance = manager.ExperimentalRuntimeManager(Path(temporary) / "AI")
            with self.assertRaisesRegex(ValueError, "experimental_invalid_download_kind"):
                instance.start_download("shell-command")


if __name__ == "__main__":
    unittest.main()
