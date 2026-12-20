# Integration map — upstream reference to IAlocal

This is a porting map, not a claim that the upstream implementations are already integrated.

## Priority 0 — Resource admission and lifecycle

| Upstream reference | Existing IAlocal anchor | Porting target |
|---|---|---|
| `pkg/model/watchdog.go`, `watchdog_options.go`, `core/application/watchdog.go` | `agent/model_runtime_lifecycle.py`, `agent/experimental_runtime_manager.py` | Extend the existing serialized lifecycle with busy/idle state, pinning, idle timeout, safe eviction and rollback. |
| `pkg/vrambudget/budget.go` | `agent/adaptive_memory_controller.py`, `agent/chat_context_budget.py` | Add a hard VRAM ceiling enforced by the existing resource authority; do not introduce a parallel controller. |
| `pkg/vram/estimate.go`, `gguf_reader.go`, `runtime.go`, `pkg/model/memory_fit.go`, `router_memory_fit.go` | `agent/gguf_inspector.py`, `agent/llama_cpp_runtime.py`, AMCS | Calibrate preflight by weights, context/KV, runtime overhead and current free memory; compare estimate with telemetry after load. |

**Required invariants:** no eviction of a busy model; no simultaneous conflicting load/unload; no optimistic release accounting; no load if the hard cap would be exceeded; failed replacement restores the prior usable state.

## Priority 1 — MoE streaming and KV admission

| Upstream reference | Existing IAlocal anchor | Porting target |
|---|---|---|
| `moe_stream_io.h`, `moe_stream_policy.h` and their unit tests | Existing Qwen3-Next lazy expert loader; `agent/llama_cpp_runtime.py`; `agent/rustingstrata_runtime.py` | Prototype tiered expert cache, prefetch policy, replacement and telemetry without replacing the current loader. |
| `0002-paged-serving.patch`, `0004-paged-admission-order.patch` | `agent/chat_context_budget.py`, llama.cpp server lifecycle | Isolated compatibility experiment for shared KV pool, token admission and prefill budget. |

**Hardware gate:** verify the exact llama.cpp base commit, compile flags and Vulkan path. Run on the RX 5700 XT and compare CPU fallback, disk reads, page faults, cache hit rate, TTFT, tokens/s, RAM/VRAM peak and recovery. Paged KV changes allocation/admission; it does not make total context memory free.

## Priority 1 — Knowledge collections and retrieval quality

| Upstream reference | Existing IAlocal anchor | Porting target |
|---|---|---|
| `core/services/collections/backend/types.go`, `inprocess.go`, `core/services/collections/service.go` | `agent/attachment_store.py`, `agent/attachment_intelligence.py` | Governed knowledge-library abstraction: collection, document revision, metadata, lifecycle and deletion. |
| `core/backend/embeddings.go` | `agent/attachment_semantic.py` | Generalize model/profile-aware local embedding provider contract; pin model revision and embedding profile. |
| `core/backend/rerank.go`, `core/services/routing/router/rerank.go` | `agent/retrieval_fusion.py`, `agent/attachment_processor.py` | Optional bounded reranker after lexical/vector candidate generation and RRF. Preserve source locators and abstention. |

For the RAG peer implementations, use the separate PR #364 research corpus:
- Qdrant: reciprocal-rank fusion, BM25 and comparison harness.
- txtai: hybrid ranking and segmentation.
- Haystack: document joiner, reranking and auto-merging.
- RAGFlow: retrieval orchestration, message fit and context budgets.
- Microsoft GraphRAG: graph extraction, clustering, local/global retrieval.
- LlamaIndex: semantic splitter, hierarchical nodes and fusion retrieval.

These upstream snapshots are references, not runtime dependencies. Apache-2.0 source must not be copied into the GPL-2-only IAlocal runtime without resolving the licensing incompatibility; port algorithmic ideas independently where appropriate.

## Priority 2 — Routing and failover

| Upstream reference | Existing IAlocal anchor | Porting target |
|---|---|---|
| `core/services/nodes/router_memory_fit.go`, `core/application/failover_distributed.go` | `agent/experimental_runtime_manager.py`, `agent/model_runtime_lifecycle.py`, provider adapters | Capability-aware local routing and explicit failover between compatible local executors. |

Fallback must not silently replace a model with a different capability, context, quantization or quality. Every route change must report the selected executor/model and reason.

## Not a direct source-port target

- **Ollama:** keep using its local APIs through IAlocal's own adapter; do not vendor the server.
- **RustingStrata:** retain as an independently versioned executor; do not duplicate its loader. Validate its hardware-specific Vulkan constraints separately.
- **ComfyUI:** maintain a process/API adapter. The project is separately licensed; no source is copied into this GPL-2-only repository.
- **Piper/Kokoro/Whisper.cpp/Parakeet:** integrate through isolated engine adapters and explicit model/runtime capability checks. No unreviewed upstream implementation is copied in this extraction.
- **Stable Diffusion.cpp:** retain its executor adapter; compare its Vulkan runtime and model compatibility without replacing ComfyUI integration.

## Promotion gates

1. Licence/provenance checked per file and dependency.
2. Unit, property and concurrency tests; deterministic failure injection.
3. No duplicate authority for memory, lifecycle, context budget or permissions.
4. Reproducible benchmark against the current IAlocal implementation.
5. Physical Zyphon validation, including cold/warm load, contention, unload and failed-load recovery.
6. Feature remains opt-in until its quality/performance benefit is demonstrated.
