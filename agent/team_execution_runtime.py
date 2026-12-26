# SPDX-License-Identifier: GPL-2.0-only
"""Session-scoped execution and resource lifecycle for sequential Agents.

A shared Ollama runner stays warm across dependent stages, then is explicitly
unloaded once the whole team run ends. GPU intent and observed placement are
stored separately: requesting offload is not evidence that VRAM was used.
"""
from __future__ import annotations

import threading
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Callable


class TeamExecutionRuntimeError(RuntimeError):
    """A team session violated the single-model execution contract."""


def _safe_snapshot(reader: Callable[[], Any] | None) -> Any:
    if not callable(reader):
        return {"available": False, "reason": "provider_not_configured"}
    try:
        return reader()
    except Exception as exc:
        return {"available": False, "reason": type(exc).__name__}


def _resident_state(payload: Any, model: str) -> bool | None:
    if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
        return None
    return any(
        isinstance(item, dict) and (item.get("name") or item.get("model")) == model
        for item in payload["models"]
    )


def _process_memory(proc_root: Path, pid: int | None) -> dict[str, Any]:
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return {"available": False, "reason": "server_pid_unavailable"}
    values: dict[str, int] = {}
    try:
        for line in (proc_root / str(pid) / "status").read_text(encoding="ascii").splitlines():
            key, separator, raw = line.partition(":")
            if not separator or key not in {"VmRSS", "VmHWM", "VmSize"}:
                continue
            parts = raw.strip().split()
            if parts and parts[0].isdigit():
                values[key] = int(parts[0]) * 1024
    except (OSError, UnicodeError):
        return {"pid": pid, "available": False}
    return {
        "pid": pid,
        "available": "VmRSS" in values,
        "rss_bytes": values.get("VmRSS"),
        "peak_rss_bytes": values.get("VmHWM"),
        "virtual_bytes": values.get("VmSize"),
    }


def read_system_memory_snapshot(
    *,
    server_environment_reader: Callable[[], dict[str, Any]] | None = None,
    ps_reader: Callable[[], dict[str, Any] | None] | None = None,
    proc_root: str | Path = "/proc",
    meminfo_path: str | Path = "/proc/meminfo",
) -> dict[str, Any]:
    """Read MemAvailable, Ollama server RSS and host-resident model bytes.

    /api/ps size-size_vram is reported separately from process RSS. It estimates
    the model allocation kept in host memory; it is not mislabeled as total
    machine RAM usage. MemAvailable may include reclaimable page cache.
    """
    proc = Path(proc_root)
    meminfo: dict[str, int] = {}
    try:
        for line in Path(meminfo_path).read_text(encoding="ascii").splitlines():
            key, separator, raw = line.partition(":")
            if not separator:
                continue
            parts = raw.strip().split()
            if parts and parts[0].isdigit():
                meminfo[key] = int(parts[0]) * 1024
    except (OSError, UnicodeError):
        pass

    server_pid = None
    if callable(server_environment_reader):
        try:
            server = server_environment_reader()
            candidate = server.get("pid") if isinstance(server, dict) else None
            if isinstance(candidate, int) and not isinstance(candidate, bool) and candidate > 0:
                server_pid = candidate
        except Exception:
            server_pid = None

    ps_payload = _safe_snapshot(ps_reader)
    models = ps_payload.get("models") if isinstance(ps_payload, dict) else None
    model_memory: list[dict[str, Any]] = []
    if isinstance(models, list):
        for item in models:
            if not isinstance(item, dict):
                continue
            name = item.get("name") or item.get("model")
            size = item.get("size")
            vram = item.get("size_vram")
            if (
                not isinstance(name, str)
                or isinstance(size, bool) or not isinstance(size, int) or size <= 0
                or isinstance(vram, bool) or not isinstance(vram, int) or not 0 <= vram <= size
            ):
                model_memory.append({
                    "model": str(name or "")[:200],
                    "available": False,
                    "reason": "ollama_ps_memory_fields_missing_or_invalid",
                })
                continue
            model_memory.append({
                "model": name,
                "available": True,
                "model_size_bytes": size,
                "vram_bytes": vram,
                "host_resident_model_bytes": size - vram,
                "context_length": item.get("context_length")
                if isinstance(item.get("context_length"), int) else None,
                "processor": str(item.get("details", {}).get("format") or "")
                if isinstance(item.get("details"), dict) else "",
            })

    available_model_memory = [item for item in model_memory if item.get("available") is True]
    return {
        "system_ram": {
            "total_bytes": meminfo.get("MemTotal"),
            "available_bytes": meminfo.get("MemAvailable"),
            "reclaimable_bytes": meminfo.get("SReclaimable"),
        },
        "ollama_server_process": _process_memory(proc, server_pid),
        "ollama_models": {
            "available": isinstance(models, list),
            "count": len(models) if isinstance(models, list) else None,
            "host_resident_model_bytes": sum(
                int(item["host_resident_model_bytes"]) for item in available_model_memory
            ) if available_model_memory else None,
            "models": model_memory[:12],
            "source": "ollama_api_ps",
        },
        "memory_semantics": {
            "system_ram_available": "MemAvailable; includes reclaimable cache",
            "host_resident_model_bytes": "Ollama size minus size_vram for each resident model",
            "server_rss": "VmRSS of the ollama serve process, not model runner RSS",
        },
    }


class TeamExecutionRuntime:
    """Keep one shared model resident across stages; release it at session end."""

    def __init__(
        self,
        generate: Callable[..., dict[str, Any]],
        *,
        gpu_snapshot_reader: Callable[[], dict[str, Any]],
        gpu_options_reader: Callable[[dict[str, Any]], dict[str, Any]],
        ps_reader: Callable[[], dict[str, Any] | None],
        placement_reader: Callable[[Any, str], dict[str, Any]],
        memory_snapshot_reader: Callable[[], dict[str, Any]],
        unload_model: Callable[[str], None],
        exclusive_lease: Callable[..., Any] | None = None,
        keep_alive: str = "5m",
    ) -> None:
        if not callable(generate):
            raise ValueError("team_runtime_generate_invalid")
        dependencies = (
            gpu_snapshot_reader, gpu_options_reader, ps_reader,
            placement_reader, memory_snapshot_reader, unload_model,
        )
        if not all(callable(item) for item in dependencies):
            raise ValueError("team_runtime_dependency_invalid")
        if keep_alive != "5m":
            raise ValueError("team_runtime_keep_alive_policy_invalid")
        self._generate = generate
        self._gpu_snapshot_reader = gpu_snapshot_reader
        self._gpu_options_reader = gpu_options_reader
        self._ps_reader = ps_reader
        self._placement_reader = placement_reader
        self._memory_snapshot_reader = memory_snapshot_reader
        self._unload_model = unload_model
        self._exclusive_lease = exclusive_lease
        self._keep_alive = keep_alive
        self._lock = threading.RLock()
        self._model: str | None = None
        self._closed = False
        self._records: list[dict[str, Any]] = []
        self._close_report: dict[str, Any] | None = None

    def generate(self, model: str, messages: Any, **kwargs: Any) -> dict[str, Any]:
        if not isinstance(model, str) or not model or len(model) > 200:
            raise ValueError("team_runtime_model_invalid")
        with self._lock:
            if self._closed:
                raise TeamExecutionRuntimeError("team_runtime_already_closed")
            if self._model is not None and self._model != model:
                raise TeamExecutionRuntimeError("team_runtime_shared_model_changed")
            self._model = model

        gpu_before = _safe_snapshot(self._gpu_snapshot_reader)
        memory_before = _safe_snapshot(self._memory_snapshot_reader)
        raw_options = kwargs.get("options")
        options = dict(raw_options) if isinstance(raw_options, dict) else {}
        # Do not allow an old per-role admission result to disable GPU globally.
        # A partially fitting model can still offload its GPU-resident layers.
        options.pop("num_gpu", None)
        try:
            gpu_policy = self._gpu_options_reader(
                gpu_before if isinstance(gpu_before, dict) else {}
            )
        except Exception as exc:
            gpu_policy = {}
            gpu_policy_error = type(exc).__name__
        else:
            gpu_policy_error = ""
        if isinstance(gpu_policy, dict):
            requested_layers = gpu_policy.get("num_gpu")
            if isinstance(requested_layers, int) and not isinstance(requested_layers, bool):
                options["num_gpu"] = requested_layers
        kwargs["options"] = options
        # Keep one runner available between sequential roles; close() unloads
        # it once after synthesis and verifies that /api/ps no longer lists it.
        kwargs["keep_alive"] = self._keep_alive

        try:
            result = self._generate(model, messages, **kwargs)
            if not isinstance(result, dict):
                raise RuntimeError("team_runtime_generation_result_invalid")
            ps_after = _safe_snapshot(self._ps_reader)
            try:
                placement = self._placement_reader(ps_after, model)
            except Exception as exc:
                placement = {"available": False, "reason": type(exc).__name__}
            gpu_after = _safe_snapshot(self._gpu_snapshot_reader)
            memory_after = _safe_snapshot(self._memory_snapshot_reader)
            record = {
                "status": "completed",
                "model": model,
                "keep_alive": self._keep_alive,
                "request_options": {
                    key: options.get(key)
                    for key in ("num_ctx", "num_predict", "num_gpu", "temperature")
                    if key in options
                },
                "gpu_offload_requested": options.get("num_gpu") == -1,
                "gpu_policy_error": gpu_policy_error,
                "gpu_snapshot_before": gpu_before,
                "gpu_snapshot_after": gpu_after,
                "ollama_model_placement": placement,
                "memory_before": memory_before,
                "memory_after": memory_after,
            }
            metrics = result.get("metrics")
            metrics = dict(metrics) if isinstance(metrics, dict) else {}
            metrics["team_runtime"] = record
            result["metrics"] = metrics
            with self._lock:
                self._records.append(record)
            return result
        except Exception as exc:
            with self._lock:
                self._records.append({
                    "status": "failed",
                    "model": model,
                    "error": type(exc).__name__,
                    "keep_alive": self._keep_alive,
                    "request_options": {
                        key: options.get(key)
                        for key in ("num_ctx", "num_predict", "num_gpu", "temperature")
                        if key in options
                    },
                    "gpu_offload_requested": options.get("num_gpu") == -1,
                    "gpu_policy_error": gpu_policy_error,
                })
            raise

    def close(self) -> dict[str, Any]:
        """Unload the single team runner and report only verified outcomes."""
        with self._lock:
            if self._close_report is not None:
                return dict(self._close_report)
            self._closed = True
            model = self._model
            records = list(self._records)
        if not model:
            report = {
                "status": "no_model_loaded",
                "model": None,
                "inference_count": len(records),
                "inferences": records[-8:],
            }
            with self._lock:
                self._close_report = report
            return report

        memory_before = _safe_snapshot(self._memory_snapshot_reader)
        ps_before = _safe_snapshot(self._ps_reader)
        resident_before = _resident_state(ps_before, model)
        try:
            lease = (
                self._exclusive_lease(timeout=90.0)
                if callable(self._exclusive_lease) else nullcontext()
            )
            with lease:
                if resident_before is not False:
                    self._unload_model(model)
                ps_after = _safe_snapshot(self._ps_reader)
            resident_after = _resident_state(ps_after, model)
            if resident_after is False:
                status = "unloaded_verified"
            elif resident_after is True:
                status = "unload_not_verified"
            else:
                status = "unload_verification_unavailable"
            unload_error = ""
        except Exception as exc:
            ps_after = _safe_snapshot(self._ps_reader)
            resident_after = _resident_state(ps_after, model)
            status = "unload_deferred_or_failed"
            unload_error = type(exc).__name__
        memory_after = _safe_snapshot(self._memory_snapshot_reader)
        try:
            placement_before = self._placement_reader(ps_before, model)
        except Exception as exc:
            placement_before = {"available": False, "reason": type(exc).__name__}
        report = {
            "status": status,
            "model": model,
            "inference_count": len(records),
            "resident_before_unload": resident_before,
            "resident_after_unload": resident_after,
            "placement_before_unload": placement_before,
            "memory_before_unload": memory_before,
            "memory_after_unload": memory_after,
            "unload_error": unload_error,
            "inferences": records[-8:],
            "verification_source": "ollama_api_ps",
        }
        with self._lock:
            self._close_report = report
        return report
