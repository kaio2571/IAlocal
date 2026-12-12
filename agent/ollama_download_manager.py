#!/usr/bin/env python3
"""Durable lifecycle ledger for Ollama model pulls.

The Ollama API remains the authority for installed weights. This ledger records
IAlocal-initiated attempts so the UI can recover progress, cancellation and
history after a browser reload or Agent restart.
"""
from __future__ import annotations

import fcntl
import json
import os
import queue
import re
import stat
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

JOB_ID_RE = re.compile(r"^[0-9a-f]{32}$")
ACTIVE_STATUSES = {"running", "cancelling"}
TERMINAL_STATUSES = {"completed", "failed", "cancelled", "interrupted", "uninstalled"}
_MAX_HISTORY = 40
_LOCK = threading.RLock()
_ACTIVE: dict[str, dict[str, Any]] = {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


class _CancelSignal:
    """Combines a local event with a cross-process durable cancellation request."""

    def __init__(self, event: threading.Event, state_reader: Callable[[], dict[str, Any]]):
        self._event = event
        self._state_reader = state_reader

    def is_set(self) -> bool:
        if self._event.is_set():
            return True
        try:
            return bool(self._state_reader().get("cancel_requested"))
        except (OSError, ValueError, RuntimeError):
            return self._event.is_set()


class OllamaDownloadManager:
    """Persisted, resumable pull attempts backed by the Ollama pull API."""

    def __init__(
        self,
        root: Path,
        pull: Callable[..., dict[str, Any]],
        validate_model: Callable[[Any], str],
        installed_models: Iterable[str] | None = None,
        ollama_online: bool = False,
        on_complete: Callable[[str], None] | None = None,
    ):
        self.root = Path(root).expanduser().resolve()
        self.jobs_dir = self.root / "Catalog" / "ollama-downloads"
        self.pull = pull
        self.validate_model = validate_model
        self.installed_models = {
            str(name).casefold() for name in (installed_models or []) if str(name).strip()
        }
        self.ollama_online = bool(ollama_online)
        self.on_complete = on_complete
        self._ensure_jobs_dir()

    def _ensure_jobs_dir(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        if self.root.is_symlink() or not self.root.is_dir():
            raise RuntimeError("ollama_download_storage_unsafe")
        cursor = self.root
        try:
            relative = self.jobs_dir.relative_to(self.root)
        except ValueError:
            raise RuntimeError("ollama_download_storage_unsafe") from None
        for part in relative.parts:
            cursor = cursor / part
            try:
                info = cursor.lstat()
                if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                    raise RuntimeError("ollama_download_storage_unsafe")
            except FileNotFoundError:
                cursor.mkdir(mode=0o700)
        resolved = self.jobs_dir.resolve(strict=True)
        if not _inside(resolved, self.root) or resolved != self.jobs_dir:
            raise RuntimeError("ollama_download_storage_unsafe")
        os.chmod(self.jobs_dir, 0o700)

    def _path(self, job_id: str) -> Path:
        if not isinstance(job_id, str) or not JOB_ID_RE.fullmatch(job_id):
            raise ValueError("invalid_ollama_job_id")
        return self.jobs_dir / (job_id + ".json")

    def _lock(self):
        self._ensure_jobs_dir()
        lock_path = self.jobs_dir / ".manager.lock"
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(str(lock_path), flags, 0o600)
        except OSError:
            raise RuntimeError("ollama_download_lock_unavailable") from None
        class _Guard:
            def __enter__(_self):
                try:
                    if not stat.S_ISREG(os.fstat(fd).st_mode):
                        raise RuntimeError("ollama_download_storage_unsafe")
                    os.fchmod(fd, 0o600)
                    fcntl.flock(fd, fcntl.LOCK_EX)
                except Exception:
                    os.close(fd)
                    raise
                return _self
            def __exit__(_self, exc_type, exc, tb):
                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                finally:
                    os.close(fd)
        return _Guard()

    def _read(self, job_id: str) -> dict[str, Any]:
        path = self._path(job_id)
        try:
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_size > 256 * 1024:
                raise RuntimeError("ollama_download_state_unsafe")
            payload = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise FileNotFoundError("ollama_download_not_found") from None
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            raise RuntimeError("ollama_download_state_corrupt") from None
        if not isinstance(payload, dict) or payload.get("job_id") != job_id:
            raise RuntimeError("ollama_download_state_corrupt")
        return payload

    def _write(self, state: dict[str, Any]) -> None:
        job_id = str(state.get("job_id") or "")
        path = self._path(job_id)
        self._ensure_jobs_dir()
        if path.exists() and path.is_symlink():
            raise RuntimeError("ollama_download_storage_unsafe")
        fd, temporary = tempfile.mkstemp(prefix=".ollama-", suffix=".tmp", dir=str(self.jobs_dir))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(state, handle, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, path)
            os.chmod(path, 0o600)
        finally:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass

    @staticmethod
    def _agent_process_alive(pid: Any) -> bool:
        try:
            value = int(pid or 0)
            if value <= 0:
                return False
            os.kill(value, 0)
            if value == os.getpid():
                return True
            command = Path(f"/proc/{value}/cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "ignore")
            return "ialocal_agent.py" in command
        except (OSError, ValueError, OverflowError):
            return False

    def _reconcile(self, state: dict[str, Any]) -> dict[str, Any]:
        status = state.get("status")
        if status in ACTIVE_STATUSES:
            with _LOCK:
                active = _ACTIVE.get(str(state.get("job_id") or ""))
                thread = active.get("thread") if active else None
                alive_here = bool(thread and thread.is_alive())
            agent_pid = int(state.get("agent_pid") or 0)
            # A current Agent process without an in-memory worker cannot own a
            # persisted thread from before a reload or thread failure.
            alive_in_other_agent = agent_pid > 0 and agent_pid != os.getpid() and self._agent_process_alive(agent_pid)
            if not alive_here and not alive_in_other_agent:
                state.update({
                    "status": "interrupted",
                    "stage": "interrupted",
                    "stage_label": "Download interrompido",
                    "error": "agent_process_ended",
                    "cancel_requested": False,
                    "updated_at": _now(),
                })
                self._write(state)
        elif self.ollama_online and status in {"completed", "failed", "cancelled", "interrupted", "uninstalled"}:
            installed = state.get("model", "").casefold() in self.installed_models
            if installed:
                if status != "completed":
                    state.update({
                        "status": "completed",
                        "stage": "completed",
                        "stage_label": "Modelo confirmado no Ollama",
                        "error": "",
                        "cancel_requested": False,
                        "completed_at": state.get("completed_at") or _now(),
                        "updated_at": _now(),
                    })
                    self._write(state)
                state["is_installed"] = True
            elif status == "completed":
                state.update({
                    "status": "uninstalled",
                    "stage": "uninstalled",
                    "stage_label": "Modelo removido do Ollama",
                    "is_installed": False,
                    "updated_at": _now(),
                })
                self._write(state)
            else:
                state["is_installed"] = False
        elif state.get("status") in {"completed", "failed", "cancelled", "interrupted"}:
            state["is_installed"] = None
        return state

    def status(self, job_id: str) -> dict[str, Any]:
        # Serialize the snapshot and reconciliation with worker terminal writes.
        # Without this lock, a stale "cancelling" read could race with a worker
        # writing "cancelled", then overwrite that newer terminal state as
        # "interrupted" after observing the worker thread has exited.
        with _LOCK:
            with self._lock():
                return self._reconcile(self._read(job_id))

    def start(self, model_value: Any) -> dict[str, Any]:
        model = self.validate_model(model_value)
        if not self.ollama_online:
            raise ConnectionError("ollama_unavailable")
        if model.casefold() in self.installed_models:
            raise RuntimeError("ollama_model_already_installed")
        with _LOCK:
            with self._lock():
                records = []
                for path in self.jobs_dir.glob("*.json"):
                    if path.is_symlink() or not JOB_ID_RE.fullmatch(path.stem):
                        continue
                    try:
                        candidate = self._reconcile(self._read(path.stem))
                    except (OSError, ValueError, RuntimeError):
                        continue
                    if candidate.get("model", "").casefold() == model.casefold():
                        records.append(candidate)
                records.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
                for existing in records:
                    if existing.get("status") in ACTIVE_STATUSES:
                        return {**existing, "already_running": True}

                job_id = uuid.uuid4().hex
                state = {
                    "job_id": job_id,
                    "model": model,
                    "status": "running",
                    "stage": "connecting",
                    "stage_label": "Conectando ao Ollama",
                    "progress_scope": "stage",
                    "digest": "",
                    "completed": 0,
                    "total": 0,
                    "progress": None,
                    "cancel_requested": False,
                    "agent_pid": os.getpid(),
                    "started_at": _now(),
                    "updated_at": _now(),
                    "is_installed": False,
                }
                self._write(state)
                cancel_event = threading.Event()
                active = {"cancel_event": cancel_event, "thread": None}
                thread = threading.Thread(
                    target=self._run,
                    args=(job_id, _CancelSignal(cancel_event, lambda: self._read(job_id))),
                    name="ialocal-ollama-pull-" + job_id[:8],
                    daemon=True,
                )
                active["thread"] = thread
                _ACTIVE[job_id] = active
                try:
                    thread.start()
                except RuntimeError:
                    _ACTIVE.pop(job_id, None)
                    state.update({
                        "status": "failed", "stage": "failed",
                        "stage_label": "Não foi possível iniciar o download",
                        "error": "ollama_pull_start_failed", "updated_at": _now(),
                    })
                    self._write(state)
                    raise RuntimeError("ollama_pull_start_failed") from None
                return dict(state)

    def _run(self, job_id: str, cancel_signal: _CancelSignal) -> None:
        try:
            def progress(event: dict[str, Any]) -> None:
                total = max(0, int(event.get("total") or 0))
                completed = max(0, int(event.get("completed") or 0))
                if total:
                    completed = min(completed, total)
                # Serialize progress with cancellation across threads and Agent
                # processes so an in-flight progress event cannot resurrect "running".
                with _LOCK:
                    with self._lock():
                        current = self._read(job_id)
                        if current.get("status") not in ACTIVE_STATUSES or current.get("cancel_requested"):
                            return
                        current.update({
                            "status": "running",
                            "stage": str(event.get("progress_scope") or "stage"),
                            "stage_label": str(event.get("status") or "Baixando modelo")[:160],
                            "progress_scope": str(event.get("progress_scope") or "stage"),
                            "digest": str(event.get("digest") or "")[:96],
                            "completed": completed,
                            "total": total,
                            "progress": round(completed / total * 100, 2) if total else None,
                            "updated_at": _now(),
                        })
                        self._write(current)

            model = self._read(job_id)["model"]
            result = self.pull(model, progress, cancel_event=cancel_signal)
            if self.on_complete and not cancel_signal.is_set():
                try:
                    self.on_complete(model)
                except (OSError, ValueError, RuntimeError):
                    # /api/tags remains authoritative if provenance registration fails.
                    pass

            with _LOCK:
                with self._lock():
                    current = self._read(job_id)
                    if current.get("status") not in ACTIVE_STATUSES:
                        return
                    if current.get("cancel_requested") or cancel_signal.is_set():
                        current.update({
                            "status": "cancelled", "stage": "cancelled",
                            "stage_label": "Download cancelado",
                            "error": "cancelled_by_user",
                            "cancel_requested": False, "updated_at": _now(),
                        })
                    else:
                        # A successful terminal pull is authoritative over the
                        # inventory snapshot taken before the worker started.
                        self.installed_models.add(str(current.get("model") or "").casefold())
                        current.update({
                            "status": "completed",
                            "stage": "completed",
                            "stage_label": "Download concluído",
                            "progress_scope": "stage",
                            "digest": "",
                            "completed": 0,
                            "total": 0,
                            "progress": 100.0,
                            "result": result if isinstance(result, dict) else {},
                            "cancel_requested": False,
                            "is_installed": True,
                            "completed_at": _now(),
                            "updated_at": _now(),
                        })
                    self._write(current)
        except RuntimeError as exc:
            code = str(exc)
            with _LOCK:
                with self._lock():
                    current = self._read(job_id)
                    if current.get("status") not in ACTIVE_STATUSES:
                        return
                    cancelled = (
                        code == "ollama_pull_cancelled" or cancel_signal.is_set()
                        or bool(current.get("cancel_requested"))
                    )
                    current.update({
                        "status": "cancelled" if cancelled else "failed",
                        "stage": "cancelled" if cancelled else "failed",
                        "stage_label": "Download cancelado" if cancelled else "Download falhou",
                        "error": "cancelled_by_user" if cancelled else (
                            code if code in {"ollama_pull_incomplete", "ollama_pull_invalid_stream", "ollama_pull_response_too_large"}
                            else "ollama_pull_failed"
                        ),
                        "cancel_requested": False,
                        "updated_at": _now(),
                    })
                    self._write(current)
        except ConnectionError:
            with _LOCK:
                with self._lock():
                    current = self._read(job_id)
                    if current.get("status") not in ACTIVE_STATUSES:
                        return
                    cancelled = cancel_signal.is_set() or bool(current.get("cancel_requested"))
                    current.update({
                        "status": "cancelled" if cancelled else "failed",
                        "stage": "cancelled" if cancelled else "failed",
                        "stage_label": "Download cancelado" if cancelled else "Ollama indisponível",
                        "error": "cancelled_by_user" if cancelled else "ollama_unavailable",
                        "cancel_requested": False, "updated_at": _now(),
                    })
                    self._write(current)
        except Exception:
            with _LOCK:
                with self._lock():
                    current = self._read(job_id)
                    if current.get("status") not in ACTIVE_STATUSES:
                        return
                    cancelled = cancel_signal.is_set() or bool(current.get("cancel_requested"))
                    current.update({
                        "status": "cancelled" if cancelled else "failed",
                        "stage": "cancelled" if cancelled else "failed",
                        "stage_label": "Download cancelado" if cancelled else "Falha interna no download",
                        "error": "cancelled_by_user" if cancelled else "ollama_pull_failed",
                        "cancel_requested": False, "updated_at": _now(),
                    })
                    self._write(current)
        finally:
            with _LOCK:
                _ACTIVE.pop(job_id, None)

    def cancel(self, job_id: str) -> dict[str, Any]:
        with _LOCK:
            with self._lock():
                state = self._read(job_id)
                if state.get("status") not in ACTIVE_STATUSES:
                    return state
                active = _ACTIVE.get(job_id)
                if active:
                    active["cancel_event"].set()
                elif int(state.get("agent_pid") or 0) != os.getpid():
                    if not self._agent_process_alive(state.get("agent_pid")):
                        state.update({
                            "status": "interrupted", "stage": "interrupted",
                            "stage_label": "Download interrompido",
                            "error": "agent_process_ended", "updated_at": _now(),
                        })
                    else:
                        state["cancel_requested"] = True
                        state["status"] = "cancelling"
                        state["stage_label"] = "Cancelamento solicitado"
                    self._write(state)
                    return state
                else:
                    state.update({
                        "status": "interrupted", "stage": "interrupted",
                        "stage_label": "Download interrompido",
                        "error": "worker_not_available", "updated_at": _now(),
                    })
                    self._write(state)
                    return state
                state["status"] = "cancelling"
                state["stage"] = "cancelling"
                state["stage_label"] = "Cancelando download"
                state["cancel_requested"] = True
                state["updated_at"] = _now()
                self._write(state)
                return state

    def stream(self, job_id: str, poll_interval: float = 0.4):
        """Yield NDJSON-ready events while the job runs; disconnecting never cancels it."""
        previous = None
        state = self.status(job_id)
        yield {"type": "job", "job_id": job_id, "model": state["model"], "status": state["status"]}
        while True:
            state = self.status(job_id)
            fingerprint = (
                state.get("status"), state.get("stage_label"), state.get("digest"),
                state.get("completed"), state.get("total"), state.get("updated_at"),
            )
            if fingerprint != previous:
                previous = fingerprint
                if state.get("status") in ACTIVE_STATUSES:
                    yield {
                        "type": "status" if state.get("status") == "cancelling" else "progress",
                        "status": state.get("stage_label") or "Baixando modelo",
                        "digest": state.get("digest") or "",
                        "progress_scope": state.get("progress_scope") or "stage",
                        "completed": state.get("completed") or 0,
                        "total": state.get("total") or 0,
                    }
            status = state.get("status")
            if status == "completed":
                yield {"type": "complete", "result": state.get("result") or {}, "job_id": job_id}
                return
            if status in {"failed", "cancelled", "interrupted", "uninstalled"}:
                yield {
                    "type": "error",
                    "error": state.get("error") or ("cancelled_by_user" if status == "cancelled" else "ollama_pull_failed"),
                    "job_id": job_id,
                }
                return
            time.sleep(max(0.1, min(float(poll_interval), 2.0)))

    def list(self) -> dict[str, Any]:
        jobs: list[dict[str, Any]] = []
        history: list[dict[str, Any]] = []
        self._ensure_jobs_dir()
        paths = sorted(
            (path for path in self.jobs_dir.glob("*.json") if not path.is_symlink() and JOB_ID_RE.fullmatch(path.stem)),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )[:_MAX_HISTORY]
        for path in paths:
            try:
                state = self._reconcile(self._read(path.stem))
            except (OSError, ValueError, RuntimeError):
                continue
            if state.get("status") in ACTIVE_STATUSES:
                jobs.append(state)
            elif state.get("status") in TERMINAL_STATUSES:
                history.append(state)
        jobs.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
        history.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
        return {"online": self.ollama_online, "jobs": jobs[:8], "history": history[:20]}

    def clear_history(self) -> dict[str, int]:
        """Remove terminal pull records without touching Ollama model blobs."""
        deleted = 0
        preserved_active = 0
        skipped = 0
        with _LOCK:
            with self._lock():
                for path in self.jobs_dir.iterdir():
                    if path.suffix != ".json" or path.is_symlink() or not JOB_ID_RE.fullmatch(path.stem):
                        continue
                    try:
                        if not stat.S_ISREG(path.lstat().st_mode):
                            skipped += 1
                            continue
                        state = self._read(path.stem)
                    except (OSError, ValueError, RuntimeError):
                        skipped += 1
                        continue
                    status = state.get("status")
                    if status in ACTIVE_STATUSES:
                        state = self._reconcile(state)
                        status = state.get("status")
                    if status in ACTIVE_STATUSES:
                        preserved_active += 1
                        continue
                    if status not in TERMINAL_STATUSES:
                        skipped += 1
                        continue
                    try:
                        path.unlink()
                        deleted += 1
                    except FileNotFoundError:
                        continue
                    except OSError:
                        skipped += 1
                        continue
                    log_path = self.jobs_dir / (path.stem + ".log")
                    try:
                        log_info = log_path.lstat()
                        if stat.S_ISREG(log_info.st_mode) and not stat.S_ISLNK(log_info.st_mode):
                            log_path.unlink()
                    except FileNotFoundError:
                        pass
                    except OSError:
                        skipped += 1
        return {
            "deleted": deleted,
            "preserved_active": preserved_active,
            "skipped": skipped,
        }

