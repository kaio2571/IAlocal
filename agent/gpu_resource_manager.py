"""GPU-first inference policy and read-only AMDGPU telemetry.

Ollama owns layer placement.  num_gpu=-1 asks it to offload the maximum
number of layers that fit its current GPU-memory estimate.  This module never
writes power caps, reserves VRAM, or pretends to control compute utilization.
"""
from __future__ import annotations

import statistics
import threading
import time
from pathlib import Path
from typing import Any, Callable

TARGET_VRAM_OCCUPANCY_PERCENT = 80
DEFAULT_VRAM_RESERVE_BYTES = 512 * 1024 * 1024
SAMPLE_INTERVAL_SECONDS = 0.75
MAX_TELEMETRY_SAMPLES = 240
AMD_VENDOR_ID = "0x1002"


def _read_text(path: Path) -> str | None:
    try:
        value = path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return None
    return value or None


def _read_integer(path: Path, *, minimum: int = 0, maximum: int | None = None) -> int | None:
    raw = _read_text(path)
    if raw is None:
        return None
    try:
        value = int(raw, 10)
    except (TypeError, ValueError, OverflowError):
        return None
    if value < minimum or (maximum is not None and value > maximum):
        return None
    return value


def _read_temperatures(device: Path) -> dict[str, float]:
    """Read labelled AMDGPU hwmon temperatures without assuming sensor order."""
    values: dict[str, float] = {}
    try:
        hwmon_roots = sorted((device / "hwmon").glob("hwmon*"))
    except OSError:
        hwmon_roots = []
    aliases = {
        "edge": "edge",
        "junction": "junction",
        "mem": "memory",
        "memory": "memory",
    }
    for root in hwmon_roots:
        try:
            inputs = sorted(root.glob("temp*_input"))
        except OSError:
            inputs = []
        for input_path in inputs:
            raw = _read_integer(input_path, minimum=1)
            if raw is None:
                continue
            label = _read_text(input_path.with_name(input_path.name.replace("_input", "_label")))
            key = aliases.get((label or input_path.stem).strip().lower())
            if key:
                values[key] = max(values.get(key, 0.0), raw / 1000.0)
    return values


def read_snapshot(drm_root: str | Path = "/sys/class/drm") -> dict[str, Any]:
    """Read AMDGPU VRAM and engine-busy counters without elevated privileges."""
    root = Path(drm_root)
    devices: list[dict[str, Any]] = []
    try:
        candidates = sorted(root.glob("card[0-9]*/device"))
    except OSError:
        candidates = []

    for device in candidates:
        vendor = (_read_text(device / "vendor") or "").lower()
        total = _read_integer(device / "mem_info_vram_total", minimum=1)
        used = _read_integer(device / "mem_info_vram_used", minimum=0)
        busy = _read_integer(device / "gpu_busy_percent", minimum=0, maximum=100)
        # AMDGPU's sysfs counters are the supported telemetry source for this
        # policy. A device with readable VRAM counters is also accepted when
        # its vendor file is hidden by the kernel/driver.
        if vendor != AMD_VENDOR_ID and total is None:
            continue
        if total is not None and (used is None or used > total):
            total = None
            used = None
        free = total - used if total is not None and used is not None else None
        devices.append({
            "device": device.parent.name,
            "vendor": vendor or None,
            "name": _read_text(device / "product_name") or _read_text(device / "product_number"),
            "vram_total_bytes": total,
            "vram_used_bytes": used,
            "vram_available_bytes": free,
            "gpu_busy_percent": busy,
            "temperatures_celsius": _read_temperatures(device),
            "telemetry_available": total is not None and used is not None,
        })

    total_bytes = sum(int(item["vram_total_bytes"] or 0) for item in devices)
    used_bytes = sum(int(item["vram_used_bytes"] or 0) for item in devices)
    available_bytes = sum(int(item["vram_available_bytes"] or 0) for item in devices)
    busy_values = [item["gpu_busy_percent"] for item in devices if item["gpu_busy_percent"] is not None]
    measured = bool(total_bytes and all(item["telemetry_available"] for item in devices))
    target_bytes = min(total_bytes * TARGET_VRAM_OCCUPANCY_PERCENT // 100, max(0, total_bytes - DEFAULT_VRAM_RESERVE_BYTES)) if measured else None
    planned_additional_bytes = (
        max(0, min(available_bytes, target_bytes - used_bytes))
        if measured and target_bytes is not None else None
    )
    return {
        "detected": bool(devices),
        "telemetry_available": measured,
        "device_count": len(devices),
        "devices": devices[:8],
        "vram_total_bytes": total_bytes if measured else None,
        "vram_used_bytes": used_bytes if measured else None,
        "vram_available_bytes": available_bytes if measured else None,
        "gpu_busy_percent": max(busy_values) if busy_values else None,
        "temperatures_celsius": {
            sensor: max(
                float(item["temperatures_celsius"][sensor])
                for item in devices
                if sensor in item.get("temperatures_celsius", {})
            )
            for sensor in ("edge", "junction", "memory")
            if any(sensor in item.get("temperatures_celsius", {}) for item in devices)
        },
        "target_vram_occupancy_percent": TARGET_VRAM_OCCUPANCY_PERCENT,
        "target_vram_bytes": target_bytes,
        "planned_additional_vram_bytes": planned_additional_bytes,
        "reserve_bytes": DEFAULT_VRAM_RESERVE_BYTES,
        "source": "linux-amdgpu-sysfs" if devices else "unavailable",
    }


def ollama_inference_options(snapshot: dict[str, Any] | None = None) -> dict[str, int]:
    """Ask Ollama for the maximum GPU layer offload when a GPU is discovered.

    Ollama interprets num_gpu=-1 as the maximum number of layers that fit.
    It is deliberately not a hard 80% utilization setting: the runtime's
    current VRAM scheduler remains authoritative and may retain some layers
    in host RAM when weights/KV/cache do not fit.
    """
    observed = snapshot if isinstance(snapshot, dict) else read_snapshot()
    if observed.get("detected") is not True:
        return {}
    temperatures = observed.get("temperatures_celsius")
    temperatures = temperatures if isinstance(temperatures, dict) else {}
    # The Zyphon has previously reached 102 C Junction. When readable thermal
    # sensors show a hot GPU, do not add a stronger forced-offload request;
    # leave placement to Ollama's normal scheduler.
    junction = temperatures.get("junction")
    edge = temperatures.get("edge")
    memory = temperatures.get("memory")
    if (
        isinstance(junction, (int, float)) and junction >= 95
        or isinstance(edge, (int, float)) and edge >= 85
        or isinstance(memory, (int, float)) and memory >= 95
    ):
        return {}
    return {"num_gpu": -1}


def model_placement(ps_payload: Any, model: str) -> dict[str, Any]:
    """Interpret Ollama /api/ps size_vram/size for one exact running model."""
    if not isinstance(model, str) or not model:
        return {"available": False, "reason": "invalid_model"}
    entries = ps_payload.get("models") if isinstance(ps_payload, dict) else None
    if not isinstance(entries, list):
        return {"available": False, "reason": "ollama_ps_unavailable"}
    selected = None
    for item in entries:
        if not isinstance(item, dict):
            continue
        name = item.get("name") or item.get("model")
        if name == model:
            selected = item
            break
    if selected is None:
        return {"available": False, "reason": "model_not_resident"}
    size = selected.get("size")
    vram = selected.get("size_vram")
    if (
        isinstance(size, bool) or not isinstance(size, int) or size <= 0
        or isinstance(vram, bool) or not isinstance(vram, int) or vram < 0
        or vram > size
    ):
        return {"available": False, "reason": "invalid_ollama_placement"}
    gpu_percent = round(vram * 100 / size, 1)
    return {
        "available": True,
        "model": model,
        "model_size_bytes": size,
        "model_vram_bytes": vram,
        "model_host_bytes": size - vram,
        "gpu_offload_percent": gpu_percent,
        "host_resident_percent": round(100.0 - gpu_percent, 1),
        "context_length": (
            selected.get("context_length")
            if isinstance(selected.get("context_length"), int) else None
        ),
        "source": "ollama-api-ps",
    }


class TelemetrySampler:
    """Low-overhead, throttled GPU telemetry collector for one specialist run."""

    def __init__(
        self,
        *,
        snapshot_reader: Callable[[], dict[str, Any]] = read_snapshot,
        interval_seconds: float = SAMPLE_INTERVAL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not isinstance(interval_seconds, (int, float)) or isinstance(interval_seconds, bool) or not 0.1 <= interval_seconds <= 10:
            raise ValueError("invalid_gpu_sample_interval")
        self._reader = snapshot_reader
        self._interval = float(interval_seconds)
        self._clock = clock
        self._last_at: float | None = None
        self._samples: list[dict[str, Any]] = []

    def sample(self, *, force: bool = False) -> dict[str, Any] | None:
        now = self._clock()
        if not force and self._last_at is not None and now - self._last_at < self._interval:
            return None
        try:
            observed = self._reader()
        except Exception as exc:
            # Telemetry is diagnostic; a transient sysfs/provider failure must
            # never prevent the inference from using Ollama's own scheduler.
            observed = {
                "detected": False,
                "telemetry_error": type(exc).__name__,
                "source": "unavailable",
            }
        if not isinstance(observed, dict):
            observed = {"detected": False, "source": "unavailable"}
        self._last_at = now
        if len(self._samples) < MAX_TELEMETRY_SAMPLES:
            self._samples.append(dict(observed))
        return observed

    def start(self) -> "TelemetrySampler":
        """Start low-frequency read-only sampling for one inference request."""
        if getattr(self, "_thread", None) is not None:
            return self
        self._stop_event = threading.Event()

        def collect() -> None:
            self.sample(force=True)
            while not self._stop_event.wait(self._interval):
                self.sample()

        self._thread = threading.Thread(
            target=collect,
            name="ialocal-gpu-telemetry",
            daemon=True,
        )
        self._thread.start()
        return self

    def stop(self) -> dict[str, Any]:
        """Stop sampling and return a bounded summary."""
        stop_event = getattr(self, "_stop_event", None)
        thread = getattr(self, "_thread", None)
        if stop_event is not None:
            stop_event.set()
        if thread is not None and thread.is_alive():
            thread.join(timeout=max(1.0, self._interval * 2))
        self.sample(force=True)
        return self.summary()

    def summary(self) -> dict[str, Any]:
        busy = [
            item["gpu_busy_percent"] for item in self._samples
            if isinstance(item.get("gpu_busy_percent"), int)
            and not isinstance(item.get("gpu_busy_percent"), bool)
            and 0 <= item["gpu_busy_percent"] <= 100
        ]
        vram_used = [
            item["vram_used_bytes"] for item in self._samples
            if isinstance(item.get("vram_used_bytes"), int)
            and not isinstance(item.get("vram_used_bytes"), bool)
            and item["vram_used_bytes"] >= 0
        ]
        totals = [
            item["vram_total_bytes"] for item in self._samples
            if isinstance(item.get("vram_total_bytes"), int)
            and not isinstance(item.get("vram_total_bytes"), bool)
            and item["vram_total_bytes"] > 0
        ]
        temperature_peaks: dict[str, float] = {}
        for item in self._samples:
            temperatures = item.get("temperatures_celsius")
            if not isinstance(temperatures, dict):
                continue
            for sensor in ("edge", "junction", "memory"):
                value = temperatures.get(sensor)
                if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
                    temperature_peaks[sensor] = max(
                        temperature_peaks.get(sensor, 0.0), float(value)
                    )
        peak_used = max(vram_used) if vram_used else None
        total_bytes = max(totals) if totals else None
        occupancy = (
            round(peak_used * 100 / total_bytes, 1)
            if peak_used is not None and total_bytes else None
        )
        return {
            "available": any(item.get("detected") is True for item in self._samples),
            "sample_count": len(self._samples),
            "gpu_busy_peak_percent": max(busy) if busy else None,
            "gpu_busy_mean_percent": round(statistics.fmean(busy), 1) if busy else None,
            "vram_peak_used_bytes": peak_used,
            "vram_total_bytes": total_bytes,
            "vram_peak_occupancy_percent": occupancy,
            "target_vram_occupancy_percent": TARGET_VRAM_OCCUPANCY_PERCENT,
            "sampling_interval_ms": round(self._interval * 1000),
            "temperature_peak_celsius": temperature_peaks,
            "source": "linux-amdgpu-sysfs",
            "interpretation": "gpu_busy_is_compute_activity_not_model_gpu_residency",
        }
