"""User-scoped lifecycle manager for an existing local ComfyUI installation.

The manager never installs Python packages, downloads ComfyUI, or changes an
existing ComfyUI checkout. It discovers a local checkout, validates its Python
environment, then creates one IAlocal-owned systemd --user unit on explicit
user action. The service binds loopback only.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import image_generation

UNIT_NAME = "ialocal-comfyui.service"
UNIT_MARKER = "# Managed by IAlocal ComfyUI Runtime. Do not edit this unit directly."
DEFAULT_PORT = 8188
TORCH_PROBE_TTL = 60.0
MAX_COMMAND_OUTPUT = 1200
_TORCH_PROBE_CACHE: dict[tuple[str, str], tuple[float, bool, str]] = {}
_TORCH_PROBE_LOCK = threading.Lock()


def _safe_absolute_path(value: str | Path) -> Path | None:
    try:
        path = Path(value).expanduser()
        if not path.is_absolute():
            return None
        return path.resolve(strict=True)
    except (OSError, RuntimeError, TypeError):
        return None


def _systemd_quote(value: str) -> str:
    """Quote one systemd ExecStart argument; never interpret it through a shell."""
    if not isinstance(value, str) or not value or any(ord(char) < 32 for char in value):
        raise ValueError("comfyui_invalid_service_argument")
    escaped = value.replace("%", "%%").replace("\\", "\\\\").replace('"', '\\"')
    return '"' + escaped + '"'


def _probe_torch(python: Path, root: Path, timeout: float = 12.0) -> tuple[bool, str]:
    key = (str(python), str(root))
    now = time.monotonic()
    with _TORCH_PROBE_LOCK:
        cached = _TORCH_PROBE_CACHE.get(key)
        if cached and now - cached[0] < TORCH_PROBE_TTL:
            return cached[1], cached[2]
    try:
        result = subprocess.run(
            [str(python), "-c", "import torch; print(torch.__version__)"],
            cwd=str(root), capture_output=True, text=True, timeout=timeout, check=False,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        version = (result.stdout or "").strip().splitlines()[-1][:80] if result.stdout.strip() else ""
        ok = result.returncode == 0 and bool(version)
    except (OSError, subprocess.TimeoutExpired):
        ok, version = False, ""
    with _TORCH_PROBE_LOCK:
        _TORCH_PROBE_CACHE[key] = (now, ok, version)
    return ok, version


class ComfyUIRuntimeManager:
    def __init__(
        self,
        ai_root: str | Path | None = None,
        environ: dict[str, str] | None = None,
    ):
        self.environ = dict(os.environ if environ is None else environ)
        self.home = Path(self.environ.get("HOME") or str(Path.home())).expanduser().resolve()
        configured_root = ai_root or self.environ.get("IALOCAL_AI_ROOT")
        self.ai_root = Path(configured_root).expanduser() if configured_root else (
            self.home / ".local" / "share" / "ialocal" / "AI"
        )
        self.ai_root = Path(os.path.abspath(self.ai_root))
        config_home = Path(self.environ.get("XDG_CONFIG_HOME") or (self.home / ".config")).expanduser()
        explicit_service_dir = self.environ.get("IALOCAL_SYSTEMD_USER_DIR")
        self.service_dir = Path(explicit_service_dir).expanduser() if explicit_service_dir else config_home / "systemd" / "user"
        self.unit_path = self.service_dir / UNIT_NAME
        self.managed_models_config = self.ai_root / "Models" / "ComfyUI" / "extra_model_paths.yaml"

    def _candidates(self) -> list[Path]:
        values: list[Path] = []
        configured = self.environ.get("IALOCAL_COMFYUI_ROOT")
        if configured:
            values.append(Path(configured).expanduser())
        data_home = Path(self.environ.get("XDG_DATA_HOME") or (self.home / ".local" / "share")).expanduser()
        values.extend([
            self.ai_root / "Executors" / "ComfyUI",
            self.ai_root / "Executors" / "ComfyUI" / "ComfyUI",
            self.ai_root / "ComfyUI",
            self.home / "ComfyUI",
            self.home / "comfyui",
            data_home / "ComfyUI",
            Path("/opt/ComfyUI"),
        ])
        unique: list[Path] = []
        seen: set[str] = set()
        for item in values:
            key = os.path.abspath(str(item))
            if key not in seen:
                seen.add(key)
                unique.append(item)
        return unique

    def _python_candidates(self, root: Path) -> list[Path]:
        values: list[Path] = []
        configured = self.environ.get("IALOCAL_COMFYUI_PYTHON")
        if configured:
            values.append(Path(configured).expanduser())
        values.extend([
            root / ".venv" / "bin" / "python",
            root / "venv" / "bin" / "python",
            root / "python_env" / "bin" / "python",
            root / "python" / "bin" / "python",
            root / "env" / "bin" / "python",
            self.ai_root / "Environments" / "ComfyUI" / "bin" / "python",
        ])
        on_path = shutil.which("python3")
        if on_path:
            values.append(Path(on_path))
        values.append(Path(sys.executable))
        unique: list[Path] = []
        seen: set[str] = set()
        for candidate in values:
            try:
                resolved = candidate.resolve(strict=True)
            except (OSError, RuntimeError):
                continue
            key = str(resolved)
            if key not in seen and resolved.is_file() and os.access(resolved, os.X_OK):
                seen.add(key)
                unique.append(resolved)
        return unique

    @staticmethod
    def _supports_flag(cli_source: str, flag: str) -> bool:
        return re.search(r"add_argument\(\s*['\"]" + re.escape(flag) + r"['\"]", cli_source) is not None

    def discover(self) -> dict[str, Any]:
        root: Path | None = None
        configured_value = self.environ.get("IALOCAL_COMFYUI_ROOT")
        configured = bool(configured_value)
        if configured_value and not Path(configured_value).expanduser().is_absolute():
            return {
                "found": False, "python_ready": False, "torch_version": "",
                "supports_extra_model_paths": False, "reason": "comfyui_configured_path_invalid",
            }
        invalid_config = False
        for candidate in self._candidates():
            try:
                resolved = candidate.resolve(strict=True)
            except (OSError, RuntimeError):
                if configured and candidate == Path(self.environ["IALOCAL_COMFYUI_ROOT"]).expanduser():
                    invalid_config = True
                continue
            if not resolved.is_dir() or not (resolved / "main.py").is_file():
                if configured and candidate == Path(self.environ["IALOCAL_COMFYUI_ROOT"]).expanduser():
                    invalid_config = True
                continue
            root = resolved
            break
        if root is None:
            return {
                "found": False, "python_ready": False, "torch_version": "",
                "supports_extra_model_paths": False, "reason": (
                    "comfyui_configured_path_invalid" if invalid_config else "comfyui_installation_not_found"
                ),
            }

        cli_args = root / "comfy" / "cli_args.py"
        try:
            cli_source = cli_args.read_text(encoding="utf-8") if cli_args.is_file() else ""
        except (OSError, UnicodeDecodeError):
            cli_source = ""
        supports_listen = self._supports_flag(cli_source, "--listen")
        supports_port = self._supports_flag(cli_source, "--port")
        supports_extra = self._supports_flag(cli_source, "--extra-model-paths-config")
        python_path = next(iter(self._python_candidates(root)), None)
        if python_path is None:
            return {
                "found": True, "root": root, "python": None, "python_ready": False,
                "torch_version": "", "supports_listen": supports_listen,
                "supports_port": supports_port, "supports_extra_model_paths": supports_extra,
                "reason": "comfyui_python_not_found",
            }
        torch_ready, torch_version = _probe_torch(python_path, root)
        reason = ""
        if not (supports_listen and supports_port):
            reason = "comfyui_required_cli_flags_missing"
        elif not torch_ready:
            reason = "comfyui_python_torch_missing"
        return {
            "found": True, "root": root, "python": python_path,
            "python_ready": torch_ready, "torch_version": torch_version,
            "supports_listen": supports_listen, "supports_port": supports_port,
            "supports_extra_model_paths": supports_extra, "reason": reason,
        }

    def _systemctl(self, *arguments: str, timeout: float = 8.0) -> subprocess.CompletedProcess[str]:
        executable = shutil.which("systemctl")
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
            result = self._systemctl("show-environment", timeout=3.0)
            return result.returncode == 0
        except RuntimeError:
            return False

    def _unit_owned(self) -> bool:
        if self.unit_path.is_symlink() or not self.unit_path.is_file():
            return False
        try:
            with self.unit_path.open("r", encoding="utf-8") as handle:
                return handle.readline().strip() == UNIT_MARKER
        except (OSError, UnicodeDecodeError):
            return False

    def _unit_conflict(self) -> bool:
        return self.unit_path.is_symlink() or (self.unit_path.exists() and not self._unit_owned())

    def _unit_values(self, discovery: dict[str, Any]) -> list[str]:
        root = discovery["root"]
        python = discovery["python"]
        main = root / "main.py"
        arguments = [str(python), str(main), "--listen", "127.0.0.1", "--port", str(DEFAULT_PORT)]
        cli_source = (root / "comfy" / "cli_args.py").read_text(encoding="utf-8")
        if self._supports_flag(cli_source, "--disable-auto-launch"):
            arguments.append("--disable-auto-launch")
        if discovery["supports_extra_model_paths"] and self.managed_models_config.is_file() and not self.managed_models_config.is_symlink():
            arguments.extend(["--extra-model-paths-config", str(self.managed_models_config)])
        return arguments

    def _validate_service_dir(self) -> None:
        try:
            resolved_home = self.home.resolve(strict=True)
            service_dir = Path(os.path.abspath(self.service_dir))
            relative = service_dir.relative_to(resolved_home)
        except (OSError, ValueError, RuntimeError):
            raise RuntimeError("comfyui_systemd_user_dir_invalid") from None
        current = resolved_home
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise RuntimeError("comfyui_systemd_user_dir_symlink")
        try:
            current.mkdir(parents=True, exist_ok=True, mode=0o700)
            os.chmod(current, 0o700)
        except OSError:
            raise RuntimeError("comfyui_systemd_user_dir_not_writable") from None

    def _write_unit(self, discovery: dict[str, Any]) -> None:
        if self._unit_conflict():
            raise RuntimeError("comfyui_service_unit_conflict")
        self._validate_service_dir()
        arguments = self._unit_values(discovery)
        exec_start = " ".join(_systemd_quote(argument) for argument in arguments)
        content = "\n".join([
            UNIT_MARKER,
            "[Unit]",
            "Description=ComfyUI local image generation runtime (IAlocal)",
            "After=default.target",
            "RequiresMountsFor=" + _systemd_quote(str(discovery["root"])),
            "",
            "[Service]",
            "Type=simple",
            "WorkingDirectory=" + _systemd_quote(str(discovery["root"])),
            "ExecStart=" + exec_start,
            "Restart=on-failure",
            "RestartSec=5",
            "TimeoutStopSec=30",
            "KillSignal=SIGINT",
            "SuccessExitStatus=SIGINT",
            "Environment=PYTHONUNBUFFERED=1",
            "NoNewPrivileges=yes",
            "PrivateTmp=yes",
            "ProtectSystem=full",
            "RestrictSUIDSGID=yes",
            "UMask=0077",
            "StandardOutput=journal",
            "StandardError=journal",
            "SyslogIdentifier=ialocal-comfyui",
            "",
            "[Install]",
            "WantedBy=default.target",
            "",
        ])
        fd, temporary = tempfile.mkstemp(prefix=".ialocal-comfyui-", dir=str(self.service_dir), text=True)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.unit_path)
            os.chmod(self.unit_path, 0o600)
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

    def status(self) -> dict[str, Any]:
        backend = image_generation.ImageGenerationManager(timeout=1.2).status()
        discovery = self.discover()
        systemd_available = self._systemd_available()
        unit_owned = self._unit_owned()
        unit_conflict = self._unit_conflict()
        service_active = False
        service_enabled = False
        if systemd_available and unit_owned:
            active = self._systemctl("is-active", "--quiet", UNIT_NAME)
            enabled = self._systemctl("is-enabled", UNIT_NAME)
            service_active = active.returncode == 0
            service_enabled = enabled.returncode == 0
        conflict_reason = "comfyui_service_unit_conflict" if unit_conflict else ""
        reason = conflict_reason or discovery.get("reason", "")
        can_start = bool(
            discovery.get("found") and discovery.get("python_ready")
            and discovery.get("supports_listen") and discovery.get("supports_port")
            and systemd_available and not unit_conflict
        )
        if not systemd_available and not backend.get("available"):
            reason = reason or "systemd_user_unavailable"
        if backend.get("available"):
            state = "running" if service_active else "running_external"
        elif service_active:
            state = "starting"
        elif can_start:
            state = "stopped"
        elif discovery.get("found"):
            state = "blocked"
        else:
            state = "not_found"
        return {
            "backend": "ComfyUI",
            "available": backend.get("available") is True,
            "managed": unit_owned,
            "service_active": service_active,
            "autostart_enabled": service_enabled,
            "installation_found": discovery.get("found") is True,
            "installation_name": Path(discovery["root"]).name if discovery.get("root") else "",
            "python_ready": discovery.get("python_ready") is True,
            "torch_version": discovery.get("torch_version", ""),
            "supports_extra_model_paths": discovery.get("supports_extra_model_paths") is True,
            "can_start": can_start,
            "state": state,
            "reason": reason,
        }

    def start(self) -> dict[str, Any]:
        backend = image_generation.ImageGenerationManager(timeout=1.2).status()
        discovery = self.discover()
        if not discovery.get("found"):
            if backend.get("available"):
                return self.status()
            raise RuntimeError(discovery.get("reason") or "comfyui_installation_not_found")
        if not discovery.get("python_ready"):
            if backend.get("available"):
                return self.status()
            raise RuntimeError(discovery.get("reason") or "comfyui_python_torch_missing")
        if not (discovery.get("supports_listen") and discovery.get("supports_port")):
            if backend.get("available"):
                return self.status()
            raise RuntimeError("comfyui_required_cli_flags_missing")
        if not self._systemd_available():
            if backend.get("available"):
                return self.status()
            raise RuntimeError("systemd_user_unavailable")
        if self._unit_conflict():
            if backend.get("available"):
                return self.status()
            raise RuntimeError("comfyui_service_unit_conflict")
        # An already-running external process is never duplicated or stopped.
        # We can still register the discovered installation for the next login.
        self._write_unit(discovery)
        daemon_reload = self._systemctl("daemon-reload")
        if daemon_reload.returncode != 0:
            raise RuntimeError("comfyui_systemd_reload_failed")
        enable = self._systemctl("enable", UNIT_NAME)
        if enable.returncode != 0:
            raise RuntimeError("comfyui_systemd_enable_failed")
        if not backend.get("available"):
            start = self._systemctl("start", UNIT_NAME, timeout=15.0)
            if start.returncode != 0:
                detail = (start.stderr or start.stdout or "").strip()
                raise RuntimeError("comfyui_systemd_start_failed" + (":" + detail[:MAX_COMMAND_OUTPUT] if detail else ""))
        return self.status()

    def stop(self) -> dict[str, Any]:
        if not self._systemd_available():
            raise RuntimeError("systemd_user_unavailable")
        if not self._unit_owned():
            raise RuntimeError("comfyui_service_not_managed")
        result = self._systemctl("stop", UNIT_NAME, timeout=15.0)
        if result.returncode != 0:
            raise RuntimeError("comfyui_systemd_stop_failed")
        return self.status()

    def restart(self) -> dict[str, Any]:
        if not self._systemd_available():
            raise RuntimeError("systemd_user_unavailable")
        if not self._unit_owned():
            raise RuntimeError("comfyui_service_not_managed")
        result = self._systemctl("restart", UNIT_NAME, timeout=15.0)
        if result.returncode != 0:
            raise RuntimeError("comfyui_systemd_restart_failed")
        return self.status()
