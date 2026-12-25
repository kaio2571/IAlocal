#!/usr/bin/env python3
"""Offline evaluator for IAlocal Conversation RAG.

Dataset format: one JSON object per line with conversation_id, history, query,
relevant_message_ids, and optional should_abstain. This measures retrieval only;
it does not measure final answer faithfulness.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import conversation_memory


def ranking_metrics(retrieved_ids: list[str], relevant_ids: set[str], *, k: int) -> dict[str, float]:
    if k < 1:
        raise ValueError("k must be positive")
    ranked = retrieved_ids[:k]
    hits = [index + 1 for index, item in enumerate(ranked) if item in relevant_ids]
    precision = len(hits) / k
    recall = len(hits) / len(relevant_ids) if relevant_ids else 0.0
    mrr = 1.0 / hits[0] if hits else 0.0
    dcg = sum(1.0 / math.log2(rank + 1) for rank in hits)
    ideal = min(k, len(relevant_ids))
    ideal_dcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal + 1))
    return {
        "precision": precision,
        "recall": recall,
        "mrr": mrr,
        "ndcg": dcg / ideal_dcg if ideal_dcg else 0.0,
    }


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, math.ceil(percentile * len(ordered)) - 1))
    return round(ordered[index], 2)


def load_dataset(path: Path) -> list[dict[str, Any]]:
    if not path.is_file() or path.is_symlink():
        raise ValueError("dataset must be a regular file")
    cases: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            if len(line.encode("utf-8")) > 1_048_576:
                raise ValueError(f"line {line_number}: case exceeds 1 MiB")
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"line {line_number}: invalid JSON: {exc.msg}") from None
            if not isinstance(item, dict):
                raise ValueError(f"line {line_number}: expected an object")
            if (
                not isinstance(item.get("conversation_id"), str)
                or not isinstance(item.get("history"), list)
                or not isinstance(item.get("query"), str)
                or not item["query"].strip()
                or not isinstance(item.get("relevant_message_ids", []), list)
                or any(not isinstance(x, str) for x in item.get("relevant_message_ids", []))
                or not isinstance(item.get("should_abstain", False), bool)
            ):
                raise ValueError(f"line {line_number}: invalid case schema")
            cases.append(item)
            if len(cases) > 10_000:
                raise ValueError("dataset exceeds 10,000 cases")
    if not cases:
        raise ValueError("dataset contains no cases")
    return cases


def evaluate_dataset(
    dataset: list[dict[str, Any]], ai_root: str | Path, *, limit: int = 6
) -> dict[str, Any]:
    manager = conversation_memory.ConversationMemoryManager(ai_root)
    calibration = manager._semantic_configuration()
    timings: list[float] = []
    metric_values = {"precision": [], "recall": [], "mrr": [], "ndcg": []}
    abstention_correct = trigger_total = trigger_hits = 0
    retrievers: dict[str, int] = {}
    details: list[dict[str, Any]] = []

    for case in dataset:
        conversation_id = case["conversation_id"]
        history = case["history"]
        query = case["query"]
        relevant = set(case.get("relevant_message_ids") or [])
        should_abstain = bool(case.get("should_abstain", not relevant))
        manager.store.persist_messages(
            conversation_id, history, model=str(case.get("model") or "evaluation")
        )
        triggered = manager.should_retrieve(query, history)
        if not should_abstain:
            trigger_total += 1
            trigger_hits += int(triggered)
        variants = conversation_memory._build_retrieval_queries(query, history)
        started = time.perf_counter()
        result = manager.store.search(
            conversation_id,
            query,
            limit=limit,
            embedding_model=manager.embedding_model,
            embedding_client=calibration["client"] if calibration else None,
            embedding_index_key=calibration["index_key"] if calibration else None,
            semantic_threshold=calibration["threshold"] if calibration else None,
            query_variants=variants,
        )
        elapsed = (time.perf_counter() - started) * 1000.0
        timings.append(elapsed)
        retriever = str(result.get("retriever") or "unknown")
        retrievers[retriever] = retrievers.get(retriever, 0) + 1
        found = [str(item.get("message_id") or "") for item in result.get("results", [])]
        metrics = ranking_metrics(found, relevant, k=limit)
        if relevant:
            for key in metric_values:
                metric_values[key].append(metrics[key])
        evidence_found = bool(set(found) & relevant)
        correct_abstention = (
            (should_abstain and not found)
            or (not should_abstain and evidence_found)
        )
        abstention_correct += int(correct_abstention)
        details.append({
            "conversation_id": conversation_id,
            "query": query,
            "triggered": triggered,
            "retriever": retriever,
            "retrieval_ms": round(elapsed, 2),
            "relevant_message_ids": sorted(relevant),
            "retrieved_message_ids": found,
            **metrics,
            "abstention_correct": correct_abstention,
        })

    def average(key: str) -> float:
        values = metric_values[key]
        return round(statistics.fmean(values), 4) if values else 0.0

    return {
        "schema_version": 1,
        "cases": len(dataset),
        "retrieval_limit": limit,
        "semantic_calibration_available": calibration is not None,
        "retrievers": retrievers,
        "metrics": {
            f"precision_at_{limit}": average("precision"),
            f"recall_at_{limit}": average("recall"),
            f"mrr_at_{limit}": average("mrr"),
            f"ndcg_at_{limit}": average("ndcg"),
            "abstention_accuracy": round(abstention_correct / len(dataset), 4),
            "trigger_recall": round(trigger_hits / trigger_total, 4) if trigger_total else 0.0,
            "latency_ms_p50": _percentile(timings, 0.50),
            "latency_ms_p95": _percentile(timings, 0.95),
        },
        "details": details,
        "evaluation_scope": (
            "retrieval ranking and trigger behaviour only; not answer generation "
            "or factual faithfulness"
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, type=Path, help="JSONL retrieval labels")
    parser.add_argument("--ai-root", type=Path, help="explicit isolated AI root; default is temporary")
    parser.add_argument("--limit", type=int, default=6)
    parser.add_argument("--output", type=Path, help="optional JSON output path")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 16:
        parser.error("--limit must be between 1 and 16")
    try:
        dataset = load_dataset(args.dataset)
        if args.ai_root:
            result = evaluate_dataset(dataset, args.ai_root, limit=args.limit)
        else:
            with tempfile.TemporaryDirectory(prefix="ialocal-rag-eval-") as temporary:
                result = evaluate_dataset(dataset, temporary, limit=args.limit)
        encoded = json.dumps(result, ensure_ascii=False, indent=2)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(encoded + "\n", encoding="utf-8")
        print(encoded)
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"conversation memory evaluation failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
