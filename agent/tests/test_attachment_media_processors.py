# SPDX-License-Identifier: GPL-2.0-only
import base64
import io
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import attachment_media_processors as media
import attachment_store


def pptx_fixture():
    buffer = io.BytesIO()
    presentation = b'<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><p:sldIdLst><p:sldId id="1" r:id="rId1"/></p:sldIdLst></p:presentation>'
    rels = b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/></Relationships>'
    slide = b'<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>Titulo do slide</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>'
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("ppt/presentation.xml", presentation)
        archive.writestr("ppt/_rels/presentation.xml.rels", rels)
        archive.writestr("ppt/slides/slide1.xml", slide)
    return buffer.getvalue()


class MediaProcessorTests(unittest.TestCase):
    def test_pptx_preserves_slide_order_and_text_locators(self):
        text, details = media._extract_pptx(pptx_fixture())
        self.assertIn("[PPTX SLIDE 1]", text)
        self.assertIn("[SLIDE 1 PARAGRAPH 1] Titulo do slide", text)
        self.assertEqual(details["slides"], 1)
        self.assertEqual(details["coverage"], "complete")

    def test_pptx_external_relationship_is_rejected(self):
        payload = pptx_fixture()
        source = io.BytesIO(payload)
        target = io.BytesIO()
        with zipfile.ZipFile(source) as original, zipfile.ZipFile(target, "w") as changed:
            for item in original.infolist():
                value = original.read(item.filename)
                if item.filename == "ppt/_rels/presentation.xml.rels":
                    value = value.replace(b'Target="slides/slide1.xml"', b'Target="https://invalid.example/slide.xml" TargetMode="External"')
                changed.writestr(item.filename, value)
        with self.assertRaises(media.MediaExtractionError) as error:
            media._extract_pptx(target.getvalue())
        self.assertEqual(error.exception.code, "attachment_unsafe_office_relationship")

    def test_pdf_digital_text_uses_page_locators_without_ocr(self):
        def fake_run(command, *, timeout, stdout=media.subprocess.PIPE, **kwargs):
            if command[0] == "pdfinfo":
                return media.subprocess.CompletedProcess(command, 0, b"Pages:          1\nEncrypted:      no\n", b"")
            if command[0] == "pdftotext":
                stdout.write(b"Texto digital suficientemente longo para evitar OCR.\f")
                return media.subprocess.CompletedProcess(command, 0, b"", b"")
            raise AssertionError(command)
        with mock.patch.object(media.subprocess, "run", side_effect=fake_run):
            text, details = media._extract_pdf(b"%PDF-1.7\nminimal")
        self.assertIn("[PDF PAGE 1]", text)
        self.assertEqual(details["ocr"], "not_needed")
        self.assertEqual(details["coverage"], "complete")

    def test_pdf_rejects_encrypted_document(self):
        def fake_run(command, *, timeout, stdout=media.subprocess.PIPE, **kwargs):
            return media.subprocess.CompletedProcess(command, 0, b"Pages: 1\nEncrypted: yes\n", b"")
        with mock.patch.object(media.subprocess, "run", side_effect=fake_run):
            with self.assertRaises(media.MediaExtractionError) as error:
                media._extract_pdf(b"%PDF-1.7\nminimal")
        self.assertEqual(error.exception.code, "attachment_pdf_encrypted")

    def test_image_ocr_is_local_and_reports_text_only_coverage(self):
        with mock.patch.object(media, "_tesseract", return_value="Texto da imagem"):
            text, details = media._extract_image(b"\x89PNG\r\n\x1a\nrest", ".png")
        self.assertIn("Texto da imagem", text)
        self.assertEqual(details["coverage"], "ocr_text_only")

    def test_image_signature_mismatch_is_rejected_before_ocr(self):
        with self.assertRaises(media.MediaExtractionError) as error:
            media._extract_image(b"not a png", ".png")
        self.assertEqual(error.exception.code, "attachment_invalid_media_signature")

    def test_scanned_pdf_falls_back_to_local_ocr(self):
        def fake_run(command, *, timeout, stdout=media.subprocess.PIPE, **kwargs):
            if command[0] == "pdfinfo":
                return media.subprocess.CompletedProcess(command, 0, b"Pages: 1\nEncrypted: no\n", b"")
            if command[0] == "pdftotext":
                stdout.write(b"\f")
                return media.subprocess.CompletedProcess(command, 0, b"", b"")
            if command[0] == "pdftoppm":
                Path(command[-1] + ".png").write_bytes(b"fake png")
                return media.subprocess.CompletedProcess(command, 0, b"", b"")
            raise AssertionError(command)
        with mock.patch.object(media.subprocess, "run", side_effect=fake_run), \
             mock.patch.object(media, "_tesseract", return_value="Texto OCR da página"):
            text, details = media._extract_pdf(b"%PDF-1.7\nminimal")
        self.assertIn("Texto OCR da página", text)
        self.assertEqual(details["ocr_pages"], [1])

    def test_media_base64_checks_pdf_signature(self):
        encoded = base64.b64encode(b"%PDF-1.7\nminimal").decode("ascii")
        self.assertEqual(attachment_store.decode_media_base64(encoded, ".pdf"), b"%PDF-1.7\nminimal")
        bad = base64.b64encode(b"not pdf").decode("ascii")
        with self.assertRaises(attachment_store.AttachmentStoreError) as error:
            attachment_store.decode_media_base64(bad, ".pdf")
        self.assertEqual(error.exception.code, "invalid_media_signature")

    def test_missing_poppler_is_explicit(self):
        with mock.patch.object(media.subprocess, "run", side_effect=FileNotFoundError):
            with self.assertRaises(media.MediaExtractionError) as error:
                media._extract_pdf(b"%PDF-1.7\nminimal")
        self.assertEqual(error.exception.code, "attachment_processor_dependency_missing")
