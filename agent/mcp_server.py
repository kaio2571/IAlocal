# SPDX-License-Identifier: GPL-3.0-or-later
"""IAlocal MCP server: stateless 2026-07-28 Streamable HTTP and stdio.

HTTP requests require MCP-Protocol-Version, Mcp-Method and (when applicable)
Mcp-Name headers. Legacy initialize-based clients are retained on stdio and
on HTTP only when they explicitly request the 2025-11-25 protocol.
"""
from __future__ import annotations

import json
import math
import os
import platform
import sqlite3
import sys
from pathlib import Path
from typing import Any, TextIO

import http_router
import openai_compat

PROTOCOL_VERSION = "2026-07-28"
LEGACY_PROTOCOL_VERSION = "2025-11-25"
JSONRPC_VERSION = "2.0"
ERR_PARSE = -32700
ERR_INVALID_REQUEST = -32600
ERR_METHOD_NOT_FOUND = -32601
ERR_INVALID_PARAMS = -32602
ERR_INTERNAL = -32603
ERR_HEADER_MISMATCH = -32020
ERR_UNSUPPORTED_VERSION = -32022
_META_VERSION = "io.modelcontextprotocol/protocolVersion"
_META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
_META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"
_META_SERVER_INFO = "io.modelcontextprotocol/serverInfo"


def _ai_root() -> Path:
    return Path(os.environ.get("IALOCAL_AI_ROOT", str(Path.home() / ".local/share/ialocal/AI"))).expanduser()


def _success(req_id: Any, result: dict[str, Any], *, version: str) -> dict[str, Any]:
    if version == PROTOCOL_VERSION:
        result = {
            "resultType": "complete",
            **result,
            "_meta": {_META_SERVER_INFO: {"name": "ialocal-mcp", "version": "0.31.85"}},
        }
    return {"jsonrpc": JSONRPC_VERSION, "id": req_id, "result": result}


def _failure(req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": JSONRPC_VERSION, "id": req_id, "error": error}


TOOLS = [
    {
        "name": "ialocal_health",
        "description": "Retorna o estado do IAlocal Agent e disponibilidade dos executores locais.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "ialocal_list_models",
        "description": "Lista os modelos locais disponíveis nos executores IAlocal.",
        "inputSchema": {
            "type": "object",
            "properties": {"ready_only": {"type": "boolean"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "ialocal_hardware_diagnostics",
        "description": "Retorna inventário e telemetria local de CPU, RAM e GPU.",
        "inputSchema": {
            "type": "object",
            "properties": {"include_telemetry": {"type": "boolean", "default": True}},
            "additionalProperties": False,
        },
    },
    {
        "name": "ialocal_search_memory",
        "description": "Pesquisa memórias de conversas locais.",
        "inputSchema": {
            "type": "object",
            "required": ["query"],
            "properties": {
                "query": {"type": "string", "minLength": 1},
                "conversation_id": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 16},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ialocal_chat",
        "description": "Executa texto com um modelo local pelo executor correspondente.",
        "inputSchema": {
            "type": "object",
            "required": ["model"],
            "properties": {
                "model": {"type": "string", "minLength": 1},
                "prompt": {"type": "string"},
                "system": {"type": "string"},
                "messages": {"type": "array"},
                "temperature": {"type": "number"},
                "top_p": {"type": "number"},
                "max_tokens": {"type": "integer"},
                "think": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
    },
]

RESOURCES = [
    {"uri": "ialocal://status", "name": "IAlocal status", "mimeType": "application/json"},
    {"uri": "ialocal://models", "name": "IAlocal models", "mimeType": "application/json"},
    {"uri": "ialocal://hardware", "name": "IAlocal hardware", "mimeType": "application/json"},
]


class MCPServer:
    def __init__(self, agent_mod: Any) -> None:
        self.agent_mod = agent_mod

    def _meta_version(self, params: dict[str, Any]) -> str:
        meta = params.get("_meta")
        if not isinstance(meta, dict):
            return ""
        return str(meta.get(_META_VERSION) or "")

    def handle_message(self, message: Any, *, transport: str = "stdio", header_version: str | None = None) -> dict[str, Any] | None:
        if not isinstance(message, dict) or message.get("jsonrpc") != JSONRPC_VERSION:
            return _failure(None, ERR_INVALID_REQUEST, "Expected a JSON-RPC 2.0 object.")
        method = message.get("method")
        if not isinstance(method, str) or not method:
            return _failure(message.get("id"), ERR_INVALID_REQUEST, "Missing method.")
        has_id = "id" in message
        req_id = message.get("id")
        if has_id and (
            req_id is None
            or isinstance(req_id, bool)
            or not isinstance(req_id, (str, int, float))
            or isinstance(req_id, float) and not math.isfinite(req_id)
        ):
            return _failure(None, ERR_INVALID_REQUEST, "JSON-RPC id must be a string or finite number.")
        params = message.get("params") or {}
        if not isinstance(params, dict):
            return _failure(req_id, ERR_INVALID_PARAMS, "params must be an object.")
        if not has_id and not method.startswith("notifications/"):
            return _failure(None, ERR_INVALID_REQUEST, "JSON-RPC requests must include an id.")

        # initialize/notifications/initialized belong to the pre-2026 session protocol.
        # A 2026-07-28 HTTP client uses stateless server/discover instead.
        if method == "initialize":
            if transport == "http" and header_version == PROTOCOL_VERSION:
                return _failure(req_id, ERR_METHOD_NOT_FOUND, "initialize was removed from the stateless 2026-07-28 transport.")
            if not has_id:
                return _failure(None, ERR_INVALID_REQUEST, "initialize requires a JSON-RPC id.")
            requested = str(params.get("protocolVersion") or LEGACY_PROTOCOL_VERSION)
            if header_version is not None and header_version != requested:
                return _failure(req_id, ERR_HEADER_MISMATCH, "MCP-Protocol-Version does not match initialize protocolVersion.")
            if requested not in {LEGACY_PROTOCOL_VERSION, "2025-06-18", "2025-03-26", "2024-11-05"}:
                return _failure(req_id, ERR_UNSUPPORTED_VERSION, "Unsupported legacy protocol version.", {"supported": [PROTOCOL_VERSION, LEGACY_PROTOCOL_VERSION]})
            return _success(req_id, {
                "protocolVersion": requested,
                "capabilities": {"tools": {"listChanged": False}, "resources": {"subscribe": False, "listChanged": False}},
                "serverInfo": {"name": "ialocal-mcp", "version": str(getattr(self.agent_mod, "VERSION", "0.31.85"))},
            }, version=LEGACY_PROTOCOL_VERSION)

        requested_version = self._meta_version(params)
        if requested_version == PROTOCOL_VERSION:
            meta = params.get("_meta")
            if not isinstance(meta, dict):
                return _failure(req_id, ERR_INVALID_PARAMS, "Modern MCP requests require _meta.")
            capabilities = meta.get(_META_CLIENT_CAPABILITIES)
            if not isinstance(capabilities, dict):
                return _failure(req_id, ERR_INVALID_PARAMS, "Modern MCP requests require clientCapabilities in _meta.")
            client_info = meta.get(_META_CLIENT_INFO)
            if client_info is not None and (
                not isinstance(client_info, dict)
                or not isinstance(client_info.get("name"), str)
                or not client_info["name"].strip()
                or not isinstance(client_info.get("version"), str)
                or not client_info["version"].strip()
            ):
                return _failure(req_id, ERR_INVALID_PARAMS, "clientInfo must include non-empty name and version.")
        if not requested_version and (
            transport == "stdio" or header_version == LEGACY_PROTOCOL_VERSION
        ):
            # Legacy post-initialize clients may omit per-request _meta.
            requested_version = LEGACY_PROTOCOL_VERSION
        if not requested_version or requested_version not in {PROTOCOL_VERSION, LEGACY_PROTOCOL_VERSION}:
            return _failure(req_id, ERR_UNSUPPORTED_VERSION, "Unsupported or missing MCP protocol version.", {"supported": [PROTOCOL_VERSION, LEGACY_PROTOCOL_VERSION], "requested": requested_version or None})
        if transport == "http" and not header_version:
            return _failure(req_id, ERR_UNSUPPORTED_VERSION, "MCP-Protocol-Version header is required.")
        if header_version is not None and header_version != requested_version:
            return _failure(req_id, ERR_HEADER_MISMATCH, "MCP-Protocol-Version does not match request _meta.")
        if not has_id:
            return None

        try:
            if method == "server/discover":
                result = {
                    "supportedVersions": [PROTOCOL_VERSION],
                    "capabilities": {"tools": {}, "resources": {}},
                    "ttlMs": 3600000,
                    "cacheScope": "public",
                    "instructions": "Use ialocal_list_models to inspect local executors. Use ialocal_chat for model inference; tool calls are local and remain subject to IAlocal policy.",
                }
            elif method == "tools/list":
                result = {"tools": TOOLS, "ttlMs": 30000, "cacheScope": "public"}
            elif method == "tools/call":
                result = self._tool_call(params)
            elif method == "resources/list":
                result = {"resources": RESOURCES, "ttlMs": 30000, "cacheScope": "private"}
            elif method == "resources/read":
                result = self._resource_read(params)
            elif method == "prompts/list":
                result = {"prompts": [], "ttlMs": 60000, "cacheScope": "public"}
            elif method == "ping" and requested_version == LEGACY_PROTOCOL_VERSION:
                result = {}
            else:
                return _failure(req_id, ERR_METHOD_NOT_FOUND, "Method not found: " + method)
            return _success(req_id, result, version=requested_version)
        except ValueError as exc:
            return _failure(req_id, ERR_INVALID_PARAMS, str(exc))
        except Exception as exc:
            return _failure(req_id, ERR_INTERNAL, "IAlocal operation failed: " + type(exc).__name__)

    def _tool_call(self, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(name, str) or not isinstance(arguments, dict):
            raise ValueError("tools/call requires name and object arguments")
        if name == "ialocal_health":
            payload = self._health()
        elif name == "ialocal_list_models":
            payload = self._models(arguments)
        elif name == "ialocal_hardware_diagnostics":
            payload = self._hardware(arguments)
        elif name == "ialocal_search_memory":
            payload = self._search_memory(arguments)
        elif name == "ialocal_chat":
            payload = self._chat(arguments)
        else:
            raise ValueError("unknown_tool")
        return {
            "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
            "isError": False,
        }

    def _health(self) -> dict[str, Any]:
        models = self.agent_mod.ollama_chat_models()
        return {
            "status": "ok",
            "version": str(getattr(self.agent_mod, "VERSION", "0.31.85")),
            "platform": platform.platform(),
            "online": bool(models.get("online")),
            "llama_cpp_online": bool(models.get("llama_cpp_online")),
            "model_count": len(models.get("models", [])),
        }

    def _models(self, arguments: dict[str, Any]) -> dict[str, Any]:
        payload = self.agent_mod.ollama_chat_models()
        models = payload.get("models", [])
        if arguments.get("ready_only") is True:
            models = [item for item in models if isinstance(item, dict) and item.get("ready") is True]
        return {
            "online": bool(payload.get("online")),
            "llama_cpp_online": bool(payload.get("llama_cpp_online")),
            "count": len(models),
            "models": models,
        }

    def _hardware(self, arguments: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = {"hardware": self.agent_mod.collect_hardware_snapshot()}
        if arguments.get("include_telemetry", True) is True:
            result["telemetry"] = self.agent_mod.collect_resource_telemetry()
        return result

    def _search_memory(self, arguments: dict[str, Any]) -> dict[str, Any]:
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query_required")
        limit = arguments.get("limit", 5)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 16:
            raise ValueError("invalid_limit")
        store = self.agent_mod.conversation_memory.ConversationStore(_ai_root())
        conversation_id = arguments.get("conversation_id")
        if isinstance(conversation_id, str) and conversation_id.strip():
            return store.search(conversation_id.strip(), query.strip(), limit=limit)
        db = getattr(store, "database_path", None)
        if not db or not Path(db).is_file():
            return {"query": query, "matches": [], "searched_conversations": 0}
        matches: list[dict[str, Any]] = []
        with sqlite3.connect(str(db)) as conn:
            rows = conn.execute(
                "SELECT conversation_id FROM conversations ORDER BY updated_at DESC LIMIT 10"
            ).fetchall()
        for row in rows:
            cid = str(row[0])
            result = store.search(cid, query.strip(), limit=limit)
            for item in result.get("results", []):
                if isinstance(item, dict):
                    matches.append({**item, "conversation_id": cid})
        matches.sort(
            key=lambda item: (
                float(item.get("rerank_score") or item.get("fusion_score") or 0.0),
                float(item.get("fusion_score") or 0.0),
            ),
            reverse=True,
        )
        return {
            "query": query.strip(),
            "searched_conversations": len(rows),
            "matches": matches[:limit],
            "retrieval": "local_conversation_memory",
        }

    def _chat(self, arguments: dict[str, Any]) -> dict[str, Any]:
        model = arguments.get("model")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("model_required")
        messages = arguments.get("messages")
        if not isinstance(messages, list):
            prompt = arguments.get("prompt")
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("prompt_or_messages_required")
            messages = []
            if isinstance(arguments.get("system"), str) and arguments["system"].strip():
                messages.append({"role": "system", "content": arguments["system"].strip()})
            messages.append({"role": "user", "content": prompt.strip()})
        payload = {"messages": messages}
        options = openai_compat.generation_options(arguments)
        normalized = openai_compat.normalize_messages(payload["messages"], tools_enabled=False)
        result = openai_compat.dispatch_chat(
            self.agent_mod,
            model.strip(),
            normalized,
            options=options,
            think=arguments.get("think") if isinstance(arguments.get("think"), bool) else None,
        )
        return {
            "model": str(result.get("model") or model),
            "content": str(result.get("content") or ""),
            "thinking": str(result.get("thinking") or ""),
            "usage": {
                "prompt_tokens": int(result.get("prompt_eval_count") or 0),
                "completion_tokens": int(result.get("eval_count") or 0),
            },
        }

    def _resource_read(self, params: dict[str, Any]) -> dict[str, Any]:
        uri = params.get("uri")
        if uri == "ialocal://status":
            data = self._health()
        elif uri == "ialocal://models":
            data = self._models({})
        elif uri == "ialocal://hardware":
            data = self.agent_mod.collect_hardware_snapshot()
        else:
            raise ValueError("resource_not_found")
        return {
            "contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(data, ensure_ascii=False)}],
            "ttlMs": 30000,
            "cacheScope": "private",
        }


def handle_stdio_message(server: MCPServer, message: Any) -> dict[str, Any] | None:
    return server.handle_message(message, transport="stdio")


def run_stdio_server(agent_mod: Any, *, stdin: TextIO | None = None, stdout: TextIO | None = None) -> int:
    reader = stdin if stdin is not None else sys.stdin
    writer = stdout if stdout is not None else sys.stdout
    server = MCPServer(agent_mod)
    for line in reader:
        raw = line.strip()
        if not raw:
            continue
        response: dict[str, Any] | None
        try:
            message = json.loads(raw)
        except json.JSONDecodeError:
            response = _failure(None, ERR_PARSE, "Parse error.")
        else:
            response = handle_stdio_message(server, message)
        if response is not None:
            writer.write(json.dumps(response, ensure_ascii=False, separators=(",", ":")) + "\n")
            writer.flush()
    return 0


def handle_http(handler: Any, _params: dict[str, str], agent_mod: Any) -> None:
    use_cors = bool(handler.headers.get("Origin"))
    allowed, status, error = openai_compat.authorize(handler)
    if not allowed:
        handler._json(status, error or openai_compat.error_payload("Unauthorized"), cors=use_cors)
        return
    version = handler.headers.get("MCP-Protocol-Version", "")
    method_header = handler.headers.get("Mcp-Method", "")
    name_header = handler.headers.get("Mcp-Name", "")
    if handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
        handler._json(415, _failure(None, ERR_INVALID_REQUEST, "Content-Type must be application/json."), cors=use_cors)
        return
    accept = handler.headers.get("Accept", "")
    accepted_types = {
        item.split(";", 1)[0].strip().lower()
        for item in accept.split(",") if item.strip()
    }
    if not {"application/json", "text/event-stream"}.issubset(accepted_types):
        handler._json(406, _failure(None, ERR_INVALID_REQUEST, "Accept must include application/json and text/event-stream."), cors=use_cors)
        return
    try:
        body = openai_compat.read_json_body(handler)
    except ValueError as exc:
        handler._json(400, _failure(None, ERR_PARSE, str(exc)), cors=use_cors)
        return
    method = body.get("method")
    params = body.get("params") or {}
    if not isinstance(method, str) or not isinstance(params, dict):
        handler._json(400, _failure(body.get("id"), ERR_INVALID_REQUEST, "Invalid method or params."), cors=use_cors)
        return
    if not version:
        handler._json(400, _failure(body.get("id"), ERR_UNSUPPORTED_VERSION, "MCP-Protocol-Version header required.", {"supported": [PROTOCOL_VERSION, LEGACY_PROTOCOL_VERSION]}), cors=use_cors)
        return
    if version == PROTOCOL_VERSION:
        if (
            not isinstance(method_header, str)
            or not method_header.isascii()
            or any(ord(ch) < 32 or ord(ch) > 126 for ch in method_header)
            or method_header != method
        ):
            handler._json(400, _failure(body.get("id"), ERR_HEADER_MISMATCH, "Mcp-Method header mismatch or invalid characters."), cors=use_cors)
            return
        requires_name = method in {"tools/call", "prompts/get", "resources/read"}
        expected_name = (
            params.get("name") if method in {"tools/call", "prompts/get"}
            else params.get("uri") if method == "resources/read"
            else None
        )
        if requires_name:
            decoded_name = name_header
            encoded_name = (
                isinstance(name_header, str)
                and name_header.startswith("=?base64?")
                and name_header.endswith("?=")
            )
            if encoded_name:
                try:
                    import base64
                    decoded_name = base64.b64decode(name_header[9:-2], validate=True).decode("utf-8")
                except (ValueError, UnicodeError):
                    handler._json(400, _failure(body.get("id"), ERR_HEADER_MISMATCH, "Invalid encoded Mcp-Name header."), cors=use_cors)
                    return
            elif not isinstance(name_header, str) or any(ord(ch) < 0x20 or ord(ch) > 0x7E for ch in name_header):
                handler._json(400, _failure(body.get("id"), ERR_HEADER_MISMATCH, "Mcp-Name must be visible ASCII or the Base64 sentinel form."), cors=use_cors)
                return
            if (
                not isinstance(expected_name, str)
                or not isinstance(decoded_name, str)
                or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in decoded_name)
                or decoded_name != expected_name
            ):
                handler._json(400, _failure(body.get("id"), ERR_HEADER_MISMATCH, "Mcp-Name header mismatch."), cors=use_cors)
                return
        elif name_header:
            handler._json(400, _failure(body.get("id"), ERR_HEADER_MISMATCH, "Unexpected Mcp-Name header."), cors=use_cors)
            return
        if "id" not in body:
            # Modern Streamable HTTP uses stream closure for request cancellation;
            # client-sent JSON-RPC notifications are not part of this transport.
            handler._json(400, _failure(None, ERR_INVALID_REQUEST, "Client notifications are not supported over Streamable HTTP."), cors=use_cors)
            return
    elif version != LEGACY_PROTOCOL_VERSION:
        handler._json(400, _failure(body.get("id"), ERR_UNSUPPORTED_VERSION, "Unsupported MCP protocol version.", {"supported": [PROTOCOL_VERSION, LEGACY_PROTOCOL_VERSION]}), cors=use_cors)
        return
    server = MCPServer(agent_mod)
    response = server.handle_message(body, transport="http", header_version=version)
    if response is None:
        handler.send_response(202)
        if use_cors:
            handler._cors_headers()
        handler.send_header("Content-Length", "0")
        handler.end_headers()
        return
    if "error" in response and response["error"].get("code") == ERR_METHOD_NOT_FOUND:
        handler._json(404, response, cors=use_cors)
        return
    if "error" in response and response["error"].get("code") in {ERR_HEADER_MISMATCH, ERR_UNSUPPORTED_VERSION}:
        handler._json(400, response, cors=use_cors)
        return
    handler._json(200, response, cors=use_cors)


def register_routes(registry: http_router.RouteRegistry, agent_mod: Any) -> None:
    registry.register(
        "POST", "/v1/mcp", lambda handler, params: handle_http(handler, params, agent_mod),
        summary="MCP 2026-07-28 Streamable HTTP endpoint", tags=("MCP",), auth="bearer_or_loopback",
        request_schema={
            "type": "object", "required": ["jsonrpc", "id", "method", "params"],
            "properties": {"jsonrpc": {"const": "2.0"}, "id": {"type": ["string", "integer"]}, "method": {"type": "string"}, "params": {"type": "object"}},
        },
    )
