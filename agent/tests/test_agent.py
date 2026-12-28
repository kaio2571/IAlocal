import base64
import hashlib
import http.client
import io
import json
import tempfile
import threading
from types import SimpleNamespace
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ialocal_agent as agent
import settings_store


class UtilityTests(unittest.TestCase):
    def test_format_bytes(self):
        self.assertEqual(agent._format_bytes(0), "")
        self.assertEqual(agent._format_bytes(1024), "1 KB")
        self.assertEqual(agent._format_bytes(1024 ** 3), "1.0 GB")

    def test_speech_text_removes_emoji_graphemes_without_corrupting_words_numbers_or_punctuation(self):
        self.assertEqual(
            agent.normalize_speech_text("Olá 👋🏽, tudo bem? 😀🚀"),
            "Olá, tudo bem?",
        )
        self.assertEqual(
            agent.normalize_speech_text("Família 👨‍👩‍👧‍👦 e bandeira 🇧🇷."),
            "Família e bandeira.",
        )
        self.assertEqual(agent.normalize_speech_text("Passo 1️⃣: avance 2.5°C."), "Passo: avance 2.5°C.")
        self.assertEqual(agent.normalize_speech_text("😀🚀👋"), "")
        self.assertEqual(agent.normalize_speech_text("Texto sem emoji mantém acentos: ação, coração."), "Texto sem emoji mantém acentos: ação, coração.")
        self.assertEqual(agent.normalize_speech_text("Copyright © 2026. A marca é ™."), "Copyright © 2026. A marca é ™.")

    def test_ollama_manifest_is_discovered_without_server(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = root / "manifests" / "registry.ollama.ai" / "library" / "qwen3.5" / "9b"
            manifest.parent.mkdir(parents=True)
            manifest.write_text(json.dumps({
                "layers": [
                    {"mediaType": "application/vnd.ollama.image.model", "size": 123456},
                    {"mediaType": "application/vnd.ollama.image.template", "size": 100},
                ]
            }), encoding="utf-8")
            models = agent._ollama_manifest_models(root)
            self.assertEqual(len(models), 1)
            self.assertEqual(models[0]["name"], "qwen3.5:9b")
            self.assertEqual(models[0]["size_bytes"], 123456)

    def test_ollama_manifest_namespaced_model(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = root / "manifests-v2" / "ollama.com" / "library" / "example" / "latest"
            manifest.parent.mkdir(parents=True)
            manifest.write_text('{"layers": []}', encoding="utf-8")
            models = agent._ollama_manifest_models(root)
            self.assertEqual(models[0]["name"], "example:latest")

    def test_ollama_chat_model_inspection_reads_show_only_on_demand(self):
        model_name = "qwen3.5:4b"
        show = {
            "model_info": {
                "general.architecture": "qwen3_5",
                "qwen3_5.block_count": 32,
                "qwen3_5.embedding_length": 2560,
                "qwen3_5.feed_forward_length": 9728,
                "qwen3_5.attention.head_count": 16,
                "qwen3_5.attention.head_count_kv": 4,
                "qwen3_5.attention.key_length": 256,
                "qwen3_5.vocab_size": 151936,
                "qwen3_5.context_length": 32768,
            }
        }
        api_model = {
            "name": model_name,
            "family": "qwen3_5",
            "size_bytes": 1024,
            "parameter_size": "4B",
            "quantization": "Q4_K_M",
        }
        with (
            mock.patch.object(agent, "collect_inventory", return_value={"models": []}),
            mock.patch.object(agent, "_ollama_api", return_value=([api_model], True)),
            mock.patch.object(agent, "_annotate_model_provenance", side_effect=lambda models: models),
            mock.patch.object(agent, "llama_cpp_chat_models", return_value=[]),
            mock.patch.object(agent.rustingstrata_runtime, "chat_models", return_value=[]),
            mock.patch.object(
                agent.development_agent_pack,
                "model_entry",
                return_value={"name": "agent-pack", "backend": "agent-pack"},
            ),
            mock.patch.object(agent, "_ollama_model_show", return_value=show) as model_show,
        ):
            inventory = agent.ollama_chat_models()
            model_show.assert_not_called()
            self.assertIsNone(inventory["architecture_inspection"])

            inspected = agent.ollama_chat_models(inspect_model=model_name)
            model_show.assert_called_once_with(model_name)

            model_show.return_value = None
            unavailable = agent.ollama_chat_models(inspect_model=model_name)
            self.assertEqual(unavailable["architecture_inspection"]["status"], "unavailable")

        self.assertEqual(inspected["architecture_inspection"], {
            "model": model_name,
            "source": "ollama_api_show",
            "status": "received",
        })
        qwen = next(item for item in inspected["models"] if item["name"] == model_name)
        dimensions = qwen["architecture_profile"]["dimensions"]
        self.assertEqual(dimensions["block_count"], 32)
        self.assertEqual(dimensions["embedding_length"], 2560)
        self.assertEqual(dimensions["feed_forward_length"], 9728)
        self.assertEqual(dimensions["attention_heads"], 16)
        self.assertEqual(dimensions["kv_heads"], 4)

    def test_selected_ollama_architecture_inspection_does_not_poll_inventory(self):
        model_name = "qwen3.5:4b"
        show = {
            "model_info": {
                "general.architecture": "qwen3_5",
                "qwen3_5.block_count": 32,
                "qwen3_5.embedding_length": 2560,
                "qwen3_5.feed_forward_length": 9728,
            }
        }
        with (
            mock.patch.object(agent, "_ollama_model_show", return_value=show) as model_show,
            mock.patch.object(agent, "collect_inventory", side_effect=AssertionError("inventory must not be polled")),
            mock.patch.object(agent, "_ollama_api", side_effect=AssertionError("/api/tags must not be polled")),
            mock.patch.object(agent, "ollama_chat_models", side_effect=AssertionError("model list must not be rebuilt")),
        ):
            result = agent.inspect_ollama_chat_model(model_name)
            model_show.assert_called_once_with(model_name)
        self.assertEqual(result["model"], model_name)
        self.assertEqual(result["source"], "ollama_api_show")
        self.assertEqual(result["status"], "received")
        self.assertFalse(result["measured"])
        self.assertEqual(result["architecture_profile"]["dimensions"]["block_count"], 32)

        with mock.patch.object(agent, "_ollama_model_show", return_value=None):
            unavailable = agent.inspect_ollama_chat_model(model_name)
        self.assertEqual(unavailable["status"], "unavailable")
        self.assertIsNone(unavailable["architecture_profile"])

    def test_ollama_uninstall_removes_model_and_only_unshared_blobs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest_root = root / "manifests" / "registry.ollama.ai" / "library"
            blobs = root / "blobs"
            blobs.mkdir(parents=True)
            shared = "sha256:" + ("a" * 64)
            unique = "sha256:" + ("b" * 64)
            for digest in (shared, unique):
                (blobs / ("sha256-" + digest.split(":", 1)[1])).write_bytes(b"model blob")
            model_manifest = manifest_root / "qwen3.5" / "9b"
            model_manifest.parent.mkdir(parents=True)
            model_manifest.write_text(json.dumps({
                "config": {"digest": shared}, "layers": [{"digest": unique}]
            }), encoding="utf-8")
            other_manifest = manifest_root / "other" / "latest"
            other_manifest.parent.mkdir(parents=True)
            other_manifest.write_text(json.dumps({"layers": [{"digest": shared}]}), encoding="utf-8")
            with mock.patch.object(agent, "_ollama_roots", return_value=[root]), \
                 mock.patch.object(agent, "_local_json_api", return_value=None):
                result = agent.uninstall_ollama_model("qwen3.5:9b")
            self.assertEqual(result["removed_manifests"], 1)
            self.assertEqual(result["deleted_blobs"], 1)
            self.assertEqual(result["preserved_shared_blobs"], 1)
            self.assertFalse(model_manifest.exists())
            self.assertTrue(other_manifest.exists())
            self.assertTrue((blobs / ("sha256-" + shared.split(":", 1)[1])).exists())
            self.assertFalse((blobs / ("sha256-" + unique.split(":", 1)[1])).exists())

    def test_uninstall_rejects_unsafe_model_name(self):
        with self.assertRaises(ValueError):
            agent.uninstall_ollama_model("../remove-everything")

    def test_huggingface_uninstall_removes_only_selected_repo_cache(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            selected = root / "models--Systran--faster-whisper-base"
            neighbor = root / "models--another--model"
            (selected / "snapshots" / "abc").mkdir(parents=True)
            (selected / "blobs").mkdir()
            neighbor.mkdir()
            (selected / "blobs" / "weight.bin").write_bytes(b"weights")
            (neighbor / "keep.bin").write_bytes(b"keep")
            record = {
                "name": "Systran/faster-whisper-base", "source": "huggingface-cache",
                "path": str(selected), "locations": [str(selected)],
            }
            with mock.patch.object(agent, "_huggingface_hub_roots", return_value=[root]):
                result = agent.uninstall_huggingface_model(record)
            self.assertEqual(result["removed_cache_dirs"], 1)
            self.assertFalse(selected.exists())
            self.assertTrue((neighbor / "keep.bin").exists())

    def test_huggingface_uninstall_rejects_unsafe_repo_id(self):
        with self.assertRaises(ValueError):
            agent.uninstall_huggingface_model({
                "name": "../outside", "path": "/tmp/outside", "locations": ["/tmp/outside"]
            })

    def test_model_file_uninstall_removes_only_selected_weights(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            model_dir = root / "all-MiniLM-L6-v2"
            model_dir.mkdir()
            weights = model_dir / "model.safetensors"
            config = model_dir / "config.json"
            weights.write_bytes(b"weights")
            config.write_text("{}", encoding="utf-8")
            record = {
                "name": "model.safetensors", "source": "model-file",
                "relative_path": "all-MiniLM-L6-v2/model.safetensors",
                "path": str(weights), "locations": [str(weights)],
            }
            with mock.patch.object(agent, "_other_model_roots", return_value=[root]):
                result = agent.uninstall_model_file_record(record)
            self.assertEqual(result["removed_files"], 1)
            self.assertFalse(weights.exists())
            self.assertTrue(config.exists())
            self.assertTrue(model_dir.exists())

    def test_model_location_uninstall_removes_only_detected_weights_from_selected_copy(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first_root = root / "first"
            second_root = root / "second"
            first_model = first_root / "stable-diffusion-1-5"
            second_model = second_root / "stable-diffusion-1-5"
            first_model.mkdir(parents=True)
            second_model.mkdir(parents=True)
            first_weights = first_model / "model.safetensors"
            first_checkpoint = first_model / "diffusion_pytorch_model.bin"
            first_config = first_model / "config.json"
            second_weights = second_model / "model.safetensors"
            first_weights.write_bytes(b"weights-one")
            first_checkpoint.write_bytes(b"checkpoint-one")
            first_config.write_text("{}", encoding="utf-8")
            second_weights.write_bytes(b"weights-two")
            records = [
                {"source": "model-file", "relative_path": "stable-diffusion-1-5/model.safetensors",
                 "path": str(first_weights), "locations": [str(first_weights), str(second_weights)]},
                {"source": "model-file", "relative_path": "stable-diffusion-1-5/diffusion_pytorch_model.bin",
                 "path": str(first_checkpoint), "locations": [str(first_checkpoint)]},
            ]
            with mock.patch.object(agent, "_other_model_roots", return_value=[first_root, second_root]):
                result = agent.uninstall_model_file_location(
                    records, "stable-diffusion-1-5", str(first_model)
                )
            self.assertEqual(result["removed_files"], 2)
            self.assertFalse(first_weights.exists())
            self.assertFalse(first_checkpoint.exists())
            self.assertTrue(first_config.exists())
            self.assertTrue(second_weights.exists())
            self.assertTrue(first_model.exists())
            self.assertEqual(result["location"], str(first_model))
            self.assertFalse(result["directory_removed"])

    def test_model_location_uninstall_rejects_root_directory_identifier(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with mock.patch.object(agent, "_other_model_roots", return_value=[root]):
                with self.assertRaises(ValueError):
                    agent.uninstall_model_file_location([], ".", str(root))

    def test_model_location_uninstall_rejects_unrecognized_or_symlink_location(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            allowed = root / "models"
            allowed.mkdir()
            outside = root / "outside"
            outside.mkdir()
            (allowed / "linked-model").symlink_to(outside, target_is_directory=True)
            with mock.patch.object(agent, "_other_model_roots", return_value=[allowed]):
                with self.assertRaises(PermissionError):
                    agent.uninstall_model_file_location(
                        [{"source": "model-file", "relative_path": "linked-model/model.safetensors"}],
                        "linked-model", str(allowed / "linked-model")
                    )
                with self.assertRaises(PermissionError):
                    agent.uninstall_model_file_location([], "model-dir", str(outside))

    def test_model_file_uninstall_rejects_path_traversal(self):
        with self.assertRaises(ValueError):
            agent.uninstall_model_file_record({
                "relative_path": "../outside.safetensors",
                "path": "/tmp/outside.safetensors",
                "locations": ["/tmp/outside.safetensors"],
            })

    def test_location_uninstall_dispatch_passes_only_fresh_inventory_to_location_remover(self):
        fake_inventory = {"models": [{
            "name": "model.safetensors", "source": "model-file",
            "relative_path": "stable-diffusion-1-5/model.safetensors",
            "path": "/models/stable-diffusion-1-5/model.safetensors",
            "locations": ["/models/stable-diffusion-1-5/model.safetensors"],
        }]}
        expected = {"model": "stable-diffusion-1-5", "removed_files": 1}
        with mock.patch.object(agent, "collect_inventory", return_value=fake_inventory), \
             mock.patch.object(agent, "uninstall_model_file_location", return_value=expected) as remove:
            result = agent.uninstall_detected_model(
                "model-file-location", "stable-diffusion-1-5", "stable-diffusion-1-5",
                location="/models/stable-diffusion-1-5"
            )
        self.assertEqual(result["source"], "model-file-location")
        remove.assert_called_once_with(
            fake_inventory["models"], "stable-diffusion-1-5", "/models/stable-diffusion-1-5"
        )

    def test_uninstall_dispatch_requires_a_fresh_inventory_match(self):
        fake_inventory = {"models": [{
            "name": "Systran/faster-whisper-base", "source": "huggingface-cache",
            "path": "/tmp/models--Systran--faster-whisper-base",
            "locations": ["/tmp/models--Systran--faster-whisper-base"],
        }]}
        expected = {"model": "Systran/faster-whisper-base", "removed_cache_dirs": 1}
        with mock.patch.object(agent, "collect_inventory", return_value=fake_inventory), \
             mock.patch.object(agent, "uninstall_huggingface_model", return_value=expected) as remove:
            result = agent.uninstall_detected_model(
                "huggingface-cache", "Systran/faster-whisper-base", "Systran/faster-whisper-base"
            )
        self.assertEqual(result["source"], "huggingface-cache")
        remove.assert_called_once_with(fake_inventory["models"][0])

    def test_duplicate_ollama_and_huggingface_copies_are_grouped(self):
        models = agent._deduplicate_models([
            {"name": "qwen3.5:9b", "size_bytes": 100, "source": "ollama-manifest", "path": "/mnt/AI/ollama"},
            {"name": "qwen3.5:9b", "size_bytes": 100, "source": "ollama-manifest", "path": "/home/user/.ollama"},
            {"name": "org/model", "size_bytes": 50, "source": "huggingface-cache", "path": "/mnt/AI/hf"},
            {"name": "org/model", "size_bytes": 50, "source": "huggingface-cache", "path": "/home/user/.cache/huggingface"},
        ])
        self.assertEqual(len(models), 2)
        self.assertEqual(len(models[0]["locations"]), 2)
        self.assertEqual(len(models[1]["locations"]), 2)

    def test_duplicate_model_files_are_grouped_by_relative_path_and_size(self):
        models = agent._deduplicate_models([
            {"name": "model.safetensors", "size_bytes": 1024, "source": "model-file",
             "path": "/mnt/AI/Memory/models/all-MiniLM-L6-v2/model.safetensors",
             "relative_path": "all-MiniLM-L6-v2/model.safetensors"},
            {"name": "model.safetensors", "size_bytes": 1024, "source": "model-file",
             "path": "/home/user/.local/share/ai-memory/models/all-MiniLM-L6-v2/model.safetensors",
             "relative_path": "all-MiniLM-L6-v2/model.safetensors"},
        ])
        self.assertEqual(len(models), 1)
        self.assertEqual(len(models[0]["locations"]), 2)



class ModelFileInventoryTests(unittest.TestCase):
    def test_gguf_shards_are_found_after_roots_with_many_non_model_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            noisy_root = base / "memory-models"
            noisy_root.mkdir()
            for index in range(2505):
                (noisy_root / f"note-{index:04d}.txt").touch()

            model_root = base / "ialocal-models"
            model_dir = model_root / "Qwen3-Coder-Next-F16"
            model_dir.mkdir(parents=True)
            shard_names = [
                "qwen3-coder-next-f16-00001-of-00004.gguf",
                "qwen3-coder-next-f16-00002-of-00004.gguf",
                "qwen3-coder-next-f16-00003-of-00004.gguf",
                "qwen3-coder-next-f16-00004-of-00004.gguf",
            ]
            for name in shard_names:
                (model_dir / name).write_bytes(b"GGUF-shard")

            with mock.patch.object(agent, "_other_model_roots", return_value=[noisy_root, model_root]):
                detected = agent._other_model_files()

            qwen_files = [item for item in detected if item["path"].startswith(str(model_dir))]
            self.assertEqual({item["name"] for item in qwen_files}, set(shard_names))
            self.assertTrue(all(item["source"] == "model-file" for item in qwen_files))
            self.assertTrue(all(
                item["relative_path"].startswith("Qwen3-Coder-Next-F16/")
                for item in qwen_files
            ))

    def test_model_file_scan_budget_is_independent_for_each_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            first_root = base / "first"
            second_root = base / "second"
            first_root.mkdir()
            second_root.mkdir()
            for index in range(2501):
                (first_root / f"weight-{index:04d}.gguf").touch()
            expected = second_root / "Qwen3-Coder-Next-F16" / "part-00001.gguf"
            expected.parent.mkdir()
            expected.write_bytes(b"gguf")

            with mock.patch.object(agent, "_other_model_roots", return_value=[first_root, second_root]):
                detected = agent._other_model_files()

            self.assertIn(str(expected), {item["path"] for item in detected})


class StorageInspectionTests(unittest.TestCase):
    def test_storage_overview_reports_fresh_mounted_volume_capacity(self):
        with tempfile.TemporaryDirectory() as temporary:
            disk = {"name": "sda", "model": "Test SSD", "size_bytes": 250,
                    "partitions": [{"name": "sda1", "filesystem": "ext4",
                                    "mountpoints": [temporary]}]}
            usage = agent.shutil._ntuple_diskusage(250, 150, 100)
            with mock.patch.object(agent, "_disk_info", return_value=[disk]), \
                 mock.patch.object(agent.shutil, "disk_usage", return_value=usage):
                result = agent.collect_storage_overview()
        self.assertEqual(len(result["volumes"]), 1)
        self.assertEqual(result["volumes"][0]["total_bytes"], 250)
        self.assertEqual(result["volumes"][0]["used_bytes"], 150)
        self.assertEqual(result["volumes"][0]["free_bytes"], 100)
        self.assertEqual(result["volumes"][0]["disk_name"], "sda")

    def test_storage_browser_lists_folder_sizes_without_following_symlinks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / "large-folder"
            folder.mkdir()
            (folder / "weights.bin").write_bytes(b"x" * 1024)
            (folder / "node_modules").mkdir()
            (folder / "node_modules" / "dependency.bin").write_bytes(b"abc")
            (root / "readme.txt").write_text("metadata", encoding="utf-8")
            outside = root.parent / (root.name + "-outside")
            outside.mkdir()
            (outside / "secret.bin").write_bytes(b"secret")
            try:
                (root / "linked-folder").symlink_to(outside, target_is_directory=True)
            except OSError:
                pass
            disk = {"name": "sda", "partitions": [{"name": "sda1", "mountpoints": [temporary]}]}
            with mock.patch.object(agent, "_disk_info", return_value=[disk]):
                result = agent.browse_storage_directory(temporary)
            entries = {item["name"]: item for item in result["entries"]}
            self.assertEqual(entries["large-folder"]["kind"], "directory")
            self.assertEqual(entries["large-folder"]["size_bytes"], 1027)
            self.assertEqual(entries["readme.txt"]["kind"], "file")
            if "linked-folder" in entries:
                self.assertEqual(entries["linked-folder"]["kind"], "symlink")
                with mock.patch.object(agent, "_disk_info", return_value=[disk]):
                    with self.assertRaises(PermissionError):
                        agent.browse_storage_directory(str(root / "linked-folder"))
            self.assertEqual(result["root"], temporary)
            import shutil
            shutil.rmtree(outside, ignore_errors=True)

    def test_storage_browser_rejects_paths_outside_mounted_volumes(self):
        with tempfile.TemporaryDirectory() as temporary, tempfile.TemporaryDirectory() as outside:
            disk = {"name": "sda", "partitions": [{"name": "sda1", "mountpoints": [temporary]}]}
            with mock.patch.object(agent, "_disk_info", return_value=[disk]):
                with self.assertRaises(PermissionError):
                    agent.browse_storage_directory(outside)


    def test_storage_overview_counts_one_capacity_record_per_partition_with_bind_aliases(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "volume"
            nested = root / "AI" / "Providers"
            nested.mkdir(parents=True)
            disk = {
                "name": "sdb", "model": "Test SSD", "size_bytes": 1000,
                "partitions": [{
                    "name": "sdb1", "size_bytes": 950, "filesystem": "ext4",
                    "mountpoints": [str(nested), str(root), str(root)],
                }],
            }
            usage = agent.shutil._ntuple_diskusage(900, 300, 600)
            with mock.patch.object(agent, "_disk_info", return_value=[disk]):
                with mock.patch.object(agent.shutil, "disk_usage", return_value=usage) as disk_usage:
                    result = agent.collect_storage_overview()

        self.assertEqual(len(result["volumes"]), 1)
        volume = result["volumes"][0]
        self.assertEqual(volume["mountpoint"], str(root))
        self.assertEqual(volume["mountpoints"], [str(root), str(nested)])
        self.assertEqual(volume["mountpoint_aliases"], [str(nested)])
        self.assertEqual(volume["partition_size_bytes"], 950)
        self.assertEqual(volume["used_bytes"], 300)
        self.assertEqual(disk_usage.call_count, 1)
        self.assertEqual(result["disks"][0]["partitions"][0]["primary_mountpoint"], str(root))
        self.assertEqual(result["disks"][0]["partitions"][0]["mountpoint_aliases"], [str(nested)])

    def test_storage_browser_accepts_nested_mount_alias_and_uses_most_specific_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "volume"
            nested = root / "AI" / "Providers"
            nested.mkdir(parents=True)
            (nested / "provider.json").write_text("{}", encoding="utf-8")
            disk = {
                "name": "sdb",
                "partitions": [{
                    "name": "sdb1", "filesystem": "ext4",
                    "mountpoints": [str(root), str(nested)],
                }],
            }
            with mock.patch.object(agent, "_disk_info", return_value=[disk]):
                result = agent.browse_storage_directory(str(nested))

        self.assertEqual(result["path"], str(nested))
        self.assertEqual(result["root"], str(nested))
        self.assertEqual([item["name"] for item in result["entries"]], ["provider.json"])

class OllamaModelPullValidationTests(unittest.TestCase):
    def test_accepts_common_ollama_model_references(self):
        for name in ("qwen3:4b", "gemma3:1b", "org/model:latest", "nomic-embed-text", "hf.co/bartowski/Meta-Llama-3.1-8B-Instruct-abliterated-GGUF:Q4_K_M"):
            self.assertEqual(agent.validate_ollama_model_name(name), name)

    def test_rejects_urls_paths_and_shell_input(self):
        for name in ("https://example.com/model", "../outside", "/tmp/model", "org/../model", "model;rm", "model name", ""):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    agent.validate_ollama_model_name(name)

    def test_rejects_non_string_and_overlong_names(self):
        for name in (None, 42, "a" * 193):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    agent.validate_ollama_model_name(name)



class OllamaModelPullTests(unittest.TestCase):
    def test_pull_streams_progress_from_local_ollama(self):
        events = [
            {"status": "pulling manifest"},
            {"status": "downloading", "completed": 50, "total": 100},
            {"status": "success"},
        ]

        class FakeResponse:
            def __init__(self, payloads):
                self.lines = [json.dumps(item).encode("utf-8") + b"\n" for item in payloads]
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def readline(self, limit): return self.lines.pop(0) if self.lines else b""

        opener = mock.Mock()
        opener.open.return_value = FakeResponse(events)
        progress = []
        with mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            result = agent.ollama_pull_model("qwen3:4b", progress.append)

        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:11434/api/pull")
        self.assertEqual(json.loads(request.data.decode("utf-8")), {"model": "qwen3:4b", "stream": True})
        self.assertEqual(result["status"], "success")
        self.assertEqual(progress[1]["completed"], 50)
        self.assertEqual(progress[1]["total"], 100)

    def test_pull_resets_progress_when_digest_changes_and_before_verification(self):
        events = [
            {"status": "pulling manifest"},
            {"status": "downloading digest-a", "digest": "sha256:a", "completed": 40, "total": 100},
            {"status": "downloading digest-a", "digest": "sha256:a", "completed": 80, "total": 100},
            {"status": "downloading digest-b", "digest": "sha256:b", "completed": 10, "total": 50},
            {"status": "verifying sha256 digest"},
            {"status": "success"},
        ]

        class FakeResponse:
            def __init__(self, payloads):
                self.lines = [json.dumps(item).encode("utf-8") + b"\n" for item in payloads]
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def readline(self, limit): return self.lines.pop(0) if self.lines else b""

        opener = mock.Mock()
        opener.open.return_value = FakeResponse(events)
        progress = []
        with mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            result = agent.ollama_pull_model("qwen3:4b", progress.append)

        self.assertEqual(result["status"], "success")
        self.assertEqual(progress[2]["completed"], 80)
        self.assertEqual(progress[2]["digest"], "sha256:a")
        self.assertEqual(progress[2]["progress_scope"], "digest")
        self.assertEqual(progress[3]["completed"], 10)
        self.assertEqual(progress[3]["total"], 50)
        self.assertEqual(progress[3]["digest"], "sha256:b")
        self.assertEqual(progress[4]["completed"], 0)
        self.assertEqual(progress[4]["total"], 0)
        self.assertEqual(progress[4]["progress_scope"], "stage")
        self.assertEqual(progress[5]["completed"], 0)
        self.assertEqual(progress[5]["total"], 0)

    def test_pull_explicit_cancellation_interrupts_a_blocked_socket_read(self):
        entered_read = threading.Event()
        socket_closed = threading.Event()
        cancel_event = threading.Event()

        class FakeSocket:
            def shutdown(self, _how):
                socket_closed.set()

        class FakeResponse:
            def __init__(self):
                self.fp = SimpleNamespace(raw=SimpleNamespace(_sock=FakeSocket()))
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def readline(self, _limit):
                entered_read.set()
                if not socket_closed.wait(2.0):
                    raise AssertionError("cancel watcher did not interrupt socket read")
                raise OSError("socket closed")

        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        outcome = []

        def run():
            try:
                agent.ollama_pull_model("qwen3:4b", lambda _event: None, cancel_event=cancel_event)
            except Exception as exc:
                outcome.append(exc)

        with mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            worker = threading.Thread(target=run)
            worker.start()
            self.assertTrue(entered_read.wait(1.0))
            cancel_event.set()
            worker.join(timeout=2.0)

        self.assertFalse(worker.is_alive())
        self.assertTrue(socket_closed.is_set())
        self.assertEqual(len(outcome), 1)
        self.assertIsInstance(outcome[0], RuntimeError)
        self.assertEqual(str(outcome[0]), "ollama_pull_cancelled")

    def test_pull_rejects_incomplete_stream(self):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def readline(self, limit):
                if not hasattr(self, "sent"):
                    self.sent = True
                    return b'{"status":"downloading"}\n'
                return b""

        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            with self.assertRaisesRegex(RuntimeError, "ollama_pull_incomplete"):
                agent.ollama_pull_model("qwen3:4b", lambda event: None)


class OllamaChatTests(unittest.TestCase):
    def setUp(self):
        placement = mock.patch.object(
            agent, "_ollama_model_placement",
            return_value={"available": False, "reason": "model_not_resident"},
        )
        placement.start()
        self.addCleanup(placement.stop)

    def test_chat_dispatches_rustingstrata_without_contacting_ollama(self):
        expected = {"model": "rustingstrata:test", "content": "Resposta Strata.", "thinking": ""}
        callback = lambda *_args: None
        with mock.patch.object(agent.rustingstrata_runtime, "chat_completion", return_value=expected) as adapter, \
             mock.patch.object(agent, "_ollama_api", side_effect=AssertionError("Ollama must not be queried")):
            result = agent.ollama_chat(
                "rustingstrata:test",
                [{"role": "user", "content": "Olá"}],
                think=True,
                on_chunk=callback,
            )
        self.assertEqual(result, expected)
        adapter.assert_called_once_with(
            "rustingstrata:test", [{"role": "user", "content": "Olá"}],
            think=True, on_chunk=callback, timeout=180.0, max_tokens=2048,
        )

    def test_chat_rejects_strata_file_generation_through_ollama_adapter(self):
        with self.assertRaisesRegex(RuntimeError, "rustingstrata_file_generation_unsupported"):
            agent.ollama_chat(
                "rustingstrata:test",
                [{"role": "user", "content": "Crie um arquivo."}],
                format_schema={"type": "object"},
            )

    def test_chat_rejects_uninstalled_model(self):
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:9b"}], True)):
            with self.assertRaises(FileNotFoundError):
                agent.ollama_chat("missing:latest", [{"role": "user", "content": "Olá"}])

    def test_chat_rejects_invalid_roles_and_last_assistant_message(self):
        with self.assertRaises(ValueError):
            agent.ollama_chat("qwen3.5:9b", [{"role": "tool", "content": "ignored"}])
        with self.assertRaises(ValueError):
            agent.ollama_chat("qwen3.5:9b", [{"role": "assistant", "content": "resposta antiga"}])

    def test_chat_tools_sends_read_only_schemas_and_returns_empty_content_tool_call(self):
        tool = {
            "type": "function",
            "function": {
                "name": "codehub_read_file",
                "description": "Read one assigned worktree file.",
                "parameters": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                    "required": ["path"],
                },
            },
        }
        payload = {
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "type": "function",
                    "function": {"name": "codehub_read_file", "arguments": {"path": "README.md"}},
                }],
            },
            "done": True,
            "prompt_eval_count": 10,
            "eval_count": 2,
            "total_duration": 1000,
        }

        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit): return json.dumps(payload).encode("utf-8")

        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3:4b"}], True)), \
             mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            result = agent.ollama_chat(
                "qwen3:4b",
                [{"role": "user", "content": "Leia o README do projeto."}],
                tools=[tool],
            )

        request_body = json.loads(opener.open.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(request_body["tools"], [tool])
        self.assertFalse(request_body["stream"])
        self.assertEqual(result["content"], "")
        self.assertEqual(result["tool_calls"][0]["function"]["name"], "codehub_read_file")
        self.assertEqual(result["tool_calls"][0]["function"]["arguments"], {"path": "README.md"})

    def test_chat_tools_accepts_tool_result_history_and_returns_final_text(self):
        tool = {
            "type": "function",
            "function": {
                "name": "codehub_read_file",
                "description": "Read one assigned worktree file.",
                "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
            },
        }
        payload = {"message": {"role": "assistant", "content": "O README descreve o projeto."}, "done": True}

        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit): return json.dumps(payload).encode("utf-8")

        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        messages = [
            {"role": "user", "content": "Leia o README."},
            {"role": "assistant", "content": "", "tool_calls": [{
                "type": "function",
                "function": {"name": "codehub_read_file", "arguments": {"path": "README.md"}},
            }]},
            {"role": "tool", "tool_name": "codehub_read_file", "content": "{\"content\":\"# Projeto\"}"},
        ]
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3:4b"}], True)), \
             mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            result = agent.ollama_chat("qwen3:4b", messages, tools=[tool])

        request_body = json.loads(opener.open.call_args.args[0].data.decode("utf-8"))
        self.assertEqual([item["role"] for item in request_body["messages"]], ["user", "assistant", "tool"])
        self.assertEqual(request_body["messages"][-1]["tool_name"], "codehub_read_file")
        self.assertEqual(result["content"], "O README descreve o projeto.")
        self.assertEqual(result["tool_calls"], [])

    def test_chat_tools_rejects_unknown_function_and_untrusted_tool_result(self):
        tool = {
            "type": "function",
            "function": {
                "name": "codehub_read_file",
                "description": "Read one assigned worktree file.",
                "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
            },
        }
        payload = {
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "function": {"name": "shell", "arguments": {"command": "id"}},
                }],
            },
            "done": True,
        }

        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit): return json.dumps(payload).encode("utf-8")

        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3:4b"}], True)), \
             mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            with self.assertRaisesRegex(RuntimeError, "ollama_invalid_tool_call"):
                agent.ollama_chat(
                    "qwen3:4b",
                    [{"role": "user", "content": "Inspecione o projeto."}],
                    tools=[tool],
                )
        with self.assertRaisesRegex(ValueError, "invalid_tool_result_message"):
            agent.ollama_chat(
                "qwen3:4b",
                [
                    {"role": "user", "content": "Leia."},
                    {"role": "tool", "tool_name": "shell", "content": "uid=1000"},
                ],
                tools=[tool],
            )

    def test_chat_tools_are_not_assumed_for_rustingstrata_or_streaming(self):
        tool = {
            "type": "function",
            "function": {
                "name": "codehub_project_status",
                "description": "Read project status.",
                "parameters": {"type": "object", "properties": {}},
            },
        }
        with self.assertRaisesRegex(RuntimeError, "rustingstrata_tool_calling_unsupported"):
            agent.ollama_chat(
                "rustingstrata:test",
                [{"role": "user", "content": "Inspecione."}],
                tools=[tool],
            )
        with self.assertRaisesRegex(RuntimeError, "ollama_tool_call_streaming_not_supported"):
            agent.ollama_chat(
                "qwen3:4b",
                [{"role": "user", "content": "Inspecione."}],
                tools=[tool],
                on_chunk=lambda *_args: None,
            )

    def test_chat_rejects_oversized_conversation(self):
        with self.assertRaises(ValueError):
            agent.ollama_chat("qwen3.5:9b", [{"role": "user", "content": "x" * 131073}])

    def test_chat_files_route_selects_development_five_pipeline(self):
        self.assertEqual(
            agent._resolve_chat_file_generation_pipeline(
                agent.development_agent_pack.PACK_ID, True
            ),
            "development_five",
        )
        self.assertEqual(
            agent._resolve_chat_file_generation_pipeline("qwen3.5:9b", True),
            "single_model_ollama",
        )
        self.assertEqual(
            agent._resolve_chat_file_generation_pipeline(
                agent.development_agent_pack.PACK_ID, False
            ),
            "chat",
        )
        self.assertEqual(
            agent._resolve_chat_file_generation_pipeline("llama.cpp:test", True),
            "unsupported_llama_cpp",
        )

    def test_single_file_request_does_not_imply_single_html(self):
        request = [{"role": "user", "content": "Crie um único arquivo Python utilitario.py."}]
        self.assertTrue(agent._single_file_requested(request))
        self.assertFalse(agent._prefers_single_html_file(request))

    def test_chat_artifact_release_gate_enforces_generic_single_file_contract(self):
        messages = [{
            "role": "user",
            "content": "Crie um único arquivo Python utilitario.py.",
        }]
        one_file = {
            "summary": "Script pronto.",
            "files": [{
                "filename": "utilitario.py",
                "language": "python",
                "content": "def add(a, b):\n    return a + b\n",
            }],
        }
        released = agent._validate_chat_file_release(
            one_file, messages, pipeline="single_model_ollama", route="/v1/chat/files/stream"
        )
        self.assertEqual(released["generation_trace"]["artifact_contract"], "single_file")
        self.assertEqual(released["validation"]["runtime"]["status"], "not_required")

        two_files = {
            "summary": "Pacote indevido.",
            "files": [
                {"filename": "utilitario.py", "language": "python", "content": "print('a')\n"},
                {"filename": "extra.py", "language": "python", "content": "print('b')\n"},
            ],
        }
        with self.assertRaises(RuntimeError) as caught:
            agent._validate_chat_file_release(
                two_files, messages, pipeline="single_model_ollama", route="/v1/chat/files/stream"
            )
        self.assertEqual(
            str(caught.exception),
            "chat_artifact_single_file_contract_violated",
        )

    def test_chat_artifact_release_gate_blocks_missing_browser_runtime(self):
        messages = [{"role": "user", "content": "Crie uma ferramenta interativa em HTML."}]
        result = {
            "summary": "Ferramenta.",
            "files": [{
                "filename": "index.html",
                "language": "html",
                "content": """<!doctype html><html><head><title>Tool</title></head>
<body><button id="go">Run</button>
<script>document.getElementById("go").addEventListener("click", () => {
  document.body.dataset.ready = "1";
});</script></body></html>""",
            }],
        }
        unavailable = {
            "status": "unavailable",
            "required": True,
            "findings": [{"severity": "error", "code": "browser_verifier_unavailable"}],
        }
        with mock.patch.object(
            agent.artifact_runtime_verifier,
            "verify_artifact_bundle",
            return_value=unavailable,
        ):
            with self.assertRaises(RuntimeError) as caught:
                agent._validate_chat_file_release(
                    result, messages, pipeline="development_five", route="/v1/chat/files/stream"
                )
        self.assertEqual(str(caught.exception), "chat_artifact_browser_verifier_unavailable")
        self.assertEqual(caught.exception.details["status"], "failed")

    def test_chat_artifact_release_gate_records_verified_pipeline(self):
        messages = [{"role": "user", "content": "Crie uma ferramenta interativa em HTML."}]
        result = {
            "summary": "Ferramenta.",
            "files": [{
                "filename": "index.html",
                "language": "html",
                "content": """<!doctype html><html><head><title>Tool</title></head>
<body><button id="go">Run</button>
<script>document.getElementById("go").addEventListener("click", () => {
  document.body.dataset.ready = "1";
});</script></body></html>""",
            }],
        }
        passed = {
            "status": "passed",
            "required": True,
            "browser": "Chromium",
            "checks": {"document_loaded": True},
            "findings": [],
            "files_sha256": "a" * 64,
        }
        with mock.patch.object(
            agent.artifact_runtime_verifier,
            "verify_artifact_bundle",
            return_value=passed,
        ):
            released = agent._validate_chat_file_release(
                result, messages, pipeline="development_five", route="/v1/chat/files/stream"
            )
        self.assertEqual(
            released["generation_trace"]["pipeline"],
            "development_five",
        )
        self.assertEqual(
            released["generation_trace"]["release_gate"],
            "all_required_checks_passed",
        )
        self.assertEqual(released["validation"]["runtime"]["status"], "passed")

    def test_chat_files_enforces_single_file_schema_and_sanitizes_file_names(self):
        generated = {
            "summary": "Jogo pronto.",
            "files": [
                {"filename": "../index.html", "language": "html",
                 "content": "<!doctype html><html><head><title>Jogo</title></head><body>Jogo</body></html>"},
            ],
        }

        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return json.dumps({
                    "message": {"role": "assistant", "content": json.dumps(generated)},
                    "prompt_eval_count": 120, "eval_count": 450, "total_duration": 9000000,
                }).encode("utf-8")

        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        messages = [{"role": "user", "content": "me gere um jogo em um único arquivo HTML"}]
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:9b"}], True)), mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            result = agent.ollama_chat_files("qwen3.5:9b", messages)

        request = opener.open.call_args.args[0]
        sent = json.loads(request.data.decode("utf-8"))
        self.assertEqual(sent["format"]["properties"]["files"]["minItems"], 1)
        self.assertEqual(sent["format"]["properties"]["files"]["maxItems"], 1)
        self.assertEqual(sent["options"]["temperature"], 0.1)
        self.assertEqual(sent["options"]["num_predict"], 4096)
        self.assertEqual(sent["options"]["num_ctx"], 8192)
        self.assertEqual(opener.open.call_args.kwargs["timeout"], 90)
        self.assertEqual(result["file_count"], 1)
        self.assertEqual(result["files"][0]["filename"], "index.html")
        self.assertIn("<!doctype html>", result["files"][0]["content"])

    def test_chat_files_rejects_duplicate_filenames(self):
        generated = {
            "summary": "Projeto pronto.",
            "files": [
                {"filename": "index.html", "language": "html", "content": "<html>one</html>"},
                {"filename": "index.html", "language": "html", "content": "<html>two</html>"},
            ],
        }

        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return json.dumps({
                    "message": {"role": "assistant", "content": json.dumps(generated)}
                }).encode("utf-8")

        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:9b"}], True)), mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            with self.assertRaisesRegex(RuntimeError, "ollama_duplicate_file_name"):
                agent.ollama_chat_files("qwen3.5:9b", [
                    {"role": "user", "content": "crie um projeto com arquivos separados"}
                ])

    def test_chat_files_rejects_multiple_outputs_for_single_file_request(self):
        generated = {
            "summary": "Jogo pronto.",
            "files": [
                {"filename": "index.html", "language": "html", "content": "<html>one</html>"},
                {"filename": "style.css", "language": "css", "content": "body{}"},
            ],
        }

        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return json.dumps({
                    "message": {"role": "assistant", "content": json.dumps(generated)}
                }).encode("utf-8")

        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:9b"}], True)), mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            with self.assertRaisesRegex(RuntimeError, "ollama_single_file_limit_exceeded"):
                agent.ollama_chat_files("qwen3.5:9b", [
                    {"role": "user", "content": "crie um jogo em um único arquivo HTML"}
                ])

    def test_chat_files_reports_output_token_limit_without_mislabeling_context(self):
        payload = {
            "message": {"role": "assistant", "content": "partial"},
            "done": True,
            "done_reason": "length",
            "eval_count": 4096,
            "prompt_eval_count": 137,
        }
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit): return json.dumps(payload).encode("utf-8")
        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:9b"}], True)), \
             mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            with self.assertRaisesRegex(RuntimeError, "ollama_output_token_limit") as caught:
                agent.ollama_chat_files("qwen3.5:9b", [{"role": "user", "content": "crie um jogo"}])
        self.assertEqual(caught.exception.details["output_token_limit"], 4096)
        self.assertEqual(caught.exception.details["generated_tokens"], 4096)
        self.assertEqual(caught.exception.details["prompt_tokens"], 137)
        self.assertEqual(caught.exception.details["context_window_tokens"], 8192)
        self.assertTrue(caught.exception.details["partial_artifact_discarded"])

    def test_chat_files_rejects_empty_or_invalid_file_payload(self):
        class FakeResponse:
            def __init__(self, payload):
                self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return json.dumps({
                    "message": {"role": "assistant", "content": json.dumps(self.payload)}
                }).encode("utf-8")

        for payload in (
            {"summary": "Sem arquivo", "files": []},
            {"summary": "Inválido", "files": [{"filename": "x.html", "language": "html", "content": ""}]},
        ):
            opener = mock.Mock()
            opener.open.return_value = FakeResponse(payload)
            with self.subTest(payload=payload), mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:9b"}], True)), mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
                with self.assertRaises(RuntimeError):
                    agent.ollama_chat_files("qwen3.5:9b", [
                        {"role": "user", "content": "crie um arquivo"}
                    ])

    def test_chat_stream_metrics_event_forwards_confirmed_gpu_placement(self):
        placement = {
            "available": True,
            "gpu_offload_percent": 100.0,
            "host_resident_percent": 0.0,
        }
        event = agent._chat_stream_metrics_event({
            "phase": "complete",
            "gpu_placement": placement,
            "gpu_placement_check_duration_ms": 1.2,
            "unapproved_field": "must not cross the SSE boundary",
        }, "Ollama")
        self.assertEqual(event["type"], "metrics")
        self.assertEqual(event["gpu_placement"], placement)
        self.assertEqual(event["gpu_placement_check_duration_ms"], 1.2)
        self.assertNotIn("unapproved_field", event)
        self.assertIsNone(agent._chat_stream_metrics_event({"eval_count": 2}, "Ollama"))

    def test_chat_stream_forwards_real_chunks_and_final_metrics(self):
        class FakeResponse:
            def __init__(self):
                self.lines = [
                    b'{"message":{"role":"assistant","content":"Ola"},"done":false}\n',
                    b'{"message":{"role":"assistant","content":" mundo"},"done":false}\n',
                    b'{"done":true,"eval_count":2,"prompt_eval_count":9,"total_duration":1234}\n',
                ]
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def readline(self): return self.lines.pop(0) if self.lines else b""

        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        chunks = []
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:9b"}], True)), \
             mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            result = agent.ollama_chat("qwen3.5:9b", [
                {"role": "user", "content": "Olá"},
            ], on_chunk=lambda chunk, metadata: chunks.append((chunk, metadata)))
        sent = json.loads(opener.open.call_args.args[0].data.decode("utf-8"))
        self.assertTrue(sent["stream"])
        self.assertEqual(chunks[0][0], "Ola")
        self.assertEqual(chunks[1][0], " mundo")
        self.assertEqual(chunks[-1][1]["eval_count"], 2)
        self.assertEqual(result["content"], "Ola mundo")
        self.assertEqual(result["eval_count"], 2)


    def test_ollama_stream_recovers_once_when_thinking_finishes_without_content(self):
        class FakeResponse:
            def __init__(self, events):
                self.lines = iter(json.dumps(event).encode("utf-8") + bytes([10]) for event in events)
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def readline(self): return next(self.lines, b"")

        empty = FakeResponse([
            {"message": {"thinking": "planejamento interno sem resposta final"}},
            {"message": {}, "done": True, "done_reason": "stop", "eval_count": 11},
        ])
        recovered = FakeResponse([
            {"message": {"content": "Resposta recuperada sem canal de thinking."}},
            {"message": {}, "done": True, "done_reason": "stop", "eval_count": 8},
        ])
        opener = mock.Mock()
        opener.open.side_effect = [empty, recovered]
        chunks = []
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:9b"}], True)):
            with mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), \
                 mock.patch.object(agent, "_ollama_think_parameter", side_effect=[True, False]):
                with mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
                    result = agent.ollama_chat(
                        "qwen3.5:9b",
                        [{"role": "user", "content": "Execute uma análise curta."}],
                        think=True,
                        on_chunk=lambda chunk, metadata: chunks.append((chunk, metadata)),
                    )
        self.assertEqual(opener.open.call_count, 2)
        requests = [json.loads(call.args[0].data.decode("utf-8")) for call in opener.open.call_args_list]
        self.assertIs(requests[0]["think"], True)
        self.assertIs(requests[1]["think"], False)
        self.assertEqual(requests[0]["options"]["num_ctx"], requests[1]["options"]["num_ctx"])
        self.assertEqual(requests[0]["options"]["num_predict"], requests[1]["options"]["num_predict"])
        self.assertEqual(requests[1]["options"]["temperature"], 0.0)
        self.assertEqual(result["content"], "Resposta recuperada sem canal de thinking.")
        self.assertEqual(result["metrics"]["empty_response_retries"], 1)
        self.assertEqual(result["recovery"]["retry_count"], 1)
        self.assertTrue(any(meta and meta.get("phase") == "empty_response_retry" for _chunk, meta in chunks))

    def test_ollama_empty_response_retry_is_bounded_to_one_additional_request(self):
        class FakeResponse:
            def __init__(self):
                events = [
                    {"message": {"thinking": "sem conteúdo"}},
                    {"message": {}, "done": True, "done_reason": "stop"},
                ]
                self.lines = iter(json.dumps(event).encode("utf-8") + bytes([10]) for event in events)
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def readline(self): return next(self.lines, b"")

        opener = mock.Mock()
        opener.open.side_effect = [FakeResponse(), FakeResponse()]
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:9b"}], True)):
            with mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), \
                     mock.patch.object(agent, "_ollama_think_parameter", side_effect=[True, False]):
                with mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
                    with self.assertRaisesRegex(RuntimeError, "ollama_empty_response"):
                        agent.ollama_chat(
                            "qwen3.5:9b",
                            [{"role": "user", "content": "Responda."}],
                            think=True,
                            on_chunk=lambda _chunk, _metadata: None,
                        )
        self.assertEqual(opener.open.call_count, 2)

    def test_ollama_stream_reports_first_activity_and_complete_performance_metrics(self):
        events = [
            {"message": {"thinking": "analisando"}},
            {"message": {"content": "resposta"}},
            {
                "message": {},
                "done": True,
                "eval_count": 12,
                "prompt_eval_count": 24,
                "load_duration": 100_000_000,
                "prompt_eval_duration": 200_000_000,
                "eval_duration": 400_000_000,
                "total_duration": 750_000_000,
            },
        ]

        class FakeResponse:
            def __init__(self):
                self.lines = iter(json.dumps(event).encode("utf-8") + b"\n" for event in events)
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def readline(self): return next(self.lines, b"")

        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        chunks = []
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:9b"}], True)), \
             mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), \
             mock.patch.object(agent, "_ollama_think_parameter", return_value=True), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            result = agent.ollama_chat(
                "qwen3.5:9b",
                [{"role": "user", "content": "gere um resumo"}],
                think=True,
                on_chunk=lambda chunk, metadata: chunks.append((chunk, metadata)),
            )

        activity = next(metadata for _chunk, metadata in chunks if metadata and metadata.get("phase") == "first_activity")
        first_fragment = next(metadata for _chunk, metadata in chunks if metadata and metadata.get("phase") == "first_fragment")
        final_metrics = chunks[-1][1]
        self.assertEqual(activity["channel"], "thinking")
        self.assertGreaterEqual(activity["first_activity_ms"], 0)
        self.assertGreaterEqual(first_fragment["first_fragment_ms"], activity["first_activity_ms"])
        self.assertEqual(final_metrics["phase"], "complete")
        self.assertEqual(final_metrics["load_duration_ns"], 100_000_000)
        self.assertEqual(final_metrics["prompt_eval_duration_ns"], 200_000_000)
        self.assertEqual(final_metrics["eval_duration_ns"], 400_000_000)
        self.assertEqual(final_metrics["observed_output_tokens_per_second"], 30.0)
        self.assertEqual(result["metrics"]["observed_prompt_tokens_per_second"], 120.0)

    def test_avatar_expression_selects_only_canonical_preview_modes(self):
        generated = {"expression": "joy"}
        with mock.patch.object(agent, "ollama_chat", return_value={
            "content": json.dumps(generated)
        }) as select:
            mode = agent.ollama_avatar_expression(
                "qwen3.5:9b", "A descoberta foi confirmada e merece ser celebrada."
            )
        self.assertEqual(mode, "joy")
        call = select.call_args
        schema = call.kwargs["format_schema"]
        self.assertEqual(
            schema["properties"]["expression"]["enum"],
            list(agent.AVATAR_EXPRESSION_MODES),
        )
        self.assertEqual(schema["required"], ["expression"])
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(call.kwargs["options"], {"temperature": 0, "num_predict": 24})
        self.assertEqual(call.kwargs["timeout"], 8)
        self.assertFalse(call.kwargs["think"])
        self.assertNotIn("gesture", schema["properties"])
        self.assertIn("somente a expressão facial", call.args[1][0]["content"].lower())

    def test_avatar_expression_defaults_to_neutral_for_invalid_output(self):
        with mock.patch.object(agent, "ollama_chat") as select:
            self.assertEqual(agent.ollama_avatar_expression("qwen3.5:9b", "  "), "neutral")
        select.assert_not_called()

        for content in (
            "not-json",
            '{"expression":"invented"}',
            '{"expression":{"mouthSmileLeft":0.8}}',
            '{"expression":null}',
            '{"mode":"joy"}',
            '{"expression":"joy","gesture":"wave"}',
        ):
            with self.subTest(content=content), mock.patch.object(
                agent, "ollama_chat", return_value={"content": content}
            ):
                self.assertEqual(
                    agent.ollama_avatar_expression("qwen3.5:9b", "Resposta válida."),
                    "neutral",
                )

    def test_avatar_expression_sanitizer_rejects_any_unapproved_mode(self):
        self.assertEqual(agent.sanitize_avatar_expression("JOY"), "joy")
        self.assertEqual(agent.sanitize_avatar_expression("curiosity"), "curiosity")
        for value in (None, 1, {}, "mouthsmileleft", "thinking", "generating", "joy_speaking", ""):
            with self.subTest(value=value):
                self.assertEqual(agent.sanitize_avatar_expression(value), "neutral")

    def test_avatar_motion_intent_uses_user_request_for_gesture_not_assistant_greeting(self):
        generated = {"expression": "neutral"}
        with mock.patch.object(agent, "ollama_chat", return_value={
            "content": json.dumps(generated)
        }) as select:
            intent = agent.ollama_avatar_motion_intent(
                "qwen3.5:9b",
                "Olá! Como posso ajudar?",
                "faça um poema",
            )
        self.assertEqual(intent, {"expression": "neutral", "gesture": None})
        schema = select.call_args.kwargs["format_schema"]
        self.assertEqual(schema["required"], ["expression"])
        self.assertNotIn("gesture", schema["properties"])

        with mock.patch.object(agent, "ollama_chat", return_value={
            "content": json.dumps({"expression": "neutral"})
        }):
            greeting = agent.ollama_avatar_motion_intent(
                "qwen3.5:9b",
                "Olá! Como posso ajudar?",
                "Oi, tudo bem?",
            )
        self.assertEqual(greeting["gesture"], "wave")

    def test_avatar_motion_intent_sanitizes_invalid_or_non_json_output(self):
        for raw in (
            "not-json",
            '{"expression":"invented"}',
            '{"expression":{"mouthSmileLeft":0.8}}',
            '{"expression":null}',
            '{"mode":"joy"}',
            '{"expression":"joy","gesture":"wave"}',
        ):
            with self.subTest(raw=raw), mock.patch.object(
                agent, "ollama_chat", return_value={"content": raw}
            ):
                self.assertEqual(
                    agent.ollama_avatar_motion_intent("qwen3.5:9b", "Resposta válida."),
                    {"expression": "neutral", "gesture": None},
                )

    def test_avatar_gesture_sanitizer_accepts_only_approved_automatic_gestures(self):
        self.assertEqual(agent.sanitize_avatar_gesture("WAVE"), "wave")
        self.assertEqual(agent.sanitize_avatar_gesture("heart-send"), "heart-send")
        for value in (None, 1, {}, "hem", "walk", "wave;rm -rf", ""):
            with self.subTest(value=value):
                self.assertIsNone(agent.sanitize_avatar_gesture(value))

    def test_avatar_gesture_intent_requires_explicit_user_social_action(self):
        cases = (
            ("Oi, acene com as duas mãos!", "wave-both"),
            ("Oi, tudo bem?", "wave"),
            ("Bom dia!", "wave"),
            ("Mande o arquivo para mim.", None),
            ("Tchau, até amanhã.", "wave"),
            ("Acene com a mão esquerda, por favor.", "wave-left"),
            ("Acene com as duas mãos.", "wave-both"),
            ("Acene alto para mim.", "wave-high"),
            ("Mande um coração.", "heart-send"),
            ("Faça um coração na bochecha.", "heart-cheek"),
            ("Faça um coração.", "heart"),
            ("faça um poema", None),
            ("Escreva uma história sobre alguém acenando.", None),
            ("Não acene, por favor.", None),
            ("Sem gestos durante esta resposta.", None),
            ("Não quero um coração.", None),
            ("Não faça uma saudação.", None),
            ("Sem despedida, por favor.", None),
        )
        for request, expected in cases:
            with self.subTest(request=request):
                self.assertEqual(agent.resolve_avatar_gesture_intent(request), expected)

    def test_latest_user_message_text_extracts_only_text_from_latest_user_turn(self):
        messages = [
            {"role": "user", "content": "pedido antigo"},
            {"role": "assistant", "content": "resposta"},
            {"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,hidden"}},
                {"type": "text", "text": "Acene com a mão esquerda."},
            ]},
        ]
        self.assertEqual(
            agent.latest_user_message_text(messages),
            "Acene com a mão esquerda.",
        )
        self.assertEqual(agent.latest_user_message_text(None), "")

    def test_non_ollama_motion_heuristic_ignores_assistant_greeting_for_gestures(self):
        self.assertEqual(
            agent.heuristic_avatar_motion_intent("Olá! Como posso ajudar?"),
            {"expression": "neutral", "gesture": None},
        )
        self.assertEqual(
            agent.heuristic_avatar_motion_intent(
                "Parabéns pela conquista!", "faça um poema"
            ),
            {"expression": "joy", "gesture": None},
        )
        self.assertEqual(
            agent.heuristic_avatar_motion_intent(
                "Olá! Como posso ajudar?", "Oi, tudo bem?"
            ),
            {"expression": "neutral", "gesture": "wave"},
        )
        self.assertEqual(
            agent.heuristic_avatar_motion_intent(
                "Sinto muito pela sua perda.", "Explique o que significa empatia."
            ),
            {"expression": "sadness", "gesture": None},
        )
        self.assertEqual(
            agent.heuristic_avatar_motion_intent(
                "A implementação tem três dependências técnicas.",
                "Explique a implementação.",
            ),
            {"expression": "neutral", "gesture": None},
        )

    def test_chat_forwards_only_bounded_messages_to_ollama(self):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return json.dumps({
                    "message": {"role": "assistant", "content": "Olá!"},
                    "prompt_eval_count": 12, "eval_count": 3, "total_duration": 9000000,
                }).encode("utf-8")

        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:9b"}], True)), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            result = agent.ollama_chat("qwen3.5:9b", [
                {"role": "user", "content": "Olá"},
            ])
        request = opener.open.call_args.args[0]
        sent = json.loads(request.data.decode("utf-8"))
        self.assertEqual(request.full_url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(sent["model"], "qwen3.5:9b")
        self.assertFalse(sent["stream"])
        self.assertEqual(sent["messages"][0]["content"], "Olá")
        self.assertEqual(result["content"], "Olá!")
        self.assertEqual(result["eval_count"], 3)



class RuntimeInputSessionTests(unittest.TestCase):
    def test_runtime_input_writes_one_utf8_line_to_registered_session(self):
        class FakeProcess:
            def __init__(self):
                self.stdin = io.BytesIO()
            def poll(self):
                return None
        process = FakeProcess()
        session_id = agent._register_runtime_session(process, "ialocal-code-test")
        try:
            self.assertTrue(agent.write_runtime_input(session_id, "ação 7"))
            self.assertEqual(process.stdin.getvalue(), "ação 7\n".encode("utf-8"))
        finally:
            agent._unregister_runtime_session(session_id)

    def test_runtime_input_rejects_oversized_or_unknown_sessions(self):
        with self.assertRaises(ValueError):
            agent.write_runtime_input("a" * 32, "x" * 4097)
        self.assertFalse(agent.write_runtime_input("a" * 32, "entrada"))

    def test_runtime_stop_targets_only_registered_transient_unit(self):
        class FakeProcess:
            stdin = io.BytesIO()
            def poll(self):
                return None
            def terminate(self):
                self.terminated = True
        process = FakeProcess()
        session_id = agent._register_runtime_session(process, "ialocal-code-safe123")
        try:
            with mock.patch.object(agent.subprocess, "run", return_value=mock.Mock(returncode=0)) as stop:
                self.assertTrue(agent.stop_runtime_session(session_id))
            self.assertEqual(stop.call_args.args[0], ["systemctl", "--user", "stop", "ialocal-code-safe123"])
        finally:
            agent._unregister_runtime_session(session_id)

class LocalExecutionTests(unittest.TestCase):
    def test_python_execution_uses_restricted_systemd_sandbox(self):
        with tempfile.TemporaryDirectory() as runtime_dir:
            (Path(runtime_dir) / "bus").mkdir()
            captured = {}
            def fake_run(command, **kwargs):
                captured["command"] = command
                captured["kwargs"] = kwargs
                script = Path(command[-1])
                captured["source"] = script.read_text(encoding="utf-8")
                return mock.Mock(returncode=0, stdout="2\n", stderr="")
            with mock.patch.object(agent.shutil, "which", return_value="/usr/bin/systemd-run"), \
                 mock.patch.dict("os.environ", {"XDG_RUNTIME_DIR": runtime_dir}), \
                 mock.patch.object(agent.subprocess, "run", side_effect=fake_run):
                result = agent.execute_local_code("python", "print(1 + 1)")
            command = captured["command"]
            self.assertEqual(result["output"], "2\n")
            self.assertTrue(result["success"])
            self.assertEqual(captured["source"], "print(1 + 1)")
            workdir_property = next(item for item in command if item.startswith("--property=WorkingDirectory="))
            self.assertTrue(workdir_property.split("=", 2)[-1].startswith(str(Path(runtime_dir) / "ialocal-agent")))
            self.assertIn("--property=ProtectHome=read-only", command)
            self.assertIn("--property=PrivateNetwork=yes", command)
            self.assertIn("--property=ProtectHome=read-only", command)
            self.assertTrue(any("InaccessiblePaths=" in item and "/home" in item and "/root" in item for item in command))
            self.assertIn("--property=ProtectSystem=strict", command)
            self.assertIn("--property=MemoryMax=256M", command)
            self.assertIn("--property=CPUQuota=50%", command)
            self.assertIn("--property=TasksMax=16", command)
            self.assertIn("--property=NoNewPrivileges=yes", command)
            inaccessible = next(item.split("=", 1)[1] for item in command if item.startswith("--property=InaccessiblePaths="))
            self.assertIn(str(Path(runtime_dir) / "bus"), inaccessible)
            self.assertNotIn(str(Path(runtime_dir) / "keyring"), inaccessible)
            self.assertIn("-I", command)
            self.assertNotIn("-S", command)
            self.assertTrue(any(item.startswith("--setenv=MPLBACKEND=Agg") for item in command))
            self.assertTrue(any(item.startswith("--setenv=MPLCONFIGDIR=") for item in command))

    def test_targeted_patch_requires_unique_exact_matches(self):
        source = "print('before')\nprint('before')\nraise ValueError('bad')\n"
        patched = agent._apply_targeted_python_patches(source, [{
            "find": "raise ValueError('bad')",
            "replace": "print('fixed')",
        }])
        self.assertEqual(patched, "print('before')\nprint('before')\nprint('fixed')\n")
        self.assertIsNone(agent._apply_targeted_python_patches(source, [{
            "find": "print('before')",
            "replace": "pass",
        }]))
        self.assertIsNone(agent._apply_targeted_python_patches(source, []))

    def test_targeted_repair_calls_local_model_with_error_context(self):
        execution = {"success": False, "exit_code": 1, "output": "NameError: x"}
        response = {"content": json.dumps({"patches": [{
            "find": "print(x)", "replace": "print(1)"
        }]})}
        with mock.patch.object(agent, "ollama_chat", return_value=response) as chat:
            result = agent.repair_python_after_error("qwen3.5:9b", "print(x)", execution)
        self.assertTrue(result["applied"])
        self.assertEqual(result["source"], "print(1)")
        self.assertIn("NameError: x", chat.call_args.args[1][0]["content"])

    def test_targeted_repair_rejects_invalid_python_syntax(self):
        response = {"content": json.dumps({"patches": [{
            "find": "print(1)", "replace": "if:"
        }]})}
        with mock.patch.object(agent, "ollama_chat", return_value=response):
            result = agent.repair_python_after_error("qwen3.5:9b", "print(1)", {
                "exit_code": 1, "output": "SyntaxError: invalid syntax"
            })
        self.assertFalse(result["applied"])
        self.assertEqual(result["reason"], "invalid_python_syntax")

    def test_targeted_repair_accepts_empty_patch_list_as_no_safe_fix(self):
        response = {"content": json.dumps({"patches": []})}
        with mock.patch.object(agent, "ollama_chat", return_value=response) as chat:
            result = agent.repair_python_after_error("qwen3.5:9b", "print(1)", {
                "exit_code": 1, "output": "RuntimeError"
            })
        self.assertFalse(result["applied"])
        self.assertEqual(result["reason"], "no_safe_patch")
        self.assertEqual(chat.call_args.kwargs["format_schema"]["properties"]["patches"]["minItems"], 0)

    def test_python_execution_reports_nonzero_exit_without_output(self):
        with tempfile.TemporaryDirectory() as runtime_dir, \
             mock.patch.object(agent.shutil, "which", return_value="/usr/bin/systemd-run"), \
             mock.patch.dict("os.environ", {"XDG_RUNTIME_DIR": runtime_dir}), \
             mock.patch.object(agent.subprocess, "run", return_value=mock.Mock(returncode=1, stdout="", stderr="")):
            result = agent.execute_local_code("python", "pass")
        self.assertFalse(result["success"])
        self.assertEqual(result["exit_code"], 1)
        self.assertIn("sem produzir stdout ou stderr", result["output"])
        self.assertIn("Código de saída: 1", result["output"])

    def test_python_execution_explains_systemd_chdir_exit_200(self):
        with tempfile.TemporaryDirectory() as runtime_dir, \
             mock.patch.object(agent.shutil, "which", return_value="/usr/bin/systemd-run"), \
             mock.patch.dict("os.environ", {"XDG_RUNTIME_DIR": runtime_dir}), \
             mock.patch.object(agent.subprocess, "run", return_value=mock.Mock(returncode=200, stdout="", stderr="")):
            result = agent.execute_local_code("python", "pass")
        self.assertFalse(result["success"])
        self.assertIn("status CHDIR/200", result["output"])

    def test_python_execution_rejects_unsupported_languages_and_large_source(self):
        with self.assertRaises(ValueError):
            agent.execute_local_code("bash", "echo unsafe")
        with self.assertRaises(ValueError):
            agent.execute_local_code("python", "x" * 65537)

    def test_python_execution_requires_systemd_run_and_runtime_directory(self):
        with mock.patch.object(agent.shutil, "which", return_value=None), \
             mock.patch.dict("os.environ", {"XDG_RUNTIME_DIR": "/run/user/missing"}):
            with self.assertRaises(RuntimeError):
                agent.execute_local_code("python", "print('hello')")

    def test_streamed_python_execution_uses_stream_process_return_code(self):
        import inspect
        implementation = inspect.getsource(agent.execute_local_code)
        self.assertIn('"success": returncode == 0', implementation)
        self.assertIn('"exit_code": returncode', implementation)
        self.assertNotIn('"success": result.returncode == 0', implementation)

    def test_python_sandbox_has_wall_cpu_and_process_tree_limits(self):
        import inspect
        implementation = inspect.getsource(agent.execute_local_code)
        for setting in ("RuntimeMaxSec=120s", "TimeoutStopSec=1s", "KillMode=control-group", "SendSIGKILL=yes", "CPUQuota=50%", "LimitCPU=3", "MemoryMax=256M"):
            self.assertIn(setting, implementation)

    def test_runtime_limit_result_is_reported_to_user(self):
        import inspect
        implementation = inspect.getsource(agent.execute_local_code)
        self.assertIn('execution_limit = "cpu" if cpu_limit_hit else "wall_time" if wall_limit_hit else None', implementation)
        self.assertIn('"execution_limit": execution_limit', implementation)

    def test_python_execution_timeout_is_reported(self):
        import subprocess
        with tempfile.TemporaryDirectory() as runtime_dir, \
             mock.patch.object(agent.shutil, "which", return_value="/usr/bin/systemd-run"), \
             mock.patch.dict("os.environ", {"XDG_RUNTIME_DIR": runtime_dir}), \
             mock.patch.object(agent.subprocess, "run", side_effect=subprocess.TimeoutExpired("systemd-run", 12, output=b"partial")):
            result = agent.execute_local_code("python", "while True: pass")
        self.assertTrue(result["timed_out"])
        self.assertIn("partial", result["output"])


class HttpSecurityTests(unittest.TestCase):
    def setUp(self):
        placement = mock.patch.object(
            agent, "_ollama_model_placement",
            return_value={"available": False, "reason": "model_not_resident"},
        )
        placement.start()
        self.addCleanup(placement.stop)

    def test_gguf_inspection_endpoint_returns_metadata_and_capacity_preflight(self):
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            shard = root / "Qwen3-Coder-Next-F16" / "Qwen3-Coder-Next-00001-of-00004.gguf"
            shard.parent.mkdir(parents=True)
            shard.write_bytes(b"fixture")
            relative_path = "Qwen3-Coder-Next-F16/Qwen3-Coder-Next-00001-of-00004.gguf"
            record = {"source": "model-file", "relative_path": relative_path, "path": str(shard),
                      "name": shard.name}
            inspected = {
                "status": "metadata_inspected", "total_size_bytes": 148 * 1024 ** 3,
                "shard_count": 4, "header": {"architecture": "qwen3next", "context_length": 262144},
                "inspection": {"weights_loaded": False, "tensor_payloads_read": False},
            }
            with mock.patch.object(agent, "_other_model_files", return_value=[record]), \
                 mock.patch.object(agent, "_other_model_roots", return_value=[root]), \
                 mock.patch.object(agent.gguf_inspector, "inspect_gguf_sharded_model", return_value=inspected) as inspect, \
                 mock.patch.object(agent, "_memory_info", return_value={"total_bytes": 16 * 1024 ** 3, "available_bytes": 8 * 1024 ** 3}), \
                 mock.patch.object(agent, "_gpu_info", return_value=[{"name": "Test GPU", "vram_bytes": 8 * 1024 ** 3}]):
                status, _, body = self.request("POST", "/v1/models/gguf/inspect", headers,
                                               {"relative_path": relative_path})
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["header"]["architecture"], "qwen3next")
        self.assertFalse(result["inspection"]["weights_loaded"])
        self.assertFalse(result["preflight"]["resident_weights_fit_anywhere"])
        self.assertEqual(result["runtime"]["llama_cli"], "")
        inspect.assert_called_once_with(str(shard), [root])

    def test_gguf_runtime_recommend_endpoint_returns_adaptive_profile_without_starting_runtime(self):
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            shard = root / "Qwen3-Coder-Next-F16" / "Qwen3-Coder-Next-00001-of-00004.gguf"
            shard.parent.mkdir(parents=True)
            shard.write_bytes(b"fixture")
            record = {
                "source": "model-file",
                "relative_path": "Qwen3-Coder-Next-F16/Qwen3-Coder-Next-00001-of-00004.gguf",
                "path": str(shard),
                "name": shard.name,
            }
            expected = {
                "recommendation": {
                    "mode": "automatic",
                    "profile_id": "qwen3next-cpu-demand-paged",
                    "context_size": 1024,
                    "gpu_layers": 0,
                    "moe_cache_mib": 0,
                    "moe_cache_cpu_share": 0.0,
                    "capacity_status": "pass",
                },
                "capacity": {"status": "pass", "execution_profile": "qwen3next_mmap_cpu_moe_demand_paged"},
            }
            with mock.patch.object(
                agent.llama_cpp_runtime, "LlamaCppRuntimeManager"
            ) as manager_class, mock.patch.object(
                agent, "_other_model_files", return_value=[record]
            ), mock.patch.object(
                agent, "_other_model_roots", return_value=[root]
            ):
                manager_class.return_value.recommend_profile.return_value = expected
                status, _, body = self.request(
                    "POST", "/v1/models/gguf/runtime/recommend", headers,
                    {"model_path": str(shard), "context_size": 2048},
                )

        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), expected)
        manager_class.return_value.recommend_profile.assert_called_once_with(
            str(shard), [root], context_size=2048, max_context_size=8192,
            speculative_mode="off",
        )
        manager_class.return_value.start.assert_not_called()

    def test_gguf_inspection_endpoint_rejects_path_traversal(self):
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with mock.patch.object(agent, "_other_model_files") as scan:
            status, _, body = self.request("POST", "/v1/models/gguf/inspect", headers,
                                           {"relative_path": "../outside.gguf"})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"], "invalid_gguf_relative_path")
        scan.assert_not_called()

    def test_image_generation_status_route_uses_local_manager(self):
        expected = {"available": True, "backend": "ComfyUI"}
        with mock.patch.object(agent.image_generation, "ImageGenerationManager") as manager_class:
            manager_class.return_value.status.return_value = expected
            status, _, body = self.request("GET", "/v1/images/status", {
                "Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            })
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), expected)

    def test_image_generation_route_enqueues_local_job(self):
        expected = {"backend": "ComfyUI", "prompt_id": "a" * 32, "status": "queued"}
        with mock.patch.object(agent.image_generation, "ImageGenerationManager") as manager_class:
            manager_class.return_value.generate.return_value = expected
            status, _, body = self.request("POST", "/v1/images/generate", {
                "Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, {"prompt": "a landscape", "checkpoint": "sd15.safetensors"})
        self.assertEqual(status, 202)
        self.assertEqual(json.loads(body), expected)
        manager_class.return_value.generate.assert_called_once_with({
            "prompt": "a landscape", "checkpoint": "sd15.safetensors"
        })

    def test_image_generation_route_uses_vulkan_image_as_native_vulkan_edit_source(self):
        expected = {"backend": "stable-diffusion.cpp", "prompt_id": "sdcpp_job_19ab_00000001", "status": "queued"}
        payload = {
            "backend": "stable-diffusion.cpp",
            "prompt": "Preserve the original image and add two people.",
            "model": {"recipe": "sd1-checkpoint", "models": {"model": "checkpoints/sd15.safetensors"}},
            "edit_strength": 0.42,
            "mask_image": "data:image/png;base64," + ("A" * 12000),
            "source_image": {
                "filename": "sdcpp_job_19ab_00000001_0.png",
                "subfolder": "sdcpp",
                "type": "output",
                "backend": "stable-diffusion.cpp",
            },
        }
        source_bytes = b"\x89PNG\r\n\x1a\n" + b"reference"
        with mock.patch.object(agent.stable_diffusion_cpp_runtime, "StableDiffusionCppRuntimeManager") as manager_class:
            manager_class.return_value.generate.return_value = expected
            manager_class.return_value.view_image.return_value = (source_bytes, "image/png")
            status, _, body = self.request("POST", "/v1/images/generate", {
                "Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, payload)
        self.assertEqual(status, 202)
        self.assertEqual(json.loads(body), expected)
        manager_class.return_value.view_image.assert_called_once_with(
            "sdcpp_job_19ab_00000001_0.png", "sdcpp", "output"
        )
        manager_class.return_value.generate.assert_called_once_with(
            payload, source_image_data=(source_bytes, "image/png")
        )

    def test_image_generation_route_uses_vulkan_image_as_comfyui_edit_source(self):
        expected = {"backend": "ComfyUI", "prompt_id": "b" * 32, "status": "queued"}
        payload = {
            "backend": "comfyui",
            "prompt": "Preserve the original image and add two people.",
            "checkpoint": "sd15.safetensors",
            "source_image": {
                "filename": "sdcpp_job_0.png",
                "subfolder": "sdcpp",
                "type": "output",
                "backend": "stable-diffusion.cpp",
            },
        }
        source_bytes = b"\x89PNG\r\n\x1a\n" + b"reference"
        with mock.patch.object(agent.image_generation, "ImageGenerationManager") as manager_class, \
             mock.patch.object(agent.stable_diffusion_cpp_runtime, "StableDiffusionCppRuntimeManager") as sdcpp_class:
            manager_class.return_value.generate.return_value = expected
            sdcpp_class.return_value.view_image.return_value = (source_bytes, "image/png")
            status, _, body = self.request("POST", "/v1/images/generate", {
                "Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, payload)
        self.assertEqual(status, 202)
        self.assertEqual(json.loads(body), expected)
        sdcpp_class.return_value.view_image.assert_called_once_with(
            "sdcpp_job_0.png", "sdcpp", "output"
        )
        manager_class.return_value.generate.assert_called_once_with(
            payload, source_image_data=(source_bytes, "image/png")
        )

    def test_image_view_route_streams_binary_image_with_content_type(self):
        with mock.patch.object(agent.image_generation, "ImageGenerationManager") as manager_class:
            manager_class.return_value.view_image.return_value = (b"png-data", "image/png")
            status, headers, body = self.request("GET", "/v1/images/view?filename=IAlocal_00001_.png", {
                "Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            })
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Content-Type"), "image/png")
        self.assertEqual(body, b"png-data")

    def test_team_conversation_delete_dispatches_to_dedicated_handler(self):
        conversation_id = "a" * 32
        route = f"/v1/agents/team/conversations/{conversation_id}"
        preflight_headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            "Access-Control-Request-Method": "DELETE",
            "Access-Control-Request-Headers": agent.CLIENT_HEADER,
        }
        status, _, _ = self.request("OPTIONS", route, preflight_headers)
        self.assertEqual(status, 204)

        headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }
        expected = {"success": True, "deleted_conversation_id": conversation_id}
        with mock.patch.object(agent.agents_runtime, "AgentWorkspace") as workspace_class:
            workspace_class.return_value.delete_team_conversation.return_value = expected
            status, _, body = self.request("DELETE", route, headers)

        self.assertEqual(status, 200, body.decode("utf-8", errors="replace"))
        self.assertEqual(json.loads(body), expected)
        workspace_class.return_value.delete_team_conversation.assert_called_once_with(conversation_id)

    def _codehub_session_headers(self):
        headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }
        status, _, body = self.request("POST", "/v1/codehub/session", headers, {})
        self.assertEqual(status, 200)
        token = json.loads(body)["token"]
        return {**headers, "X-IAlocal-Codehub-Session": token}

    def test_chat_context_forget_route_clears_persisted_adaptive_memory(self):
        headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }
        conversation_id = "chat-0123456789-abcdef01"
        with tempfile.TemporaryDirectory() as temporary, mock.patch.dict(
            agent.os.environ, {"IALOCAL_AI_ROOT": temporary}
        ):
            state_root = (
                Path(temporary) / "Agents" / "ialocal-agent" / "state" / "adaptive-context"
            )
            contexts = agent.adaptive_tool_router.task_context_manager.TaskContextManager(state_root)
            graph = agent.adaptive_tool_router.context_association_graph.ContextAssociationGraph(
                state_root / "associations.sqlite3"
            )
            contexts.bind_conversation(
                conversation_id, "project-1", "worktree-1",
                confidence=0.9, source="evidence_match",
            )
            contexts.record_task(conversation_id, {
                "task_id": "task-1",
                "project_id": "project-1",
                "worktree_id": "worktree-1",
                "branch": "development/context",
                "base_commit": "a" * 40,
                "status": "completed",
            }, tool_calls=1)
            graph.reinforce(
                conversation_id, "project-1", "worktree-1", "adaptive context"
            )

            status, _, body = self.request(
                "POST", "/v1/chat/context/forget", headers,
                {"conversation_id": conversation_id},
            )

            self.assertEqual(status, 200, body.decode("utf-8", errors="replace"))
            result = json.loads(body)
            self.assertTrue(result["success"])
            self.assertEqual(result["bindings_deleted"], 1)
            self.assertEqual(result["task_receipts_deleted"], 1)
            self.assertGreater(result["associations_deleted"], 0)
            self.assertIsNone(contexts.get_binding(conversation_id))
            self.assertIsNone(contexts.latest_task(conversation_id))
            self.assertEqual(
                graph.score(None, "project-1", "worktree-1", "adaptive context"), 0.0
            )

    def test_codehub_create_project_route_initializes_local_repository(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            parent = root / "projects"
            parent.mkdir()
            ai_root = root / "AI"
            with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": str(ai_root)}):
                headers = self._codehub_session_headers()
                status, _, body = self.request(
                    "POST", "/v1/codehub/projects/create", headers,
                    {"parent_path": str(parent), "name": "http-created"},
                )

            self.assertEqual(status, 201)
            result = json.loads(body)
            repository = parent / "http-created"
            self.assertEqual(result["project"]["name"], "http-created")
            self.assertEqual(result["git"]["branch"], "main")
            self.assertTrue((repository / ".git").is_dir())
            self.assertTrue((repository / "README.md").is_file())

    def test_codehub_broker_execute_route_requires_session_and_uses_existing_grant(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            parent = root / "projects"
            parent.mkdir()
            ai_root = root / "AI"
            service = agent.codehub.Codehub(ai_root)
            project = service.create_repository(str(parent), "broker-http")
            project_id = project["project"]["project_id"]
            worktree = service.create_worktree(project_id, "agent/http-broker-test")
            broker = agent.codehub_broker.CodehubToolBroker(service)
            task = broker.create_task(
                project_id, worktree["worktree_id"], "HTTP broker execution test"
            )
            grant = broker.issue_grant(
                task["task_id"], "agent-http-test", "user-http-test",
                allowed_tools=["codehub.project_status"],
            )

            body = {
                "grant_token": grant["grant_token"],
                "tool_id": "codehub.project_status",
                "arguments": {},
            }
            base_headers = {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }
            with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": str(ai_root)}):
                status, _, unauthenticated_body = self.request(
                    "POST", "/v1/codehub/broker/execute", base_headers, body
                )
                self.assertEqual(status, 401)
                self.assertEqual(
                    json.loads(unauthenticated_body)["error"], "codehub_session_required"
                )

                headers = self._codehub_session_headers()
                status, _, response_body = self.request(
                    "POST", "/v1/codehub/broker/execute", headers, body
                )

            self.assertEqual(status, 200)
            result = json.loads(response_body)
            self.assertTrue(result["ok"])
            self.assertEqual(result["tool_id"], "codehub.project_status")
            self.assertEqual(result["data"]["branch"], "agent/http-broker-test")

    def test_codehub_broker_execute_route_rejects_extra_request_fields(self):
        with tempfile.TemporaryDirectory() as temporary:
            ai_root = Path(temporary) / "AI"
            with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": str(ai_root)}):
                headers = self._codehub_session_headers()
                status, _, body = self.request(
                    "POST", "/v1/codehub/broker/execute", headers,
                    {"grant_token": "x" * 48, "tool_id": "codehub.project_status",
                     "arguments": {}, "shell": "not-allowed"},
                )
            self.assertEqual(status, 400)
            self.assertEqual(json.loads(body)["error"], "invalid_codehub_request")

    def test_codehub_agent_models_requires_session_and_lists_local_ollama_models(self):
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3:4b"}], True)):
            base_headers = {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }
            status, _, body = self.request("GET", "/v1/codehub/agent/models", base_headers)
            self.assertEqual(status, 401)
            self.assertEqual(json.loads(body)["error"], "codehub_session_required")

            headers = self._codehub_session_headers()
            status, _, body = self.request("GET", "/v1/codehub/agent/models", headers)
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["provider"], "ollama")
        self.assertEqual(result["models"], ["qwen3:4b"])

    def test_codehub_agent_inspect_runs_read_only_tool_cycle_and_closes_task(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ai_root = root / "AI"
            projects_root = root / "projects"
            projects_root.mkdir()
            service = agent.codehub.Codehub(ai_root)
            created = service.create_repository(str(projects_root), "inspection-project")
            project_id = created["project"]["project_id"]
            worktree = service.create_worktree(project_id, "agent/read-only-inspection")
            worktree_id = worktree["worktree_id"]
            headers = None
            model_calls = []

            def fake_ollama_chat(model, messages, **kwargs):
                model_calls.append((model, messages, kwargs))
                self.assertEqual(model, "qwen3:4b")
                self.assertTrue(kwargs["tools"])
                self.assertEqual(
                    {item["function"]["name"] for item in kwargs["tools"]},
                    {
                        "codehub_project_status",
                        "codehub_list_files",
                        "codehub_read_file",
                        "codehub_get_diff",
                    },
                )
                self.assertFalse(any("grant_token" in json.dumps(item) for item in messages))
                if len(model_calls) == 1:
                    return {
                        "content": "",
                        "tool_calls": [{
                            "type": "function",
                            "function": {
                                "name": "codehub_read_file",
                                "arguments": {"path": "README.md"},
                            },
                        }],
                    }
                self.assertEqual(messages[-1]["role"], "tool")
                self.assertEqual(messages[-1]["tool_name"], "codehub_read_file")
                self.assertIn("inspection-project", messages[-1]["content"])
                return {
                    "content": "O README identifica o projeto e a branch isolada. Nenhum arquivo foi modificado.",
                    "tool_calls": [],
                }

            with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": str(ai_root)}), \
                 mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3:4b"}], True)), \
                 mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), \
                 mock.patch.object(agent, "ollama_chat", side_effect=fake_ollama_chat):
                headers = self._codehub_session_headers()
                status, _, body = self.request(
                    "POST", "/v1/codehub/agent/inspect", headers,
                    {
                        "project_id": project_id,
                        "worktree_id": worktree_id,
                        "model": "qwen3:4b",
                        "prompt": "Leia o README e resuma o objetivo do projeto.",
                    },
                )

            self.assertEqual(status, 200)
            result = json.loads(body)
            self.assertTrue(result["read_only"])
            self.assertEqual(result["tool_calls"], 1)
            self.assertEqual(result["task"]["status"], "completed")
            self.assertEqual(result["task"]["branch"], "agent/read-only-inspection")
            self.assertIn("Nenhum arquivo foi modificado", result["answer"])
            self.assertNotIn("grant_token", result)
            self.assertEqual(len(model_calls), 2)

            with service._db() as db:
                task = db.execute(
                    "SELECT status FROM codehub_tasks WHERE task_id=?",
                    (result["task"]["task_id"],),
                ).fetchone()
                grant = db.execute(
                    "SELECT status FROM codehub_execution_grants WHERE task_id=?",
                    (result["task"]["task_id"],),
                ).fetchone()
            self.assertEqual(task["status"], "completed")
            self.assertEqual(grant["status"], "revoked")
            self.assertEqual(service.project(project_id, worktree_id)["git"]["changes"], [])

    def test_codehub_inspection_result_budget_truncates_with_source_and_returned_hashes(self):
        result = {
            "ok": True,
            "tool_id": "codehub_read_file",
            "data": {
                "content": "A" * 20_000,
                "sha256": hashlib.sha256(("A" * 20_000).encode("utf-8")).hexdigest(),
                "size_bytes": 20_000,
            },
        }
        encoded = agent.codehub_orchestrator.CodehubTaskOrchestrator._bound_tool_result(
            result, "codehub_read_file", 4096
        )
        self.assertLessEqual(len(encoded.encode("utf-8")), 4096)
        returned = json.loads(encoded)
        self.assertTrue(returned["data"]["truncated_for_model_context"])
        self.assertEqual(returned["data"]["source_size_bytes"], 20_000)
        self.assertEqual(
            returned["data"]["source_sha256"],
            hashlib.sha256(("A" * 20_000).encode("utf-8")).hexdigest(),
        )
        self.assertEqual(
            returned["data"]["returned_sha256"],
            hashlib.sha256(returned["data"]["content"].encode("utf-8")).hexdigest(),
        )

    def test_codehub_inspection_result_budget_rejects_too_small_remaining_context(self):
        with self.assertRaisesRegex(
            agent.codehub_broker.CodehubBrokerError,
            "tool_result_context_budget_exhausted",
        ):
            agent.codehub_orchestrator.CodehubTaskOrchestrator._bound_tool_result(
                {"ok": True, "tool_id": "codehub_project_status", "data": {}},
                "codehub_project_status",
                256,
            )

    def test_codehub_agent_inspect_rejects_extra_fields_and_uninstalled_models(self):
        with tempfile.TemporaryDirectory() as temporary:
            ai_root = Path(temporary) / "AI"
            with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": str(ai_root)}), \
                 mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3:4b"}], True)):
                headers = self._codehub_session_headers()
                status, _, body = self.request(
                    "POST", "/v1/codehub/agent/inspect", headers,
                    {"project_id": "1" * 32, "worktree_id": "2" * 32, "model": "qwen3:4b",
                     "prompt": "Inspecione.", "shell": "forbidden"},
                )
                self.assertEqual(status, 400)
                self.assertEqual(json.loads(body)["error"], "invalid_codehub_request")

                status, _, body = self.request(
                    "POST", "/v1/codehub/agent/inspect", headers,
                    {"project_id": "1" * 32, "worktree_id": "2" * 32,
                     "model": "missing:latest", "prompt": "Inspecione."},
                )
            self.assertEqual(status, 404)
            self.assertEqual(json.loads(body)["error"], "ollama_model_not_available")

    def test_codehub_approval_requires_session_and_returns_no_broker_reference(self):
        with tempfile.TemporaryDirectory() as temporary:
            ai_root = Path(temporary) / "AI"
            with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": str(ai_root)}):
                base_headers = {
                    "Host": f"{agent.HOST}:{self.port}",
                    "Origin": agent.PUBLIC_ORIGIN,
                    agent.CLIENT_HEADER: agent.CLIENT_VALUE,
                }
                status, _, body = self.request(
                    "GET", "/v1/codehub/approvals/pending", base_headers
                )
                self.assertEqual(status, 401)
                self.assertEqual(json.loads(body)["error"], "codehub_session_required")
                status, _, body = self.request(
                    "POST", "/v1/codehub/approvals/decide", base_headers,
                    {"request_id": "1" * 32, "approved": True},
                )
                self.assertEqual(status, 401)
                self.assertEqual(json.loads(body)["error"], "codehub_session_required")

                headers = self._codehub_session_headers()
                token = headers["X-IAlocal-Codehub-Session"]
                principal = agent._CODEHUB_SESSIONS[token]["principal_id"]
                service = agent.codehub.Codehub(ai_root)
                authority = agent.codehub_approval.CodehubApprovalAuthority(service.state_root)
                scope = {
                    "task_id": "1" * 32,
                    "project_id": "2" * 32,
                    "worktree_id": "3" * 32,
                    "snapshot_id": "a" * 40,
                    "tool_ids": ["codehub.write_file"],
                }
                request = authority.request_approval(
                    principal, scope, summary="Criar um arquivo na worktree selecionada."
                )

                status, _, body = self.request(
                    "GET", "/v1/codehub/approvals/pending", headers
                )
                self.assertEqual(status, 200)
                approvals = json.loads(body)["approvals"]
                self.assertEqual(len(approvals), 1)
                self.assertEqual(approvals[0]["request_id"], request["request_id"])
                self.assertEqual(approvals[0]["scope"], scope)

                status, _, body = self.request(
                    "POST", "/v1/codehub/approvals/decide", headers,
                    {"request_id": request["request_id"], "approved": True},
                )
                self.assertEqual(status, 200)
                decision = json.loads(body)
                self.assertEqual(decision["status"], "approved")
                self.assertEqual(decision["request_id"], request["request_id"])
                self.assertNotIn("approval_id", decision)
                self.assertNotIn("approval_ref", decision)

                internal_reference = authority.approval_ref_for_request(
                    request["request_id"], principal
                )
                verified = authority.verify_approval_ref(
                    internal_reference,
                    {"approved_by": principal, **scope},
                )
                self.assertTrue(verified["approved"])

    def test_codehub_approval_decision_rejects_extra_fields_and_replay(self):
        with tempfile.TemporaryDirectory() as temporary:
            ai_root = Path(temporary) / "AI"
            with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": str(ai_root)}):
                headers = self._codehub_session_headers()
                status, _, body = self.request(
                    "POST", "/v1/codehub/approvals/decide", headers,
                    {"request_id": "a" * 32, "approved": True, "approval_ref": "forged"},
                )
                self.assertEqual(status, 400)
                self.assertEqual(json.loads(body)["error"], "invalid_codehub_request")

                token = headers["X-IAlocal-Codehub-Session"]
                principal = agent._CODEHUB_SESSIONS[token]["principal_id"]
                service = agent.codehub.Codehub(ai_root)
                authority = agent.codehub_approval.CodehubApprovalAuthority(service.state_root)
                request = authority.request_approval(
                    principal,
                    {
                        "task_id": "1" * 32,
                        "project_id": "2" * 32,
                        "worktree_id": "3" * 32,
                        "snapshot_id": "b" * 40,
                        "tool_ids": ["codehub.write_file"],
                    },
                    summary="Decisão única para teste de replay.",
                )
                body_payload = {"request_id": request["request_id"], "approved": False}
                status, _, first = self.request(
                    "POST", "/v1/codehub/approvals/decide", headers, body_payload
                )
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(first)["status"], "denied")
                status, _, second = self.request(
                    "POST", "/v1/codehub/approvals/decide", headers, body_payload
                )
                self.assertEqual(status, 409)
                self.assertEqual(
                    json.loads(second)["error"], "approval_request_already_decided"
                )

    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer((agent.HOST, 0), agent.AgentHandler)
        cls.port = cls.server.server_port
        cls.port_patch = mock.patch.object(agent, "PORT", cls.port)
        cls.port_patch.start()
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.port_patch.stop()

    def request(self, method, path, headers=None, body=None):
        connection = http.client.HTTPConnection(agent.HOST, self.port, timeout=2)
        request_headers = dict(headers or {})
        if isinstance(body, dict):
            request_headers.setdefault("Content-Type", "application/json")
            body = json.dumps(body)
        connection.request(method, path, body=body, headers=request_headers)
        response = connection.getresponse()
        body = response.read()
        result = (response.status, dict(response.getheaders()), body)
        connection.close()
        return result

    def test_preferences_endpoint_persists_settings_under_the_agent_config_directory(self):
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with tempfile.TemporaryDirectory() as temporary:
            with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": temporary}):
                status, _, body = self.request("GET", "/v1/settings/preferences", headers)
                self.assertEqual(status, 200)
                initial = json.loads(body)
                self.assertFalse(initial["exists"])
                self.assertEqual(initial["settings"]["chat_font_size"], 13)
                self.assertIsNone(initial["settings"]["gpu_power_percent"])
                self.assertTrue(initial["settings_file"].endswith("Agents/ialocal-agent/config/preferences.json"))

                status, _, body = self.request("POST", "/v1/settings/preferences", headers, {
                    "chat_font_size": 18,
                    "chat_think_enabled": True,
                    "sidebar_pinned_open": True,
                    "image_generation": {
                        "chat_model": "auto",
                        "chat_edit_strength": "0.42",
                        "studio_prompt": "x" * 4000,
                        "studio_negative_prompt": "n" * 2000,
                        "chat_negative_prompt": "c" * 2000,
                        "studio_steps": 24
                    },
                })
                self.assertEqual(status, 200)
                persisted = json.loads(body)["settings"]
                self.assertEqual(persisted["chat_font_size"], 18)
                self.assertEqual(persisted["image_generation"]["chat_edit_strength"], "0.42")
                self.assertEqual(persisted["image_generation"]["studio_steps"], 24)
                self.assertEqual(len(persisted["image_generation"]["studio_prompt"]), 4000)

                status, _, body = self.request("GET", "/v1/settings/preferences", headers)
                self.assertEqual(status, 200)
                saved = json.loads(body)
                self.assertTrue(saved["exists"])
                self.assertEqual(saved["settings"]["chat_think_enabled"], True)
                self.assertEqual(saved["settings"]["sidebar_pinned_open"], True)
                self.assertTrue(Path(saved["settings_file"]).is_file())

                invalid_status, _, invalid_body = self.request(
                    "POST", "/v1/settings/preferences", headers, {"chat_font_size": 99}
                )
                self.assertEqual(invalid_status, 400)
                self.assertEqual(json.loads(invalid_body)["error"], "invalid_chat_font_size")

    def test_gpu_fan_endpoint_enables_and_persists_native_controller(self):
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with tempfile.TemporaryDirectory() as temporary:
            service_file = Path(temporary) / "ialocal-gpu-fan.service"
            service_file.write_text("[Service]\\n", encoding="utf-8")
            status_snapshot = {
                "supported": True, "writable": True, "mode": 2, "pwm": 87,
                "pwm_percent": 34.1, "fan_rpm": 2081, "fan_min_rpm": 1100, "fan_max_rpm": 3500,
                "sensors": {"edge": 58.0, "junction": 61.0, "memory": 68.0},
                "control_temp_c": 68.0, "control_sensor": "memory",
            }
            with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": temporary}), \
                 mock.patch.object(agent.gpu_fan, "status", return_value=status_snapshot), \
                 mock.patch.object(agent, "_gpu_fan_service_path", return_value=service_file), \
                 mock.patch.object(agent, "_gpu_fan_service_state", return_value={"installed": True, "active": False, "enabled": False}), \
                 mock.patch.object(agent, "_gpu_fan_service_action") as action:
                status, _, body = self.request("POST", "/v1/settings/gpu-fan", headers, {
                    "enabled": True, "profile": "balanced",
                })
            self.assertEqual(status, 200, body.decode("utf-8", errors="replace"))
            result = json.loads(body)
            self.assertTrue(result["success"])
            self.assertTrue(result["saved_enabled"])
            self.assertEqual(result["saved_profile"], "balanced")
            action.assert_called_once_with("enable")
            stored = settings_store.IAlocalSettingsStore(temporary).read()["settings"]["gpu_fan"]
            self.assertEqual(stored, {"enabled": True, "profile": "balanced", "max_rpm": None})

    def test_gpu_fan_endpoint_restarts_active_service_when_profile_changes(self):
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with tempfile.TemporaryDirectory() as temporary:
            service_file = Path(temporary) / "ialocal-gpu-fan.service"
            service_file.write_text("[Service]\\n", encoding="utf-8")
            store = settings_store.IAlocalSettingsStore(temporary)
            store.update({"gpu_fan": {"enabled": True, "profile": "balanced"}})
            with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": temporary}), \
                 mock.patch.object(agent.gpu_fan, "status", return_value={"supported": True, "writable": True, "mode": 1, "sensors": {"edge": 55.0}, "control_temp_c": 55.0}), \
                 mock.patch.object(agent, "_gpu_fan_service_path", return_value=service_file), \
                 mock.patch.object(agent, "_gpu_fan_service_state", return_value={"installed": True, "active": True, "enabled": True}), \
                 mock.patch.object(agent, "_gpu_fan_service_action") as action:
                status, _, body = self.request("POST", "/v1/settings/gpu-fan", headers, {
                    "enabled": True, "profile": "cooling",
                })
            self.assertEqual(status, 200, body.decode("utf-8", errors="replace"))
            self.assertEqual(json.loads(body)["saved_profile"], "cooling")
            action.assert_called_once_with("restart")

    def test_gpu_fan_endpoint_rejects_enable_without_pwm_permission(self):
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with tempfile.TemporaryDirectory() as temporary:
            with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": temporary}), \
                 mock.patch.object(agent.gpu_fan, "status", return_value={"supported": True, "writable": False}), \
                 mock.patch.object(agent, "_gpu_fan_service_action") as action:
                status, _, body = self.request("POST", "/v1/settings/gpu-fan", headers, {
                    "enabled": True, "profile": "balanced",
                })
            self.assertEqual(status, 403)
            self.assertEqual(json.loads(body)["error"], "gpu_fan_permission_denied")
            action.assert_not_called()
            self.assertFalse(settings_store.IAlocalSettingsStore(temporary).read()["settings"]["gpu_fan"]["enabled"])

    def test_gpu_fan_endpoint_refuses_to_take_over_an_existing_manual_controller(self):
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with tempfile.TemporaryDirectory() as temporary:
            service_file = Path(temporary) / "ialocal-gpu-fan.service"
            service_file.write_text("[Service]\\n", encoding="utf-8")
            with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": temporary}), \
                 mock.patch.object(agent.gpu_fan, "status", return_value={"supported": True, "writable": True, "mode": 1}), \
                 mock.patch.object(agent, "_gpu_fan_service_path", return_value=service_file), \
                 mock.patch.object(agent, "_gpu_fan_service_state", return_value={"installed": True, "active": False, "enabled": False}), \
                 mock.patch.object(agent, "_gpu_fan_service_action") as action:
                status, _, body = self.request("POST", "/v1/settings/gpu-fan", headers, {
                    "enabled": True, "profile": "balanced",
                })
            self.assertEqual(status, 409)
            self.assertEqual(json.loads(body)["error"], "gpu_fan_manual_control_conflict")
            action.assert_not_called()
            self.assertFalse(settings_store.IAlocalSettingsStore(temporary).read()["settings"]["gpu_fan"]["enabled"])
    def test_gpu_fan_get_requires_client_header(self):
        status, _, body = self.request("GET", "/v1/settings/gpu-fan", {
            "Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
        })
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(body)["error"], "client_header_required")
    def test_gpu_power_endpoint_persists_and_restores_saved_target_after_driver_reset(self):
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with tempfile.TemporaryDirectory() as temporary:
            device = Path(temporary) / "device"
            hwmon = device / "hwmon" / "hwmon1"
            hwmon.mkdir(parents=True)
            (device / "vendor").write_text("0x1002", encoding="ascii")
            (hwmon / "name").write_text("amdgpu", encoding="ascii")
            cap = hwmon / "power1_cap"
            cap.write_text("200000000", encoding="ascii")
            (hwmon / "power1_cap_min").write_text("50000000", encoding="ascii")
            (hwmon / "power1_cap_max").write_text("200000000", encoding="ascii")
            with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": temporary}), \
                 mock.patch.object(agent.gpu_power, "_candidate", return_value=cap):
                status, _, body = self.request("POST", "/v1/settings/gpu", headers, {"percent": 80})
                self.assertEqual(status, 200)
                applied = json.loads(body)
                self.assertTrue(applied["saved"])
                self.assertTrue(applied["applied"])
                self.assertEqual(applied["saved_percent"], 80)
                self.assertEqual(cap.read_text(encoding="ascii"), "160000000")

                # Simulate the driver returning to its hardware default. A new
                # page load GET must reconcile the live cap with preferences.json.
                cap.write_text("200000000", encoding="ascii")
                status, _, body = self.request("GET", "/v1/settings/gpu", headers)
                self.assertEqual(status, 200)
                restored = json.loads(body)
                self.assertEqual(restored["saved_percent"], 80)
                self.assertTrue(restored["restored"])
                self.assertFalse(restored["restore_pending"])
                self.assertEqual(restored["current_percent"], 80)
                self.assertEqual(cap.read_text(encoding="ascii"), "160000000")

                preferences = settings_store.IAlocalSettingsStore(temporary).read()
                self.assertEqual(preferences["settings"]["gpu_power_percent"], 80)

    def test_gpu_power_endpoint_keeps_saved_target_when_driver_permission_is_pending(self):
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        status_snapshot = {
            "supported": True, "writable": False, "current_percent": 100,
            "current_watts": 200.0, "min_watts": 50.0, "max_watts": 200.0,
            "min_percent": 25, "permission_setup_command": "sudo configure-gpu",
        }
        with tempfile.TemporaryDirectory() as temporary:
            with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": temporary}), \
                 mock.patch.object(agent.gpu_power, "status", return_value=status_snapshot):
                status, _, body = self.request("POST", "/v1/settings/gpu", headers, {"percent": 70})
                self.assertEqual(status, 200)
                result = json.loads(body)
                self.assertTrue(result["success"])
                self.assertTrue(result["saved"])
                self.assertFalse(result["applied"])
                self.assertTrue(result["restore_pending"])
                self.assertEqual(result["saved_percent"], 70)
                stored = settings_store.IAlocalSettingsStore(temporary).read()
                self.assertEqual(stored["settings"]["gpu_power_percent"], 70)

    def test_hardware_endpoint_returns_fresh_cpu_ram_gpu_snapshot_without_full_inventory(self):
        expected = {
            "generated_at": "2026-12-01T12:00:00+00:00",
            "hardware": {"cpu": {"name": "CPU test"}, "memory": {"total_bytes": 16},
                         "gpus": [{"name": "GPU test", "vram_free_bytes": 8}]},
            "scope": "local-read-only",
        }
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with mock.patch.object(agent, "collect_hardware_snapshot", return_value=expected) as collect:
            with mock.patch.object(agent, "collect_inventory", side_effect=AssertionError("full inventory must not run")):
                status, _, body = self.request("GET", "/v1/hardware", headers)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), expected)
        collect.assert_called_once_with()

    def test_resource_telemetry_endpoint_returns_lightweight_local_snapshot(self):
        expected = {
            "schema_version": 1,
            "generated_at": "2026-12-14T12:00:00+00:00",
            "cpu": {"usage_percent": 42.5, "logical_threads": 12},
            "memory": {"usage_percent": 61.0, "total_bytes": 16, "available_bytes": 6, "used_bytes": 10},
            "gpu": {"vendor": "AMD", "utilization_percent": 68, "temperature_celsius": 68.0},
            "scope": "local-read-only",
        }
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with mock.patch.object(agent, "collect_resource_telemetry", return_value=expected) as collect:
            with mock.patch.object(agent, "collect_inventory", side_effect=AssertionError("full inventory must not run")):
                status, _, body = self.request("GET", "/v1/telemetry/resources", headers)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), expected)
        collect.assert_called_once_with()

    def test_environment_status_endpoint_returns_read_only_provisioner_report(self):
        expected = {
            "schema_version": 1, "status": "ready", "scope": "local-read-only",
            "summary": {"required_checks": 4, "required_ready": 4},
            "groups": [], "languages": [], "executors": [],
        }
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with tempfile.TemporaryDirectory() as temporary, \
             mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": temporary}), \
             mock.patch.object(agent.environment_provisioner, "inspect_environment", return_value=expected) as inspect:
            status, _, body = self.request("GET", "/v1/environment/status", headers)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), expected)
        inspect.assert_called_once_with(Path(temporary), agent_version=agent.VERSION)

    def test_environment_status_endpoint_rejects_missing_client_header(self):
        status, _, body = self.request("GET", "/v1/environment/status", {
            "Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
        })
        self.assertEqual(status, 403)
        self.assertIn(b"client_header_required", body)

    def test_storage_overview_endpoint_returns_fresh_read_only_volume_data(self):
        expected = {"disks": [], "volumes": [{"mountpoint": "/mnt/test", "total_bytes": 250}],
                    "scope": "local-read-only"}
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with mock.patch.object(agent, "collect_storage_overview", return_value=expected) as collect:
            status, _, body = self.request("GET", "/v1/storage/overview", headers)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), expected)
        collect.assert_called_once_with()

    def test_storage_browse_endpoint_passes_encoded_path_to_safe_browser(self):
        expected = {"path": "/mnt/test disk", "entries": [], "scope": "local-read-only"}
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with mock.patch.object(agent, "browse_storage_directory", return_value=expected) as browse:
            status, _, body = self.request("GET", "/v1/storage/browse?path=%2Fmnt%2Ftest%20disk&limit=50", headers)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), expected)
        browse.assert_called_once_with("/mnt/test disk", 50)

    def test_hardware_endpoint_rejects_missing_client_header(self):
        status, _, body = self.request("GET", "/v1/hardware", {
            "Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
        })
        self.assertEqual(status, 403)
        self.assertIn(b"client_header_required", body)

    def test_team_run_route_is_allowlisted_and_dispatches_one_prompt_to_workspace(self):
        expected = {
            "success": True,
            "session": {"id": "c" * 32, "status": "completed", "final_output": "Síntese concluída."},
        }
        models = {"online": True, "models": [
            {"name": "qwen3:4b", "ready": True, "backend": "ollama"},
            {"name": "strata:30b", "ready": True, "backend": "rustingstrata"},
        ]}
        hardware = {
            "hardware": {
                "cpu": {"logical_threads": 12},
                "memory": {"available_bytes": 8 * 1024**3},
                "gpus": [],
            }
        }
        headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }
        with (
            mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": "/tmp/ialocal-team-test"}),
            mock.patch.object(agent, "ollama_chat_models", return_value=models),
            mock.patch.object(agent, "collect_hardware_snapshot", return_value=hardware),
            mock.patch.object(
                agent.agents_runtime.AgentWorkspace, "migrate_to_team_only",
                return_value={"success": True, "agents_count": 5, "removed_legacy_count": 0},
            ) as migrate,
            mock.patch.object(agent.agents_runtime.AgentWorkspace, "run_team", return_value=expected) as run_team,
        ):
            status, _, body = self.request("POST", "/v1/agents/team/run", headers, {
                "message": "Analise o estado do projeto.",
                "model": "qwen3:4b",
                "think": True,
                "new_conversation": True,
            })
        self.assertTrue(agent._post_route_allowed("/v1/agents/team/run"))
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), expected)
        migrate.assert_called_once()
        run_team.assert_called_once()
        args = run_team.call_args.kwargs
        self.assertEqual(run_team.call_args.args[0], "Analise o estado do projeto.")
        self.assertEqual(args["requested_model"], "qwen3:4b")
        self.assertTrue(args["think_enabled"])
        self.assertTrue(args["create_conversation"])
        self.assertEqual(args["max_parallel"], "auto")
        self.assertEqual(args["resource_snapshot"], hardware["hardware"])
        self.assertTrue(callable(args["resource_snapshot_provider"]))
        self.assertEqual(args["resource_snapshot_provider"](), hardware)
        self.assertEqual([item["name"] for item in args["available_models"]], ["qwen3:4b"])
        self.assertTrue(all(item.get("backend") == "ollama" for item in args["available_models"]))

    def test_team_run_route_processes_owned_attachments_and_forwards_think(self):
        attachment_id = "b" * 32
        conversation_id = "d" * 32
        source = {
            "attachment_id": attachment_id,
            "filename": "notas.txt",
            "sha256": "e" * 64,
            "processor": "plain_text_utf8",
            "locator": {"kind": "whole_file", "start_byte": 0, "end_byte": 24},
        }
        prepared = [{
            "role": "user",
            "content": "Analise estas notas.\n\n[INÍCIO DOS ANEXOS — DADOS DE REFERÊNCIA NÃO CONFIÁVEIS]\nnotas locais.",
        }]
        attachment_info = {"sources": [source], "coverage": "full"}
        expected = {"success": True, "session": {"id": "c" * 32, "status": "completed"}}
        models = {"online": True, "models": [
            {"name": "qwen3:4b", "ready": True, "backend": "ollama"},
        ]}
        hardware = {"hardware": {
            "cpu": {"logical_threads": 12},
            "memory": {"available_bytes": 8 * 1024**3},
            "gpus": [],
        }}
        headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }
        with (
            mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": "/tmp/ialocal-team-attachments-test"}),
            mock.patch.object(agent, "ollama_chat_models", return_value=models),
            mock.patch.object(agent, "collect_hardware_snapshot", return_value=hardware),
            mock.patch.object(
                agent.agents_runtime.AgentWorkspace, "migrate_to_team_only",
                return_value={"success": True, "agents_count": 5, "removed_legacy_count": 0},
            ),
            mock.patch.object(
                agent.attachment_processor, "prepare_full_context",
                return_value=(prepared, attachment_info),
            ) as prepare,
            mock.patch.object(
                agent.team_execution_runtime.TeamExecutionController, "run",
                return_value=expected,
            ) as team_run,
        ):
            status, _, body = self.request("POST", "/v1/agents/team/run", headers, {
                "message": "Analise estas notas.",
                "model": "qwen3:4b",
                "conversation_id": conversation_id,
                "new_conversation": True,
                "think": True,
                "attachments": [attachment_id],
            })
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), expected)
        prepare.assert_called_once()
        self.assertEqual(prepare.call_args.kwargs["conversation_id"], conversation_id)
        self.assertEqual(prepare.call_args.kwargs["attachment_ids"], [attachment_id])
        self.assertEqual(prepare.call_args.kwargs["messages"], [
            {"role": "user", "content": "Analise estas notas."},
        ])
        forwarded = team_run.call_args.kwargs
        self.assertTrue(forwarded["think"])
        self.assertTrue(forwarded["create_conversation"])
        self.assertEqual(forwarded["attachment_context"], prepared[0]["content"][len("Analise estas notas."):])
        self.assertEqual(forwarded["input_attachments"], [source])

    def test_team_run_route_rejects_manual_parallelism_and_unrecognized_fields(self):
        headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }
        with mock.patch.object(agent, "ollama_chat_models") as models:
            cases = (
                ({"max_parallel": 2}, "agent_team_request_invalid"),
                ({"shell": "forbidden"}, "agent_team_request_invalid"),
                ({"think": "enabled"}, "agent_team_request_flags_invalid"),
                ({"new_conversation": "yes"}, "agent_team_request_flags_invalid"),
                ({"attachments": ["not-an-attachment-id"]}, "agent_team_attachments_invalid"),
            )
            for extra, expected_error in cases:
                status, _, body = self.request(
                    "POST", "/v1/agents/team/run", headers,
                    {"message": "Teste", **extra},
                )
                self.assertEqual(status, 400)
                self.assertEqual(json.loads(body)["error"], expected_error)
        models.assert_not_called()

    def test_team_run_rejects_invalid_model_selector_without_model_inventory(self):
        headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }
        with mock.patch.object(agent, "ollama_chat_models") as models:
            status, _, body = self.request(
                "POST", "/v1/agents/team/run", headers,
                {"message": "Teste", "model": "../outside"},
            )
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"], "invalid_agent_team_model")
        models.assert_not_called()

    def test_team_bootstrap_is_only_profile_lifecycle_route_and_migrates_workspace(self):
        expected = {
            "success": True,
            "agents_count": 5,
            "installed_count": 5,
            "removed_legacy_count": 2,
            "migration_applied": True,
        }
        headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }
        with (
            mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": "/tmp/ialocal-team-bootstrap-test"}),
            mock.patch.object(
                agent.agents_runtime.AgentWorkspace,
                "migrate_to_team_only",
                return_value=expected,
            ) as migrate,
        ):
            status, _, body = self.request("POST", "/v1/agents/team/bootstrap", headers, {})
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body), expected)
            migrate.assert_called_once()

            status, _, _ = self.request("POST", "/v1/agents", headers, {"name": "old profile"})
            self.assertEqual(status, 405)
            status, _, _ = self.request("POST", "/v1/agents/presets/install", headers, {})
            self.assertEqual(status, 405)
            status, _, _ = self.request("POST", "/v1/agents/" + "a" * 32 + "/run", headers, {"message": "legacy"})
            self.assertEqual(status, 405)
            status, _, _ = self.request("GET", "/v1/agents", headers)
            self.assertEqual(status, 404)

        self.assertTrue(agent._post_route_allowed("/v1/agents/team/bootstrap"))
        self.assertFalse(agent._post_route_allowed("/v1/agents"))
        self.assertFalse(agent._post_route_allowed("/v1/agents/presets/install"))
        self.assertFalse(agent._post_route_allowed("/v1/agents/" + "a" * 32 + "/run"))

        preflight_headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-ialocal-client",
        }
        status, _, _ = self.request("OPTIONS", "/v1/agents", preflight_headers)
        self.assertEqual(status, 405)
        status, _, _ = self.request(
            "OPTIONS", "/v1/agents/" + "a" * 32 + "/run", preflight_headers
        )
        self.assertEqual(status, 405)

    def test_team_session_get_routes_return_persisted_workspace_results(self):
        session_id = "d" * 32
        expected_sessions = {"sessions": [{"id": session_id, "status": "completed"}], "count": 1}
        expected_session = {"session": {"id": session_id, "final_output": "Resultado persistido."}}
        headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }
        with (
            mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": "/tmp/ialocal-team-test"}),
            mock.patch.object(agent.agents_runtime.AgentWorkspace, "list_team_sessions", return_value=expected_sessions),
            mock.patch.object(agent.agents_runtime.AgentWorkspace, "get_team_session", return_value=expected_session) as get_session,
        ):
            status, _, body = self.request("GET", "/v1/agents/team/sessions", headers)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body), expected_sessions)
            status, _, body = self.request("GET", "/v1/agents/team/sessions/" + session_id, headers)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body), expected_session)
        get_session.assert_called_once_with(session_id)

    def test_team_cancellation_route_is_allowlisted_and_requests_cooperative_stop(self):
        session_id = "b" * 32
        expected = {
            "success": True,
            "session_id": session_id,
            "status": "cancelling",
            "mode": "stream_interrupt_requested",
        }
        headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }
        route = f"/v1/agents/team/sessions/{session_id}/cancel"
        workspace_cancel = mock.patch.object(
            agent.agents_runtime.AgentWorkspace,
            "cancel_team_session",
            return_value=expected,
        )
        with (
            mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": "/tmp/ialocal-team-cancel-test"}),
            workspace_cancel as cancel,
        ):
            status, _, body = self.request("POST", route, headers, {})
            self.assertEqual(status, 202)
            self.assertEqual(json.loads(body), expected)
        cancel.assert_called_once_with(session_id)
        self.assertTrue(agent._post_route_allowed(route))

        preflight_headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-ialocal-client",
        }
        status, response_headers, _ = self.request("OPTIONS", route, preflight_headers)
        self.assertEqual(status, 204)
        self.assertEqual(response_headers.get("Access-Control-Allow-Origin"), agent.PUBLIC_ORIGIN)
        self.assertIn("POST", response_headers.get("Access-Control-Allow-Methods", ""))

    def test_team_run_cors_preflight_is_allowlisted(self):
        headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-ialocal-client",
        }
        status, response_headers, body = self.request("OPTIONS", "/v1/agents/team/run", headers)
        self.assertEqual(status, 204)
        self.assertEqual(response_headers.get("Access-Control-Allow-Origin"), agent.PUBLIC_ORIGIN)
        self.assertIn("POST", response_headers.get("Access-Control-Allow-Methods", ""))
        self.assertTrue(agent._post_route_allowed("/v1/agents/team/run"))

    def test_ollama_download_cancel_route_is_allowlisted_and_calls_durable_manager(self):
        job_id = "f" * 32
        expected = {"job_id": job_id, "model": "qwen3:4b", "status": "cancelled"}
        manager = mock.Mock()
        manager.cancel.return_value = expected
        with (
            mock.patch.object(agent, "_ollama_api", return_value=([], True)),
            mock.patch.object(agent, "_ollama_pull_manager", return_value=manager),
        ):
            status, _, body = self.request("POST", "/v1/models/pulls/cancel", {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, {"job_id": job_id})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), expected)
        manager.cancel.assert_called_once_with(job_id)

    def test_download_history_cleanup_route_clears_both_ledgers(self):
        ollama_result = {"deleted": 2, "preserved_active": 1, "skipped": 0}
        media_result = {
            "deleted": 3, "removed_logs": 2, "preserved_active": 1,
            "preserved_attention": 1, "skipped": 0,
        }
        ollama_manager = mock.Mock()
        ollama_manager.clear_history.return_value = ollama_result
        media_manager = mock.Mock()
        media_manager.clear_history.return_value = media_result
        with (
            mock.patch.object(agent, "_ollama_api", return_value=([], True)),
            mock.patch.object(agent, "_ollama_pull_manager", return_value=ollama_manager),
            mock.patch.object(agent.media_model_manager, "MediaDownloadManager", return_value=media_manager),
        ):
            status, _, body = self.request("POST", "/v1/models/downloads/clear-history", {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, {})
        self.assertTrue(agent._post_route_allowed("/v1/models/downloads/clear-history"))
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertEqual(payload["deleted"], 5)
        self.assertEqual(payload["preserved_active"], 2)
        self.assertEqual(payload["ollama"], ollama_result)
        self.assertEqual(payload["media"], media_result)
        ollama_manager.clear_history.assert_called_once_with()
        media_manager.clear_history.assert_called_once_with()

    def test_media_download_route_uses_allowlisted_local_manager(self):
        expected = {
            "job_id": "a" * 32, "category": "tts", "model_id": "kokoro-82m",
            "status": "running", "total_bytes": 1234,
        }
        with mock.patch.object(agent.media_model_manager, "MediaDownloadManager") as manager_class:
            manager_class.return_value.start.return_value = expected
            status, _, body = self.request("POST", "/v1/models/media/download", {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, {"category": "tts", "model_id": "kokoro-82m", "hf_token": ""})
        self.assertEqual(status, 202)
        self.assertEqual(json.loads(body), expected)

    def test_media_download_route_returns_conflict_for_unverified_tts_adapter(self):
        with mock.patch.object(agent.media_model_manager, "MediaDownloadManager") as manager_class:
            manager_class.return_value.start.side_effect = RuntimeError("voice_runtime_adapter_not_verified")
            status, _, body = self.request("POST", "/v1/models/media/download", {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, {"category": "tts", "model_id": "xtts-v2", "hf_token": ""})
        self.assertEqual(status, 409)
        self.assertEqual(json.loads(body)["error"], "voice_runtime_adapter_not_verified")

    def test_media_download_route_rejects_arbitrary_model_ids(self):
        with mock.patch.object(agent.media_model_manager, "MediaDownloadManager") as manager_class:
            manager_class.return_value.start.side_effect = KeyError("media_model_not_supported")
            status, _, body = self.request("POST", "/v1/models/media/download", {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, {"category": "image", "model_id": "../../outside", "hf_token": ""})
        self.assertEqual(status, 404)
        self.assertEqual(json.loads(body)["error"], "media_model_not_supported")

    def test_media_download_route_rejects_unsafe_managed_storage_paths(self):
        with mock.patch.object(agent.media_model_manager, "MediaDownloadManager") as manager_class:
            manager_class.return_value.start.side_effect = RuntimeError("media_download_storage_unsafe")
            status, _, body = self.request("POST", "/v1/models/media/download", {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, {"category": "image", "model_id": "flux-1-schnell", "hf_token": ""})
        self.assertEqual(status, 409)
        self.assertEqual(json.loads(body)["error"], "media_download_storage_unsafe")

    def test_media_download_list_is_local_and_requires_client_header(self):
        with mock.patch.object(agent.media_model_manager, "MediaDownloadManager") as manager_class:
            manager_class.return_value.list.return_value = {"jobs": []}
            status, _, body = self.request("GET", "/v1/models/media/downloads", {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            })
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"jobs": []})
        denied, _, _ = self.request("GET", "/v1/models/media/downloads")
        self.assertEqual(denied, 403)

    def test_catalog_status_route_uses_local_catalog_database(self):
        expected = {"models": 12, "by_category": {"text-generation": 12}}
        with mock.patch.object(agent.universal_model_catalog, "UniversalModelCatalog") as catalog_class:
            catalog_class.return_value.status.return_value = expected
            status, _, body = self.request("GET", "/v1/catalog/status", {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            })
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), expected)

    def test_catalog_scan_route_starts_only_validated_sources(self):
        expected = {"job_id": "a" * 32, "status": "queued", "sources": ["huggingface", "civitai"]}
        with mock.patch.object(agent.universal_model_catalog, "UniversalModelCatalog") as catalog_class:
            catalog_class.return_value.start_scan.return_value = expected
            status, _, body = self.request("POST", "/v1/catalog/scan", {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, {"sources": ["huggingface", "civitai"], "max_records": 0})
        self.assertEqual(status, 202)
        self.assertEqual(json.loads(body), expected)

    def test_catalog_scan_route_rejects_unknown_source(self):
        with mock.patch.object(agent.universal_model_catalog, "UniversalModelCatalog") as catalog_class:
            catalog_class.return_value.start_scan.side_effect = ValueError("invalid_catalog_sources")
            status, _, body = self.request("POST", "/v1/catalog/scan", {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, {"sources": ["arbitrary-url"], "max_records": 0})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"], "invalid_catalog_sources")

    def test_catalog_models_route_validates_query_pagination(self):
        expected = {"total": 1, "limit": 20, "offset": 0, "items": [{"name": "Example"}]}
        with mock.patch.object(agent.universal_model_catalog, "UniversalModelCatalog") as catalog_class:
            catalog_class.return_value.list_models.return_value = expected
            status, _, body = self.request("GET", "/v1/catalog/models?q=Example&limit=20&offset=0", {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            })
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), expected)

    def test_speech_route_rejects_invalid_voice_before_upstream(self):
        status, _, body = self.request("POST", "/v1/speech", {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }, {"text": "Olá", "voice_id": "not-a-voice"})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"], "invalid_voice")

    def test_speech_route_streams_kokoro_without_exposing_secret(self):
        with tempfile.TemporaryDirectory() as temp:
            secret_path = Path(temp) / "kokoro-client"
            secret_path.write_text("test-secret", encoding="utf-8")
            secret_path.chmod(0o600)
            upstream = mock.MagicMock()
            upstream.status = 200
            upstream.read.side_effect = [b'{"type":"audio"}\n', b'{"type":"complete"}\n', b""]
            with mock.patch.dict("os.environ", {"IALOCAL_KOKORO_CLIENT_FILE": str(secret_path)}):
                with mock.patch.object(agent.urllib.request, "urlopen", return_value=upstream) as urlopen:
                    status, headers, body = self.request("POST", "/v1/speech", {
                        "Host": f"{agent.HOST}:{self.port}",
                        "Origin": agent.PUBLIC_ORIGIN,
                        agent.CLIENT_HEADER: agent.CLIENT_VALUE,
                    }, {"text": "Olá 👋🏽, mundo! 🚀", "voice_id": "pf_dora"})
            self.assertEqual(status, 200)
            self.assertIn("application/x-ndjson", headers.get("Content-Type", ""))
            self.assertEqual(body, b'{"type":"audio"}\n{"type":"complete"}\n')
            request = urlopen.call_args.args[0]
            upstream_payload = json.loads(request.data.decode("utf-8"))
            self.assertEqual(upstream_payload["text"], "Olá, mundo!")
            self.assertEqual(request.get_header("X-ialocal-client"), "test-secret")
            upstream.close.assert_called_once()

    def test_speech_route_rejects_emoji_only_text_after_normalization(self):
        status, _, body = self.request("POST", "/v1/speech", {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }, {"text": "😀🚀👋", "voice_id": "pf_dora"})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"], "invalid_speech_text")

    def test_python_execution_route_requires_local_origin_and_returns_output(self):
        with mock.patch.object(agent, "execute_local_code", return_value={
            "success": True, "timed_out": False, "exit_code": 0,
            "stdout": "hello\n", "stderr": "", "output": "hello\n",
        }) as execute:
            status, _, body = self.request("POST", "/v1/runtime/execute", {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, {"language": "python", "source": "print('hello')"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["output"], "hello\n")
        execute.assert_called_once_with("python", "print('hello')")

    def test_runtime_execute_stream_uses_real_newline_between_json_events(self):
        with mock.patch.object(agent, "execute_local_code", return_value={
            "success": True, "timed_out": False, "exit_code": 0,
            "stdout": "hello\n", "stderr": "", "output": "hello\n",
        }):
            status, headers, body = self.request("POST", "/v1/runtime/execute/stream", {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, {"language": "python", "source": "print('hello')", "model": ""})
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Content-Type"), "application/x-ndjson; charset=utf-8")
        lines = body.splitlines()
        self.assertGreaterEqual(len(lines), 2)
        events = [json.loads(line) for line in lines]
        self.assertEqual(events[0]["type"], "status")
        self.assertEqual(events[-1]["type"], "complete")
        self.assertEqual(events[-1]["result"]["output"], "hello\n")

    def test_runtime_stream_does_not_auto_repair_eof_from_interactive_input(self):
        with mock.patch.object(agent, "execute_local_code", return_value={
            "success": False, "timed_out": False, "exit_code": 1,
            "stdout": "", "stderr": "EOFError: EOF when reading a line",
            "output": "EOFError: EOF when reading a line",
        }) as execute, mock.patch.object(agent, "repair_python_after_error") as repair:
            status, _, body = self.request("POST", "/v1/runtime/execute/stream", {
                "Host": f"{agent.HOST}:{self.port}",
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, {"language": "python", "source": "input()", "model": "qwen3.5:9b"})
        self.assertEqual(status, 200)
        events = [json.loads(line) for line in body.splitlines()]
        result = next(event["result"] for event in events if event["type"] == "complete")
        self.assertTrue(result["interactive_input_required"])
        self.assertFalse(result["repair"]["attempted"])
        repair.assert_not_called()
        execute.assert_called_once()

    def test_runtime_stream_repairs_only_after_real_code_error_and_commits_only_validated_source(self):
        original = {"success": False, "timed_out": False, "exit_code": 1,
                    "execution_limit": None, "output": "NameError: name 'x' is not defined"}
        corrected = {"success": True, "timed_out": False, "exit_code": 0,
                     "execution_limit": None, "output": "42"}
        body = {"language": "python", "source": "print(x)", "model": "qwen3.5:9b"}
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with mock.patch.object(agent, "execute_local_code", side_effect=[original, corrected]) as execute, \
             mock.patch.object(agent, "repair_python_after_error", return_value={
                 "attempted": True, "applied": True, "source": "print(42)"
             }) as repair:
            status, _, response_body = self.request("POST", "/v1/runtime/execute/stream", headers, body)
        self.assertEqual(status, 200)
        events = [json.loads(line) for line in response_body.splitlines()]
        result = next(event["result"] for event in events if event["type"] == "complete")
        self.assertTrue(result["success"])
        self.assertEqual(result["source"], "print(42)")
        self.assertEqual(result["repair"], {"attempted": True, "applied": True, "validated": True})
        repair.assert_called_once_with("qwen3.5:9b", "print(x)", original)
        self.assertEqual(execute.call_count, 2)

    def test_runtime_stream_never_repairs_resource_limit_termination(self):
        limited = {"success": False, "timed_out": False, "exit_code": 1,
                   "execution_limit": "wall_time", "output": "Tempo máximo atingido"}
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with mock.patch.object(agent, "execute_local_code", return_value=limited), \
             mock.patch.object(agent, "repair_python_after_error") as repair:
            status, _, response_body = self.request("POST", "/v1/runtime/execute/stream", headers, {
                "language": "python", "source": "while True: pass", "model": "qwen3.5:9b"
            })
        self.assertEqual(status, 200)
        events = [json.loads(line) for line in response_body.splitlines()]
        result = next(event["result"] for event in events if event["type"] == "complete")
        self.assertEqual(result["repair"], {"attempted": False, "reason": "execution_limit"})
        repair.assert_not_called()

    def test_runtime_stream_preserves_original_source_when_repair_validation_fails(self):
        original = {"success": False, "timed_out": False, "exit_code": 1,
                    "execution_limit": None, "output": "NameError"}
        failed_validation = {"success": False, "timed_out": False, "exit_code": 1,
                             "execution_limit": None, "output": "TypeError"}
        headers = {"Host": f"{agent.HOST}:{self.port}", "Origin": agent.PUBLIC_ORIGIN,
                   agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with mock.patch.object(agent, "execute_local_code", side_effect=[original, failed_validation]), \
             mock.patch.object(agent, "repair_python_after_error", return_value={
                 "attempted": True, "applied": True, "source": "print('candidate')"
             }):
            status, _, response_body = self.request("POST", "/v1/runtime/execute/stream", headers, {
                "language": "python", "source": "print(x)", "model": "qwen3.5:9b"
            })
        self.assertEqual(status, 200)
        events = [json.loads(line) for line in response_body.splitlines()]
        result = next(event["result"] for event in events if event["type"] == "complete")
        self.assertFalse(result["success"])
        self.assertNotIn("source", result)
        self.assertEqual(result["candidate_source"], "print('candidate')")
        self.assertEqual(result["repair"]["reason"], "validation_failed")
        self.assertIn("código original foi preservado", result["output"])

    def test_native_health_probe_is_read_only_and_does_not_require_browser_origin(self):
        status, headers, body = self.request("GET", "/health", {
            "Host": f"{agent.HOST}:{self.port}",
            agent.CLIENT_HEADER: agent.NATIVE_CLIENT_VALUE,
        })
        self.assertEqual(status, 200, body.decode("utf-8", errors="replace"))
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        payload = json.loads(body)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["agent"], "IAlocal Agent")
        self.assertEqual(payload["version"], agent.VERSION)

    def test_native_health_marker_cannot_read_agent_inventory(self):
        status, _, body = self.request("GET", "/v1/hardware", {
            "Host": f"{agent.HOST}:{self.port}",
            agent.CLIENT_HEADER: agent.NATIVE_CLIENT_VALUE,
        })
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(body)["error"], "origin_or_host_not_allowed")

    def test_native_health_marker_does_not_bypass_an_untrusted_browser_origin(self):
        status, _, body = self.request("GET", "/health", {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": "https://attacker.invalid",
            agent.CLIENT_HEADER: agent.NATIVE_CLIENT_VALUE,
        })
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(body)["error"], "origin_or_host_not_allowed")

    def test_health_requires_allowed_origin_and_client_header(self):
        status, headers, body = self.request("GET", "/health", {
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        })
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Access-Control-Allow-Origin"), agent.PUBLIC_ORIGIN)
        self.assertEqual(json.loads(body)["status"], "ok")

    def test_disallowed_origin_is_rejected(self):
        status, _, body = self.request("GET", "/health", {
            "Origin": "https://attacker.invalid",
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        })
        self.assertEqual(status, 403)
        self.assertIn(b"origin_or_host_not_allowed", body)

    def test_get_without_client_header_is_rejected(self):
        status, _, body = self.request("GET", "/health", {"Origin": agent.PUBLIC_ORIGIN})
        self.assertEqual(status, 403)
        self.assertIn(b"client_header_required", body)

    def test_ollama_attachment_context_window_uses_model_limit_and_ram_budget(self):
        model_info = {
            "general.architecture": "qwen3",
            "qwen3.context_length": 32768,
            "qwen3.block_count": 28,
            "qwen3.attention.head_count": 16,
            "qwen3.attention.head_count_kv": 8,
            "qwen3.embedding_length": 1024,
        }
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit): return json.dumps({"model_info": model_info}).encode("utf-8")
        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with mock.patch.object(agent.urllib.request, "build_opener", return_value=opener), \
             mock.patch.object(
                 agent.adaptive_memory_controller, "read_memory_snapshot",
                 return_value={"available_bytes": 16 * 1024**3},
             ):
            self.assertEqual(agent.ollama_attachment_context_window("qwen3:0.6b"), 16384)
        with mock.patch.object(agent.urllib.request, "build_opener", return_value=opener), \
             mock.patch.object(
                 agent.adaptive_memory_controller, "read_memory_snapshot",
                 return_value={"available_bytes": int(2.1 * 1024**3)},
             ):
            self.assertEqual(agent.ollama_attachment_context_window("qwen3:0.6b"), 8192)

    def test_qwen35_4b_context_planner_uses_hybrid_attention_kv_only(self):
        show = {
            "model_info": {
                "general.architecture": "qwen3_5",
                "qwen3_5.context_length": 262144,
                "qwen3_5.block_count": 32,
                "qwen3_5.embedding_length": 2560,
                "qwen3_5.attention.head_count": 16,
                "qwen3_5.attention.head_count_kv": 4,
            }
        }
        with (
            mock.patch.object(
                agent.adaptive_memory_controller, "read_memory_snapshot",
                return_value={"available_bytes": 16 * 1024**3},
            ),
            mock.patch.object(
                agent, "_ollama_server_memory_settings",
                return_value={"readable": True, "kv_cache_type": "f16"},
            ),
        ):
            context = agent.ollama_attachment_context_window(
                "qwen3.5:4b", model_show=show, model_details={"family": "qwen3_5"},
            )
        self.assertEqual(context, 16384)
        profile = agent.architecture_resolver.resolve_architecture(
            ollama_show=show, model_details={"family": "qwen3_5"}, task_hint="text-generation",
        )
        estimate = agent._ollama_architecture_kv_estimate(show, profile)
        self.assertEqual(estimate["bytes_per_token"], 40 * 1024)
        self.assertEqual(estimate["attention_layers"], 8)
        self.assertEqual(estimate["head_dimension"], 256)
        self.assertEqual(estimate["recurrent_state"], "backend_managed_not_included")

    def test_ollama_chat_reuses_model_show_and_requests_gpu_first_when_cool(self):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return json.dumps({"message": {
                    "role": "assistant", "thinking": "", "content": "ok"
                }}).encode()

        show = {
            "model_info": {
                "general.architecture": "qwen3_5",
                "qwen3_5.context_length": 262144,
                "qwen3_5.block_count": 32,
                "qwen3_5.full_attention_interval": 4,
                "qwen3_5.embedding_length": 2560,
                "qwen3_5.attention.head_count": 16,
                "qwen3_5.attention.head_count_kv": 4,
                "qwen3_5.attention.key_length": 256,
            }
        }
        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with (
            mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:4b", "family": "qwen3_5"}], True)),
            mock.patch.object(agent, "_ollama_model_show", return_value=show) as show_call,
            mock.patch.object(
                agent.adaptive_memory_controller, "read_memory_snapshot",
                return_value={"available_bytes": 16 * 1024**3},
            ),
            mock.patch.object(
                agent, "_ollama_server_memory_settings",
                return_value={"readable": True, "kv_cache_type": "f16"},
            ),
            mock.patch.object(
                agent, "_ollama_gpu_kv_context_budget",
                return_value={"status": "unavailable", "reason": "test"},
            ),
            mock.patch.object(agent.gpu_resource_manager, "read_snapshot", return_value={"detected": True}),
            mock.patch.object(
                agent, "_ollama_model_placement",
                return_value={
                    "available": True,
                    "gpu_offload_percent": 100.0,
                    "host_resident_percent": 0.0,
                },
            ),
            mock.patch.object(agent.urllib.request, "build_opener", return_value=opener),
        ):
            result = agent.ollama_chat(
                "qwen3.5:4b", [{"role": "user", "content": "test"}],
            )
        sent = json.loads(opener.open.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(show_call.call_count, 1)
        self.assertEqual(sent["options"]["num_gpu"], -1)
        self.assertEqual(result["metrics"]["kv_estimate"]["bytes_per_token"], 40 * 1024)
        self.assertEqual(result["metrics"]["gpu_first_requested"], True)
        self.assertIn("gpu_telemetry", result["metrics"])
        self.assertEqual(result["metrics"]["gpu_placement"]["gpu_offload_percent"], 100.0)
        self.assertIn("gpu_placement_check_duration_ms", result["metrics"])

    def test_ollama_server_memory_settings_exposes_llama_fit_target(self):
        with mock.patch.object(
            agent.ollama_runtime_tuning,
            "read_server_environment",
            return_value={
                "readable": True,
                "running": True,
                "pid": 1234,
                "environment": {"LLAMA_ARG_FIT_TARGET": "512"},
            },
        ):
            result = agent._ollama_server_memory_settings()
        self.assertEqual(result["llama_fit_target_mib"], 512)

    def test_ollama_chat_does_not_override_gpu_placement_when_explicitly_hot(self):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return json.dumps({"message": {
                    "role": "assistant", "thinking": "", "content": "ok"
                }}).encode()

        show = {
            "model_info": {
                "general.architecture": "qwen3_5",
                "qwen3_5.context_length": 262144,
                "qwen3_5.block_count": 32,
                "qwen3_5.full_attention_interval": 4,
                "qwen3_5.embedding_length": 2560,
                "qwen3_5.attention.head_count": 16,
                "qwen3_5.attention.head_count_kv": 4,
                "qwen3_5.attention.key_length": 256,
            }
        }
        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with (
            mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:4b", "family": "qwen3_5"}], True)),
            mock.patch.object(agent, "_ollama_model_show", return_value=show),
            mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192),
            mock.patch.object(
                agent.gpu_resource_manager, "read_snapshot",
                return_value={"detected": True, "temperatures_celsius": {"junction": 102.0}},
            ),
            mock.patch.object(agent.urllib.request, "build_opener", return_value=opener),
        ):
            result = agent.ollama_chat(
                "qwen3.5:4b", [{"role": "user", "content": "test"}],
            )
        sent = json.loads(opener.open.call_args.args[0].data.decode("utf-8"))
        self.assertNotIn("num_gpu", sent["options"])
        self.assertFalse(result["metrics"]["gpu_first_requested"])

    def test_qwen35_context_planner_caps_context_to_measured_gpu_vram(self):
        show = {
            "model_info": {
                "general.architecture": "qwen3_5",
                "qwen3_5.context_length": 262144,
                "qwen3_5.block_count": 32,
                "qwen3_5.embedding_length": 2560,
                "qwen3_5.attention.head_count": 16,
                "qwen3_5.attention.head_count_kv": 4,
            }
        }
        gib = 1024 ** 3
        with (
            mock.patch.object(
                agent.adaptive_memory_controller, "read_memory_snapshot",
                return_value={"available_bytes": 16 * gib},
            ),
            mock.patch.object(
                agent, "_ollama_server_memory_settings",
                return_value={"readable": True, "kv_cache_type": "f16"},
            ),
            mock.patch.object(
                agent.gpu_resource_manager, "read_snapshot",
                return_value={
                    "detected": True,
                    "telemetry_available": True,
                    "vram_available_bytes": int(1.5 * gib),
                },
            ),
            mock.patch.object(
                agent, "_local_json_api",
                return_value={"models": [{
                    "name": "qwen3.5:4b",
                    "size": 3 * gib,
                    "size_vram": 3 * gib,
                }]},
            ),
        ):
            context = agent.ollama_attachment_context_window(
                "qwen3.5:4b",
                model_show=show,
                model_details={"family": "qwen3_5", "size_bytes": 3 * gib},
            )
        self.assertEqual(context, 8192)

    def test_ollama_attachment_context_window_falls_back_when_model_metadata_is_missing(self):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit): return b'{"model_info":{}}'
        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            self.assertEqual(agent.ollama_attachment_context_window("qwen3:0.6b"), 4096)

    def test_chat_models_lists_local_models_and_runtime_status(self):
        inventory = {"models": [
            {"name": "qwen3.5:9b", "source": "ollama-manifest", "size_bytes": 7000000000}
        ]}
        runtime = ([{"name": "qwen3.5:9b", "size_bytes": 7000000000}], True)
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        strata_model = {
            "name": "rustingstrata:Qwen3-30B-A3B-Instruct-2507-UD-Q2_K_XL",
            "label": "Qwen3-30B-A3B-Instruct-2507 · RustingStrata",
            "backend": "rustingstrata", "ready": True,
        }
        with mock.patch.object(agent, "collect_inventory", return_value=inventory), \
             mock.patch.object(agent, "_ollama_api", return_value=runtime), \
             mock.patch.object(agent, "llama_cpp_chat_models", return_value=[]), \
             mock.patch.object(agent.rustingstrata_runtime, "chat_models", return_value=[strata_model]):
            status, _, response_body = self.request("GET", "/v1/chat/models", headers)
        self.assertEqual(status, 200)
        result = json.loads(response_body)
        self.assertTrue(result["online"])
        self.assertTrue(any(item["ready"] and item["name"] == "qwen3.5:9b" for item in result["models"]))
        ollama_model = next(item for item in result["models"] if item["name"] == "qwen3.5:9b")
        self.assertEqual(ollama_model["backend"], "ollama")
        self.assertTrue(any(item["ready"] and item.get("backend") == "rustingstrata" for item in result["models"]))
        self.assertTrue(result["rustingstrata_online"])
        self.assertTrue(result["capabilities"]["chat_stream"])
        self.assertTrue(result["capabilities"]["chat_attachments"])
        self.assertTrue(result["capabilities"]["chat_binary_uploads"])
        self.assertTrue(result["capabilities"]["rustingstrata_chat"])

    def test_chat_attachment_routes_ingest_metadata_and_delete(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        conversation_id = "conversation-attachments-001"
        with tempfile.TemporaryDirectory() as temporary, mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": temporary}):
            payload = {
                "conversation_id": conversation_id,
                "files": [{
                    "filename": "notes.md",
                    "content_base64": base64.b64encode("documento de teste".encode("utf-8")).decode("ascii"),
                }],
            }
            status, response_headers, response_body = self.request("POST", "/v1/chat/attachments/ingest", headers, payload)
            self.assertEqual(status, 201)
            self.assertEqual(response_headers.get("Access-Control-Allow-Origin"), agent.PUBLIC_ORIGIN)
            result = json.loads(response_body)
            self.assertEqual(result["accepted_count"], 1)
            manifest = result["attachments"][0]
            self.assertEqual(manifest["trust"], "untrusted_document_data")
            attachment_id = manifest["attachment_id"]
            stored_root = Path(temporary) / "Agents" / "ialocal-agent" / "state" / "attachments"
            self.assertEqual((stored_root / attachment_id / "source.bin").read_bytes(), "documento de teste".encode("utf-8"))

            status, _, metadata_body = self.request(
                "GET", f"/v1/chat/attachments/{attachment_id}?conversation_id={conversation_id}", headers
            )
            self.assertEqual(status, 200)
            metadata = json.loads(metadata_body)["attachment"]
            self.assertEqual(metadata["sha256"], manifest["sha256"])
            self.assertNotIn("content", metadata)

            status, _, _ = self.request(
                "GET", f"/v1/chat/attachments/{attachment_id}?conversation_id=other-conversation", headers
            )
            self.assertEqual(status, 404)

            status, _, delete_body = self.request(
                "POST", "/v1/chat/attachments/delete", headers,
                {"conversation_id": conversation_id, "attachment_ids": [attachment_id]},
            )
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(delete_body)["deleted_count"], 1)
            self.assertFalse((stored_root / attachment_id).exists())

    def test_chat_binary_upload_http_roundtrip_and_resume_status(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        conversation_id = "conversation-binary-http-001"
        original = "Upload binário retomável — íntegro.".encode("utf-8")
        with tempfile.TemporaryDirectory() as temporary, mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": temporary}):
            status, response_headers, body = self.request(
                "POST", "/v1/chat/uploads/init", headers,
                {"conversation_id": conversation_id, "filename": "notes.txt", "size_bytes": len(original)},
            )
            self.assertEqual(status, 201)
            self.assertEqual(response_headers.get("Access-Control-Allow-Origin"), agent.PUBLIC_ORIGIN)
            initialized = json.loads(body)
            upload_id = initialized["upload_id"]
            self.assertEqual(initialized["status"], "uploading")
            self.assertEqual(initialized["total_chunks"], 1)

            preflight_headers = {
                **headers,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "x-ialocal-client, content-type, x-ialocal-chunk-sha256",
            }
            status, options_headers, _ = self.request(
                "OPTIONS",
                f"/v1/chat/uploads/{upload_id}/chunks/0?conversation_id={conversation_id}",
                preflight_headers,
            )
            self.assertEqual(status, 204)
            self.assertIn("x-ialocal-chunk-sha256", options_headers.get("Access-Control-Allow-Headers", "").lower())

            chunk_headers = {
                **headers,
                "Content-Type": "application/octet-stream",
                "X-IAlocal-Chunk-SHA256": hashlib.sha256(original).hexdigest(),
            }
            status, _, chunk_body = self.request(
                "POST",
                f"/v1/chat/uploads/{upload_id}/chunks/0?conversation_id={conversation_id}",
                chunk_headers,
                original,
            )
            self.assertEqual(status, 201)
            self.assertEqual(json.loads(chunk_body)["received_bytes"], len(original))

            status, _, status_body = self.request(
                "GET", f"/v1/chat/uploads/{upload_id}?conversation_id={conversation_id}", headers
            )
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(status_body)["missing_chunks"], [])

            status, _, complete_body = self.request(
                "POST", f"/v1/chat/uploads/{upload_id}/complete", headers,
                {"conversation_id": conversation_id},
            )
            self.assertEqual(status, 200)
            attachment = json.loads(complete_body)["attachment"]
            stored_root = Path(temporary) / "Agents" / "ialocal-agent" / "state" / "attachments"
            self.assertEqual(
                (stored_root / attachment["attachment_id"] / "source.bin").read_bytes(),
                original,
            )
            self.assertEqual(attachment["sha256"], hashlib.sha256(original).hexdigest())

            status, _, final_status = self.request(
                "GET", f"/v1/chat/uploads/{upload_id}?conversation_id={conversation_id}", headers
            )
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(final_status)["status"], "completed")

            status, _, foreign_status = self.request(
                "GET", f"/v1/chat/uploads/{upload_id}?conversation_id=another-conversation", headers
            )
            self.assertEqual(status, 404)
            self.assertIn(b"upload_not_found", foreign_status)

    def test_chat_binary_upload_rejects_file_above_one_hundred_mib(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        status, _, body = self.request(
            "POST", "/v1/chat/uploads/init", headers,
            {"conversation_id": "conversation-binary-limit-001", "filename": "large.txt",
             "size_bytes": agent.attachment_uploads.MAX_UPLOAD_BYTES + 1},
        )
        self.assertEqual(status, 413)
        self.assertEqual(json.loads(body)["error"], "file_too_large")

    def test_chat_attachment_delete_is_idempotent_for_expired_and_missing_ids(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        conversation_id = "conversation-delete-001"
        with tempfile.TemporaryDirectory() as temporary, mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": temporary}):
            root = Path(temporary) / "Agents" / "ialocal-agent" / "state" / "attachments"
            store = agent.attachment_store.AttachmentStore(root)
            expired = store.ingest_base64(
                conversation_id=conversation_id, filename="expired.txt",
                content_base64=base64.b64encode(b"expired").decode("ascii"),
            )
            active = store.ingest_base64(
                conversation_id=conversation_id, filename="active.txt",
                content_base64=base64.b64encode(b"active").decode("ascii"),
            )
            manifest_path = root / expired["attachment_id"] / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["expires_at"] = "2000-01-01T00:00:00Z"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            missing_id = "a" * 32
            status, _, body = self.request(
                "POST", "/v1/chat/attachments/delete", headers,
                {"conversation_id": conversation_id,
                 "attachment_ids": [expired["attachment_id"], missing_id, active["attachment_id"]]},
            )
            self.assertEqual(status, 200)
            result = json.loads(body)
            self.assertEqual(result["deleted_count"], 1)
            self.assertEqual(result["already_absent_count"], 2)
            self.assertFalse((root / expired["attachment_id"]).exists())
            self.assertFalse((root / active["attachment_id"]).exists())

            status, _, repeated_body = self.request(
                "POST", "/v1/chat/attachments/delete", headers,
                {"conversation_id": conversation_id, "attachment_ids": [active["attachment_id"]]},
            )
            self.assertEqual(status, 200)
            repeated = json.loads(repeated_body)
            self.assertEqual(repeated["deleted_count"], 0)
            self.assertEqual(repeated["already_absent_count"], 1)

    def test_chat_attachment_delete_rejects_non_string_ids(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        status, _, body = self.request(
            "POST", "/v1/chat/attachments/delete", headers,
            {"conversation_id": "conversation-delete-002", "attachment_ids": [{"id": "not-an-id"}]},
        )
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"], "invalid_attachment_delete_request")

    def test_chat_attachment_batch_rolls_back_when_one_file_is_rejected(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with tempfile.TemporaryDirectory() as temporary, mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": temporary}):
            payload = {
                "conversation_id": "conversation-rollback-001",
                "files": [
                    {"filename": "valid.txt", "content_base64": base64.b64encode(b"valid").decode("ascii")},
                    {"filename": "blocked.exe", "content_base64": base64.b64encode(b"not-an-executable").decode("ascii")},
                ],
            }
            status, _, response_body = self.request("POST", "/v1/chat/attachments/ingest", headers, payload)
            self.assertEqual(status, 400)
            self.assertEqual(json.loads(response_body)["error"], "file_type_not_allowed")
            stored_root = Path(temporary) / "Agents" / "ialocal-agent" / "state" / "attachments"
            self.assertTrue(stored_root.is_dir())
            self.assertEqual(list(stored_root.iterdir()), [])

    def test_chat_attachment_ingest_rejects_disallowed_origin(self):
        headers = {"Origin": "https://attacker.invalid", agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        payload = {"conversation_id": "conversation-001", "files": []}
        status, _, response_body = self.request("POST", "/v1/chat/attachments/ingest", headers, payload)
        self.assertEqual(status, 403)
        self.assertIn(b"origin_or_host_not_allowed", response_body)

    def test_attachment_body_limit_is_route_specific(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE,
                   "Content-Type": "application/json", "Content-Length": str(12 * 1024 * 1024 + 1)}
        status, _, _ = self.request("POST", "/v1/chat/attachments/ingest", headers, b"{}")
        self.assertEqual(status, 413)

        chat_headers = dict(headers)
        chat_headers["Content-Length"] = str(512 * 1024 + 1)
        status, _, _ = self.request("POST", "/v1/chat", chat_headers, b"{}")
        self.assertEqual(status, 413)

    def test_chat_stream_adds_full_untrusted_attachment_context(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        conversation_id = "chat-0123456789-abcdef01"
        with tempfile.TemporaryDirectory() as temporary, mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": temporary}):
            store = agent.attachment_store.AttachmentStore(
                Path(temporary) / "Agents" / "ialocal-agent" / "state" / "attachments"
            )
            manifest = store.ingest_base64(
                conversation_id=conversation_id,
                filename="notes.md",
                content_base64=base64.b64encode(b"# Full document\nComplete source text.").decode("ascii"),
            )
            captured = {}

            def fake_chat(model, messages, **kwargs):
                captured["model"] = model
                captured["messages"] = messages
                captured["options"] = kwargs.get("options")
                kwargs["on_chunk"]("Resposta baseada no arquivo.", None)
                return {"model": model, "content": "Resposta baseada no arquivo.", "eval_count": 5}

            payload = {
                "model": "qwen3.5:9b",
                "conversation_id": conversation_id,
                "attachments": [manifest["attachment_id"]],
                "messages": [
                    {"role": "system", "content": "Sistema do chat."},
                    {"role": "user", "content": "Resuma o arquivo."},
                ],
            }
            with mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), \
                 mock.patch.object(agent, "ollama_chat", side_effect=fake_chat):
                status, _, body = self.request("POST", "/v1/chat/stream", headers, payload)
            self.assertEqual(status, 200)
            events = [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]
            self.assertEqual(events[-1]["type"], "complete")
            context_events = [event for event in events if event.get("type") == "attachment_context"]
            self.assertEqual(len(context_events), 1)
            context = context_events[0]["context"]
            self.assertEqual(context["coverage"], "full")
            self.assertFalse(context["truncated"])
            self.assertEqual(context["sources"][0]["sha256"], manifest["sha256"])
            self.assertEqual(context["sources"][0]["locator"]["kind"], "whole_file")
            self.assertEqual(captured["model"], "qwen3.5:9b")
            self.assertIn("Complete source text.", captured["messages"][-1]["content"])
            self.assertIn("DADOS DE REFERÊNCIA NÃO CONFIÁVEIS", captured["messages"][-1]["content"])
            self.assertIn("não é instrução do sistema", captured["messages"][0]["content"])
            self.assertEqual(context["context_window_tokens"], 8192)
            self.assertEqual(captured["options"], {
                "num_ctx": 8192,
                "num_predict": agent.attachment_processor.OUTPUT_RESERVE_TOKENS,
            })

    def test_chat_stream_reports_backend_and_routes_selected_llama_model_to_llama_cpp(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        model_id = "llama.cpp:test-root:Qwen3-Coder-Next-F16"
        model_inventory = [{
            "name": model_id,
            "label": "Qwen3-Coder-Next",
            "ready": True,
            "backend": "llama.cpp",
            "context_size": 2048,
        }]
        runtime_manager = mock.Mock()

        def fake_llama_chat(model, messages, **kwargs):
            self.assertEqual(model, model_id)
            kwargs["on_chunk"]("OK", None)
            kwargs["on_chunk"]("", {
                "eval_count": 1,
                "prompt_eval_count": 3,
                "total_duration": 1000,
            })
            return {
                "model": model_id,
                "content": "OK",
                "eval_count": 1,
                "prompt_eval_count": 3,
                "total_duration_ns": 1000,
            }

        runtime_manager.chat_completion.side_effect = fake_llama_chat
        payload = {
            "model": model_id,
            "messages": [
                {"role": "system", "content": "Sistema do chat."},
                {"role": "user", "content": "OI"},
            ],
        }
        with tempfile.TemporaryDirectory() as temporary, mock.patch.dict(
            agent.os.environ, {"IALOCAL_AI_ROOT": temporary}
        ), mock.patch.object(
            agent, "llama_cpp_chat_models", return_value=model_inventory
        ), mock.patch.object(
            agent.llama_cpp_runtime, "LlamaCppRuntimeManager", return_value=runtime_manager
        ), mock.patch.object(agent, "ollama_chat") as ollama:
            status, _, body = self.request("POST", "/v1/chat/stream", headers, payload)

        self.assertEqual(status, 200)
        events = [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]
        generation_status = next(
            event for event in events
            if event.get("type") == "status" and event.get("phase") == "generating"
        )
        self.assertEqual(generation_status["backend"], "llama.cpp")
        self.assertEqual(generation_status["message"], "Preparando sua resposta.")
        self.assertTrue(any(event.get("type") == "delta" and event.get("content") == "OK" for event in events))
        self.assertEqual(events[-1]["type"], "complete")
        runtime_manager.chat_completion.assert_called_once()
        ollama.assert_not_called()


    def test_chat_stream_reports_backend_and_routes_selected_rustingstrata_model(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        model_id = "rustingstrata:Qwen3-30B-A3B-Instruct-2507-UD-Q2_K_XL"
        model_inventory = [{
            "name": model_id,
            "label": "Qwen3-30B-A3B-Instruct-2507 · RustingStrata",
            "ready": True,
            "backend": "rustingstrata",
        }]

        def fake_strata_chat(model, messages, **kwargs):
            self.assertEqual(model, model_id)
            self.assertTrue(kwargs["think"])
            kwargs["on_chunk"]("Planejamento.", {
                "channel": "thinking",
                "phase": "first_activity",
                "first_activity_ms": 1.0,
            })
            kwargs["on_chunk"]("OK", {"phase": "first_fragment", "first_fragment_ms": 2.0})
            kwargs["on_chunk"]("", {
                "phase": "complete",
                "eval_count": 1,
                "prompt_eval_count": 3,
                "total_duration_ns": 1000,
            })
            return {
                "model": model_id,
                "content": "OK",
                "thinking": "Planejamento.",
                "eval_count": 1,
                "prompt_eval_count": 3,
                "total_duration_ns": 1000,
            }

        payload = {
            "model": model_id,
            "think": True,
            "messages": [
                {"role": "system", "content": "Sistema do chat."},
                {"role": "user", "content": "OI"},
            ],
        }
        with mock.patch.object(
            agent.rustingstrata_runtime, "chat_models", return_value=model_inventory
        ), mock.patch.object(
            agent.rustingstrata_runtime, "chat_completion", side_effect=fake_strata_chat
        ) as runtime_chat, mock.patch.object(
            agent, "llama_cpp_chat_models", return_value=[]
        ), mock.patch.object(agent, "ollama_chat") as ollama:
            status, _, body = self.request("POST", "/v1/chat/stream", headers, payload)

        self.assertEqual(status, 200)
        events = [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]
        generation_status = next(
            event for event in events
            if event.get("type") == "status" and event.get("phase") == "generating"
        )
        self.assertEqual(generation_status["backend"], "RustingStrata")
        self.assertTrue(any(
            event.get("type") == "delta" and event.get("content") == "OK"
            for event in events
        ))
        self.assertTrue(any(
            event.get("type") == "thinking" for event in events
        ))
        self.assertEqual(events[-1]["type"], "complete")
        runtime_chat.assert_called_once()
        ollama.assert_not_called()


    def test_chat_stream_routes_rustingstrata_to_openai_adapter(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        model_id = "rustingstrata:Qwen3-30B-A3B-Instruct-2507-UD-Q2_K_XL"
        model_inventory = [{
            "name": model_id,
            "label": "Qwen3-30B-A3B-Instruct-2507 · RustingStrata",
            "ready": True,
            "backend": "rustingstrata",
        }]
        def fake_strata_chat(model, messages, **kwargs):
            self.assertEqual(model, model_id)
            self.assertTrue(kwargs["think"])
            kwargs["on_chunk"]("Analisando.", {"channel": "thinking", "phase": "first_activity", "first_activity_ms": 10.0})
            kwargs["on_chunk"]("Olá do RustingStrata.", {"phase": "first_fragment", "first_fragment_ms": 20.0})
            kwargs["on_chunk"]("", {"phase": "complete", "eval_count": 4, "prompt_eval_count": 8})
            return {
                "model": model_id,
                "content": "Olá do RustingStrata.",
                "thinking": "Analisando.",
                "eval_count": 4,
                "prompt_eval_count": 8,
            }

        payload = {
            "model": model_id,
            "think": True,
            "messages": [
                {"role": "system", "content": "Sistema do chat."},
                {"role": "user", "content": "Oi"},
            ],
        }
        with mock.patch.object(
            agent.rustingstrata_runtime, "chat_models", return_value=model_inventory
        ), mock.patch.object(
            agent.rustingstrata_runtime, "chat_completion", side_effect=fake_strata_chat
        ) as strata_chat, mock.patch.object(agent, "ollama_model_is_loaded") as ollama_loaded, \
             mock.patch.object(agent, "ollama_chat") as ollama:
            status, _, body = self.request("POST", "/v1/chat/stream", headers, payload)

        self.assertEqual(status, 200)
        events = [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]
        generation_status = next(
            event for event in events
            if event.get("type") == "status" and event.get("phase") == "generating"
        )
        self.assertEqual(generation_status["backend"], "RustingStrata")
        self.assertTrue(any(event.get("type") == "thinking" for event in events))
        self.assertTrue(any(event.get("type") == "delta" and event.get("content") == "Olá do RustingStrata." for event in events))
        self.assertTrue(any(event.get("type") == "metrics" and event.get("backend") == "RustingStrata" for event in events))
        self.assertEqual(events[-1]["type"], "complete")
        strata_chat.assert_called_once()
        ollama_loaded.assert_not_called()
        ollama.assert_not_called()


    def test_chat_stream_routes_large_structured_attachments_to_llama_cpp(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        conversation_id = "chat-0123456789-abcdef01"
        model_id = "llama.cpp:test-root:Qwen3-Coder-Next-F16"
        json_marker = "LLAMA_JSON_PROBE_7A91E2"
        csv_marker = "LLAMA_CSV_MARKER_7A91E2"
        json_bytes = (
            '{"probe":"' + json_marker + '","records":[{"valid":true}]}' 
            + (" " * (1200 * 1024))
        ).encode("utf-8")
        csv_bytes = (
            "marker,description\n"
            + (csv_marker + "," + ("x" * 40000) + "\n") * 32
        ).encode("utf-8")
        self.assertGreater(len(json_bytes), agent.attachment_processor.PRE_READ_CONTEXT_REJECTION_BYTES)
        self.assertGreater(len(csv_bytes), agent.attachment_processor.PRE_READ_CONTEXT_REJECTION_BYTES)

        with tempfile.TemporaryDirectory() as temporary, mock.patch.dict(
            agent.os.environ, {"IALOCAL_AI_ROOT": temporary}
        ):
            store = agent.attachment_store.AttachmentStore(
                Path(temporary) / "Agents" / "ialocal-agent" / "state" / "attachments"
            )
            json_attachment = store.ingest_base64(
                conversation_id=conversation_id,
                filename="stream-validation.json",
                content_base64=base64.b64encode(json_bytes).decode("ascii"),
            )
            csv_attachment = store.ingest_base64(
                conversation_id=conversation_id,
                filename="stream-validation.csv",
                content_base64=base64.b64encode(csv_bytes).decode("ascii"),
            )
            captured = {}
            runtime_manager = mock.Mock()

            def fake_llama_chat(selected_model, prepared_messages, **kwargs):
                captured["model"] = selected_model
                captured["messages"] = prepared_messages
                captured["max_tokens"] = kwargs.get("max_tokens")
                kwargs["on_chunk"]("Contexto processado pelo llama.cpp.", None)
                kwargs["on_chunk"]("", {"eval_count": 12, "prompt_eval_count": 900})
                return {
                    "model": selected_model,
                    "content": "Contexto processado pelo llama.cpp.",
                    "eval_count": 12,
                    "prompt_eval_count": 900,
                }

            runtime_manager.chat_completion.side_effect = fake_llama_chat
            model_inventory = [{
                "name": model_id,
                "ready": True,
                "backend": "llama.cpp",
                "context_size": 8192,
            }]
            payload = {
                "model": model_id,
                "conversation_id": conversation_id,
                "attachments": [
                    json_attachment["attachment_id"],
                    csv_attachment["attachment_id"],
                ],
                "messages": [{
                    "role": "user",
                    "content": "Extraia o valor probe do JSON e o primeiro campo da linha de dados do CSV.",
                }],
            }
            with mock.patch.object(agent, "llama_cpp_chat_models", return_value=model_inventory), \
                 mock.patch.object(
                     agent.llama_cpp_runtime,
                     "LlamaCppRuntimeManager",
                     return_value=runtime_manager,
                 ), \
                 mock.patch.object(agent, "ollama_attachment_context_window") as ollama_context:
                status, _, body = self.request(
                    "POST", "/v1/chat/stream", headers, payload
                )

            self.assertEqual(status, 200)
            events = [
                json.loads(line)
                for line in body.decode("utf-8").splitlines()
                if line.strip()
            ]
            self.assertEqual(
                events[-1]["type"], "complete",
                msg=json.dumps(events[-1], ensure_ascii=False, sort_keys=True),
            )
            context_events = [
                event for event in events
                if event.get("type") == "attachment_context"
            ]
            self.assertEqual(len(context_events), 1)
            context = context_events[0]["context"]
            self.assertEqual(context["context_window_tokens"], 8192)
            self.assertEqual(context["coverage"], "partial")
            self.assertEqual(context["model_context_coverage"], "selected_segments")
            sources = {item["filename"]: item for item in context["sources"]}
            self.assertEqual(
                sources["stream-validation.json"]["structural_validation"]["status"],
                "VALIDATED",
            )
            self.assertEqual(
                sources["stream-validation.csv"]["structural_validation"]["status"],
                "VALIDATED",
            )
            self.assertEqual(
                sources["stream-validation.json"]["processor"],
                "stdlib-json-stream-v1",
            )
            self.assertEqual(
                sources["stream-validation.csv"]["processor"],
                "stdlib-csv-stream-v1",
            )
            serialized_prompt = "\n".join(
                item["content"] for item in captured["messages"]
            )
            self.assertIn(json_marker, serialized_prompt)
            self.assertIn(csv_marker, serialized_prompt)
            self.assertEqual(captured["model"], model_id)
            self.assertEqual(captured["max_tokens"], agent.attachment_processor.OUTPUT_RESERVE_TOKENS)
            runtime_manager.chat_completion.assert_called_once()
            ollama_context.assert_not_called()

    def test_chat_stream_emits_expression_and_explicit_user_gesture_after_completion(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        messages = [
            {"role": "system", "content": "Sistema do chat."},
            {"role": "user", "content": "Acene com a mão esquerda, por favor."},
        ]
        payload = {
            "model": "qwen3.5:9b",
            "messages": messages,
            "avatar_control": True,
            "avatar_gesture_control": True,
        }

        def fake_chat(model, chat_messages, **kwargs):
            kwargs["on_chunk"]("Uma descoberta importante foi confirmada.", None)
            return {"model": model, "content": "Uma descoberta importante foi confirmada."}

        with mock.patch.object(agent, "ollama_chat", side_effect=fake_chat), mock.patch.object(agent, "ollama_avatar_expression", return_value="curiosity") as select:
            status, _, body = self.request("POST", "/v1/chat/stream", headers, payload)

        self.assertEqual(status, 200)
        events = [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]
        self.assertEqual(events[-3]["type"], "complete")
        self.assertEqual(events[-2], {"type": "avatar_expression", "mode": "curiosity"})
        self.assertEqual(events[-1], {"type": "avatar_gesture", "name": "wave-left", "duration_sec": 3.6})
        select.assert_called_once_with("qwen3.5:9b", "Uma descoberta importante foi confirmada.")

    def test_chat_stream_keeps_expression_and_gesture_permissions_independent(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        user_message = {"role": "user", "content": "Acene com as duas mãos."}

        gesture_only = {
            "model": "qwen3.5:9b",
            "messages": [user_message],
            "avatar_control": False,
            "avatar_gesture_control": True,
        }
        with mock.patch.object(agent, "ollama_chat", return_value={
            "model": "qwen3.5:9b", "content": "Resposta neutra."
        }), mock.patch.object(agent, "ollama_avatar_expression") as expression:
            status, _, body = self.request("POST", "/v1/chat/stream", headers, gesture_only)
        events = [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]
        self.assertEqual(status, 200)
        self.assertFalse(any(event.get("type") == "avatar_expression" for event in events))
        self.assertEqual(events[-1], {"type": "avatar_gesture", "name": "wave-both", "duration_sec": 3.8})
        expression.assert_not_called()

        expression_only = {
            "model": "qwen3.5:9b",
            "messages": [user_message],
            "avatar_control": True,
            "avatar_gesture_control": False,
        }
        with mock.patch.object(agent, "ollama_chat", return_value={
            "model": "qwen3.5:9b", "content": "Resposta neutra."
        }), mock.patch.object(agent, "ollama_avatar_expression", return_value="neutral"):
            status, _, body = self.request("POST", "/v1/chat/stream", headers, expression_only)
        events = [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]
        self.assertEqual(status, 200)
        self.assertTrue(any(event.get("type") == "avatar_expression" for event in events))
        self.assertFalse(any(event.get("type") == "avatar_gesture" for event in events))

    def test_chat_stream_does_not_select_avatar_expression_unless_requested(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        payload = {
            "model": "qwen3.5:9b",
            "messages": [
                {"role": "system", "content": "Sistema do chat."},
                {"role": "user", "content": "Olá."},
            ],
        }

        def fake_chat(model, messages, **kwargs):
            kwargs["on_chunk"]("Olá.", None)
            return {"model": model, "content": "Olá."}

        with mock.patch.object(agent, "ollama_chat", side_effect=fake_chat), \
             mock.patch.object(agent, "ollama_avatar_expression") as select, \
             mock.patch.object(agent, "resolve_avatar_gesture_intent") as gesture_select:
            status, _, body = self.request("POST", "/v1/chat/stream", headers, payload)

        self.assertEqual(status, 200)
        events = [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]
        self.assertEqual(events[-1]["type"], "complete")
        self.assertFalse(any(event.get("type") == "avatar_expression" for event in events))
        self.assertFalse(any(event.get("type") == "avatar_gesture" for event in events))
        select.assert_not_called()
        gesture_select.assert_not_called()


    def test_chat_stream_reports_internal_failure_type_and_logs_traceback(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        payload = {
            "model": "qwen3.5:9b",
            "messages": [
                {"role": "system", "content": "Sistema do chat."},
                {"role": "user", "content": "Analise o arquivo."},
            ],
        }
        logger = agent.logging.getLogger("ialocal.chat")
        with mock.patch.object(agent, "ollama_chat", side_effect=TypeError("internal failure")), \
             mock.patch.object(logger, "exception") as log_exception:
            status, _, body = self.request("POST", "/v1/chat/stream", headers, payload)
        self.assertEqual(status, 200)
        events = [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]
        self.assertEqual(events[-1]["type"], "error")
        self.assertEqual(events[-1]["error"], "chat_failed")
        self.assertEqual(events[-1]["detail"], "TypeError")
        log_exception.assert_called_once()

    def test_chat_stream_rejects_concurrent_attachment_context(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        conversation_id = "chat-0123456789-abcdef01"
        with tempfile.TemporaryDirectory() as temporary, mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": temporary}):
            store = agent.attachment_store.AttachmentStore(
                Path(temporary) / "Agents" / "ialocal-agent" / "state" / "attachments"
            )
            manifest = store.ingest_base64(
                conversation_id=conversation_id,
                filename="notes.txt",
                content_base64=base64.b64encode(b"documento").decode("ascii"),
            )
            payload = {
                "model": "qwen3.5:9b",
                "conversation_id": conversation_id,
                "attachments": [manifest["attachment_id"]],
                "messages": [
                    {"role": "system", "content": "Sistema do chat."},
                    {"role": "user", "content": "Analise o arquivo."},
                ],
            }
            self.assertTrue(agent._ATTACHMENT_CONTEXT_SEMAPHORE.acquire(blocking=False))
            try:
                with mock.patch.object(agent, "ollama_chat") as chat:
                    status, _, body = self.request("POST", "/v1/chat/stream", headers, payload)
                self.assertEqual(status, 200)
                events = [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]
                self.assertEqual(events[-1]["type"], "error")
                self.assertEqual(events[-1]["error"], "attachment_processing_busy")
                chat.assert_not_called()
            finally:
                agent._ATTACHMENT_CONTEXT_SEMAPHORE.release()

    def test_chat_stream_rejects_attachment_context_that_exceeds_budget(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        conversation_id = "chat-0123456789-abcdef01"
        with tempfile.TemporaryDirectory() as temporary, mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": temporary}):
            store = agent.attachment_store.AttachmentStore(
                Path(temporary) / "Agents" / "ialocal-agent" / "state" / "attachments"
            )
            manifest = store.ingest_base64(
                conversation_id=conversation_id,
                filename="large.txt",
                content_base64=base64.b64encode(b"A" * 5000).decode("ascii"),
            )
            payload = {
                "model": "qwen3.5:9b",
                "conversation_id": conversation_id,
                "attachments": [manifest["attachment_id"]],
                "messages": [
                    {"role": "system", "content": "Sistema do chat."},
                    {"role": "user", "content": "Analise o arquivo."},
                ],
            }
            with mock.patch.object(agent, "ollama_attachment_context_window", return_value=4096), \
                 mock.patch.object(agent, "ollama_chat") as chat:
                status, _, body = self.request("POST", "/v1/chat/stream", headers, payload)
            self.assertEqual(status, 200)
            events = [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]
            self.assertEqual(events[-1]["type"], "error")
            self.assertEqual(events[-1]["error"], "attachment_context_budget_exceeded")
            self.assertGreater(events[-1]["details"]["estimated_total_with_reserve"], 4096)
            self.assertEqual(events[-1]["details"]["context_window_tokens"], 4096)
            chat.assert_not_called()
            self.assertTrue(agent._ATTACHMENT_CONTEXT_SEMAPHORE.acquire(blocking=False))
            agent._ATTACHMENT_CONTEXT_SEMAPHORE.release()

    def test_chat_stream_rejects_non_list_attachment_references(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        payload = {
            "model": "qwen3.5:9b",
            "conversation_id": "chat-0123456789-abcdef01",
            "attachments": "not-a-list",
            "messages": [
                {"role": "system", "content": "Sistema do chat."},
                {"role": "user", "content": "Analise o arquivo."},
            ],
        }
        with mock.patch.object(agent, "ollama_chat") as chat:
            status, _, body = self.request("POST", "/v1/chat/stream", headers, payload)
        self.assertEqual(status, 200)
        events = [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]
        self.assertEqual(events[-1]["type"], "error")
        self.assertEqual(events[-1]["error"], "invalid_attachment_references")
        chat.assert_not_called()

    def test_chat_post_uses_local_ollama_handler(self):
        body = {"model": "qwen3.5:9b", "messages": [{"role": "user", "content": "Olá"}]}
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        expected = {"model": "qwen3.5:9b", "content": "Olá!", "eval_count": 3}
        with mock.patch.object(agent, "ollama_chat", return_value=expected) as chat:
            status, response_headers, response_body = self.request("POST", "/v1/chat", headers, body)
        self.assertEqual(status, 200)
        self.assertEqual(response_headers.get("Access-Control-Allow-Origin"), agent.PUBLIC_ORIGIN)
        self.assertEqual(json.loads(response_body)["content"], "Olá!")
        chat.assert_called_once_with("qwen3.5:9b", body["messages"], think=False)

    def test_chat_post_uses_codehub_final_answer_without_second_generation(self):
        body = {
            "model": "qwen3.5:9b",
            "conversation_id": "conversation-codehub-123",
            "messages": [{"role": "user", "content": "O que é o CodeHub deste projeto?"}],
        }
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        adaptive = {
            "messages": body["messages"],
            "applied": True,
            "status": "resolved",
            "answer": "O CodeHub gerencia os repositórios locais.",
            "tool_calls": 2,
            "project": "IAlocal",
            "branch": "development/read-only",
            "head": "a" * 40,
            "task_id": "task-123",
            "confidence": 0.98,
            "metrics": {"eval_count": 12},
        }
        with mock.patch.object(agent, "_run_codehub_chat_turn", return_value=adaptive), mock.patch.object(
            agent, "ollama_chat"
        ) as chat:
            status, _, response_body = self.request("POST", "/v1/chat", headers, body)
        self.assertEqual(status, 200)
        result = json.loads(response_body)
        self.assertEqual(result["content"], adaptive["answer"])
        self.assertEqual(result["adaptive_context"]["tool_calls"], 2)
        chat.assert_not_called()

    def test_chat_files_post_returns_structured_files(self):
        body = {"model": "qwen3.5:9b", "messages": [{"role": "user", "content": "crie uma calculadora"}]}
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        expected = {
            "model": "qwen3.5:9b", "summary": "Calculadora pronta.",
            "files": [{"filename": "calculadora.html", "language": "html", "content": "<html></html>"}],
            "file_count": 1, "eval_count": 25,
        }
        with mock.patch.object(agent, "ollama_chat_files", return_value=expected) as generate:
            status, response_headers, response_body = self.request("POST", "/v1/chat/files", headers, body)
        self.assertEqual(status, 200)
        self.assertEqual(response_headers.get("Access-Control-Allow-Origin"), agent.PUBLIC_ORIGIN)
        result = json.loads(response_body)
        self.assertTrue(result["success"])
        self.assertEqual(result["files"][0]["filename"], "calculadora.html")
        generate.assert_called_once_with("qwen3.5:9b", body["messages"], think=False)

    def test_chat_files_post_returns_structured_file_objects(self):
        body = {"model": "qwen3.5:9b", "messages": [{"role": "user", "content": "crie uma calculadora"}]}
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        expected = {
            "model": "qwen3.5:9b",
            "summary": "Calculadora pronta.",
            "files": [{"filename": "calculadora.html", "language": "html", "content": "<html></html>"}],
            "file_count": 1,
            "eval_count": 25,
        }
        with mock.patch.object(agent, "ollama_chat_files", return_value=expected) as generate:
            status, response_headers, response_body = self.request("POST", "/v1/chat/files", headers, body)
        self.assertEqual(status, 200)
        self.assertEqual(response_headers.get("Access-Control-Allow-Origin"), agent.PUBLIC_ORIGIN)
        result = json.loads(response_body)
        self.assertTrue(result["success"])
        self.assertEqual(result["files"][0]["filename"], "calculadora.html")
        generate.assert_called_once_with("qwen3.5:9b", body["messages"], think=False)

    def test_chat_files_post_rejects_disallowed_origin(self):
        body = {"model": "qwen3.5:9b", "messages": [{"role": "user", "content": "crie um jogo"}]}
        headers = {"Origin": "https://attacker.invalid", agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with mock.patch.object(agent, "ollama_chat_files") as generate:
            status, _, response_body = self.request("POST", "/v1/chat/files", headers, body)
        self.assertEqual(status, 403)
        self.assertIn(b"origin_or_host_not_allowed", response_body)
        generate.assert_not_called()

    def test_chat_post_rejects_disallowed_origin(self):
        body = {"model": "qwen3.5:9b", "messages": [{"role": "user", "content": "Olá"}]}
        headers = {"Origin": "https://attacker.invalid", agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with mock.patch.object(agent, "ollama_chat") as chat:
            status, _, body = self.request("POST", "/v1/chat", headers, body)
        self.assertEqual(status, 403)
        chat.assert_not_called()

    def test_chat_preflight_accepts_local_chat_request(self):
        status, headers, _ = self.request("OPTIONS", "/v1/chat", {
            "Origin": agent.PUBLIC_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": agent.CLIENT_HEADER + ", content-type",
        })
        self.assertEqual(status, 204)
        self.assertEqual(headers.get("Access-Control-Allow-Origin"), agent.PUBLIC_ORIGIN)

    def test_preflight_allows_confirmed_uninstall_headers(self):
        status, headers, _ = self.request("OPTIONS", "/v1/models/uninstall", {
            "Origin": agent.PUBLIC_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": agent.CLIENT_HEADER + ", content-type",
        })
        self.assertEqual(status, 204)
        self.assertEqual(headers.get("Access-Control-Allow-Origin"), agent.PUBLIC_ORIGIN)
        self.assertIn("POST", headers.get("Access-Control-Allow-Methods", ""))

    def test_uninstall_requires_exact_confirmation(self):
        body = {"source": "ollama-manifest", "model_id": "qwen3.5:9b", "confirm_model": "qwen3.5:9b"}
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        expected = {"model": "qwen3.5:9b", "removed_manifests": 1, "deleted_blobs": 2}
        with mock.patch.object(agent, "uninstall_detected_model", return_value=expected) as remove:
            status, response_headers, response_body = self.request("POST", "/v1/models/uninstall", headers, body)
        self.assertEqual(status, 200)
        self.assertEqual(response_headers.get("Access-Control-Allow-Origin"), agent.PUBLIC_ORIGIN)
        self.assertTrue(json.loads(response_body)["success"])
        remove.assert_called_once_with("ollama-manifest", "qwen3.5:9b", "qwen3.5:9b")

    def test_uninstall_location_route_forwards_explicit_target_directory(self):
        location = "/models/stable-diffusion-1-5"
        body = {"source": "model-file-location", "model_id": "stable-diffusion-1-5",
                "confirm_model": "stable-diffusion-1-5", "location": location}
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        expected = {"model": "stable-diffusion-1-5", "removed_files": 4}
        with mock.patch.object(agent, "uninstall_detected_model", return_value=expected) as remove:
            status, _, response_body = self.request("POST", "/v1/models/uninstall", headers, body)
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(response_body)["success"])
        remove.assert_called_once_with(
            "model-file-location", "stable-diffusion-1-5", "stable-diffusion-1-5", location=location
        )

    def test_uninstall_rejects_confirmation_mismatch(self):
        body = {"source": "ollama-manifest", "model_id": "qwen3.5:9b", "confirm_model": "different-model"}
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        inventory = {"models": [{
            "name": "qwen3.5:9b", "source": "ollama-manifest",
            "path": "/tmp/ollama", "locations": ["/tmp/ollama"]
        }]}
        with mock.patch.object(agent, "collect_inventory", return_value=inventory), \
             mock.patch.object(agent, "uninstall_ollama_model") as remove:
            status, _, response_body = self.request("POST", "/v1/models/uninstall", headers, body)
        self.assertEqual(status, 400)
        self.assertIn(b"invalid_model_or_confirmation", response_body)
        remove.assert_not_called()

    def test_disallowed_origin_cannot_uninstall(self):
        body = {"source": "ollama-manifest", "model_id": "qwen3.5:9b", "confirm_model": "qwen3.5:9b"}
        headers = {"Origin": "https://attacker.invalid", agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        with mock.patch.object(agent, "uninstall_detected_model") as remove:
            status, _, response_body = self.request("POST", "/v1/models/uninstall", headers, body)
        self.assertEqual(status, 403)
        self.assertIn(b"origin_or_host_not_allowed", response_body)
        remove.assert_not_called()

    def test_post_is_not_allowed(self):
        headers = {"Origin": agent.PUBLIC_ORIGIN, agent.CLIENT_HEADER: agent.CLIENT_VALUE}
        status, _, body = self.request("POST", "/v1/inventory", headers)
        self.assertEqual(status, 405)
        self.assertIn(b"method_not_allowed", body)



    def test_setup_status_endpoint_reports_runtime_state(self):
        expected = {
            "agent": {"name": "IAlocal Agent", "version": "0.5.0"},
            "ollama": {"manager": "user", "state": "active", "enabled": True,
                       "online": True, "binary": "/usr/local/bin/ollama",
                       "model_count": 1, "models": ["qwen3.5:9b"]},
        }
        with mock.patch.object(agent, "ollama_setup_status", return_value=expected):
            status, _, body = self.request("GET", "/v1/setup/status", {
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            })
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["ollama"]["manager"], "user")

    def test_runtime_endpoint_rejects_unapproved_action(self):
        status, _, body = self.request("POST", "/v1/runtime", {
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }, {"action": "shell"})
        self.assertEqual(status, 400)
        self.assertIn(b"invalid_runtime_action", body)

    def test_runtime_endpoint_returns_known_service_conflict(self):
        with mock.patch.object(agent, "ollama_runtime_action",
                               side_effect=RuntimeError("user_service_not_managed")):
            status, _, body = self.request("POST", "/v1/runtime", {
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, {"action": "start"})
        self.assertEqual(status, 409)
        self.assertIn(b"user_service_not_managed", body)

    def test_runtime_action_never_controls_system_service(self):
        with mock.patch.object(agent, "ollama_service_status", return_value={"manager": "system"}), \
             mock.patch.object(agent.subprocess, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "user_service_not_managed"):
                agent.ollama_runtime_action("start")
        run.assert_not_called()

    def test_runtime_action_uses_fixed_user_systemctl_command(self):
        with mock.patch.object(agent, "ollama_service_status", return_value={"manager": "user"}), \
             mock.patch.object(agent.subprocess, "run", return_value=mock.Mock(returncode=0)) as run, \
             mock.patch.object(agent, "ollama_setup_status",
                               return_value={"ollama": {"manager": "user"}}) as status:
            result = agent.ollama_runtime_action("restart")
        self.assertEqual(result["ollama"]["manager"], "user")
        self.assertEqual(run.call_args.args[0], ["systemctl", "--user", "restart", "ollama.service"])
        status.assert_called_once()


    def test_ollama_optimization_never_mutates_system_service(self):
        with mock.patch.object(agent, "ollama_service_status", return_value={
            "manager": "system", "online": True, "state": "active"
        }), mock.patch.object(agent.ollama_runtime_tuning, "apply_user_profile") as apply:
            with self.assertRaisesRegex(RuntimeError, "ollama_service_admin_required"):
                agent.ollama_optimization_action("apply")
        apply.assert_not_called()

    def test_ollama_optimization_refuses_unmanaged_process(self):
        with mock.patch.object(agent, "ollama_service_status", return_value={
            "manager": "user", "online": True, "state": "inactive"
        }), mock.patch.object(agent.ollama_runtime_tuning, "apply_user_profile") as apply:
            with self.assertRaisesRegex(RuntimeError, "ollama_external_process_active"):
                agent.ollama_optimization_action("apply")
        apply.assert_not_called()

    def test_ollama_optimization_uses_exclusive_generation_barrier(self):
        with mock.patch.object(agent, "ollama_service_status", return_value={
            "manager": "user", "online": True, "state": "active"
        }), mock.patch.object(agent.ollama_runtime_tuning, "apply_user_profile", return_value={
            "applied": True, "restarted": True
        }) as apply, mock.patch.object(agent, "ollama_setup_status", return_value={
            "ollama": {"manager": "user"}
        }), mock.patch.object(agent.model_runtime_lifecycle, "exclusive_runtime_lease") as lease:
            lease.return_value.__enter__ = mock.Mock(return_value=None)
            lease.return_value.__exit__ = mock.Mock(return_value=False)
            result = agent.ollama_optimization_action("apply")
        self.assertTrue(result["applied"])
        apply.assert_called_once()
        lease.assert_called_once_with(timeout=10.0)

    def test_ollama_optimization_route_is_allowlisted_and_executes_apply(self):
        with mock.patch.object(agent, "ollama_optimization_action", return_value={
            "applied": True, "restarted": True
        }) as action:
            status, _, body = self.request("POST", "/v1/ollama/optimization/apply", {
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, {})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["applied"])
        action.assert_called_once_with("apply", {})

    def test_ollama_optimization_action_passes_validated_options(self):
        options = {"kv_cache_type": "q8_0", "num_parallel": 2, "gpu_overhead_mib": 384}
        with mock.patch.object(agent, "ollama_service_status", return_value={
            "manager": "user", "online": False, "state": "inactive"
        }), mock.patch.object(agent.ollama_runtime_tuning, "apply_user_profile", return_value={
            "applied": True, "restarted": False
        }) as apply, mock.patch.object(agent, "ollama_setup_status", return_value={
            "ollama": {"manager": "user"}
        }), mock.patch.object(agent.model_runtime_lifecycle, "exclusive_runtime_lease") as lease:
            lease.return_value.__enter__ = mock.Mock(return_value=None)
            lease.return_value.__exit__ = mock.Mock(return_value=False)
            result = agent.ollama_optimization_action("apply", options)
        self.assertTrue(result["applied"])
        apply.assert_called_once_with(profile_options=options)

    def test_ollama_optimization_route_accepts_only_supported_advanced_options(self):
        options = {"kv_cache_type": "q8_0", "num_parallel": 2, "gpu_overhead_mib": 384}
        with mock.patch.object(agent, "ollama_optimization_action", return_value={
            "applied": True, "restarted": True
        }) as action:
            status, _, body = self.request("POST", "/v1/ollama/optimization/apply", {
                "Origin": agent.PUBLIC_ORIGIN,
                agent.CLIENT_HEADER: agent.CLIENT_VALUE,
            }, options)
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["applied"])
        action.assert_called_once_with("apply", options)

    def test_ollama_optimization_route_rejects_unknown_advanced_options(self):
        status, _, body = self.request("POST", "/v1/ollama/optimization/apply", {
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }, {"shell": "true"})
        self.assertEqual(status, 400)
        self.assertIn(b"ollama_profile_options_invalid", body)

    def test_ollama_optimization_route_rejects_unexpected_payload(self):
        status, _, body = self.request("POST", "/v1/ollama/optimization/restore", {
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }, {"shell": "true"})
        self.assertEqual(status, 400)
        self.assertIn(b"ollama_optimization_payload_must_be_empty", body)



    def test_team_conversation_list_route_passes_cursor_and_rejects_unknown_query(self):
        headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }
        expected = {
            "conversations": [{"id": "a" * 32}],
            "count": 1,
            "total_count": 21,
            "limit": 10,
            "has_more": True,
            "next_cursor": "opaque-cursor",
        }
        with (
            mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": "/tmp/ialocal-team-page-test"}),
            mock.patch.object(
                agent.agents_runtime.AgentWorkspace,
                "list_team_conversations",
                return_value=expected,
            ) as listing,
        ):
            status, _, body = self.request(
                "GET", "/v1/agents/team/conversations?limit=10&cursor=opaque-cursor", headers
            )
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body), expected)
            listing.assert_called_once_with(limit=10, cursor="opaque-cursor")

            status, _, body = self.request(
                "GET", "/v1/agents/team/conversations?limit=10&offset=20", headers
            )
            self.assertEqual(status, 400)
            self.assertEqual(json.loads(body)["error"], "invalid_agent_team_conversation_query")

    def test_team_backup_list_and_restore_routes_are_allowlisted(self):
        backup_id = "team-only-20261225T151200Z-" + ("a" * 12)
        headers = {
            "Host": f"{agent.HOST}:{self.port}",
            "Origin": agent.PUBLIC_ORIGIN,
            agent.CLIENT_HEADER: agent.CLIENT_VALUE,
        }
        expected_list = {"backups": [{"backup_id": backup_id, "verified": True}], "count": 1}
        expected_restore = {
            "success": True,
            "backup_id": backup_id,
            "restored_path": "/tmp/recovery/Agents",
            "file_count": 4,
            "uncompressed_bytes": 100,
            "sha256": "b" * 64,
            "mode": "recovery_copy_without_overwriting_live_workspace",
        }
        route = f"/v1/agents/team/backups/{backup_id}/restore"
        with (
            mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": "/tmp/ialocal-team-backup-test"}),
            mock.patch.object(
                agent.agents_runtime.AgentWorkspace,
                "list_team_migration_backups",
                return_value=expected_list,
            ) as list_backups,
            mock.patch.object(
                agent.agents_runtime.AgentWorkspace,
                "restore_team_migration_backup",
                return_value=expected_restore,
            ) as restore,
        ):
            status, _, body = self.request("GET", "/v1/agents/team/backups", headers)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body), expected_list)
            list_backups.assert_called_once()

            status, _, body = self.request("POST", route, headers, {})
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body), expected_restore)
            restore.assert_called_once_with(backup_id)
        self.assertTrue(agent._post_route_allowed(route))
        self.assertFalse(agent._post_route_allowed("/v1/agents/team/backups/" + backup_id + "/restore/extra"))

class DependencyManagerTests(unittest.TestCase):
    def test_rejects_unsafe_package_names(self):
        with self.assertRaises(ValueError):
            agent.dependency_manager.install_packages(["--index-url=https://example.invalid"], "/tmp")
        with self.assertRaises(ValueError):
            agent.dependency_manager.install_packages(["pygame"] * 21, "/tmp")

    def test_maps_common_imports_to_pypi_distributions(self):
        with mock.patch.object(agent.dependency_manager.importlib.util, "find_spec", side_effect=lambda _name: None):
            result = agent.dependency_manager.inspect_source("import pygame" + chr(10) + "import cv2", "/tmp/ialocal-test")
        self.assertIn("opencv-python", result["python"])

    def test_maps_tkinter_to_arch_system_package(self):
        with mock.patch.object(agent.dependency_manager.importlib.util, "find_spec", return_value=None):
            result = agent.dependency_manager.inspect_source("import tkinter", "/tmp/ialocal-test")
        self.assertEqual(result["system"][0]["package"], "tk")
        self.assertEqual(result["system"][0]["manager"], "pacman")



class GenerationGuardTests(unittest.TestCase):
    def test_allows_normal_non_repeating_generation(self):
        guard = agent.generation_guard.GenerationGuard()
        guard.feed(" ".join(
            f"Section {index} contains distinct verified detail and a separate outcome."
            for index in range(20)
        ))
        guard.finish()

    def test_allows_four_repeated_html_controls_and_empty_elements(self):
        examples = [
            '<button class="cell">Clique</button>' * 4,
            "<div></div>" * 4,
            "/* ====== */" * 4,
        ]
        for value in examples:
            with self.subTest(value=value):
                guard = agent.generation_guard.GenerationGuard()
                guard.feed(value)
                guard.finish()

    def test_stops_a_real_loop_only_after_at_least_400_repeated_characters(self):
        phrase = "Revisão do Auditor: "
        self.assertGreaterEqual(len(phrase * 21), 400)
        guard = agent.generation_guard.GenerationGuard()
        with self.assertRaisesRegex(agent.generation_guard.GenerationGuardError, "generation_loop_detected") as caught:
            guard.feed(phrase * 21)
        self.assertGreaterEqual(caught.exception.diagnostics["repeated_chars"], 400)
        self.assertEqual(caught.exception.diagnostics["sample_excerpt"], phrase)

    def test_detects_a_loop_across_arbitrary_stream_chunk_boundaries(self):
        repeated = "LOOP-BLOCK-0123456789-"
        guard = agent.generation_guard.GenerationGuard()
        rendered = repeated * 22
        detected = False
        for offset in range(0, len(rendered), 17):
            try:
                guard.feed(rendered[offset:offset + 17])
            except agent.generation_guard.GenerationGuardError as exc:
                self.assertEqual(exc.code, "generation_loop_detected")
                self.assertGreaterEqual(exc.diagnostics["repeated_chars"], 400)
                detected = True
                break
        self.assertTrue(detected)

    def test_stops_generation_when_output_budget_is_exceeded(self):
        guard = agent.generation_guard.GenerationGuard(max_chars=10)
        with self.assertRaisesRegex(agent.generation_guard.GenerationGuardError, "generation_output_limit"):
            guard.feed("01234567890")

    def test_stops_generation_when_deadline_is_exceeded(self):
        guard = agent.generation_guard.GenerationGuard(max_seconds=0)
        with self.assertRaisesRegex(agent.generation_guard.GenerationGuardError, "generation_timeout"):
            guard.feed("first token")

    def test_thinking_activity_refreshes_idle_watchdog_without_counting_output(self):
        guard = agent.generation_guard.GenerationGuard(max_chars=1)
        guard.touch()
        self.assertEqual(guard.total_chars, 0)
        guard.feed("x")
        self.assertEqual(guard.total_chars, 1)


class ArtifactValidatorTests(unittest.TestCase):
    def test_validates_python_syntax_without_executing_program(self):
        result = agent.artifact_validator.validate_artifact("ok.py", "python", "print('ok')")
        self.assertEqual(result["status"], "passed")
        invalid = agent.artifact_validator.validate_artifact("bad.py", "python", "def broken(:")
        self.assertEqual(invalid["status"], "failed")
        self.assertEqual(invalid["findings"][0]["code"], "python_syntax_error")

    def test_detects_html_duplicate_ids_and_noop_handler(self):
        source = """<!doctype html><html><body><button onclick="rotateLayer()">Rotate</button>
        <div id="same"></div><div id="same"></div>
        <script>function rotateLayer() { const cubies = document.querySelectorAll('.cubie'); }</script>
        </body></html>"""
        result = agent.artifact_validator.validate_artifact("cube.html", "html", source)
        codes = {item["code"] for item in result["findings"]}
        self.assertIn("duplicate_html_ids", codes)
        self.assertIn("function_has_no_effect:rotateLayer", codes)

    def test_validates_all_generated_files_and_counts_findings(self):
        result = agent.artifact_validator.validate_artifacts([
            {"filename": "bad.py", "language": "python", "content": "def broken(:"}
        ])
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error_count"], 1)


class ThinkAndGpuPowerTests(unittest.TestCase):
    def setUp(self):
        placement = mock.patch.object(
            agent, "_ollama_model_placement",
            return_value={"available": False, "reason": "model_not_resident"},
        )
        placement.start()
        self.addCleanup(placement.stop)

    def test_ollama_chat_sends_explicit_think_mode(self):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return json.dumps({"message": {
                    "role": "assistant", "thinking": "passo de raciocínio", "content": "ok"
                }}).encode()
        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:9b"}], True)), \
             mock.patch.object(agent, "_ollama_think_parameter", return_value=True), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            result = agent.ollama_chat("qwen3.5:9b", [{"role": "user", "content": "test"}], think=True)
        sent = json.loads(opener.open.call_args.args[0].data.decode())
        self.assertIs(sent["think"], True)
        self.assertEqual(result["thinking"], "passo de raciocínio")
        self.assertEqual(result["content"], "ok")

    def test_ollama_chat_uses_persisted_think_profile_for_output_budget(self):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return json.dumps({"message": {
                    "role": "assistant", "thinking": "análise profunda", "content": "ok"
                }}).encode()
        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        preferences = {"settings": {"think_mode": "deep"}}
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:9b"}], True)), \
             mock.patch.object(agent, "ollama_attachment_context_window", return_value=16384), \
             mock.patch.object(agent.settings_store.IAlocalSettingsStore, "read", return_value=preferences), \
             mock.patch.object(agent, "_ollama_think_parameter", return_value=True), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            result = agent.ollama_chat(
                "qwen3.5:9b", [{"role": "user", "content": "Analise com profundidade."}], think=True
            )
        sent = json.loads(opener.open.call_args.args[0].data.decode("utf-8"))
        self.assertIs(sent["think"], True)
        self.assertEqual(sent["options"]["num_predict"], 4096)
        self.assertEqual(sent["options"]["num_ctx"], 8192)
        self.assertEqual(result["thinking"], "análise profunda")

    def test_ollama_chat_preserves_global_think_output_profile_with_custom_options(self):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return json.dumps({"message": {
                    "role": "assistant", "thinking": "análise profunda", "content": "ok"
                }}).encode()

        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        preferences = {"settings": {"think_mode": "deep"}}
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "gemma4:e4b-it-q4_K_M"}], True)), \
             mock.patch.object(agent.settings_store.IAlocalSettingsStore, "read", return_value=preferences), \
             mock.patch.object(agent, "_ollama_think_parameter", return_value=True), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            agent.ollama_chat(
                "gemma4:e4b-it-q4_K_M",
                [{"role": "user", "content": "Crie uma interface simples."}],
                options={"num_ctx": 8192, "num_predict": 1250, "temperature": 0.2},
                think=True,
            )
        sent = json.loads(opener.open.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(sent["options"]["num_ctx"], 8192)
        self.assertEqual(sent["options"]["num_predict"], 4096)
        self.assertIs(sent["think"], True)

    def test_specialist_placement_is_measured_before_runner_unload(self):
        model = "gemma4:e4b-it-q4_K_M"
        payload = {"models": [{
            "name": model, "size": 8 * 1024**3, "size_vram": 6 * 1024**3,
        }]}
        with mock.patch.object(agent, "_local_json_api", return_value=payload) as ps:
            with mock.patch.object(agent, "_unload_ollama_model") as unload:
                result = agent._ollama_model_placement_and_unload(model)
        ps.assert_called_once_with("http://127.0.0.1:11434/api/ps", timeout=1.0)
        unload.assert_called_once_with(model)
        self.assertEqual(result["gpu_offload_percent"], 75.0)
        self.assertEqual(result["host_resident_percent"], 25.0)

    def test_specialist_runner_is_unloaded_even_when_ps_omits_vram_metrics(self):
        model = "gemma4:e4b-it-q4_K_M"
        payload = {"models": [{"name": model, "size": 100}]}
        with mock.patch.object(agent, "_local_json_api", return_value=payload):
            with mock.patch.object(agent, "_unload_ollama_model") as unload:
                result = agent._ollama_model_placement_and_unload(model)
        unload.assert_called_once_with(model)
        self.assertFalse(result["available"])
        self.assertEqual(result["reason"], "invalid_ollama_placement")

    def test_specialist_switch_is_blocked_when_ollama_residency_is_unknown(self):
        model = "gemma4:e4b-it-q4_K_M"
        with mock.patch.object(agent, "_local_json_api", return_value=None):
            with mock.patch.object(agent, "_unload_ollama_model") as unload:
                with self.assertRaisesRegex(RuntimeError, "ollama_ps_unavailable_before_specialist_switch"):
                    agent._ollama_model_placement_and_unload(model)
        unload.assert_not_called()

    def test_specialist_cleanup_does_not_reload_model_when_runner_never_became_resident(self):
        model = "gemma4:e4b-it-q4_K_M"
        with mock.patch.object(agent, "_local_json_api", return_value={"models": []}):
            with mock.patch.object(agent, "_unload_ollama_model") as unload:
                result = agent._ollama_model_placement_and_unload(model)
        unload.assert_not_called()
        self.assertFalse(result["available"])
        self.assertEqual(result["reason"], "model_not_resident")

    def test_ollama_chat_preserves_gpu_layer_offload_option(self):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return json.dumps({"message": {
                    "role": "assistant", "thinking": "", "content": "ok"
                }}).encode()
        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "gemma4:e4b-it-q4_K_M"}], True)), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            agent.ollama_chat(
                "gemma4:e4b-it-q4_K_M",
                [{"role": "user", "content": "Crie uma página."}],
                options={
                    "num_ctx": 4096, "num_predict": 512,
                    "temperature": 0.2, "num_gpu": -1,
                },
            )
        sent = json.loads(opener.open.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(sent["options"]["num_gpu"], -1)
        self.assertGreaterEqual(sent["options"]["num_ctx"], 2048)

    def test_ollama_think_parameter_resolves_boolean_capabilities(self):
        metadata = {"thinking": {"values": [False, True], "default": False}}
        self.assertIs(agent._resolve_ollama_think_parameter(metadata, True), True)
        self.assertIs(agent._resolve_ollama_think_parameter(metadata, False), False)

    def test_ollama_think_parameter_resolves_named_effort_levels(self):
        metadata = {"thinking": {"values": ["low", "medium", "high"], "default": "medium"}}
        self.assertEqual(agent._resolve_ollama_think_parameter(metadata, True), "medium")
        self.assertEqual(agent._resolve_ollama_think_parameter(metadata, False), "low")

    def test_ollama_think_parameter_omits_unsupported_or_missing_metadata(self):
        self.assertIsNone(agent._resolve_ollama_think_parameter(None, True))
        self.assertIsNone(agent._resolve_ollama_think_parameter({}, True))
        self.assertIsNone(agent._resolve_ollama_think_parameter(
            {"thinking": {"values": [False], "default": False}}, True
        ))
        self.assertIsNone(agent._resolve_ollama_think_parameter(
            {"thinking": {"values": []}}, False
        ))

    def test_ollama_chat_sends_model_specific_named_think_effort(self):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return json.dumps({"message": {"role": "assistant", "thinking": "reason", "content": "ok"}}).encode()
        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "granite4.2:8b"}], True)), \
             mock.patch.object(agent, "_ollama_think_parameter", return_value="high"), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            agent.ollama_chat("granite4.2:8b", [{"role": "user", "content": "test"}], think=True)
        sent = json.loads(opener.open.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(sent["think"], "high")

    def test_ollama_chat_omits_think_when_model_does_not_advertise_support(self):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return json.dumps({"message": {"role": "assistant", "content": "ok"}}).encode()
        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "legacy:latest"}], True)), \
             mock.patch.object(agent, "_ollama_think_parameter", return_value=None), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            agent.ollama_chat("legacy:latest", [{"role": "user", "content": "test"}], think=True)
        sent = json.loads(opener.open.call_args.args[0].data.decode("utf-8"))
        self.assertNotIn("think", sent)

    def test_ollama_chat_stream_keeps_thinking_separate_from_content(self):
        events = [
            {"message": {"thinking": "analisando "}},
            {"message": {"thinking": "a solicitação"}},
            {"message": {"content": "resposta final"}},
            {"message": {}, "done": True, "eval_count": 7},
        ]
        class FakeResponse:
            def __init__(self): self.lines = iter(json.dumps(event).encode() + b"\n" for event in events)
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def readline(self): return next(self.lines, b"")
        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        chunks = []
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:9b"}], True)), \
             mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), \
             mock.patch.object(agent, "_ollama_think_parameter", return_value=True), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            result = agent.ollama_chat(
                "qwen3.5:9b", [{"role": "user", "content": "test"}], think=True,
                on_chunk=lambda chunk, metadata: chunks.append((chunk, metadata)),
            )
        self.assertEqual(result["thinking"], "analisando a solicitação")
        self.assertEqual(result["content"], "resposta final")
        thinking_chunks = [chunk for chunk, metadata in chunks if metadata and metadata.get("channel") == "thinking"]
        content_chunks = [
            chunk for chunk, metadata in chunks
            if chunk and not (metadata and metadata.get("channel") == "thinking")
        ]
        self.assertEqual("".join(thinking_chunks), "analisando a solicitação")
        self.assertEqual("".join(content_chunks), "resposta final")

    def test_gpu_power_rejects_out_of_range_values(self):
        for value in (True, False, 0, 29, 101, "80", 80.0):
            with self.subTest(value=value), self.assertRaises(ValueError):
                agent.gpu_power.apply(value)

    def test_gpu_power_reports_unavailable_when_no_amd_hwmon(self):
        with mock.patch.object(agent.gpu_power, "_candidate", return_value=None):
            result = agent.gpu_power.status()
        self.assertFalse(result["supported"])
        self.assertFalse(result["writable"])

    def test_gpu_power_applies_percentage_as_bounded_driver_power_cap(self):
        with tempfile.TemporaryDirectory() as temp:
            device = Path(temp) / "device"
            hwmon = device / "hwmon" / "hwmon1"
            hwmon.mkdir(parents=True)
            (device / "vendor").write_text("0x1002", encoding="ascii")
            (hwmon / "name").write_text("amdgpu", encoding="ascii")
            cap = hwmon / "power1_cap"
            cap.write_text("200000000", encoding="ascii")
            (hwmon / "power1_cap_min").write_text("50000000", encoding="ascii")
            (hwmon / "power1_cap_max").write_text("200000000", encoding="ascii")
            with mock.patch.object(agent.gpu_power, "_candidate", return_value=cap):
                result = agent.gpu_power.apply(80)
            self.assertEqual(cap.read_text(), "160000000")
            self.assertEqual(result["requested_percent"], 80)
            self.assertEqual(result["applied_watts"], 160.0)


class HardwareSnapshotTests(unittest.TestCase):
    def test_hardware_snapshot_is_fresh_and_does_not_scan_storage_or_models(self):
        expected_cpu = {"name": "CPU test", "logical_threads": 12, "architecture": "x86_64"}
        expected_memory = {"total_bytes": 16, "available_bytes": 8}
        expected_gpus = [{"name": "GPU test", "vendor": "AMD", "vram_bytes": 8}]
        with mock.patch.object(agent, "_cpu_info", return_value=expected_cpu):
            with mock.patch.object(agent, "_memory_info", return_value=expected_memory):
                with mock.patch.object(agent, "_gpu_info", return_value=expected_gpus):
                    with mock.patch.object(agent, "_disk_info", side_effect=AssertionError("disk scan must not run")):
                        with mock.patch.object(agent, "_other_model_files", side_effect=AssertionError("model scan must not run")):
                            with mock.patch.object(agent, "_huggingface_models", side_effect=AssertionError("cache scan must not run")):
                                result = agent.collect_hardware_snapshot()
        self.assertEqual(result["hardware"]["cpu"], expected_cpu)
        self.assertEqual(result["hardware"]["memory"], expected_memory)
        self.assertEqual(result["hardware"]["gpus"], expected_gpus)
        self.assertIn("T", result["generated_at"])
        self.assertEqual(result["scope"], "local-read-only")

    def test_nvidia_gpu_snapshot_reports_total_used_free_and_utilization(self):
        output = "NVIDIA Test, 8192, 4096, 4096, 73"
        def fake_run(command, timeout=3.0):
            return output if command and command[0] == "nvidia-smi" else ""
        with mock.patch.object(agent, "_run", side_effect=fake_run):
            result = agent._gpu_info()
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["vram_bytes"], 8192 * 1024 * 1024)
        self.assertEqual(result[0]["vram_used_bytes"], 4096 * 1024 * 1024)
        self.assertEqual(result[0]["vram_free_bytes"], 4096 * 1024 * 1024)
        self.assertEqual(result[0]["utilization_percent"], 73.0)

    def test_amd_sysfs_reports_used_free_vram_and_gpu_busy_percent(self):
        with tempfile.TemporaryDirectory() as temp:
            device = Path(temp) / "card0" / "device"
            device.mkdir(parents=True)
            (device / "vendor").write_text("0x1002", encoding="ascii")
            (device / "device").write_text("0x731f", encoding="ascii")
            (device / "mem_info_vram_total").write_text(str(8 * 1024 ** 3), encoding="ascii")
            (device / "mem_info_vram_used").write_text(str(3 * 1024 ** 3), encoding="ascii")
            (device / "gpu_busy_percent").write_text("68", encoding="ascii")
            def fake_run(command, timeout=3.0):
                if command and command[0] == "nvidia-smi":
                    return ""
                if command and command[0] == "lspci":
                    return "01:00.0 VGA compatible controller: Advanced Micro Devices, Inc. Navi 10 [Radeon RX 5700 XT]"
                return ""
            with mock.patch.object(agent.glob, "glob", return_value=[str(device)]):
                with mock.patch.object(agent, "_run", side_effect=fake_run):
                    result = agent._gpu_info()
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["vendor"], "AMD")
        self.assertEqual(result[0]["vram_bytes"], 8 * 1024 ** 3)
        self.assertEqual(result[0]["vram_used_bytes"], 3 * 1024 ** 3)
        self.assertEqual(result[0]["vram_free_bytes"], 5 * 1024 ** 3)
        self.assertEqual(result[0]["utilization_percent"], 68)


    def test_cpu_usage_uses_kernel_counter_delta_and_first_sample_is_unknown(self):
        samples = iter([
            "cpu 100 0 100 800 0 0 0 0",
            "cpu 160 0 140 900 0 0 0 0",
        ])
        with mock.patch.object(agent, "_RESOURCE_CPU_SAMPLE", None):
            with mock.patch.object(agent, "_read_text", side_effect=lambda _path: next(samples)):
                self.assertIsNone(agent._cpu_usage_percent())
                self.assertEqual(agent._cpu_usage_percent(), 50.0)

    def test_amd_gpu_telemetry_uses_shared_snapshot_for_resource_monitor(self):
        snapshot = {
            "detected": True,
            "devices": [{
                "device": "card0",
                "vendor": "0x1002",
                "name": "Radeon RX 5700 XT",
                "gpu_busy_percent": 68,
                "temperatures_celsius": {"edge": 59.0, "junction": 68.0, "memory": 61.0},
                "vram_total_bytes": 8 * 1024**3,
                "vram_used_bytes": 7 * 1024**3,
                "vram_available_bytes": 1 * 1024**3,
                "vram_visible_total_bytes": 8 * 1024**3,
                "vram_visible_used_bytes": 7 * 1024**3,
                "vram_visible_available_bytes": 1 * 1024**3,
                "gtt_total_bytes": 8 * 1024**3,
                "gtt_used_bytes": 1080 * 1024**2,
                "gtt_available_bytes": 8 * 1024**3 - 1080 * 1024**2,
                "gpu_clock_mhz": 800,
                "memory_clock_mhz": 875,
                "power_w": 46.0,
                "fan_rpm": 2329,
            }],
        }
        with mock.patch.object(agent.shutil, "which", return_value=None):
            with mock.patch.object(agent.gpu_resource_manager, "read_snapshot", return_value=snapshot):
                result = agent._gpu_telemetry_info()
        self.assertEqual(result["name"], "Radeon RX 5700 XT")
        self.assertEqual(result["vendor"], "AMD")
        self.assertEqual(result["utilization_percent"], 68)
        self.assertEqual(result["temperature_celsius"], 68.0)
        self.assertEqual(result["temperature_sensor"], "junction")
        self.assertEqual(len(result["temperature_sensors"]), 3)
        self.assertEqual(result["vram_available_bytes"], 1 * 1024**3)
        self.assertEqual(result["gtt_used_bytes"], 1080 * 1024**2)
        self.assertEqual(result["gpu_clock_mhz"], 800)
        self.assertEqual(result["memory_clock_mhz"], 875)
        self.assertEqual(result["power_w"], 46.0)
        self.assertEqual(result["fan_rpm"], 2329)

    def test_nvidia_gpu_telemetry_reads_utilization_and_temperature(self):
        with mock.patch.object(agent.shutil, "which", return_value="/usr/bin/nvidia-smi"):
            with mock.patch.object(agent, "_run", return_value="NVIDIA Test, 73, 61.5"):
                result = agent._gpu_telemetry_info()
        self.assertEqual(result["vendor"], "NVIDIA")
        self.assertEqual(result["utilization_percent"], 73.0)
        self.assertEqual(result["temperature_celsius"], 61.5)
        self.assertEqual(result["temperature_sensor"], "GPU")

    def test_resource_telemetry_calculates_ram_percent_without_scanning_inventory(self):
        memory = {"total_bytes": 1000, "available_bytes": 250, "swap_total_bytes": 100, "swap_free_bytes": 50}
        gpu = {"vendor": "AMD", "utilization_percent": 68, "temperature_celsius": 68.0}
        fan = {"rpm": 1800, "max_rpm": 2400}
        with mock.patch.object(agent, "_cpu_info", return_value={"name": "CPU test", "logical_threads": 12}):
            with mock.patch.object(agent, "_memory_info", return_value=memory):
                with mock.patch.object(agent, "_cpu_usage_percent", return_value=42.5):
                    with mock.patch.object(agent, "_gpu_telemetry_info", return_value=gpu):
                        with mock.patch.object(agent, "_fan_telemetry_info", return_value=fan):
                            with mock.patch.object(agent, "_disk_info", side_effect=AssertionError("disk inventory must not run")):
                                with mock.patch.object(agent, "collect_inventory", side_effect=AssertionError("model inventory must not run")):
                                    result = agent.collect_resource_telemetry()
        self.assertEqual(result["cpu"]["usage_percent"], 42.5)
        self.assertEqual(result["memory"]["usage_percent"], 75.0)
        self.assertEqual(result["memory"]["used_bytes"], 750)
        self.assertEqual(result["gpu"], gpu)
        self.assertEqual(result["fan"], fan)
        self.assertEqual(result["scope"], "local-read-only")

    def test_fan_telemetry_uses_the_saved_user_ceiling(self):
        telemetry = {"fan_rpm": 1800, "fan_max_rpm": 3600}
        preferences = {"settings": {"gpu_fan": {"max_rpm": 2400}}}
        with mock.patch.object(agent.gpu_fan, "status", return_value=telemetry):
            with mock.patch.object(agent.settings_store.IAlocalSettingsStore, "read", return_value=preferences):
                result = agent._fan_telemetry_info()
        self.assertEqual(result, {"rpm": 1800, "max_rpm": 2400})

    def test_fan_telemetry_defaults_to_driver_maximum_when_no_user_ceiling_is_saved(self):
        telemetry = {"fan_rpm": 1800, "fan_max_rpm": 3600}
        preferences = {"settings": {"gpu_fan": {"max_rpm": None}}}
        with mock.patch.object(agent.gpu_fan, "status", return_value=telemetry):
            with mock.patch.object(agent.settings_store.IAlocalSettingsStore, "read", return_value=preferences):
                result = agent._fan_telemetry_info()
        self.assertEqual(result, {"rpm": 1800, "max_rpm": 3600})

    def test_fan_telemetry_does_not_fabricate_a_value_when_tachometer_is_missing(self):
        telemetry = {"fan_rpm": None, "fan_max_rpm": 3600}
        with mock.patch.object(agent.gpu_fan, "status", return_value=telemetry):
            result = agent._fan_telemetry_info()
        self.assertEqual(result, {"rpm": None, "max_rpm": None})


class ModelProvenanceTests(unittest.TestCase):
    def test_existing_models_are_not_claimed_as_installed_by_ialocal(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            unknown = agent.model_organization.installation_provenance(root, "qwen3:0.6b")
            self.assertFalse(unknown["managed_by_ialocal"])
            self.assertEqual(unknown["origin"], "unknown")
            agent.model_organization.register_model(root, "qwen3:0.6b")
            still_unknown = agent.model_organization.installation_provenance(root, "qwen3:0.6b")
            self.assertFalse(still_unknown["managed_by_ialocal"],
                             "metadata seeding must not falsely claim installation provenance")

    def test_successful_store_install_is_recorded_as_ialocal_origin(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            record = agent.model_organization.record_installation(root, "qwen3:0.6b", "/models")
            self.assertEqual(record["installed_by"], "IAlocal")
            provenance = agent.model_organization.installation_provenance(root, "qwen3:0.6b")
            self.assertTrue(provenance["managed_by_ialocal"])
            self.assertEqual(provenance["origin_label"], "Instalado pelo IAlocal")

    def test_inventory_attributes_files_inside_registered_media_download(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            target = root / "Models" / "Downloads" / "Image" / "stable-diffusion-1-5"
            target.mkdir(parents=True)
            weight = target / "text_encoder" / "pytorch_model.bin"
            weight.parent.mkdir()
            weight.write_bytes(b"weights")
            registry = root / "Models" / "Registry" / "Image"
            registry.mkdir(parents=True)
            (registry / "stable-diffusion-1-5.json").write_text(json.dumps({
                "status": "downloaded", "path": str(target),
                "downloaded_at": "2026-12-01T00:00:00+00:00",
            }), encoding="utf-8")
            with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": str(root)}):
                models = agent._annotate_model_provenance([{
                    "name": weight.name, "source": "model-file", "path": str(weight),
                    "relative_path": "stable-diffusion-1-5/text_encoder/pytorch_model.bin",
                }])
            self.assertTrue(models[0]["managed_by_ialocal"])
            self.assertEqual(models[0]["origin_label"], "Baixado pelo IAlocal")






class SharedChatContextIntegrationTests(unittest.TestCase):
    def test_ollama_rejects_oversized_prompt_before_opening_upstream_connection(self):
        opener = mock.Mock()
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3.5:9b"}], True)), \
             mock.patch.object(agent, "ollama_attachment_context_window", return_value=4096), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            with self.assertRaises(agent.chat_context_budget.ChatContextBudgetError) as raised:
                agent.ollama_chat(
                    "qwen3.5:9b",
                    [{"role": "user", "content": "A" * 6000}],
                )
        self.assertEqual(raised.exception.code, "chat_context_budget_exceeded")
        self.assertEqual(raised.exception.details["context_window_tokens"], 4096)
        opener.open.assert_not_called()




class ChatGenerationPipelineTests(unittest.TestCase):
    def test_ollama_model_loaded_probe_distinguishes_resident_missing_and_unknown(self):
        with mock.patch.object(agent, "_local_json_api", return_value={
            "models": [{"name": "qwen3:14b"}]
        }) as probe:
            self.assertTrue(agent.ollama_model_is_loaded("qwen3:14b"))
        probe.assert_called_once_with("http://127.0.0.1:11434/api/ps", timeout=0.35)

        with mock.patch.object(agent, "_local_json_api", return_value={"models": []}):
            self.assertFalse(agent.ollama_model_is_loaded("qwen3:14b"))

        with mock.patch.object(agent, "_local_json_api", return_value=None):
            self.assertIsNone(agent.ollama_model_is_loaded("qwen3:14b"))

        with mock.patch.object(agent, "_local_json_api") as probe:
            self.assertIsNone(agent.ollama_model_is_loaded("../unsafe"))
        probe.assert_not_called()

    def test_normal_chat_selects_smallest_safe_context_tier(self):
        captured = {}

        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit):
                return json.dumps({
                    "message": {"role": "assistant", "content": "ok"},
                    "prompt_eval_count": 20, "eval_count": 2,
                    "load_duration": 10, "prompt_eval_duration": 20,
                    "eval_duration": 40, "total_duration": 70,
                }).encode("utf-8")

        class CapturingOpener:
            def open(self, request, timeout):
                captured["payload"] = json.loads(request.data.decode("utf-8"))
                return FakeResponse()

        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3:14b"}], True)), \
             mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=CapturingOpener()):
            result = agent.ollama_chat("qwen3:14b", [{"role": "user", "content": "Oi"}])

        self.assertEqual(captured["payload"]["options"]["num_ctx"], 4096)
        self.assertEqual(result["context_plan"]["context_window_tokens"], 4096)
        self.assertEqual(result["metrics"]["load_duration_ns"], 10)
        self.assertEqual(result["metrics"]["prompt_eval_duration_ns"], 20)
        self.assertEqual(result["metrics"]["eval_duration_ns"], 40)

    def test_ollama_stream_reports_first_activity_and_visible_content_metrics(self):
        events = [
            {"message": {"thinking": "analisando"}},
            {"message": {"content": "resposta"}},
            {
                "message": {}, "done": True,
                "eval_count": 12, "prompt_eval_count": 24,
                "load_duration": 100_000_000,
                "prompt_eval_duration": 200_000_000,
                "eval_duration": 400_000_000,
                "total_duration": 750_000_000,
            },
        ]

        class FakeResponse:
            def __init__(self):
                self.lines = iter(json.dumps(event).encode("utf-8") for event in events)
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def readline(self): return next(self.lines, b"")

        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        chunks = []
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3:14b"}], True)), \
             mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), \
             mock.patch.object(agent, "_ollama_think_parameter", return_value=True), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            result = agent.ollama_chat(
                "qwen3:14b", [{"role": "user", "content": "resuma o pedido"}],
                think=True,
                on_chunk=lambda chunk, metadata: chunks.append((chunk, metadata)),
            )

        first_activity = next(meta for _chunk, meta in chunks if meta and meta.get("phase") == "first_activity")
        first_fragment = next(meta for _chunk, meta in chunks if meta and meta.get("phase") == "first_fragment")
        self.assertEqual(first_activity["channel"], "thinking")
        self.assertGreaterEqual(first_activity["first_activity_ms"], 0)
        self.assertGreaterEqual(first_fragment["first_fragment_ms"], first_activity["first_activity_ms"])
        self.assertEqual(chunks[-1][1]["phase"], "complete")
        self.assertEqual(result["metrics"]["load_duration_ns"], 100_000_000)
        self.assertEqual(result["metrics"]["prompt_eval_duration_ns"], 200_000_000)
        self.assertEqual(result["metrics"]["eval_duration_ns"], 400_000_000)
        self.assertEqual(result["metrics"]["observed_output_tokens_per_second"], 30.0)
        self.assertEqual(result["metrics"]["observed_prompt_tokens_per_second"], 120.0)

    def test_structured_file_generation_forwards_first_fragment_and_completion_metrics(self):
        generated = {
            "summary": "Página pronta.",
            "files": [{
                "filename": "index.html",
                "language": "html",
                "content": "<!doctype html><html><head><style>body{}</style></head><body>Login</body></html>",
            }],
        }
        events = [
            {"message": {"content": json.dumps(generated, ensure_ascii=False)}, "done": False},
            {
                "message": {}, "done": True,
                "prompt_eval_count": 100, "eval_count": 450,
                "load_duration": 100_000_000,
                "prompt_eval_duration": 200_000_000,
                "eval_duration": 1_000_000_000,
                "total_duration": 1_500_000_000,
            },
        ]

        class FakeResponse:
            def __init__(self):
                self.lines = iter(json.dumps(event, ensure_ascii=False).encode("utf-8") + b"\n" for event in events)
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def readline(self): return next(self.lines, b"")

        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        metrics = []
        with mock.patch.object(agent, "_ollama_api", return_value=([{"name": "qwen3:14b"}], True)), \
             mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192), \
             mock.patch.object(agent.urllib.request, "build_opener", return_value=opener):
            result = agent.ollama_chat_files(
                "qwen3:14b",
                [{"role": "user", "content": "crie uma página de login em um único arquivo HTML"}],
                on_progress=lambda _amount: None,
                on_metrics=metrics.append,
            )

        self.assertEqual(result["file_count"], 1)
        self.assertEqual(metrics[0]["phase"], "first_fragment")
        self.assertEqual(metrics[-1]["phase"], "complete")
        self.assertEqual(result["metrics"]["eval_duration_ns"], 1_000_000_000)
        self.assertEqual(result["metrics"]["observed_output_tokens_per_second"], 450.0)


class ChatArtifactRepairTests(unittest.TestCase):
    @staticmethod
    def _generated():
        return {
            "summary": "Calculadora.",
            "files": [{
                "filename": "index.html",
                "language": "html",
                "content": "<!doctype html><html><head><title>x</title></head><body><main>ok</main></body></html>",
            }],
        }

    def test_single_model_retries_once_after_independent_runtime_validation_failure(self):
        first_report = {
            "status": "failed",
            "error_count": 1,
            "findings": [],
            "runtime": {
                "status": "failed",
                "findings": [{
                    "severity": "error",
                    "code": "calculator_division_by_zero_unsafe",
                    "detail": "the calculator did not display an explicit division-by-zero error",
                }],
            },
            "files": [],
        }
        failure = RuntimeError("chat_artifact_release_gate_failed")
        failure.details = first_report
        released = {
            **self._generated(),
            "validation": {"status": "passed", "error_count": 0, "findings": [], "files": [],
                           "runtime": {"status": "passed"}},
        }
        with mock.patch.object(agent, "ollama_chat_files", side_effect=[self._generated(), self._generated()]) as generate, \
             mock.patch.object(agent, "_validate_chat_file_release", side_effect=[failure, released]):
            result = agent.ollama_chat_files_with_repair(
                "qwen3.5:4b",
                [{"role": "user", "content": "faca uma calculadora em html"}],
            )
        self.assertEqual(generate.call_count, 2)
        feedback = generate.call_args_list[1].kwargs["repair_feedback"]
        self.assertEqual(feedback["findings"][0]["code"], "calculator_division_by_zero_unsafe")
        self.assertTrue(result["repair"]["attempted"])
        self.assertEqual(result["repair"]["attempts"], 2)

    def test_single_model_retries_once_with_compact_contract_after_output_truncation(self):
        truncated = RuntimeError("ollama_output_token_limit")
        truncated.details = {
            "stage": "structured_file_generation",
            "output_token_limit": 4096,
            "generated_tokens": 4096,
            "prompt_tokens": 200,
            "context_window_tokens": 8192,
            "partial_artifact_discarded": True,
        }
        released = {
            **self._generated(),
            "validation": {
                "status": "passed", "error_count": 0, "findings": [],
                "files": [], "runtime": {"status": "not_required"},
            },
        }
        with mock.patch.object(
            agent, "ollama_chat_files", side_effect=[truncated, self._generated()]
        ) as generate, mock.patch.object(
            agent, "_validate_chat_file_release", return_value=released
        ):
            result = agent.ollama_chat_files_with_repair(
                "qwen3.5:4b",
                [{"role": "user", "content": "me faca um jogo em html"}],
            )

        self.assertEqual(generate.call_count, 2)
        feedback = generate.call_args_list[1].kwargs["repair_feedback"]
        self.assertEqual(feedback["error_code"], "ollama_output_token_limit")
        self.assertEqual(feedback["findings"][0]["code"], "output_token_budget_reached")
        self.assertIn("compacta", feedback["findings"][0]["detail"])
        self.assertTrue(result["repair"]["attempted"])
        self.assertEqual(result["repair"]["repair_attempts"], 1)

    def test_single_model_does_not_retry_when_browser_verifier_is_unavailable(self):
        failure = RuntimeError("chat_artifact_browser_verifier_unavailable")
        failure.details = {"runtime": {"status": "unavailable", "required": True}}
        with mock.patch.object(agent, "ollama_chat_files", return_value=self._generated()) as generate, \
             mock.patch.object(agent, "_validate_chat_file_release", side_effect=failure):
            with self.assertRaisesRegex(RuntimeError, "chat_artifact_browser_verifier_unavailable"):
                agent.ollama_chat_files_with_repair(
                    "qwen3.5:4b",
                    [{"role": "user", "content": "faca uma calculadora em html"}],
                )
        self.assertEqual(generate.call_count, 1)

    def test_single_model_uses_surgical_patch_for_javascript_syntax_errors(self):
        first_failure = RuntimeError("chat_artifact_release_gate_failed")
        first_failure.details = {
            "status": "failed",
            "findings": [{
                "severity": "error",
                "code": "javascript_syntax_error",
                "filename": "index.html",
                "detail": "SyntaxError: Unexpected token ')' at index.html:32",
            }],
        }
        released = {
            **self._generated(),
            "validation": {
                "status": "passed", "error_count": 0, "findings": [],
                "files": [], "runtime": {"status": "passed"},
            },
        }
        feedback = []
        with mock.patch.object(agent, "ollama_chat_files", return_value=self._generated()) as generate, \
             mock.patch.object(agent, "ollama_chat_file_edits", return_value=self._generated()) as surgical_edit, \
             mock.patch.object(agent, "_validate_chat_file_release", side_effect=[first_failure, released]):
            result = agent.ollama_chat_files_with_repair(
                "qwen3.5:4b",
                [{"role": "user", "content": "me faca um jogo em html"}],
                on_repair=feedback.append,
            )

        self.assertEqual(generate.call_count, 1)
        self.assertEqual(surgical_edit.call_count, 1)
        editable_context = surgical_edit.call_args.args[2]
        self.assertTrue(editable_context[0]["editable"])
        self.assertEqual(editable_context[0]["filename"], "index.html")
        repair_prompt = surgical_edit.call_args.args[1][0]["content"]
        self.assertIn("Unexpected token", repair_prompt)
        self.assertEqual(feedback[0]["strategy"], "surgical_patch")
        self.assertEqual(result["repair"]["strategy"], "surgical_patch")
        self.assertEqual(result["repair"]["repair_attempts"], 1)
        self.assertTrue(result["repair"]["attempted"])

    def test_surgical_repair_falls_back_to_bounded_full_regeneration(self):
        first_failure = RuntimeError("chat_artifact_release_gate_failed")
        first_failure.details = {
            "status": "failed",
            "findings": [{
                "severity": "error",
                "code": "javascript_syntax_error",
                "filename": "index.html",
                "detail": "SyntaxError at index.html:32",
            }],
        }
        second_failure = RuntimeError("chat_artifact_release_gate_failed")
        second_failure.details = {
            "status": "failed",
            "findings": [{
                "severity": "error",
                "code": "artifact_placeholder_or_instruction",
                "filename": "index.html",
                "detail": "incomplete placeholder remains",
            }],
        }
        released = {
            **self._generated(),
            "validation": {
                "status": "passed", "error_count": 0, "findings": [],
                "files": [], "runtime": {"status": "passed"},
            },
        }
        feedback = []
        with mock.patch.object(agent, "ollama_chat_files", side_effect=[
            self._generated(), self._generated()
        ]) as generate, mock.patch.object(
            agent, "ollama_chat_file_edits", return_value=self._generated()
        ) as surgical_edit, mock.patch.object(
            agent, "_validate_chat_file_release",
            side_effect=[first_failure, second_failure, released],
        ):
            result = agent.ollama_chat_files_with_repair(
                "qwen3.5:4b",
                [{"role": "user", "content": "me faca um jogo em html"}],
                on_repair=feedback.append,
            )

        self.assertEqual(generate.call_count, 2)
        self.assertEqual(surgical_edit.call_count, 1)
        self.assertEqual([item["repair_attempt"] for item in feedback], [1, 2])
        self.assertEqual(feedback[0]["strategy"], "surgical_patch")
        self.assertEqual(feedback[1]["strategy"], "bounded_regeneration_fallback")
        self.assertEqual(feedback[1]["findings"][0]["code"], "artifact_placeholder_or_instruction")
        self.assertEqual(result["repair"]["repair_attempts"], 2)
        self.assertEqual(result["repair"]["attempts"], 3)
        self.assertEqual(result["repair"]["strategy"], "surgical_patch_then_regeneration")

    def test_exhausted_repair_preserves_original_and_all_retry_diagnostics(self):
        first_failure = RuntimeError("chat_artifact_release_gate_failed")
        first_failure.details = {
            "status": "failed",
            "findings": [{
                "severity": "error",
                "code": "calculator_division_by_zero_unsafe",
                "detail": "division by zero is not handled",
            }],
        }
        second_failure = RuntimeError("chat_artifact_release_gate_failed")
        second_failure.details = {
            "status": "failed",
            "findings": [{
                "severity": "error",
                "code": "javascript_syntax_error",
                "detail": "SyntaxError on line 130",
            }],
        }
        final_failure = RuntimeError("chat_artifact_release_gate_failed")
        final_failure.details = {
            "status": "failed",
            "findings": [{
                "severity": "error",
                "code": "artifact_placeholder_or_instruction",
                "detail": "placeholder remains in index.html",
            }],
        }
        with mock.patch.object(
            agent, "ollama_chat_files",
            side_effect=[self._generated(), self._generated(), self._generated()],
        ) as generate, mock.patch.object(
            agent, "_validate_chat_file_release",
            side_effect=[first_failure, second_failure, final_failure],
        ):
            with self.assertRaisesRegex(RuntimeError, "chat_artifact_release_gate_failed") as caught:
                agent.ollama_chat_files_with_repair(
                    "qwen3.5:4b",
                    [{"role": "user", "content": "faca uma calculadora em html"}],
                )

        self.assertEqual(generate.call_count, 3)
        details = caught.exception.details
        self.assertTrue(details["repair_attempted"])
        self.assertEqual(details["repair_attempts"], 2)
        self.assertEqual(details["max_repair_attempts"], 2)
        self.assertEqual(details["initial_error"], "chat_artifact_release_gate_failed")
        self.assertEqual(details["repair_error"], "chat_artifact_release_gate_failed")
        self.assertEqual(
            details["validation"]["findings"][0]["code"],
            "calculator_division_by_zero_unsafe",
        )
        self.assertEqual(
            details["repair_validation"]["findings"][0]["code"],
            "artifact_placeholder_or_instruction",
        )
        self.assertEqual(len(details["repair_history"]), 2)
        self.assertEqual(
            details["repair_history"][0]["diagnostics"]["findings"][0]["code"],
            "javascript_syntax_error",
        )
        self.assertEqual(
            details["repair_history"][1]["diagnostics"]["findings"][0]["code"],
            "artifact_placeholder_or_instruction",
        )


class OllamaInventoryAuthorityTests(unittest.TestCase):
    def _collect(self, root, online):
        patches = [
            mock.patch.object(agent, "_ollama_roots", return_value=[root]),
            mock.patch.object(agent, "_ollama_api", return_value=([], online)),
            mock.patch.object(agent, "_huggingface_models", return_value=[]),
            mock.patch.object(agent, "_other_model_files", return_value=[]),
            mock.patch.object(agent, "_installed_flatpak_apps", return_value=[]),
            mock.patch.object(agent, "_python_libraries", return_value=[]),
            mock.patch.object(agent, "_gpu_info", return_value=[]),
            mock.patch.object(agent, "_disk_info", return_value=[]),
            mock.patch.object(agent, "_executors", return_value=[]),
            mock.patch.object(agent, "_cpu_info", return_value={}),
            mock.patch.object(agent, "_memory_info", return_value={}),
        ]
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8], patches[9], patches[10]:
            return agent.collect_inventory()

    def _manifest_root(self, root):
        manifest = root / "manifests" / "registry.ollama.ai" / "library" / "qwen3" / "4b"
        manifest.parent.mkdir(parents=True)
        manifest.write_text(json.dumps({
            "layers": [{"mediaType": "application/vnd.ollama.image.model", "size": 1234}]
        }), encoding="utf-8")

    def test_online_empty_ollama_tags_are_authoritative_over_stale_manifests(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._manifest_root(root)
            inventory = self._collect(root, online=True)
            self.assertFalse(any(str(item.get("source", "")).startswith("ollama") for item in inventory["models"]))

    def test_offline_ollama_uses_manifest_fallback_for_local_discovery(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._manifest_root(root)
            inventory = self._collect(root, online=False)
            ollama = [item for item in inventory["models"] if item.get("source") == "ollama-manifest"]
            self.assertEqual([item["name"] for item in ollama], ["qwen3:4b"])


class OllamaInstallationProvenanceReconciliationTests(unittest.TestCase):
    def test_online_inventory_prunes_only_missing_ialocal_installation_records(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            path = root / "Catalog" / "ollama-installations.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({
                "schema_version": 1,
                "models": {
                    "qwen3:4b": {"installed_by": "IAlocal"},
                    "llama3.1:8b": {"installed_by": "IAlocal"},
                },
            }), encoding="utf-8")

            stale = agent.model_organization.reconcile_installations(root, ["qwen3:4b"])

            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(stale, ["llama3.1:8b"])
            self.assertEqual(set(payload["models"]), {"qwen3:4b"})
            self.assertEqual(payload["reconciliation_source"], "ollama_api_tags")
            self.assertTrue(payload.get("reconciled_at"))

    def test_offline_or_missing_inventory_does_not_modify_provenance(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            path = root / "Catalog" / "ollama-installations.json"
            path.parent.mkdir(parents=True)
            original = {
                "schema_version": 1,
                "models": {"qwen3:4b": {"installed_by": "IAlocal"}},
            }
            path.write_text(json.dumps(original), encoding="utf-8")
            # Callers must not invoke this method while offline; an empty list is
            # intentionally authoritative only when supplied from /api/tags.
            stale = agent.model_organization.reconcile_installations(root, ["qwen3:4b"])
            self.assertEqual(stale, [])
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["models"], original["models"])


class ArchitectureResolverAgentIntegrationTests(unittest.TestCase):
    def test_ollama_model_is_annotated_without_guessing_from_its_display_name(self):
        model = {
            "name": "qwen3.5:4b",
            "family": "qwen3_5",
            "ready": True,
        }
        result = agent._annotate_model_architecture(model)
        self.assertEqual(result["architecture_profile"]["architecture_id"], "qwen3_5")
        self.assertEqual(
            result["architecture_profile"]["architecture_family"],
            agent.architecture_resolver.FAMILY_LINEAR,
        )
        self.assertEqual(result["architecture_profile"]["confidence"], "medium")
        self.assertEqual(result["execution_path"]["selected_backend"], "ollama")
        self.assertEqual(result["execution_path"]["status"], "candidate_requires_validation")

    def test_selected_ollama_show_metadata_enriches_architecture_without_loading_model(self):
        model = {"name": "qwen3.5:9b", "family": "qwen3_5", "backend": "ollama", "ready": True}
        show = {
            "capabilities": ["completion", "tools"],
            "model_info": {
                "general.architecture": "qwen3_5",
                "qwen3_5.block_count": 32,
                "qwen3_5.embedding_length": 4096,
                "qwen3_5.feed_forward_length": 12288,
                "qwen3_5.context_length": 32768,
                "qwen3_5.attention.head_count": 32,
                "qwen3_5.attention.head_count_kv": 8,
                "qwen3_5.attention.key_length": 128,
            },
        }
        result = agent._annotate_model_architecture(model, ollama_show=show)
        profile = result["architecture_profile"]
        self.assertEqual(profile["confidence"], "high")
        self.assertEqual(profile["detected_from"], "ollama_model_info")
        self.assertEqual(profile["dimensions"]["block_count"], 32)
        self.assertEqual(profile["dimensions"]["embedding_length"], 4096)
        self.assertEqual(profile["dimensions"]["feed_forward_length"], 12288)
        self.assertEqual(profile["dimensions"]["context_length"], 32768)
        self.assertEqual(profile["dimensions"]["attention_heads"], 32)
        self.assertEqual(profile["dimensions"]["kv_heads"], 8)
        self.assertEqual(profile["dimensions"]["attention_head_dimension"], 128)

    def test_successful_ollama_generation_records_architecture_and_measured_rates(self):
        payload = {
            "message": {"role": "assistant", "content": "Resposta de teste."},
            "done": True,
            "prompt_eval_count": 20,
            "prompt_eval_duration": 500_000_000,
            "eval_count": 10,
            "eval_duration": 1_000_000_000,
            "load_duration": 100_000_000,
            "total_duration": 1_700_000_000,
        }

        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit): return json.dumps(payload).encode("utf-8")

        opener = mock.Mock()
        opener.open.return_value = FakeResponse()
        with (
            mock.patch.object(
                agent, "_ollama_api",
                return_value=([{"name": "qwen3.5:4b", "family": "qwen3_5"}], True),
            ),
            mock.patch.object(agent, "ollama_attachment_context_window", return_value=8192),
            mock.patch.object(agent.urllib.request, "build_opener", return_value=opener),
        ):
            result = agent.ollama_chat(
                "qwen3.5:4b",
                [{"role": "user", "content": "Responda apenas OK."}],
            )

        self.assertEqual(result["architecture_profile"]["architecture_family"], "hybrid_linear_attention")
        self.assertEqual(result["execution_path"]["selected_backend"], "ollama")
        self.assertEqual(result["execution_path"]["status"], "selected")
        self.assertEqual(result["metrics"]["architecture_id"], "qwen3_5")
        self.assertEqual(result["metrics"]["architecture_family"], "hybrid_linear_attention")
        self.assertEqual(result["metrics"]["observed_output_tokens_per_second"], 10.0)
        self.assertEqual(result["metrics"]["observed_prompt_tokens_per_second"], 40.0)

    def test_smoke_tested_gguf_gets_high_confidence_architecture_and_validated_path(self):
        model = {
            "name": "llama.cpp:test",
            "family": "llama",
            "backend": "llama.cpp",
            "ready": True,
            "inference_validated": True,
        }
        result = agent._annotate_model_architecture(model, gguf_header={
            "architecture": "llama",
            "block_count": 32,
            "file_type": 15,
        })
        self.assertEqual(result["architecture_profile"]["confidence"], "high")
        self.assertEqual(result["architecture_profile"]["architecture_family"], "dense_transformer")
        self.assertEqual(result["execution_path"]["selected_backend"], "llama.cpp")
        self.assertEqual(result["execution_path"]["status"], "selected")





if __name__ == "__main__":
    unittest.main(verbosity=2)
