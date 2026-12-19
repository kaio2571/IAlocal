#!/usr/bin/env python3
"""Resumable, bounded binary intake for local chat attachments.

The browser transfers fixed-size binary chunks. This module owns upload sessions,
integrity checks, storage reservations and atomic publication into AttachmentStore.
"""
from __future__ import annotations

import codecs
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import threading
import uuid
import weakref
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, BinaryIO

import attachment_store

MAX_UPLOAD_BYTES = 100 * 1024 * 1024
DEFAULT_CHUNK_BYTES = 4 * 1024 * 1024
MAX_CONVERSATION_BYTES = 250 * 1024 * 1024
DISK_RESERVE_BYTES = 256 * 1024 * 1024
DEFAULT_UPLOAD_TTL_SECONDS = 24 * 60 * 60
UPLOAD_ID_RE = re.compile(r"^[0-9a-f]{32}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_LOCK_GUARD = threading.Lock()
_UPLOAD_LOCKS: weakref.WeakValueDictionary[str, threading.RLock] = weakref.WeakValueDictionary()


class UploadError(ValueError):
    """Stable upload error suitable for safe HTTP responses."""

    def __init__(self, code: str, *, status: int = 400):
        super().__init__(code)
        self.code = code
        self.status = status


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _timestamp(value: datetime) -> str:
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def _lock_for(path: Path) -> threading.RLock:
    key = str(path)
    with _LOCK_GUARD:
        lock = _UPLOAD_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _UPLOAD_LOCKS[key] = lock
        return lock


class BinaryAttachmentUploadManager:
    """Manage one conversation-scoped resumable upload namespace."""

    def __init__(
        self,
        store: attachment_store.AttachmentStore,
        *,
        chunk_size: int = DEFAULT_CHUNK_BYTES,
        max_file_bytes: int = MAX_UPLOAD_BYTES,
        conversation_quota_bytes: int = MAX_CONVERSATION_BYTES,
        disk_reserve_bytes: int = DISK_RESERVE_BYTES,
        retention_seconds: int = DEFAULT_UPLOAD_TTL_SECONDS,
    ):
        if not 1 <= chunk_size <= DEFAULT_CHUNK_BYTES:
            raise UploadError("invalid_upload_configuration")
        if not 1 <= max_file_bytes <= MAX_UPLOAD_BYTES or retention_seconds < 0:
            raise UploadError("invalid_upload_configuration")
        self.store = store
        self.root = store.root / ".uploads"
        self.chunk_size = int(chunk_size)
        self.max_file_bytes = int(max_file_bytes)
        self.conversation_quota_bytes = int(conversation_quota_bytes)
        self.disk_reserve_bytes = max(0, int(disk_reserve_bytes))
        self.retention_seconds = int(retention_seconds)

    def _ensure_root(self) -> None:
        self.store._ensure_root()
        try:
            self.root.mkdir(mode=0o700, exist_ok=True)
            info = self.root.lstat()
            if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
                raise UploadError("unsafe_upload_storage", status=507)
            os.chmod(self.root, 0o700)
        except UploadError:
            raise
        except OSError:
            raise UploadError("upload_storage_unavailable", status=507) from None

    def _session_id(self, value: Any) -> str:
        if not isinstance(value, str) or not UPLOAD_ID_RE.fullmatch(value):
            raise UploadError("invalid_upload_id")
        return value

    def _session_dir(self, upload_id: Any) -> Path:
        return self.root / self._session_id(upload_id)

    def _validate_manifest(self, upload_id: str, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict) or payload.get("upload_id") != upload_id:
            raise UploadError("upload_manifest_invalid")
        schema_version = payload.get("schema_version")
        if (not isinstance(schema_version, int) or isinstance(schema_version, bool)
                or schema_version != 1
                or payload.get("status") not in {"uploading", "finalizing", "completed"}):
            raise UploadError("upload_manifest_invalid")
        try:
            attachment_store.validate_conversation_id(payload.get("conversation_id"))
            attachment_store.validate_filename(payload.get("filename"))
            size = payload.get("size_bytes")
            chunk_size = payload.get("chunk_size")
            total_chunks = payload.get("total_chunks")
            received_bytes = payload.get("received_bytes")
            if (not isinstance(size, int) or isinstance(size, bool) or not 1 <= size <= self.max_file_bytes
                    or not isinstance(chunk_size, int) or isinstance(chunk_size, bool)
                    or not 1 <= chunk_size <= self.chunk_size
                    or not isinstance(total_chunks, int) or isinstance(total_chunks, bool)
                    or total_chunks != (size + chunk_size - 1) // chunk_size
                    or not isinstance(received_bytes, int) or isinstance(received_bytes, bool)):
                raise UploadError("upload_manifest_invalid")
            received = payload.get("received_chunks")
            if not isinstance(received, dict):
                raise UploadError("upload_manifest_invalid")
            calculated = 0
            for key, value in received.items():
                if (not isinstance(key, str) or not key.isdigit() or str(int(key)) != key
                        or not isinstance(value, dict)):
                    raise UploadError("upload_manifest_invalid")
                index = int(key)
                part_size = value.get("size_bytes")
                digest = value.get("sha256")
                expected_part = min(chunk_size, size - (index * chunk_size))
                if (index < 0 or index >= total_chunks
                        or not isinstance(part_size, int) or isinstance(part_size, bool)
                        or part_size != expected_part
                        or not isinstance(digest, str) or not SHA256_RE.fullmatch(digest)):
                    raise UploadError("upload_manifest_invalid")
                calculated += part_size
            if calculated != received_bytes:
                raise UploadError("upload_manifest_invalid")
            expires = payload.get("expires_at")
            if not isinstance(expires, str):
                raise UploadError("upload_manifest_invalid")
            expires_value = datetime.fromisoformat(expires.replace("Z", "+00:00"))
            if expires_value.tzinfo is None or expires_value.utcoffset() is None:
                raise UploadError("upload_manifest_invalid")
            if payload["status"] in {"finalizing", "completed"}:
                attachment_id = payload.get("attachment_id")
                final_digest = payload.get("final_sha256") or payload.get("sha256")
                if (not isinstance(attachment_id, str) or not UPLOAD_ID_RE.fullmatch(attachment_id)
                        or not isinstance(final_digest, str) or not SHA256_RE.fullmatch(final_digest)):
                    raise UploadError("upload_manifest_invalid")
        except attachment_store.AttachmentStoreError:
            raise UploadError("upload_manifest_invalid") from None
        except (KeyError, TypeError, ValueError, OverflowError):
            raise UploadError("upload_manifest_invalid") from None
        return payload

    def _read_manifest(self, upload_id: Any) -> dict[str, Any]:
        directory = self._session_dir(upload_id)
        try:
            directory_info = directory.lstat()
            if not stat.S_ISDIR(directory_info.st_mode) or stat.S_ISLNK(directory_info.st_mode):
                raise UploadError("upload_not_found", status=404)
            path = directory / "manifest.json"
            fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_size > 256 * 1024:
                    raise UploadError("upload_manifest_invalid")
                with os.fdopen(fd, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
            except Exception:
                try:
                    os.close(fd)
                except OSError:
                    pass
                raise
        except UploadError:
            raise
        except FileNotFoundError:
            raise UploadError("upload_not_found", status=404) from None
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            raise UploadError("upload_manifest_invalid") from None
        return self._validate_manifest(str(upload_id), payload)

    def _write_manifest(self, upload_id: str, payload: dict[str, Any]) -> None:
        directory = self._session_dir(upload_id)
        temporary = directory / (".manifest-" + uuid.uuid4().hex + ".tmp")
        data = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(temporary, flags, 0o600)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, directory / "manifest.json")
            os.chmod(directory / "manifest.json", 0o600)
            directory_fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except Exception:
            try:
                temporary.unlink()
            except OSError:
                pass
            raise

    def _iter_manifests(self):
        self._ensure_root()
        for directory in self.root.iterdir():
            try:
                info = directory.lstat()
            except FileNotFoundError:
                continue
            except OSError:
                raise UploadError("upload_storage_unavailable", status=507) from None
            if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
                continue
            if not UPLOAD_ID_RE.fullmatch(directory.name):
                continue
            with _lock_for(self.root / directory.name):
                try:
                    directory.lstat()
                except FileNotFoundError:
                    continue
                # A malformed session must not be skipped during quota/disk accounting.
                yield directory.name, self._read_manifest(directory.name)

    def _active_usage(self, conversation_id: str | None = None) -> tuple[int, int, int]:
        count = reserved = global_reserved = 0
        for _upload_id, manifest in self._iter_manifests():
            status = manifest.get("status")
            if status not in {"uploading", "finalizing"}:
                continue
            size = max(0, int(manifest.get("size_bytes") or 0))
            if status == "uploading":
                # The final assembled file coexists with received parts until verification
                # completes. Reserve both the not-yet-received bytes and a full assembly.
                received = min(size, max(0, int(manifest.get("received_bytes") or 0)))
                global_reserved += max(0, (2 * size) - received)
            if manifest.get("conversation_id") == conversation_id:
                count += 1
                reserved += size
        return count, reserved, global_reserved

    def init_upload(self, *, conversation_id: Any, filename: Any, size_bytes: Any) -> dict[str, Any]:
        cid = attachment_store.validate_conversation_id(conversation_id)
        name, _extension, _media_type = attachment_store.validate_filename(filename)
        if not isinstance(size_bytes, int) or isinstance(size_bytes, bool):
            raise UploadError("invalid_upload_size")
        size = size_bytes
        if size < 1:
            raise UploadError("empty_file")
        if size > self.max_file_bytes:
            raise UploadError("file_too_large", status=413)

        self._ensure_root()
        with _lock_for(self.root):
            self.prune_expired()
            stored_count, stored_bytes = self.store.conversation_usage(cid)
            active_count, active_bytes, global_reserved = self._active_usage(cid)
            if stored_count + active_count >= attachment_store.MAX_ATTACHMENTS_PER_CONVERSATION:
                raise UploadError("conversation_attachment_limit_reached", status=409)
            if stored_bytes + active_bytes + size > self.conversation_quota_bytes:
                raise UploadError("conversation_storage_limit_reached", status=413)
            try:
                free_bytes = shutil.disk_usage(self.root).free
            except OSError:
                raise UploadError("upload_storage_unavailable", status=507) from None
            if free_bytes - global_reserved - (2 * size) < self.disk_reserve_bytes:
                raise UploadError("insufficient_storage", status=507)

            upload_id = uuid.uuid4().hex
            directory = self._session_dir(upload_id)
            try:
                os.mkdir(directory, 0o700)
                now = _now()
                total_chunks = (size + self.chunk_size - 1) // self.chunk_size
                manifest = {
                    "schema_version": 1,
                    "upload_id": upload_id,
                    "conversation_id": cid,
                    "filename": name,
                    "size_bytes": size,
                    "chunk_size": self.chunk_size,
                    "total_chunks": total_chunks,
                    "received_chunks": {},
                    "received_bytes": 0,
                    "status": "uploading",
                    "created_at": _timestamp(now),
                    "updated_at": _timestamp(now),
                    "expires_at": _timestamp(now + timedelta(seconds=self.retention_seconds)),
                    "trust": "untrusted_document_data",
                }
                self._write_manifest(upload_id, manifest)
            except Exception:
                shutil.rmtree(directory, ignore_errors=True)
                raise
        return self.status(upload_id, conversation_id=cid)

    def _owned_manifest(self, upload_id: Any, conversation_id: Any) -> dict[str, Any]:
        cid = attachment_store.validate_conversation_id(conversation_id)
        manifest = self._read_manifest(upload_id)
        if manifest.get("conversation_id") != cid:
            raise UploadError("upload_not_found", status=404)
        try:
            expires = datetime.fromisoformat(str(manifest["expires_at"]).replace("Z", "+00:00"))
        except (KeyError, TypeError, ValueError):
            raise UploadError("upload_manifest_invalid")
        if expires <= _now():
            self._remove_session(str(manifest["upload_id"]))
            raise UploadError("upload_expired", status=410)
        return manifest

    def _remove_session(self, upload_id: str) -> None:
        directory = self._session_dir(upload_id)
        try:
            info = directory.lstat()
            if stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                shutil.rmtree(directory)
        except FileNotFoundError:
            return
        except OSError:
            raise UploadError("upload_cleanup_failed", status=507) from None

    def status(self, upload_id: Any, *, conversation_id: Any) -> dict[str, Any]:
        session_id = self._session_id(upload_id)
        with _lock_for(self.root / session_id):
            manifest = self._owned_manifest(upload_id, conversation_id)
            received = manifest.get("received_chunks") or {}
            received_indices = sorted(int(index) for index in received if str(index).isdigit())
            result = {
                "upload_id": manifest["upload_id"],
                "status": manifest["status"],
                "filename": manifest["filename"],
                "size_bytes": int(manifest["size_bytes"]),
                "chunk_size": int(manifest["chunk_size"]),
                "total_chunks": int(manifest["total_chunks"]),
                "received_chunks": received_indices,
                "received_chunk_hashes": {
                    str(index): str(received[str(index)]["sha256"])
                    for index in received_indices
                },
                "received_bytes": int(manifest.get("received_bytes") or 0),
                "missing_chunks": [
                    index for index in range(int(manifest["total_chunks"]))
                    if index not in set(received_indices)
                ],
                "expires_at": manifest["expires_at"],
            }
            if manifest.get("status") == "completed":
                try:
                    result["attachment"] = self.store.get_manifest(
                        attachment_id=str(manifest["attachment_id"]),
                        conversation_id=str(manifest["conversation_id"]),
                    )
                except attachment_store.AttachmentStoreError:
                    raise UploadError("upload_result_unavailable", status=410) from None
            return result

    def put_chunk(
        self,
        upload_id: Any,
        *,
        conversation_id: Any,
        index: Any,
        content_length: Any,
        expected_sha256: Any,
        stream: BinaryIO,
    ) -> dict[str, Any]:
        session_id = self._session_id(upload_id)
        try:
            chunk_index = int(index)
            length = int(content_length)
        except (TypeError, ValueError, OverflowError):
            raise UploadError("invalid_upload_chunk") from None
        if chunk_index < 0:
            raise UploadError("invalid_upload_chunk")
        if not isinstance(expected_sha256, str) or not SHA256_RE.fullmatch(expected_sha256.lower()):
            raise UploadError("invalid_chunk_checksum")

        session_lock = _lock_for(self.root / session_id)
        chunk_lock = _lock_for(self.root / session_id / ("chunk-" + str(chunk_index)))
        # Different fragments may be received concurrently. Only the same fragment
        # serializes; manifest publication remains protected by the session lock.
        with chunk_lock:
            with session_lock:
                manifest = self._owned_manifest(session_id, conversation_id)
                if manifest.get("status") != "uploading":
                    raise UploadError("upload_not_writable", status=409)
                total_chunks = int(manifest["total_chunks"])
                if chunk_index >= total_chunks:
                    raise UploadError("invalid_upload_chunk")
                offset = chunk_index * int(manifest["chunk_size"])
                expected_length = min(int(manifest["chunk_size"]), int(manifest["size_bytes"]) - offset)
                if length != expected_length or length <= 0 or length > self.chunk_size:
                    raise UploadError("invalid_upload_chunk_size", status=413)
                directory = self._session_dir(session_id)

            # Remove regular temp files left by an interrupted transfer of this same chunk.
            for stale_path in directory.glob(".part-" + str(chunk_index) + "-*.tmp"):
                try:
                    info = stale_path.lstat()
                    if stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                        stale_path.unlink()
                except FileNotFoundError:
                    pass
            temporary = directory / (".part-" + str(chunk_index) + "-" + uuid.uuid4().hex + ".tmp")
            destination = directory / ("part-" + format(chunk_index, "06d") + ".bin")
            digest = hashlib.sha256()
            remaining = length
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
            try:
                fd = os.open(temporary, flags, 0o600)
                with os.fdopen(fd, "wb") as handle:
                    while remaining:
                        block = stream.read(min(64 * 1024, remaining))
                        if not block:
                            raise UploadError("upload_chunk_incomplete", status=400)
                        if len(block) > remaining:
                            raise UploadError("upload_chunk_invalid_stream")
                        handle.write(block)
                        digest.update(block)
                        remaining -= len(block)
                    handle.flush()
                    os.fsync(handle.fileno())
                received_hash = digest.hexdigest()
                if received_hash != expected_sha256.lower():
                    raise UploadError("chunk_checksum_mismatch", status=422)

                with session_lock:
                    manifest = self._owned_manifest(session_id, conversation_id)
                    if manifest.get("status") != "uploading":
                        raise UploadError("upload_not_writable", status=409)
                    existing = (manifest.get("received_chunks") or {}).get(str(chunk_index))
                    if destination.exists():
                        info = destination.lstat()
                        if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) or info.st_size != length:
                            raise UploadError("upload_chunk_conflict", status=409)
                        existing_fd = os.open(destination, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
                        existing_digest = hashlib.sha256()
                        with os.fdopen(existing_fd, "rb") as existing_file:
                            for block in iter(lambda: existing_file.read(64 * 1024), b""):
                                existing_digest.update(block)
                        if existing_digest.hexdigest() != received_hash:
                            raise UploadError("upload_chunk_conflict", status=409)
                        temporary.unlink(missing_ok=True)
                        if existing is None:
                            manifest.setdefault("received_chunks", {})[str(chunk_index)] = {
                                "size_bytes": length, "sha256": received_hash,
                            }
                            manifest["updated_at"] = _timestamp(_now())
                            manifest["received_bytes"] = sum(
                                int(item.get("size_bytes") or 0)
                                for item in manifest["received_chunks"].values() if isinstance(item, dict)
                            )
                            self._write_manifest(session_id, manifest)
                        elif int(existing.get("size_bytes") or 0) != length or existing.get("sha256") != received_hash:
                            raise UploadError("upload_chunk_conflict", status=409)
                        return {"upload_id": session_id, "chunk_index": chunk_index,
                                "received_bytes": int(manifest.get("received_bytes") or 0),
                                "duplicate": True, "recovered": existing is None}

                    # Metadata may have been persisted immediately before a process
                    # interruption removed or lost the part file. Re-sending repairs it.
                    os.replace(temporary, destination)
                    manifest.setdefault("received_chunks", {})[str(chunk_index)] = {
                        "size_bytes": length, "sha256": received_hash,
                    }
                    manifest["received_bytes"] = sum(
                        int(item.get("size_bytes") or 0)
                        for item in manifest["received_chunks"].values() if isinstance(item, dict)
                    )
                    manifest["updated_at"] = _timestamp(_now())
                    self._write_manifest(session_id, manifest)
                return {"upload_id": session_id, "chunk_index": chunk_index,
                        "received_bytes": int(manifest["received_bytes"]), "duplicate": False}
            except Exception:
                try:
                    temporary.unlink()
                except OSError:
                    pass
                raise

    def complete(self, upload_id: Any, *, conversation_id: Any) -> dict[str, Any]:
        session_id = self._session_id(upload_id)
        with _lock_for(self.root / session_id):
            manifest = self._owned_manifest(session_id, conversation_id)
            if manifest.get("status") == "completed":
                try:
                    attachment = self.store.get_manifest(
                        attachment_id=str(manifest["attachment_id"]),
                        conversation_id=str(manifest["conversation_id"]),
                    )
                except attachment_store.AttachmentStoreError:
                    raise UploadError("upload_result_unavailable", status=410) from None
                return {"attachment": attachment, "already_completed": True}
            if manifest.get("status") not in {"uploading", "finalizing"}:
                raise UploadError("upload_not_writable", status=409)

            received = manifest.get("received_chunks") or {}
            expected_indices = {str(index) for index in range(int(manifest["total_chunks"]))}
            if set(received) != expected_indices:
                raise UploadError("upload_chunks_missing", status=409)

            directory = self._session_dir(session_id)
            # Remove stale assembly files from a prior process interruption.
            for stale_path in directory.glob("assembled-*.tmp"):
                try:
                    info = stale_path.lstat()
                    if stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                        stale_path.unlink()
                except FileNotFoundError:
                    pass
            assembled = directory / ("assembled-" + uuid.uuid4().hex + ".tmp")
            overall_digest = hashlib.sha256()
            total_bytes = 0
            try:
                _safe_name, extension, _media_type = attachment_store.validate_filename(
                    manifest.get("filename")
                )
            except attachment_store.AttachmentStoreError as exc:
                raise UploadError(exc.code, status=415) from None
            is_binary = extension in attachment_store.BINARY_ATTACHMENT_EXTENSIONS
            decoder = None if is_binary else codecs.getincrementaldecoder("utf-8-sig")("strict")
            try:
                fd = os.open(
                    assembled,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
                    0o600,
                )
                with os.fdopen(fd, "wb") as output:
                    for index in range(int(manifest["total_chunks"])):
                        key = str(index)
                        part_path = directory / ("part-" + format(index, "06d") + ".bin")
                        part_meta = received[key]
                        part_fd = os.open(part_path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
                        part_digest = hashlib.sha256()
                        part_bytes = 0
                        with os.fdopen(part_fd, "rb") as part:
                            info = os.fstat(part.fileno())
                            expected_part = int(part_meta.get("size_bytes") or 0)
                            if not stat.S_ISREG(info.st_mode) or info.st_size != expected_part:
                                raise UploadError("upload_chunk_integrity_mismatch", status=422)
                            while True:
                                block = part.read(1024 * 1024)
                                if not block:
                                    break
                                if decoder is not None:
                                    if b"\x00" in block:
                                        raise UploadError("binary_content_not_supported", status=415)
                                    try:
                                        decoder.decode(block, final=False)
                                    except UnicodeDecodeError:
                                        raise UploadError("invalid_text_encoding", status=415) from None
                                part_digest.update(block)
                                overall_digest.update(block)
                                part_bytes += len(block)
                                total_bytes += len(block)
                                output.write(block)
                        if part_bytes != expected_part or part_digest.hexdigest() != part_meta.get("sha256"):
                            raise UploadError("upload_chunk_integrity_mismatch", status=422)
                    if decoder is not None:
                        try:
                            decoder.decode(b"", final=True)
                        except UnicodeDecodeError:
                            raise UploadError("invalid_text_encoding", status=415) from None
                    output.flush()
                    os.fsync(output.fileno())

                if total_bytes != int(manifest["size_bytes"]):
                    raise UploadError("upload_size_mismatch", status=422)

                final_digest = overall_digest.hexdigest()
                if manifest.get("status") == "finalizing":
                    if manifest.get("final_sha256") != final_digest or not manifest.get("attachment_id"):
                        raise UploadError("upload_integrity_mismatch", status=422)
                else:
                    manifest["status"] = "finalizing"
                    manifest["attachment_id"] = uuid.uuid4().hex
                    manifest["final_sha256"] = final_digest
                    manifest["updated_at"] = _timestamp(_now())
                    self._write_manifest(session_id, manifest)

                attachment = self.store.ingest_uploaded_file(
                    conversation_id=str(manifest["conversation_id"]),
                    filename=str(manifest["filename"]),
                    source_path=assembled,
                    attachment_id=str(manifest["attachment_id"]),
                    source_upload_id=session_id,
                    expected_sha256=final_digest,
                )
                try:
                    assembled.unlink()
                except FileNotFoundError:
                    pass
                manifest["status"] = "completed"
                manifest["sha256"] = final_digest
                manifest["completed_at"] = _timestamp(_now())
                manifest["updated_at"] = manifest["completed_at"]
                self._write_manifest(session_id, manifest)
                for index in range(int(manifest["total_chunks"])):
                    try:
                        (directory / ("part-" + format(index, "06d") + ".bin")).unlink()
                    except FileNotFoundError:
                        pass
            except UploadError:
                try:
                    assembled.unlink()
                except OSError:
                    pass
                raise
            except attachment_store.AttachmentStoreError as exc:
                try:
                    assembled.unlink()
                except OSError:
                    pass
                status = 413 if exc.code in {"file_too_large", "conversation_storage_limit_reached"} else 415 if exc.code in {
                    "file_type_not_allowed", "invalid_text_encoding", "binary_content_not_supported", "invalid_media_signature", "invalid_office_container"
                } else 507 if exc.code in {"storage_unavailable", "storage_write_failed"} else 400
                raise UploadError(exc.code, status=status) from None
            except OSError:
                try:
                    assembled.unlink()
                except OSError:
                    pass
                raise UploadError("upload_assembly_failed", status=507) from None
            except Exception:
                try:
                    assembled.unlink()
                except OSError:
                    pass
                raise UploadError("upload_assembly_failed", status=500) from None
        return {"attachment": attachment, "already_completed": False}

    def cancel(self, upload_id: Any, *, conversation_id: Any) -> dict[str, Any]:
        session_id = self._session_id(upload_id)
        with _lock_for(self.root / session_id):
            manifest = self._owned_manifest(session_id, conversation_id)
            if manifest.get("status") in {"completed", "finalizing"}:
                raise UploadError("upload_already_completed", status=409)
            self._remove_session(session_id)
        return {"upload_id": session_id, "status": "cancelled"}

    def prune_expired(self) -> int:
        self._ensure_root()
        now = _now()
        removed = 0
        for upload_id, manifest in list(self._iter_manifests()):
            try:
                expires = datetime.fromisoformat(str(manifest["expires_at"]).replace("Z", "+00:00"))
            except (KeyError, TypeError, ValueError):
                continue
            if expires <= now:
                with _lock_for(self.root / upload_id):
                    self._remove_session(upload_id)
                    removed += 1
        return removed
