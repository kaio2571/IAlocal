# Agents workspace v2

SPDX-License-Identifier: GPL-2.0-only

## Runtime boundaries

- `pages/agents.html` and `assets/agents-responsive.css` own the Agents workspace presentation.
- `assets/agents-runtime.js` owns browser state: shared-model selection, conversation/history, polling, cancellation, artifact preview and generation details.
- `AgentHandler` validates the local HTTP contract and invokes `TeamExecutionController`.
- `TeamExecutionController` owns a request-scoped resource lifecycle around the run.
- `TeamExecutionRuntime` wraps each Ollama inference, applies current GPU placement policy, records telemetry, and owns final unload.
- `_TeamOrchestrator` owns planning, dependency scheduling, specialist execution, peer review, artifact routing and synthesis. `AgentWorkspace` remains the persistence/profile/memory boundary and delegates the team workflow to this orchestrator.

## Shared-model execution

All five configured roles use one selected Ollama model and run sequentially. The model remains resident between the team's inference stages (`keep_alive=5m`) so the same model is not repeatedly loaded. After synthesis, failure or cooperative cancellation, the controller performs one unload request and verifies absence from Ollama `/api/ps`.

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

## Validation

The CI suite runs Python 3.10 and 3.12 unit suites, lifecycle tests for partial offload/unload/cgroup separation/failure persistence, browser contracts for responsive dock geometry and history/artifact integration, and the existing shared-agent scenario and runtime benchmark campaigns.

CI does not establish Vulkan offload on a particular AMD device. Physical validation on the target machine must compare `/api/ps size_vram`, GPU telemetry, `MemAvailable`, runner RSS and post-unload `/api/ps` absence.