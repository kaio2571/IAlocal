# Chat backend identity and llama.cpp routing

Date: 2026-12-09
Target Agent: 0.31.12
Base: `main`

## Observed issue

The chat model inventory can contain both Ollama models and one locally validated GGUF exposed by `llama_cpp_chat_models()`. The Agent routes a model ID prefixed with `llama.cpp:` to `LlamaCppRuntimeManager.chat_completion()`; other model IDs are routed to `ollama_chat()`.

The frontend nevertheless displayed the label "Enviando ao Ollama" and the first-fragment timer used the Ollama name for every conversation. In addition, when Ollama was online, the initial model preference selected an Ollama model before an available validated GGUF. This made the actual backend ambiguous and could leave a previous default selection pointing at Ollama after the GGUF runtime had become ready.

## Changes

- Expose the executor identity in every model-picker row and in the currently selected model label.
- Prefer a ready `llama.cpp` GGUF by default when no explicit backend preference has been saved.
- Persist an explicit backend choice (`llama.cpp` or `ollama`) when the user selects a model, and honor that preference while a matching ready model is available.
- Send the actual backend identity in the Agent's initial chat stream status event.
- Use the selected backend name in the cognitive activity timeline, first-fragment timer and waiting notice.
- Explain llama.cpp-specific errors, including unavailable runtime, failed validation, occupied local queue and failed streaming.
- Keep the Ollama path unchanged. A model ID with the `llama.cpp:` prefix remains routed only to llama.cpp.

## Validation

- Agent test verifies that a `llama.cpp:` model ID triggers the llama.cpp runtime manager, emits a `backend=llama.cpp` status event, streams deltas, and never calls `ollama_chat()`.
- Node chat UI contracts verify backend-aware labels, preference selection and executor-specific progress text.
- Agent Python 3.10/3.12, IA Roadmap static quality and Chromium V2 remain mandatory pre-merge gates.

## Operational limit

This correction fixes backend selection and diagnostic identity. It cannot make a demand-paged 80B-class GGUF produce its first token faster by itself. A long first-token delay can still be caused by model prefill and storage paging; host telemetry must be measured separately. The UI will no longer misidentify that wait as Ollama when the selected backend is llama.cpp.
