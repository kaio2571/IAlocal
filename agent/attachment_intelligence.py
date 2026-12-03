#!/usr/bin/env python3
"""Resumable, bounded lexical indexing for large local text attachments.

The original source remains immutable. This index stores only byte/line locators,
checksums and compact Bloom filters; retrieved text is read from the source on demand.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
import sqlite3
import stat
import threading
import weakref
from collections import Counter
from pathlib import Path
from typing import Any, Callable

import attachment_store

PROCESSOR_VERSION = "deep-inspection-lexical-v1"
DEFAULT_CHUNK_BYTES = 16 * 1024
READ_BLOCK_BYTES = 64 * 1024
COMMIT_CHUNKS = 32
BLOOM_BITS = 16_384
BLOOM_BYTES = BLOOM_BITS // 8
BLOOM_HASHES = 6
MAX_QUERY_TERMS = 32
MAX_CANDIDATES = 96
DEFAULT_RESULT_LIMIT = 8
MAX_SNIPPET_CHARS = 2_400
_TOKEN_RE = re.compile(r"[\w]{2,}", re.UNICODE)
_LOCK_GUARD = threading.Lock()
_INDEX_LOCKS: weakref.WeakValueDictionary[str, threading.RLock] = weakref.WeakValueDictionary()


class IntelligenceIndexError(ValueError):
    """Stable index error code safe to expose to the local chat UI."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _lock_for(key: str) -> threading.RLock:
    with _LOCK_GUARD:
        lock = _INDEX_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _INDEX_LOCKS[key] = lock
        return lock


def tokenize(text: str) -> list[str]:
    """Normalize Unicode words while retaining code identifiers as searchable terms."""
    return [token[:128] for token in _TOKEN_RE.findall(text.casefold()) if len(token) >= 2]


def _bloom_positions(token: str):
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=16).digest()
    first = int.from_bytes(digest[:8], "big")
    second = int.from_bytes(digest[8:], "big") | 1
    for index in range(BLOOM_HASHES):
        yield (first + index * second) % BLOOM_BITS


def _original_index_for_casefold(text: str, folded_index: int) -> int:
    """Map a casefolded string offset back to the original Unicode code-point offset."""
    current = 0
    for original_index, character in enumerate(text):
        next_position = current + len(character.casefold())
        if next_position > folded_index:
            return original_index
        current = next_position
    return len(text)


def _bloom_add(bloom: bytearray, token: str) -> None:
    for position in _bloom_positions(token):
        bloom[position >> 3] |= 1 << (position & 7)


def _bloom_contains(bloom: bytes, token: str) -> bool:
    if len(bloom) != BLOOM_BYTES:
        return False
    return all(bloom[position >> 3] & (1 << (position & 7)) for position in _bloom_positions(token))


def _take_utf8_chunk(pending: bytearray, *, final: bool = False) -> tuple[bytes, str] | None:
    if not pending:
        return None
    if len(pending) < DEFAULT_CHUNK_BYTES and not final:
        return None
    boundary = min(len(pending), DEFAULT_CHUNK_BYTES)
    while boundary > 0:
        raw = bytes(pending[:boundary])
        try:
            text = raw.decode("utf-8", errors="strict")
            if "\x00" in text:
                raise IntelligenceIndexError("attachment_binary_content_not_supported")
            return raw, text
        except UnicodeDecodeError as exc:
            if (exc.end == boundary and exc.reason == "unexpected end of data"
                    and not final and boundary == DEFAULT_CHUNK_BYTES):
                boundary = exc.start
                continue
            raise IntelligenceIndexError("attachment_invalid_encoding") from None
    if final:
        raise IntelligenceIndexError("attachment_invalid_encoding")
    return None


class AttachmentIntelligenceIndex:
    """Build and query a resumable byte-range index with bounded memory."""

    def __init__(self, store: attachment_store.AttachmentStore, *, chunk_bytes: int = DEFAULT_CHUNK_BYTES):
        if chunk_bytes != DEFAULT_CHUNK_BYTES:
            # Fixed chunk sizing is part of the on-disk schema version. Tests can
            # still exercise the production size by using small generated fixtures.
            raise IntelligenceIndexError("invalid_index_configuration")
        self.store = store
        self.chunk_bytes = int(chunk_bytes)

    def _paths(self, attachment_id: str) -> tuple[Path, Path]:
        directory = self.store._directory(attachment_id)
        try:
            info = directory.lstat()
        except OSError:
            raise IntelligenceIndexError("attachment_not_found") from None
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            raise IntelligenceIndexError("attachment_not_found")
        return directory, directory / "intelligence.sqlite3"

    @staticmethod
    def _safe_remove_database(path: Path) -> None:
        for candidate in (path, Path(str(path) + "-wal"), Path(str(path) + "-shm")):
            try:
                info = candidate.lstat()
                if stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                    candidate.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                raise IntelligenceIndexError("attachment_index_storage_failed") from None

    @staticmethod
    def _connect(path: Path) -> sqlite3.Connection:
        try:
            try:
                info = path.lstat()
            except FileNotFoundError:
                fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
                os.close(fd)
                info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
                raise IntelligenceIndexError("unsafe_attachment_index")
            connection = sqlite3.connect(str(path), timeout=30.0)
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=FULL")
            os.chmod(path, 0o600)
            return connection
        except IntelligenceIndexError:
            raise
        except (OSError, sqlite3.Error):
            raise IntelligenceIndexError("attachment_index_storage_failed") from None

    @staticmethod
    def _schema(db: sqlite3.Connection) -> None:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS chunks (
                chunk_id INTEGER PRIMARY KEY,
                start_byte INTEGER NOT NULL,
                end_byte INTEGER NOT NULL,
                start_line INTEGER NOT NULL,
                end_line INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                token_count INTEGER NOT NULL,
                bloom BLOB NOT NULL
            );
            CREATE INDEX IF NOT EXISTS chunks_start_byte ON chunks(start_byte);
            """
        )

    @staticmethod
    def _metadata(db: sqlite3.Connection) -> dict[str, str]:
        try:
            return {str(key): str(value) for key, value in db.execute("SELECT key, value FROM metadata")}
        except sqlite3.Error:
            raise IntelligenceIndexError("attachment_index_corrupt") from None

    @staticmethod
    def _set_metadata(db: sqlite3.Connection, values: dict[str, Any]) -> None:
        db.executemany(
            "INSERT INTO metadata(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            [(str(key), str(value)) for key, value in values.items()],
        )

    def _reset_index(self, db: sqlite3.Connection, *, source: dict[str, Any], file_stat: os.stat_result) -> None:
        db.execute("DELETE FROM chunks")
        db.execute("DELETE FROM metadata")
        self._set_metadata(db, {
            "schema_version": 1,
            "processor_version": PROCESSOR_VERSION,
            "source_sha256": source["sha256"],
            "source_size_bytes": source["size_bytes"],
            "source_device": file_stat.st_dev,
            "source_inode": file_stat.st_ino,
            "source_mtime_ns": getattr(file_stat, "st_mtime_ns", int(file_stat.st_mtime * 1_000_000_000)),
            "status": "building",
            "indexed_bytes": 0,
            "chunk_count": 0,
        })
        db.commit()

    @staticmethod
    def _source_identity_matches(meta: dict[str, str], manifest: dict[str, Any], file_stat: os.stat_result) -> bool:
        try:
            return (
                meta.get("schema_version") == "1"
                and meta.get("processor_version") == PROCESSOR_VERSION
                and meta.get("source_sha256") == str(manifest["sha256"])
                and int(meta.get("source_size_bytes", "-1")) == int(manifest["size_bytes"])
                and int(meta.get("source_device", "-1")) == int(file_stat.st_dev)
                and int(meta.get("source_inode", "-1")) == int(file_stat.st_ino)
                and int(meta.get("source_mtime_ns", "-1")) == int(getattr(file_stat, "st_mtime_ns", int(file_stat.st_mtime * 1_000_000_000)))
            )
        except (KeyError, TypeError, ValueError, OverflowError):
            return False

    def ensure_index(
        self,
        attachment_id: str,
        *,
        conversation_id: str,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        try:
            manifest = self.store.get_manifest(attachment_id=attachment_id, conversation_id=conversation_id)
        except attachment_store.AttachmentStoreError as exc:
            raise IntelligenceIndexError(exc.code) from None
        directory, index_path = self._paths(attachment_id)
        lock_key = str(directory / "intelligence.sqlite3")
        with _lock_for(lock_key):
            try:
                manifest, stream = self.store.open_source_stream(
                    attachment_id=attachment_id, conversation_id=conversation_id
                )
            except attachment_store.AttachmentStoreError as exc:
                raise IntelligenceIndexError(exc.code) from None
            with stream:
                file_stat = os.fstat(stream.fileno())
                if file_stat.st_size != int(manifest["size_bytes"]):
                    raise IntelligenceIndexError("attachment_source_unavailable")
                db = self._connect(index_path)
                try:
                    try:
                        self._schema(db)
                        check = db.execute("PRAGMA quick_check").fetchone()
                        if not check or check[0] != "ok":
                            raise sqlite3.DatabaseError("index_integrity_check_failed")
                    except sqlite3.Error:
                        db.close()
                        self._safe_remove_database(index_path)
                        db = self._connect(index_path)
                        self._schema(db)

                    meta = self._metadata(db)
                    if not meta or not self._source_identity_matches(meta, manifest, file_stat):
                        self._reset_index(db, source=manifest, file_stat=file_stat)
                        meta = self._metadata(db)
                    if meta.get("status") == "ready":
                        indexed_bytes = int(meta.get("indexed_bytes", "0"))
                        chunk_count = int(meta.get("chunk_count", "0"))
                        if indexed_bytes == int(manifest["size_bytes"]) and chunk_count > 0:
                            ready_rows = list(db.execute(
                                "SELECT chunk_id,start_byte,end_byte,sha256,token_count,LENGTH(bloom) "
                                "FROM chunks ORDER BY chunk_id"
                            ))
                            cursor = 0
                            rows_valid = len(ready_rows) == chunk_count
                            for expected_id, row in enumerate(ready_rows):
                                row_id, start_byte, end_byte, digest, token_count, bloom_size = row
                                if (int(row_id) != expected_id or int(start_byte) != cursor
                                        or int(end_byte) <= cursor or int(end_byte) > indexed_bytes
                                        or not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None
                                        or int(token_count) < 0 or int(bloom_size or 0) != BLOOM_BYTES):
                                    rows_valid = False
                                    break
                                cursor = int(end_byte)
                            rows_valid = rows_valid and cursor == indexed_bytes
                            if rows_valid:
                                return {
                                    "status": "ready", "indexed_bytes": indexed_bytes,
                                    "source_bytes": int(manifest["size_bytes"]),
                                    "chunk_count": chunk_count, "processor_version": PROCESSOR_VERSION,
                                    "index_bytes": index_path.stat().st_size,
                                }
                        self._reset_index(db, source=manifest, file_stat=file_stat)
                        meta = self._metadata(db)

                    offset = int(meta.get("indexed_bytes", "0"))
                    chunk_count = int(meta.get("chunk_count", "0"))
                    if offset < 0 or offset > int(manifest["size_bytes"]):
                        self._reset_index(db, source=manifest, file_stat=file_stat)
                        offset = 0
                        chunk_count = 0

                    rows = list(db.execute("SELECT chunk_id, start_byte, end_byte, sha256 FROM chunks ORDER BY chunk_id"))
                    if len(rows) != chunk_count:
                        self._reset_index(db, source=manifest, file_stat=file_stat)
                        offset = 0
                        chunk_count = 0
                        rows = []
                    cursor = 0
                    line_number = 1
                    overall_digest = hashlib.sha256()
                    stream.seek(0)
                    for expected_id, (row_id, start_byte, end_byte, expected_hash) in enumerate(rows):
                        if (int(row_id) != expected_id or int(start_byte) != cursor
                                or int(end_byte) <= cursor or int(end_byte) > int(manifest["size_bytes"])):
                            self._reset_index(db, source=manifest, file_stat=file_stat)
                            cursor = 0
                            line_number = 1
                            chunk_count = 0
                            offset = 0
                            overall_digest = hashlib.sha256()
                            stream.seek(0)
                            break
                        raw = stream.read(int(end_byte) - int(start_byte))
                        if len(raw) != int(end_byte) - int(start_byte) or hashlib.sha256(raw).hexdigest() != expected_hash:
                            self._reset_index(db, source=manifest, file_stat=file_stat)
                            cursor = 0
                            line_number = 1
                            chunk_count = 0
                            offset = 0
                            overall_digest = hashlib.sha256()
                            stream.seek(0)
                            break
                        overall_digest.update(raw)
                        line_number += raw.count(b"\n")
                        cursor = int(end_byte)
                    if cursor != offset:
                        self._reset_index(db, source=manifest, file_stat=file_stat)
                        cursor = 0
                        line_number = 1
                        chunk_count = 0
                        offset = 0
                        overall_digest = hashlib.sha256()
                        stream.seek(0)

                    stream.seek(offset)
                    pending = bytearray()
                    batch_count = 0
                    db.execute("BEGIN IMMEDIATE")

                    def persist_chunk(raw: bytes, text: str) -> None:
                        nonlocal offset, chunk_count, line_number, batch_count, overall_digest
                        bloom = bytearray(BLOOM_BYTES)
                        tokens = tokenize(text)
                        for token in set(tokens):
                            _bloom_add(bloom, token)
                        start = offset
                        end = start + len(raw)
                        db.execute(
                            "INSERT INTO chunks(chunk_id,start_byte,end_byte,start_line,end_line,sha256,token_count,bloom) "
                            "VALUES(?,?,?,?,?,?,?,?)",
                            (
                                chunk_count, start, end, line_number,
                                line_number + text.count("\n"), hashlib.sha256(raw).hexdigest(),
                                len(tokens), sqlite3.Binary(bytes(bloom)),
                            ),
                        )
                        overall_digest.update(raw)
                        offset = end
                        line_number += text.count("\n")
                        chunk_count += 1
                        batch_count += 1

                    while True:
                        block = stream.read(READ_BLOCK_BYTES)
                        if not block:
                            break
                        pending.extend(block)
                        while len(pending) >= self.chunk_bytes:
                            candidate = bytearray(pending[:self.chunk_bytes])
                            try:
                                candidate_text = bytes(candidate).decode("utf-8", errors="strict")
                                if "\x00" in candidate_text:
                                    raise IntelligenceIndexError("attachment_binary_content_not_supported")
                                raw = bytes(candidate)
                            except UnicodeDecodeError as exc:
                                if exc.end == len(candidate) and exc.reason == "unexpected end of data" and exc.start > 0:
                                    raw = bytes(candidate[:exc.start])
                                    candidate_text = raw.decode("utf-8", errors="strict")
                                else:
                                    raise IntelligenceIndexError("attachment_invalid_encoding") from None
                            if not raw:
                                raise IntelligenceIndexError("attachment_invalid_encoding")
                            del pending[:len(raw)]
                            persist_chunk(raw, candidate_text)

                            if batch_count >= COMMIT_CHUNKS:
                                self._set_metadata(db, {
                                    "status": "building", "indexed_bytes": offset, "chunk_count": chunk_count,
                                })
                                db.commit()
                                if on_progress:
                                    on_progress({
                                        "status": "indexing", "indexed_bytes": offset,
                                        "source_bytes": int(manifest["size_bytes"]),
                                        "chunk_count": chunk_count,
                                        "progress": round(offset / max(1, int(manifest["size_bytes"])) * 100, 1),
                                    })
                                batch_count = 0
                                db.execute("BEGIN IMMEDIATE")

                    while pending:
                        raw = bytes(pending)
                        try:
                            text = raw.decode("utf-8", errors="strict")
                        except UnicodeDecodeError:
                            raise IntelligenceIndexError("attachment_invalid_encoding") from None
                        if "\x00" in text:
                            raise IntelligenceIndexError("attachment_binary_content_not_supported")
                        persist_chunk(raw, text)
                        pending.clear()

                    if offset != int(manifest["size_bytes"]) or overall_digest.hexdigest() != str(manifest["sha256"]):
                        raise IntelligenceIndexError("attachment_integrity_mismatch")
                    self._set_metadata(db, {
                        "status": "ready", "indexed_bytes": offset, "chunk_count": chunk_count,
                    })
                    db.commit()
                    if on_progress:
                        on_progress({
                            "status": "ready", "indexed_bytes": offset,
                            "source_bytes": int(manifest["size_bytes"]),
                            "chunk_count": chunk_count, "progress": 100.0,
                        })
                    return {
                        "status": "ready", "indexed_bytes": offset,
                        "source_bytes": int(manifest["size_bytes"]),
                        "chunk_count": chunk_count, "processor_version": PROCESSOR_VERSION,
                        "index_bytes": index_path.stat().st_size,
                    }
                except IntelligenceIndexError:
                    try:
                        db.rollback()
                    except sqlite3.Error:
                        pass
                    raise
                except (BrokenPipeError, ConnectionResetError):
                    try:
                        db.rollback()
                    except sqlite3.Error:
                        pass
                    raise
                except (sqlite3.Error, OSError, ValueError):
                    try:
                        db.rollback()
                    except sqlite3.Error:
                        pass
                    raise IntelligenceIndexError("attachment_index_build_failed") from None
                finally:
                    db.close()

    def search(
        self,
        attachment_id: str,
        *,
        conversation_id: str,
        query: str,
        limit: int = DEFAULT_RESULT_LIMIT,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
        max_snippet_chars: int = MAX_SNIPPET_CHARS,
    ) -> dict[str, Any]:
        limit = max(1, min(int(limit), 16))
        snippet_limit = max(64, min(int(max_snippet_chars), MAX_SNIPPET_CHARS))
        indexed = self.ensure_index(
            attachment_id, conversation_id=conversation_id, on_progress=on_progress
        )
        try:
            manifest, stream = self.store.open_source_stream(
                attachment_id=attachment_id, conversation_id=conversation_id
            )
        except attachment_store.AttachmentStoreError as exc:
            raise IntelligenceIndexError(exc.code) from None
        directory, index_path = self._paths(attachment_id)
        with stream:
            try:
                db = sqlite3.connect(str(index_path), timeout=10.0)
                try:
                    db.execute("PRAGMA query_only=ON")
                    meta = self._metadata(db)
                    current_stat = os.fstat(stream.fileno())
                    if (meta.get("status") != "ready" or meta.get("source_sha256") != manifest.get("sha256")
                            or int(meta.get("indexed_bytes", "0")) != int(manifest["size_bytes"])
                            or not self._source_identity_matches(meta, manifest, current_stat)):
                        raise IntelligenceIndexError("attachment_index_not_ready")
                    rows = list(db.execute(
                        "SELECT chunk_id,start_byte,end_byte,start_line,end_line,sha256,token_count,bloom "
                        "FROM chunks ORDER BY chunk_id"
                    ))
                finally:
                    db.close()
            except IntelligenceIndexError:
                raise
            except (sqlite3.Error, OSError, ValueError):
                raise IntelligenceIndexError("attachment_index_corrupt") from None

            query_tokens = list(dict.fromkeys(tokenize(query)))[:MAX_QUERY_TERMS]
            document_count = max(1, len(rows))
            document_frequency = {token: 0 for token in query_tokens}
            preliminary: list[tuple[float, tuple[Any, ...], list[str]]] = []
            for row in rows:
                bloom = bytes(row[7])
                matched = [token for token in query_tokens if _bloom_contains(bloom, token)]
                if not matched:
                    continue
                for token in matched:
                    document_frequency[token] += 1
                preliminary.append((float(len(matched)), row, matched))

            idf = {
                token: math.log(1.0 + (document_count - document_frequency[token] + 0.5)
                                / (document_frequency[token] + 0.5))
                for token in query_tokens
            }
            preliminary.sort(
                key=lambda item: (
                    -sum(idf[token] for token in item[2]),
                    -item[1][6],
                    item[1][0],
                )
            )
            selected = preliminary[:MAX_CANDIDATES]
            exact: list[dict[str, Any]] = []
            try:
                _source_manifest, content_stream = self.store.open_source_stream(
                    attachment_id=attachment_id, conversation_id=conversation_id
                )
            except attachment_store.AttachmentStoreError as exc:
                raise IntelligenceIndexError(exc.code) from None
        try:
                for _pre_score, row, matched in selected:
                    chunk_id, start_byte, end_byte, start_line, end_line, chunk_sha, token_count, _bloom = row
                    content_stream.seek(int(start_byte))
                    raw = content_stream.read(int(end_byte) - int(start_byte))
                    if (len(raw) != int(end_byte) - int(start_byte)
                            or hashlib.sha256(raw).hexdigest() != str(chunk_sha)):
                        raise IntelligenceIndexError("attachment_integrity_mismatch")
                    try:
                        text = raw.decode("utf-8", errors="strict")
                    except UnicodeDecodeError:
                        raise IntelligenceIndexError("attachment_invalid_encoding") from None
                    frequencies = Counter(tokenize(text))
                    hits = {token: frequencies[token] for token in query_tokens if frequencies[token] > 0}
                    if not hits:
                        continue
                    score = sum(idf[token] * (1.0 + math.log(value)) for token, value in hits.items())
                    best_token = max(hits, key=lambda token: idf[token] * (1.0 + math.log(hits[token])))
                    folded_position = text.casefold().find(best_token)
                    position = _original_index_for_casefold(text, folded_position) if folded_position >= 0 else 0
                    snippet_start = max(0, position - (snippet_limit // 2))
                    snippet_end = min(len(text), snippet_start + snippet_limit)
                    if snippet_end - snippet_start < snippet_limit:
                        snippet_start = max(0, snippet_end - snippet_limit)
                    # Keep the excerpt within its strict character budget. The locator
                    # carries exact byte boundaries even when an excerpt begins mid-line.
                    snippet = text[snippet_start:snippet_end]
                    prefix_bytes = len(text[:snippet_start].encode("utf-8"))
                    snippet_bytes = len(snippet.encode("utf-8"))
                    exact.append({
                        "score": score,
                        "content": snippet,
                        "locator": {
                            "kind": "byte_range",
                            "start_byte": int(start_byte) + prefix_bytes,
                            "end_byte": int(start_byte) + prefix_bytes + snippet_bytes,
                            "start_line": int(start_line) + text[:snippet_start].count("\n"),
                            "end_line": int(start_line) + text[:snippet_end].count("\n"),
                            "chunk_id": int(chunk_id),
                            "chunk_start_byte": int(start_byte),
                            "chunk_end_byte": int(end_byte),
                            "chunk_sha256": str(chunk_sha),
                            "snippet_sha256": hashlib.sha256(snippet.encode("utf-8")).hexdigest(),
                        },
                        "matched_terms": sorted(hits),
                    })

        finally:
            content_stream.close()
        exact.sort(key=lambda item: (-float(item["score"]), item["locator"]["start_byte"]))
        fallback = None
        if not exact:
            fallback = "query_without_indexable_terms" if not query_tokens else "no_lexical_match"
            first_rows = rows[:min(2, limit)]
            try:
                _fallback_manifest, fallback_stream = self.store.open_source_stream(
                    attachment_id=attachment_id, conversation_id=conversation_id
                )
            except attachment_store.AttachmentStoreError as exc:
                raise IntelligenceIndexError(exc.code) from None
            with fallback_stream:
                for row in first_rows:
                    chunk_id, start_byte, end_byte, start_line, end_line, chunk_sha, token_count, _bloom = row
                    fallback_stream.seek(int(start_byte))
                    raw = fallback_stream.read(int(end_byte) - int(start_byte))
                    if hashlib.sha256(raw).hexdigest() != str(chunk_sha):
                        raise IntelligenceIndexError("attachment_integrity_mismatch")
                    text = raw.decode("utf-8", errors="strict")
                    snippet = text[:snippet_limit]
                    exact.append({
                        "score": 0.0, "content": snippet,
                        "locator": {
                            "kind": "byte_range", "start_byte": int(start_byte),
                            "end_byte": int(start_byte) + len(snippet.encode("utf-8")),
                            "start_line": int(start_line),
                            "end_line": int(start_line) + snippet.count("\n"),
                            "chunk_id": int(chunk_id),
                            "chunk_start_byte": int(start_byte), "chunk_end_byte": int(end_byte),
                            "chunk_sha256": str(chunk_sha),
                            "snippet_sha256": hashlib.sha256(snippet.encode("utf-8")).hexdigest(),
                        },
                        "matched_terms": [],
                    })
        return {
            "status": "ready",
            "processor_version": PROCESSOR_VERSION,
            "index": indexed,
            "query_terms": query_tokens,
            "retrieval_method": "lexical_bloom_exact_rerank",
            "retrieval_fallback": fallback,
            "segments": exact[:limit],
            "coverage": "selected_segments",
        }
