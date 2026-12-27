# Architecture-aware inference routing

## Objective

Identify the model's computational architecture from local, explicit metadata and expose a backend path that is compatible with the selected task. The resolver is not a model-name classifier and does not import remote model code.

## Detection sources and confidence

1. GGUF header: `general.architecture` and architecture-specific metadata. Confidence: high.
2. Ollama `/api/show`: `model_info.general.architecture`, block/attention/SSM/expert metadata and declared capabilities. Confidence: high.
3. Hugging Face `config.json`: `model_type`, `architectures`, nested text/vision configs and architecture dimensions. Confidence: high.
4. Ollama `/api/tags` family metadata: useful as a fallback identifier, but lacks detailed layer topology. Confidence: medium.
5. Display name only: never used as architecture evidence. Missing metadata remains `unknown`.

The detector treats structural family, modality and task as separate dimensions. A vision-language model can still be dense, MoE or hybrid; image support does not replace the decoder architecture.

## Structural profiles

- Dense Transformer: standard attention KV cache and layer-wise weight placement.
- MoE Transformer: expert-aware weight residency; active experts describe compute per token, not the total resident weight footprint.
- Hybrid linear attention: recurrent/linear-attention state plus KV for full-attention layers.
- Hybrid Mamba/Transformer: recurrent state plus sparse/full-attention KV.
- Hybrid Mamba/Transformer MoE: the previous profile plus routed experts.
- State-space/RWKV: recurrent-state memory, without assuming a conventional KV cache for every block.
- Encoder and encoder-decoder: batch/activation-oriented paths, not automatically treated as causal chat models.
- Diffusion, audio and video: task-specific execution and memory profiles; they are not sent through a text decoder path by assumption.
- Unknown: backend-managed conservative path; no automatic kernel or memory optimization is enabled.

## Runtime routing contract

The planner consumes a task and a list of runtime facts supplied by the caller. Each candidate must state availability and, where relevant, a tested model or supported architecture/family. Results distinguish:

- `selected`: the backend has a model-specific validation/smoke test.
- `candidate_requires_validation`: the backend is available but has not been validated for this model.
- `no_compatible_backend`: no candidate explicitly accepts the architecture/task.
- `task_not_declared`: the model metadata does not advertise the requested task.

Current integration annotates the local Chat inventory:
- Ollama `/api/tags` supplies the light inventory (family, parameter-size and quantization hints). When a user opens one installed model in IA Engine, a read-only `/api/show` request enriches only that selected entry with its architecture ID, layer count, attention dimensions, context, vocabulary and other dimensions Ollama actually reports. This request does not load weights or switch the active runner.
- The resolver labels this selected `model_info` evidence as high confidence; missing fields remain absent. A model family reported by `/api/tags` without `/api/show` remains medium confidence.
- GGUF models exposed by llama.cpp use the inspected GGUF header and retain the existing successful smoke-test evidence.
- RustingStrata remains governed by its own runtime/architecture validation and is not promoted based on a display name.

The existing Chat routes are preserved. The resolver does not silently migrate a running model between Ollama, llama.cpp, RustingStrata or a media runtime.

## Performance policy and measurement

The resolver publishes architecture-specific tuning axes, not guessed values. The backend can benchmark only dimensions meaningful for that architecture:

| Architecture | Relevant dimensions |
|---|---|
| Dense Transformer | GPU layer placement, CPU threads, batch, context, KV precision, Flash Attention |
| MoE | Dense dimensions plus expert residency/cache and routed-expert behavior |
| Linear-attention hybrid | Full-attention layer map, recurrent state, context and batch |
| Mamba/SSM hybrid | Recurrent-state memory, attention subset, expert residency if present |
| Encoder/embedding | Batch size, sequence length, activation memory |
| Diffusion | Resolution, batch, steps, VAE tiling, attention backend |
| Audio/video | Chunking, sequence length, batch and precision |

No setting is changed automatically until that backend/architecture combination has benchmark evidence. A tuning result should record architecture ID/family, runtime and version, model digest, quantization, CPU/GPU placement, context, batch, prompt tokens/s, decode tokens/s, time-to-first-token, peak RAM/VRAM, GPU busy, CPU busy and thermal/power telemetry.

RAM is treated as capacity/residency and page cache, not as GPU compute. CPU/GPU split execution is benchmarked rather than assumed faster, because transfer and synchronization costs can erase the benefit.

## API exposure

`GET /v1/chat/models` adds:
- `architecture_profile`: stable architecture family, traits, confidence and memory strategy.
- `execution_path`: available backend candidate and validation status.

Ollama inference results include the same compact profile and route in the result/metrics for later performance correlation.

## Extending to new architectures

Add metadata aliases or structural markers to `agent/architecture_resolver.py` only when backed by model config/format documentation. Add fixtures from GGUF, Ollama `/api/show` or Hugging Face configs. New runtime support must declare tasks and architecture/family support and provide a successful smoke/benchmark result before it can be marked validated.

## Safety constraints

- Never infer architecture from model display names.
- Never treat active MoE parameters as the total weights needed in memory.
- Never apply standard KV formulas to a recurrent/linear-attention model without its attention-layer topology.
- Never enable Flash Attention, KV quantization, GPU expert caching or backend overrides solely because a profile suggests they may help.
- Unknown architectures keep the existing backend-managed path and require an explicit validation before tuning.
