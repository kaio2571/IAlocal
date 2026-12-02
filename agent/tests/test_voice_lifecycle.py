import base64
import json
import struct
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from types import SimpleNamespace

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import media_model_manager as media
import voice_install_manager as voice_install
import voice_runtime_server as voice_runtime
import voice_piper_optimizer as voice_optimizer


class VoiceRuntimeContractTests(unittest.TestCase):
    def test_piper_int16_audio_is_converted_to_little_endian_float32(self):
        raw = struct.pack("<hhh", -32768, 0, 32767)
        converted = voice_runtime._int16_to_float32(raw)
        samples = struct.unpack("<fff", converted)
        self.assertAlmostEqual(samples[0], -1.0)
        self.assertAlmostEqual(samples[1], 0.0)
        self.assertAlmostEqual(samples[2], 32767 / 32768)

    def test_audio_event_has_browser_ndjson_contract(self):
        encoded = voice_runtime._audio_event(struct.pack("<f", 0.25), 24000)
        event = json.loads(encoded.decode("utf-8"))
        self.assertEqual(event["type"], "audio")
        self.assertEqual(event["sample_rate_hz"], 24000)
        self.assertEqual(base64.b64decode(event["samples_f32le"]), struct.pack("<f", 0.25))

    def test_piper_stream_uses_observed_audio_chunk_metadata(self):
        runtime = voice_runtime.VoiceRuntime.__new__(voice_runtime.VoiceRuntime)
        runtime.piper_voice = SimpleNamespace(synthesize=lambda _text: [
            SimpleNamespace(audio_int16_bytes=struct.pack("<hh", 0, 16384), sample_rate=22050, sample_width=2)
        ])
        events = list(runtime._piper_events("olá"))
        self.assertEqual(len(events), 1)
        event = json.loads(events[0].decode("utf-8"))
        self.assertEqual(event["sample_rate_hz"], 22050)
        samples = struct.unpack("<ff", base64.b64decode(event["samples_f32le"]))
        self.assertEqual(samples[0], 0.0)
        self.assertAlmostEqual(samples[1], 0.5)

    def test_kokoro_text_is_split_before_phoneme_budget_boundary(self):
        text = " ".join(["palavra"] * 110)
        chunks = voice_runtime._kokoro_sentences(text)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 260 for chunk in chunks))
        self.assertEqual(" ".join(chunks).split(), text.split())

    def test_unsafe_or_malformed_piper_audio_is_rejected(self):
        with self.assertRaises(ValueError):
            voice_runtime._int16_to_float32(b"\x00")
        runtime = voice_runtime.VoiceRuntime.__new__(voice_runtime.VoiceRuntime)
        runtime.piper_voice = SimpleNamespace(synthesize=lambda _text: [
            SimpleNamespace(audio_int16_bytes=b"\x00\x00", sample_rate=1000, sample_width=2)
        ])
        with self.assertRaisesRegex(RuntimeError, "piper_audio_format_unsupported"):
            list(runtime._piper_events("test"))


class PiperOptimizationEvidenceTests(unittest.TestCase):
    def test_exact_pcm_equivalence_passes_numerical_gate(self):
        samples = [100, 220, -140, 480, -350, 90] * 20
        result = voice_optimizer.compare_audio((22050, samples), (22050, list(samples)))
        self.assertTrue(result["passed"])
        self.assertIsNone(result["snr_db"])
        self.assertEqual(result["scope"], "numerical_waveform_similarity_not_perceptual_quality")

    def test_small_pcm_rounding_differences_pass_but_material_distortion_fails(self):
        reference = [1000, 2000, -1000, -2000, 4000, -4000] * 100
        near = [value + (1 if index % 2 else -1) for index, value in enumerate(reference)]
        self.assertTrue(voice_optimizer.compare_audio((24000, reference), (24000, near))["passed"])
        distorted = [-value for value in reference]
        self.assertFalse(voice_optimizer.compare_audio((24000, reference), (24000, distorted))["passed"])

    def test_pcm_comparison_fails_closed_on_rate_or_silence_mismatch(self):
        samples = [0, 0, 0, 0]
        rate_mismatch = voice_optimizer.compare_audio((22050, [1, 2]), (24000, [1, 2]))
        silent = voice_optimizer.compare_audio((22050, samples), (22050, samples))
        self.assertFalse(rate_mismatch["passed"])
        self.assertFalse(silent["passed"])


class VoiceInstallManagerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "AI"
        self.agent_dir = Path(__file__).resolve().parents[1]
        self.manager = voice_install.VoiceInstallManager(
            self.root, self.agent_dir, media.MEDIA_MODELS["tts"]
        )
        self.jobs_dir = self.root / "Catalog" / "media-downloads"
        self.jobs_dir.mkdir(parents=True)

    def tearDown(self):
        self.temporary.cleanup()

    def create_state(self, model_id="piper-cadu-medium", status="completed"):
        target = self.root / "Models" / "Downloads" / "TTS" / model_id
        target.mkdir(parents=True)
        job_id = "a" * 32
        state_path = self.jobs_dir / (job_id + ".json")
        media._write_json(state_path, {
            "job_id": job_id, "category": "tts", "model_id": model_id,
            "model": media.MEDIA_MODELS["tts"][model_id]["name"],
            "repo_id": media.MEDIA_MODELS["tts"][model_id]["repo_id"],
            "revision": "fixed-revision", "status": status,
            "target": str(target), "license": media.MEDIA_MODELS["tts"][model_id]["license"],
            "overall_progress": 35,
        })
        receipt = self.root / "Models" / "Registry" / "TTS" / (model_id + ".json")
        media._write_json(receipt, {
            "schema_version": 1, "status": "downloaded", "activated": False,
            "category": "tts", "model_id": model_id,
            "name": media.MEDIA_MODELS["tts"][model_id]["name"],
            "path": str(target), "repo_id": media.MEDIA_MODELS["tts"][model_id]["repo_id"],
        })
        return state_path, target, receipt

    def test_unsupported_tts_model_remains_downloaded_and_inactive(self):
        state_path, _target, receipt = self.create_state("qwen3-tts-0-6b")
        result = self.manager.start_prepare(state_path)
        self.assertEqual(result["status"], "downloaded_unprepared")
        self.assertFalse(result["activated"])
        self.assertFalse(result["can_prepare"])
        saved = json.loads(receipt.read_text(encoding="utf-8"))
        self.assertEqual(saved["status"], "downloaded_unprepared")
        self.assertFalse(saved["activated"])

    def test_existing_download_without_recent_job_can_be_prepared(self):
        _state_path, target, receipt = self.create_state("qwen3-tts-0-6b")
        (target / "legacy.weights").write_bytes(b"weights")
        result = self.manager.start_prepare_existing("qwen3-tts-0-6b")
        self.assertEqual(result["status"], "downloaded_unprepared")
        self.assertFalse(result["activated"])
        jobs = list(self.jobs_dir.glob("*.json"))
        self.assertEqual(len(jobs), 2)
        self.assertTrue(receipt.is_file())
        self.assertEqual(result["source"], "existing-local-installation")

    def test_installed_inventory_exposes_existing_voice_for_catalog_state_sync(self):
        _state_path, target, _receipt = self.create_state("piper-cadu-medium")
        (target / "pt_BR-cadu-medium.onnx").write_bytes(b"voice-weights")
        result = self.manager.installed()
        item = next(item for item in result["items"] if item["model_id"] == "piper-cadu-medium")
        self.assertEqual(item["status"], "downloaded")
        self.assertFalse(item["ready"])
        self.assertTrue(item["can_prepare"])

    def test_successful_prepare_persists_complete_runtime_receipt(self):
        state_path, _target, receipt = self.create_state()
        runtime = {
            "engine": "piper",
            "runtime_id": voice_install.PIPER_RUNTIME_ID,
            "runtime_path": str(self.manager.runtime_root / voice_install.PIPER_RUNTIME_ID),
            "runtime_python": str(self.manager.runtime_root / voice_install.PIPER_RUNTIME_ID / "bin" / "python"),
            "model_path": str(self.root / "Models" / "Downloads" / "TTS" / "piper-cadu-medium" / "voice.onnx"),
            "config_path": str(self.root / "Models" / "Downloads" / "TTS" / "piper-cadu-medium" / "voice.onnx.json"),
            "backend": "CPUExecutionProvider",
            "threads": 6,
            "source_revision": "pinned-revision",
            "hardware_fingerprint": "hardware-fingerprint",
            "optimization": {"applied": True},
            "benchmark": {"speedup_percent": 12.5},
            "license_notice": "test-license",
        }
        with mock.patch.object(self.manager, "_prepare_piper", return_value=runtime):
            result = self.manager.prepare(state_path)
        self.assertEqual(result["status"], "ready")
        self.assertTrue(result["activated"])
        saved = json.loads(receipt.read_text(encoding="utf-8"))
        self.assertEqual(saved["engine"], "piper")
        self.assertEqual(saved["runtime_python"], runtime["runtime_python"])
        self.assertEqual(saved["threads"], 6)
        self.assertEqual(saved["source_revision"], "pinned-revision")
        active = json.loads(self.manager.active_path.read_text(encoding="utf-8"))
        self.assertEqual(active["model_id"], "piper-cadu-medium")
        self.assertEqual(active["engine"], "piper")

    def test_preparation_rejects_a_download_still_in_progress(self):
        state_path, _target, _receipt = self.create_state(status="running")
        with self.assertRaisesRegex(ValueError, "voice_download_not_complete"):
            self.manager.start_prepare(state_path)

    def test_preparation_state_path_is_confined_to_job_directory(self):
        outside = self.root / "outside.json"
        media._write_json(outside, {"category": "tts", "model_id": "piper-cadu-medium"})
        with self.assertRaisesRegex(ValueError, "unsafe_voice_job_state_path"):
            self.manager.start_prepare(outside)

    def test_uninstall_removes_only_model_owned_assets_and_keeps_shared_cache(self):
        state_path, target, receipt = self.create_state()
        del state_path
        optimized = self.root / "Models" / "Optimized" / "TTS" / "piper-cadu-medium"
        optimized.mkdir(parents=True)
        (optimized / "optimized.onnx").write_bytes(b"optimized")
        runtime = self.root / "Environments" / "TTS" / "runtimes" / voice_install.PIPER_RUNTIME_ID
        runtime.mkdir(parents=True)
        (runtime / "python").write_bytes(b"runtime")
        cache = self.root / "Caches" / "HuggingFace"
        cache.mkdir(parents=True)
        (cache / "shared.cache").write_bytes(b"cache")
        media._write_json(receipt, {
            "schema_version": 2, "status": "ready", "activated": True,
            "model_id": "piper-cadu-medium", "runtime_id": voice_install.PIPER_RUNTIME_ID,
            "runtime_path": str(runtime),
        })
        (self.root / "Executors" / "TTS").mkdir(parents=True)
        media._write_json(self.manager.active_path, {"model_id": "piper-cadu-medium"})
        result = self.manager.uninstall("tts", "piper-cadu-medium")
        self.assertTrue(result["uninstalled"])
        self.assertFalse(target.exists())
        self.assertFalse(optimized.exists())
        self.assertFalse(runtime.exists())
        self.assertFalse(receipt.exists())
        self.assertTrue(cache.joinpath("shared.cache").is_file())
        self.assertFalse(self.manager.active_path.exists())

    def test_uninstall_preserves_runtime_shared_by_another_voice(self):
        _state, _target, receipt = self.create_state()
        runtime = self.root / "Environments" / "TTS" / "runtimes" / voice_install.PIPER_RUNTIME_ID
        runtime.mkdir(parents=True)
        media._write_json(receipt, {
            "schema_version": 2, "status": "ready", "activated": True,
            "model_id": "piper-cadu-medium", "runtime_id": voice_install.PIPER_RUNTIME_ID,
            "runtime_path": str(runtime),
        })
        shared = self.root / "Models" / "Registry" / "TTS" / "xtts-v2.json"
        media._write_json(shared, {
            "schema_version": 2, "status": "downloaded_unprepared", "activated": False,
            "model_id": "xtts-v2", "runtime_id": voice_install.PIPER_RUNTIME_ID,
        })
        result = self.manager.uninstall("tts", "piper-cadu-medium")
        self.assertFalse(result["removed_runtime"])
        self.assertTrue(runtime.is_dir())

    def test_uninstall_refuses_symlinked_model_directory(self):
        _state, target, _receipt = self.create_state()
        import shutil
        shutil.rmtree(target)
        external = Path(self.temporary.name) / "external"
        external.mkdir()
        (external / "keep.bin").write_bytes(b"keep")
        target.symlink_to(external, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "unsafe_managed_path"):
            self.manager.uninstall("tts", "piper-cadu-medium")
        self.assertTrue((external / "keep.bin").is_file())


if __name__ == "__main__":
    unittest.main()
