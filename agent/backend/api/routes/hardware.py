# SPDX-License-Identifier: GPL-2.0-only
"""Read-only hardware inventory and lightweight resource telemetry routes."""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

HardwareSnapshot = Callable[[], Any]
ResourceTelemetry = Callable[[], Any]


def handle_get(
    request_handler: Any,
    route: str,
    *,
    collect_hardware_snapshot: HardwareSnapshot,
    collect_resource_telemetry: ResourceTelemetry,
) -> bool:
    """Handle local hardware and telemetry GET routes."""
    if route == "/v1/hardware":
        try:
            request_handler._json(200, collect_hardware_snapshot())
        except Exception as exc:
            request_handler._json(
                500,
                {
                    "error": "hardware_snapshot_failed",
                    "message": type(exc).__name__,
                },
            )
        return True

    if route == "/v1/telemetry/resources":
        try:
            request_handler._json(200, collect_resource_telemetry())
        except Exception as exc:
            logging.getLogger("ialocal.telemetry").exception(
                "GET /v1/telemetry/resources failed"
            )
            request_handler._json(
                500,
                {
                    "error": "resource_telemetry_failed",
                    "message": type(exc).__name__,
                },
            )
        return True
    return False
