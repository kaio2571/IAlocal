# SPDX-License-Identifier: GPL-2.0-only
"""Bounded, non-executing OOXML document extraction for local chat attachments.

Only DOCX and XLSX are supported here. ZIP members and XML are treated as hostile
input; macros, external relationships, embedded objects and formula execution are
never evaluated. Extracted text carries paragraph/table/sheet/cell locators.
"""
from __future__ import annotations

import io
import posixpath
import re
import stat
import zipfile
import xml.etree.ElementTree as ET
from typing import Any

MAX_ARCHIVE_ENTRIES = 2048
MAX_TOTAL_UNCOMPRESSED = 64 * 1024 * 1024
MAX_MEMBER_BYTES = 16 * 1024 * 1024
MAX_COMPRESSION_RATIO = 200
MAX_XML_DEPTH = 128
MAX_DOCX_PARAGRAPHS = 100_000
MAX_XLSX_CELLS = 200_000
MAX_SHARED_STRINGS = 200_000
MAX_EXTRACTED_TEXT_BYTES = 4 * 1024 * 1024

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_CELL_REF = re.compile(r"^[A-Z]{1,3}[1-9][0-9]{0,6}$")


class DocumentExtractionError(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _archive(raw: bytes) -> zipfile.ZipFile:
    if len(raw) < 4 or raw[:2] != b"PK":
        raise DocumentExtractionError("attachment_invalid_office_container")
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw), "r")
        infos = archive.infolist()
        if not infos or len(infos) > MAX_ARCHIVE_ENTRIES:
            raise DocumentExtractionError("attachment_archive_complexity_limit")
        total = 0
        names: set[str] = set()
        for info in infos:
            name = info.filename
            parts = name.split("/")
            mode = (info.external_attr >> 16) & 0xFFFF
            if (not name or name.startswith("/") or "\\" in name
                    or any(part in {"", ".", ".."} for part in parts[:-1])
                    or re.match(r"^[A-Za-z]:", name)
                    or name in names
                    or (mode and stat.S_ISLNK(mode))
                    or (info.flag_bits & 0x1)
                    or info.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}):
                raise DocumentExtractionError("attachment_unsafe_archive_entry")
            names.add(name)
            if info.is_dir():
                continue
            if info.file_size < 0 or info.file_size > MAX_MEMBER_BYTES:
                raise DocumentExtractionError("attachment_archive_member_limit")
            total += info.file_size
            if total > MAX_TOTAL_UNCOMPRESSED:
                raise DocumentExtractionError("attachment_archive_expansion_limit")
            if info.file_size and (info.compress_size == 0 or
                    info.file_size > max(1, info.compress_size) * MAX_COMPRESSION_RATIO):
                raise DocumentExtractionError("attachment_archive_ratio_limit")
        return archive
    except DocumentExtractionError:
        try:
            archive.close()
        except (UnboundLocalError, OSError):
            pass
        raise
    except (OSError, ValueError, EOFError, RuntimeError, zipfile.BadZipFile, zipfile.LargeZipFile):
        try:
            archive.close()
        except (UnboundLocalError, OSError):
            pass
        raise DocumentExtractionError("attachment_invalid_office_container") from None


def _member(archive: zipfile.ZipFile, name: str, *, required: bool = True) -> bytes:
    try:
        info = archive.getinfo(name)
    except KeyError:
        if required:
            raise DocumentExtractionError("attachment_office_structure_invalid") from None
        return b""
    if info.is_dir() or info.file_size > MAX_MEMBER_BYTES:
        raise DocumentExtractionError("attachment_archive_member_limit")
    try:
        with archive.open(info, "r") as stream:
            raw = stream.read(MAX_MEMBER_BYTES + 1)
    except (OSError, RuntimeError, zipfile.BadZipFile, EOFError):
        raise DocumentExtractionError("attachment_invalid_office_xml") from None
    if len(raw) > MAX_MEMBER_BYTES or len(raw) != info.file_size:
        raise DocumentExtractionError("attachment_archive_member_limit")
    return raw


def _xml(raw: bytes) -> ET.Element:
    if not raw or b"\\x00" in raw or re.search(rb"<!\s*(DOCTYPE|ENTITY)\b", raw, re.IGNORECASE):
        raise DocumentExtractionError("attachment_unsafe_office_xml")
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, ValueError, RecursionError):
        raise DocumentExtractionError("attachment_invalid_office_xml") from None
    stack = [(root, 1)]
    while stack:
        node, depth = stack.pop()
        if depth > MAX_XML_DEPTH:
            raise DocumentExtractionError("attachment_xml_depth_limit")
        stack.extend((child, depth + 1) for child in list(node))
    return root


def _paragraph_text(paragraph: ET.Element) -> str:
    parts: list[str] = []
    for node in paragraph.iter():
        if node.tag in {_W + "t", _A + "t"} and node.text:
            parts.append(node.text)
        elif node.tag == _W + "tab":
            parts.append("\t")
        elif node.tag in {_W + "br", _W + "cr"}:
            parts.append("\n")
    return "".join(parts)


def extract_docx(raw: bytes) -> tuple[str, dict[str, Any]]:
    with _archive(raw) as archive:
        root = _xml(_member(archive, "word/document.xml"))
        body = root.find(_W + "body")
        if body is None:
            raise DocumentExtractionError("attachment_office_structure_invalid")
        output: list[str] = []
        paragraph_count = 0
        table_count = 0
        for child in list(body):
            if child.tag == _W + "p":
                paragraph_count += 1
                if paragraph_count > MAX_DOCX_PARAGRAPHS:
                    raise DocumentExtractionError("attachment_document_complexity_limit")
                value = _paragraph_text(child)
                if value:
                    style = child.find("./" + _W + "pPr/" + _W + "pStyle")
                    style_id = style.get(_W + "val", "") if style is not None else ""
                    label = f"heading={style_id}" if style_id.lower().startswith("heading") else "paragraph"
                    output.append(f"[DOCX {label} #{paragraph_count}]\n{value}")
            elif child.tag == _W + "tbl":
                table_count += 1
                output.append(f"[DOCX TABLE #{table_count}]")
                for row_index, row in enumerate(child.findall("./" + _W + "tr"), start=1):
                    cells = []
                    for cell_index, cell in enumerate(row.findall("./" + _W + "tc"), start=1):
                        cell_text = "\n".join(
                            text for p in cell.findall(".//" + _W + "p")
                            if (text := _paragraph_text(p))
                        )
                        cells.append(f"cell[{cell_index}]={cell_text}")
                    output.append(f"[DOCX TABLE #{table_count} ROW {row_index}] " + " | ".join(cells))
        extracted = "\n\n".join(output)
        if len(extracted.encode("utf-8")) > MAX_EXTRACTED_TEXT_BYTES:
            raise DocumentExtractionError("attachment_extracted_text_limit")
        return extracted, {
            "format": "docx", "paragraphs": paragraph_count, "tables": table_count,
            "coverage": "complete", "excluded": ["headers_footers", "comments", "embedded_objects", "external_relationships"],
        }


def _resolve_workbook_target(target: str) -> str:
    if not isinstance(target, str) or not target or target.startswith(("/", "\\")) or "://" in target:
        raise DocumentExtractionError("attachment_unsafe_office_relationship")
    normalized = posixpath.normpath(posixpath.join("xl", target.replace("\\", "/")))
    if normalized != "xl" and not normalized.startswith("xl/"):
        raise DocumentExtractionError("attachment_unsafe_office_relationship")
    return normalized


def _cell_value(cell: ET.Element, shared: list[str]) -> tuple[str, str]:
    cell_type = cell.get("t", "n")
    formula_node = cell.find(_X + "f")
    value_node = cell.find(_X + "v")
    formula = formula_node.text if formula_node is not None and formula_node.text else ""
    value = value_node.text if value_node is not None and value_node.text else ""
    if cell_type == "s":
        try:
            value = shared[int(value)]
        except (ValueError, IndexError):
            raise DocumentExtractionError("attachment_invalid_shared_string_index") from None
    elif cell_type == "inlineStr":
        inline = cell.find(_X + "is")
        value = "".join(node.text or "" for node in inline.iter(_X + "t")) if inline is not None else ""
    elif cell_type == "b":
        value = "TRUE" if value == "1" else "FALSE"
    if formula:
        return value, "=" + formula
    return value, ""


def extract_xlsx(raw: bytes) -> tuple[str, dict[str, Any]]:
    with _archive(raw) as archive:
        workbook = _xml(_member(archive, "xl/workbook.xml"))
        rels_root = _xml(_member(archive, "xl/_rels/workbook.xml.rels"))
        relationships: dict[str, str] = {}
        for rel in rels_root.findall(_PKG_REL + "Relationship"):
            rel_id = rel.get("Id", "")
            if rel.get("TargetMode", "Internal") == "External":
                raise DocumentExtractionError("attachment_unsafe_office_relationship")
            rel_type = rel.get("Type", "")
            if rel_type.endswith("/worksheet"):
                relationships[rel_id] = _resolve_workbook_target(rel.get("Target", ""))
        shared: list[str] = []
        shared_raw = _member(archive, "xl/sharedStrings.xml", required=False)
        if shared_raw:
            shared_root = _xml(shared_raw)
            for item in shared_root.findall(_X + "si"):
                if len(shared) >= MAX_SHARED_STRINGS:
                    raise DocumentExtractionError("attachment_document_complexity_limit")
                shared.append("".join(node.text or "" for node in item.iter(_X + "t")))
        sheets = workbook.findall("./" + _X + "sheets/" + _X + "sheet")
        if not sheets:
            raise DocumentExtractionError("attachment_office_structure_invalid")
        output: list[str] = []
        total_cells = 0
        included_sheets = 0
        for sheet in sheets:
            name = sheet.get("name", "Sheet")
            rel_id = sheet.get(_R + "id", "")
            target = relationships.get(rel_id)
            if not target:
                raise DocumentExtractionError("attachment_office_structure_invalid")
            sheet_root = _xml(_member(archive, target))
            output.append(f"[XLSX SHEET {name!r}]")
            included_sheets += 1
            for row in sheet_root.iter(_X + "row"):
                row_ref = row.get("r", "?")
                row_values: list[str] = []
                for cell in row.findall(_X + "c"):
                    total_cells += 1
                    if total_cells > MAX_XLSX_CELLS:
                        raise DocumentExtractionError("attachment_document_complexity_limit")
                    reference = cell.get("r", "")
                    if not _CELL_REF.fullmatch(reference):
                        raise DocumentExtractionError("attachment_invalid_cell_reference")
                    value, formula = _cell_value(cell, shared)
                    if value or formula:
                        rendered = f"{reference}={value}"
                        if formula:
                            rendered += f" [formula {formula}]"
                        row_values.append(rendered)
                if row_values:
                    output.append(f"[XLSX ROW {row_ref}] " + " | ".join(row_values))
        if included_sheets == 0:
            raise DocumentExtractionError("attachment_office_structure_invalid")
        extracted = "\n".join(output)
        if len(extracted.encode("utf-8")) > MAX_EXTRACTED_TEXT_BYTES:
            raise DocumentExtractionError("attachment_extracted_text_limit")
        return extracted, {
            "format": "xlsx", "sheets": included_sheets, "cells": total_cells,
            "coverage": "complete", "excluded": ["charts", "images", "embedded_objects", "external_links", "styles_and_number_formats", "calculated_formula_execution"],
        }


def extract_office_document(filename: str, raw: bytes) -> tuple[str, str, dict[str, Any]]:
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension == "docx":
        text, details = extract_docx(raw)
        return text, "stdlib-ooxml-docx-v1", details
    if extension == "xlsx":
        text, details = extract_xlsx(raw)
        return text, "stdlib-ooxml-xlsx-v1", details
    raise DocumentExtractionError("attachment_processor_not_supported")
