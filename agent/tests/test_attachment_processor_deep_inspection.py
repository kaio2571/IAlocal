import base64
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import attachment_processor
import attachment_store


class AttachmentProcessorDeepInspectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = attachment_store.AttachmentStore(Path(self.temp.name) / "attachments")
        self.conversation_id = "conversation-deep-inspection-001"

    def tearDown(self):
        self.temp.cleanup()

    def ingest(self, filename: str, content: bytes):
        return self.store.ingest_base64(
            conversation_id=self.conversation_id,
            filename=filename,
            content_base64=base64.b64encode(content).decode("ascii"),
        )

    def messages(self):
        return [{"role": "user", "content": "Where is the unique reference REF-8206?"}]

    def test_large_attachment_uses_deep_inspection_and_only_retrieved_segments(self):
        content = (
            ("ordinary material about local processing and adaptive resources.\n" * 16000)
            + "The reference REF-8206 belongs to the final audit record.\n"
            + ("closing material about local processing and adaptive resources.\n" * 3000)
        ).encode("utf-8")
        manifest = self.ingest("large-report.md", content)
        progress = []
        with mock.patch.object(
            self.store, "read_source", side_effect=AssertionError("large source must stream")
        ) as read_source:
            messages, info = attachment_processor.prepare_full_context(
                self.store,
                conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]],
                messages=self.messages(),
                context_window_tokens=4096,
                on_progress=progress.append,
            )
        read_source.assert_not_called()
        self.assertEqual(info["mode"], "deep_inspection")
        self.assertEqual(info["coverage"], "partial")
        self.assertEqual(info["source_bytes"], len(content))
        self.assertEqual(info["indexed_bytes"], len(content))
        self.assertGreater(info["index_chunks"], 32)
        self.assertGreater(info["retrieved_segments"], 0)
        self.assertLess(info["retrieved_bytes"], len(content))
        self.assertFalse(info["truncated"])
        serialized = "\n".join(item["content"] for item in messages)
        self.assertIn("REF-8206", serialized)
        self.assertIn("selected_segments", serialized)
        self.assertNotIn("ordinary material about local processing and adaptive resources.\n" * 500, serialized)
        self.assertTrue(progress)
        self.assertTrue(any(item["phase"] == "deep_inspection" for item in progress))

    def test_large_structured_json_is_not_allowed_to_bypass_streaming_validator(self):
        content = ('{"records":"' + ("x" * (attachment_processor.PRE_READ_CONTEXT_REJECTION_BYTES + 100)) + '"}').encode("utf-8")
        manifest = self.ingest("large-records.json", content)
        with mock.patch.object(
            self.store, "read_source", side_effect=AssertionError("large JSON must not materialize")
        ) as read_source:
            with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
                attachment_processor.prepare_full_context(
                    self.store,
                    conversation_id=self.conversation_id,
                    attachment_ids=[manifest["attachment_id"]],
                    messages=self.messages(),
                    context_window_tokens=4096,
                )
        self.assertEqual(
            error.exception.code,
            "attachment_large_structured_file_requires_streaming_validator",
        )
        read_source.assert_not_called()

    def test_small_attachment_in_mixed_deep_inspection_set_keeps_full_coverage(self):
        small = self.ingest("notes.txt", b"Small note with complete source coverage.")
        large_content = (
            ("background material for a long technical report.\n" * 30000)
            + "The deployment token is DEPLOY-4412.\n"
        ).encode("utf-8")
        large = self.ingest("deployment-report.md", large_content)
        messages, info = attachment_processor.prepare_full_context(
            self.store,
            conversation_id=self.conversation_id,
            attachment_ids=[small["attachment_id"], large["attachment_id"]],
            messages=[{"role": "user", "content": "Find DEPLOY-4412 and consider the small note."}],
            context_window_tokens=4096,
        )
        self.assertEqual(info["mode"], "deep_inspection")
        self.assertEqual(info["coverage"], "partial")
        records = info["sources"]
        small_record = next(item for item in records if item["attachment_id"] == small["attachment_id"])
        large_record = next(item for item in records if item["attachment_id"] == large["attachment_id"])
        self.assertEqual(small_record["coverage"], "full")
        self.assertEqual(large_record["coverage"], "selected_segments")
        self.assertIn("Small note with complete source coverage.", messages[-1]["content"])
        self.assertIn("DEPLOY-4412", messages[-1]["content"])
        self.assertLessEqual(info["estimated_total_with_reserve"], info["context_window_tokens"])
        self.assertEqual(len(large_record["segments"]), 1)
        locator = large_record["segments"][0]["locator"]
        for key in ("start_byte", "end_byte", "chunk_sha256", "snippet_sha256"):
            self.assertIn(key, locator)
        # Compact prompt metadata must retain the provenance required to cite/verify
        # the retrieved excerpt while avoiding duplicated response-only metadata.
        serialized = messages[-1]["content"]
        self.assertIn("chunk_sha256", serialized)
        self.assertIn("snippet_sha256", serialized)
        self.assertIn("matched_terms", serialized)


if __name__ == "__main__":
    unittest.main()
