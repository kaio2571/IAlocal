# Qwen3.5-4B architecture-aware Ollama backend

## Objective

Improve the regular Ollama Chat path for the Qwen3.5-4B hybrid architecture without changing model weights, sampling semantics or quality. The same memory estimator is reusable by other hybrid models when their layer topology and attention dimensions are proven by metadata.

## Verified Qwen3.5-4B topology

The upstream Qwen3.5-4B configuration declares:

- 32 language-model blocks.
- Repeating layout of three Gated DeltaNet blocks followed by one Gated Attention block.
- 24 linear-attention blocks and 8 full-attention blocks.
- Full-attention query heads: 16.
- Full-attention KV heads: 4.
- Full-attention head dimension: 256.
- Linear-attention key heads: 16, value heads: 32, key/value head dimension: 128.
- Native context: 262,144 tokens.

Source: `Qwen/Qwen3.5-4B/config.json` and model card.

The resolver applies the Qwen3.5-4B reference topology only when the metadata fingerprint matches the architecture, 32 blocks, hidden dimension 2,560, 16 attention heads and 4 KV heads. It does not infer architecture from the display name.

## KV accounting correction

For F16 full-attention KV:

`bytes_per_token = 2 (K,V) × 8 full-attention layers × 4 KV heads × 256 head_dim × 2 bytes`

Result: 32,768 bytes/token (32 KiB/token) before allocator overhead; with the current 1.25 planning multiplier: 40 KiB/token.

The prior generic path used all 32 blocks and derived head dimension as hidden_size / query_heads (2,560 / 16 = 160). That was not a valid topology for this hybrid model and overestimated ordinary attention KV by 2.5×.

The Gated DeltaNet recurrent state is context-independent and is not included in the ordinary KV-per-token calculation. It remains explicitly marked as backend-managed until the selected runtime exposes measured fixed-state allocation. GPU/host reserves remain in force.

## Context placement

The Ollama context planner now:

1. Reads one `/api/show` payload and reuses it for architecture, context, and Think capability resolution.
2. Estimates host RAM capacity using the existing AMCS reserves.
3. Reads AMDGPU VRAM telemetry.
4. Uses `/api/ps` placement when available. A GPU-specific context cap is applied only when full GPU residency is reported.
5. Before the model is loaded, optionally projects weight residency from the local Ollama model size with a 15% runtime allowance. This is explicitly marked as a projection, not measured placement.
6. Leaves the GPU cap unasserted when offload is partial or telemetry is unavailable; Ollama remains the layer-placement authority.

KV precision comes from the actual Ollama server environment. This change does not silently enable Q8/Q4 KV or Flash Attention.

## GPU execution policy and thermal guard

Regular Ollama Chat now requests `num_gpu=-1` when a GPU is detected and labelled Edge/Junction/VRAM-temperature telemetry does not report a hot condition. Thresholds are conservative: Junction 95 °C, Edge 85 °C, memory 95 °C. When any readable sensor exceeds its threshold, the Agent does not add the stronger forced-offload option; Ollama's normal scheduler remains authoritative.

The Agent does not change power limits, clocks, fan curves, voltage, or thermal limits.

## Runtime observability

Each Chat request samples read-only AMDGPU sysfs data at a throttled interval and reports:

- GPU busy peak and mean.
- Peak VRAM use and occupancy.
- Edge, Junction and memory temperature peaks, when labelled sensors are available.
- Whether GPU-first offload was requested.
- Architecture family and confidence.
- KV bytes/token, cache precision, attention-layer count and recurrent-state accounting status.
- Whether context was constrained by measured VRAM or projected residency.

GPU busy is compute activity, not proof that model weights are GPU-resident. `ollama ps`/ `/api/ps` placement remains the source for model residency.

## What this change does not claim

- It does not guarantee 100% GPU compute utilization.
- It does not automatically choose a new `num_batch`, `num_ubatch`, Flash Attention mode or KV precision.
- It does not claim an increase in tokens/s before matched hardware benchmarks.
- It does not estimate the DeltaNet state size from unrelated Transformer KV metadata.

## Next benchmark phase on Zyphon

After installation, run a matched baseline and candidate campaign with the same model digest, quantization, prompt, context and output length. Compare prefill tokens/s, decode tokens/s, time-to-first-token, GPU busy, VRAM, host RAM, Junction/Edge temperature and power. Test batch candidates separately, cold and warm cache, and stop tuning when the Junction guard is reached. The current 102 °C report means thermal diagnosis must precede any stress benchmark.
