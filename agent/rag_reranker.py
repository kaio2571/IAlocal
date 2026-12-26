# SPDX-License-Identifier: GPL-2.0-only
"""Two-stage RAG reranking, MMR diversification, and Lost-in-the-Middle ordering.

Implements three research-backed post-retrieval stages using Python 3.10+ stdlib only:
1. Pluggable local Cross-Encoder reranker (llama.cpp /v1/rerank or TEI-compatible
   loopback HTTP endpoint) with strict timeout and graceful heuristic fallback.
2. Maximal Marginal Relevance (MMR — Carbonell & Goldstein, SIGIR 1998) to reduce
   near-duplicate chunk redundancy while preserving relevance.
3. Lost-in-the-Middle context reordering (Liu et al., TACL 2024) placing the most
   relevant evidence at the start and end of the prompt window.
"""
from __future__ import annotations

import ipaddress
import json
import math
import os
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from typing import Any, Sequence

DEFAULT_RERANKER_TIMEOUT_SECONDS = 1.5
DEFAULT_MMR_LAMBDA = 0.7
_TOKEN_RE = re.compile(r"[a-z0-9_./:-]{2,}", re.UNICODE)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(
            req.full_url, code, "reranker_redirect_blocked", headers, fp
        )


def _normalize_tokens(text: str) -> Counter[str]:
    normalized = unicodedata.normalize("NFKD", str(text or ""))
    stripped = "".join(ch for ch in normalized if not unicodedata.combining(ch)).lower()
    return Counter(_TOKEN_RE.findall(stripped))


def _cosine_dense(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    if not vec_a or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(float(a) * float(b) for a, b in zip(vec_a, vec_b))
    na = math.sqrt(sum(float(a) * float(a) for a in vec_a))
    nb = math.sqrt(sum(float(b) * float(b) for b in vec_b))
    if na <= 0.0 or nb <= 0.0:
        return 0.0
    return max(-1.0, min(1.0, dot / (na * nb)))


def _token_similarity(tokens_a: Counter[str], tokens_b: Counter[str]) -> float:
    """Blended TF-cosine + Jaccard similarity for stdlib-only text deduplication."""
    if not tokens_a or not tokens_b:
        return 0.0
    common = set(tokens_a) & set(tokens_b)
    if not common:
        return 0.0
    dot = sum(tokens_a[t] * tokens_b[t] for t in common)
    norm_a = math.sqrt(sum(v * v for v in tokens_a.values()))
    norm_b = math.sqrt(sum(v * v for v in tokens_b.values()))
    tf_cos = dot / (norm_a * norm_b) if norm_a > 0 and norm_b > 0 else 0.0
    union = len(set(tokens_a) | set(tokens_b))
    jaccard = len(common) / union if union else 0.0
    return 0.65 * tf_cos + 0.35 * jaccard


def _validate_loopback_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(str(url or "").strip())
    host = parsed.hostname
    is_loopback = host == "localhost" or (
        host is not None and ipaddress.ip_address(host).is_loopback
    )
    if parsed.scheme != "http" or not is_loopback or parsed.username or parsed.password:
        raise ValueError("reranker_endpoint_must_be_loopback")
    return parsed.geturl()


class LocalCrossEncoderReranker:
    """Optional loopback HTTP Cross-Encoder reranker (llama.cpp /v1/rerank or TEI)."""

    def __init__(
        self,
        url: str | None = None,
        model: str | None = None,
        *,
        timeout: float = DEFAULT_RERANKER_TIMEOUT_SECONDS,
    ) -> None:
        raw_url = (url if url is not None else os.environ.get("IALOCAL_RERANKER_URL", "")).strip()
        self.url = _validate_loopback_url(raw_url) if raw_url else ""
        self.model = (
            model if model is not None else os.environ.get("IALOCAL_RERANKER_MODEL", "bge-reranker-v2-m3")
        ).strip()
        self.timeout = max(0.2, min(float(timeout), 15.0))
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            _NoRedirectHandler(),
        )

    @property
    def configured(self) -> bool:
        return bool(self.url)

    def rerank(
        self,
        query: str,
        candidates: Sequence[dict[str, Any]],
        *,
        text_key: str = "content",
        score_key: str = "rerank_score",
    ) -> tuple[list[dict[str, Any]], str]:
        """Score candidates with a local cross-encoder; fall back gracefully if unavailable."""
        items = [dict(item) for item in candidates]
        if not items or not self.configured:
            return items, "heuristic"

        documents = [str(item.get(text_key) or "")[:4000] for item in items]
        payload = json.dumps(
            {
                "model": self.model,
                "query": str(query or "")[:2000],
                "documents": documents,
                "top_n": len(documents),
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        request = urllib.request.Request(
            self.url,
            data=payload,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                raw = response.read(4 * 1024 * 1024)
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            return items, "heuristic_fallback"

        # Support both llama.cpp/Cohere {"results": [{"index", "relevance_score"}]}
        # and TEI [{"index", "score"}] response formats.
        raw_results = data.get("results") if isinstance(data, dict) else data
        if not isinstance(raw_results, list):
            return items, "heuristic_fallback"

        scored: dict[int, float] = {}
        for entry in raw_results:
            if not isinstance(entry, dict):
                continue
            idx = entry.get("index")
            val = entry.get("relevance_score", entry.get("score"))
            if (
                isinstance(idx, int)
                and not isinstance(idx, bool)
                and 0 <= idx < len(items)
                and isinstance(val, (int, float))
                and not isinstance(val, bool)
                and math.isfinite(float(val))
            ):
                scored[idx] = float(val)

        if not scored:
            return items, "heuristic_fallback"

        # Never compare raw BM25/RRF scores with Cross-Encoder scores. Some
        # compatible local endpoints return only top_n matches; keep unscored
        # candidates after scored ones in their original relative order.
        minimum_score = min(scored.values())
        for idx, item in enumerate(items):
            original_score = item.get(score_key)
            if isinstance(original_score, (int, float)) and not isinstance(original_score, bool):
                item["pre_rerank_score"] = float(original_score)
            if idx in scored:
                item["cross_encoder_score"] = round(scored[idx], 6)
                item[score_key] = scored[idx]
            else:
                item["cross_encoder_score"] = None
                item[score_key] = minimum_score - (1e-6 * (idx + 1))
        items.sort(key=lambda it: float(it.get(score_key, 0.0)), reverse=True)
        return items, "cross_encoder"


def _extract_relevance(item: dict[str, Any], score_key: str) -> float:
    for key in (score_key, "rerank_score", "fusion_score", "score", "similarity"):
        value = item.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value)):
            return float(value)
    return 0.0


def mmr_select(
    candidates: Sequence[dict[str, Any]],
    k: int,
    *,
    lambda_mult: float = DEFAULT_MMR_LAMBDA,
    text_key: str = "content",
    score_key: str = "rerank_score",
    vector_key: str = "vector",
) -> list[dict[str, Any]]:
    """Maximal Marginal Relevance selection (Carbonell & Goldstein, SIGIR 1998).

    Iteratively chooses the candidate maximizing:
        lambda * normalized_relevance(d) - (1 - lambda) * max_{s in S} sim(d, s)
    Uses dense cosine similarity when embeddings are present, otherwise falls back
    to blended TF-cosine + Jaccard token similarity.
    """
    if k <= 0 or not candidates:
        return []
    lam = max(0.0, min(1.0, float(lambda_mult)))
    pool = [dict(item) for item in candidates]
    if len(pool) <= 1 or k == 1:
        return pool[:k]

    raw_scores = [_extract_relevance(item, score_key) for item in pool]
    min_s = min(raw_scores)
    shifted = [s - min_s for s in raw_scores] if min_s < 0.0 else list(raw_scores)
    max_shifted = max(shifted)
    norm_scores = [
        s / max_shifted if max_shifted > 1e-12 else 1.0
        for s in shifted
    ]

    vectors: list[Sequence[float] | None] = [
        item.get(vector_key) if isinstance(item.get(vector_key), (list, tuple)) else None
        for item in pool
    ]
    token_bags = [_normalize_tokens(str(item.get(text_key) or "")) for item in pool]

    def pair_sim(i: int, j: int) -> float:
        va, vb = vectors[i], vectors[j]
        if va is not None and vb is not None and len(va) == len(vb):
            return max(0.0, _cosine_dense(va, vb))
        return _token_similarity(token_bags[i], token_bags[j])

    selected_indices: list[int] = [0]
    remaining = list(range(1, len(pool)))
    target = min(k, len(pool))

    while len(selected_indices) < target and remaining:
        best_idx = remaining[0]
        best_mmr = -1e9
        for idx in remaining:
            max_sim = max(pair_sim(idx, sel) for sel in selected_indices)
            mmr_score = lam * norm_scores[idx] - (1.0 - lam) * max_sim
            if mmr_score > best_mmr:
                best_mmr = mmr_score
                best_idx = idx
        selected_indices.append(best_idx)
        remaining.remove(best_idx)

    return [pool[idx] for idx in selected_indices]


def reorder_lost_in_the_middle(items: Sequence[Any]) -> list[Any]:
    """Reorder ranked items to mitigate Lost-in-the-Middle (Liu et al., TACL 2024).

    Given items sorted by descending relevance [0, 1, 2, 3, 4, 5], places the
    strongest items at the start and end of the context window:
        [0, 2, 4, ..., 5, 3, 1]
    """
    seq = list(items)
    if len(seq) <= 2:
        return seq
    front: list[Any] = []
    back: list[Any] = []
    for idx, item in enumerate(seq):
        if idx % 2 == 0:
            front.append(item)
        else:
            back.append(item)
    back.reverse()
    return front + back


def rerank_pipeline(
    query: str,
    candidates: Sequence[dict[str, Any]],
    *,
    limit: int,
    lambda_mult: float = DEFAULT_MMR_LAMBDA,
    apply_mmr: bool = True,
    apply_litm: bool = True,
    text_key: str = "content",
    score_key: str = "rerank_score",
    reranker: LocalCrossEncoderReranker | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run the full post-retrieval pipeline: Cross-Encoder -> MMR -> Lost-in-the-Middle."""
    if not candidates or limit <= 0:
        return [], {"reranker": "none", "mmr_applied": False, "litm_applied": False}

    active_reranker = reranker if reranker is not None else LocalCrossEncoderReranker()
    ranked, reranker_mode = active_reranker.rerank(
        query, candidates, text_key=text_key, score_key=score_key
    )
    if apply_mmr and len(ranked) > 1:
        selected = mmr_select(
            ranked, limit, lambda_mult=lambda_mult, text_key=text_key, score_key=score_key
        )
    else:
        selected = ranked[:limit]

    if apply_litm and len(selected) > 2:
        ordered = reorder_lost_in_the_middle(selected)
    else:
        ordered = selected

    return ordered, {
        "reranker": reranker_mode,
        "mmr_applied": bool(apply_mmr and len(ranked) > 1),
        "mmr_lambda": lambda_mult,
        "litm_applied": bool(apply_litm and len(selected) > 2),
    }
