# SPDX-License-Identifier: GPL-2.0-only
"""Extracted system, diagnostics, storage, update, and OpenAPI routes for IAlocal Agent.

All handlers resolve functions dynamically on 'agent_mod' so existing test
monkeypatches on 'ialocal_agent.*' continue to work with 100% compatibility.
"""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import http_router
import openai_compat


def _ai_root() -> Path:
    return Path(
        os.environ.get("IALOCAL_AI_ROOT", str(Path.home() / ".local" / "share" / "ialocal" / "AI"))
    ).expanduser()


def register_routes(registry: http_router.RouteRegistry, agent_mod: Any) -> None:
    """Register cohesive system/diagnostics/storage/openapi routes on the RouteRegistry."""

    def handle_health(handler: Any, _params: dict[str, str]) -> None:
        handler._json(200, {"status": "ok", "agent": "IAlocal Agent", "version": agent_mod.VERSION})

    def handle_openapi(handler: Any, _params: dict[str, str]) -> None:
        use_cors = bool(handler.headers.get("Origin"))
        allowed, status, err = openai_compat.authorize_api_request(handler)
        if not allowed:
            handler._json(status, err or {"error": "unauthorized"}, cors=use_cors)
            return
        spec = registry.openapi_spec(
            title="IAlocal Agent API",
            version=str(agent_mod.VERSION),
            server_url=f"http://{agent_mod.HOST}:{agent_mod.PORT}",
        )
        handler._json(200, spec, cors=use_cors)

    def handle_update_check(handler: Any, _params: dict[str, str]) -> None:
        try:
            handler._json(200, agent_mod.self_update.check_update(_ai_root(), agent_mod.VERSION))
        except Exception as exc:
            handler._json(503, {"error": "update_check_failed", "message": type(exc).__name__})

    def handle_update_status(handler: Any, _params: dict[str, str]) -> None:
        handler._json(200, agent_mod.self_update.read_status(_ai_root()))

    def handle_storage_overview(handler: Any, _params: dict[str, str]) -> None:
        try:
            handler._json(200, agent_mod.collect_storage_overview())
        except Exception as exc:
            logging.getLogger("ialocal.storage").exception("GET /v1/storage/overview failed")
            handler._json(500, {"error": "storage_overview_failed", "message": type(exc).__name__})

    def handle_storage_browse(handler: Any, _params: dict[str, str]) -> None:
        try:
            params = parse_qs(urlparse(handler.path).query)
            requested_path = params.get("path", [""])[0]
            limit = int(params.get("limit", ["250"])[0])
            handler._json(200, agent_mod.browse_storage_directory(requested_path, limit))
        except ValueError:
            handler._json(400, {"error": "invalid_storage_path_or_limit"})
        except PermissionError:
            handler._json(403, {"error": "storage_path_outside_mounted_volume"})
        except FileNotFoundError:
            handler._json(404, {"error": "storage_path_not_found"})
        except NotADirectoryError:
            handler._json(400, {"error": "storage_path_not_directory"})
        except Exception as exc:
            logging.getLogger("ialocal.storage").exception("GET /v1/storage/browse failed")
            handler._json(500, {"error": "storage_browse_failed", "message": type(exc).__name__})

    def handle_hardware(handler: Any, _params: dict[str, str]) -> None:
        try:
            handler._json(200, agent_mod.collect_hardware_snapshot())
        except Exception as exc:
            handler._json(500, {"error": "hardware_snapshot_failed", "message": type(exc).__name__})

    def handle_telemetry_resources(handler: Any, _params: dict[str, str]) -> None:
        try:
            handler._json(200, agent_mod.collect_resource_telemetry())
        except Exception as exc:
            logging.getLogger("ialocal.telemetry").exception("GET /v1/telemetry/resources failed")
            handler._json(500, {"error": "resource_telemetry_failed", "message": type(exc).__name__})

    def handle_environment_status(handler: Any, _params: dict[str, str]) -> None:
        try:
            handler._json(
                200,
                agent_mod.environment_provisioner.inspect_environment(
                    _ai_root(), agent_version=agent_mod.VERSION
                ),
            )
        except agent_mod.environment_provisioner.ManifestError as exc:
            handler._json(503, {"error": "environment_manifest_invalid", "reason": str(exc)[:160]})
        except Exception as exc:
            logging.getLogger("ialocal.environment").exception("GET /v1/environment/status failed")
            handler._json(503, {"error": "environment_diagnostic_failed", "message": type(exc).__name__})

    def handle_inventory(handler: Any, _params: dict[str, str]) -> None:
        try:
            handler._json(200, agent_mod.collect_inventory())
        except Exception as exc:
            handler._json(500, {"error": "inventory_failed", "message": type(exc).__name__})

    def handle_setup_status(handler: Any, _params: dict[str, str]) -> None:
        try:
            handler._json(200, agent_mod.ollama_setup_status())
        except Exception as exc:
            handler._json(500, {"error": "setup_status_failed", "message": type(exc).__name__})

    def handle_runtime_capabilities(handler: Any, _params: dict[str, str]) -> None:
        handler._json(
            200,
            {"python": bool(shutil.which("systemd-run") and os.environ.get("XDG_RUNTIME_DIR"))},
        )

    registry.register(
        "GET",
        "/health",
        handle_health,
        summary="Agent health check",
        tags=("System",),
        auth_mode="public_health",
    )
    registry.register(
        "GET",
        "/v1/openapi.json",
        handle_openapi,
        summary="OpenAPI 3.1.0 specification",
        description="Retorna a especificação OpenAPI 3.1.0 gerada dinamicamente pelo RouteRegistry.",
        tags=("System",),
        auth_mode="api_or_web",
    )
    registry.register(
        "GET",
        "/v1/update/check",
        handle_update_check,
        summary="Check for Agent updates",
        tags=("System",),
    )
    registry.register(
        "GET",
        "/v1/update/status",
        handle_update_status,
        summary="Read Agent update status",
        tags=("System",),
    )
    registry.register(
        "GET",
        "/v1/storage/overview",
        handle_storage_overview,
        summary="Storage volumes overview",
        tags=("Storage",),
    )
    registry.register(
        "GET",
        "/v1/storage/browse",
        handle_storage_browse,
        summary="Browse local storage directory",
        tags=("Storage",),
    )
    registry.register(
        "GET",
        "/v1/hardware",
        handle_hardware,
        summary="Hardware inventory snapshot",
        tags=("Hardware",),
    )
    registry.register(
        "GET",
        "/v1/telemetry/resources",
        handle_telemetry_resources,
        summary="Live CPU/RAM/GPU resource telemetry",
        tags=("Hardware",),
    )
    registry.register(
        "GET",
        "/v1/environment/status",
        handle_environment_status,
        summary="Linux environment & toolchain diagnostics",
        tags=("System",),
    )
    registry.register(
        "GET",
        "/v1/inventory",
        handle_inventory,
        summary="Full local AI inventory",
        tags=("Inventory",),
    )
    registry.register(
        "GET",
        "/v1/setup/status",
        handle_setup_status,
        summary="Agent and Ollama setup status",
        tags=("System",),
    )
    registry.register(
        "GET",
        "/v1/runtime/capabilities",
        handle_runtime_capabilities,
        summary="Sandboxed execution runtime capabilities",
        tags=("Runtime",),
    )

    metadata_routes: list[tuple[str, str, str, tuple[str, ...], str]] = [
        ("GET", "/v1/chat/models", "List local chat models (IAlocal WebUI format)", ("Chat",), "web"),
        ("POST", "/v1/chat", "Run local chat turn (IAlocal WebUI format)", ("Chat",), "web"),
        ("POST", "/v1/chat/stream", "Stream local chat turn as NDJSON", ("Chat",), "web"),
        ("POST", "/v1/chat/files", "Generate structured files from chat", ("Chat",), "web"),
        ("GET", "/v1/catalog/models", "Browse universal model catalog", ("Models",), "web"),
        ("POST", "/v1/models/pull", "Start Ollama model download", ("Models",), "web"),
        ("GET", "/v1/models/pulls", "List Ollama model download jobs", ("Models",), "web"),
        ("POST", "/v1/models/media/download", "Start Hugging Face specialized model download", ("Models",), "web"),
        ("GET", "/v1/models/gguf/runtime", "Inspect llama.cpp GGUF runtime status", ("Models",), "web"),
        ("GET", "/v1/agents/team/conversations", "List multi-agent team conversations", ("Agents",), "web"),
        ("POST", "/v1/agents/team/run", "Run multi-agent team task", ("Agents",), "web"),
        ("GET", "/v1/agents/team/sessions/{session_id}", "Inspect multi-agent session", ("Agents",), "web"),
        ("GET", "/v1/images/status", "Image generation backends status", ("Images",), "web"),
        ("POST", "/v1/images/generate", "Generate or edit image locally", ("Images",), "web"),
        ("GET", "/v1/voice/status", "Voice synthesis runtime status", ("Voice",), "web"),
        ("POST", "/v1/speech", "Synthesize speech locally (Piper/Kokoro)", ("Voice",), "web"),
        ("GET", "/v1/codehub/projects", "List registered CodeHub Git projects", ("CodeHub",), "codehub"),
    ]
    for method, path, summary, tags, auth_mode in metadata_routes:
        registry.register(method, path, None, summary=summary, tags=tags, auth_mode=auth_mode)
