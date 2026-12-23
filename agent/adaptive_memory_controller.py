"""Shared adaptive memory and context planning for local inference backends.

This module plans capacity only. Executors remain responsible for applying and
verifying their own context/KV configuration.
"""
from __future__ import annotations

import math
import os
from pathlib import Path, PurePosixPath
from typing import Any, Iterable

TARGET_KV_RAM_SHARE = 0.40
DEFAULT_SYSTEM_RESERVE_BYTES = 1536 * 1024 * 1024
BUDGET_ALIGNMENT_BYTES = 1024 * 1024
FALLBACK_KV_BYTES_PER_TOKEN = 128 * 1024
APPLICATION_MAX_CONTEXT_TOKENS = 16384
LLAMA_CPP_MIN_CONTEXT_TOKENS = 512
LLAMA_CPP_MAX_CONTEXT_TOKENS = 8192
RUSTINGSTRATA_MAX_CONTEXT_TOKENS = 4096
OLLAMA_MIN_CONTEXT_TOKENS = 2048
DEFAULT_ATTACHMENT_CONTEXT_TOKENS = 4096
DEFAULT_CONTEXT_TIERS = (512, 1024, 2048, 4096, 8192, 16384)

_CACHE_BYTES_PER_ELEMENT = {
    "f16": 2.0,
    "fp16": 2.0,
    "bf16": 2.0,
    "q8": 1.0625,
    "q8_0": 1.0625,
    "q5": 0.6875,
    "q5_0": 0.6875,
    "q4": 0.5625,
    "q4_0": 0.5625,
}


def _non_negative_integer(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("amcs_invalid_" + name)
    return value


def read_memory_snapshot(meminfo_path: str | Path = "/proc/meminfo") -> dict[str, int]:
    """Read host RAM and swap figures from Linux meminfo, in bytes."""
    values: dict[str, int] = {}
    try:
        for line in Path(meminfo_path).read_text(encoding="ascii").splitlines():
            key, separator, raw = line.partition(":")
            if not separator or key not in {"MemAvailable", "MemTotal", "SwapFree", "SwapTotal"}:
                continue
            fields = raw.split()
            if fields and fields[0].isdigit():
                values[key] = int(fields[0]) * 1024
    except (OSError, UnicodeError, ValueError):
        return {
            "available_bytes": 0,
            "total_bytes": 0,
            "swap_available_bytes": 0,
            "swap_total_bytes": 0,
        }
    return {
        "available_bytes": values.get("MemAvailable", 0),
        "total_bytes": values.get("MemTotal", 0),
        "swap_available_bytes": values.get("SwapFree", 0),
        "swap_total_bytes": values.get("SwapTotal", 0),
    }


def _read_cgroup_integer(path: Path) -> int | None:
    try:
        raw = path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return None
    if raw == "max":
        return None
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if value >= 0 else None


def _read_cgroup_events(path: Path) -> dict[str, int]:
    events: dict[str, int] = {}
    try:
        for line in path.read_text(encoding="ascii").splitlines():
            fields = line.split()
            if len(fields) == 2:
                try:
                    value = int(fields[1])
                except ValueError:
                    continue
                if value >= 0:
                    events[fields[0]] = value
    except (OSError, UnicodeError):
        pass
    return events


def _read_memory_psi(path: Path) -> dict[str, float | int]:
    result: dict[str, float | int] = {}
    try:
        lines = path.read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError):
        return result
    some = next((line for line in lines if line.startswith("some ")), "")
    for field in some.split()[1:]:
        key, separator, value = field.partition("=")
        if not separator:
            continue
        try:
            result[key] = int(value) if key == "total" else float(value)
        except ValueError:
            continue
    return result


def read_cgroup_snapshot(
    proc_cgroup_path: str | Path = "/proc/self/cgroup",
    cgroup_root: str | Path = "/sys/fs/cgroup",
) -> dict[str, Any]:
    """Read the current process's cgroup-v2 memory limits and pressure.

    The result describes this process's cgroup. Callers must not apply it to a
    different systemd service unless they have established that both share it.
    """
    root = Path(cgroup_root)
    try:
        root_resolved = root.resolve(strict=True)
        membership = Path(proc_cgroup_path).read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError):
        return {"available": False, "version": 2}

    relative = None
    for line in membership:
        hierarchy, separator, path = line.partition("::")
        if separator and hierarchy == "0":
            relative = PurePosixPath(path.lstrip("/"))
            break
    if relative is None or any(part in {"", ".", ".."} for part in relative.parts):
        return {"available": False, "version": 2}

    candidate = root_resolved.joinpath(*relative.parts)
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root_resolved)
    except (OSError, ValueError):
        return {"available": False, "version": 2}

    current = _read_cgroup_integer(resolved / "memory.current")
    high = _read_cgroup_integer(resolved / "memory.high")
    maximum = _read_cgroup_integer(resolved / "memory.max")
    return {
        "available": current is not None or high is not None or maximum is not None,
        "version": 2,
        "path": str(relative),
        "current_bytes": current,
        "high_bytes": high,
        "max_bytes": maximum,
        "events": _read_cgroup_events(resolved / "memory.events"),
        "pressure": _read_memory_psi(resolved / "memory.pressure"),
    }


def estimate_kv_bytes_per_token(
    metadata: dict[str, Any],
    *,
    cache_precision: str = "f16",
    layer_count_override: int | None = None,
    head_dimension_override: int | None = None,
    overhead_ratio: float = 1.15,
    fallback_bytes_per_token: int = FALLBACK_KV_BYTES_PER_TOKEN,
) -> dict[str, Any]:
    """Estimate K+V bytes/token from validated architecture metadata.

    Quantized cache element sizes include approximate block-scale overhead.
    Hybrid/recurrent architectures should supply the attention-layer override
    and account for fixed recurrent state separately.
    """
    if not isinstance(metadata, dict):
        raise ValueError("amcs_invalid_model_metadata")
    if not isinstance(overhead_ratio, (int, float)) or isinstance(overhead_ratio, bool) or not 1.0 <= overhead_ratio <= 2.0:
        raise ValueError("amcs_invalid_kv_overhead")
    fallback = _non_negative_integer(fallback_bytes_per_token, "fallback_kv_bytes_per_token")
    precision = str(cache_precision or "f16").strip().lower()
    bytes_per_element = _CACHE_BYTES_PER_ELEMENT.get(precision)
    if bytes_per_element is None:
        raise ValueError("amcs_unsupported_kv_precision")

    layers = layer_count_override if layer_count_override is not None else metadata.get("block_count")
    kv_heads = metadata.get("attention_head_count_kv")
    query_heads = metadata.get("attention_head_count")
    embedding = metadata.get("embedding_length")
    values = (layers, kv_heads, query_heads, embedding)
    if any(isinstance(value, bool) or not isinstance(value, int) or value <= 0 for value in values):
        return {
            "bytes_per_token": fallback,
            "precision": precision,
            "confidence": "conservative_fallback",
            "overhead_ratio": float(overhead_ratio),
        }
    if embedding % query_heads:
        return {
            "bytes_per_token": fallback,
            "precision": precision,
            "confidence": "conservative_fallback",
            "overhead_ratio": float(overhead_ratio),
        }
    head_dimension = head_dimension_override or (embedding // query_heads)
    if isinstance(head_dimension, bool) or not isinstance(head_dimension, int) or head_dimension <= 0:
        raise ValueError("amcs_invalid_head_dimension")
    raw = 2.0 * layers * kv_heads * head_dimension * bytes_per_element
    return {
        "bytes_per_token": max(1, math.ceil(raw * float(overhead_ratio))),
        "precision": precision,
        "confidence": "architecture_metadata",
        "overhead_ratio": float(overhead_ratio),
    }


def estimate_architecture_kv_bytes_per_token(
    architecture_profile: dict[str, Any],
    metadata: dict[str, Any],
    *,
    cache_precision: str = "f16",
    overhead_ratio: float = 1.25,
    fallback_bytes_per_token: int = FALLBACK_KV_BYTES_PER_TOKEN,
) -> dict[str, Any]:
    """Estimate attention KV using architecture topology, not total layer count.

    Hybrid recurrent state is context-independent and remains backend-managed
    until the runtime exposes a trustworthy fixed-state allocation metric.
    """
    if not isinstance(architecture_profile, dict) or not isinstance(metadata, dict):
        raise ValueError("amcs_invalid_architecture_profile")
    dimensions = architecture_profile.get("dimensions")
    dimensions = dimensions if isinstance(dimensions, dict) else {}
    memory_profile = architecture_profile.get("memory_profile")
    memory_profile = memory_profile if isinstance(memory_profile, dict) else {}
    family = str(architecture_profile.get("architecture_family") or "unknown")
    strategy = str(memory_profile.get("kv_strategy") or "unknown_backend_managed")
    block_count = dimensions.get("block_count") or metadata.get("block_count")
    full_attention_layers = dimensions.get("full_attention_layers")
    kv_heads = dimensions.get("kv_heads") or metadata.get("attention_head_count_kv")
    query_heads = dimensions.get("attention_heads") or metadata.get("attention_head_count")
    head_dimension = dimensions.get("attention_head_dimension") or metadata.get("attention_head_dimension")
    hybrid = family in {
        "hybrid_linear_attention", "hybrid_linear_attention_moe",
        "hybrid_mamba_transformer", "hybrid_mamba_moe",
    }

    if hybrid:
        layers = full_attention_layers
        if not isinstance(layers, int) or isinstance(layers, bool) or layers < 1:
            return {
                "bytes_per_token": fallback_bytes_per_token,
                "precision": str(cache_precision or "f16").lower(),
                "confidence": "conservative_fallback",
                "architecture_family": family,
                "kv_strategy": strategy,
                "attention_layers": None,
                "total_layers": block_count,
                "head_dimension": None,
                "recurrent_state": "backend_managed_not_included",
                "reason": "hybrid_attention_layer_map_unavailable",
            }
        if not isinstance(head_dimension, int) or isinstance(head_dimension, bool) or head_dimension < 1:
            return {
                "bytes_per_token": fallback_bytes_per_token,
                "precision": str(cache_precision or "f16").lower(),
                "confidence": "conservative_fallback",
                "architecture_family": family,
                "kv_strategy": strategy,
                "attention_layers": layers,
                "total_layers": block_count,
                "head_dimension": None,
                "recurrent_state": "backend_managed_not_included",
                "reason": "hybrid_attention_head_dimension_unavailable",
            }
    else:
        layers = block_count

    if not isinstance(layers, int) or isinstance(layers, bool) or layers < 1:
        layers = None
    if not isinstance(head_dimension, int) or isinstance(head_dimension, bool) or head_dimension < 1:
        if not hybrid and isinstance(query_heads, int) and query_heads > 0:
            embedding = metadata.get("embedding_length")
            if isinstance(embedding, int) and not isinstance(embedding, bool) and embedding > 0 and embedding % query_heads == 0:
                head_dimension = embedding // query_heads
            else:
                head_dimension = None
        else:
            head_dimension = None

    estimator_metadata = {
        "block_count": layers,
        "attention_head_count_kv": kv_heads,
        "attention_head_count": query_heads,
        "embedding_length": (
            head_dimension * query_heads
            if isinstance(head_dimension, int) and isinstance(query_heads, int)
            else metadata.get("embedding_length")
        ),
    }
    estimate = estimate_kv_bytes_per_token(
        estimator_metadata,
        cache_precision=cache_precision,
        layer_count_override=layers,
        head_dimension_override=head_dimension,
        overhead_ratio=overhead_ratio,
        fallback_bytes_per_token=fallback_bytes_per_token,
    )
    return {
        **estimate,
        "architecture_family": family,
        "kv_strategy": strategy,
        "attention_layers": layers,
        "total_layers": block_count,
        "head_dimension": head_dimension,
        "recurrent_state": "backend_managed_not_included" if hybrid else "not_applicable",
        "reason": (
            "full_attention_layers_only_recurrent_state_backend_managed"
            if hybrid and estimate.get("confidence") == "architecture_metadata"
            else estimate.get("confidence")
        ),
    }


def calculate_kv_budget(
    *,
    memory_available_bytes: int,
    reserve_bytes: int = DEFAULT_SYSTEM_RESERVE_BYTES,
    non_kv_working_set_bytes: int = 0,
    target_share: float = TARGET_KV_RAM_SHARE,
    runtime_memory_max_bytes: int | None = None,
    runtime_memory_current_bytes: int = 0,
    cgroup_memory_max_bytes: int | None = None,
    cgroup_memory_current_bytes: int = 0,
) -> dict[str, int | float]:
    """Calculate the safe KV ceiling from host headroom and known cgroup limits."""
    available = _non_negative_integer(memory_available_bytes, "memory_available")
    reserve = _non_negative_integer(reserve_bytes, "reserve")
    non_kv = _non_negative_integer(non_kv_working_set_bytes, "non_kv_working_set")
    runtime_current = _non_negative_integer(runtime_memory_current_bytes, "runtime_memory_current")
    cgroup_current = _non_negative_integer(cgroup_memory_current_bytes, "cgroup_memory_current")
    if isinstance(target_share, bool) or not isinstance(target_share, (int, float)) or not 0.0 < target_share <= 1.0:
        raise ValueError("amcs_invalid_target_share")

    target = int(available * float(target_share))
    host_headroom = max(0, available - reserve - non_kv)
    limits = [target, host_headroom]
    if runtime_memory_max_bytes is not None:
        runtime_max = _non_negative_integer(runtime_memory_max_bytes, "runtime_memory_max")
        limits.append(max(0, runtime_max - runtime_current - non_kv))
    if cgroup_memory_max_bytes is not None:
        cgroup_max = _non_negative_integer(cgroup_memory_max_bytes, "cgroup_memory_max")
        limits.append(max(0, cgroup_max - cgroup_current - non_kv))

    safe = min(limits)
    safe = (safe // BUDGET_ALIGNMENT_BYTES) * BUDGET_ALIGNMENT_BYTES
    return {
        "target_share": float(target_share),
        "target_bytes": target,
        "host_headroom_bytes": host_headroom,
        "safe_budget_bytes": safe,
    }


def context_candidates(
    max_context_tokens: int,
    *,
    minimum_context_tokens: int = 512,
    tiers: Iterable[int] = DEFAULT_CONTEXT_TIERS,
) -> list[int]:
    """Return supported context tiers from largest to smallest under all caps."""
    maximum = _non_negative_integer(max_context_tokens, "max_context")
    minimum = _non_negative_integer(minimum_context_tokens, "minimum_context")
    if minimum < 1 or maximum < minimum:
        return []
    candidates = set()
    for value in tiers:
        candidate = _non_negative_integer(value, "context_tier")
        if minimum <= candidate <= maximum:
            candidates.add(candidate)
    return sorted(candidates, reverse=True)


def plan_context(
    *,
    memory_available_bytes: int,
    kv_bytes_per_token: int,
    native_context_tokens: int,
    backend_max_context_tokens: int,
    application_max_context_tokens: int = 16384,
    minimum_context_tokens: int = 2048,
    context_tiers: Iterable[int] = DEFAULT_CONTEXT_TIERS,
    reserve_bytes: int = DEFAULT_SYSTEM_RESERVE_BYTES,
    non_kv_working_set_bytes: int = 0,
    fixed_kv_bytes: int = 0,
    target_share: float = TARGET_KV_RAM_SHARE,
    runtime_memory_max_bytes: int | None = None,
    runtime_memory_current_bytes: int = 0,
    cgroup_memory_max_bytes: int | None = None,
    cgroup_memory_current_bytes: int = 0,
) -> dict[str, Any]:
    """Select the largest context tier that fits the shared safe KV budget."""
    for name, value in (
        ("kv_bytes_per_token", kv_bytes_per_token),
        ("native_context", native_context_tokens),
        ("backend_max_context", backend_max_context_tokens),
        ("application_max_context", application_max_context_tokens),
        ("fixed_kv", fixed_kv_bytes),
    ):
        _non_negative_integer(value, name)
    if kv_bytes_per_token < 1 or native_context_tokens < 1 or backend_max_context_tokens < 1 or application_max_context_tokens < 1:
        raise ValueError("amcs_invalid_context_capacity")

    budget = calculate_kv_budget(
        memory_available_bytes=memory_available_bytes,
        reserve_bytes=reserve_bytes,
        non_kv_working_set_bytes=non_kv_working_set_bytes,
        target_share=target_share,
        runtime_memory_max_bytes=runtime_memory_max_bytes,
        runtime_memory_current_bytes=runtime_memory_current_bytes,
        cgroup_memory_max_bytes=cgroup_memory_max_bytes,
        cgroup_memory_current_bytes=cgroup_memory_current_bytes,
    )
    ceiling = min(native_context_tokens, backend_max_context_tokens, application_max_context_tokens)
    capacity = max(0, (int(budget["safe_budget_bytes"]) - fixed_kv_bytes) // kv_bytes_per_token)
    maximum = min(ceiling, capacity)
    candidates = context_candidates(
        maximum,
        minimum_context_tokens=minimum_context_tokens,
        tiers=context_tiers,
    )
    selected = candidates[0] if candidates else 0
    return {
        "status": "approved" if selected else "blocked",
        "selected_context_tokens": selected,
        "context_capacity_tokens": capacity,
        "context_ceiling_tokens": ceiling,
        "kv_bytes_per_token": kv_bytes_per_token,
        "fixed_kv_bytes": fixed_kv_bytes,
        "kv_target_share": budget["target_share"],
        "kv_target_bytes": budget["target_bytes"],
        "kv_safe_budget_bytes": budget["safe_budget_bytes"],
        "host_headroom_bytes": budget["host_headroom_bytes"],
        "estimated_kv_bytes": fixed_kv_bytes + selected * kv_bytes_per_token if selected else 0,
        "memory_available_bytes": memory_available_bytes,
        "reserve_bytes": reserve_bytes,
        "non_kv_working_set_bytes": non_kv_working_set_bytes,
        "runtime_memory_max_bytes": runtime_memory_max_bytes,
        "runtime_memory_current_bytes": runtime_memory_current_bytes,
        "cgroup_memory_max_bytes": cgroup_memory_max_bytes,
        "cgroup_memory_current_bytes": cgroup_memory_current_bytes,
        "estimate_only": True,
        "reason": "largest_supported_context_within_safe_kv_budget" if selected else "kv_budget_below_minimum_context",
    }


def plan_context_from_snapshot(
    *,
    memory_snapshot: dict[str, Any],
    cgroup_snapshot: dict[str, Any] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Convenience wrapper that applies a cgroup ceiling only when supplied."""
    if not isinstance(memory_snapshot, dict):
        raise ValueError("amcs_invalid_memory_snapshot")
    available = _non_negative_integer(memory_snapshot.get("available_bytes"), "memory_available")
    cgroup = cgroup_snapshot if isinstance(cgroup_snapshot, dict) else {}
    cgroup_max = cgroup.get("max_bytes") if cgroup.get("available") is True else None
    cgroup_current = cgroup.get("current_bytes") or 0
    plan = plan_context(
        memory_available_bytes=available,
        cgroup_memory_max_bytes=cgroup_max,
        cgroup_memory_current_bytes=cgroup_current,
        **kwargs,
    )
    if cgroup:
        high = cgroup.get("high_bytes")
        current = cgroup.get("current_bytes")
        pressure = cgroup.get("pressure") if isinstance(cgroup.get("pressure"), dict) else {}
        events = cgroup.get("events") if isinstance(cgroup.get("events"), dict) else {}
        plan["cgroup_observation"] = {
            "current_bytes": current,
            "high_bytes": high,
            "max_bytes": cgroup_max,
            "memory_high_reached": bool(
                isinstance(high, int) and isinstance(current, int) and current >= high
            ),
            "high_events": int(events.get("high") or 0),
            "oom_events": int(events.get("oom") or 0),
            "oom_kill_events": int(events.get("oom_kill") or 0),
            "psi_some_avg10": pressure.get("avg10"),
        }
    else:
        plan["cgroup_observation"] = {"available": False}
    return plan


EMBEDDING_INDEXER_OVERHEAD_BYTES = 128 * 1024 * 1024
EMBEDDING_MINIMUM_HEADROOM_BYTES = 256 * 1024 * 1024
EMBEDDING_CGROUP_OVERHEAD_BYTES = 96 * 1024 * 1024


def plan_embedding_admission(
    *,
    model_size_bytes: int,
    source_size_bytes: int,
    memory_snapshot: dict[str, int] | None = None,
    cgroup_snapshot: dict[str, Any] | None = None,
    reserve_bytes: int = DEFAULT_SYSTEM_RESERVE_BYTES,
    minimum_headroom_bytes: int = EMBEDDING_MINIMUM_HEADROOM_BYTES,
    indexer_overhead_bytes: int = EMBEDDING_INDEXER_OVERHEAD_BYTES,
    cgroup_overhead_bytes: int = EMBEDDING_CGROUP_OVERHEAD_BYTES,
) -> dict[str, Any]:
    """Fail-closed admission for local embedding work using the shared RAM policy.

    Model size is treated as a conservative host-RAM reservation even when Ollama
    may place some weights in VRAM. VRAM is deliberately not added to RAM; this
    controller does not yet provide an independent GPU admission estimate.
    """
    model_size = _non_negative_integer(model_size_bytes, "embedding_model_size")
    source_size = _non_negative_integer(source_size_bytes, "embedding_source_size")
    reserve = _non_negative_integer(reserve_bytes, "embedding_reserve")
    minimum_headroom = _non_negative_integer(minimum_headroom_bytes, "embedding_minimum_headroom")
    indexer_overhead = _non_negative_integer(indexer_overhead_bytes, "embedding_indexer_overhead")
    cgroup_overhead = _non_negative_integer(cgroup_overhead_bytes, "embedding_cgroup_overhead")
    memory = memory_snapshot if isinstance(memory_snapshot, dict) else read_memory_snapshot()
    available = _non_negative_integer(memory.get("available_bytes", 0), "memory_available")
    total = _non_negative_integer(memory.get("total_bytes", 0), "memory_total")
    cgroup = cgroup_snapshot if isinstance(cgroup_snapshot, dict) else read_cgroup_snapshot()

    # The lexical/semantic indexes stream the source; cap the temporary source
    # allowance rather than reserving the entire uploaded file in RAM.
    source_working_set = min(source_size, 256 * 1024 * 1024)
    agent_cgroup_working_set = indexer_overhead + source_working_set + cgroup_overhead
    estimated_working_set = model_size + indexer_overhead + source_working_set
    budget = calculate_kv_budget(
        memory_available_bytes=available,
        reserve_bytes=reserve,
        non_kv_working_set_bytes=estimated_working_set,
    )
    reasons: list[str] = []
    if available <= 0 or total <= 0:
        reasons.append("host_memory_snapshot_unavailable")
    if int(budget["safe_budget_bytes"]) < minimum_headroom:
        reasons.append("host_memory_headroom_insufficient")

    cgroup_available = cgroup.get("available") is True
    cgroup_current = cgroup.get("current_bytes")
    cgroup_max = cgroup.get("max_bytes")
    cgroup_high = cgroup.get("high_bytes")
    cgroup_remaining = None
    if cgroup_available and isinstance(cgroup_current, int) and isinstance(cgroup_max, int):
        cgroup_remaining = max(0, cgroup_max - cgroup_current)
        if cgroup_remaining < agent_cgroup_working_set:
            reasons.append("agent_cgroup_headroom_insufficient")
    memory_high_reached = (
        isinstance(cgroup_current, int)
        and isinstance(cgroup_high, int)
        and cgroup_current >= cgroup_high
    )
    if memory_high_reached:
        reasons.append("agent_cgroup_memory_high_reached")
    pressure = cgroup.get("pressure") if isinstance(cgroup.get("pressure"), dict) else {}
    psi_some_avg10 = pressure.get("avg10")
    if isinstance(psi_some_avg10, (int, float)) and psi_some_avg10 >= 10.0:
        reasons.append("agent_cgroup_memory_pressure_high")

    return {
        "status": "approved" if not reasons else "blocked",
        "admitted": not reasons,
        "reason": reasons[0] if reasons else "shared_memory_policy_approved_embedding",
        "reasons": reasons,
        "model_size_bytes": model_size,
        "source_size_bytes": source_size,
        "estimated_working_set_bytes": estimated_working_set,
        "agent_cgroup_working_set_bytes": agent_cgroup_working_set,
        "memory_available_bytes": available,
        "memory_total_bytes": total,
        "reserve_bytes": reserve,
        "minimum_headroom_bytes": minimum_headroom,
        "safe_budget_bytes": int(budget["safe_budget_bytes"]),
        "target_share": float(budget["target_share"]),
        "cgroup_available": cgroup_available,
        "cgroup_remaining_bytes": cgroup_remaining,
        "memory_high_reached": memory_high_reached,
        "psi_some_avg10": psi_some_avg10,
        "gpu_memory_status": "not_estimated_by_amcs",
        "estimate_only": True,
    }
