# SPDX-License-Identifier: GPL-2.0-only
"""Stdlib-only Model Context Protocol (MCP) JSON-RPC 2.0 server for IAlocal Agent.

Supports both transports:
- stdio: 'python3 agent/ialocal_agent.py --mcp-stdio'
- HTTP:  'POST /v1/mcp' on the local Agent loopback server

Implemented MCP methods:
- initialize
- notifications/initialized
- ping
- tools/list
- tools/call
- resources/list
- resources/read
"""
from __future__ import annotations

import json
import os
import platform
import sqlite3
import sys
from pathlib import Path
from typing import Any, TextIO

import conversation_memory
import http_router
import openai_compat

MCP_PROTOCOL_VERSION = "2024-11-05"
JSONRPC_VERSION = "2.0"

# Standard JSON-RPC 2.0 error codes
ERR_PARSE = -32700
ERR_INVALID_REQUEST = -32600
ERR_METHOD_NOT_FOUND = -32601
ERR_INVALID_PARAMS = -32602
ERR_INTERNAL = -32603

TOOLS_CATALOG: list[dict[str, Any]] = [
    {
        "name": "ialocal_health",
        "description": "Verifica a saúde do IAlocal Agent, versão, plataforma e disponibilidade dos runtimes locais (Ollama / llama.cpp).",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "ialocal_list_models",
        "description": "Lista todos os modelos de chat locais detectados pelo IAlocal (Ollama, llama.cpp GGUF, RustingStrata).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ready_only": {
                    "type": "boolean",
                    "description": "Se true, retorna apenas modelos prontos para inferência imediata.",
                    "default": False,
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ialocal_hardware_diagnostics",
        "description": "Retorna diagnóstico de hardware local (CPU, RAM, GPU, VRAM) e telemetria atual de recursos.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_telemetry": {
                    "type": "boolean",
                    "description": "Inclui telemetria instantânea de uso de CPU/RAM/GPU.",
                    "default": True,
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ialocal_search_memory",
        "description": "Pesquisa na memória persistente de conversas do IAlocal (busca híbrida FTS5/semântica em SQLite).",
        "inputSchema": {
            "type": "object",
            "required": ["query"],
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Texto ou termos a buscar nas conversas salvas.",
                },
                "conversation_id": {
                    "type": "string",
                    "description": "ID opcional de uma conversa específica; se omitido, busca nas conversas recentes.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 16,
                    "default": 5,
                    "description": "Número máximo de trechos retornados.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ialocal_chat",
        "description": "Executa uma geração de texto local usando um modelo instalado no IAlocal (Ollama ou llama.cpp).",
        "inputSchema": {
            "type": "object",
            "required": ["model"],
            "properties": {
                "model": {
                    "type": "string",
                    "description": "Nome do modelo local (ex.: qwen2.5:7b ou modelo GGUF ativo).",
                },
                "prompt": {
                    "type": "string",
                    "description": "Mensagem simples do usuário (use 'prompt' ou 'messages').",
                },
                "system": {
                    "type": "string",
                    "description": "Instrução de sistema opcional.",
                },
                "messages": {
                    "type": "array",
                    "description": "Lista completa de mensagens no formato [{role, content}].",
                    "items": {
                        "type": "object",
                        "required": ["role", "content"],
                        "properties": {
                            "role": {"type": "string"},
                            "content": {"type": "string"},
                        },
                    },
                },
                "temperature": {"type": "number"},
                "max_tokens": {"type": "integer"},
                "think": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
    },
]

RESOURCES_CATALOG: list[dict[str, Any]] = [
    {
        "uri": "ialocal://status",
        "name": "IAlocal Agent Status",
        "description": "Estado atual do IAlocal Agent, plataforma e conectividade com Ollama.",
        "mimeType": "application/json",
    },
    {
        "uri": "ialocal://models",
        "name": "IAlocal Local Models",
        "description": "Lista completa de modelos de chat locais detectados pelo IAlocal.",
        "mimeType": "application/json",
    },
    {
        "uri": "ialocal://hardware",
        "name": "IAlocal Hardware Snapshot",
        "description": "Inventário de CPU, memória e GPUs detectadas no host local.",
        "mimeType": "application/json",
    },
]


def _ai_root() -> Path:
    return Path(
        os.environ.get("IALOCAL_AI_ROOT", str(Path.home() / ".local" / "share" / "ialocal" / "AI"))
    ).expanduser()


def _jsonrpc_result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": JSONRPC_VERSION, "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": JSONRPC_VERSION, "id": req_id, "error": err}


class MCPServer:
    """Stateless JSON-RPC 2.0 dispatcher exposing IAlocal capabilities via MCP."""

    def __init__(self, agent_mod: Any) -> None:
        self.agent_mod = agent_mod

    def handle_message(self, message: Any) -> dict[str, Any] | None:
        """Process one parsed JSON-RPC 2.0 message. Returns None for notifications."""
        if not isinstance(message, dict):
            return _jsonrpc_error(None, ERR_INVALID_REQUEST, "Request must be a JSON object.")
        if message.get("jsonrpc") != JSONRPC_VERSION:
            return _jsonrpc_error(message.get("id"), ERR_INVALID_REQUEST, "Field 'jsonrpc' must be '2.0'.")

        method = message.get("method")
        if not isinstance(method, str) or not method:
            return _jsonrpc_error(message.get("id"), ERR_INVALID_REQUEST, "Field 'method' must be a non-empty string.")

        has_id = "id" in message
        req_id = message.get("id")
        params = message.get("params")
        if params is None:
            params = {}
        if not isinstance(params, dict):
            if not has_id:
                return None
            return _jsonrpc_error(req_id, ERR_INVALID_PARAMS, "Field 'params' must be an object.")

        # Notifications do not receive a JSON-RPC response
        if method == "notifications/initialized" or (method.startswith("notifications/") and not has_id):
            return None

        try:
            if method == "initialize":
                result = self._handle_initialize(params)
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS_CATALOG}
            elif method == "tools/call":
                result = self._handle_tools_call(params)
            elif method == "resources/list":
                result = {"resources": RESOURCES_CATALOG}
            elif method == "resources/read":
                result = self._handle_resources_read(params)
            else:
                return _jsonrpc_error(req_id, ERR_METHOD_NOT_FOUND, f"Unknown MCP method: {method}")
        except ValueError as exc:
            return _jsonrpc_error(req_id, ERR_INVALID_PARAMS, str(exc))
        except Exception as exc:
            return _jsonrpc_error(req_id, ERR_INTERNAL, f"Internal MCP error: {type(exc).__name__}: {exc}")

        if not has_id:
            return None
        return _jsonrpc_result(req_id, result)

    def _handle_initialize(self, params: dict[str, Any]) -> dict[str, Any]:
        requested_version = str(params.get("protocolVersion") or MCP_PROTOCOL_VERSION)
        version = str(getattr(self.agent_mod, "VERSION", "0.31.83"))
        return {
            "protocolVersion": requested_version if requested_version else MCP_PROTOCOL_VERSION,
            "capabilities": {
                "tools": {"listChanged": False},
                "resources": {"subscribe": False, "listChanged": False},
            },
            "serverInfo": {
                "name": "ialocal-mcp",
                "version": version,
            },
        }

    def _handle_tools_call(self, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(name, str) or not name:
            raise ValueError("tools/call requires a non-empty string 'name'.")
        if not isinstance(arguments, dict):
            raise ValueError("tools/call 'arguments' must be an object.")

        try:
            if name == "ialocal_health":
                payload = self._tool_health()
            elif name == "ialocal_list_models":
                payload = self._tool_list_models(arguments)
            elif name == "ialocal_hardware_diagnostics":
                payload = self._tool_hardware(arguments)
            elif name == "ialocal_search_memory":
                payload = self._tool_search_memory(arguments)
            elif name == "ialocal_chat":
                payload = self._tool_chat(arguments)
            else:
                raise ValueError(f"Unknown MCP tool: {name}")
            return {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(payload, ensure_ascii=False, indent=2),
                    }
                ],
                "isError": False,
            }
        except ValueError:
            raise
        except Exception as exc:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(
                            {"error": type(exc).__name__, "message": str(exc)},
                            ensure_ascii=False,
                        ),
                    }
                ],
                "isError": True,
            }

    def _handle_resources_read(self, params: dict[str, Any]) -> dict[str, Any]:
        uri = params.get("uri")
        if not isinstance(uri, str) or not uri:
            raise ValueError("resources/read requires a non-empty string 'uri'.")

        if uri == "ialocal://status":
            data = self._tool_health()
        elif uri == "ialocal://models":
            data = self.agent_mod.ollama_chat_models()
        elif uri == "ialocal://hardware":
            data = self.agent_mod.collect_hardware_snapshot()
        else:
            raise ValueError(f"Unknown MCP resource URI: {uri}")

        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": "application/json",
                    "text": json.dumps(data, ensure_ascii=False, indent=2),
                }
            ]
        }

    def _tool_health(self) -> dict[str, Any]:
        version = str(getattr(self.agent_mod, "VERSION", "0.31.83"))
        models_info: dict[str, Any] = {}
        try:
            models_info = self.agent_mod.ollama_chat_models()
        except Exception:
            models_info = {}
        return {
            "status": "ok",
            "agent": "IAlocal Agent",
            "version": version,
            "platform": platform.platform(),
            "ollama_online": bool(models_info.get("online", False)),
            "llama_cpp_online": bool(models_info.get("llama_cpp_online", False)),
            "model_count": len(models_info.get("models", [])) if isinstance(models_info.get("models"), list) else 0,
        }

    def _tool_list_models(self, arguments: dict[str, Any]) -> dict[str, Any]:
        ready_only = bool(arguments.get("ready_only", False))
        payload = self.agent_mod.ollama_chat_models()
        models = payload.get("models", [])
        if ready_only:
            models = [m for m in models if isinstance(m, dict) and m.get("ready")]
        return {
            "online": bool(payload.get("online", False)),
            "llama_cpp_online": bool(payload.get("llama_cpp_online", False)),
            "count": len(models),
            "models": models,
        }

    def _tool_hardware(self, arguments: dict[str, Any]) -> dict[str, Any]:
        include_telemetry = bool(arguments.get("include_telemetry", True))
        snapshot = self.agent_mod.collect_hardware_snapshot()
        result: dict[str, Any] = {"hardware": snapshot}
        if include_telemetry:
            try:
                result["telemetry"] = self.agent_mod.collect_resource_telemetry()
            except Exception as exc:
                result["telemetry_error"] = type(exc).__name__
        return result

    def _tool_search_memory(self, arguments: dict[str, Any]) -> dict[str, Any]:
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip():
            raise ValueError("ialocal_search_memory requires a non-empty 'query'.")
        limit = int(arguments.get("limit", 5))
        limit = max(1, min(16, limit))
        conversation_id = arguments.get("conversation_id")

        store = conversation_memory.ConversationStore(_ai_root())
        if isinstance(conversation_id, str) and conversation_id.strip():
            return store.search(conversation_id.strip(), query.strip(), limit=limit)

        # Search across the most recent conversations stored in SQLite
        db_path = getattr(store, "db_path", None)
        if db_path is None or not Path(db_path).is_file():
            return {"query": query.strip(), "matches": [], "searched_conversations": 0}

        conv_ids: list[str] = []
        try:
            conn = sqlite3.connect(str(db_path))
            try:
                rows = conn.execute(
                    "SELECT id FROM conversations ORDER BY updated_at DESC LIMIT 10"
                ).fetchall()
                conv_ids = [str(row[0]) for row in rows if row and row[0]]
            finally:
                conn.close()
        except sqlite3.Error:
            conv_ids = []

        all_matches: list[dict[str, Any]] = []
        for cid in conv_ids:
            try:
                res = store.search(cid, query.strip(), limit=limit)
                for item in res.get("results") or res.get("chunks") or res.get("matches") or []:
                    if isinstance(item, dict):
                        entry = dict(item)
                        entry.setdefault("conversation_id", cid)
                        all_matches.append(entry)
            except Exception:
                continue

        all_matches.sort(key=lambda item: float(item.get("score") or 0.0), reverse=True)
        return {
            "query": query.strip(),
            "searched_conversations": len(conv_ids),
            "matches": all_matches[:limit],
        }

    def _tool_chat(self, arguments: dict[str, Any]) -> dict[str, Any]:
        model = arguments.get("model")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("ialocal_chat requires a non-empty 'model'.")

        messages: list[dict[str, Any]] = []
        if isinstance(arguments.get("messages"), list) and arguments["messages"]:
            messages = openai_compat._normalize_openai_messages(arguments["messages"])
        else:
            prompt = arguments.get("prompt")
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("ialocal_chat requires either 'prompt' or 'messages'.")
            system_msg = arguments.get("system")
            if isinstance(system_msg, str) and system_msg.strip():
                messages.append({"role": "system", "content": system_msg.strip()})
            messages.append({"role": "user", "content": prompt.strip()})

        options = openai_compat._extract_generation_options(arguments)
        think = arguments.get("think") if isinstance(arguments.get("think"), bool) else None
        result = self.agent_mod.ollama_chat(
            model.strip(),
            messages,
            options=options,
            think=think,
        )
        return {
            "model": str(result.get("model") or model.strip()),
            "content": str(result.get("content") or ""),
            "thinking": str(result.get("thinking") or ""),
            "usage": {
                "prompt_tokens": int(result.get("prompt_eval_count") or 0),
                "completion_tokens": int(result.get("eval_count") or 0),
            },
        }


def run_stdio_server(
    agent_mod: Any,
    *,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
) -> int:
    """Run the MCP JSON-RPC 2.0 server over newline-delimited stdio."""
    reader = stdin if stdin is not None else sys.stdin
    writer = stdout if stdout is not None else sys.stdout
    server = MCPServer(agent_mod)

    for raw_line in reader:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            response = _jsonrpc_error(None, ERR_PARSE, f"Parse error: {exc}")
        else:
            response = server.handle_message(message)
        if response is not None:
            writer.write(json.dumps(response, ensure_ascii=False) + "\n")
            writer.flush()
    return 0


def handle_mcp_http(handler: Any, _params: dict[str, str], agent_mod: Any) -> None:
    """Handle POST /v1/mcp over HTTP with loopback + Origin + optional Bearer auth."""
    use_cors = bool(handler.headers.get("Origin"))
    allowed, status, err = openai_compat.authorize_api_request(handler)
    if not allowed:
        handler._json(status, err or {"error": "unauthorized"}, cors=use_cors)
        return

    try:
        body = openai_compat._read_json_body(handler)
    except ValueError as exc:
        handler._json(
            400,
            _jsonrpc_error(None, ERR_PARSE, f"Invalid JSON-RPC payload: {exc}"),
            cors=use_cors,
        )
        return

    server = MCPServer(agent_mod)
    response = server.handle_message(body)
    if response is None:
        handler.send_response(202)
        if use_cors:
            handler._cors_headers()
        handler.send_header("Content-Length", "0")
        handler.end_headers()
        return
    handler._json(200, response, cors=use_cors)


def register_routes(registry: http_router.RouteRegistry, agent_mod: Any) -> None:
    """Register the HTTP MCP endpoint on the shared RouteRegistry."""
    registry.register(
        "POST",
        "/v1/mcp",
        lambda h, p: handle_mcp_http(h, p, agent_mod),
        summary="MCP JSON-RPC 2.0 endpoint",
        description=(
            "Servidor Model Context Protocol (MCP) sobre HTTP JSON-RPC 2.0 "
            "(initialize, ping, tools/list, tools/call, resources/list, resources/read)."
        ),
        tags=("MCP",),
        auth_mode="api_or_web",
        request_schema={
            "type": "object",
            "required": ["jsonrpc", "method"],
            "properties": {
                "jsonrpc": {"type": "string", "const": "2.0"},
                "id": {"type": ["string", "integer", "null"]},
                "method": {"type": "string"},
                "params": {"type": "object"},
            },
        },
        response_schema={
            "type": "object",
            "properties": {
                "jsonrpc": {"type": "string"},
                "id": {"type": ["string", "integer", "null"]},
                "result": {"type": "object"},
                "error": {"type": "object"},
            },
        },
    )
