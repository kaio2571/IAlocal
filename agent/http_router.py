# SPDX-License-Identifier: GPL-3.0-or-later
"""Small declarative router for additive IAlocal API surfaces.

Existing web routes remain in AgentHandler until they are migrated deliberately.
This registry owns only new compatibility endpoints and their OpenAPI contract.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable

RouteHandler = Callable[[Any, dict[str, str]], None]
_PARAMETER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


@dataclass(frozen=True)
class Route:
    method: str
    path: str
    handler: RouteHandler | None
    summary: str
    tags: tuple[str, ...]
    auth: str
    request_schema: dict[str, Any] | None = None
    response_schema: dict[str, Any] | None = None
    response_content_type: str = "application/json"
    pattern: re.Pattern[str] | None = None
    parameters: tuple[str, ...] = ()


class RouteRegistry:
    def __init__(self) -> None:
        self._routes: list[Route] = []

    def register(
        self,
        method: str,
        path: str,
        handler: RouteHandler | None,
        *,
        summary: str = "",
        tags: tuple[str, ...] = (),
        auth: str = "loopback",
        request_schema: dict[str, Any] | None = None,
        response_schema: dict[str, Any] | None = None,
        response_content_type: str = "application/json",
    ) -> None:
        method = method.strip().upper()
        if method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
            raise ValueError("unsupported_http_method")
        if not path.startswith("/") or "?" in path:
            raise ValueError("invalid_route_path")
        names = tuple(_PARAMETER.findall(path))
        pattern = None
        if names:
            pieces: list[str] = []
            offset = 0
            for match in _PARAMETER.finditer(path):
                pieces.append(re.escape(path[offset:match.start()]))
                pieces.append(f"(?P<{match.group(1)}>[^/]+)")
                offset = match.end()
            pieces.append(re.escape(path[offset:]))
            pattern = re.compile("^" + "".join(pieces) + "$")
        route = Route(
            method=method,
            path=path,
            handler=handler,
            summary=summary or f"{method} {path}",
            tags=tuple(tags),
            auth=auth,
            request_schema=request_schema,
            response_schema=response_schema,
            response_content_type=response_content_type,
            pattern=pattern,
            parameters=names,
        )
        self._routes = [item for item in self._routes if (item.method, item.path) != (method, path)]
        self._routes.append(route)

    def match(self, method: str, path: str) -> tuple[Route, dict[str, str]] | None:
        method = method.strip().upper()
        for route in self._routes:
            if route.method != method:
                continue
            if route.pattern is None and route.path == path:
                return route, {}
            if route.pattern is not None:
                matched = route.pattern.fullmatch(path)
                if matched is not None:
                    return route, matched.groupdict()
        return None

    def dispatch(self, method: str, path: str, request_handler: Any) -> bool:
        matched = self.match(method, path)
        if matched is None:
            return False
        route, params = matched
        if route.handler is None:
            return False
        route.handler(request_handler, params)
        return True

    def routes(self) -> list[Route]:
        return list(self._routes)

    def openapi_spec(self, *, version: str, server_url: str = "http://127.0.0.1:47653") -> dict[str, Any]:
        paths: dict[str, dict[str, Any]] = {}
        tags: list[str] = []
        for route in self._routes:
            operation: dict[str, Any] = {
                "operationId": re.sub(r"[^A-Za-z0-9]+", "_", route.method + "_" + route.path).strip("_"),
                "summary": route.summary,
                "tags": list(route.tags) or ["Local API"],
                "responses": {
                    "200": {
                        "description": "Success",
                        "content": {
                            route.response_content_type: {
                                "schema": route.response_schema or {"type": "object"}
                            }
                        },
                    },
                    "400": {"description": "Invalid request"},
                    "401": {"description": "Authentication required"},
                    "403": {"description": "Forbidden"},
                    "500": {"description": "Internal error"},
                },
            }
            for tag in route.tags:
                if tag not in tags:
                    tags.append(tag)
            if route.parameters:
                operation["parameters"] = [
                    {"name": name, "in": "path", "required": True, "schema": {"type": "string"}}
                    for name in route.parameters
                ]
            if route.request_schema is not None:
                operation["requestBody"] = {
                    "required": True,
                    "content": {"application/json": {"schema": route.request_schema}},
                }
            if route.auth == "bearer_or_loopback":
                operation["security"] = [{"BearerAuth": []}, {}]
            elif route.auth == "none":
                operation["security"] = []
            else:
                operation["security"] = [{"IAlocalClient": []}]
            paths.setdefault(route.path, {})[route.method.lower()] = operation
        return {
            "openapi": "3.1.0",
            "info": {
                "title": "IAlocal Agent Compatibility API",
                "version": version,
                "license": {"name": "GPL-2.0-only"},
            },
            "servers": [{"url": server_url}],
            "tags": [{"name": tag} for tag in tags],
            "paths": paths,
            "components": {
                "securitySchemes": {
                    "BearerAuth": {"type": "http", "scheme": "bearer"},
                    "IAlocalClient": {
                        "type": "apiKey",
                        "in": "header",
                        "name": "X-IAlocal-Client",
                    },
                }
            },
        }
