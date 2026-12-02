import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import media_model_manager
import voice_install_manager as voice


class KokoroBuildEvidenceTests(unittest.TestCase):
    def test_vulkan_compile_failure_records_cpu_as_the_compiled_backend(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            manager = voice.VoiceInstallManager(
                root, Path(__file__).resolve().parents[1], media_model_manager.MEDIA_MODELS["tts"]
            )
            model_dir = root / "Models" / "Downloads" / "TTS" / "kokoro-82m"
            (model_dir / "voices").mkdir(parents=True)
            model = model_dir / "kokoro-82m-q8_0.gguf"
            voice_pack = model_dir / "voices" / "kokoro-voice-pf_dora.gguf"
            model.write_bytes(b"gguf-model")
            voice_pack.write_bytes(b"gguf-voice")
            source = manager.source_root / "kokoro.cpp" / voice.KOKORO_COMMIT
            for submodule in ("ggml", "highway"):
                path = source / submodule
                path.mkdir(parents=True, exist_ok=True)
                (path / "CMakeLists.txt").write_text("cmake_minimum_required(VERSION 3.14)\n", encoding="utf-8")

            state_path = root / "Catalog" / "media-downloads" / ("d" * 32 + ".json")
            voice._write_json(state_path, {
                "job_id": "d" * 32,
                "category": "tts",
                "model_id": "kokoro-82m",
                "target": str(model_dir),
                "status": "completed",
                "overall_progress": 35.0,
            })

            def fake_which(name):
                return {
                    "git": "/usr/bin/git",
                    "cmake": "/usr/bin/cmake",
                    "pkg-config": "/usr/bin/pkg-config",
                    "c++": "/usr/bin/c++",
                    "glslc": "/usr/bin/glslc",
                }.get(name)

            def fake_run(command, **_kwargs):
                if command[:4] == ["git", "-C", str(source), "rev-parse"]:
                    return SimpleNamespace(returncode=0, stdout=voice.KOKORO_COMMIT + "\n")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            def fake_command(command, **_kwargs):
                if command[0] == "cmake" and "-DKOKORO_VULKAN=ON" in command:
                    raise voice.VoicePreparationBlocked("kokoro_vulkan_build_failed", "Mock Vulkan compiler failure")
                if command[0] == "cmake" and "-B" in command:
                    build_dir = Path(command[command.index("-B") + 1])
                    build_dir.mkdir(parents=True, exist_ok=True)
                elif command[0] == "cmake" and "--build" in command:
                    build_dir = Path(command[2])
                    (build_dir / "kokoro-cli").write_text("#!/bin/sh\n", encoding="utf-8")
                    (build_dir / "libkokoro.so").write_bytes(b"mock-library")
                return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

            benchmark = {
                "selected_backend": "cpu",
                "candidate_speedup_percent": 0.0,
                "runs_per_variant": 5,
            }
            with mock.patch.object(voice.shutil, "which", side_effect=fake_which), \
                 mock.patch.object(voice.subprocess, "run", side_effect=fake_run), \
                 mock.patch.object(voice, "_command", side_effect=fake_command), \
                 mock.patch.object(voice, "_available_ram_gib", return_value=8.0), \
                 mock.patch.object(voice.shutil, "disk_usage", return_value=SimpleNamespace(free=8 * 1024**3)), \
                 mock.patch.object(manager, "_benchmark_kokoro", return_value=benchmark):
                result = manager._prepare_kokoro("kokoro-82m", model_dir, state_path)

            self.assertEqual(result["backend"], "cpu")
            self.assertFalse(result["optimization"]["vulkan_compiled"])
            manifest = json.loads((Path(result["runtime_path"]) / "runtime.json").read_text(encoding="utf-8"))
            self.assertFalse(manifest["vulkan_compiled"])
            self.assertEqual(manifest["build_variant"], "build-cpu")


if __name__ == "__main__":
    unittest.main()
