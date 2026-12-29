# SPDX-License-Identifier: GPL-2.0-only
"""System and environment GET routes for the local Agent API."""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from typing import Any

import environment_provisioner
import self_update


def _ai_root() -> Path:
    return Path(
        os.environ.get(
            "IALOCAL_AI_ROOT",
            str(Path.home() / ".local" / "share" / "ialocal" / "AI"),
        )
    ).expanduser()


def handle_get(request_handler: Any, route: str, *, agent_version: str) -> bool:
    """Handle system GET routes; return False for routes owned by other controllers."""
    if route == "/health":
        request_handler._json(
            200,
            {"status": "ok", "agent": "IAlocal Agent", "version": agent_version},
        )
    elif route == "/v1/update/check":
        try:
            request_handler._json(
                200,
                self_update.check_update(_ai_root(), agent_version),
            )
        except Exception as exc:
            logging.getLogger("ialocal.updates").exception("GET /v1/update/check failed")
            request_handler._json(
                503,
                {"error": "update_check_failed", "message": type(exc).__name__},
            )
    elif route == "/v1/update/status":
        request_handler._json(200, self_update.read_status(_ai_root()))
    elif route == "/v1/environment/status":
        try:
            request_handler._json(
                200,
                environment_provisioner.inspect_environment(
                    _ai_root(),
                    agent_version=agent_version,
                ),
            )
        except environment_provisioner.ManifestError as exc:
            request_handler._json(
                503,
                {"error": "environment_manifest_invalid", "reason": str(exc)[:160]},
            )
        except Exception as exc:
            logging.getLogger("ialocal.environment").exception(
                "GET /v1/environment/status failed"
            )
            request_handler._json(
                503,
                {"error": "environment_diagnostic_failed", "message": type(exc).__name__},
            )
    elif route == "/v1/runtime/capabilities":
        request_handler._json(
            200,
            {
                "python": bool(
                    shutil.which("systemd-run") and os.environ.get("XDG_RUNTIME_DIR")
                )
            },
        )
    else:
        return False
    return True
