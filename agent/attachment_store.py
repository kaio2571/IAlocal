#!/usr/bin/env python3
"""Bounded private storage for untrusted chat attachments; intake only."""
from __future__ import annotations

import base64
import codecs
import binascii
import hashlib
import hmac
import json
import os
import re
import shutil
import stat
import threading
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, BinaryIO

MAX_FILE_BYTES = 100 * 1024 * 1024
MAX_BASE64_FILE_BYTES = 8 * 1024 * 1024
MAX_CONVERSATION_BYTES = 250 * 1024 * 1024
MAX_ATTACHMENTS_PER_CONVERSATION = 10
DEFAULT_RETENTION_SECONDS = 7 * 86400
ATTACHMENT_ID_RE = re.compile(r"^[0-9a-f]{32}$")
CONVERSATION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
ALLOWED_EXTENSIONS = {
    ".txt": "text/plain", ".md": "text/markdown", ".csv": "text/csv", ".json": "application/json",
    ".py": "text/plain", ".js": "text/plain", ".mjs": "text/plain", ".cjs": "text/plain",
    ".ts": "text/plain", ".tsx": "text/plain", ".jsx": "text/plain", ".html": "text/html",
    ".htm": "text/html", ".css": "text/css", ".scss": "text/plain", ".sh": "text/plain",
    ".bash": "text/plain", ".rs": "text/plain", ".toml": "text/plain", ".yaml": "text/plain",
    ".yml": "text/plain", ".xml": "application/xml", ".sql": "text/plain", ".c": "text/plain",
    ".h": "text/plain", ".cc": "text/plain", ".cpp": "text/plain", ".hpp": "text/plain",
    ".java": "text/plain", ".go": "text/plain", ".rb": "text/plain", ".php": "text/plain",
    ".swift": "text/plain", ".kt": "text/plain", ".kts": "text/plain",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".tif": "image/tiff", ".tiff": "image/tiff", ".bmp": "image/bmp",
}
BINARY_ATTACHMENT_EXTENSIONS = frozenset({
    ".docx", ".xlsx", ".pptx", ".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp",
})
_STORE_LOCK = threading.RLock()
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_FORBIDDEN_BIDI = set("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")


class AttachmentStoreError(ValueError):
    """Stable code suitable for mapping to a safe HTTP response."""
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def validate_conversation_id(value: Any) -> str:
    if not isinstance(value, str) or not CONVERSATION_ID_RE.fullmatch(value):
        raise AttachmentStoreError("invalid_conversation_id")
    return value


def validate_filename(value: Any) -> tuple[str, str, str]:
    if not isinstance(value, str):
        raise AttachmentStoreError("invalid_filename")
    name = unicodedata.normalize("NFC", value).strip()
    if not name or name in {".", ".."} or len(name.encode("utf-8")) > 255:
        raise AttachmentStoreError("invalid_filename")
    if any(c in name for c in ("/", "\\")) or any(unicodedata.category(c) == "Cc" or c in _FORBIDDEN_BIDI for c in name):
        raise AttachmentStoreError("invalid_filename")
    extension = Path(name).suffix.lower()
    media_type = ALLOWED_EXTENSIONS.get(extension)
    if media_type is None:
        raise AttachmentStoreError("file_type_not_allowed")
    return name, extension, media_type


def decode_binary_base64(encoded: Any, max_bytes: int = MAX_BASE64_FILE_BYTES) -> bytes:
    """Decode bounded Office-container bytes without imposing text/UTF-8 rules."""
    if not isinstance(encoded, str) or not encoded:
        raise AttachmentStoreError("invalid_file_content")
    if len(encoded) > 4 * ((max_bytes + 2) // 3):
        raise AttachmentStoreError("file_too_large")
    try:
        raw = base64.b64decode(encoded.encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError):
        raise AttachmentStoreError("invalid_base64") from None
    if not raw:
        raise AttachmentStoreError("empty_file")
    if len(raw) > max_bytes:
        raise AttachmentStoreError("file_too_large")
    if not raw.startswith(b"PK\x03\x04"):
        raise AttachmentStoreError("invalid_office_container")
    return raw


def decode_media_base64(encoded: Any, extension: str, max_bytes: int = MAX_BASE64_FILE_BYTES) -> bytes:
    if not isinstance(encoded, str) or not encoded:
        raise AttachmentStoreError("invalid_file_content")
    if len(encoded) > 4 * ((max_bytes + 2) // 3):
        raise AttachmentStoreError("file_too_large")
    try:
        raw = base64.b64decode(encoded.encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError):
        raise AttachmentStoreError("invalid_base64") from None
    if not raw or len(raw) > max_bytes:
        raise AttachmentStoreError("empty_file" if not raw else "file_too_large")
    signatures = {
        ".pdf": (b"%PDF-",), ".png": (b"\x89PNG\r\n\x1a\n",),
        ".jpg": (b"\xff\xd8\xff",), ".jpeg": (b"\xff\xd8\xff",),
        ".tif": (b"II*\x00", b"MM\x00*"), ".tiff": (b"II*\x00", b"MM\x00*"),
        ".bmp": (b"BM",),
    }
    if not any(raw.startswith(prefix) for prefix in signatures.get(extension, ())):
        raise AttachmentStoreError("invalid_media_signature")
    return raw


def decode_text_base64(encoded: Any, max_bytes: int = MAX_BASE64_FILE_BYTES) -> bytes:
    if not isinstance(encoded, str) or not encoded:
        raise AttachmentStoreError("invalid_file_content")
    if len(encoded) > 4 * ((max_bytes + 2) // 3):
        raise AttachmentStoreError("file_too_large")
    try:
        raw = base64.b64decode(encoded.encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError):
        raise AttachmentStoreError("invalid_base64") from None
    if not raw:
        raise AttachmentStoreError("empty_file")
    if len(raw) > max_bytes:
        raise AttachmentStoreError("file_too_large")
    if b"\x00" in raw:
        raise AttachmentStoreError("binary_content_not_supported")
    try:
        raw.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError:
        raise AttachmentStoreError("invalid_text_encoding") from None
    return raw


class AttachmentStore:
    """Private source + manifest store. File content is never executed or trusted."""
    def __init__(self, root: str | Path, *, max_file_bytes: int = MAX_FILE_BYTES,
                 max_attachments_per_conversation: int = MAX_ATTACHMENTS_PER_CONVERSATION,
                 retention_seconds: int = DEFAULT_RETENTION_SECONDS):
        self.root = Path(root).expanduser()
        if not self.root.is_absolute():
            raise AttachmentStoreError("storage_root_must_be_absolute")
        if max_file_bytes < 1 or max_attachments_per_conversation < 1 or retention_seconds < 0:
            raise AttachmentStoreError("invalid_store_limits")
        self.max_file_bytes = int(max_file_bytes)
        self.max_attachments_per_conversation = int(max_attachments_per_conversation)
        self.retention_seconds = int(retention_seconds)

    def _ensure_root(self) -> None:
        try:
            self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
            info = self.root.lstat()
            if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
                raise AttachmentStoreError("unsafe_storage_root")
            os.chmod(self.root, 0o700)
        except AttachmentStoreError:
            raise
        except OSError:
            raise AttachmentStoreError("storage_unavailable") from None

    @staticmethod
    def _attachment_id(value: Any) -> str:
        if not isinstance(value, str) or not ATTACHMENT_ID_RE.fullmatch(value):
            raise AttachmentStoreError("invalid_attachment_id")
        return value

    def _directory(self, attachment_id: Any) -> Path:
        return self.root / self._attachment_id(attachment_id)

    @staticmethod
    def _read_regular(path: Path, limit: int) -> bytes:
        fd = os.open(path, os.O_RDONLY | _NOFOLLOW)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                raise AttachmentStoreError("attachment_source_unavailable")
            with os.fdopen(fd, "rb") as stream:
                data = stream.read(limit + 1)
            if len(data) > limit:
                raise AttachmentStoreError("attachment_source_unavailable")
            return data
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            raise

    @staticmethod
    def _write_exclusive(path: Path, data: bytes) -> None:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW, 0o600)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            raise

    @staticmethod
    def _write_manifest(directory: Path, manifest: dict[str, Any]) -> None:
        data = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        temporary = directory / (".manifest-" + uuid.uuid4().hex + ".tmp")
        AttachmentStore._write_exclusive(temporary, data)
        os.replace(temporary, directory / "manifest.json")
        os.chmod(directory / "manifest.json", 0o600)

    def _usage_for_conversation(self, conversation_id: str) -> tuple[int, int]:
        count = 0
        total_bytes = 0
        for directory in self.root.iterdir():
            try:
                info = directory.lstat()
                if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode) or not ATTACHMENT_ID_RE.fullmatch(directory.name):
                    continue
                manifest = json.loads(self._read_regular(directory / "manifest.json", 256 * 1024).decode("utf-8"))
                if isinstance(manifest, dict) and manifest.get("conversation_id") == conversation_id:
                    count += 1
                    size = manifest.get("size_bytes", 0)
                    if isinstance(size, int) and size > 0:
                        total_bytes += size
            except (OSError, ValueError, TypeError):
                continue
        return count, total_bytes

    def conversation_usage(self, conversation_id: str) -> tuple[int, int]:
        conversation_id = validate_conversation_id(conversation_id)
        with _STORE_LOCK:
            self._ensure_root()
            return self._usage_for_conversation(conversation_id)

    def _count_for_conversation(self, conversation_id: str) -> int:
        return self._usage_for_conversation(conversation_id)[0]

    def ingest_base64(self, *, conversation_id: str, filename: str, content_base64: str) -> dict[str, Any]:
        conversation_id = validate_conversation_id(conversation_id)
        name, extension, media_type = validate_filename(filename)
        raw = (
            decode_binary_base64(content_base64, min(self.max_file_bytes, MAX_BASE64_FILE_BYTES))
            if extension in {".docx", ".xlsx", ".pptx"}
            else decode_media_base64(content_base64, extension, min(self.max_file_bytes, MAX_BASE64_FILE_BYTES)) if extension in {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
            else decode_text_base64(content_base64, min(self.max_file_bytes, MAX_BASE64_FILE_BYTES))
        )
        now = datetime.now(timezone.utc)
        timestamp = lambda value: value.isoformat(timespec="seconds").replace("+00:00", "Z")
        manifest = {
            "schema_version": 1, "attachment_id": "", "conversation_id": conversation_id,
            "original_name": name, "media_type_from_extension": media_type, "extension": extension,
            "size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "status": "accepted",
            "processor_id": "pending", "processor_version": "0", "created_at": timestamp(now),
            "expires_at": timestamp(now + timedelta(seconds=self.retention_seconds)),
            "extraction": {"extracted_bytes": 0}, "coverage": "none",
            "warnings": ["Conteúdo recebido; extração ainda não executada."], "exclusions": [],
            "trust": "untrusted_document_data",
        }
        with _STORE_LOCK:
            self._ensure_root()
            self.prune_expired()
            existing_count, existing_bytes = self._usage_for_conversation(conversation_id)
            if existing_count >= self.max_attachments_per_conversation:
                raise AttachmentStoreError("conversation_attachment_limit_reached")
            if existing_bytes + len(raw) > MAX_CONVERSATION_BYTES:
                raise AttachmentStoreError("conversation_storage_limit_reached")
            directory = None
            try:
                for _ in range(3):
                    attachment_id = uuid.uuid4().hex
                    candidate = self._directory(attachment_id)
                    try:
                        os.mkdir(candidate, 0o700)
                        directory = candidate
                        break
                    except FileExistsError:
                        continue
                if directory is None:
                    raise AttachmentStoreError("attachment_id_collision")
                manifest["attachment_id"] = attachment_id
                self._write_exclusive(directory / "source.bin", raw)
                self._write_manifest(directory, manifest)
            except (AttachmentStoreError, OSError) as exc:
                if directory is not None:
                    shutil.rmtree(directory, ignore_errors=True)
                if isinstance(exc, AttachmentStoreError):
                    raise
                raise AttachmentStoreError("storage_write_failed") from None
        return dict(manifest)

    def ingest_uploaded_file(
        self, *, conversation_id: str, filename: str, source_path: str | Path,
        attachment_id: str | None = None, source_upload_id: str | None = None,
        expected_sha256: str | None = None,
    ) -> dict[str, Any]:
        """Validate and atomically publish a staged UTF-8 file, idempotently when upload IDs are supplied."""
        conversation_id = validate_conversation_id(conversation_id)
        name, extension, media_type = validate_filename(filename)
        final_id = self._attachment_id(attachment_id) if attachment_id is not None else uuid.uuid4().hex
        if source_upload_id is not None and not ATTACHMENT_ID_RE.fullmatch(source_upload_id):
            raise AttachmentStoreError("invalid_upload_id")
        source = Path(source_path)
        root_resolved = self.root.resolve()
        try:
            source_info = source.lstat()
            if not stat.S_ISREG(source_info.st_mode) or stat.S_ISLNK(source_info.st_mode):
                raise AttachmentStoreError("attachment_source_unavailable")
            resolved_source = source.resolve(strict=True)
            if not resolved_source.is_relative_to(root_resolved):
                raise AttachmentStoreError("unsafe_attachment_source")
            cursor = source.parent
            while cursor != self.root and cursor != cursor.parent:
                component = cursor.lstat()
                if not stat.S_ISDIR(component.st_mode) or stat.S_ISLNK(component.st_mode):
                    raise AttachmentStoreError("unsafe_attachment_source")
                cursor = cursor.parent
            size_bytes = int(source_info.st_size)
            if size_bytes < 1:
                raise AttachmentStoreError("empty_file")
            if size_bytes > self.max_file_bytes:
                raise AttachmentStoreError("file_too_large")

            digest = hashlib.sha256()
            is_binary = extension in BINARY_ATTACHMENT_EXTENSIONS
            decoder = None if is_binary else codecs.getincrementaldecoder("utf-8-sig")("strict")
            prefix = bytearray()
            fd = os.open(source, os.O_RDONLY | _NOFOLLOW)
            try:
                opened = os.fstat(fd)
                if not stat.S_ISREG(opened.st_mode) or opened.st_dev != source_info.st_dev or opened.st_ino != source_info.st_ino:
                    raise AttachmentStoreError("attachment_source_unavailable")
                with os.fdopen(fd, "rb") as handle:
                    measured = 0
                    while True:
                        block = handle.read(1024 * 1024)
                        if not block:
                            break
                        if is_binary:
                            if len(prefix) < 8:
                                prefix.extend(block[:8 - len(prefix)])
                        else:
                            if b"\x00" in block:
                                raise AttachmentStoreError("binary_content_not_supported")
                            try:
                                decoder.decode(block, final=False)
                            except UnicodeDecodeError:
                                raise AttachmentStoreError("invalid_text_encoding") from None
                        digest.update(block)
                        measured += len(block)
                    if decoder is not None:
                        try:
                            decoder.decode(b"", final=True)
                        except UnicodeDecodeError:
                            raise AttachmentStoreError("invalid_text_encoding") from None
                if is_binary:
                    signatures = {
                        ".docx": b"PK\x03\x04", ".xlsx": b"PK\x03\x04", ".pptx": b"PK\x03\x04",
                        ".pdf": b"%PDF-", ".png": b"\x89PNG\r\n\x1a\n",
                        ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff",
                        ".tif": (b"II*\x00", b"MM\x00*"), ".tiff": (b"II*\x00", b"MM\x00*"),
                        ".bmp": b"BM",
                    }
                    expected = signatures[extension]
                    valid = (bytes(prefix).startswith(expected) if isinstance(expected, bytes)
                             else any(bytes(prefix).startswith(item) for item in expected))
                    if not valid:
                        raise AttachmentStoreError("invalid_media_signature")
                if measured != size_bytes:
                    raise AttachmentStoreError("attachment_integrity_mismatch")
            except Exception:
                try:
                    os.close(fd)
                except OSError:
                    pass
                raise
        except AttachmentStoreError:
            raise
        except FileNotFoundError:
            raise AttachmentStoreError("attachment_source_unavailable") from None
        except OSError:
            raise AttachmentStoreError("attachment_source_unavailable") from None

        actual_digest = digest.hexdigest()
        if expected_sha256 is not None and not hmac.compare_digest(actual_digest, str(expected_sha256)):
            raise AttachmentStoreError("attachment_integrity_mismatch")

        now = datetime.now(timezone.utc)
        timestamp = lambda value: value.isoformat(timespec="seconds").replace("+00:00", "Z")
        manifest = {
            "schema_version": 1, "attachment_id": final_id, "conversation_id": conversation_id,
            "original_name": name, "media_type_from_extension": media_type, "extension": extension,
            "size_bytes": size_bytes, "sha256": actual_digest, "status": "accepted",
            "processor_id": "pending", "processor_version": "0", "created_at": timestamp(now),
            "expires_at": timestamp(now + timedelta(seconds=self.retention_seconds)),
            "extraction": {"extracted_bytes": 0}, "coverage": "none",
            "warnings": ["Conteúdo recebido; extração ainda não executada."],
            "exclusions": [], "trust": "untrusted_document_data",
            "ingest_transport": "resumable_binary_chunks" if source_upload_id else "local_file",
        }
        if source_upload_id:
            manifest["source_upload_id"] = source_upload_id

        with _STORE_LOCK:
            self._ensure_root()
            self.prune_expired()
            target = self._directory(final_id)
            try:
                target_info = target.lstat()
            except FileNotFoundError:
                target_info = None
            if target_info is not None:
                if not stat.S_ISDIR(target_info.st_mode) or stat.S_ISLNK(target_info.st_mode):
                    raise AttachmentStoreError("attachment_id_collision")
                try:
                    existing = json.loads(self._read_regular(target / "manifest.json", 256 * 1024).decode("utf-8"))
                except (OSError, ValueError, TypeError):
                    existing = None
                if (source_upload_id and isinstance(existing, dict)
                        and existing.get("source_upload_id") == source_upload_id
                        and existing.get("conversation_id") == conversation_id
                        and existing.get("size_bytes") == size_bytes
                        and hmac.compare_digest(str(existing.get("sha256", "")), actual_digest)):
                    return existing
                # A target with no manifest can be a crash residue from this same
                # preallocated upload ID. It is safe to recover only for upload-scoped IDs.
                if source_upload_id and existing is None:
                    shutil.rmtree(target)
                else:
                    raise AttachmentStoreError("attachment_id_collision")

            if source_upload_id:
                # A crash between staging directory creation and atomic publication can
                # leave a private .ingest directory. The same upload ID owns this prefix,
                # so it is safe to remove only real directories with this exact prefix.
                for stale in self.root.glob(".ingest-" + final_id + "-*"):
                    try:
                        stale_info = stale.lstat()
                        if stat.S_ISDIR(stale_info.st_mode) and not stat.S_ISLNK(stale_info.st_mode):
                            shutil.rmtree(stale)
                    except FileNotFoundError:
                        pass

            existing_count, existing_bytes = self._usage_for_conversation(conversation_id)
            if existing_count >= self.max_attachments_per_conversation:
                raise AttachmentStoreError("conversation_attachment_limit_reached")
            if existing_bytes + size_bytes > MAX_CONVERSATION_BYTES:
                raise AttachmentStoreError("conversation_storage_limit_reached")

            staging = self.root / (".ingest-" + final_id + "-" + uuid.uuid4().hex)
            try:
                os.mkdir(staging, 0o700)
                current = source.lstat()
                if (not stat.S_ISREG(current.st_mode) or stat.S_ISLNK(current.st_mode)
                        or current.st_dev != source_info.st_dev or current.st_ino != source_info.st_ino):
                    raise AttachmentStoreError("attachment_source_unavailable")
                os.replace(source, staging / "source.bin")
                os.chmod(staging / "source.bin", 0o600)
                self._write_manifest(staging, manifest)
                os.replace(staging, target)
            except (AttachmentStoreError, OSError) as exc:
                shutil.rmtree(staging, ignore_errors=True)
                if isinstance(exc, AttachmentStoreError):
                    raise
                raise AttachmentStoreError("storage_write_failed") from None
        return dict(manifest)

    def get_manifest(self, *, attachment_id: str, conversation_id: str) -> dict[str, Any]:
        conversation_id = validate_conversation_id(conversation_id)
        directory = self._directory(attachment_id)
        try:
            info = directory.lstat()
            if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
                raise AttachmentStoreError("attachment_not_found")
            manifest = json.loads(self._read_regular(directory / "manifest.json", 256 * 1024).decode("utf-8"))
        except AttachmentStoreError:
            raise
        except (OSError, ValueError, TypeError):
            raise AttachmentStoreError("attachment_not_found") from None
        if not isinstance(manifest, dict) or not hmac.compare_digest(str(manifest.get("conversation_id", "")), conversation_id):
            raise AttachmentStoreError("attachment_not_found")
        try:
            expires = datetime.fromisoformat(str(manifest["expires_at"]).replace("Z", "+00:00"))
        except (KeyError, TypeError, ValueError):
            raise AttachmentStoreError("attachment_not_found") from None
        if expires <= datetime.now(timezone.utc):
            with _STORE_LOCK:
                try:
                    current = directory.lstat()
                    if stat.S_ISDIR(current.st_mode) and not stat.S_ISLNK(current.st_mode):
                        shutil.rmtree(directory)
                except FileNotFoundError:
                    pass
                except OSError:
                    raise AttachmentStoreError("attachment_delete_failed") from None
            raise AttachmentStoreError("attachment_expired")
        return manifest

    def record_structured_validation(
        self, *, attachment_id: str, conversation_id: str, validation: dict[str, Any]
    ) -> dict[str, Any]:
        """Atomically persist content-free validation state in the private manifest."""
        conversation_id = validate_conversation_id(conversation_id)
        if not isinstance(validation, dict):
            raise AttachmentStoreError("invalid_structured_validation_state")
        status = validation.get("status")
        extension = validation.get("extension")
        parser = validation.get("parser")
        if status not in {"IN_PROGRESS", "VALIDATED", "FAILED", "INCONCLUSIVE"}:
            raise AttachmentStoreError("invalid_structured_validation_state")
        if extension not in {".json", ".csv"}:
            raise AttachmentStoreError("invalid_structured_validation_state")
        expected_parser = "stdlib-json-stream-v1" if extension == ".json" else "stdlib-csv-stream-v1"
        if parser != expected_parser or validation.get("parser_version") != "1":
            raise AttachmentStoreError("invalid_structured_validation_state")

        try:
            expected_bytes = int(validation.get("expected_bytes"))
            bytes_read = int(validation.get("bytes_read", 0))
        except (TypeError, ValueError, OverflowError):
            raise AttachmentStoreError("invalid_structured_validation_state") from None
        expected_sha256 = str(validation.get("expected_sha256") or "")
        if (expected_bytes < 1 or bytes_read < 0 or bytes_read > expected_bytes
                or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256)):
            raise AttachmentStoreError("invalid_structured_validation_state")

        error_code = validation.get("error_code")
        if error_code is not None and (
            not isinstance(error_code, str) or not re.fullmatch(r"[a-z0-9_]{1,96}", error_code)
        ):
            raise AttachmentStoreError("invalid_structured_validation_state")
        integrity_verified = validation.get("integrity_verified") is True
        if status == "VALIDATED" and not integrity_verified:
            raise AttachmentStoreError("invalid_structured_validation_state")

        allowed_limits = {
            "read_block_bytes", "max_json_depth", "max_json_separators",
            "max_json_string_chars", "max_json_number_chars", "max_csv_rows",
            "max_csv_cells", "max_csv_columns_per_row", "max_csv_field_chars",
            "max_csv_row_chars",
        }
        limits = validation.get("limits") or {}
        statistics = validation.get("statistics") or {}
        if (not isinstance(limits, dict) or set(limits) - allowed_limits
                or any(not isinstance(value, int) or isinstance(value, bool) or value < 1
                       for value in limits.values())
                or not isinstance(statistics, dict)
                or set(statistics) - {"separator_count", "string_count", "max_depth", "row_count", "cell_count"}
                or any(not isinstance(value, int) or isinstance(value, bool) or value < 0
                       for value in statistics.values())):
            raise AttachmentStoreError("invalid_structured_validation_state")

        now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        record = {
            "status": status,
            "parser": parser,
            "parser_version": "1",
            "extension": extension,
            "expected_bytes": expected_bytes,
            "expected_sha256": expected_sha256,
            "bytes_read": bytes_read,
            "integrity_verified": integrity_verified,
            "limits": dict(limits),
            "statistics": dict(statistics),
            "error_code": error_code,
            "updated_at": now,
        }
        with _STORE_LOCK:
            manifest = self.get_manifest(attachment_id=attachment_id, conversation_id=conversation_id)
            if (int(manifest.get("size_bytes") or -1) != expected_bytes
                    or not hmac.compare_digest(str(manifest.get("sha256") or ""), expected_sha256)
                    or str(manifest.get("extension") or "").lower() != extension):
                raise AttachmentStoreError("attachment_integrity_mismatch")
            previous = manifest.get("structured_validation")
            history = previous.get("history", []) if isinstance(previous, dict) else []
            latest = previous.get("latest") if isinstance(previous, dict) else None
            history = [item for item in history if isinstance(item, dict)][-2:]
            if isinstance(latest, dict):
                previous_status = latest.get("status")
                if previous_status == "IN_PROGRESS":
                    if status == "IN_PROGRESS":
                        interrupted = dict(latest)
                        interrupted["status"] = "INCONCLUSIVE"
                        interrupted["error_code"] = "validation_interrupted"
                        interrupted["updated_at"] = now
                        history.append(interrupted)
                    # A terminal status closes the currently running attempt rather
                    # than misclassifying that same attempt as interrupted.
                else:
                    history.append(dict(latest))
            manifest["structured_validation"] = {
                "latest": record,
                "history": history[-3:],
            }
            self._write_manifest(self._directory(attachment_id), manifest)
        return dict(record)

    def open_source_stream(self, *, attachment_id: str, conversation_id: str) -> tuple[dict[str, Any], BinaryIO]:
        """Open a verified-identity source descriptor for bounded streaming reads."""
        manifest = self.get_manifest(attachment_id=attachment_id, conversation_id=conversation_id)
        path = self._directory(attachment_id) / "source.bin"
        try:
            fd = os.open(path, os.O_RDONLY | _NOFOLLOW)
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_size != int(manifest.get("size_bytes") or -1)):
                os.close(fd)
                raise AttachmentStoreError("attachment_source_unavailable")
            stream = os.fdopen(fd, "rb")
            return manifest, stream
        except AttachmentStoreError:
            raise
        except OSError:
            raise AttachmentStoreError("attachment_source_unavailable") from None

    def read_source(self, *, attachment_id: str, conversation_id: str) -> bytes:
        manifest = self.get_manifest(attachment_id=attachment_id, conversation_id=conversation_id)
        try:
            raw = self._read_regular(self._directory(attachment_id) / "source.bin", self.max_file_bytes)
        except AttachmentStoreError:
            raise
        except OSError:
            raise AttachmentStoreError("attachment_source_unavailable") from None
        digest = hashlib.sha256(raw).hexdigest()
        if len(raw) != manifest.get("size_bytes") or not hmac.compare_digest(digest, str(manifest.get("sha256", ""))):
            raise AttachmentStoreError("attachment_integrity_mismatch")
        return raw

    def delete(self, *, attachment_id: str, conversation_id: str) -> bool:
        conversation_id = validate_conversation_id(conversation_id)
        directory = self._directory(attachment_id)
        with _STORE_LOCK:
            try:
                info = directory.lstat()
            except FileNotFoundError:
                return False
            except OSError:
                raise AttachmentStoreError("attachment_delete_failed") from None

            if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
                raise AttachmentStoreError("attachment_not_found")

            try:
                self.get_manifest(attachment_id=attachment_id, conversation_id=conversation_id)
            except AttachmentStoreError as exc:
                if exc.code == "attachment_expired":
                    return False
                if exc.code == "attachment_not_found":
                    # Do not turn a foreign conversation's ID into a successful delete.
                    # A second lstat distinguishes a genuinely concurrent disappearance.
                    try:
                        directory.lstat()
                    except FileNotFoundError:
                        return False
                raise

            try:
                shutil.rmtree(directory)
            except FileNotFoundError:
                return False
            except OSError:
                raise AttachmentStoreError("attachment_delete_failed") from None
        return True

    def prune_expired(self, *, now: datetime | None = None) -> int:
        current = now or datetime.now(timezone.utc)
        with _STORE_LOCK:
            try:
                info = self.root.lstat()
                if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
                    raise AttachmentStoreError("unsafe_storage_root")
                candidates = list(self.root.iterdir())
            except FileNotFoundError:
                return 0
            except OSError:
                raise AttachmentStoreError("storage_unavailable") from None
            removed = 0
            for directory in candidates:
                try:
                    info = directory.lstat()
                    if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode) or not ATTACHMENT_ID_RE.fullmatch(directory.name):
                        continue
                    manifest = json.loads(self._read_regular(directory / "manifest.json", 256 * 1024).decode("utf-8"))
                    expires = datetime.fromisoformat(str(manifest["expires_at"]).replace("Z", "+00:00"))
                    if expires <= current:
                        shutil.rmtree(directory)
                        removed += 1
                except (OSError, ValueError, KeyError, TypeError):
                    continue
            return removed
