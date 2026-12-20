#!/usr/bin/env python3
"""Private, atomic persistence for IAlocal UI and image-generation preferences."""
from __future__ import annotations
import json
import math
import os
import re
import shutil
import stat
import threading
import uuid
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 4
DEFAULT_IMAGE_GENERATION_SETTINGS: dict[str, Any] = {
    "chat_model": "auto", "chat_edit_strength": "0.30",
    "chat_width": 512, "chat_height": 512, "chat_steps": 20, "chat_cfg": 7.0, "chat_seed": 0,
    "chat_negative_prompt": "",
    "studio_model": "auto", "studio_prompt": "", "studio_negative_prompt": "",
    "studio_width": 512, "studio_height": 512, "studio_steps": 20, "studio_cfg": 7.0, "studio_seed": 0,
}
DEFAULT_GPU_FAN_SETTINGS: dict[str, Any] = {"enabled": False, "profile": "balanced", "max_rpm": None}
DEFAULT_SETTINGS: dict[str, Any] = {
    "chat_font_size": 13, "chat_think_enabled": False, "think_mode": "normal", "chat_auto_speak": False,
    "sidebar_pinned_open": False, "gpu_power_percent": None,
    "gpu_fan": dict(DEFAULT_GPU_FAN_SETTINGS),
    "image_generation": dict(DEFAULT_IMAGE_GENERATION_SETTINGS),
}
SETTING_KEYS = frozenset(DEFAULT_SETTINGS)
IMAGE_GENERATION_STRING_FIELDS = {
    "chat_model": 512, "studio_model": 512, "chat_negative_prompt": 2000,
    "studio_prompt": 4000, "studio_negative_prompt": 2000,
}
MODEL_SELECTION_RE = re.compile(r"^[A-Za-z0-9_./:%|+@ -]{1,512}$")
MAX_SETTINGS_BYTES = 64 * 1024
_WRITE_LOCK = threading.RLock()


def _default_settings() -> dict[str, Any]:
    settings = dict(DEFAULT_SETTINGS)
    settings["image_generation"] = dict(DEFAULT_IMAGE_GENERATION_SETTINGS)
    settings["gpu_fan"] = dict(DEFAULT_GPU_FAN_SETTINGS)
    return settings


def _validate_gpu_fan_patch(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or not value:
        raise ValueError("invalid_gpu_fan_settings")
    unknown = set(value) - set(DEFAULT_GPU_FAN_SETTINGS)
    if unknown:
        raise ValueError("unknown_gpu_fan_setting")
    normalized: dict[str, Any] = {}
    for key, item in value.items():
        if key == "enabled":
            if type(item) is not bool:
                raise ValueError("invalid_gpu_fan_enabled")
        elif key == "profile":
            if not isinstance(item, str) or item not in {"quiet", "balanced", "cooling"}:
                raise ValueError("invalid_gpu_fan_profile")
        elif key == "max_rpm":
            if item is not None and (type(item) is not int or not 500 <= item <= 50000):
                raise ValueError("invalid_gpu_fan_max_rpm")
        normalized[key] = item
    return normalized


def _validate_image_generation_patch(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or not value:
        raise ValueError("invalid_image_generation_settings")
    unknown = set(value) - set(DEFAULT_IMAGE_GENERATION_SETTINGS)
    if unknown:
        raise ValueError("unknown_image_generation_setting")
    normalized: dict[str, Any] = {}
    for key, item in value.items():
        if key in IMAGE_GENERATION_STRING_FIELDS:
            if not isinstance(item, str) or len(item) > IMAGE_GENERATION_STRING_FIELDS[key] or any(ord(char) < 32 and ord(char) not in {9, 10} for char in item):
                raise ValueError("invalid_" + key)
            if key in {"chat_model", "studio_model"} and item != "auto":
                path_parts = re.split(r"[|/]", item)
                if not MODEL_SELECTION_RE.fullmatch(item) or any(part in {"", ".", ".."} for part in path_parts):
                    raise ValueError("invalid_" + key)
            normalized[key] = item
        elif key == "chat_edit_strength":
            if item not in {"0.30", "0.42", "0.60"}:
                raise ValueError("invalid_chat_edit_strength")
            normalized[key] = item
        elif key in {"chat_width", "chat_height", "studio_width", "studio_height"}:
            if type(item) is not int or not 256 <= item <= 1536 or item % 64:
                raise ValueError("invalid_" + key)
            normalized[key] = item
        elif key in {"chat_steps", "studio_steps"}:
            if type(item) is not int or not 1 <= item <= 50:
                raise ValueError("invalid_" + key)
            normalized[key] = item
        elif key in {"chat_cfg", "studio_cfg"}:
            if isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(float(item)) or not 1 <= float(item) <= 20:
                raise ValueError("invalid_" + key)
            normalized[key] = float(item)
        elif key in {"chat_seed", "studio_seed"}:
            if type(item) is not int or not 0 <= item <= 2**32 - 1:
                raise ValueError("invalid_" + key)
            normalized[key] = item
    return normalized


class IAlocalSettingsStore:
    """Store preferences below the persistent IAlocal AI workspace."""

    def __init__(self, ai_root: str | Path) -> None:
        self.ai_root = Path(ai_root).expanduser()
        self.config_dir = self.ai_root / "Agents" / "ialocal-agent" / "config"
        self.settings_file = self.config_dir / "preferences.json"

    @staticmethod
    def _validate_patch(patch: Any) -> dict[str, Any]:
        if not isinstance(patch, dict) or not patch:
            raise ValueError("settings_patch_required")
        unknown = set(patch) - SETTING_KEYS
        if unknown:
            raise ValueError("unknown_setting")
        normalized: dict[str, Any] = {}
        for key, value in patch.items():
            if key == "chat_font_size":
                if type(value) is not int or not 12 <= value <= 20:
                    raise ValueError("invalid_chat_font_size")
            elif key == "think_mode":
                if not isinstance(value, str) or value not in {"normal", "deep", "extended"}:
                    raise ValueError("invalid_think_mode")
            elif key == "gpu_power_percent":
                if value is not None and (type(value) is not int or not 30 <= value <= 100):
                    raise ValueError("invalid_gpu_power_percent")
            elif key == "image_generation":
                normalized[key] = _validate_image_generation_patch(value)
                continue
            elif key == "gpu_fan":
                normalized[key] = _validate_gpu_fan_patch(value)
                continue
            elif type(value) is not bool:
                raise ValueError("invalid_boolean_setting")
            normalized[key] = value
        return normalized

    def _ensure_safe_directory(self, create: bool) -> None:
        if self.config_dir.is_symlink():
            raise RuntimeError("settings_directory_must_not_be_symlink")
        if create:
            # Directory permission hardening belongs to the write path, never to reads.
            self.config_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.config_dir.exists():
            if not self.config_dir.is_dir():
                raise RuntimeError("settings_directory_invalid")
            # Reads must remain side-effect-free: read-only consumers such as the
            # isolated GPU fan service can inspect preferences without remounting
            # or changing permissions on the configuration directory.
            if create:
                os.chmod(self.config_dir, 0o700)

    def _read(self) -> tuple[dict[str, Any], bool, bool]:
        self._ensure_safe_directory(create=False)
        if self.settings_file.is_symlink():
            raise RuntimeError("settings_file_must_not_be_symlink")
        if not self.settings_file.exists():
            return _default_settings(), False, False
        metadata = self.settings_file.stat()
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > MAX_SETTINGS_BYTES:
            raise RuntimeError("settings_file_invalid")
        try:
            document = json.loads(self.settings_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return _default_settings(), True, True
        version = document.get("schema_version") if isinstance(document, dict) else None
        if not isinstance(document, dict) or version not in {1, 2, 3, SCHEMA_VERSION}:
            return _default_settings(), True, True
        raw_settings = document.get("settings")
        if not isinstance(raw_settings, dict):
            return _default_settings(), True, True
        settings = _default_settings()
        for key in SETTING_KEYS - {"image_generation", "gpu_fan"}:
            if key not in raw_settings:
                continue
            try:
                settings.update(self._validate_patch({key: raw_settings[key]}))
            except ValueError:
                continue
        raw_fan = raw_settings.get("gpu_fan")
        if isinstance(raw_fan, dict):
            try:
                settings["gpu_fan"].update(_validate_gpu_fan_patch(raw_fan))
            except (TypeError, ValueError):
                pass
        raw_image = raw_settings.get("image_generation")
        if isinstance(raw_image, dict):
            for key, item in raw_image.items():
                try:
                    settings["image_generation"].update(_validate_image_generation_patch({key: item}))
                except (TypeError, ValueError):
                    continue
        return settings, True, False

    def _response(self, settings: dict[str, Any], exists: bool, recovered: bool = False) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION, "settings": settings, "exists": exists,
            "recovered": recovered, "storage": "local-agent",
            "config_directory": str(self.config_dir), "settings_file": str(self.settings_file),
        }

    def read(self) -> dict[str, Any]:
        settings, exists, recovered = self._read()
        return self._response(settings, exists, recovered)

    def update(self, patch: Any) -> dict[str, Any]:
        normalized_patch = self._validate_patch(patch)
        with _WRITE_LOCK:
            return self._update_locked(normalized_patch)

    def _update_locked(self, normalized_patch: dict[str, Any]) -> dict[str, Any]:
        settings, exists, recovered = self._read()
        self._ensure_safe_directory(create=True)
        if recovered and self.settings_file.exists():
            backup = self.config_dir / ("preferences.corrupt-" + uuid.uuid4().hex + ".json")
            shutil.copy2(self.settings_file, backup)
            os.chmod(backup, 0o600)
        for key, value in normalized_patch.items():
            if key == "image_generation":
                settings["image_generation"].update(value)
            elif key == "gpu_fan":
                settings["gpu_fan"].update(value)
            else:
                settings[key] = value
        document = {"schema_version": SCHEMA_VERSION, "settings": settings}
        encoded = (json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + chr(10)).encode("utf-8")
        if len(encoded) > MAX_SETTINGS_BYTES:
            raise ValueError("settings_file_too_large")
        temporary = self.config_dir / (".preferences-" + uuid.uuid4().hex + ".tmp")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.settings_file)
            os.chmod(self.settings_file, 0o600)
            try:
                directory_fd = os.open(self.config_dir, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            except OSError:
                pass
        finally:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass
        return self._response(settings, True, False)
