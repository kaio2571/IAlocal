"""OpenAI-compatible chat adapter for the locally managed RustingStrata runtime."""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

import chat_context_budget
import adaptive_memory_controller
import experimental_runtime_manager
import model_runtime_lifecycle

MODEL_PREFIX = "rustingstrata:"
SERVER_URL = experimental_runtime_manager.SERVER_URL
DEFAULT_CONTEXT_TOKENS = adaptive_memory_controller.RUSTINGSTRATA_MAX_CONTEXT_TOKENS
DEFAULT_OUTPUT_TOKENS = 1024
_MAX_RESPONSE_BYTES = 8_000_000
_MAX_STREAM_LINE_BYTES = 1_000_000


def _manager(ai_root: Path | str | None = None) -> experimental_runtime_manager.ExperimentalRuntimeManager:
    root = ai_root or os.environ.get(
        "IALOCAL_AI_ROOT",
        str(Path.home() / ".local" / "share" / "ialocal" / "AI"),
    )
    return experimental_runtime_manager.get_manager(Path(root).expanduser())


def _effective_context_tokens(ai_root: Path | str | None = None) -> int:
    """Use the context persisted by the running server, never a UI-side guess."""
    try:
        server = _manager(ai_root).status().get("server", {})
        value = server.get("context_tokens") if isinstance(server, dict) else None
        if (
            isinstance(value, int) and not isinstance(value, bool)
            and adaptive_memory_controller.OLLAMA_MIN_CONTEXT_TOKENS <= value <= adaptive_memory_controller.APPLICATION_MAX_CONTEXT_TOKENS
        ):
            return value
    except (OSError, RuntimeError, ValueError, TypeError):
        pass
    return DEFAULT_CONTEXT_TOKENS


def _opener() -> urllib.request.OpenerDirector:
    # Never send loopback inference traffic through a configured HTTP proxy.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _read_api_models(timeout: float = 2.0) -> list[dict[str, Any]]:
    request = urllib.request.Request(
        SERVER_URL + "/v1/models",
        headers={"Accept": "application/json"},
        method="GET",
    )
    try:
        with _opener().open(request, timeout=timeout) as response:
            raw = response.read(1_000_001)
        if len(raw) > 1_000_000:
            return []
        payload = json.loads(raw.decode("utf-8"))
    except (OSError, urllib.error.URLError, TimeoutError, UnicodeError, json.JSONDecodeError, ValueError):
        return []
    if not isinstance(payload, dict):
        return []
    entries = payload.get("data")
    if not isinstance(entries, list):
        entries = payload.get("models")
    if not isinstance(entries, list):
        return []
    return [item for item in entries if isinstance(item, dict)]


def chat_models(ai_root: Path | str | None = None) -> list[dict[str, Any]]:
    """Expose the managed GGUF only while its own Strata server lists it."""
    manager = _manager(ai_root)
    state = manager.status()
    if (
        state.get("runtime", {}).get("installed") is not True
        or state.get("model", {}).get("verified") is not True
        or state.get("server", {}).get("running") is not True
    ):
        return []

    entries = _read_api_models()
    if not entries:
        return []

    expected_id = Path(str(state.get("model", {}).get("filename") or "")).stem
    normalized: list[tuple[str, dict[str, Any]]] = []
    for item in entries:
        model_id = item.get("id") or item.get("name")
        if not isinstance(model_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}", model_id):
            continue
        normalized.append((model_id, item))

    selected = next((pair for pair in normalized if pair[0].casefold() == expected_id.casefold()), None)
    # RustingStrata returns the loaded model first. The managed server is started
    # with one verified GGUF, so accept that sole API entry if its alias differs.
    if selected is None and len(normalized) == 1:
        selected = normalized[0]
    if selected is None:
        return []

    model_id, api_item = selected
    model_state = state.get("model", {})
    return [{
        "name": MODEL_PREFIX + model_id,
        "label": "Qwen3-30B-A3B-Instruct-2507 · RustingStrata",
        "size_bytes": int(model_state.get("size_bytes") or 0),
        "family": "qwen3moe",
        "ready": True,
        "backend": "rustingstrata",
        "runtime": "RustingStrata " + str(state.get("runtime", {}).get("version") or ""),
        "source": "experimental-model",
        "runtime_model_id": model_id,
        "api_model_id": str(api_item.get("id") or model_id),
    }]


def _resolve_model(model: str) -> str:
    if not isinstance(model, str) or not model.startswith(MODEL_PREFIX):
        raise ValueError("rustingstrata_invalid_model")
    model_id = model[len(MODEL_PREFIX):]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}", model_id):
        raise ValueError("rustingstrata_invalid_model")
    available = chat_models()
    if not any(item.get("name") == model for item in available):
        raise FileNotFoundError("rustingstrata_model_not_ready")
    return model_id


def _content_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(
            str(part.get("text") or "")
            for part in value
            if isinstance(part, dict) and part.get("type") in {"text", "output_text"}
        )
    return ""


def _validate_messages(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    if not isinstance(messages, list) or not 1 <= len(messages) <= 40:
        raise ValueError("invalid_messages")
    normalized: list[dict[str, str]] = []
    total_bytes = 0
    for message in messages:
        if not isinstance(message, dict):
            raise ValueError("invalid_message")
        role, content = message.get("role"), message.get("content")
        if role not in {"system", "user", "assistant"} or not isinstance(content, str) or not content.strip():
            raise ValueError("invalid_message")
        encoded_size = len(content.encode("utf-8"))
        if encoded_size > 131072:
            raise ValueError("message_too_large")
        total_bytes += encoded_size
        if total_bytes > 524288:
            raise ValueError("conversation_too_large")
        normalized.append({"role": role, "content": content})
    if normalized[-1]["role"] != "user":
        raise ValueError("last_message_must_be_user")
    return normalized


@model_runtime_lifecycle.generation_leased
def chat_completion(
    model: str,
    messages: list[dict[str, str]],
    *,
    think: bool = False,
    on_chunk: Callable[[str, dict[str, Any] | None], None] | None = None,
    timeout: float = 180.0,
    max_tokens: int | None = None,
) -> dict[str, Any]:
    """Generate a bounded local chat response using Strata's OpenAI-compatible API."""
    if not isinstance(think, bool):
        raise ValueError("invalid_think_mode")
    model_id = _resolve_model(model)
    normalized = _validate_messages(messages)
    requested_output_tokens = DEFAULT_OUTPUT_TOKENS if max_tokens is None else max_tokens
    if (isinstance(requested_output_tokens, bool) or not isinstance(requested_output_tokens, int)
            or not 1 <= requested_output_tokens <= chat_context_budget.MAX_OUTPUT_TOKENS):
        raise ValueError("rustingstrata_invalid_output_budget")
    effective_context_tokens = _effective_context_tokens()
    output_tokens = min(requested_output_tokens, chat_context_budget.MAX_OUTPUT_TOKENS, effective_context_tokens // 2)
    context_plan = chat_context_budget.plan_chat_context(
        normalized,
        context_tokens=effective_context_tokens,
        output_tokens=output_tokens,
    )
    payload: dict[str, Any] = {
        "model": model_id,
        "messages": normalized,
        "max_tokens": output_tokens,
        "stream": on_chunk is not None,
        "chat_template_kwargs": {"enable_thinking": think},
    }
    request_started = time.perf_counter_ns()
    request = urllib.request.Request(
        SERVER_URL + "/v1/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "text/event-stream" if on_chunk is not None else "application/json",
        },
        method="POST",
    )
    chunks: list[str] = []
    thinking_chunks: list[str] = []
    usage: dict[str, Any] = {}
    timings: dict[str, Any] = {}
    result: dict[str, Any] = {}
    first_fragment_ns: int | None = None
    first_activity_ns: int | None = None
    completed_ns: int | None = None

    try:
        with _opener().open(request, timeout=timeout) as response:
            if on_chunk is None:
                raw = response.read(_MAX_RESPONSE_BYTES + 1)
                if len(raw) > _MAX_RESPONSE_BYTES:
                    raise RuntimeError("rustingstrata_response_too_large")
                result = json.loads(raw.decode("utf-8"))
                choices = result.get("choices") if isinstance(result, dict) else None
                message = choices[0].get("message") if isinstance(choices, list) and choices else None
                if not isinstance(message, dict):
                    raise RuntimeError("rustingstrata_invalid_response")
                content = _content_text(message.get("content"))
                reasoning = message.get("reasoning_content")
                if isinstance(reasoning, str) and reasoning:
                    thinking_chunks.append(reasoning)
                chunks.append(content)
                usage = result.get("usage") if isinstance(result.get("usage"), dict) else {}
                timings = result.get("timings") if isinstance(result.get("timings"), dict) else {}
            else:
                completed = False
                while True:
                    line = response.readline(_MAX_STREAM_LINE_BYTES + 1)
                    if not line:
                        break
                    if len(line) > _MAX_STREAM_LINE_BYTES:
                        raise RuntimeError("rustingstrata_stream_line_too_large")
                    stripped = line.decode("utf-8", errors="strict").strip()
                    if not stripped.startswith("data:"):
                        continue
                    data = stripped[5:].strip()
                    if not data:
                        continue
                    if data == "[DONE]":
                        completed = True
                        break
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError:
                        raise RuntimeError("rustingstrata_invalid_stream") from None
                    if not isinstance(event, dict):
                        continue
                    if event.get("error"):
                        raise RuntimeError("rustingstrata_stream_error:" + str(event.get("error"))[:240])
                    event_usage = event.get("usage")
                    if isinstance(event_usage, dict):
                        usage = event_usage
                    event_timings = event.get("timings")
                    if isinstance(event_timings, dict):
                        timings = event_timings
                    choices = event.get("choices")
                    if not isinstance(choices, list) or not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    if not isinstance(delta, dict):
                        continue
                    reasoning = _content_text(delta.get("reasoning_content"))
                    if reasoning:
                        thinking_chunks.append(reasoning)
                        now_ns = time.perf_counter_ns()
                        if first_activity_ns is None:
                            first_activity_ns = now_ns
                            on_chunk(reasoning, {
                                "channel": "thinking",
                                "phase": "first_activity",
                                "first_activity_ms": round((now_ns - request_started) / 1_000_000, 1),
                            })
                        else:
                            on_chunk(reasoning, {"channel": "thinking"})
                    piece = _content_text(delta.get("content"))
                    if piece:
                        now_ns = time.perf_counter_ns()
                        chunks.append(piece)
                        if first_fragment_ns is None:
                            first_fragment_ns = now_ns
                            on_chunk(piece, {
                                "phase": "first_fragment",
                                "first_fragment_ms": round((now_ns - request_started) / 1_000_000, 1),
                            })
                        else:
                            on_chunk(piece, None)
                if not completed:
                    raise RuntimeError("rustingstrata_stream_incomplete")
            completed_ns = time.perf_counter_ns()
    except urllib.error.HTTPError as exc:
        try:
            detail = exc.read(2048).decode("utf-8", errors="replace")
        except OSError:
            detail = ""
        raise RuntimeError("rustingstrata_http_error:" + str(exc.code) + ":" + detail[:240]) from None
    except (BrokenPipeError, ConnectionResetError):
        raise
    except (urllib.error.URLError, OSError, TimeoutError, UnicodeError, json.JSONDecodeError):
        raise ConnectionError("rustingstrata_unavailable") from None

    content = "".join(chunks)
    thinking = "".join(thinking_chunks)
    if not content.strip():
        raise RuntimeError("rustingstrata_empty_response")
    completed_ns = completed_ns or time.perf_counter_ns()
    prompt_tokens = int(usage.get("prompt_tokens") or timings.get("prompt_n") or 0)
    completion_tokens = int(usage.get("completion_tokens") or timings.get("predicted_n") or 0)
    generation_ms = (
        max(0.0, (completed_ns - first_fragment_ns) / 1_000_000)
        if first_fragment_ns is not None else None
    )
    output_rate = (
        round(completion_tokens / (generation_ms / 1000.0), 3)
        if completion_tokens > 0 and generation_ms and generation_ms > 0 else
        (round(float(timings["predicted_per_second"]), 3)
         if isinstance(timings.get("predicted_per_second"), (int, float))
         and timings.get("predicted_per_second") > 0 else None)
    )
    total_duration_ns = max(0, completed_ns - request_started)
    if on_chunk is not None:
        on_chunk("", {
            "phase": "complete",
            "backend": "RustingStrata",
            "eval_count": completion_tokens,
            "prompt_eval_count": prompt_tokens,
            "total_duration_ns": total_duration_ns,
            "first_activity_ms": round((first_activity_ns - request_started) / 1_000_000, 1) if first_activity_ns else None,
            "first_fragment_ms": round((first_fragment_ns - request_started) / 1_000_000, 1) if first_fragment_ns else None,
            "generation_duration_ms": round(generation_ms, 1) if generation_ms is not None else None,
            "request_duration_ms": round(total_duration_ns / 1_000_000, 1),
            "observed_output_tokens_per_second": output_rate,
        })
    return {
        "model": model,
        "content": content,
        "thinking": thinking,
        "context_plan": context_plan,
        "prompt_eval_count": prompt_tokens,
        "eval_count": completion_tokens,
        "total_duration_ns": total_duration_ns,
        "generation_duration_ms": round(generation_ms, 1) if generation_ms is not None else None,
        "request_duration_ms": round(total_duration_ns / 1_000_000, 1),
        "observed_output_tokens_per_second": output_rate,
        "done_reason": str((choices[0].get("finish_reason") if on_chunk is None and isinstance(result.get("choices"), list) and result.get("choices") else "") or ""),
    }
