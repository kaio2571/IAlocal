import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import artifact_integrity


def git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


class ArtifactIntegrityTests(unittest.TestCase):
    def test_source_sha256_is_verified_against_upstream_digest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = b"valid model config"
            (root / "config.json").write_bytes(data)
            result = artifact_integrity.verify_source_files(root, [{
                "path": "config.json",
                "size_bytes": len(data),
                "source_sha256": hashlib.sha256(data).hexdigest(),
            }])
            self.assertTrue(result["ok"])
            self.assertEqual(result["verified_files"], 1)

    def test_same_size_tampering_is_rejected_by_source_sha256(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "config.json").write_bytes(b"safe bytes")
            result = artifact_integrity.verify_source_files(root, [{
                "path": "config.json",
                "size_bytes": len(b"safe bytes"),
                "source_sha256": hashlib.sha256(b"good bytes").hexdigest(),
            }])
            self.assertFalse(result["ok"])
            self.assertEqual(result["mismatches"][0]["kind"], "sha256")

    def test_small_non_weight_files_can_fall_back_to_git_blob_sha1(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = b"small json"
            (root / "config.json").write_bytes(data)
            result = artifact_integrity.verify_source_files(root, [{
                "path": "config.json",
                "size_bytes": len(data),
                "source_git_blob_sha1": git_blob_sha1(data),
            }])
            self.assertTrue(result["ok"])
            self.assertEqual(result["files"][0]["source_algorithm"], "git_blob_sha1")

    def test_model_weight_must_have_source_sha256_not_only_git_blob_sha1(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = b"weight bytes"
            (root / "weights.safetensors").write_bytes(data)
            result = artifact_integrity.verify_source_files(root, [{
                "path": "weights.safetensors",
                "size_bytes": len(data),
                "source_git_blob_sha1": git_blob_sha1(data),
            }])
            self.assertFalse(result["ok"])
            self.assertEqual(result["source_digest_unavailable"], ["weights.safetensors"])

    def test_manifest_writer_verifies_source_digest_during_single_directory_walk(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            original = b"original model bytes"
            (root / "weights.safetensors").write_bytes(original)
            manifest = artifact_integrity.write_directory_manifest(
                root,
                source_info={"provider": "huggingface", "revision": "rev-1"},
                source_files=[{
                    "path": "weights.safetensors",
                    "size_bytes": len(original),
                    "source_sha256": hashlib.sha256(original).hexdigest(),
                }],
            )
            self.assertTrue(manifest["source_integrity_verified"])
            proof = manifest["source_verification"]["files"][0]
            self.assertEqual(proof["source_algorithm"], "sha256")
            self.assertEqual(proof["local_sha256"], hashlib.sha256(original).hexdigest())

    def test_manifest_writer_rejects_same_size_source_tampering(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "weights.safetensors").write_bytes(b"bad bytes!")
            expected = b"good bytes"
            with self.assertRaises(artifact_integrity.IntegrityError) as raised:
                artifact_integrity.write_directory_manifest(
                    root,
                    source_files=[{
                        "path": "weights.safetensors",
                        "size_bytes": len(expected),
                        "source_sha256": hashlib.sha256(expected).hexdigest(),
                    }],
                )
            self.assertEqual(raised.exception.code, "source_sha256_mismatch")
            self.assertFalse((root / artifact_integrity.MANIFEST_FILENAME).exists())

    def test_manifest_writer_records_small_git_blob_source_proof(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = b"small text config"
            (root / "config.json").write_bytes(data)
            manifest = artifact_integrity.write_directory_manifest(
                root,
                source_files=[{
                    "path": "config.json",
                    "size_bytes": len(data),
                    "source_git_blob_sha1": git_blob_sha1(data),
                }],
            )
            proof = manifest["source_verification"]["files"][0]
            self.assertEqual(proof["source_algorithm"], "git_blob_sha1")
            self.assertTrue(manifest["source_integrity_verified"])
            verified = artifact_integrity.verify_directory_manifest(root)
            self.assertTrue(verified["source_integrity_verified"])

    def test_manifest_writer_verifies_source_digest_during_one_pass(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = b"weights with upstream digest"
            (root / "weights.safetensors").write_bytes(data)
            manifest = artifact_integrity.write_directory_manifest(
                root,
                source_info={"provider": "huggingface", "revision": "immutable-revision"},
                source_files=[{
                    "path": "weights.safetensors",
                    "size_bytes": len(data),
                    "source_sha256": hashlib.sha256(data).hexdigest(),
                }],
            )
            self.assertTrue(manifest["source_integrity_verified"])
            proof = manifest["source_verification"]["files"][0]
            self.assertEqual(proof["source_algorithm"], "sha256")
            self.assertEqual(proof["source_digest"], hashlib.sha256(data).hexdigest())

    def test_manifest_writer_rejects_same_size_tampering_before_publish(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "weights.safetensors").write_bytes(b"evil weights")
            expected = b"good weights"
            with self.assertRaises(artifact_integrity.IntegrityError) as raised:
                artifact_integrity.write_directory_manifest(
                    root,
                    source_files=[{
                        "path": "weights.safetensors",
                        "size_bytes": len(expected),
                        "source_sha256": hashlib.sha256(expected).hexdigest(),
                    }],
                )
            self.assertEqual(raised.exception.code, "source_sha256_mismatch")
            self.assertFalse((root / artifact_integrity.MANIFEST_FILENAME).exists())

    def test_directory_manifest_records_both_local_and_source_integrity(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = b"weight payload"
            (root / "weights.safetensors").write_bytes(data)
            manifest = artifact_integrity.write_directory_manifest(
                root,
                source_info={"provider": "huggingface", "revision": "immutable-revision"},
                source_files=[{
                    "path": "weights.safetensors",
                    "size_bytes": len(data),
                    "source_sha256": hashlib.sha256(data).hexdigest(),
                }],
            )
            verified = artifact_integrity.verify_directory_manifest(root)
            self.assertTrue(manifest["source_integrity_verified"])
            self.assertTrue(verified["ok"])
            self.assertTrue(verified["source_integrity_verified"])

    def test_source_verified_manifest_rejects_unplanned_extra_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = b"expected weights"
            (root / "weights.safetensors").write_bytes(data)
            (root / "stale-weight.safetensors").write_bytes(b"stale bytes")
            with self.assertRaises(artifact_integrity.IntegrityError) as raised:
                artifact_integrity.write_directory_manifest(
                    root,
                    source_files=[{
                        "path": "weights.safetensors",
                        "size_bytes": len(data),
                        "source_sha256": hashlib.sha256(data).hexdigest(),
                    }],
                )
            self.assertEqual(raised.exception.code, "source_unplanned_file")
            self.assertFalse((root / artifact_integrity.MANIFEST_FILENAME).exists())

    def test_manifest_without_upstream_file_hashes_never_claims_source_verified(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "asset.bin").write_bytes(b"asset")
            manifest = artifact_integrity.write_directory_manifest(
                root, source_verification={"ok": True, "files": []}
            )
            verified = artifact_integrity.verify_directory_manifest(root)
            self.assertFalse(manifest["source_integrity_verified"])
            self.assertFalse(verified["source_integrity_verified"])

    def test_deep_manifest_verification_detects_unmanifested_file_added_after_publication(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = b"verified weights"
            (root / "weights.safetensors").write_bytes(data)
            artifact_integrity.write_directory_manifest(
                root,
                source_files=[{
                    "path": "weights.safetensors",
                    "size_bytes": len(data),
                    "source_sha256": hashlib.sha256(data).hexdigest(),
                }],
            )
            (root / "unexpected.bin").write_bytes(b"extra")
            result = artifact_integrity.verify_directory_manifest(root)
            self.assertFalse(result["ok"])
            self.assertFalse(result["source_integrity_verified"])
            self.assertIn("unexpected.bin", result["mismatches"])

    def test_local_manifest_detects_post_publication_modification(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "asset.bin").write_bytes(b"original")
            artifact_integrity.write_directory_manifest(
                root, source_verification={"ok": True, "sources": []}
            )
            (root / "asset.bin").write_bytes(b"changed!")
            result = artifact_integrity.verify_directory_manifest(root)
            self.assertFalse(result["ok"])
            self.assertIn("asset.bin", result["mismatches"])

    def test_directory_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            target = base / "real"
            target.mkdir()
            link = base / "link"
            try:
                link.symlink_to(target, target_is_directory=True)
            except OSError:
                self.skipTest("symlinks are unavailable")
            with self.assertRaises(artifact_integrity.IntegrityError):
                artifact_integrity.write_directory_manifest(link)


if __name__ == "__main__":
    unittest.main()
