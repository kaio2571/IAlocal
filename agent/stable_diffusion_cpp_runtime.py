"""Vulkan runtime manager for stable-diffusion.cpp.

Builds one pinned upstream revision in the IAlocal workspace, then supervises
sd-server as a user-scoped systemd service. It never installs host packages,
uses sudo, downloads model weights, or modifies an existing user service.
"""
from __future__ import annotations

import base64
import binascii
import ctypes.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import image_model_compatibility

UPSTREAM_REPOSITORY = "https://github.com/leejet/stable-diffusion.cpp.git"
UPSTREAM_COMMIT = "af441531e81534272184c2bc0a984f3b66fe563e"
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 1234
UNIT_NAME = "ialocal-sd-cpp.service"
BUILD_UNIT_NAME = "ialocal-sd-cpp-build.service"
UNIT_MARKER = "# Managed by IAlocal stable-diffusion.cpp Runtime. Do not edit directly."
BUILD_UNIT_MARKER = "# Managed by IAlocal stable-diffusion.cpp Builder. Do not edit directly."
JOB_ID_RE = re.compile(r"^job_[A-Fa-f0-9]+_[A-Fa-f0-9]{8}$")
RECIPE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
FILE_ID_RE = re.compile(r"^(?:@[A-Za-z0-9_-]{1,80}/)?[A-Za-z0-9][A-Za-z0-9._/ -]{0,240}$")
FILENAME_RE = re.compile(r"^sdcpp_job_[A-Fa-f0-9]+_[A-Fa-f0-9]{8}_[0-9]{1,2}\.png$")
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_JSON_BYTES = 32 * 1024 * 1024
BUILD_PARALLELISM = 1
BUILD_MEMORY_HIGH = "6G"
BUILD_MEMORY_MAX = "8G"
RUNTIME_MEMORY_HIGH = "6G"
RUNTIME_MEMORY_MAX = "8G"
SOFTWARE_VULKAN_DEVICE_RE = re.compile(
    r"llvmpipe|lavapipe|swiftshader|software(?:\s+rasterizer)?", re.I
)


def _systemd_quote(value: str) -> str:
    if not isinstance(value, str) or not value or any(ord(char) < 32 for char in value):
        raise ValueError("sd_cpp_invalid_service_argument")
    return '"' + value.replace("%", "%%").replace("\\", "\\\\").replace('"', '\\"') + '"'


def _systemd_path(value: str) -> str:
    """Serialize a filesystem path for systemd's raw path parser.

    Path-valued directives such as WorkingDirectory= do not unquote their
    value before absolute-path validation. Keep spaces as literal path bytes,
    reject invalid path forms, and escape only systemd specifier introducers.
    """
    if (
        not isinstance(value, str)
        or not value
        or not os.path.isabs(value)
        or any(part == ".." for part in Path(value).parts)
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        raise ValueError("sd_cpp_invalid_service_path")
    return value.replace("%", "%%")


def _reject_symlink_components(path: Path, reason: str) -> None:
    candidate = Path(os.path.abspath(path))
    current = Path(candidate.anchor)
    for part in candidate.parts[1:]:
        current = current / part
        if current.is_symlink():
            raise RuntimeError(reason)


def _image_dimensions(raw: bytes, mime: str) -> tuple[int, int]:
    """Read bounded PNG/JPEG headers without loading image pixels or extra dependencies."""
    if mime == "image/png":
        if (
            len(raw) < 24
            or not raw.startswith(b"\x89PNG\r\n\x1a\n")
            or raw[12:16] != b"IHDR"
        ):
            raise ValueError("invalid_image_edit_source")
        return struct.unpack(">II", raw[16:24])

    if mime == "image/jpeg" and raw.startswith(b"\xff\xd8"):
        offset = 2
        sof_markers = {
            0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
            0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
        }
        while offset + 4 <= len(raw):
            if raw[offset] != 0xFF:
                offset += 1
                continue
            while offset < len(raw) and raw[offset] == 0xFF:
                offset += 1
            if offset >= len(raw):
                break
            marker = raw[offset]
            offset += 1
            if marker in {0xD8, 0xD9, 0x01, *range(0xD0, 0xD8)}:
                if marker == 0xD9:
                    break
                continue
            if offset + 2 > len(raw):
                break
            segment_length = struct.unpack(">H", raw[offset:offset + 2])[0]
            if segment_length < 2 or offset + segment_length > len(raw):
                break
            if marker in sof_markers:
                if segment_length < 7:
                    break
                height, width = struct.unpack(">HH", raw[offset + 3:offset + 7])
                return width, height
            if marker == 0xDA:
                break
            offset += segment_length

    raise ValueError("invalid_image_edit_source")


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    _reject_symlink_components(path.parent, "sd_cpp_state_path_unsafe")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.parent.is_symlink():
        raise RuntimeError("sd_cpp_state_path_unsafe")
    fd, temporary = tempfile.mkstemp(prefix=".state-", dir=str(path.parent), text=True)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)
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


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


class StableDiffusionCppRuntimeManager:
    def __init__(
        self,
        ai_root: str | Path | None = None,
        environ: dict[str, str] | None = None,
        base_url: str | None = None,
    ):
        self.environ = dict(os.environ if environ is None else environ)
        self.home = Path(self.environ.get("HOME") or str(Path.home())).expanduser().resolve()
        configured_root = ai_root or self.environ.get("IALOCAL_AI_ROOT")
        self.ai_root = Path(configured_root).expanduser() if configured_root else (
            self.home / ".local" / "share" / "ialocal" / "AI"
        )
        self.ai_root = Path(os.path.abspath(self.ai_root))
        config_home = Path(self.environ.get("XDG_CONFIG_HOME") or (self.home / ".config")).expanduser()
        configured_service_dir = self.environ.get("IALOCAL_SYSTEMD_USER_DIR")
        self.service_dir = (
            Path(configured_service_dir).expanduser()
            if configured_service_dir else config_home / "systemd" / "user"
        )
        self.unit_path = self.service_dir / UNIT_NAME
        self.build_unit_path = self.service_dir / BUILD_UNIT_NAME
        self.executor_root = self.ai_root / "Executors" / "stable-diffusion.cpp"
        self.source_dir = self.executor_root / "source"
        self.build_dir = self.source_dir / "build"
        self.binary_path = self.build_dir / "bin" / "sd-server"
        self.marker_path = self.executor_root / ".ialocal-stable-diffusion-cpp"
        self.state_path = self.ai_root / "Agents" / "ialocal-agent" / "state" / "sd-cpp-runtime.json"
        self.output_dir = self.ai_root / "Agents" / "ialocal-agent" / "state" / "image-generation" / "sd-cpp"
        self.shared_model_root = self.ai_root / "Models" / "ComfyUI"
        self.private_model_root = self.ai_root / "Models" / "StableDiffusionCpp"
        self.downloads_model_root = self.ai_root / "Models" / "Downloads" / "Image"
        self.base_url = base_url or "http://127.0.0.1:1234"
        self.timeout = 8.0
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            _NoRedirectHandler(),
        )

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
            home = self.home.resolve(strict=True)
            directory = Path(os.path.abspath(self.service_dir))
            relative = directory.relative_to(home)
        except (OSError, ValueError, RuntimeError):
            raise RuntimeError("sd_cpp_systemd_user_dir_invalid") from None
        current = home
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise RuntimeError("sd_cpp_systemd_user_dir_symlink")
        try:
            current.mkdir(parents=True, exist_ok=True, mode=0o700)
            os.chmod(current, 0o700)
        except OSError:
            raise RuntimeError("sd_cpp_systemd_user_dir_not_writable") from None

    def _check_command(
        self,
        name: str,
        args: list[str],
        timeout: float = 5.0,
        max_output_chars: int = 240,
    ) -> tuple[bool, str]:
        executable = shutil.which(name)
        if not executable:
            return False, ""
        try:
            result = subprocess.run(
                [executable, *args], capture_output=True, text=True, timeout=timeout,
                check=False, env=self.environ,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False, ""
        value = "\n".join(part for part in (result.stdout, result.stderr) if part).strip()
        return result.returncode == 0, value[:max_output_chars]

    def build_prerequisites(self) -> dict[str, Any]:
        checks: list[tuple[str, bool, str]] = []
        for name, args in (
            ("git", ["--version"]),
            ("cmake", ["--version"]),
            ("c++", ["--version"]),
            ("glslc", ["--version"]),
            ("spirv-as", ["--version"]),
        ):
            ok, detail = self._check_command(name, args)
            checks.append((name, ok, detail))
        cmake_ok, cmake_version = self._check_command("cmake", ["--version"])
        if cmake_ok:
            match = re.search(r"cmake version ([0-9]+)\.([0-9]+)", cmake_version)
            if not match or (int(match.group(1)), int(match.group(2))) < (3, 16):
                checks = [(name, False if name == "cmake" else ok, detail) for name, ok, detail in checks]
        vulkan_header = any(
            (Path(prefix) / "vulkan" / "vulkan.h").is_file()
            for prefix in ("/usr/include", "/usr/local/include")
        )
        vulkan_loader = bool(ctypes.util.find_library("vulkan"))
        checks.append(("vulkan-headers", vulkan_header, "vulkan/vulkan.h"))
        checks.append(("vulkan-loader", vulkan_loader, "libvulkan"))
        # The deviceName field appears well after the initial Vulkan instance
        # and extension metadata. Preserve enough of the summary to inspect it.
        vulkaninfo_ok, vulkaninfo_summary = self._check_command(
            "vulkaninfo", ["--summary"], timeout=8.0, max_output_chars=64 * 1024
        )
        device_names = [
            line.split("=", 1)[1].strip()[:240]
            for line in vulkaninfo_summary.splitlines()
            if line.strip().startswith("deviceName") and "=" in line
            and not SOFTWARE_VULKAN_DEVICE_RE.search(line.split("=", 1)[1])
        ]
        checks.append(("vulkaninfo", vulkaninfo_ok, "vulkaninfo --summary"))
        checks.append((
            "vulkan-gpu",
            vulkaninfo_ok and bool(device_names),
            ", ".join(device_names[:4]) if device_names else "GPU Vulkan não detectada",
        ))
        missing = [name for name, ok, _ in checks if not ok]
        return {
            "ready": not missing,
            "checks": [{"name": name, "ok": ok, "detail": detail} for name, ok, detail in checks],
            "missing": missing,
            "vulkan_devices": device_names,
            "arch_package_command": (
                "sudo pacman -S --needed base-devel git cmake pkgconf "
                "vulkan-headers vulkan-icd-loader shaderc spirv-headers spirv-tools vulkan-tools"
            ),
        }

    def _read_state(self) -> dict[str, Any]:
        if self.state_path.is_symlink():
            return {"status": "error", "reason": "sd_cpp_state_path_unsafe"}
        try:
            value = json.loads(self.state_path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {"status": "unknown"}
        except (OSError, UnicodeError, json.JSONDecodeError):
            return {"status": "idle"}

    def _write_state(self, status: str, **values: Any) -> None:
        _atomic_json(self.state_path, {
            "status": status,
            "commit": UPSTREAM_COMMIT,
            "updated_at": int(time.time()),
            **values,
        })

    def _request(
        self,
        path: str,
        payload: dict[str, Any] | None = None,
        max_bytes: int = MAX_JSON_BYTES,
        method: str | None = None,
    ) -> tuple[bytes, str]:
        if not path.startswith("/") or path.startswith("//") or "\\" in path:
            raise ValueError("sd_cpp_invalid_api_path")
        data = json.dumps(payload, separators=(",", ":")).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            self.base_url + path,
            data=data,
            method=method or ("POST" if data is not None else "GET"),
            headers={"Content-Type": "application/json"} if data is not None else {},
        )
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                body = response.read(max_bytes + 1)
                if len(body) > max_bytes:
                    raise RuntimeError("sd_cpp_response_too_large")
                return body, response.headers.get("Content-Type", "application/octet-stream")
        except RuntimeError:
            raise
        except (OSError, urllib.error.URLError, urllib.error.HTTPError, TimeoutError):
            raise RuntimeError("sd_cpp_unavailable") from None

    def _json(self, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any] | list[Any]:
        body, _ = self._request(path, payload)
        try:
            result = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise RuntimeError("sd_cpp_invalid_response") from None
        if not isinstance(result, (dict, list)):
            raise RuntimeError("sd_cpp_invalid_response")
        return result

    def _list_devices(self) -> list[dict[str, str]]:
        if not self.binary_path.is_file() or not os.access(self.binary_path, os.X_OK):
            return []
        try:
            result = subprocess.run(
                [str(self.binary_path), "--list-devices"],
                cwd=str(self.build_dir),
                capture_output=True,
                text=True,
                timeout=12.0,
                check=False,
                env=self.environ,
            )
        except (OSError, subprocess.TimeoutExpired):
            return []
        if result.returncode != 0:
            return []
        devices: list[dict[str, str]] = []
        for line in (result.stdout or "").splitlines():
            if "\t" not in line:
                continue
            name, description = line.split("\t", 1)
            name = name.strip()
            description = description.strip()
            if re.fullmatch(r"[A-Za-z0-9_-]{1,80}", name):
                devices.append({"name": name, "description": description[:240]})
        return devices

    @staticmethod
    def _select_vulkan_device(devices: list[dict[str, str]]) -> dict[str, str] | None:
        """Choose a hardware Vulkan device, never a software rasterizer fallback."""
        for device in devices:
            name = device.get("name", "")
            description = device.get("description", "")
            if (
                isinstance(name, str)
                and name.lower().startswith("vulkan")
                and not SOFTWARE_VULKAN_DEVICE_RE.search(name + " " + str(description))
            ):
                return device
        return None

    def _vulkan_device(self) -> dict[str, str] | None:
        return self._select_vulkan_device(self._list_devices())

    def models(self) -> dict[str, Any]:
        recipes_result = self._json("/sdcpp/v1/recipes")
        files_result = self._json("/sdcpp/v1/model-files")
        state_result = self._json("/sdcpp/v1/models/status")
        recipes = recipes_result.get("recipes", []) if isinstance(recipes_result, dict) else []
        files = files_result.get("files", []) if isinstance(files_result, dict) else []
        if not isinstance(recipes, list) or not isinstance(files, list):
            raise RuntimeError("sd_cpp_invalid_model_catalog")

        allowed_recipes = {
            "sd1-checkpoint", "sd2-512-checkpoint", "sd2-768-checkpoint",
            "sd-turbo", "sdxl-checkpoint", "sdxl-turbo",
        }
        eligible_recipes: dict[str, dict[str, Any]] = {}
        for recipe in recipes:
            if not isinstance(recipe, dict):
                continue
            recipe_id = recipe.get("id")
            slots = recipe.get("slots")
            if (
                not isinstance(recipe_id, str) or recipe_id not in allowed_recipes
                or not isinstance(slots, list) or recipe.get("required_any")
            ):
                continue
            required = [slot for slot in slots if isinstance(slot, dict) and slot.get("required") is True]
            model_slot = next((slot for slot in required if slot.get("id") == "model"), None)
            if len(required) == 1 and model_slot is not None:
                eligible_recipes[recipe_id] = recipe

        # The three roots match the order passed to sd-server --model-dir.
        # IDs are reproduced from the pinned upstream FNV-1a model-root contract.
        roots = (
            self.shared_model_root,
            self.private_model_root,
            self.downloads_model_root,
        )
        root_map = {
            image_model_compatibility.model_root_id(root): root
            for root in roots
        }
        choices: list[dict[str, Any]] = []
        unsupported_files: list[dict[str, Any]] = []
        unsupported_files_total = 0

        for file in files:
            if not isinstance(file, dict) or file.get("category") != "checkpoints":
                continue
            file_id = file.get("id")
            name = file.get("name") or file.get("relative_path")
            if not isinstance(file_id, str) or not FILE_ID_RE.fullmatch(file_id):
                continue
            normalized_id = re.sub(r"^@[A-Za-z0-9_-]{1,80}/", "", file_id)
            if any(part in {"", ".", ".."} for part in normalized_id.split("/")):
                continue
            if not isinstance(name, str) or not name.lower().endswith((".safetensors", ".ckpt", ".pt", ".pth", ".gguf")):
                continue

            compatibility = image_model_compatibility.inspect_model_file(file, root_map)
            recipe_ids = [
                recipe_id for recipe_id in compatibility.get("recipe_ids", [])
                if recipe_id in eligible_recipes
            ]
            if not compatibility.get("supported") or not recipe_ids:
                unsupported_files_total += 1
                if len(unsupported_files) < 100:
                    unsupported_files.append({
                        "id": file_id,
                        "name": name[:180],
                        "family": compatibility.get("family", "unknown"),
                        "reason": compatibility.get("reason", "Compatibilidade não comprovada."),
                    })
                continue

            for recipe_id in recipe_ids:
                recipe = eligible_recipes[recipe_id]
                value = "sdcpp|" + recipe_id + "|" + urllib.parse.quote(file_id, safe="")
                choices.append({
                    "value": value,
                    "backend": "stable-diffusion.cpp",
                    "model_type": "stable-diffusion.cpp",
                    "recipe": recipe_id,
                    "model": {"recipe": recipe_id, "models": {"model": file_id}},
                    "name": name[:180],
                    "label": str(recipe.get("name") or recipe_id) + " · " + name[:180],
                    "compatibility": compatibility,
                    "auto_recommended": recipe_id == "sd1-checkpoint",
                    "experimental": False,
                })

        return {
            "backend": "stable-diffusion.cpp",
            "compatibility_schema_version": 1,
            "recipes": recipes,
            "files": files,
            "choices": choices,
            "unsupported_files": unsupported_files,
            "unsupported_files_total": unsupported_files_total,
            "model_status": state_result if isinstance(state_result, dict) else {},
        }

    def _write_unit(self, devices: list[dict[str, str]]) -> None:
        if self._unit_conflict(self.unit_path, UNIT_MARKER):
            raise RuntimeError("sd_cpp_service_unit_conflict")
        device = self._select_vulkan_device(devices)
        if not device:
            raise RuntimeError("sd_cpp_vulkan_device_not_found")
        vae_policy = self.environ.get("IALOCAL_SD_CPP_VAE_BACKEND", "cpu").strip().lower()
        if vae_policy not in {"cpu", "vulkan"}:
            raise RuntimeError("sd_cpp_invalid_vae_backend")
        vae_backend = "cpu" if vae_policy == "cpu" else device["name"]

        self._validate_service_dir()
        for path in (
            self.ai_root, self.ai_root / "Models", self.shared_model_root,
            self.private_model_root, self.downloads_model_root,
            self.downloads_model_root / "checkpoints",
            self.output_dir, self.output_dir / "engine-output"
        ):
            _reject_symlink_components(path, "sd_cpp_runtime_path_unsafe")
        self.shared_model_root.mkdir(parents=True, exist_ok=True)
        self.private_model_root.mkdir(parents=True, exist_ok=True)
        self.downloads_model_root.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        (self.output_dir / "engine-output").mkdir(parents=True, exist_ok=True, mode=0o700)
        arguments = [
            str(self.binary_path),
            "--listen-ip", SERVER_HOST,
            "--listen-port", str(SERVER_PORT),
            "--model-dir", str(self.shared_model_root),
            "--model-dir", str(self.private_model_root),
            "--model-dir", str(self.downloads_model_root),
            "--output-dir", str(self.output_dir / "engine-output"),
            # CPU VAE avoids large GPU workspace allocations on low-VRAM cards;
            # the diffusion graph remains accelerated by the selected Vulkan device.
            "--backend", "te=cpu,vae=" + vae_backend + ",diffusion=" + device["name"],
            "--params-backend", "cpu",
            "--offload-to-cpu",
            "--max-vram", device["name"] + "=6",
            "--weight-residency-ttl", "60",
        ]
        exec_start = " ".join(_systemd_quote(value) for value in arguments)
        content = "\n".join([
            UNIT_MARKER,
            "[Unit]",
            "Description=stable-diffusion.cpp Vulkan image runtime (IAlocal)",
            "After=default.target",
            "RequiresMountsFor=" + _systemd_quote(str(self.ai_root)),
            "",
            "[Service]",
            "Type=simple",
            "WorkingDirectory=" + _systemd_path(str(self.build_dir)),
            "ExecStart=" + exec_start,
            "Restart=on-failure",
            "RestartSec=8",
            "TimeoutStartSec=infinity",
            "TimeoutStopSec=30",
            "KillSignal=SIGINT",
            "SuccessExitStatus=SIGINT",
            "Environment=HOME=" + _systemd_quote(str(self.home)),
            "Environment=PYTHONUNBUFFERED=1",
            "NoNewPrivileges=yes",
            "PrivateTmp=yes",
            "ProtectSystem=full",
            "ProtectKernelTunables=yes",
            "ProtectKernelModules=yes",
            "RestrictSUIDSGID=yes",
            "UMask=0077",
            "MemoryHigh=" + RUNTIME_MEMORY_HIGH,
            "MemoryMax=" + RUNTIME_MEMORY_MAX,
            "StandardOutput=journal",
            "StandardError=journal",
            "SyslogIdentifier=ialocal-sd-cpp",
            "ReadWritePaths=" + " ".join(_systemd_quote(str(path)) for path in (
                self.output_dir, self.output_dir / "engine-output", self.ai_root / "Models"
            )),
            "",
            "[Install]",
            "WantedBy=default.target",
            "",
        ])
        self._write_unit_file(self.unit_path, content)

    def _write_unit_file(self, path: Path, content: str) -> None:
        self._validate_service_dir()
        if path.parent != self.service_dir or path.is_symlink():
            raise RuntimeError("sd_cpp_service_unit_path_unsafe")
        fd, temporary = tempfile.mkstemp(prefix=".ialocal-sd-cpp-", dir=str(self.service_dir), text=True)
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

    def _server_status(self) -> dict[str, Any] | None:
        try:
            capabilities = self._json("/sdcpp/v1/capabilities")
            models_status = self._json("/sdcpp/v1/models/status")
            return {
                "available": True,
                "backend": "stable-diffusion.cpp",
                "capabilities": capabilities,
                "model_status": models_status,
            }
        except RuntimeError:
            return None

    def status(self) -> dict[str, Any]:
        prerequisites = self.build_prerequisites()
        state = self._read_state()
        server = self._server_status()
        systemd = self._systemd_available()
        unit_owned = self._unit_owned(self.unit_path, UNIT_MARKER)
        unit_conflict = self._unit_conflict(self.unit_path, UNIT_MARKER)
        build_unit_owned = self._unit_owned(self.build_unit_path, BUILD_UNIT_MARKER)
        build_unit_conflict = self._unit_conflict(self.build_unit_path, BUILD_UNIT_MARKER)
        build_active = state.get("status") == "building"
        build_result = ""
        service_active = False
        service_enabled = False
        if systemd:
            if build_unit_owned:
                active_state = self._systemctl("show", BUILD_UNIT_NAME, "--property=ActiveState", "--value")
                show = self._systemctl("show", BUILD_UNIT_NAME, "--property=Result", "--value")
                build_active = build_active or (active_state.stdout or "").strip() in {"activating", "active", "reloading"}
                build_result = (show.stdout or "").strip()
            if unit_owned:
                service_active = self._systemctl("is-active", "--quiet", UNIT_NAME).returncode == 0
                service_enabled = self._systemctl("is-enabled", UNIT_NAME).returncode == 0
        binary_ready = self.binary_path.is_file() and os.access(self.binary_path, os.X_OK)
        devices = self._list_devices() if binary_ready else []
        vulkan_device = self._select_vulkan_device(devices)
        can_build = prerequisites["ready"] and systemd and not build_unit_conflict and not build_active
        can_start = not server and binary_ready and vulkan_device is not None and systemd and not unit_conflict
        can_enable_autostart = server is not None and unit_owned and service_active and not service_enabled
        if server:
            runtime_state = "running" if service_active else "running_external"
        elif service_active:
            runtime_state = "starting"
        elif build_active:
            runtime_state = "building"
        elif binary_ready and not vulkan_device:
            runtime_state = "vulkan_unavailable"
        elif can_start:
            runtime_state = "stopped"
        elif not binary_ready:
            runtime_state = "not_built"
        else:
            runtime_state = "blocked"
        model_state = server.get("model_status", {}) if server else {}
        model_ready = isinstance(model_state, dict) and model_state.get("status") == "configured"
        reason = ""
        if unit_conflict:
            reason = "sd_cpp_service_unit_conflict"
        elif build_unit_conflict:
            reason = "sd_cpp_build_unit_conflict"
        elif not prerequisites["ready"] and not binary_ready:
            reason = "sd_cpp_build_prerequisites_missing"
        elif binary_ready and not vulkan_device:
            reason = "sd_cpp_vulkan_device_not_found"
        elif not systemd and not server:
            reason = "systemd_user_unavailable"
        elif not binary_ready:
            reason = state.get("error") or "sd_cpp_not_built"
        return {
            "backend": "stable-diffusion.cpp",
            "available": server is not None,
            "managed": unit_owned,
            "service_active": service_active,
            "autostart_enabled": service_enabled,
            "build_active": build_active,
            "build_result": build_result,
            "build_status": state.get("status", "not_installed"),
            "build_error": state.get("error", ""),
            "build_diagnostic": state.get("diagnostic", ""),
            "build_exit_code": state.get("systemctl_returncode"),
            "build_log": Path(str(state.get("log_file", ""))).name if state.get("log_file") else "",
            "binary_ready": binary_ready,
            "vulkan_devices": devices,
            "vulkan_device": vulkan_device,
            "model_ready": model_ready,
            "can_build": can_build,
            "can_start": can_start,
            "can_enable_autostart": can_enable_autostart,
            "missing_dependencies": prerequisites["missing"],
            "prerequisite_checks": prerequisites["checks"],
            "arch_package_command": prerequisites["arch_package_command"],
            "state": runtime_state,
            "reason": reason,
            "version": state.get("version", ""),
        }

    @staticmethod
    def _systemctl_failure_detail(result: subprocess.CompletedProcess[str]) -> str:
        """Retain a bounded, single-line systemctl diagnostic for local UI/state."""
        parts = [
            str(value).strip()
            for value in (getattr(result, "stderr", ""), getattr(result, "stdout", ""))
            if isinstance(value, str) and value.strip()
        ]
        detail = " ".join(parts)
        detail = "".join(char if char.isprintable() else " " for char in detail)
        detail = " ".join(detail.split())
        if not detail:
            return "systemctl retornou código " + str(result.returncode)
        return detail[:220]

    def start_build(self) -> dict[str, Any]:
        prerequisites = self.build_prerequisites()
        if not prerequisites["ready"]:
            raise RuntimeError("sd_cpp_build_prerequisites_missing")
        if not self._systemd_available():
            raise RuntimeError("systemd_user_unavailable")
        if self._unit_conflict(self.build_unit_path, BUILD_UNIT_MARKER):
            raise RuntimeError("sd_cpp_build_unit_conflict")
        if self._systemctl("is-active", "--quiet", BUILD_UNIT_NAME).returncode == 0:
            return self.status()
        self._validate_service_dir()
        for path in (
            self.ai_root, self.ai_root / "Executors", self.executor_root,
            self.source_dir, self.build_dir, self.ai_root / "Logs",
            self.state_path.parent
        ):
            _reject_symlink_components(path, "sd_cpp_executor_path_unsafe")
        self.executor_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        (self.ai_root / "Logs").mkdir(parents=True, exist_ok=True, mode=0o700)
        self.state_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not self.marker_path.exists():
            if any(self.executor_root.iterdir()):
                raise RuntimeError("sd_cpp_executor_directory_not_empty")
            fd = os.open(self.marker_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="ascii") as handle:
                handle.write(UPSTREAM_COMMIT + "\n")
        elif self.marker_path.is_symlink() or not self.marker_path.is_file():
            raise RuntimeError("sd_cpp_executor_marker_unsafe")
        script = Path(__file__).resolve()
        arguments = [sys.executable, str(script), "--build-worker"]
        content = "\n".join([
            BUILD_UNIT_MARKER,
            "[Unit]",
            "Description=Build stable-diffusion.cpp with Vulkan for IAlocal",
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
            "RestrictSUIDSGID=yes",
            "Nice=10",
            "MemoryHigh=" + BUILD_MEMORY_HIGH,
            "MemoryMax=" + BUILD_MEMORY_MAX,
            "TasksMax=256",
            "UMask=0077",
            "StandardOutput=journal",
            "StandardError=journal",
            "SyslogIdentifier=ialocal-sd-cpp-build",
            "ReadWritePaths=" + " ".join(_systemd_quote(str(path)) for path in (
                self.executor_root, self.ai_root / "Logs", self.state_path.parent
            )),
            "",
        ])
        self._write_unit_file(self.build_unit_path, content)
        daemon_reload = self._systemctl("daemon-reload")
        if daemon_reload.returncode != 0:
            raise RuntimeError("sd_cpp_systemd_reload_failed")
        log_path = self.ai_root / "Logs" / "stable-diffusion-cpp-vulkan-build.log"
        reset = self._systemctl("reset-failed", BUILD_UNIT_NAME)
        if reset.returncode != 0 and "not loaded" not in (reset.stderr or "").lower():
            raise RuntimeError("sd_cpp_build_reset_failed")
        self._write_state("queued", log_file=str(log_path), message="Build enfileirado no systemd do usuário")
        start = self._systemctl("--no-block", "start", BUILD_UNIT_NAME, timeout=8.0)
        if start.returncode != 0:
            diagnostic = self._systemctl_failure_detail(start)
            self._write_state(
                "failed", log_file=str(log_path), error="sd_cpp_build_start_failed",
                diagnostic=diagnostic, systemctl_returncode=start.returncode,
            )
            raise RuntimeError("sd_cpp_build_start_failed: " + diagnostic)
        return self.status()

    def build_worker(self) -> int:
        log_dir = self.ai_root / "Logs"
        for path in (self.ai_root, self.executor_root, self.source_dir, self.build_dir, log_dir, self.state_path.parent):
            _reject_symlink_components(path, "sd_cpp_executor_path_unsafe")
        log_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        log_path = log_dir / "stable-diffusion-cpp-vulkan-build.log"
        self._write_state("building", log_file=str(log_path), message="Cloning pinned source and initializing submodules")
        try:
            if not self.marker_path.is_file() or self.marker_path.is_symlink():
                raise RuntimeError("sd_cpp_executor_marker_unsafe")
            if self.marker_path.read_text(encoding="ascii").strip() != UPSTREAM_COMMIT:
                raise RuntimeError("sd_cpp_executor_marker_mismatch")
            source_exists = self.source_dir.exists()
            if source_exists:
                if self.source_dir.is_symlink() or not (self.source_dir / ".git").is_dir():
                    raise RuntimeError("sd_cpp_source_path_conflict")
                origin = subprocess.run(
                    ["git", "-C", str(self.source_dir), "remote", "get-url", "origin"],
                    capture_output=True, text=True, timeout=8, check=False,
                )
                if origin.returncode != 0 or origin.stdout.strip().rstrip("/") != UPSTREAM_REPOSITORY.rstrip("/"):
                    raise RuntimeError("sd_cpp_source_remote_mismatch")
                fetch = ["git", "-C", str(self.source_dir), "fetch", "--depth", "1", "origin", UPSTREAM_COMMIT]
                self._run_build_command(fetch, log_path, "Fetching pinned upstream commit")
                checkout = ["git", "-C", str(self.source_dir), "checkout", "--detach", "FETCH_HEAD"]
                self._run_build_command(checkout, log_path, "Checking out pinned upstream commit")
            else:
                self.source_dir.parent.mkdir(parents=True, exist_ok=True)
                self._run_build_command(
                    ["git", "init", str(self.source_dir)],
                    log_path, "Initializing local source checkout",
                )
                self._run_build_command(
                    ["git", "-C", str(self.source_dir), "remote", "add", "origin", UPSTREAM_REPOSITORY],
                    log_path, "Registering upstream remote",
                )
                self._run_build_command(
                    ["git", "-C", str(self.source_dir), "fetch", "--depth", "1", "origin", UPSTREAM_COMMIT],
                    log_path, "Fetching pinned upstream commit",
                )
                self._run_build_command(
                    ["git", "-C", str(self.source_dir), "checkout", "--detach", "FETCH_HEAD"],
                    log_path, "Checking out pinned upstream commit",
                )
            self._run_build_command(
                ["git", "-C", str(self.source_dir), "submodule", "update", "--init", "--recursive", "--depth", "1"],
                log_path, "Fetching pinned submodules",
            )
            head = subprocess.run(
                ["git", "-C", str(self.source_dir), "rev-parse", "HEAD"],
                capture_output=True, text=True, timeout=8, check=False,
            )
            if head.returncode != 0 or head.stdout.strip() != UPSTREAM_COMMIT:
                raise RuntimeError("sd_cpp_pinned_commit_verification_failed")
            worktree = subprocess.run(
                ["git", "-C", str(self.source_dir), "status", "--porcelain", "--untracked-files=normal"],
                capture_output=True, text=True, timeout=8, check=False,
            )
            if worktree.returncode != 0 or (worktree.stdout or "").strip():
                raise RuntimeError("sd_cpp_source_tree_dirty")
            if self.build_dir.is_symlink():
                raise RuntimeError("sd_cpp_build_path_unsafe")
            self.build_dir.mkdir(parents=True, exist_ok=True)
            configure = [
                "cmake", "-S", str(self.source_dir), "-B", str(self.build_dir),
                "-DCMAKE_BUILD_TYPE=Release",
                "-DSD_VULKAN=ON",
                "-DSD_BUILD_EXAMPLES=ON",
                "-DSD_SERVER_BUILD_FRONTEND=OFF",
                "-DSD_WEBP=OFF",
                "-DSD_WEBM=OFF",
                "-DSD_OPENSSL=OFF",
                "-DGGML_NATIVE=ON",
            ]
            self._run_build_command(configure, log_path, "Configuring the Vulkan build")
            self._run_build_command(
                ["cmake", "--build", str(self.build_dir), "--target", "sd-server", "--config", "Release",
                 "--parallel", str(BUILD_PARALLELISM)],
                log_path, "Compiling the server (bounded to one parallel job)",
            )
            if not self.binary_path.is_file() or not os.access(self.binary_path, os.X_OK):
                raise RuntimeError("sd_cpp_server_binary_missing_after_build")
            version = subprocess.run(
                [str(self.binary_path), "--version"], cwd=str(self.build_dir),
                capture_output=True, text=True, timeout=10, check=False,
            )
            if version.returncode != 0:
                raise RuntimeError("sd_cpp_server_version_probe_failed")
            version_text = (version.stdout or "").strip()[:160]
            self._write_state(
                "built", log_file=str(log_path), version=version_text,
                message="Vulkan server compiled; device availability still needs runtime validation",
            )
            return 0
        except Exception as exc:
            self._write_state("failed", log_file=str(log_path), error=str(exc)[:240])
            return 1

    @staticmethod
    def _run_build_command(command: list[str], log_path: Path, label: str) -> None:
        with log_path.open("a", encoding="utf-8") as log:
            log.write("\n\n===== " + label + " =====\n")
            log.write("$ " + " ".join(command) + "\n")
            log.flush()
            result = subprocess.run(
                command,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=False,
                timeout=6 * 60 * 60,
            )
        if result.returncode != 0:
            raise RuntimeError("sd_cpp_build_step_failed:" + label.replace(" ", "_"))

    def start(self) -> dict[str, Any]:
        current = self._server_status()
        if current:
            # Only enable autostart for a server already running under our unit.
            # Never adopt an external process or create a second service for it.
            if not self._unit_owned(self.unit_path, UNIT_MARKER):
                raise RuntimeError("sd_cpp_external_server_not_managed")
            if not self._systemd_available():
                raise RuntimeError("systemd_user_unavailable")
            service_active = self._systemctl("is-active", "--quiet", UNIT_NAME).returncode == 0
            if not service_active:
                raise RuntimeError("sd_cpp_external_server_not_managed")
            enable = self._systemctl("enable", UNIT_NAME)
            if enable.returncode != 0:
                raise RuntimeError("sd_cpp_systemd_enable_failed")
            return self.status()

        devices = self._list_devices()
        can_start_binary = self.binary_path.is_file() and os.access(self.binary_path, os.X_OK)
        if not can_start_binary:
            raise RuntimeError("sd_cpp_not_built")
        if self._select_vulkan_device(devices) is None:
            raise RuntimeError("sd_cpp_vulkan_device_not_found")
        if not self._systemd_available():
            raise RuntimeError("systemd_user_unavailable")
        if self._unit_conflict(self.unit_path, UNIT_MARKER):
            raise RuntimeError("sd_cpp_service_unit_conflict")
        self._write_unit(devices)
        daemon_reload = self._systemctl("daemon-reload")
        if daemon_reload.returncode != 0:
            raise RuntimeError("sd_cpp_systemd_reload_failed")
        enable = self._systemctl("enable", UNIT_NAME)
        if enable.returncode != 0:
            raise RuntimeError("sd_cpp_systemd_enable_failed")
        start = self._systemctl("start", UNIT_NAME, timeout=15.0)
        if start.returncode != 0:
            raise RuntimeError("sd_cpp_systemd_start_failed")
        return self.status()

    def stop(self) -> dict[str, Any]:
        if not self._systemd_available():
            raise RuntimeError("systemd_user_unavailable")
        if not self._unit_owned(self.unit_path, UNIT_MARKER):
            raise RuntimeError("sd_cpp_service_not_managed")
        result = self._systemctl("stop", UNIT_NAME, timeout=15.0)
        if result.returncode != 0:
            raise RuntimeError("sd_cpp_systemd_stop_failed")
        return self.status()

    def restart(self) -> dict[str, Any]:
        if not self._systemd_available():
            raise RuntimeError("systemd_user_unavailable")
        if not self._unit_owned(self.unit_path, UNIT_MARKER):
            raise RuntimeError("sd_cpp_service_not_managed")
        if not self.binary_path.is_file() or not os.access(self.binary_path, os.X_OK):
            raise RuntimeError("sd_cpp_not_built")
        devices = self._list_devices()
        if self._select_vulkan_device(devices) is None:
            raise RuntimeError("sd_cpp_vulkan_device_not_found")
        # Regenerate the owned unit before restarting so newly added model roots
        # and resource-policy changes are applied to the running server.
        self._write_unit(devices)
        daemon_reload = self._systemctl("daemon-reload")
        if daemon_reload.returncode != 0:
            raise RuntimeError("sd_cpp_systemd_reload_failed")
        result = self._systemctl("restart", UNIT_NAME, timeout=15.0)
        if result.returncode != 0:
            raise RuntimeError("sd_cpp_systemd_restart_failed")
        return self.status()

    def generate(
        self,
        payload: dict[str, Any],
        *,
        source_image_data: tuple[bytes, str] | None = None,
    ) -> dict[str, Any]:
        prompt = payload.get("prompt")
        negative = payload.get("negative_prompt", "")
        selection = payload.get("model")
        source = payload.get("source_image")
        width = payload.get("width", 512)
        height = payload.get("height", 512)
        steps = payload.get("steps", 20)
        cfg = payload.get("cfg", 7.0)
        seed = payload.get("seed", -1)
        if seed == 0:
            seed = -1
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 4000:
            raise ValueError("invalid_prompt")
        if not isinstance(negative, str) or len(negative) > 2000:
            raise ValueError("invalid_negative_prompt")
        for name, value in (("width", width), ("height", height), ("steps", steps)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError("invalid_" + name)
        if not (256 <= width <= 1536 and width % 64 == 0 and 256 <= height <= 1536 and height % 64 == 0):
            raise ValueError("invalid_dimensions")
        if not 1 <= steps <= 50:
            raise ValueError("invalid_steps")
        if isinstance(cfg, bool) or not isinstance(cfg, (int, float)) or not 1 <= float(cfg) <= 20:
            raise ValueError("invalid_cfg")
        if isinstance(seed, bool) or not isinstance(seed, int) or not -1 <= seed <= 2**32 - 1:
            raise ValueError("invalid_seed")
        if not isinstance(selection, dict):
            raise ValueError("invalid_image_model_selection")
        recipe_id = selection.get("recipe")
        selected_files = selection.get("models")
        if not isinstance(recipe_id, str) or not RECIPE_ID_RE.fullmatch(recipe_id) or not isinstance(selected_files, dict):
            raise ValueError("invalid_image_model_selection")
        if source is not None:
            if not isinstance(source, dict) or set(source) != {"filename", "subfolder", "type", "backend"}:
                raise ValueError("invalid_image_edit_source")
            filename = source.get("filename")
            subfolder = source.get("subfolder")
            source_backend = source.get("backend")
            if (
                not isinstance(filename, str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,180}", filename)
                or filename in (".", "..")
                or not isinstance(subfolder, str)
                or source.get("type") != "output"
                or source_backend not in {"ComfyUI", "stable-diffusion.cpp"}
            ):
                raise ValueError("invalid_image_edit_source")
            source_parts = subfolder.replace("\\", "/").split("/") if subfolder else []
            if not all(
                part not in ("", ".", "..")
                and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,100}", part)
                for part in source_parts
            ):
                raise ValueError("invalid_image_edit_source")
            if source_image_data is None:
                if source_backend != "stable-diffusion.cpp":
                    raise ValueError("image_edit_source_unavailable")
                source_image_data = self.view_image(filename, "/".join(source_parts), "output")
        elif source_image_data is not None:
            raise ValueError("invalid_image_edit_source")

        encoded_source = None
        encoded_mask = None
        edit_strength = payload.get("edit_strength", 0.30)
        mask_data_url = payload.get("mask_image")
        if source is None and mask_data_url is not None:
            raise ValueError("invalid_image_edit_mask")
        if source is not None:
            if (
                isinstance(edit_strength, bool)
                or not isinstance(edit_strength, (int, float))
                or not 0.15 <= float(edit_strength) <= 0.75
            ):
                raise ValueError("invalid_image_edit_strength")
            if (
                not isinstance(source_image_data, tuple)
                or len(source_image_data) != 2
                or not isinstance(source_image_data[0], bytes)
                or not source_image_data[0]
                or len(source_image_data[0]) > MAX_IMAGE_BYTES
            ):
                raise ValueError("invalid_image_edit_source")
            raw_image, content_type = source_image_data
            mime = str(content_type or "").split(";", 1)[0].strip().lower()
            valid_signatures = {
                "image/png": raw_image.startswith(b"\x89PNG\r\n\x1a\n"),
                "image/jpeg": raw_image.startswith(b"\xff\xd8\xff"),
            }
            if mime not in valid_signatures or not valid_signatures[mime]:
                raise ValueError("invalid_image_edit_source")
            source_width, source_height = _image_dimensions(raw_image, mime)
            if (
                not 256 <= source_width <= 1536
                or not 256 <= source_height <= 1536
                or source_width % 64
                or source_height % 64
            ):
                raise ValueError("invalid_image_edit_dimensions")
            encoded_source = "data:" + mime + ";base64," + base64.b64encode(raw_image).decode("ascii")

            if mask_data_url is not None:
                if (
                    not isinstance(mask_data_url, str)
                    or len(mask_data_url) > ((MAX_IMAGE_BYTES + 2) // 3) * 4 + 64
                ):
                    raise ValueError("invalid_image_edit_mask")
                match = re.fullmatch(r"data:image/png;base64,([A-Za-z0-9+/]+={0,2})", mask_data_url)
                if not match:
                    raise ValueError("invalid_image_edit_mask")
                try:
                    raw_mask = base64.b64decode(match.group(1), validate=True)
                except (binascii.Error, ValueError):
                    raise ValueError("invalid_image_edit_mask") from None
                if (
                    not raw_mask
                    or len(raw_mask) > MAX_IMAGE_BYTES
                    or not raw_mask.startswith(b"\\x89PNG\\r\\n\\x1a\\n")
                ):
                    raise ValueError("invalid_image_edit_mask")
                mask_width, mask_height = _image_dimensions(raw_mask, "image/png")
                if (mask_width, mask_height) != (source_width, source_height):
                    raise ValueError("invalid_image_edit_mask_dimensions")
                encoded_mask = "data:image/png;base64," + base64.b64encode(raw_mask).decode("ascii")

        available = self.models()
        choice = next(
            (
                item for item in available["choices"]
                if item["recipe"] == recipe_id and item["model"]["models"] == selected_files
            ),
            None,
        )
        if not choice:
            raise ValueError("sd_cpp_model_selection_unavailable")
        body = {
            "prompt": prompt.strip(),
            "negative_prompt": negative.strip(),
            "model": choice["model"],
            "seed": seed,
            "batch_count": 1,
            "sample_params": {
                "sample_steps": steps,
                "guidance": {"txt_cfg": float(cfg)},
            },
            "output_format": "png",
        }
        if encoded_source is not None:
            # The async native API does not infer dimensions from init_image;
            # derive them from the validated header to preserve source geometry.
            body["init_image"] = encoded_source
            body["width"] = source_width
            body["height"] = source_height
            body["strength"] = float(edit_strength)
            if encoded_mask is not None:
                body["mask_image"] = encoded_mask
        else:
            body["width"] = width
            body["height"] = height

        result = self._json("/sdcpp/v1/img_gen", body)
        job_id = result.get("id") if isinstance(result, dict) else None
        if not isinstance(job_id, str) or not JOB_ID_RE.fullmatch(job_id):
            raise RuntimeError("sd_cpp_invalid_job_response")
        return {
            "backend": "stable-diffusion.cpp",
            "prompt_id": "sdcpp_" + job_id,
            "status": "queued",
            "seed": 0 if seed == -1 else seed,
        }

    def history(self, prompt_id: str) -> dict[str, Any]:
        if not isinstance(prompt_id, str) or not prompt_id.startswith("sdcpp_"):
            raise ValueError("invalid_sd_cpp_job_id")
        job_id = prompt_id[len("sdcpp_"):]
        if not JOB_ID_RE.fullmatch(job_id):
            raise ValueError("invalid_sd_cpp_job_id")
        result = self._json("/sdcpp/v1/jobs/" + urllib.parse.quote(job_id, safe=""))
        status = result.get("status")
        if status in ("failed", "cancelled"):
            error = result.get("error")
            detail = error.get("message") if isinstance(error, dict) else "stable_diffusion_cpp_generation_failed"
            if isinstance(detail, str) and detail.startswith("Error: "):
                detail = detail[7:]
            return {"prompt_id": prompt_id, "status": "failed", "error": str(detail)[:240], "images": []}
        if status != "completed":
            return {"prompt_id": prompt_id, "status": "running", "images": []}
        job_result = result.get("result")
        images = job_result.get("images", []) if isinstance(job_result, dict) else []
        if not isinstance(images, list) or not images:
            raise RuntimeError("sd_cpp_completed_job_without_image")
        references: list[dict[str, str]] = []
        for index, item in enumerate(images[:4]):
            encoded = item.get("b64_json") if isinstance(item, dict) else None
            if not isinstance(encoded, str) or len(encoded) > ((MAX_IMAGE_BYTES + 2) // 3) * 4 + 8:
                raise RuntimeError("sd_cpp_image_payload_invalid")
            try:
                raw = base64.b64decode(encoded, validate=True)
            except (binascii.Error, ValueError):
                raise RuntimeError("sd_cpp_image_payload_invalid") from None
            if not raw or len(raw) > MAX_IMAGE_BYTES or not raw.startswith(b"\x89PNG\r\n\x1a\n"):
                raise RuntimeError("sd_cpp_invalid_image_response")
            filename = "sdcpp_" + job_id + "_" + str(index) + ".png"
            self._save_output(filename, raw)
            references.append({"filename": filename, "subfolder": "sdcpp", "type": "output"})
        return {"prompt_id": prompt_id, "status": "completed", "images": references}

    def _save_output(self, filename: str, raw: bytes) -> None:
        if not FILENAME_RE.fullmatch(filename):
            raise ValueError("invalid_image_reference")
        _reject_symlink_components(self.output_dir, "sd_cpp_output_path_unsafe")
        self.output_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        target = self.output_dir / filename
        if target.is_symlink():
            raise RuntimeError("sd_cpp_output_path_unsafe")
        fd, temporary = tempfile.mkstemp(prefix=".image-", dir=str(self.output_dir))
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)
            os.chmod(target, 0o600)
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

    def view_image(self, filename: str, subfolder: str = "", image_type: str = "output") -> tuple[bytes, str]:
        if not FILENAME_RE.fullmatch(filename) or subfolder != "sdcpp" or image_type != "output":
            raise ValueError("invalid_image_reference")
        try:
            _reject_symlink_components(self.output_dir, "invalid_image_reference")
        except RuntimeError:
            raise ValueError("invalid_image_reference") from None
        target = self.output_dir / filename
        if target.is_symlink():
            raise ValueError("invalid_image_reference")
        try:
            resolved_root = self.output_dir.resolve(strict=True)
            resolved = target.resolve(strict=True)
            resolved.relative_to(resolved_root)
            if not resolved.is_file() or resolved.stat().st_size > MAX_IMAGE_BYTES:
                raise ValueError("invalid_image_reference")
            raw = resolved.read_bytes()
        except (OSError, ValueError, RuntimeError):
            raise ValueError("invalid_image_reference") from None
        if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
            raise RuntimeError("sd_cpp_invalid_image_response")
        return raw, "image/png"

    def _build_worker_cli(self) -> int:
        if len(sys.argv) > 1 and sys.argv[1] == "--build-worker":
            manager = StableDiffusionCppRuntimeManager()
            return manager.build_worker()
        return 0


if __name__ == "__main__":
    raise SystemExit(StableDiffusionCppRuntimeManager()._build_worker_cli())
