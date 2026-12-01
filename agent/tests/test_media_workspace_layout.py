import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model_organization


class MediaWorkspaceLayoutTests(unittest.TestCase):
    def test_layout_prepares_separate_media_staging_registry_and_runtimes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            created = model_organization.create_layout(root)
            expected = (
                "Models/Downloads/TTS",
                "Models/Downloads/Image",
                "Models/Registry/TTS",
                "Models/Registry/Image",
                "Executors/TTS/Kokoro",
                "Executors/TTS/F5-TTS",
                "Executors/Image/Diffusers",
                "Executors/Image/ComfyUI",
                "Environments/TTS",
                "Environments/Image",
                "Environments/MediaDownloader",
                "Caches/PyTorch",
                "Executors/Ollama/models",
            )
            for relative in expected:
                with self.subTest(path=relative):
                    self.assertTrue((root / relative).is_dir())
            self.assertEqual(len(created), len(model_organization.LAYOUT))

    def test_layout_does_not_create_fake_model_installations(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            model_organization.create_layout(root)
            self.assertEqual(list((root / "Models/Downloads/TTS").iterdir()), [])
            self.assertEqual(list((root / "Models/Downloads/Image").iterdir()), [])
            self.assertFalse((root / "Models/Registry/TTS/installed.json").exists())
            self.assertFalse((root / "Models/Registry/Image/installed.json").exists())


if __name__ == "__main__":
    unittest.main()
