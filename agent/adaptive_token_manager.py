"""Adaptive, bounded token budgets for the local Ollama adapter.

The manager only emits Ollama request options. Context capacity is supplied by
the caller from observed model metadata and the existing conservative memory
planner; it never infers a model window from its name.
"""
from __future__ import annotations

try:
    import adaptive_memory_controller
except ModuleNotFoundError:
    from . import adaptive_memory_controller

DEFAULT_CONTEXT_TOKENS = 8192
MAX_CONTEXT_TOKENS = adaptive_memory_controller.APPLICATION_MAX_CONTEXT_TOKENS
DEFAULT_OUTPUT_TOKENS = 2048
MAX_OUTPUT_TOKENS = 6144
THINK_PROFILES: dict[str, dict[str, int | str]] = {
    "normal": {"label": "Normal", "output_tokens": 2048, "max_seconds": 600, "idle_seconds": 90},
    "deep": {"label": "Deep", "output_tokens": 4096, "max_seconds": 900, "idle_seconds": 120},
    "extended": {"label": "Extended", "output_tokens": 6144, "max_seconds": 1200, "idle_seconds": 180},
}


def resolve_think_profile(mode: str | None) -> dict[str, int | str]:
    """Return a validated global Think profile; unknown values fall back safely."""
    selected = mode if isinstance(mode, str) and mode in THINK_PROFILES else "normal"
    return dict(THINK_PROFILES[selected])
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


def build_empty_response_retry_options(
    options: dict,
    *,
    attempt_index: int = 0,
) -> dict | None:
    """Return one materially different, bounded retry for an empty model response.

    The retry disables model thinking and uses deterministic sampling. It preserves
    num_ctx and num_predict so recovery cannot exceed the already admitted budget.
    """
    if type(attempt_index) is not int or attempt_index < 0:
        raise ValueError("invalid_retry_attempt")
    if attempt_index >= 1:
        return None
    if not isinstance(options, dict):
        raise ValueError("invalid_generation_options")
    context = options.get("num_ctx")
    output = options.get("num_predict")
    if (
        isinstance(context, bool) or not isinstance(context, int)
        or context < MIN_CONTEXT_TOKENS or context > MAX_CONTEXT_TOKENS
        or isinstance(output, bool) or not isinstance(output, int)
        or output < MIN_OUTPUT_TOKENS or output > MAX_OUTPUT_TOKENS
        or output > context // 2
    ):
        raise ValueError("invalid_generation_options")
    retry = dict(options)
    retry["temperature"] = 0.0
    retry["num_ctx"] = context
    retry["num_predict"] = output
    return retry


def select_context_window(
    *,
    max_context_tokens: int,
    estimated_prompt_tokens: int,
    output_tokens: int,
    margin_tokens: int = 256,
) -> int:
    """Choose the smallest supported Ollama context tier that safely fits one request.

    The prompt estimate is supplied by the shared chat budget planner. If the
    request cannot fit the advertised maximum, return that maximum and let the
    admission planner reject it with a detailed, non-truncating error.
    """
    values = {
        "max_context_tokens": max_context_tokens,
        "estimated_prompt_tokens": estimated_prompt_tokens,
        "output_tokens": output_tokens,
        "margin_tokens": margin_tokens,
    }
    for name, value in values.items():
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("invalid_" + name)
    if max_context_tokens < MIN_CONTEXT_TOKENS or max_context_tokens > MAX_CONTEXT_TOKENS:
        raise ValueError("invalid_max_context_tokens")
    if output_tokens < MIN_OUTPUT_TOKENS or output_tokens > MAX_OUTPUT_TOKENS:
        raise ValueError("invalid_output_tokens")

    # Keep output at no more than half the context. Extended needs 12K context
    # for its full 6,144-token budget plus the prompt and instruction margin.
    required = max(
        estimated_prompt_tokens + output_tokens + margin_tokens,
        output_tokens * 2,
    )
    tiers = (2048, 4096, 8192, 16384)
    for tier in tiers:
        if tier <= max_context_tokens and tier >= required:
            return tier
    return max_context_tokens
