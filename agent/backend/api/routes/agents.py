# SPDX-License-Identifier: GPL-2.0-only
"""HTTP controllers for Agent team conversations, sessions and backups.

Authentication, CORS/preflight, method allowlists and JSON parsing remain in
AgentHandler. These functions operate only on an already-authorized request.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import agents_runtime


def handle_get(request_handler: Any, route: str, *, ai_root: Path) -> bool:
    """Handle Agent team conversation, session and backup reads."""
    if route == "/v1/agents/team/conversations":
        try:
            params = parse_qs(urlparse(request_handler.path).query, keep_blank_values=True)
            if set(params) - {"limit", "cursor"} or any(
                len(values) != 1 for values in params.values()
            ):
                raise agents_runtime.AgentWorkspaceError(
                    "invalid_agent_team_conversation_query", 400
                )
            limit_text = params.get("limit", ["50"])[0]
            if not limit_text.isdigit():
                raise agents_runtime.AgentWorkspaceError(
                    "invalid_agent_team_conversation_limit", 400
                )
            cursor = params.get("cursor", [None])[0] or None
            result = agents_runtime.AgentWorkspace(ai_root).list_team_conversations(
                limit=int(limit_text), cursor=cursor
            )
            request_handler._json(200, result)
        except agents_runtime.AgentWorkspaceError as exc:
            request_handler._json(exc.status, {"error": exc.code})
        except OSError as exc:
            request_handler._json(507, {
                "error": agents_runtime.storage_error_code(exc),
                "filesystem_error": type(exc).__name__, "errno": exc.errno,
            })
        except Exception as exc:
            request_handler._json(503, {
                "error": "agent_team_conversations_read_failed",
                "message": type(exc).__name__,
            })
        return True

    conversation = re.fullmatch(r"/v1/agents/team/conversations/([a-f0-9]{32})", route)
    if conversation is not None:
        try:
            result = agents_runtime.AgentWorkspace(ai_root).get_team_conversation(
                conversation.group(1)
            )
            request_handler._json(200, result)
        except agents_runtime.AgentWorkspaceError as exc:
            request_handler._json(exc.status, {"error": exc.code})
        except OSError as exc:
            request_handler._json(507, {
                "error": agents_runtime.storage_error_code(exc),
                "filesystem_error": type(exc).__name__, "errno": exc.errno,
            })
        except Exception as exc:
            request_handler._json(500, {
                "error": "agent_team_conversation_read_failed",
                "message": type(exc).__name__,
            })
        return True

    if route == "/v1/agents/team/sessions":
        try:
            params = parse_qs(urlparse(request_handler.path).query, keep_blank_values=True)
            if set(params) - {"limit", "cursor"} or any(
                len(values) != 1 for values in params.values()
            ):
                raise agents_runtime.AgentWorkspaceError(
                    "invalid_agent_team_session_query", 400
                )
            limit_text = params.get("limit", ["30"])[0]
            if not limit_text.isdigit():
                raise agents_runtime.AgentWorkspaceError(
                    "invalid_agent_team_session_limit", 400
                )
            cursor = params.get("cursor", [None])[0] or None
            result = agents_runtime.AgentWorkspace(ai_root).list_team_sessions(
                limit=int(limit_text), cursor=cursor
            )
            request_handler._json(200, result)
        except agents_runtime.AgentWorkspaceError as exc:
            request_handler._json(exc.status, {"error": exc.code})
        except OSError as exc:
            request_handler._json(507, {
                "error": agents_runtime.storage_error_code(exc),
                "filesystem_error": type(exc).__name__, "errno": exc.errno,
            })
        except Exception as exc:
            request_handler._json(503, {
                "error": "agent_team_sessions_read_failed",
                "message": type(exc).__name__,
            })
        return True

    session = re.fullmatch(r"/v1/agents/team/sessions/([a-f0-9]{32})", route)
    if session is not None:
        try:
            result = agents_runtime.AgentWorkspace(ai_root).get_team_session(session.group(1))
            request_handler._json(200, result)
        except agents_runtime.AgentWorkspaceError as exc:
            request_handler._json(exc.status, {"error": exc.code})
        except OSError as exc:
            request_handler._json(507, {
                "error": agents_runtime.storage_error_code(exc),
                "filesystem_error": type(exc).__name__, "errno": exc.errno,
            })
        except Exception as exc:
            request_handler._json(500, {
                "error": "agent_team_session_read_failed",
                "message": type(exc).__name__,
            })
        return True

    if route == "/v1/agents/team/backups":
        try:
            result = agents_runtime.AgentWorkspace(ai_root).list_team_migration_backups()
            request_handler._json(200, result)
        except agents_runtime.AgentWorkspaceError as exc:
            request_handler._json(exc.status, {"error": exc.code})
        except OSError as exc:
            request_handler._json(507, {
                "error": agents_runtime.storage_error_code(exc),
                "filesystem_error": type(exc).__name__, "errno": exc.errno,
            })
        except Exception as exc:
            request_handler._json(503, {
                "error": "agent_team_backups_read_failed",
                "message": type(exc).__name__,
            })
        return True
    return False


def handle_delete(request_handler: Any, path: str, *, ai_root: Path) -> bool:
    """Handle conversation deletion; return False for unrelated DELETE paths."""
    match = re.fullmatch(r"/v1/agents/team/conversations/([a-f0-9]{32})", path)
    if match is None:
        return False
    try:
        result = agents_runtime.AgentWorkspace(ai_root).delete_team_conversation(
            match.group(1)
        )
        request_handler._json(200, result)
    except agents_runtime.AgentWorkspaceError as exc:
        request_handler._json(exc.status, {"error": exc.code})
    except OSError as exc:
        request_handler._json(507, {
            "error": agents_runtime.storage_error_code(exc),
            "filesystem_error": type(exc).__name__, "errno": exc.errno,
        })
    except Exception as exc:
        logging.getLogger("ialocal.agents").exception(
            "Agent team conversation deletion failed"
        )
        request_handler._json(500, {
            "error": "agent_team_conversation_delete_failed",
            "message": type(exc).__name__,
        })
    return True


def handle_post(
    request_handler: Any,
    route: str,
    payload: dict[str, Any],
    *,
    ai_root: Path,
) -> bool:
    """Handle workspace backup/migration/cancellation; not the team generation route."""
    restore = re.fullmatch(
        r"/v1/agents/team/backups/(team-only-[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12})/restore",
        route,
    )
    if restore is not None:
        try:
            if payload:
                raise agents_runtime.AgentWorkspaceError(
                    "agent_team_backup_restore_payload_must_be_empty", 400
                )
            result = agents_runtime.AgentWorkspace(ai_root).restore_team_migration_backup(
                restore.group(1)
            )
            request_handler._json(200, result)
        except agents_runtime.AgentWorkspaceError as exc:
            request_handler._json(exc.status, {"error": exc.code})
        except OSError as exc:
            request_handler._json(507, {
                "error": agents_runtime.storage_error_code(exc),
                "filesystem_error": type(exc).__name__, "errno": exc.errno,
            })
        except Exception as exc:
            logging.getLogger("ialocal.agents").exception(
                "Team migration backup restore failed"
            )
            request_handler._json(500, {
                "error": "agent_team_backup_restore_failed",
                "message": type(exc).__name__,
            })
        return True

    if route == "/v1/agents/team/bootstrap":
        try:
            if payload:
                raise agents_runtime.AgentWorkspaceError(
                    "agent_team_bootstrap_payload_must_be_empty", 400
                )
            result = agents_runtime.AgentWorkspace(ai_root).migrate_to_team_only()
            request_handler._json(200, result)
        except agents_runtime.AgentWorkspaceError as exc:
            request_handler._json(exc.status, {"error": exc.code})
        except OSError as exc:
            logging.getLogger("ialocal.agents").exception(
                "Team-only workspace migration failed"
            )
            request_handler._json(507, {
                "error": agents_runtime.storage_error_code(exc),
                "filesystem_error": type(exc).__name__, "errno": exc.errno,
            })
        except Exception as exc:
            logging.getLogger("ialocal.agents").exception(
                "Team-only workspace migration failed"
            )
            request_handler._json(500, {
                "error": "agent_team_bootstrap_failed",
                "message": type(exc).__name__,
            })
        return True

    cancel = re.fullmatch(r"/v1/agents/team/sessions/([a-f0-9]{32})/cancel", route)
    if cancel is not None:
        try:
            if payload:
                raise agents_runtime.AgentWorkspaceError(
                    "agent_team_cancel_payload_must_be_empty", 400
                )
            result = agents_runtime.AgentWorkspace(ai_root).cancel_team_session(
                cancel.group(1)
            )
            request_handler._json(202 if result.get("status") == "cancelling" else 200, result)
        except agents_runtime.AgentWorkspaceError as exc:
            request_handler._json(exc.status, {"error": exc.code})
        except OSError as exc:
            request_handler._json(507, {
                "error": agents_runtime.storage_error_code(exc),
                "filesystem_error": type(exc).__name__, "errno": exc.errno,
            })
        except Exception as exc:
            logging.getLogger("ialocal.agents").exception(
                "Team cancellation request failed"
            )
            request_handler._json(500, {
                "error": "agent_team_cancellation_failed",
                "message": type(exc).__name__,
            })
        return True
    return False
