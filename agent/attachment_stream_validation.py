#!/usr/bin/env python3
"""Bounded, integrity-checked streaming validation for large JSON and CSV attachments."""
from __future__ import annotations

import codecs
import hashlib
import hmac
import os
import stat
from typing import Any, Callable, Iterator

import attachment_store

READ_BLOCK_BYTES = 64 * 1024
MAX_JSON_DEPTH = 64
MAX_JSON_SEPARATORS = 20_000
MAX_JSON_STRING_CHARS = 128 * 1024
MAX_JSON_NUMBER_CHARS = 4096
MAX_CSV_ROWS = 100_000
MAX_CSV_CELLS = 100_000
MAX_CSV_COLUMNS_PER_ROW = 4096
MAX_CSV_FIELD_CHARS = 128 * 1024
MAX_CSV_ROW_CHARS = 1024 * 1024


class StructuredStreamValidationError(ValueError):
    """Stable, content-free error code for attachment validation failures."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _stat_signature(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return (
        int(info.st_dev),
        int(info.st_ino),
        int(info.st_size),
        int(getattr(info, "st_mtime_ns", int(info.st_mtime * 1_000_000_000))),
        int(getattr(info, "st_ctime_ns", int(info.st_ctime * 1_000_000_000))),
    )


def _verified_text_blocks(
    stream,
    manifest: dict[str, Any],
    on_progress: Callable[[int, int], None] | None = None,
) -> Iterator[str]:
    """Decode fixed-size blocks, deferring content errors until integrity is checked."""
    before = os.fstat(stream.fileno())
    expected_size = int(manifest.get("size_bytes") or -1)
    expected_digest = str(manifest.get("sha256") or "")
    if not stat.S_ISREG(before.st_mode) or before.st_size != expected_size:
        raise StructuredStreamValidationError("attachment_source_unavailable")

    decoder = codecs.getincrementaldecoder("utf-8-sig")("strict")
    digest = hashlib.sha256()
    measured = 0
    last_progress = 0
    progress_interval = 1024 * 1024
    decode_failed = False
    binary_found = False
    try:
        while True:
            raw = stream.read(READ_BLOCK_BYTES)
            if not raw:
                break
            measured += len(raw)
            if measured > expected_size:
                raise StructuredStreamValidationError("attachment_integrity_mismatch")
            digest.update(raw)

            text = ""
            if not decode_failed:
                try:
                    text = decoder.decode(raw, final=False)
                except UnicodeDecodeError:
                    decode_failed = True
            if "\x00" in text:
                binary_found = True
                text = ""

            if on_progress and (
                measured - last_progress >= progress_interval or measured == expected_size
            ):
                try:
                    on_progress(measured, expected_size)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    raise StructuredStreamValidationError("attachment_validation_cancelled") from None
                last_progress = measured
            if text:
                yield text

        if not decode_failed:
            try:
                tail = decoder.decode(b"", final=True)
            except UnicodeDecodeError:
                decode_failed = True
                tail = ""
            if "\x00" in tail:
                binary_found = True
                tail = ""
            if tail:
                yield tail
    except UnicodeDecodeError:
        # Kept as a final defensive mapping for alternate incremental decoders.
        decode_failed = True

    after = os.fstat(stream.fileno())
    actual_digest = digest.hexdigest()
    if (measured != expected_size
            or not hmac.compare_digest(actual_digest, expected_digest)
            or _stat_signature(before) != _stat_signature(after)):
        raise StructuredStreamValidationError("attachment_integrity_mismatch")
    if decode_failed:
        raise StructuredStreamValidationError("attachment_invalid_encoding")
    if binary_found:
        raise StructuredStreamValidationError("attachment_binary_content_not_supported")


class _CharReader:
    """Single-character lookahead over bounded decoded blocks.

    Whitespace is skipped in C-level string operations instead of creating one
    transient Python object per source character. Memory remains proportional
    to the decoder block size, not the total source length.
    """

    def __init__(self, blocks: Iterator[str]):
        self._blocks = iter(blocks)
        self._buffer = ""
        self._index = 0
        self._finished = False

    def _fill(self) -> bool:
        while self._index >= len(self._buffer) and not self._finished:
            try:
                self._buffer = next(self._blocks)
                self._index = 0
            except StopIteration:
                self._buffer = ""
                self._index = 0
                self._finished = True
        return self._index < len(self._buffer)

    def peek(self) -> str | None:
        if not self._fill():
            return None
        return self._buffer[self._index]

    def take(self) -> str | None:
        if not self._fill():
            return None
        value = self._buffer[self._index]
        self._index += 1
        return value

    def skip(self, characters: str) -> None:
        while self._fill():
            tail = self._buffer[self._index:]
            stripped = tail.lstrip(characters)
            consumed = len(tail) - len(stripped)
            self._index += consumed
            if consumed < len(tail):
                return


class _JsonScanner:
    """Recursive-descent JSON grammar validator; never builds a Python object tree."""

    _WS = frozenset(" \t\r\n")
    _DIGITS = frozenset("0123456789")
    _HEX = frozenset("0123456789abcdefABCDEF")

    def __init__(self, reader: _CharReader):
        self.reader = reader
        self.depth = 0
        self.separators = 0
        self.strings = 0
        self.max_depth_seen = 0

    def _invalid(self) -> None:
        raise StructuredStreamValidationError("attachment_invalid_json")

    def _expect(self, expected: str) -> None:
        if self.reader.take() != expected:
            self._invalid()

    def _skip_ws(self) -> None:
        self.reader.skip(" \t\r\n")

    def _separator(self) -> None:
        self.separators += 1
        if self.separators > MAX_JSON_SEPARATORS:
            raise StructuredStreamValidationError("attachment_json_complexity_limit")

    def _string(self) -> None:
        self._expect('"')
        length = 0
        while True:
            char = self.reader.take()
            if char is None:
                self._invalid()
            if char == '"':
                self.strings += 1
                return
            if ord(char) < 0x20:
                self._invalid()
            if char == "\\":
                escaped = self.reader.take()
                if escaped is None:
                    self._invalid()
                if escaped == "u":
                    for _ in range(4):
                        digit = self.reader.take()
                        if digit is None or digit not in self._HEX:
                            self._invalid()
                elif escaped not in '"\\/bfnrt':
                    self._invalid()
            length += 1
            if length > MAX_JSON_STRING_CHARS:
                raise StructuredStreamValidationError("attachment_json_complexity_limit")

    def _literal(self, literal: str) -> None:
        for expected in literal:
            if self.reader.take() != expected:
                self._invalid()

    def _number(self) -> None:
        length = 0

        def consume() -> str | None:
            nonlocal length
            value = self.reader.take()
            if value is not None:
                length += 1
                if length > MAX_JSON_NUMBER_CHARS:
                    raise StructuredStreamValidationError("attachment_json_complexity_limit")
            return value

        if self.reader.peek() == "-":
            consume()
        char = self.reader.peek()
        if char == "0":
            consume()
            if self.reader.peek() in self._DIGITS:
                self._invalid()
        elif char is not None and char in "123456789":
            consume()
            while self.reader.peek() in self._DIGITS:
                consume()
        else:
            self._invalid()

        if self.reader.peek() == ".":
            consume()
            if self.reader.peek() not in self._DIGITS:
                self._invalid()
            while self.reader.peek() in self._DIGITS:
                consume()

        if self.reader.peek() in {"e", "E"}:
            consume()
            if self.reader.peek() in {"+", "-"}:
                consume()
            if self.reader.peek() not in self._DIGITS:
                self._invalid()
            while self.reader.peek() in self._DIGITS:
                consume()

    def _container_start(self) -> None:
        self.depth += 1
        self.max_depth_seen = max(self.max_depth_seen, self.depth)
        if self.depth > MAX_JSON_DEPTH:
            raise StructuredStreamValidationError("attachment_json_complexity_limit")

    def _object(self) -> None:
        self._expect("{")
        self._container_start()
        self._skip_ws()
        if self.reader.peek() == "}":
            self.reader.take()
            self.depth -= 1
            return
        while True:
            if self.reader.peek() != '"':
                self._invalid()
            self._string()
            self._skip_ws()
            self._expect(":")
            self._separator()
            self._skip_ws()
            self._value()
            self._skip_ws()
            char = self.reader.take()
            if char == "}":
                self.depth -= 1
                return
            if char != ",":
                self._invalid()
            self._separator()
            self._skip_ws()

    def _array(self) -> None:
        self._expect("[")
        self._container_start()
        self._skip_ws()
        if self.reader.peek() == "]":
            self.reader.take()
            self.depth -= 1
            return
        while True:
            self._value()
            self._skip_ws()
            char = self.reader.take()
            if char == "]":
                self.depth -= 1
                return
            if char != ",":
                self._invalid()
            self._separator()
            self._skip_ws()

    def _value(self) -> None:
        self._skip_ws()
        char = self.reader.peek()
        if char == "{":
            self._object()
        elif char == "[":
            self._array()
        elif char == '"':
            self._string()
        elif char == "t":
            self._literal("true")
        elif char == "f":
            self._literal("false")
        elif char == "n":
            self._literal("null")
        elif char == "-" or (char is not None and char in self._DIGITS):
            self._number()
        else:
            self._invalid()

    def validate(self) -> dict[str, int]:
        self._skip_ws()
        self._value()
        self._skip_ws()
        if self.reader.peek() is not None:
            self._invalid()
        return {
            "separator_count": self.separators,
            "string_count": self.strings,
            "max_depth": self.max_depth_seen,
        }


class _CsvScanner:
    """Strict RFC-4180-style comma/quote scanner with pre-allocation limits."""

    FIELD_START = 0
    UNQUOTED = 1
    QUOTED = 2
    AFTER_QUOTE = 3

    def __init__(self, reader: _CharReader):
        self.reader = reader
        self.rows = 0
        self.cells = 0
        self.row_cells = 0
        self.field_chars = 0
        self.row_chars = 0
        self.row_has_data = False
        self.state = self.FIELD_START

    def _invalid(self) -> None:
        raise StructuredStreamValidationError("attachment_invalid_csv")

    def _complexity(self) -> None:
        raise StructuredStreamValidationError("attachment_csv_complexity_limit")

    def _field_character(self) -> None:
        self.field_chars += 1
        if self.field_chars > MAX_CSV_FIELD_CHARS:
            self._complexity()

    def _raw_character(self, count: int = 1) -> None:
        self.row_chars += count
        if self.row_chars > MAX_CSV_ROW_CHARS:
            self._complexity()

    def _finish_field(self) -> None:
        self.row_cells += 1
        if self.row_cells > MAX_CSV_COLUMNS_PER_ROW or self.cells + self.row_cells > MAX_CSV_CELLS:
            self._complexity()
        self.field_chars = 0
        self.state = self.FIELD_START

    def _finish_record(self) -> None:
        if self.row_has_data or self.row_cells:
            self._finish_field()
            self.cells += self.row_cells
        self.rows += 1
        if self.rows > MAX_CSV_ROWS or self.cells > MAX_CSV_CELLS:
            self._complexity()
        self.row_cells = 0
        self.field_chars = 0
        self.row_chars = 0
        self.row_has_data = False
        self.state = self.FIELD_START

    def _consume_record_ending(self, char: str) -> None:
        if char == "\r" and self.reader.peek() == "\n":
            self.reader.take()

    def validate(self) -> dict[str, int]:
        while True:
            char = self.reader.take()
            if char is None:
                break

            if self.state == self.QUOTED:
                if char == '"':
                    if self.reader.peek() == '"':
                        self.reader.take()
                        self._field_character()
                        self._raw_character(2)
                    else:
                        self.state = self.AFTER_QUOTE
                        self._raw_character()
                else:
                    self._field_character()
                    self._raw_character()
                continue

            if self.state == self.AFTER_QUOTE:
                if char == ",":
                    self._raw_character()
                    self._finish_field()
                    self.row_has_data = True
                elif char in "\r\n":
                    self._consume_record_ending(char)
                    self._finish_record()
                else:
                    self._invalid()
                continue

            if self.state == self.FIELD_START:
                if char == '"':
                    self.state = self.QUOTED
                    self.row_has_data = True
                    self._raw_character()
                elif char == ",":
                    self._raw_character()
                    self._finish_field()
                    self.row_has_data = True
                elif char in "\r\n":
                    self._consume_record_ending(char)
                    self._finish_record()
                else:
                    self.state = self.UNQUOTED
                    self.row_has_data = True
                    self._field_character()
                    self._raw_character()
                continue

            # UNQUOTED: quote characters are ordinary data unless at field start.
            if char == ",":
                self._raw_character()
                self._finish_field()
                self.row_has_data = True
            elif char in "\r\n":
                self._consume_record_ending(char)
                self._finish_record()
            else:
                self._field_character()
                self._raw_character()

        if self.state == self.QUOTED:
            self._invalid()
        if self.row_has_data or self.row_cells or self.state != self.FIELD_START:
            self._finish_record()
        return {"row_count": self.rows, "cell_count": self.cells}


def _validation_limits(extension: str) -> dict[str, int]:
    limits = {"read_block_bytes": READ_BLOCK_BYTES}
    if extension == ".json":
        limits.update({
            "max_json_depth": MAX_JSON_DEPTH,
            "max_json_separators": MAX_JSON_SEPARATORS,
            "max_json_string_chars": MAX_JSON_STRING_CHARS,
            "max_json_number_chars": MAX_JSON_NUMBER_CHARS,
        })
    else:
        limits.update({
            "max_csv_rows": MAX_CSV_ROWS,
            "max_csv_cells": MAX_CSV_CELLS,
            "max_csv_columns_per_row": MAX_CSV_COLUMNS_PER_ROW,
            "max_csv_field_chars": MAX_CSV_FIELD_CHARS,
            "max_csv_row_chars": MAX_CSV_ROW_CHARS,
        })
    return limits


def validate_structured_attachment(
    store: attachment_store.AttachmentStore,
    *,
    attachment_id: str,
    conversation_id: str,
    extension: str,
    on_progress: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    """Validate JSON/CSV in bounded memory and persist IN_PROGRESS/terminal status."""
    normalized = extension.lower()
    if normalized not in {".json", ".csv"}:
        raise StructuredStreamValidationError("attachment_structured_format_not_supported")
    try:
        manifest = store.get_manifest(
            attachment_id=attachment_id,
            conversation_id=conversation_id,
        )
    except attachment_store.AttachmentStoreError as exc:
        raise StructuredStreamValidationError(exc.code) from None

    processor = "stdlib-json-stream-v1" if normalized == ".json" else "stdlib-csv-stream-v1"
    limits = _validation_limits(normalized)
    common_state = {
        "parser": processor,
        "parser_version": "1",
        "extension": normalized,
        "expected_bytes": int(manifest["size_bytes"]),
        "expected_sha256": str(manifest["sha256"]),
        "limits": limits,
    }

    try:
        opened_manifest, stream = store.open_source_stream(
            attachment_id=attachment_id,
            conversation_id=conversation_id,
        )
        manifest = opened_manifest
    except attachment_store.AttachmentStoreError as exc:
        try:
            store.record_structured_validation(
                attachment_id=attachment_id,
                conversation_id=conversation_id,
                validation={
                    **common_state,
                    "status": "INCONCLUSIVE",
                    "bytes_read": 0,
                    "integrity_verified": False,
                    "error_code": exc.code,
                },
            )
        except attachment_store.AttachmentStoreError as state_error:
            raise StructuredStreamValidationError(state_error.code) from None
        raise StructuredStreamValidationError(exc.code) from None
    try:
        store.record_structured_validation(
            attachment_id=attachment_id,
            conversation_id=conversation_id,
            validation={
                **common_state,
                "status": "IN_PROGRESS",
                "bytes_read": 0,
                "integrity_verified": False,
            },
        )
    except attachment_store.AttachmentStoreError as exc:
        stream.close()
        raise StructuredStreamValidationError(exc.code) from None

    scan_error: StructuredStreamValidationError | None = None
    statistics: dict[str, int] = {}
    bytes_read = 0
    integrity_verified = False
    blocks: Iterator[str] | None = None

    def current_offset() -> int:
        try:
            return int(stream.tell())
        except (OSError, ValueError):
            return 0

    scanner_error_codes = {
        "attachment_invalid_json",
        "attachment_invalid_csv",
        "attachment_json_complexity_limit",
        "attachment_csv_complexity_limit",
    }

    try:
        with stream:
            blocks = _verified_text_blocks(stream, manifest, on_progress=on_progress)
            reader = _CharReader(blocks)
            try:
                if normalized == ".json":
                    statistics = _JsonScanner(reader).validate()
                else:
                    statistics = _CsvScanner(reader).validate()
                integrity_verified = True
            except StructuredStreamValidationError as exc:
                scan_error = exc
                if exc.code in {
                    "attachment_invalid_encoding",
                    "attachment_binary_content_not_supported",
                }:
                    # The text-block iterator raises these only after consuming
                    # EOF and verifying the complete source digest and identity.
                    integrity_verified = True
                elif exc.code in scanner_error_codes and blocks is not None:
                    # A syntax/complexity error must not skip the full-source
                    # hash check. Drain the bounded stream; digest errors win.
                    try:
                        for _discarded in blocks:
                            pass
                        integrity_verified = True
                    except StructuredStreamValidationError as integrity_error:
                        scan_error = integrity_error
                        integrity_verified = integrity_error.code in {
                            "attachment_invalid_encoding",
                            "attachment_binary_content_not_supported",
                        }
                bytes_read = current_offset()
            except (OSError, ValueError, TypeError, KeyError):
                scan_error = StructuredStreamValidationError("attachment_stream_validation_failed")
                bytes_read = current_offset()
            if scan_error is None:
                bytes_read = current_offset()
    except (OSError, ValueError, TypeError, KeyError):
        scan_error = StructuredStreamValidationError("attachment_stream_validation_failed")
        bytes_read = current_offset()

    if scan_error is not None:
        status = (
            "INCONCLUSIVE"
            if scan_error.code in {
                "attachment_source_unavailable",
                "attachment_stream_validation_failed",
                "attachment_validation_cancelled",
            }
            else "FAILED"
        )
        store.record_structured_validation(
            attachment_id=attachment_id,
            conversation_id=conversation_id,
            validation={
                **common_state,
                "status": status,
                "bytes_read": min(bytes_read, int(manifest["size_bytes"])),
                "integrity_verified": integrity_verified,
                "error_code": scan_error.code,
            },
        )
        raise scan_error

    record = store.record_structured_validation(
        attachment_id=attachment_id,
        conversation_id=conversation_id,
        validation={
            **common_state,
            "status": "VALIDATED",
            "bytes_read": int(manifest["size_bytes"]),
            "integrity_verified": True,
            "statistics": statistics,
        },
    )
    return {
        "status": "VALIDATED",
        "processor": processor,
        "parser_version": "1",
        "bytes_read": int(manifest["size_bytes"]),
        "sha256": str(manifest["sha256"]),
        "limits": limits,
        "validation_record": record,
        **statistics,
    }
