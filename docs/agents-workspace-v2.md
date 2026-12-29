# Agents workspace v2

SPDX-License-Identifier: GPL-2.0-only

## Runtime boundaries

- `pages/agents.html` and `assets/agents-responsive.css` own the Agents workspace presentation.
- `assets/agents-runtime.js` owns browser state: shared-model selection, conversation/history, polling, cancellation, artifact preview and generation details.
- `AgentHandler` validates the local HTTP contract and invokes `TeamExecutionController`.
- `TeamExecutionController` owns a request-scoped resource lifecycle around the run.
- `TeamExecutionRuntime` wraps each Ollama inference, applies current GPU placement policy, records telemetry, and owns final unload.
- The runtime also serializes inference calls independently of the orchestrator. Shutdown closes the admission gate, waits for an in-flight generation to finish, then performs one verified unload; concurrent close requests share the same final report.
- `backend/agents/team_planning.py::TeamPlanningService` owns request classification, assignment policy, planner output validation and dependency DAG construction. It delegates concurrency admission to `TeamParallelismPolicy`; model selection remains an injected runtime callback. Its runtime contracts (error type, limits, model pattern and context helpers) are injected by the runtime composition factory; the service does not import `agents_runtime`.
- `backend/agents/team_parallelism.py::TeamParallelismPolicy` calculates safe specialist concurrency from requested/server limits, task count, host RAM/KV estimates, GPU fit, VRAM budget/reserve and runtime headroom. It does not select models or execute inference.
- `backend/agents/team_orchestrator.py::TeamOrchestrator` owns execution scheduling, specialist lifecycle, peer review, artifact routing, checkpoints, recovery and synthesis. It consumes `TeamPlanningService` explicitly and retains a lazy `_TeamOrchestrator` compatibility constructor in `agents_runtime.py`.

## Shared-model execution

All six configured roles use one selected Ollama model. For software work, the Testador de Software runs after the Engenheiro de Software and before the independent Auditor review; dependency barriers enforce this ordering. Interactive HTML is executed in the session-scoped isolated Chromium verifier, with outbound network blocked. The Tester must inspect/read the complete artifact and record real action/assertion checks; the Auditor cannot approve unless the runtime report passed and its SHA-256 matches the current artifact. The same cases run again after an Engineer revision. Static preview never counts as functional testing. The model remains resident between the team's inference stages (`keep_alive=5m`) so the same model is not repeatedly loaded. After synthesis, failure or cooperative cancellation, the controller performs one unload request and verifies absence from Ollama `/api/ps`.

The admission planner distinguishes estimated model weights, estimated weight allocation that may fit in available unpinned VRAM, remaining host-resident weights, KV-cache reserve and runtime headroom. It does not set `num_gpu=0` merely because the complete model does not fit in VRAM. When the thermal/resource policy allows GPU offload, the runtime requests the Ollama GPU-first placement policy; the resulting `size_vram` value in `/api/ps` is treated as the observed placement.

A GPU-offload request is not reported as successful GPU use. Only the placement measured from Ollama is shown as GPU occupancy.

## Memory telemetry semantics

| Measure | Source | Meaning |
|---|---|---|
| System RAM available | `/proc/meminfo: MemAvailable` | Reclaimable host RAM, including reclaimable page cache |
| Ollama runner RSS | `/proc/<pid>/status: VmRSS` | Resident pages attributed to identified runner processes |
| Ollama service RSS | `/proc/<pid>/status: VmRSS` | Resident pages attributed to the `ollama serve` process |
| Ollama service cgroup | cgroup v2 `memory.current` / `memory.stat` | Aggregate service cgroup usage and breakdown |
| Model host residency | `/api/ps: size - size_vram` | Ollama's current estimate of model allocation outside VRAM |
| Model VRAM residency | `/api/ps: size_vram` | Model allocation currently resident in GPU memory |

These counters overlap. Do not sum RSS, cgroup usage and model host residency into one RAM total. Missing process/cgroup observations are presented as unavailable, not zero.

Unload states: `unloaded_verified` means `/api/ps` no longer lists the model; `unload_not_verified` means it still appears resident; `unload_verification_unavailable` means the post-unload observation could not be obtained; `unload_deferred_or_failed` means unload or verification raised an error.

## Composer, Think and attachment contracts

- The Agents composer exposes the same four Think choices as Chat: Off, Normal, Deep and Extended. The selected profile is persisted through the shared settings endpoint; the boolean is passed through TeamExecutionController and TeamExecutionRuntime to every Ollama inference in planning, specialist work, audit and synthesis. Effective reasoning still depends on the Ollama model/template metadata.
- File selection reuses the Chat binary upload API and BinaryAttachmentUploadManager: 4 MiB chunks, SHA-256 per chunk, final SHA-256 verification, conversation ownership checks and atomic publication. Existing service limits remain authoritative: 100 MiB per file, 250 MiB reserved per conversation, up to 10 attachments and 24-hour expiry for unfinished upload sessions.
- The Agents endpoint does not trust attachment IDs supplied by the browser. It asks attachment_processor.prepare_full_context() to verify ownership, inspect/extract the source and enforce the complete context budget. Content is passed into the team as untrusted reference data, never executed; system-level attachment rules are applied to planner, specialists, auditor and synthesis. Context overflow rejects the request rather than silently truncating file content.
- A new conversation ID is generated before its first attachment upload. The new_conversation flag permits first creation but also resolves an existing ID on retry, avoiding a second conversation record when an upload or response is retried.
- Tokens/s is calculated from the sum of Ollama eval_count divided by the sum of eval_duration_ns across completed inferences. While the team is active, the display uses completed stage measurements; after the controller closes the run, the lifecycle report provides the weighted session aggregate. This is observed generation throughput, not a real-time estimate of GPU kernel utilization.

## Validation

The CI suite runs Python 3.10 and 3.12 unit suites, lifecycle tests for partial offload/unload/cgroup separation/failure persistence, weighted token-throughput tests, Think propagation tests, attachment ownership/context tests, browser contracts for the composer controls and responsive dock geometry, and the existing shared-agent scenario and runtime benchmark campaigns.

CI does not establish Vulkan offload on a particular AMD device. Physical validation on the target machine must compare `/api/ps size_vram`, GPU telemetry, `MemAvailable`, runner RSS and post-unload `/api/ps` absence.