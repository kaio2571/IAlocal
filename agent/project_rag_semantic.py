"""Optional semantic retrieval for CodeHub project source snapshots.

This index complements, rather than replaces, BM25. It uses the existing
loopback-only Ollama embedding client and shared Adaptive Memory Controller.
Semantic candidates are fused with lexical candidates using reciprocal rank
fusion; when disabled or unavailable, Project RAG safely falls back to BM25.
"""
from __future__ import annotations

import hashlib
import heapq
import json
import math
import os
import sqlite3
import struct
import threading
from pathlib import Path
from typing import Any, Sequence

import adaptive_memory_controller
import attachment_semantic
import model_runtime_lifecycle

SEMANTIC_PROCESSOR_VERSION = "project-semantic-ollama-v1"
DEFAULT_BATCH_SIZE = 8
MAX_BATCH_SIZE = 16
MAX_SEMANTIC_CHUNKS = 8192
MAX_VECTOR_DIMENSIONS = 4096
DEFAULT_SEMANTIC_CANDIDATES = 24
_EMBEDDING_LOCK = threading.Lock()


class ProjectSemanticError(ValueError):
    """Stable error codes used for safe lexical fallback."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def semantic_retrieval_enabled() -> bool:
    value = os.environ.get("IALOCAL_SEMANTIC_RETRIEVAL", "").strip().casefold()
    return value in {"1", "true", "yes", "on"}


def candidate_id(item: dict[str, Any]) -> str:
    identity = {
        "path": str(item.get("path") or ""),
        "line_start": int(item.get("line_start") or 0),
        "line_end": int(item.get("line_end") or 0),
        "blob_oid": str(item.get("blob_oid") or ""),
        "content_sha256": str(item.get("content_sha256") or ""),
    }
    return hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _pack_vector(vector: Sequence[float]) -> bytes:
    normalized = attachment_semantic._normalize_vector(vector)
    if not 1 <= len(normalized) <= MAX_VECTOR_DIMENSIONS:
        raise ProjectSemanticError("project_semantic_invalid_vector")
    return struct.pack("<" + "f" * len(normalized), *normalized)


def _unpack_vector(raw: bytes, dimensions: int) -> list[float]:
    if (
        not isinstance(dimensions, int)
        or isinstance(dimensions, bool)
        or not 1 <= dimensions <= MAX_VECTOR_DIMENSIONS
        or len(raw) != dimensions * 4
    ):
        raise ProjectSemanticError("project_semantic_index_corrupt")
    try:
        vector = list(struct.unpack("<" + "f" * dimensions, raw))
    except (struct.error, TypeError):
        raise ProjectSemanticError("project_semantic_index_corrupt") from None
    if any(not math.isfinite(value) for value in vector):
        raise ProjectSemanticError("project_semantic_index_corrupt")
    norm = math.sqrt(sum(value * value for value in vector))
    if norm <= 0:
        raise ProjectSemanticError("project_semantic_index_corrupt")
    return [value / norm for value in vector]


class ProjectSemanticRetriever:
    """Digest-pinned semantic vectors stored beside the project's BM25 index."""

    def __init__(
        self,
        *,
        model: str | None = None,
        client: Any | None = None,
        batch_size: int = DEFAULT_BATCH_SIZE,
    ):
        self.model = str(
            model
            or os.environ.get("IALOCAL_PROJECT_RAG_EMBEDDING_MODEL", "").strip()
            or attachment_semantic.DEFAULT_EMBEDDING_MODEL
        ).strip()
        if not self.model or len(self.model) > 200:
            raise ProjectSemanticError("project_semantic_invalid_model")
        if (
            not isinstance(batch_size, int)
            or isinstance(batch_size, bool)
            or not 1 <= batch_size <= MAX_BATCH_SIZE
        ):
            raise ProjectSemanticError("project_semantic_invalid_batch_size")
        self.client = client or attachment_semantic.OllamaEmbeddingClient(self.model)
        if str(getattr(self.client, "model", self.model)) != self.model:
            raise ProjectSemanticError("project_semantic_model_mismatch")
        self.batch_size = batch_size
        self.embedding_profile = str(
            getattr(self.client, "embedding_profile", self.model)
        )

    @staticmethod
    def _connect(database_path: Path) -> sqlite3.Connection:
        db = sqlite3.connect(str(database_path), timeout=30.0)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=30000")
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS project_semantic_chunks (
                candidate_id TEXT PRIMARY KEY,
                path TEXT NOT NULL,
                blob_oid TEXT NOT NULL,
                content_sha256 TEXT NOT NULL,
                line_start INTEGER NOT NULL,
                line_end INTEGER NOT NULL,
                content TEXT NOT NULL,
                dimensions INTEGER NOT NULL,
                vector BLOB NOT NULL
            );
            CREATE INDEX IF NOT EXISTS project_semantic_path_idx
                ON project_semantic_chunks(path);
            """
        )
        return db

    def _embed(
        self, texts: Sequence[str], *, task: str, titles: Sequence[str] | None = None
    ) -> list[list[float]]:
        vectors: list[list[float]] = []
        for offset in range(0, len(texts), self.batch_size):
            batch = texts[offset:offset + self.batch_size]
            title = None
            if titles is not None and len(set(titles[offset:offset + self.batch_size])) == 1:
                title = titles[offset]
            try:
                with model_runtime_lifecycle.exclusive_runtime_lease(timeout=5.0):
                    raw_vectors = self.client.embed(batch, task=task, title=title)
            except RuntimeError:
                raise ProjectSemanticError("project_semantic_runtime_busy") from None
            except attachment_semantic.SemanticRetrievalError as exc:
                raise ProjectSemanticError(exc.code) from None
            if not isinstance(raw_vectors, list) or len(raw_vectors) != len(batch):
                raise ProjectSemanticError("project_semantic_invalid_response")
            for vector in raw_vectors:
                try:
                    packed = _pack_vector(vector)
                    dimensions = len(packed) // 4
                    vectors.append(_unpack_vector(packed, dimensions))
                except attachment_semantic.SemanticRetrievalError:
                    raise ProjectSemanticError("project_semantic_invalid_vector") from None
        return vectors

    def _identity_and_admission(
        self, source_bytes: int
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        identity_provider = getattr(self.client, "model_identity", None)
        if not callable(identity_provider):
            raise ProjectSemanticError("project_semantic_model_identity_unavailable")
        try:
            identity = identity_provider()
        except attachment_semantic.SemanticRetrievalError as exc:
            raise ProjectSemanticError(exc.code) from None
        if (
            not isinstance(identity, dict)
            or identity.get("model") != self.model
            or not isinstance(identity.get("digest"), str)
            or len(identity["digest"]) != 64
            or any(char not in "0123456789abcdef" for char in identity["digest"].lower())
            or isinstance(identity.get("size_bytes"), bool)
            or not isinstance(identity.get("size_bytes"), int)
            or identity["size_bytes"] <= 0
        ):
            raise ProjectSemanticError("project_semantic_model_identity_invalid")
        admission = adaptive_memory_controller.plan_embedding_admission(
            model_size_bytes=int(identity["size_bytes"]),
            source_size_bytes=max(0, int(source_bytes)),
        )
        if not admission.get("admitted"):
            raise ProjectSemanticError(
                str(admission.get("reason") or "project_semantic_memory_admission_blocked")
            )
        return identity, admission

    def _ensure_index(
        self,
        database_path: Path,
        *,
        source_head: str,
        source_fingerprint: str,
        chunks: Sequence[Any],
        source_bytes: int,
    ) -> dict[str, Any]:
        if len(chunks) > MAX_SEMANTIC_CHUNKS:
            raise ProjectSemanticError("project_semantic_chunk_limit")
        identity, admission = self._identity_and_admission(source_bytes)
        digest = str(identity["digest"]).lower()
        profile = hashlib.sha256(self.embedding_profile.encode("utf-8")).hexdigest()

        db = self._connect(database_path)
        try:
            metadata = {
                str(row["key"]): str(row["value"])
                for row in db.execute(
                    "SELECT key,value FROM metadata WHERE key LIKE 'project_semantic_%'"
                ).fetchall()
            }
            count = int(db.execute(
                "SELECT COUNT(*) FROM project_semantic_chunks"
            ).fetchone()[0])
            if (
                metadata.get("project_semantic_processor") == SEMANTIC_PROCESSOR_VERSION
                and metadata.get("project_semantic_head") == source_head
                and metadata.get("project_semantic_source") == source_fingerprint
                and metadata.get("project_semantic_model") == self.model
                and metadata.get("project_semantic_digest") == digest
                and metadata.get("project_semantic_profile") == profile
                and metadata.get("project_semantic_count") == str(count)
                and count == len(chunks)
            ):
                return {
                    "cache": "hit",
                    "model": self.model,
                    "model_digest": digest,
                    "embedding_profile": profile,
                    "dimensions": int(metadata.get("project_semantic_dimensions") or 0),
                    "segment_count": count,
                    "memory_admission": admission,
                }

            # Invalidate the old semantic manifest before writing a replacement.
            # Each bounded batch is committed separately, so peak Python vector
            # memory is proportional to batch_size rather than the whole corpus.
            with db:
                db.execute("DELETE FROM project_semantic_chunks")
                db.execute(
                    "DELETE FROM metadata WHERE key LIKE 'project_semantic_%'"
                )

            dimensions = 0
            inserted = 0
            for offset in range(0, len(chunks), self.batch_size):
                batch_chunks = chunks[offset:offset + self.batch_size]
                documents = [
                    f"path: {str(item['path'])}\n{str(item['content'])}"
                    for item in batch_chunks
                ]
                titles = [str(item["path"]) for item in batch_chunks]
                vectors = self._embed(documents, task="document", titles=titles)
                if len(vectors) != len(batch_chunks):
                    raise ProjectSemanticError("project_semantic_vector_count_mismatch")
                batch_dimensions = len(vectors[0]) if vectors else 0
                if not batch_dimensions or any(
                    len(vector) != batch_dimensions for vector in vectors
                ):
                    raise ProjectSemanticError("project_semantic_dimension_mismatch")
                if dimensions and dimensions != batch_dimensions:
                    raise ProjectSemanticError("project_semantic_dimension_mismatch")
                dimensions = batch_dimensions

                records = []
                for item, vector in zip(batch_chunks, vectors):
                    candidate = {
                        "path": str(item["path"]),
                        "line_start": int(item["line_start"]),
                        "line_end": int(item["line_end"]),
                        "blob_oid": str(item["blob_oid"]),
                        "content_sha256": str(item["content_sha256"]),
                    }
                    records.append((
                        candidate_id(candidate), candidate["path"], candidate["blob_oid"],
                        candidate["content_sha256"], candidate["line_start"],
                        candidate["line_end"], str(item["content"]),
                        dimensions, _pack_vector(vector),
                    ))
                with db:
                    db.executemany(
                        """
                        INSERT INTO project_semantic_chunks(
                            candidate_id,path,blob_oid,content_sha256,line_start,
                            line_end,content,dimensions,vector
                        ) VALUES(?,?,?,?,?,?,?,?,?)
                        """,
                        records,
                    )
                inserted += len(records)

            values = {
                "project_semantic_processor": SEMANTIC_PROCESSOR_VERSION,
                "project_semantic_head": source_head,
                "project_semantic_source": source_fingerprint,
                "project_semantic_model": self.model,
                "project_semantic_digest": digest,
                "project_semantic_profile": profile,
                "project_semantic_dimensions": dimensions,
                "project_semantic_count": inserted,
            }
            with db:
                db.executemany(
                    "INSERT INTO metadata(key,value) VALUES(?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    [(str(key), str(value)) for key, value in values.items()],
                )
            return {
                "cache": "rebuilt",
                "model": self.model,
                "model_digest": digest,
                "embedding_profile": profile,
                "dimensions": dimensions,
                "segment_count": inserted,
                "memory_admission": admission,
            }
        except sqlite3.Error:
            raise ProjectSemanticError("project_semantic_index_storage_failed") from None
        finally:
            db.close()

    def search(
        self,
        database_path: Path,
        *,
        source_head: str,
        source_fingerprint: str,
        chunks: Sequence[Any],
        source_bytes: int,
        query: str,
        limit: int = DEFAULT_SEMANTIC_CANDIDATES,
    ) -> dict[str, Any]:
        if not _EMBEDDING_LOCK.acquire(blocking=False):
            raise ProjectSemanticError("project_semantic_runtime_busy")
        try:
            if not isinstance(query, str) or not query.strip():
                raise ProjectSemanticError("project_semantic_empty_query")
            if (
                not isinstance(limit, int)
                or isinstance(limit, bool)
                or not 1 <= limit <= 48
            ):
                raise ProjectSemanticError("project_semantic_invalid_limit")
            indexed = self._ensure_index(
                database_path,
                source_head=source_head,
                source_fingerprint=source_fingerprint,
                chunks=chunks,
                source_bytes=source_bytes,
            )
            query_vector = self._embed([query[:8000]], task="query")[0]
            db = self._connect(database_path)
            ranked: list[tuple[float, str, int, str, sqlite3.Row]] = []
            try:
                cursor = db.execute(
                    """
                    SELECT candidate_id,path,blob_oid,content_sha256,line_start,
                           line_end,content,dimensions,vector
                    FROM project_semantic_chunks
                    """
                )
                # Keep only the requested top-k rows in memory. This avoids
                # materializing every float32 vector BLOB on RAM-constrained hosts.
                for row in cursor:
                    dimensions = int(row["dimensions"])
                    if dimensions != len(query_vector):
                        raise ProjectSemanticError("project_semantic_dimension_mismatch")
                    vector = _unpack_vector(bytes(row["vector"]), dimensions)
                    score = sum(left * right for left, right in zip(query_vector, vector))
                    if not math.isfinite(score):
                        continue
                    entry = (
                        score,
                        str(row["path"]),
                        int(row["line_start"]),
                        str(row["candidate_id"]),
                        row,
                    )
                    if len(ranked) < limit:
                        heapq.heappush(ranked, entry)
                    elif entry[:4] > ranked[0][:4]:
                        heapq.heapreplace(ranked, entry)
            finally:
                db.close()

            ranked.sort(
                key=lambda item: (-item[0], item[1], item[2], item[3])
            )
            results: list[dict[str, Any]] = []
            for score, _path, _line_start, _candidate, row in ranked:
                results.append({
                    "candidate_id": str(row["candidate_id"]),
                    "path": str(row["path"]),
                    "line_start": int(row["line_start"]),
                    "line_end": int(row["line_end"]),
                    "blob_oid": str(row["blob_oid"]),
                    "content_sha256": str(row["content_sha256"]),
                    "score": round(float(score), 6),
                    "content": str(row["content"]),
                })
            return {
                **indexed,
                "retrieval_method": "semantic_cosine",
                "results": results,
            }
        finally:
            _EMBEDDING_LOCK.release()
