# SPDX-License-Identifier: GPL-2.0-only
"""Session-scoped execution and resource lifecycle for sequential Agents.

A shared Ollama runner stays warm across dependent stages, then is explicitly
unloaded once the whole team run ends. GPU intent and observed placement are
stored separately: requesting offload is not evidence that VRAM was used.
"""
from __future__ import annotations

import datetime as dt
import threading
import time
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


def _read_cgroup_memory(proc: Path, cgroup_root: Path, pid: int) -> dict[str, Any]:
    """Read cgroup v2 memory for the actual Ollama server service scope."""
    try:
        records = (proc / str(pid) / "cgroup").read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError):
        return {"available": False, "reason": "cgroup_path_unavailable"}
    relative = next((line.split("::", 1)[1] for line in records if "::" in line), None)
    if not isinstance(relative, str) or not relative.startswith("/"):
        return {"available": False, "reason": "cgroup_v2_unavailable"}
    root = cgroup_root.resolve()
    candidate = (root / relative.lstrip("/")).resolve()
    if not candidate.is_relative_to(root):
        return {"available": False, "reason": "cgroup_path_outside_root"}
    values: dict[str, int] = {}
    for filename, key in (("memory.current", "current_bytes"), ("memory.peak", "peak_bytes")):
        try:
            raw = (candidate / filename).read_text(encoding="ascii").strip()
            if raw.isdigit():
                values[key] = int(raw)
        except (OSError, UnicodeError):
            pass
    stat_values: dict[str, int] = {}
    try:
        for line in (candidate / "memory.stat").read_text(encoding="ascii").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1].isdigit() and parts[0] in {"anon", "file", "kernel"}:
                stat_values[parts[0]] = int(parts[1])
    except (OSError, UnicodeError):
        pass
    if not values:
        return {"available": False, "reason": "cgroup_memory_files_unavailable", "scope": relative}
    return {
        "available": True, "scope": relative, **values,
        "anon_bytes": stat_values.get("anon"), "file_bytes": stat_values.get("file"),
        "kernel_bytes": stat_values.get("kernel"), "source": "cgroup-v2-memory",
    }


def read_system_memory_snapshot(
    *,
    server_environment_reader: Callable[[], dict[str, Any]] | None = None,
    ps_reader: Callable[[], dict[str, Any] | None] | None = None,
    proc_root: str | Path = "/proc",
    meminfo_path: str | Path = "/proc/meminfo",
    cgroup_root: str | Path = "/sys/fs/cgroup",
) -> dict[str, Any]:
    """Read host RAM, Ollama RSS/cgroup use and /api/ps model host residency.

    MemAvailable includes reclaimable page cache. Model bytes kept on the host,
    runner RSS and service cgroup usage are separate metrics and must not be
    added together as if they were disjoint allocations.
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
    server_process = (
        _process_memory(proc, server_pid) if server_pid else
        {"available": False, "reason": "server_pid_unavailable"}
    )
    server_cgroup = (
        _read_cgroup_memory(proc, Path(cgroup_root), server_pid) if server_pid else
        {"available": False, "reason": "server_pid_unavailable"}
    )

    runners: list[dict[str, Any]] = []
    try:
        process_dirs = [entry for entry in proc.iterdir() if entry.name.isdigit()]
    except OSError:
        process_dirs = []
    for entry in process_dirs:
        try:
            command = (entry / "cmdline").read_bytes()
            executable = str((entry / "exe").resolve())
        except OSError:
            continue
        if b"runner" not in command or not (
            b"ollama" in command.lower() or "ollama" in executable.lower()
        ):
            continue
        try:
            pid = int(entry.name)
        except ValueError:
            continue
        observed = _process_memory(proc, pid)
        if observed.get("available"):
            runners.append(observed)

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
                "model": name, "available": True, "model_size_bytes": size,
                "vram_bytes": vram, "host_resident_model_bytes": size - vram,
                "context_length": item.get("context_length")
                if isinstance(item.get("context_length"), int) else None,
            })
    available_models = [item for item in model_memory if item.get("available") is True]
    return {
        "system_ram": {
            "total_bytes": meminfo.get("MemTotal"),
            "available_bytes": meminfo.get("MemAvailable"),
            "reclaimable_bytes": meminfo.get("SReclaimable"),
        },
        "ollama_server_process": server_process,
        "ollama_server_cgroup": server_cgroup,
        "ollama_runner_processes": {
            "available": bool(runners),
            "count": len(runners) if runners else None,
            "rss_total_bytes": (
                sum(int(item.get("rss_bytes") or 0) for item in runners)
                if runners else None
            ),
            "processes": runners[:12],
            "discovery_status": "matched" if runners else "no_runner_process_matched",
            "source": "procfs_vm_rss",
        },
        "ollama_models": {
            "available": isinstance(models, list),
            "count": len(models) if isinstance(models, list) else None,
            "host_resident_model_bytes": sum(
                int(item["host_resident_model_bytes"]) for item in available_models
            ) if available_models else None,
            "models": model_memory[:12], "source": "ollama_api_ps",
        },
        "memory_semantics": {
            "system_ram_available": "MemAvailable; includes reclaimable cache",
            "host_resident_model_bytes": "Ollama size minus size_vram for each resident model",
            "runner_rss": "VmRSS for Ollama runner processes",
            "server_cgroup": "memory.current and memory.stat for the Ollama service cgroup",
            "measurements_are_not_additive": True,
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
        think_enabled: bool = False,
        max_concurrent_generations: int = 1,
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
        if type(think_enabled) is not bool:
            raise ValueError("team_runtime_think_flag_invalid")
        if (
            type(max_concurrent_generations) is not int
            or not 1 <= max_concurrent_generations <= 4
        ):
            raise ValueError("team_runtime_parallelism_invalid")
        self._think_enabled = think_enabled
        self._max_concurrent_generations = max_concurrent_generations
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
        self._generation_condition = threading.Condition()
        self._active_generations = 0
        self._close_lock = threading.Lock()
        self._model: str | None = None
        self._closed = False
        self._records: list[dict[str, Any]] = []
        self._close_report: dict[str, Any] | None = None

    def generate(self, model: str, messages: Any, **kwargs: Any) -> dict[str, Any]:
        """Admit bounded concurrent calls only when the Ollama server permits them."""
        with self._generation_condition:
            if self._closed:
                raise TeamExecutionRuntimeError("team_runtime_already_closed")
            while (
                self._active_generations >= self._max_concurrent_generations
                and not self._closed
            ):
                self._generation_condition.wait()
            if self._closed:
                raise TeamExecutionRuntimeError("team_runtime_already_closed")
            self._active_generations += 1
        try:
            return self._generate_serialized(model, messages, **kwargs)
        finally:
            with self._generation_condition:
                self._active_generations = max(0, self._active_generations - 1)
                self._generation_condition.notify_all()

    def _generate_serialized(self, model: str, messages: Any, **kwargs: Any) -> dict[str, Any]:
        if not isinstance(model, str) or not model or len(model) > 200:
            raise ValueError("team_runtime_model_invalid")
        with self._lock:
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
        # Apply the same Think decision to planning, every specialist, audit and synthesis.
        kwargs["think"] = self._think_enabled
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
            generation_metrics = result.get("metrics")
            generation_metrics = generation_metrics if isinstance(generation_metrics, dict) else {}
            measured_generation = {
                key: generation_metrics[key]
                for key in (
                    "prompt_eval_count",
                    "prompt_eval_duration_ns",
                    "prompt_eval_cached_count",
                    "observed_prompt_tokens_per_second",
                    "eval_count",
                    "eval_duration_ns",
                    "observed_output_tokens_per_second",
                )
                if isinstance(generation_metrics.get(key), (int, float))
                and not isinstance(generation_metrics.get(key), bool)
                and generation_metrics.get(key) >= 0
            }
            record = {
                "status": "completed",
                "model": model,
                "generation_metrics": measured_generation,
                "keep_alive": self._keep_alive,
                "think_enabled": self._think_enabled,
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
                    "think_enabled": self._think_enabled,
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
        """Stop admission, drain every in-flight inference, then unload exactly once."""
        with self._close_lock:
            with self._generation_condition:
                with self._lock:
                    if self._close_report is not None:
                        return dict(self._close_report)
                    self._closed = True
                self._generation_condition.notify_all()
                while self._active_generations:
                    self._generation_condition.wait()
            return self._close_after_generation()

    def _close_after_generation(self) -> dict[str, Any]:
        """Unload after all in-flight inference has completed."""
        with self._lock:
            if self._close_report is not None:
                return dict(self._close_report)
            self._closed = True
            model = self._model
            records = list(self._records)
        total_output_tokens = sum(
            int(item.get("generation_metrics", {}).get("eval_count") or 0)
            for item in records if isinstance(item.get("generation_metrics"), dict)
        )
        total_generation_ns = sum(
            int(item.get("generation_metrics", {}).get("eval_duration_ns") or 0)
            for item in records if isinstance(item.get("generation_metrics"), dict)
        )
        total_prompt_tokens = sum(
            int(item.get("generation_metrics", {}).get("prompt_eval_count") or 0)
            for item in records if isinstance(item.get("generation_metrics"), dict)
        )
        total_prompt_duration_ns = sum(
            int(item.get("generation_metrics", {}).get("prompt_eval_duration_ns") or 0)
            for item in records if isinstance(item.get("generation_metrics"), dict)
        )
        total_cached_prompt_tokens = sum(
            int(item.get("generation_metrics", {}).get("prompt_eval_cached_count") or 0)
            for item in records if isinstance(item.get("generation_metrics"), dict)
        )
        generation_summary = {
            "inference_count": len(records),
            "eval_count": total_output_tokens,
            "eval_duration_ns": total_generation_ns,
            "observed_output_tokens_per_second": (
                round(total_output_tokens / (total_generation_ns / 1_000_000_000), 3)
                if total_output_tokens > 0 and total_generation_ns > 0 else None
            ),
            "prompt_eval_count": total_prompt_tokens,
            "prompt_eval_duration_ns": total_prompt_duration_ns,
            "prompt_eval_cached_count": total_cached_prompt_tokens,
            "observed_prompt_tokens_per_second": (
                round(total_prompt_tokens / (total_prompt_duration_ns / 1_000_000_000), 3)
                if total_prompt_tokens > 0 and total_prompt_duration_ns > 0 else None
            ),
        }
        if not model:
            report = {
                "status": "no_model_loaded",
                "model": None,
                "max_concurrent_generations": self._max_concurrent_generations,
                "inference_count": len(records),
                "generation_summary": generation_summary,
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
            "max_concurrent_generations": self._max_concurrent_generations,
            "inference_count": len(records),
            "generation_summary": generation_summary,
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


class TeamExecutionController:
    """Own the complete resource lifecycle around AgentWorkspace.run_team()."""

    def __init__(
        self,
        *,
        generate: Callable[..., dict[str, Any]],
        gpu_snapshot_reader: Callable[[], dict[str, Any]],
        gpu_options_reader: Callable[[dict[str, Any]], dict[str, Any]],
        ps_reader: Callable[[], dict[str, Any] | None],
        placement_reader: Callable[[Any, str], dict[str, Any]],
        memory_snapshot_reader: Callable[[], dict[str, Any]],
        unload_model: Callable[[str], None],
        exclusive_lease: Callable[..., Any] | None = None,
        parallelism_reader: Callable[[], dict[str, Any]] | None = None,
    ) -> None:
        self._parallelism_reader = parallelism_reader
        self._runtime_dependencies = {
            "generate": generate,
            "gpu_snapshot_reader": gpu_snapshot_reader,
            "gpu_options_reader": gpu_options_reader,
            "ps_reader": ps_reader,
            "placement_reader": placement_reader,
            "memory_snapshot_reader": memory_snapshot_reader,
            "unload_model": unload_model,
            "exclusive_lease": exclusive_lease,
        }

    @staticmethod
    def _configured_server_parallelism(
        reader: Callable[[], dict[str, Any]] | None,
    ) -> tuple[int, dict[str, Any]]:
        """Use only an explicit, readable Ollama parallel-slot setting.

        Ollama defaults to one parallel request on non-Metal backends when
        OLLAMA_NUM_PARALLEL is unset or zero. Do not infer server capability
        from CPU threads, TFLOPS, or RAM alone.
        """
        if not callable(reader):
            return 1, {"available": False, "reason": "server_environment_reader_unavailable"}
        try:
            payload = reader()
        except Exception as exc:
            return 1, {"available": False, "reason": type(exc).__name__}
        if not isinstance(payload, dict) or payload.get("readable") is not True:
            return 1, {"available": False, "reason": "server_environment_unreadable"}
        environment = payload.get("environment")
        environment = environment if isinstance(environment, dict) else {}
        raw = environment.get("OLLAMA_NUM_PARALLEL")
        if raw in (None, ""):
            return 1, {
                "available": True,
                "configured": None,
                "effective_server_limit": 1,
                "reason": "ollama_backend_default",
            }
        try:
            configured = int(raw)
        except (TypeError, ValueError):
            return 1, {
                "available": False,
                "configured": str(raw)[:24],
                "effective_server_limit": 1,
                "reason": "ollama_parallelism_invalid",
            }
        if configured <= 0:
            return 1, {
                "available": True,
                "configured": configured,
                "effective_server_limit": 1,
                "reason": "ollama_backend_default",
            }
        effective = min(4, configured)
        return effective, {
            "available": True,
            "configured": configured,
            "effective_server_limit": effective,
            "reason": "explicit_ollama_parallelism",
        }

    @staticmethod
    def _timestamp_epoch(value: Any) -> float | None:
        if not isinstance(value, str) or not value:
            return None
        try:
            parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=dt.timezone.utc)
            return parsed.timestamp()
        except (ValueError, OverflowError):
            return None

    @classmethod
    def _persist_failure_report(
        cls,
        workspace: Any,
        report: dict[str, Any],
        *,
        message: str,
        requested_conversation_id: str | None,
        started_at_epoch: float,
    ) -> bool:
        """Persist cleanup telemetry for failed/cancelled runs without masking errors."""
        try:
            listing = workspace.list_team_sessions(limit=50)
            summaries = listing.get("sessions") if isinstance(listing, dict) else None
            if not isinstance(summaries, list):
                return False
            matches: list[tuple[float, str]] = []
            for item in summaries:
                if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                    continue
                if requested_conversation_id and item.get("conversation_id") != requested_conversation_id:
                    continue
                preview = str(item.get("message") or "")
                if not preview or not (message.startswith(preview) or preview.startswith(message[:280])):
                    continue
                created = cls._timestamp_epoch(item.get("created_at"))
                if created is not None and created < started_at_epoch - 5:
                    continue
                matches.append((created or 0.0, item["id"]))
            if not matches:
                return False
            _created, session_id = max(matches)
            workspace.record_team_resource_lifecycle(session_id, report)
            return True
        except Exception:
            return False

    def run(
        self,
        *,
        workspace: Any,
        message: str,
        available_models: list[dict[str, Any]],
        tool_handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] | None = None,
        resource_snapshot: dict[str, Any] | None = None,
        resource_snapshot_provider: Callable[[], dict[str, Any]] | None = None,
        max_parallel: Any = "auto",
        conversation_id: str | None = None,
        context_window_resolver: Callable[[str], int] | None = None,
        requested_model: str = "auto",
        think: bool = False,
        attachment_context: str = "",
        input_attachments: list[dict[str, Any]] | None = None,
        create_conversation: bool = False,
    ) -> dict[str, Any]:
        if type(think) is not bool or type(create_conversation) is not bool:
            raise ValueError("team_runtime_request_flags_invalid")
        if not isinstance(attachment_context, str):
            raise ValueError("team_runtime_attachment_context_invalid")
        try:
            attachment_context_size = len(attachment_context.encode("utf-8", errors="strict"))
        except UnicodeEncodeError:
            raise ValueError("team_runtime_attachment_context_invalid") from None
        if attachment_context_size > 131072:
            raise ValueError("team_runtime_attachment_context_invalid")
        started_at_epoch = time.time()
        server_parallelism, server_parallelism_details = self._configured_server_parallelism(
            self._parallelism_reader
        )
        runtime = TeamExecutionRuntime(
            **self._runtime_dependencies,
            think_enabled=think,
            max_concurrent_generations=server_parallelism,
        )
        try:
            result = workspace.run_team(
                message,
                available_models=available_models,
                generate=runtime.generate,
                tool_handlers=tool_handlers,
                resource_snapshot=resource_snapshot,
                resource_snapshot_provider=resource_snapshot_provider,
                max_parallel=max_parallel,
                server_parallelism=server_parallelism,
                server_parallelism_details=server_parallelism_details,
                conversation_id=conversation_id,
                context_window_resolver=context_window_resolver,
                requested_model=requested_model,
                think_enabled=think,
                attachment_context=attachment_context,
                input_attachments=input_attachments,
                create_conversation=create_conversation,
            )
        except Exception:
            report = runtime.close()
            self._persist_failure_report(
                workspace,
                report,
                message=message,
                requested_conversation_id=conversation_id,
                started_at_epoch=started_at_epoch,
            )
            raise

        report = runtime.close()
        session = result.get("session") if isinstance(result, dict) else None
        if not isinstance(session, dict) or not isinstance(session.get("id"), str):
            raise TeamExecutionRuntimeError("team_runtime_session_result_missing")
        session["resource_lifecycle"] = report
        try:
            persisted = workspace.record_team_resource_lifecycle(session["id"], report)
            if isinstance(persisted, dict) and isinstance(persisted.get("session"), dict):
                result["session"] = persisted["session"]
        except Exception as exc:
            session["resource_lifecycle_persistence_error"] = type(exc).__name__
        return result
