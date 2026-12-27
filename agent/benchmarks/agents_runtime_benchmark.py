#!/usr/bin/env python3
"""10k-step stress benchmark for system-managed roles in shared agent orchestration.

This exercises the internal specialist execution helper, private filesystem
boundaries, approved hardware/model tools, protocol repair and run history.
It does not expose or benchmark standalone agents or private per-agent memory.
The model callback is deterministic and fake: it measures runtime substrate,
not semantic quality or Ollama/GPU inference.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

AGENT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT_DIR))

import agents_runtime


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * percentile))))
    return ordered[index]


def run_benchmark(steps: int = 10_000, checkpoint_size: int = 100) -> dict[str, Any]:
    if steps < 1 or checkpoint_size < 1 or steps % checkpoint_size:
        raise ValueError("steps must be positive and divisible by checkpoint_size")

    started = time.perf_counter()
    all_latencies_ms: list[float] = []
    checkpoint_reports: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    expected_runs: dict[str, int] = {}
    faults_injected = 0
    faults_recovered = 0
    active_step = 0
    injected_steps: set[int] = set()

    with tempfile.TemporaryDirectory(prefix="ialocal-agent-benchmark-") as temporary:
        workspace = agents_runtime.AgentWorkspace(Path(temporary) / "AI")
        workspace.install_predefined_agents()
        migration = workspace.migrate_to_team_only()
        profiles = workspace.list_agents()["agents"]
        expected_profile_count = len(agents_runtime.PREDEFINED_AGENT_PRESETS)
        if len(profiles) != expected_profile_count or migration["agents_count"] != expected_profile_count:
            raise RuntimeError("benchmark_requires_all_predefined_system_roles")
        profile_by_id = {item["preset_id"]: item for item in profiles}
        if set(profile_by_id) != set(agents_runtime.PREDEFINED_AGENT_PRESET_IDS):
            raise RuntimeError("predefined_agent_registry_incomplete")
        expected_runs = {item["id"]: 0 for item in profiles}

        def final_response() -> dict[str, Any]:
            return {
                "content": json.dumps({
                    "action": "final",
                    "content": "Benchmark step concluído e persistido.",
                }, ensure_ascii=False),
                "metrics": {"prompt_eval_count": 24, "eval_count": 12},
            }

        def fake_generate(model: str, messages: list[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
            nonlocal faults_injected, faults_recovered
            latest = messages[-1]["content"]

            if latest.startswith(("CORREÇÃO DO PROTOCOLO:", "CORREÇÃO OBRIGATÓRIA DO PROTOCOLO:")):
                faults_recovered += 1
                return final_response()

            if latest.startswith("RESULTADO DA FERRAMENTA "):
                return final_response()

            match = re.match(r"^benchmark-step=(\d+) agent=([a-z0-9-]+)", latest)
            if not match:
                raise AssertionError("benchmark_task_marker_missing")
            step = int(match.group(1))
            preset_id = match.group(2)

            # One malformed first response per 100-step block. The runtime must
            # request one bounded protocol correction and then complete normally.
            if step % checkpoint_size == 0 and step not in injected_steps:
                injected_steps.add(step)
                faults_injected += 1
                return {"content": "{deliberately malformed", "metrics": {}}

            if preset_id == "testador-software":
                return final_response()

            scenario = step % 3
            tool_name = "system_status" if scenario == 0 else "model_inventory"
            if scenario < 2:
                return {
                    "content": json.dumps({
                        "action": "tool",
                        "tool": tool_name,
                        "arguments": {},
                    }),
                    "metrics": {"eval_count": 8},
                }
            return final_response()

        tool_handlers = {
            "system_status": lambda _args: {
                "cpu": {"logical_threads": 12},
                "memory": {"available_bytes": 8 * 1024**3},
                "gpus": [{"name": "Benchmark GPU", "vram_bytes": 8 * 1024**3}],
            },
            "model_inventory": lambda _args: {
                "online": True,
                "models": [{"name": "benchmark-qwen:latest", "ready": True}],
            },
        }
        available_models = [{
            "name": "benchmark-qwen:latest",
            "ready": True,
            "size_bytes": 2 * 1024**3,
            "backend": "ollama",
        }]

        for step in range(1, steps + 1):
            active_step = step
            profile = profiles[(step - 1) % len(profiles)]
            message = f"benchmark-step={step} agent={profile['preset_id']} deterministic workload"
            step_started = time.perf_counter()
            try:
                result = workspace.run_agent(
                    profile["id"],
                    message,
                    available_models=available_models,
                    generate=fake_generate,
                    tool_handlers=tool_handlers,
                )
                if result.get("success") is not True or result.get("run", {}).get("status") != "completed":
                    raise AssertionError("agent_run_did_not_complete")
                if result["run"].get("input") != message:
                    raise AssertionError("agent_run_input_mismatch")
                expected_runs[profile["id"]] += 1
            except Exception as exc:  # collect all faults; final report remains complete
                failures.append({
                    "step": step,
                    "agent": profile["preset_id"],
                    "error": type(exc).__name__,
                    "detail": str(exc)[:240],
                })
            finally:
                elapsed_ms = (time.perf_counter() - step_started) * 1000
                all_latencies_ms.append(elapsed_ms)

            if step % checkpoint_size == 0:
                checkpoint_started = time.perf_counter()
                invariants: dict[str, bool] = {}
                per_agent: dict[str, Any] = {}
                for item in profiles:
                    agent_id = item["id"]
                    preset_id = item["preset_id"]
                    instance = workspace._instance_dir(agent_id)
                    run_dir = instance / "runs"
                    memory_path = instance / "memory.json"
                    actual_runs = sum(1 for path in run_dir.glob("*.json") if not path.is_symlink())
                    memory = workspace.read_memory(agent_id)
                    profile = workspace.get_agent(agent_id)["agent"]
                    role_has_no_private_memory = (
                        profile.get("memory_enabled") is False
                        and not ({"memory_search", "remember"} & set(profile.get("tools", [])))
                        and not memory["facts"]
                        and not memory["messages"]
                    )
                    authorized_tools_by_role = {
                        "coordenador": {"system_status", "model_inventory", "project_list", "project_status", "project_search"},
                        "pesquisador-tecnico": {"system_status", "model_inventory", "project_list", "project_search"},
                        "engenheiro-software": {"system_status", "model_inventory", "project_list", "project_status", "project_search"},
                        "analista-hardware": {"system_status", "model_inventory"},
                        "testador-software": {"artifact_inspect", "artifact_read", "artifact_runtime_test"},
                        "auditor-qualidade-seguranca": {
                            "system_status", "model_inventory", "project_list", "project_status",
                            "project_search", "artifact_inspect", "artifact_read",
                        },
                    }
                    authorized_tools_only = set(profile.get("tools", [])) == authorized_tools_by_role.get(preset_id, set())
                    directory_private = (instance.stat().st_mode & 0o777) == 0o700
                    memory_private = (memory_path.stat().st_mode & 0o777) == 0o600
                    history = workspace.list_runs(agent_id, limit=10)
                    per_agent[preset_id] = {
                        "expected_runs": expected_runs[agent_id],
                        "actual_runs": actual_runs,
                        "private_memory_facts": len(memory["facts"]),
                        "private_context_messages": len(memory["messages"]),
                        "latest_internal_execution_entries": len(history),
                        "private_storage": directory_private and memory_private,
                        "private_memory_disabled": role_has_no_private_memory,
                        "authorized_tools_only": authorized_tools_only,
                    }
                    invariants[f"{preset_id}_run_count"] = actual_runs == expected_runs[agent_id]
                    invariants[f"{preset_id}_private_memory_disabled"] = role_has_no_private_memory
                    invariants[f"{preset_id}_authorized_tools"] = authorized_tools_only
                    invariants[f"{preset_id}_private_storage"] = directory_private and memory_private

                block_latencies = all_latencies_ms[-checkpoint_size:]
                faults_in_block = sum(1 for injected in injected_steps if step - checkpoint_size < injected <= step)
                repairs_expected = faults_injected == faults_recovered
                all_invariants = all(invariants.values())
                checkpoint_elapsed = time.perf_counter() - checkpoint_started
                checkpoint_reports.append({
                    "checkpoint": len(checkpoint_reports) + 1,
                    "completed_steps": step,
                    "steps_in_block": checkpoint_size,
                    "p50_latency_ms": round(_percentile(block_latencies, 0.50), 3),
                    "p95_latency_ms": round(_percentile(block_latencies, 0.95), 3),
                    "throughput_steps_per_second": round(
                        checkpoint_size / max(1e-9, sum(block_latencies) / 1000), 2
                    ),
                    "faults_injected_in_block": faults_in_block,
                    "faults_recovered_total": faults_recovered,
                    "invariants_passed": sum(invariants.values()),
                    "invariants_total": len(invariants),
                    "checkpoint_validation_ms": round(checkpoint_elapsed * 1000, 3),
                    "feedback": (
                        "protocol repair recovered the injected malformed response"
                        if faults_in_block == 1 and repairs_expected
                        else "inspect protocol recovery counters"
                    ),
                    "invariants": invariants,
                    "agents": per_agent,
                })
                print(
                    f"[{step:05d}/{steps}] checkpoint={len(checkpoint_reports):03d} "
                    f"p95={_percentile(block_latencies, 0.95):.2f}ms "
                    f"faults={faults_in_block}/1 recovered={faults_recovered} "
                    f"invariants={'PASS' if all_invariants else 'FAIL'}",
                    flush=True,
                )
                if not all_invariants:
                    failures.append({
                        "step": step,
                        "agent": "checkpoint",
                        "error": "benchmark_invariant_failed",
                        "detail": ",".join(key for key, value in invariants.items() if not value),
                    })

        actual_agent_count = workspace.list_agents()["count"]
        expected_faults = steps // checkpoint_size
        total_elapsed = time.perf_counter() - started
        successful_runs = sum(expected_runs.values())
        overall_p95 = _percentile(all_latencies_ms, 0.95)
        report = {
            "benchmark": "IAlocal persistent agent workspace",
            "benchmark_version": "1.0.0",
            "execution_mode": "deterministic_fake_model_callback",
            "semantic_model_quality_measured": False,
            "ollama_or_gpu_inference_executed": False,
            "steps_requested": steps,
            "steps_completed": successful_runs,
            "checkpoint_size": checkpoint_size,
            "checkpoints_completed": len(checkpoint_reports),
            "predefined_agents": len(profiles),
            "agent_count_after_run": actual_agent_count,
            "faults_injected": faults_injected,
            "faults_recovered": faults_recovered,
            "expected_faults": expected_faults,
            "unexpected_failures": failures,
            "latency_ms": {
                "p50": round(_percentile(all_latencies_ms, 0.50), 3),
                "p95": round(overall_p95, 3),
                "max": round(max(all_latencies_ms, default=0.0), 3),
            },
            "throughput_steps_per_second": round(
                successful_runs / max(1e-9, total_elapsed), 2
            ),
            "elapsed_seconds": round(total_elapsed, 3),
            "status": "passed" if (
                successful_runs == steps
                and actual_agent_count == expected_profile_count
                and faults_injected == expected_faults
                and faults_recovered == expected_faults
                and not failures
            ) else "failed",
            "checkpoints": checkpoint_reports,
            "notes": [
                "Runs the internal specialist execution helper used by the shared team orchestrator.",
                "Uses deterministic fake model responses; it does not benchmark Qwen/Ollama semantic quality or GPU inference.",
                "One malformed first response is injected in each 100-step block to verify bounded protocol recovery.",
                "Each checkpoint verifies internal execution counts, private storage, disabled private memory and each role's exact allowlisted tools.",
                "The benchmark never edits application source code or changes user profiles.",
            ],
        }
        return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=10_000)
    parser.add_argument("--checkpoint", type=int, default=100)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()

    report = run_benchmark(args.steps, args.checkpoint)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")
    print(
        f"BENCHMARK {report['status'].upper()} · "
        f"{report['steps_completed']}/{report['steps_requested']} passos · "
        f"{report['checkpoints_completed']} checkpoints · "
        f"{report['faults_recovered']}/{report['expected_faults']} falhas recuperadas · "
        f"{report['throughput_steps_per_second']} passos/s · "
        f"{report['elapsed_seconds']}s",
        flush=True,
    )
    if report["status"] != "passed":
        print(json.dumps(report["unexpected_failures"], ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
