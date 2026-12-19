#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Calibrate semantic retrieval on one labeled set and gate it on a disjoint set.

The calibration set chooses the threshold. The independent validation set is
never used to choose that threshold and must independently meet the precision
target before a policy is written.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import stat
import tempfile
from pathlib import Path
from typing import Any

import adaptive_memory_controller
import attachment_semantic
import model_runtime_lifecycle

MIN_SAMPLES = attachment_semantic.MIN_CALIBRATION_SAMPLES
MIN_POSITIVES = attachment_semantic.MIN_CALIBRATION_POSITIVES
MIN_NEGATIVES = attachment_semantic.MIN_CALIBRATION_NEGATIVES
MAX_JUDGMENTS = 10_000
MAX_INPUT_BYTES = 10 * 1024 * 1024


class CalibrationError(ValueError):
    """Stable calibration error code suitable for CLI and tests."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _read_judgments(path: Path) -> list[dict[str, Any]]:
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) or info.st_size > MAX_INPUT_BYTES:
            raise CalibrationError("calibration_input_unsafe")
        raw = path.read_text(encoding="utf-8")
        payload = json.loads(raw)
    except CalibrationError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise CalibrationError("calibration_input_invalid") from None
    judgments = payload.get("judgments") if isinstance(payload, dict) else None
    if not isinstance(judgments, list) or not MIN_SAMPLES <= len(judgments) <= MAX_JUDGMENTS:
        raise CalibrationError("calibration_sample_count_invalid")
    normalized: list[dict[str, Any]] = []
    positives = negatives = 0
    for item in judgments:
        if not isinstance(item, dict):
            raise CalibrationError("calibration_judgment_invalid")
        query, text, relevant = item.get("query"), item.get("text"), item.get("relevant")
        if (not isinstance(query, str) or not query.strip() or len(query) > 16_384
                or not isinstance(text, str) or not text.strip() or len(text) > 64_000
                or not isinstance(relevant, bool)):
            raise CalibrationError("calibration_judgment_invalid")
        positives += int(relevant)
        negatives += int(not relevant)
        normalized.append({"query": query, "text": text, "relevant": relevant})
    if positives < MIN_POSITIVES or negatives < MIN_NEGATIVES:
        raise CalibrationError("calibration_positive_negative_balance_insufficient")
    return normalized


def _query_key(value: str) -> str:
    return " ".join(value.casefold().split())


def validate_independent_sets(
    calibration_judgments: list[dict[str, Any]],
    validation_judgments: list[dict[str, Any]],
) -> None:
    """Reject query leakage: a query may belong to exactly one split."""
    if not isinstance(calibration_judgments, list) or not isinstance(validation_judgments, list):
        raise CalibrationError("calibration_split_invalid")
    if len(calibration_judgments) < MIN_SAMPLES or len(validation_judgments) < MIN_SAMPLES:
        raise CalibrationError("calibration_validation_sample_count_invalid")
    calibration_queries = {
        _query_key(str(item.get("query") or "")) for item in calibration_judgments
        if isinstance(item, dict)
    }
    validation_queries = {
        _query_key(str(item.get("query") or "")) for item in validation_judgments
        if isinstance(item, dict)
    }
    if not calibration_queries or not validation_queries or calibration_queries & validation_queries:
        raise CalibrationError("calibration_validation_query_overlap")


def choose_threshold(
    samples: list[dict[str, Any]],
    *,
    target_precision: float = 0.95,
) -> dict[str, Any]:
    if (isinstance(target_precision, bool) or not isinstance(target_precision, (int, float))
            or not attachment_semantic.MIN_CALIBRATION_PRECISION <= float(target_precision) <= 1.0):
        raise CalibrationError("calibration_target_precision_invalid")
    if not isinstance(samples, list) or len(samples) < MIN_SAMPLES:
        raise CalibrationError("calibration_sample_count_invalid")
    positives = sum(1 for item in samples if item.get("relevant") is True)
    negatives = sum(1 for item in samples if item.get("relevant") is False)
    if positives < MIN_POSITIVES or negatives < MIN_NEGATIVES:
        raise CalibrationError("calibration_positive_negative_balance_insufficient")
    scores = []
    for item in samples:
        score = item.get("score")
        relevant = item.get("relevant")
        if (isinstance(score, bool) or not isinstance(score, (int, float))
                or not math.isfinite(float(score)) or not -1.0 <= float(score) <= 1.0
                or not isinstance(relevant, bool)):
            raise CalibrationError("calibration_score_invalid")
        scores.append((float(score), relevant))
    candidates = sorted({score for score, _ in scores}, reverse=True)
    eligible: list[tuple[float, float, float, int, int]] = []
    for threshold in candidates:
        selected = [(score, relevant) for score, relevant in scores if score >= threshold]
        true_positive = sum(1 for _, relevant in selected if relevant)
        false_positive = len(selected) - true_positive
        if not selected or not true_positive:
            continue
        precision = true_positive / len(selected)
        recall = true_positive / positives
        if precision >= float(target_precision):
            eligible.append((recall, precision, threshold, true_positive, false_positive))
    if not eligible:
        raise CalibrationError("calibration_target_precision_unreachable")
    recall, precision, threshold, tp, fp = max(
        eligible, key=lambda row: (row[0], row[1], row[2])
    )
    return {
        "method": "max_recall_at_target_precision",
        "threshold": threshold,
        "target_precision": float(target_precision),
        "measured_precision": precision,
        "measured_recall": recall,
        "sample_count": len(samples),
        "positive_count": positives,
        "negative_count": negatives,
        "true_positive_count": tp,
        "false_positive_count": fp,
    }


def _wilson_interval(successes: int, total: int, *, z: float = 1.96) -> tuple[float, float]:
    """Return a two-sided Wilson score interval for a binomial proportion."""
    if total <= 0:
        return 0.0, 0.0
    proportion = successes / total
    z_squared = z * z
    denominator = 1.0 + z_squared / total
    center = (proportion + z_squared / (2.0 * total)) / denominator
    margin = (
        z * math.sqrt(
            (proportion * (1.0 - proportion) / total)
            + (z_squared / (4.0 * total * total))
        ) / denominator
    )
    return max(0.0, center - margin), min(1.0, center + margin)


def evaluate_threshold(samples: list[dict[str, Any]], *, threshold: float) -> dict[str, Any]:
    """Evaluate a fixed threshold without changing it."""
    if (isinstance(threshold, bool) or not isinstance(threshold, (int, float))
            or not math.isfinite(float(threshold)) or not -1.0 <= float(threshold) <= 1.0):
        raise CalibrationError("calibration_threshold_invalid")
    if not isinstance(samples, list) or len(samples) < MIN_SAMPLES:
        raise CalibrationError("calibration_validation_sample_count_invalid")
    positives = sum(1 for item in samples if item.get("relevant") is True)
    negatives = sum(1 for item in samples if item.get("relevant") is False)
    if positives < MIN_POSITIVES or negatives < MIN_NEGATIVES:
        raise CalibrationError("calibration_validation_balance_insufficient")
    true_positive = false_positive = false_negative = true_negative = 0
    for item in samples:
        score, relevant = item.get("score"), item.get("relevant")
        if (isinstance(score, bool) or not isinstance(score, (int, float))
                or not math.isfinite(float(score)) or not -1.0 <= float(score) <= 1.0
                or not isinstance(relevant, bool)):
            raise CalibrationError("calibration_score_invalid")
        predicted = float(score) >= float(threshold)
        if predicted and relevant:
            true_positive += 1
        elif predicted:
            false_positive += 1
        elif relevant:
            false_negative += 1
        else:
            true_negative += 1
    selected = true_positive + false_positive
    precision_lower, precision_upper = _wilson_interval(true_positive, selected)
    return {
        "validation_precision": true_positive / selected if selected else 0.0,
        "validation_precision_ci95_lower": precision_lower,
        "validation_precision_ci95_upper": precision_upper,
        "validation_recall": true_positive / positives,
        "validation_sample_count": len(samples),
        "validation_positive_count": positives,
        "validation_negative_count": negatives,
        "validation_true_positive_count": true_positive,
        "validation_false_positive_count": false_positive,
        "validation_false_negative_count": false_negative,
        "validation_true_negative_count": true_negative,
    }


def _score_judgments(
    client: attachment_semantic.OllamaEmbeddingClient,
    judgments: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    scored: list[dict[str, Any]] = []
    for start in range(0, len(judgments), attachment_semantic.DEFAULT_BATCH_SIZE):
        batch = judgments[start:start + attachment_semantic.DEFAULT_BATCH_SIZE]
        with model_runtime_lifecycle.exclusive_runtime_lease(timeout=5.0):
            query_vectors = client.embed([item["query"] for item in batch], task="query")
            document_vectors = client.embed([item["text"] for item in batch], task="document")
        for item, query_vector, document_vector in zip(batch, query_vectors, document_vectors):
            if len(query_vector) != len(document_vector):
                raise CalibrationError("calibration_embedding_dimension_mismatch")
            score = sum(left * right for left, right in zip(query_vector, document_vector))
            scored.append({"score": score, "relevant": item["relevant"]})
    return scored


def calibrate_with_ollama(
    judgments: list[dict[str, Any]],
    *,
    validation_judgments: list[dict[str, Any]],
    model: str,
    target_precision: float,
    base_url: str,
) -> dict[str, Any]:
    validate_independent_sets(judgments, validation_judgments)
    client = attachment_semantic.OllamaEmbeddingClient(model, base_url=base_url)
    identity = client.model_identity()
    total_source_bytes = sum(
        len(item["text"].encode("utf-8")) for item in judgments + validation_judgments
    )
    admission = adaptive_memory_controller.plan_embedding_admission(
        model_size_bytes=int(identity["size_bytes"]),
        source_size_bytes=total_source_bytes,
    )
    if not admission.get("admitted"):
        raise CalibrationError("calibration_memory_admission_blocked")
    calibration_scores = _score_judgments(client, judgments)
    validation_scores = _score_judgments(client, validation_judgments)
    selected = choose_threshold(calibration_scores, target_precision=target_precision)
    validation = evaluate_threshold(validation_scores, threshold=selected["threshold"])
    if validation["validation_precision"] < float(target_precision):
        raise CalibrationError("calibration_validation_precision_below_target")
    return {
        **selected,
        **validation,
        "model": model,
        "model_digest": identity["digest"],
        "embedding_profile": client.embedding_profile,
        "model_size_bytes": int(identity["size_bytes"]),
        "memory_admission": admission,
    }


def _write_calibration(path: Path, calibration: dict[str, Any]) -> None:
    payload: dict[str, Any] = {"schema_version": 2, "calibrations": []}
    if path.exists():
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) or info.st_size > 1024 * 1024:
                raise CalibrationError("calibration_output_unsafe")
            existing = json.loads(path.read_text(encoding="utf-8"))
            if (not isinstance(existing, dict) or existing.get("schema_version") not in {1, 2}
                    or not isinstance(existing.get("calibrations"), list)):
                raise CalibrationError("calibration_output_invalid")
            # Legacy v1 entries are retained for audit, but the runtime rejects
            # them because they contain no independent validation result.
            payload["calibrations"] = existing["calibrations"][:128]
        except CalibrationError:
            raise
        except (OSError, UnicodeError, json.JSONDecodeError):
            raise CalibrationError("calibration_output_invalid") from None
    digest = calibration["model_digest"]
    profile = calibration["embedding_profile"]
    payload["calibrations"] = [
        item for item in payload["calibrations"]
        if not (
            isinstance(item, dict)
            and item.get("model_digest") == digest
            and item.get("embedding_profile") == profile
        )
    ]
    payload["calibrations"].append({
        key: value for key, value in calibration.items()
        if key != "memory_admission"
    })
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=".relevance-calibration-", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
            stream.write("\\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--judgments", required=True, type=Path, help="JSON com julgamentos usados para selecionar threshold")
    parser.add_argument("--validation-judgments", required=True, type=Path, help="JSON independente, usado apenas para validar threshold")
    parser.add_argument("--model", required=True, help="Exact Ollama embedding model tag")
    parser.add_argument("--base-url", default=attachment_semantic.DEFAULT_OLLAMA_BASE_URL)
    parser.add_argument("--target-precision", type=float, default=0.95)
    parser.add_argument("--output", type=Path, default=attachment_semantic._default_calibration_path())
    args = parser.parse_args()
    try:
        judgments = _read_judgments(args.judgments)
        validation_judgments = _read_judgments(args.validation_judgments)
        calibration = calibrate_with_ollama(
            judgments,
            validation_judgments=validation_judgments,
            model=args.model,
            target_precision=args.target_precision,
            base_url=args.base_url,
        )
        _write_calibration(args.output, calibration)
    except (CalibrationError, attachment_semantic.SemanticRetrievalError, RuntimeError, ValueError) as exc:
        print(str(exc))
        return 2
    print(json.dumps({
        "model": calibration["model"],
        "model_digest": calibration["model_digest"],
        "embedding_profile": calibration["embedding_profile"],
        "threshold": calibration["threshold"],
        "calibration_precision": calibration["measured_precision"],
        "validation_precision": calibration["validation_precision"],
        "validation_recall": calibration["validation_recall"],
        "calibration_samples": calibration["sample_count"],
        "validation_samples": calibration["validation_sample_count"],
        "output": str(args.output),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
