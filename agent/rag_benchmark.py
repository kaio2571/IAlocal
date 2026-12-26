#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Deterministic synthetic regression benchmark for the IAlocal RAG pipeline.

Compares 4 retrieval configurations on a built-in synthetic multilingual corpus
(Portuguese + English + Python/JS code + near-duplicate distractors):
1. BM25-only
2. Contextual BM25 (Anthropic Contextual Retrieval headers)
3. Hybrid RRF (BM25 + Dense Semantic Vector + Cormack et al. 2009 RRF)
4. Hybrid + Contextual + MMR + Lost-in-the-Middle (full IAlocal Pro RAG)

Measures regression metrics (not production retrieval quality): Recall@3, Recall@5, MRR, nDCG@5, Unique-Topic Diversity@5,
Edge-Position Hit@2 (Liu et al. TACL 2024), and Latency (ms) in <2 seconds.
"""
from __future__ import annotations

import json
import math
import re
import time
import unicodedata
from collections import Counter
from typing import Any

import rag_chunking
import rag_reranker
import retrieval_fusion

_TOKEN_RE = re.compile(r"[a-z0-9_]{2,}")

# Semantic concept axes used for deterministic offline dense embeddings
# (represents cross-lingual semantic alignment where lexical BM25 misses paraphrases).
_CONCEPT_AXES: tuple[tuple[str, ...], ...] = (
    ("gpu", "vram", "amdgpu", "vulkan", "placa", "video", "offload", "layers", "thermal", "temperatura"),
    ("rag", "retrieval", "bm25", "rrf", "fusion", "hnsw", "semantic", "embedding", "vector", "vetor", "busca"),
    ("security", "seguranca", "origin", "csrf", "loopback", "bearer", "token", "sandbox", "systemd", "auth"),
    ("download", "sha256", "manifest", "atomic", "rollback", "integrity", "integridade", "huggingface", "part"),
    ("mcp", "jsonrpc", "stdio", "tool", "resource", "protocol", "openai", "completions", "sse", "stream"),
    ("chunk", "ast", "python", "parser", "context", "header", "overlap", "markdown", "codigo", "funcao"),
    ("memory", "memoria", "conversation", "conversa", "history", "historico", "sqlite", "fts5", "recency"),
    ("voice", "voz", "piper", "kokoro", "tts", "audio", "avatar", "vrm", "openani", "speech"),
)


def _norm_tokens(text: str) -> list[str]:
    expanded = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(text or ""))
    norm = unicodedata.normalize("NFKD", expanded.replace("_", " "))
    stripped = "".join(ch for ch in norm if not unicodedata.combining(ch)).lower()
    return _TOKEN_RE.findall(stripped)


def _deterministic_dense_vector(text: str) -> list[float]:
    """Deterministic L2-normalized semantic vector over concept + character-trigram space."""
    tokens = _norm_tokens(text)
    counts = Counter(tokens)
    vec = [0.0] * (len(_CONCEPT_AXES) + 16)
    for axis_idx, keywords in enumerate(_CONCEPT_AXES):
        score = 0.0
        for kw in keywords:
            if kw in counts:
                score += 1.0 + math.log1p(counts[kw])
            else:
                # Partial stem overlap for PT/EN morphological variants
                for tok in counts:
                    if len(kw) >= 4 and (tok.startswith(kw[:4]) or kw.startswith(tok[:4])):
                        score += 0.45
        vec[axis_idx] = score
    # Add low-weight hashed token features for fine-grained discrimination
    for tok, cnt in counts.items():
        bucket = (sum(ord(c) * (i + 1) for i, c in enumerate(tok)) % 16)
        vec[len(_CONCEPT_AXES) + bucket] += 0.15 * math.log1p(cnt)
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 0.0:
        return vec
    return [v / norm for v in vec]


def build_corpus() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return a deterministic synthetic corpus for regression tests, not a production-quality evaluation set."""
    raw_docs = [
        # --- Topic: GPU / Thermal / VRAM ---
        ("doc_gpu_1", "agent/gpu_resource_manager.py", "python", "def ollama_inference_options", "gpu_thermal",
         "def ollama_inference_options(snapshot):\n    if junction >= 95 or edge >= 85:\n        return {}\n    return {'num_gpu': -1}"),
        ("doc_gpu_dup1", "docs/notes/gpu_copy_a.md", "markdown", "GPU Notes Copy A", "gpu_thermal",
         "Se a temperatura junction passar de 95 C ou edge de 85 C, nao forcar num_gpu=-1 no Ollama."),
        ("doc_gpu_dup2", "docs/notes/gpu_copy_b.md", "markdown", "GPU Notes Copy B", "gpu_thermal",
         "Quando junction >= 95 C ou edge >= 85 C, evitar offload forcado num_gpu=-1 no Ollama."),
        ("doc_gpu_2", "agent/llama_cpp_runtime.py", "python", "def _write_runtime_unit", "gpu_llama",
         "arguments = ['--ctx-size', str(context_size), '--n-gpu-layers', str(gpu_layers), '--no-kv-offload']"),
        # --- Topic: Security / CSRF / Auth ---
        ("doc_sec_1", "agent/openai_compat.py", "python", "def authorize_api_request", "security_csrf",
         "if not handler._host_allowed(): return 403\nif origin and not handler._origin_allowed(): return 403\nif configured_key: check hmac.compare_digest(provided, configured_key)"),
        ("doc_sec_dup", "docs/notes/security_copy.md", "markdown", "Security Copy", "security_csrf",
         "Check host_allowed and origin_allowed (return 403 on evil Origin) and verify Bearer token via hmac.compare_digest."),
        ("doc_sec_2", "agent/ialocal_agent.py", "python", "def execute_python_sandbox", "security_sandbox",
         "systemd-run --user --scope -p PrivateNetwork=yes -p MemoryMax=256M isolates user Python snippets."),
        # --- Topic: Artifact Integrity / Atomic Publish ---
        ("doc_int_1", "agent/artifact_integrity.py", "python", "def stage_and_publish_file", "integrity_atomic",
         "Writes to .part file, streams SHA-256, fsyncs, backs up previous file, and calls os.replace for atomic publish."),
        ("doc_int_dup", "docs/notes/integrity_copy.md", "markdown", "Integrity Copy", "integrity_atomic",
         "Stage download to .part, compute streaming SHA-256, fsync and call os.replace atomically."),
        ("doc_int_2", "agent/artifact_integrity.py", "python", "def rollback_file", "integrity_rollback",
         "Restores .ialocal-prev backup atomically via os.replace and updates the .ialocal-manifest.json sidecar."),
        # --- Topic: MCP & OpenAI Gateway ---
        ("doc_mcp_1", "agent/mcp_server.py", "python", "class MCPServer", "mcp_protocol",
         "Handles JSON-RPC 2.0 methods initialize, ping, tools/list, tools/call, resources/list, resources/read over stdio and HTTP /v1/mcp."),
        ("doc_mcp_2", "agent/openai_compat.py", "python", "def handle_chat_completions", "openai_sse",
         "Streams Server-Sent Events data: chat.completion.chunk with reasoning_content and terminates with data: [DONE]."),
        # --- Topic: RAG / Fusion / Calibration ---
        ("doc_rag_1", "agent/retrieval_fusion.py", "python", "def reciprocal_rank_fusion", "rag_rrf",
         "score(d) = sum(weight_i / (k + rank_i(d))) with default k=60 fusing lexical BM25 and semantic HNSW routes."),
        ("doc_rag_2", "agent/embedding_threshold_calibration.py", "python", "def choose_threshold", "rag_calibration",
         "Calibrates relevance threshold on labeled pairs and validates precision >= 0.90 on a disjoint validation set with Wilson CI."),
        ("doc_rag_3", "agent/rag_reranker.py", "python", "def mmr_select", "rag_mmr",
         "Maximal Marginal Relevance balances query relevance against max similarity to already selected chunks to remove duplicates."),
        ("doc_rag_4", "agent/rag_reranker.py", "python", "def reorder_lost_in_the_middle", "rag_litm",
         "Places top-ranked evidence at the beginning and end of the prompt context to counter middle-context attention decay."),
        # --- Topic: AST Chunking & Contextual Retrieval ---
        ("doc_ast_1", "agent/rag_chunking.py", "python", "def _chunk_python_ast", "chunking_ast",
         "Uses stdlib ast.parse to split Python modules by ClassDef, FunctionDef and AsyncFunctionDef preserving decorators and line ranges."),
        ("doc_ast_2", "agent/rag_chunking.py", "python", "def build_contextual_header", "chunking_ctx",
         "Prepends deterministic path, language, parent symbol and line range so short chunks remain unambiguous for BM25 and embeddings."),
        # --- Topic: Conversation Memory ---
        ("doc_mem_1", "agent/conversation_memory.py", "python", "class ConversationStore", "memory_fts",
         "SQLite WAL store with FTS5 unicode61 remove_diacritics 2 and rebuildable float32 cosine embeddings."),
        ("doc_mem_2", "agent/conversation_memory.py", "python", "def should_retrieve", "memory_gating",
         "Adaptive RAG gate triggers memory lookup on past references or project queries while abstaining on simple greetings."),
        # --- Topic: Voice & Avatar ---
        ("doc_vox_1", "agent/voice_install_manager.py", "python", "class VoiceInstallManager", "voice_tts",
         "Prepares, benchmarks, and activates local Piper ONNX and Kokoro.cpp text-to-speech voices."),
        ("doc_vox_2", "assets/avatar/avatar-renderer.mjs", "javascript", "class AvatarRenderer", "avatar_vrm",
         "Renders VRM 1.0 facial expressions and audio-synchronized lip motion in Three.js."),
        # --- Ambiguous short code chunks (where Contextual Header disambiguates!) ---
        ("doc_short_1", "agent/routes_system.py", "python", "def handle_openapi", "openapi_route",
         "return handler._json(200, registry.openapi_spec(version=agent_mod.VERSION))"),
        ("doc_short_2", "agent/codehub_approval.py", "python", "def decide_approval", "codehub_approval",
         "return self._record_decision(approval_id, approved=bool(decision))"),
    ]

    docs: list[dict[str, Any]] = []
    for doc_id, path, lang, symbol, topic, content in raw_docs:
        header = rag_chunking.build_contextual_header(
            path=path, language=lang, symbol=symbol, line_start=1, line_end=20
        )
        contextual = f"{header}\n{content}"
        docs.append({
            "id": doc_id,
            "path": path,
            "language": lang,
            "symbol": symbol,
            "topic": topic,
            "content": content,
            "contextual_content": contextual,
            "vector_raw": _deterministic_dense_vector(content),
            "vector_ctx": _deterministic_dense_vector(contextual),
        })

    queries = [
        {
            "query": "Como proteger a placa de video contra superaquecimento no offload?",
            "relevant": {"doc_gpu_1", "doc_gpu_2"},
        },
        {
            "query": "How does browser CSRF protection and API key validation work?",
            "relevant": {"doc_sec_1"},
        },
        {
            "query": "Como isolar execucao de codigo Python do usuario sem rede?",
            "relevant": {"doc_sec_2"},
        },
        {
            "query": "Publicacao atomica de modelo com verificacao SHA256 e rollback seguro",
            "relevant": {"doc_int_1", "doc_int_2"},
        },
        {
            "query": "Quais metodos JSON-RPC o servidor MCP expoe em stdio e HTTP?",
            "relevant": {"doc_mcp_1"},
        },
        {
            "query": "Streaming SSE compativel com OpenAI chat completions e reasoning",
            "relevant": {"doc_mcp_2"},
        },
        {
            "query": "Formula do Reciprocal Rank Fusion para combinar busca lexical e vetorial",
            "relevant": {"doc_rag_1"},
        },
        {
            "query": "Como eliminar trechos duplicados mantendo relevancia na busca?",
            "relevant": {"doc_rag_3"},
        },
        {
            "query": "Evitar perda de atencao no meio do contexto longo do LLM",
            "relevant": {"doc_rag_4"},
        },
        {
            "query": "Dividir arquivos Python por classes e funcoes usando AST",
            "relevant": {"doc_ast_1"},
        },
        {
            "query": "Qual rota em routes_system gera a especificacao OpenAPI?",
            "relevant": {"doc_short_1"},
        },
        {
            "query": "Sintese de voz local com Piper ONNX e animacao facial VRM",
            "relevant": {"doc_vox_1", "doc_vox_2"},
        },
    ]
    return docs, queries


def _bm25_rank(docs: list[dict[str, Any]], query: str, *, text_key: str) -> list[dict[str, Any]]:
    q_tokens = list(dict.fromkeys(_norm_tokens(query)))
    if not q_tokens:
        return []
    doc_counters = [Counter(_norm_tokens(d[text_key])) for d in docs]
    df = Counter()
    total_len = 0
    for c in doc_counters:
        total_len += max(1, sum(c.values()))
        for tok in q_tokens:
            if c.get(tok, 0):
                df[tok] += 1
    avg_len = max(1.0, total_len / max(1, len(docs)))
    n_docs = len(docs)
    scored: list[dict[str, Any]] = []
    for doc, counts in zip(docs, doc_counters):
        dlen = max(1, sum(counts.values()))
        score = 0.0
        for tok in q_tokens:
            tf = counts.get(tok, 0)
            if not tf:
                continue
            idf = math.log(1.0 + (n_docs - df[tok] + 0.5) / (df[tok] + 0.5))
            score += idf * (tf * 2.2) / (tf + 1.2 * (0.25 + 0.75 * dlen / avg_len))
        if score > 0.0:
            scored.append({**doc, "candidate_id": doc["id"], "score": score})
    scored.sort(key=lambda it: it["score"], reverse=True)
    return scored


def _dense_rank(docs: list[dict[str, Any]], query: str, *, vector_key: str) -> list[dict[str, Any]]:
    q_vec = _deterministic_dense_vector(query)
    scored: list[dict[str, Any]] = []
    for doc in docs:
        d_vec = doc[vector_key]
        sim = sum(a * b for a, b in zip(q_vec, d_vec))
        if sim > 0.15:
            scored.append({**doc, "candidate_id": doc["id"], "score": sim, "vector": d_vec})
    scored.sort(key=lambda it: it["score"], reverse=True)
    return scored


def _metrics_for_ranking(ranked: list[dict[str, Any]], relevant: set[str], k: int = 5) -> dict[str, float]:
    top_k = ranked[:k]
    top_3 = ranked[:3]
    ids_k = [item["id"] for item in top_k]
    ids_3 = [item["id"] for item in top_3]
    recall_3 = len(set(ids_3) & relevant) / max(1, len(relevant))
    recall_5 = len(set(ids_k) & relevant) / max(1, len(relevant))

    mrr = 0.0
    for rank, doc_id in enumerate(ids_k, start=1):
        if doc_id in relevant:
            mrr = 1.0 / rank
            break

    dcg = sum((1.0 / math.log2(rank + 1)) for rank, doc_id in enumerate(ids_k, start=1) if doc_id in relevant)
    idcg = sum((1.0 / math.log2(rank + 1)) for rank in range(1, min(k, len(relevant)) + 1))
    ndcg_5 = dcg / idcg if idcg > 0 else 0.0

    # Diversity@5: fraction of unique topics among top-5 results (1.0 = zero near-duplicate waste)
    topics = [item["topic"] for item in top_k]
    diversity_5 = (len(set(topics)) / len(topics)) if topics else 0.0

    # Edge-Position Hit: whether a relevant document occupies start (index 0) or end (index -1)
    edge_hit = 1.0 if top_k and (top_k[0]["id"] in relevant or top_k[-1]["id"] in relevant) else 0.0

    return {
        "recall_at_3": recall_3,
        "recall_at_5": recall_5,
        "mrr": mrr,
        "ndcg_at_5": ndcg_5,
        "diversity_at_5": diversity_5,
        "edge_hit": edge_hit,
    }


def run_benchmark() -> dict[str, Any]:
    docs, queries = build_corpus()

    def eval_mode(name: str, fn, *, apply_litm: bool = False) -> dict[str, Any]:
        started = time.perf_counter()
        totals = Counter()
        for case in queries:
            ranked = fn(case["query"])
            m = _metrics_for_ranking(ranked, case["relevant"], k=5)
            if apply_litm and len(ranked) > 2:
                prompt_order = rag_reranker.reorder_lost_in_the_middle(ranked[:5])
                m["edge_hit"] = (
                    1.0 if (prompt_order[0]["id"] in case["relevant"] or prompt_order[-1]["id"] in case["relevant"])
                    else 0.0
                )
            for key, value in m.items():
                totals[key] += value
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        n = max(1, len(queries))
        return {
            "mode": name,
            "recall_at_3": round(totals["recall_at_3"] / n, 4),
            "recall_at_5": round(totals["recall_at_5"] / n, 4),
            "mrr": round(totals["mrr"] / n, 4),
            "ndcg_at_5": round(totals["ndcg_at_5"] / n, 4),
            "diversity_at_5": round(totals["diversity_at_5"] / n, 4),
            "edge_hit": round(totals["edge_hit"] / n, 4),
            "avg_latency_ms": round(elapsed_ms / n, 3),
        }

    def mode_bm25(q: str) -> list[dict[str, Any]]:
        return _bm25_rank(docs, q, text_key="content")[:5]

    def mode_ctx_bm25(q: str) -> list[dict[str, Any]]:
        return _bm25_rank(docs, q, text_key="contextual_content")[:5]

    def mode_hybrid_rrf(q: str) -> list[dict[str, Any]]:
        lex = _bm25_rank(docs, q, text_key="content")
        sem = _dense_rank(docs, q, vector_key="vector_raw")
        return retrieval_fusion.reciprocal_rank_fusion(
            [lex, sem], candidate_key="candidate_id", rank_constant=60, limit=5
        )

    def mode_full_pro(q: str) -> list[dict[str, Any]]:
        lex = _bm25_rank(docs, q, text_key="contextual_content")
        sem = _dense_rank(docs, q, vector_key="vector_ctx")
        fused = retrieval_fusion.reciprocal_rank_fusion(
            [lex, sem], candidate_key="candidate_id", rank_constant=60, limit=12
        )
        # Attach dense vector for MMR cosine diversification
        return rag_reranker.mmr_select(
            fused, 5, lambda_mult=0.75, text_key="content", score_key="fusion_score", vector_key="_none"
        )

    results = [
        eval_mode("1. BM25-only (baseline)", mode_bm25),
        eval_mode("2. Contextual BM25 (Anthropic 2024)", mode_ctx_bm25),
        eval_mode("3. Hybrid RRF (BM25 + Dense)", mode_hybrid_rrf),
        eval_mode("4. Hybrid + Contextual + MMR + Lost-in-the-Middle", mode_full_pro, apply_litm=True),
    ]
    return {
        "corpus_documents": len(docs),
        "queries_evaluated": len(queries),
        "results": results,
    }


def main() -> int:
    report = run_benchmark()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
