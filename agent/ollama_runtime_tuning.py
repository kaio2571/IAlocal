"""Adaptive, reversible Ollama service tuning for Vulkan/RADV hosts.

The profile is opt-in and scoped to a user-owned systemd unit. It never edits
system units or user-owned service files, and the generated drop-in is marked
so it can be safely removed later.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

PROFILE_ID = "zyphon-rdna1-balanced-v1"
DROPIN_NAME = "90-ialocal-performance.conf"
DROPIN_MARKER = "# Managed by IAlocal Ollama Performance Profile. Do not edit directly."
NOGTTSPILL_MIN_MESA = (25, 2)
DEFAULT_GPU_OVERHEAD_BYTES = 512 * 1024 * 1024
ENVIRONMENT_KEYS = frozenset({
    "OLLAMA_VULKAN",
    "OLLAMA_FLASH_ATTENTION",
    "OLLAMA_KV_CACHE_TYPE",
    "OLLAMA_NUM_PARALLEL",
    "OLLAMA_MAX_LOADED_MODELS",
    "OLLAMA_GPU_OVERHEAD",
    "RADV_PERFTEST",
})
PROCESS_ENV_KEYS = ENVIRONMENT_KEYS | frozenset({
    "OLLAMA_CONTEXT_LENGTH",
    "OLLAMA_KEEP_ALIVE",
    "OLLAMA_LLM_LIBRARY",
    "GGML_VK_VISIBLE_DEVICES",
    "OLLAMA_DEBUG",
    "LLAMA_ARG_FIT_TARGET",
})


def _run(
    command: list[str],
    *,
    runner: Callable[..., Any] = subprocess.run,
    timeout: float = 8.0,
) -> Any:
    try:
        return runner(
            command, capture_output=True, text=True, timeout=timeout, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def detect_vulkan(
    *,
    runner: Callable[..., Any] = subprocess.run,
    which: Callable[[str], str | None] | None = None,
) -> dict[str, Any]:
    """Detect a real RADV device and whether Mesa exposes nogttspill."""
    executable_lookup = which or shutil.which
    if not executable_lookup("vulkaninfo"):
        return {
            "available": False, "radv": False, "devices": [],
            "driver_name": "", "driver_info": "", "driver_id": "",
            "mesa_version": "", "nogttspill_supported": False,
            "reason": "vulkaninfo_missing",
        }
    result = _run(["vulkaninfo", "--summary"], runner=runner, timeout=8.0)
    if result is None or getattr(result, "returncode", 1) != 0:
        return {
            "available": False, "radv": False, "devices": [],
            "driver_name": "", "driver_info": "", "driver_id": "",
            "mesa_version": "", "nogttspill_supported": False,
            "reason": "vulkan_probe_failed",
        }
    output = str(getattr(result, "stdout", "") or "")[:65536]
    blocks = re.split(r"(?=^\s*GPU\d+\s*:)", output, flags=re.MULTILINE)
    if not any(re.search(r"^\s*GPU\d+\s*:", block, re.MULTILINE) for block in blocks):
        blocks = [output]

    records: list[dict[str, str]] = []
    for block in blocks:
        record: dict[str, str] = {}
        for line in block.splitlines():
            stripped = line.strip()
            if "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            key = key.strip()
            if key in {"deviceName", "driverName", "driverInfo", "driverID"}:
                record[key] = value.strip()[:240]
        if record:
            records.append(record)

    hardware_records = [
        record for record in records
        if record.get("deviceName")
        and not re.search(r"llvmpipe|lavapipe|swiftshader", record["deviceName"], re.I)
    ]
    radv_records = [
        record for record in hardware_records
        if "radv" in record.get("driverName", "").casefold()
        or "mesa_radv" in record.get("driverID", "").casefold()
    ]
    selected_record = (radv_records or hardware_records or records or [{}])[0]
    devices = [record["deviceName"] for record in hardware_records]
    driver_name = selected_record.get("driverName", "")
    driver_info = selected_record.get("driverInfo", "")
    driver_id = selected_record.get("driverID", "")
    mesa = re.search(r"\bMesa\s+(\d+)\.(\d+)", driver_info, re.I)
    mesa_version = (int(mesa.group(1)), int(mesa.group(2))) if mesa else None
    radv = bool(radv_records)
    supported = bool(radv and mesa_version is not None and mesa_version >= NOGTTSPILL_MIN_MESA)
    return {
        "available": bool(devices and radv),
        "radv": radv,
        "devices": devices[:8],
        "driver_name": driver_name,
        "driver_info": driver_info,
        "driver_id": driver_id,
        "mesa_version": ".".join(map(str, mesa_version)) if mesa_version else "",
        "nogttspill_supported": supported,
        "reason": "" if devices and radv else "radv_device_not_confirmed",
    }


def read_server_environment(proc_root: str | Path = "/proc") -> dict[str, Any]:
    """Read the environment of the local 'ollama serve' process, if permitted."""
    root = Path(proc_root)
    try:
        entries = list(root.iterdir())
    except OSError:
        return {"readable": False, "running": False, "environment": {}, "pid": None}
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            argv = entry.joinpath("cmdline").read_bytes().decode("utf-8", errors="replace").split("\x00")
            if not argv or Path(argv[0]).name != "ollama" or len(argv) < 2 or argv[1] != "serve":
                continue
            raw = entry.joinpath("environ").read_bytes().decode("utf-8", errors="replace")
        except (OSError, ValueError):
            continue
        selected: dict[str, str] = {}
        for item in raw.split("\x00"):
            key, separator, value = item.partition("=")
            if separator and key in PROCESS_ENV_KEYS:
                selected[key] = value
        return {
            "readable": True, "running": True,
            "environment": selected, "pid": int(entry.name),
        }
    return {"readable": False, "running": False, "environment": {}, "pid": None}


def validate_profile_options(options: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate the small set of safe, advanced Ollama profile controls."""
    if options is not None and not isinstance(options, dict):
        raise ValueError("ollama_profile_options_invalid")
    supplied = options if isinstance(options, dict) else {}
    allowed = {"kv_cache_type", "num_parallel", "gpu_overhead_mib"}
    if set(supplied) - allowed:
        raise ValueError("ollama_profile_options_invalid")
    kv_cache_type = supplied.get("kv_cache_type", "q8_0")
    if kv_cache_type not in {"f16", "q8_0", "q4_0"}:
        raise ValueError("ollama_profile_kv_cache_type_invalid")
    num_parallel = supplied.get("num_parallel", 1)
    if isinstance(num_parallel, bool) or not isinstance(num_parallel, int) or num_parallel not in {1, 2}:
        raise ValueError("ollama_profile_num_parallel_invalid")
    overhead_mib = supplied.get("gpu_overhead_mib", DEFAULT_GPU_OVERHEAD_BYTES // (1024 * 1024))
    if (
        isinstance(overhead_mib, bool)
        or not isinstance(overhead_mib, int)
        or overhead_mib not in {256, 384, 512, 768, 1024}
    ):
        raise ValueError("ollama_profile_gpu_overhead_invalid")
    return {
        "kv_cache_type": kv_cache_type,
        "num_parallel": num_parallel,
        "gpu_overhead_mib": overhead_mib,
    }


def recommend_environment(
    vulkan: dict[str, Any],
    current_environment: dict[str, str] | None = None,
    profile_options: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Return a conservative, user-tunable profile for an 8 GiB RDNA1 GPU."""
    current = current_environment if isinstance(current_environment, dict) else {}
    options = validate_profile_options(profile_options)
    result = {
        "OLLAMA_FLASH_ATTENTION": "1",
        "OLLAMA_KV_CACHE_TYPE": options["kv_cache_type"],
        "OLLAMA_NUM_PARALLEL": str(options["num_parallel"]),
        "OLLAMA_MAX_LOADED_MODELS": "1",
        "OLLAMA_GPU_OVERHEAD": str(options["gpu_overhead_mib"] * 1024 * 1024),
    }
    if vulkan.get("available") is True and vulkan.get("radv") is True:
        result["OLLAMA_VULKAN"] = "1"
    existing_radv = current.get("RADV_PERFTEST", "").strip()
    if existing_radv:
        result["RADV_PERFTEST"] = existing_radv
    if vulkan.get("nogttspill_supported") is True:
        flags = [part.strip() for part in existing_radv.split(",") if part.strip()]
        if "nogttspill" not in flags:
            flags.append("nogttspill")
        result["RADV_PERFTEST"] = ",".join(flags)
    return result


def _home_path(home: str | Path | None = None) -> Path:
    return Path(home or Path.home()).expanduser().absolute()


def _dropin_path(home: Path) -> Path:
    # Test/custom homes must not be redirected by the current process XDG env.
    config_value = os.environ.get("XDG_CONFIG_HOME") if home == Path.home().expanduser().absolute() else None
    config_home = Path(config_value) if config_value else home / ".config"
    if not config_home.is_absolute():
        config_home = home / config_home
    return config_home / "systemd" / "user" / "ollama.service.d" / DROPIN_NAME


def _reject_symlink_components(path: Path, boundary: Path) -> None:
    boundary = boundary.absolute()
    path = path.absolute()
    try:
        path.relative_to(boundary)
    except ValueError:
        raise RuntimeError("ollama_profile_path_outside_home") from None
    current = boundary
    if current.is_symlink():
        raise RuntimeError("ollama_profile_path_unsafe")
    relative = path.relative_to(boundary)
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise RuntimeError("ollama_profile_path_unsafe")


def _atomic_write(path: Path, content: str, home: Path) -> None:
    _reject_symlink_components(path, home)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _reject_symlink_components(path, home)
    if path.exists() and (path.is_symlink() or not path.is_file()):
        raise RuntimeError("ollama_profile_path_unsafe")
    fd, temporary = tempfile.mkstemp(prefix=".ialocal-ollama-", dir=str(path.parent))
    try:
        os.fchmod(fd, 0o644)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o644)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _systemd_quote(value: str) -> str:
    # One allowlisted KEY=VALUE assignment; '=' is required by systemd syntax.
    # Shell and systemd metacharacters remain forbidden by the strict character set.
    if not isinstance(value, str) or not re.fullmatch(
        r"[A-Z0-9_]{1,64}=[A-Za-z0-9_.,+-]{1,256}", value
    ):
        raise ValueError("ollama_profile_environment_value_invalid")
    return '"' + value + '"'


def render_dropin(environment: dict[str, str]) -> str:
    if not isinstance(environment, dict) or not environment:
        raise ValueError("ollama_profile_environment_invalid")
    lines = [DROPIN_MARKER, "[Service]"]
    for key in sorted(environment):
        value = environment[key]
        if key not in ENVIRONMENT_KEYS or not isinstance(value, str):
            raise ValueError("ollama_profile_environment_invalid")
        lines.append("Environment=" + _systemd_quote(key + "=" + value))
    return "\n".join(lines) + "\n"


def status(
    *,
    service_manager: str = "unknown",
    home: str | Path | None = None,
    proc_root: str | Path = "/proc",
    runner: Callable[..., Any] = subprocess.run,
    vulkan_snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Provide actual process settings, hardware evidence, and a safe proposal."""
    root = _home_path(home)
    path = _dropin_path(root)
    _reject_symlink_components(path, root)
    process = read_server_environment(proc_root)
    vulkan = vulkan_snapshot if isinstance(vulkan_snapshot, dict) else detect_vulkan(runner=runner)
    current = process.get("environment") if isinstance(process.get("environment"), dict) else {}
    recommended = recommend_environment(vulkan, current)
    try:
        existing = path.read_text(encoding="utf-8") if path.is_file() and not path.is_symlink() else ""
    except OSError:
        existing = ""
    managed = existing.startswith(DROPIN_MARKER)
    return {
        "profile_id": PROFILE_ID,
        "service_manager": service_manager,
        "apply_supported": service_manager == "user",
        "manual_admin_required": service_manager == "system",
        "process": {
            "running": bool(process.get("running")),
            "readable": bool(process.get("readable")),
            "pid": process.get("pid"),
            "environment": current,
        },
        "vulkan": vulkan,
        "recommended_environment": recommended,
        "active_environment": {
            key: current.get(key, "default") for key in sorted(PROCESS_ENV_KEYS)
        },
        "managed_dropin_present": managed,
        "managed_dropin_conflict": bool(existing and not managed),
        "managed_dropin_path": str(path),
        "context_policy": "Per-request num_ctx is selected by IAlocal; OLLAMA_CONTEXT_LENGTH is intentionally not overridden.",
        "notes": [
            "OLLAMA_KV_CACHE_TYPE is global to the Ollama server, not per model.",
            "Q8_0 KV cache is paired with Flash Attention and trades a small amount of cache precision for lower memory use.",
            "Parallel generation and simultaneously resident models are limited to one to protect 8 GiB VRAM and 16 GiB host RAM.",
            "No Vulkan device index is hard-coded; Ollama chooses the detected device.",
        ],
    }


def _systemctl(
    arguments: list[str],
    *,
    runner: Callable[..., Any] = subprocess.run,
    timeout: float = 30.0,
) -> Any:
    return _run(["systemctl", "--user", *arguments], runner=runner, timeout=timeout)


def apply_user_profile(
    *,
    home: str | Path | None = None,
    proc_root: str | Path = "/proc",
    runner: Callable[..., Any] = subprocess.run,
    vulkan_snapshot: dict[str, Any] | None = None,
    profile_options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Install the marked user-service drop-in and restart only that unit."""
    root = _home_path(home)
    path = _dropin_path(root)
    _reject_symlink_components(path, root)
    show = _systemctl(
        ["show", "ollama.service", "--property=LoadState", "--property=ActiveState"],
        runner=runner,
    )
    if show is None or getattr(show, "returncode", 1) != 0:
        raise RuntimeError("ollama_user_service_unavailable")
    output = str(getattr(show, "stdout", "") or "")
    if "LoadState=not-found" in output or "LoadState=" not in output:
        raise RuntimeError("ollama_user_service_unavailable")
    active = "ActiveState=active" in output

    previous: str | None = None
    if path.exists():
        if path.is_symlink() or not path.is_file():
            raise RuntimeError("ollama_profile_path_unsafe")
        previous = path.read_text(encoding="utf-8")
        if not previous.startswith(DROPIN_MARKER):
            raise RuntimeError("ollama_profile_dropin_conflict")

    process = read_server_environment(proc_root)
    if process.get("running") is True and not active:
        raise RuntimeError("ollama_external_process_active")
    current = process.get("environment") if isinstance(process.get("environment"), dict) else {}
    vulkan = vulkan_snapshot if isinstance(vulkan_snapshot, dict) else detect_vulkan(runner=runner)
    options = validate_profile_options(profile_options)
    environment = recommend_environment(vulkan, current, options)
    rendered = render_dropin(environment)
    _atomic_write(path, rendered, root)

    reload_result = _systemctl(["daemon-reload"], runner=runner)
    if reload_result is None or getattr(reload_result, "returncode", 1) != 0:
        _restore_previous(path, previous, root)
        _systemctl(["daemon-reload"], runner=runner)
        raise RuntimeError("ollama_profile_daemon_reload_failed")

    restarted = False
    if active:
        restart_result = _systemctl(["restart", "ollama.service"], runner=runner, timeout=45.0)
        if restart_result is None or getattr(restart_result, "returncode", 1) != 0:
            _restore_previous(path, previous, root)
            _systemctl(["daemon-reload"], runner=runner)
            _systemctl(["restart", "ollama.service"], runner=runner, timeout=45.0)
            raise RuntimeError("ollama_profile_restart_failed")
        restarted = True
    return {
        "applied": True,
        "restarted": restarted,
        "restart_required": not restarted,
        "profile_id": PROFILE_ID,
        "options": options,
        "environment": environment,
        "verification": "pending_restart" if not restarted else "restart_requested_process_verification_pending",
        "status": status(
            service_manager="user", home=root, proc_root=proc_root,
            runner=runner, vulkan_snapshot=vulkan,
        ),
    }


def _restore_previous(path: Path, previous: str | None, home: Path) -> None:
    _reject_symlink_components(path, home)
    if previous is None:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
    else:
        _atomic_write(path, previous, home)


def restore_user_profile(
    *,
    home: str | Path | None = None,
    runner: Callable[..., Any] = subprocess.run,
) -> dict[str, Any]:
    """Remove only this module's own drop-in and restart the user unit if active."""
    root = _home_path(home)
    path = _dropin_path(root)
    _reject_symlink_components(path, root)
    if not path.exists():
        return {"restored": True, "removed": False, "restarted": False}
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("ollama_profile_path_unsafe")
    existing = path.read_text(encoding="utf-8")
    if not existing.startswith(DROPIN_MARKER):
        raise RuntimeError("ollama_profile_dropin_conflict")
    show = _systemctl(
        ["show", "ollama.service", "--property=LoadState", "--property=ActiveState"],
        runner=runner,
    )
    if show is None or getattr(show, "returncode", 1) != 0:
        raise RuntimeError("ollama_user_service_unavailable")
    output = str(getattr(show, "stdout", "") or "")
    active = "ActiveState=active" in output
    process = read_server_environment()
    if process.get("running") is True and not active:
        raise RuntimeError("ollama_external_process_active")
    path.unlink()
    reload_result = _systemctl(["daemon-reload"], runner=runner)
    if reload_result is None or getattr(reload_result, "returncode", 1) != 0:
        _atomic_write(path, existing, root)
        _systemctl(["daemon-reload"], runner=runner)
        raise RuntimeError("ollama_profile_daemon_reload_failed")
    restarted = False
    if active:
        result = _systemctl(["restart", "ollama.service"], runner=runner, timeout=45.0)
        if result is None or getattr(result, "returncode", 1) != 0:
            _atomic_write(path, existing, root)
            _systemctl(["daemon-reload"], runner=runner)
            _systemctl(["restart", "ollama.service"], runner=runner, timeout=45.0)
            raise RuntimeError("ollama_profile_restart_failed")
        restarted = True
    return {"restored": True, "removed": True, "restarted": restarted}
