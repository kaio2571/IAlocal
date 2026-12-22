# GPU-first policy for the five-specialist development pack

Status: implemented in software; physical validation on Zyphon is required.

## Objective

Prefer GPU layer offload for every Ollama specialist, measure actual placement and AMDGPU activity, and release each runner before starting the next stage. CPU/RAM remain valid fallback resources when the model/runtime cannot fit the available VRAM; they must not be selected deliberately for one model while a GPU is available.

## Ollama execution contract

When a GPU is detected through Linux DRM sysfs, every specialist request receives:

```json
{"options": {"num_gpu": -1}}
```

Ollama defines `num_gpu=-1` as automatic placement of as many layers on the GPU as it estimates will fit. This is not a promise that all weights fit or that GPU compute remains busy at 80%. The runtime accounts for its own model, context, workspace and available-memory estimates. The previous Nemotron-specific `num_gpu=0` CPU pin is removed.

When no GPU is detected by the Agent, no GPU override is sent; Ollama retains its own default selection. A telemetry read failure is diagnostic only and cannot block inference.

## Measurements

`gpu_resource_manager.py` uses unprivileged Linux AMDGPU sysfs counters where available:

- `mem_info_vram_total`: device VRAM capacity.
- `mem_info_vram_used`: current device VRAM use.
- `gpu_busy_percent`: kernel-reported GPU engine activity.

After each response, the Agent reads Ollama `GET /api/ps` and calculates `size_vram / size` for the exact resident model. It records that fraction before unloading the runner. The model is then unloaded before the next specialist. Cleanup is attempted after an inference error if the model became resident; it does not send an extra chat request when `/api/ps` confirms the runner never loaded.

Three separate measures are reported:

1. **Model GPU offload percentage** = `size_vram / size * 100`.
2. **System VRAM occupancy percentage** = peak `mem_info_vram_used / mem_info_vram_total * 100` during the stage.
3. **GPU compute activity percentage** = peak/mean `gpu_busy_percent` samples during the stage.

The 80% value is a planning/observation target for VRAM occupancy. It is not represented as a hard GPU-utilization throttle or a guaranteed compute utilization. Small prompts, short generations, model size, KV cache and other GPU processes can all change these percentages.

## Why the five models remain sequential

The pipeline carries dependencies between planning, logic, interface, JavaScript integration and independent audit. The Zyphon's RX 5700 XT has approximately 8 GiB VRAM; keeping multiple different model weights resident concurrently can force additional layers into host RAM, cause OOM, or reduce throughput. The existing lifecycle lease therefore remains exclusive, and each Ollama model is released before the next stage.

Parallel specialists may be added later only behind a measured VRAM admission scheduler that proves the combined weights, KV cache and workspaces fit the live memory budget. This change does not launch all five models concurrently.

## Validation

Automated tests cover sysfs parsing, GPU detection, `num_gpu=-1` on all five specialists, exact `/api/ps` placement ratios, independent activity/occupancy metrics, telemetry failure behavior, and runner cleanup. CI tests do not prove physical utilization on a particular GPU.

The Zyphon acceptance run must capture per-stage:
- Ollama `size_vram` and `size`;
- AMDGPU VRAM used/total and `gpu_busy_percent`;
- host RAM available;
- prompt/output tokens and tokens per second;
- model load and unload duration.

The run is successful when every specialist attempts GPU-first placement, no model is pinned to CPU, the runner lifecycle is clean, and measured offload/VRAM/activity are reported accurately. A workload that does not naturally saturate compute must not be misreported as a GPU failure.

## References

- Ollama API: [List running models](https://github.com/ollama/ollama/blob/main/docs/api.md#list-running-models) documents `/api/ps` and `size_vram`.
- Ollama API source: [docs/api.md](https://github.com/ollama/ollama/blob/main/docs/api.md).
