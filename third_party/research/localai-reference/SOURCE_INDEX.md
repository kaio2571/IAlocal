# Source extraction index — advanced component references

This index records where each selected implementation lives, what was staged, and what is still only a reference.

## 1. LocalAI — resource, runtime and retrieval capabilities

**Repository:** https://github.com/mudler/LocalAI  
**Pinned commit:** `1c855fa68c961ec6245310722d2f6cd3ac160fb6`  
**License:** MIT  
**Status:** source files and upstream tests extracted into this branch under `third_party/research/localai-reference/`.

| Capability | Source paths staged |
|---|---|
| Watchdog / eviction | `pkg/model/watchdog.go`, `watchdog_options.go`, lifecycle/options tests, `core/application/watchdog.go` |
| VRAM budget / estimate | `pkg/vrambudget/budget.go`, `pkg/vram/estimate.go`, `gguf_reader.go`, `runtime.go`, `pkg/model/memory_fit.go`, related tests |
| MoE streaming | `backend/cpp/llama-cpp/moe_stream_io.h`, `moe_stream_policy.h` and C++ tests |
| Paged KV | `backend/cpp/llama-cpp/patches/0002-paged-serving.patch`, `0004-paged-admission-order.patch` |
| Collections / embeddings | `core/services/collections/backend/types.go`, `inprocess.go`, `core/services/collections/service.go`, `core/backend/embeddings.go` |
| Reranking | `core/backend/rerank.go`, `core/services/routing/router/rerank.go` |
| Router memory fit / failover | `core/services/nodes/router_memory_fit.go`, `core/application/failover_distributed.go` |

## 2. Qdrant — vector search, BM25 and fusion

**Repository:** https://github.com/qdrant/qdrant  
**License:** Apache-2.0  
**Status:** curated snapshots in [PR #364](https://github.com/kaio2571/IAlocal/pull/364), not in this branch.

Selected source:
- `lib/segment/src/common/reciprocal_rank_fusion.rs`
- `lib/segment/src/common/score_fusion.rs`
- `lib/collection/src/collection_manager/segments_searcher/bm25.rs`
- `lib/collection/src/collection_manager/segments_searcher/search.rs`
- `lib/segment/tests/integration/bm25_compare.rs`

Use as reference for rank fusion, BM25 implementation details and performance/recall measurement. Keep Apache-2.0 snapshots isolated from the GPL-2-only runtime; independently implement the algorithm or resolve project licensing before direct integration.

## 3. txtai — hybrid embeddings and graph capabilities

**Repository:** https://github.com/neuml/txtai  
**License:** Apache-2.0  
**Status:** curated snapshots in PR #364.

Selected source:
- `src/python/txtai/embeddings/search/hybrid.py`
- `src/python/txtai/pipeline/data/segmentation.py`
- `src/python/txtai/graph/base.py`
- `src/python/txtai/graph/query.py`
- `examples/benchmarks.py`

Use for candidate fusion, segmentation behavior and benchmark design. Treat the saved notebook outputs as upstream historical evidence, not IAlocal benchmark results.

## 4. Haystack — pipeline, reranking and hierarchy

**Repository:** https://github.com/deepset-ai/haystack  
**License:** Apache-2.0  
**Status:** curated snapshots in PR #364.

Selected source:
- `haystack/components/joiners/document_joiner.py`
- `haystack/components/rankers/llm_ranker.py`
- `haystack/components/retrievers/auto_merging_retriever.py`
- `haystack/components/retrievers/in_memory/bm25_retriever.py`
- `haystack/components/retrievers/in_memory/embedding_retriever.py`

Use as reference for document joining, score/rank fusion, candidate reranking and parent/child retrieval.

## 5. RAGFlow — retrieval orchestration and context fit

**Repository:** https://github.com/infiniflow/ragflow  
**License:** Apache-2.0  
**Status:** curated snapshots in PR #364.

Selected source:
- `internal/agent/runtime/retrieval.go`
- `internal/agent/chat/message_fit.go`
- `internal/agent/component/agent_anysearch_budget.go`
- `internal/engine/serenedb/chunk.go`
- `internal/engine/serenedb/search.go`
- retrieval and reranking integration tests

Use as reference for bounded retrieval loops, fitting evidence into context and explicit token budgets. Do not copy Apache-2.0 code into the GPL-2-only runtime without a licensing solution.

## 6. Microsoft GraphRAG — graph construction and global retrieval

**Repository:** https://github.com/microsoft/graphrag  
**License:** MIT  
**Status:** curated snapshots in PR #364.

Selected source:
- `graphrag/index/operations/extract_graph/graph_extractor.py`
- `graphrag/index/operations/cluster_graph.py`
- `graphrag/index/operations/summarize_communities/build_mixed_context.py`
- `graphrag/query/structured_search/local_search/search.py`
- `graphrag/query/structured_search/global_search/search.py`

Use for the knowledge graph research track. The target IAlocal implementation should derive code dependencies from parsers/AST and retain path, revision and line provenance; model-extracted relations remain secondary evidence.

## 7. LlamaIndex — semantic chunking and hierarchical retrieval

**Repository:** https://github.com/run-llama/llama_index  
**License:** MIT  
**Status:** curated snapshots in PR #364.

Selected source:
- `llama_index/core/node_parser/text/semantic_splitter.py`
- `llama_index/core/node_parser/relational/hierarchical.py`
- `llama_index/core/retrievers/fusion_retriever.py`
- `llama_index/core/retrievers/auto_merging_retriever.py`
- `llama_index/core/postprocessor/sbert_rerank.py`

Use for semantic boundaries, parent-child expansion and retrieval fusion. Avoid adopting the entire framework where a small first-party module is sufficient.

## 8. Execution and multimodal projects — adapter-first, no bulk vendoring

| Project | Preferred capability | Current extraction decision |
|---|---|---|
| llama.cpp | GGUF inference, Vulkan/CPU-GPU placement, multimodal projector APIs | Use the pinned LocalAI MoE/paged-KV reference patches plus IAlocal's existing llama.cpp runtime; verify exact base compatibility before applying patches. |
| Ollama | Local model and embedding API | Keep API adapters; no server code copied. |
| RustingStrata | Rust-based GGUF/MoE execution | Preserve as an independent executor; do not duplicate its loader. Validate GPU-specific subgroup requirements separately. |
| ComfyUI | Workflow-based image generation | Adapter/process integration only; no source copied into this GPL-2-only repository. |
| stable-diffusion.cpp | Native local image inference | Existing IAlocal executor remains the integration point; compare runtime behavior and Vulkan support. |
| Qwen3-VL | Vision-language model | Model/runtime integration is separate from source-library extraction; weights in the catalog do not prove Chat vision readiness. |
| Whisper.cpp / faster-whisper / Parakeet | STT | Adapter candidates; source not copied in this tranche. Require PT-BR WER/latency and CPU/Vulkan validation. |
| Piper / Kokoro | TTS | Existing IAlocal integrations are preserved; no upstream runtime is vendored in this tranche. |

## Scope declaration

This extraction is intentionally selective. It captures high-value algorithms and tests for resource governance, MoE/KV, retrieval and routing. It is not a claim that every project named above has been copied or that any extracted file is production-ready. Each integration must pass the promotion gates in `INTEGRATION_MAP.md`.
