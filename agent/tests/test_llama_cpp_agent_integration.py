import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ialocal_agent


class LlamaCppAgentIntegrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.model_root = self.root / "Models"
        self.model_root.mkdir()
        # Inventory resolution requires the selected GGUF to exist on disk.
        (self.model_root / "tiny.gguf").write_bytes(b"GGUF-test-fixture")
        self.other_root = self.root / "OtherModels"
        self.other_root.mkdir()
        self.relative_path = "tiny.gguf"
        self.shards = [{
            "name": "tiny.gguf",
            "size_bytes": 1024,
            "mtime_ns": 1700000000000000000,
            "ctime_ns": 1700000000000000000,
        }]
        self.fingerprint = hashlib.sha256(
            json.dumps(self.shards, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        self.state = {
            "model_root_path": str(self.model_root.resolve()),
            "model_id": "llama.cpp:" + hashlib.sha256(str(self.model_root.resolve()).encode("utf-8")).hexdigest()[:16] + ":" + self.relative_path,
            "model_relative_path": self.relative_path,
            "model_name": "Tiny test model",
            "model_architecture": "llama",
            "model_total_size_bytes": 1024,
            "model_shards": self.shards,
            "inventory_fingerprint": self.fingerprint,
            "context_size": 2048,
            "gpu_layers": 0,
            "moe_cache_mib": 256,
            "moe_cache_cpu_share": 0.5,
            "moe_cache_host_mib": 0,
            "last_smoke_test": {
                "status": "passed",
                "model_id": "llama.cpp:" + hashlib.sha256(str(self.model_root.resolve()).encode("utf-8")).hexdigest()[:16] + ":" + self.relative_path,
                "model_relative_path": self.relative_path,
            },
        }
        self.manager = mock.Mock()
        self.manager._read_state.return_value = self.state
        self.manager._read_executor_marker.return_value = ialocal_agent.llama_cpp_runtime.UPSTREAM_COMMIT
        self.manager.model_id_for.side_effect = lambda root, relative: (
            "llama.cpp:" + hashlib.sha256(str(Path(root).resolve()).encode("utf-8")).hexdigest()[:16] + ":" + relative
        )
        self.manager._server_health.return_value = True
        self.manager._unit_owned.return_value = True
        self.manager._systemd_state.return_value = "active"
        self.record = {
            "source": "model-file",
            "name": "tiny.gguf",
            "relative_path": self.relative_path,
            "path": str(self.model_root / "tiny.gguf"),
        }
        self.inspection = {
            "status": "ok",
            "total_size_bytes": 1024,
            "shard_count": 1,
            "shards": self.shards,
            "header": {"name": "Tiny test model", "architecture": "llama"},
        }
        self.patches = [
            mock.patch.object(
                ialocal_agent.llama_cpp_runtime,
                "LlamaCppRuntimeManager",
                return_value=self.manager,
            ),
            mock.patch.object(ialocal_agent, "_other_model_files", return_value=[self.record]),
            mock.patch.object(ialocal_agent, "_other_model_roots", return_value=[self.model_root, self.other_root]),
            mock.patch.object(
                ialocal_agent.gguf_inspector,
                "inspect_gguf_sharded_model",
                return_value=self.inspection,
            ),
        ]
        for patcher in self.patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_chat_exposes_only_a_smoke_tested_unchanged_gguf(self):
        models = ialocal_agent.llama_cpp_chat_models()
        self.assertEqual(len(models), 1)
        self.assertEqual(models[0]["name"], self.state["model_id"])
        self.assertEqual(models[0]["backend"], "llama.cpp")
        self.assertTrue(models[0]["inference_validated"])
        self.assertEqual(models[0]["moe_cache_mib"], 256)
        self.assertEqual(models[0]["moe_cache_cpu_share"], 0.5)
        self.assertEqual(models[0]["moe_cache_host_mib"], 0)
        self.assertTrue(models[0]["ready"])

    def test_chat_hides_model_when_smoke_test_is_missing_or_for_another_file(self):
        self.state["last_smoke_test"] = {
            "status": "passed",
            "model_relative_path": "Models/another.gguf",
        }
        self.assertEqual(ialocal_agent.llama_cpp_chat_models(), [])

    def test_chat_hides_model_when_smoke_test_belongs_to_another_storage_identity(self):
        self.state["last_smoke_test"]["model_id"] = "llama.cpp:stale-root:" + self.relative_path
        self.assertEqual(ialocal_agent.llama_cpp_chat_models(), [])

    def test_chat_hides_model_when_runtime_health_is_lost(self):
        self.manager._server_health.return_value = False
        self.assertEqual(ialocal_agent.llama_cpp_chat_models(), [])

    def test_chat_hides_model_when_runtime_binary_pin_is_stale(self):
        self.manager._read_executor_marker.return_value = "2ed8d0971bdc7b488dd58d21fd6ce1a0dc2b5737"
        self.assertEqual(ialocal_agent.llama_cpp_chat_models(), [])

    def test_chat_hides_model_when_duplicate_relative_path_exists_in_another_root(self):
        other_root = self.other_root
        other_record = dict(self.record, path=str(other_root / "tiny.gguf"))
        with mock.patch.object(
            ialocal_agent,
            "_other_model_files",
            return_value=[other_record, self.record],
        ), mock.patch.object(
            ialocal_agent.gguf_inspector,
            "_resolve_inside_roots",
            side_effect=[
                (other_root, Path(other_record["path"])),
                (self.model_root, Path(self.record["path"])),
            ],
        ):
            models = ialocal_agent.llama_cpp_chat_models()
        self.assertEqual(len(models), 1)
        self.assertEqual(models[0]["name"], self.state["model_id"])

    def test_chat_hides_model_when_inventory_walk_fails(self):
        with mock.patch.object(ialocal_agent, "_other_model_files", side_effect=OSError("scan failed")):
            self.assertEqual(ialocal_agent.llama_cpp_chat_models(), [])

    def test_chat_hides_model_when_any_shard_stat_changes(self):
        changed = [dict(self.shards[0], size_bytes=2048)]
        self.inspection["shards"] = changed
        self.assertEqual(ialocal_agent.llama_cpp_chat_models(), [])


if __name__ == "__main__":
    unittest.main()
