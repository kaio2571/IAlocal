"""On-demand SHA-256 integrity snapshots for local GGUF shard sets.

Hashing is explicitly requested and streamed in bounded chunks. A snapshot is
committed only after all shards remain stable for the complete read. A local
baseline is not an upstream authenticity proof and does not establish origin.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import stat
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

import gguf_inspector

CHUNK_BYTES = 8 * 1024 * 1024
JOB_ID_RE = re.compile(r"^gguf_[0-9a-f]{24}$")
ACTIVE_STATES = frozenset({"queued", "running", "cancelling"})
_JOB_LOCK = threading.RLock()
_ACTIVE_EVENTS: dict[str, threading.Event] = {}


class GGUFIntegrityError(RuntimeError):
    """A safe, explicit failure while hashing or recording a GGUF model."""


def _identity(value: os.stat_result) -> tuple[int, int, int, int, int]:
    return (
        int(value.st_dev), int(value.st_ino), int(value.st_size),
        int(value.st_mtime_ns), int(value.st_ctime_ns),
    )


def _reject_symlink_components(path: Path) -> None:
    candidate = Path(os.path.abspath(path))
    current = Path(candidate.anchor)
    for part in candidate.parts[1:]:
        current = current / part
        try:
            if current.is_symlink():
                raise GGUFIntegrityError("gguf_integrity_state_path_unsafe")
        except OSError as exc:
            raise GGUFIntegrityError("gguf_integrity_state_path_unavailable") from exc


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    _reject_symlink_components(path.parent)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.parent.is_symlink() or path.is_symlink():
        raise GGUFIntegrityError("gguf_integrity_state_path_unsafe")
    fd, temporary = tempfile.mkstemp(prefix=".gguf-integrity-", suffix=".json", dir=str(path.parent))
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


def _read_json(path: Path) -> dict[str, Any] | None:
    if path.is_symlink():
        raise GGUFIntegrityError("gguf_integrity_state_path_unsafe")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise GGUFIntegrityError("gguf_integrity_manifest_unreadable") from exc
    if not isinstance(value, dict):
        raise GGUFIntegrityError("gguf_integrity_manifest_invalid")
    return value


def _normalise_provenance(value: dict[str, Any] | None) -> dict[str, Any]:
    source = value if isinstance(value, dict) else {}
    status = str(source.get("provenance_status") or "not_recorded")
    known = status == "recorded" and source.get("managed_by_ialocal") is True
    return {
        "origin": "ialocal" if known else "unknown",
        "label": str(source.get("origin_label") or "Origem não verificada")[:120],
        "provenance_status": status if status in {"recorded", "not_recorded"} else "not_recorded",
        "managed_by_ialocal": bool(known),
        "meaning": (
            "Recibo local existente; não equivale a assinatura criptográfica do fornecedor."
            if known else
            "Nenhum recibo de instalação correspondente foi encontrado; o caminho local não prova a origem."
        ),
    }


def _hash_shard(
    path: Path,
    expected: dict[str, Any],
    *,
    cancel_check: Callable[[], bool],
    progress: Callable[[int], None] | None = None,
) -> dict[str, Any]:
    try:
        link_stat = path.lstat()
    except OSError as exc:
        raise GGUFIntegrityError("gguf_shard_unavailable") from exc
    if stat.S_ISLNK(link_stat.st_mode) or not stat.S_ISREG(link_stat.st_mode):
        raise GGUFIntegrityError("gguf_shard_not_regular")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(str(path), flags)
    except OSError as exc:
        raise GGUFIntegrityError("gguf_shard_open_failed") from exc

    digest = hashlib.sha256()
    read_bytes = 0
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or _identity(before) != _identity(link_stat):
            raise GGUFIntegrityError("gguf_file_changed_before_hash")
        if (
            int(expected.get("size_bytes") or -1) != before.st_size
            or str(expected.get("mtime_ns") or "") != str(before.st_mtime_ns)
            or str(expected.get("ctime_ns") or "") != str(before.st_ctime_ns)
        ):
            raise GGUFIntegrityError("gguf_file_changed_before_hash")
        while True:
            if cancel_check():
                raise GGUFIntegrityError("cancelled")
            chunk = os.read(descriptor, CHUNK_BYTES)
            if not chunk:
                break
            digest.update(chunk)
            read_bytes += len(chunk)
            if progress:
                progress(len(chunk))
        after = os.fstat(descriptor)
        try:
            path_after = path.lstat()
        except OSError as exc:
            raise GGUFIntegrityError("gguf_file_changed_during_hash") from exc
        if (
            _identity(before) != _identity(after)
            or _identity(before) != _identity(path_after)
            or read_bytes != before.st_size
        ):
            raise GGUFIntegrityError("gguf_file_changed_during_hash")
    finally:
        os.close(descriptor)

    return {
        "name": path.name,
        "size_bytes": int(read_bytes),
        "mtime_ns": str(before.st_mtime_ns),
        "ctime_ns": str(before.st_ctime_ns),
        "sha256": digest.hexdigest(),
    }


def compute_gguf_integrity(
    first_shard_path: str | Path,
    roots: list[Path],
    *,
    cancel_check: Callable[[], bool] | None = None,
    progress: Callable[[int, int, str], None] | None = None,
) -> dict[str, Any]:
    """Hash all inspected shards with a bounded buffer and stable-file checks."""
    should_cancel = cancel_check or (lambda: False)
    inspection = gguf_inspector.inspect_gguf_sharded_model(first_shard_path, roots)
    _, selected = gguf_inspector._resolve_inside_roots(Path(first_shard_path), roots)
    first = selected.parent / str(inspection.get("first_shard") or selected.name)
    root, first = gguf_inspector._resolve_inside_roots(first, roots)
    files: list[dict[str, Any]] = []
    total_bytes = int(inspection.get("total_size_bytes") or 0)
    completed_bytes = 0
    expected_shards = list(inspection.get("shards") or [])
    if not expected_shards or len(expected_shards) > gguf_inspector.MAX_SHARDS:
        raise GGUFIntegrityError("gguf_shard_set_invalid")

    for expected in expected_shards:
        if should_cancel():
            raise GGUFIntegrityError("cancelled")
        shard_path = first.parent / str(expected.get("name") or "")
        _, resolved_shard = gguf_inspector._resolve_inside_roots(shard_path, roots)
        def on_chunk(amount: int) -> None:
            nonlocal completed_bytes
            completed_bytes += amount
            if progress:
                progress(completed_bytes, total_bytes, resolved_shard.name)
        files.append(_hash_shard(
            resolved_shard, expected,
            cancel_check=should_cancel,
            progress=on_chunk,
        ))
        if progress:
            progress(completed_bytes, total_bytes, resolved_shard.name)

    if should_cancel():
        raise GGUFIntegrityError("cancelled")
    canonical = json.dumps(
        [{"name": item["name"], "size_bytes": item["size_bytes"], "sha256": item["sha256"]}
         for item in files],
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    aggregate = hashlib.sha256(canonical).hexdigest()
    return {
        "algorithm": "SHA-256",
        "aggregate_sha256": aggregate,
        "relative_path": first.relative_to(root).as_posix(),
        "total_size_bytes": total_bytes,
        "shard_count": len(files),
        "files": files,
        "computed_at": int(time.time()),
        "scope": "all GGUF shard bytes; streamed; no tensor interpretation",
        "origin": _normalise_provenance(None),
    }


class GGUFIntegrityJobManager:
    def __init__(self, ai_root: str | Path):
        self.ai_root = Path(ai_root).expanduser().resolve()
        self.jobs_dir = self.ai_root / "Agents" / "ialocal-agent" / "state" / "gguf-integrity-jobs"
        self.manifest_dir = self.ai_root / "Models" / "Integrity" / "GGUF"

    def _job_path(self, job_id: str) -> Path:
        if not isinstance(job_id, str) or not JOB_ID_RE.fullmatch(job_id):
            raise GGUFIntegrityError("invalid_gguf_integrity_job_id")
        return self.jobs_dir / (job_id + ".json")

    def _read_job(self, job_id: str) -> dict[str, Any]:
        value = _read_json(self._job_path(job_id))
        if value is None:
            raise GGUFIntegrityError("gguf_integrity_job_not_found")
        return value

    def _write_job(self, state: dict[str, Any]) -> None:
        _atomic_json(self._job_path(str(state["job_id"])), state)

    def _active_job(self) -> dict[str, Any] | None:
        job_paths: list[tuple[int, Path]] = []
        for candidate in self.jobs_dir.glob("gguf_*.json"):
            try:
                metadata = candidate.lstat()
            except OSError:
                continue
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
                continue
            job_paths.append((int(metadata.st_mtime_ns), candidate))
        for _, path in sorted(job_paths, key=lambda item: item[0], reverse=True):
            try:
                state = _read_json(path)
            except GGUFIntegrityError:
                continue
            if not state or state.get("status") not in ACTIVE_STATES:
                continue
            if int(state.get("pid") or 0) == os.getpid():
                return state
            state.update({
                "status": "interrupted",
                "error": "agent_restarted_during_hash",
                "updated_at": int(time.time()),
            })
            _atomic_json(path, state)
        return None

    def start(
        self,
        first_shard_path: str | Path,
        roots: list[Path],
        *,
        provenance: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        inspection = gguf_inspector.inspect_gguf_sharded_model(first_shard_path, roots)
        _, selected = gguf_inspector._resolve_inside_roots(Path(first_shard_path), roots)
        first = selected.parent / str(inspection.get("first_shard") or selected.name)
        root, first = gguf_inspector._resolve_inside_roots(first, roots)
        relative_path = first.relative_to(root).as_posix()
        model_key = hashlib.sha256((str(root) + "\0" + relative_path).encode("utf-8")).hexdigest()
        _reject_symlink_components(self.jobs_dir.parent)
        _reject_symlink_components(self.manifest_dir)
        self.jobs_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.manifest_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        with _JOB_LOCK:
            active = self._active_job()
            if active:
                if active.get("model_key") == model_key:
                    return {**active, "already_running": True}
                raise GGUFIntegrityError("gguf_integrity_job_already_running")
            job_id = "gguf_" + secrets.token_hex(12)
            state = {
                "job_id": job_id,
                "status": "queued",
                "stage": "queued",
                "progress_bytes": 0,
                "total_bytes": int(inspection.get("total_size_bytes") or 0),
                "progress_percent": 0.0,
                "current_shard": "",
                "model_key": model_key,
                "relative_path": relative_path,
                "shard_count": int(inspection.get("shard_count") or 0),
                "origin": _normalise_provenance(provenance),
                "created_at": int(time.time()),
                "updated_at": int(time.time()),
                "pid": os.getpid(),
            }
            self._write_job(state)
            event = threading.Event()
            _ACTIVE_EVENTS[job_id] = event
            worker = threading.Thread(
                target=self._run,
                args=(state, Path(first_shard_path), roots, event, provenance),
                name="ialocal-gguf-sha256",
                daemon=True,
            )
            worker.start()
            return dict(state)

    def _run(
        self,
        initial: dict[str, Any],
        first_shard_path: Path,
        roots: list[Path],
        cancel_event: threading.Event,
        provenance: dict[str, Any] | None,
    ) -> None:
        state = dict(initial)
        state.update({"status": "running", "stage": "hashing", "updated_at": int(time.time())})
        self._write_job(state)
        last_write = 0.0
        cancel_path = self._job_path(state["job_id"]).with_suffix(".cancel")
        def progress(done: int, total: int, shard: str) -> None:
            nonlocal last_write
            now = time.monotonic()
            if now - last_write < 0.45 and done < total:
                return
            state.update({
                "progress_bytes": int(done),
                "total_bytes": int(total),
                "progress_percent": round((done / total) * 100, 2) if total else 0.0,
                "current_shard": shard,
                "updated_at": int(time.time()),
            })
            self._write_job(state)
            last_write = now
        def cancelled() -> bool:
            return cancel_event.is_set() or cancel_path.exists()
        try:
            result = compute_gguf_integrity(first_shard_path, roots, cancel_check=cancelled, progress=progress)
            result["origin"] = _normalise_provenance(provenance)
            manifest_path = self.manifest_dir / (state["model_key"] + ".json")
            previous = _read_json(manifest_path)
            comparison = "baseline_created"
            baseline = result
            history: list[dict[str, Any]] = []
            if previous:
                baseline = previous.get("baseline") if isinstance(previous.get("baseline"), dict) else None
                if not baseline:
                    raise GGUFIntegrityError("gguf_integrity_manifest_invalid")
                comparison = (
                    "matches_previous_baseline"
                    if baseline.get("aggregate_sha256") == result["aggregate_sha256"]
                    else "different_from_previous_baseline"
                )
                history = list(previous.get("history") or [])
            observation = {
                "aggregate_sha256": result["aggregate_sha256"],
                "computed_at": result["computed_at"],
                "shard_count": result["shard_count"],
                "total_size_bytes": result["total_size_bytes"],
                "files": result["files"],
                "origin": result["origin"],
            }
            history.append(observation)
            _atomic_json(manifest_path, {
                "schema_version": 1,
                "algorithm": "SHA-256",
                "model_key": state["model_key"],
                "relative_path": result["relative_path"],
                "origin": result["origin"],
                "baseline": baseline,
                "latest": observation,
                "latest_comparison": comparison,
                "history": history[-10:],
                "updated_at": int(time.time()),
            })
            state.update({
                "status": "completed",
                "stage": "completed",
                "progress_bytes": result["total_size_bytes"],
                "total_bytes": result["total_size_bytes"],
                "progress_percent": 100.0,
                "current_shard": "",
                "result": {**result, "integrity_status": comparison},
                "updated_at": int(time.time()),
            })
        except GGUFIntegrityError as exc:
            code = str(exc)
            state.update({
                "status": "cancelled" if code == "cancelled" else "inconclusive" if code.startswith("gguf_file_changed") else "failed",
                "stage": "cancelled" if code == "cancelled" else "failed",
                "error": code,
                "updated_at": int(time.time()),
            })
        except Exception:
            state.update({
                "status": "failed",
                "stage": "failed",
                "error": "gguf_integrity_unexpected_error",
                "updated_at": int(time.time()),
            })
        finally:
            try:
                cancel_path.unlink(missing_ok=True)
            except OSError:
                pass
            with _JOB_LOCK:
                _ACTIVE_EVENTS.pop(state["job_id"], None)
            self._write_job(state)

    def status(self, job_id: str) -> dict[str, Any]:
        state = self._read_job(job_id)
        if state.get("status") in ACTIVE_STATES and int(state.get("pid") or 0) != os.getpid():
            state.update({
                "status": "interrupted",
                "error": "agent_restarted_during_hash",
                "updated_at": int(time.time()),
            })
            self._write_job(state)
        return state

    def cancel(self, job_id: str) -> dict[str, Any]:
        state = self._read_job(job_id)
        if state.get("status") not in ACTIVE_STATES:
            return state
        with _JOB_LOCK:
            event = _ACTIVE_EVENTS.get(job_id)
            if event:
                event.set()
            cancel_path = self._job_path(job_id).with_suffix(".cancel")
            if not cancel_path.exists():
                fd = os.open(cancel_path, os.O_WRONLY | os.O_CREAT, 0o600)
                os.close(fd)
            state.update({"status": "cancelling", "stage": "cancelling", "updated_at": int(time.time())})
            self._write_job(state)
        return state
