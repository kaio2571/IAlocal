"""Adaptive, bounded token budgets for the local Ollama adapter.

The manager only emits Ollama request options. Context capacity is supplied by
the caller from observed model metadata and the existing conservative memory
planner; it never infers a model window from its name.
"""
from __future__ import annotations

DEFAULT_CONTEXT_TOKENS = 8192
MAX_CONTEXT_TOKENS = 16384
DEFAULT_OUTPUT_TOKENS = 2048
MAX_OUTPUT_TOKENS = 4096
MIN_CONTEXT_TOKENS = 2048
MIN_OUTPUT_TOKENS = 512


def build_generation_options(
    *,
    context_tokens: int | None = None,
    output_tokens: int | None = None,
    overrides: dict | None = None,
) -> dict:
    """Return validated num_ctx/num_predict options with explicit safe bounds."""
    context = DEFAULT_CONTEXT_TOKENS if context_tokens is None else context_tokens
    output = DEFAULT_OUTPUT_TOKENS if output_tokens is None else output_tokens
    if isinstance(context, bool) or not isinstance(context, int):
        raise ValueError("invalid_context_budget")
    if isinstance(output, bool) or not isinstance(output, int) or output < 1:
        raise ValueError("invalid_output_budget")
    if context < 1:
        raise ValueError("invalid_context_budget")
    context = max(MIN_CONTEXT_TOKENS, min(context, MAX_CONTEXT_TOKENS))
    output = max(MIN_OUTPUT_TOKENS, min(output, MAX_OUTPUT_TOKENS, context // 2))
    result = {"num_ctx": context, "num_predict": output}
    if overrides is not None:
        if not isinstance(overrides, dict):
            raise ValueError("invalid_generation_options")
        result.update(overrides)
    # Never permit caller overrides to bypass the hard safety bounds.
    if "num_ctx" in result:
        value = result["num_ctx"]
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("invalid_context_budget")
        result["num_ctx"] = max(MIN_CONTEXT_TOKENS, min(value, MAX_CONTEXT_TOKENS))
    if "num_predict" in result:
        value = result["num_predict"]
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError("invalid_output_budget")
        result["num_predict"] = min(value, MAX_OUTPUT_TOKENS)
    # Re-apply the context/output relationship after all overrides. A caller
    # may lower num_ctx while leaving a larger output reservation in place.
    result["num_predict"] = max(
        MIN_OUTPUT_TOKENS,
        min(result["num_predict"], MAX_OUTPUT_TOKENS, result["num_ctx"] // 2),
    )
    return result
