"""Managed experimental RustingStrata + Qwen3 MoE installation.

Only pinned upstream artifacts are downloaded. Files are streamed to .part files,
resumed when possible, SHA-256 checked, and atomically installed.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

import adaptive_memory_controller
import gguf_inspector

RUNTIME_VERSION = "1.8.5"
RUNTIME_SIZE_BYTES = 34_553_352
RUNTIME_SHA256 = "e540a2008f7f70496245c954280025b7ac8ce5f8806ccba5667960206cf91b35"
RUNTIME_URL = (
    "https://github.com/RustingStudio/RustingStrata/releases/download/"
    "v1.8.5/rustingstrata-linux-x86_64"
)
MODEL_ID = "Qwen3-30B-A3B-Instruct-2507"
MODEL_QUANT = "UD-Q2_K_XL"
MODEL_FILENAME = "Qwen3-30B-A3B-Instruct-2507-UD-Q2_K_XL.gguf"
MODEL_SIZE_BYTES = 11_787_538_848
MODEL_SHA256 = "762f4cb878317f68c2764c1c83a0e45ef3a9b0a0ebe71972a23c67ce5b08a37b"
MODEL_URL = (
    "https://huggingface.co/unsloth/Qwen3-30B-A3B-Instruct-2507-GGUF/"
    "resolve/main/Qwen3-30B-A3B-Instruct-2507-UD-Q2_K_XL.gguf"
)
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8087
SERVER_URL = f"http://{SERVER_HOST}:{SERVER_PORT}"
_DISK_RESERVE_BYTES = 768 * 1024 * 1024
_READ_CHUNK_BYTES = 1024 * 1024


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    if path.is_symlink() or temporary.is_symlink():
        raise RuntimeError("experimental_state_path_unsafe")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            block = stream.read(8 * 1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def _tail(path: Path, limit: int = 6000) -> str:
    try:
        with path.open("rb") as stream:
            stream.seek(0, os.SEEK_END)
            size = stream.tell()
            stream.seek(max(0, size - limit), os.SEEK_SET)
            return stream.read(limit).decode("utf-8", errors="replace")
    except OSError:
        return ""


class ExperimentalRuntimeManager:
    """Owns the experimental runtime, verified model and local server lifecycle."""

    def __init__(self, ai_root: Path | str):
        self.ai_root = Path(ai_root).expanduser().resolve()
        self.root = self.ai_root / "Models" / "Experimental" / "RustingStrata"
        self.runtime_dir = self.root / "runtime"
        self.runtime_path = self.runtime_dir / "rustingstrata"
        self.runtime_meta = self.runtime_dir / "verified.json"
        self.model_dir = self.root / "models"
        self.model_path = self.model_dir / MODEL_FILENAME
        self.model_meta = self.model_dir / (MODEL_FILENAME + ".verified.json")
        self.log_path = self.root / "logs" / "rustingstrata.log"
        self.pid_path = self.root / "server.json"
        self._lock = threading.RLock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._speed_samples: dict[str, dict[str, float | int]] = {}
        self._cancel_events: dict[str, threading.Event] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._process: subprocess.Popen[Any] | None = None
        self._log_handle: Any = None

    def _ensure_layout(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        resolved = self.root.resolve()
        if self.ai_root != resolved and self.ai_root not in resolved.parents:
            raise RuntimeError("experimental_storage_path_unsafe")
        for directory in (self.runtime_dir, self.model_dir, self.log_path.parent):
            directory.mkdir(parents=True, exist_ok=True)
            real = directory.resolve()
            if self.ai_root != real and self.ai_root not in real.parents:
                raise RuntimeError("experimental_storage_path_unsafe")

    @staticmethod
    def _verified_file(path: Path, marker_path: Path, expected_size: int, expected_sha: str) -> bool:
        try:
            if path.is_symlink() or not path.is_file():
                return False
            stat = path.stat()
            marker = _read_json(marker_path)
            return (
                stat.st_size == expected_size
                and marker.get("sha256") == expected_sha
                and marker.get("size_bytes") == expected_size
                and marker.get("mtime_ns") == stat.st_mtime_ns
                and marker.get("inode") == stat.st_ino
            )
        except OSError:
            return False

    def _runtime_installed(self) -> bool:
        return (
            self._verified_file(
                self.runtime_path, self.runtime_meta, RUNTIME_SIZE_BYTES, RUNTIME_SHA256
            )
            and os.access(self.runtime_path, os.X_OK)
        )

    def _model_installed(self) -> bool:
        return self._verified_file(
            self.model_path, self.model_meta, MODEL_SIZE_BYTES, MODEL_SHA256
        )

    def _process_matches(self, pid: int) -> bool:
        if pid <= 1:
            return False
        try:
            raw = Path(f"/proc/{pid}/cmdline").read_bytes()
            return (
                str(self.runtime_path).encode() in raw
                and str(self.model_path).encode() in raw
                and b"serve" in raw
            )
        except OSError:
            return False

    def _server_info(self) -> dict[str, Any]:
        state = _read_json(self.pid_path)
        pid = state.get("pid")
        running = False
        if isinstance(pid, int) and self._process_matches(pid):
            running = True
        elif state:
            try:
                self.pid_path.unlink(missing_ok=True)
            except OSError:
                pass
        if self._process is not None and self._process.poll() is not None:
            running = False
            self._process = None
            self._log_handle = None
            self.pid_path.unlink(missing_ok=True)
        context_tokens = state.get("context_tokens") if running else None
        capacity_plan = state.get("capacity_plan") if running and isinstance(state.get("capacity_plan"), dict) else {}
        return {
            "running": running,
            "pid": pid if running else None,
            "url": SERVER_URL if running else "",
            "context_tokens": context_tokens,
            "capacity_plan": capacity_plan,
            "log_tail": _tail(self.log_path),
        }

    def status(self) -> dict[str, Any]:
        self._ensure_layout()
        disk = shutil.disk_usage(self.root)
        with self._lock:
            jobs = {
                name: dict(job)
                for name, job in self._jobs.items()
            }
        runtime_ok = self._runtime_installed()
        model_ok = self._model_installed()
        return {
            "runtime": {
                "installed": runtime_ok,
                "version": RUNTIME_VERSION if runtime_ok else None,
                "path": str(self.runtime_path) if runtime_ok else "",
                "download_bytes": RUNTIME_SIZE_BYTES,
                "sha256": RUNTIME_SHA256,
            },
            "model": {
                "installed": model_ok,
                "verified": model_ok,
                "id": MODEL_ID,
                "quantization": MODEL_QUANT,
                "filename": MODEL_FILENAME,
                "path": str(self.model_path) if model_ok else "",
                "size_bytes": MODEL_SIZE_BYTES,
                "sha256": MODEL_SHA256,
                "active_parameters": "3.3B por token",
                "total_parameters": "30.5B",
            },
            "jobs": jobs,
            "storage": {
                "path": str(self.root),
                "free_bytes": disk.free,
                "model_download_requires_bytes": MODEL_SIZE_BYTES + _DISK_RESERVE_BYTES,
                "enough_for_model": disk.free >= MODEL_SIZE_BYTES + _DISK_RESERVE_BYTES,
            },
            "server": self._server_info(),
            "hardware_note": (
                "RX 5700 XT / RDNA 1 ainda não consta como GPU validada pelo RustingStrata. "
                "A inicialização Vulkan é um teste experimental, sem garantia de aceleração."
            ),
        }

    def start_download(self, kind: str) -> dict[str, Any]:
        if kind not in {"runtime", "model"}:
            raise ValueError("experimental_invalid_download_kind")
        self._ensure_layout()
        if kind == "runtime" and self._runtime_installed():
            return {"kind": kind, "status": "already_installed"}
        if kind == "model" and self._model_installed():
            return {"kind": kind, "status": "already_installed"}
        with self._lock:
            for other, job in self._jobs.items():
                if job.get("status") == "running":
                    raise RuntimeError("experimental_download_in_progress")
            job_id = uuid.uuid4().hex
            job = {
                "job_id": job_id,
                "kind": kind,
                "status": "running",
                "downloaded_bytes": 0,
                "total_bytes": RUNTIME_SIZE_BYTES if kind == "runtime" else MODEL_SIZE_BYTES,
                "progress": 0.0,
                "speed_bytes_per_second": 0.0,
                "speed_updated_at": time.time(),
                "message": "Preparando transferência",
                "started_at": time.time(),
                "updated_at": time.time(),
            }
            cancel_event = threading.Event()
            thread = threading.Thread(
                target=self._download_worker,
                args=(kind, cancel_event),
                name=f"ialocal-experimental-{kind}",
                daemon=True,
            )
            self._jobs[kind] = job
            self._cancel_events[kind] = cancel_event
            self._threads[kind] = thread
            thread.start()
            return dict(job)

    def install_runtime(self) -> dict[str, Any]:
        return self.start_download("runtime")

    def download_model(self) -> dict[str, Any]:
        return self.start_download("model")

    def cancel(self, kind: str) -> dict[str, Any]:
        if kind not in {"runtime", "model"}:
            raise ValueError("experimental_invalid_download_kind")
        with self._lock:
            event = self._cancel_events.get(kind)
            job = self._jobs.get(kind)
            if not event or not job or job.get("status") != "running":
                return {"kind": kind, "status": "not_running"}
            event.set()
            job["message"] = "Cancelamento solicitado; arquivo parcial será preservado"
            job["updated_at"] = time.time()
            return dict(job)

    def _set_job(self, kind: str, **values: Any) -> None:
        with self._lock:
            job = self._jobs.get(kind)
            if not job:
                return
            job.update(values)
            job["updated_at"] = time.time()
            total = int(job.get("total_bytes") or 0)
            downloaded = int(job.get("downloaded_bytes") or 0)
            job["progress"] = round(min(100.0, downloaded / total * 100.0), 2) if total else 0.0

    def _reset_download_speed(self, kind: str, downloaded_bytes: int, *, now: float | None = None) -> None:
        sample_time = time.monotonic() if now is None else float(now)
        with self._lock:
            self._speed_samples[kind] = {"at": sample_time, "bytes": int(downloaded_bytes)}
            job = self._jobs.get(kind)
            if job:
                job["speed_bytes_per_second"] = 0.0
                job["speed_updated_at"] = time.time()

    def _record_download_progress(self, kind: str, downloaded_bytes: int, *, now: float | None = None) -> bool:
        sample_time = time.monotonic() if now is None else float(now)
        with self._lock:
            job = self._jobs.get(kind)
            sample = self._speed_samples.get(kind)
            if not job or not sample or job.get("status") != "running":
                return False
            elapsed = sample_time - float(sample["at"])
            if elapsed < 0.8:
                return False
            previous_bytes = int(sample["bytes"])
            current_bytes = max(previous_bytes, int(downloaded_bytes))
            instantaneous = (current_bytes - previous_bytes) / elapsed
            previous_speed = max(0.0, float(job.get("speed_bytes_per_second") or 0.0))
            smoothed = instantaneous if previous_speed <= 0 else previous_speed * 0.65 + instantaneous * 0.35
            updated_at = time.time()
            job.update({
                "downloaded_bytes": current_bytes,
                "speed_bytes_per_second": round(smoothed, 1),
                "speed_updated_at": updated_at,
                "updated_at": updated_at,
            })
            total = int(job.get("total_bytes") or 0)
            job["progress"] = round(min(100.0, current_bytes / total * 100.0), 2) if total else 0.0
            sample["at"] = sample_time
            sample["bytes"] = current_bytes
            return True

    def _download_worker(self, kind: str, cancel_event: threading.Event) -> None:
        try:
            self._download_asset(kind, cancel_event)
            self._set_job(
                kind, status="completed", progress=100.0,
                speed_bytes_per_second=0.0, speed_updated_at=time.time(),
                message="Download verificado e instalado",
            )
        except RuntimeError as exc:
            message = str(exc)
            state = "cancelled" if message == "experimental_download_cancelled" else "failed"
            self._set_job(
                kind, status=state, speed_bytes_per_second=0.0,
                speed_updated_at=time.time(), message=message, error=message,
            )
        except Exception as exc:
            self._set_job(
                kind, status="failed", speed_bytes_per_second=0.0,
                speed_updated_at=time.time(),
                message="Falha na transferência ou verificação", error=type(exc).__name__,
            )
        finally:
            with self._lock:
                self._cancel_events.pop(kind, None)
                self._threads.pop(kind, None)

    def _download_asset(self, kind: str, cancel_event: threading.Event) -> None:
        if kind == "runtime":
            url, expected_size, expected_sha = RUNTIME_URL, RUNTIME_SIZE_BYTES, RUNTIME_SHA256
            destination, marker = self.runtime_path, self.runtime_meta
            allowed_hosts = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
            final_name = "RustingStrata"
        else:
            url, expected_size, expected_sha = MODEL_URL, MODEL_SIZE_BYTES, MODEL_SHA256
            destination, marker = self.model_path, self.model_meta
            allowed_hosts = {"huggingface.co", "hf.co"}
            final_name = MODEL_FILENAME
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.is_symlink():
            raise RuntimeError("experimental_destination_is_symlink")
        partial = destination.with_name(destination.name + ".part")
        if partial.is_symlink() or marker.is_symlink():
            raise RuntimeError("experimental_partial_path_unsafe")
        offset = partial.stat().st_size if partial.exists() else 0
        if offset > expected_size:
            partial.unlink(missing_ok=True)
            offset = 0
        free = shutil.disk_usage(destination.parent).free
        required = max(0, expected_size - offset) + _DISK_RESERVE_BYTES
        if free < required:
            raise RuntimeError("experimental_insufficient_disk_space")
        self._set_job(
            kind,
            downloaded_bytes=offset,
            total_bytes=expected_size,
            message=f"Transferindo {final_name}",
        )
        if offset < expected_size:
            self._stream_to_partial(kind, url, partial, offset, expected_size, allowed_hosts, cancel_event)
        if cancel_event.is_set():
            raise RuntimeError("experimental_download_cancelled")
        actual_size = partial.stat().st_size
        if actual_size != expected_size:
            raise RuntimeError("experimental_download_incomplete")
        self._set_job(kind, message="Verificando SHA-256")
        digest = _sha256(partial)
        if digest != expected_sha:
            partial.unlink(missing_ok=True)
            raise RuntimeError("experimental_sha256_mismatch")
        if kind == "runtime":
            partial.chmod(0o755)
        os.replace(partial, destination)
        stat = destination.stat()
        _atomic_json(marker, {
            "version": RUNTIME_VERSION if kind == "runtime" else MODEL_ID,
            "sha256": expected_sha,
            "size_bytes": expected_size,
            "mtime_ns": stat.st_mtime_ns,
            "inode": stat.st_ino,
            "verified_at": time.time(),
        })

    def _stream_to_partial(
        self,
        kind: str,
        url: str,
        partial: Path,
        offset: int,
        expected_size: int,
        allowed_hosts: set[str],
        cancel_event: threading.Event,
    ) -> None:
        headers = {"User-Agent": "IAlocal-Experimental-Installer/1.0", "Accept-Encoding": "identity"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        request = urllib.request.Request(url, headers=headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            response = opener.open(request, timeout=90)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"experimental_http_{exc.code}") from exc
        with response:
            host = (urllib.parse.urlparse(response.geturl()).hostname or "").lower()
            if host not in allowed_hosts and not any(host.endswith("." + allowed) for allowed in allowed_hosts):
                raise RuntimeError("experimental_download_redirect_rejected")
            status = getattr(response, "status", response.getcode())
            if offset and status != 206:
                # The origin ignored Range; restart safely instead of appending a full file.
                partial.unlink(missing_ok=True)
                return self._stream_to_partial(kind, url, partial, 0, expected_size, allowed_hosts, cancel_event)
            if status not in {200, 206}:
                raise RuntimeError(f"experimental_http_{status}")
            if offset:
                content_range = response.headers.get("Content-Range", "")
                if not content_range.startswith(f"bytes {offset}-"):
                    raise RuntimeError("experimental_invalid_content_range")
            mode = "ab" if offset else "wb"
            downloaded = offset
            self._reset_download_speed(kind, offset)
            with partial.open(mode) as output:
                while True:
                    if cancel_event.is_set():
                        output.flush()
                        os.fsync(output.fileno())
                        raise RuntimeError("experimental_download_cancelled")
                    block = response.read(_READ_CHUNK_BYTES)
                    if not block:
                        break
                    downloaded += len(block)
                    if downloaded > expected_size:
                        raise RuntimeError("experimental_download_exceeds_expected_size")
                    output.write(block)
                    self._record_download_progress(kind, downloaded)
                output.flush()
                os.fsync(output.fileno())
            self._set_job(
                kind, downloaded_bytes=downloaded,
                speed_bytes_per_second=0.0, speed_updated_at=time.time(),
                message="Transferência recebida; verificando arquivo",
            )

    def _adaptive_context_plan(
        self, *, max_context_tokens: int = adaptive_memory_controller.RUSTINGSTRATA_MAX_CONTEXT_TOKENS
    ) -> dict[str, Any]:
        """Plan the managed Strata window from its GGUF metadata and live capacity."""
        if (
            isinstance(max_context_tokens, bool)
            or not isinstance(max_context_tokens, int)
            or not adaptive_memory_controller.OLLAMA_MIN_CONTEXT_TOKENS <= max_context_tokens <= adaptive_memory_controller.RUSTINGSTRATA_MAX_CONTEXT_TOKENS
        ):
            raise ValueError("experimental_invalid_context_limit")

        memory = adaptive_memory_controller.read_memory_snapshot()
        if int(memory.get("available_bytes") or 0) <= 0:
            raise RuntimeError("experimental_memory_snapshot_unavailable")

        metadata: dict[str, Any] = {}
        native_context = 4096
        try:
            inspection = gguf_inspector.inspect_gguf_sharded_model(
                self.model_path, [self.model_dir]
            )
            header = inspection.get("header") if isinstance(inspection, dict) else {}
            metadata = header if isinstance(header, dict) else {}
            declared_context = metadata.get("context_length")
            if isinstance(declared_context, int) and not isinstance(declared_context, bool) and declared_context > 0:
                native_context = declared_context
        except (OSError, ValueError, RuntimeError):
            # A verified pinned model can still be planned conservatively if the
            # metadata reader cannot inspect it; the backend ceiling stays 4K.
            metadata = {}

        kv = adaptive_memory_controller.estimate_kv_bytes_per_token(
            metadata, cache_precision="q8", overhead_ratio=1.15,
        )
        plan = adaptive_memory_controller.plan_context_from_snapshot(
            memory_snapshot=memory,
            cgroup_snapshot=adaptive_memory_controller.read_cgroup_snapshot(),
            kv_bytes_per_token=int(kv["bytes_per_token"]),
            native_context_tokens=native_context,
            backend_max_context_tokens=max_context_tokens,
            application_max_context_tokens=adaptive_memory_controller.APPLICATION_MAX_CONTEXT_TOKENS,
            minimum_context_tokens=adaptive_memory_controller.OLLAMA_MIN_CONTEXT_TOKENS,
            context_tiers=(adaptive_memory_controller.OLLAMA_MIN_CONTEXT_TOKENS, adaptive_memory_controller.RUSTINGSTRATA_MAX_CONTEXT_TOKENS),
            reserve_bytes=adaptive_memory_controller.DEFAULT_SYSTEM_RESERVE_BYTES,
            non_kv_working_set_bytes=256 * 1024 * 1024,
            target_share=adaptive_memory_controller.TARGET_KV_RAM_SHARE,
        )
        plan["kv_precision"] = "q8"
        plan["kv_estimate_confidence"] = kv["confidence"]
        plan["backend_context_ceiling_tokens"] = max_context_tokens
        if plan["status"] != "approved":
            raise RuntimeError("experimental_memory_context_budget_exceeded")
        return plan

    def start_server(self, *, context_tokens: int | None = None) -> dict[str, Any]:
        self._ensure_layout()
        if not self._runtime_installed():
            raise RuntimeError("experimental_runtime_not_installed_or_unverified")
        if not self._model_installed():
            raise RuntimeError("experimental_model_not_installed_or_unverified")
        current = self._server_info()
        if current["running"]:
            if (
                context_tokens is not None
                and current.get("context_tokens") != context_tokens
            ):
                raise RuntimeError("experimental_server_context_mismatch")
            return current
        if self._process is not None and self._process.poll() is None:
            return {
                "running": True, "pid": self._process.pid, "url": SERVER_URL,
                "context_tokens": None, "capacity_plan": {}, "log_tail": _tail(self.log_path),
            }
        try:
            with socket.create_connection((SERVER_HOST, SERVER_PORT), timeout=0.25):
                raise RuntimeError("experimental_server_port_in_use")
        except OSError:
            pass
        max_context_tokens = (
            adaptive_memory_controller.RUSTINGSTRATA_MAX_CONTEXT_TOKENS
            if context_tokens is None else context_tokens
        )
        capacity_plan = self._adaptive_context_plan(max_context_tokens=max_context_tokens)
        selected_context = int(capacity_plan["selected_context_tokens"])
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        log_handle = self.log_path.open("ab", buffering=0)
        environment = os.environ.copy()
        environment["STRATA_NO_UPDATE_CHECK"] = "1"
        command = [
            str(self.runtime_path), "serve",
            "--model", str(self.model_path),
            "--gpu", "--backend", "vulkan",
            "--ctx", str(selected_context),
            "--kv", "q8",
            "--addr", f"{SERVER_HOST}:{SERVER_PORT}",
        ]
        try:
            process = subprocess.Popen(
                command,
                cwd=str(self.root),
                env=environment,
                stdin=subprocess.DEVNULL,
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                close_fds=True,
                start_new_session=True,
            )
        except OSError as exc:
            log_handle.close()
            raise RuntimeError("experimental_runtime_start_failed") from exc
        time.sleep(0.45)
        if process.poll() is not None:
            log_handle.close()
            raise RuntimeError("experimental_runtime_exited: " + _tail(self.log_path)[-1800:])
        self._process = process
        self._log_handle = log_handle
        _atomic_json(self.pid_path, {
            "pid": process.pid,
            "runtime": str(self.runtime_path),
            "model": str(self.model_path),
            "url": SERVER_URL,
            "context_tokens": selected_context,
            "capacity_plan": capacity_plan,
            "started_at": time.time(),
        })
        return {
            "running": True,
            "pid": process.pid,
            "url": SERVER_URL,
            "context_tokens": selected_context,
            "capacity_plan": capacity_plan,
            "log_tail": _tail(self.log_path),
        }

    def stop_server(self) -> dict[str, Any]:
        state = _read_json(self.pid_path)
        pid = state.get("pid")
        if not isinstance(pid, int) or not self._process_matches(pid):
            self.pid_path.unlink(missing_ok=True)
            self._process = None
            if self._log_handle:
                try:
                    self._log_handle.close()
                except OSError:
                    pass
                self._log_handle = None
            return {"running": False, "stopped": False, "url": ""}
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        deadline = time.monotonic() + 6.0
        while time.monotonic() < deadline and self._process_matches(pid):
            time.sleep(0.1)
        if self._process_matches(pid):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        self.pid_path.unlink(missing_ok=True)
        if self._process is not None:
            try:
                self._process.wait(timeout=1.0)
            except (subprocess.TimeoutExpired, OSError):
                pass
            self._process = None
        if self._log_handle:
            try:
                self._log_handle.close()
            except OSError:
                pass
            self._log_handle = None
        return {"running": False, "stopped": True, "url": ""}


_MANAGERS: dict[str, ExperimentalRuntimeManager] = {}
_MANAGERS_LOCK = threading.RLock()


def get_manager(ai_root: Path | str) -> ExperimentalRuntimeManager:
    key = str(Path(ai_root).expanduser().resolve())
    with _MANAGERS_LOCK:
        manager = _MANAGERS.get(key)
        if manager is None:
            manager = ExperimentalRuntimeManager(key)
            _MANAGERS[key] = manager
        return manager
