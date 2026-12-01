import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import media_model_manager as media


class MediaManifestTests(unittest.TestCase):
    def test_manifest_only_contains_allowlisted_model_repositories(self):
        self.assertEqual(len(media.MEDIA_MODELS["tts"]), 7)
        self.assertEqual(len(media.MEDIA_MODELS["image"]), 9)
        for category, items in media.MEDIA_MODELS.items():
            for model_id, definition in items.items():
                with self.subTest(category=category, model_id=model_id):
                    self.assertRegex(model_id, r"^[a-z0-9-]+$")
                    self.assertRegex(definition["repo_id"], r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
                    self.assertTrue(definition["source"].startswith("https://huggingface.co/"))

    def test_unselected_voice_engines_are_not_misrepresented_as_weight_repositories(self):
        all_names = {item["name"] for items in media.MEDIA_MODELS.values() for item in items.values()}
        self.assertNotIn("Piper TTS", all_names)
        self.assertNotIn("eSpeak NG", all_names)

    def test_invalid_category_and_model_id_are_rejected(self):
        manager = media.MediaDownloadManager(Path("/tmp/ialocal-test"), Path(__file__).resolve().parents[1])
        with self.assertRaises(KeyError):
            manager._definition("image", "../../outside")
        with self.assertRaises(KeyError):
            manager._definition("unknown", "flux-1-dev")

    def test_job_id_path_is_confined(self):
        manager = media.MediaDownloadManager(Path("/tmp/ialocal-test"), Path(__file__).resolve().parents[1])
        with self.assertRaises(ValueError):
            manager._state_path("../outside")

    def test_downloaded_bytes_ignore_symlinks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "weights.bin").write_bytes(b"12345")
            try:
                (root / "outside-link").symlink_to(root / "weights.bin")
            except OSError:
                self.skipTest("symlinks are unavailable")
            size, files = media._directory_bytes(root)
            self.assertEqual(size, 5)
            self.assertEqual(files, 1)


class MediaDownloadWorkflowTests(unittest.TestCase):
    def test_start_places_image_snapshot_in_exact_installer_folder_and_does_not_persist_token(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            agent_dir = Path(__file__).resolve().parents[1]
            env_python = root / "Environments" / "MediaDownloader" / "bin" / "python"
            env_python.parent.mkdir(parents=True)
            env_python.write_text("#!/bin/sh\n", encoding="utf-8")
            env_python.chmod(0o700)
            manager = media.MediaDownloadManager(root, agent_dir)
            process = SimpleNamespace(pid=12345)
            with mock.patch.object(manager, "_inspect", return_value={
                "ok": True, "revision": "abcdef0123456789", "total_bytes": 1024,
            }), mock.patch.object(media.shutil, "disk_usage", return_value=SimpleNamespace(free=10 * 1024**3)), mock.patch.object(
                media.subprocess, "Popen", return_value=process
            ) as popen:
                result = manager.start("image", "flux-1-schnell", "hf_1234567890abcdefgh")
            expected = root / "Models" / "Downloads" / "Image" / "flux-1-schnell"
            self.assertEqual(Path(result["target"]), expected)
            self.assertEqual(result["status"], "running")
            self.assertTrue(expected.is_dir())
            args, kwargs = popen.call_args
            self.assertNotIn("hf_1234567890abcdefgh", " ".join(args[0]))
            self.assertEqual(kwargs["env"]["HF_TOKEN"], "hf_1234567890abcdefgh")
            state = json.loads((manager.jobs_dir / (result["job_id"] + ".json")).read_text(encoding="utf-8"))
            self.assertNotIn("hf_1234567890abcdefgh", json.dumps(state))
            self.assertIn("Models/Downloads/Image/flux-1-schnell", str(expected))

    def test_completed_download_creates_registry_receipt_in_canonical_tts_folder(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            manager = media.MediaDownloadManager(root, Path(__file__).resolve().parents[1])
            target = root / "Models" / "Downloads" / "TTS" / "kokoro-82m"
            target.mkdir(parents=True)
            (target / "weights.bin").write_bytes(b"weights")
            manager.jobs_dir.mkdir(parents=True)
            job_id = "a" * 32
            media._write_json(manager._state_path(job_id), {
                "job_id": job_id, "category": "tts", "model_id": "kokoro-82m",
                "model": "Kokoro TTS", "repo_id": "hexgrad/Kokoro-82M",
                "revision": "abcdef", "status": "completed", "target": str(target),
                "license": "Apache-2.0", "completed_at": "2026-12-01T00:00:00+00:00",
            })
            result = manager.status(job_id)
            receipt = root / "Models" / "Registry" / "TTS" / "kokoro-82m.json"
            self.assertEqual(result["status"], "completed")
            self.assertTrue(receipt.is_file())
            self.assertEqual(json.loads(receipt.read_text(encoding="utf-8"))["status"], "downloaded")
            self.assertFalse(json.loads(receipt.read_text(encoding="utf-8"))["activated"])

    def test_concurrent_downloads_are_capped_at_two(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            agent_dir = Path(__file__).resolve().parents[1]
            env_python = root / "Environments" / "MediaDownloader" / "bin" / "python"
            env_python.parent.mkdir(parents=True)
            env_python.write_text("#!/bin/sh\\n", encoding="utf-8")
            env_python.chmod(0o700)
            manager = media.MediaDownloadManager(root, agent_dir)
            manager.jobs_dir.mkdir(parents=True)
            for index in range(2):
                media._write_json(manager._state_path(str(index + 1) * 32), {
                    "job_id": str(index + 1) * 32, "category": "image",
                    "model_id": "sdxl-turbo", "status": "running", "pid": 5000 + index,
                })
            with mock.patch.object(media, "_process_alive", return_value=True):
                with self.assertRaisesRegex(RuntimeError, "media_download_concurrency_limit"):
                    manager.start("tts", "kokoro-82m")

    def test_duplicate_active_model_download_returns_existing_job(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            agent_dir = Path(__file__).resolve().parents[1]
            env_python = root / "Environments" / "MediaDownloader" / "bin" / "python"
            env_python.parent.mkdir(parents=True)
            env_python.write_text("#!/bin/sh\\n", encoding="utf-8")
            env_python.chmod(0o700)
            manager = media.MediaDownloadManager(root, agent_dir)
            manager.jobs_dir.mkdir(parents=True)
            job_id = "a" * 32
            media._write_json(manager._state_path(job_id), {
                "job_id": job_id, "category": "tts", "model_id": "kokoro-82m",
                "status": "running", "pid": 54321,
            })
            with mock.patch.object(media, "_process_alive", return_value=True):
                with mock.patch.object(manager, "_inspect") as inspect:
                    with mock.patch.object(media.subprocess, "Popen") as popen:
                        result = manager.start("tts", "kokoro-82m")
            self.assertTrue(result["already_running"])
            self.assertEqual(result["job_id"], job_id)
            inspect.assert_not_called()
            popen.assert_not_called()

    def test_huggingface_worker_uses_bounded_parallelism(self):
        self.assertEqual(media.HF_DOWNLOAD_WORKERS, 4)
        self.assertLessEqual(media.HF_DOWNLOAD_WORKERS * media.MAX_CONCURRENT_DOWNLOADS, 8)

    def test_downloader_missing_is_reported_without_falling_back_to_system_python(self):
        with tempfile.TemporaryDirectory() as temporary:
            manager = media.MediaDownloadManager(Path(temporary) / "AI", Path(__file__).resolve().parents[1])
            with self.assertRaisesRegex(RuntimeError, "media_downloader_not_installed"):
                manager.start("tts", "kokoro-82m")


if __name__ == "__main__":
    unittest.main()
