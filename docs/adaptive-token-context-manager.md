# Adaptive Token & Context Manager

Status: implemented na branch de consolidação do IAlocal; adaptador apenas para Ollama local. O workflow executa os testes específicos deste módulo em Python 3.10 e 3.12. Calibração de recursos no Zyphon permanece NOT_RUN.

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

O CI executa `PYTHONPATH=. python -m unittest discover -s tests -p "test_adaptive_token_manager.py" -v` e a suíte completa do Agent em Python 3.10/3.12. Validação física permanece necessária antes de elevar limites de contexto ou declarar compatibilidade específica de hardware.
