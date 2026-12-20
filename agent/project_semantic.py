# SPDX-License-Identifier: GPL-2.0-only
"""Opt-in semantic and HNSW-backed retrieval for tracked CodeHub project chunks.

The lexical Project RAG remains authoritative and always available. This
adapter derives embeddings from the lexical snapshot, pins them to Git HEAD and
the exact Ollama model digest, and uses exact SQLite search only for small
collections. Larger collections require the optional hnswlib ANN backend.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
import threading
from pathlib import Path
from typing import Any, Iterable

import adaptive_memory_controller
import attachment_semantic
import model_runtime_lifecycle
import vector_ann

PROCESSOR_VERSION = "project-rag-semantic-v1"
MAX_PROJECT_SEMANTIC_CHUNKS = 8192
DEFAULT_BATCH_SIZE = 8
MAX_BATCH_SIZE = 16
_LOCK = threading.RLock()


class ProjectSemanticError(ValueError):
    """Stable semantic project retrieval error."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class ProjectSemanticIndex:
    """Persist digest-pinned code/document embeddings alongside a lexical index."""

    def __init__(
        self,
        ai_root: str | Path,
        *,
        model: str | None = None,
        client: Any | None = None,
        calibration_path: str | Path | None = None,
        batch_size: int = DEFAULT_BATCH_SIZE,
    ):
        if (isinstance(batch_size, bool) or not isinstance(batch_size, int)
                or not 1 <= batch_size <= MAX_BATCH_SIZE):
            raise ProjectSemanticError("project_semantic_invalid_batch_size")
        self.ai_root = Path(ai_root).expanduser()
        self.model = str(model or os.environ.get(
            "IALOCAL_EMBEDDING_MODEL", attachment_semantic.DEFAULT_EMBEDDING_MODEL
        )).strip()
        if not self.model or len(self.model) > 200:
            raise ProjectSemanticError("project_semantic_invalid_model")
        self.client = client if client is not None else attachment_semantic.OllamaEmbeddingClient(
            self.model,
            base_url=os.environ.get(
                "IALOCAL_OLLAMA_EMBEDDING_URL",
                attachment_semantic.DEFAULT_OLLAMA_BASE_URL,
            ),
        )
        if str(getattr(self.client, "model", self.model)) != self.model:
            raise ProjectSemanticError("project_semantic_model_mismatch")
        self.embedding_profile = str(getattr(
            self.client, "embedding_profile", self.model
        ))
        self.calibration_path = (
            Path(calibration_path) if calibration_path is not None
            else attachment_semantic._default_calibration_path()
        )
        self.batch_size = batch_size

    @staticmethod
    def _paths(lexical_index_path: Path) -> tuple[Path, Path]:
        semantic_path = lexical_index_path.with_name(
            lexical_index_path.stem + ".semantic.sqlite3"
        )
        return semantic_path, semantic_path.with_suffix(".hnsw")

    @staticmethod
    def _connect(path: Path) -> sqlite3.Connection:
        try:
            if path.exists() or path.is_symlink():
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
                    raise ProjectSemanticError("project_semantic_index_path_unsafe")
            else:
                fd = os.open(
                    path,
                    os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
                    0o600,
                )
                os.close(fd)
            db = sqlite3.connect(str(path), timeout=30.0)
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.row_factory = sqlite3.Row
            os.chmod(path, 0o600)
            return db
        except ProjectSemanticError:
            raise
        except (OSError, sqlite3.Error):
            raise ProjectSemanticError("project_semantic_storage_failed") from None

    @staticmethod
    def _schema(db: sqlite3.Connection) -> None:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS semantic_chunks (
                chunk_id INTEGER PRIMARY KEY,
                path TEXT NOT NULL,
                blob_oid TEXT NOT NULL,
                content_sha256 TEXT NOT NULL,
                line_start INTEGER NOT NULL,
                line_end INTEGER NOT NULL,
                content TEXT NOT NULL,
                dimensions INTEGER NOT NULL,
                vector BLOB NOT NULL
            );
            CREATE INDEX IF NOT EXISTS semantic_chunks_path
                ON semantic_chunks(path);
            """
        )

    @staticmethod
    def _meta(db: sqlite3.Connection) -> dict[str, str]:
        try:
            return {
                str(row["key"]): str(row["value"])
                for row in db.execute("SELECT key,value FROM metadata")
            }
        except sqlite3.Error:
            raise ProjectSemanticError("project_semantic_index_corrupt") from None

    @staticmethod
    def _write_meta(db: sqlite3.Connection, values: dict[str, Any]) -> None:
        db.executemany(
            "INSERT INTO metadata(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            [(str(key), str(value)) for key, value in values.items()],
        )

    def _identity(self) -> dict[str, Any]:
        provider = getattr(self.client, "model_identity", None)
        if not callable(provider):
            raise ProjectSemanticError("project_semantic_model_identity_unavailable")
        try:
            identity = provider()
        except Exception:
            raise ProjectSemanticError("project_semantic_model_identity_unavailable") from None
        digest = str(identity.get("digest") or "").lower() if isinstance(identity, dict) else ""
        size_bytes = identity.get("size_bytes") if isinstance(identity, dict) else None
        if (not isinstance(identity, dict) or identity.get("model") != self.model
                or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)
                or isinstance(size_bytes, bool) or not isinstance(size_bytes, int)
                or size_bytes <= 0):
            raise ProjectSemanticError("project_semantic_model_identity_invalid")
        return {"model": self.model, "digest": digest, "size_bytes": size_bytes}

    def _embed(self, texts: list[str], *, task: str) -> list[list[float]]:
        try:
            with model_runtime_lifecycle.exclusive_runtime_lease(timeout=5.0):
                vectors = self.client.embed(texts, task=task, title="repository code and documentation")
        except RuntimeError:
            raise ProjectSemanticError("project_semantic_runtime_busy") from None
        except Exception:
            raise ProjectSemanticError("project_semantic_embedding_failed") from None
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise ProjectSemanticError("project_semantic_embedding_invalid")
        normalized = [attachment_semantic._normalize_vector(vector) for vector in vectors]
        dimensions = len(normalized[0]) if normalized else 0
        if not dimensions or any(len(vector) != dimensions for vector in normalized):
            raise ProjectSemanticError("project_semantic_dimension_mismatch")
        return normalized

    def _lexical_snapshot(self, lexical_path: Path) -> tuple[list[sqlite3.Row], int]:
        try:
            db = sqlite3.connect(str(lexical_path), timeout=10.0)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA query_only=ON")
            total = int(db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])
            rows = db.execute(
                """
                SELECT chunk_id,path,blob_oid,line_start,line_end,content,content_sha256
                FROM chunks ORDER BY chunk_id LIMIT ?
                """,
                (MAX_PROJECT_SEMANTIC_CHUNKS,),
            ).fetchall()
            db.close()
            return rows, total
        except (sqlite3.Error, OSError):
            raise ProjectSemanticError("project_semantic_lexical_index_unavailable") from None

    def _ensure_ann(
        self, semantic_path: Path, db: sqlite3.Connection, count: int, dimensions: int
    ) -> str:
        if count < vector_ann.ANN_MIN_ELEMENTS:
            return "sqlite_exact"
        ann_path = semantic_path.with_suffix(".hnsw")
        if ann_path.is_symlink():
            raise ProjectSemanticError("project_semantic_ann_path_unsafe")
        if not ann_path.is_file():
            rows = db.execute(
                "SELECT chunk_id,dimensions,vector FROM semantic_chunks ORDER BY chunk_id"
            )
            def entries() -> Iterable[tuple[int, list[float]]]:
                for row in rows:
                    if int(row["dimensions"]) != dimensions:
                        raise ProjectSemanticError("project_semantic_index_corrupt")
                    yield int(row["chunk_id"]), attachment_semantic._unpack_vector(
                        bytes(row["vector"]), dimensions
                    )
            try:
                vector_ann.build_index(
                    ann_path, entries(), dimensions=dimensions, count=count
                )
            except vector_ann.VectorAnnError:
                if count <= vector_ann.ANN_MAX_EXACT_FALLBACK_ELEMENTS:
                    return "sqlite_exact_fallback"
                return "ann_unavailable"
        return "hnswlib"

    def ensure_index(
        self,
        *,
        lexical_index_path: str | Path,
        snapshot: dict[str, Any],
        identity: dict[str, Any],
    ) -> dict[str, Any]:
        lexical_path = Path(lexical_index_path)
        admission = adaptive_memory_controller.plan_embedding_admission(
            model_size_bytes=int(identity["size_bytes"]),
            source_size_bytes=int(snapshot.get("indexed_bytes") or 0),
        )
        if not admission.get("admitted"):
            raise ProjectSemanticError("project_semantic_memory_admission_blocked")
        rows, total_chunks = self._lexical_snapshot(lexical_path)
        if not rows:
            raise ProjectSemanticError("project_semantic_index_empty")
        semantic_path, ann_path = self._paths(lexical_path)
        head = str(snapshot.get("head") or "")
        source_fingerprint = str(snapshot.get("source_fingerprint") or "")
        indexed_count = len(rows)
        truncated = total_chunks > indexed_count

        with _LOCK:
            db = self._connect(semantic_path)
            try:
                self._schema(db)
                meta = self._meta(db)
                expected = (
                    meta.get("schema_version") == "1"
                    and meta.get("processor_version") == PROCESSOR_VERSION
                    and meta.get("head") == head
                    and meta.get("source_fingerprint", "") == source_fingerprint
                    and meta.get("model") == self.model
                    and meta.get("model_digest") == identity["digest"]
                    and meta.get("embedding_profile") == self.embedding_profile
                    and meta.get("indexed_chunks") == str(indexed_count)
                    and meta.get("status") == "ready"
                )
                if expected:
                    dimensions = int(meta.get("dimensions") or 0)
                    count = int(db.execute(
                        "SELECT COUNT(*) FROM semantic_chunks"
                    ).fetchone()[0])
                    if count == indexed_count and dimensions > 0:
                        ann_backend = self._ensure_ann(semantic_path, db, count, dimensions)
                        return {
                            "status": "ready",
                            "model": self.model,
                            "model_digest": identity["digest"],
                            "indexed_chunks": count,
                            "total_chunks": total_chunks,
                            "truncated": truncated,
                            "ann_backend": ann_backend,
                            "memory_admission": admission,
                        }

                db.execute("DELETE FROM semantic_chunks")
                db.execute("DELETE FROM metadata")
                if ann_path.exists():
                    if ann_path.is_symlink() or not ann_path.is_file():
                        raise ProjectSemanticError("project_semantic_ann_path_unsafe")
                    ann_path.unlink()
                self._write_meta(db, {
                    "schema_version": 1,
                    "processor_version": PROCESSOR_VERSION,
                    "head": head,
                    "source_fingerprint": source_fingerprint,
                    "model": self.model,
                    "model_digest": identity["digest"],
                    "embedding_profile": self.embedding_profile,
                    "status": "building",
                    "indexed_chunks": indexed_count,
                    "total_chunks": total_chunks,
                    "truncated": int(truncated),
                    "dimensions": 0,
                })
                db.commit()

                dimensions: int | None = None
                for start in range(0, indexed_count, self.batch_size):
                    batch = rows[start:start + self.batch_size]
                    texts = [
                        f"Repository path: {row['path']}\n{row['content']}"
                        for row in batch
                    ]
                    vectors = self._embed(texts, task="document")
                    batch_dimensions = len(vectors[0])
                    if dimensions is not None and dimensions != batch_dimensions:
                        raise ProjectSemanticError("project_semantic_dimension_mismatch")
                    dimensions = batch_dimensions
                    db.executemany(
                        """
                        INSERT INTO semantic_chunks(
                            chunk_id,path,blob_oid,content_sha256,line_start,line_end,
                            content,dimensions,vector
                        ) VALUES(?,?,?,?,?,?,?,?,?)
                        """,
                        [
                            (
                                int(row["chunk_id"]), str(row["path"]), str(row["blob_oid"]),
                                str(row["content_sha256"]), int(row["line_start"]),
                                int(row["line_end"]), str(row["content"]), batch_dimensions,
                                sqlite3.Binary(attachment_semantic._pack_vector(vector)),
                            )
                            for row, vector in zip(batch, vectors)
                        ],
                    )
                    db.commit()
                if dimensions is None:
                    raise ProjectSemanticError("project_semantic_index_empty")
                self._write_meta(db, {
                    "status": "ready",
                    "dimensions": dimensions,
                })
                db.commit()
                count = int(db.execute("SELECT COUNT(*) FROM semantic_chunks").fetchone()[0])
                ann_backend = self._ensure_ann(semantic_path, db, count, dimensions)
                return {
                    "status": "ready",
                    "model": self.model,
                    "model_digest": identity["digest"],
                    "indexed_chunks": count,
                    "total_chunks": total_chunks,
                    "truncated": truncated,
                    "ann_backend": ann_backend,
                    "memory_admission": admission,
                }
            except ProjectSemanticError:
                db.rollback()
                db.execute("DELETE FROM semantic_chunks")
                self._write_meta(db, {"status": "failed"})
                db.commit()
                raise
            except (sqlite3.Error, OSError, ValueError, TypeError):
                db.rollback()
                raise ProjectSemanticError("project_semantic_index_build_failed") from None
            finally:
                db.close()

    def search(
        self,
        *,
        lexical_index_path: str | Path,
        snapshot: dict[str, Any],
        query: str,
        limit: int = 8,
    ) -> dict[str, Any]:
        if not isinstance(query, str) or not query.strip() or len(query) > 12_000:
            raise ProjectSemanticError("project_semantic_invalid_query")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 16:
            raise ProjectSemanticError("project_semantic_invalid_limit")
        identity = self._identity()
        try:
            calibration = attachment_semantic.load_relevance_calibration(
                self.calibration_path,
                model=self.model,
                model_digest=identity["digest"],
                embedding_profile=self.embedding_profile,
            )
        except attachment_semantic.SemanticRetrievalError as exc:
            raise ProjectSemanticError(exc.code) from None
        indexed = self.ensure_index(
            lexical_index_path=lexical_index_path,
            snapshot=snapshot,
            identity=identity,
        )
        query_vector = self._embed([query], task="query")[0]
        semantic_path, ann_path = self._paths(Path(lexical_index_path))
        results: list[dict[str, Any]] = []
        try:
            db = self._connect(semantic_path)
            db.execute("PRAGMA query_only=ON")
            meta = self._meta(db)
            count = int(db.execute("SELECT COUNT(*) FROM semantic_chunks").fetchone()[0])
            dimensions = int(meta.get("dimensions") or 0)
            if meta.get("status") != "ready" or dimensions != len(query_vector):
                raise ProjectSemanticError("project_semantic_index_corrupt")
            ann_backend = indexed.get("ann_backend", "sqlite_exact")
            if count >= vector_ann.ANN_MIN_ELEMENTS and ann_backend == "hnswlib":
                try:
                    candidates = vector_ann.query_index(
                        ann_path, query_vector, count=count, limit=limit
                    )
                except vector_ann.VectorAnnError:
                    raise ProjectSemanticError("project_semantic_ann_query_failed") from None
                candidate_ids = [identifier for identifier, _score in candidates]
                if candidate_ids:
                    placeholders = ",".join("?" for _ in candidate_ids)
                    rows = db.execute(
                        f"SELECT * FROM semantic_chunks WHERE chunk_id IN ({placeholders})",
                        candidate_ids,
                    ).fetchall()
                else:
                    rows = []
            elif count <= vector_ann.ANN_MAX_EXACT_FALLBACK_ELEMENTS:
                rows = db.execute(
                    "SELECT * FROM semantic_chunks ORDER BY chunk_id"
                ).fetchall()
            else:
                raise ProjectSemanticError("project_semantic_ann_backend_unavailable")

            for row in rows:
                if int(row["dimensions"]) != dimensions:
                    raise ProjectSemanticError("project_semantic_index_corrupt")
                content = str(row["content"])
                if hashlib.sha256(content.encode("utf-8")).hexdigest() != str(row["content_sha256"]):
                    raise ProjectSemanticError("project_semantic_content_hash_mismatch")
                vector = attachment_semantic._unpack_vector(
                    bytes(row["vector"]), dimensions
                )
                score = sum(left * right for left, right in zip(query_vector, vector))
                if score < float(calibration["threshold"]):
                    continue
                results.append({
                    "candidate_id": str(row["chunk_id"]),
                    "path": str(row["path"]),
                    "line_start": int(row["line_start"]),
                    "line_end": int(row["line_end"]),
                    "blob_oid": str(row["blob_oid"]),
                    "content_sha256": str(row["content_sha256"]),
                    "score": round(float(score), 6),
                    "content": content,
                })
            db.close()
        except ProjectSemanticError:
            try:
                db.close()
            except (NameError, sqlite3.Error):
                pass
            raise
        except (sqlite3.Error, OSError, ValueError, TypeError):
            try:
                db.close()
            except (NameError, sqlite3.Error):
                pass
            raise ProjectSemanticError("project_semantic_search_failed") from None

        results.sort(key=lambda item: (-float(item["score"]), item["path"], item["line_start"]))
        return {
            "metadata": {
                **{key: value for key, value in indexed.items() if key != "memory_admission"},
                "ann_backend": indexed.get("ann_backend", "sqlite_exact"),
            },
            "results": results[:limit],
        }
