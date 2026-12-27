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


class VoiceManifestArtifactTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "AI"
        self.manager = voice.VoiceInstallManager(
            self.root, Path(__file__).resolve().parents[1], media_model_manager.MEDIA_MODELS["tts"]
        )

    def tearDown(self):
        self.temporary.cleanup()

    def test_every_visible_tts_adapter_uses_a_pinned_manifest_artifact(self):
        expected = {
            "piper-cadu-medium": "piper",
            "piper-edresson-low": "piper",
            "piper-faber-medium": "piper",
            "kokoro-82m": "kokoro.cpp",
            "kokoro-82m-pm-alex": "kokoro.cpp",
            "kokoro-82m-pm-santa": "kokoro.cpp",
        }
        self.assertEqual(voice.SUPPORTED_ADAPTERS, expected)
        for model_id, adapter in expected.items():
            with self.subTest(model_id=model_id):
                definition = media_model_manager.MEDIA_MODELS["tts"][model_id]
                self.assertTrue(definition.get("allow_patterns"))
                self.assertTrue(definition.get("model_file"))
                if adapter == "kokoro.cpp":
                    self.assertTrue(definition.get("voice_file"))

    def test_piper_and_kokoro_artifacts_resolve_from_each_model_manifest(self):
        definitions = media_model_manager.MEDIA_MODELS["tts"]
        for model_id in (
            "piper-cadu-medium", "piper-edresson-low", "piper-faber-medium",
            "kokoro-82m", "kokoro-82m-pm-alex", "kokoro-82m-pm-santa",
        ):
            with self.subTest(model_id=model_id):
                definition = definitions[model_id]
                model_dir = self.root / "Models" / "Downloads" / "TTS" / model_id
                model_rel = Path(definition["model_file"])
                model_path = model_dir / model_rel
                model_path.parent.mkdir(parents=True, exist_ok=True)
                model_path.write_bytes(b"model-artifact")
                resolved_model = self.manager._resolve_model_artifact(
                    model_dir, definition["model_file"], "test_model_artifact_missing"
                )
                self.assertEqual(resolved_model, model_path)
                if "voice_file" in definition:
                    voice_rel = Path(definition["voice_file"])
                    voice_path = model_dir / voice_rel
                    voice_path.parent.mkdir(parents=True, exist_ok=True)
                    voice_path.write_bytes(b"voice-artifact")
                    resolved_voice = self.manager._resolve_model_artifact(
                        model_dir, definition["voice_file"], "test_voice_artifact_missing"
                    )
                    self.assertEqual(resolved_voice, voice_path)
                else:
                    config = Path(str(model_path) + ".json")
                    config.write_text("{}", encoding="utf-8")
                    self.assertTrue(config.is_file())

    def test_manifest_artifact_resolver_rejects_traversal_and_symlinks(self):
        model_dir = self.root / "Models" / "Downloads" / "TTS" / "piper-cadu-medium"
        model_dir.mkdir(parents=True)
        with self.assertRaisesRegex(voice.VoicePreparationBlocked, "manifesto"):
            self.manager._resolve_model_artifact(model_dir, "../outside.onnx", "test_artifact_missing")
        outside = self.root / "outside.onnx"
        outside.write_bytes(b"outside")
        link = model_dir / "linked.onnx"
        try:
            link.symlink_to(outside)
        except OSError:
            self.skipTest("symlinks are unavailable")
        with self.assertRaisesRegex(voice.VoicePreparationBlocked, "link simbólico"):
            self.manager._resolve_model_artifact(model_dir, "linked.onnx", "test_artifact_missing")


class KokoroSharedBuildPatchTests(unittest.TestCase):
    def test_simd_test_linkage_patch_is_safe_and_idempotent(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "kokoro.cpp"
            source.mkdir()
            cmake = source / "CMakeLists.txt"
            original = (
                "if(KOKORO_BUILD_TESTS)\n"
                "    add_executable(test-simd-math tests/test-simd-math.cpp)\n"
                "    target_link_libraries(test-simd-math PRIVATE kokoro)\n"
                "endif()\n"
            )
            cmake.write_text(original, encoding="utf-8")

            voice._ensure_kokoro_shared_test_linkage(source)
            patched = cmake.read_text(encoding="utf-8")
            self.assertNotIn("target_link_libraries(test-simd-math PRIVATE kokoro)", patched)
            self.assertIn("target_sources(test-simd-math PRIVATE src/core/simd_math.cpp)", patched)
            self.assertIn("target_link_libraries(test-simd-math PRIVATE ${_kokoro_highway_target})", patched)

            voice._ensure_kokoro_shared_test_linkage(source)
            self.assertEqual(cmake.read_text(encoding="utf-8"), patched)
            self.assertEqual(patched.count("target_sources(test-simd-math PRIVATE src/core/simd_math.cpp)"), 1)

    def test_simd_test_linkage_patch_fails_closed_on_upstream_drift(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "kokoro.cpp"
            source.mkdir()
            (source / "CMakeLists.txt").write_text("cmake_minimum_required(VERSION 3.14)\n", encoding="utf-8")
            with self.assertRaises(voice.VoicePreparationBlocked) as caught:
                voice._ensure_kokoro_shared_test_linkage(source)
            self.assertEqual(caught.exception.code, "kokoro_build_patch_conflict")

    def test_simd_test_linkage_patch_rejects_symlinked_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            source.mkdir()
            (source / "CMakeLists.txt").write_text("not used\n", encoding="utf-8")
            link = root / "source-link"
            try:
                link.symlink_to(source, target_is_directory=True)
            except OSError:
                self.skipTest("symlinks are unavailable")
            with self.assertRaises(voice.VoicePreparationBlocked) as caught:
                voice._ensure_kokoro_shared_test_linkage(link)
            self.assertEqual(caught.exception.code, "unsafe_kokoro_source_path")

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

            (source / "CMakeLists.txt").write_text(
                "if(KOKORO_BUILD_TESTS)\n"
                "    target_link_libraries(test-simd-math PRIVATE kokoro)\n"
                "endif()\n",
                encoding="utf-8",
            )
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



class VoiceActivationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "AI"
        self.manager = voice.VoiceInstallManager(
            self.root, Path(__file__).resolve().parents[1], media_model_manager.MEDIA_MODELS["tts"]
        )
        self.model_dir = self.root / "Models" / "Downloads" / "TTS" / "piper-cadu-medium"
        self.model_dir.mkdir(parents=True)
        self.model = self.model_dir / "pt_BR-cadu-medium.onnx"
        self.config = Path(str(self.model) + ".json")
        self.model.write_bytes(b"onnx-model")
        self.config.write_text("{}", encoding="utf-8")
        self.runtime = self.root / "Environments" / "TTS" / "runtimes" / "piper-test"
        self.runtime_python = self.runtime / "bin" / "python"
        self.runtime_python.parent.mkdir(parents=True)
        self.runtime_python.symlink_to(Path(sys._base_executable).resolve())
        self.registry = self.manager.registry_root / "piper-cadu-medium.json"

    def tearDown(self):
        self.temporary.cleanup()

    def _receipt(self, **overrides):
        receipt = {
            "schema_version": 2,
            "status": "ready",
            "activated": True,
            "name": "Piper TTS · Cadu pt-BR",
            "engine": "piper",
            "runtime_id": "piper-test",
            "runtime_path": str(self.runtime),
            "runtime_python": str(self.runtime_python),
            "model_path": str(self.model),
            "config_path": str(self.config),
            "backend": "CPUExecutionProvider",
            "threads": 2,
            "optimization": {"applied": False},
            "benchmark": {"real_time_factor": 0.4},
        }
        receipt.update(overrides)
        voice._write_json(self.registry, receipt)
        return receipt

    def test_activation_selects_ready_voice_and_preserves_venv_symlink_entrypoint(self):
        self._receipt()
        result = self.manager.activate("piper-cadu-medium")
        self.assertTrue(result["activated"])
        self.assertEqual(result["active_model_id"], "piper-cadu-medium")
        active = json.loads(self.manager.active_path.read_text(encoding="utf-8"))
        self.assertEqual(active["engine"], "piper")
        self.assertEqual(active["model_path"], str(self.model.resolve()))
        self.assertEqual(active["runtime_python"], str(self.runtime_python.absolute()))
        self.assertTrue(Path(active["runtime_python"]).is_symlink())
        inventory = self.manager.installed()
        self.assertEqual(inventory["active_model_id"], "piper-cadu-medium")
        self.assertTrue(inventory["items"][0]["active"])
        self.assertTrue(inventory["items"][0]["can_activate"])
        diagnostics = self.manager.diagnostics()
        self.assertTrue(diagnostics["voice"]["configured"])
        self.assertEqual(diagnostics["voice"]["status"], "ready")

    def test_activation_rejects_a_downloaded_but_unprepared_voice(self):
        self._receipt(status="downloaded_unprepared", activated=False)
        with self.assertRaisesRegex(RuntimeError, "voice_model_not_ready"):
            self.manager.activate("piper-cadu-medium")
        self.assertFalse(self.manager.active_path.exists())

    def test_activation_rejects_model_paths_outside_managed_storage(self):
        outside = Path(self.temporary.name) / "outside.onnx"
        outside.write_bytes(b"not-managed")
        self._receipt(model_path=str(outside))
        with self.assertRaisesRegex(RuntimeError, "voice_runtime_artifact_unsafe"):
            self.manager.activate("piper-cadu-medium")
        self.assertFalse(self.manager.active_path.exists())

    def test_activation_rejects_a_venv_python_symlink_to_an_unexpected_interpreter(self):
        unrelated = Path(self.temporary.name) / "unexpected-python"
        unrelated.write_text("#!/bin/sh\\n", encoding="utf-8")
        self.runtime_python.unlink()
        self.runtime_python.symlink_to(unrelated)
        self._receipt()
        with self.assertRaisesRegex(RuntimeError, "voice_runtime_artifact_unsafe"):
            self.manager.activate("piper-cadu-medium")
        self.assertFalse(self.manager.active_path.exists())



class VoiceProcessLifecycleTests(unittest.TestCase):
    def test_prepare_stage_and_parent_pid_updates_do_not_overwrite_each_other(self):
        with tempfile.TemporaryDirectory() as temporary:
            state_path = Path(temporary) / "job.json"
            voice._write_json(state_path, {
                "job_id": "a" * 32,
                "status": "preparing",
                "stage": "runtime",
                "stage_progress": 0.0,
                "downloaded_bytes": 135 * 1024,
            })

            voice._set_stage(
                state_path, "runtime", 55.0,
                stage_progress=45.0, message="Compilando runtime.",
            )
            state, updated = voice._update_job_state(
                state_path, {"prepare_pid": 12345}, expected_status="preparing"
            )

            self.assertTrue(updated)
            self.assertEqual(state["prepare_pid"], 12345)
            self.assertEqual(state["stage"], "runtime")
            self.assertEqual(state["stage_progress"], 45.0)
            self.assertEqual(state["stage_message"], "Compilando runtime.")
            self.assertEqual(state["downloaded_bytes"], 135 * 1024)

    def test_unprepared_state_preserves_a_redacted_prepare_log_tail(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            manager = voice.VoiceInstallManager(
                root, Path(__file__).resolve().parents[1], media_model_manager.MEDIA_MODELS["tts"]
            )
            state_path = root / "Catalog" / "media-downloads" / ("c" * 32 + ".json")
            state_path.parent.mkdir(parents=True)
            voice._write_json(state_path, {
                "job_id": "c" * 32,
                "category": "tts",
                "model_id": "kokoro-82m-pm-alex",
                "status": "preparing",
                "overall_progress": 70.0,
                "activated": False,
            })
            state_path.with_suffix(".prepare.log").write_text(
                "CMake Error: espeak-ng library missing\n"
                "HF_TOKEN=hf_1234567890abcdefghijklmnop\n",
                encoding="utf-8",
            )

            state = manager._finish_unprepared(
                state_path, "kokoro_espeak_dependency_missing",
                "A dependência espeak-ng não está disponível.",
            )

            self.assertEqual(state["status"], "downloaded_unprepared")
            self.assertIn("CMake Error: espeak-ng library missing", state["preparation_log_tail"])
            self.assertNotIn("hf_1234567890abcdefghijklmnop", state["preparation_log_tail"])
            self.assertIn("[redacted]", state["preparation_log_tail"])
            self.assertFalse(state["activated"])

    def test_prepare_watcher_records_signal_and_preserves_downloaded_state(self):
        with tempfile.TemporaryDirectory() as temporary:
            state_path = Path(temporary) / "job.json"
            target = Path(temporary) / "kokoro-82m-pm-alex"
            voice._write_json(state_path, {
                "job_id": "b" * 32,
                "status": "preparing",
                "model_id": "kokoro-82m-pm-alex",
                "target": str(target),
                "activated": False,
            })

            class KilledPreparation:
                def wait(self):
                    return -9

            voice._watch_prepare_process(KilledPreparation(), state_path)
            state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(state["status"], "downloaded_unprepared")
            self.assertEqual(state["preparation_reason"], "voice_prepare_terminated_by_signal")
            self.assertEqual(state["preparation_termination_signal"], "SIGKILL")
            self.assertEqual(state["preparation_exit_code"], -9)
            self.assertEqual(state["target"], str(target))
            self.assertFalse(state["activated"])


if __name__ == "__main__":
    unittest.main()
