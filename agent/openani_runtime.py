# SPDX-License-Identifier: GPL-2.0-only
"""Supervise the local OpenANI-1 producer and bridge its NDJSON protocol."""

from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import threading
import time
import uuid
import wave
from pathlib import Path
from typing import Any


MAX_AVATAR_BYTES = 80 * 1024 * 1024
MAX_SPEECH_BYTES = 8 * 1024 * 1024
MAX_SPEECH_SECONDS = 30.0
MIN_SAMPLE_RATE = 8_000
MAX_SAMPLE_RATE = 96_000
_REQUIRED_BONES = frozenset({"hips", "spine", "head"})
_GESTURE_NAME = re.compile(r"^[a-z][a-z0-9-]{0,31}$")


class OpenAniError(RuntimeError):
    """A bounded, user-safe OpenANI runtime error."""


def inspect_avatar(data: bytes) -> dict[str, Any]:
    """Validate a VRM 0.x/1.0 GLB and return the humanoid bone names."""
    # Transport endpoints enforce their own minimum upload size. The structural
    # validator accepts compact but valid GLB fixtures and keeps the hard upper bound.
    if not isinstance(data, bytes) or not 32 <= len(data) <= MAX_AVATAR_BYTES:
        raise OpenAniError("openani_avatar_size_invalid")
    if data[:4] != b"glTF" or len(data) < 32:
        raise OpenAniError("openani_avatar_glb_invalid")

    version = int.from_bytes(data[4:8], "little")
    declared_length = int.from_bytes(data[8:12], "little")
    json_length = int.from_bytes(data[12:16], "little")
    json_type = int.from_bytes(data[16:20], "little")
    if version != 2 or declared_length != len(data) or json_type != 0x4E4F534A:
        raise OpenAniError("openani_avatar_glb_invalid")
    if json_length < 2 or json_length % 4 or 20 + json_length + 8 > len(data):
        raise OpenAniError("openani_avatar_glb_invalid")

    json_end = 20 + json_length
    document = None
    try:
        document = json.loads(data[20:json_end].decode("utf-8").rstrip("\x00 "))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise OpenAniError("openani_avatar_json_invalid") from None
    asset = document.get("asset") if isinstance(document, dict) else None
    if not isinstance(asset, dict) or asset.get("version") != "2.0":
        raise OpenAniError("openani_avatar_glb_invalid")
    buffers = document.get("buffers")
    nodes = document.get("nodes")
    skins = document.get("skins")
    if (
        not isinstance(buffers, list) or len(buffers) != 1
        or not isinstance(buffers[0], dict) or buffers[0].get("uri")
        or not isinstance(nodes, list) or not nodes
        or not isinstance(skins, list) or not skins
    ):
        raise OpenAniError("openani_avatar_humanoid_incomplete")
    valid_skin = False
    for skin in skins:
        joints = skin.get("joints") if isinstance(skin, dict) else None
        if isinstance(joints, list) and joints and all(
            type(index) is int and 0 <= index < len(nodes) for index in joints
        ):
            valid_skin = True
            break
    if not valid_skin:
        raise OpenAniError("openani_avatar_humanoid_incomplete")

    binary_length = int.from_bytes(data[json_end:json_end + 4], "little")
    binary_type = int.from_bytes(data[json_end + 4:json_end + 8], "little")
    if (
        binary_type != 0x004E4942 or binary_length < 4 or binary_length % 4
        or json_end + 8 + binary_length != len(data)
    ):
        raise OpenAniError("openani_avatar_glb_invalid")
    if type(buffers[0].get("byteLength")) is not int or not 0 < buffers[0]["byteLength"] <= binary_length:
        raise OpenAniError("openani_avatar_glb_invalid")

    extensions = document.get("extensions")
    if not isinstance(extensions, dict):
        raise OpenAniError("openani_avatar_humanoid_incomplete")
    vrm1 = extensions.get("VRMC_vrm")
    vrm0 = extensions.get("VRM")
    if (vrm1 is not None and not isinstance(vrm1, dict)) or (vrm0 is not None and not isinstance(vrm0, dict)):
        raise OpenAniError("openani_avatar_humanoid_incomplete")
    vrm1 = vrm1 or {}
    vrm0 = vrm0 or {}
    humanoid1 = vrm1.get("humanoid")
    humanoid0 = vrm0.get("humanoid")
    if (humanoid1 is not None and not isinstance(humanoid1, dict)) or (humanoid0 is not None and not isinstance(humanoid0, dict)):
        raise OpenAniError("openani_avatar_humanoid_incomplete")
    humanoid = humanoid1.get("humanBones") if isinstance(humanoid1, dict) else None
    bones: list[str] = []

    if isinstance(humanoid, dict):
        nodes = document.get("nodes") or []
        for name, entry in humanoid.items():
            if (
                isinstance(name, str) and isinstance(entry, dict)
                and type(entry.get("node")) is int
                and 0 <= entry["node"] < len(nodes)
            ):
                bones.append(name)
    else:
        legacy = humanoid0.get("humanBones") if isinstance(humanoid0, dict) else None
        nodes = document.get("nodes") or []
        if isinstance(legacy, list):
            for entry in legacy:
                if (
                    isinstance(entry, dict) and isinstance(entry.get("bone"), str)
                    and type(entry.get("node")) is int
                    and 0 <= entry["node"] < len(nodes)
                ):
                    bones.append(entry["bone"])

    unique = sorted(set(bones))
    if not _REQUIRED_BONES.issubset(unique) or len(unique) < 20:
        raise OpenAniError("openani_avatar_humanoid_incomplete")
    return {
        "format": "VRM 1.0" if vrm1 else "VRM 0.x",
        "bone_count": len(unique),
        "bones": unique,
        "size_bytes": len(data),
    }


class OpenAniRuntime:
    """One owned producer process per IAlocal Agent process."""

    def __init__(self, ai_root: str | Path):
        self.ai_root = Path(ai_root).expanduser()
        self.state_root = self.ai_root / "Executors" / "Avatar" / "OpenANI"
        self.avatar_path = self.state_root / "active-avatar.vrm"
        self.log_path = self.state_root / "producer.log"
        self._lock = threading.RLock()
        self._process: subprocess.Popen[str] | None = None
        self._stdout_thread: threading.Thread | None = None
        self._messages: queue.Queue[dict[str, Any]] = queue.Queue()
        self._ready: dict[str, Any] | None = None
        self._avatar: dict[str, Any] | None = None
        self._log_stream: Any = None
        self._last_activity = time.monotonic()
        self._monitor_thread: threading.Thread | None = None

    @staticmethod
    def _safe_directory(path: Path) -> None:
        if path.is_symlink():
            raise OpenAniError("openani_state_directory_unsafe")
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        if path.is_symlink() or not path.is_dir():
            raise OpenAniError("openani_state_directory_unsafe")
        try:
            os.chmod(path, 0o700)
        except OSError:
            raise OpenAniError("openani_state_directory_unavailable") from None

    def _runtime_paths(self) -> tuple[Path | None, Path | None]:
        managed_root = self.ai_root / "Environments" / "Avatar" / "OpenANI"
        code_override = os.environ.get("IALOCAL_OPENANI_CODE_ROOT", "").strip()
        python_override = os.environ.get("IALOCAL_OPENANI_PYTHON", "").strip()
        code_candidates = [
            Path(code_override).expanduser() if code_override else managed_root / "OpenANImates" / "models" / "openani-1",
            managed_root / "OpenANImates" / "models" / "openani-1",
            Path.home() / "AI-Experiments" / "OpenANImates" / "models" / "openani-1",
        ]
        python_candidates = [
            Path(python_override).expanduser() if python_override else managed_root / "venv" / "bin" / "python",
            managed_root / "venv" / "bin" / "python",
            Path.home() / ".venvs" / "openani1" / "bin" / "python",
        ]
        code_root = next((path for path in code_candidates if path.is_dir() and not path.is_symlink()), None)
        python = next((path for path in python_candidates if path.is_file() and os.access(path, os.X_OK)), None)
        if code_root is None or python is None:
            return None, None
        code_root = code_root.resolve()
        python = python.absolute()
        if not (code_root / "openani_producer.py").is_file() or not (code_root / "rig.py").is_file():
            return None, None
        return code_root, python

    def status(self) -> dict[str, Any]:
        with self._lock:
            code_root, python = self._runtime_paths()
            alive = self._process is not None and self._process.poll() is None
            return {
                "available": bool(code_root and python),
                "state": "running" if alive else ("ready" if code_root and python else "not_installed"),
                "device": "cpu",
                "avatar_uploaded": self.avatar_path.is_file() and not self.avatar_path.is_symlink(),
                "avatar": self._avatar,
                "face": bool(self._ready and self._ready.get("face")),
                "gestures": list(self._ready.get("gestures") or []) if self._ready else [],
                "runtime_root": str(code_root) if code_root else None,
                "reason": None if code_root and python else "openani_runtime_not_installed",
            }

    def store_avatar(self, data: bytes) -> dict[str, Any]:
        inspection = inspect_avatar(data)
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                self.stop()
            self._safe_directory(self.state_root)
            temporary = self.state_root / (".avatar-" + uuid.uuid4().hex + ".tmp")
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            if hasattr(os, "O_NOFOLLOW"):
                flags |= os.O_NOFOLLOW
            try:
                descriptor = os.open(temporary, flags, 0o600)
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, self.avatar_path)
            except OSError:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass
                raise OpenAniError("openani_avatar_store_failed") from None
            self._avatar = {
                key: value for key, value in inspection.items() if key != "bones"
            }
            self._bones = inspection["bones"]
            return self._avatar

    def _read_stdout(self, process: subprocess.Popen[str]) -> None:
        try:
            assert process.stdout is not None
            for line in process.stdout:
                try:
                    message = json.loads(line)
                    if isinstance(message, dict):
                        self._messages.put(message)
                except json.JSONDecodeError:
                    self._messages.put({"type": "__protocol_error"})
        except (OSError, ValueError):
            pass
        finally:
            self._messages.put({"type": "__process_exit", "return_code": process.poll()})

    def _send(self, payload: dict[str, Any]) -> None:
        process = self._process
        if process is None or process.poll() is not None or process.stdin is None:
            raise OpenAniError("openani_producer_not_running")
        try:
            line = json.dumps(payload, separators=(",", ":"), allow_nan=False)
            process.stdin.write(line + "\n")
            process.stdin.flush()
        except (OSError, ValueError):
            raise OpenAniError("openani_producer_write_failed") from None

    def _next_message(self, timeout: float) -> dict[str, Any]:
        try:
            message = self._messages.get(timeout=timeout)
        except queue.Empty:
            raise OpenAniError("openani_producer_timeout") from None
        if message.get("type") == "__protocol_error":
            raise OpenAniError("openani_producer_protocol_invalid")
        if message.get("type") == "__process_exit":
            raise OpenAniError("openani_producer_exited")
        return message

    def start(self, device: str = "cpu") -> dict[str, Any]:
        if device not in {"cpu", "cuda"}:
            raise OpenAniError("openani_device_invalid")
        with self._lock:
            if self._process is not None and self._process.poll() is None and self._ready:
                return {"ready": True, **self._ready, "already_running": True}
            code_root, python = self._runtime_paths()
            if code_root is None or python is None:
                raise OpenAniError("openani_runtime_not_installed")
            if not self.avatar_path.is_file() or self.avatar_path.is_symlink():
                raise OpenAniError("openani_avatar_not_uploaded")
            avatar_data = self.avatar_path.read_bytes()
            inspection = inspect_avatar(avatar_data)
            self._avatar = {key: value for key, value in inspection.items() if key != "bones"}
            self._bones = inspection["bones"]
            self._safe_directory(self.state_root)
            self._messages = queue.Queue()
            self._ready = None

            try:
                if self.log_path.is_symlink():
                    raise OpenAniError("openani_log_path_unsafe")
                self._log_stream = self.log_path.open("a", encoding="utf-8")
                os.chmod(self.log_path, 0o600)
                self._process = subprocess.Popen(
                    [
                        str(python), "-u", str(code_root / "openani_producer.py"),
                        "--avatar", str(self.avatar_path), "--device", device,
                    ],
                    cwd=code_root,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=self._log_stream,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    env={
                        **os.environ,
                        "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS", "4"),
                        "OPENBLAS_NUM_THREADS": os.environ.get("OPENBLAS_NUM_THREADS", "1"),
                        "MKL_NUM_THREADS": os.environ.get("MKL_NUM_THREADS", "4"),
                        "PYTHONUNBUFFERED": "1",
                    },
                )
            except OSError:
                if self._log_stream is not None:
                    try:
                        self._log_stream.close()
                    except OSError:
                        pass
                    self._log_stream = None
                raise OpenAniError("openani_producer_start_failed") from None
            self._stdout_thread = threading.Thread(
                target=self._read_stdout, args=(self._process,),
                name="ialocal-openani-reader", daemon=True,
            )
            self._stdout_thread.start()
            try:
                self._send({"type": "init", "version": 1, "bones": self._bones})
                ready = self._next_message(timeout=180.0)
                if ready.get("type") != "ready" or ready.get("version") != 1:
                    raise OpenAniError("openani_producer_handshake_invalid")
                self._ready = ready
                self._last_activity = time.monotonic()
                self._monitor_thread = threading.Thread(
                    target=self._watch_idle, name="ialocal-openani-idle-watch", daemon=True
                )
                self._monitor_thread.start()
                return {"ready": True, **ready, "already_running": False}
            except Exception:
                self.stop()
                raise

    def _watch_idle(self) -> None:
        while True:
            time.sleep(5.0)
            with self._lock:
                process = self._process
                if process is None or process.poll() is not None:
                    return
                idle_for = time.monotonic() - self._last_activity
            if idle_for >= 45.0:
                self.stop()
                return

    def sample(self, time_ms: int, state: dict[str, Any]) -> dict[str, Any]:
        if isinstance(time_ms, bool) or not isinstance(time_ms, int) or not 0 <= time_ms <= 3_600_000:
            raise OpenAniError("openani_sample_time_invalid")
        if not isinstance(state, dict):
            raise OpenAniError("openani_sample_state_invalid")
        allowed = {"pose", "activity", "reaction", "contact", "motion_preset"}
        if set(state) - allowed:
            raise OpenAniError("openani_sample_state_invalid")
        safe_state = {
            "pose": str(state.get("pose") or "Front")[:32],
            "activity": str(state.get("activity") or "Idle")[:32],
            "reaction": str(state.get("reaction") or "Neutral")[:32],
            "contact": None,
            "motion_preset": state.get("motion_preset") if state.get("motion_preset") in {"calm", "lively", "weight-shift"} else "calm",
        }
        with self._lock:
            self._last_activity = time.monotonic()
            self._send({"type": "sample", "time_ms": time_ms, "state": safe_state})
            pose = self._next_message(timeout=5.0)
            if pose.get("type") != "pose" or pose.get("time_ms") != time_ms:
                raise OpenAniError("openani_pose_response_invalid")
            return pose

    def gesture(self, name: str, start_ms: int, duration_sec: float) -> dict[str, Any]:
        if not isinstance(name, str) or not _GESTURE_NAME.fullmatch(name):
            raise OpenAniError("openani_gesture_invalid")
        if name not in set((self._ready or {}).get("gestures") or []):
            raise OpenAniError("openani_gesture_unknown")
        if isinstance(start_ms, bool) or not isinstance(start_ms, int) or not 0 <= start_ms <= 3_600_000:
            raise OpenAniError("openani_gesture_time_invalid")
        if not isinstance(duration_sec, (int, float)) or not 0.1 <= float(duration_sec) <= 30:
            raise OpenAniError("openani_gesture_duration_invalid")
        with self._lock:
            self._last_activity = time.monotonic()
            self._send({
                "type": "gesture", "name": name,
                "start_ms": start_ms, "duration_sec": float(duration_sec),
            })
        return {"queued": True, "name": name}

    def speech(self, pcm16: bytes, sample_rate_hz: int, start_ms: int) -> dict[str, Any]:
        if not isinstance(pcm16, bytes) or not pcm16 or len(pcm16) % 2 or len(pcm16) > MAX_SPEECH_BYTES:
            raise OpenAniError("openani_speech_chunk_invalid")
        if isinstance(sample_rate_hz, bool) or not isinstance(sample_rate_hz, int) or not MIN_SAMPLE_RATE <= sample_rate_hz <= MAX_SAMPLE_RATE:
            raise OpenAniError("openani_speech_sample_rate_invalid")
        if len(pcm16) / 2 / sample_rate_hz > MAX_SPEECH_SECONDS:
            raise OpenAniError("openani_speech_duration_invalid")
        if isinstance(start_ms, bool) or not isinstance(start_ms, int) or not 0 <= start_ms <= 3_600_000:
            raise OpenAniError("openani_speech_time_invalid")
        with self._lock:
            self._last_activity = time.monotonic()
            self._send_speech_chunk(pcm16, sample_rate_hz, start_ms)
        return {"queued": True, "sample_rate_hz": sample_rate_hz, "start_ms": start_ms}

    def _send_speech_chunk(self, pcm16: bytes, sample_rate_hz: int, start_ms: int) -> None:
        self._safe_directory(self.state_root)
        path = self.state_root / ("openani-speech-" + uuid.uuid4().hex + ".wav")
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        descriptor = os.open(path, flags, 0o600)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                with wave.open(stream, "wb") as wav_file:
                    wav_file.setnchannels(1)
                    wav_file.setsampwidth(2)
                    wav_file.setframerate(sample_rate_hz)
                    wav_file.writeframes(pcm16)
            self._send({"type": "speech", "wav_path": str(path), "start_ms": start_ms})
        except Exception:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    def stop(self) -> dict[str, Any]:
        with self._lock:
            process = self._process
            if process is None:
                self._ready = None
                for chunk in self.state_root.glob("openani-speech-*.wav"):
                    try:
                        chunk.unlink(missing_ok=True)
                    except OSError:
                        pass
                if self._log_stream is not None:
                    try:
                        self._log_stream.close()
                    except OSError:
                        pass
                    self._log_stream = None
                return {"stopped": True, "already_stopped": True}
            if process.poll() is None:
                try:
                    self._send({"type": "stop"})
                except OpenAniError:
                    pass
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=2)
            try:
                if process.stdin:
                    process.stdin.close()
                if process.stdout:
                    process.stdout.close()
            except OSError:
                pass
            self._process = None
            self._stdout_thread = None
            self._monitor_thread = None
            self._ready = None
            if self._log_stream is not None:
                try:
                    self._log_stream.close()
                except OSError:
                    pass
                self._log_stream = None
            for chunk in self.state_root.glob("openani-speech-*.wav"):
                try:
                    chunk.unlink(missing_ok=True)
                except OSError:
                    pass
            return {"stopped": True, "already_stopped": False}


_MANAGERS: dict[str, OpenAniRuntime] = {}
_MANAGERS_LOCK = threading.Lock()


def get_manager(ai_root: str | Path) -> OpenAniRuntime:
    root = Path(ai_root).expanduser().resolve()
    key = str(root)
    with _MANAGERS_LOCK:
        manager = _MANAGERS.get(key)
        if manager is None:
            manager = OpenAniRuntime(root)
            _MANAGERS[key] = manager
        return manager
