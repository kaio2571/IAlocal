# SPDX-License-Identifier: GPL-2.0-only
"""Read-only HTTP routes for the universal local model catalog."""
from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

CatalogFactory = Callable[[Path], Any]


def handle_get(
    request_handler: Any,
    route: str,
    *,
    ai_root: Path,
    catalog_factory: CatalogFactory,
    db_root_label: str,
) -> bool:
    """Handle catalog status, paginated model listings and scan-job lookup."""
    if route == "/v1/catalog/status":
        try:
            request_handler._json(200, catalog_factory(ai_root).status())
        except Exception as exc:
            logging.getLogger("ialocal.catalog").exception(
                "GET /v1/catalog/status failed (db_root=%s)",
                db_root_label,
            )
            request_handler._json(
                500,
                {
                    "error": "catalog_status_failed",
                    "message": type(exc).__name__,
                },
            )
        return True

    if route == "/v1/catalog/models":
        try:
            params = parse_qs(urlparse(request_handler.path).query)
            query = params.get("q", [""])[0]
            category = params.get("category", [""])[0]
            limit = int(params.get("limit", ["50"])[0])
            offset = int(params.get("offset", ["0"])[0])
            catalog = catalog_factory(ai_root)
            request_handler._json(
                200,
                catalog.list_models(query, category, limit, offset),
            )
        except (ValueError, TypeError):
            request_handler._json(400, {"error": "invalid_catalog_query"})
        except Exception as exc:
            logging.getLogger("ialocal.catalog").exception(
                "GET /v1/catalog/models failed (db_root=%s)",
                db_root_label,
            )
            request_handler._json(
                500,
                {
                    "error": "catalog_models_failed",
                    "message": type(exc).__name__,
                },
            )
        return True

    if route.startswith("/v1/catalog/jobs/"):
        job_id = route.rsplit("/", 1)[-1]
        try:
            catalog = catalog_factory(ai_root)
            request_handler._json(200, catalog.scan_job(job_id))
        except ValueError:
            request_handler._json(400, {"error": "invalid_catalog_job_id"})
        except FileNotFoundError:
            request_handler._json(404, {"error": "catalog_job_not_found"})
        except Exception as exc:
            request_handler._json(
                500,
                {
                    "error": "catalog_job_status_failed",
                    "message": type(exc).__name__,
                },
            )
        return True
    return False
