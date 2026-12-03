# SPDX-License-Identifier: GPL-2.0-only
"""Bounded local extraction for PDF, PPTX and raster-image attachments."""
from __future__ import annotations

import os
import posixpath
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from functools import lru_cache
from typing import Any

import attachment_document_processors as office

MAX_SOURCE_BYTES = 16 * 1024 * 1024
MAX_PDF_PAGES = 200
MAX_TEXT_BYTES = 4 * 1024 * 1024
MAX_PAGE_TEXT_BYTES = 256 * 1024
MAX_PDF_SECONDS = 60
MAX_OCR_SECONDS = 25
OCR_DPI = 180
MIN_PAGE_TEXT_CHARS = 40
MAX_PPTX_SLIDES = 500
MAX_PPTX_SHAPES = 100_000
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


class MediaExtractionError(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _run(command: list[str], *, timeout: int, stdout: Any = subprocess.PIPE) -> bytes:
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=stdout,
                                stderr=subprocess.PIPE, timeout=timeout, check=False,
                                shell=False, close_fds=True,
                                env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8", "OMP_THREAD_LIMIT": "2"})
    except FileNotFoundError:
        raise MediaExtractionError("attachment_processor_dependency_missing") from None
    except subprocess.TimeoutExpired:
        raise MediaExtractionError("attachment_processing_timeout") from None
    except OSError:
        raise MediaExtractionError("attachment_processing_failed") from None
    if result.returncode:
        raise MediaExtractionError("attachment_media_parse_failed")
    return result.stdout if isinstance(result.stdout, bytes) else b""


def _extract_pptx(raw: bytes) -> tuple[str, dict[str, Any]]:
    if len(raw) > MAX_SOURCE_BYTES:
        raise MediaExtractionError("attachment_media_size_limit")
    try:
        with office._archive(raw) as archive:
            presentation = office._xml(office._member(archive, "ppt/presentation.xml"))
            rels = office._xml(office._member(archive, "ppt/_rels/presentation.xml.rels"))
            targets = {}
            for rel in rels.findall(_REL + "Relationship"):
                if rel.get("TargetMode", "").lower() == "external":
                    raise MediaExtractionError("attachment_unsafe_office_relationship")
                rid, target = rel.get("Id"), rel.get("Target", "")
                if not rid or not target or target.startswith("/") or "\\" in target:
                    raise MediaExtractionError("attachment_unsafe_office_relationship")
                resolved = posixpath.normpath(posixpath.join("ppt", target))
                if resolved.startswith("../") or resolved == "..":
                    raise MediaExtractionError("attachment_unsafe_office_relationship")
                targets[rid] = resolved
            slide_ids = presentation.find(".//" + _P + "sldIdLst")
            if slide_ids is None:
                raise MediaExtractionError("attachment_media_structure_invalid")
            ordered = []
            for item in list(slide_ids):
                rid = item.get(_R + "id")
                target = targets.get(rid, "")
                if not re.fullmatch(r"ppt/slides/slide[1-9][0-9]*[.]xml", target):
                    raise MediaExtractionError("attachment_media_structure_invalid")
                ordered.append(target)
            if not ordered or len(ordered) > MAX_PPTX_SLIDES:
                raise MediaExtractionError("attachment_media_complexity_limit")
            output, shapes = [], 0
            for slide_number, path in enumerate(ordered, 1):
                root = office._xml(office._member(archive, path))
                output.append(f"[PPTX SLIDE {slide_number}]")
                for shape in root.iter():
                    if shape.tag in {_P + "sp", _P + "graphicFrame"}:
                        shapes += 1
                        if shapes > MAX_PPTX_SHAPES:
                            raise MediaExtractionError("attachment_media_complexity_limit")
                for paragraph_number, paragraph in enumerate(root.iter(_A + "p"), 1):
                    value = "".join(node.text or "" for node in paragraph.iter(_A + "t"))
                    if value.strip():
                        output.append(f"[SLIDE {slide_number} PARAGRAPH {paragraph_number}] {value}")
            text = "\n".join(output)
            if len(text.encode("utf-8")) > MAX_TEXT_BYTES:
                raise MediaExtractionError("attachment_extracted_text_limit")
            return text, {"format": "pptx", "slides": len(ordered), "shapes": shapes,
                          "coverage": "complete", "excluded": ["speaker_notes", "images", "charts", "embedded_objects"]}
    except MediaExtractionError:
        raise
    except office.DocumentExtractionError as exc:
        raise MediaExtractionError(exc.code) from None
    except (KeyError, ValueError, ET.ParseError, RecursionError):
        raise MediaExtractionError("attachment_media_structure_invalid") from None


@lru_cache(maxsize=1)
def _require_ocr_languages() -> None:
    languages = _run(["tesseract", "--list-langs"], timeout=10).decode("utf-8", "replace")
    available = set(languages.splitlines()[1:])
    if not {"por", "eng"}.issubset(available):
        raise MediaExtractionError("attachment_ocr_language_missing")


def _tesseract(image_path: str) -> str:
    _require_ocr_languages()
    output = _run(["tesseract", image_path, "stdout", "-l", "por+eng", "--psm", "3", "--dpi", str(OCR_DPI)],
                  timeout=MAX_OCR_SECONDS)
    if len(output) > MAX_PAGE_TEXT_BYTES:
        raise MediaExtractionError("attachment_extracted_text_limit")
    try:
        return output.decode("utf-8", "strict").strip()
    except UnicodeDecodeError:
        raise MediaExtractionError("attachment_ocr_encoding_invalid") from None


def _extract_image(raw: bytes, extension: str) -> tuple[str, dict[str, Any]]:
    if len(raw) > MAX_SOURCE_BYTES:
        raise MediaExtractionError("attachment_media_size_limit")
    signatures = {
        ".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff",
        ".tif": b"II*\x00", ".tiff": b"II*\x00", ".bmp": b"BM",
    }
    valid = raw.startswith(signatures.get(extension, b"\x00"))
    if extension in {".tif", ".tiff"}:
        valid = valid or raw.startswith(b"MM\x00*")
    if not valid:
        raise MediaExtractionError("attachment_invalid_media_signature")
    with tempfile.TemporaryDirectory(prefix="ialocal-ocr-") as directory:
        source = Path(directory) / ("source" + extension)
        source.write_bytes(raw)
        text = _tesseract(str(source))
    if not text:
        raise MediaExtractionError("attachment_ocr_no_text")
    return "[IMAGE OCR — texto reconhecido localmente; confira a imagem original]\n" + text, {
        "format": "image", "ocr": "tesseract", "language": "por+eng", "coverage": "ocr_text_only",
        "excluded": ["visual_semantics", "charts_without_text", "handwriting_accuracy_not_guaranteed"]}


def _extract_pdf(raw: bytes) -> tuple[str, dict[str, Any]]:
    if len(raw) > MAX_SOURCE_BYTES or not raw.startswith(b"%PDF-"):
        raise MediaExtractionError("attachment_invalid_pdf")
    with tempfile.TemporaryDirectory(prefix="ialocal-pdf-") as directory:
        source = Path(directory) / "source.pdf"
        source.write_bytes(raw)
        info = _run(["pdfinfo", str(source)], timeout=15).decode("utf-8", "replace")
        pages_match = re.search(r"^Pages:\s+(\d+)\s*$", info, re.MULTILINE)
        if not pages_match:
            raise MediaExtractionError("attachment_pdf_metadata_invalid")
        page_count = int(pages_match.group(1))
        if page_count < 1 or page_count > MAX_PDF_PAGES:
            raise MediaExtractionError("attachment_pdf_page_limit")
        if re.search(r"^Encrypted:\s+yes", info, re.MULTILINE | re.IGNORECASE):
            raise MediaExtractionError("attachment_pdf_encrypted")
        output_path = Path(directory) / "text.txt"
        try:
            with output_path.open("wb") as output:
                _run(["pdftotext", "-layout", "-enc", "UTF-8", str(source), "-"],
                     timeout=MAX_PDF_SECONDS, stdout=output)
            if output_path.stat().st_size > MAX_TEXT_BYTES:
                raise MediaExtractionError("attachment_extracted_text_limit")
            pages = output_path.read_bytes().decode("utf-8", "replace").split("\f")
        except OSError:
            raise MediaExtractionError("attachment_processing_failed") from None
        if pages and not pages[-1].strip():
            pages.pop()
        pages = pages[:page_count]
        rendered, ocr_pages = [], []
        extracted_bytes = 0
        for page_number in range(1, page_count + 1):
            page_text = pages[page_number - 1] if page_number <= len(pages) else ""
            if len(page_text.strip()) < MIN_PAGE_TEXT_CHARS:
                prefix = str(Path(directory) / ("page-" + str(page_number)))
                _run(["pdftoppm", "-f", str(page_number), "-l", str(page_number), "-singlefile",
                      "-scale-to", "2400", "-png", str(source), prefix], timeout=MAX_OCR_SECONDS)
                image_path = prefix + ".png"
                if not os.path.isfile(image_path) or os.path.getsize(image_path) > 24 * 1024 * 1024:
                    raise MediaExtractionError("attachment_pdf_render_limit")
                page_text = _tesseract(image_path)
                ocr_pages.append(page_number)
            if page_text.strip():
                rendered.append(f"[PDF PAGE {page_number}" + (" — OCR" if page_number in ocr_pages else "") + "]\n" + page_text.strip())
        text = "\n\n".join(rendered)
        if not text:
            raise MediaExtractionError("attachment_pdf_no_text")
        if len(text.encode("utf-8")) > MAX_TEXT_BYTES:
            raise MediaExtractionError("attachment_extracted_text_limit")
        return text, {"format": "pdf", "pages": page_count, "ocr_pages": ocr_pages,
                      "ocr": "tesseract" if ocr_pages else "not_needed",
                      "coverage": "complete" if len(rendered) == page_count else "partial",
                      "excluded": ["figures_without_text", "visual_layout", "digital_signatures_not_verified"]}


def extract_media_document(filename: str, raw: bytes) -> tuple[str, str, dict[str, Any]]:
    extension = Path(filename).suffix.lower()
    if extension == ".pptx":
        text, details = _extract_pptx(raw)
        return text, "stdlib-ooxml-pptx-v1", details
    if extension == ".pdf":
        text, details = _extract_pdf(raw)
        return text, "poppler-pdf-tesseract-ocr-v1", details
    if extension in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}:
        text, details = _extract_image(raw, extension)
        return text, "tesseract-image-ocr-v1", details
    raise MediaExtractionError("attachment_processor_not_supported")
