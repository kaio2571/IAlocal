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
) -> list[dict[str, Any]]:
    """Fuse ranked candidate lists without mixing incomparable raw scores.

    Duplicate IDs in one input ranking contribute only at their first position.
    The returned payload is selected from the route contributing the largest
    individual reciprocal-rank term; ties preserve input-route order.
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

    ordered = sorted(
        fused.items(),
        key=lambda pair: (-float(pair[1]["score"]), pair[0]),
    )
    if limit is not None:
        ordered = ordered[:limit]

    results: list[dict[str, Any]] = []
    for candidate_id, entry in ordered:
        result = dict(entry["best_item"])
        result["candidate_id"] = candidate_id
        result["fusion_score"] = float(entry["score"])
        result["retrieval_sources"] = list(entry["retrieval_sources"])
        result["retrieval_ranks"] = dict(entry["retrieval_ranks"])
        result["preferred_retriever"] = int(entry["best_route"])
        results.append(result)
    return results
