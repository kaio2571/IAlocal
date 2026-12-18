"""Shared, model-agnostic admission planning for local chat prompts.

The estimate is deliberately explicit and conservative; it is not a tokenizer.
Both Ollama and llama.cpp call this module before making an inference request so
normal chat and attachment-enriched chat obey the same context/output contract.
"""
from __future__ import annotations

import json
from typing import Any

import adaptive_memory_controller

TOKEN_ESTIMATOR_ID = "utf8_bytes_x_2_over_3_plus_message_framing_v1"
DEFAULT_INSTRUCTION_MARGIN_TOKENS = 256
MIN_INSTRUCTION_MARGIN_TOKENS = 64
MAX_CONTEXT_TOKENS = adaptive_memory_controller.APPLICATION_MAX_CONTEXT_TOKENS
MAX_OUTPUT_TOKENS = 4_096
MAX_MESSAGES = 40
MAX_MESSAGE_BYTES = 131_072
MAX_CONVERSATION_BYTES = 524_288


class ChatContextBudgetError(ValueError):
    """Stable, safe-to-expose error raised before an oversized prompt is sent."""

    def __init__(self, details: dict[str, int | str]):
        super().__init__("chat_context_budget_exceeded")
        self.code = "chat_context_budget_exceeded"
        self.details = details


def _positive_integer(value: Any, code: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(code)
    return value


def estimate_prompt_tokens(messages: list[dict[str, Any]]) -> dict[str, int]:
    """Estimate prompt tokens using the shared UTF-8 byte heuristic.

    Message framing is budgeted separately from content bytes. The estimator is
    intentionally independent of any provider tokenizer and is reported as such.
    """
    if not isinstance(messages, list) or not 1 <= len(messages) <= MAX_MESSAGES:
        raise ValueError("invalid_messages")
    content_bytes = 0
    for message in messages:
        if not isinstance(message, dict):
            raise ValueError("invalid_message")
        role = message.get("role")
        content = message.get("content")
        if role not in {"system", "user", "assistant", "tool"} or not isinstance(content, str):
            raise ValueError("invalid_message")
        budget_content = content
        if role == "tool":
            tool_name = message.get("tool_name")
            if not isinstance(tool_name, str) or not tool_name.strip() or len(tool_name) > 128:
                raise ValueError("invalid_tool_result_message")
            if not content.strip():
                raise ValueError("invalid_tool_result_message")
            budget_content += tool_name
        tool_calls = message.get("tool_calls")
        if tool_calls is not None:
            if (
                role != "assistant"
                or not isinstance(tool_calls, list)
                or not 1 <= len(tool_calls) <= 4
            ):
                raise ValueError("invalid_message_tool_calls")
            try:
                serialized_calls = json.dumps(
                    tool_calls, ensure_ascii=False, sort_keys=True,
                    separators=(",", ":"), allow_nan=False,
                )
            except (TypeError, ValueError):
                raise ValueError("invalid_message_tool_calls") from None
            budget_content += serialized_calls
        elif role == "assistant" and not content.strip():
            raise ValueError("invalid_message")
        elif role != "assistant" and not content.strip():
            raise ValueError("invalid_message")
        try:
            encoded_size = len(budget_content.encode("utf-8", errors="strict"))
        except UnicodeEncodeError:
            raise ValueError("invalid_message_encoding") from None
        if encoded_size > MAX_MESSAGE_BYTES:
            raise ValueError("message_too_large")
        content_bytes += encoded_size
        if content_bytes > MAX_CONVERSATION_BYTES:
            raise ValueError("conversation_too_large")
    content_tokens = (content_bytes * 2 + 2) // 3
    framing_tokens = 16 + 4 * len(messages)
    return {
        "message_count": len(messages),
        "content_bytes": content_bytes,
        "estimated_content_tokens": content_tokens,
        "estimated_framing_tokens": framing_tokens,
        "estimated_prompt_tokens": content_tokens + framing_tokens,
    }


def plan_chat_context(
    messages: list[dict[str, Any]],
    *,
    context_tokens: int,
    output_tokens: int,
    instruction_margin_tokens: int | None = None,
) -> dict[str, Any]:
    """Admit a prompt only when prompt + output + safety margin fit the window."""
    context = _positive_integer(context_tokens, "invalid_context_budget")
    output = _positive_integer(output_tokens, "invalid_output_budget")
    if context > MAX_CONTEXT_TOKENS:
        raise ValueError("invalid_context_budget")
    if output > MAX_OUTPUT_TOKENS or output >= context:
        raise ValueError("invalid_output_budget")

    if instruction_margin_tokens is None:
        margin = min(
            DEFAULT_INSTRUCTION_MARGIN_TOKENS,
            max(MIN_INSTRUCTION_MARGIN_TOKENS, context // 8),
        )
    else:
        margin = _positive_integer(instruction_margin_tokens, "invalid_instruction_margin")
        if margin > DEFAULT_INSTRUCTION_MARGIN_TOKENS:
            raise ValueError("invalid_instruction_margin")

    estimate = estimate_prompt_tokens(messages)
    available_prompt = max(0, context - output - margin)
    total = estimate["estimated_prompt_tokens"] + output + margin
    plan = {
        "status": "accepted",
        "estimator": TOKEN_ESTIMATOR_ID,
        "context_window_tokens": context,
        "estimated_prompt_tokens": estimate["estimated_prompt_tokens"],
        "estimated_content_tokens": estimate["estimated_content_tokens"],
        "estimated_framing_tokens": estimate["estimated_framing_tokens"],
        "output_reserve_tokens": output,
        "instruction_margin_tokens": margin,
        "available_prompt_tokens": available_prompt,
        "remaining_prompt_tokens": max(0, available_prompt - estimate["estimated_prompt_tokens"]),
        "estimated_total_with_reserve": total,
        "estimate_is_exact_token_count": False,
    }
    if total > context:
        plan["status"] = "rejected"
        raise ChatContextBudgetError({
            "estimated_prompt_tokens": estimate["estimated_prompt_tokens"],
            "output_reserve_tokens": output,
            "instruction_margin_tokens": margin,
            "estimated_total_with_reserve": total,
            "context_window_tokens": context,
            "estimated_excess_tokens": total - context,
            "available_prompt_tokens": available_prompt,
            "token_estimator": TOKEN_ESTIMATOR_ID,
        })
    return plan
