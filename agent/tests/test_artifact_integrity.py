# SPDX-License-Identifier: GPL-2.0-only
"""Tests for atomic model artifact staging, SHA-256 verification, manifests, and rollback."""
from __future__ import annotations

import hashlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parents[1]
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

import artifact_integrity  # noqa: E402


class ArtifactIntegrityTests(unittest.TestCase):
    def test_stage_publish_verify_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            dest = root / "model.gguf"
            v1_bytes = b"version-1-weights-data"
            v1_sha = hashlib.sha256(v1_bytes).hexdigest()

            m1 = artifact_integrity.stage_and_publish_file(
                io.BytesIO(v1_bytes),
                dest,
                expected_sha256=v1_sha,
                metadata={"revision": "rev1"},
            )
            self.assertTrue(m1["verified"])
            self.assertEqual(m1["sha256"], v1_sha)
            self.assertEqual(dest.read_bytes(), v1_bytes)
            self.assertTrue(artifact_integrity.file_manifest_path(dest).is_file())
            self.assertEqual(list(root.glob("*.part.*")), [])

            # Mismatched SHA-256 must reject without corrupting existing file
            with self.assertRaises(artifact_integrity.IntegrityError) as ctx:
                artifact_integrity.stage_and_publish_file(
                    io.BytesIO(b"corrupted-payload"),
                    dest,
                    expected_sha256="0" * 64,
                )
            self.assertEqual(ctx.exception.code, "sha256_mismatch")
            self.assertEqual(dest.read_bytes(), v1_bytes)
            self.assertEqual(list(root.glob("*.part.*")), [])

            # Publish v2 and roll back to v1
            v2_bytes = b"version-2-weights-data-updated"
            v2_sha = hashlib.sha256(v2_bytes).hexdigest()
            m2 = artifact_integrity.stage_and_publish_file(
                io.BytesIO(v2_bytes),
                dest,
                expected_sha256=v2_sha,
                metadata={"revision": "rev2"},
            )
            self.assertTrue(m2["backup_available"])
            self.assertEqual(dest.read_bytes(), v2_bytes)

            rb = artifact_integrity.rollback_file(dest)
            self.assertEqual(rb["status"], "rolled_back")
            self.assertEqual(rb["sha256"], v1_sha)
            self.assertEqual(dest.read_bytes(), v1_bytes)

            # Second rollback without backup must fail cleanly
            with self.assertRaises(artifact_integrity.IntegrityError) as ctx2:
                artifact_integrity.rollback_file(dest)
            self.assertEqual(ctx2.exception.code, "rollback_unavailable")

    def test_directory_manifest_and_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            model_dir = Path(tmpdir) / "voice-model"
            (model_dir / "sub").mkdir(parents=True)
            (model_dir / "weights.onnx").write_bytes(b"onnx-binary-content")
            (model_dir / "sub" / "config.json").write_text('{"sample_rate": 22050}', encoding="utf-8")

            manifest = artifact_integrity.write_directory_manifest(
                model_dir, source_info={"repo_id": "test/voice", "revision": "abc123"}
            )
            self.assertEqual(manifest["file_count"], 2)
            self.assertTrue((model_dir / artifact_integrity.MANIFEST_FILENAME).is_file())

            report = artifact_integrity.verify_directory_manifest(model_dir)
            self.assertTrue(report["ok"])
            self.assertEqual(report["verified_files"], 2)

            # Tamper with one file
            (model_dir / "weights.onnx").write_bytes(b"tampered!")
            bad_report = artifact_integrity.verify_directory_manifest(model_dir)
            self.assertFalse(bad_report["ok"])
            self.assertEqual(len(bad_report["mismatches"]), 1)
            self.assertEqual(bad_report["mismatches"][0]["path"], "weights.onnx")


if __name__ == "__main__":
    unittest.main()
