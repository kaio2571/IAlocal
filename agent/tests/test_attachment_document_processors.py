# SPDX-License-Identifier: GPL-2.0-only
import base64
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

import attachment_document_processors as processors
import attachment_processor
import attachment_store


def make_zip(entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def docx_bytes(xml=None):
    return make_zip({
        "word/document.xml": xml or (
            b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            b'<w:body><w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Relatorio</w:t></w:r></w:p>'
            b'<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Receita</w:t></w:r></w:p></w:tc>'
            b'<w:tc><w:p><w:r><w:t>125</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
            b'</w:body></w:document>'
        )
    })


def xlsx_bytes(external=False):
    # OOXML relationship types are full package relationship URIs.
    relationship = (
        b'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="https://example.invalid/sheet.xml" TargetMode="External"/>'
        if external else
        b'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
    )
    entries = {
        "xl/workbook.xml": (
            b'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            b'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            b'<sheets><sheet name="Vendas" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + relationship + b'</Relationships>'
        ),
        "xl/worksheets/sheet1.xml": (
            b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            b'<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Produto</t></is></c>'
            b'<c r="B1"><f>SUM(B2:B3)</f><v>30</v></c></row></sheetData></worksheet>'
        )
    }
    return make_zip(entries)


class AttachmentDocumentProcessorTests(unittest.TestCase):
    def test_docx_extracts_heading_and_table_with_locators(self):
        text, details = processors.extract_docx(docx_bytes())
        self.assertIn("[DOCX heading=Heading1 #1]", text)
        self.assertIn("Relatorio", text)
        self.assertIn("[DOCX TABLE #1 ROW 1] cell[1]=Receita | cell[2]=125", text)
        self.assertEqual(details["tables"], 1)
        self.assertEqual(details["coverage"], "complete")

    def test_xlsx_extracts_sheet_cells_and_formula_without_execution(self):
        text, details = processors.extract_xlsx(xlsx_bytes())
        self.assertIn("[XLSX SHEET 'Vendas']", text)
        self.assertIn("A1=Produto", text)
        self.assertIn("B1=30 [formula =SUM(B2:B3)]", text)
        self.assertEqual(details["sheets"], 1)
        self.assertIn("calculated_formula_execution", details["excluded"])

    def test_external_workbook_relationship_is_rejected(self):
        with self.assertRaises(processors.DocumentExtractionError) as error:
            processors.extract_xlsx(xlsx_bytes(external=True))
        self.assertEqual(error.exception.code, "attachment_unsafe_office_relationship")

    def test_archive_path_traversal_is_rejected(self):
        payload = make_zip({
            "word/document.xml": b"<root/>",
            "../outside.xml": b"<root/>",
        })
        with self.assertRaises(processors.DocumentExtractionError) as error:
            processors.extract_docx(payload)
        self.assertEqual(error.exception.code, "attachment_unsafe_archive_entry")

    def test_dtd_and_entity_declarations_are_rejected(self):
        payload = docx_bytes(
            b'<!DOCTYPE w:document [<!ENTITY x "boom">]>'
            b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            b'<w:body><w:p><w:r><w:t>&x;</w:t></w:r></w:p></w:body></w:document>'
        )
        with self.assertRaises(processors.DocumentExtractionError) as error:
            processors.extract_docx(payload)
        self.assertEqual(error.exception.code, "attachment_unsafe_office_xml")

    def test_compression_ratio_limit_is_enforced(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", b"x" * 200_000)
        payload = buffer.getvalue()
        with self.assertRaises(processors.DocumentExtractionError) as error:
            processors.extract_docx(payload)
        self.assertEqual(error.exception.code, "attachment_archive_ratio_limit")

    def test_office_upload_accepts_binary_bytes_but_text_upload_remains_strict(self):
        with tempfile.TemporaryDirectory() as directory:
            store = attachment_store.AttachmentStore(Path(directory) / "attachments")
            payload = docx_bytes()
            manifest = store.ingest_base64(
                conversation_id="conversation-docx",
                filename="report.docx",
                content_base64=base64.b64encode(payload).decode("ascii"),
            )
            self.assertEqual(
                store.read_source(attachment_id=manifest["attachment_id"], conversation_id="conversation-docx"),
                payload,
            )
            with self.assertRaises(attachment_store.AttachmentStoreError) as error:
                store.ingest_base64(
                    conversation_id="conversation-docx",
                    filename="bad.txt",
                    content_base64=base64.b64encode(b"\x00binary").decode("ascii"),
                )
            self.assertEqual(error.exception.code, "binary_content_not_supported")

    def test_streamed_docx_ingest_accepts_binary_container(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "attachments"
            store = attachment_store.AttachmentStore(root)
            payload = docx_bytes()
            upload_id = "d" * 32
            staging = root / ".uploads" / upload_id
            staging.mkdir(parents=True)
            source = staging / "assembled.tmp"
            source.write_bytes(payload)
            manifest = store.ingest_uploaded_file(
                conversation_id="conversation-docx-stream",
                filename="report.docx", source_path=source,
                attachment_id="e" * 32, source_upload_id=upload_id,
            )
            self.assertEqual(manifest["sha256"], __import__("hashlib").sha256(payload).hexdigest())
            self.assertEqual(
                store.read_source(attachment_id=manifest["attachment_id"], conversation_id="conversation-docx-stream"),
                payload,
            )

    def test_docx_integrates_with_chat_rag_and_preserves_table_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            conversation = "conversation-docx-context"
            store = attachment_store.AttachmentStore(Path(directory) / "attachments")
            payload = docx_bytes()
            manifest = store.ingest_base64(
                conversation_id=conversation, filename="report.docx",
                content_base64=base64.b64encode(payload).decode("ascii"),
            )
            messages, info = attachment_processor.prepare_full_context(
                store, conversation_id=conversation,
                attachment_ids=[manifest["attachment_id"]],
                messages=[
                    {"role": "system", "content": "Responda com precisão."},
                    {"role": "user", "content": "Qual a receita?"},
                ],
            )
            source = info["sources"][0]
            self.assertEqual(info["mode"], "deep_inspection")
            self.assertEqual(info["coverage"], "partial")
            self.assertIn("[DOCX TABLE #1 ROW 1]", messages[-1]["content"])
            self.assertIn("cell[2]=125", messages[-1]["content"])
            self.assertEqual(source["coverage"], "selected_segments")
            self.assertEqual(source["index_coverage"], "full_extracted_text_indexed")
            self.assertEqual(source["sha256"], manifest["sha256"])
            self.assertEqual(source["derived_text"]["source_sha256"], manifest["sha256"])
            self.assertEqual(source["derived_text"]["processor"], "stdlib-ooxml-docx-v1")


if __name__ == "__main__":
    unittest.main()
