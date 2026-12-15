import tempfile
import unittest
import sys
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

    def test_download_kind_is_allowlisted(self):
        with tempfile.TemporaryDirectory() as temporary:
            instance = manager.ExperimentalRuntimeManager(Path(temporary) / "AI")
            with self.assertRaisesRegex(ValueError, "experimental_invalid_download_kind"):
                instance.start_download("shell-command")


if __name__ == "__main__":
    unittest.main()
