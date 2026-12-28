# SPDX-License-Identifier: GPL-2.0-only
"""HTTP route handlers for the local CodeHub surface.

Session issuance and request authentication intentionally remain in AgentHandler.
This module receives only the already-authorized request boundary and the
principal resolver needed for operations that bind approvals to a local user.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import codehub
import codehub_approval
import codehub_broker
import codehub_orchestrator
import codehub_tool_adapter

SessionPrincipal = Callable[[], str | None]
ModelInventory = Callable[[], tuple[list[dict[str, Any]], bool]]
ChatCompletion = Callable[..., Any]
ModelContextWindow = Callable[..., Any]


def handle_get(request_handler: Any, route: str, *, ai_root: Path,
               session_principal: SessionPrincipal,
               model_inventory: ModelInventory) -> bool:
    """Handle CodeHub GET routes; leave unrelated routes to the legacy handler."""
    if route == "/v1/codehub/status":
        try:
            request_handler._json(200, {"status": codehub.Codehub(ai_root).status()})
        except codehub.CodehubError as exc:
            request_handler._json(exc.status, {"error": exc.code})
        except Exception as exc:
            request_handler._json(500, {"error": "codehub_status_failed", "message": type(exc).__name__})
        return True
    if route == "/v1/codehub/approvals/pending":
        try:
            principal_id = session_principal()
            if not principal_id:
                request_handler._json(401, {"error": "codehub_session_required"})
                return True
            service = codehub.Codehub(ai_root)
            authority = codehub_approval.CodehubApprovalAuthority(service.state_root)
            request_handler._json(200, {"approvals": authority.list_pending_requests(principal_id)})
        except codehub_approval.CodehubApprovalError as exc:
            request_handler._json(exc.status, {"error": exc.code})
        except codehub_tool_adapter.CodehubToolAdapterError as exc:
            request_handler._json(exc.status, {"error": exc.code})
        except codehub.CodehubError as exc:
            request_handler._json(exc.status, {"error": exc.code})
        except Exception as exc:
            request_handler._json(500, {"error": "codehub_approval_list_failed", "message": type(exc).__name__})
        return True
    if route == "/v1/codehub/agent/models":
        try:
            if not session_principal():
                request_handler._json(401, {"error": "codehub_session_required"})
                return True
            models, online = model_inventory()
            names = sorted({
                str(item.get("name") or "") for item in models
                if isinstance(item, dict) and isinstance(item.get("name"), str) and item.get("name")
            })
            request_handler._json(200, {"online": bool(online), "provider": "ollama", "models": names})
        except Exception as exc:
            request_handler._json(503, {"error": "codehub_ollama_model_inventory_unavailable", "detail": type(exc).__name__})
        return True
    if route == "/v1/codehub/projects":
        try:
            request_handler._json(200, codehub.Codehub(ai_root).list_projects())
        except codehub.CodehubError as exc:
            request_handler._json(exc.status, {"error": exc.code})
        except Exception as exc:
            request_handler._json(500, {"error": "codehub_projects_failed", "message": type(exc).__name__})
        return True
    if route == "/v1/codehub/project":
        try:
            params = parse_qs(urlparse(request_handler.path).query)
            project_id = params.get("project_id", [""])[0]
            worktree_id = params.get("worktree_id", [""])[0] or None
            service = codehub.Codehub(ai_root)
            result = service.project(project_id, worktree_id)
            result["events"] = service.recent_events(project_id, 30)
            request_handler._json(200, result)
        except codehub.CodehubError as exc:
            request_handler._json(exc.status, {"error": exc.code, "detail": exc.detail})
        except Exception as exc:
            request_handler._json(500, {"error": "codehub_project_failed", "message": type(exc).__name__})
        return True
    return False


def handle_post(
    request_handler: Any,
    route: str,
    payload: dict[str, Any],
    *,
    ai_root: Path,
    session_principal: SessionPrincipal,
    model_inventory: ModelInventory,
    chat_completion: ChatCompletion,
    model_context_window: ModelContextWindow,
) -> bool:
    """Handle CodeHub mutation/agent routes after AgentHandler authorization."""
    if not route.startswith("/v1/codehub/") or route == "/v1/codehub/session":
        return False
    try:
        service = codehub.Codehub(ai_root)
        response_status = 200
        if route == "/v1/codehub/projects/create" and set(payload) in (
            {"parent_path", "name"}, {"parent_path", "name", "initial_branch"},
        ):
            result = service.create_repository(
                payload["parent_path"], payload["name"], payload.get("initial_branch", "main")
            )
            response_status = 201
        elif route == "/v1/codehub/agent/inspect" and set(payload) == {
            "project_id", "worktree_id", "model", "prompt",
        }:
            principal_id = session_principal()
            if not principal_id:
                request_handler._json(401, {"error": "codehub_session_required"})
                return True
            project_id = payload["project_id"]
            worktree_id = payload["worktree_id"]
            model = payload["model"]
            prompt = payload["prompt"]
            if (
                not isinstance(project_id, str) or not codehub._ID_RE.fullmatch(project_id)
                or not isinstance(worktree_id, str) or not codehub._ID_RE.fullmatch(worktree_id)
                or not isinstance(model, str) or not model or len(model) > 200
                or not isinstance(prompt, str) or not prompt.strip()
                or len(prompt.encode("utf-8")) > 4096
            ):
                raise codehub_broker.CodehubBrokerError("invalid_inspection_request")
            models, online = model_inventory()
            if not online:
                raise codehub_broker.CodehubBrokerError("ollama_unavailable", 503)
            available_models = {
                str(item.get("name") or "") for item in models if isinstance(item, dict)
            }
            if model not in available_models:
                raise codehub_broker.CodehubBrokerError("ollama_model_not_available", 404)
            task_orchestrator = codehub_orchestrator.CodehubTaskOrchestrator(
                service, chat_completion=chat_completion,
                model_context_window=model_context_window,
            )
            result = task_orchestrator.inspect(
                principal_id, project_id, worktree_id, model, prompt
            )
        elif route == "/v1/codehub/projects/register" and set(payload) == {"root_path"}:
            result = service.register_project(payload["root_path"])
        elif route == "/v1/codehub/worktrees/create" and set(payload) == {
            "project_id", "branch_name", "base_worktree_id",
        }:
            result = service.create_worktree(
                payload["project_id"], payload["branch_name"], payload["base_worktree_id"]
            )
        elif route == "/v1/codehub/files/stage" and set(payload) == {
            "project_id", "paths", "worktree_id",
        }:
            result = service.stage_paths(payload["project_id"], payload["paths"], payload["worktree_id"])
        elif route == "/v1/codehub/commits/create" and set(payload) == {
            "project_id", "message", "worktree_id",
        }:
            result = service.create_commit(payload["project_id"], payload["message"], payload["worktree_id"])
        elif route == "/v1/codehub/checkpoints/create" and set(payload) == {
            "project_id", "worktree_id",
        }:
            result = service.create_checkpoint(payload["project_id"], payload["worktree_id"])
        elif route == "/v1/codehub/checkpoints/restore" and set(payload) == {
            "project_id", "checkpoint_id",
        }:
            result = service.restore_checkpoint(payload["project_id"], payload["checkpoint_id"])
        elif route == "/v1/codehub/approvals/decide" and set(payload) == {
            "request_id", "approved",
        }:
            principal_id = session_principal()
            if not principal_id:
                request_handler._json(401, {"error": "codehub_session_required"})
                return True
            authority = codehub_approval.CodehubApprovalAuthority(service.state_root)
            result = authority.decide_request(payload["request_id"], principal_id, approved=payload["approved"])
        elif route == "/v1/codehub/broker/execute" and set(payload) == {
            "grant_token", "tool_id", "arguments",
        }:
            if not isinstance(payload["arguments"], dict):
                raise codehub_broker.CodehubBrokerError("invalid_tool_arguments", 400)
            authority = codehub_approval.CodehubApprovalAuthority(service.state_root)
            broker = codehub_broker.CodehubToolBroker(
                service, approval_verifier=authority.verify_approval_ref
            )
            result = broker.execute(payload["grant_token"], payload["tool_id"], payload["arguments"])
        else:
            request_handler._json(400, {"error": "invalid_codehub_request"})
            return True
        request_handler._json(response_status, result)
    except codehub_broker.CodehubBrokerError as exc:
        request_handler._json(exc.status, {"error": exc.code, "detail": exc.detail})
    except codehub_approval.CodehubApprovalError as exc:
        request_handler._json(exc.status, {"error": exc.code})
    except codehub.CodehubError as exc:
        request_handler._json(exc.status, {"error": exc.code, "detail": exc.detail})
    except OSError as exc:
        request_handler._json(507, {"error": "codehub_storage_error", "filesystem_error": type(exc).__name__})
    except Exception as exc:
        logging.getLogger("ialocal.codehub").exception("Codehub operation failed")
        request_handler._json(500, {"error": "codehub_operation_failed", "message": type(exc).__name__})
    return True
