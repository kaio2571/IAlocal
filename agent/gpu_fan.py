#!/usr/bin/env python3
"""Native adaptive AMDGPU fan controller using the kernel hwmon interface.

The controller owns pwm1 only while its dedicated systemd user unit is active.
It records the original pwm1_enable mode before switching to manual and restores
that mode on normal exit, failure, service stop, or systemd watchdog recovery.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
from pathlib import Path
import signal
import socket
import threading
import time
from typing import Any

PROFILE_CURVES: dict[str, tuple[tuple[int, int], ...]] = {
    "quiet": (
        (30, 24), (45, 27), (55, 34), (65, 44),
        (75, 60), (85, 80), (92, 100),
    ),
    "balanced": (
        (30, 26), (45, 30), (55, 38), (65, 48),
        (75, 64), (85, 84), (92, 100),
    ),
    "cooling": (
        (30, 30), (42, 36), (52, 46), (62, 60),
        (72, 76), (82, 92), (88, 100),
    ),
}
VALID_PROFILES = frozenset(PROFILE_CURVES)
SAMPLE_INTERVAL_SECONDS = 2.0
MINIMUM_MANUAL_PWM_PERCENT = 24
WATCHDOG_INTERVAL_SECONDS = 5
MAX_SAFE_SENSOR_TEMP_C = 125
STATE_RELATIVE_PATH = Path("Agents/ialocal-agent/state/gpu-fan-controller.json")


class GPUFanError(RuntimeError):
    """A detected device, permission, sensor, or controller failure."""


def _read_int(path: Path) -> int | None:
    try:
        return int(path.read_text(encoding="ascii").strip())
    except (OSError, ValueError, UnicodeError):
        return None


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return ""


def _candidate() -> dict[str, Path] | None:
    """Find one AMDGPU hwmon fan interface without assuming card or hwmon index."""
    for raw in sorted(glob.glob("/sys/class/drm/card*/device/hwmon/hwmon*/pwm1")):
        pwm = Path(raw)
        hwmon = pwm.parent
        device = pwm.parents[2]
        if pwm.is_symlink() and not pwm.exists():
            continue
        if _read_text(device / "vendor").lower() != "0x1002":
            continue
        if _read_text(hwmon / "name").lower() != "amdgpu":
            continue
        if not (pwm.is_file() and (hwmon / "pwm1_enable").is_file()):
            continue
        return {
            "pwm": pwm,
            "mode": hwmon / "pwm1_enable",
            "hwmon": hwmon,
            "device": device,
        }
    return None


def _temperature_sensors(hwmon: Path) -> dict[str, float]:
    result: dict[str, float] = {}
    fallback_labels = {1: "edge", 2: "junction", 3: "memory"}
    for path in sorted(hwmon.glob("temp[0-9]*_input")):
        suffix = path.name[len("temp"):-len("_input")]
        try:
            index = int(suffix)
        except ValueError:
            continue
        raw = _read_int(path)
        if raw is None:
            continue
        temperature = raw / 1000.0
        if not -20.0 <= temperature <= MAX_SAFE_SENSOR_TEMP_C:
            continue
        label = _read_text(hwmon / f"temp{index}_label").lower()
        if not label:
            label = fallback_labels.get(index, f"sensor_{index}")
        if label in {"mem", "memory", "vram"}:
            label = "memory"
        elif label in {"junction", "hotspot", "hot spot"}:
            label = "junction"
        elif label in {"edge", "gpu"}:
            label = "edge"
        result[label] = round(temperature, 1)
    return result


def status() -> dict[str, Any]:
    candidate = _candidate()
    if candidate is None:
        return {
            "supported": False,
            "writable": False,
            "reason": "amd_gpu_fan_unavailable",
            "sensors": {},
            "control_temp_c": None,
            "fan_min_rpm": None,
            "fan_max_rpm": None,
        }

    hwmon = candidate["hwmon"]
    pwm_value = _read_int(candidate["pwm"])
    mode_value = _read_int(candidate["mode"])
    fan_rpm = _read_int(hwmon / "fan1_input")
    fan_min = _read_int(hwmon / "fan1_min")
    fan_max = _read_int(hwmon / "fan1_max")
    pwm_min = _read_int(hwmon / "pwm1_min")
    pwm_max = _read_int(hwmon / "pwm1_max")
    sensors = _temperature_sensors(hwmon)
    valid_temps = list(sensors.values())
    control_temp = max(valid_temps) if valid_temps else None
    writable = os.access(candidate["pwm"], os.W_OK) and os.access(candidate["mode"], os.W_OK)
    effective_pwm_min = 0 if pwm_min is None else pwm_min
    supported = (
        pwm_value is not None
        and mode_value in {0, 1, 2}
        and pwm_max is not None
        and pwm_max > 0
        and 0 <= effective_pwm_min <= pwm_value <= pwm_max
        and bool(sensors)
    )
    return {
        "supported": supported,
        "writable": writable,
        "reason": "" if supported else "amd_gpu_fan_sensor_read_failed",
        "device": "AMD amdgpu",
        "mode": mode_value,
        "mode_label": {0: "sem controle PWM", 1: "manual", 2: "automático"}.get(mode_value, "desconhecido"),
        "pwm": pwm_value,
        "pwm_min": pwm_min if pwm_min is not None else 0,
        "pwm_max": pwm_max,
        "pwm_percent": round(pwm_value * 100 / pwm_max, 1) if pwm_value is not None else None,
        "fan_rpm": fan_rpm,
        "fan_min_rpm": fan_min,
        "fan_max_rpm": fan_max,
        "sensors": sensors,
        "control_temp_c": control_temp,
        "control_sensor": max(sensors, key=sensors.get) if sensors else "",
        "permission_setup_command": (
            f"sudo bash {Path(__file__).with_name('configure-gpu-power-permissions.sh')}"
            if not writable else ""
        ),
    }


def calculate_pwm(temperature_c: float, profile: str = "balanced") -> int:
    """Interpolate a monotonic temperature-to-PWM curve and enforce a safe floor."""
    if not isinstance(profile, str) or profile not in VALID_PROFILES:
        raise ValueError("invalid_gpu_fan_profile")
    if isinstance(temperature_c, bool) or not isinstance(temperature_c, (int, float)):
        raise ValueError("invalid_gpu_fan_temperature")
    temperature = float(temperature_c)
    if not 0.0 <= temperature <= MAX_SAFE_SENSOR_TEMP_C:
        raise ValueError("invalid_gpu_fan_temperature")

    points = PROFILE_CURVES[profile]
    if temperature <= points[0][0]:
        percent = points[0][1]
    elif temperature >= points[-1][0]:
        percent = points[-1][1]
    else:
        percent = points[-1][1]
        for (left_temp, left_pwm), (right_temp, right_pwm) in zip(points, points[1:]):
            if left_temp <= temperature <= right_temp:
                ratio = (temperature - left_temp) / (right_temp - left_temp)
                percent = left_pwm + ratio * (right_pwm - left_pwm)
                break

    percent = max(MINIMUM_MANUAL_PWM_PERCENT, min(100.0, percent))
    return max(1, min(255, round(255 * percent / 100.0)))


def calculate_next_pwm(
    current_pwm: int,
    target_pwm: int,
    temperature_c: float,
    previous_temperature_c: float | None,
) -> int:
    """Apply asymmetric ramping and a small thermal deadband to avoid oscillation."""
    if not 1 <= current_pwm <= 255 or not 1 <= target_pwm <= 255:
        raise ValueError("invalid_gpu_fan_pwm")
    if temperature_c >= 90.0:
        return 255
    if temperature_c >= 85.0:
        target_pwm = max(target_pwm, 230)
    if target_pwm >= current_pwm + 4:
        step = 255 if temperature_c >= 85.0 else 32
        return min(target_pwm, current_pwm + step)
    if target_pwm <= current_pwm - 8:
        cooling_or_stable = (
            previous_temperature_c is None
            or temperature_c <= previous_temperature_c + 0.5
        )
        if cooling_or_stable:
            return max(target_pwm, current_pwm - 8)
    return current_pwm


def minimum_configurable_rpm(telemetry: dict[str, Any]) -> int | None:
    """Return the driver minimum RPM, or a conservative half-speed floor when absent."""
    maximum = telemetry.get("fan_max_rpm")
    if type(maximum) is not int or maximum <= 0:
        return None
    minimum = telemetry.get("fan_min_rpm")
    if type(minimum) is int and 0 < minimum < maximum:
        return minimum
    # Some AMDGPU hwmon devices expose fan1_max but omit fan1_min. Keep the
    # configurable ceiling in the upper half of the physical range in that case.
    return min(maximum, max(1, ((maximum + 1) // 2 + 24) // 25 * 25))


def resolve_max_rpm(configured: int | None, telemetry: dict[str, Any]) -> int | None:
    """Clamp saved limits to this device and default to its driver-reported maximum."""
    driver_max = telemetry.get("fan_max_rpm")
    if type(driver_max) is not int or driver_max <= 0:
        # The rest of fan telemetry can remain usable even when this driver
        # does not publish a tachometer ceiling. In that case no RPM cap applies.
        return None
    if configured is None:
        return driver_max
    if type(configured) is not int or configured <= 0:
        raise GPUFanError("gpu_fan_rpm_limit_invalid")
    minimum = minimum_configurable_rpm(telemetry)
    effective = min(configured, driver_max)
    return max(minimum, effective) if minimum is not None else effective


def calculate_rpm_limited_pwm(
    current_pwm: int,
    target_pwm: int,
    fan_rpm: int | None,
    max_rpm: int | None,
    temperature_c: float,
    *,
    pwm_min: int = 1,
) -> int:
    """Apply a tachometer-feedback ceiling without assuming a linear RPM/PWM curve.

    At critical temperature, thermal protection takes priority over a user ceiling.
    """
    if not 1 <= current_pwm <= 255 or not 1 <= target_pwm <= 255:
        raise ValueError("invalid_gpu_fan_pwm")
    if type(pwm_min) is not int or not 1 <= pwm_min <= 255:
        raise ValueError("invalid_gpu_fan_pwm")
    if max_rpm is None or fan_rpm is None or fan_rpm <= 0:
        return target_pwm
    if type(max_rpm) is not int or max_rpm <= 0 or type(fan_rpm) is not int:
        raise ValueError("invalid_gpu_fan_rpm_limit")
    if isinstance(temperature_c, bool) or not isinstance(temperature_c, (int, float)) or not 0 <= temperature_c <= MAX_SAFE_SENSOR_TEMP_C:
        raise ValueError("invalid_gpu_fan_temperature")
    if temperature_c >= 90.0:
        return 255
    if fan_rpm > max_rpm:
        overspeed = (fan_rpm - max_rpm) / max_rpm
        reduction = max(4, min(32, round(4 + overspeed * 80)))
        return max(pwm_min, min(target_pwm, current_pwm - reduction))
    if fan_rpm >= max_rpm * 0.96:
        return min(current_pwm, target_pwm)
    return target_pwm


def _bounded_pwm(value: int, telemetry: dict[str, Any]) -> int:
    """Clamp a requested PWM value to the live driver-advertised range."""
    try:
        raw_min = int(telemetry.get("pwm_min") or 0)
        raw_max = int(telemetry.get("pwm_max") or 255)
    except (TypeError, ValueError):
        raise GPUFanError("gpu_fan_pwm_range_invalid") from None
    minimum = max(1, raw_min)
    maximum = min(255, raw_max)
    if minimum > maximum:
        raise GPUFanError("gpu_fan_pwm_range_invalid")
    return max(minimum, min(maximum, int(value)))

def _ai_root() -> Path:
    return Path(
        os.environ.get(
            "IALOCAL_AI_ROOT",
            str(Path.home() / ".local" / "share" / "ialocal" / "AI"),
        )
    ).expanduser()


def _state_path(ai_root: Path | None = None) -> Path:
    return (ai_root or _ai_root()) / STATE_RELATIVE_PATH


def _write_state(document: dict[str, Any], ai_root: Path | None = None) -> None:
    path = _state_path(ai_root)
    if path.is_symlink():
        raise GPUFanError("gpu_fan_state_symlink_rejected")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    temporary = path.with_name(".gpu-fan-" + str(os.getpid()) + ".tmp")
    if temporary.is_symlink():
        raise GPUFanError("gpu_fan_state_symlink_rejected")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(document, stream, ensure_ascii=False, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def _read_state(ai_root: Path | None = None) -> dict[str, Any] | None:
    path = _state_path(ai_root)
    if path.is_symlink() or not path.is_file():
        return None
    try:
        if path.stat().st_size > 4096:
            return None
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(value, dict) or value.get("schema_version") != 1:
        return None
    return value


def restore(ai_root: Path | None = None) -> dict[str, Any]:
    """Restore the original driver mode, but never override a mode changed externally."""
    state_path = _state_path(ai_root)
    saved = _read_state(ai_root)
    if saved is None:
        return {"restored": False, "reason": "gpu_fan_restore_state_missing"}

    candidate = _candidate()
    if candidate is None:
        return {"restored": False, "reason": "amd_gpu_fan_unavailable"}

    current_device = str(candidate["device"].resolve())
    if current_device != str(saved.get("device") or ""):
        return {"restored": False, "reason": "gpu_fan_device_changed"}

    current_mode = _read_int(candidate["mode"])
    original_mode = saved.get("original_mode")
    if original_mode not in {0, 2}:
        original_mode = 2
    restored = False
    if current_mode == 1:
        candidate["mode"].write_text(str(original_mode), encoding="ascii")
        restored = True
    try:
        state_path.unlink()
    except FileNotFoundError:
        pass
    return {"restored": restored, "mode": original_mode, "reason": ""}


def _begin_control(profile: str, ai_root: Path | None = None) -> tuple[dict[str, Path], dict[str, Any]]:
    if profile not in VALID_PROFILES:
        raise GPUFanError("invalid_gpu_fan_profile")
    candidate = _candidate()
    if candidate is None:
        raise GPUFanError("amd_gpu_fan_unavailable")
    snapshot = status()
    if not snapshot.get("supported"):
        raise GPUFanError("amd_gpu_fan_sensor_read_failed")
    if not snapshot.get("writable"):
        raise GPUFanError("gpu_fan_permission_denied")
    current_mode = _read_int(candidate["mode"])
    if current_mode != 2:
        raise GPUFanError("gpu_fan_manual_control_conflict")

    original = {
        "schema_version": 1,
        "device": str(candidate["device"].resolve()),
        "original_mode": current_mode,
        "started_at": int(time.time()),
        "profile": profile,
    }
    _write_state(original, ai_root)
    try:
        candidate["mode"].write_text("1", encoding="ascii")
        initial_pwm = _bounded_pwm(calculate_pwm(float(snapshot["control_temp_c"]), profile), snapshot)
        candidate["pwm"].write_text(str(initial_pwm), encoding="ascii")
    except OSError as exc:
        try:
            candidate["mode"].write_text(str(current_mode), encoding="ascii")
        except OSError:
            pass
        raise GPUFanError("gpu_fan_activation_failed") from exc
    return candidate, original


def _systemd_notify(message: str) -> None:
    address = os.environ.get("NOTIFY_SOCKET", "")
    if not address:
        return
    if address.startswith("@"):
        address = "\0" + address[1:]
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:
        sock.sendto(message.encode("utf-8"), address)
    except OSError:
        pass
    finally:
        sock.close()


def run_controller(
    profile: str,
    *,
    max_rpm: int | None = None,
    ai_root: Path | None = None,
    stop_event: threading.Event | None = None,
    sample_interval: float = SAMPLE_INTERVAL_SECONDS,
) -> None:
    stop = stop_event or threading.Event()
    initial_snapshot = status()
    max_rpm = resolve_max_rpm(max_rpm, initial_snapshot)
    candidate, _original = _begin_control(profile, ai_root)
    current_pwm = _read_int(candidate["pwm"]) or 0
    previous_temperature: float | None = None
    zero_rpm_samples = 0
    last_watchdog = 0.0

    print(
        "IAlocal GPU fan controller active: "
        + profile
        + " · "
        + str(candidate["device"].resolve()),
        flush=True,
    )
    _systemd_notify("READY=1\nSTATUS=Controle térmico adaptativo ativo")

    try:
        while not stop.is_set():
            current_mode = _read_int(candidate["mode"])
            if current_mode != 1:
                raise GPUFanError("gpu_fan_manual_control_lost")
            snapshot = status()
            temperature = snapshot.get("control_temp_c")
            if not snapshot.get("supported") or temperature is None:
                raise GPUFanError("gpu_fan_temperature_unavailable")
            if not snapshot.get("writable"):
                raise GPUFanError("gpu_fan_permission_lost")

            target_pwm = _bounded_pwm(calculate_pwm(float(temperature), profile), snapshot)
            next_pwm = calculate_next_pwm(current_pwm, target_pwm, float(temperature), previous_temperature)
            live_max_rpm = snapshot.get("fan_max_rpm")
            effective_max_rpm = max_rpm if max_rpm is not None else live_max_rpm
            if effective_max_rpm is not None and live_max_rpm is not None:
                effective_max_rpm = min(effective_max_rpm, live_max_rpm)
            safe_pwm_floor = _bounded_pwm(
                round(255 * MINIMUM_MANUAL_PWM_PERCENT / 100), snapshot
            )
            next_pwm = calculate_rpm_limited_pwm(
                current_pwm,
                next_pwm,
                snapshot.get("fan_rpm"),
                effective_max_rpm,
                float(temperature),
                pwm_min=safe_pwm_floor,
            )
            next_pwm = _bounded_pwm(next_pwm, snapshot)

            if abs(next_pwm - current_pwm) >= 2:
                candidate["pwm"].write_text(str(next_pwm), encoding="ascii")
                current_pwm = next_pwm

            fan_rpm = snapshot.get("fan_rpm")
            if isinstance(fan_rpm, int) and fan_rpm <= 0 and current_pwm >= 80:
                zero_rpm_samples += 1
            else:
                zero_rpm_samples = 0
            if zero_rpm_samples >= 5:
                candidate["pwm"].write_text("255", encoding="ascii")
                current_pwm = 255
                raise GPUFanError("gpu_fan_tachometer_unresponsive")

            previous_temperature = float(temperature)
            now = time.monotonic()
            if now - last_watchdog >= WATCHDOG_INTERVAL_SECONDS:
                _systemd_notify("WATCHDOG=1")
                last_watchdog = now
            stop.wait(sample_interval)
    finally:
        result = restore(ai_root)
        _systemd_notify("STOPPING=1")
        print("IAlocal GPU fan controller stopped: " + str(result.get("reason") or "driver mode restored"), flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="IAlocal adaptive AMDGPU fan controller")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", action="store_true", help="run the temperature-driven controller")
    mode.add_argument("--restore", action="store_true", help="restore the previous AMDGPU fan mode")
    mode.add_argument("--status", action="store_true", help="print current AMDGPU fan telemetry")
    args = parser.parse_args()

    if args.status:
        print(json.dumps(status(), ensure_ascii=False))
        return 0
    if args.restore:
        print(json.dumps(restore(), ensure_ascii=False))
        return 0

    stop = threading.Event()

    def request_stop(_signum: int, _frame: Any) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    try:
        from settings_store import IAlocalSettingsStore
        settings = IAlocalSettingsStore(_ai_root()).read().get("settings", {})
        fan_settings = settings.get("gpu_fan", {})
        if not isinstance(fan_settings, dict) or fan_settings.get("enabled") is not True:
            raise GPUFanError("gpu_fan_not_enabled")
        profile = fan_settings.get("profile", "balanced")
        max_rpm = fan_settings.get("max_rpm")
        run_controller(profile, max_rpm=max_rpm, stop_event=stop)
        return 0
    except (GPUFanError, OSError, ValueError) as exc:
        print("IAlocal GPU fan controller error: " + str(exc), flush=True)
        try:
            restore()
        except OSError:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
