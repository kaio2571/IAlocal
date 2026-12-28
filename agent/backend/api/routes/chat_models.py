# SPDX-License-Identifier: GPL-2.0-only
"""Read-only HTTP routes for local Chat model discovery and inspection."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs, urlparse

InspectModel = Callable[[str], dict[str, Any]]
ListModels = Callable[..., dict[str, Any]]


def handle_get(
    request_handler: Any,
    route: str,
    *,
    inspect_model: InspectModel,
    list_models: ListModels,
) -> bool:
    """Handle Chat model listing and selected-model inspection."""
    if route == "/v1/chat/models/inspect":
        params = parse_qs(
            urlparse(request_handler.path).query,
            keep_blank_values=True,
        )
        model_values = params.get("model", [])
        if len(model_values) != 1 or not model_values[0].strip():
            request_handler._json(400, {"error": "invalid_model_inspection_request"})
            return True
        try:
            request_handler._json(200, inspect_model(model_values[0]))
        except ValueError:
            request_handler._json(400, {"error": "invalid_or_unavailable_model"})
        except Exception as exc:
            request_handler._json(
                500,
                {
                    "error": "model_inspection_failed",
                    "message": type(exc).__name__,
                },
            )
        return True

    if route == "/v1/chat/models":
        params = parse_qs(
            urlparse(request_handler.path).query,
            keep_blank_values=True,
        )
        inspect_values = params.get("inspect", [])
        if len(inspect_values) > 1 or (inspect_values and not inspect_values[0].strip()):
            request_handler._json(400, {"error": "invalid_model_inspection_request"})
            return True
        try:
            request_handler._json(
                200,
                list_models(
                    inspect_model=inspect_values[0] if inspect_values else None
                ),
            )
        except ValueError:
            request_handler._json(400, {"error": "invalid_or_unavailable_model"})
        except Exception as exc:
            request_handler._json(
                500,
                {
                    "error": "chat_models_failed",
                    "message": type(exc).__name__,
                },
            )
        return True

    return False
