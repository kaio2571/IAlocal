# SPDX-License-Identifier: GPL-3.0-or-later
"""OpenAI-compatible local gateway.

Compatibility is deliberately explicit: text chat and SSE are supported;
tool calls are supported for non-streaming Ollama requests only. Unsupported
backend capabilities are rejected rather than silently ignored.
"""
from __future__ import annotations

import hmac
import json
import math
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any

import http_router

API_KEY_ENV = "IALOCAL_API_KEY"
MAX_REQUEST_BYTES = 2 * 1024 * 1024


def error_payload(message: str, *, error_type: str = "invalid_request_error", code: str = "invalid_request") -> dict[str, Any]:
    return {"error": {"message": message, "type": error_type, "param": None, "code": code}}


def authorize(handler: Any) -> tuple[bool, int, dict[str, Any] | None]:
    if not handler._host_allowed():
        return False, 403, error_payload("Loopback Host required.", error_type="permission_error", code="host_not_allowed")
    origin = handler.headers.get("Origin", "").strip()
    if origin and not handler._origin_allowed():
        return False, 403, error_payload("Origin is not allowed.", error_type="permission_error", code="origin_not_allowed")
    configured = os.environ.get(API_KEY_ENV, "").strip()
    trusted_web = bool(origin and handler._origin_allowed() and handler.headers.get("X-IAlocal-Client") == "web-v1")
    if configured and not trusted_web:
        auth = handler.headers.get("Authorization", "").strip()
        provided = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if not provided or not hmac.compare_digest(provided, configured):
            return False, 401, error_payload("Invalid or missing Bearer API key.", error_type="authentication_error", code="invalid_api_key")
    return True, 200, None


def read_json_body(handler: Any, *, maximum: int = MAX_REQUEST_BYTES) -> dict[str, Any]:
    raw_length = handler.headers.get("Content-Length", "").strip()
    if not raw_length:
        raise ValueError("missing_content_length")
    try:
        length = int(raw_length)
    except ValueError as exc:
        raise ValueError("invalid_content_length") from exc
    if length < 1 or length > maximum:
        raise ValueError("request_body_size_invalid")
    raw = handler.rfile.read(length)
    if len(raw) != length:
        raise ValueError("incomplete_request_body")
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid_json") from exc
    if not isinstance(value, dict):
        raise ValueError("request_body_must_be_object")
    return value


def format_models(payload: dict[str, Any]) -> dict[str, Any]:
    now = int(time.time())
    models = []
    for item in payload.get("models", []):
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if not isinstance(name, str) or not name or item.get("ready") is not True:
            continue
        backend = str(item.get("backend") or item.get("runtime") or item.get("source") or "ollama").lower()
        # The Agent-pack entry is an orchestrated capability, not a model
        # understood by any of the inference adapters in this gateway.
        if backend == "agent-pack" or name.startswith("agent-pack:"):
            continue
        is_rustingstrata = backend in {"rustingstrata", "rusting-strata"} or name.startswith("rustingstrata:")
        is_llama_cpp = backend in {"llama.cpp", "llama_cpp", "llama-cpp"} or name.startswith("llama.cpp:")
        owner = (
            "ialocal-rustingstrata" if is_rustingstrata
            else "ialocal-llama-cpp" if is_llama_cpp
            else "ialocal-ollama"
        )
        models.append({
            "id": name,
            "object": "model",
            "created": now,
            "owned_by": owner,
        })
    return {"object": "list", "data": models}


def _text_content(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        chunks: list[str] = []
        for part in value:
            if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
                chunks.append(part["text"])
            else:
                raise ValueError("only_text_content_parts_supported")
        return "".join(chunks)
    if value is None:
        return ""
    raise ValueError("message_content_must_be_text")


def normalize_messages(
    messages: Any,
    *,
    tools_enabled: bool,
    allowed_tool_names: set[str] | None = None,
) -> list[dict[str, Any]]:
    if not isinstance(messages, list) or not messages or len(messages) > 40:
        raise ValueError("messages_must_be_nonempty_list")
    normalized: list[dict[str, Any]] = []
    tool_call_names: dict[str, str] = {}
    total_bytes = 0
    for message in messages:
        if not isinstance(message, dict):
            raise ValueError("invalid_message")
        role = message.get("role")
        if role not in {"system", "developer", "user", "assistant", "tool"}:
            raise ValueError("unsupported_message_role")
        content = _text_content(message.get("content", ""))
        if role == "tool":
            if not tools_enabled:
                raise ValueError("tool_messages_require_tools")
            call_id = message.get("tool_call_id")
            supplied_name = message.get("name")
            mapped_name = tool_call_names.get(str(call_id)) if isinstance(call_id, str) else None
            name = supplied_name.strip() if isinstance(supplied_name, str) else mapped_name
            if (
                not isinstance(call_id, str) or not call_id
                or not isinstance(mapped_name, str)
                or not isinstance(name, str) or not name
                or name != mapped_name
                or not content.strip()
            ):
                raise ValueError("tool_message_call_id_unresolved")
            normalized.append({"role": "tool", "tool_name": name, "content": content})
        else:
            entry: dict[str, Any] = {
                "role": "system" if role == "developer" else role,
                "content": content,
            }
            calls = message.get("tool_calls")
            if calls is not None:
                if role != "assistant" or not tools_enabled or not isinstance(calls, list) or not 1 <= len(calls) <= 4:
                    raise ValueError("invalid_assistant_tool_calls")
                safe_calls = []
                for call in calls:
                    if not isinstance(call, dict):
                        raise ValueError("invalid_tool_call")
                    call_id = call.get("id")
                    function = call.get("function")
                    name = function.get("name") if isinstance(function, dict) else None
                    arguments = function.get("arguments") if isinstance(function, dict) else None
                    if (
                        not isinstance(call_id, str) or not call_id or len(call_id) > 128
                        or call_id in tool_call_names
                        or not isinstance(name, str)
                        or not re.fullmatch(r"[a-z][a-z0-9_]{1,80}", name)
                        or allowed_tool_names is not None and name not in allowed_tool_names
                        or not isinstance(arguments, (str, dict))
                    ):
                        raise ValueError("invalid_tool_call")
                    tool_call_names[call_id] = name
                    if isinstance(arguments, str):
                        try:
                            arguments = json.loads(arguments)
                        except json.JSONDecodeError as exc:
                            raise ValueError("tool_call_arguments_invalid_json") from exc
                    if not isinstance(arguments, dict):
                        raise ValueError("tool_call_arguments_must_be_object")
                    safe_calls.append({
                        "id": call_id,
                        "type": "function",
                        "function": {"name": name, "arguments": arguments},
                    })
                entry["tool_calls"] = safe_calls
            normalized.append(entry)
        total_bytes += len(content.encode("utf-8"))
        if total_bytes > 524288:
            raise ValueError("conversation_too_large")
    return normalized


def normalize_tools(raw_tools: Any) -> list[dict[str, Any]] | None:
    if raw_tools is None:
        return None
    if not isinstance(raw_tools, list) or not 1 <= len(raw_tools) <= 4:
        raise ValueError("tools_must_contain_1_to_4_functions")
    result: list[dict[str, Any]] = []
    names: set[str] = set()
    for tool in raw_tools:
        if not isinstance(tool, dict) or tool.get("type") != "function":
            raise ValueError("only_function_tools_supported")
        function = tool.get("function")
        if not isinstance(function, dict):
            raise ValueError("invalid_function_tool")
        name = function.get("name")
        description = function.get("description", "")
        schema = function.get("parameters", {"type": "object", "properties": {}})
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]{1,80}", name) or name in names:
            raise ValueError("invalid_or_duplicate_tool_name")
        if not isinstance(description, str) or len(description) > 1000:
            raise ValueError("invalid_tool_description")
        if not isinstance(schema, dict) or schema.get("type") != "object":
            raise ValueError("tool_parameters_must_be_object_schema")
        try:
            safe_schema = json.loads(json.dumps(schema, ensure_ascii=False, allow_nan=False))
        except (TypeError, ValueError) as exc:
            raise ValueError("tool_parameters_schema_not_json_serializable") from exc
        names.add(name)
        result.append({
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": safe_schema,
            },
        })
    return result


def generation_options(payload: dict[str, Any]) -> dict[str, Any] | None:
    options: dict[str, Any] = {}
    if payload.get("temperature") is not None:
        raw_value = payload["temperature"]
        if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
            raise ValueError("temperature_out_of_range")
        value = float(raw_value)
        if not math.isfinite(value) or not 0.0 <= value <= 2.0:
            raise ValueError("temperature_out_of_range")
        options["temperature"] = value
    if payload.get("top_p") is not None:
        raw_value = payload["top_p"]
        if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
            raise ValueError("top_p_out_of_range")
        value = float(raw_value)
        if not math.isfinite(value) or not 0.0 < value <= 1.0:
            raise ValueError("top_p_out_of_range")
        options["top_p"] = value
    limit = payload.get("max_completion_tokens", payload.get("max_tokens"))
    if limit is not None:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 16384:
            raise ValueError("max_tokens_out_of_range")
        options["num_predict"] = limit
    if payload.get("seed") is not None:
        seed = payload["seed"]
        if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2**31 - 1:
            raise ValueError("seed_out_of_range")
        options["seed"] = seed
    stop = payload.get("stop")
    if stop is not None:
        if isinstance(stop, str) and stop:
            options["stop"] = [stop]
        elif isinstance(stop, list) and 1 <= len(stop) <= 4 and all(isinstance(item, str) and item for item in stop):
            options["stop"] = stop
        else:
            raise ValueError("invalid_stop_sequences")
    return options or None


def _ai_root() -> Path:
    return Path(os.environ.get("IALOCAL_AI_ROOT", str(Path.home() / ".local/share/ialocal/AI"))).expanduser()


def dispatch_chat(
    agent_mod: Any,
    model: str,
    messages: list[dict[str, Any]],
    *,
    options: dict[str, Any] | None,
    think: bool | None,
    on_chunk: Any = None,
    tools: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Dispatch by the canonical model identifier, never by a display label."""
    if model.startswith("llama.cpp:"):
        if tools is not None:
            raise ValueError("tool_calling_not_supported_by_llama_cpp_adapter")
        runtime = agent_mod.llama_cpp_runtime.LlamaCppRuntimeManager(_ai_root())
        return runtime.chat_completion(
            model,
            messages,
            think=bool(think),
            on_chunk=on_chunk,
            max_tokens=int((options or {}).get("num_predict") or 1024),
            sampling_options={
                key: value for key, value in (options or {}).items()
                if key in {"temperature", "top_p", "seed", "stop"}
            },
        )
    if model.startswith("rustingstrata:"):
        if tools is not None:
            raise ValueError("tool_calling_not_supported_by_rustingstrata_adapter")
        allowed = {"num_predict"}
        unsupported = set(options or {}).difference(allowed)
        if unsupported:
            raise ValueError("sampling_options_not_supported_by_rustingstrata:" + ",".join(sorted(unsupported)))
        return agent_mod.rustingstrata_runtime.chat_completion(
            model,
            messages,
            think=bool(think),
            on_chunk=on_chunk,
            max_tokens=int((options or {}).get("num_predict") or 1024),
        )
    return agent_mod.ollama_chat(
        model,
        messages,
        options=options,
        think=think,
        on_chunk=on_chunk,
        tools=tools,
    )


def _openai_tool_calls(raw_calls: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_calls, list):
        return []
    calls: list[dict[str, Any]] = []
    for call in raw_calls[:4]:
        if not isinstance(call, dict):
            continue
        function = call.get("function")
        if not isinstance(function, dict):
            continue
        name = function.get("name")
        arguments = function.get("arguments", {})
        if not isinstance(name, str):
            continue
        if not isinstance(arguments, str):
            arguments = json.dumps(arguments if isinstance(arguments, dict) else {}, ensure_ascii=False)
        calls.append({
            "id": str(call.get("id") or ("call_" + uuid.uuid4().hex)),
            "type": "function",
            "function": {"name": name, "arguments": arguments},
        })
    return calls


def _finish_reason(result: dict[str, Any]) -> str:
    if result.get("tool_calls"):
        return "tool_calls"
    return "length" if str(result.get("done_reason") or "").lower() in {"length", "max_tokens"} else "stop"


def handle_models(handler: Any, _params: dict[str, str], agent_mod: Any) -> None:
    allowed, status, error = authorize(handler)
    if not allowed:
        handler._json(status, error or error_payload("Unauthorized"), cors=bool(handler.headers.get("Origin")))
        return
    try:
        handler._json(200, format_models(agent_mod.ollama_chat_models()), cors=bool(handler.headers.get("Origin")))
    except Exception as exc:
        handler._json(503, error_payload("Local model inventory unavailable: " + type(exc).__name__, error_type="server_error", code="model_inventory_unavailable"), cors=bool(handler.headers.get("Origin")))


def handle_completions(handler: Any, _params: dict[str, str], agent_mod: Any) -> None:
    use_cors = bool(handler.headers.get("Origin"))
    allowed, status, error = authorize(handler)
    if not allowed:
        handler._json(status, error or error_payload("Unauthorized"), cors=use_cors)
        return
    try:
        if handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            handler._json(415, error_payload("Content-Type must be application/json.", code="unsupported_media_type"), cors=use_cors)
            return
        body = read_json_body(handler)
        supported_fields = {
            "model", "messages", "stream", "stream_options", "temperature", "top_p",
            "max_tokens", "max_completion_tokens", "seed", "stop", "think",
            "tools", "tool_choice", "n", "response_format",
        }
        unsupported_fields = set(body).difference(supported_fields)
        if unsupported_fields:
            raise ValueError("unsupported_parameters:" + ",".join(sorted(str(item) for item in unsupported_fields)))
        model = body.get("model")
        if not isinstance(model, str) or not model.strip() or len(model) > 200:
            raise ValueError("invalid_model")
        model = model.strip()
        raw_tools = normalize_tools(body.get("tools"))
        if body.get("stream") is True and raw_tools is not None:
            raise ValueError("streaming_tool_calls_not_supported")
        choice = body.get("tool_choice", "auto")
        if not isinstance(choice, str) or choice not in {"auto", "none"}:
            # Function-specific and required tool_choice semantics are not
            # implemented by the local Ollama adapter; never silently ignore them.
            raise ValueError("only_auto_or_none_tool_choice_supported")
        if choice == "none":
            raw_tools = None
        requested_n = body.get("n", 1)
        if isinstance(requested_n, bool) or not isinstance(requested_n, int) or requested_n != 1:
            raise ValueError("only_single_completion_supported")
        if body.get("response_format") is not None:
            raise ValueError("response_format_not_supported_by_compatibility_gateway")
        allowed_tool_names = {
            item["function"]["name"] for item in raw_tools
        } if raw_tools is not None else None
        messages = normalize_messages(
            body.get("messages"),
            tools_enabled=raw_tools is not None,
            allowed_tool_names=allowed_tool_names,
        )
        options = generation_options(body)
        think = body.get("think") if isinstance(body.get("think"), bool) else None
    except ValueError as exc:
        handler._json(400, error_payload(str(exc), code=str(exc)), cors=use_cors)
        return

    completion_id = "chatcmpl-" + uuid.uuid4().hex
    created = int(time.time())
    stream = body.get("stream") is True
    if not stream:
        try:
            result = dispatch_chat(agent_mod, model, messages, options=options, think=think, tools=raw_tools)
            prompt_count = int(result.get("prompt_eval_count") or 0)
            completion_count = int(result.get("eval_count") or 0)
            message: dict[str, Any] = {"role": "assistant", "content": str(result.get("content") or "")}
            if result.get("thinking"):
                message["reasoning_content"] = str(result["thinking"])
            tool_calls = _openai_tool_calls(result.get("tool_calls"))
            if tool_calls:
                message["tool_calls"] = tool_calls
            handler._json(200, {
                "id": completion_id,
                "object": "chat.completion",
                "created": created,
                "model": str(result.get("model") or model),
                "choices": [{"index": 0, "message": message, "finish_reason": _finish_reason(result)}],
                "usage": {
                    "prompt_tokens": prompt_count,
                    "completion_tokens": completion_count,
                    "total_tokens": prompt_count + completion_count,
                },
            }, cors=use_cors)
        except ValueError as exc:
            handler._json(400, error_payload(str(exc), code=str(exc)), cors=use_cors)
        except Exception as exc:
            handler._json(502, error_payload("Local inference failed: " + type(exc).__name__, error_type="server_error", code="inference_failed"), cors=use_cors)
        return

    raw_stream_options = body.get("stream_options")
    if raw_stream_options is not None and not isinstance(raw_stream_options, dict):
        handler._json(400, error_payload("stream_options must be an object.", code="invalid_stream_options"), cors=use_cors)
        return
    stream_options: dict[str, Any] = raw_stream_options if isinstance(raw_stream_options, dict) else {}
    if set(stream_options.keys()).difference({"include_usage"}):
        handler._json(400, error_payload("Unsupported stream_options.", code="invalid_stream_options"), cors=use_cors)
        return
    include_usage_value = stream_options.get("include_usage", False)
    if not isinstance(include_usage_value, bool):
        handler._json(400, error_payload("include_usage must be boolean.", code="invalid_stream_options"), cors=use_cors)
        return
    if stream_options and not stream:
        handler._json(400, error_payload("stream_options require stream=true.", code="invalid_stream_options"), cors=use_cors)
        return
    include_usage = include_usage_value
    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
    handler.send_header("Cache-Control", "no-store, no-transform")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Connection", "close")
    if use_cors:
        handler._cors_headers()
    handler.end_headers()

    def emit(data: dict[str, Any] | str) -> None:
        encoded = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        handler.wfile.write(("data: " + encoded + "\n\n").encode("utf-8"))
        handler.wfile.flush()

    emit({
        "id": completion_id, "object": "chat.completion.chunk", "created": created, "model": model,
        "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}],
    })

    def on_chunk(piece: str, metadata: dict[str, Any] | None) -> None:
        if not piece:
            return
        channel = metadata.get("channel") if isinstance(metadata, dict) else "content"
        delta = {"reasoning_content": piece} if channel == "thinking" else {"content": piece}
        emit({
            "id": completion_id, "object": "chat.completion.chunk", "created": created, "model": model,
            "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
        })

    try:
        result = dispatch_chat(agent_mod, model, messages, options=options, think=think, on_chunk=on_chunk)
        final: dict[str, Any] = {
            "id": completion_id, "object": "chat.completion.chunk", "created": created,
            "model": str(result.get("model") or model),
            "choices": [{"index": 0, "delta": {}, "finish_reason": _finish_reason(result)}],
        }
        emit(final)
        if include_usage:
            prompt_count = int(result.get("prompt_eval_count") or 0)
            completion_count = int(result.get("eval_count") or 0)
            emit({
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": str(result.get("model") or model),
                "choices": [],
                "usage": {
                    "prompt_tokens": prompt_count,
                    "completion_tokens": completion_count,
                    "total_tokens": prompt_count + completion_count,
                },
            })
    except Exception as exc:
        emit(error_payload("Streaming inference failed: " + type(exc).__name__, error_type="server_error", code="stream_inference_failed"))
    finally:
        try:
            emit("[DONE]")
        except OSError:
            return


def register_routes(registry: http_router.RouteRegistry, agent_mod: Any) -> None:
    registry.register("GET", "/v1/models", lambda h, p: handle_models(h, p, agent_mod), summary="List local models", tags=("OpenAI",), auth="bearer_or_loopback")
    registry.register(
        "POST", "/v1/chat/completions", lambda h, p: handle_completions(h, p, agent_mod),
        summary="OpenAI-compatible local chat completions", tags=("OpenAI",), auth="bearer_or_loopback",
        request_schema={
            "type": "object", "required": ["model", "messages"],
            "properties": {"model": {"type": "string"}, "messages": {"type": "array"}, "stream": {"type": "boolean"}, "temperature": {"type": "number"}, "top_p": {"type": "number"}, "max_tokens": {"type": "integer"}, "tools": {"type": "array"}},
        },
    )
