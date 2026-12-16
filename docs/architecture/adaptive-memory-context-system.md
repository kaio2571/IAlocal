# Adaptive Memory & Context System (AMCS)

Status: first shared planning layer integrated in software; physical calibration remains pending.

## Objective

Use one capacity policy for Ollama, llama.cpp and RustingStrata while preserving executor-specific application and verification. The AMCS module plans capacity; it does not allocate KV memory or run inference.

Implementation: `agent/adaptive_memory_controller.py`.

## Shared policy

- Target KV budget: 40% of the current Linux `MemAvailable`.
- Default host reserve: 1.5 GiB.
- The safe KV ceiling is the minimum of the 40% target, host headroom after reserve and non-KV working set, and any known runtime/cgroup headroom.
- Swap is reported but never added to available RAM.
- RAM and VRAM are separate resources.
- Context is rounded down to a supported executor tier and bounded by the model's native context, executor limit and application limit.
- If no valid minimum tier fits, the planner returns `blocked`; it does not force a minimum context above the budget.
- All byte estimates are labelled estimates until verified against runtime telemetry.

The planner exposes `read_memory_snapshot()`, `read_cgroup_snapshot()`, `estimate_kv_bytes_per_token()`, `calculate_kv_budget()` and `plan_context()`.

## Cgroup interpretation

`read_cgroup_snapshot()` reads cgroup-v2 `memory.current`, `memory.high`, `memory.max`, `memory.events` and memory PSI for the current process. This snapshot must only constrain an executor that shares that cgroup.

- `memory.max` is a hard ceiling.
- `memory.high` is a soft reclaim/pressure threshold, not a hard capacity.
- Event counters and PSI are diagnostics; historical pressure events are not treated as proof of current exhaustion.
- llama.cpp's managed systemd service has a separate planned `MemoryMax`, which is passed into the shared budget explicitly.
- Ollama is externally managed; the Agent does not claim to control its service cgroup or pin its KV cache to host RAM.

## KV estimation

For conventional attention, the estimator uses:

```text
KV bytes/token = 2 × layers × KV heads × head dimension × bytes/element × overhead
```

The factor 2 represents K and V. Current approximate element storage:

| Cache type | Estimated bytes/element |
|---|---:|
| F16 / BF16 | 2.0 |
| Q8 | 1.0625 |
| Q5 | 0.6875 |
| Q4 | 0.5625 |

The quantized values include approximate block-scale overhead. These are planning values, not a guarantee of the backend's exact cache layout. Unknown metadata uses an explicit conservative fallback of 128 KiB per token.

Hybrid/recurrent architectures must provide their attention-layer count and reserve recurrent state separately. The Qwen3-Next llama.cpp profile retains its architecture-specific attention + recurrent-state model.

## Executor integration

| Executor | Context tiers | KV policy | Current boundary |
|---|---|---|---|
| Ollama | 2K / 4K / 8K / 16K | AMCS 40% of MemAvailable; precision read from Ollama server environment, default F16 | Native metadata and Ollama's own server limits remain authoritative |
| llama.cpp | 512 / 1K / 2K / 4K / 8K | AMCS 40%, with managed runtime memory ceiling; host KV, no KV offload | Automatic recommendation tries largest supported tier down to smallest; 8K remains the current software ceiling |
| RustingStrata | 2K / 4K | AMCS 40%, Q8 estimate, current Agent cgroup when shared | 4K remains the maximum until backend telemetry and physical tests justify expansion |

The RustingStrata launcher persists the selected `context_tokens` and capacity plan in its managed server state. The chat adapter reads that effective value for prompt admission. It no longer assumes a fixed window that may differ from the running server.

Ollama's resolver uses model architecture metadata and the configured cache precision. If the metadata/API cannot be read, the existing conservative 4K fallback is retained. If a valid metadata snapshot proves that even 2K does not fit, the planner blocks the request.

llama.cpp's `preflight()` continues to validate an explicitly requested context. `recommend_profile()` can receive a separate `max_context_size` ceiling and tries supported candidates from largest to smallest. The endpoint defaults this ceiling to the existing 8K backend maximum.

## Chat admission and attachments

`chat_context_budget.py` remains the final shared admission gate. It verifies:

```text
estimated prompt + output reserve + instruction margin <= active context
```

Its current application ceiling remains 16,384 tokens, with a 4,096-token output ceiling and a default 256-token instruction margin. Its UTF-8 byte estimator is explicitly heuristic, not a model tokenizer.

Attachment preparation receives the Ollama context resolver where that backend is used. Existing upload, extraction and Deep Inspection limits are unchanged in this phase.

## Scope deliberately not changed

Artifact persistence and chat history are a separate data-lifecycle concern. This AMCS integration does not change `assets/app.js`, `artifact_workspace.py` or `artifact_editing.py`. The Artifact Workspace remains the persistence foundation; a later change should switch history to immutable artifact references and retrieve source code only for explicit inspection/editing.

## Validation gates

Automated tests must prove:

1. The 40% target is calculated from `MemAvailable`, not `MemTotal` or swap.
2. Host reserve, non-KV working set and known cgroup limits can only reduce the KV budget.
3. F16 and quantized cache estimates differ and unknown metadata takes a conservative fallback.
4. The selected context is the largest supported tier below native, backend, application and memory limits.
5. If the minimum supported context does not fit, the planner blocks instead of forcing it.
6. RustingStrata's stored effective context and Chat admission agree.
7. llama.cpp automatic recommendation tests higher candidates before falling back to smaller candidates.

Software CI does not replace the Zyphon physical validation. Before expanding the current backend ceilings, measure effective KV/RSS, cgroup memory, page faults, VRAM, latency and stability under real inference.
