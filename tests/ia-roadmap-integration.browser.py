#!/usr/bin/env python3
"""Chromium V2 smoke tests for the new Agents and Image Studio pages.

The Image Studio uses a deterministic mock of the local Agent HTTP boundary.
This proves browser/UI wiring, not a real ComfyUI installation or GPU backend.
"""
from __future__ import annotations

import base64
import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
VIEWPORTS = (1440, 1280, 1100, 1024, 960, 959, 768, 390, 320)
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j8S8AAAAASUVORK5CYII="
)


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, _format: str, *_args: Any) -> None:
        return


def fulfill_external_assets(route: Any) -> None:
    """Keep the local setup smoke test independent of third-party CDN availability."""
    path = urlsplit(route.request.url).path.lower()
    content_type = "text/css" if path.endswith(".css") else "application/javascript"
    route.fulfill(
        status=200,
        content_type=content_type,
        body="/* external dependency omitted in local avatar settings smoke test */",
    )


def assert_no_horizontal_overflow(page: Any, width: int) -> dict[str, int]:
    page.set_viewport_size({"width": width, "height": 900})
    # The Agents history panel is resized by ResizeObserver as its content
    # container changes. Do not sample a stale width between viewport change
    # and observer delivery; wait for the final rendered geometry first.
    page.wait_for_function(
        """() => {
          const view = document.querySelector("#agentTeamHistoryView");
          if (!view || view.hidden) return true;
          const parent = view.parentElement;
          const style = getComputedStyle(parent);
          const rect = parent.getBoundingClientRect();
          const available = rect.width
            - parseFloat(style.paddingLeft || "0")
            - parseFloat(style.paddingRight || "0");
          const expected = available;
          const activeTransitions = document.querySelector(".app-shell")
            ?.getAnimations({subtree: true})
            .some(animation => typeof animation.transitionProperty === "string"
              && animation.playState === "running") || false;
          return view.style.width.endsWith("px")
            && Math.abs(Number.parseFloat(view.style.width) - expected) < 1
            && Math.abs(view.getBoundingClientRect().width - expected) < 1
            && !activeTransitions;
        }""",
        timeout=5000,
    )
    metrics = page.evaluate(
        """() => {
          const offenders = [...document.querySelectorAll("html, body, body *")].map(node => {
            const rect = node.getBoundingClientRect();
            const style = getComputedStyle(node);
            const scrollWidth = node.scrollWidth;
            const clientWidth = node.clientWidth;
            return {
              tag: node.tagName.toLowerCase(),
              id: node.id,
              className: typeof node.className === "string" ? node.className.slice(0,120) : "",
              left: Math.round(rect.left * 10) / 10,
              right: Math.round(rect.right * 10) / 10,
              width: Math.round(rect.width * 10) / 10,
              scrollWidth,
              clientWidth,
              delta: scrollWidth - clientWidth,
              overflowX: style.overflowX,
              text: (node.innerText || "").trim().slice(0,80)
            };
          }).filter(item => item.width > 0 && (
              item.right > innerWidth + 1 || item.left < -1 || item.delta > 1
            )).sort((a,b) => b.delta - a.delta || b.right - a.right).slice(0,24);
          return {viewport:innerWidth, document:document.documentElement.scrollWidth,
                  body:document.body.scrollWidth, rootClient:document.documentElement.clientWidth,
                  bodyClient:document.body.clientWidth, offenders};
        }"""
    )

    assert metrics["document"] <= width and metrics["body"] <= width, (
        f"Horizontal overflow at {width}px: {metrics}"
    )
    return metrics


def main() -> int:
    (ROOT / "artifacts").mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_address[1]}"
    calls: list[dict[str, Any]] = []
    errors: list[str] = []
    team_session_id = "c" * 32
    team_conversation_id = "d" * 32
    second_team_conversation_id = "e" * 32
    team_sessions_fixture: list[dict[str, Any]] = []
    team_conversation_fixture: dict[str, Any] = {}
    team_conversations_fixture: list[dict[str, Any]] = []
    bootstrap_failure = {"code": ""}

    def agent_mock(route: Any) -> None:
        request = route.request
        url = urlsplit(request.url)
        method = request.method.upper()
        cors = {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, X-IAlocal-Client",
            "Access-Control-Max-Age": "600",
        }
        if method == "OPTIONS":
            route.fulfill(status=204, headers=cors, body="")
            return
        calls.append({"method": method, "path": url.path})
        payload: Any
        if method == "GET" and url.path == "/health":
            payload = {"status": "ok", "agent": "IAlocal Agent", "version": "0.31.94"}
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/telemetry/resources":
            payload = {
                "schema_version": 1,
                "generated_at": "2026-12-14T17:00:00+00:00",
                "cpu": {"name": "CPU test", "logical_threads": 12, "usage_percent": 38},
                "gpu": {
                    "name": "Radeon RX 5700 XT", "vendor": "AMD", "utilization_percent": 57,
                    "temperature_celsius": 68, "temperature_sensor": "junction",
                    "temperature_sensors": [
                        {"label": "edge", "temperature_celsius": 59},
                        {"label": "junction", "temperature_celsius": 68},
                        {"label": "mem", "temperature_celsius": 61},
                    ],
                },
                "memory": {
                    "usage_percent": 42.5, "total_bytes": 16 * 1024 ** 3,
                    "available_bytes": int(9.2 * 1024 ** 3), "used_bytes": int(6.8 * 1024 ** 3),
                },
                "scope": "local-read-only",
            }
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/chat/models":
            payload = {
                "online": True,
                "models": [
                    {"name": "qwen3:4b", "family": "qwen3", "backend": "ollama", "ready": True, "size_bytes": 2 * 1024 ** 3},
                    {"name": "llama3.2:3b", "family": "llama", "backend": "ollama", "ready": True, "size_bytes": 1536 * 1024 ** 2},
                    {"name": "strata:30b", "family": "qwen", "backend": "rustingstrata", "ready": True, "size_bytes": 8 * 1024 ** 3},
                ],
            }
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/agents/team/conversations":
            payload = {"conversations": team_conversations_fixture, "count": len(team_conversations_fixture)}
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path.startswith("/v1/agents/team/conversations/"):
            requested_id = url.path.rsplit("/", 1)[-1]
            if requested_id == team_conversation_id:
                conversation_data = team_conversation_fixture
            else:
                conversation_data = {
                    "id": second_team_conversation_id,
                    "title": "Outra produção histórica para exclusão",
                    "created_at": "2026-12-13T03:00:00Z",
                    "updated_at": "2026-12-13T03:10:00Z",
                    "messages": [],
                    "execution_ids": ["f" * 32],
                }
            payload = {"conversation": conversation_data}
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "DELETE" and url.path.startswith("/v1/agents/team/conversations/"):
            deleted_id = url.path.rsplit("/", 1)[-1]
            team_conversations_fixture[:] = [
                item for item in team_conversations_fixture if item.get("id") != deleted_id
            ]
            if deleted_id == team_conversation_id:
                team_sessions_fixture.clear()
                team_conversation_fixture.clear()
            payload = {
                "success": True,
                "deleted_conversation_id": deleted_id,
                "deleted_execution_count": 1,
                "deleted_agent_run_count": 0,
            }
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/agents/team/sessions":
            payload = {"sessions": team_sessions_fixture[-30:], "count": len(team_sessions_fixture)}
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/agents/team/sessions/" + team_session_id:
            payload = {"session": team_sessions_fixture[-1] if team_sessions_fixture else {}}
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "POST" and url.path == "/v1/agents/team/bootstrap":
            if bootstrap_failure["code"]:
                payload = {
                    "error": bootstrap_failure["code"],
                    "filesystem_error": "OSError",
                    "errno": 95,
                }
                route.fulfill(status=507, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
                return
            payload = {
                "success": True, "agents_count": 6, "installed_count": 6,
                "removed_legacy_count": 1, "migration_applied": True,
            }
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "POST" and url.path == "/v1/agents/team/run":
            request_body = request.post_data_json
            assert request_body.get("message"), "Team orchestration must receive one user prompt"
            assert request_body.get("model") == "llama3.2:3b", "Team orchestration must use the selected shared model"
            assert request_body.get("conversation_id", team_conversation_id) == team_conversation_id
            session = {
                "schema_version": 1,
                "id": team_session_id,
                "conversation_id": team_conversation_id,
                "status": "partial",
                "finalization_mode": "fallback_reports",
                "synthesis_error": "agent_model_invalid_action_json",
                "message": request.post_data_json["message"],
                "created_at": "2026-12-13T02:00:00Z",
                "finished_at": "2026-12-13T02:00:05Z",
                "plan": {"objective": "Teste colaborativo", "assignments": []},
                "plan_source": "coordinator_model",
                "parallelism": {"requested": request.post_data_json.get("max_parallel", "auto"), "effective": 1, "reason": "test"},
                "participants": [
                    {"agent_id": "1" * 32, "name": "Pesquisador Técnico", "role": "Pesquisa", "status": "completed"},
                    {"agent_id": "2" * 32, "name": "Engenheiro de Software", "role": "Engenharia", "status": "completed"},
                    {"agent_id": "3" * 32, "name": "Analista de Hardware e Recursos", "role": "Hardware", "status": "completed"},
                    {"agent_id": "4" * 32, "name": "Testador de Software", "role": "Testes de software", "status": "completed"},
                ],
                "messages": [
                    {"stage": "planning", "from_agent": "Coordenador", "content": "Plano distribuído.", "created_at": "2026-12-13T02:00:01Z"},
                    {"stage": "specialist_report", "from_agent": "Pesquisador Técnico", "content": "Evidências e hipóteses.", "created_at": "2026-12-13T02:00:02Z"},
                    {"stage": "specialist_report", "from_agent": "Engenheiro de Software", "content": "Implementação concluída.", "created_at": "2026-12-13T02:00:03Z"},
                    {"stage": "specialist_report", "from_agent": "Testador de Software", "content": "Casos positivos, negativos e de limite revisados.", "created_at": "2026-12-13T02:00:03Z"},
                    {"stage": "peer_review", "from_agent": "Auditor de Qualidade e Segurança", "content": "Revisão sem contradições.", "created_at": "2026-12-13T02:00:04Z"},
                    {"stage": "final_fallback", "from_agent": "IAlocal · consolidação de contingência", "content": "A equipe concluiu a tarefa colaborativa.", "created_at": "2026-12-13T02:00:05Z"},
                ],
                "reviews": [{"agent": "Auditor de Qualidade e Segurança", "status": "completed"}],
                "final_output": "A equipe concluiu a tarefa colaborativa.",
                "errors": [],
            }
            team_sessions_fixture.append(session)
            team_conversation_fixture.update({
                "schema_version": 1,
                "id": team_conversation_id,
                "title": request_body["message"][:120],
                "created_at": "2026-12-13T02:00:00Z",
                "updated_at": "2026-12-13T02:00:05Z",
                "messages": [
                    {"id": "1" * 32, "role": "user", "content": request_body["message"], "execution_id": team_session_id, "created_at": "2026-12-13T02:00:00Z"},
                    {"id": "2" * 32, "role": "assistant", "content": session["final_output"], "execution_id": team_session_id, "created_at": "2026-12-13T02:00:05Z"},
                ],
                "execution_ids": [team_session_id],
            })
            team_conversations_fixture[:] = [{
                "id": team_conversation_id,
                "title": team_conversation_fixture["title"],
                "created_at": team_conversation_fixture["created_at"],
                "updated_at": team_conversation_fixture["updated_at"],
                "message_count": len(team_conversation_fixture["messages"]),
                "execution_count": len(team_conversation_fixture["execution_ids"]),
                "execution_ids": list(team_conversation_fixture["execution_ids"]),
                "last_message": session["final_output"],
                "last_user_message": request_body["message"],
                "last_role": "assistant",
                "last_status": session["status"],
                "legacy_imported": False,
            }, {
                "id": second_team_conversation_id,
                "title": "Outra produção histórica para exclusão",
                "created_at": "2026-12-13T03:00:00Z",
                "updated_at": "2026-12-13T03:10:00Z",
                "message_count": 2,
                "execution_count": 1,
                "execution_ids": ["f" * 32],
                "last_message": "Produção antiga concluída.",
                "last_user_message": "Outra produção histórica para exclusão",
                "last_role": "assistant",
                "last_status": "completed",
                "legacy_imported": False,
            }]
            payload = {"success": True, "conversation_id": team_conversation_id, "session": session}
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/environment/status":
            payload = {
                "schema_version": 1, "manifest_version": "1.0.0", "agent_version": "0.29.0",
                "status": "ready", "scope": "local-read-only",
                "platform": {"system": "Linux", "machine": "x86_64", "distribution": "Arch Linux", "package_manager": "arch"},
                "summary": {"required_checks": 5, "required_ready": 5, "optional_checks": 14, "optional_ready": 10},
                "groups": [
                    {"id": "foundation", "label": "Base do Agent e instalação", "description": "Runtime obrigatório.", "state": "ready", "required": True,
                     "checks": [{"id": "python3", "label": "Python 3", "state": "ready", "required": True, "version": "3.12.1", "detail": "/usr/bin/python3"},
                                {"id": "python-venv", "label": "Python venv / ensurepip", "state": "ready", "required": True, "detail": "venv and ensurepip available"},
                                {"id": "bash", "label": "Bash", "state": "ready", "required": True, "version": "5.2", "detail": "/usr/bin/bash"}]},
                    {"id": "development", "label": "Linguagens e toolchains", "description": "Ferramentas opcionais.", "state": "partial", "required": False,
                     "checks": [{"id": "node", "label": "Node.js", "state": "ready", "required": False, "version": "22.1.0", "detail": "/usr/bin/node"},
                                {"id": "cmake", "label": "CMake", "state": "missing", "required": False, "detail": "Não encontrado"}]},
                    {"id": "vulkan", "label": "Vulkan e SPIR-V", "description": "Executor nativo opcional.", "state": "ready", "required": False,
                     "checks": [{"id": "vulkan-gpu", "label": "GPU Vulkan física", "state": "ready", "required": False, "detail": "AMD Radeon RX 5700 XT"}]},
                    {"id": "voice-native", "label": "Runtime de voz nativo", "description": "Kokoro.cpp.", "state": "partial", "required": False, "checks": []}
                ],
                "languages": [
                    {"id": "python", "label": "Python", "kind": "tool", "state": "ready", "version": "3.12.1", "detail": "Runtime"},
                    {"id": "html", "label": "HTML", "kind": "browser", "state": "validated_by_ci", "detail": "IA Roadmap V1/V2"},
                    {"id": "css", "label": "CSS", "kind": "browser", "state": "validated_by_ci", "detail": "IA Roadmap V1/V2"},
                    {"id": "json", "label": "JSON", "kind": "format", "state": "validated_by_ci", "detail": "Parser and package manifest validation"},
                    {"id": "javascript-browser", "label": "JavaScript (navegador)", "kind": "browser", "state": "provided_by_browser", "detail": "Executado pelo navegador"},
                    {"id": "rust", "label": "Rust / Cargo", "kind": "not_in_project", "state": "not_in_project", "detail": "Não utilizado neste repositório."}
                ],
                "executors": [
                    {"id": "ollama", "label": "Ollama", "state": "ready", "detail": "API local respondendo.", "managed_by": "main-installer"},
                    {"id": "comfyui", "label": "ComfyUI", "state": "missing", "detail": "Instalação não encontrada.", "managed_by": "executor-specific"},
                    {"id": "stable-diffusion.cpp", "label": "stable-diffusion.cpp · Vulkan", "state": "build_pending", "detail": "Build sob demanda.", "managed_by": "on-demand-build"}
                ],
                "install_recommendations": [
                    {"group": "development", "label": "Linguagens e toolchains", "package_manager": "arch", "command": "sudo pacman -S --needed cmake", "execution": "manual_user_approval_required"}
                ],
                "limitations": [
                    "Diagnóstico read-only: não instala pacotes nem baixa pesos.",
                    "Rust/Cargo não é requisito do checkout atual."
                ]
            }
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/catalog/status":
            payload = {
                "models": 1,
                "sources": [{"name": "Hugging Face", "scan_complete": True}],
                "active_job": None,
                "last_job": {"status": "completed", "max_records": 1, "progress": {"seen": 1}},
            }
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/catalog/models":
            payload = {
                "total": 1,
                "items": [{
                    "name": "Qwen Fixture 0.5B",
                    "source_model_id": "Qwen/qwen-fixture-0.5b",
                    "source_id": "huggingface",
                    "source_name": "Hugging Face",
                    "provider_brand": "qwen",
                    "developer": "Qwen",
                    "namespace": "Qwen",
                    "category": "text-generation",
                    "task": "Geração de texto",
                    "ram_min_gb": 8,
                    "vram_min_gb": 4,
                    "requirement_confidence": "estimated",
                    "requirements": {"cpu_fallback": True},
                    "direct_download_url": "https://huggingface.co/Qwen/qwen-fixture-0.5b/resolve/main/model.safetensors",
                }],
            }
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/images/runtime":
            payload = {
                "backend": "ComfyUI", "available": True, "managed": True,
                "service_active": True, "autostart_enabled": True,
                "installation_found": True, "installation_name": "ComfyUI",
                "python_ready": True, "torch_version": "fixture",
                "supports_extra_model_paths": True, "can_start": True,
                "state": "running", "reason": ""
            }
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/images/sd-cpp/runtime":
            payload = {
                "backend": "stable-diffusion.cpp", "available": True,
                "managed": True, "service_active": True, "autostart_enabled": True,
                "build_active": False, "build_status": "built", "build_error": "",
                "binary_ready": True, "vulkan_devices": [{"name": "Vulkan0", "description": "AMD RADV NAVI10"}],
                "vulkan_device": {"name": "Vulkan0", "description": "AMD RADV NAVI10"},
                "model_ready": True, "can_build": False, "can_start": True,
                "missing_dependencies": [], "prerequisite_checks": [],
                "arch_package_command": "", "state": "running", "reason": "",
                "version": "fixture"
            }
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/images/sd-cpp/models":
            payload = {
                "backend": "stable-diffusion.cpp",
                "recipes": [{
                    "id": "sd1-checkpoint", "name": "Stable Diffusion 1.x",
                    "slots": [{"id": "model", "required": True}, {"id": "vae", "required": False}]
                }],
                "compatibility_schema_version": 1,
                "files": [
                    {
                        "id": "checkpoints/sd15.safetensors",
                        "root": "@fixture-root",
                        "relative_path": "checkpoints/sd15.safetensors",
                        "name": "sd15.safetensors",
                        "category": "checkpoints"
                    },
                    {
                        "id": "checkpoints/Chroma1-HD-Q4_K_S.gguf",
                        "root": "@fixture-root",
                        "relative_path": "checkpoints/Chroma1-HD-Q4_K_S.gguf",
                        "name": "Chroma1-HD-Q4_K_S.gguf",
                        "category": "checkpoints"
                    }
                ],
                "choices": [{
                    "recipe": "sd1-checkpoint",
                    "model": {
                        "recipe": "sd1-checkpoint",
                        "models": {"model": "checkpoints/sd15.safetensors"}
                    },
                    "name": "sd15.safetensors",
                    "label": "Stable Diffusion 1.x · sd15.safetensors",
                    "compatibility": {
                        "supported": True,
                        "family": "sd1",
                        "variant": "base",
                        "resolution": 512,
                        "confidence": "high",
                        "method": "safetensors-metadata",
                        "reason": "fixture SD 1.x",
                        "recipe_ids": ["sd1-checkpoint"]
                    },
                    "auto_recommended": True
                }],
                "unsupported_files": [{
                    "id": "checkpoints/Chroma1-HD-Q4_K_S.gguf",
                    "name": "Chroma1-HD-Q4_K_S.gguf",
                    "family": "flux",
                    "reason": "FLUX/Chroma requer receita própria"
                }],
                "unsupported_files_total": 1
            }
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/models/media/installed":
            # The specialized TTS catalog must wait for a successful local inventory
            # before enabling a new download. An empty inventory is a healthy state.
            payload = {"items": [], "jobs": [], "attention": [], "history": []}
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/models/media/downloads":
            payload = {"jobs": [], "attention": [], "history": []}
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/images/status":
            payload = {"available": True, "backend": "ComfyUI"}
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/images/models":
            payload = {"backend": "ComfyUI", "checkpoints": ["sd15.safetensors"]}
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/images/library":
            payload = {"models": [], "requires_comfyui_restart": True}
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "POST" and url.path == "/v1/images/generate":
            body = request.post_data_json
            if body.get("backend") == "stable-diffusion.cpp":
                assert body["prompt"] == "A quiet mountain lake via Vulkan"
                assert body["model"]["recipe"] == "sd1-checkpoint"
                assert body["model"]["models"]["model"] == "checkpoints/sd15.safetensors"
                assert body["width"] == 512 and body["height"] == 512
                payload = {"backend": "stable-diffusion.cpp", "prompt_id": "sdcpp_job_19ab_00000001", "status": "queued", "seed": 0}
            else:
                assert body["prompt"] == "A quiet mountain lake"
                assert body["checkpoint"] == "sd15.safetensors", body
                assert body["model_type"] == "checkpoint", body
                payload = {"backend": "ComfyUI", "prompt_id": "a" * 32, "status": "queued", "seed": 42}
            route.fulfill(status=202, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/images/history/sdcpp_job_19ab_00000001":
            payload = {
                "prompt_id": "sdcpp_job_19ab_00000001",
                "status": "completed",
                "images": [{"filename": "sdcpp_job_19ab_00000001_0.png", "subfolder": "sdcpp", "type": "output"}],
            }
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/images/history/" + "a" * 32:
            payload = {
                "prompt_id": "a" * 32,
                "status": "completed",
                "images": [{"filename": "IAlocal_00001_.png", "subfolder": "", "type": "output"}],
            }
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(payload))
        elif method == "GET" and url.path == "/v1/images/view":
            route.fulfill(status=200, headers={**cors, "Content-Type": "image/png"}, body=PNG)
        else:
            route.fulfill(status=404, headers={**cors, "Content-Type": "application/json"}, body='{"error":"not_found"}')

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
            page = context.new_page()
            console_errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda message: console_errors.append(message.text) if message.type == "error" else None)
            page.route("http://127.0.0.1:47653/**", agent_mock)

            response = page.goto(f"{origin}/pages/agents.html", wait_until="networkidle", timeout=30000)
            assert response and response.status == 200, "Agents page failed to load"
            assert page.locator("#pageHeading").count() == 0, "Agents mode should not render the redundant shared-conversation title"
            assert page.locator("#agentTeamMonitor").count() == 1, "Agents page should expose its dedicated results monitor"
            assert page.locator("#agentTeamRunForm.chat-composer").count() == 1, "Agents prompt should use the native chat composer"
            assert page.locator("#agentTeamHistoryView").is_hidden(), "Team history should stay hidden until requested"
            assert page.locator('[data-page-link="agents"]').count() == 1, "Agents page must expose one nav entry"
            assert page.locator("#agentsNoticeText").count() == 1, "Agents notice must retain its accessible live text"
            assert page.locator("#agentTeamProgress").is_hidden(), "The team monitor must stay closed before a task/session exists"

            try:
                page.wait_for_function(
                    """() => !!document.querySelector("#agentTeamAttachmentButton [data-lucide=paperclip] > svg")
                        && !!document.querySelector("#agentTeamThinkToggle [data-lucide=brain] > svg")
                        && !!document.querySelector("#agentTeamRunButton [data-lucide=arrow-up] > svg")
                        && !!document.querySelector("#agentTeamHistoryToggle [data-lucide=history] > svg")
                        && !!document.querySelector("#agentTeamNewConversation [data-lucide=plus] > svg")""",
                    timeout=5000,
                )
            except Exception as error:
                icon_diagnostics = page.evaluate("""() => {
                  const selectors = {
                    attachment: "#agentTeamAttachmentButton",
                    think: "#agentTeamThinkToggle",
                    send: "#agentTeamRunButton",
                    history: "#agentTeamHistoryToggle",
                    newConversation: "#agentTeamNewConversation"
                  };
                  const controls = Object.fromEntries(Object.entries(selectors).map(([name, selector]) => {
                    const node = document.querySelector(selector);
                    return [name, {
                      exists: !!node,
                      html: node?.outerHTML || null,
                      iconWrappers: [...(node?.querySelectorAll("[data-lucide]") || [])].map(icon => ({
                        name: icon.dataset.lucide,
                        html: icon.outerHTML,
                        svgCount: icon.querySelectorAll("svg").length
                      })),
                      directSvgCount: node?.querySelectorAll(":scope > svg").length || 0
                    }];
                  }));
                  return {
                    readyState: document.readyState,
                    rendererType: typeof window.IAlocalLucideSvg,
                    scripts: [...document.scripts].map(script => script.src).filter(Boolean),
                    loadedScripts: performance.getEntriesByType("resource")
                      .map(entry => entry.name).filter(url => url.includes("/assets/app.js") || url.includes("/assets/agents-runtime.js")),
                    controls
                  };
                }""")
                raise AssertionError(
                    "Agents Lucide render did not produce the expected wrapper DOM. "
                    + json.dumps({
                        "diagnostics": icon_diagnostics,
                        "page_errors": errors,
                        "console_errors": console_errors[-20:]
                    }, ensure_ascii=False)
                ) from error
            agents_composer_icons = page.evaluate("""() => {
              const specs = [
                ["attachment", "#agentTeamAttachmentButton", "paperclip", 16],
                ["think", "#agentTeamThinkToggle", "brain", 16],
                ["thinkChevron", "#agentTeamThinkToggle", "chevron-down", 13],
                ["status", ".agents-composer-info", "shield-check", 17],
                ["send", "#agentTeamRunButton", "arrow-up", 16],
                ["history", "#agentTeamHistoryToggle", "history", 16],
                ["newConversation", "#agentTeamNewConversation", "plus", 16]
              ];
              const results = specs.map(([name, selector, icon, expected]) => {
                const button = document.querySelector(selector);
                const wrapper = button?.querySelector(':scope > [data-lucide="' + icon + '"]');
                const directSvg = button?.querySelector(':scope > svg.agents-team-icon');
                const svg = wrapper?.querySelector(':scope > svg') || directSvg;
                if (!button || !svg) return {name, missing: true};
                const buttonRect = button.getBoundingClientRect();
                const wrapperRect = (wrapper || svg).getBoundingClientRect();
                const svgRect = svg.getBoundingClientRect();
                const wrapperStyle = getComputedStyle(wrapper || svg);
                const buttonStyle = getComputedStyle(button);
                return {
                  name,
                  missing: false,
                  wrapperWidth: wrapperRect.width,
                  wrapperHeight: wrapperRect.height,
                  svgWidth: svgRect.width,
                  svgHeight: svgRect.height,
                  centerDeltaY: Math.abs((wrapperRect.top + wrapperRect.height / 2) - (buttonRect.top + buttonRect.height / 2)),
                  wrapperDisplay: wrapperStyle.display,
                  buttonDisplay: buttonStyle.display,
                  buttonAlign: buttonStyle.alignItems,
                  expected
                };
              });
              return results;
            }""")
            for icon in agents_composer_icons:
                assert not icon["missing"], f"Agents composer icon was not rendered: {agents_composer_icons}"
                assert abs(icon["wrapperWidth"] - icon["expected"]) <= 1, (
                    f"Agents icon wrapper width must be normalized: {agents_composer_icons}"
                )
                assert abs(icon["wrapperHeight"] - icon["expected"]) <= 1, (
                    f"Agents icon wrapper height must be normalized: {agents_composer_icons}"
                )
                assert abs(icon["svgWidth"] - icon["expected"]) <= 1 and abs(icon["svgHeight"] - icon["expected"]) <= 1, (
                    f"Agents SVG must fit its wrapper instead of keeping the 24px source size: {agents_composer_icons}"
                )
                assert icon["wrapperDisplay"] in ("inline-flex", "inline-block", "flex"), (
                    f"Agents icon wrapper must participate in button flex alignment: {agents_composer_icons}"
                )
                assert icon["buttonDisplay"] in ("inline-flex", "flex") and icon["buttonAlign"] == "center", (
                    f"Composer controls must center their icons and labels: {agents_composer_icons}"
                )
                assert icon["centerDeltaY"] <= 2, (
                    f"Agents icons must be vertically centered to their controls: {agents_composer_icons}"
                )
            history_badge = page.locator("#agentTeamHistoryCount").evaluate("""node => {
              const rect = node.getBoundingClientRect();
              const style = getComputedStyle(node);
              return {
                width: rect.width,
                height: rect.height,
                display: style.display,
                radius: style.borderRadius,
                centerDeltaY: Math.abs((rect.top + rect.height / 2) -
                  (node.parentElement.getBoundingClientRect().top + node.parentElement.getBoundingClientRect().height / 2))
              };
            }""")
            assert abs(history_badge["width"] - 18) <= 1 and abs(history_badge["height"] - 18) <= 1, (
                f"History count must remain a compact 18px circular badge: {history_badge}"
            )
            assert history_badge["display"] in ("inline-flex", "flex") and history_badge["centerDeltaY"] <= 2, (
                f"History count must align with the header button content: {history_badge}"
            )
            assert "has-team-progress" not in page.locator(".agents-chat-workbench").get_attribute("class"), "Idle Agents must not reserve the monitor column"
            # The visible rail, not a stale workbench class, owns the second grid track.
            page.locator(".agents-chat-workbench").evaluate("(workbench) => workbench.classList.add('has-team-progress')")
            page.wait_for_timeout(50)
            hidden_rail_columns = page.locator(".agents-chat-workbench").evaluate(
                "workbench => getComputedStyle(workbench).gridTemplateColumns.trim().split(/\\s+/).length"
            )
            hidden_rail_state = page.locator("#ialocalResourceMonitor").get_attribute("data-agents-progress")
            assert hidden_rail_columns == 1, (
                f"Hidden team monitor must not reserve an empty second column: {hidden_rail_columns}"
            )
            assert hidden_rail_state == "false", (
                "The floating resource monitor must treat the hidden team rail as inactive."
            )
            page.locator("#agentTeamProgress").evaluate("(rail) => rail.hidden = false")
            # The Agents page has strict CSP; CSS locator polling avoids eval-based wait_for_function.
            page.locator("#ialocalResourceMonitor[data-agents-progress='true']").wait_for(
                state="attached", timeout=5000,
            )
            visible_rail_columns = page.locator(".agents-chat-workbench").evaluate(
                "workbench => getComputedStyle(workbench).gridTemplateColumns.trim().split(/\\s+/).length"
            )
            assert visible_rail_columns == 2, (
                f"A visible team monitor must activate the desktop second column: {visible_rail_columns}"
            )
            page.locator("#agentTeamProgress").evaluate("(rail) => rail.hidden = true")
            page.locator(".agents-chat-workbench").evaluate("(workbench) => workbench.classList.remove('has-team-progress')")
            page.locator("#ialocalResourceMonitor[data-agents-progress='false']").wait_for(
                state="attached", timeout=5000,
            )
            page.locator("#ialocalResourceMonitor").wait_for(state="visible", timeout=10000)
            page.locator('[data-resource-value="cpu"]').wait_for(state="visible", timeout=10000)
            assert page.locator('[data-resource-value="cpu"]').inner_text() == "38%"
            assert page.locator('[data-resource-value="gpu"]').inner_text() == "57%"
            assert page.locator('[data-resource-value="memory"]').inner_text() == "43%"
            assert page.locator('[data-resource-value="temperature"]').inner_text() == "68°C"
            page.locator("#ialocalResourceMonitor[data-placement='side']").wait_for(
                state="attached", timeout=5000,
            )
            collapsed_width = page.locator("#ialocalResourceMonitor").evaluate("dock => dock.getBoundingClientRect().width")
            assert abs(collapsed_width - 400) <= 1, (
                f"Agents collapsed monitor must use the same 400px width as Chat: {collapsed_width}"
            )
            page.wait_for_timeout(50)
            collapsed_position = page.locator("#ialocalResourceMonitor").evaluate("""dock => {
              const box=dock.getBoundingClientRect();
              const composer=document.querySelector("#agentTeamRunForm").getBoundingClientRect();
              const composerInView=composer.top>120&&composer.top<window.innerHeight-60;
              const composerPartiallyVisible=composer.bottom>0&&composer.top<window.innerHeight;
              const sharesComposerLane=box.left<composer.right&&box.right>composer.left;
              return {
                bottomGap:window.innerHeight-box.bottom,
                rightGap:(document.documentElement.clientWidth||window.innerWidth)-box.right,
                composerGap:composer.top-box.bottom,
                composerInView,
                composerPartiallyVisible,
                sharesComposerLane,
                dockAboveComposer:box.bottom<=composer.top+1,
                overlapsComposer:sharesComposerLane&&box.top<composer.bottom&&box.bottom>composer.top,
              };
            }""")
            assert not collapsed_position["overlapsComposer"], (
                f"Collapsed resource monitor must not intersect the composer: {collapsed_position}"
            )
            if (
                (collapsed_position["composerInView"] or collapsed_position["composerPartiallyVisible"])
                and collapsed_position["sharesComposerLane"]
                and collapsed_position["dockAboveComposer"]
            ):
                assert 10 <= collapsed_position["composerGap"] <= 14, (
                    f"A side monitor moved above the composer must preserve 12px clearance: {collapsed_position}"
                )
            else:
                assert 12 <= collapsed_position["bottomGap"] <= 30, (
                    f"An unobstructed side resource monitor must stay anchored near the viewport bottom: {collapsed_position}"
                )
            assert abs(collapsed_position["rightGap"] - 24) <= 1, (
                f"Idle Agents must preserve Chat's 24px viewport-edge inset: {collapsed_position}"
            )

            # Reproduce the short-landscape screenshot: the collapsed dock
            # begins exactly where the composer ends, so strict overlap alone
            # cannot detect the missing visual gutter.
            page.set_viewport_size({"width": 1594, "height": 396})
            page.locator("#ialocalResourceMonitor").evaluate("""dock => {
              const composer = document.querySelector("#agentTeamRunForm");
              composer.style.position = "fixed";
              composer.style.top = "123px";
              composer.style.left = "100px";
              composer.style.right = "424px";
              composer.style.margin = "0";
              dock.style.insetInlineStart = (window.innerWidth - 424) + "px";
              dock.style.insetInlineEnd = "auto";
              dock.style.insetBlockEnd = "18px";
            }""")
            page.evaluate("window.dispatchEvent(new Event('resize'))")
            page.wait_for_timeout(100)
            short_landscape = page.locator("#ialocalResourceMonitor").evaluate("""dock => {
              const box = dock.getBoundingClientRect();
              const composer = document.querySelector("#agentTeamRunForm").getBoundingClientRect();
              return {
                width: window.innerWidth,
                height: window.innerHeight,
                edgeGap: composer.right - box.left,
                verticalGap: composer.top - box.bottom,
                rightGap: window.innerWidth - box.right,
                composerTop: composer.top,
                dockBottom: box.bottom,
                nearHorizontal: box.left < composer.right + 12 && box.right > composer.left - 12,
                nearVertical: box.top < composer.bottom + 12 && box.bottom > composer.top - 12,
              };
            }""")
            assert abs(short_landscape["edgeGap"]) <= 1, (
                f"Short-landscape fixture must reproduce an edge-touching composer/dock: {short_landscape}"
            )
            assert short_landscape["nearHorizontal"], (
                f"Short-landscape dock must share the composer's horizontal clearance zone: {short_landscape}"
            )
            assert not short_landscape["nearVertical"] and 10 <= short_landscape["verticalGap"] <= 14, (
                f"Short-landscape resource dock must move above the composer with 12px clearance: {short_landscape}"
            )
            assert abs(short_landscape["rightGap"] - 24) <= 1, (
                f"Short-landscape resource dock must remain fully inside the viewport: {short_landscape}"
            )
            page.locator("#agentTeamRunForm").evaluate("""composer => {
              for (const property of ["position", "top", "left", "right", "margin"]) {
                composer.style.removeProperty(property);
              }
            }""")
            page.locator("#ialocalResourceMonitor").evaluate("""dock => {
              for (const property of ["inset-inline-start", "inset-inline-end", "inset-block-end"]) {
                dock.style.removeProperty(property);
              }
            }""")
            page.set_viewport_size({"width": 1440, "height": 900})
            page.evaluate("window.dispatchEvent(new Event('resize'))")
            page.wait_for_timeout(100)
            toggle = page.locator("#resourceMonitorToggle")
            collapsed_toggle = toggle.bounding_box()
            assert collapsed_toggle, "Idle Agents collapsed monitor toggle must be measurable"
            page.mouse.move(
                collapsed_toggle["x"] + collapsed_toggle["width"] / 2,
                collapsed_toggle["y"] + collapsed_toggle["height"] / 2,
            )
            page.wait_for_timeout(100)
            assert toggle.get_attribute("aria-expanded") == "true", (
                "Hovering the idle Agents resource monitor must expand it"
            )
            page.wait_for_timeout(120)
            assert toggle.get_attribute("aria-expanded") == "true", (
                "Composer-avoidance repositioning must not immediately collapse the hovered resource monitor"
            )
            hovered_box = page.locator("#ialocalResourceMonitor").bounding_box()
            assert hovered_box, "Expanded resource monitor must remain measurable during hover"
            page.mouse.move(
                hovered_box["x"] + hovered_box["width"] / 2,
                hovered_box["y"] + 28,
            )
            page.wait_for_timeout(60)
            assert toggle.get_attribute("aria-expanded") == "true", (
                "Moving the pointer from the old trigger position to the relocated panel must preserve hover"
            )
            page.mouse.move(0, 0)
            page.wait_for_timeout(100)
            assert toggle.get_attribute("aria-expanded") == "false", (
                "Leaving the relocated resource monitor must collapse it"
            )
            toggle.dispatch_event("click")
            assert toggle.get_attribute("aria-expanded") == "true", (
                "Activating the collapsed resource monitor must still expand it after a hover exit"
            )
            # The browser context requests reduced motion, so the width
            # transition completes immediately; avoid CSP-blocked eval polling.
            page.wait_for_timeout(40)
            expanded_width = page.locator("#ialocalResourceMonitor").evaluate("dock => dock.getBoundingClientRect().width")
            assert abs(expanded_width - 440) <= 1, (
                f"Agents expanded monitor must use the same 440px width as Chat: {expanded_width}"
            )
            expected_resources = [
                ("cpu", "CPU", "38%"),
                ("gpu", "GPU", "57%"),
                ("memory", "RAM", "43%"),
                ("temperature", "TEMP. GPU", "68°C"),
            ]
            for key, label, value in expected_resources:
                card = page.locator('[data-resource-card="' + key + '"]')
                assert card.locator(".resource-monitor-card-heading strong").inner_text() == label
                assert card.locator("[data-resource-detail]").inner_text() == value
                assert card.locator("small, p, .resource-monitor-track, [data-resource-meta]").count() == 0, (
                    f"Resource card {key} must contain only icon, name and value"
                )
            dock_layout = page.locator("#ialocalResourceMonitor").evaluate("""dock => {
              const dockBox=dock.getBoundingClientRect();
              const composerBox=document.querySelector("#agentTeamRunForm").getBoundingClientRect();
              const overlapsX=dockBox.left<composerBox.right&&dockBox.right>composerBox.left;
              const overlapsY=dockBox.top<composerBox.bottom&&dockBox.bottom>composerBox.top;
              return {
                rightGap:window.innerWidth-dockBox.right,
                overlapsComposer:overlapsX&&overlapsY,
                dockBottom:dockBox.bottom,
                composerTop:composerBox.top,
              };
            }""")
            assert 0 <= dock_layout["rightGap"] <= 30, f"Agents monitor must use Chat's desktop side alignment: {dock_layout}"
            assert not dock_layout["overlapsComposer"], (
                f"Resource monitor must not cover the Agents composer: {dock_layout}"
            )
            toggle.dispatch_event("click")
            assert toggle.get_attribute("aria-expanded") == "false", (
                "Activating the expanded resource monitor must collapse it"
            )

            for legacy_selector in (
                "#agentNewButton", "#agentInstallPresetsButton", "#agentList", "#agentEditor",
                "#agentExecution", "#agentTask", "#agentModel", "#agentTeamParallelism",
            ):
                assert page.locator(legacy_selector).count() == 0, f"Legacy agent control still present: {legacy_selector}"
            page.locator("#agentTeamRunButton").wait_for(state="visible", timeout=10000)
            assert not page.locator("#agentTeamRunButton").is_disabled(), "Shared chat should enable after automatic bootstrap"
            def assert_agents_chat_layout(expect_monitor: bool = False) -> None:
                if expect_monitor:
                    # Viewport changes can briefly retain the previous computed
                    # dock height while the browser applies responsive styles.
                    # Wait for the final CSS box before measuring geometry.
                    page.wait_for_function(
                        """() => {
                          const dock=document.querySelector(".agents-team-monitor-dock");
                          if(!dock||dock.hidden)return false;
                          const desktop=window.matchMedia("(min-width: 851px)").matches;
                          const phone=window.matchMedia("(max-width: 560px)").matches;
                          const available= Math.max(0,window.innerHeight-180);
                          const target=desktop?Math.min(window.innerHeight*0.50,540):window.innerHeight*(phone?0.70:0.72);
                          const minimum=desktop?Math.min(420,available):(phone?460:500);
                          const maximum=desktop?Math.min(540,available):760;
                          const expected=Math.min(Math.max(target,minimum),maximum);
                          return Math.abs(dock.getBoundingClientRect().height-expected)<=2;
                        }""",
                        timeout=5000,
                    )
                layout = page.locator(".agents-chat-workbench").evaluate(
                    """workbench => {
                      const rect = element => {
                        const box = element.getBoundingClientRect();
                        return { left: box.left, right: box.right, top: box.top,
                          bottom: box.bottom, width: box.width, height: box.height };
                      };
                      const main = rect(workbench.querySelector(".agents-main-column"));
                      const chat = rect(workbench.querySelector(".agents-chat-panel"));
                      const railElement = workbench.querySelector(".agents-team-progress-rail");
                      const emptyElement = document.querySelector("#agentTeamProgressEmpty");
                      const rail = rect(railElement);
                      return {
                        workbench: rect(workbench),
                        main,
                        chat,
                        rail,
                        progressVisible: !railElement.hidden && getComputedStyle(railElement).display !== "none",
                        emptyVisible: !railElement.hidden && !emptyElement.hidden,
                        hasProgressClass: workbench.classList.contains("has-team-progress"),
                        columns: getComputedStyle(workbench).gridTemplateColumns
                      };
                    }"""
                )
                assert layout["progressVisible"] is expect_monitor, (
                    f"Team monitor visibility must follow actual session state: {layout}"
                )
                assert layout["hasProgressClass"] is expect_monitor, (
                    f"Grid must reserve the monitor column only for an actual session: {layout}"
                )
                viewport = page.evaluate("""() => ({
                  innerWidth:window.innerWidth,
                  desktop:window.matchMedia("(min-width: 851px)").matches,
                  phone:window.matchMedia("(max-width: 560px)").matches,
                  innerHeight:window.innerHeight,
                  dockHeight:getComputedStyle(document.querySelector(".agents-team-monitor-dock")||document.body).height,
                })""")
                viewport_width = viewport["innerWidth"]
                is_desktop_layout = viewport["desktop"]
                main_ratio = layout["main"]["width"] / layout["workbench"]["width"]
                if expect_monitor and is_desktop_layout:
                    assert 0.48 <= main_ratio <= 0.70, (
                        f"Desktop Agents must keep conversation and monitor side by side: {layout}"
                    )
                    assert layout["main"]["right"] <= layout["rail"]["left"] + 1, (
                        f"Desktop monitor must sit to the right of the conversation: {layout}"
                    )
                    assert abs(layout["rail"]["right"] - layout["workbench"]["right"]) < 2, (
                        f"Desktop monitor must remain right-aligned: {layout}"
                    )
                    expected_height = page.evaluate("""() => {
                        const available = Math.max(0, window.innerHeight - 180);
                        const minimum = Math.min(420, available);
                        const maximum = Math.min(540, available);
                        const preferred = Math.min(window.innerHeight * 0.50, 540);
                        return Math.min(Math.max(preferred, minimum), maximum);
                    }""")
                    assert abs(layout["rail"]["height"] - expected_height) <= 2, (
                        f"Active desktop team monitor must reserve the lower resource lane: {layout}; viewport={viewport}"
                    )
                elif is_desktop_layout:
                    expected_width = min(layout["workbench"]["width"], 1080)
                    assert abs(layout["main"]["width"] - expected_width) <= 2, (
                        f"Idle desktop conversation must reuse Chat's bounded 1080px layout: {layout}"
                    )
                    main_center = (layout["main"]["left"] + layout["main"]["right"]) / 2
                    workbench_center = (layout["workbench"]["left"] + layout["workbench"]["right"]) / 2
                    assert abs(main_center - workbench_center) < 2, (
                        f"Idle desktop conversation must stay horizontally centered: {layout}"
                    )
                else:
                    assert main_ratio >= 0.94, (
                        f"Compact conversation must use the available workbench width: {layout}"
                    )
                    assert abs(layout["main"]["left"] - layout["workbench"]["left"]) < 2, (
                        f"Compact conversation must align with the workbench: {layout}"
                    )
                    if expect_monitor:
                        assert layout["rail"]["top"] >= layout["main"]["bottom"] - 1, (
                            f"Compact monitor must stack below the conversation, as in Chat: {layout}"
                        )
                        assert layout["rail"]["width"] / layout["workbench"]["width"] >= 0.94, (
                            f"Compact monitor must use the available width: {layout}"
                        )
                        expected_height = page.evaluate("""() => {
                            const compact = window.matchMedia("(max-width: 560px)").matches;
                            const target = window.innerHeight * (compact ? 0.70 : 0.72);
                            const minimum = compact ? 460 : 500;
                            return Math.min(Math.max(target, minimum), 760);
                        }""")
                        assert abs(layout["rail"]["height"] - expected_height) <= 2, (
                            f"Compact team monitor must follow its 70/72dvh breakpoint sizing: {layout}; viewport={viewport}"
                        )
                assert not layout["emptyVisible"], (
                    "The empty placeholder must never look like an active team monitor."
                )

            assert_agents_chat_layout()
            assert any(call["method"] == "POST" and call["path"] == "/v1/agents/team/bootstrap" for call in calls)
            agents_metrics = []
            agents_chat_width_ratios = []
            for width in VIEWPORTS:
                page.set_viewport_size({"width": width, "height": 900})
                page.wait_for_function("""() => {
                  const dock=document.querySelector("#ialocalResourceMonitor");
                  return dock && dock.dataset.placement === (innerWidth >= 960 ? "side" : "center");
                }""", timeout=5000)
                # A viewport resize can keep the same placement value (side -> side),
                # so wait for the geometry pass, not merely the unchanged data attribute.
                page.wait_for_function("""() => {
                  const dock=document.querySelector("#ialocalResourceMonitor");
                  const composer=document.querySelector("#agentTeamRunForm");
                  if(!dock||!composer)return false;
                  const d=dock.getBoundingClientRect();
                  const c=composer.getBoundingClientRect();
                  const overlapsX=d.left<c.right&&d.right>c.left;
                  const overlapsY=d.top<c.bottom&&d.bottom>c.top;
                  const centered=dock.dataset.placement==="center";
                  const visible=c.top>120&&c.top<innerHeight-60;
                  const clear=!(overlapsX&&overlapsY)&&(!centered||!visible||d.bottom<=c.top-11);
                  const signature=[d.top,d.bottom,d.left,d.right,c.top,c.bottom,c.left,c.right].join(",");
                  const previous=window.__agentsDockGeometrySample;
                  window.__agentsDockGeometrySample={signature,frames:clear&&previous?.signature===signature?previous.frames+1:0};
                  return clear&&window.__agentsDockGeometrySample.frames>=3;
                }""", timeout=5000)
                resource_layout = page.locator("#ialocalResourceMonitor").evaluate("""dock => {
                  const dockBox=dock.getBoundingClientRect();
                  const composerBox=document.querySelector("#agentTeamRunForm").getBoundingClientRect();
                  const fan=getComputedStyle(dock.querySelector("[data-resource-fan-compact]"));
                  return {
                    placement:dock.dataset.placement,
                    dockTop:dockBox.top,
                    dockBottom:dockBox.bottom,
                    dockLeft:dockBox.left,
                    dockRight:dockBox.right,
                    composerTop:composerBox.top,
                    composerBottom:composerBox.bottom,
                    composerInView:composerBox.top>120&&composerBox.top<window.innerHeight-60,
                    composerLeft:composerBox.left,
                    composerRight:composerBox.right,
                    fanVisibility:fan.visibility,
                    fanDisplay:fan.display,
                    rightGap:window.innerWidth-dockBox.right,
                    overlapsComposer:dockBox.left<composerBox.right&&dockBox.right>composerBox.left
                      &&dockBox.top<composerBox.bottom&&dockBox.bottom>composerBox.top,
                  };
                }""")
                assert resource_layout["fanVisibility"] == "hidden" and resource_layout["fanDisplay"] != "none", (
                    f"Agent compact RPM gauge must never float over conversation content: {resource_layout}"
                )
                if width < 960:
                    assert resource_layout["placement"] == "center", f"Compact Agents mode must center the monitor: {resource_layout}"
                    assert resource_layout["fanVisibility"] == "hidden" and resource_layout["fanDisplay"] != "none", (
                        f"Compact fan preview must not cover Agents content at {width}px: {resource_layout}"
                    )
                    if resource_layout["composerInView"]:
                        assert resource_layout["dockBottom"] <= resource_layout["composerTop"] - 11, (
                            f"Centered monitor must yield the visible Agents composer with 12px clearance at {width}px: {resource_layout}"
                        )
                    else:
                        assert not resource_layout["overlapsComposer"], (
                            f"Centered monitor may stay bottom-anchored when the composer is outside its active viewport lane: {resource_layout}"
                        )
                else:
                    assert resource_layout["placement"] == "side", f"Desktop Agents mode must match Chat: {resource_layout}"
                    assert 0 <= resource_layout["rightGap"] <= 30, (
                        f"Agents resource monitor must remain aligned to the right edge: {resource_layout}"
                    )
                    assert not resource_layout["overlapsComposer"], (
                        f"Desktop side dock must not cover the Agents composer at {width}px: {resource_layout}"
                    )
                chat_layout = page.locator(".agents-chat-workbench").evaluate(
                    """workbench => {
                      const workbenchBox = workbench.getBoundingClientRect();
                      const chatBox = workbench.querySelector(".agents-chat-panel").getBoundingClientRect();
                      return {
                        ratio: chatBox.width / workbenchBox.width,
                        width: chatBox.width,
                        workbenchWidth: workbenchBox.width,
                        centerDelta: Math.abs(
                          (chatBox.left + chatBox.right) / 2 -
                          (workbenchBox.left + workbenchBox.right) / 2
                        )
                      };
                    }"""
                )
                chat_width_ratio = chat_layout["ratio"]
                if width > 850:
                    expected_chat_width = min(chat_layout["workbenchWidth"], 1080)
                    assert abs(chat_layout["width"] - expected_chat_width) <= 2, (
                        f"Idle desktop Agents conversation must reuse the centered 1080px width at {width}px: {chat_layout}"
                    )
                    assert chat_layout["centerDelta"] <= 2, (
                        f"Idle desktop Agents conversation must remain centered at {width}px: {chat_layout}"
                    )
                else:
                    assert chat_width_ratio >= 0.94, (
                        f"Compact Agents conversation must use the full workbench width at {width}px: {chat_layout}"
                    )
                agents_chat_width_ratios.append({
                    "viewport": width,
                    "conversation_column_ratio": round(chat_width_ratio, 3),
                })
                agents_metrics.append(assert_no_horizontal_overflow(page, width))
            agents_history_metrics = []
            page.set_viewport_size({"width": 1440, "height": 900})
            page.screenshot(path=str(ROOT / "artifacts" / "agents-page.png"), full_page=True, animations="disabled")

            model_selector = page.locator("#agentTeamModelSelect")
            assert model_selector.is_enabled(), "The shared brain selector must be enabled when Ollama models are ready"
            assert set(model_selector.locator("option").evaluate_all("(nodes) => nodes.map(node => node.value)")) == {
                "auto", "qwen3:4b", "llama3.2:3b"
            }, "The selector must list only ready Ollama models plus automatic mode"
            assert "strata:30b" not in model_selector.locator("option").evaluate_all("(nodes) => nodes.map(node => node.value)"), (
                "The Ollama team selector must never expose a ready model owned by another backend"
            )
            model_selector.select_option("llama3.2:3b")
            assert page.evaluate("window.localStorage.getItem('ialocal.agents.shared-model.v1')") == "llama3.2:3b"
            page.locator("#agentTeamTask").fill("Analise a arquitetura e consolide recomendações.")
            page.locator("#agentTeamRunButton").click()
            page.wait_for_function(
                """() => (document.querySelector("#agentTeamOutput")?.textContent || "")
                    .includes("A equipe concluiu a tarefa colaborativa.")""",
                timeout=10000,
            )
            assert "A equipe concluiu a tarefa colaborativa." in page.locator("#agentTeamOutput").inner_text()
            assert page.locator("#agentTeamResultTitle").inner_text() == "Resultado parcial da equipe"
            final_text = page.locator("#agentTeamOutput").inner_text()
            assert len(final_text.split()) <= 120, "Chat final should remain concise"
            assert "consenso da equipe" not in final_text.casefold()
            assert "VRAM" not in final_text
            assert page.locator("#agentTeamProgressList .agents-team-progress-item").count() == 6
            assert page.locator("#agentTeamProgress").is_visible(), "A real execution must activate the team monitor"
            assert_agents_chat_layout(expect_monitor=True)
            # Exercise both sides of the 850px and 560px CSS breakpoints while
            # a real team run is active; this catches dock stacking/height regressions.
            for team_width in (860, 840, 570, 550, 390, 320):
                page.set_viewport_size({"width": team_width, "height": 900})
                assert_agents_chat_layout(expect_monitor=True)
            def wait_for_resource_toggle_stable() -> None:
                # Read geometry through Playwright's protocol instead of
                # page.wait_for_function, which CSP correctly blocks here.
                button = page.locator("#resourceMonitorToggle")
                previous = None
                stable_samples = 0
                for _sample in range(40):
                    box = button.bounding_box()
                    assert box, "Resource monitor toggle must remain measurable"
                    current = tuple(round(box[key], 1) for key in ("x", "y", "width", "height"))
                    if previous and all(abs(value - prior) < 0.5 for value, prior in zip(current, previous)):
                        stable_samples += 1
                    else:
                        stable_samples = 0
                    if stable_samples >= 3:
                        return
                    previous = current
                    page.wait_for_timeout(20)
                raise AssertionError("Resource monitor toggle geometry did not stabilize")

            for progress_width in (1440, 1024, 960):
                page.set_viewport_size({"width": progress_width, "height": 900})
                wait_for_resource_toggle_stable()
                responsive_dock = page.locator("#ialocalResourceMonitor")
                responsive_width = responsive_dock.evaluate("""dock => {
                  const configured = Number.parseFloat(
                    getComputedStyle(document.body).getPropertyValue("--agents-resource-monitor-width")
                  ) || 440;
                  const expanded = dock.classList.contains("is-expanded");
                  return {
                    placement: dock.dataset.placement,
                    width: dock.getBoundingClientRect().width,
                    expectedWidth: Math.min(expanded ? 440 : 400, configured),
                  };
                }""")
                assert responsive_dock.get_attribute("data-placement") == "side", (
                    f"Agents resource monitor must retain side placement at {progress_width}px: {responsive_width}"
                )
                assert abs(responsive_width["width"] - responsive_width["expectedWidth"]) <= 1, (
                    f"Agents resource monitor width must stabilize at {progress_width}px: {responsive_width}"
                )
                assert_agents_chat_layout(expect_monitor=True)
                progress_dock_layout = page.locator("#ialocalResourceMonitor").evaluate("""dock => {
                  const dockBox=dock.getBoundingClientRect();
                  const railBox=document.querySelector(".agents-team-progress-rail").getBoundingClientRect();
                  const configured=Number.parseFloat(getComputedStyle(document.body).getPropertyValue("--agents-resource-monitor-width"))||440;
                  const expanded=dock.classList.contains("is-expanded");
                  return {
                    width:dockBox.width,
                    expectedWidth:Math.min(expanded?440:400,configured),
                    leftGap:dockBox.left-railBox.left,
                    rightGap:railBox.right-dockBox.right,
                    containedInRail:dockBox.left>=railBox.left-1&&dockBox.right<=railBox.right+1,
                    overlapsRail:dockBox.left<railBox.right&&dockBox.right>railBox.left
                      &&dockBox.top<railBox.bottom&&dockBox.bottom>railBox.top,
                    agentsProgress:dock.dataset.agentsProgress,
                    compactFanVisibility:getComputedStyle(dock.querySelector("[data-resource-fan-compact]")).visibility,
                    expanded,
                  };
                }""")
                assert progress_dock_layout["agentsProgress"] == "true", progress_dock_layout
                assert progress_dock_layout["compactFanVisibility"] == "hidden", (
                    f"Active team progress must reserve the fan preview space for the progress rail: {progress_dock_layout}"
                )
                expected_progress_width = progress_dock_layout["expectedWidth"]
                assert abs(progress_dock_layout["width"] - expected_progress_width) <= 1, (
                    f"Progress mode must retain the shared dock width for its current state: {progress_dock_layout}"
                )
                assert not progress_dock_layout["overlapsRail"], (
                    f"Collapsed resource dock must not cover the Agent progress rail: {progress_dock_layout}"
                )
                assert progress_dock_layout["containedInRail"], (
                    f"Active desktop resource dock must remain fully inside the team-monitor column: {progress_dock_layout}"
                )
                assert progress_dock_layout["leftGap"] >= 11 and abs(progress_dock_layout["rightGap"] - 12) <= 1, (
                    f"Active desktop resource dock must stay inside the progress column with a 12px right gutter: {progress_dock_layout}"
                )
                # The resource dock expands on hover and relocates its close
                # button. Move into the collapsed pill, wait for the new geometry,
                # then click the button at its expanded position.
                page.mouse.move(0, 0)
                page.wait_for_timeout(80)
                toggle = page.locator("#resourceMonitorToggle")
                assert toggle.get_attribute("aria-expanded") == "false", (
                    "The resource monitor must be collapsed before the hover expansion test"
                )
                collapsed_toggle = toggle.bounding_box()
                assert collapsed_toggle, "Collapsed resource monitor toggle must be measurable"
                page.mouse.move(
                    collapsed_toggle["x"] + collapsed_toggle["width"] / 2,
                    collapsed_toggle["y"] + collapsed_toggle["height"] / 2,
                )
                page.wait_for_timeout(80)
                wait_for_resource_toggle_stable()
                assert "is-expanded" in (page.locator("#ialocalResourceMonitor").get_attribute("class") or ""), (
                    "Hovering the collapsed resource monitor must expand it"
                )
                expanded_toggle = page.locator("#resourceMonitorToggle").bounding_box()
                assert expanded_toggle, "Expanded resource monitor toggle must be measurable"
                expanded_toggle_center = (
                    expanded_toggle["x"] + expanded_toggle["width"] / 2,
                    expanded_toggle["y"] + expanded_toggle["height"] / 2,
                )
                page.mouse.move(*expanded_toggle_center)
                wait_for_resource_toggle_stable()
                page.wait_for_timeout(80)
                wait_for_resource_toggle_stable()
                expanded_progress_layout = page.locator("#ialocalResourceMonitor").evaluate("""dock => {
                  const dockBox=dock.getBoundingClientRect();
                  const railBox=document.querySelector(".agents-team-progress-rail").getBoundingClientRect();
                  return {
                    width:dockBox.width,
                    expectedWidth:Math.min(440,Number.parseFloat(getComputedStyle(document.body).getPropertyValue("--agents-resource-monitor-width"))||440),
                    dockTop:dockBox.top,
                    dockBottom:dockBox.bottom,
                    railTop:railBox.top,
                    railBottom:railBox.bottom,
                    verticalGap:dockBox.top-railBox.bottom,
                    leftGap:dockBox.left-railBox.left,
                    rightGap:railBox.right-dockBox.right,
                    containedInRail:dockBox.left>=railBox.left-1&&dockBox.right<=railBox.right+1,
                    overlapsRail:dockBox.left<railBox.right&&dockBox.right>railBox.left
                      &&dockBox.top<railBox.bottom&&dockBox.bottom>railBox.top,
                    resourceDockMaxHeight:getComputedStyle(dock).maxHeight,
                    toggleReceivesPointer:(() => {
                      const toggle=document.querySelector("#resourceMonitorToggle");
                      const box=toggle.getBoundingClientRect();
                      const target=document.elementFromPoint(box.left+box.width/2,box.top+box.height/2);
                      return Boolean(toggle && target && (target===toggle || toggle.contains(target)));
                    })(),
                  };
                }""")
                assert abs(expanded_progress_layout["width"] - expanded_progress_layout["expectedWidth"]) <= 1, (
                    f"Expanded resource monitor must fit the available team-monitor lane width: {expanded_progress_layout}"
                )
                assert not expanded_progress_layout["overlapsRail"], (
                    f"Expanded resource monitor must not cover the Agent progress rail: {expanded_progress_layout}"
                )
                assert expanded_progress_layout["containedInRail"], (
                    f"Expanded resource monitor must remain fully inside the team-monitor column: {expanded_progress_layout}"
                )
                assert expanded_progress_layout["leftGap"] >= 11 and abs(expanded_progress_layout["rightGap"] - 12) <= 1, (
                    f"Expanded resource monitor must stay inside the progress column with a 12px right gutter: {expanded_progress_layout}"
                )
                assert expanded_progress_layout["verticalGap"] >= 12, (
                    f"Expanded resource monitor must keep at least 12px clearance below the Agent progress rail: {expanded_progress_layout}"
                )
                assert expanded_progress_layout["resourceDockMaxHeight"].endswith("px"), (
                    f"Expanded resource monitor must be bounded to its remaining lane: {expanded_progress_layout}"
                )
                assert expanded_progress_layout["toggleReceivesPointer"], (
                    f"Expanded close control must remain the top hit target: {expanded_progress_layout}"
                )
                # This test covers the real hover-expanded state. Leaving the dock
                # must collapse it and restore the team's full 50vh monitor height.
                page.mouse.move(0, 0)
                page.wait_for_timeout(80)
                wait_for_resource_toggle_stable()
                assert "is-expanded" not in (page.locator("#ialocalResourceMonitor").get_attribute("class") or ""), (
                    "Leaving the expanded resource monitor must collapse it"
                )
                assert_agents_chat_layout(expect_monitor=True)

            # With the progress rail stacked (below the desktop side-dock
            # breakpoint), the shared monitor must revert to Chat's centered
            # sizing and must not inherit a stale, near-zero lower-lane cap.
            center_toggle = page.locator("#resourceMonitorToggle")
            for center_width in (850, 550):
                page.set_viewport_size({"width": center_width, "height": 900})
                assert_agents_chat_layout(expect_monitor=True)
                centered_state = page.locator("#ialocalResourceMonitor").evaluate("""dock => {
                  const bodyStyle=getComputedStyle(document.body);
                  const box=dock.getBoundingClientRect();
                  const composer=document.querySelector("#agentTeamRunForm").getBoundingClientRect();
                  return {
                    placement:dock.dataset.placement,
                    maxHeight:getComputedStyle(dock).maxHeight,
                    viewportWidth:document.documentElement.clientWidth||window.innerWidth,
                    staleMaxHeight:bodyStyle.getPropertyValue("--agents-resource-monitor-max-height").trim(),
                    staleEndInset:bodyStyle.getPropertyValue("--agents-resource-monitor-end-inset").trim(),
                    staleWidth:bodyStyle.getPropertyValue("--agents-resource-monitor-width").trim(),
                    composerGap:composer.top-box.bottom,
                    overlapsComposer:box.left<composer.right&&box.right>composer.left
                      &&box.top<composer.bottom&&box.bottom>composer.top,
                  };
                }""")
                assert centered_state["placement"] == "center", (
                    f"Agents must use Chat's centered dock below 960px: {centered_state}"
                )
                assert not centered_state["staleMaxHeight"] and not centered_state["staleEndInset"] and not centered_state["staleWidth"], (
                    f"Centered Agents must clear desktop-only resource-lane variables: {centered_state}"
                )
                assert not centered_state["overlapsComposer"] and 10 <= centered_state["composerGap"] <= 14, (
                    f"Centered resource monitor must share Chat's 12px composer clearance: {centered_state}"
                )
                center_toggle.dispatch_event("click")
                assert center_toggle.get_attribute("aria-expanded") == "true"
                page.wait_for_timeout(50)
                expanded_centered_state = page.locator("#ialocalResourceMonitor").evaluate("""dock => ({
                  expanded:dock.classList.contains("is-expanded"),
                  maxHeight:getComputedStyle(dock).maxHeight,
                  viewportWidth:document.documentElement.clientWidth||window.innerWidth,
                  bodyMaxHeight:getComputedStyle(document.body).getPropertyValue("--agents-resource-monitor-max-height").trim(),
                  composerGap:document.querySelector("#agentTeamRunForm").getBoundingClientRect().top-dock.getBoundingClientRect().bottom,
                  overlapsComposer:(() => {
                    const box=dock.getBoundingClientRect();
                    const composer=document.querySelector("#agentTeamRunForm").getBoundingClientRect();
                    return box.left<composer.right&&box.right>composer.left
                      &&box.top<composer.bottom&&box.bottom>composer.top;
                  })(),
                })""")
                assert expanded_centered_state["expanded"], expanded_centered_state
                assert not expanded_centered_state["bodyMaxHeight"], (
                    f"Expanded centered resource monitor must not inherit the desktop lane cap: {expanded_centered_state}"
                )
                assert float(expanded_centered_state["maxHeight"].removesuffix("px")) > 400, (
                    f"Expanded centered resource monitor must retain its full available height: {expanded_centered_state}"
                )
                assert not expanded_centered_state["overlapsComposer"] and 10 <= expanded_centered_state["composerGap"] <= 14, (
                    f"Expanded centered resource monitor must not cover the composer: {expanded_centered_state}"
                )
                center_toggle.dispatch_event("click")
                assert center_toggle.get_attribute("aria-expanded") == "false"
                page.wait_for_timeout(50)

            page.set_viewport_size({"width": 1440, "height": 900})
            for _attempt in range(50):
                status_text = page.locator("#agentTeamStatus").inner_text()
                notice_text = page.locator("#agentsNoticeText").inner_text()
                if (
                    "Síntese do Coordenador indisponível" in status_text
                    and "relatórios" in notice_text.casefold()
                    and "preservados" in notice_text.casefold()
                ):
                    break
                page.wait_for_timeout(100)
            else:
                raise AssertionError(
                    "The fallback-preservation notice did not appear after the team run: "
                    f"status={status_text!r}, notice={notice_text!r}"
                )
            assert "Síntese do Coordenador indisponível" in page.locator("#agentTeamStatus").inner_text()
            fallback_notice = page.locator("#agentsNoticeText").inner_text()
            assert "relatórios" in fallback_notice.casefold() and "preservados" in fallback_notice.casefold(), (
                f"Expected the fallback-preservation notice after the team run; got: {fallback_notice!r}"
            )
            assert page.locator("#agentTeamDetailsToggle").is_visible(), "Generation details action must be below team progress"
            assert page.locator("#agentTeamTimeline").evaluate("(node) => node.closest('#agentTeamDetailsDialog') !== null"), "Execution timeline must be inside the details dialog"
            assert page.locator("#agentTeamTimeline").evaluate("(node) => node.closest('#agentTeamResult') === null"), "Execution timeline must not be part of the chat result"
            page.locator("#agentTeamDetailsToggle").click()
            page.locator("#agentTeamDetailsDialog").wait_for(state="visible", timeout=3000)
            details_text = page.locator("#agentTeamDetailsContent").inner_text()
            for label in ("Coordenador · planejamento e síntese", "Plano distribuído", "Contribuições dos agentes", "Revisão do Auditor", "Falhas e recuperações", "Métricas e configuração"):
                assert label in details_text, f"Generation details section missing: {label}"
            assert page.locator("#agentTeamTimeline .agents-team-event").count() == len(team_sessions_fixture[-1]["messages"])
            stage_labels = page.locator("#agentTeamTimeline .agents-team-event-head span").all_text_contents()
            assert "Consolidação de contingência" in stage_labels, f"Fallback event label missing: {stage_labels}"
            page.locator("#agentTeamDetailsClose").click()
            page.locator("#agentTeamDetailsDialog").wait_for(state="hidden", timeout=3000)
            assert page.locator("#agentTeamHistory .chat-history-open").count() == 2
            assert any(call["method"] == "POST" and call["path"] == "/v1/agents/team/run" for call in calls)
            assert not any(
                call["path"] == "/v1/agents" or call["path"].startswith("/v1/agents/") and "/team/" not in call["path"]
                for call in calls
            ), "The browser must never call individual-profile APIs."

            page.locator("#agentTeamHistoryToggle").click()
            page.locator("#agentTeamHistoryView").wait_for(state="visible", timeout=3000)
            assert page.locator("#agentTeamChatPanel").is_hidden(), "The history must replace only the conversation panel."
            assert page.locator("#agentTeamConsole").is_visible(), "The Chat workbench must remain mounted while history is open."
            assert page.locator("#agentTeamProgress").is_visible(), "The right-side team monitor must remain available in history view."
            assert page.locator("#agentTeamHistory .chat-history-entry").count() == 2
            page.set_viewport_size({"width": 1440, "height": 900})
            desktop_history_layout = page.locator("#agentTeamHistoryView").evaluate(
                """node => {
                  const rect = node.getBoundingClientRect();
                  const parent = node.parentElement.getBoundingClientRect();
                  const parentStyle = getComputedStyle(node.parentElement);
                  const contentWidth = parent.width
                    - parseFloat(parentStyle.paddingLeft || "0")
                    - parseFloat(parentStyle.paddingRight || "0");
                  return {
                    width: rect.width,
                    left: rect.left,
                    center: rect.left + rect.width / 2,
                    contentWidth,
                    parentCenter: parent.left + parent.width / 2
                  };
                }"""
            )
            assert abs(desktop_history_layout["width"] / desktop_history_layout["contentWidth"] - 1) < 0.02, (
                f"Desktop Agents history must fill the Chat main column: {desktop_history_layout}"
            )
            assert abs(desktop_history_layout["left"] - (desktop_history_layout["parentCenter"] - desktop_history_layout["contentWidth"] / 2)) < 2, (
                f"Desktop Agents history must align with the Chat main column: {desktop_history_layout}"
            )
            page.set_viewport_size({"width": 768, "height": 900})
            # Playwright changes the emulated viewport before the page's resize
            # listener necessarily runs; wait for the responsive state to settle.
            page.wait_for_function(
                """() => {
                  const node = document.querySelector("#agentTeamHistoryView");
                  if (window.innerWidth > 1100) return true;
                  if (!node || !document.body.classList.contains("agents-history-full-width")) return false;
                  const parent = node.parentElement;
                  const style = getComputedStyle(parent);
                  const rect = parent.getBoundingClientRect();
                  const available = rect.width
                    - parseFloat(style.paddingLeft || "0")
                    - parseFloat(style.paddingRight || "0");
                  const expected = available;
                  const runningLayoutTransitions = document.querySelector(".app-shell")
                    ?.getAnimations({subtree: true})
                    .some(animation => animation.playState === "running") || false;
                  return node.style.width.endsWith("px")
                    && Math.abs(node.getBoundingClientRect().width - expected) < 1
                    && !node.getAnimations().some(animation => animation.playState === "running")
                    && !runningLayoutTransitions;
                }""",
                timeout=5000,
            )
            tablet_history_layout = page.locator("#agentTeamHistoryView").evaluate(
                """node => {
                  const style = getComputedStyle(node.parentElement);
                  const rect = node.parentElement.getBoundingClientRect();
                  const contentWidth = rect.width - parseFloat(style.paddingLeft || "0") - parseFloat(style.paddingRight || "0");
                  return {
                    width: node.getBoundingClientRect().width,
                    contentWidth,
                    viewportWidth: window.innerWidth,
                    compactClass: document.body.classList.contains("agents-history-full-width"),
                    inlineWidth: node.style.width,
                    inlineWidthPx: Number.parseFloat(node.style.width),
                    computedWidth: getComputedStyle(node).width,
                    computedFlex: getComputedStyle(node).flex,
                    flexBasis: getComputedStyle(node).flexBasis,
                    transitionProperty: getComputedStyle(node).transitionProperty,
                    boxSizing: getComputedStyle(node).boxSizing
                  };
                }"""
            )
            assert (
                tablet_history_layout["viewportWidth"] <= 1100
                and tablet_history_layout["compactClass"]
                and tablet_history_layout["inlineWidth"].endswith("px")
                and tablet_history_layout["inlineWidthPx"] > 0
            ), (
                f"Tablet viewport must activate the full-width history layout: {tablet_history_layout}"
            )
            assert abs(tablet_history_layout["width"] / tablet_history_layout["contentWidth"] - 1) < 0.02, (
                f"History should use available width at tablet sizes: {tablet_history_layout}"
            )
            assert abs(
                tablet_history_layout["inlineWidthPx"] - tablet_history_layout["contentWidth"]
            ) < 1, (
                f"Tablet history target width must match the container geometry: {tablet_history_layout}"
            )
            agents_history_metrics = [assert_no_horizontal_overflow(page, width) for width in VIEWPORTS]
            page.set_viewport_size({"width": 1440, "height": 900})
            page.screenshot(path=str(ROOT / "artifacts" / "agents-history-page.png"), full_page=True, animations="disabled")
            page.locator("#agentTeamHistorySearch").fill("Outra produção")
            assert page.locator("#agentTeamHistory .chat-history-entry").count() == 1, "History search should filter by the latest user prompt."
            assert page.locator("#agentTeamHistory .chat-history-title").inner_text() == "Outra produção histórica para exclusão"
            page.locator("#agentTeamHistorySearch").fill("")
            assert page.locator("#agentTeamHistory .chat-history-entry").count() == 2

            page.locator("#agentTeamHistory [data-team-conversation-id='" + team_conversation_id + "']").click()
            page.get_by_text("Conversa recuperada com uma execução parcial.", exact=False).wait_for(state="visible", timeout=10000)
            assert any(call["method"] == "GET" and call["path"] == "/v1/agents/team/sessions/" + team_session_id for call in calls)
            assert page.locator("#agentTeamConversationHistory .chat-message").count() == 0, (
                "The latest run should stay in the primary result panel while prior turns use the conversation thread"
            )

            page.locator("#agentTeamHistoryToggle").click()
            page.locator("#agentTeamHistoryView").wait_for(state="visible", timeout=3000)
            page.once("dialog", lambda dialog: dialog.accept())
            page.locator("#agentTeamHistory [data-delete-team-conversation-id='" + second_team_conversation_id + "']").click()
            page.wait_for_function(
                "() => document.querySelectorAll('#agentTeamHistory .chat-history-entry').length === 1",
                timeout=5000,
            )
            assert page.locator("#agentTeamHistory [data-team-conversation-id='" + team_conversation_id + "']").count() == 1, (
                "Deleting one old production must not remove the other conversation."
            )
            assert any(call["method"] == "DELETE" and call["path"] == "/v1/agents/team/conversations/" + second_team_conversation_id for call in calls)

            page.once("dialog", lambda dialog: dialog.accept())
            page.locator("#agentTeamHistory [data-delete-team-conversation-id='" + team_conversation_id + "']").click()
            page.wait_for_function(
                "() => document.querySelectorAll('#agentTeamHistory .chat-history-entry').length === 0",
                timeout=5000,
            )
            assert any(call["method"] == "DELETE" and call["path"] == "/v1/agents/team/conversations/" + team_conversation_id for call in calls)

            bootstrap_failure["code"] = "agent_storage_permissions_unsupported"
            page.reload(wait_until="networkidle")
            page.wait_for_function(
                """() => (document.querySelector("#agentsNoticeText")?.textContent || "")
                    .toLowerCase().includes("permissões privadas")""",
                timeout=10000,
            )
            assert page.locator("#agentTeamRunButton").is_disabled(), "Team chat must stay disabled when bootstrap fails"
            bootstrap_failure["code"] = ""

            page.set_viewport_size({"width": 1440, "height": 900})
            blocked_preview_requests: list[str] = []
            page.on("request", lambda request: blocked_preview_requests.append(request.url) if "preview-should-not-fetch.invalid" in request.url else None)
            response = page.goto(f"{origin}/pages/library.html", wait_until="networkidle", timeout=30000)
            assert response and response.status == 200, "Generated library page failed to load"
            assert page.locator("h1#pageHeading").inner_text() == "Arquivos gerados"
            page.locator("#generatedLibraryList .library-empty-state").wait_for(state="visible", timeout=10000)
            page.locator("#generatedLibraryNotice").wait_for(state="hidden", timeout=10000)
            page.evaluate("""() => {
              const history = {
                version: 1,
                activeId: "ci-conversation",
                model: "qwen3:4b",
                conversations: [{
                  id: "ci-conversation",
                  title: "Validação visual da Biblioteca",
                  createdAt: 1796587070000,
                  updatedAt: 1796587074000,
                  model: "qwen3:4b",
                  messages: [
                    { role: "user", content: "Validar a prévia HTML e a persistência dos arquivos", model: "qwen3:4b" },
                    {
                      role: "assistant",
                      content: "Prévia HTML isolada",
                      model: "qwen3:4b",
                      generatedAt: 1796587074000,
                      files: [
                        {
                          filename: "roadmap-check.html",
                          language: "html",
                          content: `<!doctype html><html><head><link rel="stylesheet" href="./theme.css"></head><body><main class="preview-surface"><section class="preview-card"><h1 id="previewHeading">Prévia HTML isolada</h1><button id="previewAction" type="button">Incrementar</button><output id="previewCount">0</output></section></main><script>document.body.dataset.inlinePreviewScript="yes";try{parent.document.body.dataset.previewParentAccessible="yes"}catch(error){document.body.dataset.parentAccessBlocked="yes"}fetch("https://preview-should-not-fetch.invalid/ping").catch(()=>{document.body.dataset.networkBlocked="yes"})</script><script src="./preview-app.js" defer></script><img src="https://preview-should-not-fetch.invalid/pixel.png"></body></html>`
                        },
                        {
                          filename: "theme.css",
                          language: "css",
                          content: `.preview-surface { width: 75vw; height: 75vh; display: flex; align-items: center; justify-content: center; background: linear-gradient(135deg,#667eea 0%,#764ba2 100%); } .preview-card { width: 320px; min-height: 280px; display: grid; place-content: center; gap: 12px; padding: 22px; border-radius: 12px; background: #fff; color: #171717; } .remote { background-image: url('https://preview-should-not-fetch.invalid/background.png'); }`
                        },
                        {
                          filename: "preview-app.js",
                          language: "javascript",
                          content: `document.body.dataset.siblingScript="yes"; const action=document.getElementById("previewAction"); const output=document.getElementById("previewCount"); let count=0; action?.addEventListener("click",()=>{count+=1;output.textContent=String(count);});`
                        }
                      ]
                    }
                  ]
                }]
              };
              localStorage.setItem("ialocal.chat.history.v1", JSON.stringify(history));
            }""")
            page.reload(wait_until="networkidle", timeout=30000)
            library_row = page.locator(".library-file-row").filter(has_text="roadmap-check.html")
            library_row.wait_for(state="visible", timeout=10000)
            assert page.locator(".library-file-row").count() == 3, "Library must render HTML, CSS and JavaScript assets as independent rows"
            assert page.locator("#generatedLibraryCount").inner_text() == "3 arquivos"
            assert page.locator("#generatedLibraryBytes").inner_text().endswith("no acervo")
            desktop_columns = page.locator("#generatedLibraryList").evaluate("(element) => getComputedStyle(element).gridTemplateColumns.trim().split(/\\s+/).length")
            assert desktop_columns == 2, "Wide library layouts must render two file columns"
            page.set_viewport_size({"width": 900, "height": 900})
            narrow_columns = page.locator("#generatedLibraryList").evaluate("(element) => getComputedStyle(element).gridTemplateColumns.trim().split(/\\s+/).length")
            assert narrow_columns == 1, "Narrow library layouts must return to one column"
            narrow_divider = page.locator("#generatedLibraryList").evaluate("(node) => getComputedStyle(node, '::before').display")
            assert narrow_divider == "none", "The center divider must disappear in the single-column layout"
            page.set_viewport_size({"width": 1440, "height": 900})
            desktop_divider = page.locator("#generatedLibraryList").evaluate("(node) => { const rule = getComputedStyle(node, '::before'); return {content: rule.content, width: rule.width, left: rule.left, color: rule.backgroundColor, height: rule.height}; }")
            assert desktop_divider["content"] != "none" and desktop_divider["width"] == "1px", "Desktop file columns must have a continuous grid-level center divider"
            assert desktop_divider["color"] != "rgba(0, 0, 0, 0)" and float(desktop_divider["height"].replace("px", "")) > 100, "The center divider must be visible across the file grid"
            assert library_row.locator(".library-file-actions .library-action-download").is_visible()
            assert library_row.locator(".library-file-actions .library-action-delete").is_visible()
            details = library_row.locator(".library-file-details")
            assert not details.evaluate("(node) => node.open"), "Advanced file details must start collapsed"
            preview = library_row.locator(".library-file-preview")
            assert preview.is_visible(), "HTML preview must be visible immediately below the details row"
            assert preview.evaluate("(node) => node.closest('details') === null"), "HTML preview must remain outside the details disclosure"
            assert preview.bounding_box()["y"] > details.bounding_box()["y"], "HTML preview must appear below Mostrar detalhes"
            preview_frame = preview.locator("iframe")
            assert preview_frame.get_attribute("width") == "1600", "HTML preview must render a full desktop-width viewport"
            assert preview_frame.get_attribute("height") == "900", "HTML preview must render a full desktop-height viewport"
            preview_frame_box = preview_frame.bounding_box()
            assert 264 <= preview_frame_box["width"] <= 268 and 148 <= preview_frame_box["height"] <= 152, f"Desktop viewport must be scaled to a compact full-screen thumbnail: {preview_frame_box}"
            assert preview.locator(".library-file-preview-canvas").bounding_box()["width"] <= 268, "Desktop preview canvas must remain compact"
            assert preview_frame.get_attribute("sandbox") == "", "HTML preview iframe must have no sandbox permissions"
            assert preview_frame.get_attribute("referrerpolicy") == "no-referrer"
            preview_srcdoc = preview_frame.get_attribute("srcdoc") or ""
            for directive in ("default-src 'none'", "script-src 'none'", "connect-src 'none'", "form-action 'none'"):
                assert directive in preview_srcdoc, f"HTML preview CSP missing {directive}"
            assert "preview-should-not-fetch.invalid" not in preview_srcdoc, "Remote resource URLs must be removed before the preview is loaded"
            preview_document = page.frame_locator(".library-file-preview iframe")
            preview_document.get_by_role("heading", name="Prévia HTML isolada").wait_for(state="visible", timeout=10000)
            preview_viewport = preview_document.locator("html").evaluate("() => ({width: window.innerWidth, height: window.innerHeight})")
            assert preview_viewport == {"width": 1600, "height": 900}, f"HTML must render at a full desktop viewport before scaling: {preview_viewport}"
            root_metrics = preview_document.locator("body").evaluate("(node) => { const rect = node.getBoundingClientRect(); const style = getComputedStyle(node); return {x: rect.x, y: rect.y, width: rect.width, height: rect.height, position: style.position, backgroundSize: style.backgroundSize, backgroundAttachment: style.backgroundAttachment, backgroundImage: style.backgroundImage}; }")
            assert root_metrics["position"] == "fixed" and root_metrics["x"] == 0 and root_metrics["y"] == 0, f"HTML root body must be pinned to the preview viewport: {root_metrics}"
            assert root_metrics["width"] == 1600 and root_metrics["height"] == 900, f"HTML body must cover 100% of the desktop viewport: {root_metrics}"
            assert root_metrics["backgroundSize"] == "cover" and root_metrics["backgroundAttachment"] == "fixed", f"Body background must cover the whole preview viewport: {root_metrics}"
            static_surface = preview_document.locator(".preview-surface").evaluate("(node) => { const rect=node.getBoundingClientRect(); return {width:rect.width,height:rect.height,background:getComputedStyle(node).backgroundImage}; }")
            assert static_surface["width"] == 1200 and static_surface["height"] == 675, f"Static thumbnail must preserve original 75vw/75vh layout: {static_surface}"
            assert "linear-gradient" in static_surface["background"]
            assert preview_document.locator("body").get_attribute("data-inline-preview-script") is None, "Static thumbnails must not execute inline JavaScript"
            assert preview_document.locator("script").count() == 0, "Static thumbnails must not include executable scripts"
            assert preview_document.locator("img").get_attribute("src") is None, "External image URLs must be stripped"
            assert blocked_preview_requests == [], f"HTML preview must not request external resources: {blocked_preview_requests}"
            preview.focus()
            preview.click()
            fullscreen = page.locator("dialog.library-preview-dialog")
            fullscreen.wait_for(state="visible", timeout=5000)
            assert fullscreen.evaluate("(node) => node.open"), "Clicking the thumbnail must open the native fullscreen dialog"
            fullscreen_box = fullscreen.bounding_box()
            assert fullscreen_box["width"] >= 1400 and fullscreen_box["height"] >= 850, f"Fullscreen dialog must occupy nearly the whole viewport: {fullscreen_box}"
            close_preview = fullscreen.get_by_role("button", name="Fechar prévia")
            assert close_preview.is_visible(), "Fullscreen preview must provide a visible close button"
            close_box = close_preview.bounding_box()
            assert close_box["x"] + close_box["width"] >= fullscreen_box["x"] + fullscreen_box["width"] - 90, "Close control must stay in the upper-right corner"
            assert close_box["y"] <= fullscreen_box["y"] + 70, "Close control must remain at the top of the fullscreen view"
            fullscreen_frame = fullscreen.locator("iframe.library-preview-dialog-frame")
            assert fullscreen_frame.get_attribute("sandbox") == "allow-scripts", "Fullscreen preview must allow scripts inside the opaque sandbox"
            assert "allow-same-origin" not in fullscreen_frame.get_attribute("sandbox"), "Interactive preview must never share the IAlocal origin"
            assert fullscreen_frame.get_attribute("referrerpolicy") == "no-referrer"
            assert fullscreen_frame.get_attribute("width") == "1600" and fullscreen_frame.get_attribute("height") == "900"
            fullscreen_frame_box = fullscreen_frame.bounding_box()
            assert fullscreen_frame_box["width"] >= 1300 and fullscreen_frame_box["height"] >= 730, f"Fullscreen site should expand to the available screen area: {fullscreen_frame_box}"
            fullscreen_document = page.frame_locator("dialog.library-preview-dialog iframe")
            fullscreen_document.get_by_role("heading", name="Prévia HTML isolada").wait_for(state="visible", timeout=10000)
            fullscreen_viewport = fullscreen_document.locator("html").evaluate("() => ({width: window.innerWidth, height: window.innerHeight})")
            assert fullscreen_viewport == {"width": 1600, "height": 900}, f"Fullscreen preview must retain its desktop viewport: {fullscreen_viewport}"
            fullscreen_document.locator("body").wait_for()
            fullscreen_root = fullscreen_document.locator("html").evaluate("(node) => ({backgroundImage: getComputedStyle(node).backgroundImage, backgroundSize: getComputedStyle(node).backgroundSize})")
            assert "linear-gradient" in fullscreen_root["backgroundImage"], f"Large 75vw/75vh page background must extend to the full viewport: {fullscreen_root}"
            assert fullscreen_root["backgroundSize"] == "cover"
            fullscreen_surface = fullscreen_document.locator(".preview-surface").evaluate("(node) => { const rect=node.getBoundingClientRect(); const style=getComputedStyle(node); return {x:rect.x,y:rect.y,width:rect.width,height:rect.height,position:style.position,backgroundSize:style.backgroundSize}; }")
            assert fullscreen_surface == {"x":0,"y":0,"width":1600,"height":900,"position":"fixed","backgroundSize":"cover"}, f"Fullscreen page surface must cover 100vw × 100vh without stretching its card: {fullscreen_surface}"
            preview_card = fullscreen_document.locator(".preview-card").bounding_box()
            assert 300 <= preview_card["width"] <= 400 and 260 <= preview_card["height"] <= 340, f"Inner page content must retain its designed dimensions: {preview_card}"
            assert fullscreen_document.locator("body").get_attribute("data-inline-preview-script") == "yes", "Inline JavaScript must execute in the fullscreen preview"
            fullscreen_srcdoc = fullscreen_frame.get_attribute("srcdoc") or ""
            assert 'document.body.dataset.siblingScript="yes"' in fullscreen_srcdoc, f"Same-conversation JavaScript must be bundled into the fullscreen srcdoc: {fullscreen_srcdoc[-1200:]}"
            sibling_script_state = fullscreen_document.locator("body").get_attribute("data-sibling-script")
            assert sibling_script_state == "yes", (
                f"A sibling .js file from the same conversation must execute: state={sibling_script_state}, "
                f"browser_errors={errors[-8:]}, bundle_error={fullscreen_document.locator('body').get_attribute('data-preview-bundle-error')}, "
                f"bundle_source={fullscreen_document.locator('body').get_attribute('data-preview-bundle-source')!r}, "
                f"activated_source={fullscreen_document.locator('body').get_attribute('data-preview-bundle-source')!r}, "
                f"srcdoc_tail={(fullscreen_frame.get_attribute('srcdoc') or '')[-1800:]}"
            )
            assert fullscreen_document.locator("body").get_attribute("data-parent-accessible") is None
            assert fullscreen_document.locator("body").get_attribute("data-parent-access-blocked") == "yes", "Opaque-origin sandbox must prevent access to the IAlocal document"
            fullscreen_document.locator("body").wait_for()
            page.wait_for_timeout(100)
            assert fullscreen_document.locator("body").get_attribute("data-network-blocked") == "yes", "External network access must be blocked by CSP"
            assert "preview-should-not-fetch.invalid/pixel.png" not in (fullscreen_frame.get_attribute("srcdoc") or ""), "Remote image URLs must be removed before loading"
            assert blocked_preview_requests == [], "The preview must never fetch external resources"
            fullscreen_document.get_by_role("button", name="Incrementar").click()
            assert fullscreen_document.locator("#previewCount").inner_text() == "1", "Bundled JavaScript click handlers must remain interactive"
            assert blocked_preview_requests == [], f"Fullscreen preview must not request external resources: {blocked_preview_requests}"
            page.screenshot(path=str(ROOT / "artifacts" / "generated-library-preview-fullscreen.png"), full_page=True, animations="disabled")
            page.keyboard.press("Escape")
            page.locator("dialog.library-preview-dialog").wait_for(state="detached", timeout=5000)
            assert preview.evaluate("(node) => document.activeElement === node"), "Escape must close the dialog and restore focus to the thumbnail"
            preview.press("Enter")
            fullscreen.wait_for(state="visible", timeout=5000)
            close_preview = fullscreen.get_by_role("button", name="Fechar prévia")
            close_preview.click()
            fullscreen.wait_for(state="detached", timeout=5000)
            assert preview.evaluate("(node) => document.activeElement === node"), "Close button must restore focus to the thumbnail"
            preview.press("Space")
            fullscreen.wait_for(state="visible", timeout=5000)
            close_preview.click()
            fullscreen.wait_for(state="detached", timeout=5000)
            page.screenshot(path=str(ROOT / "artifacts" / "generated-library-page-collapsed.png"), full_page=True, animations="disabled")
            page.locator("#generatedLibraryFilter").select_option("css")
            assert page.locator(".library-file-row").count() == 1, "CSS file must remain independently filterable beside the HTML preview"
            page.once("dialog", lambda dialog: dialog.accept())
            page.locator(".library-file-row .library-action-delete").click()
            page.wait_for_function("document.querySelectorAll('.library-file-row').length === 0", timeout=5000)
            page.locator("#generatedLibraryFilter").select_option("all")
            assert page.locator(".library-file-row").count() == 2, "Removing the CSS fixture must leave the HTML preview and its JavaScript sibling row intact"
            details.locator("summary").click()
            assert details.locator(".library-file-metadata").get_by_text("Validação visual da Biblioteca", exact=True).is_visible(), "The HTML file details must show its conversation title"
            assert "Prévia HTML isolada" in library_row.locator(".library-file-content").inner_text(), "Full HTML source must remain available in Mostrar detalhes"
            with page.expect_download(timeout=10000) as download_info:
                library_row.locator(".library-action-download").click()
            library_download = download_info.value
            assert library_download.suggested_filename == "roadmap-check.html"
            page.screenshot(path=str(ROOT / "artifacts" / "generated-library-page.png"), full_page=True, animations="disabled")
            library_metrics = [assert_no_horizontal_overflow(page, width) for width in VIEWPORTS]
            page.locator("#generatedLibrarySearch").fill("does-not-exist")
            assert page.locator(".library-empty-state strong").inner_text() == "Nenhum arquivo encontrado"
            page.locator("#generatedLibrarySearch").fill("")
            page.locator("#generatedLibraryFilter").select_option("py")
            assert page.locator(".library-file-row").count() == 0
            page.locator("#generatedLibraryFilter").select_option("html")
            html_row = page.locator('.library-file-row[data-extension="html"]')
            html_row.wait_for(state="visible", timeout=5000)
            assert page.locator(".library-file-row").count() == 1
            page.once("dialog", lambda dialog: dialog.accept())
            html_row.locator(".library-action-delete").click()
            page.locator("#generatedLibraryList .library-empty-state").wait_for(state="visible", timeout=5000)
            assert page.locator(".library-file-row").count() == 0, "Deleting HTML must leave no visible rows under the HTML filter"
            assert page.locator("#generatedLibraryCount").inner_text() == "0 de 1 arquivo", "Filtered count must distinguish zero matches from one stored JavaScript file"
            assert page.locator("#generatedLibraryList .library-empty-state strong").inner_text() == "Nenhum arquivo encontrado"

            page.locator("#generatedLibraryFilter").select_option("all")
            remaining_js_row = page.locator('.library-file-row[data-extension="js"]')
            remaining_js_row.wait_for(state="visible", timeout=5000)
            assert page.locator(".library-file-row").count() == 1, "Deleting HTML must preserve the sibling JavaScript asset"
            assert remaining_js_row.locator(".library-file-name").inner_text() == "preview-app.js"
            assert page.locator("#generatedLibraryCount").inner_text() == "1 arquivo"
            page.screenshot(path=str(ROOT / "artifacts" / "generated-library-after-html-delete.png"), full_page=True, animations="disabled")

            page.reload(wait_until="networkidle", timeout=30000)
            remaining_js_row = page.locator('.library-file-row[data-extension="js"]')
            remaining_js_row.wait_for(state="visible", timeout=10000)
            assert remaining_js_row.locator(".library-file-name").inner_text() == "preview-app.js", "The remaining JavaScript asset must persist after reload"
            assert page.locator("#generatedLibraryCount").inner_text() == "1 arquivo", "Reload must restore the persisted library count"

            page.once("dialog", lambda dialog: dialog.accept())
            remaining_js_row.locator(".library-action-delete").click()
            page.locator("#generatedLibraryList .library-empty-state").wait_for(state="visible", timeout=5000)
            assert page.locator(".library-file-row").count() == 0, "Deleting the final stored file must empty the library"
            assert page.locator("#generatedLibraryCount").inner_text() == "0 arquivos"
            assert page.locator("#generatedLibraryList .library-empty-state strong").inner_text() == "Sua biblioteca está vazia"
            page.reload(wait_until="networkidle", timeout=30000)
            page.locator("#generatedLibraryList .library-empty-state strong").wait_for(state="visible", timeout=10000)
            assert page.locator("#generatedLibraryCount").inner_text() == "0 arquivos", "A deleted final file must not be re-imported from chat history after reload"
            assert page.locator("#generatedLibraryList .library-empty-state strong").inner_text() == "Sua biblioteca está vazia"
            page.screenshot(path=str(ROOT / "artifacts" / "generated-library-empty.png"), full_page=True, animations="disabled")
            page.evaluate("""() => {
              const history = JSON.parse(localStorage.getItem("ialocal.chat.history.v1") || "{}");
              history.conversations[0].messages[1].generatedAt += 1000;
              localStorage.setItem("ialocal.chat.history.v1", JSON.stringify(history));
            }""")
            page.reload(wait_until="networkidle", timeout=30000)
            page.locator(".library-file-row").first.wait_for(state="visible", timeout=10000)
            assert page.locator(".library-file-row").count() == 3, "A new chat artifact revision must be importable after older files were deleted"
            page.once("dialog", lambda dialog: dialog.accept())
            page.locator("#generatedLibraryClear").click()
            page.locator("#generatedLibraryList .library-empty-state strong").wait_for(state="visible", timeout=5000)
            assert page.locator("#generatedLibraryCount").inner_text() == "0 arquivos", "Clear all must remove every visible library file"
            page.reload(wait_until="networkidle", timeout=30000)
            page.locator("#generatedLibraryList .library-empty-state strong").wait_for(state="visible", timeout=10000)
            assert page.locator("#generatedLibraryCount").inner_text() == "0 arquivos", "Clear all must remain effective after chat-history migration reload"
            assert page.locator("#generatedLibraryList .library-empty-state strong").inner_text() == "Sua biblioteca está vazia"
            page.screenshot(path=str(ROOT / "artifacts" / "generated-library-cleared.png"), full_page=True, animations="disabled")

            # Exercise the shared card contract across all four Store catalog lists.
            response = page.goto(f"{origin}/pages/store.html", wait_until="domcontentloaded", timeout=30000)
            assert response and response.status == 200, "Store page failed to load"

            tts_cards = page.locator("#ttsModelList .media-model-card")
            tts_cards.first.wait_for(state="visible", timeout=15000)
            page.wait_for_function(
                "() => document.querySelector('#mediaInstalledModels .media-installed-empty') !== null",
                timeout=10000,
            )
            assert any(call["method"] == "GET" and call["path"] == "/v1/models/media/installed" for call in calls), (
                "The store must resolve the Agent's local TTS inventory before enabling download controls"
            )
            assert tts_cards.count() == 7, "TTS catalog must show six managed packages plus the Qwen3-TTS informational entry"
            managed_voices = (
                "Piper TTS · Cadu pt-BR",
                "Piper TTS · Edresson pt-BR",
                "Piper TTS · Faber pt-BR",
                "Kokoro TTS · pf_dora",
                "Kokoro TTS · pm_alex",
                "Kokoro TTS · pm_santa",
            )
            for voice_name in managed_voices:
                voice_card = tts_cards.filter(has_text=voice_name)
                voice_card.wait_for(state="visible", timeout=10000)
                voice_download = voice_card.locator("button.media-model-download")
                assert voice_download.count() == 1 and voice_download.is_visible(), f"{voice_name} must expose one managed download button"
                assert not voice_download.is_disabled(), f"{voice_name} must be downloadable through the local Agent"
                assert voice_download.inner_text().strip() == "Baixar modelo", f"{voice_name} must use the shared Baixar modelo action"

            qwen_card = tts_cards.filter(has_text="Qwen3-TTS 0.6B Base")
            qwen_card.wait_for(state="visible", timeout=10000)
            qwen_download = qwen_card.locator("button.media-model-download")
            assert qwen_download.count() == 1 and qwen_download.is_visible()
            assert not qwen_download.is_disabled(), "Qwen3-TTS must expose its Agent-managed download"
            assert qwen_download.inner_text().strip() == "Baixar modelo"

            for retired_name in ("eSpeak NG", "XTTS-v2", "F5-TTS", "GPT-SoVITS", "CosyVoice 3", "Fish Speech S2 Pro"):
                assert page.locator("#ttsModelList .media-model-card").filter(has_text=retired_name).count() == 0, f"{retired_name} must not appear as an unsupported TTS option"

            image_card = page.locator("#imageModelList .media-model-card").filter(has_text="Stable Diffusion 1.5")
            image_card.wait_for(state="visible", timeout=15000)
            supported_download = image_card.locator("button.media-model-download")
            assert supported_download.count() == 1 and supported_download.is_visible()
            assert not supported_download.is_disabled(), "A validated media package must keep its active download action"
            assert supported_download.inner_text().strip() == "Baixar modelo"

            universal_accordion = page.locator("#universalCatalogAccordion")
            if not universal_accordion.evaluate("(node) => node.open"):
                universal_accordion.locator("summary").click()
            universal_card = page.locator("#universalCatalogList .store-model-card").filter(has_text="Qwen Fixture 0.5B")
            universal_card.wait_for(state="visible", timeout=15000)
            ollama_card = page.locator("#modelStoreList .store-model-card").first
            ollama_card.wait_for(state="visible", timeout=15000)

            def assert_shared_card_contract(selector: str, label: str) -> None:
                cards = page.locator(selector)
                assert cards.count() > 0, f"{label} must render at least one model card"
                contracts = cards.evaluate_all("""nodes => nodes.map(card => ({
                  direct: [...card.children].map(child =>
                    child.classList.contains("model-store-horizontal-identity") ? "identity" :
                    child.classList.contains("model-store-card-specs") ? "requirements" :
                    child.classList.contains("model-store-card-compatibility") ? "compatibility" :
                    child.classList.contains("model-store-card-actions") ? "actions" : "unexpected"
                  ),
                  statusOnly: (() => {
                    const status = card.querySelector(".model-store-card-compatibility");
                    return !!status && status.children.length === 1 &&
                      status.firstElementChild.classList.contains("model-store-card-status");
                  })(),
                  hasLongInlineCopy: !!card.querySelector(
                    ".model-store-card-guidance-reason,.model-store-guidance-meta,.model-store-card-tags,.model-store-card-mode"
                  )
                }))""")
                assert all(item["direct"] == ["identity", "requirements", "compatibility", "actions"] for item in contracts), (
                    f"{label} must use the same four-region card structure: {contracts}"
                )
                assert all(item["statusOnly"] for item in contracts), f"{label} must show one compact compatibility indicator"
                assert not any(item["hasLongInlineCopy"] for item in contracts), f"{label} must not repeat diagnostic paragraphs inside cards"

            gpt_oss_card = page.locator("#modelStoreList .store-model-card").filter(has_text="OpenAI gpt-oss · 20B")
            gpt_oss_card.wait_for(state="visible", timeout=10000)
            assert "OpenAI gpt-oss" in gpt_oss_card.inner_text(), "GPT-OSS must appear with its OpenAI identity"
            gpt_oss_details_href = gpt_oss_card.locator(".model-store-card-details").get_attribute("href")
            assert gpt_oss_details_href == "model.html?kind=ollama&id=gpt-oss%3A20b", (
                f"GPT-OSS must open its Ollama detail route: {gpt_oss_details_href}"
            )
            assert_shared_card_contract("#modelStoreList .store-model-card", "Ollama catalog")
            assert_shared_card_contract("#ttsModelList .store-model-card", "TTS catalog")
            assert_shared_card_contract("#imageModelList .store-model-card", "Image catalog")
            assert_shared_card_contract("#universalCatalogList .store-model-card", "Universal catalog")

            page.screenshot(path=str(ROOT / "artifacts" / "store-unified-cards.png"), full_page=True, animations="disabled")
            for width in VIEWPORTS:
                page.set_viewport_size({"width": width, "height": 900})
                overflow = page.locator(".store-model-card").evaluate_all("""cards => cards.filter(card => {
                  const rect = card.getBoundingClientRect();
                  return rect.left < -1 || rect.right > innerWidth + 1 || card.scrollWidth > card.clientWidth + 1;
                }).map(card => ({name: card.querySelector(".model-store-title-wrap strong")?.textContent, width: card.clientWidth, scrollWidth: card.scrollWidth, right: card.getBoundingClientRect().right}))""")
                assert not overflow, f"Store cards must remain contained at {width}px: {overflow}"
            page.set_viewport_size({"width": 1440, "height": 900})
            gpt_oss_card.locator(".model-store-card-details").click()
            page.wait_for_function(
                "() => document.querySelector('#modelDetailName')?.textContent.trim() === 'OpenAI gpt-oss · 20B'",
                timeout=10000,
            )
            assert "20,9B total" in page.locator("#modelDetailMetadata").inner_text()
            assert "3,6B ativos/token" in page.locator("#modelDetailMetadata").inner_text()
            assert "14 GB · MXFP4" in page.locator("#modelDetailFeatures").inner_text()
            assert "131.072 tokens" in page.locator("#modelDetailFeatures").inner_text()
            assert "Apache License 2.0" in page.locator("#modelDetailLicense").inner_text()
            assert page.locator("#modelDetailDownload").inner_text().strip() == "Instalar no Ollama"

            # The model details page still exposes the full reason behind a blocked download.
            response = page.goto(
                f"{origin}/pages/model.html?kind=media&category=tts&id=piper-cadu-medium",
                wait_until="domcontentloaded",
                timeout=30000,
            )
            assert response and response.status == 200, "Media model detail page failed to load"
            page.wait_for_function(
                "() => document.querySelector('#modelDetailName')?.textContent.trim() === 'Piper TTS · Cadu pt-BR'",
                timeout=15000,
            )
            detail_download = page.locator("#modelDetailDownload")
            assert detail_download.is_visible() and not detail_download.is_disabled()
            assert detail_download.inner_text().strip() == "Baixar modelo"
            detail_info = page.locator("#modelDetailDownloadInfo")
            assert "63,2 MB" in detail_info.inner_text()
            assert "ONNX" in detail_info.inner_text()
            page.screenshot(path=str(ROOT / "artifacts" / "model-detail-managed-tts-download.png"), full_page=True, animations="disabled")

            response = page.goto(f"{origin}/pages/image-studio.html", wait_until="networkidle", timeout=30000)
            assert response and response.status == 200, "Image Studio page failed to load"
            page.locator("#imageBackendStatus").wait_for(state="visible")
            assert "Modelos locais disponíveis" in page.locator("#imageBackendStatus").inner_text()
            runtime_panel = page.locator("#imageRuntimeManagerStatus")
            assert runtime_panel.is_visible()
            assert "inicialização no login habilitada" in runtime_panel.inner_text()
            assert page.locator("#imageRuntimeRestart").is_visible()
            assert page.locator("#imageRuntimeStop").is_visible()
            sd_cpp_panel = page.locator("#sdCppRuntimeStatus")
            assert sd_cpp_panel.is_visible()
            assert "stable-diffusion.cpp ativo" in sd_cpp_panel.inner_text()
            assert page.locator("#sdCppRestart").is_visible()
            assert page.locator("#sdCppStop").is_visible()
            assert page.locator("#imageCheckpoint option[value^='sdcpp|']").count() == 1
            assert page.locator("#imageCheckpoint option").evaluate_all(
                "options => !options.some(option => option.textContent.includes('Chroma1-HD'))"
            ), "Chroma FLUX GGUF must not be shown as a single-file SD checkpoint recipe"
            assert not page.locator("#imageGenerate").is_disabled()
            studio_metrics = [assert_no_horizontal_overflow(page, width) for width in VIEWPORTS]
            page.locator("#imagePrompt").fill("A quiet mountain lake")
            page.locator("#imageSeed").fill("42")
            page.locator("#imageGenerate").click()
            page.wait_for_function(
                "() => { const img=document.querySelector('#imagePreview img'); return !!img && img.complete && img.naturalWidth > 0; }",
                timeout=12000,
            )
            assert "Imagem gerada com sucesso" in page.locator("#imageJobStatus").inner_text()
            assert any(item["path"] == "/v1/images/generate" for item in calls)
            assert any(item["path"] == "/v1/images/history/" + "a" * 32 for item in calls)
            assert any(item["path"] == "/v1/images/view" for item in calls)

            stable_choice = page.locator("#imageCheckpoint option[value^='sdcpp|']").first.get_attribute("value")
            assert stable_choice
            page.locator("#imageCheckpoint").select_option(stable_choice)
            page.locator("#imagePrompt").fill("A quiet mountain lake via Vulkan")
            page.locator("#imageGenerate").click()
            page.wait_for_function(
                "() => document.querySelector('#imageJobStatus')?.textContent.includes('stable-diffusion.cpp · Vulkan')",
                timeout=12000,
            )
            assert any(item["path"] == "/v1/images/history/sdcpp_job_19ab_00000001" for item in calls)
            assert any(item["path"] == "/v1/images/sd-cpp/runtime" for item in calls)
            page.screenshot(path=str(ROOT / "artifacts" / "image-studio-completed.png"), full_page=True, animations="disabled")

            # Exercise the avatar's actual Settings page, empty-state recovery and local preference persistence.
            page.route("https://cdn.jsdelivr.net/**", fulfill_external_assets)
            response = page.goto(f"{origin}/pages/setup.html", wait_until="domcontentloaded", timeout=30000)
            assert response and response.status == 200, "Setup page failed to load"
            provisioner = page.locator("#environmentProvisionerPanel")
            provisioner.wait_for(state="visible", timeout=15000)
            page.wait_for_function(
                "() => document.querySelectorAll('#environmentProvisionerGroups .environment-provisioner-group').length === 4",
                timeout=15000,
            )
            summary_text = page.locator("#environmentProvisionerSummary").inner_text()
            assert "Base obrigatória: 5/5" in summary_text
            optional_metric = page.locator("#environmentProvisionerSummary .environment-provisioner-summary-chip").nth(4).inner_text()
            assert optional_metric.startswith("Ferramentas opcionais disponíveis: "), f"Optional tool readiness must remain visible: {optional_metric}"
            assert __import__("re").search(r"[0-9]+/[0-9]+$", optional_metric), f"Optional tool readiness must retain its count: {optional_metric}"
            assert page.locator("#environmentProvisionerSummary .environment-provisioner-summary-chip").count() == 5, "The provisioner must present five compact environment metrics"
            assert page.locator("#environmentProvisionerGroups .environment-provisioner-group").count() == 4
            diagnostic_rows = page.locator("#environmentProvisionerGroups .environment-provisioner-row")
            group_item_counts = [
                int(value.split()[0])
                for value in page.locator("#environmentProvisionerGroups .environment-provisioner-group-count").all_inner_texts()
            ]
            expected_diagnostic_rows = sum(group_item_counts)
            assert expected_diagnostic_rows > 0 and diagnostic_rows.count() == expected_diagnostic_rows, (
                f"All provisioner checks must remain individually available: rows={diagnostic_rows.count()}, groups={group_item_counts}"
            )
            first_diagnostic = diagnostic_rows.first
            assert first_diagnostic.evaluate("(node) => node.tagName === 'DETAILS' && !node.open"), "Technical descriptions must start collapsed to keep the inventory compact"
            first_diagnostic.locator(":scope > summary").click()
            assert first_diagnostic.evaluate("(node) => node.open"), "A diagnostic row must expand on demand"
            assert first_diagnostic.locator(":scope > .environment-provisioner-row-detail").is_visible(), "Expanded technical detail must remain readable"
            first_diagnostic.locator(":scope > summary").click()
            assert not first_diagnostic.evaluate("(node) => node.open"), "A diagnostic row must collapse again"
            assert page.locator("#environmentProvisionerLanguages").get_by_text("Rust / Cargo", exact=True).count() == 1
            assert page.locator("#environmentProvisionerExecutors").get_by_text("ComfyUI", exact=False).count() == 1
            page.locator("#environmentProvisionerRecommendationsDetails > summary").click()
            recommendation = page.locator("#environmentProvisionerRecommendations code.environment-provisioner-command")
            assert recommendation.count() == 1, (
                f"Expected exactly one manual package recommendation, found {recommendation.count()}"
            )
            package_command = " ".join(recommendation.inner_text().split())
            assert package_command.startswith("sudo pacman -S --needed") and "cmake" in package_command, (
                f"Arch package recommendation must include cmake and remain manual: {package_command!r}"
            )
            assert page.locator("#environmentProvisionerRecommendations button").count() == 1
            assert any(item["path"] == "/v1/environment/status" for item in calls), (
                f"Setup must query the local environment provisioner endpoint: {calls}"
            )
            assert page.locator("#avatarAnimationButtons, #avatarAnimationLoop, #avatarAnimationStopButton, .avatar-animation-library").count() == 0, (
                "The seven VRMA options and their controls must be absent from Settings"
            )
            assert page.locator("#avatarRemoveButton").is_disabled(), "The bundled default avatar must be protected from removal"
            assert page.locator("#avatarFaceStageButtons").count() == 0
            assert page.locator("#avatarSpeechStageButtons").count() == 0
            assert page.locator("#avatarSpeechPreviewToggle").count() == 0
            assert page.locator("[data-avatar-expression]").count() == 0

            default_asset = page.evaluate("""async () => {
              const response = await fetch('../assets/avatar/avatars/Seed-san.vrm', { cache: 'no-store' });
              const blob = await response.blob();
              return { status: response.status, size: blob.size, type: blob.type };
            }""")
            assert default_asset["status"] == 200 and default_asset["size"] == 10917800, (
                f"The bundled default VRM must be served intact: {default_asset}"
            )
            default_cache = page.wait_for_function(
                """async () => {
                  try {
                    const db = await new Promise((resolve, reject) => {
                      const request = indexedDB.open('ialocal-avatar-v1', 1);
                      request.onsuccess = () => resolve(request.result);
                      request.onerror = () => reject(request.error);
                    });
                    return await new Promise(resolve => {
                      const request = db.transaction('assets', 'readonly')
                        .objectStore('assets').get('bundled-avatar-v1');
                      request.onsuccess = () => {
                        const blob = request.result;
                        db.close();
                        resolve(blob instanceof Blob && blob.size === 10917800);
                      };
                      request.onerror = () => { db.close(); resolve(false); };
                    });
                  } catch (_) { return false; }
                }""",
                timeout=15000,
            )
            assert page.locator("#ialocalAvatarFrame").count() == 0, "Legacy iframe must not return"

            icon_result = page.evaluate("""() => {
              const nodes = [...document.querySelectorAll('[data-lucide]')];
              return {
                total: nodes.length,
                missing: nodes.filter(node => !node.querySelector('svg path, svg circle, svg rect, svg line, svg polygon, svg polyline')).map(node => node.dataset.lucide)
              };
            }""")
            assert icon_result["total"] >= 25, f"Settings must use a consistent icon system across the controls: {icon_result}"
            assert not icon_result["missing"], f"Setup page has unresolved local icons: {icon_result}"

            # Verify the five-destination navigation and the grouped, readable settings controls.
            page.set_viewport_size({"width": 1440, "height": 900})
            settings_layout = page.evaluate("""() => {
              const nav = document.querySelector('.settings-jump-nav');
              const avatar = document.querySelector('#avatarSettings .avatar-settings-layout');
              const controls = document.querySelector('#avatarSettings .avatar-controls-card');
              const groups = [...document.querySelectorAll('#avatarSettings .avatar-control-group')];
              const checks = [...document.querySelectorAll('#avatarSettings .avatar-setting-check small')];
              const rect = node => {
                const box = node.getBoundingClientRect();
                return {x:Math.round(box.x),y:Math.round(box.y),width:Math.round(box.width),height:Math.round(box.height)};
              };
              return {
                nav: {
                  links: nav.querySelectorAll('a').length,
                  columns: getComputedStyle(nav).gridTemplateColumns.split(' ').length,
                  numbered: [...nav.querySelectorAll('.settings-jump-index')].map(node => node.textContent.trim())
                },
                cardHeadings: document.querySelectorAll('.settings-card-heading-main .settings-card-symbol').length,
                avatarColumns: getComputedStyle(avatar).gridTemplateColumns.split(' ').length,
                controls: rect(controls),
                groups: groups.map(group => ({
                  title: group.querySelector('h4')?.textContent.trim(),
                  icon: !!group.querySelector('.avatar-control-group-heading svg')
                })),
                descriptions: checks.map(node => ({
                  whiteSpace: getComputedStyle(node).whiteSpace,
                  lineClamp: getComputedStyle(node).webkitLineClamp
                }))
              };
            }""")
            assert settings_layout["nav"]["links"] == 5, f"All settings destinations must remain available: {settings_layout}"
            assert settings_layout["nav"]["numbered"] == ["01","02","03","04","05"], (
                f"Settings sections must have sequential destinations: {settings_layout}"
            )
            assert settings_layout["nav"]["columns"] == 5, (
                f"Desktop settings navigation must have five columns: {settings_layout}"
            )
            assert settings_layout["cardHeadings"] >= 7, (
                f"Operational settings cards must expose contextual icons: {settings_layout}"
            )
            assert settings_layout["avatarColumns"] == 2 and settings_layout["controls"]["width"] >= 390, (
                f"Desktop avatar preview and controls must remain side by side with sufficient width: {settings_layout}"
            )
            assert len(settings_layout["groups"]) == 3 and all(group["icon"] for group in settings_layout["groups"]), (
                f"Persistent avatar controls must be divided into three icon-led groups: {settings_layout}"
            )
            assert page.locator("#avatarAnimationButtons, #avatarAnimationLoop, #avatarAnimationStopButton").count() == 0, (
                "Settings must not expose the removed VRMA clips or controls"
            )
            assert all(item["whiteSpace"] == "normal" and item["lineClamp"] in ("none", "initial", "unset") for item in settings_layout["descriptions"]), (
                f"Control explanations must wrap instead of being ellipsized: {settings_layout}"
            )

            page.locator("#avatarSettings .avatar-controls-card").hover()
            hover_state = page.locator(".settings-card-grid .settings-card").evaluate_all(
                "nodes => nodes.filter(node => !node.matches(':hover')).map(node => ({filter:getComputedStyle(node).filter,opacity:getComputedStyle(node).opacity}))"
            )
            assert all(item["filter"] == "none" and item["opacity"] == "1" for item in hover_state), (
                f"Hover must not blur or fade unrelated settings: {hover_state}"
            )
            page.locator("#pageHeading").hover()

            # The avatar settings use restrained glass only on their two work panels.
            page.set_viewport_size({"width": 1440, "height": 900})
            avatar_visual = page.evaluate("""() => {
              const preview = document.querySelector("#avatarSettings .avatar-preview-card");
              const controls = document.querySelector("#avatarSettings .avatar-controls-card");
              const stage = document.querySelector("#avatarSettings .avatar-preview-stage");
              const checkbox = document.querySelector("#avatarSettings .avatar-setting-check");
              const range = document.querySelector("#avatarSettings .avatar-setting-range");
              const read = node => {
                const style = getComputedStyle(node);
                return {
                  background: style.backgroundColor,
                  backdropFilter: style.backdropFilter || style.webkitBackdropFilter || "",
                  borderRadius: style.borderRadius,
                  borderColor: style.borderColor,
                  height: node.getBoundingClientRect().height
                };
              };
              return {
                preview: read(preview),
                controls: read(controls),
                stage: read(stage),
                checkbox: read(checkbox),
                range: read(range),
                columns: getComputedStyle(document.querySelector("#avatarSettings .avatar-settings-layout")).gridTemplateColumns,
                accent: getComputedStyle(document.querySelector("#avatarSettings")).getPropertyValue("--avatar-accent").trim()
              };
            }""")
            assert "blur(10px)" in avatar_visual["preview"]["backdropFilter"], (
                f"Preview panel must use the restrained shared glass surface: {avatar_visual}"
            )
            preview_radius = float(avatar_visual["preview"]["borderRadius"].split()[0].removesuffix("px"))
            stage_radius = float(avatar_visual["stage"]["borderRadius"].split()[0].removesuffix("px"))
            assert preview_radius >= 12, f"Preview panel needs a visibly rounded glass edge: {avatar_visual}"
            assert avatar_visual["controls"]["backdropFilter"] == avatar_visual["preview"]["backdropFilter"]
            assert stage_radius >= 12, f"3D canvas stage must stay a defined readable surface: {avatar_visual}"
            assert avatar_visual["stage"]["height"] <= 310, f"Desktop 3D stage must use the compact height: {avatar_visual}"
            assert avatar_visual["accent"] == "#f4f4f4", f"Avatar controls must use a white monochrome accent: {avatar_visual}"
            assert "rgba" in avatar_visual["checkbox"]["background"], "Checkbox rows must have a distinct, low-contrast surface"
            assert "rgba" in avatar_visual["range"]["background"], "Range controls must have a distinct, low-contrast surface"
            assert len(avatar_visual["columns"].split()) == 2, (
                f"Desktop avatar layout must keep preview and controls side by side: {avatar_visual['columns']}"
            )

            assert page.locator("#avatarSettings details.avatar-preview-disclosure").count() == 0
            assert page.locator("#avatarSettings details.avatar-expression-tests").count() == 0
            assert page.locator("#avatarSettings .avatar-animation-grid, #avatarAnimationLoop, #avatarAnimationStopButton").count() == 0

            page.locator("#avatarEnabled").focus()
            assert page.locator("#avatarEnabled").evaluate("(node) => node.closest('.avatar-setting-check').matches(':focus-within')"), (
                "Keyboard focus must remain visibly associated with the complete setting row"
            )
            page.locator("#avatarEnabled").evaluate("(node) => node.blur()")

            setup_metrics = [assert_no_horizontal_overflow(page, width) for width in VIEWPORTS]
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.locator(".settings-jump-nav").evaluate("(node) => getComputedStyle(node).gridTemplateColumns.split(' ').length") == 2, (
                "Mobile settings navigation must retain a two-column index"
            )
            assert page.locator("#avatarSettings .avatar-settings-layout").evaluate("(node) => getComputedStyle(node).gridTemplateColumns.split(' ').length") == 1, (
                "Avatar preview and controls must stack on mobile"
            )
            assert_no_horizontal_overflow(page, 390)
            page.set_viewport_size({"width": 1440, "height": 900})
            page.screenshot(path=str(ROOT / "artifacts" / "avatar-settings-desktop.png"), full_page=True, animations="disabled")
            follow_cursor = page.locator("#avatarFollowCursor")
            assert not follow_cursor.is_checked(), "Cursor follow should be disabled by default to keep the avatar clear of chat controls"
            follow_cursor.check()

            page.wait_for_function(
                """async () => {
                  try {
                    const db = await new Promise((resolve, reject) => {
                      const request = indexedDB.open('ialocal-avatar-v1', 1);
                      request.onsuccess = () => resolve(request.result);
                      request.onerror = () => reject(request.error);
                    });
                    return await new Promise(resolve => {
                      const request = db.transaction('assets', 'readonly')
                        .objectStore('assets').get('avatar-settings-v1');
                      request.onsuccess = () => {
                        const stored = request.result;
                        db.close();
                        resolve(!!stored && stored.followCursor === true);
                      };
                      request.onerror = () => { db.close(); resolve(false); };
                    });
                  } catch (_) { return false; }
                }""",
                timeout=10000,
            )
            follow_cursor.uncheck()
            page.wait_for_function(
                """async () => {
                  try {
                    const db = await new Promise((resolve, reject) => {
                      const request = indexedDB.open('ialocal-avatar-v1', 1);
                      request.onsuccess = () => resolve(request.result);
                      request.onerror = () => reject(request.error);
                    });
                    return await new Promise(resolve => {
                      const request = db.transaction('assets', 'readonly')
                        .objectStore('assets').get('avatar-settings-v1');
                      request.onsuccess = () => {
                        const stored = request.result;
                        db.close();
                        resolve(!!stored && stored.followCursor === false);
                      };
                      request.onerror = () => { db.close(); resolve(false); };
                    });
                  } catch (_) { return false; }
                }""",
                timeout=10000,
            )
            page.reload(wait_until="domcontentloaded")
            page.wait_for_function(
                "() => document.querySelector('#avatarFollowCursor')?.checked === false",
                timeout=15000,
            )
            assert page.locator("#avatarAnimationButtons, #avatarAnimationLoop, #avatarAnimationStopButton, .avatar-animation-library").count() == 0, (
                "Removed VRMA options must remain absent after settings reload"
            )
            assert page.locator("#avatarRemoveButton").is_disabled(), "The bundled default avatar must remain protected after reload"
            page.set_viewport_size({"width": 390, "height": 844})
            page.screenshot(path=str(ROOT / "artifacts" / "avatar-settings-mobile.png"), full_page=True, animations="disabled")

            assert not errors, f"Browser runtime errors: {errors}"

            report = {
                "result": "PASS",
                "browser": "Chromium",
                "agents_viewports": VIEWPORTS,
                "agents_chat_width_ratios": agents_chat_width_ratios,
                "agents_history_viewports": VIEWPORTS,
                "agents_history_metrics": agents_history_metrics,
                "library_viewports": VIEWPORTS,
                "library_file_flow": "PASS",
                "image_studio_viewports": VIEWPORTS,
                "image_studio_backend": "mocked ComfyUI and stable-diffusion.cpp Vulkan Agent contracts",
                "generation_flow": "PASS",
                "generation_backends": ["ComfyUI", "stable-diffusion.cpp/Vulkan"],
                "calls": calls,
                "page_errors": errors,
            }
            (ROOT / "artifacts" / "ia-roadmap-integration-browser.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            print(json.dumps(report, ensure_ascii=False, indent=2))
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
