#!/usr/bin/env python3
"""Private, atomic persistence for IAlocal UI preferences."""
from __future__ import annotations

import json
import os
import shutil
import stat
import threading
import uuid
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
DEFAULT_SETTINGS: dict[str, Any] = {
    "chat_font_size": 13,
    "chat_think_enabled": False,
    "chat_auto_speak": False,
    "sidebar_pinned_open": False,
    # None means no explicit GPU policy has been stored yet. The driver default
    # remains untouched until the user chooses a percentage in the Hardware panel.
    "gpu_power_percent": None,
}
SETTING_KEYS = frozenset(DEFAULT_SETTINGS)
MAX_SETTINGS_BYTES = 64 * 1024
_WRITE_LOCK = threading.RLock()


class IAlocalSettingsStore:
    """Store small UI preferences below the installed IAlocal Agent config dir."""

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
            elif key == "gpu_power_percent":
                if value is not None and (type(value) is not int or not 30 <= value <= 100):
                    raise ValueError("invalid_gpu_power_percent")
            elif type(value) is not bool:
                raise ValueError("invalid_boolean_setting")
            normalized[key] = value
        return normalized

    def _ensure_safe_directory(self, create: bool) -> None:
        if self.config_dir.is_symlink():
            raise RuntimeError("settings_directory_must_not_be_symlink")
        if create:
            self.config_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.config_dir.exists():
            if not self.config_dir.is_dir():
                raise RuntimeError("settings_directory_invalid")
            os.chmod(self.config_dir, 0o700)

    def _read(self) -> tuple[dict[str, Any], bool, bool]:
        self._ensure_safe_directory(create=False)
        if self.settings_file.is_symlink():
            raise RuntimeError("settings_file_must_not_be_symlink")
        if not self.settings_file.exists():
            return dict(DEFAULT_SETTINGS), False, False
        metadata = self.settings_file.stat()
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > MAX_SETTINGS_BYTES:
            raise RuntimeError("settings_file_invalid")
        try:
            document = json.loads(self.settings_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return dict(DEFAULT_SETTINGS), True, True
        if not isinstance(document, dict) or document.get("schema_version") != SCHEMA_VERSION:
            return dict(DEFAULT_SETTINGS), True, True
        raw_settings = document.get("settings")
        if not isinstance(raw_settings, dict):
            return dict(DEFAULT_SETTINGS), True, True
        settings = dict(DEFAULT_SETTINGS)
        for key in SETTING_KEYS:
            value = raw_settings.get(key)
            try:
                settings.update(self._validate_patch({key: value}))
            except ValueError:
                # Ignore invalid individual values while preserving the rest of the file.
                continue
        return settings, True, False

    def _response(self, settings: dict[str, Any], exists: bool, recovered: bool = False) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "settings": dict(settings),
            "exists": exists,
            "recovered": recovered,
            "storage": "local-agent",
            "config_directory": str(self.config_dir),
            "settings_file": str(self.settings_file),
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
        settings.update(normalized_patch)
        document = {
            "schema_version": SCHEMA_VERSION,
            "settings": settings,
        }
        encoded = (json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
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
