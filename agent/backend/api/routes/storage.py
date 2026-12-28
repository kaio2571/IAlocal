# SPDX-License-Identifier: GPL-2.0-only
"""Read-only HTTP routes for mounted-volume inventory and browsing."""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs, urlparse

StorageOverview = Callable[[], Any]
StorageBrowser = Callable[[str, int], Any]


def handle_get(
    request_handler: Any,
    route: str,
    *,
    collect_storage_overview: StorageOverview,
    browse_storage_directory: StorageBrowser,
) -> bool:
    """Handle storage GET routes; preserve safety checks in the storage service."""
    if route == "/v1/storage/overview":
        try:
            request_handler._json(200, collect_storage_overview())
        except Exception as exc:
            logging.getLogger("ialocal.storage").exception(
                "GET /v1/storage/overview failed"
            )
            request_handler._json(
                500,
                {
                    "error": "storage_overview_failed",
                    "message": type(exc).__name__,
                },
            )
        return True

    if route == "/v1/storage/browse":
        try:
            params = parse_qs(urlparse(request_handler.path).query)
            requested_path = params.get("path", [""])[0]
            limit = int(params.get("limit", ["250"])[0])
            request_handler._json(
                200,
                browse_storage_directory(requested_path, limit),
            )
        except ValueError:
            request_handler._json(400, {"error": "invalid_storage_path_or_limit"})
        except PermissionError:
            request_handler._json(403, {"error": "storage_path_outside_mounted_volume"})
        except FileNotFoundError:
            request_handler._json(404, {"error": "storage_path_not_found"})
        except NotADirectoryError:
            request_handler._json(400, {"error": "storage_path_not_directory"})
        except Exception as exc:
            logging.getLogger("ialocal.storage").exception(
                "GET /v1/storage/browse failed"
            )
            request_handler._json(
                500,
                {
                    "error": "storage_browse_failed",
                    "message": type(exc).__name__,
                },
            )
        return True
    return False
