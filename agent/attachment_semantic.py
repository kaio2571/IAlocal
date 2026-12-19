"""Optional local semantic retrieval for large text attachments.

Embeddings are generated only by a loopback Ollama server. Vectors are stored
in a per-attachment SQLite sidecar, keyed by source SHA-256 and embedding model.
The original attachment remains authoritative; every returned byte range is
re-read and SHA-256 verified before it is exposed to the caller.
"""
from __future__ import annotations

import array
import hashlib
import ipaddress
import json
import math
import os
import re
import sqlite3
import stat
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Sequence

import adaptive_memory_controller
import attachment_intelligence
import attachment_store
import model_runtime_lifecycle
import vector_ann

SEMANTIC_PROCESSOR_VERSION = "deep-inspection-ollama-semantic-v1"
DEFAULT_EMBEDDING_MODEL = "embeddinggemma:latest"
DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_BATCH_SIZE = 8
MAX_BATCH_SIZE = 16
MAX_EMBEDDING_DIMENSIONS = 4096
MAX_SEMANTIC_SEGMENTS = 8192
SEMANTIC_SEGMENT_CHARS = 1200
SEMANTIC_OVERLAP_CHARS = 120
DEFAULT_SEARCH_LIMIT = 8
DEFAULT_REQUEST_TIMEOUT_SECONDS = 60.0
DEFAULT_KEEP_ALIVE = "15s"
MAX_KEEP_ALIVE_SECONDS = 120
DEFAULT_CALIBRATION_FILENAME = "relevance-calibration.json"
MIN_CALIBRATION_SAMPLES = 30
MIN_CALIBRATION_POSITIVES = 10
MIN_CALIBRATION_NEGATIVES = 10
MIN_CALIBRATION_PRECISION = 0.90
EMBEDDINGGEMMA_QUERY_PREFIX = "task: search result | query: "
EMBEDDINGGEMMA_DOCUMENT_PREFIX = "title: {title} | text: "

_LOCK = threading.RLock()
_EMBEDDING_LOCK = threading.Lock()


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Prevent a local embedding request from following a redirect off loopback."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class SemanticRetrievalError(ValueError):
    """Stable semantic retrieval error code safe for the Agent API."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class OllamaEmbeddingClient:
    """Minimal stdlib-only client for Ollama's local /api/embed endpoint."""

    def __init__(
        self,
        model: str = DEFAULT_EMBEDDING_MODEL,
        *,
        base_url: str = DEFAULT_OLLAMA_BASE_URL,
        timeout: float = DEFAULT_REQUEST_TIMEOUT_SECONDS,
        keep_alive: str = DEFAULT_KEEP_ALIVE,
        query_prefix: str | None = None,
        document_prefix: str | None = None,
    ):
        if not isinstance(model, str) or not model.strip() or len(model) > 200:
            raise SemanticRetrievalError("semantic_invalid_model")
        if (not isinstance(timeout, (int, float)) or isinstance(timeout, bool)
                or not math.isfinite(float(timeout)) or not 1.0 <= float(timeout) <= 300.0):
            raise SemanticRetrievalError("semantic_invalid_timeout")
        if not isinstance(keep_alive, str) or not re.fullmatch(r"(?:[1-9][0-9]?s|1[01][0-9]s|120s|[1-2]m)", keep_alive):
            raise SemanticRetrievalError("semantic_invalid_keep_alive")
        try:
            parsed = urllib.parse.urlsplit(str(base_url).strip())
            hostname = parsed.hostname
            port = parsed.port or 11434
            loopback = hostname == "localhost" or (
                hostname is not None and ipaddress.ip_address(hostname).is_loopback
            )
        except (ValueError, TypeError):
            loopback = False
            parsed = None
            port = 0
        if (parsed is None or parsed.scheme != "http" or not loopback
                or parsed.username or parsed.password or parsed.query or parsed.fragment
                or parsed.path not in ("", "/") or not 1 <= port <= 65535):
            raise SemanticRetrievalError("semantic_endpoint_must_be_loopback")
        self.model = model.strip()
        host_for_url = f"[{hostname}]" if ":" in str(hostname) else str(hostname)
        self.base_url = f"http://{host_for_url}:{port}"
        self.endpoint = self.base_url + "/api/embed"
        self.tags_endpoint = self.base_url + "/api/tags"
        self.timeout = float(timeout)
        self.keep_alive = keep_alive

        is_embeddinggemma = self.model.casefold().split(":", 1)[0] in {
            "embeddinggemma", "embeddinggemma-2",
        }
        default_query_prefix = EMBEDDINGGEMMA_QUERY_PREFIX if is_embeddinggemma else ""
        default_document_prefix = EMBEDDINGGEMMA_DOCUMENT_PREFIX if is_embeddinggemma else ""
        self.query_prefix = (
            os.environ.get("IALOCAL_EMBEDDING_QUERY_PREFIX", default_query_prefix)
            if query_prefix is None else query_prefix
        )
        self.document_prefix = (
            os.environ.get("IALOCAL_EMBEDDING_DOCUMENT_PREFIX", default_document_prefix)
            if document_prefix is None else document_prefix
        )
        if (not isinstance(self.query_prefix, str) or not isinstance(self.document_prefix, str)
                or len(self.query_prefix) > 256 or len(self.document_prefix) > 256):
            raise SemanticRetrievalError("semantic_invalid_prefix")
        profile = {
            "model": self.model,
            "query_prefix": self.query_prefix,
            "document_prefix": self.document_prefix,
        }
        self.embedding_profile = hashlib.sha256(
            json.dumps(profile, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            _NoRedirectHandler(),
        )


    def model_identity(self) -> dict[str, Any]:
        """Resolve immutable local model digest and package size from Ollama."""
        request = urllib.request.Request(
            self.tags_endpoint,
            headers={"Accept": "application/json"},
            method="GET",
        )
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                body = response.read(2 * 1024 * 1024 + 1)
        except (urllib.error.URLError, TimeoutError, OSError):
            raise SemanticRetrievalError("semantic_model_identity_unavailable") from None
        if len(body) > 2 * 1024 * 1024:
            raise SemanticRetrievalError("semantic_model_identity_response_too_large")
        try:
            payload = json.loads(body.decode("utf-8"))
            models = payload.get("models")
            if not isinstance(models, list):
                raise ValueError("invalid_model_list")
            match = next((
                item for item in models
                if isinstance(item, dict)
                and self.model in {str(item.get("name") or ""), str(item.get("model") or "")}
            ), None)
            if not isinstance(match, dict):
                raise ValueError("model_not_found")
            digest = str(match.get("digest") or "").lower()
            size_bytes = match.get("size")
            if (not re.fullmatch(r"[0-9a-f]{64}", digest)
                    or isinstance(size_bytes, bool) or not isinstance(size_bytes, int)
                    or size_bytes <= 0):
                raise ValueError("invalid_model_identity")
            return {
                "model": self.model,
                "digest": digest,
                "size_bytes": size_bytes,
            }
        except (UnicodeDecodeError, ValueError, TypeError, AttributeError):
            raise SemanticRetrievalError("semantic_model_identity_invalid") from None

    def _format_inputs(
        self, texts: Sequence[str], *, task: str, title: str | None = None
    ) -> list[str]:
        if task == "query":
            prefix = self.query_prefix
        elif task == "document":
            safe_title = " ".join((title or "none").split()) or "none"
            prefix = self.document_prefix.replace("{title}", safe_title)
        else:
            raise SemanticRetrievalError("semantic_invalid_task")
        return [prefix + text for text in texts]

    def embed(
        self, texts: Sequence[str], *, task: str = "document", title: str | None = None
    ) -> list[list[float]]:
        if (not isinstance(texts, Sequence) or isinstance(texts, (str, bytes))
                or not 1 <= len(texts) <= MAX_BATCH_SIZE
                or any(not isinstance(value, str) or not value.strip() for value in texts)):
            raise SemanticRetrievalError("semantic_invalid_input")
        formatted_inputs = self._format_inputs(texts, task=task, title=title)
        payload = json.dumps({
            "model": self.model,
            "input": formatted_inputs,
            "truncate": False,
            "keep_alive": self.keep_alive,
        }, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint, data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                body = response.read(32 * 1024 * 1024 + 1)
        except urllib.error.HTTPError as exc:
            raise SemanticRetrievalError("semantic_service_http_error") from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise SemanticRetrievalError("semantic_service_unavailable") from None
        if len(body) > 32 * 1024 * 1024:
            raise SemanticRetrievalError("semantic_response_too_large")
        try:
            data = json.loads(body.decode("utf-8"))
            raw_vectors = data.get("embeddings")
            if not isinstance(raw_vectors, list) or len(raw_vectors) != len(texts):
                raise ValueError("invalid_embedding_count")
            return [_normalize_vector(vector) for vector in raw_vectors]
        except SemanticRetrievalError:
            raise
        except (UnicodeDecodeError, ValueError, TypeError, AttributeError):
            raise SemanticRetrievalError("semantic_invalid_response") from None


def _normalize_vector(value: Any) -> list[float]:
    if not isinstance(value, (list, tuple)) or not 1 <= len(value) <= MAX_EMBEDDING_DIMENSIONS:
        raise SemanticRetrievalError("semantic_invalid_vector")
    vector: list[float] = []
    for item in value:
        if (not isinstance(item, (int, float)) or isinstance(item, bool)
                or not math.isfinite(float(item))):
            raise SemanticRetrievalError("semantic_invalid_vector")
        vector.append(float(item))
    norm = math.sqrt(sum(item * item for item in vector))
    if not math.isfinite(norm) or norm <= 0:
        raise SemanticRetrievalError("semantic_invalid_vector")
    return [item / norm for item in vector]


def _pack_vector(vector: Sequence[float]) -> bytes:
    values = array.array("f", vector)
    if not values:
        raise SemanticRetrievalError("semantic_invalid_vector")
    return values.tobytes()


def _unpack_vector(blob: bytes, expected_dimensions: int) -> list[float]:
    if not isinstance(blob, bytes) or len(blob) != expected_dimensions * 4:
        raise SemanticRetrievalError("semantic_index_corrupt")
    values = array.array("f")
    try:
        values.frombytes(blob)
    except (ValueError, TypeError):
        raise SemanticRetrievalError("semantic_index_corrupt") from None
    return _normalize_vector(list(values))


def _text_windows(text: str):
    """Yield bounded child windows with overlap inside a verified parent chunk."""
    length = len(text)
    start = 0
    while start < length:
        end = min(length, start + SEMANTIC_SEGMENT_CHARS)
        if end < length:
            line_break = text.rfind("\n", start + SEMANTIC_SEGMENT_CHARS // 2, end)
            if line_break > start:
                end = line_break + 1
        if end <= start:
            end = min(length, start + SEMANTIC_SEGMENT_CHARS)
        yield start, end, text[start:end]
        if end >= length:
            break
        next_start = max(start + 1, end - SEMANTIC_OVERLAP_CHARS)
        start = next_start



def _default_calibration_path() -> Path:
    ai_root = Path(os.environ.get(
        "IALOCAL_AI_ROOT",
        str(Path.home() / ".local" / "share" / "ialocal" / "AI"),
    )).expanduser()
    configured = os.environ.get("IALOCAL_EMBEDDING_CALIBRATION_FILE", "").strip()
    return Path(configured).expanduser() if configured else ai_root / "Embeddings" / DEFAULT_CALIBRATION_FILENAME


def load_relevance_calibration(
    path: str | Path,
    *,
    model: str,
    model_digest: str,
    embedding_profile: str,
) -> dict[str, Any]:
    """Load a digest-pinned threshold validated against a labeled retrieval set."""
    if not re.fullmatch(r"[0-9a-f]{64}", str(model_digest).lower()):
        raise SemanticRetrievalError("semantic_model_digest_invalid")
    if not isinstance(embedding_profile, str) or not embedding_profile or len(embedding_profile) > 128:
        raise SemanticRetrievalError("semantic_embedding_profile_invalid")
    target = Path(path)
    try:
        info = target.lstat()
        if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) or info.st_size > 1024 * 1024:
            raise SemanticRetrievalError("semantic_calibration_file_unsafe")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(target, flags)
        try:
            opened = os.fstat(fd)
            if not stat.S_ISREG(opened.st_mode) or opened.st_size > 1024 * 1024:
                raise SemanticRetrievalError("semantic_calibration_file_unsafe")
            with os.fdopen(fd, "r", encoding="utf-8") as handle:
                fd = -1
                payload = json.load(handle)
        finally:
            if fd >= 0:
                os.close(fd)
    except SemanticRetrievalError:
        raise
    except FileNotFoundError:
        raise SemanticRetrievalError("semantic_threshold_not_calibrated") from None
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
        raise SemanticRetrievalError("semantic_calibration_file_invalid") from None

    if not isinstance(payload, dict) or payload.get("schema_version") != 2:
        raise SemanticRetrievalError("semantic_calibration_file_invalid")
    entries = payload.get("calibrations")
    if not isinstance(entries, list) or len(entries) > 128:
        raise SemanticRetrievalError("semantic_calibration_file_invalid")
    entry = next((
        item for item in entries
        if isinstance(item, dict)
        and item.get("model") == model
        and str(item.get("model_digest") or "").lower() == str(model_digest).lower()
        and item.get("embedding_profile") == embedding_profile
    ), None)
    if not isinstance(entry, dict):
        raise SemanticRetrievalError("semantic_threshold_not_calibrated")
    threshold = entry.get("threshold")
    target_precision = entry.get("target_precision")
    measured_precision = entry.get("measured_precision")
    sample_count = entry.get("sample_count")
    positive_count = entry.get("positive_count")
    negative_count = entry.get("negative_count")
    validation_precision = entry.get("validation_precision")
    validation_precision_ci95_lower = entry.get("validation_precision_ci95_lower")
    validation_precision_ci95_upper = entry.get("validation_precision_ci95_upper")
    validation_sample_count = entry.get("validation_sample_count")
    validation_positive_count = entry.get("validation_positive_count")
    validation_negative_count = entry.get("validation_negative_count")
    if (
        entry.get("method") != "max_recall_at_target_precision"
        or isinstance(threshold, bool) or not isinstance(threshold, (int, float))
        or not math.isfinite(float(threshold)) or not -1.0 <= float(threshold) <= 1.0
        or isinstance(target_precision, bool) or not isinstance(target_precision, (int, float))
        or not MIN_CALIBRATION_PRECISION <= float(target_precision) <= 1.0
        or isinstance(measured_precision, bool) or not isinstance(measured_precision, (int, float))
        or not float(target_precision) <= float(measured_precision) <= 1.0
        or isinstance(sample_count, bool) or not isinstance(sample_count, int)
        or sample_count < MIN_CALIBRATION_SAMPLES
        or isinstance(positive_count, bool) or not isinstance(positive_count, int)
        or positive_count < MIN_CALIBRATION_POSITIVES
        or isinstance(negative_count, bool) or not isinstance(negative_count, int)
        or negative_count < MIN_CALIBRATION_NEGATIVES
        or isinstance(validation_precision, bool) or not isinstance(validation_precision, (int, float))
        or not math.isfinite(float(validation_precision))
        or not float(target_precision) <= float(validation_precision) <= 1.0
        or isinstance(validation_precision_ci95_lower, bool)
        or not isinstance(validation_precision_ci95_lower, (int, float))
        or not math.isfinite(float(validation_precision_ci95_lower))
        or not 0.0 <= float(validation_precision_ci95_lower) <= float(validation_precision)
        or isinstance(validation_precision_ci95_upper, bool)
        or not isinstance(validation_precision_ci95_upper, (int, float))
        or not math.isfinite(float(validation_precision_ci95_upper))
        or not float(validation_precision) <= float(validation_precision_ci95_upper) <= 1.0
        or isinstance(validation_sample_count, bool) or not isinstance(validation_sample_count, int)
        or validation_sample_count < MIN_CALIBRATION_SAMPLES
        or isinstance(validation_positive_count, bool) or not isinstance(validation_positive_count, int)
        or validation_positive_count < MIN_CALIBRATION_POSITIVES
        or isinstance(validation_negative_count, bool) or not isinstance(validation_negative_count, int)
        or validation_negative_count < MIN_CALIBRATION_NEGATIVES
    ):
        raise SemanticRetrievalError("semantic_calibration_entry_invalid")
    return dict(entry)


class AttachmentSemanticIndex:
    """Build and query an optional, source-verified semantic sidecar index."""

    def __init__(
        self,
        store: attachment_store.AttachmentStore,
        *,
        model: str = DEFAULT_EMBEDDING_MODEL,
        client: Any | None = None,
        batch_size: int = DEFAULT_BATCH_SIZE,
        calibration_path: str | Path | None = None,
    ):
        if not isinstance(batch_size, int) or isinstance(batch_size, bool) or not 1 <= batch_size <= MAX_BATCH_SIZE:
            raise SemanticRetrievalError("semantic_invalid_batch_size")
        self.store = store
        self.model = str(model).strip()
        if not self.model or len(self.model) > 200:
            raise SemanticRetrievalError("semantic_invalid_model")
        self.client = client if client is not None else OllamaEmbeddingClient(self.model)
        client_model = getattr(self.client, "model", self.model)
        if str(client_model) != self.model:
            raise SemanticRetrievalError("semantic_model_mismatch")
        self.embedding_profile = str(
            getattr(self.client, "embedding_profile", self.model)
        )
        self.batch_size = batch_size
        self.calibration_path = Path(calibration_path) if calibration_path is not None else _default_calibration_path()
        self.lexical_index = attachment_intelligence.AttachmentIntelligenceIndex(store)

    def _paths(self, attachment_id: str) -> tuple[Path, Path]:
        directory, _lexical_path = self.lexical_index._paths(attachment_id)
        return directory, directory / "semantic.sqlite3"

    @staticmethod
    def _connect(path: Path) -> sqlite3.Connection:
        try:
            try:
                info = path.lstat()
            except FileNotFoundError:
                fd = os.open(
                    path,
                    os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
                    0o600,
                )
                os.close(fd)
                info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
                raise SemanticRetrievalError("semantic_index_path_unsafe")
            db = sqlite3.connect(str(path), timeout=30.0)
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            os.chmod(path, 0o600)
            return db
        except SemanticRetrievalError:
            raise
        except (OSError, sqlite3.Error):
            raise SemanticRetrievalError("semantic_index_storage_failed") from None

    @staticmethod
    def _schema(db: sqlite3.Connection) -> None:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS semantic_segments (
                segment_id INTEGER PRIMARY KEY,
                parent_chunk_id INTEGER NOT NULL,
                parent_start_byte INTEGER NOT NULL,
                parent_end_byte INTEGER NOT NULL,
                parent_sha256 TEXT NOT NULL,
                start_byte INTEGER NOT NULL,
                end_byte INTEGER NOT NULL,
                start_line INTEGER NOT NULL,
                end_line INTEGER NOT NULL,
                segment_sha256 TEXT NOT NULL,
                dimensions INTEGER NOT NULL,
                vector BLOB NOT NULL
            );
            CREATE INDEX IF NOT EXISTS semantic_parent_chunk
                ON semantic_segments(parent_chunk_id);
            """
        )

    @staticmethod
    def _metadata(db: sqlite3.Connection) -> dict[str, str]:
        try:
            return {str(key): str(value) for key, value in db.execute("SELECT key,value FROM metadata")}
        except sqlite3.Error:
            raise SemanticRetrievalError("semantic_index_corrupt") from None

    @staticmethod
    def _set_metadata(db: sqlite3.Connection, values: dict[str, Any]) -> None:
        db.executemany(
            "INSERT INTO metadata(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            [(str(key), str(value)) for key, value in values.items()],
        )

    def _ensure_ann_index(
        self, semantic_path: Path, db: sqlite3.Connection, count: int, dimensions: int
    ) -> str:
        """Build HNSW only for collections large enough to justify an ANN index."""
        if count < vector_ann.ANN_MIN_ELEMENTS:
            return "sqlite_exact"
        ann_path = semantic_path.with_suffix(".hnsw")
        if ann_path.is_symlink():
            raise SemanticRetrievalError("semantic_ann_index_unsafe")
        if not ann_path.is_file():
            rows = db.execute(
                "SELECT segment_id,dimensions,vector FROM semantic_segments ORDER BY segment_id"
            )
            def entries():
                for identifier, row_dimensions, packed in rows:
                    if int(row_dimensions) != dimensions:
                        raise SemanticRetrievalError("semantic_index_corrupt")
                    yield int(identifier), _unpack_vector(bytes(packed), dimensions)
            try:
                vector_ann.build_index(
                    ann_path, entries(), dimensions=dimensions, count=count
                )
            except vector_ann.VectorAnnError:
                # Preserve exact retrieval for bounded collections; large
                # collections fall back to lexical rather than a linear scan.
                if count <= vector_ann.ANN_MAX_EXACT_FALLBACK_ELEMENTS:
                    return "sqlite_exact_fallback"
                return "ann_unavailable"
        return "hnswlib"

    def _embed_with_runtime_lease(
        self,
        texts: Sequence[str],
        *,
        task: str,
        title: str | None = None,
    ) -> list[list[float]]:
        """Serialize one Ollama embedding request against active model generations."""
        try:
            with model_runtime_lifecycle.exclusive_runtime_lease(timeout=5.0):
                return self.client.embed(texts, task=task, title=title)
        except RuntimeError:
            raise SemanticRetrievalError("semantic_runtime_busy") from None

    def ensure_index(
        self,
        attachment_id: str,
        *,
        conversation_id: str,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        try:
            manifest = self.store.get_manifest(
                attachment_id=attachment_id, conversation_id=conversation_id
            )
            identity_provider = getattr(self.client, "model_identity", None)
            if not callable(identity_provider):
                raise SemanticRetrievalError("semantic_model_identity_unavailable")
            model_identity = identity_provider()
            if (not isinstance(model_identity, dict)
                    or model_identity.get("model") != self.model
                    or not re.fullmatch(r"[0-9a-f]{64}", str(model_identity.get("digest") or "").lower())
                    or isinstance(model_identity.get("size_bytes"), bool)
                    or not isinstance(model_identity.get("size_bytes"), int)
                    or model_identity["size_bytes"] <= 0):
                raise SemanticRetrievalError("semantic_model_identity_invalid")
            admission = adaptive_memory_controller.plan_embedding_admission(
                model_size_bytes=int(model_identity["size_bytes"]),
                source_size_bytes=int(manifest["size_bytes"]),
            )
            if not admission.get("admitted"):
                raise SemanticRetrievalError("semantic_memory_admission_blocked")
            lexical_info = self.lexical_index.ensure_index(
                attachment_id, conversation_id=conversation_id
            )
            manifest, source_stream = self.store.open_source_stream(
                attachment_id=attachment_id, conversation_id=conversation_id
            )
            directory, semantic_path = self._paths(attachment_id)
        except attachment_store.AttachmentStoreError as exc:
            raise SemanticRetrievalError(exc.code) from None
        except attachment_intelligence.IntelligenceIndexError as exc:
            raise SemanticRetrievalError(exc.code) from None

        document_title = str(manifest.get("original_name") or "none")
        profile_payload = {
            "profile": self.embedding_profile,
            "document_title": document_title,
            "model_digest": model_identity["digest"],
        }
        effective_embedding_profile = hashlib.sha256(
            json.dumps(profile_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()

        with source_stream:
            source_stat = os.fstat(source_stream.fileno())
            if source_stat.st_size != int(manifest["size_bytes"]):
                raise SemanticRetrievalError("attachment_source_unavailable")
            with _LOCK:
                db = self._connect(semantic_path)
                try:
                    self._schema(db)
                    meta = self._metadata(db)
                    expected = (
                        meta.get("schema_version") == "1"
                        and meta.get("processor_version") == SEMANTIC_PROCESSOR_VERSION
                        and meta.get("source_sha256") == str(manifest["sha256"])
                        and meta.get("model") == self.model
                        and meta.get("model_digest") == model_identity["digest"]
                        and meta.get("embedding_profile") == effective_embedding_profile
                        and meta.get("source_size_bytes") == str(manifest["size_bytes"])
                        and meta.get("status") == "ready"
                    )
                    if expected:
                        count = int(db.execute("SELECT COUNT(*) FROM semantic_segments").fetchone()[0])
                        if count > 0:
                            ann_backend = self._ensure_ann_index(
                                semantic_path, db, count, int(meta.get("dimensions", "0"))
                            )
                            return {
                                "status": "ready",
                                "ann_backend": ann_backend,
                                "model": self.model,
                                "model_digest": model_identity["digest"],
                                "model_size_bytes": int(model_identity["size_bytes"]),
                                "memory_admission": admission,
                                "segment_count": count,
                                "dimensions": int(meta.get("dimensions", "0")),
                                "source_bytes": int(manifest["size_bytes"]),
                                "lexical_chunk_count": int(lexical_info["chunk_count"]),
                                "index_bytes": semantic_path.stat().st_size,
                            }

                    db.execute("DELETE FROM semantic_segments")
                    db.execute("DELETE FROM metadata")
                    ann_path = semantic_path.with_suffix(".hnsw")
                    if ann_path.exists():
                        if ann_path.is_symlink() or not ann_path.is_file():
                            raise SemanticRetrievalError("semantic_ann_index_unsafe")
                        ann_path.unlink()
                    self._set_metadata(db, {
                        "schema_version": 1,
                        "processor_version": SEMANTIC_PROCESSOR_VERSION,
                        "source_sha256": manifest["sha256"],
                        "source_size_bytes": manifest["size_bytes"],
                        "model": self.model,
                        "model_digest": model_identity["digest"],
                        "model_size_bytes": model_identity["size_bytes"],
                        "embedding_profile": effective_embedding_profile,
                        "document_title": document_title,
                        "status": "building",
                        "dimensions": 0,
                        "segment_count": 0,
                    })
                    db.commit()

                    _directory, lexical_path = self.lexical_index._paths(attachment_id)
                    lexical_db = sqlite3.connect(str(lexical_path), timeout=10.0)
                    try:
                        lexical_db.execute("PRAGMA query_only=ON")
                        lexical_rows = list(lexical_db.execute(
                            "SELECT chunk_id,start_byte,end_byte,start_line,end_line,sha256 "
                            "FROM chunks ORDER BY chunk_id"
                        ))
                    finally:
                        lexical_db.close()

                    pending_texts: list[str] = []
                    pending_rows: list[tuple[Any, ...]] = []
                    segment_count = 0
                    dimensions: int | None = None

                    def flush_batch() -> None:
                        nonlocal pending_texts, pending_rows, segment_count, dimensions
                        if not pending_texts:
                            return
                        vectors = self._embed_with_runtime_lease(
                            pending_texts, task="document", title=document_title
                        )
                        if not isinstance(vectors, list) or len(vectors) != len(pending_texts):
                            raise SemanticRetrievalError("semantic_invalid_response")
                        normalized = [_normalize_vector(vector) for vector in vectors]
                        batch_dimensions = len(normalized[0])
                        if any(len(vector) != batch_dimensions for vector in normalized):
                            raise SemanticRetrievalError("semantic_dimension_mismatch")
                        if dimensions is not None and dimensions != batch_dimensions:
                            raise SemanticRetrievalError("semantic_dimension_mismatch")
                        dimensions = batch_dimensions
                        inserts = []
                        for row, vector in zip(pending_rows, normalized):
                            inserts.append((*row, batch_dimensions, sqlite3.Binary(_pack_vector(vector))))
                        db.executemany(
                            """
                            INSERT INTO semantic_segments(
                                segment_id,parent_chunk_id,parent_start_byte,parent_end_byte,
                                parent_sha256,start_byte,end_byte,start_line,end_line,
                                segment_sha256,dimensions,vector
                            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                            """,
                            inserts,
                        )
                        segment_count += len(inserts)
                        self._set_metadata(db, {
                            "status": "building",
                            "dimensions": dimensions,
                            "segment_count": segment_count,
                        })
                        db.commit()
                        if on_progress:
                            on_progress({
                                "status": "indexing",
                                "phase": "semantic_index",
                                "indexed_segments": segment_count,
                                "source_bytes": int(manifest["size_bytes"]),
                            })
                        pending_texts = []
                        pending_rows = []

                    for row in lexical_rows:
                        chunk_id, chunk_start, chunk_end, start_line, _end_line, chunk_sha = row
                        source_stream.seek(int(chunk_start))
                        raw_parent = source_stream.read(int(chunk_end) - int(chunk_start))
                        if (len(raw_parent) != int(chunk_end) - int(chunk_start)
                                or hashlib.sha256(raw_parent).hexdigest() != str(chunk_sha)):
                            raise SemanticRetrievalError("attachment_integrity_mismatch")
                        try:
                            parent_text = raw_parent.decode("utf-8", errors="strict")
                        except UnicodeDecodeError:
                            raise SemanticRetrievalError("attachment_invalid_encoding") from None

                        for window_start, window_end, window_text in _text_windows(parent_text):
                            if not window_text.strip():
                                continue
                            if segment_count + len(pending_texts) >= MAX_SEMANTIC_SEGMENTS:
                                raise SemanticRetrievalError("semantic_index_segment_limit")
                            prefix_bytes = len(parent_text[:window_start].encode("utf-8"))
                            segment_bytes = window_text.encode("utf-8")
                            absolute_start = int(chunk_start) + prefix_bytes
                            absolute_end = absolute_start + len(segment_bytes)
                            line_start = int(start_line) + parent_text[:window_start].count("\n")
                            line_end = int(start_line) + parent_text[:window_end].count("\n")
                            pending_texts.append(window_text)
                            pending_rows.append((
                                segment_count + len(pending_rows),
                                int(chunk_id), int(chunk_start), int(chunk_end), str(chunk_sha),
                                absolute_start, absolute_end, line_start, line_end,
                                hashlib.sha256(segment_bytes).hexdigest(),
                            ))
                            if len(pending_texts) >= self.batch_size:
                                flush_batch()

                    flush_batch()
                    if segment_count < 1 or dimensions is None:
                        raise SemanticRetrievalError("semantic_index_empty")
                    ann_backend = self._ensure_ann_index(
                        semantic_path, db, segment_count, dimensions
                    )
                    self._set_metadata(db, {
                        "status": "ready",
                        "dimensions": dimensions,
                        "segment_count": segment_count,
                    })
                    db.commit()
                    return {
                        "status": "ready",
                        "ann_backend": ann_backend,
                        "model": self.model,
                        "model_digest": model_identity["digest"],
                        "model_size_bytes": int(model_identity["size_bytes"]),
                        "memory_admission": admission,
                        "segment_count": segment_count,
                        "dimensions": dimensions,
                        "source_bytes": int(manifest["size_bytes"]),
                        "lexical_chunk_count": int(lexical_info["chunk_count"]),
                        "index_bytes": semantic_path.stat().st_size,
                    }
                except SemanticRetrievalError:
                    try:
                        db.rollback()
                        db.execute("DELETE FROM semantic_segments")
                        self._set_metadata(db, {"status": "failed", "segment_count": 0})
                        db.commit()
                    except sqlite3.Error:
                        pass
                    raise
                except (sqlite3.Error, OSError, ValueError, TypeError):
                    try:
                        db.rollback()
                    except sqlite3.Error:
                        pass
                    raise SemanticRetrievalError("semantic_index_build_failed") from None
                finally:
                    db.close()

    def search(
        self,
        attachment_id: str,
        *,
        conversation_id: str,
        query: str,
        limit: int = DEFAULT_SEARCH_LIMIT,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        if not _EMBEDDING_LOCK.acquire(blocking=False):
            raise SemanticRetrievalError("semantic_runtime_busy")
        try:
            return self._search_exclusive(
                attachment_id,
                conversation_id=conversation_id,
                query=query,
                limit=limit,
                on_progress=on_progress,
            )
        finally:
            _EMBEDDING_LOCK.release()

    def _search_exclusive(
        self,
        attachment_id: str,
        *,
        conversation_id: str,
        query: str,
        limit: int,
        on_progress: Callable[[dict[str, Any]], None] | None,
    ) -> dict[str, Any]:
        if not isinstance(query, str) or not query.strip():
            raise SemanticRetrievalError("semantic_empty_query")
        limit = max(1, min(int(limit), 16))
        indexed = self.ensure_index(
            attachment_id, conversation_id=conversation_id, on_progress=on_progress
        )
        calibration = load_relevance_calibration(
            self.calibration_path,
            model=self.model,
            model_digest=str(indexed["model_digest"]),
            embedding_profile=self.embedding_profile,
        )
        try:
            query_vector = _normalize_vector(
                self._embed_with_runtime_lease([query], task="query")[0]
            )
            _manifest, stream = self.store.open_source_stream(
                attachment_id=attachment_id, conversation_id=conversation_id
            )
            _directory, semantic_path = self._paths(attachment_id)
        except attachment_store.AttachmentStoreError as exc:
            raise SemanticRetrievalError(exc.code) from None

        best_by_parent: dict[int, tuple[float, tuple[Any, ...]]] = {}
        with stream:
            try:
                db = sqlite3.connect(str(semantic_path), timeout=10.0)
                db.execute("PRAGMA query_only=ON")
                metadata = self._metadata(db)
                if metadata.get("status") != "ready":
                    raise SemanticRetrievalError("semantic_index_not_ready")
                dimensions = int(metadata.get("dimensions", "0"))
                if dimensions != len(query_vector):
                    raise SemanticRetrievalError("semantic_dimension_mismatch")
                count = int(db.execute("SELECT COUNT(*) FROM semantic_segments").fetchone()[0])
                ann_backend = indexed.get("ann_backend", "sqlite_exact")
                if count >= vector_ann.ANN_MIN_ELEMENTS and ann_backend == "hnswlib":
                    ann_path = semantic_path.with_suffix(".hnsw")
                    try:
                        candidates = vector_ann.query_index(
                            ann_path, query_vector, count=count, limit=limit
                        )
                    except vector_ann.VectorAnnError:
                        raise SemanticRetrievalError("semantic_ann_query_failed") from None
                    candidate_ids = [identifier for identifier, _score in candidates]
                    if not candidate_ids:
                        cursor = []
                    else:
                        placeholders = ",".join("?" for _ in candidate_ids)
                        cursor = db.execute(
                            f"""
                            SELECT segment_id,parent_chunk_id,parent_start_byte,parent_end_byte,
                                   parent_sha256,start_byte,end_byte,start_line,end_line,
                                   segment_sha256,dimensions,vector
                            FROM semantic_segments WHERE segment_id IN ({placeholders})
                            """,
                            candidate_ids,
                        )
                elif count <= vector_ann.ANN_MAX_EXACT_FALLBACK_ELEMENTS:
                    cursor = db.execute(
                        """
                        SELECT segment_id,parent_chunk_id,parent_start_byte,parent_end_byte,
                               parent_sha256,start_byte,end_byte,start_line,end_line,
                               segment_sha256,dimensions,vector
                        FROM semantic_segments ORDER BY segment_id
                        """
                    )
                else:
                    raise SemanticRetrievalError("semantic_ann_backend_unavailable")
                for row in cursor:
                    if int(row[10]) != dimensions:
                        raise SemanticRetrievalError("semantic_index_corrupt")
                    vector = _unpack_vector(bytes(row[11]), dimensions)
                    score = sum(left * right for left, right in zip(query_vector, vector))
                    parent_id = int(row[1])
                    current = best_by_parent.get(parent_id)
                    if current is None or score > current[0]:
                        best_by_parent[parent_id] = (score, row)
            except SemanticRetrievalError:
                raise
            except (sqlite3.Error, OSError, ValueError, TypeError):
                raise SemanticRetrievalError("semantic_index_corrupt") from None
            finally:
                try:
                    db.close()
                except (NameError, sqlite3.Error):
                    pass

            results: list[dict[str, Any]] = []
            eligible = [
                (score, row) for score, row in best_by_parent.values()
                if score >= float(calibration["threshold"])
            ]
            for score, row in sorted(eligible, key=lambda item: (-item[0], int(item[1][1])))[:limit]:
                (
                    segment_id, chunk_id, parent_start, parent_end, parent_sha,
                    start_byte, end_byte, start_line, end_line, segment_sha,
                    _dimensions, _vector,
                ) = row
                stream.seek(int(parent_start))
                parent = stream.read(int(parent_end) - int(parent_start))
                if (len(parent) != int(parent_end) - int(parent_start)
                        or hashlib.sha256(parent).hexdigest() != str(parent_sha)):
                    raise SemanticRetrievalError("attachment_integrity_mismatch")
                offset_start = int(start_byte) - int(parent_start)
                offset_end = int(end_byte) - int(parent_start)
                raw_segment = parent[offset_start:offset_end]
                if hashlib.sha256(raw_segment).hexdigest() != str(segment_sha):
                    raise SemanticRetrievalError("attachment_integrity_mismatch")
                try:
                    content = raw_segment.decode("utf-8", errors="strict")
                except UnicodeDecodeError:
                    raise SemanticRetrievalError("attachment_invalid_encoding") from None
                results.append({
                    "score": float(score),
                    "content": content,
                    "candidate_id": str(chunk_id),
                    "matched_terms": [],
                    "retrieval_source": "semantic",
                    "locator": {
                        "kind": "byte_range",
                        "start_byte": int(start_byte),
                        "end_byte": int(end_byte),
                        "start_line": int(start_line),
                        "end_line": int(end_line),
                        "chunk_id": int(chunk_id),
                        "chunk_start_byte": int(parent_start),
                        "chunk_end_byte": int(parent_end),
                        "chunk_sha256": str(parent_sha),
                        "snippet_sha256": str(segment_sha),
                        "semantic_segment_id": int(segment_id),
                    },
                })
        if not results:
            raise SemanticRetrievalError("semantic_no_relevant_results")
        return {
            "status": "ready",
            "retrieval_method": "semantic_cosine",
            "ann_backend": indexed.get("ann_backend", "sqlite_exact"),
            "retrieval_fallback": None,
            "model": self.model,
            "model_digest": indexed["model_digest"],
            "relevance_threshold": float(calibration["threshold"]),
            "calibration_sample_count": int(calibration["sample_count"]),
            "memory_admission": indexed.get("memory_admission"),
            "index": indexed,
            "segments": results,
            "coverage": "selected_segments",
        }
