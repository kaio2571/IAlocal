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

    def test_oversized_manifest_uses_deep_inspection_without_materializing_source(self):
        content = (
            ("manual operacional com procedimentos gerais e registros de execução.\n" * 19000)
            + "Identificador de auditoria WTR-7391 pertence ao relatório arquivado.\n"
        ).encode("utf-8")
        self.assertGreater(len(content), attachment_processor.PRE_READ_CONTEXT_REJECTION_BYTES)
        manifest = self.ingest("large.md", content)
        messages = self.messages()
        messages[-1]["content"] = "Encontre o identificador WTR-7391."
        progress = []
        with mock.patch.object(self.store, "read_source", side_effect=AssertionError("must not materialize source")) as read:
            prepared, info = attachment_processor.prepare_full_context(
                self.store,
                conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]],
                messages=messages,
                context_window_tokens=16384,
                on_progress=progress.append,
            )
        self.assertEqual(info["mode"], "deep_inspection")
        self.assertEqual(info["coverage"], "partial")
        self.assertEqual(info["model_context_coverage"], "selected_segments")
        self.assertFalse(info["truncated"])
        self.assertEqual(info["indexed_bytes"], len(content))
        self.assertGreaterEqual(info["retrieved_segments"], 1)
        source = info["sources"][0]
        self.assertEqual(source["coverage"], "selected_segments")
        self.assertEqual(source["index_coverage"], "full_source_indexed")
        self.assertIn("WTR-7391", prepared[-1]["content"])
        locator = source["segments"][0]["locator"]
        raw = self.store.read_source(
            attachment_id=manifest["attachment_id"], conversation_id=self.conversation_id
        )
        self.assertEqual(
            raw[locator["start_byte"]:locator["end_byte"]].decode("utf-8"),
            next(
                item["content"] for item in attachment_processor.attachment_intelligence.AttachmentIntelligenceIndex(self.store).search(
                    manifest["attachment_id"], conversation_id=self.conversation_id,
                    query="Encontre o identificador WTR-7391.", max_snippet_chars=256
                )["segments"] if item["locator"] == locator
            ),
        )
        self.assertTrue(progress)
        read.assert_not_called()

    def test_deep_inspection_keeps_small_attachments_full_and_large_attachments_partial(self):
        small = self.ingest("brief.txt", b"Small attachment remains fully available.")
        large_content = (
            ("manual de operacao com detalhes comuns e procedimentos de rotina.\n" * 19000)
            + "Codigo de rastreamento MIX-2048 aparece no documento extenso.\n"
        ).encode("utf-8")
        large = self.ingest("manual.md", large_content)
        messages = self.messages()
        messages[-1]["content"] = "Localize o codigo MIX-2048."
        prepared, info = attachment_processor.prepare_full_context(
            self.store,
            conversation_id=self.conversation_id,
            attachment_ids=[small["attachment_id"], large["attachment_id"]],
            messages=messages,
            context_window_tokens=16384,
        )
        self.assertEqual(info["mode"], "deep_inspection")
        self.assertEqual(info["coverage"], "partial")
        self.assertEqual(info["sources"][0]["coverage"], "full")
        self.assertEqual(info["sources"][1]["coverage"], "selected_segments")
        self.assertIn("Small attachment remains fully available.", prepared[-1]["content"])
        self.assertIn("MIX-2048", prepared[-1]["content"])
        self.assertEqual(info["source_bytes"], len(b"Small attachment remains fully available.") + len(large_content))
        self.assertFalse(info["truncated"])

    def test_pdf_extracted_text_uses_existing_deep_inspection_index(self):
        pdf = b"%PDF-1.7\\nminimal binary payload\\x00"
        manifest = self.ingest("manual.pdf", pdf)
        extracted = (
            "Notas gerais sobre implantação e arquitetura.\\n" * 900
            + "A referência exclusiva PDF-RAG-8842 aparece na seção final.\\n"
        )
        messages = self.messages()
        messages[-1]["content"] = "Encontre a referência PDF-RAG-8842 no PDF."
        with mock.patch.object(
            attachment_processor, "_extract_text",
            return_value=(extracted, "test-pdf-extractor-v1"),
        ):
            prepared, info = attachment_processor.prepare_full_context(
                self.store,
                conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]],
                messages=messages,
                context_window_tokens=4096,
            )
        source = info["sources"][0]
        self.assertEqual(info["mode"], "deep_inspection")
        self.assertEqual(source["attachment_id"], manifest["attachment_id"])
        self.assertEqual(source["sha256"], manifest["sha256"])
        self.assertEqual(source["index_coverage"], "full_extracted_text_indexed")
        self.assertEqual(source["derived_text"]["processor"], "test-pdf-extractor-v1")
        self.assertEqual(source["derived_text"]["source_sha256"], manifest["sha256"])
        self.assertEqual(source["derived_text"]["locator_basis"], "extracted_text_byte_range")
        self.assertIn("PDF-RAG-8842", prepared[-1]["content"])
        self.assertTrue(
            (self.store._directory(manifest["attachment_id"]) / "derived-text").is_dir()
        )

    def test_large_invalid_json_and_csv_are_rejected_by_streaming_validators(self):
        expected_errors = {
            "large.json": "attachment_invalid_json",
            "large.csv": "attachment_csv_complexity_limit",
        }
        for filename, expected in expected_errors.items():
            manifest = self.ingest(
                filename, (b"x" * (attachment_processor.PRE_READ_CONTEXT_REJECTION_BYTES + 1))
            )
            with self.subTest(filename=filename):
                with self.assertRaises(attachment_processor.AttachmentProcessingError) as error:
                    attachment_processor.prepare_full_context(
                        self.store,
                        conversation_id=self.conversation_id,
                        attachment_ids=[manifest["attachment_id"]],
                        messages=self.messages(),
                        context_window_tokens=16384,
                    )
                self.assertEqual(error.exception.code, expected)

    def test_large_valid_json_is_stream_validated_then_deep_inspected(self):
        raw = b'{"needle_marker":true}' + (b" " * (attachment_processor.PRE_READ_CONTEXT_REJECTION_BYTES + 1))
        manifest = self.ingest("large.json", raw)
        messages = self.messages()
        messages[-1]["content"] = "Encontre needle_marker."
        with mock.patch.object(self.store, "read_source", side_effect=AssertionError("large JSON must stream")):
            prepared, info = attachment_processor.prepare_full_context(
                self.store,
                conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]],
                messages=messages,
                context_window_tokens=16384,
            )
        source = info["sources"][0]
        self.assertEqual(info["mode"], "deep_inspection")
        self.assertEqual(source["structural_validation"]["status"], "VALIDATED")
        self.assertEqual(source["structural_validation"]["processor"], "stdlib-json-stream-v1")
        self.assertEqual(source["structural_validation"]["bytes_read"], len(raw))
        self.assertIn("needle_marker", prepared[-1]["content"])

    def test_large_valid_csv_is_stream_validated_then_deep_inspected(self):
        field = "x" * 131000
        raw = ("needle_marker," + field + "\n") * 9
        raw = raw.encode("utf-8")
        self.assertGreater(len(raw), attachment_processor.PRE_READ_CONTEXT_REJECTION_BYTES)
        manifest = self.ingest("large.csv", raw)
        messages = self.messages()
        messages[-1]["content"] = "Encontre needle_marker."
        with mock.patch.object(self.store, "read_source", side_effect=AssertionError("large CSV must stream")):
            prepared, info = attachment_processor.prepare_full_context(
                self.store,
                conversation_id=self.conversation_id,
                attachment_ids=[manifest["attachment_id"]],
                messages=messages,
                context_window_tokens=16384,
            )
        source = info["sources"][0]
        self.assertEqual(info["mode"], "deep_inspection")
        self.assertEqual(source["structural_validation"]["status"], "VALIDATED")
        self.assertEqual(source["structural_validation"]["processor"], "stdlib-csv-stream-v1")
        self.assertEqual(source["structural_validation"]["row_count"], 9)
        self.assertEqual(source["structural_validation"]["cell_count"], 18)
        self.assertIn("needle_marker", prepared[-1]["content"])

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
