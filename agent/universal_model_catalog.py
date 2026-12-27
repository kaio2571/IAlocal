#!/usr/bin/env python3
"""Federated public model catalog for IAlocal.

Collects metadata only. It never downloads model weights, imports remote code,
or executes artifacts. All hardware requirements remain unknown until supported
evidence or a variant-specific analyzer provides them.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

USER_AGENT = "IAlocal-Universal-Catalog/1.0 (+https://github.com/kaio2571/IAlocal)"
PAGE_SIZE = 100
REQUEST_TIMEOUT = 30
MAX_PAGE_BYTES = 8 * 1024 * 1024
SCAN_LOCK = threading.Lock()
SCAN_THREAD: threading.Thread | None = None
SCAN_STATE: dict[str, Any] = {"running": False, "job_id": None, "status": "idle"}
CATALOG_INIT_LOCK = threading.RLock()
INITIALIZED_DATABASES: set[str] = set()


class _ClosingSQLiteConnection(sqlite3.Connection):
    """Close SQLite handles after committing or rolling back a context."""
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()

SOURCES = {
    "huggingface": {
        "name": "Hugging Face Hub",
        "url": "https://huggingface.co/models",
        "api": "https://huggingface.co/api/models",
        "terms": "https://huggingface.co/terms",
    },
    "civitai": {
        "name": "Civitai",
        "url": "https://civitai.com/models",
        "api": "https://civitai.com/api/v1/models",
        "terms": "https://civitai.com/content/tos",
    },
}

# Exact Hugging Face organization handles whose publishers are recognized as official.
# A small exact-repository allowlist covers reviewed upstream models published under
# a maintainer account rather than an organization namespace. The author must still
# exactly match the namespace; unrelated repositories from that account stay excluded.
# Civitai is excluded from official-only ingestion because its current public model
# payload does not provide a reliable publisher-verification signal.
OFFICIAL_PUBLISHERS = {
    "qwen": "qwen", "google": "google", "google-bert": "google",
    "meta-llama": "llama", "deepseek-ai": "deepseek",
    "stabilityai": "stability", "black-forest-labs": "bfl",
    "microsoft": "microsoft", "mistralai": "mistral", "nvidia": "nvidia",
    "ibm-granite": "ibm", "tiiuae": "tii", "baai": "baai", "allenai": "allenai",
    "01-ai": "01ai", "internlm": "internlm", "cohereforai": "cohere",
    "apple": "apple", "salesforce": "salesforce", "openai-community": "openai",
}
OFFICIAL_MODEL_REPOSITORIES = {
    # Exact upstream checkpoint owner/repository verified against the live Hub record.
    "hexgrad/kokoro-82m": "kokoro",
}
_KOKORO_VOICE_LANGUAGE_BY_PREFIX = {
    "af": "en-US", "am": "en-US",
    "bf": "en-GB", "bm": "en-GB",
    "ef": "es", "em": "es",
    "ff": "fr-FR",
    "hf": "hi", "hm": "hi",
    "if": "it", "im": "it",
    "jf": "ja", "jm": "ja",
    "pf": "pt-BR", "pm": "pt-BR",
    "zf": "zh-CN", "zm": "zh-CN",
}
OFFICIAL_SOURCES = ("huggingface",)
LEGACY_UNVERIFIED_SOURCES = ("civitai",)


def _select_official_sources(sources: list[str] | None) -> list[str]:
    """Accept the former HF+Civitai client payload without scanning unverified sources."""
    selected = list(sources or OFFICIAL_SOURCES)
    if not selected or any(not isinstance(source, str) for source in selected):
        raise ValueError("invalid_catalog_sources")
    unsupported = [source for source in selected if source not in OFFICIAL_SOURCES]
    if unsupported and all(source in LEGACY_UNVERIFIED_SOURCES for source in unsupported):
        selected = [source for source in selected if source in OFFICIAL_SOURCES]
    if not selected or any(source not in OFFICIAL_SOURCES for source in selected):
        raise ValueError("invalid_catalog_sources")
    return list(dict.fromkeys(selected))

CATEGORY_MAP = {
    "text-generation": ("text-generation", ["text"]),
    "conversational": ("text-generation", ["text"]),
    "text2text-generation": ("text-generation", ["text"]),
    "feature-extraction": ("text-embedding", ["text", "vector"]),
    "sentence-similarity": ("text-embedding", ["text", "vector"]),
    "automatic-speech-recognition": ("automatic-speech-recognition", ["audio", "text"]),
    "audio-to-text": ("automatic-speech-recognition", ["audio", "text"]),
    "text-to-speech": ("text-to-speech", ["text", "audio"]),
    "text-to-audio": ("audio-generation", ["text", "audio"]),
    "audio-to-audio": ("audio-generation", ["audio"]),
    "text-to-image": ("image-generation", ["text", "image"]),
    "image-to-image": ("image-to-image", ["image"]),
    "text-to-video": ("video-generation", ["text", "video"]),
    "image-to-video": ("video-generation", ["image", "video"]),
    "image-classification": ("vision", ["image"]),
    "object-detection": ("vision", ["image"]),
    "image-segmentation": ("vision", ["image"]),
    "document-question-answering": ("vision", ["image", "text"]),
    "visual-question-answering": ("multimodal", ["image", "text"]),
    "image-text-to-text": ("multimodal", ["image", "text"]),
}

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS sources (
  source_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  website_url TEXT NOT NULL,
  api_url TEXT NOT NULL,
  terms_url TEXT,
  enabled INTEGER NOT NULL DEFAULT 1,
  last_scan_at TEXT,
  last_cursor TEXT,
  scan_complete INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS models (
  model_pk INTEGER PRIMARY KEY AUTOINCREMENT,
  source_id TEXT NOT NULL REFERENCES sources(source_id),
  source_model_id TEXT NOT NULL,
  name TEXT NOT NULL,
  namespace TEXT,
  developer TEXT,
  description TEXT,
  category TEXT NOT NULL DEFAULT 'other',
  modalities_json TEXT NOT NULL DEFAULT '[]',
  tasks_json TEXT NOT NULL DEFAULT '[]',
  parameter_count TEXT,
  architecture TEXT,
  license TEXT,
  formats_json TEXT NOT NULL DEFAULT '[]',
  official_url TEXT,
  download_url TEXT,
  model_card_url TEXT,
  source_created_at TEXT,
  source_updated_at TEXT,
  downloads INTEGER,
  likes INTEGER,
  gated INTEGER,
  public_status TEXT NOT NULL DEFAULT 'public',
  metadata_json TEXT NOT NULL DEFAULT '{}',
  first_seen_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  UNIQUE(source_id, source_model_id)
);
CREATE INDEX IF NOT EXISTS idx_catalog_category ON models(category);
CREATE INDEX IF NOT EXISTS idx_catalog_name ON models(name);
CREATE INDEX IF NOT EXISTS idx_catalog_developer ON models(developer);
CREATE TABLE IF NOT EXISTS model_files (
  file_pk INTEGER PRIMARY KEY AUTOINCREMENT,
  model_pk INTEGER NOT NULL REFERENCES models(model_pk) ON DELETE CASCADE,
  filename TEXT NOT NULL,
  source_variant_id TEXT NOT NULL DEFAULT '',
  size_bytes INTEGER,
  file_type TEXT,
  download_url TEXT,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  UNIQUE(model_pk, source_variant_id, filename)
);
CREATE TABLE IF NOT EXISTS model_variants (
  variant_pk INTEGER PRIMARY KEY AUTOINCREMENT,
  model_pk INTEGER NOT NULL REFERENCES models(model_pk) ON DELETE CASCADE,
  source_variant_id TEXT NOT NULL,
  name TEXT,
  base_model TEXT,
  quantization TEXT,
  format TEXT,
  size_bytes INTEGER,
  download_url TEXT,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  UNIQUE(model_pk, source_variant_id)
);
CREATE TABLE IF NOT EXISTS requirements (
  requirement_pk INTEGER PRIMARY KEY AUTOINCREMENT,
  model_pk INTEGER NOT NULL REFERENCES models(model_pk) ON DELETE CASCADE,
  variant_pk INTEGER REFERENCES model_variants(variant_pk) ON DELETE CASCADE,
  ram_min_gb REAL,
  ram_recommended_gb REAL,
  cpu_min_cores REAL,
  cpu_architectures_json TEXT NOT NULL DEFAULT '[]',
  gpu_vendor TEXT,
  vram_min_gb REAL,
  vram_recommended_gb REAL,
  gpu_min_vram_gb REAL,
  gpu_recommended_vram_gb REAL,
  operating_systems_json TEXT NOT NULL DEFAULT '[]',
  disk_gb REAL,
  notes TEXT,
  confidence TEXT NOT NULL DEFAULT 'unknown',
  evidence_url TEXT,
  calculation_method TEXT,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ingestion_runs (
  run_id TEXT PRIMARY KEY,
  source_id TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  status TEXT NOT NULL,
  records_seen INTEGER NOT NULL DEFAULT 0,
  records_inserted INTEGER NOT NULL DEFAULT 0,
  records_updated INTEGER NOT NULL DEFAULT 0,
  errors INTEGER NOT NULL DEFAULT 0,
  cursor TEXT,
  message TEXT
);
CREATE TABLE IF NOT EXISTS catalog_meta (
  meta_key TEXT PRIMARY KEY,
  meta_value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scan_jobs (
  job_id TEXT PRIMARY KEY,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  status TEXT NOT NULL,
  sources_json TEXT NOT NULL,
  max_records INTEGER NOT NULL DEFAULT 0,
  progress_json TEXT NOT NULL DEFAULT '{}',
  error TEXT
);
"""

def utcnow() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()

def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

def _clean_text(value: Any, limit: int = 12000) -> str | None:
    if not isinstance(value, str):
        return None
    value = html.unescape(re.sub(r"<[^>]*>", " ", value))
    value = re.sub(r"\s+", " ", value).strip()
    return value[:limit] or None

def _validated_api_url(url: str, expected_host: str | None = None) -> urllib.parse.ParseResult:
    """Accept only the two public API origins, HTTPS/443, and their exact API paths."""
    try:
        parsed = urllib.parse.urlparse(url)
        port = parsed.port
    except (TypeError, ValueError):
        raise ValueError("catalog_source_url_rejected") from None
    allowed_paths = {
        ("huggingface.co", "/api/models"),
        ("civitai.com", "/api/v1/models"),
    }
    if (parsed.scheme != "https" or parsed.hostname is None
            or (parsed.hostname, parsed.path) not in allowed_paths
            or (expected_host is not None and parsed.hostname != expected_host)
            or port not in (None, 443) or parsed.username or parsed.password
            or parsed.fragment):
        raise ValueError("catalog_source_url_rejected")
    return parsed


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Keep pagination redirects on the same official HTTPS API endpoint."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        original = _validated_api_url(req.full_url)
        try:
            target = _validated_api_url(newurl, expected_host=original.hostname)
        except ValueError:
            raise ValueError("catalog_redirect_rejected") from None
        if target.path != original.path:
            raise ValueError("catalog_redirect_rejected")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _request_json(url: str, return_headers: bool = False) -> Any:
    _validated_api_url(url)
    for attempt in range(5):
        request = urllib.request.Request(url, headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        })
        try:
            opener = urllib.request.build_opener(_SafeRedirectHandler())
            with opener.open(request, timeout=REQUEST_TIMEOUT) as response:
                final_url = _validated_api_url(response.geturl())
                if final_url.hostname != urllib.parse.urlparse(url).hostname:
                    raise ValueError("catalog_redirect_rejected")
                response_headers = dict(response.headers.items())
                payload = response.read(MAX_PAGE_BYTES + 1)
            if len(payload) > MAX_PAGE_BYTES:
                raise ValueError("catalog_response_too_large")
            decoded = json.loads(payload.decode("utf-8"))
            return (decoded, response_headers) if return_headers else decoded
        except urllib.error.HTTPError as exc:
            if exc.code not in {429, 500, 502, 503, 504} or attempt == 4:
                raise
            retry_after = exc.headers.get("Retry-After", "")
            delay = float(retry_after) if retry_after.isdigit() else min(2 ** attempt, 20)
            time.sleep(delay)
        except urllib.error.URLError:
            if attempt == 4:
                raise
            time.sleep(min(2 ** attempt, 20))
    raise RuntimeError("catalog_request_retries_exhausted")

def _next_link(link_header: str | None) -> str | None:
    if not link_header:
        return None
    for entry in link_header.split(","):
        if 'rel="next"' not in entry and "rel=next" not in entry:
            continue
        match = re.search(r"<([^>]+)>", entry)
        if match:
            candidate = urllib.parse.urlparse(match.group(1))
            if candidate.scheme == "https" and candidate.hostname == "huggingface.co" and candidate.path == "/api/models" and candidate.port in (None, 443) and not candidate.username and not candidate.password and not candidate.fragment:
                return match.group(1)
            raise ValueError("huggingface_next_page_rejected")
    return None


def classify_huggingface(item: dict[str, Any]) -> tuple[str, list[str], list[str]]:
    task = str(item.get("pipeline_tag") or "").lower()
    raw_tags = item.get("tags") if isinstance(item.get("tags"), list) else []
    tags = [str(tag).lower() for tag in raw_tags if isinstance(tag, str)]
    combined = set(tags + ([task] if task else []))
    if task in CATEGORY_MAP:
        category, modalities = CATEGORY_MAP[task]
    elif any(tag in combined for tag in ("image-text-to-text", "visual-question-answering", "vision-language")):
        category, modalities = "multimodal", ["text", "image"]
    elif any(tag in combined for tag in ("text-to-video", "image-to-video", "video-generation")):
        category, modalities = "video-generation", ["text", "video"]
    elif any(tag in combined for tag in ("text-to-speech", "tts")):
        category, modalities = "text-to-speech", ["text", "audio"]
    elif any(tag in combined for tag in ("automatic-speech-recognition", "asr")):
        category, modalities = "automatic-speech-recognition", ["audio", "text"]
    elif task:
        category, modalities = "other", ["unknown"]
    else:
        category, modalities = "other", ["unknown"]
    return category, modalities, ([task] if task else tags[:40])



_ENCODER_MODEL_TYPES = frozenset({"bert", "roberta", "xlm-roberta", "distilbert"})
_DECODER_MODEL_TYPES = frozenset({"llama", "mistral", "mixtral", "qwen2", "qwen3", "qwen3_moe", "gemma", "gemma2", "phi", "phi3", "deepseek_v2", "deepseek_v3"})
_DTYPE_BYTES = {
    "F64": 8, "FLOAT64": 8, "FP64": 8, "DOUBLE": 8,
    "F32": 4, "FLOAT32": 4, "FP32": 4,
    "F16": 2, "FLOAT16": 2, "FP16": 2,
    "BF16": 2, "BFLOAT16": 2,
    "F8": 1, "F8_E4M3": 1, "F8_E5M2": 1, "FP8": 1,
    "I8": 1, "INT8": 1, "U8": 1, "UINT8": 1,
    "I16": 2, "INT16": 2, "U16": 2, "UINT16": 2,
    "I32": 4, "INT32": 4, "U32": 4, "UINT32": 4,
    "I64": 8, "INT64": 8, "U64": 8, "UINT64": 8,
}


def _positive_parameter_count(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        count = int(value)
        return count if 0 < count <= 2_000_000_000_000 else None
    if not isinstance(value, str):
        return None
    raw = value.strip().replace(",", "")
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([KMBT]?)", raw, re.IGNORECASE)
    if not match:
        return None
    multiplier = {"": 1, "K": 1_000, "M": 1_000_000,
                  "B": 1_000_000_000, "T": 1_000_000_000_000}[match.group(2).upper()]
    count = int(float(match.group(1)) * multiplier)
    return count if 0 < count <= 2_000_000_000_000 else None


def _safetensors_parameter_stats(info: Any) -> tuple[int | None, dict[str, int]]:
    """Read Hub SafetensorsRepoMetadata.parameter_count without downloading weights."""
    if not isinstance(info, dict):
        return None, {}
    counts = info.get("parameters")
    if not isinstance(counts, dict):
        counts = info.get("parameter_count")
    normalized: dict[str, int] = {}
    if isinstance(counts, dict):
        for dtype, value in counts.items():
            count = _positive_parameter_count(value)
            dtype_name = str(dtype).upper().replace(" ", "")
            if count and dtype_name in _DTYPE_BYTES:
                normalized[dtype_name] = count
    if normalized:
        return sum(normalized.values()), normalized
    total = _positive_parameter_count(info.get("total"))
    return total, {}


def _encoder_config_parameter_count(config: Any) -> int | None:
    """Approximate BERT/RoBERTa encoder parameters from public architecture dimensions."""
    if not isinstance(config, dict):
        return None
    model_type = str(config.get("model_type") or "").casefold()
    if model_type not in _ENCODER_MODEL_TYPES:
        return None
    try:
        hidden = int(config.get("hidden_size") or 0)
        layers = int(config.get("num_hidden_layers") or 0)
        intermediate = int(config.get("intermediate_size") or 0)
        vocab = int(config.get("vocab_size") or 0)
        positions = int(config.get("max_position_embeddings") or 0)
        token_types = int(config.get("type_vocab_size") or 0)
    except (TypeError, ValueError):
        return None
    if not (64 <= hidden <= 16384 and 1 <= layers <= 256
            and hidden <= intermediate <= hidden * 16 and 100 <= vocab <= 5_000_000
            and 0 <= positions <= 2_000_000 and 0 <= token_types <= 100):
        return None

    # Each encoder block has Q/K/V/output projections plus the two feed-forward
    # projections. Biases and layer-normalization tensors are included explicitly.
    embeddings = vocab * hidden + positions * hidden + token_types * hidden + 2 * hidden
    attention = 4 * hidden * hidden + 4 * hidden
    feed_forward = 2 * hidden * intermediate + intermediate + hidden
    layer_norms = 4 * hidden
    per_layer = attention + feed_forward + layer_norms
    architecture_names = config.get("architectures") or []
    architecture_names = architecture_names if isinstance(architecture_names, list) else []
    architecture_text = " ".join(str(name) for name in architecture_names).casefold()
    extra_head = 0
    if "maskedlm" in architecture_text:
        # The encoder MLM transform is separate; the decoder normally ties to embeddings.
        extra_head = hidden * hidden + 3 * hidden
    elif model_type in {"bert", "roberta", "xlm-roberta"} and "model" in architecture_text:
        extra_head = hidden * hidden + hidden
    count = int(embeddings + layers * per_layer + extra_head)
    return count if 0 < count <= 2_000_000_000_000 else None


def _decoder_config_parameter_count(config: Any) -> int | None:
    """Approximate dense decoder and MoE parameter counts from common public config fields."""
    if not isinstance(config, dict):
        return None
    model_type = str(config.get("model_type") or "").casefold()
    if model_type not in _DECODER_MODEL_TYPES:
        return None
    try:
        hidden = int(config.get("hidden_size") or config.get("d_model") or 0)
        layers = int(config.get("num_hidden_layers") or config.get("n_layer") or 0)
        intermediate = int(config.get("intermediate_size") or config.get("ffn_dim") or 0)
        vocab = int(config.get("vocab_size") or 0)
        heads = int(config.get("num_attention_heads") or config.get("n_head") or 0)
        kv_heads = int(config.get("num_key_value_heads") or config.get("num_kv_heads") or heads)
        experts = int(config.get("num_local_experts") or config.get("num_experts") or 1)
    except (TypeError, ValueError):
        return None
    if not (128 <= hidden <= 32768 and 1 <= layers <= 512
            and hidden <= intermediate <= hidden * 32 and 100 <= vocab <= 10_000_000
            and 1 <= heads <= 512 and 1 <= kv_heads <= heads
            and hidden % heads == 0):
        return None
    if not 1 <= experts <= 256:
        return None
    head_dim = int(config.get("head_dim") or (hidden // heads))
    if not 1 <= head_dim <= 1024:
        return None
    # Query and output projections are hidden×hidden; key/value projections
    # use the potentially smaller grouped-query dimension.
    attention = 2 * hidden * hidden + 2 * hidden * kv_heads * head_dim
    gated = model_type in {"llama", "mistral", "mixtral", "qwen2", "qwen3", "qwen3_moe",
                           "gemma", "gemma2", "deepseek_v2", "deepseek_v3"}
    feed_forward = (3 if gated else 2) * hidden * intermediate * experts
    norms_and_biases = 4 * hidden
    embeddings = vocab * hidden
    output_head = 0 if config.get("tie_word_embeddings") is True else vocab * hidden
    total = embeddings + output_head + layers * (attention + feed_forward + norms_and_biases) + hidden
    return int(total) if 0 < total <= 2_000_000_000_000 else None


def _config_dtype_bytes(config: Any) -> float | None:
    if not isinstance(config, dict):
        return None
    raw = str(config.get("torch_dtype") or "").casefold().replace("torch.", "")
    return {
        "float64": 8.0, "fp64": 8.0, "float32": 4.0, "fp32": 4.0,
        "float16": 2.0, "fp16": 2.0, "bfloat16": 2.0, "bf16": 2.0,
        "float8": 1.0, "fp8": 1.0, "int8": 1.0, "uint8": 1.0,
    }.get(raw)


def _estimate_hardware_requirements(record: dict[str, Any]) -> dict[str, Any]:
    """Estimate a memory envelope from verified parameter metadata or a supported config shape."""
    metadata = record.get("metadata") if isinstance(record.get("metadata"), dict) else {}
    config = record.get("config") if isinstance(record.get("config"), dict) else metadata.get("model_config", {})
    raw = record.get("parameter_count")
    params = _positive_parameter_count(raw)
    parameter_source = str(metadata.get("parameter_count_source") or "parameter_count")
    dtype_counts = metadata.get("parameter_dtype_counts") if isinstance(metadata.get("parameter_dtype_counts"), dict) else {}
    if not params:
        params = _encoder_config_parameter_count(config) or _decoder_config_parameter_count(config)
        if params:
            parameter_source = "transformer_config_formula"
    if not params:
        return {}

    formats = {str(value).casefold() for value in (record.get("formats") or [])}
    if "gguf" in formats:
        bytes_per_parameter = 0.75
        dtype_method = "GGUF weights; quantization level unavailable, using a conservative 0.75-byte average"
    elif dtype_counts:
        supported_counts = {
            dtype: int(value) for dtype, value in dtype_counts.items()
            if dtype in _DTYPE_BYTES and isinstance(value, int) and value > 0
        }
        total_count = sum(supported_counts.values())
        weighted_bytes = sum(value * _DTYPE_BYTES[dtype] for dtype, value in supported_counts.items())
        if total_count > 0 and weighted_bytes > 0:
            bytes_per_parameter = weighted_bytes / total_count
            dtype_method = "dtype-weighted average from Hugging Face Safetensors parameter metadata"
        else:
            bytes_per_parameter = _config_dtype_bytes(config) or 2.0
            dtype_method = "model config dtype" if _config_dtype_bytes(config) else "FP16 fallback assumption"
    else:
        configured_bytes = _config_dtype_bytes(config)
        bytes_per_parameter = configured_bytes or 2.0
        dtype_method = ("model config dtype" if configured_bytes else
                        "FP16 fallback assumption because tensor dtype was not published")

    weight_gib = params * bytes_per_parameter / (1024 ** 3)
    # Reserve runtime overhead in addition to the resident weights. These are
    # planning estimates, not a guarantee for every batch size or context length.
    ram_gib = max(1.5, weight_gib * 1.35 + 1.0)
    vram_gib = max(0.5, weight_gib * 1.15)
    model_type = str(config.get("model_type") or "").casefold() if isinstance(config, dict) else ""
    cpu_fallback = (
        model_type in _ENCODER_MODEL_TYPES
        or metadata.get("cpu_fallback_estimated") is True
    )
    return {
        "ram_min_gb": round(ram_gib, 2),
        "vram_min_gb": round(vram_gib, 2),
        "cpu_fallback": cpu_fallback,
        "confidence": "estimated",
        "parameter_count": params,
        "calculation_method": (
            f"Estimated from {params:,} parameters ({parameter_source}) at "
            f"{bytes_per_parameter:.2f} bytes/parameter ({dtype_method}); "
            "RAM adds 35% weight overhead plus 1 GiB runtime reserve; "
            "VRAM adds 15% weight overhead with a 0.5 GiB floor. "
            "Batch size, context, backend and concurrent workloads can increase usage."
        ),
    }


def _extract_model_recommendations(markdown: str, evidence_url: str) -> dict[str, Any]:
    """Extract only explicit hardware/runtime statements from a publisher model card."""
    if not isinstance(markdown, str):
        return {}
    text = markdown[:512_000]
    lines = [re.sub(r"\s+", " ", line).strip(" -*#\t") for line in text.splitlines()]
    relevant = []
    values: dict[str, Any] = {"evidence_url": evidence_url}
    patterns = {
        "ram_min_gb": (r"(?:minimum|min(?:imum)?|at least|required)[^\n]{0,40}(?:ram|system memory|memory)[^\n]{0,50}?(\d+(?:\.\d+)?)\s*(?:gb|gib)", "ram"),
        "ram_recommended_gb": (r"(?:recommended|recommendation)[^\n]{0,50}(?:ram|system memory|memory)[^\n]{0,50}?(\d+(?:\.\d+)?)\s*(?:gb|gib)", "ram"),
        "vram_min_gb": (r"(?:minimum|min(?:imum)?|at least|required)[^\n]{0,40}(?:vram|gpu memory|graphics memory)[^\n]{0,50}?(\d+(?:\.\d+)?)\s*(?:gb|gib)", "vram"),
        "vram_recommended_gb": (r"(?:recommended|recommendation)[^\n]{0,50}(?:vram|gpu memory|graphics memory)[^\n]{0,50}?(\d+(?:\.\d+)?)\s*(?:gb|gib)", "vram"),
        "cpu_min_cores": (r"(?:minimum|min(?:imum)?|at least|required)[^\n]{0,50}(?:cpu|processor|cores?|threads?)[^\n]{0,50}?(\d+)\s*(?:cores?|threads?)", "cpu"),
    }
    for line in lines:
        if not line:
            continue
        lowered = line.casefold()
        if any(token in lowered for token in ("ram", "system memory", "vram", "gpu memory", "graphics memory", "cpu", "processor", "requirements", "hardware")):
            if len(relevant) < 12:
                relevant.append(line[:300])
        for key, (pattern, _) in patterns.items():
            match = re.search(pattern, line, re.IGNORECASE)
            if match and key not in values:
                number = float(match.group(1))
                if 0 < number <= 2048:
                    values[key] = number
    if relevant:
        values["notes"] = " | ".join(relevant)
    gpu_match = re.search(r"(?:gpu|graphics card)\s*[:=-]\s*([^.;\n]{2,100})", text, re.IGNORECASE)
    if gpu_match:
        values["gpu_vendor"] = gpu_match.group(1).strip()[:100]
    fallback_match = re.search(r"(?:cpu[- ]only|without (?:a )?gpu|no gpu required)", text, re.IGNORECASE)
    if fallback_match:
        values["cpu_fallback"] = True
    if not any(key not in {"evidence_url", "notes"} for key in values):
        return {}
    return values


def _fetch_huggingface_model_card(repo_id: str, revision: str = "main") -> tuple[str, str] | None:
    """Fetch a bounded README from the canonical Hugging Face raw endpoint."""
    if not isinstance(repo_id, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo_id):
        return None
    if not isinstance(revision, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", revision):
        revision = "main"
    url = f"https://huggingface.co/{repo_id}/raw/{revision}/README.md"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/plain"})
    try:
        with urllib.request.urlopen(request, timeout=2) as response:
            final = urllib.parse.urlparse(response.geturl())
            if (final.scheme != "https" or final.hostname != "huggingface.co"
                    or final.username or final.password or final.port not in (None, 443)
                    or not final.path.startswith(f"/{repo_id}/raw/")):
                return None
            payload = response.read(512_001)
        if len(payload) > 512_000:
            payload = payload[:512_000]
        return payload.decode("utf-8", errors="replace"), url
    except (OSError, urllib.error.URLError, TimeoutError, ValueError):
        return None

def _model_config_summary(config: Any) -> dict[str, Any]:
    if not isinstance(config, dict):
        return {}
    keys = (
        "model_type", "architectures", "hidden_size", "d_model", "intermediate_size", "ffn_dim", "n_layer", "n_head",
        "num_hidden_layers", "num_attention_heads", "num_key_value_heads", "num_kv_heads", "num_local_experts", "num_experts", "head_dim", "tie_word_embeddings",
        "num_kv_heads", "vocab_size", "max_position_embeddings",
        "type_vocab_size", "torch_dtype", "hidden_act", "num_parameters",
    )
    return {key: config[key] for key in keys if key in config}


def _hf_parameter_metadata(item: dict[str, Any], config: dict[str, Any]) -> tuple[int | None, str, dict[str, int]]:
    safetensors_count, dtype_counts = _safetensors_parameter_stats(item.get("safetensors"))
    if safetensors_count:
        return safetensors_count, "huggingface_safetensors_parameter_count", dtype_counts
    configured = _positive_parameter_count(config.get("num_parameters"))
    if configured:
        return configured, "huggingface_model_config_num_parameters", {}
    card = item.get("cardData") if isinstance(item.get("cardData"), dict) else {}
    for key in ("num_parameters", "parameter_count", "parameters"):
        parsed = _positive_parameter_count(card.get(key))
        if parsed:
            return parsed, "huggingface_card_data", {}
    estimated = _encoder_config_parameter_count(config) or _decoder_config_parameter_count(config)
    if estimated:
        return estimated, "transformer_config_formula", {}
    return None, "unknown", {}


def _hf_record(item: dict[str, Any]) -> dict[str, Any] | None:
    repo_id = item.get("id")
    if not isinstance(repo_id, str) or "/" not in repo_id:
        return None
    namespace = repo_id.split("/", 1)[0]
    author = item.get("author")
    repo_key = repo_id.casefold()
    provider_brand = OFFICIAL_PUBLISHERS.get(namespace.casefold()) or OFFICIAL_MODEL_REPOSITORIES.get(repo_key)
    if (not provider_brand or not isinstance(author, str) or not author.strip()
            or author.strip().casefold() != namespace.casefold()):
        return None
    card = item.get("cardData") if isinstance(item.get("cardData"), dict) else {}
    config = item.get("config") if isinstance(item.get("config"), dict) else {}
    parameter_count, parameter_count_source, parameter_dtype_counts = _hf_parameter_metadata(item, config)
    siblings = item.get("siblings") if isinstance(item.get("siblings"), list) else []
    filenames = [x.get("rfilename") for x in siblings if isinstance(x, dict) and isinstance(x.get("rfilename"), str)]
    formats = []
    for suffix, label in (
        (".safetensors", "safetensors"), (".gguf", "GGUF"), (".onnx", "ONNX"),
        (".bin", "PyTorch"), (".pth", "PyTorch"), (".pt", "PyTorch"),
    ):
        if any(name.lower().endswith(suffix) for name in filenames) and label not in formats:
            formats.append(label)
    category, modalities, tasks = classify_huggingface(item)

    is_kokoro_upstream = repo_key == "hexgrad/kokoro-82m"
    kokoro_voice_files: list[str] = []
    kokoro_voice_languages: list[str] = []
    if is_kokoro_upstream:
        if not parameter_count:
            parameter_count = 82_000_000
            parameter_count_source = "verified_upstream_model_name"
        if not config.get("model_type"):
            config = {**config, "model_type": "kokoro", "architectures": ["StyleTTS2", "ISTFTNet"]}
        kokoro_voice_files = [
            name for name in filenames
            if re.fullmatch(r"voices/[a-z]{2}_[a-z0-9]+\.pt", name.casefold())
        ]
        kokoro_voice_languages = sorted({
            _KOKORO_VOICE_LANGUAGE_BY_PREFIX[name.rsplit("/", 1)[-1][:2]]
            for name in kokoro_voice_files
            if name.rsplit("/", 1)[-1][:2] in _KOKORO_VOICE_LANGUAGE_BY_PREFIX
        })
    hardware = {}
    for source_key in ("ram_min_gb", "ram_recommended_gb", "vram_min_gb", "vram_recommended_gb", "gpu_min_vram_gb", "gpu_recommended_vram_gb"):
        value = card.get(source_key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < value <= 2048:
            hardware[source_key] = float(value)
    gpu_vendor = card.get("gpu_vendor")
    if isinstance(gpu_vendor, str) and gpu_vendor.strip():
        hardware["gpu_vendor"] = _clean_text(gpu_vendor, 80)
    if provider_brand == "google" and repo_id.rsplit("/", 1)[-1].casefold().startswith("gemma"):
        provider_brand = "gemma"
    description = _clean_text(card.get("description") or item.get("description"), limit=50000)
    architecture = config.get("model_type")
    if is_kokoro_upstream:
        architecture = "StyleTTS 2 + ISTFTNet"
        runtime_note = (
            "Esta entrada identifica o checkpoint upstream .pth. Para execução local gerenciada em CPU/Vulkan, "
            "use o pacote Kokoro TTS Q8_0 da Loja de mídia, que usa GGUF e kokoro.cpp; são artefatos e runtimes distintos."
        )
        summary = (
            "Kokoro-82M · "
            + str(len(kokoro_voice_files))
            + " pacotes oficiais de voz · "
            + ", ".join(kokoro_voice_languages)
        )
        description = ((description + " ") if description else "") + summary + ". " + runtime_note

    return {
        "source_id": "huggingface", "source_model_id": repo_id,
        "name": repo_id.rsplit("/", 1)[-1], "namespace": namespace,
        "developer": author, "description": description,
        "category": category, "modalities": modalities, "tasks": tasks,
        "parameter_count": str(parameter_count) if parameter_count else None,
        "architecture": architecture, "license": card.get("license"),
        "hardware_requirements": hardware,
        "formats": formats, "official_url": f"https://huggingface.co/{repo_id}",
        "download_url": f"https://huggingface.co/{repo_id}", "model_card_url": f"https://huggingface.co/{repo_id}",
        "created": item.get("createdAt"), "updated": item.get("lastModified"),
        "downloads": item.get("downloads"), "likes": item.get("likes"), "gated": item.get("gated"),
        "files": [{"filename": name, "size_bytes": None, "file_type": Path(name).suffix.lower().lstrip(".") or None,
                   "download_url": "https://huggingface.co/" + repo_id + "/resolve/" + str(item.get("sha") or "main") + "/" + urllib.parse.quote(name, safe="/")}
                  for name in filenames[:500]],
        "variants": [],
        "metadata": {"pipeline_tag": item.get("pipeline_tag"), "library_name": item.get("library_name"),
                     "tags": item.get("tags", [])[:100], "sha": item.get("sha"),
                     "safetensors": item.get("safetensors"), "siblings_count": len(filenames),
                     "model_config": _model_config_summary(config),
                     "parameter_count_source": parameter_count_source,
                     "parameter_dtype_counts": parameter_dtype_counts,
                     "cpu_fallback_estimated": (
                         str(config.get("model_type") or "").casefold() in _ENCODER_MODEL_TYPES
                         or is_kokoro_upstream
                     ),
                     **({
                         "voice_count": len(kokoro_voice_files),
                         "voice_languages": kokoro_voice_languages,
                         "runtime_note": runtime_note,
                     } if is_kokoro_upstream else {}),
                     "official": True, "provider_brand": provider_brand},
    }

def _civitai_record(item: dict[str, Any]) -> dict[str, Any] | None:
    model_id = item.get("id")
    if model_id is None:
        return None
    model_id = str(model_id)
    versions = item.get("modelVersions") if isinstance(item.get("modelVersions"), list) else []
    files: list[dict[str, Any]] = []
    variants: list[dict[str, Any]] = []
    formats: list[str] = []
    for version in versions:
        if not isinstance(version, dict):
            continue
        version_id = str(version.get("id") or "")
        version_files = version.get("files") if isinstance(version.get("files"), list) else []
        first_size = None
        primary_size = None
        version_format = None
        for file in version_files:
            if not isinstance(file, dict):
                continue
            metadata = file.get("metadata") if isinstance(file.get("metadata"), dict) else {}
            fmt = metadata.get("format")
            if fmt and str(fmt) not in formats:
                formats.append(str(fmt))
            if fmt and version_format is None:
                version_format = str(fmt)
            size_kb = file.get("sizeKB")
            size_bytes = int(float(size_kb) * 1024) if isinstance(size_kb, (int, float)) else None
            first_size = first_size or size_bytes
            if file.get("primary") and size_bytes:
                primary_size = size_bytes
            files.append({"filename": file.get("name") or "unknown", "source_variant_id": version_id,
                          "size_bytes": size_bytes, "file_type": fmt, "download_url": file.get("downloadUrl"),
                          "metadata": {"primary": bool(file.get("primary"))}})
        if version_id:
            variants.append({"source_variant_id": version_id, "name": version.get("name"),
                             "base_model": version.get("baseModel"), "size_bytes": primary_size or first_size,
                             "format": version_format, "download_url": version.get("downloadUrl"),
                             "metadata": {"created_at": version.get("createdAt"),
                                          "trained_words": version.get("trainedWords", [])[:100],
                                          "allow_commercial_use": version.get("allowCommercialUse"),
                                          "allow_derivatives": version.get("allowDerivatives"),
                                          "allow_no_credit": version.get("allowNoCredit"),
                                          "allow_different_license": version.get("allowDifferentLicense")}})
    model_type = str(item.get("type") or "Checkpoint")
    category = "image-generation"
    return {
        "source_id": "civitai", "source_model_id": model_id,
        "name": item.get("name") or model_id,
        "namespace": (item.get("creator") or {}).get("username"),
        "developer": (item.get("creator") or {}).get("username"),
        "description": _clean_text(item.get("description")),
        "category": category, "modalities": ["text", "image"],
        "tasks": [model_type], "parameter_count": None, "architecture": None,
        "license": None, "formats": formats,
        "official_url": f"https://civitai.com/models/{model_id}",
        "download_url": None, "model_card_url": f"https://civitai.com/models/{model_id}",
        "created": item.get("createdAt"), "updated": item.get("updatedAt"),
        "downloads": (item.get("stats") or {}).get("downloadCount"),
        "likes": (item.get("stats") or {}).get("thumbsUpCount"), "gated": False,
        "files": files, "variants": variants,
        "metadata": {"model_type": model_type, "nsfw": item.get("nsfw"),
                     "tags": item.get("tags", [])[:100]},
    }

class UniversalModelCatalog:
    def __init__(self, ai_root: str | Path):
        self.ai_root = Path(ai_root).expanduser().resolve()
        self.catalog_dir = self.ai_root / "Catalog"
        self.catalog_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.catalog_dir / "universal-model-catalog.sqlite3"
        # Requests use ThreadingHTTPServer and construct this class independently.
        # Schema DDL and metadata upserts must not race on every HTTP request.
        database_key = str(self.db_path)
        with CATALOG_INIT_LOCK:
            if database_key not in INITIALIZED_DATABASES:
                self._initialize()
                INITIALIZED_DATABASES.add(database_key)

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.db_path, timeout=30, factory=_ClosingSQLiteConnection)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=30000")
        return db

    def _initialize(self) -> None:
        with self.connect() as db:
            db.executescript(SCHEMA)
            file_columns = {row["name"] for row in db.execute("PRAGMA table_info(model_files)")}
            if "source_variant_id" not in file_columns:
                db.execute("ALTER TABLE model_files RENAME TO model_files_legacy")
                db.execute("""CREATE TABLE model_files (
                    file_pk INTEGER PRIMARY KEY AUTOINCREMENT,
                    model_pk INTEGER NOT NULL REFERENCES models(model_pk) ON DELETE CASCADE,
                    filename TEXT NOT NULL,
                    source_variant_id TEXT NOT NULL DEFAULT '',
                    size_bytes INTEGER,
                    file_type TEXT,
                    download_url TEXT,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    UNIQUE(model_pk, source_variant_id, filename)
                )""")
                db.execute("""INSERT INTO model_files(model_pk,filename,source_variant_id,size_bytes,file_type,download_url,metadata_json)
                    SELECT model_pk,filename,'',size_bytes,file_type,download_url,metadata_json FROM model_files_legacy""")
                db.execute("DROP TABLE model_files_legacy")
            requirement_columns = {
                "cpu_min_cores": "REAL",
                "cpu_architectures_json": "TEXT NOT NULL DEFAULT '[]'",
                "gpu_vendor": "TEXT",
                "gpu_min_vram_gb": "REAL",
                "gpu_recommended_vram_gb": "REAL",
                "operating_systems_json": "TEXT NOT NULL DEFAULT '[]'",
                "notes": "TEXT",
            }
            existing_columns = {row["name"] for row in db.execute("PRAGMA table_info(requirements)")}
            for column, definition in requirement_columns.items():
                if column not in existing_columns:
                    db.execute("ALTER TABLE requirements ADD COLUMN " + column + " " + definition)
            db.execute("INSERT INTO catalog_meta(meta_key,meta_value) VALUES('schema_version','3') ON CONFLICT(meta_key) DO UPDATE SET meta_value=excluded.meta_value")
            for source_id, source in SOURCES.items():
                db.execute("""INSERT INTO sources(source_id,name,website_url,api_url,terms_url)
                    VALUES(?,?,?,?,?) ON CONFLICT(source_id) DO UPDATE SET
                    name=excluded.name, website_url=excluded.website_url, api_url=excluded.api_url,
                    terms_url=excluded.terms_url""",
                    (source_id, source["name"], source["url"], source["api"], source["terms"]))
            official_filter_version = db.execute(
                "SELECT meta_value FROM catalog_meta WHERE meta_key='official_filter_version'"
            ).fetchone()
            if not official_filter_version or official_filter_version["meta_value"] != "1":
                # Previous cursors may have traversed community uploads. Restart HF
                # pagination so official publishers earlier in the result set are not skipped.
                db.execute("UPDATE sources SET last_cursor=NULL,scan_complete=0 WHERE source_id='huggingface'")
                db.execute("""INSERT INTO catalog_meta(meta_key,meta_value) VALUES('official_filter_version','1')
                              ON CONFLICT(meta_key) DO UPDATE SET meta_value=excluded.meta_value""")

    def _upsert(self, db: sqlite3.Connection, record: dict[str, Any]) -> str:
        now = utcnow()
        canonical = {k: record.get(k) for k in (
            "name","developer","description","category","modalities","tasks","parameter_count",
            "architecture","license","formats","updated","metadata")}
        digest = hashlib.sha256(_json(canonical).encode("utf-8")).hexdigest()
        existing = db.execute("SELECT model_pk,content_hash FROM models WHERE source_id=? AND source_model_id=?",
                              (record["source_id"], record["source_model_id"])).fetchone()
        fields = (
            record["name"], record.get("namespace"), record.get("developer"), record.get("description"),
            record.get("category") or "other", _json(record.get("modalities") or []),
            _json(record.get("tasks") or []), record.get("parameter_count"), record.get("architecture"),
            record.get("license"), _json(record.get("formats") or []), record.get("official_url"),
            record.get("download_url"), record.get("model_card_url"), record.get("created"),
            record.get("updated"), record.get("downloads"), record.get("likes"),
            None if record.get("gated") is None else int(bool(record.get("gated"))),
            _json(record.get("metadata") or {}), now, digest,
        )
        if existing:
            model_pk = int(existing["model_pk"])
            if existing["content_hash"] != digest:
                db.execute("""UPDATE models SET name=?,namespace=?,developer=?,description=?,category=?,
                    modalities_json=?,tasks_json=?,parameter_count=?,architecture=?,license=?,formats_json=?,
                    official_url=?,download_url=?,model_card_url=?,source_created_at=?,source_updated_at=?,
                    downloads=?,likes=?,gated=?,metadata_json=?,last_seen_at=?,content_hash=?
                    WHERE model_pk=?""", fields + (model_pk,))
                result = "updated"
            else:
                db.execute("UPDATE models SET last_seen_at=? WHERE model_pk=?", (now, model_pk))
                result = "seen"
        else:
            cursor = db.execute("""INSERT INTO models(
                source_id,source_model_id,name,namespace,developer,description,category,modalities_json,tasks_json,
                parameter_count,architecture,license,formats_json,official_url,download_url,model_card_url,
                source_created_at,source_updated_at,downloads,likes,gated,metadata_json,first_seen_at,last_seen_at,content_hash)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (record["source_id"], record["source_model_id"]) + fields[:20] + (now, now, digest))
            model_pk = int(cursor.lastrowid)
            db.execute("""INSERT INTO requirements(model_pk,confidence,updated_at,calculation_method)
                VALUES(?, 'unknown', ?, ?)""",
                (model_pk, now, "No verified variant-specific hardware analysis yet."))
            result = "inserted"
        hardware = record.get("hardware_requirements") or {}
        if hardware:
            db.execute("""UPDATE requirements SET ram_min_gb=COALESCE(?,ram_min_gb),
                ram_recommended_gb=COALESCE(?,ram_recommended_gb), vram_min_gb=COALESCE(?,vram_min_gb),
                vram_recommended_gb=COALESCE(?,vram_recommended_gb), gpu_min_vram_gb=COALESCE(?,gpu_min_vram_gb),
                gpu_recommended_vram_gb=COALESCE(?,gpu_recommended_vram_gb), gpu_vendor=COALESCE(?,gpu_vendor),
                cpu_min_cores=COALESCE(?,cpu_min_cores), notes=COALESCE(?,notes),
                confidence='source_metadata', evidence_url=?, calculation_method=?, updated_at=? WHERE model_pk=? AND variant_pk IS NULL""",
                (hardware.get("ram_min_gb"), hardware.get("ram_recommended_gb"), hardware.get("vram_min_gb"),
                 hardware.get("vram_recommended_gb"), hardware.get("gpu_min_vram_gb"), hardware.get("gpu_recommended_vram_gb"),
                 hardware.get("gpu_vendor"), hardware.get("cpu_min_cores"), hardware.get("notes"),
                 record.get("hardware_evidence_url") or record.get("official_url"), "Explicit hardware fields extracted from official Hugging Face cardData/model card; no inferred values.", now, model_pk))
        estimate = _estimate_hardware_requirements(record)
        if estimate:
            db.execute("""UPDATE requirements SET ram_min_gb=COALESCE(ram_min_gb,?),
                vram_min_gb=COALESCE(vram_min_gb,?), confidence=CASE WHEN confidence='source_metadata' THEN confidence ELSE 'estimated' END,
                evidence_url=COALESCE(evidence_url,?), calculation_method=CASE WHEN confidence='source_metadata' THEN calculation_method ELSE ? END,
                updated_at=? WHERE model_pk=? AND variant_pk IS NULL""",
                (estimate["ram_min_gb"], estimate["vram_min_gb"] or None, record.get("official_url"),
                 estimate["calculation_method"], now, model_pk))
        self._upsert_children(db, model_pk, record)
        return result

    def _upsert_children(self, db: sqlite3.Connection, model_pk: int, record: dict[str, Any]) -> None:
        for variant in record.get("variants", []):
            variant_id = str(variant.get("source_variant_id") or "")
            if not variant_id:
                continue
            db.execute("""INSERT INTO model_variants(model_pk,source_variant_id,name,base_model,quantization,
                format,size_bytes,download_url,metadata_json) VALUES(?,?,?,?,?,?,?,?,?)
                ON CONFLICT(model_pk,source_variant_id) DO UPDATE SET name=excluded.name,
                base_model=excluded.base_model,format=excluded.format,size_bytes=excluded.size_bytes,
                download_url=excluded.download_url,metadata_json=excluded.metadata_json""",
                (model_pk, variant_id, variant.get("name"), variant.get("base_model"),
                 variant.get("quantization"), variant.get("format"), variant.get("size_bytes"),
                 variant.get("download_url"), _json(variant.get("metadata") or {})))
            size_bytes = variant.get("size_bytes")
            if isinstance(size_bytes, (int, float)) and size_bytes > 0:
                variant_row = db.execute(
                    "SELECT variant_pk FROM model_variants WHERE model_pk=? AND source_variant_id=?",
                    (model_pk, variant_id)).fetchone()
                variant_pk = int(variant_row["variant_pk"])
                disk_gb = round(float(size_bytes) / (1024 ** 3), 3)
                existing_req = db.execute(
                    "SELECT requirement_pk FROM requirements WHERE model_pk=? AND variant_pk=?",
                    (model_pk, variant_pk)).fetchone()
                method = "Source-reported variant file size; excludes cache, temporary files and auxiliary components."
                if existing_req:
                    db.execute("UPDATE requirements SET disk_gb=?,confidence='source_metadata',evidence_url=?,calculation_method=?,updated_at=? WHERE requirement_pk=?",
                               (disk_gb, record.get("official_url"), method, utcnow(), existing_req["requirement_pk"]))
                else:
                    db.execute("INSERT INTO requirements(model_pk,variant_pk,disk_gb,confidence,evidence_url,calculation_method,updated_at) VALUES(?,?,?,'source_metadata',?,?,?)",
                               (model_pk, variant_pk, disk_gb, record.get("official_url"), method, utcnow()))

        for file in record.get("files", []):
            filename = file.get("filename")
            if not isinstance(filename, str) or not filename:
                continue
            source_variant_id = str(file.get("source_variant_id") or "")
            values = (file.get("size_bytes"), file.get("file_type"), file.get("download_url"),
                      _json(file.get("metadata") or {}))
            existing_file = db.execute(
                "SELECT file_pk FROM model_files WHERE model_pk=? AND source_variant_id=? AND filename=?",
                (model_pk, source_variant_id, filename)).fetchone()
            if existing_file:
                db.execute("""UPDATE model_files SET size_bytes=?,file_type=?,download_url=?,metadata_json=?
                    WHERE file_pk=?""", values + (existing_file["file_pk"],))
            else:
                db.execute("""INSERT INTO model_files(model_pk,filename,source_variant_id,size_bytes,file_type,download_url,metadata_json)
                    VALUES(?,?,?,?,?,?,?)""", (model_pk, filename, source_variant_id) + values)

    def _scan_huggingface(self, run_id: str, max_records: int = 0) -> dict[str, int]:
        seen = inserted = updated = errors = 0
        with self.connect() as db:
            source = db.execute("SELECT last_cursor,scan_complete FROM sources WHERE source_id='huggingface'").fetchone()
            next_url = source["last_cursor"] if source and not source["scan_complete"] else None
            db.execute("UPDATE sources SET scan_complete=0 WHERE source_id='huggingface'")
        while True:
            if next_url:
                parsed = urllib.parse.urlparse(str(next_url))
                if parsed.scheme != "https" or parsed.hostname != "huggingface.co" or parsed.path != "/api/models" or parsed.port not in (None, 443) or parsed.username or parsed.password or parsed.fragment:
                    errors += 1
                    next_url = None
                    break
                page_limit = min(PAGE_SIZE, max_records - seen) if max_records else PAGE_SIZE
                parsed_cursor = urllib.parse.urlparse(str(next_url))
                cursor_query = urllib.parse.parse_qs(parsed_cursor.query)
                cursor_query["limit"] = [str(page_limit)]
                cursor_query["full"] = ["true"]
                cursor_query["cardData"] = ["true"]
                cursor_query["fetch_config"] = ["true"]
                url = urllib.parse.urlunparse(parsed_cursor._replace(query=urllib.parse.urlencode(cursor_query, doseq=True)))
            else:
                page_limit = min(PAGE_SIZE, max_records - seen) if max_records else PAGE_SIZE
                query = urllib.parse.urlencode({"limit": page_limit, "full": "true", "cardData": "true",
                                                "fetch_config": "true", "sort": "downloads", "direction": "-1"})
                url = SOURCES["huggingface"]["api"] + "?" + query
            try:
                payload, headers = _request_json(url, return_headers=True)
                if not isinstance(payload, list):
                    raise ValueError("invalid_huggingface_response")
                if not payload:
                    next_url = None
                    break
                page_inserted = page_updated = 0
                with self.connect() as db:
                    for item in payload:
                        if not isinstance(item, dict):
                            continue
                        record = _hf_record(item)
                        if not record:
                            continue
                        card_result = _fetch_huggingface_model_card(record["source_model_id"], str(item.get("sha") or "main"))
                        if card_result:
                            card_text, card_url = card_result
                            recommendations = _extract_model_recommendations(card_text, card_url)
                            if recommendations:
                                # Explicit cardData values take precedence over parsed README text.
                                recommendations.update(record.get("hardware_requirements") or {})
                                record["metadata"]["model_recommendations"] = recommendations
                                record["hardware_requirements"] = {
                                    key: recommendations[key] for key in (
                                        "ram_min_gb", "ram_recommended_gb", "vram_min_gb",
                                        "vram_recommended_gb", "gpu_min_vram_gb",
                                        "gpu_recommended_vram_gb", "cpu_min_cores", "gpu_vendor", "notes"
                                    ) if key in recommendations
                                }
                                record["hardware_evidence_url"] = card_url
                        result = self._upsert(db, record)
                        seen += 1
                        page_inserted += result == "inserted"
                        page_updated += result == "updated"
                        if SCAN_STATE.get("running"):
                            SCAN_STATE["progress"] = {
                                "records_seen": seen,
                                "records_inserted": inserted + page_inserted,
                                "records_updated": updated + page_updated,
                                "errors": errors,
                                "source_id": "huggingface",
                            }
                    inserted += page_inserted
                    updated += page_updated
                    next_url = _next_link(headers.get("Link") or headers.get("link"))
                    db.execute("UPDATE sources SET last_cursor=?,last_scan_at=? WHERE source_id='huggingface'",
                               (next_url, utcnow()))
                    db.execute("""UPDATE ingestion_runs SET records_seen=?,records_inserted=?,records_updated=?,cursor=?
                                  WHERE run_id=?""", (seen, inserted, updated, next_url, run_id))
                if max_records and seen >= max_records:
                    return {"seen": seen, "inserted": inserted, "updated": updated, "errors": errors}
                if not next_url:
                    break
                time.sleep(0.15)
            except Exception as exc:
                errors += 1
                with self.connect() as db:
                    db.execute("UPDATE ingestion_runs SET message=? WHERE run_id=?", (type(exc).__name__, run_id))
                break
        with self.connect() as db:
            db.execute("UPDATE sources SET scan_complete=?,last_cursor=?,last_scan_at=? WHERE source_id='huggingface'",
                       (int(errors == 0 and not next_url), next_url, utcnow()))
        return {"seen": seen, "inserted": inserted, "updated": updated, "errors": errors}

    def _scan_civitai(self, run_id: str, max_records: int = 0) -> dict[str, int]:
        seen = inserted = updated = errors = 0
        with self.connect() as db:
            source = db.execute("SELECT last_cursor,scan_complete FROM sources WHERE source_id='civitai'").fetchone()
            cursor = source["last_cursor"] if source and not source["scan_complete"] else None
            db.execute("UPDATE sources SET scan_complete=0 WHERE source_id='civitai'")
        while True:
            page_limit = min(PAGE_SIZE, max_records - seen) if max_records else PAGE_SIZE
            params = {"limit": page_limit, "sort": "Highest Rated"}
            if cursor and str(cursor).startswith("https://"):
                next_page = urllib.parse.urlparse(str(cursor))
                if next_page.scheme != "https" or next_page.hostname != "civitai.com" or next_page.path != "/api/v1/models" or next_page.port not in (None, 443) or next_page.username or next_page.password or next_page.fragment:
                    errors += 1
                    cursor = None
                    break
                page_limit = min(PAGE_SIZE, max_records - seen) if max_records else PAGE_SIZE
                parsed_cursor = urllib.parse.urlparse(str(cursor))
                cursor_query = urllib.parse.parse_qs(parsed_cursor.query)
                cursor_query["limit"] = [str(page_limit)]
                url = urllib.parse.urlunparse(parsed_cursor._replace(query=urllib.parse.urlencode(cursor_query, doseq=True)))
            else:
                if cursor:
                    params["cursor"] = cursor
                url = SOURCES["civitai"]["api"] + "?" + urllib.parse.urlencode(params)
            try:
                payload = _request_json(url)
                if not isinstance(payload, dict):
                    raise ValueError("invalid_civitai_response")
                items = payload.get("items")
                if not isinstance(items, list):
                    raise ValueError("invalid_civitai_response")
                if not items:
                    cursor = None
                    break
                page_inserted = page_updated = 0
                with self.connect() as db:
                    for item in items:
                        if not isinstance(item, dict):
                            continue
                        record = _civitai_record(item)
                        if not record:
                            continue
                        result = self._upsert(db, record)
                        seen += 1
                        page_inserted += result == "inserted"
                        page_updated += result == "updated"
                    inserted += page_inserted
                    updated += page_updated
                    metadata = payload.get("metadata")
                    if not isinstance(metadata, dict):
                        metadata = {}
                    cursor = metadata.get("nextCursor") or metadata.get("nextPage")
                    db.execute("UPDATE sources SET last_cursor=?,last_scan_at=? WHERE source_id='civitai'",
                               (cursor, utcnow()))
                    db.execute("""UPDATE ingestion_runs SET records_seen=?,records_inserted=?,records_updated=?,cursor=?
                                  WHERE run_id=?""", (seen, inserted, updated, cursor, run_id))
                if max_records and seen >= max_records:
                    return {"seen": seen, "inserted": inserted, "updated": updated, "errors": errors}
                if not cursor:
                    break
                time.sleep(0.25)
            except Exception as exc:
                errors += 1
                with self.connect() as db:
                    db.execute("UPDATE ingestion_runs SET message=? WHERE run_id=?", (type(exc).__name__, run_id))
                break
        with self.connect() as db:
            db.execute("UPDATE sources SET scan_complete=?,last_cursor=?,last_scan_at=? WHERE source_id='civitai'",
                       (int(errors == 0), cursor, utcnow()))
        return {"seen": seen, "inserted": inserted, "updated": updated, "errors": errors}

    def scan(self, sources: list[str] | None = None, max_records: int = 0) -> dict[str, Any]:
        selected = _select_official_sources(sources)
        if isinstance(max_records, bool) or not isinstance(max_records, int) or max_records < 0 or max_records > 1000000:
            raise ValueError("invalid_catalog_limit")
        # A refresh replaces the model catalog; schema, source registry and run history remain.
        # Foreign-key cascades consistently remove files, variants and hardware assessments.
        with self.connect() as db:
            db.execute("DELETE FROM models")
            db.execute("UPDATE sources SET last_cursor=NULL, scan_complete=0")
        totals = {"seen": 0, "inserted": 0, "updated": 0, "errors": 0, "sources": {}}
        for index, source in enumerate(selected):
            remaining = max_records - totals["seen"] if max_records else 0
            if max_records and remaining <= 0:
                break
            # Divide a user limit across selected sources so neither source is starved.
            source_budget = ((remaining + (len(selected) - index) - 1) // (len(selected) - index)) if max_records else 0
            run_id = uuid.uuid4().hex
            with self.connect() as db:
                db.execute("""INSERT INTO ingestion_runs(run_id,source_id,started_at,status)
                    VALUES(?,?,?,'running')""", (run_id, source, utcnow()))
            if source == "huggingface":
                result = self._scan_huggingface(run_id, source_budget)
            else:
                result = self._scan_civitai(run_id, source_budget)
            status = "partial" if result["errors"] else ("limited" if source_budget and result["seen"] >= source_budget else "completed")
            with self.connect() as db:
                db.execute("""UPDATE ingestion_runs SET finished_at=?,status=?,records_seen=?,records_inserted=?,
                    records_updated=?,errors=? WHERE run_id=?""",
                    (utcnow(), status, result["seen"], result["inserted"], result["updated"], result["errors"], run_id))
            totals["sources"][source] = {"run_id": run_id, "status": status, **result}
            for key in ("seen", "inserted", "updated", "errors"):
                totals[key] += result[key]
        totals["status"] = "partial" if totals["errors"] else ("limited" if max_records and totals["seen"] >= max_records else "completed")
        return totals

    def start_scan(self, sources: list[str] | None = None, max_records: int = 0) -> dict[str, Any]:
        global SCAN_THREAD
        selected = _select_official_sources(sources)
        if isinstance(max_records, bool) or not isinstance(max_records, int) or max_records < 0 or max_records > 1000000:
            raise ValueError("invalid_catalog_limit")
        with SCAN_LOCK:
            if SCAN_STATE.get("running"):
                return {"already_running": True, "job_id": SCAN_STATE.get("job_id"), "status": SCAN_STATE.get("status")}
            job_id = uuid.uuid4().hex
            SCAN_STATE.update({"running": True, "job_id": job_id, "status": "queued", "started_at": utcnow(),
                               "result": None, "error": None,
                               "progress": {"records_seen": 0, "records_inserted": 0, "records_updated": 0, "errors": 0}})
            with self.connect() as db:
                db.execute("""INSERT INTO scan_jobs(job_id,started_at,status,sources_json,max_records)
                    VALUES(?,?,'queued',?,?)""", (job_id, utcnow(), _json(selected), max_records))
            SCAN_THREAD = threading.Thread(target=self._scan_worker, args=(job_id, selected, max_records),
                                           name="ialocal-catalog-scan", daemon=True)
            SCAN_THREAD.start()
            return {"job_id": job_id, "status": "queued", "sources": selected}

    def _scan_worker(self, job_id: str, sources: list[str], max_records: int) -> None:
        SCAN_STATE["status"] = "running"
        with self.connect() as db:
            db.execute("UPDATE scan_jobs SET status='running' WHERE job_id=?", (job_id,))
        try:
            result = self.scan(sources, max_records)
            status = result.get("status", "partial" if result["errors"] else "completed")
            with self.connect() as db:
                db.execute("UPDATE scan_jobs SET finished_at=?,status=?,progress_json=? WHERE job_id=?",
                           (utcnow(), status, _json(result), job_id))
            SCAN_STATE.update({"running": False, "status": status, "result": result, "finished_at": utcnow()})
        except Exception as exc:
            with self.connect() as db:
                db.execute("UPDATE scan_jobs SET finished_at=?,status='failed',error=? WHERE job_id=?",
                           (utcnow(), type(exc).__name__, job_id))
            SCAN_STATE.update({"running": False, "status": "failed", "error": type(exc).__name__})

    def status(self) -> dict[str, Any]:
        with self.connect() as db:
            sources = [dict(row) for row in db.execute("SELECT source_id,name,last_scan_at,last_cursor,scan_complete FROM sources WHERE source_id IN ('huggingface') ORDER BY source_id")]
            official_filter = "json_extract(metadata_json, '$.official') = 1"
            counts = db.execute("SELECT COUNT(*) AS models, COUNT(DISTINCT category) AS categories FROM models WHERE " + official_filter).fetchone()
            by_category = {row["category"]: row["count"] for row in db.execute(
                "SELECT category,COUNT(*) AS count FROM models WHERE " + official_filter + " GROUP BY category ORDER BY category")}
            recent_runs = [dict(row) for row in db.execute(
                "SELECT run_id,source_id,started_at,finished_at,status,records_seen,records_inserted,records_updated,errors FROM ingestion_runs ORDER BY started_at DESC LIMIT 10")]
            latest_job = db.execute("SELECT * FROM scan_jobs ORDER BY started_at DESC LIMIT 1").fetchone()
        job = dict(latest_job) if latest_job else None
        if job and job["status"] in {"queued", "running"} and not (
            SCAN_STATE.get("running") and SCAN_STATE.get("job_id") == job["job_id"]
        ):
            interrupted_at = utcnow()
            with self.connect() as db:
                db.execute("UPDATE scan_jobs SET status='interrupted',finished_at=?,error='process_restarted' WHERE job_id=?",
                           (interrupted_at, job["job_id"]))
            job["status"] = "interrupted"
            job["finished_at"] = interrupted_at
            job["error"] = "process_restarted"
        if job:
            job["sources"] = json.loads(job.pop("sources_json"))
            stored_progress = json.loads(job.pop("progress_json"))
            live_progress = SCAN_STATE.get("progress") if (
                job["status"] in {"queued", "running"}
                and SCAN_STATE.get("running") and SCAN_STATE.get("job_id") == job["job_id"]
            ) else None
            job["progress"] = {**stored_progress, **(live_progress or {})}
        return {"database": str(self.db_path), "models": counts["models"], "categories": counts["categories"],
                "by_category": by_category, "sources": sources, "recent_runs": recent_runs,
                "active_job": job if job and job["status"] in {"queued", "running"} else None,
                "last_job": job}

    def list_models(self, query: str = "", category: str = "", limit: int = 50, offset: int = 0) -> dict[str, Any]:
        if not isinstance(limit, int) or not 1 <= limit <= 200 or not isinstance(offset, int) or offset < 0:
            raise ValueError("invalid_catalog_pagination")
        clauses, params = ["json_extract(m.metadata_json, '$.official') = 1"], []
        if category:
            clauses.append("m.category=?"); params.append(category)
        if query:
            clauses.append("(m.name LIKE ? OR m.developer LIKE ? OR m.description LIKE ? OR m.source_model_id LIKE ?)")
            like = "%" + query[:120] + "%"
            params.extend([like] * 4)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self.connect() as db:
            total = db.execute("SELECT COUNT(*) FROM models m" + where, params).fetchone()[0]
            rows = db.execute("""SELECT m.source_id,m.source_model_id,m.name,m.namespace,m.developer,m.description,m.category,
                m.modalities_json,m.tasks_json,m.parameter_count,m.architecture,m.license,m.formats_json,m.official_url,
                m.download_url,m.source_updated_at,m.downloads,m.likes,m.gated,m.metadata_json,s.name AS source_name,
                (SELECT MAX(r.disk_gb) FROM requirements r WHERE r.model_pk=m.model_pk) AS disk_gb,
                (SELECT r.ram_min_gb FROM requirements r WHERE r.model_pk=m.model_pk AND r.ram_min_gb IS NOT NULL ORDER BY r.requirement_pk DESC LIMIT 1) AS ram_min_gb,
                (SELECT r.vram_min_gb FROM requirements r WHERE r.model_pk=m.model_pk AND r.vram_min_gb IS NOT NULL ORDER BY r.requirement_pk DESC LIMIT 1) AS vram_min_gb,
                (SELECT r.gpu_min_vram_gb FROM requirements r WHERE r.model_pk=m.model_pk AND r.gpu_min_vram_gb IS NOT NULL ORDER BY r.requirement_pk DESC LIMIT 1) AS gpu_min_vram_gb,
                (SELECT r.gpu_recommended_vram_gb FROM requirements r WHERE r.model_pk=m.model_pk AND r.gpu_recommended_vram_gb IS NOT NULL ORDER BY r.requirement_pk DESC LIMIT 1) AS gpu_recommended_vram_gb,
                (SELECT r.confidence FROM requirements r WHERE r.model_pk=m.model_pk AND r.variant_pk IS NULL ORDER BY r.requirement_pk DESC LIMIT 1) AS requirement_confidence,
                (SELECT r.ram_recommended_gb FROM requirements r WHERE r.model_pk=m.model_pk AND r.variant_pk IS NULL ORDER BY r.requirement_pk DESC LIMIT 1) AS ram_recommended_gb,
                (SELECT r.vram_recommended_gb FROM requirements r WHERE r.model_pk=m.model_pk AND r.variant_pk IS NULL ORDER BY r.requirement_pk DESC LIMIT 1) AS vram_recommended_gb,
                (SELECT r.cpu_min_cores FROM requirements r WHERE r.model_pk=m.model_pk AND r.variant_pk IS NULL ORDER BY r.requirement_pk DESC LIMIT 1) AS cpu_min_cores,
                (SELECT r.gpu_vendor FROM requirements r WHERE r.model_pk=m.model_pk AND r.variant_pk IS NULL ORDER BY r.requirement_pk DESC LIMIT 1) AS gpu_vendor,
                (SELECT r.notes FROM requirements r WHERE r.model_pk=m.model_pk AND r.variant_pk IS NULL ORDER BY r.requirement_pk DESC LIMIT 1) AS requirement_notes,
                (SELECT r.evidence_url FROM requirements r WHERE r.model_pk=m.model_pk AND r.variant_pk IS NULL ORDER BY r.requirement_pk DESC LIMIT 1) AS requirement_evidence_url,
                (SELECT r.calculation_method FROM requirements r WHERE r.model_pk=m.model_pk AND r.variant_pk IS NULL ORDER BY r.requirement_pk DESC LIMIT 1) AS requirement_calculation_method,
                (SELECT COUNT(*) FROM model_variants v WHERE v.model_pk=m.model_pk) AS variants_count,
                (SELECT f.download_url FROM model_files f WHERE f.model_pk=m.model_pk AND f.download_url LIKE 'https://huggingface.co/%/resolve/%'
                    AND (lower(f.filename) LIKE '%.gguf' OR lower(f.filename) LIKE '%.safetensors' OR lower(f.filename) LIKE '%.onnx' OR lower(f.filename) LIKE '%.bin' OR lower(f.filename) LIKE '%.pth' OR lower(f.filename) LIKE '%.pt')
                    AND lower(f.filename) NOT LIKE '%index.json' ORDER BY CASE WHEN lower(f.filename) LIKE '%.gguf' THEN 0 WHEN lower(f.filename) LIKE '%.safetensors' THEN 1 WHEN lower(f.filename) LIKE '%.onnx' THEN 2 WHEN lower(f.filename) LIKE '%.bin' THEN 3 WHEN lower(f.filename) LIKE '%.pth' THEN 4 ELSE 5 END, COALESCE(f.size_bytes,0) DESC LIMIT 1) AS direct_download_url,
                (SELECT f.filename FROM model_files f WHERE f.model_pk=m.model_pk AND f.download_url LIKE 'https://huggingface.co/%/resolve/%'
                    AND (lower(f.filename) LIKE '%.gguf' OR lower(f.filename) LIKE '%.safetensors' OR lower(f.filename) LIKE '%.onnx' OR lower(f.filename) LIKE '%.bin' OR lower(f.filename) LIKE '%.pth' OR lower(f.filename) LIKE '%.pt')
                    AND lower(f.filename) NOT LIKE '%index.json' ORDER BY CASE WHEN lower(f.filename) LIKE '%.gguf' THEN 0 WHEN lower(f.filename) LIKE '%.safetensors' THEN 1 WHEN lower(f.filename) LIKE '%.onnx' THEN 2 WHEN lower(f.filename) LIKE '%.bin' THEN 3 WHEN lower(f.filename) LIKE '%.pth' THEN 4 ELSE 5 END, COALESCE(f.size_bytes,0) DESC LIMIT 1) AS direct_download_filename
                FROM models m JOIN sources s ON s.source_id=m.source_id""" + where +
                " ORDER BY CASE WHEN EXISTS(SELECT 1 FROM requirements hr WHERE hr.model_pk=m.model_pk AND hr.ram_min_gb IS NOT NULL AND (hr.vram_min_gb IS NOT NULL OR hr.gpu_min_vram_gb IS NOT NULL)) THEN 0 WHEN EXISTS(SELECT 1 FROM requirements hr WHERE hr.model_pk=m.model_pk AND (hr.ram_min_gb IS NOT NULL OR hr.vram_min_gb IS NOT NULL OR hr.gpu_min_vram_gb IS NOT NULL)) THEN 1 ELSE 2 END, m.downloads DESC, m.name COLLATE NOCASE LIMIT ? OFFSET ?", params + [limit, offset]).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            for key in ("modalities_json", "tasks_json", "formats_json"):
                item[key[:-5]] = json.loads(item.pop(key))
            metadata = json.loads(item.pop("metadata_json") or "{}")
            item["official"] = bool(metadata.get("official"))
            item["provider_brand"] = metadata.get("provider_brand")
            item["voice_count"] = metadata.get("voice_count")
            item["voice_languages"] = metadata.get("voice_languages") or []
            item["runtime_note"] = metadata.get("runtime_note")
            item["recommendations"] = metadata.get("model_recommendations") or {}
            item["requirements"] = dict(item["recommendations"])
            if "cpu_fallback" not in item["requirements"] and metadata.get("cpu_fallback_estimated"):
                item["requirements"]["cpu_fallback"] = True
            if item.get("requirement_confidence") == "estimated":
                item["requirements"].setdefault("backend_unverified", True)
            items.append(item)
        return {"total": total, "limit": limit, "offset": offset, "items": items}

    def scan_job(self, job_id: str) -> dict[str, Any]:
        if not re.fullmatch(r"[a-f0-9]{32}", job_id or ""):
            raise ValueError("invalid_catalog_job_id")
        with self.connect() as db:
            row = db.execute("SELECT * FROM scan_jobs WHERE job_id=?", (job_id,)).fetchone()
        if not row:
            raise FileNotFoundError("catalog_job_not_found")
        result = dict(row)
        result["sources"] = json.loads(result.pop("sources_json"))
        result["progress"] = json.loads(result.pop("progress_json"))
        return result

def _main() -> int:
    parser = argparse.ArgumentParser(description="IAlocal Universal Model Catalog")
    parser.add_argument("--root", default=os.environ.get("IALOCAL_AI_ROOT", str(Path.home()/".local/share/ialocal/AI")))
    parser.add_argument("--scan", action="store_true")
    parser.add_argument("--sources", default=",".join(OFFICIAL_SOURCES))
    parser.add_argument("--max-records", type=int, default=0)
    args = parser.parse_args()
    catalog = UniversalModelCatalog(args.root)
    if args.scan:
        print(json.dumps(catalog.scan([x.strip() for x in args.sources.split(",") if x.strip()], args.max_records),
                         ensure_ascii=False, indent=2))
    else:
        print(json.dumps(catalog.status(), ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(_main())
