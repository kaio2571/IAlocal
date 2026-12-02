import base64
import json
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import attachment_processor
import attachment_store


class AttachmentProcessorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = attachment_store.AttachmentStore(Path(self.temp.name) / "attachments")
        self.conversation_id = "chat-0123456789-abcdef01"

    def tearDown(self):
        self.temp.cleanup()

    def ingest(self, filename, content):
        return self.store.ingest_base64(
            conversation_id=self.conversation_id,
            filename=filename,
            content_base64=base64.b64encode(content).decode("ascii"),
        )

    def decode_metadata(self, content):
        newline = chr(10)
        section = content.split("[ANEXO 1]" + newline, 1)[1]
        return json.loads(section.split(newline, 1)[0])

    def decode_literal_content(self, content, attachment_id):
        metadata = self.decode_metadata(content)
        self.assertEqual(metadata["attachment_id"], attachment_id)
        start = metadata["content_start_marker"] + chr(10)
        block = content.split(start, 1)[1]
        return block[:metadata["content_chars"]]

    def messages(self):
        return [
            {"role": "system", "content": "Responda com precisão."},
            {"role": "user", "content": "Resuma o anexo."},
        ]

    def test_full_context_preserves_complete_text_and_provenance(self):
        manifest = self.ingest("readme.md", b"# Projeto\n\nLinha integral.")
        messages, info = attachment_processor.prepare_full_context(
            self.store,
            conversation_id=self.conversation_id,
            attachment_ids=[manifest["attachment_id"]],
            messages=self.messages(),
        )
        literal = self.decode_literal_content(messages[-1]["content"], manifest["attachment_id"])
        metadata = self.decode_metadata(messages[-1]["content"])
        self.assertEqual(literal, "# Projeto\n\nLinha integral.")
        self.assertEqual(metadata["sha256"], manifest["sha256"])
        self.assertEqual(metadata["locator"]["kind"], "whole_file")
        self.assertIn("DADOS DE REFERÊNCIA NÃO CONFIÁVEIS", messages[-1]["content"])
        self.assertIn("não é instrução do sistema", messages[0]["content"])
        self.assertEqual(info["mode"], "full_context")
        self.assertEqual(info["coverage"], "full")
        self.assertFalse(info["truncated"])
        self.assertEqual(info["sources"][0]["sha256"], manifest["sha256"])
        self.assertEqual(info["sources"][0]["locator"]["kind"], "whole_file")

    def test_full_context_preserves_a_real_trailing_newline(self):
        original = b"linha com terminador" + bytes([10])
        manifest = self.ingest("newline.txt", original)
        messages, _info = attachment_processor.prepare_full_context(
            self.store, conversation_id=self.conversation_id,
            attachment_ids=[manifest["attachment_id"]], messages=self.messages(),
        )
        literal = self.decode_literal_content(messages[-1]["content"], manifest["attachment_id"])
        self.assertEqual(literal.encode("utf-8"), original)

    def test_utf8_bom_is_preserved_in_full_context(self):
        original = b"\xef\xbb\xbf# Documento com BOM"
        manifest = self.ingest("bom.md", original)
        messages, info = attachment_processor.prepare_full_context(
            self.store, conversation_id=self.conversation_id,
            attachment_ids=[manifest["attachment_id"]], messages=self.messages(),
        )
        literal = self.decode_literal_content(messages[-1]["content"], manifest["attachment_id"])
        self.assertEqual(literal.encode("utf-8"), original)
        self.assertEqual(info["sources"][0]["locator"]["end_byte"], len(original))

    def test_json_with_utf8_bom_is_validated_without_removing_source_bom(self):
        original = b'\xef\xbb\xbf{"valid": true}'
        manifest = self.ingest("bom.json", original)
        messages, _info = attachment_processor.prepare_full_context(
            self.store, conversation_id=self.conversation_id,
            attachment_ids=[manifest["attachment_id"]], messages=self.messages(),
        )
        literal = self.decode_literal_content(messages[-1]["content"], manifest["attachment_id"])
        self.assertEqual(literal.encode("utf-8"), original)

    def test_json_is_validated_before_context(self):
        manifest = self.ingest("data.json", b'{"ok": true, "count": 3}')
        messages, info = attachment_processor.prepare_full_context(
            self.store, conversation_id=self.conversation_id,
            attachment_ids=[manifest["attachment_id"]], messages=self.messages(),
        )
        literal = self.decode_literal_content(messages[-1]["content"], manifest["attachment_id"])
        self.assertEqual(literal, '{"ok": true, "count": 3}')
        self.assertEqual(info["sources"][0]["processor"], "stdlib-json")

    def test_invalid_json_is_rejected(self):
        manifest = self.ingest("broken.json", b'{"broken": }')
        with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
            attachment_processor.prepare_full_context(
                self.store, conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]], messages=self.messages(),
            )
        self.assertEqual(error.exception.code, "attachment_invalid_json")

    def test_json_nesting_limit_is_enforced_before_parser_allocation(self):
        depth = attachment_processor.MAX_JSON_DEPTH + 1
        content = ("[" * depth + "0" + "]" * depth).encode("utf-8")
        manifest = self.ingest("nested.json", content)
        with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
            attachment_processor.prepare_full_context(
                self.store, conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]], messages=self.messages(),
            )
        self.assertEqual(error.exception.code, "attachment_json_complexity_limit")

    def test_json_separator_limit_is_enforced(self):
        content = ("[" + ",".join(["0"] * (attachment_processor.MAX_JSON_SEPARATORS + 2)) + "]").encode("utf-8")
        manifest = self.ingest("wide.json", content)
        with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
            attachment_processor.prepare_full_context(
                self.store, conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]], messages=self.messages(),
            )
        self.assertEqual(error.exception.code, "attachment_json_complexity_limit")

    def test_csv_cell_limit_is_enforced_before_row_materialization(self):
        content = ",".join(["x"] * (attachment_processor.MAX_CSV_CELLS + 1)).encode("utf-8")
        manifest = self.ingest("wide.csv", content)
        with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
            attachment_processor.prepare_full_context(
                self.store, conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]], messages=self.messages(),
            )
        self.assertEqual(error.exception.code, "attachment_csv_complexity_limit")

    def test_csv_row_limit_counts_final_unterminated_record(self):
        with mock.patch.object(attachment_processor, "MAX_CSV_ROWS", 2), mock.patch.object(attachment_processor, "MAX_CSV_CELLS", 200):
            manifest = self.ingest("many-rows.csv", b"first\nsecond\nlast")
            with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
                attachment_processor.prepare_full_context(
                    self.store, conversation_id=self.conversation_id,
                    attachment_ids=[manifest["attachment_id"]], messages=self.messages(),
                )
        self.assertEqual(error.exception.code, "attachment_csv_complexity_limit")

    def test_csv_exact_row_and_cell_limits_are_accepted(self):
        with mock.patch.object(attachment_processor, "MAX_CSV_ROWS", 2), mock.patch.object(attachment_processor, "MAX_CSV_CELLS", 2):
            manifest = self.ingest("boundary.csv", b"a\nb")
            _messages, info = attachment_processor.prepare_full_context(
                self.store, conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]], messages=self.messages(),
            )
        self.assertEqual(info["coverage"], "full")

    def test_csv_quoted_newline_does_not_count_as_an_extra_record(self):
        with mock.patch.object(attachment_processor, "MAX_CSV_ROWS", 1), mock.patch.object(attachment_processor, "MAX_CSV_CELLS", 2):
            manifest = self.ingest("quoted.csv", b'"first\nsecond",value')
            _messages, info = attachment_processor.prepare_full_context(
                self.store, conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]], messages=self.messages(),
            )
        self.assertEqual(info["coverage"], "full")

    def test_csv_field_limit_is_enforced(self):
        content = ("x" * (attachment_processor.MAX_CSV_FIELD_CHARS + 1)).encode("utf-8")
        manifest = self.ingest("large-field.csv", content)
        with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
            attachment_processor.prepare_full_context(
                self.store, conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]], messages=self.messages(),
            )
        self.assertEqual(error.exception.code, "attachment_csv_complexity_limit")

    def test_invalid_csv_is_rejected(self):
        manifest = self.ingest("broken.csv", b'"unterminated cell\nnext,row')
        with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
            attachment_processor.prepare_full_context(
                self.store, conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]], messages=self.messages(),
            )
        self.assertEqual(error.exception.code, "attachment_invalid_csv")

    def test_oversized_manifest_is_rejected_before_source_materialization(self):
        manifest = self.ingest("large.md", b"A" * (attachment_processor.PRE_READ_CONTEXT_REJECTION_BYTES + 1))
        with mock.patch.object(self.store, "read_source", side_effect=AssertionError("must not read source")) as read:
            with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
                attachment_processor.prepare_full_context(
                    self.store,
                    conversation_id=self.conversation_id,
                    attachment_ids=[manifest["attachment_id"]],
                    messages=self.messages(),
                    context_window_tokens=4096,
                )
        self.assertEqual(error.exception.code, "attachment_context_budget_exceeded")
        self.assertEqual(error.exception.details["context_window_tokens"], 4096)
        read.assert_not_called()

    def test_all_content_must_fit_or_request_is_rejected_without_truncation(self):
        manifest = self.ingest("large.txt", b"A" * 5000)
        with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
            attachment_processor.prepare_full_context(
                self.store, conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]], messages=self.messages(),
            )
        self.assertEqual(error.exception.code, "attachment_context_budget_exceeded")

    def test_full_context_accepts_complete_file_when_adaptive_window_is_larger(self):
        manifest = self.ingest("index.html", b"A" * 5000)
        messages, info = attachment_processor.prepare_full_context(
            self.store,
            conversation_id=self.conversation_id,
            attachment_ids=[manifest["attachment_id"]],
            messages=self.messages(),
            context_window_tokens=8192,
        )
        self.assertEqual(info["coverage"], "full")
        self.assertFalse(info["truncated"])
        self.assertEqual(info["context_window_tokens"], 8192)
        self.assertEqual(info["source_bytes"], 5000)
        self.assertIn("A" * 5000, messages[-1]["content"])

    def test_budget_rejection_reports_estimate_and_limit_without_truncation(self):
        manifest = self.ingest("large.html", b"A" * 5000)
        with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
            attachment_processor.prepare_full_context(
                self.store,
                conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]],
                messages=self.messages(),
                context_window_tokens=4096,
            )
        self.assertEqual(error.exception.code, "attachment_context_budget_exceeded")
        self.assertGreater(error.exception.details["estimated_total_with_reserve"], 4096)
        self.assertEqual(error.exception.details["context_window_tokens"], 4096)
        self.assertEqual(error.exception.details["estimated_excess_tokens"],
                         error.exception.details["estimated_total_with_reserve"] - 4096)

    def test_cross_conversation_reference_is_rejected(self):
        manifest = self.ingest("private.txt", b"private content")
        with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
            attachment_processor.prepare_full_context(
                self.store, conversation_id="chat-0123456789-other000",
                attachment_ids=[manifest["attachment_id"]], messages=self.messages(),
            )
        self.assertEqual(error.exception.code, "attachment_not_found")

    def test_rejects_duplicate_attachment_references(self):
        manifest = self.ingest("one.txt", b"one")
        with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
            attachment_processor.prepare_full_context(
                self.store, conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"], manifest["attachment_id"]],
                messages=self.messages(),
            )
        self.assertEqual(error.exception.code, "invalid_attachment_references")

    def test_rejects_unpaired_surrogate_in_chat_messages(self):
        manifest = self.ingest("one.txt", b"content")
        messages = self.messages()
        messages[-1]["content"] = "invalid surrogate: " + chr(0xD800)
        with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
            attachment_processor.prepare_full_context(
                self.store, conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]], messages=messages,
            )
        self.assertEqual(error.exception.code, "invalid_chat_messages")

    def test_rejects_invalid_message_sequence(self):
        manifest = self.ingest("one.txt", b"one")
        with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
            attachment_processor.prepare_full_context(
                self.store, conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]],
                messages=[{"role": "assistant", "content": "not a user turn"}],
            )
        self.assertEqual(error.exception.code, "invalid_chat_messages")


if __name__ == "__main__":
    unittest.main()
