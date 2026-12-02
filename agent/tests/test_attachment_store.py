from concurrent.futures import ThreadPoolExecutor
import base64
import os
import stat
import tempfile
import threading
import unittest
from pathlib import Path

from attachment_store import AttachmentStore, AttachmentStoreError


def encode(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


class AttachmentStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "state" / "attachments"
        self.store = AttachmentStore(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def ingest(self, *, filename="notes.md", content=b"texto local", conversation_id="conversation-001"):
        return self.store.ingest_base64(conversation_id=conversation_id, filename=filename, content_base64=encode(content))

    def test_ingest_stores_private_source_and_manifest_with_hash(self):
        manifest = self.ingest()
        self.assertEqual(manifest["status"], "accepted")
        self.assertEqual(manifest["coverage"], "none")
        self.assertEqual(manifest["trust"], "untrusted_document_data")
        self.assertEqual(self.store.read_source(attachment_id=manifest["attachment_id"], conversation_id="conversation-001"), b"texto local")
        directory = self.root / manifest["attachment_id"]
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((directory / "source.bin").stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE((directory / "manifest.json").stat().st_mode), 0o600)

    def test_rejects_invalid_base64(self):
        with self.assertRaises(AttachmentStoreError) as error:
            self.store.ingest_base64(conversation_id="conversation-001", filename="a.txt", content_base64="%%%")
        self.assertEqual(error.exception.code, "invalid_base64")

    def test_rejects_empty_content(self):
        with self.assertRaises(AttachmentStoreError) as error:
            self.store.ingest_base64(conversation_id="conversation-001", filename="a.txt", content_base64="")
        self.assertEqual(error.exception.code, "invalid_file_content")

    def test_rejects_oversized_file_before_storage(self):
        store = AttachmentStore(self.root, max_file_bytes=4)
        with self.assertRaises(AttachmentStoreError) as error:
            store.ingest_base64(conversation_id="conversation-001", filename="a.txt", content_base64=encode(b"12345"))
        self.assertEqual(error.exception.code, "file_too_large")
        self.assertFalse(self.root.exists())

    def test_rejects_extension_outside_allowlist(self):
        with self.assertRaises(AttachmentStoreError) as error:
            self.ingest(filename="payload.pdf")
        self.assertEqual(error.exception.code, "file_type_not_allowed")

    def test_rejects_path_traversal_filename(self):
        with self.assertRaises(AttachmentStoreError) as error:
            self.ingest(filename="../notes.txt")
        self.assertEqual(error.exception.code, "invalid_filename")

    def test_rejects_backslash_filename(self):
        with self.assertRaises(AttachmentStoreError) as error:
            self.ingest(filename="..\\notes.txt")
        self.assertEqual(error.exception.code, "invalid_filename")

    def test_rejects_invalid_utf8(self):
        with self.assertRaises(AttachmentStoreError) as error:
            self.ingest(content=b"\xff\xfe\x81")
        self.assertEqual(error.exception.code, "invalid_text_encoding")

    def test_rejects_binary_nul(self):
        with self.assertRaises(AttachmentStoreError) as error:
            self.ingest(content=b"text\x00payload")
        self.assertEqual(error.exception.code, "binary_content_not_supported")

    def test_conversation_ownership_blocks_read_and_delete(self):
        manifest = self.ingest()
        attachment_id = manifest["attachment_id"]
        with self.assertRaises(AttachmentStoreError):
            self.store.read_source(attachment_id=attachment_id, conversation_id="conversation-002")
        with self.assertRaises(AttachmentStoreError):
            self.store.delete(attachment_id=attachment_id, conversation_id="conversation-002")
        self.assertTrue((self.root / attachment_id / "source.bin").exists())

    def test_rejects_symlink_attachment_directory(self):
        self.root.mkdir(parents=True)
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        (outside / "manifest.json").write_text("{}", encoding="utf-8")
        (self.root / ("a" * 32)).symlink_to(outside, target_is_directory=True)
        with self.assertRaises(AttachmentStoreError):
            self.store.get_manifest(attachment_id="a" * 32, conversation_id="conversation-001")
        self.assertTrue((outside / "manifest.json").exists())

    def test_rejects_symlink_source_file(self):
        manifest = self.ingest()
        source = self.root / manifest["attachment_id"] / "source.bin"
        source.unlink()
        outside = Path(self.temp.name) / "outside.bin"
        outside.write_bytes(b"outside")
        source.symlink_to(outside)
        with self.assertRaises(AttachmentStoreError):
            self.store.read_source(attachment_id=manifest["attachment_id"], conversation_id="conversation-001")
        self.assertEqual(outside.read_bytes(), b"outside")

    def test_rejects_symlink_manifest(self):
        manifest = self.ingest()
        manifest_path = self.root / manifest["attachment_id"] / "manifest.json"
        manifest_path.unlink()
        outside = Path(self.temp.name) / "manifest.json"
        outside.write_text("{}", encoding="utf-8")
        manifest_path.symlink_to(outside)
        with self.assertRaises(AttachmentStoreError):
            self.store.get_manifest(attachment_id=manifest["attachment_id"], conversation_id="conversation-001")
        self.assertEqual(outside.read_text(encoding="utf-8"), "{}")

    def test_accepts_utf8_bom_without_mutating_original_bytes(self):
        original = b"\xef\xbb\xbfconteudo"
        manifest = self.ingest(filename="bom.txt", content=original)
        self.assertEqual(self.store.read_source(attachment_id=manifest["attachment_id"], conversation_id="conversation-001"), original)

    def test_rejects_control_characters_in_conversation_id(self):
        with self.assertRaises(AttachmentStoreError) as error:
            self.store.ingest_base64(conversation_id="bad\nconversation", filename="a.txt", content_base64=encode(b"x"))
        self.assertEqual(error.exception.code, "invalid_conversation_id")

    def test_detects_source_tampering(self):
        manifest = self.ingest()
        source = self.root / manifest["attachment_id"] / "source.bin"
        source.write_bytes(b"alterado")
        with self.assertRaises(AttachmentStoreError) as error:
            self.store.read_source(attachment_id=manifest["attachment_id"], conversation_id="conversation-001")
        self.assertEqual(error.exception.code, "attachment_integrity_mismatch")

    def test_deletes_only_selected_attachment(self):
        first = self.ingest(filename="first.txt")
        second = self.ingest(filename="second.txt")
        self.assertTrue(self.store.delete(attachment_id=first["attachment_id"], conversation_id="conversation-001"))
        with self.assertRaises(AttachmentStoreError):
            self.store.get_manifest(attachment_id=first["attachment_id"], conversation_id="conversation-001")
        self.assertTrue(self.store.read_source(attachment_id=second["attachment_id"], conversation_id="conversation-001"))

    def test_delete_is_idempotent_for_concurrent_retries(self):
        manifest = self.ingest(filename="concurrent.txt")
        attachment_id = manifest["attachment_id"]
        barrier = threading.Barrier(2)

        def delete_same_attachment():
            barrier.wait(timeout=5)
            return self.store.delete(
                attachment_id=attachment_id,
                conversation_id="conversation-001",
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(delete_same_attachment) for _ in range(2)]
            outcomes = [future.result(timeout=10) for future in futures]

        self.assertCountEqual(outcomes, [True, False])
        self.assertFalse((self.root / attachment_id).exists())

    def test_enforces_per_conversation_attachment_limit(self):
        store = AttachmentStore(self.root, max_attachments_per_conversation=1)
        store.ingest_base64(conversation_id="conversation-001", filename="one.txt", content_base64=encode(b"1"))
        with self.assertRaises(AttachmentStoreError) as error:
            store.ingest_base64(conversation_id="conversation-001", filename="two.txt", content_base64=encode(b"2"))
        self.assertEqual(error.exception.code, "conversation_attachment_limit_reached")
        other = store.ingest_base64(conversation_id="conversation-002", filename="two.txt", content_base64=encode(b"2"))
        self.assertEqual(other["conversation_id"], "conversation-002")

    def test_prunes_expired_attachments(self):
        store = AttachmentStore(self.root, retention_seconds=0)
        manifest = store.ingest_base64(conversation_id="conversation-001", filename="old.txt", content_base64=encode(b"x"))
        self.assertEqual(store.prune_expired(), 1)
        self.assertFalse((self.root / manifest["attachment_id"]).exists())

    def test_expired_attachment_is_removed_and_rejected_on_access(self):
        store = AttachmentStore(self.root, retention_seconds=0)
        manifest = store.ingest_base64(
            conversation_id="conversation-001",
            filename="expired.txt",
            content_base64=encode(b"expires immediately"),
        )
        with self.assertRaises(AttachmentStoreError) as error:
            store.get_manifest(
                attachment_id=manifest["attachment_id"],
                conversation_id="conversation-001",
            )
        self.assertEqual(error.exception.code, "attachment_expired")
        self.assertFalse((self.root / manifest["attachment_id"]).exists())

    def test_rejects_invalid_attachment_id(self):
        with self.assertRaises(AttachmentStoreError) as error:
            self.store.get_manifest(attachment_id="../outside", conversation_id="conversation-001")
        self.assertEqual(error.exception.code, "invalid_attachment_id")


if __name__ == "__main__":
    unittest.main()
