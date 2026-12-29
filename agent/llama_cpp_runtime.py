"""Pinned, resource-bounded llama.cpp build and local GGUF runtime manager.

The manager builds only llama-cli and llama-server from a pinned upstream
commit. Build and inference are explicit actions; the server binds to loopback,
has no autostart target, and accepts only local GGUF paths that pass capacity
preflight. Host packages are never installed and sudo is never invoked.
"""
from __future__ import annotations

import ctypes.util
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import gguf_inspector
import model_runtime_lifecycle
import chat_context_budget
import adaptive_memory_controller

UPSTREAM_REPOSITORY = "https://github.com/ggml-org/llama.cpp.git"
UPSTREAM_TAG = "b13792"
UPSTREAM_COMMIT = "4ce0974e706b419540b3b3e94d08210963761654"
LEGACY_UPSTREAM_COMMITS = frozenset({
    "1579b02545274244eb159d204218d8dfab37baf0",
    "2ed8d0971bdc7b488dd58d21fd6ce1a0dc2b5737",
})
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8085
UNIT_NAME = "ialocal-llama-cpp.service"
BUILD_UNIT_NAME = "ialocal-llama-cpp-build.service"
UNIT_MARKER = "# Managed by IAlocal llama.cpp Runtime. Do not edit directly."
BUILD_UNIT_MARKER = "# Managed by IAlocal llama.cpp Builder. Do not edit directly."
BUILD_PARALLELISM = 1
BUILD_STATUS_VALUES = {"queued", "building", "built", "failed", "not_built"}
QWEN3NEXT_PATCH_VERSION = "qwen3next-expert-demand-paging-v4-cpu-dio-staging-b13792"
BUILD_MEMORY_HIGH = "3G"
BUILD_MEMORY_MAX = "4G"
RUNTIME_MEMORY_HIGH = "5G"
RUNTIME_MEMORY_MAX = "6G"
RUNTIME_MEMORY_MAX_BYTES = 6 * 1024 * 1024 * 1024
RUNTIME_MEMORY_HIGH_BYTES = 5 * 1024 * 1024 * 1024
SMOKE_TEST_DEFAULT_TIMEOUT_SECONDS = 90.0
QWEN3NEXT_SMOKE_TEST_TIMEOUT_SECONDS = 360.0
SYSTEM_MEMORY_RESERVE_BYTES = adaptive_memory_controller.DEFAULT_SYSTEM_RESERVE_BYTES
KV_CACHE_RAM_SHARE = adaptive_memory_controller.TARGET_KV_RAM_SHARE
KV_CACHE_RAM_BUDGET_UNIT_BYTES = adaptive_memory_controller.BUDGET_ALIGNMENT_BYTES
RUNTIME_HOST_OVERHEAD_BYTES = 512 * 1024 * 1024
MOE_CACHE_MIN_MIB = 64
MOE_CACHE_MAX_MIB = 4096
MOE_CACHE_HOST_MIN_MIB = 64
MOE_CACHE_HOST_MAX_MIB = 2048
MOE_CACHE_VRAM_GUARD_BYTES = 256 * 1024 * 1024
SPECULATIVE_MOD_N_MATCH = 24
SPECULATIVE_MOD_N_MIN = 48
SPECULATIVE_MOD_N_MAX = 64
SPECULATIVE_NGRAM_MEMORY_RESERVE_BYTES = 32 * 1024 * 1024
_CHAT_SLOT = threading.BoundedSemaphore(value=1)
_CHAT_ADMISSION = threading.BoundedSemaphore(value=3)  # one active request plus two queued
_CHAT_QUEUE_WAIT_SECONDS = 180.0
SOFTWARE_VULKAN_RE = re.compile(r"llvmpipe|lavapipe|swiftshader|software(?:\s+rasterizer)?", re.I)
RADV_NOGTTSPILL_MIN_MESA = (25, 2)


def _systemd_quote(value: str) -> str:
    if not isinstance(value, str) or not value or any(ord(char) < 32 for char in value):
        raise ValueError("llama_invalid_service_argument")
    return '"' + value.replace("%", "%%").replace("\\", "\\\\").replace('"', '\\"') + '"'


def _systemd_path(value: str) -> str:
    if (
        not isinstance(value, str) or not value or not os.path.isabs(value)
        or any(part == ".." for part in Path(value).parts)
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        raise ValueError("llama_invalid_service_path")
    return value.replace("%", "%%")


def _reject_symlink_components(path: Path, reason: str) -> None:
    candidate = Path(os.path.abspath(path))
    current = Path(candidate.anchor)
    for part in candidate.parts[1:]:
        current = current / part
        if current.is_symlink():
            raise RuntimeError(reason)


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    _reject_symlink_components(path.parent, "llama_state_path_unsafe")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.parent.is_symlink() or path.is_symlink():
        raise RuntimeError("llama_state_path_unsafe")
    fd, temporary = tempfile.mkstemp(prefix=".llama-state-", dir=str(path.parent), text=True)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    except BaseException:
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _validate_speculative_mode(value: Any) -> str:
    """Accept only explicitly supported speculative modes."""
    if value is None or value == "" or value is False:
        return "off"
    if value in {"off", "none"}:
        return "off"
    if value == "ngram-mod":
        return "ngram-mod"
    raise ValueError("llama_invalid_speculative_mode")


def _apply_speculative_capacity_reserve(
    capacity: dict[str, Any], mode: str
) -> dict[str, Any]:
    """Reserve bounded host memory for N-gram state before approving a profile."""
    selected = _validate_speculative_mode(mode)
    result = dict(capacity)
    reserve = SPECULATIVE_NGRAM_MEMORY_RESERVE_BYTES if selected == "ngram-mod" else 0
    memory_max = int(result.get("runtime_memory_max_bytes") or 0)
    memory_high = int(result.get("runtime_memory_high_bytes") or 0)
    if reserve:
        if memory_max <= 0:
            raise RuntimeError("llama_memory_capacity_unavailable")
        minimum = 1536 * 1024 * 1024
        if memory_max - reserve < minimum:
            raise RuntimeError("llama_memory_budget_below_safe_minimum")
        memory_max -= reserve
        memory_high = min(memory_high, memory_max) if memory_high else memory_max * 85 // 100
        result["runtime_memory_max_bytes"] = memory_max
        result["runtime_memory_high_bytes"] = memory_high
        result["memory_reserve_bytes"] = int(result.get("memory_reserve_bytes") or 0) + reserve
    result["speculative_mode"] = selected
    result["speculative_memory_reserve_bytes"] = reserve
    result["speculative_settings"] = (
        {
            "type": "ngram-mod",
            "n_match": SPECULATIVE_MOD_N_MATCH,
            "n_min": SPECULATIVE_MOD_N_MIN,
            "n_max": SPECULATIVE_MOD_N_MAX,
        } if selected == "ngram-mod" else {"type": "none"}
    )
    return result


class LlamaCppRuntimeManager:
    def __init__(
        self,
        ai_root: str | Path | None = None,
        environ: dict[str, str] | None = None,
        base_url: str | None = None,
    ):
        self.environ = dict(os.environ if environ is None else environ)
        self.home = Path(self.environ.get("HOME") or str(Path.home())).expanduser().resolve()
        configured = ai_root or self.environ.get("IALOCAL_AI_ROOT")
        self.ai_root = Path(configured).expanduser() if configured else (
            self.home / ".local" / "share" / "ialocal" / "AI"
        )
        self.ai_root = Path(os.path.abspath(self.ai_root))
        config_home = Path(self.environ.get("XDG_CONFIG_HOME") or self.home / ".config").expanduser()
        configured_service_dir = self.environ.get("IALOCAL_SYSTEMD_USER_DIR")
        self.service_dir = Path(configured_service_dir).expanduser() if configured_service_dir else (
            config_home / "systemd" / "user"
        )
        self.unit_path = self.service_dir / UNIT_NAME
        self.build_unit_path = self.service_dir / BUILD_UNIT_NAME
        self.executor_root = self.ai_root / "Executors" / "llama.cpp"
        self.source_dir = self.executor_root / "source"
        self.build_dir = self.executor_root / "build"
        self.server_binary = self.build_dir / "bin" / "llama-server"
        self.cli_binary = self.build_dir / "bin" / "llama-cli"
        self.marker_path = self.executor_root / ".ialocal-llama-cpp"
        self.state_path = self.ai_root / "Agents" / "ialocal-agent" / "state" / "llama-cpp-runtime.json"
        self.log_path = self.ai_root / "Logs" / "llama-cpp-build.log"
        self.base_url = base_url or f"http://{SERVER_HOST}:{SERVER_PORT}"
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _systemctl(self, *arguments: str, timeout: float = 8.0) -> subprocess.CompletedProcess[str]:
        executable = shutil.which("systemctl", path=self.environ.get("PATH"))
        if not executable:
            raise RuntimeError("systemd_user_unavailable")
        try:
            return subprocess.run(
                [executable, "--user", *arguments],
                capture_output=True, text=True, timeout=timeout, check=False,
                env=self.environ,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise RuntimeError("systemd_user_unavailable") from None

    def _systemd_available(self) -> bool:
        try:
            return self._systemctl("show-environment", timeout=3.0).returncode == 0
        except RuntimeError:
            return False

    def _unit_owned(self, path: Path, marker: str) -> bool:
        if path.is_symlink() or not path.is_file():
            return False
        try:
            with path.open("r", encoding="utf-8") as handle:
                return handle.readline().strip() == marker
        except (OSError, UnicodeDecodeError):
            return False

    def _unit_conflict(self, path: Path, marker: str) -> bool:
        return path.is_symlink() or (path.exists() and not self._unit_owned(path, marker))

    def _validate_service_dir(self) -> None:
        try:
            relative = Path(os.path.abspath(self.service_dir)).relative_to(self.home)
        except ValueError:
            raise RuntimeError("llama_systemd_user_dir_invalid") from None
        current = self.home
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise RuntimeError("llama_systemd_user_dir_symlink")
        current.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(current, 0o700)

    def _check_command(
        self, name: str, args: list[str], timeout: float = 5.0, max_output: int = 4096,
        *, cwd: str | Path | None = None,
    ) -> tuple[bool, str]:
        executable = shutil.which(name, path=self.environ.get("PATH"))
        if not executable:
            return False, ""
        try:
            result = subprocess.run(
                [executable, *args], capture_output=True, text=True, timeout=timeout,
                check=False, env=self.environ, cwd=str(cwd) if cwd is not None else None,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False, ""
        output = "\n".join(part for part in (result.stdout, result.stderr) if part).strip()
        return result.returncode == 0, output[:max_output]

    def _cmake_probe_directory(self) -> Path:
        """Return a private writable cwd for CMake's find-package probe."""
        probe = self.state_path.parent / "cmake-probe"
        _reject_symlink_components(probe, "llama_cmake_probe_path_unsafe")
        probe.mkdir(parents=True, exist_ok=True, mode=0o700)
        if probe.is_symlink() or not probe.is_dir():
            raise RuntimeError("llama_cmake_probe_path_unsafe")
        os.chmod(probe, 0o700)
        return probe

    def _vulkan_snapshot(self) -> dict[str, Any]:
        header = any(
            (Path(prefix) / "vulkan" / "vulkan.h").is_file()
            for prefix in ("/usr/include", "/usr/local/include")
        )
        loader = bool(ctypes.util.find_library("vulkan"))
        glslc_ok, _ = self._check_command("glslc", ["--version"])
        info_ok, summary = self._check_command(
            "vulkaninfo", ["--summary"], timeout=8.0, max_output=64 * 1024
        )
        # The pinned ggml-vulkan CMake target calls find_package(SPIRV-Headers CONFIG REQUIRED).
        # A Vulkan loader without this CMake package is not a buildable Vulkan toolchain.
        try:
            cmake_probe_dir = self._cmake_probe_directory()
            spirv_headers_ok, _ = self._check_command(
                "cmake",
                ["--find-package", "-DNAME=SPIRV-Headers", "-DCOMPILER_ID=GNU", "-DLANGUAGE=CXX", "-DMODE=EXIST"],
                timeout=8.0,
                cwd=cmake_probe_dir,
            )
        except (OSError, RuntimeError):
            # The Agent runs with a read-only home; never let CMake's probe cwd
            # default to WorkingDirectory=/home/<user>. If the private state
            # probe cannot be prepared, report Vulkan as unavailable safely.
            spirv_headers_ok = False
        lines = summary.splitlines()
        devices = [
            line.split("=", 1)[1].strip()[:240]
            for line in lines
            if line.strip().startswith("deviceName") and "=" in line
            and not SOFTWARE_VULKAN_RE.search(line.split("=", 1)[1])
        ]
        driver_name = next(
            (line.split("=", 1)[1].strip()[:120] for line in lines
             if line.strip().startswith("driverName") and "=" in line),
            "",
        )
        driver_info = next(
            (line.split("=", 1)[1].strip()[:240] for line in lines
             if line.strip().startswith("driverInfo") and "=" in line),
            "",
        )
        driver_id = next(
            (line.split("=", 1)[1].strip()[:120] for line in lines
             if line.strip().startswith("driverID") and "=" in line),
            "",
        )
        mesa_match = re.search(r"\bMesa\s+(\d+)\.(\d+)", driver_info, re.I)
        mesa_version = (
            (int(mesa_match.group(1)), int(mesa_match.group(2)))
            if mesa_match else None
        )
        is_radv = (
            "radv" in driver_name.casefold()
            or "mesa_radv" in driver_id.casefold()
            or any("radv" in device.casefold() for device in devices)
        )
        nogttspill_supported = bool(
            is_radv and mesa_version is not None and mesa_version >= RADV_NOGTTSPILL_MIN_MESA
        )
        return {
            "ready": bool(header and loader and glslc_ok and info_ok and spirv_headers_ok and devices),
            "headers": header,
            "loader": loader,
            "glslc": glslc_ok,
            "vulkaninfo": info_ok,
            "spirv_headers": spirv_headers_ok,
            "devices": devices[:8],
            "driver_name": driver_name,
            "driver_info": driver_info,
            "driver_id": driver_id,
            "mesa_version": ".".join(str(part) for part in mesa_version) if mesa_version else "",
            "radv": is_radv,
            "radv_nogttspill_supported": nogttspill_supported,
        }

    def build_prerequisites(self) -> dict[str, Any]:
        checks: list[dict[str, Any]] = []
        cmake_version = (0, 0)
        for name, args in (
            ("git", ["--version"]),
            ("cmake", ["--version"]),
            ("cc", ["--version"]),
            ("c++", ["--version"]),
        ):
            ok, detail = self._check_command(name, args)
            if name == "cmake" and ok:
                match = re.search(r"cmake version ([0-9]+)\.([0-9]+)", detail)
                if match:
                    cmake_version = (int(match.group(1)), int(match.group(2)))
                if cmake_version < (3, 14):
                    ok = False
            checks.append({"name": name, "ok": ok, "detail": detail[:240]})
        has_ninja = bool(shutil.which("ninja", path=self.environ.get("PATH")))
        build_tool = "ninja" if has_ninja else "make"
        generator = "Ninja" if has_ninja else "Unix Makefiles"
        tool_ok, tool_detail = self._check_command(build_tool, ["--version"])
        checks.append({"name": build_tool, "ok": tool_ok, "detail": tool_detail[:240]})
        vulkan = self._vulkan_snapshot()
        vulkan_checks = {
            "headers": bool(vulkan["headers"]),
            "loader": bool(vulkan["loader"]),
            "glslc": bool(vulkan["glslc"]),
            "vulkaninfo": bool(vulkan["vulkaninfo"]),
            "spirv-headers": bool(vulkan["spirv_headers"]),
            "cmake-3.19": cmake_version >= (3, 19),
        }
        for name, ok in vulkan_checks.items():
            checks.append({"name": "vulkan-" + name, "ok": ok, "detail": name})
        checks.append({
            "name": "vulkan-gpu", "ok": bool(vulkan["devices"]),
            "detail": ", ".join(vulkan["devices"][:3]) or "GPU física não detectada",
        })
        base_ready = all(item["ok"] for item in checks if not item["name"].startswith("vulkan-"))
        backend = "vulkan" if vulkan["ready"] and vulkan_checks["cmake-3.19"] else "cpu"
        missing = [item["name"] for item in checks if not item["ok"]]
        return {
            "ready": base_ready,
            "backend": backend,
            "vulkan_ready": backend == "vulkan",
            "vulkan_devices": vulkan["devices"],
            "vulkan_driver_name": vulkan.get("driver_name", ""),
            "vulkan_driver_info": vulkan.get("driver_info", ""),
            "vulkan_driver_id": vulkan.get("driver_id", ""),
            "vulkan_mesa_version": vulkan.get("mesa_version", ""),
            "vulkan_radv": bool(vulkan.get("radv")),
            "radv_nogttspill_supported": bool(vulkan.get("radv_nogttspill_supported")),
            "checks": checks,
            "missing": missing,
            "parallelism": BUILD_PARALLELISM,
            "generator": generator,
            "cmake_version": ".".join(str(part) for part in cmake_version),
            "package_hints": {
                "arch": "base-devel git cmake vulkan-headers vulkan-icd-loader shaderc spirv-headers vulkan-tools",
                "debian": "build-essential git cmake libvulkan-dev glslc spirv-headers vulkan-tools",
                "fedora": "gcc-c++ git cmake vulkan-headers vulkan-loader-devel shaderc spirv-headers vulkan-tools",
            },
            "note": "Vulkan requer loader, headers, glslc, SPIRV-Headers, GPU física e CMake >=3.19. Sem isso, o build CPU permanece disponível; dependências não são instaladas automaticamente.",
        }

    @staticmethod
    def _memory_snapshot() -> dict[str, Any]:
        available = total = swap_available = swap_total = 0
        try:
            for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
                if line.startswith("MemAvailable:"):
                    available = int(line.split()[1]) * 1024
                elif line.startswith("MemTotal:"):
                    total = int(line.split()[1]) * 1024
                elif line.startswith("SwapFree:"):
                    swap_available = int(line.split()[1]) * 1024
                elif line.startswith("SwapTotal:"):
                    swap_total = int(line.split()[1]) * 1024
        except (OSError, ValueError, IndexError):
            try:
                page = os.sysconf("SC_PAGE_SIZE")
                available = int(os.sysconf("SC_AVPHYS_PAGES")) * int(page)
                total = int(os.sysconf("SC_PHYS_PAGES")) * int(page)
            except (ValueError, OSError, AttributeError):
                pass
        return {
            "available_bytes": available,
            "total_bytes": total,
            "swap_available_bytes": swap_available,
            "swap_total_bytes": swap_total,
            # This is the Agent cgroup; runtime limits are supplied separately
            # when an executor runs in another systemd unit.
            "agent_cgroup": adaptive_memory_controller.read_cgroup_snapshot(),
        }

    @staticmethod
    def _vram_snapshot() -> dict[str, Any]:
        devices: list[dict[str, Any]] = []
        for total_path in sorted(Path("/sys/class/drm").glob("card*/device/mem_info_vram_total")):
            used_path = total_path.with_name("mem_info_vram_used")
            try:
                total = int(total_path.read_text(encoding="ascii").strip())
                used = int(used_path.read_text(encoding="ascii").strip())
            except (OSError, ValueError):
                continue
            if total > 0 and 0 <= used <= total:
                devices.append({
                    "device": str(total_path.parent.parent.name),
                    "total_bytes": total,
                    "used_bytes": used,
                    "available_bytes": total - used,
                })
        return {
            "available": bool(devices),
            "devices": devices[:8],
            "available_bytes": max((item["available_bytes"] for item in devices), default=0),
        }

    @staticmethod
    def _systemd_memory_value(byte_count: int) -> str:
        if isinstance(byte_count, bool) or not isinstance(byte_count, int) or byte_count < 128 * 1024 * 1024:
            raise ValueError("llama_invalid_memory_budget")
        mib = max(128, (byte_count // (128 * 1024 * 1024)) * 128)
        return f"{mib}M"

    @staticmethod
    def _kv_cache_ram_budget(
        memory_available_bytes: int,
        reserve_bytes: int,
        non_kv_working_set_bytes: int,
        runtime_memory_max_bytes: int,
    ) -> tuple[int, int]:
        """Return the 40% MemAvailable target and its safe host/cgroup-constrained budget."""
        values = (memory_available_bytes, reserve_bytes, non_kv_working_set_bytes, runtime_memory_max_bytes)
        if any(isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in values):
            raise ValueError("llama_invalid_kv_cache_ram_budget_input")
        budget = adaptive_memory_controller.calculate_kv_budget(
            memory_available_bytes=memory_available_bytes,
            reserve_bytes=reserve_bytes,
            non_kv_working_set_bytes=non_kv_working_set_bytes,
            target_share=KV_CACHE_RAM_SHARE,
            runtime_memory_max_bytes=runtime_memory_max_bytes,
        )
        return int(budget["target_bytes"]), int(budget["safe_budget_bytes"])

    def _adaptive_memory_limits(self, available_bytes: int, *, ceiling_bytes: int) -> tuple[str, str, int]:
        budget = min(ceiling_bytes, max(0, available_bytes - SYSTEM_MEMORY_RESERVE_BYTES))
        budget = (budget // (128 * 1024 * 1024)) * (128 * 1024 * 1024)
        if budget < 1536 * 1024 * 1024:
            raise RuntimeError("llama_memory_budget_below_safe_minimum")
        high = max(1024 * 1024 * 1024, (budget * 85 // 100) // (128 * 1024 * 1024) * (128 * 1024 * 1024))
        return self._systemd_memory_value(high), self._systemd_memory_value(budget), budget

    @staticmethod
    def model_id_for(model_root: str | Path, relative_path: str) -> str:
        root_identity = hashlib.sha256(str(Path(model_root).resolve()).encode("utf-8")).hexdigest()[:16]
        return "llama.cpp:" + root_identity + ":" + relative_path

    def _read_state(self) -> dict[str, Any]:
        if self.state_path.is_symlink():
            raise RuntimeError("llama_state_path_unsafe")
        try:
            value = json.loads(self.state_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, UnicodeError, json.JSONDecodeError):
            return {"status": "state_unreadable", "error": "llama_state_unreadable"}
        return value if isinstance(value, dict) else {}

    def _write_state(self, status: str, **values: Any) -> None:
        state = self._read_state()
        # Failure details describe one specific attempt. Never carry them into a
        # later queued/building/built state, or into a different failure.
        if status != "failed":
            state.pop("error", None)
            state.pop("diagnostic", None)
        else:
            if "error" not in values:
                state.pop("error", None)
            if "diagnostic" not in values:
                state.pop("diagnostic", None)
        state.update(values)
        state.update({
            "status": status,
            "upstream_tag": UPSTREAM_TAG,
            "upstream_commit": UPSTREAM_COMMIT,
            "updated_at": int(time.time()),
        })
        if status in BUILD_STATUS_VALUES:
            state["build_status"] = status
        _atomic_json(self.state_path, state)

    def _systemd_state(self, unit_name: str) -> str:
        try:
            result = self._systemctl("show", unit_name, "--property=ActiveState", "--value")
        except RuntimeError:
            return "unavailable"
        return (result.stdout or "").strip() if result.returncode == 0 else "inactive"

    def _resident_unit_is_enabled(self) -> bool:
        if not self._unit_owned(self.unit_path, UNIT_MARKER):
            return False
        try:
            result = self._systemctl("is-enabled", UNIT_NAME, timeout=5.0)
        except RuntimeError:
            return False
        return result.returncode == 0 and (result.stdout or "").strip() == "enabled"

    def _disable_resident_unit(self) -> None:
        if not self._unit_owned(self.unit_path, UNIT_MARKER) or not self._resident_unit_is_enabled():
            return
        result = self._systemctl("disable", UNIT_NAME, timeout=10.0)
        if result.returncode != 0:
            detail = " ".join(part for part in (result.stderr, result.stdout) if part).strip()
            raise RuntimeError("llama_residency_disable_failed:" + detail[:120])

    def _enable_resident_unit(self) -> tuple[bool, str]:
        if not self._unit_owned(self.unit_path, UNIT_MARKER):
            return False, "llama_service_unit_not_managed"
        if self._systemd_state(UNIT_NAME) not in {"active", "activating"} or not self._server_health():
            return False, "llama_runtime_not_healthy_for_residency"
        try:
            content = self.unit_path.read_text(encoding="utf-8")
        except OSError:
            return False, "llama_resident_unit_unreadable"
        if "[Install]" not in content or "WantedBy=default.target" not in content:
            return False, "llama_resident_unit_missing_install_target"
        enabled = self._systemctl("enable", UNIT_NAME, timeout=10.0)
        if enabled.returncode != 0:
            detail = " ".join(part for part in (enabled.stderr, enabled.stdout) if part).strip()
            return False, "llama_residency_enable_failed:" + detail[:120]
        if not self._resident_unit_is_enabled():
            return False, "llama_residency_enable_not_persisted"
        return True, ""

    def enable_residency(self) -> dict[str, Any]:
        """Enable user-session startup only after smoke test and warm-up passed."""
        state = self._read_state()
        smoke = state.get("last_smoke_test") if isinstance(state.get("last_smoke_test"), dict) else {}
        warmup = state.get("last_warmup") if isinstance(state.get("last_warmup"), dict) else {}
        if state.get("resident_mode") is not True:
            return {"resident_enabled": False, "error": "llama_resident_mode_not_requested"}
        if smoke.get("status") != "passed" or warmup.get("status") != "passed":
            return {"resident_enabled": False, "error": "llama_residency_quality_gates_not_passed"}
        if self._resident_unit_is_enabled():
            enabled, error = True, ""
        else:
            enabled, error = self._enable_resident_unit()
        state["resident_enabled"] = enabled
        state["autostart"] = enabled
        state["resident_enable_error"] = error
        state["resident_enabled_at"] = int(time.time()) if enabled else 0
        _atomic_json(self.state_path, state)
        return {
            "resident_enabled": enabled,
            "resident_ready": bool(enabled and self._server_health()),
            "error": error,
        }

    def _http_json(self, method: str, path: str, payload: dict[str, Any] | None = None, timeout: float = 4.0) -> dict[str, Any] | None:
        data = json.dumps(payload or {}).encode("utf-8") if method == "POST" else None
        request = urllib.request.Request(
            self.base_url + path, data=data, method=method,
            headers={"Content-Type": "application/json"} if data is not None else {},
        )
        try:
            with self._opener.open(request, timeout=timeout) as response:
                value = json.loads(response.read(1024 * 1024).decode("utf-8"))
            return value if isinstance(value, dict) else None
        except (OSError, urllib.error.URLError, urllib.error.HTTPError, TimeoutError, UnicodeError, json.JSONDecodeError):
            return None

    def _server_health(self) -> bool:
        return self._http_json("GET", "/health", timeout=2.0) is not None

    def _marker_matches_current_revision(self) -> bool:
        try:
            return self._read_executor_marker() == UPSTREAM_COMMIT
        except RuntimeError:
            return False

    def status(self) -> dict[str, Any]:
        prerequisites = self.build_prerequisites()
        state = self._read_state()
        systemd = self._systemd_available()
        unit_owned = self._unit_owned(self.unit_path, UNIT_MARKER)
        build_unit_owned = self._unit_owned(self.build_unit_path, BUILD_UNIT_MARKER)
        unit_conflict = self._unit_conflict(self.unit_path, UNIT_MARKER)
        build_unit_conflict = self._unit_conflict(self.build_unit_path, BUILD_UNIT_MARKER)
        service_active = bool(systemd and unit_owned and self._systemd_state(UNIT_NAME) in {"activating", "active", "reloading"})
        server_healthy = self._server_health()
        managed_available = bool(
            server_healthy and service_active and unit_owned
            and self._marker_matches_current_revision()
        )
        binaries_ready = all(
            path.is_file() and os.access(path, os.X_OK)
            for path in (self.server_binary, self.cli_binary)
        )
        try:
            binary_upstream_commit = self._read_executor_marker()
        except RuntimeError:
            binary_upstream_commit = ""
        pinned_revision_ready = bool(
            binaries_ready and binary_upstream_commit == UPSTREAM_COMMIT
        )
        # Build and runtime previously shared "status". Older state files may
        # therefore say "starting" while carrying a stale build failure. Keep a
        # dedicated build_status going forward and infer "built" for legacy
        # states when both validated executables are present.
        recorded_build_status = state.get("build_status")
        if recorded_build_status not in BUILD_STATUS_VALUES:
            legacy_status = state.get("status")
            if legacy_status in BUILD_STATUS_VALUES:
                recorded_build_status = legacy_status
            elif binaries_ready:
                recorded_build_status = "built"
            else:
                recorded_build_status = "not_built"
        build_active = recorded_build_status in {"queued", "building"}
        if systemd and build_unit_owned:
            build_active = build_active or self._systemd_state(BUILD_UNIT_NAME) in {"activating", "active", "reloading"}
        failure_is_current = recorded_build_status == "failed" and not build_active
        build_error = str(state.get("error") or "") if failure_is_current else ""
        build_diagnostic = str(state.get("diagnostic") or "") if failure_is_current else ""
        if server_healthy:
            runtime_state = "running" if service_active else "running_external"
        elif service_active:
            runtime_state = "starting"
        elif build_active:
            runtime_state = "building"
        elif binaries_ready:
            runtime_state = "stopped"
        else:
            runtime_state = state.get("status") if state.get("status") in {"failed", "built", "not_built"} else "not_built"
        reason = ""
        if unit_conflict:
            reason = "llama_service_unit_conflict"
        elif server_healthy and service_active and unit_owned and not pinned_revision_ready:
            reason = "llama_runtime_revision_mismatch"
        elif server_healthy and not managed_available:
            reason = "llama_external_server_not_managed"
        elif build_unit_conflict:
            reason = "llama_build_unit_conflict"
        elif build_active:
            # An active systemd build supersedes any failure left by an older attempt.
            reason = ""
        elif not prerequisites["ready"]:
            reason = "llama_build_prerequisites_missing"
        elif not systemd:
            reason = "systemd_user_unavailable"
        elif not binaries_ready:
            reason = build_error or "llama_not_built"
        elif not pinned_revision_ready:
            reason = "llama_runtime_revision_mismatch"
        last_smoke_test = state.get("last_smoke_test") if isinstance(state.get("last_smoke_test"), dict) else {}
        last_warmup = state.get("last_warmup") if isinstance(state.get("last_warmup"), dict) else {}
        resident_enabled = bool(systemd and unit_owned and self._resident_unit_is_enabled())
        inference_validated = bool(last_smoke_test.get("status") == "passed")
        resident_ready = bool(
            managed_available and inference_validated
            and (not state.get("resident_mode") or (last_warmup.get("status") == "passed" and resident_enabled))
        )
        build_log_tail = ""
        try:
            if self.log_path.is_file() and not self.log_path.is_symlink():
                with self.log_path.open("rb") as handle:
                    handle.seek(max(0, self.log_path.stat().st_size - 8192))
                    build_log_tail = handle.read(8192).decode("utf-8", errors="replace")
        except OSError:
            build_log_tail = ""
        capacity_preflight = state.get("capacity_preflight") if isinstance(state.get("capacity_preflight"), dict) else {}
        kv_cache_ram = {
            "location": str(capacity_preflight.get("kv_cache_ram_placement") or "system_ram"),
            "gpu_offload": False,
            "budget_share": float(capacity_preflight.get("kv_cache_ram_share") or KV_CACHE_RAM_SHARE),
            "target_bytes": int(capacity_preflight.get("kv_cache_ram_target_bytes") or 0),
            "budget_bytes": int(capacity_preflight.get("kv_cache_ram_budget_bytes") or 0),
            "estimated_bytes": int(capacity_preflight.get("system_ram_kv_estimate_bytes") or 0),
            "pressure": bool(capacity_preflight.get("kv_cache_ram_pressure")),
            "preallocated": bool(capacity_preflight.get("kv_cache_ram_preallocated")),
        } if capacity_preflight else {
            "location": "system_ram",
            "gpu_offload": False,
            "budget_share": KV_CACHE_RAM_SHARE,
            "target_bytes": 0,
            "budget_bytes": 0,
            "estimated_bytes": 0,
            "pressure": None,
            "preallocated": False,
        }
        capability_report = {
            "schema_version": 1,
            "platform_id": sys.platform,
            "adapter_id": "llama.cpp",
            "adapter_version": UPSTREAM_TAG,
            "verified_at": int(time.time()),
            "transport_mode": "local_loopback_http",
            "trust_level": "same_user_systemd_unit",
            "streaming": "implemented_unverified" if pinned_revision_ready else "unknown",
            "structured_tool_calls": "unknown",
            "structured_output": "unknown",
            "cancellation": "unsupported",
            "context_window": state.get("context_size"),
            "context_window_source": "gguf_header_and_runtime_configuration" if state.get("context_size") else "unknown",
            "usage_telemetry": "reported_when_server_supplies_usage",
            "local_engine_controls": {
                "kv_cache": "host_ram_dynamic_budget_40_percent",
                "batching": "one_active_request_two_waiting_slots",
                "gpu_offload_layers": state.get("gpu_layers", 0),
                "speculative_mode": state.get("speculative_mode", "off"),
                "speculative_settings": capacity_preflight.get("speculative_settings", {"type": "none"}),
                "kv_cache_type": capacity_preflight.get("kv_cache_type", "f16"),
                "flash_attention": capacity_preflight.get("flash_attention", "auto"),
                "moe_gpu_cache_mib": state.get("moe_cache_mib", 0),
                "moe_cache_cpu_share": state.get("moe_cache_cpu_share", 0.0),
                "moe_cache_host_mib": state.get("moe_cache_host_mib", 0),
                "model_loading": "explicit_user_action",
                "automatic_unload": "on_chat_model_switch",
            },
            "limitations": [
                "tool calling and structured output are not advertised as available",
                "request cancellation is not implemented by this adapter",
                "throughput, TTFT, peak RAM/VRAM and energy require host measurement",
            ],
        }
        return {
            "backend": "llama.cpp",
            "capability_report": capability_report,
            "upstream_tag": UPSTREAM_TAG,
            "upstream_commit": UPSTREAM_COMMIT,
            "server_url": self.base_url,
            "available": managed_available,
            "inference_validated": inference_validated,
            "resident_ready": resident_ready,
            "server_healthy": server_healthy,
            "managed": unit_owned,
            "service_active": service_active,
            "resident_mode": bool(state.get("resident_mode")),
            "resident_enabled": resident_enabled,
            "last_warmup": last_warmup,
            "build_active": build_active,
            "build_status": recorded_build_status,
            "build_error": build_error,
            "build_diagnostic": build_diagnostic,
            "build_log": self.log_path.name if self.log_path.exists() else "",
            "build_log_tail": build_log_tail,
            "binary_ready": binaries_ready,
            "pinned_revision_ready": pinned_revision_ready,
            "binary_upstream_commit": binary_upstream_commit,
            "server_binary": str(self.server_binary) if binaries_ready else "",
            "cli_binary": str(self.cli_binary) if binaries_ready else "",
            "build_backend": state.get("build_backend", prerequisites["backend"]),
            "build_generator": state.get("build_generator", prerequisites.get("generator", "")),
            "build_patch_version": state.get("build_patch_version", ""),
            "build_patch_sha256": state.get("build_patch_sha256", ""),
            "qwen3next_patch_ready": state.get("build_patch_version") == QWEN3NEXT_PATCH_VERSION,
            "vulkan_devices": prerequisites["vulkan_devices"],
            "vulkan_ready": bool(prerequisites.get("vulkan_ready")),
            "vulkan_driver_name": prerequisites.get("vulkan_driver_name", ""),
            "vulkan_driver_info": prerequisites.get("vulkan_driver_info", ""),
            "vulkan_driver_id": prerequisites.get("vulkan_driver_id", ""),
            "vulkan_mesa_version": prerequisites.get("vulkan_mesa_version", ""),
            "vulkan_radv": bool(prerequisites.get("vulkan_radv")),
            "radv_nogttspill_supported": bool(prerequisites.get("radv_nogttspill_supported")),
            "radv_nogttspill_enabled": bool(
                int(capacity_preflight.get("gpu_layers") or 0) > 0
                and "nogttspill" in str(capacity_preflight.get("radv_perftest") or "").split(",")
            ),
            "memory": self._memory_snapshot(),
            "kv_cache_ram": kv_cache_ram,
            "can_build": prerequisites["ready"] and systemd and not build_active and not service_active and not server_healthy and not build_unit_conflict,
            "can_start": binaries_ready and pinned_revision_ready and systemd and not build_active and not service_active and not server_healthy and not unit_conflict,
            "can_switch_model": binaries_ready and pinned_revision_ready and systemd and not build_active and managed_available and not unit_conflict,
            "can_stop": service_active and unit_owned,
            "can_smoke_test": managed_available,
            "missing_dependencies": prerequisites["missing"],
            "prerequisite_checks": prerequisites["checks"],
            "parallelism": BUILD_PARALLELISM,
            "state": runtime_state,
            "reason": reason,
            "last_model": state.get("model_relative_path", ""),
            "last_context_size": state.get("context_size"),
            "last_gpu_layers": state.get("gpu_layers"),
            "last_moe_cache_mib": state.get("moe_cache_mib", 0),
            "last_moe_cache_cpu_share": state.get("moe_cache_cpu_share", 0.0),
            "last_moe_cache_host_mib": state.get("moe_cache_host_mib", 0),
            "last_speculative_mode": state.get("speculative_mode", "off"),
            "last_smoke_test": last_smoke_test,
            "resident_enable_error": str(state.get("resident_enable_error") or ""),
            "capacity_preflight": state.get("capacity_preflight", {}),
            "execution_profile": state.get("execution_profile", ""),
            "version": state.get("version", ""),
        }

    def _read_executor_marker(self) -> str:
        if self.marker_path.is_symlink() or not self.marker_path.is_file():
            raise RuntimeError("llama_executor_marker_unsafe")
        try:
            marker = self.marker_path.read_text(encoding="ascii").strip()
        except (OSError, UnicodeError):
            raise RuntimeError("llama_executor_marker_unsafe") from None
        if marker != UPSTREAM_COMMIT and marker not in LEGACY_UPSTREAM_COMMITS:
            raise RuntimeError("llama_executor_marker_mismatch")
        return marker

    def _write_executor_marker(self) -> None:
        _reject_symlink_components(self.executor_root, "llama_executor_path_unsafe")
        if self.marker_path.is_symlink():
            raise RuntimeError("llama_executor_marker_unsafe")
        fd, temporary = tempfile.mkstemp(
            prefix=".llama-upstream-", dir=str(self.executor_root), text=True
        )
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="ascii") as handle:
                handle.write(UPSTREAM_COMMIT + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.marker_path)
            os.chmod(self.marker_path, 0o600)
        except BaseException:
            try:
                os.close(fd)
            except OSError:
                pass
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise

    def _write_unit_file(self, path: Path, content: str, marker: str) -> None:
        if self._unit_conflict(path, marker):
            raise RuntimeError("llama_service_unit_conflict")
        self._validate_service_dir()
        fd, temporary = tempfile.mkstemp(prefix=".ialocal-llama-", dir=str(path.parent), text=True)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
            os.chmod(path, 0o600)
        except BaseException:
            try:
                os.close(fd)
            except OSError:
                pass
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise

    def start_build(self) -> dict[str, Any]:
        prerequisites = self.build_prerequisites()
        if not prerequisites["ready"]:
            raise RuntimeError("llama_build_prerequisites_missing")
        build_memory_high, build_memory_max, build_memory_budget = self._adaptive_memory_limits(
            self._memory_snapshot()["available_bytes"], ceiling_bytes=4 * 1024 * 1024 * 1024
        )
        if self._server_health() or self._systemd_state(UNIT_NAME) in {"activating", "active", "reloading"}:
            raise RuntimeError("llama_runtime_active")
        if not self._systemd_available():
            raise RuntimeError("systemd_user_unavailable")
        if self._unit_conflict(self.build_unit_path, BUILD_UNIT_MARKER):
            raise RuntimeError("llama_build_unit_conflict")
        build_state = self._read_state().get("status")
        build_systemd_state = self._systemd_state(BUILD_UNIT_NAME)
        if build_state in {"queued", "building"} or build_systemd_state in {"activating", "active", "reloading"}:
            return self.status()
        _reject_symlink_components(self.executor_root, "llama_executor_path_unsafe")
        self.executor_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not self.marker_path.exists():
            if any(self.executor_root.iterdir()):
                raise RuntimeError("llama_executor_directory_not_empty")
            fd = os.open(self.marker_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="ascii") as handle:
                handle.write(UPSTREAM_COMMIT + "\n")
        elif self.marker_path.is_symlink() or not self.marker_path.is_file():
            raise RuntimeError("llama_executor_marker_unsafe")
        else:
            # Accept only the known previous pin; the worker still verifies the
            # remote, checks out the new immutable commit and validates the local patch.
            self._read_executor_marker()
        for path in (self.source_dir, self.build_dir, self.log_path.parent, self.state_path.parent):
            _reject_symlink_components(path, "llama_executor_path_unsafe")
        self.log_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.state_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        script = Path(__file__).resolve()
        arguments = [sys.executable, str(script), "--build-worker"]
        content = "\n".join([
            BUILD_UNIT_MARKER,
            "[Unit]",
            "Description=Build pinned llama.cpp executors for IAlocal",
            "After=default.target",
            "",
            "[Service]",
            "Type=oneshot",
            "TimeoutStartSec=infinity",
            "WorkingDirectory=" + _systemd_path(str(self.executor_root)),
            "ExecStart=" + " ".join(_systemd_quote(value) for value in arguments),
            "Environment=HOME=" + _systemd_quote(str(self.home)),
            "Environment=IALOCAL_AI_ROOT=" + _systemd_quote(str(self.ai_root)),
            "NoNewPrivileges=yes",
            "PrivateTmp=yes",
            "ProtectSystem=full",
            "ProtectKernelTunables=yes",
            "ProtectKernelModules=yes",
            "ProtectHome=read-only",
            "RestrictSUIDSGID=yes",
            "LockPersonality=yes",
            "Nice=10",
            "CPUQuota=200%",
            "MemoryHigh=" + build_memory_high,
            "MemoryMax=" + build_memory_max,
            "TasksMax=96",
            "UMask=0077",
            "StandardOutput=journal",
            "StandardError=journal",
            "SyslogIdentifier=ialocal-llama-cpp-build",
            "ReadWritePaths=" + " ".join(_systemd_quote(str(path)) for path in (
                self.executor_root, self.log_path.parent, self.state_path.parent
            )),
            "",
        ])
        self._write_unit_file(self.build_unit_path, content, BUILD_UNIT_MARKER)
        if self._systemctl("daemon-reload").returncode != 0:
            raise RuntimeError("llama_systemd_reload_failed")
        reset = self._systemctl("reset-failed", BUILD_UNIT_NAME)
        if reset.returncode != 0 and "not loaded" not in (reset.stderr or "").lower():
            raise RuntimeError("llama_build_reset_failed")
        self._write_state(
            "queued", build_backend=prerequisites["backend"],
            build_generator=prerequisites.get("generator", "Unix Makefiles"),
            message="Build enfileirado no systemd do usuário",
        )
        started = self._systemctl("--no-block", "start", BUILD_UNIT_NAME, timeout=8.0)
        if started.returncode != 0:
            detail = " ".join(part for part in (started.stderr, started.stdout) if part).strip()
            self._write_state("failed", error="llama_build_start_failed", diagnostic=detail[:220])
            raise RuntimeError("llama_build_start_failed")
        return self.status()

    @staticmethod
    def _run_build_command(command: list[str], log_path: Path, label: str, env: dict[str, str]) -> None:
        with log_path.open("a", encoding="utf-8") as log:
            log.write("\n\n===== " + label + " =====\n")
            log.write("$ " + " ".join(command) + "\n")
            log.flush()
            result = subprocess.run(
                command, stdout=log, stderr=subprocess.STDOUT,
                check=False, timeout=6 * 60 * 60, env=env,
            )
        if result.returncode != 0:
            raise RuntimeError("llama_build_step_failed:" + re.sub(r"[^a-z0-9_]+", "_", label.lower())[:80])

    def _prepare_qwen3next_source_patch(self) -> dict[str, str]:
        """Apply Qwen3-Next demand paging and safe Direct-I/O staging to the pinned upstream."""
        relative = Path("src") / "models" / "qwen3next.cpp"
        source_path = self.source_dir / relative
        _reject_symlink_components(self.source_dir, "llama_executor_path_unsafe")
        _reject_symlink_components(source_path, "llama_executor_path_unsafe")
        if source_path.is_symlink() or not source_path.is_file():
            raise RuntimeError("llama_qwen3next_source_missing")

        baseline = subprocess.run(
            ["git", "-C", str(self.source_dir), "show", UPSTREAM_COMMIT + ":" + relative.as_posix()],
            capture_output=True, text=True, timeout=8, check=False, env=self.environ,
        )
        if baseline.returncode != 0:
            raise RuntimeError("llama_qwen3next_upstream_source_unavailable")
        original_text = baseline.stdout
        original_block = (
            '        layer.ffn_gate_inp  = create_tensor(tn(LLM_TENSOR_FFN_GATE_INP,  "weight", il), { n_embd, n_expert }, flags);\n'
            '        layer.ffn_down_exps = create_tensor(tn(LLM_TENSOR_FFN_DOWN_EXPS, "weight", il), { n_ff_exp, n_embd, n_expert }, flags);\n'
            '        create_tensor_gate_up_exps(layer, il, n_embd, n_ff_exp, n_expert, flags);'
        )
        patched_block = (
            '        layer.ffn_gate_inp  = create_tensor(tn(LLM_TENSOR_FFN_GATE_INP,  "weight", il), { n_embd, n_expert }, flags);\n'
            '        // Routed experts are selected sparsely per token. Keep their GGUF-backed\n'
            '        // CPU tensors demand-paged instead of prefetching every expert at startup.\n'
            '        const int expert_flags = flags | TENSOR_READ_LAZY;\n'
            '        layer.ffn_down_exps = create_tensor(tn(LLM_TENSOR_FFN_DOWN_EXPS, "weight", il), { n_ff_exp, n_embd, n_expert }, expert_flags);\n'
            '        create_tensor_gate_up_exps(layer, il, n_embd, n_ff_exp, n_expert, expert_flags);'
        )
        if original_text.count(original_block) != 1:
            raise RuntimeError("llama_qwen3next_upstream_patch_anchor_mismatch")
        expected_text = original_text.replace(original_block, patched_block, 1)
        current_text = source_path.read_text(encoding="utf-8")
        if current_text not in {original_text, expected_text}:
            raise RuntimeError("llama_qwen3next_source_patch_state_unknown")

        moe_relative = Path("src") / "llama-moe-cache.cpp"
        moe_source_path = self.source_dir / moe_relative
        _reject_symlink_components(self.source_dir, "llama_executor_path_unsafe")
        _reject_symlink_components(moe_source_path, "llama_executor_path_unsafe")
        if moe_source_path.is_symlink() or not moe_source_path.is_file():
            raise RuntimeError("llama_moe_cache_source_missing")

        moe_baseline = subprocess.run(
            ["git", "-C", str(self.source_dir), "show", UPSTREAM_COMMIT + ":" + moe_relative.as_posix()],
            capture_output=True, text=True, timeout=8, check=False, env=self.environ,
        )
        if moe_baseline.returncode != 0:
            raise RuntimeError("llama_moe_cache_upstream_source_unavailable")
        moe_original = moe_baseline.stdout

        # Direct I/O targets ordinary aligned CPU memory, never a Vulkan-mapped
        # host allocation. The backend-owned pinned slot remains the source of
        # asynchronous uploads, including when the upstream host MoE tier is used.
        moe_replacements = [
            (
                """#elif defined(_WIN32)
#define WIN32_LEAN_AND_MEAN""",
                """#elif defined(_WIN32)
#include <malloc.h>
#define WIN32_LEAN_AND_MEAN""",
            ),
            (
                """    struct slot {
        uint8_t            * data;
        ggml_backend_event_t event; // recorded after the upload from the slot, nullptr if the device has no events
        bool                 busy;
    };""",
                """    struct slot {
        uint8_t            * data;      // backend-owned host staging used for GPU uploads
        uint8_t            * dio_data;  // aligned CPU memory used only as the Direct-I/O destination
        ggml_backend_event_t event;     // recorded after the upload from the slot, nullptr if the device has no events
        bool                 busy;
    };""",
            ),
            (
                """    struct stage {
        ggml_backend_buffer_ptr buf;
        std::vector<slot> slots;
        size_t next = 0; // slot of the next piece
    };""",
                """    struct stage {
        ggml_backend_buffer_ptr buf;
        void * dio_buf = nullptr; // CPU-aligned Direct-I/O ring, separate from backend/Vulkan memory
        std::vector<slot> slots;
        size_t next = 0; // slot of the next piece
    };""",
            ),
            (
                "            stage & st = stages[backend];",
                """            const size_t dio_align = std::max(align_max, sizeof(void *));
            void * dio_base = nullptr;
#ifdef _WIN32
            dio_base = _aligned_malloc(n_slots * slot_size, dio_align);
#else
            if (posix_memalign(&dio_base, dio_align, n_slots * slot_size) != 0) {
                dio_base = nullptr;
            }
#endif
            if (dio_base == nullptr) {
                LLAMA_LOG_WARN("%s: no CPU-aligned Direct-I/O buffer for %s, its experts are read through mmap\\n", __func__, ggml_backend_name(backend));
                continue;
            }
            stage & st = stages[backend];
            st.dio_buf = dio_base;""",
            ),
            (
                "                st.slots.push_back({ base + i*slot_size, ggml_backend_event_new(dev), false });",
                """                st.slots.push_back({
                    base + i*slot_size,
                    static_cast<uint8_t *>(dio_base) + i*slot_size,
                    ggml_backend_event_new(dev),
                    false
                });""",
            ),
            (
                """#ifdef _WIN32
        for (const file & f : files) {""",
                """        for (auto & [backend, st] : stages) {
            GGML_UNUSED(backend);
#ifdef _WIN32
            _aligned_free(st.dio_buf);
#else
            free(st.dio_buf);
#endif
        }
#ifdef _WIN32
        for (const file & f : files) {""",
            ),
            (
                "                pieces[n_disp].buf = s.data;",
                "                pieces[n_disp].buf = s.dio_data;",
            ),
            (
                """            const uint8_t * data = p.buf != nullptr && state[i] == 1 ? p.buf + p.skew : p.src;
            if (p.host_dst != nullptr) {
                memcpy(p.host_dst, data, p.n);
            }
            ggml_backend_tensor_set_async(backend, p.dst, data, p.dst_offs, p.n);
            if (p.buf != nullptr && state[i] == 1) {
                slot & s = st.slots[(st.next + i) % st.slots.size()];
                if (s.event) {
                    ggml_backend_event_record(s.event, backend);
                }
                s.busy = true;
                bytes += p.n;
            }""",
                """            const uint8_t * data = p.buf != nullptr && state[i] == 1 ? p.buf + p.skew : p.src;
            if (p.host_dst != nullptr) {
                memcpy(p.host_dst, data, p.n);
            }
            slot * slot_used = nullptr;
            if (p.buf != nullptr && state[i] == 1) {
                // The worker wrote to the CPU-only aligned buffer. Copy into the
                // backend-owned pinned slot before handing it to async upload.
                slot_used = &st.slots[(st.next + i) % st.slots.size()];
                memcpy(slot_used->data, data, p.n);
                data = slot_used->data;
            }
            ggml_backend_tensor_set_async(backend, p.dst, data, p.dst_offs, p.n);
            if (slot_used != nullptr) {
                if (slot_used->event) {
                    ggml_backend_event_record(slot_used->event, backend);
                }
                slot_used->busy = true;
                bytes += p.n;
            }""",
            ),
        ]

        moe_expected = moe_original
        for before, after in moe_replacements:
            if moe_expected.count(before) != 1:
                raise RuntimeError("llama_moe_cache_upstream_patch_anchor_mismatch")
            moe_expected = moe_expected.replace(before, after, 1)

        current_moe = moe_source_path.read_text(encoding="utf-8")
        # Accept only pristine upstream, this exact patch, or a byte-exact subset
        # left by an interrupted build. Never absorb unrelated changes.
        recognized_moe_state = False
        for mask in range(1 << len(moe_replacements)):
            candidate = moe_original
            valid_candidate = True
            for index, (before, after) in enumerate(moe_replacements):
                if not mask & (1 << index):
                    continue
                if candidate.count(before) != 1:
                    valid_candidate = False
                    break
                candidate = candidate.replace(before, after, 1)
            if valid_candidate and candidate == current_moe:
                recognized_moe_state = True
                break
        if not recognized_moe_state:
            raise RuntimeError("llama_moe_cache_source_patch_state_unknown")

        # Validate both files before mutating either one. Converge via atomic writes.
        for path, current, expected, prefix in (
            (source_path, current_text, expected_text, ".qwen3next-patch-"),
            (moe_source_path, current_moe, moe_expected, ".moe-direct-io-staging-"),
        ):
            if current == expected:
                continue
            mode = path.stat().st_mode & 0o777
            fd, temporary = tempfile.mkstemp(prefix=prefix, suffix=".cpp", dir=str(path.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                    handle.write(expected)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.chmod(temporary, mode)
                os.replace(temporary, path)
            except Exception:
                try:
                    os.unlink(temporary)
                except OSError:
                    pass
                raise

        base_receipt = (original_text + "\0" + moe_original).encode("utf-8")
        patched_receipt = (expected_text + "\0" + moe_expected).encode("utf-8")
        return {
            "version": QWEN3NEXT_PATCH_VERSION,
            "base_sha256": hashlib.sha256(base_receipt).hexdigest(),
            "sha256": hashlib.sha256(patched_receipt).hexdigest(),
            "path": relative.as_posix() + ";" + moe_relative.as_posix(),
        }

    @staticmethod
    def _patch_worktree_matches_expected(status_output: str, patch_paths: str) -> bool:
        """Accept exactly the expected modified files and reject every extra change."""
        paths = patch_paths.split(";")
        if (
            not paths
            or any(not path or Path(path).is_absolute() or ".." in Path(path).parts for path in paths)
            or len(paths) != len(set(paths))
        ):
            return False
        expected = sorted(" M " + path for path in paths)
        actual = sorted(status_output.splitlines())
        return actual == expected

    def _reset_managed_source_checkout(self, previous_marker: str) -> None:
        """Discard only the known two-file IAlocal patch before changing upstream pins."""
        head = subprocess.run(
            ["git", "-C", str(self.source_dir), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=8, check=False, env=self.environ,
        )
        known_revisions = set(LEGACY_UPSTREAM_COMMITS) | {previous_marker, UPSTREAM_COMMIT}
        if head.returncode != 0 or head.stdout.strip() not in known_revisions:
            raise RuntimeError("llama_source_revision_unknown")

        status = subprocess.run(
            ["git", "-C", str(self.source_dir), "status", "--porcelain", "--untracked-files=normal"],
            capture_output=True, text=True, timeout=8, check=False, env=self.environ,
        )
        status_output = status.stdout or ""
        known_patch_paths = "src/models/qwen3next.cpp;src/llama-moe-cache.cpp"
        if status.returncode != 0 or (
            status_output.strip()
            and not self._patch_worktree_matches_expected(status_output, known_patch_paths)
        ):
            raise RuntimeError("llama_source_tree_dirty")

        # The reset is reached only after HEAD and every modified/untracked path
        # have been checked. Any unknown user edit fails closed without mutation.
        self._run_build_command(
            ["git", "-C", str(self.source_dir), "reset", "--hard", "HEAD"],
            self.log_path, "Resetting verified IAlocal upstream patch", self.environ,
        )

    def build_worker(self) -> int:
        for path in (self.executor_root, self.source_dir, self.build_dir, self.log_path.parent, self.state_path.parent):
            _reject_symlink_components(path, "llama_executor_path_unsafe")
        self.log_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.state_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._write_state("building", log_file=str(self.log_path))
        try:
            previous_marker = self._read_executor_marker()
            source_preexisting = self.source_dir.exists()
            if source_preexisting:
                if self.source_dir.is_symlink() or not (self.source_dir / ".git").is_dir():
                    raise RuntimeError("llama_source_path_conflict")
                origin = subprocess.run(
                    ["git", "-C", str(self.source_dir), "remote", "get-url", "origin"],
                    capture_output=True, text=True, timeout=8, check=False, env=self.environ,
                )
                if origin.returncode != 0 or origin.stdout.strip().rstrip("/") != UPSTREAM_REPOSITORY.rstrip("/"):
                    raise RuntimeError("llama_source_remote_mismatch")
                self._run_build_command(
                    ["git", "-C", str(self.source_dir), "fetch", "--depth", "1", "origin", UPSTREAM_COMMIT],
                    self.log_path, "Fetching pinned commit", self.environ,
                )
            else:
                self._run_build_command(
                    ["git", "clone", "--filter=blob:none", "--no-checkout", UPSTREAM_REPOSITORY, str(self.source_dir)],
                    self.log_path, "Cloning llama.cpp repository", self.environ,
                )
                self._run_build_command(
                    ["git", "-C", str(self.source_dir), "fetch", "--depth", "1", "origin", UPSTREAM_COMMIT],
                    self.log_path, "Fetching pinned commit", self.environ,
                )
            if source_preexisting:
                self._reset_managed_source_checkout(previous_marker)
            self._run_build_command(
                ["git", "-C", str(self.source_dir), "checkout", "--detach", UPSTREAM_COMMIT],
                self.log_path, "Checking out pinned commit", self.environ,
            )
            self._run_build_command(
                ["git", "-C", str(self.source_dir), "submodule", "update", "--init", "--recursive", "--depth", "1"],
                self.log_path, "Initializing pinned submodules", self.environ,
            )
            head = subprocess.run(
                ["git", "-C", str(self.source_dir), "rev-parse", "HEAD"],
                capture_output=True, text=True, timeout=8, check=False, env=self.environ,
            )
            if head.returncode != 0 or head.stdout.strip() != UPSTREAM_COMMIT:
                raise RuntimeError("llama_pinned_commit_verification_failed")
            patch_receipt = self._prepare_qwen3next_source_patch()
            worktree = subprocess.run(
                ["git", "-C", str(self.source_dir), "status", "--porcelain", "--untracked-files=normal"],
                capture_output=True, text=True, timeout=8, check=False, env=self.environ,
            )
            if worktree.returncode != 0 or not self._patch_worktree_matches_expected(
                worktree.stdout or "", patch_receipt["path"]
            ):
                raise RuntimeError("llama_source_tree_dirty")
            diff_check = subprocess.run(
                ["git", "-C", str(self.source_dir), "diff", "--check", "--", patch_receipt["path"]],
                capture_output=True, text=True, timeout=8, check=False, env=self.environ,
            )
            if diff_check.returncode != 0:
                raise RuntimeError("llama_qwen3next_source_patch_invalid")
            with self.log_path.open("a", encoding="utf-8") as handle:
                handle.write(
                    "\\nApplied " + patch_receipt["version"]
                    + " to " + patch_receipt["path"]
                    + " (sha256=" + patch_receipt["sha256"] + ")\\n"
                )

            backend = self._read_state().get("build_backend", "cpu")
            if backend not in {"cpu", "vulkan"}:
                backend = "cpu"
            generator = self._read_state().get("build_generator", "Unix Makefiles")
            if generator not in {"Ninja", "Unix Makefiles"}:
                raise RuntimeError("llama_build_generator_invalid")
            configure = [
                "cmake", "-S", str(self.source_dir), "-B", str(self.build_dir),
                "-G", generator,
                "-DCMAKE_BUILD_TYPE=Release",
                "-DLLAMA_BUILD_TOOLS=ON",
                "-DLLAMA_BUILD_SERVER=ON",
                "-DLLAMA_BUILD_UI=OFF",
                "-DLLAMA_USE_PREBUILT_UI=OFF",
                "-DLLAMA_BUILD_TESTS=OFF",
                "-DGGML_NATIVE=ON",
                "-DGGML_VULKAN=" + ("ON" if backend == "vulkan" else "OFF"),
            ]
            self._run_build_command(configure, self.log_path, "Configuring " + backend + " build", self.environ)
            self._run_build_command(
                ["cmake", "--build", str(self.build_dir), "--config", "Release",
                 "--target", "llama-cli", "llama-server", "--parallel", str(BUILD_PARALLELISM)],
                self.log_path, "Building llama-cli and llama-server", self.environ,
            )
            for binary in (self.cli_binary, self.server_binary):
                if not binary.is_file() or not os.access(binary, os.X_OK):
                    raise RuntimeError("llama_expected_binary_missing")
                version = subprocess.run(
                    [str(binary), "--version"], cwd=str(self.build_dir),
                    capture_output=True, text=True, timeout=12, check=False, env=self.environ,
                )
                if version.returncode != 0:
                    raise RuntimeError("llama_binary_version_probe_failed")
            version_text = subprocess.run(
                [str(self.server_binary), "--version"], cwd=str(self.build_dir),
                capture_output=True, text=True, timeout=12, check=False, env=self.environ,
            )
            self._write_executor_marker()
            self._write_state(
                "built", build_backend=backend, version=(version_text.stdout or version_text.stderr or "").strip()[:180],
                build_patch_version=patch_receipt["version"],
                build_patch_base_sha256=patch_receipt["base_sha256"],
                build_patch_sha256=patch_receipt["sha256"],
                error="",
                diagnostic="",
                message="llama-cli e llama-server compilados com patch local Qwen3-Next; inferência ainda não validada.",
                binaries_ready=True,
            )
            return 0
        except Exception as exc:
            self._write_state("failed", error=str(exc)[:220], binaries_ready=False)
            return 1

    @staticmethod
    def _validate_moe_cache_options(
        moe_cache_mib: int, moe_cache_cpu_share: float, gpu_layers: int,
    ) -> tuple[int, float]:
        """Validate opt-in MoE cache settings before preflight or service mutation."""
        if (
            isinstance(moe_cache_mib, bool)
            or not isinstance(moe_cache_mib, int)
            or not 0 <= moe_cache_mib <= MOE_CACHE_MAX_MIB
        ):
            raise ValueError("llama_invalid_moe_cache_mib")
        if moe_cache_mib and moe_cache_mib < MOE_CACHE_MIN_MIB:
            raise ValueError("llama_moe_cache_mib_below_minimum")
        if (
            isinstance(moe_cache_cpu_share, bool)
            or not isinstance(moe_cache_cpu_share, (int, float))
            or not math.isfinite(float(moe_cache_cpu_share))
            or not 0.0 <= float(moe_cache_cpu_share) <= 1.0
        ):
            raise ValueError("llama_invalid_moe_cache_cpu_share")
        cpu_share = float(moe_cache_cpu_share)
        if not moe_cache_mib and cpu_share != 0.0:
            raise ValueError("llama_moe_cache_share_requires_cache")
        if moe_cache_mib and gpu_layers <= 0:
            raise ValueError("llama_moe_cache_requires_gpu_layers")
        return moe_cache_mib, cpu_share

    @staticmethod
    def _validate_moe_cache_host_option(
        moe_cache_host_mib: int, moe_cache_mib: int, gpu_layers: int,
    ) -> int:
        """Validate the optional pinned host tier; it is never enabled implicitly."""
        if (
            isinstance(moe_cache_host_mib, bool)
            or not isinstance(moe_cache_host_mib, int)
            or not 0 <= moe_cache_host_mib <= MOE_CACHE_HOST_MAX_MIB
        ):
            raise ValueError("llama_invalid_moe_cache_host_mib")
        if moe_cache_host_mib and moe_cache_host_mib < MOE_CACHE_HOST_MIN_MIB:
            raise ValueError("llama_moe_cache_host_mib_below_minimum")
        if moe_cache_host_mib and moe_cache_mib <= 0:
            raise ValueError("llama_moe_cache_host_requires_gpu_cache")
        if moe_cache_host_mib and gpu_layers <= 0:
            raise ValueError("llama_moe_cache_requires_gpu_layers")
        return moe_cache_host_mib

    def _radv_perftest_value(self, prerequisites: dict[str, Any], gpu_layers: int) -> str:
        """Return a narrowly gated RADV_PERFTEST value for this runtime unit."""
        existing = [
            item.strip() for item in str(self.environ.get("RADV_PERFTEST") or "").split(",")
            if item.strip()
        ]
        if gpu_layers > 0 and prerequisites.get("radv_nogttspill_supported") is True and "nogttspill" not in existing:
            existing.append("nogttspill")
        return ",".join(existing)

    def _qwen3next_capacity_plan(
        self, inspection: dict[str, Any], context_size: int, gpu_layers: int,
        prerequisites: dict[str, Any], memory: dict[str, int], vram: dict[str, Any],
        moe_cache_mib: int = 0, moe_cache_cpu_share: float = 0.0,
        moe_cache_host_mib: int = 0,
    ) -> dict[str, Any]:
        """Plan Qwen3-Next sparse MoE paging; active-per-pass is not resident RAM."""
        moe_cache_host_mib = self._validate_moe_cache_host_option(
            moe_cache_host_mib, moe_cache_mib, gpu_layers
        )
        header = inspection.get("header") if isinstance(inspection.get("header"), dict) else {}
        total_bytes = int(inspection.get("total_size_bytes") or 0)
        total_parameters = int(header.get("parameter_count") or 80_000_000_000)
        active_parameters_per_pass = 3_000_000_000  # Official model card: ~3B activated per token.
        block_count = int(header.get("block_count") or 48)
        if total_bytes <= 0 or total_parameters <= 0 or block_count <= 0:
            raise RuntimeError("llama_memory_capacity_unavailable")

        file_type_label = str(header.get("file_type_label") or "")
        if file_type_label == "MOSTLY_F16":
            bytes_per_parameter = 2.0
            weight_precision = "F16"
        elif file_type_label == "MOSTLY_F32":
            bytes_per_parameter = 4.0
            weight_precision = "F32"
        else:
            # Actual shard bytes include tensor alignment and mixed tensor types.
            bytes_per_parameter = total_bytes / total_parameters
            weight_precision = file_type_label or "mixed_or_unknown"
        if not 0.25 <= bytes_per_parameter <= 8.0:
            raise RuntimeError("llama_model_weight_precision_unknown")

        # The activated parameter count covers the whole forward pass. The layers
        # execute sequentially, so this is compute volume, not a simultaneous RSS
        # requirement. Use a per-layer average only as a rough working-window proxy.
        active_parameters_per_layer_estimate = (
            active_parameters_per_pass + block_count - 1
        ) // block_count
        active_weights_per_pass_estimate = int(active_parameters_per_pass * bytes_per_parameter)
        active_weights_per_layer_estimate = int(
            active_parameters_per_layer_estimate * bytes_per_parameter
        )
        kv_heads = int(header.get("attention_head_count_kv") or 2)
        head_dimension = 256  # Qwen3-Next gated-attention head dimension.
        full_attention_layers = max(1, block_count // 4)
        kv_cache_type = "q8_0" if context_size >= 4096 else "f16"
        kv_estimate = adaptive_memory_controller.estimate_kv_bytes_per_token(
            {
                "block_count": full_attention_layers,
                "attention_head_count_kv": kv_heads,
                "attention_head_count": 1,
                "embedding_length": head_dimension,
            },
            cache_precision=kv_cache_type,
            head_dimension_override=head_dimension,
            overhead_ratio=1.15,
        )
        kv_bytes_per_token = int(kv_estimate["bytes_per_token"])
        kv_total_bytes = kv_bytes_per_token * context_size
        recurrent_state_estimate = 128 * 1024 * 1024
        runtime_overhead_estimate = 512 * 1024 * 1024

        reserve = SYSTEM_MEMORY_RESERVE_BYTES
        available_headroom = max(0, int(memory.get("available_bytes") or 0) - reserve)
        swap_allowance = min(
            2 * 1024 * 1024 * 1024,
            max(0, int(memory.get("swap_available_bytes") or 0)),
        )

        # File-backed expert pages and KV tensors are distinct memory consumers.
        page_cache_budget_target = min(
            1536 * 1024 * 1024,
            max(256 * 1024 * 1024, available_headroom * 50 // 100),
        )
        # The host MoE tier is pinned/non-reclaimable. Budget its full configured
        # capacity before calculating the KV budget or approving the runtime.
        moe_cache_host_bytes = moe_cache_host_mib * 1024 * 1024
        non_kv_working_set = (
            int(active_weights_per_layer_estimate * 1.20)
            + recurrent_state_estimate
            + runtime_overhead_estimate
            + page_cache_budget_target
            + moe_cache_host_bytes
        )

        # High is the current soft headroom; Max is a separate host-bounded
        # ceiling that permits controlled growth while memory.high reclaims first.
        runtime_memory_high = min(
            RUNTIME_MEMORY_HIGH_BYTES,
            max(512 * 1024 * 1024, available_headroom),
        )
        runtime_memory_max = min(
            RUNTIME_MEMORY_MAX_BYTES,
            max(0, int(memory.get("total_bytes") or 0) - reserve),
        )
        runtime_memory_max = (
            runtime_memory_max // (128 * 1024 * 1024)
        ) * (128 * 1024 * 1024)
        runtime_memory_high = min(runtime_memory_high, runtime_memory_max)
        if runtime_memory_max < 1536 * 1024 * 1024 or runtime_memory_high <= 0:
            raise RuntimeError("llama_memory_budget_below_safe_minimum")

        kv_cache_ram_target_bytes, kv_cache_ram_budget_bytes = self._kv_cache_ram_budget(
            int(memory.get("available_bytes") or 0),
            reserve,
            non_kv_working_set,
            runtime_memory_max,
        )
        resident_working_set = non_kv_working_set + kv_total_bytes
        kv_cache_ram_pressure = kv_total_bytes > kv_cache_ram_budget_bytes

        estimated_gpu_weight_bytes = 0
        moe_cache_gpu_bytes = moe_cache_mib * 1024 * 1024
        moe_cache_vram_guard_bytes = MOE_CACHE_VRAM_GUARD_BYTES if moe_cache_mib else 0
        estimated_gpu_bytes = 0
        if gpu_layers:
            if not prerequisites.get("vulkan_ready"):
                raise RuntimeError("llama_vulkan_gpu_unavailable")
            if not vram.get("available"):
                raise RuntimeError("llama_gpu_free_memory_unavailable")
            # MoE experts stay in CPU memory. This estimate covers non-MoE
            # tensors; cache storage and a separate fragmentation guard are added.
            estimated_gpu_weight_bytes = int(
                active_weights_per_layer_estimate * gpu_layers * 1.35
            ) + 768 * 1024 * 1024
            estimated_gpu_bytes = (
                estimated_gpu_weight_bytes + moe_cache_gpu_bytes + moe_cache_vram_guard_bytes
            )
            if estimated_gpu_bytes > int(vram.get("available_bytes") or 0):
                raise RuntimeError("llama_insufficient_vram")

        host_cache_exceeds_runtime_max = bool(
            moe_cache_host_bytes and non_kv_working_set > runtime_memory_max
        )
        pressure = (
            resident_working_set > available_headroom
            or kv_cache_ram_pressure
            or host_cache_exceeds_runtime_max
        )
        return {
            "status": "pressure" if pressure else "pass",
            "execution_profile": "qwen3next_mmap_cpu_moe_demand_paged",
            "execution_mode": "demand_paged_sparse_moe",
            "batch_size": 0 if gpu_layers else 128,
            "ubatch_size": 0 if gpu_layers else 32,
            "batch_strategy": "llama_cpp_fit" if gpu_layers else "qwen3next_conservative",
            "flash_attention": "auto",
            "radv_perftest": self._radv_perftest_value(prerequisites, gpu_layers),
            "model_storage_bytes": total_bytes,
            "mapped_virtual_bytes": total_bytes,
            "parameter_count": total_parameters,
            "active_parameter_estimate": active_parameters_per_pass,
            "active_parameter_scope": "whole_forward_pass_compute_volume_not_resident_memory",
            "active_parameter_source": "official_qwen3_coder_next_model_card",
            "active_weights_per_pass_estimate_bytes": active_weights_per_pass_estimate,
            "active_parameters_per_layer_estimate": active_parameters_per_layer_estimate,
            "active_weights_per_layer_estimate_bytes": active_weights_per_layer_estimate,
            "weight_precision": weight_precision,
            "bytes_per_parameter_estimate": bytes_per_parameter,
            "system_ram_available_bytes": int(memory.get("available_bytes") or 0),
            "system_ram_required_estimate_bytes": resident_working_set + reserve,
            "system_ram_weight_estimate_bytes": int(active_weights_per_layer_estimate * 1.20),
            "system_ram_kv_estimate_bytes": kv_total_bytes,
            "kv_cache_type": kv_cache_type,
            "kv_estimated_bytes_per_token": kv_bytes_per_token,
            "system_ram_recurrent_state_estimate_bytes": recurrent_state_estimate,
            "kv_cache_ram_share": KV_CACHE_RAM_SHARE,
            "kv_cache_ram_target_bytes": kv_cache_ram_target_bytes,
            "kv_cache_ram_budget_bytes": kv_cache_ram_budget_bytes,
            "kv_cache_ram_available_at_start_bytes": int(memory.get("available_bytes") or 0),
            "kv_cache_ram_placement": "system_ram",
            "kv_cache_ram_pressure": kv_cache_ram_pressure,
            "kv_cache_ram_preallocated": False,
            "kv_cache_ram_budget_basis": "40_percent_memavailable_after_working_set_and_reserve",
            "page_cache_budget_target_bytes": page_cache_budget_target,
            "resident_working_set_estimate_bytes": resident_working_set,
            "resident_working_set_basis": "average_active_layer_window_plus_bounded_page_cache_policy",
            "available_headroom_after_reserve_bytes": available_headroom,
            "storage_paging_expected": active_weights_per_pass_estimate > page_cache_budget_target,
            "vram_available_bytes": int(vram.get("available_bytes") or 0),
            "gpu_memory_required_estimate_bytes": estimated_gpu_bytes,
            "gpu_weight_estimate_bytes": estimated_gpu_weight_bytes,
            "gpu_kv_estimate_bytes": 0,
            "moe_cache_enabled": moe_cache_mib > 0,
            "moe_cache_mib": moe_cache_mib,
            "moe_cache_cpu_share": moe_cache_cpu_share,
            "moe_cache_host_mib": moe_cache_host_mib,
            "moe_cache_host_bytes": moe_cache_host_bytes,
            "system_ram_moe_cache_host_estimate_bytes": moe_cache_host_bytes,
            "moe_cache_host_exceeds_runtime_max": host_cache_exceeds_runtime_max,
            "moe_cache_gpu_bytes": moe_cache_gpu_bytes,
            "moe_cache_vram_guard_bytes": moe_cache_vram_guard_bytes,
            "moe_gpu_cache_mib": moe_cache_mib,
            "gpu_layers": gpu_layers,
            "context_size": context_size,
            "attention_layers_estimate": full_attention_layers,
            "recurrent_layers_estimate": max(0, block_count - full_attention_layers),
            "memory_reserve_bytes": reserve,
            "runtime_memory_high_bytes": runtime_memory_high,
            "runtime_memory_max_bytes": runtime_memory_max,
            "runtime_memory_swap_max_bytes": swap_allowance,
            "load_mode": "mmap",
            "lazy_mode": "on",
            "source_patch_version": QWEN3NEXT_PATCH_VERSION,
            "moe_placement": "cpu",
            "kv_estimate_confidence": "architecture_profile",
            "working_set_estimate_confidence": "low_average_layer_estimate",
            "resource_state": "pressure" if pressure else "available",
            "experimental": True,
            "estimate_only": True,
            "note": (
                "Os shards permanecem no armazenamento e são mapeados por demanda. "
                "Os ~3B parâmetros ativos representam o volume computacional de uma passagem, "
                "não RAM residente simultânea. O working set usa uma média por camada e uma "
                "meta explícita de page cache; deve ser calibrado com RSS/PSS, memory.current, "
                "page faults e I/O no host. O kernel pode reclaimar páginas file-backed."
            ),
        }

    def _capacity_preflight(
        self, inspection: dict[str, Any], context_size: int, gpu_layers: int, prerequisites: dict[str, Any],
        *, moe_cache_mib: int = 0, moe_cache_cpu_share: float = 0.0,
        moe_cache_host_mib: int = 0,
    ) -> dict[str, Any]:
        moe_cache_mib, moe_cache_cpu_share = self._validate_moe_cache_options(
            moe_cache_mib, moe_cache_cpu_share, gpu_layers
        )
        moe_cache_host_mib = self._validate_moe_cache_host_option(
            moe_cache_host_mib, moe_cache_mib, gpu_layers
        )
        memory = self._memory_snapshot()
        total_bytes = int(inspection.get("total_size_bytes") or 0)
        header = inspection.get("header") if isinstance(inspection.get("header"), dict) else {}
        block_count = int(header.get("block_count") or 0)
        if total_bytes <= 0 or memory["available_bytes"] <= 0:
            raise RuntimeError("llama_memory_capacity_unavailable")
        if isinstance(gpu_layers, bool) or not isinstance(gpu_layers, int) or gpu_layers < 0:
            raise ValueError("llama_invalid_gpu_layers")
        if gpu_layers > block_count:
            raise ValueError("llama_gpu_layers_exceed_model_layers")

        vram = self._vram_snapshot()
        architecture = str(header.get("architecture") or "").strip().casefold()
        qwen3next_moe = (
            architecture == "qwen3next"
            and int(header.get("expert_count") or 0) == 512
            and int(header.get("expert_used_count") or 0) == 10
            and block_count == 48
        )
        if (moe_cache_mib or moe_cache_host_mib) and not qwen3next_moe:
            raise RuntimeError("llama_moe_cache_model_unsupported")
        if qwen3next_moe:
            return self._qwen3next_capacity_plan(
                inspection, context_size, gpu_layers, prerequisites, memory, vram,
                moe_cache_mib, moe_cache_cpu_share, moe_cache_host_mib,
            )

        reserve = max(SYSTEM_MEMORY_RESERVE_BYTES, int(total_bytes * 0.12), context_size * 262144)
        offload_fraction = (gpu_layers / block_count) if gpu_layers and block_count else 0.0
        host_weight_bytes = int(total_bytes * max(0.15, 1.0 - offload_fraction) * 1.12)
        gpu_weight_bytes = int(total_bytes * offload_fraction * 1.25)
        embedding = int(header.get("embedding_length") or 0)
        query_heads = int(header.get("attention_head_count") or 0)
        kv_heads = int(header.get("attention_head_count_kv") or 0)
        kv_estimate_confidence = "metadata"
        kv_cache_type = "q8_0" if context_size >= 4096 else "f16"
        kv_estimate = adaptive_memory_controller.estimate_kv_bytes_per_token(
            header,
            cache_precision=kv_cache_type,
            overhead_ratio=1.15,
            fallback_bytes_per_token=131072,
        )
        kv_bytes_per_token = int(kv_estimate["bytes_per_token"])
        kv_estimate_confidence = str(kv_estimate["confidence"])
        kv_total_bytes = kv_bytes_per_token * context_size
        if kv_estimate_confidence == "conservative_fallback":
            kv_total_bytes = max(128 * 1024 * 1024, kv_total_bytes)
        runtime_budget = min(RUNTIME_MEMORY_MAX_BYTES, memory["available_bytes"] - reserve)
        runtime_overhead_bytes = RUNTIME_HOST_OVERHEAD_BYTES
        non_kv_host_bytes = host_weight_bytes + runtime_overhead_bytes
        # K and V remain in system RAM even when model layers are offloaded to Vulkan.
        kv_host_bytes = kv_total_bytes
        kv_gpu_bytes = 0
        host_required = non_kv_host_bytes + kv_host_bytes + reserve
        estimated_gpu_bytes = gpu_weight_bytes + (768 * 1024 * 1024 if gpu_layers else 0)
        # Report physical-host insufficiency before the narrower managed-service limit.
        if host_required > memory["available_bytes"]:
            raise RuntimeError("llama_insufficient_system_memory")
        if runtime_budget < 1536 * 1024 * 1024 or non_kv_host_bytes + kv_host_bytes > runtime_budget:
            raise RuntimeError("llama_memory_budget_below_safe_minimum")
        kv_cache_ram_target_bytes, kv_cache_ram_budget_bytes = self._kv_cache_ram_budget(
            memory["available_bytes"], reserve, non_kv_host_bytes, runtime_budget
        )
        kv_cache_ram_pressure = kv_host_bytes > kv_cache_ram_budget_bytes
        if gpu_layers:
            if not prerequisites.get("vulkan_ready") or not block_count:
                raise RuntimeError("llama_vulkan_gpu_unavailable")
            if not vram.get("available"):
                raise RuntimeError("llama_gpu_free_memory_unavailable")
            if estimated_gpu_bytes > int(vram.get("available_bytes") or 0):
                raise RuntimeError("llama_insufficient_vram")
        return {
            "status": "pressure" if kv_cache_ram_pressure else "pass",
            "execution_profile": "generic_gguf_resident",
            "moe_cache_enabled": False,
            "moe_cache_mib": 0,
            "moe_cache_cpu_share": 0.0,
            "moe_gpu_cache_mib": 0,
            "system_ram_available_bytes": memory["available_bytes"],
            "system_ram_required_estimate_bytes": host_required,
            "system_ram_weight_estimate_bytes": host_weight_bytes,
            "system_ram_runtime_overhead_estimate_bytes": runtime_overhead_bytes,
            "system_ram_kv_estimate_bytes": kv_host_bytes,
            "kv_cache_type": kv_cache_type,
            "kv_estimated_bytes_per_token": kv_bytes_per_token,
            "kv_cache_ram_share": KV_CACHE_RAM_SHARE,
            "kv_cache_ram_target_bytes": kv_cache_ram_target_bytes,
            "kv_cache_ram_budget_bytes": kv_cache_ram_budget_bytes,
            "kv_cache_ram_available_at_start_bytes": memory["available_bytes"],
            "kv_cache_ram_placement": "system_ram",
            "kv_cache_ram_pressure": kv_cache_ram_pressure,
            "kv_cache_ram_preallocated": False,
            "kv_cache_ram_budget_basis": "40_percent_memavailable_after_working_set_and_reserve",
            "resident_working_set_estimate_bytes": host_weight_bytes + runtime_overhead_bytes + kv_host_bytes,
            "vram_available_bytes": int(vram.get("available_bytes") or 0),
            "gpu_memory_required_estimate_bytes": estimated_gpu_bytes,
            "gpu_weight_estimate_bytes": gpu_weight_bytes,
            "batch_size": 0 if gpu_layers else 512,
            "ubatch_size": 0 if gpu_layers else 128,
            "batch_strategy": "llama_cpp_fit" if gpu_layers else "conservative_cpu",
            "flash_attention": "auto",
            "radv_perftest": self._radv_perftest_value(prerequisites, gpu_layers),
            "gpu_kv_estimate_bytes": kv_gpu_bytes,
            "kv_cache_offload_enabled": False,
            "gpu_layers": gpu_layers,
            "context_size": context_size,
            "memory_reserve_bytes": reserve,
            "runtime_memory_max_bytes": runtime_budget,
            "runtime_memory_swap_max_bytes": 0,
            "kv_estimate_confidence": kv_estimate_confidence,
            "estimate_only": True,
            "note": "Estimativa conservadora baseada no tamanho dos shards e metadados GGUF; o consumo real deve ser confirmado após o carregamento. Margem do sistema preservada.",
        }

    @staticmethod
    def _assert_chat_compatible_gguf(inspection: dict[str, Any], model_path: str | Path) -> None:
        """Keep image/video diffusion weights out of the conversational llama.cpp runtime."""
        header = inspection.get("header") if isinstance(inspection, dict) else {}
        header = header if isinstance(header, dict) else {}
        architecture = str(header.get("architecture") or "").strip().casefold()
        model_name = str(header.get("name") or "").strip().casefold()
        identity = (architecture + " " + model_name).replace("_", " ").replace("-", " ").replace(".", " ")
        visual_markers = (
            "chroma", "flux", "stable diffusion", "sdxl", "pixart",
            "hunyuan video", "wan video", "ltx video",
        )
        path_modalities = {part.casefold() for part in Path(model_path).parts}
        if any(marker in identity for marker in visual_markers) or path_modalities.intersection(
            {"image", "images", "video", "videos"}
        ):
            raise RuntimeError("llama_model_not_chat_compatible")

    def preflight(
        self, first_shard_path: str | Path, roots: list[Path], *,
        context_size: int = 4096, gpu_layers: int = 0,
        moe_cache_mib: int = 0, moe_cache_cpu_share: float = 0.0,
        moe_cache_host_mib: int = 0,
        speculative_mode: str = "off",
    ) -> dict[str, Any]:
        speculative_mode = _validate_speculative_mode(speculative_mode)
        if isinstance(context_size, bool) or not isinstance(context_size, int) or not adaptive_memory_controller.LLAMA_CPP_MIN_CONTEXT_TOKENS <= context_size <= adaptive_memory_controller.LLAMA_CPP_MAX_CONTEXT_TOKENS:
            raise ValueError("llama_invalid_context_size")
        if isinstance(gpu_layers, bool) or not isinstance(gpu_layers, int) or not 0 <= gpu_layers <= 256:
            raise ValueError("llama_invalid_gpu_layers")
        moe_cache_mib, moe_cache_cpu_share = self._validate_moe_cache_options(
            moe_cache_mib, moe_cache_cpu_share, gpu_layers
        )
        moe_cache_host_mib = self._validate_moe_cache_host_option(
            moe_cache_host_mib, moe_cache_mib, gpu_layers
        )
        inspection = gguf_inspector.inspect_gguf_sharded_model(first_shard_path, roots)
        self._assert_chat_compatible_gguf(inspection, first_shard_path)
        native_context = (inspection.get("header") or {}).get("context_length")
        if isinstance(native_context, int) and native_context > 0 and context_size > native_context:
            raise ValueError("llama_context_exceeds_native_limit")
        prerequisites = self.build_prerequisites()
        state = self._read_state()
        if gpu_layers and state.get("build_backend") not in {"vulkan", "not_built", None}:
            raise RuntimeError("llama_vulkan_build_required")
        if gpu_layers and not prerequisites.get("vulkan_ready"):
            raise RuntimeError("llama_vulkan_gpu_unavailable")
        capacity = self._capacity_preflight(
            inspection, context_size, gpu_layers, prerequisites,
            moe_cache_mib=moe_cache_mib, moe_cache_cpu_share=moe_cache_cpu_share,
            moe_cache_host_mib=moe_cache_host_mib,
        )
        capacity = _apply_speculative_capacity_reserve(capacity, speculative_mode)
        if capacity.get("execution_profile") == "qwen3next_mmap_cpu_moe_demand_paged":
            capacity["source_patch_version"] = QWEN3NEXT_PATCH_VERSION
            capacity["source_patch_ready"] = state.get("build_patch_version") == QWEN3NEXT_PATCH_VERSION
            capacity["requires_rebuild"] = not capacity["source_patch_ready"]
        return {
            "inspection_status": inspection.get("status"),
            "model_name": (inspection.get("header") or {}).get("name") or Path(first_shard_path).name,
            "architecture": (inspection.get("header") or {}).get("architecture", ""),
            "total_size_bytes": int(inspection.get("total_size_bytes") or 0),
            "shard_count": int(inspection.get("shard_count") or 1),
            "capacity": capacity,
            "build_backend": prerequisites["backend"],
            "prerequisites": prerequisites,
        }

    def recommend_profile(
        self, first_shard_path: str | Path, roots: list[Path], *,
        context_size: int = 2048,
        max_context_size: int | None = None,
        speculative_mode: str = "off",
    ) -> dict[str, Any]:
        speculative_mode = _validate_speculative_mode(speculative_mode)
        """Choose a conservative local profile from current capacity evidence.

        Qwen3-Next may use the documented 4-layer/256-MiB MoE cache experiment
        only when the CPU demand-paged baseline passes and Vulkan/VRAM are
        measurable. Otherwise it retains the CPU demand-paged baseline.
        """
        if (
            isinstance(context_size, bool)
            or not isinstance(context_size, int)
            or not adaptive_memory_controller.LLAMA_CPP_MIN_CONTEXT_TOKENS
            <= context_size <= adaptive_memory_controller.LLAMA_CPP_MAX_CONTEXT_TOKENS
        ):
            raise ValueError("llama_invalid_context_size")

        context_ceiling = context_size if max_context_size is None else max_context_size
        if (
            isinstance(context_ceiling, bool)
            or not isinstance(context_ceiling, int)
            or not adaptive_memory_controller.LLAMA_CPP_MIN_CONTEXT_TOKENS <= context_ceiling <= adaptive_memory_controller.LLAMA_CPP_MAX_CONTEXT_TOKENS
        ):
            raise ValueError("llama_invalid_context_size")
        context_candidates = adaptive_memory_controller.context_candidates(
            context_ceiling,
            minimum_context_tokens=adaptive_memory_controller.LLAMA_CPP_MIN_CONTEXT_TOKENS,
            tiers=(512, 1024, 2048, 4096, adaptive_memory_controller.LLAMA_CPP_MAX_CONTEXT_TOKENS),
        )
        if not context_candidates:
            raise ValueError("llama_invalid_context_size")
        baseline: dict[str, Any] | None = None
        last_error: RuntimeError | ValueError | None = None
        recoverable_capacity_errors = {
            "llama_insufficient_system_memory",
            "llama_memory_budget_below_safe_minimum",
            "llama_context_exceeds_native_limit",
        }
        for candidate_context in context_candidates:
            try:
                candidate = self.preflight(
                    first_shard_path, roots,
                    context_size=candidate_context,
                    gpu_layers=0,
                    moe_cache_mib=0,
                    moe_cache_cpu_share=0.0,
                    speculative_mode=speculative_mode,
                )
                baseline = candidate
                if (candidate.get("capacity") or {}).get("status") == "pass":
                    break
            except (RuntimeError, ValueError) as exc:
                if str(exc) not in recoverable_capacity_errors:
                    raise
                last_error = exc
                continue

        if baseline is None:
            if last_error is not None:
                raise last_error
            raise RuntimeError("llama_memory_capacity_unavailable")

        capacity = baseline.get("capacity") if isinstance(baseline.get("capacity"), dict) else {}
        prerequisites = baseline.get("prerequisites") if isinstance(baseline.get("prerequisites"), dict) else {}
        selected = baseline
        profile_id = (
            "qwen3next-cpu-demand-paged"
            if capacity.get("execution_profile") == "qwen3next_mmap_cpu_moe_demand_paged"
            else "generic-cpu-resident"
        )
        reason = (
            "Perfil CPU demand-paged escolhido como baseline conservador."
            if profile_id == "qwen3next-cpu-demand-paged"
            else "Perfil CPU escolhido como baseline conservador para este GGUF."
        )
        optimization = "none"

        if (
            capacity.get("execution_profile") == "qwen3next_mmap_cpu_moe_demand_paged"
            and capacity.get("status") == "pass"
            and prerequisites.get("vulkan_ready") is True
            and int(capacity.get("vram_available_bytes") or 0) > 0
        ):
            try:
                gpu_candidate = self.preflight(
                    first_shard_path, roots,
                    context_size=int(capacity.get("context_size") or context_size),
                    gpu_layers=4,
                    moe_cache_mib=256,
                    moe_cache_cpu_share=0.0,
                    speculative_mode=speculative_mode,
                )
                gpu_capacity = gpu_candidate.get("capacity") if isinstance(gpu_candidate.get("capacity"), dict) else {}
                if (
                    gpu_capacity.get("status") == "pass"
                    and int(gpu_capacity.get("gpu_memory_required_estimate_bytes") or 0)
                    <= int(gpu_capacity.get("vram_available_bytes") or 0)
                ):
                    selected = gpu_candidate
                    profile_id = "qwen3next-vulkan-moe-cache"
                    optimization = "experimental-capacity-approved"
                    reason = (
                        "O pré-flight aprovou Vulkan com 4 camadas GPU e cache MoE de 256 MiB. "
                        "CPU share 0,0 mantém os misses no caminho de upload/cache GPU; "
                        "o resultado ainda precisa de medição física de desempenho."
                    )
                else:
                    reason = (
                        "O pré-flight não aprovou a alternativa GPU experimental; "
                        "mantido o perfil CPU demand-paged."
                    )
            except (RuntimeError, ValueError) as exc:
                reason = (
                    "A alternativa GPU experimental não passou no pré-flight ("
                    + str(exc)[:96] + "); mantido o perfil CPU demand-paged."
                )

        elif (
            capacity.get("execution_profile") == "generic_gguf_resident"
            and capacity.get("status") == "pass"
            and prerequisites.get("vulkan_ready") is True
            and int(capacity.get("vram_available_bytes") or 0) > 0
        ):
            # Generic GGUF layers are estimated linearly by the existing pre-flight.
            # Binary search avoids assuming every 8 GB card can hold the complete model.
            inspection = gguf_inspector.inspect_gguf_sharded_model(first_shard_path, roots)
            header = inspection.get("header") if isinstance(inspection.get("header"), dict) else {}
            block_count = int(header.get("block_count") or 0)
            low, high = 1, block_count
            best_gpu_candidate: dict[str, Any] | None = None
            capacity_errors = {
                "llama_insufficient_vram",
                "llama_insufficient_system_memory",
                "llama_memory_budget_below_safe_minimum",
                "llama_gpu_free_memory_unavailable",
                "llama_vulkan_gpu_unavailable",
            }
            while block_count > 0 and low <= high:
                candidate_layers = (low + high) // 2
                try:
                    gpu_candidate = self.preflight(
                        first_shard_path, roots,
                        context_size=int(capacity.get("context_size") or context_size),
                        gpu_layers=candidate_layers,
                        moe_cache_mib=0,
                        moe_cache_cpu_share=0.0,
                        speculative_mode=speculative_mode,
                    )
                except (RuntimeError, ValueError) as exc:
                    if str(exc) not in capacity_errors:
                        raise
                    high = candidate_layers - 1
                    continue
                gpu_capacity = (
                    gpu_candidate.get("capacity")
                    if isinstance(gpu_candidate.get("capacity"), dict) else {}
                )
                gpu_required = int(gpu_capacity.get("gpu_memory_required_estimate_bytes") or 0)
                gpu_available = int(gpu_capacity.get("vram_available_bytes") or 0)
                if (
                    gpu_capacity.get("status") == "pass"
                    and gpu_required > 0
                    and gpu_available > 0
                    and gpu_required <= gpu_available
                ):
                    best_gpu_candidate = gpu_candidate
                    low = candidate_layers + 1
                else:
                    high = candidate_layers - 1
            if best_gpu_candidate is not None:
                selected = best_gpu_candidate
                selected_gpu_capacity = (
                    selected.get("capacity") if isinstance(selected.get("capacity"), dict) else {}
                )
                gpu_layer_count = int(selected_gpu_capacity.get("gpu_layers") or 0)
                profile_id = "generic-vulkan-adaptive"
                optimization = "capacity-approved-gpu-offload"
                reason = (
                    f"Vulkan aprovado pelo pré-flight com {gpu_layer_count}/{block_count} camadas GPU. "
                    "Batch/ubatch ficam sob --fit on para adaptação do backend; "
                    "o resultado ainda exige medição física de estabilidade e desempenho."
                )
            else:
                reason = (
                    "Nenhuma quantidade de camadas Vulkan passou no pré-flight; "
                    "mantido o perfil CPU conservador."
                )

        selected_capacity = selected.get("capacity") if isinstance(selected.get("capacity"), dict) else {}
        recommendation = {
            "mode": "automatic",
            "profile_id": profile_id,
            "context_size": int(selected_capacity.get("context_size") or context_size),
            "gpu_layers": int(selected_capacity.get("gpu_layers") or 0),
            "moe_cache_mib": int(selected_capacity.get("moe_cache_mib") or 0),
            "moe_cache_cpu_share": float(selected_capacity.get("moe_cache_cpu_share") or 0.0),
            "kv_cache_ram_share": float(selected_capacity.get("kv_cache_ram_share") or KV_CACHE_RAM_SHARE),
            "kv_cache_ram_budget_bytes": int(selected_capacity.get("kv_cache_ram_budget_bytes") or 0),
            "system_ram_kv_estimate_bytes": int(selected_capacity.get("system_ram_kv_estimate_bytes") or 0),
            "capacity_status": str(selected_capacity.get("status") or "unknown"),
            "reason": reason,
            "optimization": optimization,
            "speculative_mode": speculative_mode,
            "speculative_settings": selected_capacity.get("speculative_settings", {"type": "none"}),
            "speculative_memory_reserve_bytes": int(selected_capacity.get("speculative_memory_reserve_bytes") or 0),
            "estimate_only": True,
            "requires_host_measurement": True,
        }
        return {**selected, "recommendation": recommendation}

    def _write_runtime_unit(
        self, model_path: Path, model_roots: list[Path], context_size: int,
        gpu_layers: int, memory_max_bytes: int, *,
        execution_plan: dict[str, Any] | None = None,
        resident_mode: bool = False,
    ) -> None:
        if self._unit_conflict(self.unit_path, UNIT_MARKER):
            raise RuntimeError("llama_service_unit_conflict")
        if model_path.is_symlink() or not model_path.is_file():
            raise RuntimeError("llama_model_path_unsafe")
        self._validate_service_dir()
        for path in (self.ai_root, self.executor_root, self.build_dir, self.state_path.parent, self.log_path.parent):
            _reject_symlink_components(path, "llama_runtime_path_unsafe")
        self.state_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.log_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        resolved_model = model_path.resolve(strict=True)
        model_root = None
        for root in model_roots:
            try:
                candidate = Path(root).resolve(strict=True)
                resolved_model.relative_to(candidate)
                model_root = candidate
                break
            except (OSError, ValueError):
                continue
        if model_root is None:
            raise RuntimeError("llama_model_path_outside_roots")
        profile = execution_plan if isinstance(execution_plan, dict) else {}
        qwen3next_profile = profile.get("execution_profile") == "qwen3next_mmap_cpu_moe_demand_paged"
        moe_cache_mib, moe_cache_cpu_share = self._validate_moe_cache_options(
            profile.get("moe_cache_mib", 0),
            profile.get("moe_cache_cpu_share", 0.0),
            gpu_layers,
        )
        moe_cache_host_mib = self._validate_moe_cache_host_option(
            profile.get("moe_cache_host_mib", 0), moe_cache_mib, gpu_layers
        )
        if (moe_cache_mib or moe_cache_host_mib) and not qwen3next_profile:
            raise RuntimeError("llama_moe_cache_model_unsupported")
        batch_size = int(profile.get("batch_size") or (128 if qwen3next_profile else 512))
        ubatch_size = int(profile.get("ubatch_size") or (32 if qwen3next_profile else 128))
        use_fit = qwen3next_profile or gpu_layers > 0
        arguments = [
            str(self.server_binary),
            "--model", str(model_path.resolve(strict=True)),
            "--host", SERVER_HOST,
            "--port", str(SERVER_PORT),
            "--ctx-size", str(context_size),
            "--parallel", "1",
            "--threads", str(max(1, min(8, (os.cpu_count() or 2) // 2))),
            "--threads-batch", str(max(1, min(8, (os.cpu_count() or 2) // 2))),
            "--n-gpu-layers", str(gpu_layers),
            "--no-kv-offload",
            "--flash-attn", str(profile.get("flash_attention") or "auto"),
        ]
        if int(profile.get("batch_size") or (0 if use_fit else batch_size)) > 0:
            arguments.extend(["--batch-size", str(batch_size)])
        if int(profile.get("ubatch_size") or (0 if use_fit else ubatch_size)) > 0:
            arguments.extend(["--ubatch-size", str(ubatch_size)])
        kv_cache_type = str(profile.get("kv_cache_type") or "f16").lower()
        if kv_cache_type != "f16":
            if kv_cache_type not in {"q8_0"}:
                raise RuntimeError("llama_kv_cache_type_unsupported")
            arguments.extend(["--cache-type-k", kv_cache_type, "--cache-type-v", kv_cache_type])
        if use_fit:
            arguments.extend(["--fit", "on"])
        speculative_mode = _validate_speculative_mode(profile.get("speculative_mode", "off"))
        if speculative_mode == "ngram-mod":
            arguments.extend([
                "--spec-type", "ngram-mod",
                "--spec-ngram-mod-n-match", str(SPECULATIVE_MOD_N_MATCH),
                "--spec-ngram-mod-n-min", str(SPECULATIVE_MOD_N_MIN),
                "--spec-ngram-mod-n-max", str(SPECULATIVE_MOD_N_MAX),
            ])
        if qwen3next_profile:
            arguments.extend([
                "--load-mode", "mmap",
                "--lazy-mode", str(profile.get("lazy_mode") or "on"),
                "--cpu-moe",
            ])
            if moe_cache_mib:
                arguments.extend([
                    "--moe-cache-mib", str(moe_cache_mib),
                    "--moe-cache-cpu-share", str(moe_cache_cpu_share),
                ])
            if moe_cache_host_mib:
                arguments.extend(["--moe-cache-host-mib", str(moe_cache_host_mib)])
        content = "\n".join([
            UNIT_MARKER,
            "[Unit]",
            "Description=Local llama.cpp inference server (IAlocal)",
            *(
                ["StartLimitIntervalSec=300", "StartLimitBurst=3"]
                if resident_mode else []
            ),
            "RequiresMountsFor=" + _systemd_quote(_systemd_path(str(model_root))),
            "",
            "[Service]",
            "Type=simple",
            "WorkingDirectory=" + _systemd_path(str(self.build_dir)),
            "ExecStart=" + " ".join(_systemd_quote(value) for value in arguments),
            *(
                [
                    "ExecStartPre=" + " ".join(_systemd_quote(value) for value in (
                        sys.executable, str(Path(__file__).resolve()), "--resident-pre-start"
                    )),
                    "ExecStartPost=" + " ".join(_systemd_quote(value) for value in (
                        sys.executable, str(Path(__file__).resolve()), "--resident-post-start"
                    )),
                ]
                if resident_mode else []
            ),
            "Environment=HOME=" + _systemd_quote(str(self.home)),
            "Environment=IALOCAL_AI_ROOT=" + _systemd_quote(str(self.ai_root)),
            *(
                ["Environment=RADV_PERFTEST=" + _systemd_quote(str(profile.get("radv_perftest")))]
                if profile.get("radv_perftest") else []
            ),
            "Restart=on-failure" if resident_mode else "Restart=no",
            "RestartSec=5" if resident_mode else "RestartSec=0",
            "TimeoutStartSec=infinity",
            "TimeoutStopSec=35",
            "KillSignal=SIGINT",
            "NoNewPrivileges=yes",
            "PrivateTmp=yes",
            "ProtectSystem=full",
            "ProtectKernelTunables=yes",
            "ProtectKernelModules=yes",
            "ProtectHome=read-only",
            "RestrictSUIDSGID=yes",
            "LockPersonality=yes",
            "Nice=5",
            "CPUQuota=" + str(min(500, max(100, (os.cpu_count() or 2) * 40))) + "%",
            "MemoryHigh=" + self._systemd_memory_value(
                max(128 * 1024 * 1024, min(
                    int(profile.get("runtime_memory_high_bytes") or memory_max_bytes * 85 // 100)
                    if qwen3next_profile else memory_max_bytes * 85 // 100,
                    memory_max_bytes,
                ))
            ),
            "MemoryMax=" + self._systemd_memory_value(memory_max_bytes),
            "MemorySwapMax=" + (
                self._systemd_memory_value(int(profile.get("runtime_memory_swap_max_bytes") or 0))
                if int(profile.get("runtime_memory_swap_max_bytes") or 0) >= 128 * 1024 * 1024 else "0"
            ),
            "TasksMax=128",
            "LimitNOFILE=65536",
            "UMask=0077",
            "StandardOutput=journal",
            "StandardError=journal",
            "SyslogIdentifier=ialocal-llama-cpp",
            "ReadOnlyPaths=" + _systemd_quote(_systemd_path(str(model_root))),
            "ReadWritePaths=" + " ".join(_systemd_quote(str(path)) for path in (
                self.state_path.parent, self.log_path.parent
            )),
            *(
                ["[Install]", "WantedBy=default.target", ""]
                if resident_mode else [""]
            ),
        ])
        self._write_unit_file(self.unit_path, content, UNIT_MARKER)

    def start(
        self,
        first_shard_path: str | Path,
        roots: list[Path],
        *,
        context_size: int = 4096,
        gpu_layers: int = 0,
        moe_cache_mib: int = 0,
        moe_cache_cpu_share: float = 0.0,
        moe_cache_host_mib: int = 0,
        resident_mode: bool = False,
        speculative_mode: str = "off",
    ) -> dict[str, Any]:
        speculative_mode = _validate_speculative_mode(speculative_mode)
        if not isinstance(resident_mode, bool):
            raise ValueError("llama_invalid_resident_mode")
        if isinstance(context_size, bool) or not isinstance(context_size, int) or not 512 <= context_size <= 8192:
            raise ValueError("llama_invalid_context_size")
        if isinstance(gpu_layers, bool) or not isinstance(gpu_layers, int) or not 0 <= gpu_layers <= 256:
            raise ValueError("llama_invalid_gpu_layers")
        moe_cache_mib, moe_cache_cpu_share = self._validate_moe_cache_options(
            moe_cache_mib, moe_cache_cpu_share, gpu_layers
        )
        moe_cache_host_mib = self._validate_moe_cache_host_option(
            moe_cache_host_mib, moe_cache_mib, gpu_layers
        )
        if not self.server_binary.is_file() or not os.access(self.server_binary, os.X_OK):
            raise RuntimeError("llama_not_built")
        if not self.cli_binary.is_file() or not os.access(self.cli_binary, os.X_OK):
            raise RuntimeError("llama_not_built")
        if self._read_executor_marker() != UPSTREAM_COMMIT:
            raise RuntimeError("llama_runtime_revision_mismatch")
        if not self._systemd_available():
            raise RuntimeError("systemd_user_unavailable")
        if self._unit_conflict(self.unit_path, UNIT_MARKER):
            raise RuntimeError("llama_service_unit_conflict")
        if self._systemd_state(BUILD_UNIT_NAME) in {"activating", "active", "reloading"}:
            raise RuntimeError("llama_build_in_progress")
        service_state = self._systemd_state(UNIT_NAME)
        server_healthy = self._server_health()
        if server_healthy:
            if not self._unit_owned(self.unit_path, UNIT_MARKER):
                raise RuntimeError("llama_external_server_not_managed")
            if service_state != "active":
                raise RuntimeError("llama_external_server_not_managed")
        elif service_state in {"active", "activating", "reloading"}:
            raise RuntimeError("llama_runtime_start_in_progress")

        inspection = gguf_inspector.inspect_gguf_sharded_model(first_shard_path, roots)
        self._assert_chat_compatible_gguf(inspection, first_shard_path)
        model_root, selected = gguf_inspector._resolve_inside_roots(Path(first_shard_path), roots)
        first_name = str(inspection.get("first_shard") or selected.name)
        model_path = selected.parent / first_name
        model_root, model_path = gguf_inspector._resolve_inside_roots(model_path, roots)
        relative_path = model_path.relative_to(model_root).as_posix()
        if server_healthy:
            current = self._read_state()
            stat_payload = json.dumps(inspection.get("shards") or [], sort_keys=True, separators=(",", ":"))
            requested_fingerprint = hashlib.sha256(stat_payload.encode("utf-8")).hexdigest()
            same_model = (
                current.get("model_root_path") == str(model_root.resolve())
                and current.get("model_relative_path") == relative_path
                and current.get("context_size") == context_size
                and current.get("gpu_layers") == gpu_layers
                and int(current.get("moe_cache_mib") or 0) == moe_cache_mib
                and float(current.get("moe_cache_cpu_share") or 0.0) == moe_cache_cpu_share
                and int(current.get("moe_cache_host_mib") or 0) == moe_cache_host_mib
                and current.get("speculative_mode", "off") == speculative_mode
                and current.get("inventory_fingerprint") == requested_fingerprint
                and current.get("model_shards") == (inspection.get("shards") or [])
                and bool(current.get("resident_mode")) == resident_mode
                and (not resident_mode or self._resident_unit_is_enabled())
            )
            if same_model:
                return self.status()
            switching_active_model = True
        else:
            switching_active_model = False
        header = inspection.get("header") or {}
        native_context = header.get("context_length")
        if isinstance(native_context, int) and native_context > 0 and context_size > native_context:
            raise ValueError("llama_context_exceeds_native_limit")
        prerequisites = self.build_prerequisites()
        state = self._read_state()
        build_backend = state.get("build_backend", prerequisites["backend"])
        if gpu_layers and build_backend != "vulkan":
            raise RuntimeError("llama_vulkan_build_required")
        preflight = self._capacity_preflight(
            inspection, context_size, gpu_layers, prerequisites,
            moe_cache_mib=moe_cache_mib, moe_cache_cpu_share=moe_cache_cpu_share,
            moe_cache_host_mib=moe_cache_host_mib,
        )
        preflight = _apply_speculative_capacity_reserve(preflight, speculative_mode)
        if preflight.get("status") == "pressure":
            raise RuntimeError("llama_adaptive_capacity_pressure")
        if preflight.get("execution_profile") == "qwen3next_mmap_cpu_moe_demand_paged":
            if state.get("build_patch_version") != QWEN3NEXT_PATCH_VERSION:
                raise RuntimeError("llama_qwen3next_patch_rebuild_required")
        if switching_active_model:
            self._disable_resident_unit()
            stopped = self._systemctl("stop", UNIT_NAME, timeout=35.0)
            if stopped.returncode != 0:
                raise RuntimeError("llama_systemd_stop_failed")
            self._write_state(
                "built",
                last_smoke_test={"status": "not_run", "reason": "model_identity_or_configuration_changed"},
            )
        self._write_runtime_unit(
            model_path, roots, context_size, gpu_layers,
            preflight["runtime_memory_max_bytes"], execution_plan=preflight,
            resident_mode=resident_mode,
        )
        if self._systemctl("daemon-reload").returncode != 0:
            raise RuntimeError("llama_systemd_reload_failed")

        stat_payload = json.dumps(inspection.get("shards") or [], sort_keys=True, separators=(",", ":"))
        stat_fingerprint = hashlib.sha256(stat_payload.encode("utf-8")).hexdigest()
        model_id = self.model_id_for(model_root, relative_path)
        self._write_state(
            "starting", model_root_path=str(model_root.resolve()),
            model_relative_path=relative_path, model_id=model_id,
            model_name=str(header.get("name") or model_path.stem),
            model_architecture=str(header.get("architecture") or ""),
            model_total_size_bytes=int(inspection.get("total_size_bytes") or 0),
            model_shards=inspection.get("shards") or [],
            inventory_fingerprint=stat_fingerprint,
            context_size=context_size, gpu_layers=gpu_layers,
            moe_cache_mib=moe_cache_mib, moe_cache_cpu_share=moe_cache_cpu_share,
            moe_cache_host_mib=moe_cache_host_mib,
            speculative_mode=speculative_mode,
            capacity_preflight=preflight,
            execution_profile=str(preflight.get("execution_profile") or "generic_gguf_resident"),
            last_smoke_test={"status": "not_run", "model_relative_path": relative_path},
            autostart=False,
            resident_mode=resident_mode,
            resident_enabled=False,
            resident_enable_error="",
            resident_enabled_at=0,
            last_warmup={"status": "pending" if resident_mode else "not_requested"},
        )
        started = self._systemctl("--no-block", "start", UNIT_NAME, timeout=8.0)
        if started.returncode != 0:
            detail = " ".join(part for part in (started.stderr, started.stdout) if part).strip()
            self._write_state(
                "built",
                last_smoke_test={"status": "not_run", "reason": "systemd_start_failed"},
                last_warmup={"status": "failed", "error": "llama_systemd_start_failed"},
                resident_enabled=False, autostart=False,
            )
            raise RuntimeError("llama_systemd_start_failed:" + detail[:160])
        return self.status()

    def stop(self) -> dict[str, Any]:
        if not self._systemd_available():
            raise RuntimeError("systemd_user_unavailable")
        if not self._unit_owned(self.unit_path, UNIT_MARKER):
            raise RuntimeError("llama_service_not_managed")
        self._disable_resident_unit()
        result = self._systemctl("stop", UNIT_NAME, timeout=35.0)
        if result.returncode != 0:
            raise RuntimeError("llama_systemd_stop_failed")
        self._write_state(
            "built", service_stopped_at=int(time.time()),
            last_smoke_test={"status": "not_run", "reason": "runtime_stopped"},
            last_warmup={"status": "not_run", "reason": "runtime_stopped"},
            resident_mode=False, resident_enabled=False, resident_enable_error="", autostart=False,
        )
        return self.status()

    def _resident_pre_start(self) -> int:
        """Invalidate prior-session readiness before systemd starts a resident model."""
        state = self._read_state()
        if state.get("resident_mode") is not True:
            return 0
        state["last_smoke_test"] = {
            "status": "not_run",
            "reason": "resident_session_start",
            "backend": "llama.cpp",
            "local_only": True,
        }
        state["last_warmup"] = {
            "status": "pending",
            "reason": "resident_session_start",
        }
        state["resident_enable_error"] = ""
        state["resident_enabled"] = self._resident_unit_is_enabled()
        state["autostart"] = state["resident_enabled"]
        state["resident_session_started_at"] = int(time.time())
        _atomic_json(self.state_path, state)
        return 0

    def _resident_post_start(self) -> int:
        """Wait for the loopback server, then validate and prewarm this session."""
        state = self._read_state()
        if state.get("resident_mode") is not True:
            return 0
        deadline = time.monotonic() + 15 * 60
        while time.monotonic() < deadline:
            if self._server_health():
                break
            time.sleep(1.0)
        else:
            latest = self._read_state()
            latest["last_smoke_test"] = {
                "status": "failed",
                "error": "llama_resident_health_timeout",
                "validated_at": int(time.time()),
                "backend": "llama.cpp",
                "local_only": True,
            }
            latest["last_warmup"] = {
                "status": "failed",
                "error": "llama_resident_health_timeout",
                "completed_at": int(time.time()),
                "backend": "llama.cpp",
                "local_only": True,
            }
            _atomic_json(self.state_path, latest)
            # Keep the process alive for diagnostics; StartLimit protects only
            # genuine process crashes, not a slow or temporarily unhealthy model.
            return 0
        try:
            self.smoke_test()
        except Exception:
            # smoke_test persists the detailed failure state. Do not make a
            # transient warm-up failure restart a healthy inference process.
            return 0
        return 0

    def warmup(self, timeout: float | None = None) -> dict[str, Any]:
        """Prime a bounded inference path and record latency without storing content."""
        current = self._read_state()
        relative_path = str(current.get("model_relative_path") or "")
        model_id = str(current.get("model_id") or "")
        smoke = current.get("last_smoke_test") if isinstance(current.get("last_smoke_test"), dict) else {}

        def persist_failure(reason: str, started_ns: int) -> dict[str, Any]:
            result = {
                "status": "failed",
                "model_id": model_id,
                "model_relative_path": relative_path,
                "error": reason,
                "duration_ms": round((time.perf_counter_ns() - started_ns) / 1_000_000, 3),
                "completed_at": int(time.time()),
                "backend": "llama.cpp",
                "local_only": True,
            }
            latest = self._read_state()
            latest["last_warmup"] = result
            latest["resident_enabled"] = self._resident_unit_is_enabled()
            latest["autostart"] = latest["resident_enabled"]
            _atomic_json(self.state_path, latest)
            return result

        started_ns = time.perf_counter_ns()
        if not relative_path or not model_id:
            return persist_failure("llama_model_not_active", started_ns)
        if smoke.get("status") != "passed" or smoke.get("model_id") != model_id:
            return persist_failure("llama_smoke_test_required_before_warmup", started_ns)
        if not self._unit_owned(self.unit_path, UNIT_MARKER) or self._systemd_state(UNIT_NAME) not in {"active", "activating"}:
            return persist_failure("llama_runtime_not_managed", started_ns)
        if not self._server_health():
            return persist_failure("llama_server_not_healthy", started_ns)

        execution_profile = str(current.get("execution_profile") or "")
        if timeout is None:
            timeout = (
                QWEN3NEXT_SMOKE_TEST_TIMEOUT_SECONDS
                if execution_profile == "qwen3next_mmap_cpu_moe_demand_paged"
                else SMOKE_TEST_DEFAULT_TIMEOUT_SECONDS
            )
        payload = {
            "model": "local",
            "messages": [{
                "role": "user",
                "content": "Escreva uma função Python soma(a, b) que retorne a soma de dois inteiros. Responda apenas com código.",
            }],
            "temperature": 0,
            "max_tokens": 8,
            "stream": True,
        }
        request = urllib.request.Request(
            self.base_url + "/v1/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
            method="POST",
        )
        first_fragment_ns: int | None = None
        has_content = False
        completion_tokens: int | None = None
        try:
            with self._opener.open(request, timeout=timeout) as response:
                for raw_line in response:
                    if len(raw_line) > 65536:
                        return persist_failure("llama_warmup_event_too_large", started_ns)
                    try:
                        line = raw_line.decode("utf-8", errors="strict").strip()
                    except UnicodeDecodeError:
                        return persist_failure("llama_warmup_response_invalid", started_ns)
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data:
                        continue
                    if data == "[DONE]":
                        break
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError:
                        return persist_failure("llama_warmup_response_invalid", started_ns)
                    if not isinstance(event, dict):
                        continue
                    usage = event.get("usage")
                    if isinstance(usage, dict):
                        value = usage.get("completion_tokens")
                        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                            completion_tokens = value
                    choices = event.get("choices")
                    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
                        continue
                    delta = choices[0].get("delta")
                    piece = delta.get("content", "") if isinstance(delta, dict) else ""
                    if isinstance(piece, list):
                        piece = "".join(
                            str(part.get("text") or "")
                            for part in piece if isinstance(part, dict)
                        )
                    if isinstance(piece, str) and piece:
                        has_content = True
                        if first_fragment_ns is None:
                            first_fragment_ns = time.perf_counter_ns()
        except urllib.error.HTTPError as exc:
            return persist_failure("llama_warmup_http_" + str(int(exc.code)), started_ns)
        except (TimeoutError, OSError, urllib.error.URLError):
            return persist_failure("llama_warmup_connection_or_timeout", started_ns)

        completed_ns = time.perf_counter_ns()
        if not has_content or first_fragment_ns is None:
            return persist_failure("llama_warmup_empty_response", started_ns)

        result = {
            "status": "passed",
            "model_id": model_id,
            "model_relative_path": relative_path,
            "first_fragment_ms": round((first_fragment_ns - started_ns) / 1_000_000, 3),
            "duration_ms": round((completed_ns - started_ns) / 1_000_000, 3),
            "completion_tokens": completion_tokens,
            "completed_at": int(time.time()),
            "backend": "llama.cpp",
            "local_only": True,
            "content_persisted": False,
        }
        latest = self._read_state()
        latest["last_warmup"] = result
        latest["resident_enabled"] = False
        latest["autostart"] = False

        if latest.get("resident_mode") is True:
            if self._resident_unit_is_enabled():
                enabled, error = True, ""
            else:
                enabled, error = self._enable_resident_unit()
            latest["resident_enabled"] = enabled
            latest["autostart"] = enabled
            latest["resident_enabled_at"] = int(time.time()) if enabled else 0
            latest["resident_enable_error"] = error
        _atomic_json(self.state_path, latest)
        return {
            **result,
            "resident_enabled": bool(latest.get("resident_enabled")),
            "resident_enable_error": str(latest.get("resident_enable_error") or ""),
        }

    def smoke_test(self, timeout: float | None = None) -> dict[str, Any]:
        if not self._unit_owned(self.unit_path, UNIT_MARKER) or self._systemd_state(UNIT_NAME) not in {"active", "activating"}:
            raise RuntimeError("llama_runtime_not_managed")
        if not self._server_health():
            raise RuntimeError("llama_server_not_healthy")
        current = self._read_state()
        relative_path = str(current.get("model_relative_path") or "")
        model_id = str(current.get("model_id") or "")
        model_name = str(current.get("model_name") or relative_path)
        execution_profile = str(current.get("execution_profile") or "")
        if timeout is None:
            timeout = (
                QWEN3NEXT_SMOKE_TEST_TIMEOUT_SECONDS
                if execution_profile == "qwen3next_mmap_cpu_moe_demand_paged"
                else SMOKE_TEST_DEFAULT_TIMEOUT_SECONDS
            )

        def fail(reason: str) -> None:
            current["last_smoke_test"] = {
                "status": "failed",
                "model_id": model_id,
                "model_relative_path": relative_path,
                "model": model_name,
                "error": reason,
                "validated_at": int(time.time()),
                "backend": "llama.cpp",
                "local_only": True,
            }
            _atomic_json(self.state_path, current)
            raise RuntimeError(reason)

        payload = {
            "model": "local",
            "messages": [{
                "role": "user",
                "content": "Responda somente: OK",
            }],
            "temperature": 0,
            "max_tokens": 2,
            "stream": False,
        }
        request = urllib.request.Request(
            self.base_url + "/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=timeout) as response:
                result = json.loads(response.read(1024 * 1024).decode("utf-8"))
        except urllib.error.HTTPError as exc:
            fail("llama_smoke_test_http_" + str(int(exc.code)))
        except TimeoutError:
            fail("llama_smoke_test_timeout")
        except (OSError, urllib.error.URLError):
            fail("llama_smoke_test_connection_failed")
        except (UnicodeError, json.JSONDecodeError):
            fail("llama_smoke_test_response_invalid")
        try:
            content = result["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            fail("llama_smoke_test_response_invalid")
        if not isinstance(content, str) or not content.strip():
            fail("llama_smoke_test_empty_response")

        state = {
            "status": "passed",
            "model_id": model_id,
            "model_relative_path": relative_path,
            "model": model_name,
            "response": content[:240],
            "instruction_followed": content.strip() == "OK",
            "validated_at": int(time.time()),
            "backend": "llama.cpp",
            "local_only": True,
        }
        current["last_smoke_test"] = state
        _atomic_json(self.state_path, current)

        warmup_result: dict[str, Any] | None = None
        if current.get("resident_mode") is True:
            warmup_result = self.warmup(timeout=timeout)
            if warmup_result.get("status") != "passed":
                # Keep the user-selected session target enabled for a later retry.
                # The model remains diagnosable, but is not marked resident-ready.
                latest = self._read_state()
                latest["resident_enabled"] = self._resident_unit_is_enabled()
                latest["resident_enable_error"] = str(warmup_result.get("error") or "llama_warmup_failed")
                latest["autostart"] = latest["resident_enabled"]
                _atomic_json(self.state_path, latest)

        latest = self._read_state()
        response_state = {
            **state,
            "last_warmup": latest.get("last_warmup", {"status": "not_requested"}),
            "resident_mode": bool(latest.get("resident_mode")),
            "resident_enabled": bool(latest.get("resident_enabled")),
            "resident_enable_error": str(latest.get("resident_enable_error") or ""),
        }
        return response_state

    @model_runtime_lifecycle.generation_leased
    def chat_completion(
        self, model_id: str, messages: list[dict[str, str]], *,
        think: bool = False, on_chunk: Any = None, on_wait: Any = None,
        timeout: float = 180.0, max_tokens: int | None = None,
        sampling_options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        state = self._read_state()
        relative_path = str(state.get("model_relative_path") or "")
        expected_model_id = str(state.get("model_id") or "")
        if not relative_path or not expected_model_id or model_id != expected_model_id:
            raise FileNotFoundError("llama_model_not_active")
        smoke = state.get("last_smoke_test") if isinstance(state.get("last_smoke_test"), dict) else {}
        if (
            smoke.get("status") != "passed"
            or smoke.get("model_relative_path") != relative_path
            or smoke.get("model_id") != expected_model_id
        ):
            raise RuntimeError("llama_model_not_validated")
        if not self._unit_owned(self.unit_path, UNIT_MARKER) or self._systemd_state(UNIT_NAME) != "active":
            raise ConnectionError("llama_runtime_unavailable")
        if not self._server_health():
            raise ConnectionError("llama_runtime_unavailable")
        if not isinstance(messages, list) or not 1 <= len(messages) <= 40:
            raise ValueError("invalid_messages")
        normalized: list[dict[str, str]] = []
        total_bytes = 0
        for message in messages:
            if not isinstance(message, dict):
                raise ValueError("invalid_message")
            role, content = message.get("role"), message.get("content")
            if role not in {"system", "user", "assistant"} or not isinstance(content, str) or not content.strip():
                raise ValueError("invalid_message")
            encoded_size = len(content.encode("utf-8"))
            if encoded_size > 131072:
                raise ValueError("message_too_large")
            total_bytes += encoded_size
            if total_bytes > 524288:
                raise ValueError("conversation_too_large")
            normalized.append({"role": role, "content": content})
        if normalized[-1]["role"] != "user":
            raise ValueError("last_message_must_be_user")
        requested_max_tokens = 1024 if max_tokens is None else max_tokens
        if (isinstance(requested_max_tokens, bool)
                or not isinstance(requested_max_tokens, int)
                or not 1 <= requested_max_tokens <= 6144):
            raise ValueError("llama_invalid_output_budget")
        raw_context_size = state.get("context_size", 2048)
        if isinstance(raw_context_size, bool) or not isinstance(raw_context_size, int):
            raise RuntimeError("llama_context_configuration_invalid")
        if not 512 <= raw_context_size <= 8192:
            raise RuntimeError("llama_context_configuration_invalid")
        # The active systemd runtime owns the context size. Bound generation by
        # both that configured window and the shared adapter's hard output ceiling.
        effective_max_tokens = min(requested_max_tokens, 6144, raw_context_size // 2)
        context_plan = chat_context_budget.plan_chat_context(
            normalized,
            context_tokens=raw_context_size,
            output_tokens=effective_max_tokens,
        )
        payload = {
            "model": "local",
            "messages": normalized,
            "temperature": 0.2,
            "max_tokens": effective_max_tokens,
            "stream": on_chunk is not None,
        }
        if sampling_options is not None:
            if not isinstance(sampling_options, dict):
                raise ValueError("llama_invalid_sampling_options")
            allowed_sampling = {"temperature", "top_p", "seed", "stop"}
            unsupported_sampling = set(sampling_options).difference(allowed_sampling)
            if unsupported_sampling:
                raise ValueError("llama_unsupported_sampling_options:" + ",".join(sorted(unsupported_sampling)))
            if "temperature" in sampling_options:
                temperature = sampling_options["temperature"]
                if isinstance(temperature, bool) or not isinstance(temperature, (int, float)) or not math.isfinite(float(temperature)) or not 0.0 <= float(temperature) <= 2.0:
                    raise ValueError("llama_invalid_temperature")
                payload["temperature"] = float(temperature)
            if "top_p" in sampling_options:
                top_p = sampling_options["top_p"]
                if isinstance(top_p, bool) or not isinstance(top_p, (int, float)) or not math.isfinite(float(top_p)) or not 0.0 < float(top_p) <= 1.0:
                    raise ValueError("llama_invalid_top_p")
                payload["top_p"] = float(top_p)
            if "seed" in sampling_options:
                seed = sampling_options["seed"]
                if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2**31 - 1:
                    raise ValueError("llama_invalid_seed")
                payload["seed"] = seed
            if "stop" in sampling_options:
                stop = sampling_options["stop"]
                if isinstance(stop, str) and stop:
                    payload["stop"] = [stop]
                elif isinstance(stop, list) and 1 <= len(stop) <= 4 and all(isinstance(item, str) and item for item in stop):
                    payload["stop"] = stop
                else:
                    raise ValueError("llama_invalid_stop_sequences")
        if think:
            payload["chat_template_kwargs"] = {"enable_thinking": True}
        if on_chunk is not None:
            payload["stream_options"] = {"include_usage": True}
        request_started_ns = time.perf_counter_ns()
        if not _CHAT_ADMISSION.acquire(blocking=False):
            raise RuntimeError("llama_runtime_busy")
        slot_acquired = False
        slot_acquired_ns = 0
        first_fragment_ns: int | None = None
        first_activity_ns: int | None = None
        completed_ns = 0
        chunks: list[str] = []
        thinking_chunks: list[str] = []
        usage: dict[str, Any] = {}
        result: dict[str, Any] = {}
        try:
            slot_acquired = _CHAT_SLOT.acquire(blocking=False)
            if not slot_acquired:
                if on_wait is not None:
                    on_wait()
                slot_acquired = _CHAT_SLOT.acquire(timeout=_CHAT_QUEUE_WAIT_SECONDS)
                if not slot_acquired:
                    raise RuntimeError("llama_runtime_busy")
            slot_acquired_ns = time.perf_counter_ns()
            request = urllib.request.Request(
                self.base_url + "/v1/chat/completions",
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json", "Accept": "text/event-stream" if on_chunk else "application/json"},
                method="POST",
            )
            with self._opener.open(request, timeout=timeout) as response:
                if on_chunk is None:
                    raw = response.read(8_000_001)
                    if len(raw) > 8_000_000:
                        raise RuntimeError("llama_chat_response_too_large")
                    result = json.loads(raw.decode("utf-8"))
                    choices = result.get("choices") if isinstance(result, dict) else None
                    message = choices[0].get("message") if isinstance(choices, list) and choices else None
                    content = message.get("content") if isinstance(message, dict) else None
                    if isinstance(content, list):
                        content = "".join(
                            str(part.get("text") or "") for part in content if isinstance(part, dict)
                        )
                    reasoning = message.get("reasoning_content", message.get("reasoning", "")) if isinstance(message, dict) else ""
                    if isinstance(reasoning, str) and reasoning:
                        thinking_chunks.append(reasoning)
                    if not isinstance(content, str) or not content.strip():
                        raise RuntimeError("llama_chat_empty_response")
                    chunks.append(content)
                else:
                    completed = False
                    while True:
                        line = response.readline(1_000_001)
                        if not line:
                            break
                        if len(line) > 1_000_000:
                            raise RuntimeError("llama_chat_stream_line_too_large")
                        stripped = line.decode("utf-8", errors="strict").strip()
                        if not stripped.startswith("data:"):
                            continue
                        data = stripped[5:].strip()
                        if data == "[DONE]":
                            completed = True
                            break
                        try:
                            event = json.loads(data)
                        except json.JSONDecodeError:
                            raise RuntimeError("llama_chat_invalid_stream") from None
                        if not isinstance(event, dict):
                            continue
                        event_usage = event.get("usage")
                        if isinstance(event_usage, dict):
                            usage = event_usage
                        choices = event.get("choices")
                        if not isinstance(choices, list) or not choices:
                            continue
                        delta = choices[0].get("delta") or {}
                        reasoning_piece = (
                            delta.get("reasoning_content", delta.get("reasoning", ""))
                            if isinstance(delta, dict) else ""
                        )
                        if isinstance(reasoning_piece, str) and reasoning_piece:
                            now_ns = time.perf_counter_ns()
                            thinking_chunks.append(reasoning_piece)
                            phase = "first_activity" if first_activity_ns is None else None
                            if first_activity_ns is None:
                                first_activity_ns = now_ns
                            on_chunk(reasoning_piece, {
                                "channel": "thinking",
                                **({"phase": phase, "first_activity_ms": round((now_ns - slot_acquired_ns) / 1_000_000, 1)} if phase else {}),
                            })
                        piece = delta.get("content", "") if isinstance(delta, dict) else ""
                        if isinstance(piece, list):
                            piece = "".join(str(part.get("text") or "") for part in piece if isinstance(part, dict))
                        if isinstance(piece, str) and piece:
                            now_ns = time.perf_counter_ns()
                            chunks.append(piece)
                            if first_fragment_ns is None:
                                first_fragment_ns = now_ns
                                on_chunk(piece, {
                                    "phase": "first_fragment",
                                    "first_fragment_ms": round((first_fragment_ns - slot_acquired_ns) / 1_000_000, 1),
                                    "queue_wait_ms": round((slot_acquired_ns - request_started_ns) / 1_000_000, 1),
                                })
                            else:
                                on_chunk(piece, None)
                    if not completed:
                        raise RuntimeError("llama_chat_stream_incomplete")
                    content = "".join(chunks)
                    if not content.strip():
                        raise RuntimeError("llama_chat_empty_response")
            completed_ns = time.perf_counter_ns()
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read(2048).decode("utf-8", errors="replace")
            except OSError:
                detail = ""
            raise RuntimeError("llama_chat_http_error:" + detail[:160]) from None
        except (BrokenPipeError, ConnectionResetError):
            raise
        except (OSError, urllib.error.URLError, TimeoutError, UnicodeError, json.JSONDecodeError):
            raise RuntimeError("llama_chat_request_failed") from None
        finally:
            if slot_acquired:
                _CHAT_SLOT.release()
            _CHAT_ADMISSION.release()
        if completed_ns <= 0:
            completed_ns = time.perf_counter_ns()
        result_usage = result.get("usage") if isinstance(result.get("usage"), dict) else {}
        prompt_eval_count = int(usage.get("prompt_tokens") or result_usage.get("prompt_tokens") or 0)
        eval_count = int(usage.get("completion_tokens") or result_usage.get("completion_tokens") or 0)
        request_duration_ms = max(0.0, (completed_ns - request_started_ns) / 1_000_000)
        queue_wait_ms = max(0.0, (slot_acquired_ns - request_started_ns) / 1_000_000) if slot_acquired_ns else 0.0
        first_fragment_ms = (
            max(0.0, (first_fragment_ns - slot_acquired_ns) / 1_000_000)
            if first_fragment_ns is not None and slot_acquired_ns else None
        )
        generation_duration_ms = (
            max(0.0, (completed_ns - first_fragment_ns) / 1_000_000)
            if first_fragment_ns is not None else None
        )
        generation_rate = (
            round(eval_count / (generation_duration_ms / 1000.0), 3)
            if eval_count > 0 and generation_duration_ms is not None and generation_duration_ms > 0
            else None
        )
        total_duration_ns = max(0, completed_ns - slot_acquired_ns) if slot_acquired_ns else 0
        if on_chunk is not None:
            on_chunk("", {
                "phase": "complete",
                "eval_count": eval_count,
                "prompt_eval_count": prompt_eval_count,
                "total_duration_ns": total_duration_ns,
                "queue_wait_ms": round(queue_wait_ms, 1),
                "first_fragment_ms": round(first_fragment_ms, 1) if first_fragment_ms is not None else None,
                "generation_duration_ms": round(generation_duration_ms, 1) if generation_duration_ms is not None else None,
                "request_duration_ms": round(request_duration_ms, 1),
                "observed_output_tokens_per_second": generation_rate,
            })
        return {
            "model": model_id,
            "content": "".join(chunks),
            "thinking": "".join(thinking_chunks),
            "context_plan": context_plan,
            "prompt_eval_count": prompt_eval_count,
            "eval_count": eval_count,
            "done_reason": "",
            "total_duration_ns": total_duration_ns,
            "queue_wait_ms": round(queue_wait_ms, 1),
            "first_fragment_ms": round(first_fragment_ms, 1) if first_fragment_ms is not None else None,
            "generation_duration_ms": round(generation_duration_ms, 1) if generation_duration_ms is not None else None,
            "request_duration_ms": round(request_duration_ms, 1),
            "observed_output_tokens_per_second": generation_rate,
        }

    def _build_worker_cli(self) -> int:
        if len(sys.argv) <= 1:
            return 0
        manager = LlamaCppRuntimeManager()
        if sys.argv[1] == "--build-worker":
            return manager.build_worker()
        if sys.argv[1] == "--resident-pre-start":
            return manager._resident_pre_start()
        if sys.argv[1] == "--resident-post-start":
            return manager._resident_post_start()
        return 2


def _build_worker_main() -> int:
    return LlamaCppRuntimeManager()._build_worker_cli()


if __name__ == "__main__":
    raise SystemExit(_build_worker_main())
