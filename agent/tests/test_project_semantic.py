# SPDX-License-Identifier: GPL-2.0-only
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import project_semantic
import vector_ann


class FakeProjectEmbeddingClient:
    model = "fake-project-embedding-v1"
    embedding_profile = hashlib.sha256(b"project-embedding-profile-v1").hexdigest()

    def model_identity(self):
        return {
            "model": self.model,
            "digest": hashlib.sha256(self.model.encode("utf-8")).hexdigest(),
            "size_bytes": 64 * 1024 * 1024,
        }

    def embed(self, texts, *, task="document", title=None):
        output = []
        for text in texts:
            normalized = text.casefold()
            if "ram" in normalized or "memory" in normalized:
                output.append([1.0, 0.0, 0.0])
            elif "interface" in normalized or "theme" in normalized:
                output.append([0.0, 1.0, 0.0])
            else:
                output.append([0.0, 0.0, 1.0])
        return output


class ProjectSemanticIndexTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.lexical_path = self.root / "index.sqlite3"
        self.calibration_path = self.root / "calibration.json"
        self.client = FakeProjectEmbeddingClient()
        self._write_lexical_index()
        identity = self.client.model_identity()
        self.calibration_path.write_text(json.dumps({
            "schema_version": 2,
            "calibrations": [{
                "model": self.client.model,
                "model_digest": identity["digest"],
                "embedding_profile": self.client.embedding_profile,
                "method": "max_recall_at_target_precision",
                "threshold": 0.5,
                "target_precision": 0.95,
                "measured_precision": 0.98,
                "measured_recall": 0.90,
                "sample_count": 40,
                "positive_count": 20,
                "negative_count": 20,
                "validation_precision": 0.96,
                "validation_precision_ci95_lower": 0.85,
                "validation_precision_ci95_upper": 0.99,
                "validation_recall": 0.88,
                "validation_sample_count": 40,
                "validation_positive_count": 20,
                "validation_negative_count": 20,
            }],
        }), encoding="utf-8")
        self.admission = mock.patch.object(
            project_semantic.adaptive_memory_controller,
            "plan_embedding_admission",
            return_value={"status": "approved", "admitted": True, "reason": "test"},
        )
        self.admission.start()
        self.addCleanup(self.admission.stop)
        self.index = project_semantic.ProjectSemanticIndex(
            self.root,
            model=self.client.model,
            client=self.client,
            calibration_path=self.calibration_path,
            batch_size=2,
        )
        self.snapshot = {
            "head": "a" * 40,
            "indexed_bytes": 4096,
            "indexed_files": 2,
        }

    def tearDown(self):
        self.temp.cleanup()

    def _write_lexical_index(self):
        db = sqlite3.connect(self.lexical_path)
        db.execute("""
            CREATE TABLE chunks (
                chunk_id INTEGER PRIMARY KEY,
                path TEXT NOT NULL,
                blob_oid TEXT NOT NULL,
                content_sha256 TEXT NOT NULL,
                line_start INTEGER NOT NULL,
                line_end INTEGER NOT NULL,
                content TEXT NOT NULL,
                terms_json TEXT NOT NULL,
                token_count INTEGER NOT NULL
            )
        """)
        rows = [
            (1, "agent/memory.py", "a" * 40,
             "Adaptive Memory Controller reserves RAM for generation.", 1, 1),
            (2, "ui/theme.py", "b" * 40,
             "The interface theme controls panel colors and spacing.", 1, 1),
            (3, "docs/architecture.md", "c" * 40,
             "RAM admission prevents memory pressure during inference.", 10, 10),
        ]
        for chunk_id, path, blob, content, line_start, line_end in rows:
            db.execute(
                "INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    chunk_id, path, blob, hashlib.sha256(content.encode()).hexdigest(),
                    line_start, line_end, content, "{}", 8,
                ),
            )
        db.commit()
        db.close()

    def test_project_code_is_embedded_and_retrieved_semantically(self):
        result = self.index.search(
            lexical_index_path=self.lexical_path,
            snapshot=self.snapshot,
            query="Why does RAM usage increase during generation?",
            limit=5,
        )
        self.assertEqual(result["metadata"]["ann_backend"], "sqlite_exact")
        self.assertEqual(result["metadata"]["indexed_chunks"], 3)
        self.assertTrue(result["results"])
        self.assertTrue(all("RAM" in item["content"] or "Memory" in item["content"]
                            for item in result["results"]))

    def test_index_is_reused_for_the_same_head_and_model_digest(self):
        first = self.index.ensure_index(
            lexical_index_path=self.lexical_path,
            snapshot=self.snapshot,
            identity=self.client.model_identity(),
        )
        semantic_path, _ann_path = self.index._paths(self.lexical_path)
        first_mtime = semantic_path.stat().st_mtime_ns
        second = self.index.ensure_index(
            lexical_index_path=self.lexical_path,
            snapshot=self.snapshot,
            identity=self.client.model_identity(),
        )
        self.assertEqual(first["indexed_chunks"], second["indexed_chunks"])
        self.assertEqual(semantic_path.stat().st_mtime_ns, first_mtime)

    def test_head_change_rebuilds_project_vectors(self):
        self.index.ensure_index(
            lexical_index_path=self.lexical_path,
            snapshot=self.snapshot,
            identity=self.client.model_identity(),
        )
        next_snapshot = {**self.snapshot, "head": "b" * 40}
        rebuilt = self.index.ensure_index(
            lexical_index_path=self.lexical_path,
            snapshot=next_snapshot,
            identity=self.client.model_identity(),
        )
        self.assertEqual(rebuilt["status"], "ready")

    def test_worktree_fingerprint_change_rebuilds_project_vectors(self):
        self.index.ensure_index(
            lexical_index_path=self.lexical_path,
            snapshot=self.snapshot,
            identity=self.client.model_identity(),
        )
        next_snapshot = {
            **self.snapshot,
            "source_fingerprint": "c" * 64,
        }
        rebuilt = self.index.ensure_index(
            lexical_index_path=self.lexical_path,
            snapshot=next_snapshot,
            identity=self.client.model_identity(),
        )
        self.assertEqual(rebuilt["status"], "ready")
        semantic_path, _ann_path = self.index._paths(self.lexical_path)
        db = sqlite3.connect(semantic_path)
        try:
            metadata = dict(db.execute("SELECT key,value FROM metadata").fetchall())
        finally:
            db.close()
        self.assertEqual(metadata.get("source_fingerprint"), "c" * 64)

    def test_bounded_exact_fallback_is_used_when_optional_hnsw_is_unavailable(self):
        db = sqlite3.connect(self.lexical_path)
        for identifier in range(4, 70):
            content = (
                f"RAM memory usage telemetry and generation budget module {identifier}."
                if identifier % 2 == 0
                else f"Interface theme and visual spacing module {identifier}."
            )
            db.execute(
                "INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    identifier, f"agent/module_{identifier}.py", f"{identifier:040x}",
                    hashlib.sha256(content.encode()).hexdigest(), 1, 1,
                    content, "{}", 12,
                ),
            )
        db.commit()
        db.close()
        with mock.patch.object(
            project_semantic.vector_ann,
            "build_index",
            side_effect=vector_ann.VectorAnnError("ann_backend_unavailable"),
        ):
            result = self.index.search(
                lexical_index_path=self.lexical_path,
                snapshot=self.snapshot,
                query="Why does RAM memory usage increase during generation?",
                limit=5,
            )
        self.assertEqual(result["metadata"]["ann_backend"], "sqlite_exact_fallback")
        self.assertTrue(result["results"])
        self.assertTrue(any("RAM" in item["content"] for item in result["results"]))

    def test_refuses_semantic_search_without_independent_calibration(self):
        self.calibration_path.write_text(json.dumps({
            "schema_version": 1, "calibrations": []
        }), encoding="utf-8")
        with self.assertRaises(project_semantic.ProjectSemanticError) as error:
            self.index.search(
                lexical_index_path=self.lexical_path,
                snapshot=self.snapshot,
                query="RAM context",
            )
        self.assertEqual(error.exception.code, "semantic_calibration_file_invalid")


@unittest.skipUnless(vector_ann.available(), "optional hnswlib/numpy backend is not installed")
class VectorAnnTests(unittest.TestCase):
    def test_hnsw_index_returns_nearest_cosine_candidates(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "vectors.hnsw"
            entries = [
                (identifier, [1.0, 0.0, 0.0] if identifier < 32 else [0.0, 1.0, 0.0])
                for identifier in range(64)
            ]
            vector_ann.build_index(path, entries, dimensions=3, count=64)
            result = vector_ann.query_index(
                path, [1.0, 0.0, 0.0], count=64, limit=4
            )
            self.assertTrue(result)
            self.assertTrue(all(identifier < 32 for identifier, _score in result[:4]))
            self.assertTrue(all(score > 0.99 for _identifier, score in result[:4]))


if __name__ == "__main__":
    unittest.main()
