#!/usr/bin/env python3
"""Measure lexical, semantic and hybrid attachment retrieval on a local host.

The corpus is manually labeled. This benchmark reports marker-based Recall@K,
Precision@K, MRR, nDCG, P50/P95 query latency, indexing latency, host RSS and
AMD DRM VRAM counters when the kernel exports them.

Corpus schema:
{
  "documents": [
    {
      "filename": "manual.txt",
      "text": "full document text ...",
      "queries": [
        {
          "query": "Where is the memory admission policy described?",
          "relevant_markers": ["plan_embedding_admission"]
        }
      ]
    }
  ]
}

Each relevant marker must be a distinctive phrase present in the expected
source passage. This evaluates retrieval behavior on the supplied corpus; it
does not replace independent human review of benchmark labels.
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import os
import resource
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import adaptive_memory_controller
import attachment_intelligence
import attachment_semantic
import attachment_store
import model_runtime_lifecycle
import retrieval_fusion

MAX_CORPUS_BYTES = 100 * 1024 * 1024
MAX_DOCUMENTS = 100
MAX_QUERIES = 1000
MAX_MARKERS_PER_QUERY = 32


class BenchmarkError(ValueError):
    pass


def _load_corpus(path: Path) -> list[dict[str, Any]]:
    try:
        info = path.lstat()
        if not path.is_file() or path.is_symlink() or info.st_size > MAX_CORPUS_BYTES:
            raise BenchmarkError("benchmark_corpus_unsafe")
        payload = json.loads(path.read_text(encoding="utf-8"))
    except BenchmarkError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise BenchmarkError("benchmark_corpus_invalid") from None
    documents = payload.get("documents") if isinstance(payload, dict) else None
    if not isinstance(documents, list) or not 1 <= len(documents) <= MAX_DOCUMENTS:
        raise BenchmarkError("benchmark_document_count_invalid")
    total_queries = 0
    normalized: list[dict[str, Any]] = []
    for doc in documents:
        if not isinstance(doc, dict):
            raise BenchmarkError("benchmark_document_invalid")
        filename, text, queries = doc.get("filename"), doc.get("text"), doc.get("queries")
        if (not isinstance(filename, str) or not filename.strip()
                or not isinstance(text, str) or not text.strip()
                or len(text.encode("utf-8")) > attachment_store.MAX_BASE64_FILE_BYTES
                or not isinstance(queries, list) or not queries):
            raise BenchmarkError("benchmark_document_invalid")
        valid_queries = []
        for query in queries:
            if not isinstance(query, dict):
                raise BenchmarkError("benchmark_query_invalid")
            prompt, markers = query.get("query"), query.get("relevant_markers")
            if (not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 16_384
                    or not isinstance(markers, list) or not 1 <= len(markers) <= MAX_MARKERS_PER_QUERY
                    or any(not isinstance(marker, str) or not marker.strip() for marker in markers)):
                raise BenchmarkError("benchmark_query_invalid")
            valid_queries.append({"query": prompt, "relevant_markers": markers})
        total_queries += len(valid_queries)
        normalized.append({"filename": filename, "text": text, "queries": valid_queries})
    if total_queries > MAX_QUERIES:
        raise BenchmarkError("benchmark_query_count_invalid")
    return normalized


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * percentile
    low = int(position)
    high = min(len(ordered) - 1, low + 1)
    fraction = position - low
    return ordered[low] * (1.0 - fraction) + ordered[high] * fraction


def _quality(results: list[dict[str, Any]], markers: list[str], k: int) -> dict[str, float]:
    remaining = {marker.casefold() for marker in markers}
    found: set[str] = set()
    relevance: list[int] = []
    reciprocal_rank = 0.0
    for rank, item in enumerate(results, start=1):
        content = str(item.get("content") or "").casefold()
        matched = {marker for marker in remaining if marker in content}
        found.update(matched)
        relevant = bool(matched)
        relevance.append(1 if relevant else 0)
        if relevant and reciprocal_rank == 0.0:
            reciprocal_rank = 1.0 / rank
    precision = sum(relevance) / max(1, k)
    recall = len(found) / len(remaining) if remaining else 0.0
    dcg = sum(value / math.log2(rank + 1) for rank, value in enumerate(relevance, start=1))
    ideal = sorted(relevance + [1] * max(0, len(remaining) - sum(relevance)), reverse=True)
    idcg = sum(value / __import__("math").log2(rank + 1) for rank, value in enumerate(ideal, start=1))
    return {
        "precision_at_k": precision,
        "recall_at_k": recall,
        "mrr": reciprocal_rank,
        "ndcg": dcg / idcg if idcg else 0.0,
    }


def _rss_bytes() -> int:
    # Linux reports ru_maxrss in KiB.
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024


def _vram_snapshot() -> dict[str, int]:
    values: dict[str, int] = {}
    for path in Path("/sys/class/drm").glob("card*/device/mem_info_vram_used"):
        try:
            values[str(path)] = int(path.read_text(encoding="ascii").strip())
        except (OSError, ValueError):
            continue
    return values


def _summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    output: dict[str, Any] = {"queries": len(rows)}
    for metric in ("precision_at_k", "recall_at_k", "mrr", "ndcg"):
        values = [float(row[metric]) for row in rows]
        output[metric] = statistics.mean(values) if values else 0.0
    latencies = [float(row["latency_ms"]) for row in rows]
    output["latency_ms"] = {
        "p50": _percentile(latencies, 0.50),
        "p95": _percentile(latencies, 0.95),
        "mean": statistics.mean(latencies) if latencies else None,
    }
    return output


def run_benchmark(corpus: list[dict[str, Any]], *, model: str, top_k: int = 8) -> dict[str, Any]:
    memory_before = adaptive_memory_controller.read_memory_snapshot()
    cgroup_before = adaptive_memory_controller.read_cgroup_snapshot()
    vram_before = _vram_snapshot()
    rss_before = _rss_bytes()
    store_root = Path(tempfile.mkdtemp(prefix="ialocal-rag-benchmark-"))
    store = attachment_store.AttachmentStore(store_root)
    client = attachment_semantic.OllamaEmbeddingClient(model)
    identity = client.model_identity()
    documents: list[dict[str, Any]] = []
    index_durations: list[float] = []

    try:
        semantic_indexes = []
        lexical_indexes = []
        for document in corpus:
            encoded = base64.b64encode(document["text"].encode("utf-8")).decode("ascii")
            manifest = store.ingest_base64(
                conversation_id="rag-benchmark",
                filename=document["filename"],
                content_base64=encoded,
            )
            lexical = attachment_intelligence.AttachmentIntelligenceIndex(store)
            semantic = attachment_semantic.AttachmentSemanticIndex(store, model=model, client=client)
            started = time.perf_counter()
            with model_runtime_lifecycle.exclusive_runtime_lease(timeout=5.0):
                semantic.ensure_index(
                    manifest["attachment_id"], conversation_id="rag-benchmark"
                )
            index_durations.append((time.perf_counter() - started) * 1000.0)
            lexical_indexes.append(lexical)
            semantic_indexes.append(semantic)
            documents.append(manifest)

        by_route: dict[str, list[dict[str, Any]]] = {
            "lexical": [], "semantic": [], "hybrid": [],
        }
        for doc_index, document in enumerate(corpus):
            manifest = documents[doc_index]
            for case in document["queries"]:
                query = case["query"]
                markers = case["relevant_markers"]
                started = time.perf_counter()
                lexical_result = lexical_indexes[doc_index].search(
                    manifest["attachment_id"],
                    conversation_id="rag-benchmark",
                    query=query,
                    limit=top_k,
                    max_snippet_chars=attachment_intelligence.MAX_SNIPPET_CHARS,
                )
                lexical_latency = (time.perf_counter() - started) * 1000.0
                lexical_ranked = [] if lexical_result.get("retrieval_fallback") else [
                    {
                        **segment,
                        "candidate_id": str(segment["locator"]["chunk_id"]),
                        "retrieval_source": "lexical",
                    }
                    for segment in lexical_result["segments"]
                    if float(segment.get("score") or 0.0) > 0.0
                ]

                started = time.perf_counter()
                try:
                    semantic_result = semantic_indexes[doc_index].search(
                        manifest["attachment_id"],
                        conversation_id="rag-benchmark",
                        query=query,
                        limit=top_k,
                    )
                    semantic_ranked = semantic_result["segments"]
                except attachment_semantic.SemanticRetrievalError as exc:
                    if exc.code != "semantic_no_relevant_results":
                        raise
                    semantic_ranked = []
                semantic_latency = (time.perf_counter() - started) * 1000.0

                fused = retrieval_fusion.reciprocal_rank_fusion(
                    [lexical_ranked, semantic_ranked],
                    rank_constant=60,
                    limit=top_k,
                    payload_preference=(1, 0),
                )
                lexical_quality = _quality(lexical_ranked[:top_k], markers, top_k)
                semantic_quality = _quality(semantic_ranked[:top_k], markers, top_k)
                hybrid_quality = _quality(fused, markers, top_k)
                by_route["lexical"].append({
                    **lexical_quality, "latency_ms": lexical_latency,
                })
                by_route["semantic"].append({
                    **semantic_quality, "latency_ms": semantic_latency,
                })
                by_route["hybrid"].append({
                    **hybrid_quality,
                    "latency_ms": lexical_latency + semantic_latency,
                })

        memory_after = adaptive_memory_controller.read_memory_snapshot()
        cgroup_after = adaptive_memory_controller.read_cgroup_snapshot()
        vram_after = _vram_snapshot()
        return {
            "schema_version": 1,
            "model": model,
            "model_digest": identity["digest"],
            "model_size_bytes": identity["size_bytes"],
            "top_k": top_k,
            "document_count": len(corpus),
            "query_count": sum(len(doc["queries"]) for doc in corpus),
            "indexing_latency_ms": {
                "p50": _percentile(index_durations, 0.50),
                "p95": _percentile(index_durations, 0.95),
                "mean": statistics.mean(index_durations) if index_durations else None,
            },
            "routes": {name: _summary(rows) for name, rows in by_route.items()},
            "resources": {
                "rss_before_bytes": rss_before,
                "rss_peak_bytes": _rss_bytes(),
                "host_memory_before": memory_before,
                "host_memory_after": memory_after,
                "agent_cgroup_before": cgroup_before,
                "agent_cgroup_after": cgroup_after,
                "amd_vram_before": vram_before,
                "amd_vram_after": vram_after,
                "amd_vram_measurement_available": bool(vram_before or vram_after),
            },
            "notes": [
                "Marker-based relevance depends on manual labels in the supplied corpus.",
                "P50/P95 are measured on this host and model digest.",
                "VRAM counters are optional kernel telemetry; absence is reported, not estimated.",
                "The benchmark executes local embeddings and should be run on the target Zyphon host.",
            ],
        }
    finally:
        shutil.rmtree(store_root, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", required=True, type=Path, help="Human-labeled retrieval corpus JSON")
    parser.add_argument("--model", required=True, help="Exact Ollama embedding model tag")
    parser.add_argument("--top-k", type=int, default=8)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        corpus = _load_corpus(args.corpus)
        if not 1 <= args.top_k <= 16:
            raise BenchmarkError("benchmark_top_k_invalid")
        report = run_benchmark(corpus, model=args.model, top_k=args.top_k)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(args.output.name + ".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")
        os.chmod(temporary, 0o600)
        os.replace(temporary, args.output)
    except (BenchmarkError, attachment_semantic.SemanticRetrievalError, attachment_store.AttachmentStoreError, RuntimeError, ValueError, OSError) as exc:
        print(str(exc))
        return 2
    print(json.dumps({
        "model_digest": report["model_digest"],
        "routes": report["routes"],
        "output": str(args.output),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
