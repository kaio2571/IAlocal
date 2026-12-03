# Adaptive Token & Context Manager

Status: implementation proposal in review. Local Ollama adapter only.

## Behavior

- Normal chat explicitly sends `num_ctx` and `num_predict` rather than inheriting implicit Ollama defaults.
- The selected context is obtained from the existing `/api/show` metadata and conservative host-memory planner; unknown metadata falls back to the existing 4,096-token context.
- Context is bounded to 2,048–16,384 tokens. This release intentionally does not raise the 16K ceiling until GPU/VRAM telemetry and host validation are available.
- Default output reserve is 2,048 tokens; generated-file output is bounded to 4,096 tokens instead of unbounded `num_predict=-1`.
- Attachment planning reserves 2,048 output tokens and retains full-context/Deep Inspection behavior without silent truncation.
- Explicit caller options are preserved, but context/output bounds are enforced.

## Limits and follow-up

The byte-based attachment estimator is not a model tokenizer. The current resource planner primarily uses available host memory and model architecture metadata; it does not yet have a validated AMD VRAM/KV-cache measurement. The selected context is therefore a conservative planning value, not a guarantee that every model can allocate it. The next stage should add tokenizer-aware counting where available, GPU/VRAM telemetry, and empirical per-model calibration before increasing the ceiling.

## Verification

Run `python -m unittest tests.test_adaptive_token_manager` from the repository root and the full CI suite. Hardware validation remains required on a supported local Ollama host.
