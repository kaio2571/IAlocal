"""Deterministic Reciprocal Rank Fusion for heterogeneous retrieval routes.

This is a small, dependency-free implementation of the published RRF algorithm.
Ranks are one-based: score(d) = sum(weight_i / (k + rank_i(d))).
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

DEFAULT_RRF_K = 60


class RetrievalFusionError(ValueError):
    """Invalid RRF input with a stable error code."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[Mapping[str, Any]]],
    *,
    candidate_key: str = "candidate_id",
    rank_constant: int = DEFAULT_RRF_K,
    weights: Sequence[float] | None = None,
    limit: int | None = None,
    payload_preference: Sequence[int] | None = None,
) -> list[dict[str, Any]]:
    """Fuse ranked candidates while allowing content provenance to be preferred.

    Ranking always uses reciprocal-rank contributions. When payload_preference is
    supplied, it independently chooses the candidate payload from the first
    preferred route that contains the candidate. This lets hybrid retrieval rank
    a chunk using both routes while retaining the richer semantic window.
    """

    if not isinstance(rankings, Sequence) or isinstance(rankings, (str, bytes)):
        raise RetrievalFusionError("invalid_rankings")
    if not isinstance(candidate_key, str) or not candidate_key:
        raise RetrievalFusionError("invalid_candidate_key")
    if (not isinstance(rank_constant, int) or isinstance(rank_constant, bool)
            or rank_constant < 0):
        raise RetrievalFusionError("invalid_rrf_constant")
    if limit is not None and (
        not isinstance(limit, int) or isinstance(limit, bool) or limit < 1
    ):
        raise RetrievalFusionError("invalid_rrf_limit")

    if weights is None:
        normalized_weights = [1.0] * len(rankings)
    else:
        if (not isinstance(weights, Sequence) or isinstance(weights, (str, bytes))
                or len(weights) != len(rankings)):
            raise RetrievalFusionError("invalid_rrf_weights")
        normalized_weights = []
        for value in weights:
            if (not isinstance(value, (int, float)) or isinstance(value, bool)
                    or not math.isfinite(float(value)) or float(value) < 0):
                raise RetrievalFusionError("invalid_rrf_weights")
            normalized_weights.append(float(value))
        if not any(normalized_weights):
            raise RetrievalFusionError("invalid_rrf_weights")

    if payload_preference is None:
        payload_order = None
    else:
        if (not isinstance(payload_preference, Sequence)
                or isinstance(payload_preference, (str, bytes))):
            raise RetrievalFusionError("invalid_payload_preference")
        if (any(not isinstance(index, int) or isinstance(index, bool)
                or index < 0 or index >= len(rankings) for index in payload_preference)
                or len(set(payload_preference)) != len(payload_preference)):
            raise RetrievalFusionError("invalid_payload_preference")
        payload_order = {route_index: position for position, route_index in enumerate(payload_preference)}

    fused: dict[str, dict[str, Any]] = {}
    for route_index, ranking in enumerate(rankings):
        if not isinstance(ranking, Sequence) or isinstance(ranking, (str, bytes)):
            raise RetrievalFusionError("invalid_ranking")
        weight = normalized_weights[route_index]
        if weight == 0:
            continue
        seen: set[str] = set()
        for rank, item in enumerate(ranking, start=1):
            if not isinstance(item, Mapping):
                raise RetrievalFusionError("invalid_candidate")
            raw_id = item.get(candidate_key)
            if raw_id is None or isinstance(raw_id, (dict, list, set)):
                raise RetrievalFusionError("invalid_candidate_id")
            candidate_id = str(raw_id)
            if not candidate_id:
                raise RetrievalFusionError("invalid_candidate_id")
            if candidate_id in seen:
                continue
            seen.add(candidate_id)
            contribution = weight / (rank_constant + rank)
            entry = fused.setdefault(candidate_id, {
                "score": 0.0,
                "best_contribution": -1.0,
                "best_route": route_index,
                "best_item": dict(item),
                "payload_route": route_index,
                "payload_item": dict(item),
                "payload_priority": payload_order.get(route_index, route_index) if payload_order is not None else None,
                "retrieval_sources": [],
                "retrieval_ranks": {},
            })
            entry["score"] += contribution
            entry["retrieval_sources"].append(route_index)
            entry["retrieval_ranks"][str(route_index)] = rank
            if contribution > entry["best_contribution"]:
                entry["best_contribution"] = contribution
                entry["best_route"] = route_index
                entry["best_item"] = dict(item)
            if payload_order is not None and route_index in payload_order:
                priority = payload_order[route_index]
                if entry["payload_priority"] is None or priority < entry["payload_priority"]:
                    entry["payload_priority"] = priority
                    entry["payload_route"] = route_index
                    entry["payload_item"] = dict(item)

    ordered = sorted(
        fused.items(),
        key=lambda pair: (-float(pair[1]["score"]), pair[0]),
    )
    if limit is not None:
        ordered = ordered[:limit]

    results: list[dict[str, Any]] = []
    for candidate_id, entry in ordered:
        selected_payload = entry["payload_item"] if payload_order is not None else entry["best_item"]
        selected_route = entry["payload_route"] if payload_order is not None else entry["best_route"]
        result = dict(selected_payload)
        result["candidate_id"] = candidate_id
        result["fusion_score"] = float(entry["score"])
        result["retrieval_sources"] = list(entry["retrieval_sources"])
        result["retrieval_ranks"] = dict(entry["retrieval_ranks"])
        result["preferred_retriever"] = int(entry["best_route"])
        result["payload_retriever"] = int(selected_route)
        results.append(result)
    return results
