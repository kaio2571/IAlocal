import hashlib
import os
import struct
import sys
import tempfile
from unittest import mock
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gguf_inspector
import gguf_integrity


def _gguf_string(value: str) -> bytes:
    raw = value.encode("utf-8")
    return struct.pack("<Q", len(raw)) + raw


def _kv_string(key: str, value: str) -> bytes:
    return _gguf_string(key) + struct.pack("<I", 8) + _gguf_string(value)


def _gguf_payload(size: int = 0) -> bytes:
    metadata = _kv_string("general.architecture", "test")
    header = b"GGUF" + struct.pack("<IQQ", 3, 0, 1) + metadata
    return header + (b"\x5a" * size)


class GGUFIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "models"
        self.root.mkdir()
        self.ai_root = Path(self.temporary.name) / "AI"
        self.model_dir = self.root / "small-model"
        self.model_dir.mkdir()
        self.model = self.model_dir / "small-model.gguf"
        self.payload = _gguf_payload(1024 * 1024)
        self.model.write_bytes(self.payload)
        self.manager = gguf_integrity.GGUFIntegrityJobManager(self.ai_root)

    def tearDown(self):
        self.temporary.cleanup()

    def test_atomic_state_publication_keeps_private_mode_without_post_replace_chmod(self):
        path = self.ai_root / "state.json"
        with mock.patch.object(
            gguf_integrity.os,
            "chmod",
            side_effect=AssertionError("state publication must not chmod after atomic replace"),
        ):
            gguf_integrity._atomic_json(path, {"status": "completed"})
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_hash_creates_local_baseline_without_claiming_origin(self):
        result = gguf_integrity.compute_gguf_integrity(self.model, [self.root])
        self.assertEqual(result["algorithm"], "SHA-256")
        self.assertEqual(result["shard_count"], 1)
        self.assertEqual(result["files"][0]["sha256"], hashlib.sha256(self.payload).hexdigest())
        self.assertEqual(result["origin"]["origin"], "unknown")
        self.assertEqual(result["origin"]["provenance_status"], "not_recorded")

    def test_repeat_hash_matches_local_baseline_and_detects_changed_bytes(self):
        first = self.manager.start(self.model, [self.root])
        completed = self._wait(first["job_id"])
        self.assertEqual(completed["status"], "completed")
        self.assertEqual(completed["result"]["integrity_status"], "baseline_created")
        second = self.manager.start(self.model, [self.root])
        second_done = self._wait(second["job_id"])
        self.assertEqual(second_done["result"]["integrity_status"], "matches_previous_baseline")
        self.model.write_bytes(self.payload + b"changed")
        third = self.manager.start(self.model, [self.root])
        third_done = self._wait(third["job_id"])
        self.assertEqual(third_done["result"]["integrity_status"], "different_from_previous_baseline")
        self.assertTrue(self.manager.manifest_dir.is_relative_to(self.ai_root / "Models" / "Integrity"))
        manifest = next(self.manager.manifest_dir.glob("*.json"))
        record = gguf_integrity._read_json(manifest)
        self.assertEqual(record["baseline"]["aggregate_sha256"], completed["result"]["aggregate_sha256"])
        self.assertNotEqual(record["latest"]["aggregate_sha256"], record["baseline"]["aggregate_sha256"])

    def test_hash_rejects_path_outside_roots_and_symlinks(self):
        outside = Path(self.temporary.name) / "outside.gguf"
        outside.write_bytes(self.payload)
        with self.assertRaises(gguf_inspector.GGUFInspectionError):
            gguf_integrity.compute_gguf_integrity(outside, [self.root])
        link = self.model_dir / "linked.gguf"
        link.symlink_to(outside)
        with self.assertRaises(gguf_inspector.GGUFInspectionError):
            gguf_integrity.compute_gguf_integrity(link, [self.root])

    def test_detects_file_replaced_during_hash_without_committing_baseline(self):
        large = self.model_dir / "changing.gguf"
        large.write_bytes(_gguf_payload(gguf_integrity.CHUNK_BYTES * 2))
        changed = {"done": False}
        def progress(done, total, shard):
            if not changed["done"]:
                changed["done"] = True
                replacement = self.model_dir / "replacement.tmp"
                replacement.write_bytes(_gguf_payload(32))
                os.replace(replacement, large)
        with self.assertRaisesRegex(gguf_integrity.GGUFIntegrityError, "gguf_file_changed_during_hash"):
            gguf_integrity.compute_gguf_integrity(large, [self.root], progress=progress)
        self.assertFalse(self.manager.manifest_dir.exists())

    def test_job_manager_exposes_progress_and_can_cancel(self):
        large = self.model_dir / "large.gguf"
        large.write_bytes(_gguf_payload(gguf_integrity.CHUNK_BYTES * 4))
        started = self.manager.start(large, [self.root])
        self.assertIn(started["status"], {"queued", "running"})
        cancelled = self.manager.cancel(started["job_id"])
        self.assertIn(cancelled["status"], {"cancelling", "running", "queued", "completed"})
        completed = self._wait(started["job_id"])
        self.assertIn(completed["status"], {"cancelled", "completed"})

    def _wait(self, job_id):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            state = self.manager.status(job_id)
            if state["status"] not in gguf_integrity.ACTIVE_STATES:
                return state
            time.sleep(0.02)
        self.fail("GGUF integrity job did not terminate in time")


if __name__ == "__main__":
    unittest.main()
