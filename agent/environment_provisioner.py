#!/usr/bin/env python3
"""Read-only environment discovery and package validation for IAlocal.

The provisioner never installs packages, downloads executors, runs shell strings,
or mutates the host. Installation remains an explicit, separately authorized step.
"""
from __future__ import annotations

import argparse
import ast
import ctypes.util
import json
import os
import platform
import re
import shutil
import socket
import stat
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MANIFEST_NAME = "environment-manifest.json"
SOFTWARE_VULKAN_RE = re.compile(r"llvmpipe|lavapipe|swiftshader|software(?:\s+rasterizer)?", re.I)
SAFE_MODULE_RE = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]*/)*[A-Za-z0-9_][A-Za-z0-9_.-]*\.py$")
LEGACY_MODULE_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*\.py$")
SAFE_SUPPORT_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*\.(?:sh|json|toml|yaml|yml)$")
VERSION_RE = re.compile(r"[0-9]+(?:\.[0-9]+){1,3}")


class ManifestError(ValueError):
    """Raised when the versioned environment manifest is invalid."""


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _version_tuple(value: str | None) -> tuple[int, ...] | None:
    if not value:
        return None
    match = VERSION_RE.search(str(value))
    if not match:
        return None
    return tuple(int(part) for part in match.group(0).split("."))


def _version_at_least(actual: str | None, minimum: str | None) -> bool:
    if not minimum:
        return True
    left = _version_tuple(actual)
    right = _version_tuple(minimum)
    if left is None or right is None:
        return False
    width = max(len(left), len(right))
    return left + (0,) * (width - len(left)) >= right + (0,) * (width - len(right))


def _read_os_release(path: Path = Path("/etc/os-release")) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" not in line or line.startswith("#"):
                continue
            key, value = line.split("=", 1)
            value = value.strip().strip('"').strip("'")
            if re.fullmatch(r"[A-Z0-9_]+", key):
                values[key] = value
    except OSError:
        pass
    return values


def _package_manager(os_release: dict[str, str]) -> str | None:
    ids = {os_release.get("ID", "").lower()}
    ids.update(part.lower() for part in os_release.get("ID_LIKE", "").split())
    if ids.intersection({"arch", "manjaro", "endeavouros", "artix"}):
        return "arch"
    if ids.intersection({"debian", "ubuntu", "linuxmint", "pop", "elementary"}):
        return "debian"
    if ids.intersection({"fedora", "rhel", "centos", "rocky", "almalinux"}):
        return "fedora"
    return None


def load_manifest(path: str | Path | None = None) -> dict[str, Any]:
    manifest_path = Path(path) if path else Path(__file__).with_name(MANIFEST_NAME)
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ManifestError("environment_manifest_unavailable") from exc
    validate_manifest(data)
    return data


def _manifest_python_modules(data: dict[str, Any]) -> Any:
    """Return the complete module list, falling back to legacy manifests."""
    if "agent_python_package_modules" in data:
        return data.get("agent_python_package_modules")
    return data.get("agent_python_modules")

def validate_manifest(data: Any) -> None:
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ManifestError("environment_manifest_schema_unsupported")
    if not isinstance(data.get("manifest_version"), str) or not data["manifest_version"]:
        raise ManifestError("environment_manifest_version_missing")
    if not isinstance(data.get("agent_version"), str) or not re.fullmatch(r"\d+\.\d+\.\d+", data["agent_version"]):
        raise ManifestError("environment_manifest_agent_version_invalid")

    legacy_modules = data.get("agent_python_modules")
    modules = _manifest_python_modules(data)
    if not isinstance(modules, list) or not modules or any(not isinstance(item, str) for item in modules):
        raise ManifestError("environment_manifest_modules_invalid")
    if any(not SAFE_MODULE_RE.fullmatch(item) for item in modules):
        raise ManifestError("environment_manifest_module_path_invalid")
    if "agent_python_package_modules" in data:
        if (
            not isinstance(legacy_modules, list)
            or not legacy_modules
            or any(not isinstance(item, str) for item in legacy_modules)
        ):
            raise ManifestError("environment_manifest_legacy_modules_invalid")
        if any(not LEGACY_MODULE_RE.fullmatch(item) for item in legacy_modules):
            raise ManifestError("environment_manifest_module_path_invalid")
        if len(legacy_modules) != len(set(legacy_modules)):
            raise ManifestError("environment_manifest_modules_duplicate")
        if (
            "environment_provisioner.py" not in legacy_modules
            or not set(legacy_modules).issubset(set(modules))
        ):
            raise ManifestError("environment_manifest_legacy_modules_invalid")
    module_set = set(modules)
    for item in modules:
        parts = item.split("/")
        for depth in range(1, len(parts)):
            initializer = "/".join([*parts[:depth], "__init__.py"])
            if initializer not in module_set:
                raise ManifestError("environment_manifest_package_initializer_missing:" + initializer)
    if len(modules) != len(set(modules)):
        raise ManifestError("environment_manifest_modules_duplicate")
    if "environment_provisioner.py" not in modules:
        raise ManifestError("environment_provisioner_missing_from_manifest")

    support_files = data.get("agent_support_files", [])
    if not isinstance(support_files, list) or any(not isinstance(item, str) for item in support_files):
        raise ManifestError("environment_manifest_support_files_invalid")
    if any(not SAFE_SUPPORT_RE.fullmatch(item) for item in support_files):
        raise ManifestError("environment_manifest_support_path_invalid")
    if len(support_files) != len(set(support_files)):
        raise ManifestError("environment_manifest_support_files_duplicate")

    groups = data.get("groups")
    checks = data.get("checks")
    languages = data.get("languages")
    if not isinstance(groups, list) or not isinstance(checks, list) or not isinstance(languages, list):
        raise ManifestError("environment_manifest_catalog_invalid")
    if any(not isinstance(item, dict) or not isinstance(item.get("id"), str) for item in groups):
        raise ManifestError("environment_manifest_groups_invalid")
    group_ids = {item["id"] for item in groups}
    if len(group_ids) != len(groups) or not group_ids:
        raise ManifestError("environment_manifest_groups_invalid")
    check_ids: set[str] = set()
    for item in checks:
        if not isinstance(item, dict):
            raise ManifestError("environment_manifest_check_invalid")
        check_id = item.get("id")
        if not isinstance(check_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", check_id):
            raise ManifestError("environment_manifest_check_id_invalid")
        if check_id in check_ids or item.get("group") not in group_ids:
            raise ManifestError("environment_manifest_check_reference_invalid")
        check_ids.add(check_id)
        if item.get("probe") not in {"command", "command_exists", "file_any", "shared_library", "vulkan_gpu", "pkg_config_header", "pkg_config_module"}:
            raise ManifestError("environment_manifest_probe_unsupported")
        commands = item.get("commands", [])
        if not isinstance(commands, list) or any(not isinstance(x, str) or not re.fullmatch(r"[A-Za-z0-9_.+-]+", x) for x in commands):
            raise ManifestError("environment_manifest_commands_invalid")
        if item.get("probe") in {"command", "command_exists"} and not commands:
            raise ManifestError("environment_manifest_command_probe_empty")

    language_ids: set[str] = set()
    for item in languages:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or item.get("kind") not in {"tool", "browser", "format", "not_in_project"}:
            raise ManifestError("environment_manifest_language_invalid")
        if item["id"] in language_ids:
            raise ManifestError("environment_manifest_language_duplicate")
        language_ids.add(item["id"])
        if item.get("kind") == "tool" and item.get("check_id") not in check_ids:
            raise ManifestError("environment_manifest_language_check_missing")

    package_sets = data.get("package_sets", {})
    package_name = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+_.-]{0,99}$")
    if not isinstance(package_sets, dict):
        raise ManifestError("environment_manifest_package_sets_invalid")
    for distro, package_set in package_sets.items():
        if not isinstance(distro, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", distro) or not isinstance(package_set, dict):
            raise ManifestError("environment_manifest_package_set_invalid")
        packages_by_group = package_set.get("packages", {})
        if not isinstance(packages_by_group, dict):
            raise ManifestError("environment_manifest_package_groups_invalid")
        for group_id, packages in packages_by_group.items():
            if group_id not in group_ids or not isinstance(packages, list):
                raise ManifestError("environment_manifest_package_group_reference_invalid")
            if any(not isinstance(name, str) or not package_name.fullmatch(name) for name in packages):
                raise ManifestError("environment_manifest_package_name_invalid")


def _resolve_command(commands: list[str], environ: dict[str, str] | None = None) -> str | None:
    env = dict(os.environ if environ is None else environ)
    path = env.get("PATH", os.defpath)
    for name in commands:
        executable = shutil.which(name, path=path)
        if executable:
            return executable
    return None


def _systemd_user_bus_environment(environ: dict[str, str] | None = None) -> dict[str, str]:
    """Return only the validated current user's systemd D-Bus endpoint.

    systemctl --user needs XDG_RUNTIME_DIR and/or DBUS_SESSION_BUS_ADDRESS.
    The generic subprocess environment intentionally strips inherited variables,
    so this narrowly reconstructs the standard user bus path only when both the
    runtime directory and Unix socket are owned by the current UID and private.
    """
    env = dict(os.environ if environ is None else environ)
    if not hasattr(os, "getuid"):
        return {}
    uid = os.getuid()
    configured = env.get("XDG_RUNTIME_DIR") or ("/run/user/" + str(uid))
    runtime_candidate = Path(configured)
    if not runtime_candidate.is_absolute() or runtime_candidate.is_symlink():
        return {}
    try:
        runtime_dir = runtime_candidate.resolve(strict=True)
        runtime_stat = runtime_dir.stat()
    except (OSError, RuntimeError, ValueError):
        return {}
    if not stat.S_ISDIR(runtime_stat.st_mode):
        return {}
    if runtime_stat.st_uid != uid or stat.S_IMODE(runtime_stat.st_mode) & 0o077:
        return {}

    bus_socket = runtime_dir / "bus"
    if bus_socket.is_symlink():
        return {}
    try:
        bus_stat = bus_socket.stat(follow_symlinks=False)
    except OSError:
        return {}
    if not stat.S_ISSOCK(bus_stat.st_mode) or bus_stat.st_uid != uid:
        return {}

    return {
        "XDG_RUNTIME_DIR": str(runtime_dir),
        "DBUS_SESSION_BUS_ADDRESS": "unix:path=" + str(bus_socket),
    }


def _command_result(
    commands: list[str],
    args: list[str] | None = None,
    *,
    timeout: float = 3.0,
    environ: dict[str, str] | None = None,
    output_limit: int = 4096,
    systemd_user_bus: bool = False,
) -> dict[str, Any]:
    env = dict(os.environ if environ is None else environ)
    path = env.get("PATH", os.defpath)
    executable = _resolve_command(commands, env)
    if not executable:
        return {"state": "missing", "command": "", "version": "", "detail": "Nenhum executável encontrado: " + ", ".join(commands)}
    safe_env = {"PATH": path, "LC_ALL": "C", "LANG": "C", "HOME": env.get("HOME", str(Path.home()))}
    if systemd_user_bus:
        safe_env.update(_systemd_user_bus_environment(env))
    try:
        result = subprocess.run(
            [executable, *(args or [])],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            env=safe_env,
        )
    except subprocess.TimeoutExpired:
        return {"state": "timeout", "command": executable, "version": "", "detail": "Verificação excedeu o limite de tempo."}
    except OSError as exc:
        return {"state": "error", "command": executable, "version": "", "detail": type(exc).__name__}

    combined = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
    detail = combined[:output_limit]
    return {
        "state": "ready" if result.returncode == 0 else "error",
        "command": executable,
        "version": _extract_version(combined),
        "detail": detail or ("Comando terminou sem saída." if result.returncode == 0 else "Comando retornou erro."),
        "exit_code": int(result.returncode),
    }


def _extract_version(value: str, pattern: str | None = None) -> str:
    try:
        match = re.search(pattern, value, re.I) if pattern else VERSION_RE.search(value)
    except re.error:
        return ""
    return match.group(1) if pattern and match and match.lastindex else (match.group(0) if match else "")


def _probe_check(
    spec: dict[str, Any],
    *,
    environ: dict[str, str] | None = None,
    output_limit: int = 65536,
) -> dict[str, Any]:
    probe = spec["probe"]
    result: dict[str, Any] = {
        "id": spec["id"],
        "label": spec.get("label", spec["id"]),
        "group": spec["group"],
        "required": bool(spec.get("required")),
        "reason": spec.get("reason", ""),
        "state": "unknown",
        "version": "",
        "detail": "",
        "command": "",
    }
    if probe == "command_exists":
        executable = _resolve_command(spec.get("commands", []), environ)
        result.update({
            "state": "ready" if executable else "missing",
            "command": executable or "",
            "version": "",
            "detail": ("Executável localizado: " + executable) if executable
                      else "Nenhum executável encontrado: " + ", ".join(spec.get("commands", [])),
        })
        return result

    if probe == "command":
        command = _command_result(
            spec.get("commands", []),
            spec.get("args", []),
            timeout=float(spec.get("timeout_seconds", 3)),
            environ=environ,
            systemd_user_bus=bool(spec.get("systemd_user_bus")),
        )
        result.update(command)
        if spec.get("redact_output"):
            result["detail"] = (
                spec.get("success_detail", "Comando executado com sucesso.")
                if command["state"] == "ready"
                else spec.get("error_detail", "A verificação do comando falhou.")
            )
            result["version"] = ""
        if command["state"] == "ready" and spec.get("min_version"):
            if not _version_at_least(command.get("version"), spec["min_version"]):
                result["state"] = "unsupported_version"
                result["detail"] = (
                    "Versão detectada " + (command.get("version") or "desconhecida")
                    + "; mínimo exigido " + spec["min_version"] + "."
                )
        return result

    if probe == "file_any":
        found = next((path for path in spec.get("paths", []) if Path(path).is_file()), "")
        result["state"] = "ready" if found else "missing"
        result["detail"] = found or ("Nenhum arquivo encontrado: " + ", ".join(spec.get("paths", [])))
        return result

    if probe == "shared_library":
        found = next((name for name in spec.get("libraries", []) if ctypes.util.find_library(name)), "")
        result["state"] = "ready" if found else "missing"
        result["detail"] = "Biblioteca resolvida: " + found if found else "Biblioteca compartilhada não localizada."
        return result

    if probe == "pkg_config_module":
        pkg = _command_result(["pkg-config", "pkgconf"], ["--exists", spec["module"]], timeout=3, environ=environ)
        result["command"] = pkg.get("command", "")
        result["state"] = "ready" if pkg["state"] == "ready" else "missing"
        result["detail"] = (
            "Módulo pkg-config disponível: " + spec["module"]
            if pkg["state"] == "ready"
            else "pkg-config --exists " + spec["module"] + " não encontrou o módulo."
        )
        return result

    if probe == "pkg_config_header":
        pkg = _command_result(["pkg-config", "pkgconf"], ["--exists", spec["module"]], timeout=3, environ=environ)
        header = next((path for path in spec.get("headers", []) if Path(path).is_file()), "")
        ready = pkg["state"] == "ready" and bool(header)
        result["state"] = "ready" if ready else "missing"
        result["command"] = pkg.get("command", "")
        result["detail"] = (
            "pkg-config e header encontrados: " + header if ready
            else "Necessário pkg-config --exists " + spec["module"] + " e um header em: " + ", ".join(spec.get("headers", []))
        )
        return result

    if probe == "vulkan_gpu":
        command = _command_result(
            [spec.get("command", "vulkaninfo")],
            spec.get("args", ["--summary"]),
            timeout=float(spec.get("timeout_seconds", 8)),
            environ=environ,
            output_limit=output_limit,
        )
        output = command.get("detail", "")
        devices = []
        if command["state"] == "ready":
            for line in output.splitlines():
                match = re.search(r"\bdeviceName\s*=\s*(.+?)\s*$", line, re.I)
                if match and not SOFTWARE_VULKAN_RE.search(match.group(1)):
                    name = match.group(1).strip()[:240]
                    if name not in devices:
                        devices.append(name)
        result.update({
            "state": "ready" if devices else ("missing" if command["state"] in {"missing", "ready"} else "error"),
            "command": command.get("command", ""),
            "version": "",
            "detail": ", ".join(devices[:4]) if devices else (
                "Nenhuma GPU Vulkan física enumerada; llvmpipe/lavapipe/SwiftShader não contam."
                if command["state"] == "ready" else command.get("detail", "")
            ),
            "devices": devices,
        })
        return result

    result["state"] = "unknown"
    result["detail"] = "Tipo de verificação não suportado."
    return result


def _detect_comfyui(ai_root: Path, home: Path, environ: dict[str, str]) -> dict[str, Any]:
    candidates = []
    configured = environ.get("IALOCAL_COMFYUI_ROOT")
    if configured:
        configured_path = Path(configured).expanduser()
        if not configured_path.is_absolute():
            return {
                "id": "comfyui", "label": "ComfyUI", "state": "configuration_invalid",
                "detail": "IALOCAL_COMFYUI_ROOT precisa ser um caminho absoluto.",
                "managed_by": "executor-specific",
            }
        candidates.append(configured_path)
    data_home = Path(environ.get("XDG_DATA_HOME") or (home / ".local" / "share")).expanduser()
    candidates.extend([
        ai_root / "Executors" / "ComfyUI",
        ai_root / "Executors" / "ComfyUI" / "ComfyUI",
        ai_root / "ComfyUI",
        home / "ComfyUI",
        home / "comfyui",
        data_home / "ComfyUI",
        Path("/opt/ComfyUI"),
    ])
    root = next((candidate.resolve() for candidate in candidates if (candidate / "main.py").is_file()), None)
    if root is None:
        return {"id": "comfyui", "label": "ComfyUI", "state": "missing", "detail": "Instalação não encontrada nos caminhos reconhecidos.", "managed_by": "executor-specific"}
    python_candidates = []
    configured_python = environ.get("IALOCAL_COMFYUI_PYTHON")
    if configured_python:
        configured_python_path = Path(configured_python).expanduser()
        if not configured_python_path.is_absolute():
            return {
                "id": "comfyui", "label": "ComfyUI", "state": "found_python_config_invalid",
                "detail": "IALOCAL_COMFYUI_PYTHON precisa ser um caminho absoluto.",
                "managed_by": "executor-specific",
            }
        python_candidates.append(configured_python_path)
    python_candidates.extend([
        root / ".venv" / "bin" / "python",
        root / "venv" / "bin" / "python",
        root / "python_env" / "bin" / "python",
        root / "python" / "bin" / "python",
        ai_root / "Environments" / "ComfyUI" / "bin" / "python",
    ])
    python_path = next((path for path in python_candidates if path.is_file() and os.access(path, os.X_OK)), None)
    if python_path is None:
        found = shutil.which("python3", path=environ.get("PATH", os.defpath))
        python_path = Path(found) if found else None
    return {
        "id": "comfyui",
        "label": "ComfyUI",
        "state": "found_needs_validation" if python_path else "found_python_missing",
        "detail": "Checkout encontrado. PyTorch, backend GPU e flags CLI são validados pelo diagnóstico específico do ComfyUI.",
        "managed_by": "executor-specific",
        "python_found": bool(python_path),
    }


def _executor_status(ai_root: Path, environ: dict[str, str]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    ollama = shutil.which("ollama", path=environ.get("PATH", os.defpath))
    online = False
    if ollama:
        request = urllib.request.Request("http://127.0.0.1:11434/api/tags", headers={"Accept": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirectHandler())
        try:
            with opener.open(request, timeout=1.0) as response:
                online = response.status == 200
        except (urllib.error.URLError, TimeoutError, OSError):
            online = False
    results.append({
        "id": "ollama", "label": "Ollama",
        "state": "ready" if online else ("installed_offline" if ollama else "missing"),
        "detail": "API local respondendo em loopback." if online else ("Binário instalado; API local offline." if ollama else "Binário não encontrado."),
        "managed_by": "main-installer",
    })

    home = Path(environ.get("HOME") or str(Path.home())).expanduser()
    results.append(_detect_comfyui(ai_root, home, environ))

    sd_binary = ai_root / "Executors" / "stable-diffusion.cpp" / "source" / "build" / "bin" / "sd-server"
    sd_exists = sd_binary.is_file() and os.access(sd_binary, os.X_OK)
    results.append({
        "id": "stable-diffusion.cpp", "label": "stable-diffusion.cpp · Vulkan",
        "state": "compiled" if sd_exists else "build_pending",
        "detail": "sd-server compilado. A enumeração da GPU e a inferência devem ser confirmadas pelo painel Vulkan." if sd_exists else "Executável ainda não compilado; o Estúdio verifica os pré-requisitos e oferece build sob demanda.",
        "managed_by": "on-demand-build",
    })

    active_path = ai_root / "Executors" / "TTS" / "active.json"
    active = {}
    try:
        if active_path.is_file() and not active_path.is_symlink():
            active = json.loads(active_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        active = {}
    runtime_path = Path(str(active.get("runtime_path") or "")) if active.get("runtime_path") else None
    tts_ready = bool(runtime_path and runtime_path.exists() and active.get("model_path") and Path(active["model_path"]).is_file())
    results.append({
        "id": "tts", "label": "Runtime de voz",
        "state": "ready" if tts_ready else "not_prepared",
        "detail": ("Runtime ativo: " + str(active.get("engine") or active.get("model_id") or "voz local")) if tts_ready else "Nenhum runtime de voz ativo; preparação é feita pelo adaptador elegível na Loja.",
        "managed_by": "voice-install-manager",
    })

    downloader = ai_root / "Environments" / "MediaDownloader" / "bin" / "python"
    if downloader.is_file() and os.access(downloader, os.X_OK):
        probe = _command_result([str(downloader)], ["-c", "import huggingface_hub; print(huggingface_hub.__version__)"], timeout=4, environ=environ)
        state = "ready" if probe["state"] == "ready" else "needs_repair"
        detail = "huggingface_hub " + (probe.get("detail", "").splitlines()[0] if probe["state"] == "ready" else "não importável")
    else:
        state, detail = "missing", "Ambiente virtual MediaDownloader não encontrado."
    results.append({"id": "huggingface-downloader", "label": "Hugging Face downloader", "state": state, "detail": detail, "managed_by": "main-installer"})
    return results


def _recommendations(
    manifest: dict[str, Any],
    group_states: dict[str, str],
    distro: dict[str, str],
) -> list[dict[str, Any]]:
    manager = _package_manager(distro)
    if not manager:
        return []
    package_set = manifest.get("package_sets", {}).get(manager, {})
    packages_by_group = package_set.get("packages", {})
    recommendations = []
    for group_id, packages in packages_by_group.items():
        if group_states.get(group_id) == "ready" or not packages:
            continue
        if manager == "arch":
            command = "sudo pacman -S --needed " + " ".join(packages)
        elif manager == "debian":
            command = "sudo apt-get install " + " ".join(packages)
        else:
            command = "sudo dnf install " + " ".join(packages)
        recommendations.append({
            "group": group_id,
            "label": next((item.get("label") for item in manifest["groups"] if item["id"] == group_id), group_id),
            "package_manager": manager,
            "packages": packages,
            "command": command,
            "execution": "manual_user_approval_required",
        })
    return recommendations


def inspect_environment(
    ai_root: str | Path | None = None,
    *,
    environ: dict[str, str] | None = None,
    manifest_path: str | Path | None = None,
    agent_version: str | None = None,
    include_executors: bool = True,
) -> dict[str, Any]:
    env = dict(os.environ if environ is None else environ)
    manifest = load_manifest(manifest_path)
    expected_version = agent_version or manifest["agent_version"]
    version_match = expected_version == manifest["agent_version"]
    checks = [_probe_check(spec, environ=env) for spec in manifest["checks"]]
    group_map = {item["id"]: item for item in manifest["groups"]}
    grouped: dict[str, list[dict[str, Any]]] = {key: [] for key in group_map}
    for check in checks:
        grouped[check["group"]].append(check)

    group_states: dict[str, str] = {}
    groups = []
    for group_id, spec in group_map.items():
        items = grouped[group_id]
        required = [item for item in items if item["required"]]
        group_state = "ready" if items and all(item["state"] == "ready" for item in items) else (
            "ready" if not items else "partial"
        )
        if required and any(item["state"] != "ready" for item in required):
            group_state = "blocked"
        group_states[group_id] = group_state
        groups.append({
            "id": group_id,
            "label": spec["label"],
            "description": spec.get("description", ""),
            "required": bool(spec.get("required")),
            "state": group_state,
            "checks": items,
        })

    required_checks = [item for item in checks if item["required"]]
    required_ready = bool(required_checks) and all(item["state"] == "ready" for item in required_checks)
    package_manager_data = _read_os_release()
    language_states = []
    check_by_id = {item["id"]: item for item in checks}
    for language in manifest["languages"]:
        kind = language["kind"]
        if kind == "tool":
            check = check_by_id[language["check_id"]]
            state, detail, version = check["state"], check["detail"], check.get("version", "")
        elif kind == "browser":
            state = "validated_by_ci" if language.get("validation") else "provided_by_browser"
            detail = language.get("validation") or "Executado pelo navegador; não é instalado pelo Agent."
            version = ""
        elif kind == "format":
            state, detail, version = "validated_by_ci", language.get("validation", "Validado pelos testes de manifesto e parser."), ""
        else:
            state, detail, version = "not_in_project", language.get("reason", "Não requerido pelo baseline atual."), ""
        language_states.append({
            **language,
            "state": state,
            "detail": detail,
            "version": version,
        })

    root = Path(ai_root or env.get("IALOCAL_AI_ROOT") or (Path(env.get("HOME") or str(Path.home())) / ".local" / "share" / "ialocal" / "AI")).expanduser()
    executors = _executor_status(root, env) if include_executors else []
    return {
        "schema_version": 1,
        "manifest_version": manifest["manifest_version"],
        "agent_version": expected_version,
        "manifest_agent_version_match": version_match,
        "generated_at": _utc_now(),
        "platform": {
            "system": platform.system(),
            "machine": platform.machine(),
            "distribution": package_manager_data.get("PRETTY_NAME") or package_manager_data.get("ID") or "unknown",
            "distribution_id": package_manager_data.get("ID", ""),
            "package_manager": _package_manager(package_manager_data),
        },
        "scope": "local-read-only",
        "status": "ready" if required_ready and version_match else "incomplete",
        "summary": {
            "required_checks": len(required_checks),
            "required_ready": sum(1 for item in required_checks if item["state"] == "ready"),
            "optional_checks": len(checks) - len(required_checks),
            "optional_ready": sum(1 for item in checks if not item["required"] and item["state"] == "ready"),
            "group_count": len(groups),
        },
        "languages": language_states,
        "groups": groups,
        "install_recommendations": _recommendations(manifest, group_states, package_manager_data),
        "executors": executors,
        "limitations": [
            "Diagnóstico read-only: não instala pacotes, não baixa PyTorch/ComfyUI, não compila executores e não baixa pesos.",
            "Versões e presença de comandos não provam compatibilidade funcional; use os gates específicos de cada executor.",
            "JavaScript do produto é executado no navegador; Node.js é ferramenta de desenvolvimento/teste, não requisito de runtime da página.",
            "Rust/Cargo não é requisito do checkout atual porque não existem fontes Rust neste repositório.",
        ],
    }


def _package_file(root: Path, relative_path: str, error_prefix: str) -> Path:
    """Resolve a manifest path while refusing symlinked package directories/files."""
    parts = relative_path.split("/")
    current = root
    for component in parts[:-1]:
        current = current / component
        if current.is_symlink() or not current.is_dir():
            raise ManifestError(error_prefix + relative_path)
    target = current / parts[-1]
    if target.is_symlink() or not target.is_file():
        raise ManifestError(error_prefix + relative_path)
    try:
        target.resolve(strict=True).relative_to(root)
    except (OSError, ValueError) as exc:
        raise ManifestError(error_prefix + relative_path) from exc
    return target


def validate_package(
    package_dir: str | Path,
    *,
    manifest_path: str | Path | None = None,
    expected_agent_version: str | None = None,
) -> dict[str, Any]:
    root = Path(package_dir).resolve(strict=True)
    manifest = load_manifest(manifest_path or (root / MANIFEST_NAME))
    if expected_agent_version and manifest["agent_version"] != expected_agent_version:
        raise ManifestError("environment_manifest_agent_version_mismatch")

    agent_file = root / "ialocal_agent.py"
    provisioner_file = root / "environment_provisioner.py"
    if not agent_file.is_file() or agent_file.is_symlink() or not provisioner_file.is_file() or provisioner_file.is_symlink():
        raise ManifestError("environment_package_entrypoint_missing")

    try:
        source = agent_file.read_text(encoding="utf-8")
        ast.parse(source, filename=str(agent_file))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise ManifestError("environment_package_agent_invalid") from exc
    match = re.search(r'^VERSION\s*=\s*"([^"]+)"\s*$', source, re.M)
    if not match or match.group(1) != manifest["agent_version"]:
        raise ManifestError("environment_package_agent_version_mismatch")

    imported_modules: set[str] = set()
    tree = ast.parse(source)
    stdlib = getattr(sys, "stdlib_module_names", set())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module.split(".", 1)[0])
    internal = imported_modules - set(stdlib)
    declared: set[str] = set()
    for item in _manifest_python_modules(manifest):
        parts = item.split("/")
        declared.add(parts[0] if len(parts) > 1 else Path(item).stem)
    missing_declarations = sorted(internal - declared)
    if missing_declarations:
        raise ManifestError("environment_manifest_missing_imports:" + ",".join(missing_declarations))

    checked = []
    for filename in _manifest_python_modules(manifest):
        path = _package_file(root, filename, "environment_package_module_missing:")
        try:
            content = path.read_text(encoding="utf-8")
            compile(content, str(path), "exec", dont_inherit=True)
        except (OSError, UnicodeError, SyntaxError) as exc:
            raise ManifestError("environment_package_module_invalid:" + filename) from exc
        checked.append(filename)

    support = []
    for filename in manifest.get("agent_support_files", []):
        path = root / filename
        if path.parent != root or not path.is_file() or path.is_symlink():
            raise ManifestError("environment_package_support_file_missing:" + filename)
        support.append(filename)

    return {
        "valid": True,
        "agent_version": manifest["agent_version"],
        "manifest_version": manifest["manifest_version"],
        "python_modules_checked": len(checked) + 1,
        "support_files_checked": len(support),
        "files": ["ialocal_agent.py", *checked, *support],
        "scope": "package-content-and-python-syntax",
        "limitations": ["A validação do pacote não instala nem executa os executores de IA."],
    }


def _print_summary(report: dict[str, Any]) -> None:
    summary = report["summary"]
    print("IAlocal Environment Provisioner " + report["manifest_version"])
    print("Status: " + report["status"].upper())
    print("Obrigatórios: {}/{}".format(summary["required_ready"], summary["required_checks"]))
    for group in report["groups"]:
        print("- {}: {}".format(group["label"], group["state"]))
    for item in report["install_recommendations"]:
        print("  Sugestão (execução manual): " + item["command"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspeção read-only do ambiente IAlocal.")
    parser.add_argument("--manifest", default=None)
    parser.add_argument("--ai-root", default=None)
    parser.add_argument("--agent-version", default=None)
    parser.add_argument("--json", action="store_true", help="Emite o relatório JSON completo.")
    parser.add_argument("--summary", action="store_true", help="Emite somente o resumo.")
    parser.add_argument("--validate-package", action="store_true")
    parser.add_argument("--package-dir", default=".")
    args = parser.parse_args(argv)
    try:
        if args.validate_package:
            result = validate_package(
                args.package_dir,
                manifest_path=args.manifest,
                expected_agent_version=args.agent_version,
            )
        else:
            result = inspect_environment(
                args.ai_root,
                manifest_path=args.manifest,
                agent_version=args.agent_version,
            )
    except ManifestError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if args.json or args.validate_package:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        _print_summary(result)
    return 0 if result.get("valid", result.get("status") == "ready") else 1


if __name__ == "__main__":
    raise SystemExit(main())
