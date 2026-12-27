import json
import os
import hashlib
import tempfile
import unittest
import subprocess
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import media_model_manager as media


def _source_file(path: str, data: bytes) -> dict[str, object]:
    return {
        "path": path,
        "size_bytes": len(data),
        "source_sha256": hashlib.sha256(data).hexdigest(),
        "source_git_blob_sha1": None,
    }


def _git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


class MediaManifestTests(unittest.TestCase):
    def test_manifest_only_contains_allowlisted_model_repositories(self):
        self.assertEqual(len(media.MEDIA_MODELS["tts"]), 12)
        self.assertEqual(len(media.MEDIA_MODELS["image"]), 13)
        self.assertEqual(len(media.MEDIA_MODELS["vision"]), 4)
        for category, items in media.MEDIA_MODELS.items():
            for model_id, definition in items.items():
                with self.subTest(category=category, model_id=model_id):
                    self.assertRegex(model_id, r"^[a-z0-9-]+$")
                    self.assertRegex(definition["repo_id"], r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
                    self.assertTrue(definition["source"].startswith("https://huggingface.co/"))

    def test_qwen3_vl_vision_manifest_contains_all_four_quantizations_and_projector(self):
        expected = {
            "qwen3-vl-4b-q4-k-m": "Qwen3-VL-4B-Instruct-Q4_K_M.gguf",
            "qwen3-vl-4b-q5-k-m": "Qwen3-VL-4B-Instruct-Q5_K_M.gguf",
            "qwen3-vl-4b-q8-0": "Qwen3-VL-4B-Instruct-Q8_0.gguf",
            "qwen3-vl-4b-bf16": "Qwen3-VL-4B-Instruct-BF16.gguf",
        }
        for model_id, model_file in expected.items():
            with self.subTest(model_id=model_id):
                definition = media.MEDIA_MODELS["vision"][model_id]
                self.assertEqual(definition["repo_id"], "unsloth/Qwen3-VL-4B-Instruct-GGUF")
                self.assertEqual(definition["allow_patterns"], [model_file, "mmproj-BF16.gguf"])
                self.assertTrue(definition["source"].startswith("https://huggingface.co/"))
                self.assertIn("mmproj-BF16.gguf", definition["note"])

    def test_piper_download_is_limited_to_the_selected_brazilian_voice_files(self):
        piper = media.MEDIA_MODELS["tts"]["piper-cadu-medium"]
        self.assertEqual(piper["repo_id"], "rhasspy/piper-voices")
        self.assertEqual(piper["allow_patterns"], [
            "pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx",
            "pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx.json",
        ])
        self.assertIn("MIT", piper["license"])
        self.assertIn("CC0", piper["license"])
        self.assertIn("GPL-3.0", piper["runtime_license_notice"])
        all_names = {item["name"] for items in media.MEDIA_MODELS.values() for item in items.values()}
        self.assertNotIn("eSpeak NG", all_names)

    def test_downloadable_pt_br_tts_manifests_are_exact_and_runtime_supported(self):
        expected = {
            "piper-cadu-medium": "pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx",
            "piper-edresson-low": "pt/pt_BR/edresson/low/pt_BR-edresson-low.onnx",
            "piper-faber-medium": "pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx",
        }
        for model_id, model_file in expected.items():
            with self.subTest(model_id=model_id):
                definition = media.MEDIA_MODELS["tts"][model_id]
                self.assertEqual(definition["repo_id"], "rhasspy/piper-voices")
                self.assertEqual(definition["model_file"], model_file)
                self.assertEqual(
                    definition["allow_patterns"],
                    [model_file, model_file + ".json"],
                )
                self.assertTrue(definition.get("runtime_license_notice"))

        for model_id, voice_file in {
            "kokoro-82m": "voices/kokoro-voice-pf_dora.gguf",
            "kokoro-82m-pm-alex": "voices/kokoro-voice-pm_alex.gguf",
            "kokoro-82m-pm-santa": "voices/kokoro-voice-pm_santa.gguf",
        }.items():
            with self.subTest(model_id=model_id):
                definition = media.MEDIA_MODELS["tts"][model_id]
                self.assertEqual(definition["repo_id"], "simonfxr/kokoro.cpp-GGUF")
                self.assertEqual(definition["model_file"], "kokoro-82m-q8_0.gguf")
                self.assertEqual(definition["voice_file"], voice_file)
                self.assertEqual(
                    definition["allow_patterns"],
                    ["kokoro-82m-q8_0.gguf", voice_file],
                )
                self.assertEqual(definition["license"], "Apache-2.0")

    def test_legacy_unverified_tts_definitions_are_not_download_allowlisted(self):
        for model_id in (
            "xtts-v2", "f5-tts", "gpt-sovits-pretrained",
            "qwen3-tts-0-6b", "cosyvoice3-0-5b", "fish-speech-s2-pro",
        ):
            with self.subTest(model_id=model_id):
                definition = media.MEDIA_MODELS["tts"][model_id]
                self.assertNotIn("allow_patterns", definition)

    def test_recommended_manifests_select_runtime_compatible_artifacts(self):
        kokoro = media.MEDIA_MODELS["tts"]["kokoro-82m"]
        self.assertEqual(kokoro["repo_id"], "simonfxr/kokoro.cpp-GGUF")
        self.assertEqual(kokoro["allow_patterns"], [
            "kokoro-82m-q8_0.gguf", "voices/kokoro-voice-pf_dora.gguf",
        ])
        dreamshaper = media.MEDIA_MODELS["image"]["dreamshaper-8-lcm"]
        self.assertEqual(dreamshaper["allow_patterns"], ["DreamShaper8_LCM.safetensors"])
        realistic = media.MEDIA_MODELS["image"]["realistic-vision-v6"]
        self.assertEqual(len(realistic["sources"]), 2)
        self.assertEqual(realistic["sources"][1]["repo_id"], "stabilityai/sd-vae-ft-mse-original")
        self.assertEqual(realistic["sources"][1]["target_subdir"], "vae")

    def test_chroma1_hd_download_manifest_includes_model_text_encoder_and_vae(self):
        chroma = media.MEDIA_MODELS["image"]["chroma1-hd"]
        self.assertEqual(chroma["repo_id"], "Comfy-Org/Chroma1-HD")
        self.assertEqual(len(chroma["sources"]), 3)
        self.assertEqual(
            [(item["repo_id"], item["allow_patterns"], item["target_subdir"]) for item in chroma["sources"]],
            [
                ("Comfy-Org/Chroma1-HD", ["split_files/diffusion_models/Chroma1-HD-fp8mixed.safetensors"], "diffusion_models"),
                ("comfyanonymous/flux_text_encoders", ["t5xxl_fp8_e4m3fn_scaled.safetensors"], "text_encoders"),
                ("Comfy-Org/Lumina_Image_2.0_Repackaged", ["split_files/vae/ae.safetensors"], "vae"),
            ],
        )
        self.assertIn("Apache-2.0", chroma["license"])
        self.assertIn("12 GB", chroma["note"])
        self.assertTrue(all(source["allow_patterns"] for source in chroma["sources"]))

    def test_chroma1_hd_gguf_manifest_selects_only_q4_ks_transformer(self):
        chroma = media.MEDIA_MODELS["image"]["chroma1-hd-gguf-q4-ks"]
        self.assertEqual(chroma["repo_id"], "silveroxides/Chroma1-HD-GGUF")
        self.assertEqual(chroma["allow_patterns"], ["Chroma1-HD-Q4_K_S.gguf"])
        self.assertEqual(chroma["license"], "Apache-2.0")
        self.assertIn("5,43 GB", chroma["note"])
        self.assertIn("ComfyUI-GGUF", chroma["note"])
        self.assertIn("T5 XXL", chroma["note"])
        self.assertIn("VAE FLUX", chroma["note"])

    def test_artifact_inspection_filters_unselected_repository_files(self):
        class Api:
            def __init__(self, token=None):
                pass
            def model_info(self, repo_id, files_metadata=True):
                siblings = [
                    SimpleNamespace(rfilename="model.onnx", size=100, lfs=SimpleNamespace(oid="a" * 64)),
                    SimpleNamespace(rfilename="model.onnx.json", size=20, blob_id="b" * 40),
                    SimpleNamespace(rfilename="another-language/model.onnx", size=9000, lfs=SimpleNamespace(oid="c" * 64)),
                ]
                return SimpleNamespace(sha="revision-1", siblings=siblings)

        with mock.patch.dict(sys.modules, {"huggingface_hub": SimpleNamespace(
            HfApi=Api,
            hf_hub_url=lambda **kwargs: "https://huggingface.co/org/model/resolve/revision/file",
            get_hf_file_metadata=lambda url, token=None: SimpleNamespace(size=None, etag=None, commit_hash=None),
        )}):
            result = media._inspect_repo("org/voices", None, ["model.onnx", "model.onnx.json"])
        self.assertTrue(result["ok"])
        self.assertEqual(result["total_bytes"], 120)
        self.assertEqual(result["file_count"], 2)
        self.assertEqual(set(result["selected_files"]), {"model.onnx", "model.onnx.json"})
        self.assertEqual(
            {item["path"]: item["size_bytes"] for item in result["files"]},
            {"model.onnx": 100, "model.onnx.json": 20},
        )
        self.assertEqual(result["files"][0]["source_sha256"], "a" * 64)
        self.assertEqual(result["files"][1]["source_git_blob_sha1"], "b" * 40)

    def test_large_weight_without_lfs_sha256_is_not_source_verified(self):
        class Api:
            def __init__(self, token=None):
                pass
            def model_info(self, repo_id, files_metadata=True):
                return SimpleNamespace(
                    sha="revision-weight",
                    siblings=[SimpleNamespace(
                        rfilename="weights.safetensors",
                        size=128 * 1024 * 1024,
                        blob_id="c" * 40,
                    )],
                )

        hub = SimpleNamespace(
            HfApi=Api,
            hf_hub_url=lambda **kwargs: "https://huggingface.co/org/weights/resolve/revision-weight/weights.safetensors",
            get_hf_file_metadata=lambda url, token=None: SimpleNamespace(
                size=128 * 1024 * 1024, etag=None, commit_hash="revision-weight"
            ),
        )
        with mock.patch.dict(sys.modules, {"huggingface_hub": hub}):
            result = media._inspect_repo("org/weights", None)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "huggingface_metadata_incomplete")

    def test_xet_backed_gguf_uses_pinned_head_etag_for_sha256_verification(self):
        revision = "a" * 40
        digests = {
            "kokoro-82m-q8_0.gguf": "1" * 64,
            "voices/kokoro-voice-pm_alex.gguf": "2" * 64,
        }
        sizes = {
            "kokoro-82m-q8_0.gguf": 900 * 1024 * 1024,
            "voices/kokoro-voice-pm_alex.gguf": 512 * 1024,
        }
        urls = []

        class Api:
            def __init__(self, token=None):
                pass
            def model_info(self, repo_id, files_metadata=True):
                return SimpleNamespace(
                    sha=revision,
                    siblings=[
                        SimpleNamespace(rfilename=name, size=size, blob_id="b" * 40, lfs=None)
                        for name, size in sizes.items()
                    ],
                )

        def hf_hub_url(**kwargs):
            self.assertEqual(kwargs["revision"], revision)
            self.assertEqual(kwargs["repo_id"], "simonfxr/kokoro.cpp-GGUF")
            url = "https://huggingface.co/" + kwargs["repo_id"] + "/resolve/" + kwargs["revision"] + "/" + kwargs["filename"]
            urls.append(url)
            return url

        def get_hf_file_metadata(url, token=None):
            filename = url.split("/resolve/" + revision + "/", 1)[1]
            return SimpleNamespace(
                size=sizes[filename],
                etag='"' + digests[filename] + '"',
                commit_hash=revision,
            )

        hub = SimpleNamespace(
            HfApi=Api,
            hf_hub_url=hf_hub_url,
            get_hf_file_metadata=get_hf_file_metadata,
        )
        with mock.patch.dict(sys.modules, {"huggingface_hub": hub}):
            result = media._inspect_repo(
                "simonfxr/kokoro.cpp-GGUF", None,
                ["kokoro-82m-q8_0.gguf", "voices/kokoro-voice-pm_alex.gguf"],
            )

        self.assertTrue(result["ok"], result)
        self.assertEqual(result["revision"], revision)
        self.assertEqual(result["total_bytes"], sum(sizes.values()))
        self.assertEqual(result["file_count"], 2)
        self.assertEqual(set(urls), {
            "https://huggingface.co/simonfxr/kokoro.cpp-GGUF/resolve/" + revision + "/kokoro-82m-q8_0.gguf",
            "https://huggingface.co/simonfxr/kokoro.cpp-GGUF/resolve/" + revision + "/voices/kokoro-voice-pm_alex.gguf",
        })
        self.assertEqual(
            {item["path"]: item["source_sha256"] for item in result["files"]},
            digests,
        )

    def test_xet_head_etag_from_a_different_commit_is_rejected(self):
        class Api:
            def __init__(self, token=None):
                pass
            def model_info(self, repo_id, files_metadata=True):
                return SimpleNamespace(
                    sha="pinned-revision",
                    siblings=[SimpleNamespace(
                        rfilename="weights.gguf", size=1024 * 1024,
                        blob_id="b" * 40, lfs=None,
                    )],
                )

        hub = SimpleNamespace(
            HfApi=Api,
            hf_hub_url=lambda **kwargs: "https://huggingface.co/org/model/resolve/pinned-revision/weights.gguf",
            get_hf_file_metadata=lambda url, token=None: SimpleNamespace(
                size=1024 * 1024, etag="1" * 64, commit_hash="different-revision"
            ),
        )
        with mock.patch.dict(sys.modules, {"huggingface_hub": hub}):
            result = media._inspect_repo("org/model", None)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "huggingface_inspection_failed")
        self.assertIn("huggingface_metadata_revision_mismatch", result["diagnostic"])

    def test_artifact_inspection_rejects_unsafe_repository_paths(self):
        class Api:
            def __init__(self, token=None):
                pass
            def model_info(self, repo_id, files_metadata=True):
                return SimpleNamespace(
                    sha="revision-unsafe",
                    siblings=[
                        SimpleNamespace(rfilename="model.safetensors", size=100),
                        SimpleNamespace(rfilename="../outside.bin", size=200),
                    ],
                )

        with mock.patch.dict(sys.modules, {"huggingface_hub": SimpleNamespace(
            HfApi=Api,
            hf_hub_url=lambda **kwargs: "https://huggingface.co/org/model/resolve/revision/file",
            get_hf_file_metadata=lambda url, token=None: SimpleNamespace(size=None, etag=None, commit_hash=None),
        )}):
            result = media._inspect_repo("org/model", None)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "huggingface_metadata_incomplete")

    def test_artifact_inspection_preserves_redacted_unexpected_error_diagnostics(self):
        class Api:
            def __init__(self, token=None):
                pass
            def model_info(self, repo_id, files_metadata=True):
                raise TypeError("HF_TOKEN=hf_1234567890abcdefghijklmnop unexpected model_info error")

        with mock.patch.dict(sys.modules, {"huggingface_hub": SimpleNamespace(
            HfApi=Api,
            hf_hub_url=lambda **kwargs: "https://huggingface.co/org/model/resolve/revision/file",
            get_hf_file_metadata=lambda url, token=None: SimpleNamespace(size=None, etag=None, commit_hash=None),
        )}):
            result = media._inspect_repo("simonfxr/kokoro.cpp-GGUF", None, [
                "kokoro-82m-q8_0.gguf", "voices/kokoro-voice-pm_alex.gguf",
            ])

        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "huggingface_inspection_failed")
        self.assertIn("TypeError", result["diagnostic"])
        self.assertIn("[redacted]", result["diagnostic"])
        self.assertNotIn("hf_1234567890abcdefghijklmnop", result["diagnostic"])

    def test_parent_inspector_does_not_collapse_integrity_metadata_failures(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            agent_dir = Path(__file__).resolve().parents[1]
            python = root / "Environments" / "MediaDownloader" / "bin" / "python"
            python.parent.mkdir(parents=True)
            python.write_text("#!/bin/sh\\n", encoding="utf-8")
            python.chmod(0o700)
            manager = media.MediaDownloadManager(root, agent_dir)
            payload = {
                "ok": False,
                "error": "huggingface_metadata_incomplete",
                "diagnostic": "source integrity metadata incomplete: 1 selected file lacks a supported size/digest",
            }
            with mock.patch.object(media.subprocess, "run", return_value=SimpleNamespace(
                stdout=json.dumps(payload) + "\\n", returncode=1,
            )):
                with self.assertRaisesRegex(
                    RuntimeError,
                    "huggingface_metadata_incomplete: source integrity metadata incomplete",
                ):
                    manager._inspect("simonfxr/kokoro.cpp-GGUF", None, [
                        "kokoro-82m-q8_0.gguf", "voices/kokoro-voice-pm_alex.gguf",
                    ])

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

    def test_fast_worker_state_is_not_overwritten_after_process_start(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            agent_dir = Path(__file__).resolve().parents[1]
            env_python = root / "Environments" / "MediaDownloader" / "bin" / "python"
            env_python.parent.mkdir(parents=True)
            env_python.write_text("#!/bin/sh\\n", encoding="utf-8")
            env_python.chmod(0o700)
            manager = media.MediaDownloadManager(root, agent_dir)

            def finish_before_return(command, **kwargs):
                state_path = Path(command[command.index("--state") + 1])
                state = json.loads(state_path.read_text(encoding="utf-8"))
                state.update({
                    "status": "completed", "downloaded_bytes": 1024,
                    "download_progress": 100.0, "completed_at": media._now(),
                })
                media._write_json(state_path, state)
                return SimpleNamespace(pid=45678)

            with mock.patch.object(manager, "_inspect", return_value={
                "ok": True, "revision": "fast-rev", "total_bytes": 1024,
            }), mock.patch.object(media.shutil, "disk_usage", return_value=SimpleNamespace(free=10 * 1024**3)), \
                 mock.patch.object(media.subprocess, "Popen", side_effect=finish_before_return):
                result = manager.start("image", "flux-1-schnell")
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["downloaded_bytes"], 1024)
            self.assertEqual(result["pid"], 45678)

    def test_start_merges_worker_progress_with_pid_metadata_atomically(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            agent_dir = Path(__file__).resolve().parents[1]
            env_python = root / "Environments" / "MediaDownloader" / "bin" / "python"
            env_python.parent.mkdir(parents=True)
            env_python.write_text("#!/bin/sh\\n", encoding="utf-8")
            env_python.chmod(0o700)
            manager = media.MediaDownloadManager(root, agent_dir)

            def publish_progress_before_parent_pid(command, **_kwargs):
                state_path = Path(command[command.index("--state") + 1])
                media._update_job_state(state_path, {
                    "stage": "download",
                    "downloaded_bytes": 512,
                    "download_progress": 50.0,
                    "worker_progress_marker": "preserve-me",
                }, expected_status="running")
                return SimpleNamespace(pid=98765)

            with mock.patch.object(manager, "_inspect", return_value={
                "ok": True, "revision": "race-rev", "total_bytes": 1024,
            }), mock.patch.object(media.shutil, "disk_usage", return_value=SimpleNamespace(free=10 * 1024**3)), \
                 mock.patch.object(media.subprocess, "Popen", side_effect=publish_progress_before_parent_pid):
                result = manager.start("image", "flux-1-schnell")

            self.assertEqual(result["status"], "running")
            self.assertEqual(result["pid"], 98765)
            self.assertEqual(result["process_group_id"], 98765)
            self.assertEqual(result["process_session_id"], 98765)
            self.assertEqual(result["downloaded_bytes"], 512)
            self.assertEqual(result["download_progress"], 50.0)
            self.assertEqual(result["worker_progress_marker"], "preserve-me")

    def test_legacy_completion_receipt_is_preserved_without_claiming_verified_total(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            target = root / "Models" / "Downloads" / "TTS" / "kokoro-82m"
            target.mkdir(parents=True)
            (target / "weights.gguf").write_bytes(b"previously-downloaded")
            registry = root / "Models" / "Registry" / "TTS" / "kokoro-82m.json"
            media._write_json(registry, {
                "status": "downloaded", "model_id": "kokoro-82m",
                "download_plan": [],
            })
            manager = media.MediaDownloadManager(root, Path(__file__).resolve().parents[1])
            with mock.patch.object(manager, "_inspect") as inspect:
                result = manager.start("tts", "kokoro-82m")
            self.assertTrue(result["already_downloaded"])
            self.assertEqual(result["verification"], "legacy_completion_receipt")
            self.assertEqual(result["total_bytes"], 0)
            inspect.assert_not_called()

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
            with mock.patch(
                "voice_install_manager.VoiceInstallManager.start_prepare",
                return_value={"status": "preparing"},
            ) as start_prepare:
                result = manager.status(job_id)
            receipt = root / "Models" / "Registry" / "TTS" / "kokoro-82m.json"
            self.assertEqual(result["status"], "preparing")
            start_prepare.assert_called_once()
            self.assertTrue(receipt.is_file())
            self.assertEqual(json.loads(receipt.read_text(encoding="utf-8"))["status"], "downloaded")
            saved_receipt = json.loads(receipt.read_text(encoding="utf-8"))
            self.assertFalse(saved_receipt["activated"])
            self.assertEqual(saved_receipt["download_plan"], [])

    def test_multi_source_model_plan_is_persisted_for_the_worker(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            agent_dir = Path(__file__).resolve().parents[1]
            env_python = root / "Environments" / "MediaDownloader" / "bin" / "python"
            env_python.parent.mkdir(parents=True)
            env_python.write_text("isolated-python", encoding="utf-8")
            env_python.chmod(0o700)
            manager = media.MediaDownloadManager(root, agent_dir)
            process = SimpleNamespace(pid=12345)
            def inspect(repo_id, token, allow_patterns=None):
                return {
                    "ok": True, "revision": repo_id + "-rev",
                    "total_bytes": 100 if "Realistic" in repo_id else 50, "file_count": 1,
                }
            with mock.patch.object(manager, "_inspect", side_effect=inspect),                  mock.patch.object(media.shutil, "disk_usage", return_value=SimpleNamespace(free=10 * 1024**3)),                  mock.patch.object(media.subprocess, "Popen", return_value=process) as popen:
                result = manager.start("image", "realistic-vision-v6")
            args, _ = popen.call_args
            self.assertEqual(args[0][args[0].index("--repo") + 1],
                             "SG161222/Realistic_Vision_V6.0_B1_noVAE")
            self.assertEqual(args[0][args[0].index("--revision") + 1],
                             "SG161222/Realistic_Vision_V6.0_B1_noVAE-rev")
            state = json.loads((manager.jobs_dir / (result["job_id"] + ".json")).read_text(encoding="utf-8"))
            self.assertEqual(state["total_bytes"], 150)
            self.assertEqual(len(state["download_plan"]), 2)
            self.assertEqual(state["download_plan"][1]["target_subdir"], "vae")
            self.assertEqual(
                state["download_plan"][1]["allow_patterns"],
                ["vae-ft-mse-840000-ema-pruned.safetensors"],
            )

    def test_worker_downloads_each_planned_source_into_its_target_folder(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            destination = root / "bundle"
            state_path = root / "state.json"
            media._write_json(state_path, {
                "job_id": "a" * 32, "status": "running", "target": str(destination),
                "download_plan": [
                    {"repo_id": "models/main", "revision": "rev-main",
                     "allow_patterns": ["model.safetensors"], "target_subdir": "",
                     "files": [_source_file("model.safetensors", b"model-main")]},
                    {"repo_id": "models/vae", "revision": "rev-vae",
                     "allow_patterns": ["vae.safetensors"], "target_subdir": "vae",
                     "files": [_source_file("vae.safetensors", b"model-vae")]},
                ],
            })
            calls = []
            def snapshot_download(**kwargs):
                calls.append(kwargs)
                payload = b"model-main" if kwargs["repo_id"] == "models/main" else b"model-vae"
                relative = "model.safetensors" if kwargs["repo_id"] == "models/main" else "vae.safetensors"
                target = Path(kwargs["local_dir"]) / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payload)
                return kwargs["local_dir"]
            fake_hub = SimpleNamespace(snapshot_download=snapshot_download)
            with mock.patch.dict(sys.modules, {"huggingface_hub": fake_hub}):
                result = media._worker_download("fallback/model", "fallback-rev", destination, state_path)
            self.assertEqual(result, 0)
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0]["allow_patterns"], ["model.safetensors"])
            self.assertEqual(calls[1]["allow_patterns"], ["vae.safetensors"])
            self.assertEqual(Path(calls[1]["local_dir"]), destination / "vae")
            state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(state["status"], "completed")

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

    def test_worker_persists_transfer_progress_without_scanning_the_destination(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            destination = root / "bundle"
            state_path = root / "state.json"
            media._write_json(state_path, {
                "job_id": "b" * 32, "status": "running", "target": str(destination),
                "total_bytes": 150 * 1024**2, "downloaded_bytes": 0,
                "download_plan": [
                    {"repo_id": "models/main", "revision": "rev-main",
                     "allow_patterns": ["model.safetensors"], "target_subdir": "",
                     "total_bytes": 100 * 1024**2,
                     "files": [_source_file("model.safetensors", b"model-main")]},
                    {"repo_id": "models/vae", "revision": "rev-vae",
                     "allow_patterns": ["vae.safetensors"], "target_subdir": "vae",
                     "total_bytes": 50 * 1024**2,
                     "files": [_source_file("vae.safetensors", b"model-vae")]},
                ],
            })
            observations = []

            class FakeTqdm:
                def __init__(self, *args, **kwargs):
                    self.n = int(kwargs.get("initial", 0))
                def update(self, amount=1):
                    self.n += amount
                    return True
                def close(self):
                    return None

            def snapshot_download(**kwargs):
                payload = b"model-main" if kwargs["repo_id"] == "models/main" else b"model-vae"
                relative = "model.safetensors" if kwargs["repo_id"] == "models/main" else "vae.safetensors"
                target = Path(kwargs["local_dir"]) / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payload)
                bar_type = kwargs["tqdm_class"]
                if kwargs["repo_id"] == "models/main":
                    transfer = bar_type(total=100 * 1024**2, desc="Downloading bytes")
                    transfer.update(80 * 1024**2)
                    reconstruct = bar_type(total=100 * 1024**2, desc="Reconstructing (incomplete total...)")
                    reconstruct.update(70 * 1024**2)
                else:
                    reconstruct = bar_type(total=50 * 1024**2, desc="Reconstructing (incomplete total...)")
                    reconstruct.update(40 * 1024**2)
                observations.append(json.loads(state_path.read_text(encoding="utf-8")))
                return kwargs["local_dir"]

            fake_hub = SimpleNamespace(snapshot_download=snapshot_download)
            fake_tqdm = SimpleNamespace(tqdm=FakeTqdm)
            with mock.patch.dict(sys.modules, {
                "huggingface_hub": fake_hub, "tqdm": SimpleNamespace(auto=fake_tqdm),
                "tqdm.auto": fake_tqdm,
            }), mock.patch.object(media, "_directory_bytes", side_effect=AssertionError("poll-time scan is forbidden")):
                result = media._worker_download("fallback/model", "fallback-rev", destination, state_path)

            self.assertEqual(result, 0)
            self.assertTrue(observations)
            self.assertEqual(observations[0]["downloaded_bytes"], 80 * 1024**2)
            self.assertAlmostEqual(observations[0]["download_progress"], 53.3, delta=0.1)
            self.assertEqual(observations[-1]["downloaded_bytes"], 140 * 1024**2)
            final = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(final["status"], "completed")
            self.assertEqual(final["downloaded_bytes"], 150 * 1024**2)
            self.assertEqual(final["download_progress"], 100)
            self.assertFalse(final["progress_indeterminate"])

    def test_running_status_uses_persisted_progress_without_directory_rescan(self):
        with tempfile.TemporaryDirectory() as temporary:
            manager = media.MediaDownloadManager(Path(temporary) / "AI", Path(__file__).resolve().parents[1])
            manager.jobs_dir.mkdir(parents=True)
            job_id = "d" * 32
            media._write_json(manager._state_path(job_id), {
                "job_id": job_id, "status": "running", "pid": 1234,
                "target": str(manager.root / "Models" / "Downloads" / "Image" / "flux"),
                "total_bytes": 1000, "downloaded_bytes": 400,
                "download_progress": 40.0, "progress_indeterminate": False,
            })
            with mock.patch.object(media, "_process_alive", return_value=True), \
                 mock.patch.object(media, "_directory_bytes", side_effect=AssertionError("unexpected full folder scan")):
                result = manager.status(job_id)
            self.assertEqual(result["downloaded_bytes"], 400)
            self.assertEqual(result["download_progress"], 40.0)
            self.assertFalse(result["progress_indeterminate"])

    def test_listing_completed_tts_job_does_not_start_runtime_preparation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            manager = media.MediaDownloadManager(root, Path(__file__).resolve().parents[1])
            manager.jobs_dir.mkdir(parents=True)
            target = root / "Models" / "Downloads" / "TTS" / "kokoro-82m"
            target.mkdir(parents=True)
            (target / "weights.gguf").write_bytes(b"weights")
            job_id = "f" * 32
            media._write_json(manager._state_path(job_id), {
                "job_id": job_id, "category": "tts", "model_id": "kokoro-82m",
                "model": "Kokoro TTS", "repo_id": "simonfxr/kokoro.cpp-GGUF",
                "revision": "download-rev", "license": "MIT",
                "status": "completed", "target": str(target),
                "completed_at": media._now(),
            })
            result = manager.list()
            self.assertEqual(len(result["history"]), 1)
            self.assertEqual(result["history"][0]["status"], "completed")
            self.assertNotIn("prepare_pid", result["history"][0])
            registry = root / "Models" / "Registry" / "TTS" / "kokoro-82m.json"
            self.assertTrue(registry.is_file())

    def test_removed_model_target_retires_old_ready_job(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            manager = media.MediaDownloadManager(root, Path(__file__).resolve().parents[1])
            manager.jobs_dir.mkdir(parents=True)
            job_id = "e" * 32
            target = root / "Models" / "Downloads" / "TTS" / "kokoro-82m"
            media._write_json(manager._state_path(job_id), {
                "job_id": job_id, "category": "tts", "model_id": "kokoro-82m",
                "status": "ready", "target": str(target),
            })
            result = manager.status(job_id)
            self.assertEqual(result["status"], "uninstalled")
            self.assertEqual(result["stage"], "uninstalled")
            self.assertEqual(json.loads(manager._state_path(job_id).read_text())["status"], "uninstalled")

    def test_download_plan_completeness_requires_all_expected_files_and_sizes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "model.safetensors").write_bytes(b"weights")
            plan = [{"target_subdir": "", "files": [{"path": "model.safetensors", "size_bytes": 7}]}]
            self.assertTrue(media._download_plan_complete(root, plan))
            source_file = _source_file("model.safetensors", b"weights")
            source_plan = [{"target_subdir": "", "files": [source_file]}]
            self.assertFalse(media._download_plan_complete(root, source_plan))
            media.artifact_integrity.write_directory_manifest(
                root, source_files=[source_file]
            )
            self.assertTrue(media._download_plan_complete(root, source_plan))
            plan[0]["files"][0]["size_bytes"] = 8
            self.assertFalse(media._download_plan_complete(root, plan))
            plan[0]["files"][0]["size_bytes"] = 7
            (root / "config.json").symlink_to(root / "model.safetensors")
            plan[0]["files"].append({"path": "config.json", "size_bytes": 7})
            self.assertFalse(media._download_plan_complete(root, plan))

    def test_download_plan_completeness_checks_expected_git_blob_sha1(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = b"small config"
            (root / "config.json").write_bytes(data)
            entry = {
                "path": "config.json",
                "size_bytes": len(data),
                "source_sha256": None,
                "source_git_blob_sha1": _git_blob_sha1(data),
            }
            plan = [{"target_subdir": "", "files": [entry]}]
            self.assertFalse(media._download_plan_complete(root, plan))
            media.artifact_integrity.write_directory_manifest(root, source_files=[entry])
            self.assertTrue(media._download_plan_complete(root, plan))
            wrong = dict(entry)
            wrong["source_git_blob_sha1"] = "0" * 40
            self.assertFalse(media._download_plan_complete(root, [{"target_subdir": "", "files": [wrong]}]))

    def test_list_separates_active_attention_and_deduplicated_history(self):
        with tempfile.TemporaryDirectory() as temporary:
            manager = media.MediaDownloadManager(Path(temporary) / "AI", Path(__file__).resolve().parents[1])
            manager.jobs_dir.mkdir(parents=True)
            prepared_target = manager.root / "Models" / "Downloads" / "TTS" / "piper-cadu-medium"
            prepared_target.mkdir(parents=True)
            (prepared_target / "weights.bin").write_bytes(b"preserved")
            states = [
                {"job_id": "5" * 32, "category": "image", "model_id": "stable-diffusion-1-5",
                 "status": "running", "pid": 0, "total_bytes": 100, "downloaded_bytes": 10},
                {"job_id": "1" * 32, "category": "image", "model_id": "stable-diffusion-1-5",
                 "status": "cancelled", "updated_at": "2026-12-01T00:00:00+00:00"},
                {"job_id": "2" * 32, "category": "image", "model_id": "dreamshaper-8-lcm",
                 "status": "cancelled", "updated_at": "2026-12-01T00:01:00+00:00"},
                {"job_id": "3" * 32, "category": "tts", "model_id": "kokoro-82m",
                 "status": "running", "pid": 0, "total_bytes": 100, "downloaded_bytes": 10},
                {"job_id": "4" * 32, "category": "tts", "model_id": "piper-cadu-medium",
                 "status": "downloaded_unprepared", "overall_progress": 35},
            ]
            for state in states:
                media._write_json(manager._state_path(state["job_id"]), state)
            result = manager.list()
            self.assertEqual(len(result["jobs"]), 2)
            self.assertEqual({job["model_id"] for job in result["jobs"]},
                             {"stable-diffusion-1-5", "kokoro-82m"})
            self.assertEqual(len(result["attention"]), 1)
            self.assertEqual(len(result["history"]), 1)
            self.assertEqual(result["history"][0]["job_id"], "2" * 32)

    def test_clear_history_removes_terminal_records_and_logs_but_preserves_models_and_attention(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            manager = media.MediaDownloadManager(root, Path(__file__).resolve().parents[1])
            manager.jobs_dir.mkdir(parents=True)
            active_id = "a" * 32
            terminal_id = "b" * 32
            attention_id = "c" * 32
            target = root / "Models" / "Downloads" / "TTS" / "kokoro-82m"
            target.mkdir(parents=True)
            weights = target / "weights.gguf"
            weights.write_bytes(b"model weights")
            registry = root / "Models" / "Registry" / "TTS" / "kokoro-82m.json"
            registry.parent.mkdir(parents=True)
            media._write_json(registry, {"status": "ready", "model_id": "kokoro-82m"})
            states = [
                {"job_id": active_id, "category": "image", "model_id": "flux-1-dev", "status": "running", "pid": 12345},
                {"job_id": terminal_id, "category": "image", "model_id": "flux-1-dev", "status": "failed"},
                {"job_id": attention_id, "category": "tts", "model_id": "kokoro-82m", "status": "downloaded_unprepared"},
            ]
            for state in states:
                media._write_json(manager._state_path(state["job_id"]), state)
            log = manager.jobs_dir / (terminal_id + ".log")
            log.write_text("old worker output", encoding="utf-8")

            with mock.patch.object(media, "_managed_download_alive", return_value=True):
                result = manager.clear_history()

            self.assertEqual(result["deleted"], 1)
            self.assertEqual(result["removed_logs"], 1)
            self.assertEqual(result["preserved_active"], 1)
            self.assertEqual(result["preserved_attention"], 1)
            self.assertFalse(manager._state_path(terminal_id).exists())
            self.assertFalse(log.exists())
            self.assertTrue(manager._state_path(active_id).exists())
            self.assertTrue(manager._state_path(attention_id).exists())
            self.assertEqual(weights.read_bytes(), b"model weights")
            self.assertEqual(json.loads(registry.read_text(encoding="utf-8"))["status"], "ready")

    def test_worker_rejects_symlinked_source_subdirectory_before_snapshot_download(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            destination = root / "Models" / "Downloads" / "Image" / "bundle"
            outside = root / "outside"
            destination.mkdir(parents=True)
            outside.mkdir()
            try:
                (destination / "vae").symlink_to(outside, target_is_directory=True)
            except OSError:
                self.skipTest("symlinks are unavailable")
            state_path = root / "job.json"
            media._write_json(state_path, {
                "job_id": "c" * 32, "status": "running", "target": str(destination),
                "storage_root": str(root),
                "download_plan": [{
                    "repo_id": "models/vae", "revision": "pinned",
                    "allow_patterns": ["vae.safetensors"], "target_subdir": "vae",
                    "total_bytes": 7, "files": [{"path": "vae.safetensors", "size_bytes": 7}],
                }],
            })
            snapshot = mock.Mock()
            fake_hub = SimpleNamespace(snapshot_download=snapshot)
            with mock.patch.dict(sys.modules, {"huggingface_hub": fake_hub}):
                result = media._worker_download("models/vae", "pinned", destination, state_path)
            self.assertEqual(result, 1)
            snapshot.assert_not_called()
            state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(state["status"], "failed")
            self.assertEqual(state["error"], "media_download_storage_unsafe")
            self.assertEqual(list(outside.iterdir()), [])

    def test_corrupt_active_progress_keeps_a_conservative_disk_reservation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            agent_dir = Path(__file__).resolve().parents[1]
            env_python = root / "Environments" / "MediaDownloader" / "bin" / "python"
            env_python.parent.mkdir(parents=True)
            env_python.write_text("#!/bin/sh\n", encoding="utf-8")
            env_python.chmod(0o700)
            manager = media.MediaDownloadManager(root, agent_dir)
            manager.jobs_dir.mkdir(parents=True)
            active_id = "b" * 32
            media._write_json(manager._state_path(active_id), {
                "job_id": active_id, "category": "image", "model_id": "dreamshaper-8-lcm",
                "status": "running", "pid": 12345,
                "total_bytes": "corrupt", "downloaded_bytes": "corrupt",
            })
            with mock.patch.object(manager, "_inspect", return_value={
                "ok": True, "revision": "pinned-revision", "total_bytes": 1,
                "file_count": 1, "files": [{"path": "model.safetensors", "size_bytes": 1}],
            }), mock.patch.object(media, "_process_alive", return_value=True), \
                 mock.patch.object(media.shutil, "disk_usage", return_value=SimpleNamespace(free=media.DISK_RESERVE_BYTES + 1)):
                with self.assertRaisesRegex(OSError, "insufficient_disk_space"):
                    manager.start("image", "flux-1-schnell")
            self.assertEqual(len(list(manager.jobs_dir.glob("*.json"))), 1)

    def test_downloader_missing_is_reported_without_falling_back_to_system_python(self):
        with tempfile.TemporaryDirectory() as temporary:
            manager = media.MediaDownloadManager(Path(temporary) / "AI", Path(__file__).resolve().parents[1])
            with self.assertRaisesRegex(RuntimeError, "media_downloader_not_installed"):
                manager.start("tts", "kokoro-82m")


    def test_preexisting_symlink_in_download_tree_is_rejected_before_inspection(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            outside = Path(temporary) / "outside"
            outside.mkdir()
            downloads = root / "Models" / "Downloads"
            downloads.mkdir(parents=True)
            try:
                (downloads / "Image").symlink_to(outside, target_is_directory=True)
            except OSError:
                self.skipTest("symlinks are unavailable")
            agent_dir = Path(__file__).resolve().parents[1]
            env_python = root / "Environments" / "MediaDownloader" / "bin" / "python"
            env_python.parent.mkdir(parents=True)
            env_python.write_text("#!/bin/sh\n", encoding="utf-8")
            env_python.chmod(0o700)
            manager = media.MediaDownloadManager(root, agent_dir)
            with mock.patch.object(manager, "_inspect") as inspect, \
                 mock.patch.object(media.subprocess, "Popen") as popen:
                with self.assertRaisesRegex(RuntimeError, "media_download_storage_unsafe"):
                    manager.start("image", "flux-1-schnell")
            inspect.assert_not_called()
            popen.assert_not_called()
            self.assertEqual(list(outside.iterdir()), [])

    def test_preflight_reserves_remaining_bytes_of_active_downloads(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            agent_dir = Path(__file__).resolve().parents[1]
            env_python = root / "Environments" / "MediaDownloader" / "bin" / "python"
            env_python.parent.mkdir(parents=True)
            env_python.write_text("#!/bin/sh\n", encoding="utf-8")
            env_python.chmod(0o700)
            manager = media.MediaDownloadManager(root, agent_dir)
            manager.jobs_dir.mkdir(parents=True)
            active_id = "a" * 32
            media._write_json(manager._state_path(active_id), {
                "job_id": active_id, "category": "image", "model_id": "dreamshaper-8-lcm",
                "status": "running", "pid": 12345,
                "total_bytes": 700, "downloaded_bytes": 0,
            })
            with mock.patch.object(manager, "_inspect", return_value={
                "ok": True, "revision": "pinned-revision", "total_bytes": 600,
                "file_count": 1, "files": [{"path": "model.safetensors", "size_bytes": 600}],
            }), mock.patch.object(media, "_process_alive", return_value=True), \
                 mock.patch.object(media.shutil, "disk_usage", return_value=SimpleNamespace(free=1200)), \
                 mock.patch.object(media, "DISK_RESERVE_BYTES", 100):
                with self.assertRaisesRegex(OSError, "insufficient_disk_space"):
                    manager.start("image", "flux-1-schnell")
            self.assertEqual(len(list(manager.jobs_dir.glob("*.json"))), 1)


    def test_start_places_vision_bundle_in_vision_folder_and_records_both_artifacts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            agent_dir = Path(__file__).resolve().parents[1]
            env_python = root / "Environments" / "MediaDownloader" / "bin" / "python"
            env_python.parent.mkdir(parents=True)
            env_python.write_text("#!/bin/sh\\n", encoding="utf-8")
            env_python.chmod(0o700)
            manager = media.MediaDownloadManager(root, agent_dir)
            process = SimpleNamespace(pid=23456)
            inspected = {
                "ok": True,
                "revision": "abcdef0123456789",
                "total_bytes": 3_340_000_000,
                "file_count": 2,
                "files": [
                    {"path": "Qwen3-VL-4B-Instruct-Q4_K_M.gguf", "size_bytes": 2_500_000_000},
                    {"path": "mmproj-BF16.gguf", "size_bytes": 840_000_000},
                ],
            }
            with mock.patch.object(manager, "_inspect", return_value=inspected) as inspect, mock.patch.object(
                media.shutil, "disk_usage", return_value=SimpleNamespace(free=10 * 1024**3)
            ), mock.patch.object(media.subprocess, "Popen", return_value=process):
                result = manager.start("vision", "qwen3-vl-4b-q4-k-m")
            expected = root / "Models" / "Downloads" / "Vision" / "qwen3-vl-4b-q4-k-m"
            self.assertEqual(Path(result["target"]), expected)
            self.assertEqual(result["status"], "running")
            self.assertTrue(expected.is_dir())
            self.assertEqual(inspect.call_args.args[0], "unsloth/Qwen3-VL-4B-Instruct-GGUF")
            self.assertEqual(
                inspect.call_args.args[2],
                ["Qwen3-VL-4B-Instruct-Q4_K_M.gguf", "mmproj-BF16.gguf"],
            )
            state = json.loads((manager.jobs_dir / (result["job_id"] + ".json")).read_text(encoding="utf-8"))
            self.assertEqual(state["category"], "vision")
            self.assertEqual(state["total_files"], 2)
            self.assertEqual(state["total_bytes"], 3_340_000_000)

class VerifiedVoiceAdapterGateTests(unittest.TestCase):
    def test_unverified_tts_adapter_is_rejected_before_downloader_or_hub_access(self):
        with tempfile.TemporaryDirectory() as temporary:
            manager = media.MediaDownloadManager(Path(temporary) / "AI", Path(__file__).resolve().parents[1])
            with mock.patch.object(manager, "_inspect") as inspect:
                with self.assertRaisesRegex(RuntimeError, "voice_runtime_adapter_not_verified"):
                    manager.start("tts", "xtts-v2")
            inspect.assert_not_called()


class MediaJobCancellationTests(unittest.TestCase):
    def make_job(self, root: Path, status: str, **extra):
        manager = media.MediaDownloadManager(root, Path(__file__).resolve().parents[1])
        manager.jobs_dir.mkdir(parents=True, exist_ok=True)
        job_id = "c" * 32
        media._write_json(manager._state_path(job_id), {
            "job_id": job_id, "category": "tts", "model_id": "kokoro-82m",
            "status": status, "pid": 0, "prepare_pid": 0, **extra,
        })
        return manager, job_id, manager._state_path(job_id)

    def test_cancel_waits_for_download_process_group_before_marking_cancelled(self):
        with tempfile.TemporaryDirectory() as temporary:
            manager, job_id, path = self.make_job(Path(temporary) / "AI", "running", pid=12345)
            with mock.patch.object(media, "_terminate_process_group") as terminate:
                result = manager.cancel(job_id)
            terminate.assert_called_once_with(12345)
            self.assertEqual(result["status"], "cancelled")
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["status"], "cancelled")

    def test_cancel_preparation_preserves_weights_and_marks_unprepared_only_after_stop(self):
        with tempfile.TemporaryDirectory() as temporary:
            manager, job_id, path = self.make_job(Path(temporary) / "AI", "preparing", prepare_pid=23456)
            with mock.patch.object(media, "_terminate_process_group") as terminate:
                result = manager.cancel(job_id)
            terminate.assert_called_once_with(23456)
            self.assertEqual(result["status"], "downloaded_unprepared")
            self.assertEqual(result["preparation_reason"], "cancelled_by_user")

    def test_failed_termination_does_not_publish_a_terminal_state(self):
        with tempfile.TemporaryDirectory() as temporary:
            manager, job_id, path = self.make_job(Path(temporary) / "AI", "running", pid=34567)
            with mock.patch.object(media, "_terminate_process_group", side_effect=RuntimeError("media_job_termination_unconfirmed")):
                with self.assertRaisesRegex(RuntimeError, "media_job_termination_unconfirmed"):
                    manager.cancel(job_id)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["status"], "running")

    def test_worker_completion_wins_a_cancel_race(self):
        with tempfile.TemporaryDirectory() as temporary:
            manager, job_id, path = self.make_job(Path(temporary) / "AI", "running", pid=45678)

            def finish_before_cancel(_pid):
                state = json.loads(path.read_text(encoding="utf-8"))
                state.update({"status": "completed", "completed_at": media._now()})
                media._write_json(path, state)

            with mock.patch.object(media, "_terminate_process_group", side_effect=finish_before_cancel):
                result = manager.cancel(job_id)
            self.assertEqual(result["status"], "completed")
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["status"], "completed")


class MediaDownloadProcessSupervisionTests(unittest.TestCase):
    def test_job_state_updates_merge_concurrent_fields(self):
        with tempfile.TemporaryDirectory() as temporary:
            state_path = Path(temporary) / "job.json"
            media._write_json(state_path, {"status": "running", "downloaded_bytes": 0})
            barrier = threading.Barrier(3)
            failures = []

            def update(fields):
                try:
                    barrier.wait(timeout=3)
                    media._update_job_state(state_path, fields, expected_status="running")
                except Exception as exc:
                    failures.append(exc)

            workers = [
                threading.Thread(target=update, args=({"pid": 1234, "process_group_id": 1234},)),
                threading.Thread(target=update, args=({"downloaded_bytes": 8192, "download_progress": 75.0},)),
            ]
            for worker in workers:
                worker.start()
            barrier.wait(timeout=3)
            for worker in workers:
                worker.join(timeout=3)

            self.assertFalse(failures)
            self.assertTrue(all(not worker.is_alive() for worker in workers))
            state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(state["pid"], 1234)
            self.assertEqual(state["process_group_id"], 1234)
            self.assertEqual(state["downloaded_bytes"], 8192)
            self.assertEqual(state["download_progress"], 75.0)

    def test_download_watcher_records_external_signal_termination(self):
        with tempfile.TemporaryDirectory() as temporary:
            state_path = Path(temporary) / "job.json"
            media._write_json(state_path, {
                "status": "running", "downloaded_bytes": 4096,
                "stage": "download",
            })

            class KilledWorker:
                def wait(self):
                    return -9

            media._watch_download_process(KilledWorker(), state_path)
            state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(state["status"], "interrupted")
            self.assertEqual(state["error"], "worker_terminated_by_signal")
            self.assertEqual(state["worker_exit_code"], -9)
            self.assertEqual(state["worker_termination_signal"], "SIGKILL")
            self.assertEqual(state["downloaded_bytes"], 4096)

    def test_terminal_state_guard_prevents_stale_reconciliation(self):
        with tempfile.TemporaryDirectory() as temporary:
            state_path = Path(temporary) / "job.json"
            media._write_json(state_path, {"status": "completed", "downloaded_bytes": 1024})
            state, changed = media._update_job_state(
                state_path,
                {"status": "interrupted", "error": "process_ended_unexpectedly"},
                expected_status="running",
            )
            self.assertFalse(changed)
            self.assertEqual(state["status"], "completed")
            self.assertNotIn("error", state)

    def test_manager_lock_excludes_a_second_manager_instance(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            first = media.MediaDownloadManager(root, Path(__file__).resolve().parents[1])
            second = media.MediaDownloadManager(root, Path(__file__).resolve().parents[1])
            with first._manager_lock(timeout=1.0):
                with self.assertRaisesRegex(RuntimeError, "media_download_manager_busy"):
                    with second._manager_lock(timeout=0.1):
                        self.fail("second manager entered the reservation critical section")

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux /proc process-group semantics")
    def test_download_group_remains_alive_after_worker_leader_exits(self):
        child_code = "import time; time.sleep(10)"
        leader_code = (
            "import subprocess,sys; child=subprocess.Popen([sys.executable,'-c',"
            + repr(child_code)
            + "]); print(child.pid, flush=True)"
        )
        leader = subprocess.Popen(
            [sys.executable, "-c", leader_code],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, start_new_session=True,
        )
        child_pid = 0
        try:
            child_pid = int(leader.stdout.readline().strip())
            leader.wait(timeout=5)
            self.assertFalse(media._process_alive(leader.pid))
            self.assertTrue(media._process_group_alive(leader.pid, leader.pid))
            state = {
                "pid": leader.pid,
                "process_group_id": leader.pid,
                "process_session_id": leader.pid,
            }
            self.assertTrue(media._managed_download_alive(state))
            media._terminate_process_group(leader.pid, term_timeout=1.0, kill_timeout=1.0)
            self.assertFalse(media._process_group_alive(leader.pid, leader.pid))
        finally:
            if leader.poll() is None:
                leader.kill()
                leader.wait(timeout=2)
            if child_pid:
                try:
                    os.kill(child_pid, 9)
                except (ProcessLookupError, PermissionError):
                    pass

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux /proc process-group semantics")
    def test_process_group_check_rejects_a_different_session(self):
        process = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(5)"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        try:
            self.assertTrue(media._process_group_alive(process.pid, process.pid))
            self.assertFalse(media._process_group_alive(process.pid, process.pid + 1))
        finally:
            media._terminate_process_group(process.pid, term_timeout=1.0, kill_timeout=1.0)


class DownloadInstallationReconciliationTests(unittest.TestCase):
    def test_status_rejects_symlinked_registry_parent_before_receipt_write(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            manager = media.MediaDownloadManager(root, Path(__file__).resolve().parents[1])
            manager.jobs_dir.mkdir(parents=True)
            target = root / "Models" / "Downloads" / "TTS" / "kokoro-82m"
            target.mkdir(parents=True)
            (target / "weights.onnx").write_bytes(b"weights")
            outside = Path(temporary) / "outside"
            outside.mkdir()
            receipt = outside / "kokoro-82m.json"
            receipt.write_text(json.dumps({
                "status": "ready", "model_id": "kokoro-82m", "activated": True,
            }), encoding="utf-8")
            registry_parent = root / "Models" / "Registry" / "TTS"
            registry_parent.parent.mkdir(parents=True)
            try:
                registry_parent.symlink_to(outside, target_is_directory=True)
            except OSError:
                self.skipTest("symlinks are unavailable")
            job_id = "b" * 32
            media._write_json(manager._state_path(job_id), {
                "job_id": job_id, "category": "tts", "model_id": "kokoro-82m",
                "status": "ready", "target": str(target),
            })

            state = manager.status(job_id)

            self.assertEqual(state["status"], "failed")
            self.assertEqual(state["error"], "media_download_storage_unsafe")
            outside_receipt = json.loads(receipt.read_text(encoding="utf-8"))
            self.assertEqual(outside_receipt["status"], "ready")
            self.assertTrue(outside_receipt["activated"])

    def test_receipt_does_not_keep_a_deleted_model_marked_as_downloaded(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            manager = media.MediaDownloadManager(root, Path(__file__).resolve().parents[1])
            manager.jobs_dir.mkdir(parents=True)
            job_id = "d" * 32
            target = root / "Models" / "Downloads" / "TTS" / "kokoro-82m"
            registry = root / "Models" / "Registry" / "TTS" / "kokoro-82m.json"
            registry.parent.mkdir(parents=True)
            media._write_json(registry, {
                "schema_version": 1, "status": "ready", "model_id": "kokoro-82m",
                "activated": True, "download_plan": [],
            })
            media._write_json(manager._state_path(job_id), {
                "job_id": job_id, "category": "tts", "model_id": "kokoro-82m",
                "status": "ready", "target": str(target),
            })
            state = manager.status(job_id)
            self.assertEqual(state["status"], "uninstalled")
            saved_receipt = json.loads(registry.read_text(encoding="utf-8"))
            self.assertEqual(saved_receipt["status"], "uninstalled")
            self.assertFalse(saved_receipt["activated"])

    def test_nonempty_directory_with_incomplete_verified_manifest_is_not_installed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            manager = media.MediaDownloadManager(root, Path(__file__).resolve().parents[1])
            manager.jobs_dir.mkdir(parents=True)
            job_id = "c" * 32
            target = root / "Models" / "Downloads" / "Image" / "flux-1-dev"
            target.mkdir(parents=True)
            (target / "model.safetensors").write_bytes(b"short")
            plan = [{
                "target_subdir": "",
                "files": [{"path": "model.safetensors", "size_bytes": 100}],
            }]
            registry = root / "Models" / "Registry" / "Image" / "flux-1-dev.json"
            registry.parent.mkdir(parents=True)
            media._write_json(registry, {
                "schema_version": 1, "status": "downloaded",
                "model_id": "flux-1-dev", "download_plan": plan,
            })
            media._write_json(manager._state_path(job_id), {
                "job_id": job_id, "category": "image", "model_id": "flux-1-dev",
                "status": "downloaded", "target": str(target),
            })
            state = manager.status(job_id)
            self.assertEqual(state["status"], "failed")
            self.assertEqual(state["error"], "media_download_artifacts_incomplete")
            saved_receipt = json.loads(registry.read_text(encoding="utf-8"))
            self.assertEqual(saved_receipt["status"], "failed")

if __name__ == "__main__":
    unittest.main()
