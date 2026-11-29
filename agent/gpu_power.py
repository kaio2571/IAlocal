"""AMD GPU power-cap control through the Linux amdgpu hwmon interface."""
from __future__ import annotations

import glob
import math
import os
from pathlib import Path
from typing import Any


def _candidate() -> Path | None:
    for raw in sorted(glob.glob("/sys/class/drm/card*/device/hwmon/hwmon*/power1_cap")):
        cap = Path(raw)
        try:
            device = cap.parents[2]
            vendor = (device / "vendor").read_text(encoding="ascii").strip().lower()
            name = (cap.parent / "name").read_text(encoding="ascii").strip().lower()
        except OSError:
            continue
        if vendor == "0x1002" and name == "amdgpu":
            return cap
    return None


def status() -> dict[str, Any]:
    cap = _candidate()
    if cap is None:
        return {"supported": False, "writable": False, "reason": "amd_power_cap_unavailable"}
    try:
        current = int(cap.read_text().strip())
        minimum = int(cap.with_name("power1_cap_min").read_text().strip())
        maximum = int(cap.with_name("power1_cap_max").read_text().strip())
        if maximum <= 0 or minimum < 0 or minimum > maximum:
            raise ValueError("invalid_power_range")
        return {
            "supported": True,
            "writable": os.access(cap, os.W_OK),
            "current_watts": current / 1_000_000,
            "min_watts": minimum / 1_000_000,
            "max_watts": maximum / 1_000_000,
            "current_percent": round(current * 100 / maximum),
            "min_percent": math.ceil(minimum * 100 / maximum),
            "device": "AMD amdgpu",
            "path": str(cap),
            "permission_setup_command": (
                f"sudo bash {Path(__file__).with_name('configure-gpu-power-permissions.sh')}"
                if not os.access(cap, os.W_OK) else ""
            ),
        }
    except (OSError, ValueError):
        return {"supported": False, "writable": False, "reason": "amd_power_cap_read_failed"}


def apply(percent: Any) -> dict[str, Any]:
    if isinstance(percent, bool) or not isinstance(percent, int) or not 30 <= percent <= 100:
        raise ValueError("invalid_gpu_power_percent")
    cap = _candidate()
    if cap is None:
        raise RuntimeError("amd_power_cap_unavailable")
    try:
        minimum = int(cap.with_name("power1_cap_min").read_text().strip())
        maximum = int(cap.with_name("power1_cap_max").read_text().strip())
        if not os.access(cap, os.W_OK):
            raise PermissionError("gpu_power_cap_permission_denied")
        requested = round(maximum * percent / 100)
        target = max(minimum, min(maximum, requested))
        cap.write_text(str(target), encoding="ascii")
    except PermissionError as exc:
        raise RuntimeError("gpu_power_cap_permission_denied") from exc
    except OSError as exc:
        if exc.errno in {1, 13}:
            raise RuntimeError("gpu_power_cap_permission_denied") from exc
        raise RuntimeError("gpu_power_cap_apply_failed") from exc
    result = status()
    if not result.get("supported"):
        raise RuntimeError("gpu_power_cap_apply_failed")
    result["requested_percent"] = percent
    result["applied_watts"] = target / 1_000_000
    return result
