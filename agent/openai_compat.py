# SPDX-License-Identifier: GPL-2.0-only
"""OpenAI-compatible API gateway for IAlocal Agent.

Exposes:
- GET /v1/models
- POST /v1/chat/completions (non-streaming JSON and stream=true SSE)

Security model:
- Always requires loopback Host (127.0.0.1:47653 or localhost:47653).
- If an Origin header is present, enforces IAlocal's strict Origin allowlist
  so browser CSRF remains completely blocked.
- Non-browser SDK/CLI clients (no Origin header) are allowed on loopback,
  and when IALOCAL_API_KEY is set in the environment, require a valid
  'Authorization: Bearer <token>' header (checked via hmac.compare_digest).
"""
from __future__ import annotations

import hmac
import json
import os
import time
import uuid
from typing import Any

import http_router

API_KEY_ENV = "IALOCAL_API_KEY"
MAX_REQUEST_BYTES = 2 * 1024 * 1024  # 2 MiB


def openai_error_payload(
    message: str,
    *,
    error_type: str = "invalid_request_error",
    code: str | None = None,
    param: str | None = None,
) -> dict[str, Any]:
    return {
        "error": {
            "message": message,
            "type": error_type,
            "param": param,
            "code": code,
        }
    }


def authorize_api_request(handler: Any) -> tuple[bool, int, dict[str, Any] | None]:
    """Authorize a loopback API request (OpenAI-compat, MCP, OpenAPI).

    Returns (allowed, http_status, error_payload_or_none).
    """
    if not handler._host_allowed():
        return (
            False,
            403,
            openai_error_payload(
                "Host header is not an allowed loopback address.",
                error_type="permission_error",
                code="host_not_allowed",
            ),
        )

    origin = handler.headers.get("Origin", "").strip()
    if origin and not handler._origin_allowed():
        return (
            False,
            403,
            openai_error_payload(
                "Origin is not allowed by IAlocal Agent.",
                error_type="permission_error",
                code="origin_not_allowed",
            ),
        )

    configured_key = os.environ.get(API_KEY_ENV, "").strip()
    if configured_key:
        # Allow authenticated WebUI requests from an allowlisted origin + client header
        is_trusted_web = bool(
            origin
            and handler._origin_allowed()
            and handler.headers.get("X-IAlocal-Client") == "web-v1"
        )
        if not is_trusted_web:
            auth_header = handler.headers.get("Authorization", "").strip()
            provided = ""
            if auth_header.lower().startswith("bearer "):
                provided = auth_header[7:].strip()
            if not provided or not hmac.compare_digest(provided, configured_key):
                return (
                    False,
                    401,
                    openai_error_payload(
                        "Invalid or missing Bearer API key.",
                        error_type="authentication_error",
                        code="invalid_api_key",
                    ),
                )

    return True, 200, None


def _read_json_body(handler: Any, *, max_bytes: int = MAX_REQUEST_BYTES) -> dict[str, Any]:
    raw_len = handler.headers.get("Content-Length", "").strip()
    if not raw_len:
        raise ValueError("missing_content_length")
    try:
        length = int(raw_len)
    except ValueError as exc:
        raise ValueError("invalid_content_length") from exc
    if length <= 0 or length > max_bytes:
        raise ValueError("request_body_too_large")
    raw = handler.rfile.read(length)
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid_json") from exc
    if not isinstance(parsed, dict):
        raise ValueError("request_body_must_be_object")
    return parsed


def _model_owner(item: dict[str, Any]) -> str:
    backend = str(item.get("backend") or item.get("runtime") or item.get("source") or "").lower()
    if "ollama" in backend:
        return "ialocal-ollama"
    if "llama" in backend or "gguf" in backend:
        return "ialocal-llama-cpp"
    if "rustingstrata" in backend:
        return "ialocal-rustingstrata"
    return "ialocal"


def format_models_list(chat_models_payload: dict[str, Any]) -> dict[str, Any]:
    """Convert IAlocal's ollama_chat_models() payload into OpenAI GET /v1/models format."""
    created = int(time.time())
    data: list[dict[str, Any]] = []
    for item in chat_models_payload.get("models", []):
        if not isinstance(item, dict):
            continue
        model_id = str(item.get("name") or "").strip()
        if not model_id:
            continue
        data.append({
            "id": model_id,
            "object": "model",
            "created": created,
            "owned_by": _model_owner(item),
            "metadata": {
                "ready": bool(item.get("ready", False)),
                "family": str(item.get("family") or ""),
                "size_bytes": int(item.get("size_bytes") or 0),
                "backend": str(item.get("backend") or item.get("runtime") or "ollama"),
            },
        })
    return {
        "object": "list",
        "data": data,
    }


def _normalize_openai_messages(raw_messages: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_messages, list) or not raw_messages:
        raise ValueError("messages must be a non-empty list")
    normalized: list[dict[str, Any]] = []
    for msg in raw_messages:
        if not isinstance(msg, dict):
            raise ValueError("each message must be an object")
        role = str(msg.get("role") or "").strip()
        if role not in {"system", "developer", "user", "assistant", "tool"}:
            raise ValueError(f"unsupported message role: {role!r}")
        mapped_role = "system" if role == "developer" else role
        content = msg.get("content", "")
        if isinstance(content, list):
            # Support OpenAI content-part arrays (extract text parts)
            parts: list[str] = []
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    parts.append(str(part.get("text") or ""))
                elif isinstance(part, str):
                    parts.append(part)
            text_content = "".join(parts)
        elif content is None:
            text_content = ""
        elif isinstance(content, str):
            text_content = content
        else:
            raise ValueError("message content must be a string or content-part array")

        entry: dict[str, Any] = {"role": mapped_role, "content": text_content}
        if msg.get("tool_calls") is not None:
            entry["tool_calls"] = msg["tool_calls"]
        if msg.get("name") is not None and mapped_role == "tool":
            entry["name"] = str(msg["name"])
        normalized.append(entry)
    return normalized


def _extract_generation_options(payload: dict[str, Any]) -> dict[str, Any] | None:
    options: dict[str, Any] = {}
    if payload.get("temperature") is not None:
        options["temperature"] = float(payload["temperature"])
    if payload.get("top_p") is not None:
        options["top_p"] = float(payload["top_p"])
    max_tokens = payload.get("max_completion_tokens")
    if max_tokens is None:
        max_tokens = payload.get("max_tokens")
    if max_tokens is not None:
        options["num_predict"] = int(max_tokens)
    if payload.get("seed") is not None:
        options["seed"] = int(payload["seed"])
    stop = payload.get("stop")
    if isinstance(stop, str) and stop:
        options["stop"] = [stop]
    elif isinstance(stop, list) and all(isinstance(item, str) for item in stop):
        options["stop"] = stop
    return options or None


def _map_finish_reason(result: dict[str, Any]) -> str:
    if result.get("tool_calls"):
        return "tool_calls"
    done_reason = str(result.get("done_reason") or "").lower()
    if done_reason in {"length", "max_tokens"}:
        return "length"
    return "stop"


def handle_list_models(handler: Any, _params: dict[str, str], agent_mod: Any) -> None:
    allowed, status, err = authorize_api_request(handler)
    if not allowed:
        handler._json(status, err or openai_error_payload("Unauthorized"), cors=bool(handler.headers.get("Origin")))
        return
    try:
        payload = agent_mod.ollama_chat_models()
        handler._json(200, format_models_list(payload), cors=bool(handler.headers.get("Origin")))
    except Exception as exc:
        handler._json(
            503,
            openai_error_payload(
                f"Failed to list local models: {type(exc).__name__}",
                error_type="server_error",
                code="model_inventory_unavailable",
            ),
            cors=bool(handler.headers.get("Origin")),
        )


def handle_chat_completions(handler: Any, _params: dict[str, str], agent_mod: Any) -> None:
    use_cors = bool(handler.headers.get("Origin"))
    allowed, status, err = authorize_api_request(handler)
    if not allowed:
        handler._json(status, err or openai_error_payload("Unauthorized"), cors=use_cors)
        return

    try:
        body = _read_json_body(handler)
    except ValueError as exc:
        handler._json(
            400,
            openai_error_payload(
                f"Invalid request body: {exc}",
                error_type="invalid_request_error",
                code=str(exc),
            ),
            cors=use_cors,
        )
        return

    model = body.get("model")
    if not isinstance(model, str) or not model.strip() or len(model) > 200:
        handler._json(
            400,
            openai_error_payload(
                "Field 'model' must be a non-empty string.",
                error_type="invalid_request_error",
                code="invalid_model",
                param="model",
            ),
            cors=use_cors,
        )
        return
    model = model.strip()

    try:
        messages = _normalize_openai_messages(body.get("messages"))
        options = _extract_generation_options(body)
    except (ValueError, TypeError) as exc:
        handler._json(
            400,
            openai_error_payload(
                str(exc),
                error_type="invalid_request_error",
                code="invalid_parameters",
            ),
            cors=use_cors,
        )
        return

    stream = bool(body.get("stream", False))
    think = body.get("think") if isinstance(body.get("think"), bool) else None
    tools = body.get("tools") if isinstance(body.get("tools"), list) else None
    completion_id = f"chatcmpl-{uuid.uuid4().hex[:24]}"
    created = int(time.time())

    if not stream:
        try:
            result = agent_mod.ollama_chat(
                model,
                messages,
                options=options,
                think=think,
                tools=tools,
            )
        except ValueError as exc:
            handler._json(
                400,
                openai_error_payload(str(exc), error_type="invalid_request_error", code=str(exc)),
                cors=use_cors,
            )
            return
        except Exception as exc:
            handler._json(
                502,
                openai_error_payload(
                    f"Local inference failed: {exc}",
                    error_type="server_error",
                    code="inference_failed",
                ),
                cors=use_cors,
            )
            return

        prompt_tokens = int(result.get("prompt_eval_count") or 0)
        completion_tokens = int(result.get("eval_count") or 0)
        message_obj: dict[str, Any] = {
            "role": "assistant",
            "content": str(result.get("content") or ""),
        }
        thinking_text = str(result.get("thinking") or "")
        if thinking_text:
            message_obj["reasoning_content"] = thinking_text
        if result.get("tool_calls"):
            message_obj["tool_calls"] = result["tool_calls"]

        response = {
            "id": completion_id,
            "object": "chat.completion",
            "created": created,
            "model": str(result.get("model") or model),
            "choices": [
                {
                    "index": 0,
                    "message": message_obj,
                    "finish_reason": _map_finish_reason(result),
                }
            ],
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
        }
        handler._json(200, response, cors=use_cors)
        return

    # Streaming SSE mode (stream: true)
    stream_options = body.get("stream_options") if isinstance(body.get("stream_options"), dict) else {}
    include_usage = bool(stream_options.get("include_usage", False))

    try:
        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
        handler.send_header("Cache-Control", "no-store, no-transform")
        handler.send_header("X-Content-Type-Options", "nosniff")
        if use_cors:
            handler._cors_headers()
        handler.end_headers()

        def write_sse(payload_str: str) -> None:
            handler.wfile.write(f"data: {payload_str}\n\n".encode("utf-8"))
            handler.wfile.flush()

        # Initial role chunk per OpenAI SSE convention
        write_sse(json.dumps({
            "id": completion_id,
            "object": "chat.completion.chunk",
            "created": created,
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "delta": {"role": "assistant", "content": ""},
                    "finish_reason": None,
                }
            ],
        }, ensure_ascii=False))

        def on_chunk(text: str, metadata: dict[str, Any] | None) -> None:
            if not text:
                return
            meta = metadata if isinstance(metadata, dict) else {}
            channel = str(meta.get("channel") or "content")
            delta: dict[str, Any] = {}
            if channel == "thinking":
                delta["reasoning_content"] = text
            else:
                delta["content"] = text
            chunk = {
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "delta": delta,
                        "finish_reason": None,
                    }
                ],
            }
            write_sse(json.dumps(chunk, ensure_ascii=False))

        result = agent_mod.ollama_chat(
            model,
            messages,
            options=options,
            think=think,
            on_chunk=on_chunk,
        )

        final_chunk: dict[str, Any] = {
            "id": completion_id,
            "object": "chat.completion.chunk",
            "created": created,
            "model": str(result.get("model") or model),
            "choices": [
                {
                    "index": 0,
                    "delta": {},
                    "finish_reason": _map_finish_reason(result),
                }
            ],
        }
        if include_usage:
            prompt_tokens = int(result.get("prompt_eval_count") or 0)
            completion_tokens = int(result.get("eval_count") or 0)
            final_chunk["usage"] = {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            }
        write_sse(json.dumps(final_chunk, ensure_ascii=False))
        write_sse("[DONE]")
    except (BrokenPipeError, ConnectionResetError):
        return
    except Exception as exc:
        try:
            err_json = json.dumps(
                openai_error_payload(
                    f"Streaming inference failed: {exc}",
                    error_type="server_error",
                    code="stream_inference_failed",
                ),
                ensure_ascii=False,
            )
            handler.wfile.write(f"data: {err_json}\n\ndata: [DONE]\n\n".encode("utf-8"))
            handler.wfile.flush()
        except OSError:
            pass


def register_routes(registry: http_router.RouteRegistry, agent_mod: Any) -> None:
    """Register OpenAI-compatible gateway routes on the shared RouteRegistry."""
    registry.register(
        "GET",
        "/v1/models",
        lambda h, p: handle_list_models(h, p, agent_mod),
        summary="List local models (OpenAI-compatible)",
        description="Lista os modelos locais disponíveis no formato compatível com a API OpenAI GET /v1/models.",
        tags=("OpenAI Compatible",),
        auth_mode="api_or_web",
        response_schema={
            "type": "object",
            "required": ["object", "data"],
            "properties": {
                "object": {"type": "string", "const": "list"},
                "data": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "object": {"type": "string"},
                            "created": {"type": "integer"},
                            "owned_by": {"type": "string"},
                        },
                    },
                },
            },
        },
    )
    registry.register(
        "POST",
        "/v1/chat/completions",
        lambda h, p: handle_chat_completions(h, p, agent_mod),
        summary="Create chat completion (OpenAI-compatible)",
        description=(
            "Executa inferência local via Ollama ou llama.cpp no formato compatível "
            "com OpenAI Chat Completions, com suporte a JSON padrão e SSE (stream: true)."
        ),
        tags=("OpenAI Compatible",),
        auth_mode="api_or_web",
        request_schema={
            "type": "object",
            "required": ["model", "messages"],
            "properties": {
                "model": {"type": "string"},
                "messages": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["role", "content"],
                        "properties": {
                            "role": {"type": "string"},
                            "content": {"type": ["string", "array"]},
                        },
                    },
                },
                "stream": {"type": "boolean", "default": False},
                "temperature": {"type": "number"},
                "top_p": {"type": "number"},
                "max_tokens": {"type": "integer"},
                "think": {"type": "boolean"},
            },
        },
        response_schema={
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "object": {"type": "string"},
                "created": {"type": "integer"},
                "model": {"type": "string"},
                "choices": {"type": "array"},
                "usage": {"type": "object"},
            },
        },
    )
