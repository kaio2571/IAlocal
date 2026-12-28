# SPDX-License-Identifier: GPL-2.0-only
"""Read-only HTTP routes for the durable local Ollama pull queue."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

ModelInventory = Callable[[], tuple[list[dict[str, Any]], bool]]
PullManagerFactory = Callable[[Path, list[dict[str, Any]], bool], Any]


def handle_get(
    request_handler: Any,
    route: str,
    *,
    ai_root: Path,
    model_inventory: ModelInventory,
    pull_manager_factory: PullManagerFactory,
) -> bool:
    """Handle durable Ollama queue reads; pull and cancellation POSTs stay elsewhere."""
    if route == "/v1/models/pulls":
        try:
            installed_models, online = model_inventory()
            manager = pull_manager_factory(ai_root, installed_models, online)
            request_handler._json(200, manager.list())
        except Exception as exc:
            request_handler._json(
                500,
                {
                    "error": "ollama_download_list_failed",
                    "message": type(exc).__name__,
                },
            )
        return True

    if route.startswith("/v1/models/pulls/"):
        job_id = route.rsplit("/", 1)[-1]
        try:
            installed_models, online = model_inventory()
            manager = pull_manager_factory(ai_root, installed_models, online)
            request_handler._json(200, manager.status(job_id))
        except ValueError:
            request_handler._json(400, {"error": "invalid_ollama_job_id"})
        except FileNotFoundError:
            request_handler._json(404, {"error": "ollama_download_not_found"})
        except Exception as exc:
            request_handler._json(
                500,
                {
                    "error": "ollama_download_status_failed",
                    "message": type(exc).__name__,
                },
            )
        return True
    return False
