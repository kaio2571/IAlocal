#!/usr/bin/env python3
"""Evidence-gated, model-specific local voice installation and optimization."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import statistics
import subprocess
import threading
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from media_model_manager import _job_state_lock, _update_job_state


KOKORO_REPOSITORY = "https://github.com/simonfxr/kokoro.cpp.git"
KOKORO_COMMIT = "a9e31430838c8bdc3d4beaaab62753681b9f7839"
KOKORO_BUILD_PATCH_ID = "shared-simd-test-linkage-v1"
PIPER_VERSION = "1.8.0"
ONNXRUNTIME_VERSION = "1.32.0" if sys.version_info >= (3, 11) else "1.23.2"
PIPER_RUNTIME_ID = f"piper-{PIPER_VERSION}-onnxruntime-{ONNXRUNTIME_VERSION}"
KOKORO_RUNTIME_ID = "kokoro.cpp-" + KOKORO_COMMIT[:12]
KOKORO_LICENSE_NOTICE = "GPL-3.0-or-later for the linked binary (kokoro.cpp links espeak-ng); source project MIT"
SUPPORTED_ADAPTERS = {
    "piper-cadu-medium": "piper",
    "piper-edresson-low": "piper",
    "piper-faber-medium": "piper",
    "kokoro-82m": "kokoro.cpp",
    "kokoro-82m-pm-alex": "kokoro.cpp",
    "kokoro-82m-pm-santa": "kokoro.cpp",
}
STAGE_LABELS = {
    "download": "Baixando modelo",
    "runtime": "Preparando o runtime",
    "optimization": "Otimizando para este computador",
    "benchmark": "Medindo desempenho",
    "activation": "Ativando o modelo",
    "ready": "Pronto para usar",
    "unprepared": "Preparação ainda não disponível",
    "failed": "Preparação não concluída",
}


class VoicePreparationBlocked(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("invalid_json_object")
    return value


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".voice-", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _diagnostic_log_tail(path: Path, *, max_bytes: int = 8192, max_chars: int = 4000) -> str:
    """Return a bounded, credential-redacted tail for the installation UI."""
    try:
        if path.is_symlink() or not path.is_file():
            return ""
        with path.open("rb") as handle:
            handle.seek(max(0, path.stat().st_size - max_bytes))
            value = handle.read(max_bytes).decode("utf-8", "replace")
    except OSError:
        return ""
    value = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", value)
    value = re.sub(r"hf_[A-Za-z0-9]{10,}", "[redacted]", value)
    lines = [line.rstrip() for line in value.splitlines() if line.strip()]
    return "\n".join(lines[-24:])[-max_chars:]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (OSError, ValueError):
        return False


def _ensure_kokoro_shared_test_linkage(source: Path) -> None:
    """Patch one upstream CMake test target whose helpers are hidden in shared builds."""
    source = Path(source)
    if source.is_symlink() or not source.is_dir():
        raise VoicePreparationBlocked("unsafe_kokoro_source_path", "Diretório de fonte Kokoro não seguro.")
    source = source.resolve()
    cmake_file = source / "CMakeLists.txt"
    if cmake_file.is_symlink() or not _inside(cmake_file, source) or not cmake_file.is_file():
        raise VoicePreparationBlocked("unsafe_kokoro_cmake_path", "CMakeLists.txt do Kokoro não é um arquivo gerenciado seguro.")
    try:
        current = cmake_file.read_text(encoding="utf-8")
    except OSError as exc:
        raise VoicePreparationBlocked("kokoro_cmake_patch_read_failed", "Não foi possível ler o CMakeLists.txt fixado do Kokoro.") from exc
    original = "    target_link_libraries(test-simd-math PRIVATE kokoro)\\n"
    patched = (
        "    # core_simd helpers are intentionally hidden in libkokoro.so.\\n"
        "    # Compile their implementation into the test executable instead of\\n"
        "    # linking a test against non-exported shared-library symbols.\\n"
        "    target_sources(test-simd-math PRIVATE src/core/simd_math.cpp)\\n"
        "    target_link_libraries(test-simd-math PRIVATE ${_kokoro_highway_target})\\n"
    )
    if patched in current:
        return
    if current.count(original) != 1:
        raise VoicePreparationBlocked(
            "kokoro_build_patch_conflict",
            "O CMakeLists.txt upstream mudou; não foi possível corrigir o linkage SIMD sem alterar o contrato do build.",
        )
    mode = cmake_file.stat().st_mode & 0o777
    descriptor, temporary = tempfile.mkstemp(prefix=".ialocal-kokoro-cmake-", dir=str(source))
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(current.replace(original, patched, 1))
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, cmake_file)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise

def _remove_managed(path: Path, root: Path) -> None:
    if path.is_symlink() or not _inside(path, root):
        raise ValueError("unsafe_managed_path")
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


def _command(
    command: list[str], *, cwd: Path | None = None, timeout: int = 300,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            command, cwd=str(cwd) if cwd else None, env=env,
            stdin=subprocess.DEVNULL, stdout=None, stderr=None,
            text=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise VoicePreparationBlocked("voice_command_timeout", "Uma etapa do runtime excedeu o limite de execução.") from exc
    except OSError as exc:
        raise VoicePreparationBlocked("voice_command_unavailable", "Uma ferramenta necessária não pôde ser executada.") from exc
    if result.returncode != 0:
        raise VoicePreparationBlocked("voice_runtime_prepare_failed", "A preparação do runtime terminou com erro.")
    return result


def _cpu_identity() -> dict[str, Any]:
    model = platform.processor() or platform.machine()
    flags: list[str] = []
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.lower().startswith(("model name", "hardware")) and ":" in line:
                model = line.split(":", 1)[1].strip() or model
            if line.lower().startswith(("flags", "features")) and ":" in line:
                flags = sorted(set(line.split(":", 1)[1].split()))
                break
    except OSError:
        pass
    selected = [flag for flag in flags if flag in {
        "sse4_1", "sse4_2", "avx", "avx2", "avx512f", "avx512_vnni", "fma", "neon", "asimd"
    }]
    return {
        "architecture": platform.machine(),
        "system": platform.system(),
        "cpu": model[:160],
        "simd": selected,
        "logical_threads": os.cpu_count() or 1,
    }


def _available_ram_gib() -> float:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1024**2
    except (OSError, ValueError, IndexError):
        pass
    return 0.0


def _set_stage(
    state_path: Path, stage: str, overall: float,
    *, stage_progress: float | None = None, message: str = "",
) -> None:
    _update_job_state(state_path, {
        "stage": stage,
        "stage_label": STAGE_LABELS.get(stage, stage),
        "stage_progress": None if stage_progress is None else max(0.0, min(100.0, stage_progress)),
        "progress_indeterminate": stage_progress is None,
        "overall_progress": round(max(0.0, min(100.0, overall)), 1),
        "stage_message": message,
        "updated_at": _now(),
    })


def _complete_stage(state_path: Path, stage: str, overall: float, message: str = "") -> None:
    # Completion and concurrent parent PID updates share the same state-file lock.
    with _job_state_lock(state_path):
        state = _read_json(state_path)
        completed = list(state.get("completed_stages") or [])
        if stage not in completed:
            completed.append(stage)
        state.update({
            "completed_stages": completed, "stage": stage,
            "stage_label": STAGE_LABELS.get(stage, stage),
            "stage_progress": 100.0, "progress_indeterminate": False,
            "overall_progress": round(overall, 1), "stage_message": message,
            "updated_at": _now(),
        })
        _write_json(state_path, state)


def _watch_prepare_process(process: subprocess.Popen[Any], state_path: Path) -> None:
    """Preserve a useful preparation result when the compiler/worker is killed externally."""
    try:
        return_code = process.wait()
    except Exception:
        return
    if return_code < 0:
        signal_number = -return_code
        try:
            signal_name = signal.Signals(signal_number).name
        except ValueError:
            signal_name = "SIG" + str(signal_number)
        reason = "voice_prepare_terminated_by_signal"
        message = "A preparação foi encerrada pelo sistema (" + signal_name + "). Os pesos baixados foram preservados."
    elif return_code == 0:
        signal_name = ""
        reason = "voice_prepare_worker_exit_without_receipt"
        message = "O processo de preparação terminou sem registrar um recibo pronto. Os pesos baixados foram preservados."
    else:
        signal_name = ""
        reason = "voice_prepare_worker_exit_nonzero"
        message = "O processo de preparação terminou com código " + str(return_code) + ". Os pesos baixados foram preservados."
    try:
        updates = {
            "status": "downloaded_unprepared",
            "stage": "unprepared",
            "stage_label": STAGE_LABELS["unprepared"],
            "stage_message": message,
            "preparation_reason": reason,
            "preparation_exit_code": return_code,
            "activated": False,
            "progress_indeterminate": False,
            "updated_at": _now(),
        }
        if signal_name:
            updates["preparation_termination_signal"] = signal_name
        _, updated = _update_job_state(state_path, updates, expected_status="preparing")
        if not updated:
            # The status endpoint may have reconciled a dead worker before this
            # supervisor thread ran. Enrich only that generic recovery state.
            _update_job_state(
                state_path, updates,
                expected_status="downloaded_unprepared",
                expected_fields={"preparation_reason": "voice_prepare_process_ended"},
            )
    except (OSError, RuntimeError):
        pass


class VoiceInstallManager:
    def __init__(self, root: Path, agent_dir: Path, voice_models: dict[str, dict[str, Any]]):
        self.root = Path(root).expanduser().resolve()
        self.agent_dir = Path(agent_dir).resolve()
        self.voice_models = voice_models
        self.runtime_root = self.root / "Environments" / "TTS" / "runtimes"
        self.source_root = self.root / "Environments" / "TTS" / "sources"
        self.optimized_root = self.root / "Models" / "Optimized" / "TTS"
        self.registry_root = self.root / "Models" / "Registry" / "TTS"
        self.executor_root = self.root / "Executors" / "TTS"
        self.active_path = self.executor_root / "active.json"

    def _state_model_dir(self, state: dict[str, Any]) -> Path:
        model_id = str(state.get("model_id") or "")
        if model_id not in self.voice_models:
            raise ValueError("voice_model_not_supported")
        expected = self.root / "Models" / "Downloads" / "TTS" / model_id
        target = Path(str(state.get("target") or "")).expanduser()
        if target != expected or target.is_symlink() or not _inside(target, self.root):
            raise ValueError("unsafe_voice_model_path")
        return target

    @staticmethod
    def _resolve_model_artifact(model_dir: Path, relative_path: Any, error_code: str) -> Path:
        """Resolve a manifest-selected regular file without permitting path traversal or symlinks."""
        raw = str(relative_path or "")
        relative = Path(raw)
        if (
            not raw or "\\" in raw or relative.is_absolute()
            or any(part in {"", ".", ".."} for part in relative.parts)
        ):
            raise VoicePreparationBlocked(error_code, "O manifesto de arquivos do modelo é inválido.")
        base = Path(model_dir)
        candidate = base / relative
        current = base
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise VoicePreparationBlocked(error_code, "O caminho do artefato contém um link simbólico.")
        if not _inside(candidate, base) or not candidate.is_file():
            raise VoicePreparationBlocked(error_code, "Um artefato obrigatório do modelo está ausente.")
        return candidate

    def start_prepare(self, state_path: Path) -> dict[str, Any]:
        state_path = Path(state_path).resolve()
        expected_dir = (self.root / "Catalog" / "media-downloads").resolve()
        if not _inside(state_path, expected_dir) or state_path.suffix != ".json":
            raise ValueError("unsafe_voice_job_state_path")
        state = _read_json(state_path)
        model_id = str(state.get("model_id") or "")
        if state.get("category") != "tts" or model_id not in self.voice_models:
            raise ValueError("voice_model_not_supported")
        if state.get("status") in {"ready", "preparing"}:
            return state
        if state.get("status") not in {"completed", "downloaded_unprepared"}:
            raise ValueError("voice_download_not_complete")
        if model_id not in SUPPORTED_ADAPTERS:
            return self._finish_unprepared(
                state_path, "voice_runtime_adapter_not_verified",
                "Pesos baixados. Este modelo ainda não tem runtime e benchmark validados para instalação automática."
            )
        model_dir = self._state_model_dir(state)
        if not model_dir.is_dir():
            raise VoicePreparationBlocked("voice_model_files_missing", "Os arquivos do modelo não estão completos.")
        state.update({
            "status": "preparing", "stage": "runtime",
            "stage_label": STAGE_LABELS["runtime"], "stage_progress": 0.0,
            "overall_progress": max(35.0, float(state.get("overall_progress") or 35.0)),
            "progress_indeterminate": True, "activated": False,
            "stage_message": "Download verificado. Preparando runtime isolado, otimização e benchmark.",
            "preparation_started_at": _now(), "updated_at": _now(),
        })
        _write_json(state_path, state)
        log_path = state_path.with_suffix(".prepare.log")
        try:
            with log_path.open("ab", buffering=0) as log:
                process = subprocess.Popen(
                    [sys.executable, str(Path(__file__).resolve()),
                     "--prepare-state", str(state_path), "--root", str(self.root)],
                    cwd=str(self.agent_dir), env=self._clean_env(),
                    stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                    start_new_session=True, close_fds=True,
                )
        except OSError:
            state, _ = _update_job_state(state_path, {
                "status": "downloaded_unprepared", "stage": "unprepared",
                "stage_label": STAGE_LABELS["unprepared"],
                "preparation_reason": "voice_prepare_start_failed",
                "stage_message": "Não foi possível iniciar a preparação. Os arquivos baixados foram preservados.",
                "activated": False, "updated_at": _now(),
            }, expected_status="preparing")
            return state
        # The preparation worker can publish a stage before Popen returns. Add its
        # PID atomically so that stage/progress updates are never rolled back.
        state, _ = _update_job_state(state_path, {
            "prepare_pid": process.pid,
            "updated_at": _now(),
        }, expected_status="preparing")
        if callable(getattr(process, "wait", None)):
            threading.Thread(
                target=_watch_prepare_process,
                args=(process, state_path),
                name="ialocal-voice-prepare-watch-" + str(state.get("job_id") or model_id)[:8],
                daemon=True,
            ).start()
        return state

    def start_prepare_existing(self, model_id: str) -> dict[str, Any]:
        if model_id not in self.voice_models:
            raise KeyError("voice_model_not_supported")
        registry = self.registry_root / (model_id + ".json")
        target = self.root / "Models" / "Downloads" / "TTS" / model_id
        if target.is_symlink() or not target.is_dir() or not _inside(target, self.root):
            raise FileNotFoundError("voice_model_not_installed")
        receipt = _read_json(registry) if registry.is_file() and not registry.is_symlink() else {}
        if receipt.get("status") == "ready" and receipt.get("activated"):
            active_id = self._active_model_id()
            runtime_path = Path(str(receipt.get("runtime_path") or ""))
            model_path = Path(str(receipt.get("model_path") or ""))
            if active_id == model_id and runtime_path.is_dir() and model_path.is_file():
                return {"status": "ready", "model_id": model_id, "activated": True, "already_ready": True}
        size, files = 0, 0
        for path in target.rglob("*"):
            if path.is_symlink():
                raise ValueError("unsafe_voice_model_path")
            if path.is_file():
                size += path.stat().st_size
                files += 1
        if size <= 0 or files <= 0:
            raise FileNotFoundError("voice_model_files_missing")
        jobs_dir = self.root / "Catalog" / "media-downloads"
        jobs_dir.mkdir(parents=True, exist_ok=True)
        job_id = uuid.uuid4().hex
        state_path = jobs_dir / (job_id + ".json")
        definition = self.voice_models[model_id]
        state = {
            "job_id": job_id, "category": "tts", "model_id": model_id,
            "model": definition.get("name") or model_id,
            "repo_id": definition.get("repo_id") or receipt.get("repo_id") or "",
            "revision": receipt.get("revision") or "existing-local-snapshot",
            "status": "completed", "pid": 0, "target": str(target),
            "license": definition.get("license") or receipt.get("license") or "",
            "downloaded_bytes": size, "total_bytes": size, "files": files,
            "progress": 100.0, "overall_progress": 35.0,
            "completed_at": receipt.get("downloaded_at") or _now(),
            "updated_at": _now(), "source": "existing-local-installation",
        }
        _write_json(state_path, state)
        return self.start_prepare(state_path)

    def prepare(self, state_path: Path) -> dict[str, Any]:
        state_path = Path(state_path).resolve()
        expected_dir = (self.root / "Catalog" / "media-downloads").resolve()
        if not _inside(state_path, expected_dir) or state_path.suffix != ".json":
            raise ValueError("unsafe_voice_job_state_path")
        state = _read_json(state_path)
        model_id = str(state.get("model_id") or "")
        if state.get("category") != "tts" or model_id not in self.voice_models:
            raise ValueError("voice_model_not_supported")
        model_dir = self._state_model_dir(state)
        if not model_dir.is_dir():
            raise VoicePreparationBlocked("voice_model_files_missing", "Os arquivos do modelo não estão completos.")
        adapter = SUPPORTED_ADAPTERS.get(model_id)
        if not adapter:
            return self._finish_unprepared(
                state_path, "voice_runtime_adapter_not_verified",
                "Modelo baixado. O adaptador de runtime e otimização ainda não foi validado; o modelo não foi ativado."
            )
        lock_path = self.root / "Catalog" / "voice-install.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with lock_path.open("a+b") as lock:
            os.chmod(lock_path, 0o600)
            deadline = time.monotonic() + 900
            while True:
                try:
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        return self._finish_unprepared(
                            state_path, "voice_optimizer_busy",
                            "Outro runtime de voz está sendo preparado; tente novamente quando ele terminar."
                        )
                    time.sleep(1)
            try:
                _set_stage(state_path, "runtime", 35, message="A preparação pesada é serializada para proteger RAM e CPU.")
                if adapter == "piper":
                    runtime = self._prepare_piper(model_id, model_dir, state_path)
                else:
                    runtime = self._prepare_kokoro(model_id, model_dir, state_path)
                _set_stage(state_path, "activation", 95, message="Registrando runtime, modelo e evidências.")
                active = {
                    "schema_version": 1,
                    "model_id": model_id,
                    "name": self.voice_models[model_id]["name"],
                    "engine": runtime["engine"],
                    "runtime_id": runtime["runtime_id"],
                    "runtime_path": runtime["runtime_path"],
                    "runtime_python": runtime.get("runtime_python", sys.executable),
                    "model_path": runtime["model_path"],
                    "config_path": runtime.get("config_path", ""),
                    "voice_path": runtime.get("voice_path", ""),
                    "library_path": runtime.get("library_path", ""),
                    "backend": runtime.get("backend", "cpu"),
                    "threads": runtime.get("threads", 2),
                    "hardware_fingerprint": runtime["hardware_fingerprint"],
                    "source_revision": runtime.get("source_revision", ""),
                    "license_notice": runtime.get("license_notice", ""),
                    "optimization": runtime.get("optimization", {}),
                    "benchmark": runtime["benchmark"],
                    "activated_at": _now(),
                }
                receipt = self.registry_root / (model_id + ".json")
                current = _read_json(receipt) if receipt.is_file() else {}
                current.update({
                    "schema_version": 2, "status": "ready", "activated": True,
                    "engine": runtime["engine"],
                    "runtime_id": runtime["runtime_id"], "runtime_path": runtime["runtime_path"],
                    "runtime_python": runtime.get("runtime_python", sys.executable),
                    "model_path": runtime["model_path"], "config_path": runtime.get("config_path", ""),
                    "voice_path": runtime.get("voice_path", ""), "library_path": runtime.get("library_path", ""),
                    "backend": runtime.get("backend", "cpu"), "threads": runtime.get("threads", 2),
                    "source_revision": runtime.get("source_revision", ""),
                    "hardware_fingerprint": runtime["hardware_fingerprint"],
                    "optimization": runtime.get("optimization", {}),
                    "benchmark": runtime["benchmark"], "license_notice": runtime.get("license_notice", ""),
                    "installed_at": current.get("installed_at") or _now(),
                    "activated_at": active["activated_at"],
                })
                _write_json(receipt, current)
                _write_json(self.active_path, active)
                state = _read_json(state_path)
                state.update({
                    "status": "ready", "stage": "ready", "stage_label": STAGE_LABELS["ready"],
                    "stage_progress": 100.0, "progress_indeterminate": False,
                    "overall_progress": 100.0, "completed_stages": ["download", "runtime", "optimization", "benchmark", "activation"],
                    "activated": True, "runtime": active,
                    "completed_at": _now(), "updated_at": _now(),
                })
                _write_json(state_path, state)
                return state
            except VoicePreparationBlocked as exc:
                return self._finish_unprepared(state_path, exc.code, str(exc))
            except Exception:
                return self._finish_unprepared(
                    state_path, "voice_runtime_prepare_failed",
                    "O runtime não passou pela preparação. O download original foi preservado e não foi ativado."
                )
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    def _finish_unprepared(self, state_path: Path, reason: str, message: str) -> dict[str, Any]:
        state = _read_json(state_path)
        log_tail = _diagnostic_log_tail(state_path.with_suffix(".prepare.log"))
        receipt_path = self.registry_root / (str(state.get("model_id") or "") + ".json")
        if receipt_path.is_file():
            try:
                receipt = _read_json(receipt_path)
                receipt.update({
                    "schema_version": 2, "status": "downloaded_unprepared",
                    "activated": False, "preparation_reason": reason,
                    "preparation_message": message, "preparation_checked_at": _now(),
                })
                _write_json(receipt_path, receipt)
            except (OSError, ValueError):
                pass
        state.update({
            "status": "downloaded_unprepared", "stage": "unprepared",
            "stage_label": STAGE_LABELS["unprepared"],
            "stage_progress": None, "progress_indeterminate": False,
            "overall_progress": max(float(state.get("overall_progress") or 35), 35.0),
            "preparation_reason": reason, "stage_message": message,
            "preparation_log_tail": log_tail,
            "activated": False, "can_prepare": str(state.get("model_id") or "") in SUPPORTED_ADAPTERS,
            "updated_at": _now(),
        })
        _write_json(state_path, state)
        return state

    def _prepare_piper(self, model_id: str, model_dir: Path, state_path: Path) -> dict[str, Any]:
        free_bytes = shutil.disk_usage(self.root).free
        if free_bytes < 2 * 1024**3:
            raise VoicePreparationBlocked("voice_disk_guard", "Menos de 2 GiB livres para preparar o runtime Piper com reserva de segurança.")
        definition = self.voice_models[model_id]
        model = self._resolve_model_artifact(
            model_dir, definition.get("model_file"), "piper_voice_artifacts_missing"
        )
        config = Path(str(model) + ".json")
        if config.is_symlink() or not _inside(config, model_dir) or not config.is_file():
            raise VoicePreparationBlocked("piper_voice_artifacts_missing", "O checkpoint ONNX ou seu JSON de configuração está ausente.")
        if _available_ram_gib() and _available_ram_gib() < 1.5:
            raise VoicePreparationBlocked("voice_memory_guard", "RAM disponível abaixo do limite de segurança para preparar o runtime.")
        env_dir = self.runtime_root / PIPER_RUNTIME_ID
        runtime_python = env_dir / "bin" / "python"
        expected_version = f"import importlib.metadata as m, onnxruntime as o; assert m.version('piper-tts') == '{PIPER_VERSION}'; assert o.__version__ == '{ONNXRUNTIME_VERSION}'"
        valid = runtime_python.is_file() and subprocess.run(
            [str(runtime_python), "-c", expected_version],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=20, check=False,
        ).returncode == 0
        if not valid:
            _remove_managed(env_dir, self.runtime_root) if env_dir.exists() else None
            _command([sys.executable, "-m", "venv", str(env_dir)], timeout=180)
            runtime_python = env_dir / "bin" / "python"
            _command([
                str(runtime_python), "-m", "pip", "install", "--no-input",
                "--disable-pip-version-check", "--only-binary=:all:",
                f"piper-tts=={PIPER_VERSION}", f"onnxruntime=={ONNXRUNTIME_VERSION}",
            ], timeout=1200, env=self._clean_env())
        _set_stage(state_path, "runtime", 45, message="Runtime Piper e ONNX Runtime instalados em ambiente isolado.")
        hardware = _cpu_identity()
        model_sha, config_sha = _sha256(model), _sha256(config)
        fingerprint_input = {
            "adapter": "piper", "piper": PIPER_VERSION, "onnxruntime": ONNXRUNTIME_VERSION,
            "provider": "CPUExecutionProvider", "model_sha256": model_sha,
            "config_sha256": config_sha, "hardware": hardware,
            "optimization": "ORT_ENABLE_ALL",
        }
        fingerprint = hashlib.sha256(json.dumps(fingerprint_input, sort_keys=True).encode()).hexdigest()[:24]
        artifact_dir = self.optimized_root / model_id / fingerprint
        optimized = artifact_dir / model.name
        optimized_config = Path(str(optimized) + ".json")
        manifest_path = artifact_dir / "manifest.json"
        cached = False
        manifest: dict[str, Any] = {}
        if artifact_dir.is_dir() and manifest_path.is_file() and optimized.is_file() and optimized_config.is_file():
            try:
                manifest = _read_json(manifest_path)
                cached = (
                    manifest.get("fingerprint") == fingerprint
                    and manifest.get("model_sha256") == model_sha
                    and manifest.get("config_sha256") == config_sha
                    and manifest.get("optimized_sha256") == _sha256(optimized)
                )
            except (OSError, ValueError):
                cached = False
        if not cached:
            if artifact_dir.exists():
                _remove_managed(artifact_dir, self.optimized_root)
            artifact_dir.mkdir(parents=True, exist_ok=True)
            temporary_model = artifact_dir / (model.name + ".tmp")
            temporary_report = artifact_dir / "optimization.json"
            _set_stage(state_path, "optimization", 60, message="Otimizando o grafo ONNX offline para CPUExecutionProvider.")
            optimizer = self.agent_dir / "voice_piper_optimizer.py"
            _command([
                str(runtime_python), str(optimizer), "--mode", "optimize",
                "--model", str(model), "--optimized", str(temporary_model),
                "--report", str(temporary_report),
            ], timeout=600, env=self._clean_env())
            os.replace(temporary_model, optimized)
            shutil.copy2(config, optimized_config)
            _set_stage(state_path, "benchmark", 80, message="Comparando o modelo original e o otimizado com cinco medições por variante.")
            benchmark_path = artifact_dir / "benchmark.json"
            _command([
                str(runtime_python), str(optimizer), "--mode", "benchmark",
                "--model", str(model), "--optimized", str(optimized),
                "--report", str(benchmark_path), "--repeats", "5",
            ], timeout=600, env=self._clean_env())
            benchmark = _read_json(benchmark_path)
            promote = bool(benchmark.get("promote_optimized"))
            manifest = {
                **fingerprint_input, "fingerprint": fingerprint, "model_sha256": model_sha,
                "config_sha256": config_sha, "optimized_sha256": _sha256(optimized),
                "benchmark": benchmark, "promoted": promote, "created_at": _now(),
            }
            if not promote:
                _remove_managed(artifact_dir, self.optimized_root)
                optimized_path, config_path = model, config
                optimization = {
                    "applied": False, "reason": "measured_gain_below_promotion_threshold",
                    "benchmark": benchmark, "cache_reused": False,
                }
            else:
                _write_json(manifest_path, manifest)
                optimized_path, config_path = optimized, optimized_config
                optimization = {
                    "applied": True, "method": "ONNX Runtime ORT_ENABLE_ALL",
                    "provider": "CPUExecutionProvider", "fingerprint": fingerprint,
                    "benchmark": benchmark, "cache_reused": False,
                }
        else:
            benchmark = manifest.get("benchmark") or {}
            if not benchmark:
                raise VoicePreparationBlocked("voice_optimization_cache_incomplete", "O cache otimizado não possui benchmark verificável.")
            promoted = bool(manifest.get("promoted"))
            if promoted:
                optimized_path, config_path = optimized, optimized_config
            else:
                optimized_path, config_path = model, config
            optimization = {
                "applied": promoted, "method": "ONNX Runtime ORT_ENABLE_ALL",
                "provider": "CPUExecutionProvider", "fingerprint": fingerprint,
                "benchmark": benchmark, "cache_reused": True,
            }
        _set_stage(state_path, "benchmark", 95, message="Benchmark reproduzível concluído; seleção feita por desempenho medido.")
        return {
            "engine": "piper", "runtime_id": PIPER_RUNTIME_ID,
            "runtime_path": str(env_dir), "runtime_python": str(runtime_python),
            "model_path": str(optimized_path), "config_path": str(config_path),
            "hardware_fingerprint": fingerprint, "optimization": optimization,
            "benchmark": benchmark, "backend": "CPUExecutionProvider",
            "threads": max(1, min(6, os.cpu_count() or 1)),
            "license_notice": definition.get("runtime_license_notice") or (
                "Runtime Piper GPL-3.0-or-later; consulte o model card da voz selecionada."
            ),
        }

    def _prepare_kokoro(self, model_id: str, model_dir: Path, state_path: Path) -> dict[str, Any]:
        if _available_ram_gib() and _available_ram_gib() < 2.5:
            raise VoicePreparationBlocked("voice_memory_guard", "RAM disponível abaixo do limite de segurança para compilar Kokoro.")
        definition = self.voice_models[model_id]
        model = self._resolve_model_artifact(
            model_dir, definition.get("model_file"), "kokoro_voice_artifacts_missing"
        )
        voice = self._resolve_model_artifact(
            model_dir, definition.get("voice_file"), "kokoro_voice_artifacts_missing"
        )
        for tool in ("git", "cmake", "pkg-config"):
            if shutil.which(tool) is None:
                raise VoicePreparationBlocked("kokoro_build_prerequisite_missing", f"Ferramenta necessária ausente: {tool}.")
        compiler = shutil.which("c++") or shutil.which("g++") or shutil.which("clang++")
        if not compiler:
            raise VoicePreparationBlocked("kokoro_build_prerequisite_missing", "Compilador C++17 não encontrado.")
        espeak_ok = subprocess.run(
            ["pkg-config", "--exists", "espeak-ng"], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=False,
        ).returncode == 0
        if not espeak_ok and not (
            Path("/usr/include/espeak-ng/speak_lib.h").is_file()
            and any(Path(path).is_file() for path in ("/usr/lib/libespeak-ng.so", "/usr/local/lib/libespeak-ng.so"))
        ):
            raise VoicePreparationBlocked("kokoro_espeak_dependency_missing", "A biblioteca de desenvolvimento espeak-ng não está instalada; nenhum pacote de sistema foi alterado.")
        vulkan = (
            shutil.which("glslc") is not None or shutil.which("glslangValidator") is not None
        ) and subprocess.run(
            ["pkg-config", "--exists", "vulkan"], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=False,
        ).returncode == 0
        source = self.source_root / "kokoro.cpp" / KOKORO_COMMIT
        source.parent.mkdir(parents=True, exist_ok=True)
        if source.exists() and source.is_symlink():
            raise VoicePreparationBlocked("unsafe_kokoro_source_path", "Diretório de fonte não seguro.")
        if source.is_dir():
            current = subprocess.run(
                ["git", "-C", str(source), "rev-parse", "HEAD"],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15, check=False,
            )
            if current.returncode != 0 or current.stdout.strip() != KOKORO_COMMIT:
                _remove_managed(source, self.source_root)
        if not source.exists():
            source.mkdir(parents=True)
            _command(["git", "-C", str(source), "init"], timeout=30)
            _command(["git", "-C", str(source), "remote", "add", "origin", KOKORO_REPOSITORY], timeout=30)
            _command(["git", "-C", str(source), "fetch", "--depth", "1", "origin", KOKORO_COMMIT], timeout=180)
            _command(["git", "-C", str(source), "checkout", "--detach", "FETCH_HEAD"], timeout=60)
        _set_stage(state_path, "runtime", 45, message="Fonte upstream fixada por commit e submódulos travados no gitlink.")
        submodules_ready = all((source / name / "CMakeLists.txt").is_file() for name in ("ggml", "highway"))
        if not submodules_ready and shutil.disk_usage(self.root).free < 2 * 1024**3:
            raise VoicePreparationBlocked("voice_disk_guard", "Menos de 2 GiB livres para obter os submódulos do Kokoro com segurança.")
        _command(["git", "-C", str(source), "submodule", "update", "--init", "--recursive", "--depth", "1"], timeout=600)
        _ensure_kokoro_shared_test_linkage(source)
        fingerprint_input = {
            "adapter": "kokoro.cpp", "commit": KOKORO_COMMIT,
            "build_patch": KOKORO_BUILD_PATCH_ID, "hardware": _cpu_identity(),
            "vulkan_candidate_available": bool(vulkan), "compiler": compiler,
            "license_notice": KOKORO_LICENSE_NOTICE,
        }
        fingerprint = hashlib.sha256(json.dumps(fingerprint_input, sort_keys=True).encode()).hexdigest()[:24]
        runtime_dir = self.runtime_root / "kokoro.cpp" / fingerprint
        manifest_path = runtime_dir / "runtime.json"
        valid = False
        runtime_manifest: dict[str, Any] = {}
        build = runtime_dir / "build-cpu"
        if manifest_path.is_file():
            try:
                runtime_manifest = _read_json(manifest_path)
                variant = runtime_manifest.get("build_variant")
                if variant in {"build-cpu", "build-vulkan"}:
                    build = runtime_dir / variant
                    valid = (
                        runtime_manifest.get("fingerprint") == fingerprint
                        and (build / "kokoro-cli").is_file()
                        and (build / "libkokoro.so").is_file()
                    )
            except (OSError, ValueError):
                valid = False
        executable = build / "kokoro-cli"
        library = build / "libkokoro.so"
        vulkan_built = bool(valid and runtime_manifest.get("vulkan_compiled"))
        if not valid:
            if shutil.disk_usage(self.root).free < 3 * 1024**3:
                raise VoicePreparationBlocked("voice_disk_guard", "Menos de 3 GiB livres para compilar o runtime Kokoro em Release.")
            runtime_dir.mkdir(parents=True, exist_ok=True)
            jobs = max(1, min(2, (os.cpu_count() or 2) - 1))
            candidates = ([("Vulkan", True), ("CPU", False)] if vulkan else [("CPU", False)])
            build_succeeded = False
            for backend_label, enable_vulkan in candidates:
                build = runtime_dir / ("build-vulkan" if enable_vulkan else "build-cpu")
                executable = build / "kokoro-cli"
                library = build / "libkokoro.so"
                try:
                    _set_stage(state_path, "runtime", 55, message=f"Configurando build Release com backend {backend_label}.")
                    _command([
                        "cmake", "-S", str(source), "-B", str(build),
                        "-DCMAKE_BUILD_TYPE=Release", "-DKOKORO_BUILD_CLI=ON",
                        "-DKOKORO_BUILD_TESTS=ON", "-DKOKORO_STATIC=OFF",
                        "-DKOKORO_VULKAN=" + ("ON" if enable_vulkan else "OFF"),
                        "-DKOKORO_CUDA=OFF", "-DKOKORO_METAL=OFF",
                    ], timeout=300)
                    _set_stage(state_path, "runtime", 65, message=f"Compilando {backend_label} com {jobs} tarefas paralelas.")
                    _command(["cmake", "--build", str(build), "--parallel", str(jobs)], timeout=1200)
                    _set_stage(state_path, "runtime", 85, message=f"Executando CTest do runtime {backend_label}.")
                    _command(["ctest", "--test-dir", str(build), "--output-on-failure"], timeout=300)
                    if not executable.is_file() or not library.is_file():
                        raise VoicePreparationBlocked("kokoro_build_artifact_missing", "O build terminou sem produzir o CLI e a biblioteca de runtime.")
                    vulkan_built = enable_vulkan
                    build_succeeded = True
                    break
                except VoicePreparationBlocked:
                    if not enable_vulkan:
                        raise
                    if build.exists() and _inside(build, runtime_dir):
                        _remove_managed(build, runtime_dir)
                    _set_stage(state_path, "runtime", 58, message="Build Vulkan indisponível; aplicando fallback CPU sem alterar pacotes do sistema.")
            if not build_succeeded:
                raise VoicePreparationBlocked("kokoro_build_failed", "Nenhum backend Kokoro passou pelo build e CTest.")
            runtime_manifest = {"vulkan_compiled": vulkan_built, "build_variant": build.name}
        _set_stage(state_path, "benchmark", 80, message="Testando síntese em CPU e, se compilado, Vulkan.")
        benchmark = self._benchmark_kokoro(executable, model, voice, vulkan_built)
        runtime_manifest = {
            **fingerprint_input, "fingerprint": fingerprint, "vulkan_compiled": vulkan_built, "build_variant": build.name, "source_commit": KOKORO_COMMIT,
            "source_repository": KOKORO_REPOSITORY, "license_notice": KOKORO_LICENSE_NOTICE,
            "benchmark": benchmark, "created_at": _now(),
        }
        _write_json(manifest_path, runtime_manifest)
        return {
            "engine": "kokoro.cpp", "runtime_id": KOKORO_RUNTIME_ID + "-" + fingerprint[:8],
            "runtime_path": str(runtime_dir), "runtime_python": sys.executable,
            "model_path": str(model), "voice_path": str(voice), "library_path": str(library),
            "hardware_fingerprint": fingerprint, "source_revision": KOKORO_COMMIT,
            "benchmark": benchmark, "backend": benchmark["selected_backend"],
            "threads": max(1, min(4, os.cpu_count() or 1)),
            "license_notice": KOKORO_LICENSE_NOTICE,
            "optimization": {
                "applied": True, "method": "CMake Release + ggml/Highway runtime build",
                "vulkan_compiled": bool(vulkan_built), "source_commit": KOKORO_COMMIT,
            },
        }

    def _benchmark_kokoro(self, executable: Path, model: Path, voice: Path, vulkan_compiled: bool) -> dict[str, Any]:
        text = "Olá. Esta é uma verificação local de geração de voz em português brasileiro."
        threads = max(1, min(4, os.cpu_count() or 1))

        def run_variant(backend: str) -> dict[str, Any]:
            times: list[float] = []
            durations: list[float] = []
            selected: list[str] = []
            with tempfile.TemporaryDirectory(prefix="ialocal-kokoro-bench-") as directory:
                output = Path(directory) / "sample.wav"
                for _ in range(5):
                    started = time.perf_counter()
                    result = subprocess.run(
                        [str(executable), "-m", str(model), "-v", str(voice), "-o", str(output),
                         "-l", "pt-br", "-t", str(threads), "--backend", backend, text],
                        stdin=subprocess.DEVNULL, capture_output=True, text=True,
                        timeout=240, check=False,
                    )
                    elapsed = (time.perf_counter() - started) * 1000
                    if result.returncode != 0 or not output.is_file():
                        raise VoicePreparationBlocked("kokoro_synthesis_smoke_failed", "O runtime Kokoro não conseguiu produzir áudio.")
                    import wave
                    with wave.open(str(output), "rb") as wav_file:
                        frames, rate = wav_file.getnframes(), wav_file.getframerate()
                        if frames <= 0 or rate != 24000 or wav_file.getnchannels() != 1 or wav_file.getsampwidth() != 2:
                            raise VoicePreparationBlocked("kokoro_synthesis_smoke_invalid", "A saída de áudio do Kokoro não passou pela validação de formato.")
                        durations.append(frames / rate)
                    times.append(elapsed)
                    match = re.search(r"Using (.+?) backend", result.stderr)
                    selected.append(match.group(1).strip().lower() if match else "unknown")
            median_ms = statistics.median(times)
            median_duration = statistics.median(durations)
            return {
                "requested_backend": backend, "selected_backend": selected[-1],
                "backend_consistent": len(set(selected)) == 1,
                "runs": 5, "median_cold_request_ms": round(median_ms, 3),
                "median_audio_seconds": round(median_duration, 4),
                "real_time_factor": round(median_ms / 1000 / max(median_duration, 1e-9), 5),
                "samples_ms": [round(value, 3) for value in times],
            }

        cpu = run_variant("cpu")
        candidate = run_variant("auto") if vulkan_compiled else cpu
        candidate_is_vulkan = "vulkan" in candidate["selected_backend"] and candidate["backend_consistent"]
        speedup = (cpu["median_cold_request_ms"] - candidate["median_cold_request_ms"]) / max(cpu["median_cold_request_ms"], 1e-9) * 100
        use_vulkan = candidate_is_vulkan and speedup >= 5.0
        return {
            "method": "five cold-process repetitions per backend; same model, voice, text and thread count",
            "cpu_baseline": cpu,
            "accelerated_candidate": candidate if vulkan_compiled else None,
            "candidate_speedup_percent": round(speedup, 2) if vulkan_compiled else 0.0,
            "selected_backend": "vulkan" if use_vulkan else "cpu",
            "runs_per_variant": 5,
            "promotion_rule": "Vulkan only when selected consistently and >=5% faster than CPU; otherwise CPU.",
        }

    def _clean_env(self) -> dict[str, str]:
        env = os.environ.copy()
        env.pop("HF_TOKEN", None)
        env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
        env["PIP_CACHE_DIR"] = str(self.root / "Caches" / "Pip")
        env["HF_HOME"] = str(self.root / "Caches" / "HuggingFace")
        env["HF_HUB_DISABLE_TELEMETRY"] = "1"
        return env

    def installed(self) -> dict[str, Any]:
        items: list[dict[str, Any]] = []
        if not self.registry_root.is_dir():
            return {"items": items}
        known = set(self.voice_models)
        for path in sorted(self.registry_root.glob("*.json")):
            model_id = path.stem
            if model_id not in known or path.is_symlink():
                continue
            try:
                receipt = _read_json(path)
                target = self.root / "Models" / "Downloads" / "TTS" / model_id
                if not target.is_dir() or target.is_symlink():
                    continue
                try:
                    import media_model_manager
                    plan = receipt.get("download_plan") or []
                    if plan:
                        if not media_model_manager._download_plan_complete(target, plan):
                            continue
                    else:
                        if not media_model_manager._directory_has_regular_file(target):
                            continue
                except (OSError, RuntimeError, ValueError):
                    continue
                status = receipt.get("status") or ("ready" if receipt.get("activated") else "downloaded_unprepared")
                latest: dict[str, Any] = {}
                for job_path in self.root.joinpath("Catalog", "media-downloads").glob("*.json"):
                    try:
                        candidate = _read_json(job_path)
                        if candidate.get("category") == "tts" and candidate.get("model_id") == model_id:
                            if not latest or job_path.stat().st_mtime > float(latest.get("_mtime") or 0):
                                latest = {**candidate, "_mtime": job_path.stat().st_mtime}
                    except (OSError, ValueError):
                        continue
                if latest.get("status") in {"running", "preparing", "downloaded_unprepared"}:
                    status = latest["status"]
                items.append({
                    "model_id": model_id, "name": receipt.get("name") or self.voice_models[model_id]["name"],
                    "status": status, "ready": status == "ready" and bool(receipt.get("activated")),
                    "runtime_id": receipt.get("runtime_id") or "",
                    "backend": receipt.get("backend") or "",
                    "optimization": receipt.get("optimization") or {},
                    "benchmark": receipt.get("benchmark") or {},
                    "license_notice": receipt.get("license_notice") or "",
                    "can_prepare": model_id in SUPPORTED_ADAPTERS and status in {"downloaded", "downloaded_unprepared"},
                    "preparation_reason": latest.get("preparation_reason") or receipt.get("preparation_reason") or "",
                })
            except (OSError, ValueError):
                continue
        active_model_id = self._active_model_id()
        for item in items:
            item["active"] = item["model_id"] == active_model_id
            item["can_activate"] = bool(item["status"] == "ready" and item["ready"])
        return {"items": items, "active_model_id": active_model_id}

    def _validated_active_config(self, model_id: str, receipt: dict[str, Any]) -> dict[str, Any]:
        engine = str(receipt.get("engine") or "")
        if engine not in {"piper", "kokoro.cpp"}:
            raise RuntimeError("voice_runtime_engine_invalid")

        def managed_path(value: Any, root: Path, *, directory: bool = False) -> str:
            if not isinstance(value, str) or not value:
                raise RuntimeError("voice_runtime_artifact_missing")
            candidate = Path(value).expanduser()
            if candidate.is_symlink():
                raise RuntimeError("voice_runtime_artifact_unsafe")
            try:
                resolved = candidate.resolve(strict=True)
                allowed_root = root.resolve(strict=True)
            except OSError:
                raise RuntimeError("voice_runtime_artifact_missing") from None
            if not _inside(resolved, allowed_root):
                raise RuntimeError("voice_runtime_artifact_unsafe")
            if directory and not resolved.is_dir():
                raise RuntimeError("voice_runtime_artifact_missing")
            if not directory and not resolved.is_file():
                raise RuntimeError("voice_runtime_artifact_missing")
            return str(resolved)

        runtime_path = managed_path(receipt.get("runtime_path"), self.runtime_root, directory=True)
        model_path = managed_path(receipt.get("model_path"), self.root / "Models")
        active: dict[str, Any] = {
            "schema_version": 1,
            "model_id": model_id,
            "name": receipt.get("name") or self.voice_models[model_id]["name"],
            "engine": engine,
            "runtime_id": str(receipt.get("runtime_id") or ""),
            "runtime_path": runtime_path,
            "runtime_python": str(receipt.get("runtime_python") or sys.executable),
            "model_path": model_path,
            "backend": str(receipt.get("backend") or "cpu"),
            "threads": max(1, min(8, int(receipt.get("threads") or 2))),
            "hardware_fingerprint": str(receipt.get("hardware_fingerprint") or ""),
            "source_revision": str(receipt.get("source_revision") or ""),
            "license_notice": str(receipt.get("license_notice") or ""),
            "optimization": receipt.get("optimization") or {},
            "benchmark": receipt.get("benchmark") or {},
            "activated_at": _now(),
        }
        if engine == "piper":
            candidate = Path(str(receipt.get("runtime_python") or "")).expanduser()
            try:
                runtime_bin = (Path(runtime_path) / "bin").resolve(strict=True)
                resolved_python = candidate.resolve(strict=True)
                candidate_parent = candidate.parent.resolve(strict=True)
            except OSError:
                raise RuntimeError("voice_runtime_artifact_missing") from None
            if candidate.name != "python" or candidate_parent != runtime_bin or not resolved_python.is_file():
                raise RuntimeError("voice_runtime_artifact_unsafe")
            if candidate.is_symlink():
                try:
                    base_python = Path(sys._base_executable).resolve(strict=True)
                except (AttributeError, OSError):
                    raise RuntimeError("voice_runtime_artifact_unsafe") from None
                if resolved_python != base_python:
                    raise RuntimeError("voice_runtime_artifact_unsafe")
            elif not _inside(resolved_python, Path(runtime_path)):
                raise RuntimeError("voice_runtime_artifact_unsafe")
            # Keep the venv entry-point path, not the resolved base interpreter:
            # Python uses the adjacent pyvenv.cfg to establish sys.prefix.
            active["runtime_python"] = str(candidate.absolute())
            active["config_path"] = managed_path(receipt.get("config_path"), self.root / "Models")
        else:
            active["voice_path"] = managed_path(receipt.get("voice_path"), self.root / "Models")
            active["library_path"] = managed_path(receipt.get("library_path"), Path(runtime_path))
        return active

    def activate(self, model_id: str) -> dict[str, Any]:
        if model_id not in self.voice_models:
            raise KeyError("voice_model_not_supported")
        registry = self.registry_root / (model_id + ".json")
        if registry.is_symlink() or not registry.is_file():
            raise FileNotFoundError("voice_model_not_installed")
        receipt = _read_json(registry)
        if receipt.get("status") != "ready" or not receipt.get("activated"):
            raise RuntimeError("voice_model_not_ready")
        active = self._validated_active_config(model_id, receipt)
        already_active = self._active_model_id() == model_id
        _write_json(self.active_path, active)
        return {
            "activated": True,
            "already_active": already_active,
            "active_model_id": model_id,
            "name": active["name"],
            "engine": active["engine"],
            "backend": active["backend"],
            "runtime_id": active["runtime_id"],
        }

    def diagnostics(self) -> dict[str, Any]:
        inventory = self.installed()
        active_model_id = str(inventory.get("active_model_id") or "")
        if not active_model_id:
            return {
                **inventory,
                "voice": {
                    "configured": False,
                    "status": "not_configured",
                    "message": "Nenhum modelo de voz foi ativado. Instale ou selecione uma voz pronta.",
                },
            }
        try:
            receipt_path = self.registry_root / (active_model_id + ".json")
            if receipt_path.is_symlink() or not receipt_path.is_file():
                raise RuntimeError("voice_registry_missing")
            receipt = _read_json(receipt_path)
            active = self._validated_active_config(active_model_id, receipt)
        except (OSError, ValueError, RuntimeError, TypeError) as exc:
            reason = str(exc) if str(exc).startswith("voice_") else "voice_configuration_invalid"
            return {
                **inventory,
                "voice": {
                    "configured": False,
                    "status": "invalid",
                    "model_id": active_model_id,
                    "reason": reason,
                    "message": "A configuração ativa não passou pela verificação de arquivos e caminhos.",
                },
            }
        return {
            **inventory,
            "voice": {
                "configured": True,
                "status": "ready",
                "model_id": active_model_id,
                "name": active["name"],
                "engine": active["engine"],
                "backend": active["backend"],
                "runtime_id": active["runtime_id"],
                "message": "Modelo ativo e arquivos do runtime verificados. A síntese será iniciada sob demanda.",
            },
        }

    def _active_model_id(self) -> str:
        try:
            active = _read_json(self.active_path)
            model_id = str(active.get("model_id") or "")
            return model_id if model_id in self.voice_models else ""
        except (OSError, ValueError):
            return ""

    def uninstall(self, category: str, model_id: str) -> dict[str, Any]:
        if category != "tts" or model_id not in self.voice_models:
            raise KeyError("voice_model_not_supported")
        registry = self.registry_root / (model_id + ".json")
        if not registry.is_file():
            target = self.root / "Models" / "Downloads" / "TTS" / model_id
            if not target.exists():
                raise FileNotFoundError("voice_model_not_installed")
            receipt: dict[str, Any] = {}
        else:
            receipt = _read_json(registry)
        target = self.root / "Models" / "Downloads" / "TTS" / model_id
        optimized = self.optimized_root / model_id
        _remove_managed(target, self.root) if target.exists() else None
        _remove_managed(optimized, self.root) if optimized.exists() else None
        if registry.exists():
            _remove_managed(registry, self.root)
        runtime_id = str(receipt.get("runtime_id") or "")
        removed_runtime = False
        if runtime_id:
            remaining = []
            if self.registry_root.is_dir():
                for path in self.registry_root.glob("*.json"):
                    try:
                        remaining.append(_read_json(path))
                    except (OSError, ValueError):
                        continue
            if not any(item.get("runtime_id") == runtime_id for item in remaining):
                runtime_path = Path(str(receipt.get("runtime_path") or self.runtime_root / runtime_id))
                if runtime_path.exists() and _inside(runtime_path, self.runtime_root):
                    _remove_managed(runtime_path, self.runtime_root)
                    removed_runtime = True
        active_id = self._active_model_id()
        if active_id == model_id:
            replacements: list[tuple[str, dict[str, Any]]] = []
            if self.registry_root.is_dir():
                for path in self.registry_root.glob("*.json"):
                    try:
                        data = _read_json(path)
                        if data.get("status") == "ready" and data.get("activated") and data.get("model_path"):
                            replacements.append((path.stem, data))
                    except (OSError, ValueError):
                        continue
            if replacements:
                next_id, next_receipt = replacements[-1]
                _write_json(self.active_path, {
                    "schema_version": 1, "model_id": next_id, "engine": next_receipt.get("engine"),
                    "runtime_id": next_receipt.get("runtime_id"), "runtime_path": next_receipt.get("runtime_path"),
                    "runtime_python": next_receipt.get("runtime_python", sys.executable),
                    "model_path": next_receipt.get("model_path"), "config_path": next_receipt.get("config_path", ""),
                    "voice_path": next_receipt.get("voice_path", ""), "library_path": next_receipt.get("library_path", ""),
                    "backend": next_receipt.get("backend", "cpu"), "threads": next_receipt.get("threads", 2),
                    "hardware_fingerprint": next_receipt.get("hardware_fingerprint"),
                    "optimization": next_receipt.get("optimization", {}), "benchmark": next_receipt.get("benchmark", {}),
                    "license_notice": next_receipt.get("license_notice", ""), "activated_at": _now(),
                })
                active_id = next_id
            elif self.active_path.exists():
                _remove_managed(self.active_path, self.executor_root)
                active_id = ""
        return {
            "uninstalled": True, "model_id": model_id, "removed_runtime": removed_runtime,
            "active_model_id": active_id, "shared_caches_preserved": True,
        }


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare-state", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    try:
        from media_model_manager import MEDIA_MODELS
        manager = VoiceInstallManager(args.root, Path(__file__).resolve().parent, MEDIA_MODELS["tts"])
        manager.prepare(args.prepare_state)
        return 0
    except Exception:
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
