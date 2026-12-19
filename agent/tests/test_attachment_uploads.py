import hashlib
import io
from concurrent.futures import ThreadPoolExecutor
import json
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import attachment_store
import attachment_uploads


class BinaryAttachmentUploadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "state" / "attachments"
        self.store = attachment_store.AttachmentStore(self.root)
        self.manager = attachment_uploads.BinaryAttachmentUploadManager(
            self.store, chunk_size=4, max_file_bytes=64,
            conversation_quota_bytes=64, disk_reserve_bytes=0,
        )
        self.conversation_id = "conversation-binary-001"

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def checksum(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    def init(self, data: bytes, filename: str = "notes.txt"):
        return self.manager.init_upload(
            conversation_id=self.conversation_id,
            filename=filename,
            size_bytes=len(data),
        )

    def put(self, upload_id: str, index: int, data: bytes, conversation_id: str | None = None):
        return self.manager.put_chunk(
            upload_id,
            conversation_id=conversation_id or self.conversation_id,
            index=index,
            content_length=len(data),
            expected_sha256=self.checksum(data),
            stream=io.BytesIO(data),
        )

    def send_all(self, upload_id: str, data: bytes):
        chunk_size = self.manager.chunk_size
        for index, start in enumerate(range(0, len(data), chunk_size)):
            self.put(upload_id, index, data[start:start + chunk_size])

    def test_out_of_order_chunks_complete_and_preserve_original_bytes(self):
        original = "Olá, Zyphon — conteúdo integral.".encode("utf-8")
        created = self.init(original)
        upload_id = created["upload_id"]
        self.assertEqual(created["chunk_size"], 4)
        self.assertEqual(created["total_chunks"], (len(original) + 3) // 4)

        chunks = [original[start:start + 4] for start in range(0, len(original), 4)]
        order = list(reversed(range(len(chunks))))
        for index in order:
            self.put(upload_id, index, chunks[index])

        status = self.manager.status(upload_id, conversation_id=self.conversation_id)
        self.assertEqual(status["missing_chunks"], [])
        self.assertEqual(status["received_bytes"], len(original))

        result = self.manager.complete(upload_id, conversation_id=self.conversation_id)
        attachment = result["attachment"]
        self.assertEqual(attachment["size_bytes"], len(original))
        self.assertEqual(attachment["sha256"], self.checksum(original))
        self.assertEqual(attachment["ingest_transport"], "resumable_binary_chunks")
        self.assertEqual(
            self.store.read_source(
                attachment_id=attachment["attachment_id"],
                conversation_id=self.conversation_id,
            ),
            original,
        )
        self.assertEqual(self.store.conversation_usage(self.conversation_id), (1, len(original)))

    def test_status_reports_missing_chunks_and_resume_sends_only_missing(self):
        original = b"abcdefghij"
        created = self.init(original)
        upload_id = created["upload_id"]
        self.put(upload_id, 0, original[0:4])
        self.put(upload_id, 2, original[8:10])
        status = self.manager.status(upload_id, conversation_id=self.conversation_id)
        self.assertEqual(status["missing_chunks"], [1])
        self.assertEqual(status["received_chunk_hashes"], {
            "0": self.checksum(original[0:4]),
            "2": self.checksum(original[8:10]),
        })

        self.put(upload_id, 1, original[4:8])
        complete = self.manager.complete(upload_id, conversation_id=self.conversation_id)
        self.assertEqual(
            self.store.read_source(
                attachment_id=complete["attachment"]["attachment_id"],
                conversation_id=self.conversation_id,
            ),
            original,
        )

    def test_distinct_chunks_can_be_received_concurrently(self):
        original = b"abcdefghijklmnopqrstuvwx"
        created = self.init(original)
        upload_id = created["upload_id"]
        chunks = [
            (index, original[start:start + self.manager.chunk_size])
            for index, start in enumerate(range(0, len(original), self.manager.chunk_size))
        ]
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda pair: self.put(upload_id, pair[0], pair[1]), chunks))
        self.assertEqual(len(results), len(chunks))
        status = self.manager.status(upload_id, conversation_id=self.conversation_id)
        self.assertEqual(status["missing_chunks"], [])
        completed = self.manager.complete(upload_id, conversation_id=self.conversation_id)
        self.assertEqual(
            self.store.read_source(
                attachment_id=completed["attachment"]["attachment_id"],
                conversation_id=self.conversation_id,
            ),
            original,
        )

    def test_repeated_identical_chunk_is_idempotent(self):
        original = b"abcdefgh"
        created = self.init(original)
        upload_id = created["upload_id"]
        first = self.put(upload_id, 0, original[:4])
        repeated = self.put(upload_id, 0, original[:4])
        self.assertFalse(first["duplicate"])
        self.assertTrue(repeated["duplicate"])
        self.assertEqual(repeated["received_bytes"], 4)

    def test_chunk_conflict_is_rejected_without_overwriting_received_data(self):
        created = self.init(b"abcdefgh")
        upload_id = created["upload_id"]
        self.put(upload_id, 0, b"abcd")
        with self.assertRaises(attachment_uploads.UploadError) as error:
            self.put(upload_id, 0, b"wxyz")
        self.assertEqual(error.exception.code, "upload_chunk_conflict")
        part = self.manager._session_dir(upload_id) / "part-000000.bin"
        self.assertEqual(part.read_bytes(), b"abcd")

    def test_orphaned_chunk_file_is_reconciled_after_manifest_write_interruption(self):
        created = self.init(b"abcdefgh")
        upload_id = created["upload_id"]
        directory = self.manager._session_dir(upload_id)
        (directory / "part-000000.bin").write_bytes(b"abcd")
        self.put(upload_id, 0, b"abcd")
        status = self.manager.status(upload_id, conversation_id=self.conversation_id)
        self.assertEqual(status["received_chunks"], [0])
        self.assertEqual(status["received_bytes"], 4)

    def test_metadata_for_missing_chunk_file_is_repaired_by_retry(self):
        created = self.init(b"abcdefgh")
        upload_id = created["upload_id"]
        self.put(upload_id, 0, b"abcd")
        (self.manager._session_dir(upload_id) / "part-000000.bin").unlink()
        repaired = self.put(upload_id, 0, b"abcd")
        self.assertFalse(repaired["duplicate"])
        self.assertEqual(
            self.manager.status(upload_id, conversation_id=self.conversation_id)["received_bytes"],
            4,
        )

    def test_bad_chunk_checksum_is_rejected_and_not_recorded(self):
        created = self.init(b"abcd")
        with self.assertRaises(attachment_uploads.UploadError) as error:
            self.manager.put_chunk(
                created["upload_id"], conversation_id=self.conversation_id,
                index=0, content_length=4, expected_sha256="0" * 64,
                stream=io.BytesIO(b"abcd"),
            )
        self.assertEqual(error.exception.code, "chunk_checksum_mismatch")
        self.assertEqual(
            self.manager.status(created["upload_id"], conversation_id=self.conversation_id)["received_chunks"],
            [],
        )

    def test_completion_rejects_missing_chunks(self):
        created = self.init(b"abcdefgh")
        self.put(created["upload_id"], 0, b"abcd")
        with self.assertRaises(attachment_uploads.UploadError) as error:
            self.manager.complete(created["upload_id"], conversation_id=self.conversation_id)
        self.assertEqual(error.exception.code, "upload_chunks_missing")

    def test_upload_ownership_is_conversation_scoped(self):
        created = self.init(b"private")
        with self.assertRaises(attachment_uploads.UploadError) as error:
            self.manager.status(created["upload_id"], conversation_id="another-conversation")
        self.assertEqual(error.exception.status, 404)

    def test_exactly_one_hundred_mib_upload_can_be_initialized_without_allocating_file_bytes(self):
        manager = attachment_uploads.BinaryAttachmentUploadManager(
            self.store, chunk_size=attachment_uploads.DEFAULT_CHUNK_BYTES,
            max_file_bytes=attachment_uploads.MAX_UPLOAD_BYTES,
            conversation_quota_bytes=attachment_uploads.MAX_UPLOAD_BYTES,
            disk_reserve_bytes=0,
        )
        with mock.patch.object(attachment_uploads.shutil, "disk_usage", return_value=mock.Mock(free=2 * 1024**3)):
            created = manager.init_upload(
                conversation_id=self.conversation_id,
                filename="large.txt",
                size_bytes=attachment_uploads.MAX_UPLOAD_BYTES,
            )
        self.assertEqual(created["size_bytes"], 100 * 1024 * 1024)
        self.assertEqual(created["chunk_size"], 4 * 1024 * 1024)
        self.assertEqual(created["total_chunks"], 25)
        manager.cancel(created["upload_id"], conversation_id=self.conversation_id)

    def test_corrupt_manifest_fails_closed_during_quota_reservation(self):
        created = self.manager.init_upload(
            conversation_id=self.conversation_id, filename="first.txt", size_bytes=8
        )
        manifest_path = self.manager._session_dir(created["upload_id"]) / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["received_bytes"] = 1
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(attachment_uploads.UploadError) as error:
            self.manager.init_upload(
                conversation_id=self.conversation_id, filename="second.txt", size_bytes=4
            )
        self.assertEqual(error.exception.code, "upload_manifest_invalid")

    def test_rejects_file_above_one_hundred_mib_before_reserving_storage(self):
        manager = attachment_uploads.BinaryAttachmentUploadManager(
            self.store, disk_reserve_bytes=0
        )
        with self.assertRaises(attachment_uploads.UploadError) as error:
            manager.init_upload(
                conversation_id=self.conversation_id,
                filename="large.txt",
                size_bytes=attachment_uploads.MAX_UPLOAD_BYTES + 1,
            )
        self.assertEqual(error.exception.code, "file_too_large")
        self.assertEqual(list(self.root.iterdir()) if self.root.exists() else [], [])

    def test_conversation_quota_reserves_incomplete_uploads(self):
        first = self.manager.init_upload(
            conversation_id=self.conversation_id, filename="first.txt", size_bytes=40
        )
        self.assertEqual(first["status"], "uploading")
        with self.assertRaises(attachment_uploads.UploadError) as error:
            self.manager.init_upload(
                conversation_id=self.conversation_id, filename="second.txt", size_bytes=30
            )
        self.assertEqual(error.exception.code, "conversation_storage_limit_reached")

    def test_invalid_utf8_is_rejected_at_finalization(self):
        original = b"\xff\xfe\x81"
        created = self.init(original)
        self.send_all(created["upload_id"], original)
        with self.assertRaises(attachment_uploads.UploadError) as error:
            self.manager.complete(created["upload_id"], conversation_id=self.conversation_id)
        self.assertEqual(error.exception.code, "invalid_text_encoding")

    def test_binary_nul_is_rejected_at_finalization(self):
        original = b"text\x00payload"
        created = self.init(original)
        self.send_all(created["upload_id"], original)
        with self.assertRaises(attachment_uploads.UploadError) as error:
            self.manager.complete(created["upload_id"], conversation_id=self.conversation_id)
        self.assertEqual(error.exception.code, "binary_content_not_supported")

    def test_pdf_binary_upload_preserves_original_bytes_and_hash(self):
        original = b"%PDF-1.7\\n1 0 obj\\n<< /Length 2 >>\\nstream\\n\\x00\\xff\\nendstream"
        created = self.init(original, filename="manual.pdf")
        self.send_all(created["upload_id"], original)
        result = self.manager.complete(
            created["upload_id"], conversation_id=self.conversation_id
        )
        attachment = result["attachment"]
        self.assertEqual(attachment["extension"], ".pdf")
        self.assertEqual(attachment["sha256"], self.checksum(original))
        self.assertEqual(
            self.store.read_source(
                attachment_id=attachment["attachment_id"],
                conversation_id=self.conversation_id,
            ),
            original,
        )

    def test_pdf_binary_upload_still_checks_media_signature(self):
        original = b"not-a-pdf\\x00payload"
        created = self.init(original, filename="manual.pdf")
        self.send_all(created["upload_id"], original)
        with self.assertRaises(attachment_uploads.UploadError) as error:
            self.manager.complete(
                created["upload_id"], conversation_id=self.conversation_id
            )
        self.assertEqual(error.exception.code, "invalid_media_signature")

    def test_cancel_removes_only_incomplete_upload_session(self):
        created = self.init(b"abcdefgh")
        upload_id = created["upload_id"]
        self.put(upload_id, 0, b"abcd")
        cancelled = self.manager.cancel(upload_id, conversation_id=self.conversation_id)
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertFalse(self.manager._session_dir(upload_id).exists())

    def test_completed_upload_receipt_and_attachment_are_idempotent(self):
        original = b"exactly once"
        created = self.init(original)
        upload_id = created["upload_id"]
        self.send_all(upload_id, original)
        first = self.manager.complete(upload_id, conversation_id=self.conversation_id)
        second = self.manager.complete(upload_id, conversation_id=self.conversation_id)
        self.assertEqual(first["attachment"]["attachment_id"], second["attachment"]["attachment_id"])
        self.assertTrue(second["already_completed"])
        self.assertEqual(self.store.conversation_usage(self.conversation_id)[0], 1)

    def test_finalizing_session_can_recover_after_attachment_publish_before_receipt(self):
        original = b"recover exact once"
        created = self.init(original)
        upload_id = created["upload_id"]
        self.send_all(upload_id, original)
        first = self.manager.complete(upload_id, conversation_id=self.conversation_id)

        manifest = self.manager._read_manifest(upload_id)
        manifest["status"] = "finalizing"
        manifest["final_sha256"] = first["attachment"]["sha256"]
        self.manager._write_manifest(upload_id, manifest)
        directory = self.manager._session_dir(upload_id)
        for index, start in enumerate(range(0, len(original), self.manager.chunk_size)):
            (directory / ("part-" + format(index, "06d") + ".bin")).write_bytes(
                original[start:start + self.manager.chunk_size]
            )
        recovered = self.manager.complete(upload_id, conversation_id=self.conversation_id)
        self.assertEqual(first["attachment"]["attachment_id"], recovered["attachment"]["attachment_id"])
        self.assertEqual(self.store.conversation_usage(self.conversation_id)[0], 1)


if __name__ == "__main__":
    unittest.main()
