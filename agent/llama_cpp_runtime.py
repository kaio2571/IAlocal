"""Pinned, resource-bounded llama.cpp build and local GGUF runtime manager.

The manager builds only llama-cli and llama-server from a pinned upstream
commit. Build and inference are explicit actions; the server binds to loopback,
has no autostart target, and accepts only local GGUF paths that pass capacity
preflight. Host packages are never installed and sudo is never invoked.
"""
from __future__ import annotations

import ctypes.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import gguf_inspector

UPSTREAM_REPOSITORY = "https://github.com/ggml-org/llama.cpp.git"
UPSTREAM_TAG = "v1.1.1"
UPSTREAM_COMMIT = "1579b02545274244eb159d204218d8dfab37baf0"
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8085
UNIT_NAME = "ialocal-llama-cpp.service"
BUILD_UNIT_NAME = "ialocal-llama-cpp-build.service"
UNIT_MARKER = "# Managed by IAlocal llama.cpp Runtime. Do not edit directly."
BUILD_UNIT_MARKER = "# Managed by IAlocal llama.cpp Builder. Do not edit directly."
BUILD_PARALLELISM = 1
BUILD_MEMORY_HIGH = "3G"
BUILD_MEMORY_MAX = "4G"
RUNTIME_MEMORY_HIGH = "4G"
RUNTIME_MEMORY_MAX = "6G"
SOFTWARE_VULKAN_RE = re.compile(r"llvmpipe|lavapipe|swiftshader|software(?:\s+rasterizer)?", re.I)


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
        self, name: str, args: list[str], timeout: float = 5.0, max_output: int = 4096
    ) -> tuple[bool, str]:
        executable = shutil.which(name, path=self.environ.get("PATH"))
        if not executable:
            return False, ""
        try:
            result = subprocess.run(
                [executable, *args], capture_output=True, text=True, timeout=timeout,
                check=False, env=self.environ,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False, ""
        output = "\n".join(part for part in (result.stdout, result.stderr) if part).strip()
        return result.returncode == 0, output[:max_output]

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
        devices = [
            line.split("=", 1)[1].strip()[:240]
            for line in summary.splitlines()
            if line.strip().startswith("deviceName") and "=" in line
            and not SOFTWARE_VULKAN_RE.search(line.split("=", 1)[1])
        ]
        return {
            "ready": bool(header and loader and glslc_ok and info_ok and devices),
            "headers": header,
            "loader": loader,
            "glslc": glslc_ok,
            "vulkaninfo": info_ok,
            "devices": devices[:8],
        }

    def build_prerequisites(self) -> dict[str, Any]:
        checks: list[dict[str, Any]] = []
        for name, args in (
            ("git", ["--version"]),
            ("cmake", ["--version"]),
            ("cc", ["--version"]),
            ("c++", ["--version"]),
        ):
            ok, detail = self._check_command(name, args)
            if name == "cmake" and ok:
                match = re.search(r"cmake version ([0-9]+)\.([0-9]+)", detail)
                if not match or (int(match.group(1)), int(match.group(2))) < (3, 14):
                    ok = False
            checks.append({"name": name, "ok": ok, "detail": detail[:240]})
        has_ninja = bool(shutil.which("ninja", path=self.environ.get("PATH")))
        build_tool = "ninja" if has_ninja else "make"
        generator = "Ninja" if has_ninja else "Unix Makefiles"
        tool_ok, tool_detail = self._check_command(build_tool, ["--version"])
        checks.append({"name": build_tool, "ok": tool_ok, "detail": tool_detail[:240]})
        vulkan = self._vulkan_snapshot()
        for key in ("headers", "loader", "glslc", "vulkaninfo"):
            checks.append({"name": "vulkan-" + key, "ok": bool(vulkan[key]), "detail": key})
        checks.append({
            "name": "vulkan-gpu", "ok": bool(vulkan["devices"]),
            "detail": ", ".join(vulkan["devices"][:3]) or "GPU física não detectada",
        })
        base_ready = all(item["ok"] for item in checks if not item["name"].startswith("vulkan-"))
        backend = "vulkan" if vulkan["ready"] else "cpu"
        missing = [item["name"] for item in checks if not item["ok"]]
        return {
            "ready": base_ready,
            "backend": backend,
            "vulkan_ready": bool(vulkan["ready"]),
            "vulkan_devices": vulkan["devices"],
            "checks": checks,
            "missing": missing,
            "parallelism": BUILD_PARALLELISM,
            "generator": generator,
            "package_hints": {
                "arch": "base-devel git cmake vulkan-headers vulkan-icd-loader shaderc vulkan-tools",
                "debian": "build-essential git cmake libvulkan-dev glslc vulkan-tools",
                "fedora": "gcc-c++ git cmake vulkan-headers vulkan-loader-devel shaderc vulkan-tools",
            },
            "note": "Dependências são apenas diagnosticadas; o IAlocal não executa sudo nem instala pacotes do sistema.",
        }

    @staticmethod
    def _memory_snapshot() -> dict[str, int]:
        available = total = 0
        try:
            for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
                if line.startswith("MemAvailable:"):
                    available = int(line.split()[1]) * 1024
                elif line.startswith("MemTotal:"):
                    total = int(line.split()[1]) * 1024
        except (OSError, ValueError, IndexError):
            try:
                page = os.sysconf("SC_PAGE_SIZE")
                available = int(os.sysconf("SC_AVPHYS_PAGES")) * int(page)
                total = int(os.sysconf("SC_PHYS_PAGES")) * int(page)
            except (ValueError, OSError, AttributeError):
                pass
        return {"available_bytes": available, "total_bytes": total}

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
        state.update(values)
        state.update({
            "status": status,
            "upstream_tag": UPSTREAM_TAG,
            "upstream_commit": UPSTREAM_COMMIT,
            "updated_at": int(time.time()),
        })
        _atomic_json(self.state_path, state)

    def _systemd_state(self, unit_name: str) -> str:
        try:
            result = self._systemctl("show", unit_name, "--property=ActiveState", "--value")
        except RuntimeError:
            return "unavailable"
        return (result.stdout or "").strip() if result.returncode == 0 else "inactive"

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

    def status(self) -> dict[str, Any]:
        prerequisites = self.build_prerequisites()
        state = self._read_state()
        systemd = self._systemd_available()
        unit_owned = self._unit_owned(self.unit_path, UNIT_MARKER)
        build_unit_owned = self._unit_owned(self.build_unit_path, BUILD_UNIT_MARKER)
        unit_conflict = self._unit_conflict(self.unit_path, UNIT_MARKER)
        build_unit_conflict = self._unit_conflict(self.build_unit_path, BUILD_UNIT_MARKER)
        build_active = state.get("status") == "building"
        if systemd and build_unit_owned:
            build_active = build_active or self._systemd_state(BUILD_UNIT_NAME) in {"activating", "active", "reloading"}
        service_active = bool(systemd and unit_owned and self._systemd_state(UNIT_NAME) in {"activating", "active", "reloading"})
        server_healthy = self._server_health()
        binaries_ready = all(
            path.is_file() and os.access(path, os.X_OK)
            for path in (self.server_binary, self.cli_binary)
        )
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
        elif build_unit_conflict:
            reason = "llama_build_unit_conflict"
        elif not prerequisites["ready"]:
            reason = "llama_build_prerequisites_missing"
        elif not systemd:
            reason = "systemd_user_unavailable"
        elif not binaries_ready:
            reason = state.get("error") or "llama_not_built"
        return {
            "backend": "llama.cpp",
            "upstream_tag": UPSTREAM_TAG,
            "upstream_commit": UPSTREAM_COMMIT,
            "server_url": self.base_url,
            "available": server_healthy,
            "managed": unit_owned,
            "service_active": service_active,
            "build_active": build_active,
            "build_status": state.get("status", "not_installed"),
            "build_error": state.get("error", ""),
            "build_log": self.log_path.name if self.log_path.exists() else "",
            "binary_ready": binaries_ready,
            "server_binary": str(self.server_binary) if binaries_ready else "",
            "cli_binary": str(self.cli_binary) if binaries_ready else "",
            "build_backend": state.get("build_backend", prerequisites["backend"]),
            "build_generator": state.get("build_generator", prerequisites.get("generator", "")),
            "vulkan_devices": prerequisites["vulkan_devices"],
            "memory": self._memory_snapshot(),
            "can_build": prerequisites["ready"] and systemd and not build_active and not build_unit_conflict,
            "can_start": binaries_ready and systemd and not service_active and not server_healthy and not unit_conflict,
            "can_stop": service_active and unit_owned,
            "can_smoke_test": server_healthy,
            "missing_dependencies": prerequisites["missing"],
            "prerequisite_checks": prerequisites["checks"],
            "parallelism": BUILD_PARALLELISM,
            "state": runtime_state,
            "reason": reason,
            "last_model": state.get("model_relative_path", ""),
            "last_context_size": state.get("context_size"),
            "last_gpu_layers": state.get("gpu_layers"),
            "version": state.get("version", ""),
        }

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
        if not self._systemd_available():
            raise RuntimeError("systemd_user_unavailable")
        if self._unit_conflict(self.build_unit_path, BUILD_UNIT_MARKER):
            raise RuntimeError("llama_build_unit_conflict")
        if self._systemctl("is-active", "--quiet", BUILD_UNIT_NAME).returncode == 0:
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
        elif self.marker_path.read_text(encoding="ascii").strip() != UPSTREAM_COMMIT:
            raise RuntimeError("llama_executor_marker_mismatch")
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
            "WorkingDirectory=" + _systemd_quote(_systemd_path(str(self.executor_root))),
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
            "MemoryHigh=" + BUILD_MEMORY_HIGH,
            "MemoryMax=" + BUILD_MEMORY_MAX,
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

    def build_worker(self) -> int:
        for path in (self.executor_root, self.source_dir, self.build_dir, self.log_path.parent, self.state_path.parent):
            _reject_symlink_components(path, "llama_executor_path_unsafe")
        self.log_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.state_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._write_state("building", log_file=str(self.log_path))
        try:
            if not self.marker_path.is_file() or self.marker_path.is_symlink():
                raise RuntimeError("llama_executor_marker_unsafe")
            if self.marker_path.read_text(encoding="ascii").strip() != UPSTREAM_COMMIT:
                raise RuntimeError("llama_executor_marker_mismatch")
            if self.source_dir.exists():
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
            worktree = subprocess.run(
                ["git", "-C", str(self.source_dir), "status", "--porcelain", "--untracked-files=normal"],
                capture_output=True, text=True, timeout=8, check=False, env=self.environ,
            )
            if worktree.returncode != 0 or (worktree.stdout or "").strip():
                raise RuntimeError("llama_source_tree_dirty")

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
            self._write_state(
                "built", build_backend=backend, version=(version_text.stdout or "").strip()[:180],
                message="llama-cli e llama-server compilados; inferência ainda não validada.",
                binaries_ready=True,
            )
            return 0
        except Exception as exc:
            self._write_state("failed", error=str(exc)[:220], binaries_ready=False)
            return 1

    def _capacity_preflight(
        self, inspection: dict[str, Any], context_size: int, gpu_layers: int, prerequisites: dict[str, Any]
    ) -> dict[str, Any]:
        memory = self._memory_snapshot()
        total_bytes = int(inspection.get("total_size_bytes") or 0)
        block_count = int((inspection.get("header") or {}).get("block_count") or 0)
        if total_bytes <= 0 or memory["available_bytes"] <= 0:
            raise RuntimeError("llama_memory_capacity_unavailable")
        reserve = max(1536 * 1024 * 1024, int(total_bytes * 0.15), context_size * 262144)
        cpu_required = total_bytes + reserve
        if cpu_required > memory["available_bytes"]:
            raise RuntimeError("llama_insufficient_system_memory")
        vram = self._vram_snapshot()
        estimated_gpu_bytes = 0
        if gpu_layers:
            if gpu_layers > block_count:
                raise ValueError("llama_gpu_layers_exceed_model_layers")
            if not prerequisites.get("vulkan_ready") or not block_count:
                raise RuntimeError("llama_vulkan_gpu_unavailable")
            if not vram.get("available"):
                raise RuntimeError("llama_gpu_free_memory_unavailable")
            estimated_gpu_bytes = int((total_bytes / block_count) * gpu_layers * 1.5) + max(
                768 * 1024 * 1024, context_size * 131072
            )
            if estimated_gpu_bytes > int(vram.get("available_bytes") or 0):
                raise RuntimeError("llama_insufficient_vram")
        return {
            "status": "pass",
            "system_ram_available_bytes": memory["available_bytes"],
            "system_ram_required_estimate_bytes": cpu_required,
            "vram_available_bytes": int(vram.get("available_bytes") or 0),
            "gpu_memory_required_estimate_bytes": estimated_gpu_bytes,
            "gpu_layers": gpu_layers,
            "context_size": context_size,
            "memory_reserve_bytes": reserve,
            "estimate_only": bool(gpu_layers),
        }

    def _write_runtime_unit(self, model_path: Path, model_roots: list[Path], context_size: int, gpu_layers: int) -> None:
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
        arguments = [
            str(self.server_binary),
            "--model", str(model_path.resolve(strict=True)),
            "--host", SERVER_HOST,
            "--port", str(SERVER_PORT),
            "--ctx-size", str(context_size),
            "--parallel", "1",
            "--n-gpu-layers", str(gpu_layers),
        ]
        content = "\n".join([
            UNIT_MARKER,
            "[Unit]",
            "Description=Local llama.cpp inference server (IAlocal)",
            "After=default.target",
            "RequiresMountsFor=" + _systemd_quote(_systemd_path(str(model_root))),
            "",
            "[Service]",
            "Type=simple",
            "WorkingDirectory=" + _systemd_quote(_systemd_path(str(self.build_dir))),
            "ExecStart=" + " ".join(_systemd_quote(value) for value in arguments),
            "Environment=HOME=" + _systemd_quote(str(self.home)),
            "Environment=IALOCAL_AI_ROOT=" + _systemd_quote(str(self.ai_root)),
            "Restart=no",
            "RestartSec=0",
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
            "CPUQuota=500%",
            "MemoryHigh=" + RUNTIME_MEMORY_HIGH,
            "MemoryMax=" + RUNTIME_MEMORY_MAX,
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
            "",
        ])
        self._write_unit_file(self.unit_path, content, UNIT_MARKER)

    def start(
        self,
        first_shard_path: str | Path,
        roots: list[Path],
        *,
        context_size: int = 4096,
        gpu_layers: int = 0,
    ) -> dict[str, Any]:
        if isinstance(context_size, bool) or not isinstance(context_size, int) or not 512 <= context_size <= 8192:
            raise ValueError("llama_invalid_context_size")
        if isinstance(gpu_layers, bool) or not isinstance(gpu_layers, int) or not 0 <= gpu_layers <= 256:
            raise ValueError("llama_invalid_gpu_layers")
        if not self.server_binary.is_file() or not os.access(self.server_binary, os.X_OK):
            raise RuntimeError("llama_not_built")
        if not self.cli_binary.is_file() or not os.access(self.cli_binary, os.X_OK):
            raise RuntimeError("llama_not_built")
        if not self._systemd_available():
            raise RuntimeError("systemd_user_unavailable")
        if self._unit_conflict(self.unit_path, UNIT_MARKER):
            raise RuntimeError("llama_service_unit_conflict")
        if self._server_health():
            if not self._unit_owned(self.unit_path, UNIT_MARKER):
                raise RuntimeError("llama_external_server_not_managed")
            if self._systemd_state(UNIT_NAME) not in {"active", "activating"}:
                raise RuntimeError("llama_external_server_not_managed")
            return self.status()

        inspection = gguf_inspector.inspect_gguf_sharded_model(first_shard_path, roots)
        _, selected = gguf_inspector._resolve_inside_roots(Path(first_shard_path), roots)
        first_name = str(inspection.get("first_shard") or selected.name)
        model_path = selected.parent / first_name
        _, model_path = gguf_inspector._resolve_inside_roots(model_path, roots)
        header = inspection.get("header") or {}
        native_context = header.get("context_length")
        if isinstance(native_context, int) and native_context > 0 and context_size > native_context:
            raise ValueError("llama_context_exceeds_native_limit")
        prerequisites = self.build_prerequisites()
        state = self._read_state()
        build_backend = state.get("build_backend", prerequisites["backend"])
        if gpu_layers and build_backend != "vulkan":
            raise RuntimeError("llama_vulkan_build_required")
        preflight = self._capacity_preflight(inspection, context_size, gpu_layers, prerequisites)
        self._write_runtime_unit(model_path, roots, context_size, gpu_layers)
        if self._systemctl("daemon-reload").returncode != 0:
            raise RuntimeError("llama_systemd_reload_failed")
        started = self._systemctl("start", UNIT_NAME, timeout=20.0)
        if started.returncode != 0:
            detail = " ".join(part for part in (started.stderr, started.stdout) if part).strip()
            raise RuntimeError("llama_systemd_start_failed:" + detail[:160])
        self._write_state(
            "starting", model_relative_path=str(inspection.get("relative_path") or model_path.name),
            model_total_size_bytes=int(inspection.get("total_size_bytes") or 0),
            context_size=context_size, gpu_layers=gpu_layers, capacity_preflight=preflight,
            autostart=False,
        )
        return self.status()

    def stop(self) -> dict[str, Any]:
        if not self._systemd_available():
            raise RuntimeError("systemd_user_unavailable")
        if not self._unit_owned(self.unit_path, UNIT_MARKER):
            raise RuntimeError("llama_service_not_managed")
        result = self._systemctl("stop", UNIT_NAME, timeout=35.0)
        if result.returncode != 0:
            raise RuntimeError("llama_systemd_stop_failed")
        self._write_state("built", service_stopped_at=int(time.time()))
        return self.status()

    def smoke_test(self, timeout: float = 90.0) -> dict[str, Any]:
        if not self._server_health():
            raise RuntimeError("llama_server_not_healthy")
        payload = {
            "model": "local",
            "messages": [{
                "role": "user",
                "content": "Responda somente com o texto exato: IALOCAL-LOCAL-INFERENCE-OK",
            }],
            "temperature": 0,
            "max_tokens": 32,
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
        except (OSError, urllib.error.URLError, urllib.error.HTTPError, TimeoutError, UnicodeError, json.JSONDecodeError):
            raise RuntimeError("llama_smoke_test_request_failed") from None
        try:
            content = result["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise RuntimeError("llama_smoke_test_response_invalid") from None
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("llama_smoke_test_empty_response")
        passed = "IALOCAL-LOCAL-INFERENCE-OK" in content
        state = {
            "status": "passed" if passed else "failed",
            "model": self._read_state().get("model_relative_path", ""),
            "response": content[:240],
            "validated_at": int(time.time()),
            "backend": "llama.cpp",
            "local_only": True,
        }
        current = self._read_state()
        current["last_smoke_test"] = state
        _atomic_json(self.state_path, current)
        if not passed:
            raise RuntimeError("llama_smoke_test_marker_not_returned")
        return state

    def _build_worker_cli(self) -> int:
        if len(sys.argv) > 1 and sys.argv[1] == "--build-worker":
            manager = LlamaCppRuntimeManager()
            return manager.build_worker()
        return 0


def _build_worker_main() -> int:
    return LlamaCppRuntimeManager()._build_worker_cli()


if __name__ == "__main__":
    raise SystemExit(_build_worker_main())
