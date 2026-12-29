# SPDX-License-Identifier: GPL-2.0-only
"""Resource-budget admission policy for concurrent Agent team execution."""
from __future__ import annotations

from typing import Any


class TeamParallelismPolicy:
    """Bound team concurrency by server capacity and measured host/GPU budgets."""

    def __init__(self, *, error_type: type[Exception], max_team_parallelism: int) -> None:
        if not isinstance(error_type, type) or not issubclass(error_type, Exception):
            raise TypeError("team_parallelism_error_type_must_extend_exception")
        if type(max_team_parallelism) is not int or max_team_parallelism < 1:
            raise ValueError("team_parallelism_limit_invalid")
        self._error_type = error_type
        self._max_team_parallelism = max_team_parallelism

    def resolve(
        self,
        resource_snapshot: Any,
        requested: Any,
        task_count: int,
        *,
        server_parallelism: int = 1,
        model_admission: dict[str, Any] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        if requested != "auto" and requested is not None and (
            type(requested) is not int or not 1 <= requested <= self._max_team_parallelism
        ):
            raise self._error_type("invalid_agent_team_parallelism", 400)
        if type(server_parallelism) is not int or not 1 <= server_parallelism <= self._max_team_parallelism:
            raise self._error_type("invalid_agent_team_server_parallelism", 400)
        if type(task_count) is not int or task_count < 0:
            raise self._error_type("invalid_agent_team_task_count", 400)

        hardware = resource_snapshot if isinstance(resource_snapshot, dict) else {}
        cpu = hardware.get("cpu") if isinstance(hardware.get("cpu"), dict) else {}
        memory = hardware.get("memory") if isinstance(hardware.get("memory"), dict) else {}
        gpus = hardware.get("gpus") if isinstance(hardware.get("gpus"), list) else []
        logical_threads = cpu.get("logical_threads")
        available_ram = memory.get("available_bytes")

        requested_limit = server_parallelism if requested in (None, "auto") else min(requested, server_parallelism)
        task_limit = max(1, min(task_count, self._max_team_parallelism)) if task_count else 1
        safe_memory_limit = 1
        memory_reason = "parallel_memory_admission_unavailable"
        admission = model_admission if isinstance(model_admission, dict) else {}
        kv_bytes = admission.get("estimated_kv_bytes")
        host_weights = admission.get("estimated_host_weight_bytes")
        runtime_headroom = admission.get("runtime_headroom_bytes")

        if (
            requested_limit > 1
            and type(available_ram) is int and available_ram > 0
            and type(kv_bytes) is int and kv_bytes > 0
            and type(host_weights) is int and host_weights >= 0
            and type(runtime_headroom) is int and runtime_headroom >= 0
        ):
            system_reserve = max(2 * 1024**3, int(available_ram * 0.20))
            host_budget = max(0, available_ram - system_reserve)
            host_kv_capacity = max(0, host_budget - host_weights - runtime_headroom)
            host_slots = host_kv_capacity // kv_bytes
            safe_memory_limit = max(1, min(self._max_team_parallelism, int(host_slots)))
            memory_reason = "host_kv_budget_allows_parallelism"

            if gpus:
                # Partial offload can split KV placement across host and GPU.
                # Without a verified full fit, do not speculate about concurrent KV use.
                if admission.get("gpu_fit") is not True:
                    safe_memory_limit = 1
                    memory_reason = "gpu_partial_offload_requires_serial_inference"
                else:
                    gpu_budget = admission.get("gpu_memory_budget_bytes")
                    gpu_reserve = admission.get("gpu_memory_reserve_bytes")
                    gpu_weights = admission.get("estimated_gpu_weight_bytes")
                    if (
                        type(gpu_budget) is not int or gpu_budget <= 0
                        or type(gpu_reserve) is not int or gpu_reserve < 0
                        or type(gpu_weights) is not int or gpu_weights < 0
                    ):
                        safe_memory_limit = 1
                        memory_reason = "gpu_parallel_memory_admission_unavailable"
                    else:
                        gpu_usable = max(0, gpu_budget - gpu_reserve)
                        gpu_kv_capacity = max(0, gpu_usable - gpu_weights - runtime_headroom)
                        gpu_slots = gpu_kv_capacity // kv_bytes
                        safe_memory_limit = max(1, min(safe_memory_limit, self._max_team_parallelism, int(gpu_slots)))
                        memory_reason = (
                            "host_and_gpu_kv_budgets_allow_parallelism"
                            if safe_memory_limit > 1 else "gpu_kv_budget_requires_serial_inference"
                        )

        workers = min(requested_limit, task_limit, safe_memory_limit)
        if workers > 1:
            reason = "ollama_parallel_slots_and_memory_budget_confirmed"
        elif task_count <= 1:
            reason = "single_ready_task"
        elif server_parallelism <= 1:
            reason = "ollama_server_parallelism_is_one"
        elif requested == 1:
            reason = "parallelism_explicitly_limited_to_one"
        else:
            reason = memory_reason

        return workers, {
            "requested": requested if requested is not None else "auto",
            "effective": workers,
            "automatic_limit": min(server_parallelism, safe_memory_limit),
            "task_limit": task_limit,
            "server_parallelism": server_parallelism,
            "server_parallelism_confirmed": server_parallelism > 1,
            "safe_memory_limit": safe_memory_limit,
            "reason": reason,
            "logical_threads": logical_threads if type(logical_threads) is int else None,
            "available_ram_bytes": available_ram if type(available_ram) is int else None,
            "observed_gpu_count": len(gpus),
            "backend_parallelism_confirmed": server_parallelism > 1,
            "estimated_kv_bytes_per_slot": kv_bytes if type(kv_bytes) is int else None,
        }

