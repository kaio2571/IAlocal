# SPDX-License-Identifier: GPL-2.0-only
"""Declarative HTTP router and OpenAPI 3.1 specification generator for IAlocal Agent.

Stdlib-only (Python 3.10+). Supports exact paths, parameterized paths
(e.g. '/v1/agents/team/sessions/{session_id}'), and automatic OpenAPI 3.1.0
document generation served at 'GET /v1/openapi.json'.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

_PARAM_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")

RouteHandler = Callable[[Any, dict[str, str]], None]


def _compile_path_pattern(
    path: str,
    param_patterns: dict[str, str] | None = None,
) -> tuple[re.Pattern[str] | None, tuple[str, ...]]:
    """Compile an OpenAPI-style path template into a regex if it has parameters."""
    params = tuple(_PARAM_RE.findall(path))
    if not params:
        return None, ()
    overrides = param_patterns or {}
    parts: list[str] = []
    last = 0
    for match in _PARAM_RE.finditer(path):
        parts.append(re.escape(path[last : match.start()]))
        name = match.group(1)
        expr = overrides.get(name, r"[^/]+")
        parts.append(f"(?P<{name}>{expr})")
        last = match.end()
    parts.append(re.escape(path[last:]))
    return re.compile("^" + "".join(parts) + "$"), params


@dataclass(frozen=True)
class RouteSpec:
    """Declarative metadata and optional handler for an HTTP route."""

    method: str
    path: str
    handler: RouteHandler | None = None
    summary: str = ""
    description: str = ""
    tags: tuple[str, ...] = ()
    auth_mode: str = "web"  # "web" | "api_or_web" | "public_health" | "codehub"
    request_schema: dict[str, Any] | None = None
    response_schema: dict[str, Any] | None = None
    response_content_type: str = "application/json"
    pattern: re.Pattern[str] | None = None
    param_names: tuple[str, ...] = field(default_factory=tuple)


class RouteRegistry:
    """Thread-safe-after-init registry for HTTP routes and OpenAPI 3.1 export."""

    def __init__(self) -> None:
        self._exact: dict[tuple[str, str], RouteSpec] = {}
        self._parameterized: list[RouteSpec] = []
        self._ordered: list[RouteSpec] = []

    def register(
        self,
        method: str,
        path: str,
        handler: RouteHandler | None = None,
        *,
        summary: str = "",
        description: str = "",
        tags: tuple[str, ...] | list[str] = (),
        auth_mode: str = "web",
        request_schema: dict[str, Any] | None = None,
        response_schema: dict[str, Any] | None = None,
        response_content_type: str = "application/json",
        param_patterns: dict[str, str] | None = None,
    ) -> RouteSpec:
        normalized_method = method.upper().strip()
        if normalized_method not in {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}:
            raise ValueError(f"Unsupported HTTP method: {method}")
        if not path.startswith("/"):
            raise ValueError(f"Route path must start with '/': {path}")

        pattern, param_names = _compile_path_pattern(path, param_patterns)
        spec = RouteSpec(
            method=normalized_method,
            path=path,
            handler=handler,
            summary=summary or f"{normalized_method} {path}",
            description=description,
            tags=tuple(tags),
            auth_mode=auth_mode,
            request_schema=request_schema,
            response_schema=response_schema,
            response_content_type=response_content_type,
            pattern=pattern,
            param_names=param_names,
        )

        self._ordered = [
            existing
            for existing in self._ordered
            if not (existing.method == normalized_method and existing.path == path)
        ]
        self._ordered.append(spec)

        if pattern is None:
            self._exact[(normalized_method, path)] = spec
        else:
            self._parameterized = [
                existing
                for existing in self._parameterized
                if not (existing.method == normalized_method and existing.path == path)
            ]
            self._parameterized.append(spec)
        return spec

    def get(self, path: str, **kwargs: Any) -> Callable[[RouteHandler], RouteHandler]:
        def decorator(fn: RouteHandler) -> RouteHandler:
            self.register("GET", path, fn, **kwargs)
            return fn

        return decorator

    def post(self, path: str, **kwargs: Any) -> Callable[[RouteHandler], RouteHandler]:
        def decorator(fn: RouteHandler) -> RouteHandler:
            self.register("POST", path, fn, **kwargs)
            return fn

        return decorator

    def delete(self, path: str, **kwargs: Any) -> Callable[[RouteHandler], RouteHandler]:
        def decorator(fn: RouteHandler) -> RouteHandler:
            self.register("DELETE", path, fn, **kwargs)
            return fn

        return decorator

    def match(self, method: str, path: str) -> tuple[RouteSpec, dict[str, str]] | None:
        normalized_method = method.upper().strip()
        exact = self._exact.get((normalized_method, path))
        if exact is not None:
            return exact, {}
        for spec in self._parameterized:
            if spec.method != normalized_method or spec.pattern is None:
                continue
            matched = spec.pattern.fullmatch(path)
            if matched is not None:
                return spec, matched.groupdict()
        return None

    def dispatch(self, method: str, path: str, request_handler: Any) -> bool:
        """Dispatch to a registered handler. Returns True if a handler executed."""
        found = self.match(method, path)
        if found is None:
            return False
        spec, params = found
        if spec.handler is None:
            return False
        spec.handler(request_handler, params)
        return True

    def routes(self) -> list[RouteSpec]:
        return list(self._ordered)

    def openapi_spec(
        self,
        *,
        title: str = "IAlocal Agent API",
        version: str = "0.31.83",
        server_url: str = "http://127.0.0.1:47653",
        description: str = (
            "API local do IAlocal Agent para gerenciamento de modelos, chat local "
            "(incluindo gateway compatível com OpenAI), servidor MCP (Model Context Protocol), "
            "equipes de agentes, geração de mídia e diagnóstico de hardware."
        ),
    ) -> dict[str, Any]:
        """Generate a valid OpenAPI 3.1.0 specification from registered routes."""
        paths: dict[str, dict[str, Any]] = {}
        seen_tags: list[str] = []

        for spec in self._ordered:
            for tag in spec.tags:
                if tag not in seen_tags:
                    seen_tags.append(tag)

            operation: dict[str, Any] = {
                "summary": spec.summary,
                "operationId": _operation_id(spec.method, spec.path),
                "tags": list(spec.tags) if spec.tags else ["General"],
                "responses": {
                    "200": {
                        "description": "Resposta bem-sucedida",
                        "content": {
                            spec.response_content_type: {
                                "schema": spec.response_schema or {"type": "object"},
                            }
                        },
                    },
                    "403": {
                        "description": "Origem, Host ou credencial não autorizada",
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/ErrorResponse"}
                            }
                        },
                    },
                },
            }
            if spec.description:
                operation["description"] = spec.description

            if spec.param_names:
                operation["parameters"] = [
                    {
                        "name": name,
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string"},
                    }
                    for name in spec.param_names
                ]

            if spec.request_schema is not None:
                operation["requestBody"] = {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": spec.request_schema,
                        }
                    },
                }

            if spec.auth_mode == "api_or_web":
                operation["security"] = [
                    {"BearerAuth": []},
                    {"IAlocalClientHeader": []},
                    {},
                ]
            elif spec.auth_mode == "codehub":
                operation["security"] = [
                    {"IAlocalClientHeader": [], "CodehubSessionHeader": []}
                ]
            elif spec.auth_mode == "web":
                operation["security"] = [{"IAlocalClientHeader": []}]
            else:
                operation["security"] = []

            path_item = paths.setdefault(spec.path, {})
            path_item[spec.method.lower()] = operation

        return {
            "openapi": "3.1.0",
            "info": {
                "title": title,
                "version": version,
                "description": description,
                "license": {"name": "GPL-2.0-only"},
            },
            "servers": [
                {
                    "url": server_url,
                    "description": "IAlocal Agent loopback server",
                }
            ],
            "tags": [{"name": tag} for tag in seen_tags],
            "paths": paths,
            "components": {
                "securitySchemes": {
                    "BearerAuth": {
                        "type": "http",
                        "scheme": "bearer",
                        "description": (
                            "Token opcional definido pela variável de ambiente "
                            "IALOCAL_API_KEY para clientes SDK/CLI em loopback."
                        ),
                    },
                    "IAlocalClientHeader": {
                        "type": "apiKey",
                        "in": "header",
                        "name": "X-IAlocal-Client",
                        "description": "Cabeçalho obrigatório para a interface web (valor: web-v1).",
                    },
                    "CodehubSessionHeader": {
                        "type": "apiKey",
                        "in": "header",
                        "name": "X-IAlocal-Codehub-Session",
                        "description": "Token de sessão local do CodeHub.",
                    },
                },
                "schemas": {
                    "ErrorResponse": {
                        "type": "object",
                        "properties": {
                            "error": {},
                            "message": {"type": "string"},
                        },
                    },
                    "OpenAIErrorEnvelope": {
                        "type": "object",
                        "required": ["error"],
                        "properties": {
                            "error": {
                                "type": "object",
                                "required": ["message", "type", "code"],
                                "properties": {
                                    "message": {"type": "string"},
                                    "type": {"type": "string"},
                                    "code": {"type": ["string", "null"]},
                                },
                            }
                        },
                    },
                },
            },
        }


def _operation_id(method: str, path: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", path.strip("/")).strip("_") or "root"
    return f"{method.lower()}_{slug}"
