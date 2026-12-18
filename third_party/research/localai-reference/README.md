# LocalAI reference extraction — IAlocal

**Purpose:** preserve selected upstream implementations and tests as an auditable engineering reference for future IAlocal ports.

**Upstream:** [mudler/LocalAI](https://github.com/mudler/LocalAI)  
**Pinned revision:** `1c855fa68c961ec6245310722d2f6cd3ac160fb6` (investigation snapshot: 2026-12-16)  
**License:** MIT; the original upstream `LICENSE` is included in this directory.  
**Status:** research-only extraction; not linked into the Agent runtime.

## What was extracted

| Capability | Extracted material | Why it matters to IAlocal |
|---|---|---|
| Model watchdog and lifecycle | Watchdog implementation, options, application integration and lifecycle tests | Busy/idle awareness, safe eviction, pinned models and recoverable unload |
| VRAM budgeting | Hard VRAM budget parser and tests | A single enforceable allocation ceiling |
| VRAM estimation | GGUF metadata reader, runtime observations, estimator and tests | Estimate weights/context/runtime memory before loading |
| Memory fitting | Fit policy and node memory-fit implementation | Admission and fit decisions across memory constraints |
| MoE streaming | Header-only I/O/fit policies and C++ tests | Tiered expert placement, prefetch and bounded CPU/GPU caches |
| Paged KV serving | Paged-serving and admission-order patches | Shared KV allocation and bounded admission/prefill |
| Collections and embeddings | Collection backend/service and embedding backend | Persistent knowledge collections and semantic retrieval |
| Reranking | Rerank backend and router | Optional second-stage ordering after candidate retrieval |
| Routing/failover | Memory-aware node routing and distributed failover | Explicit fallback and recovery paths |

The files are preserved as upstream reference material. Their tests are preserved as source evidence, but **they have not been executed as part of IAlocal CI**.

## Important boundaries

- Do not import these Go/C++ files directly into `agent/`; they depend on LocalAI packages, runtime contracts and build assumptions.
- Port algorithms into IAlocal's existing modules instead of creating a second watchdog, memory controller, model registry or context-budget authority.
- The two llama.cpp patches are preserved for study only. Do not apply them to the IAlocal llama.cpp checkout until the exact upstream base revision and patch compatibility are verified.
- The MoE streaming code is not a guarantee of performance on the Zyphon RX 5700 XT. Validate Vulkan/AMDGPU behaviour, RAM/VRAM pressure, disk I/O and cache hit rate physically.
- A semantic index must remain subordinate to source hashes, model identity, embedding-profile identity and the existing context budget.
- Preserve the MIT notice when adapting or redistributing this code. See `LICENSE` and `SOURCE_MANIFEST.json`.

## Relationship to the RAG research pack

The selected code/test snapshots for Qdrant, txtai, Haystack, RAGFlow, Microsoft GraphRAG and LlamaIndex are being tracked separately in [IAlocal PR #364](https://github.com/kaio2571/IAlocal/pull/364), which remains a Draft research PR. This avoids duplicating that corpus here. It is not yet part of `main`.

## Next engineering step

Use `INTEGRATION_MAP.md` and `SOURCE_INDEX.md` to create small first-party ports with focused tests. Promote each feature only after:
1. contract and licence review;
2. unit/property tests and failure-path tests;
3. IAlocal CI on Python 3.10/3.12 and relevant Rust/C++ checks;
4. physical validation on Zyphon (RAM, VRAM, I/O, temperature and recovery);
5. comparative benchmarks against the current IAlocal baseline.
