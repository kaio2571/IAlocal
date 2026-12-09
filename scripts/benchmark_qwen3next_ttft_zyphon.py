#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""One-shot, non-invasive Qwen3-Coder-Next runtime performance probe.

Does not restart llama-server, rebuild the executor, warm the model files, or
persist prompt/response text. Sends one short local streaming request and
correlates client-observed latency with process, cgroup and host counters.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

UNIT = "ialocal-llama-cpp.service"
BASE_URL = "http://127.0.0.1:8085"
PROMPT = "Responda somente: OK."
MAX_SSE_LINE = 1_000_000


def systemd_property(name: str) -> str:
    result = subprocess.run(
        ["systemctl", "--user", "show", UNIT, f"--property={name}", "--value"],
        capture_output=True, text=True, timeout=10, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"systemd_property_failed:{name}:{result.stderr.strip()[:160]}")
    return result.stdout.strip()


def read_process_stat_from_text(raw: str) -> dict[str, Any]:
    close = raw.rfind(")")
    if close < 0:
        raise RuntimeError("invalid_proc_stat")
    fields = raw[close + 2:].split()
    if len(fields) < 13:
        raise RuntimeError("short_proc_stat")
    return {
        "state": fields[0],
        "minflt": int(fields[7]),
        "majflt": int(fields[9]),
        "cpu_ticks": int(fields[11]) + int(fields[12]),
    }


def read_process_stat(pid: int) -> dict[str, Any]:
    raw = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
    return read_process_stat_from_text(raw)


def read_key_values(path: Path) -> dict[str, int]:
    values: dict[str, int] = {}
    try:
        for line in path.read_text(encoding="ascii").splitlines():
            parts = line.split()
            if len(parts) >= 2:
                try:
                    values[parts[0].rstrip(":")] = int(parts[1])
                except ValueError:
                    continue
    except OSError:
        pass
    return values


def read_io_pressure() -> dict[str, dict[str, float | int]]:
    result: dict[str, dict[str, float | int]] = {}
    try:
        lines = Path("/proc/pressure/io").read_text(encoding="ascii").splitlines()
    except OSError:
        return result
    for line in lines:
        parts = line.split()
        if not parts:
            continue
        record: dict[str, float | int] = {}
        for item in parts[1:]:
            if "=" not in item:
                continue
            key, value = item.split("=", 1)
            try:
                record[key] = int(value) if key == "total" else float(value)
            except ValueError:
                continue
        result[parts[0]] = record
    return result


def read_process_io(pid: int) -> dict[str, int]:
    return read_key_values(Path(f"/proc/{pid}/io"))


def read_scalar(path: Path) -> int | None:
    try:
        value = path.read_text(encoding="ascii").strip()
        return int(value) if value.isdigit() else None
    except OSError:
        return None


def read_cgroup(control_group: str) -> tuple[dict[str, int], dict[str, int]]:
    if not control_group.startswith("/") or ".." in Path(control_group).parts:
        raise RuntimeError("unsafe_cgroup_path")
    root = Path("/sys/fs/cgroup") / control_group.lstrip("/")
    current = read_scalar(root / "memory.current")
    memory = {"memory_current": current} if current is not None else {}
    for name in ("memory.high", "memory.max", "memory.swap.current", "memory.swap.max"):
        try:
            value = (root / name).read_text(encoding="ascii").strip()
            if value.isdigit():
                memory[name.replace(".", "_")] = int(value)
        except OSError:
            pass
    return memory, read_key_values(root / "memory.events")


def read_host_memory() -> dict[str, int]:
    values = read_key_values(Path("/proc/meminfo"))
    return {
        "mem_available_kib": values.get("MemAvailable", 0),
        "swap_free_kib": values.get("SwapFree", 0),
    }


def snapshot(pid: int, control_group: str) -> dict[str, Any]:
    cg_memory, cg_events = read_cgroup(control_group)
    return {
        "process_stat": read_process_stat(pid),
        "process_io": read_process_io(pid),
        "cgroup_memory": cg_memory,
        "cgroup_events": cg_events,
        "cgroup_stat": read_key_values(
            Path("/sys/fs/cgroup") / control_group.lstrip("/") / "memory.stat"
        ),
        "host_memory": read_host_memory(),
        "io_pressure": read_io_pressure(),
    }


def delta(after: dict[str, int], before: dict[str, int], key: str) -> int | None:
    if key not in after or key not in before:
        return None
    return after[key] - before[key]


def parse_sse_line(raw: bytes) -> dict[str, Any] | None:
    line = raw.decode("utf-8", errors="strict").strip()
    if not line.startswith("data:"):
        return None
    payload = line[5:].strip()
    if not payload:
        return None
    if payload == "[DONE]":
        return {"_done": True}
    event = json.loads(payload)
    return event if isinstance(event, dict) else None


def content_piece(event: dict[str, Any]) -> str:
    choices = event.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    choice = choices[0] if isinstance(choices[0], dict) else {}
    delta = choice.get("delta") or {}
    piece = delta.get("content", "") if isinstance(delta, dict) else ""
    if isinstance(piece, list):
        return "".join(
            str(part.get("text") or "")
            for part in piece if isinstance(part, dict)
        )
    return piece if isinstance(piece, str) else ""


def extract_profile(cmdline: str) -> dict[str, str | bool]:
    tokens = cmdline.split()
    flags = {
        "--ctx-size", "--n-gpu-layers", "--moe-cache-mib",
        "--moe-cache-cpu-share", "--batch-size", "--ubatch-size",
        "--load-mode", "--lazy-mode",
    }
    values: dict[str, str | bool] = {}
    for index, token in enumerate(tokens):
        if token == "--cpu-moe":
            values["cpu_moe"] = True
        elif token in flags and index + 1 < len(tokens):
            values[token.lstrip("-").replace("-", "_")] = tokens[index + 1]
    return values


def run_probe(max_tokens: int, timeout: int) -> dict[str, Any]:
    if systemd_property("ActiveState") != "active":
        raise RuntimeError("llama_cpp_service_not_active")
    pid_text = systemd_property("MainPID")
    if not re.fullmatch(r"[1-9][0-9]*", pid_text):
        raise RuntimeError("llama_cpp_pid_invalid")
    pid = int(pid_text)
    invocation_id = systemd_property("InvocationID")
    control_group = systemd_property("ControlGroup")
    cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
    if "Qwen3-Coder-Next" not in cmdline:
        raise RuntimeError("active_model_is_not_qwen3_coder_next")

    with urllib.request.urlopen(BASE_URL + "/health", timeout=5) as response:
        health = json.loads(response.read(4096).decode("utf-8"))
    if health.get("status") != "ok":
        raise RuntimeError("llama_cpp_health_not_ok")

    before = snapshot(pid, control_group)
    request_started_ns = time.perf_counter_ns()
    payload = {
        "model": "local",
        "messages": [{"role": "user", "content": PROMPT}],
        "temperature": 0.0,
        "top_p": 1.0,
        "max_tokens": max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    request = urllib.request.Request(
        BASE_URL + "/v1/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
        method="POST",
    )

    headers_ns = 0
    first_fragment_ns = 0
    done_ns = 0
    fragment_count = 0
    usage: dict[str, Any] = {}
    with urllib.request.urlopen(request, timeout=timeout) as response:
        headers_ns = time.perf_counter_ns()
        while True:
            if (time.perf_counter_ns() - request_started_ns) > timeout * 1_000_000_000:
                raise TimeoutError("probe_total_timeout")
            raw = response.readline(MAX_SSE_LINE + 1)
            if not raw:
                break
            if len(raw) > MAX_SSE_LINE:
                raise RuntimeError("sse_line_too_large")
            event = parse_sse_line(raw)
            if event is None:
                continue
            if event.get("_done") is True:
                done_ns = time.perf_counter_ns()
                break
            event_usage = event.get("usage")
            if isinstance(event_usage, dict):
                usage = event_usage
            piece = content_piece(event)
            if piece:
                fragment_count += 1
                if first_fragment_ns == 0:
                    first_fragment_ns = time.perf_counter_ns()

    if first_fragment_ns == 0:
        raise RuntimeError("probe_received_no_content_fragment")
    if done_ns == 0:
        raise RuntimeError("probe_stream_ended_without_done")

    after = snapshot(pid, control_group)
    final_pid = systemd_property("MainPID")
    final_invocation = systemd_property("InvocationID")
    if final_pid != pid_text or final_invocation != invocation_id:
        raise RuntimeError("llama_cpp_invocation_changed_during_probe")

    first_fragment_ms = (first_fragment_ns - request_started_ns) / 1_000_000
    headers_ms = (headers_ns - request_started_ns) / 1_000_000
    generation_ms = (done_ns - first_fragment_ns) / 1_000_000
    request_ms = (done_ns - request_started_ns) / 1_000_000
    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    output_tps = (
        completion_tokens / (generation_ms / 1000.0)
        if completion_tokens > 0 and generation_ms > 0 else None
    )

    before_io, after_io = before["process_io"], after["process_io"]
    before_stat, after_stat = before["process_stat"], after["process_stat"]
    before_cg, after_cg = before["cgroup_stat"], after["cgroup_stat"]
    before_events, after_events = before["cgroup_events"], after["cgroup_events"]
    before_psi, after_psi = before["io_pressure"], after["io_pressure"]

    def pressure_delta(kind: str) -> int | None:
        b = before_psi.get(kind, {}).get("total")
        a = after_psi.get(kind, {}).get("total")
        return int(a) - int(b) if a is not None and b is not None else None

    return {
        "schema_version": 1,
        "timestamp": dt.datetime.now().astimezone().isoformat(),
        "model": "Qwen3-Coder-Next F16",
        "pid": pid,
        "invocation_id": invocation_id,
        "profile": extract_profile(cmdline),
        "probe": {
            "max_tokens": max_tokens,
            "prompt_label": "fixed_short_probe",
            "prompt_text_saved": False,
            "response_text_saved": False,
            "content_fragments": fragment_count,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
        },
        "latency": {
            "time_to_headers_ms": round(headers_ms, 1),
            "first_fragment_ms": round(first_fragment_ms, 1),
            "generation_duration_ms": round(generation_ms, 1),
            "request_duration_ms": round(request_ms, 1),
            "observed_output_tokens_per_second": round(output_tps, 3) if output_tps is not None else None,
        },
        "resource_delta": {
            "process_read_bytes": delta(after_io, before_io, "read_bytes"),
            "process_write_bytes": delta(after_io, before_io, "write_bytes"),
            "process_minor_faults": delta(after_stat, before_stat, "minflt"),
            "process_major_faults": delta(after_stat, before_stat, "majflt"),
            "process_cpu_ticks": delta(after_stat, before_stat, "cpu_ticks"),
            "cgroup_pgmajfault": delta(after_cg, before_cg, "pgmajfault"),
            "cgroup_pgscan": delta(after_cg, before_cg, "pgscan"),
            "cgroup_pgsteal": delta(after_cg, before_cg, "pgsteal"),
            "cgroup_workingset_refault_file": delta(after_cg, before_cg, "workingset_refault_file"),
            "cgroup_memory_high_events": delta(after_events, before_events, "high"),
            "io_psi_some_total_us": pressure_delta("some"),
            "io_psi_full_total_us": pressure_delta("full"),
        },
        "memory": {
            "available_before_kib": before["host_memory"]["mem_available_kib"],
            "available_after_kib": after["host_memory"]["mem_available_kib"],
            "swap_free_before_kib": before["host_memory"]["swap_free_kib"],
            "swap_free_after_kib": after["host_memory"]["swap_free_kib"],
            "cgroup_current_before_bytes": before["cgroup_memory"].get("memory_current"),
            "cgroup_current_after_bytes": after["cgroup_memory"].get("memory_current"),
            "cgroup_high_bytes": after["cgroup_memory"].get("memory_high"),
            "cgroup_max_bytes": after["cgroup_memory"].get("memory_max"),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="One short, non-invasive Qwen3-Coder-Next TTFT and I/O probe."
    )
    parser.add_argument("--max-tokens", type=int, default=4, help="output cap, 1..16 (default: 4)")
    parser.add_argument("--timeout", type=int, default=1800, help="total timeout in seconds, 60..3600 (default: 1800)")
    parser.add_argument(
        "--i-confirm-chat-idle", action="store_true",
        help="confirma que nenhum outro chat está usando o runtime llama.cpp",
    )
    args = parser.parse_args()
    if not 1 <= args.max_tokens <= 16:
        parser.error("--max-tokens precisa estar entre 1 e 16")
    if not 60 <= args.timeout <= 3600:
        parser.error("--timeout precisa estar entre 60 e 3600 segundos")
    if not args.i_confirm_chat_idle:
        parser.error("confirme que o Chat está ocioso com --i-confirm-chat-idle")

    try:
        print(
            f"Executando uma única requisição local limitada a {args.max_tokens} tokens; "
            "o operador confirmou que não há outro chat ativo; nenhum restart/rebuild será realizado.",
            flush=True,
        )
        report = run_probe(args.max_tokens, args.timeout)
        downloads = Path.home() / "Downloads"
        downloads.mkdir(mode=0o700, parents=True, exist_ok=True)
        stamp = dt.datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")
        output = downloads / f"qwen3next-ttft-probe-{stamp}.json"
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.chmod(output, 0o600)
        latency = report["latency"]
        resource = report["resource_delta"]
        print("===== QWEN3-CODER-NEXT PERFORMANCE PROBE =====")
        print(f"TTFT observado: {latency['first_fragment_ms']:.1f} ms")
        print(f"Geração: {latency['generation_duration_ms']:.1f} ms")
        print(f"Saída observada: {latency['observed_output_tokens_per_second']} tok/s")
        print(f"Tokens: prompt={report['probe']['prompt_tokens']} output={report['probe']['completion_tokens']}")
        print(f"Leitura física contabilizada no processo: {resource['process_read_bytes']} bytes")
        print(f"Major faults: {resource['process_major_faults']}")
        print(f"Refaults de page cache: {resource['cgroup_workingset_refault_file']}")
        print(f"I/O PSI some: {resource['io_psi_some_total_us']} µs")
        print(f"Relatório: {output}")
        return 0
    except Exception as exc:
        print(f"PROBE NÃO CONCLUÍDO: {str(exc)[:240]}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
