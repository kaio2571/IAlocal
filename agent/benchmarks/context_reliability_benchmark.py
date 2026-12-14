#!/usr/bin/env python3
"""Roadmap-aligned benchmark for bounded team context and empty-response recovery.

This is a deterministic CPU-side harness benchmark. It measures admission and
retry policy behavior, not semantic quality, actual Ollama inference, GPU work,
or model tokenization. Its estimates use the repository's declared UTF-8
heuristic and are labeled accordingly.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

AGENT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT_DIR))

import adaptive_token_manager
import agents_runtime
import chat_context_budget


def percentile(values: list[float], quantile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * quantile))))
    return ordered[index]


def synthetic_workload() -> tuple[str, dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    user_message = (
        "Implemente um artefato completo, preserve os requisitos, examine as falhas, "
        "registre evidências e valide o resultado antes da síntese."
    )
    plan = {
        "objective": "Implementação verificável com requisitos e evidências preservados.",
        "assignments": [
            {
                "agent_id": f"{index + 1:032x}",
                "task": f"Analise e entregue a parte {index + 1}.",
                "deliverable": "Relatório técnico verificável.",
                "depends_on": [],
                "acceptance_criteria": ["Requisito coberto", "Evidência registrada"],
            }
            for index in range(4)
        ],
    }
    reports = [
        {
            "agent": f"Especialista {index + 1}",
            "agent_id": f"{index + 1:032x}",
            "run_id": f"{index + 101:032x}",
            "role": "Engenharia",
            "preset_id": "engenheiro-software" if index == 0 else "pesquisador-tecnico",
            "status": "completed",
            "report": (
                f"RELATORIO_{index + 1}: decisão, evidência, critérios e limitações. "
                + (f"EVIDENCIA_TECNICA_{index + 1} " * 420)
            ),
        }
        for index in range(4)
    ]
    failures = [
        {
            "agent_id": f"{index + 20:032x}",
            "agent": f"Especialista indisponível {index + 1}",
            "role": "Especialista",
            "status": "failed",
            "error": "falha transitória simulada; nenhum resultado foi presumido",
        }
        for index in range(2)
    ]
    artifacts = [
        {
            "artifact_id": f"{index + 40:032x}",
            "source_agent_id": f"{index + 1:032x}",
            "filename": f"artefato-{index + 1}.html",
            "size_bytes": 120_000 + index,
            "sha256": f"{index + 1:064x}",
            "validation": {"status": "passed", "checks": {"html": True, "required_sections": True}},
            "content": (
                f"ARTEFATO_{index + 1} <main>Requisitos e conteúdo verificados.</main> "
                + ("<section>Conteúdo sintético de teste.</section>" * 260)
            ),
        }
        for index in range(4)
    ]
    return user_message, plan, reports, failures, artifacts


def build_legacy_unbounded_packet(
    user_message: str,
    plan: dict[str, Any],
    reports: list[dict[str, Any]],
    failures: list[dict[str, Any]],
    artifacts: list[dict[str, Any]],
) -> str:
    """Reproduce the former section-by-section packet, before its global cap."""
    return "\n\n".join([
        "REVISÃO CRUZADA DA EQUIPE · RODADA 1",
        "PEDIDO ORIGINAL:\n" + user_message[:3000],
        "PLANO E CRITÉRIOS:\n" + json.dumps(plan, ensure_ascii=False)[:5000],
        "RELATÓRIOS COMPARTILHADOS:\n" + json.dumps(
            [{**item, "report": str(item.get("report", ""))[:5000]} for item in reports],
            ensure_ascii=False,
        )[:18000],
        "EXECUÇÕES QUE FALHARAM:\n" + json.dumps(failures, ensure_ascii=False),
        "ARTEFATOS E VALIDAÇÕES:\n" + json.dumps([
            {
                "filename": item.get("filename"),
                "sha256": item.get("sha256"),
                "validation": item.get("validation"),
                "content_excerpt": str(item.get("content", ""))[:8000],
            }
            for item in artifacts
        ], ensure_ascii=False)[:10000],
        "Revise requisitos, evidências, consistência, riscos e limitações. Retorne JSON.",
    ])


def run_benchmark(repeats: int = 30) -> dict[str, Any]:
    if type(repeats) is not int or not 5 <= repeats <= 500:
        raise ValueError("repeats must be between 5 and 500")

    user_message, plan, reports, failures, artifacts = synthetic_workload()
    legacy_packet = build_legacy_unbounded_packet(user_message, plan, reports, failures, artifacts)
    system_message = (
        "Você é o Auditor independente do IAlocal. Verifique os requisitos e evidências, "
        "sem declarar testes que não foram executados. Preserve proveniência, limitações e "
        "distinção entre conteúdo integral e excerto. " * 12
    )

    baseline_latencies: list[float] = []
    baseline_rejections = 0
    corrected_by_window: dict[int, dict[str, Any]] = {
        window: {"admissions": 0, "rejections": 0, "latencies": [], "packet_sizes": [], "selected_windows": []}
        for window in (4096, 8192, 16384)
    }
    bounded_retry_successes = 0
    unbounded_retry_blocks = 0
    retry_source_options = {"num_ctx": 8192, "num_predict": 1024, "temperature": 0.2}

    for _ in range(repeats):
        baseline_started = time.perf_counter_ns()
        try:
            chat_context_budget.plan_chat_context(
                [
                    {"role": "system", "content": system_message},
                    {"role": "user", "content": legacy_packet},
                ],
                context_tokens=8192,
                output_tokens=2048,
            )
        except chat_context_budget.ChatContextBudgetError:
            baseline_rejections += 1
        baseline_latencies.append((time.perf_counter_ns() - baseline_started) / 1_000_000)

        for window, record in corrected_by_window.items():
            corrected_started = time.perf_counter_ns()
            candidate_limit = agents_runtime.MAX_TEAM_AUDIT_INPUT_CHARS
            admitted = False
            while candidate_limit >= 800:
                candidate_packet = agents_runtime.AgentWorkspace._build_team_audit_input(
                    user_message=user_message,
                    plan=plan,
                    reports=reports,
                    failed_reports=failures,
                    artifacts=artifacts,
                    review_round=1,
                    maximum_chars=candidate_limit,
                )
                try:
                    messages, admission = agents_runtime._fit_agent_generation_context(
                        [
                            {"role": "system", "content": system_message},
                            {"role": "user", "content": candidate_packet},
                        ],
                        anchor_message=candidate_packet,
                        maximum_context_tokens=window,
                        output_tokens=min(1024, max(512, window // 8)),
                    )
                    if messages[-1]["content"] != candidate_packet:
                        raise AssertionError("corrected_context_lost_mandatory_audit_packet")
                    if admission["estimated_total_with_reserve"] > admission["context_window_tokens"]:
                        raise AssertionError("corrected_context_exceeded_admitted_window")
                    record["admissions"] += 1
                    record["packet_sizes"].append(len(candidate_packet))
                    record["selected_windows"].append(int(admission["context_window_tokens"]))
                    admitted = True
                    break
                except chat_context_budget.ChatContextBudgetError:
                    candidate_limit = int(candidate_limit * 0.75)
            if not admitted:
                record["rejections"] += 1
            record["latencies"].append((time.perf_counter_ns() - corrected_started) / 1_000_000)

        retry_options = adaptive_token_manager.build_empty_response_retry_options(retry_source_options)
        if (
            retry_options is not None
            and retry_options["num_ctx"] == retry_source_options["num_ctx"]
            and retry_options["num_predict"] == retry_source_options["num_predict"]
            and retry_options["temperature"] == 0.0
            and adaptive_token_manager.build_empty_response_retry_options(retry_options, attempt_index=1) is None
        ):
            bounded_retry_successes += 1
        else:
            raise AssertionError("bounded_empty_response_retry_policy_failed")

        unbounded_retry_blocks += int(
            adaptive_token_manager.build_empty_response_retry_options(
                retry_source_options, attempt_index=1
            ) is None
        )

    corrected_summary = {}
    total_admissions = 0
    total_rejections = 0
    total_corrected_latencies: list[float] = []
    for window, record in corrected_by_window.items():
        total_admissions += record["admissions"]
        total_rejections += record["rejections"]
        total_corrected_latencies.extend(record["latencies"])
        corrected_summary[str(window)] = {
            "admissions": record["admissions"],
            "rejections": record["rejections"],
            "packet_size_chars_p50": int(statistics.median(record["packet_sizes"])) if record["packet_sizes"] else 0,
            "selected_context_windows": sorted(set(record["selected_windows"])),
            "preparation_latency_ms": {
                "p50": round(statistics.median(record["latencies"]), 4),
                "p95": round(percentile(record["latencies"], 0.95), 4),
            },
        }

    report = {
        "benchmark": "IAlocal agent context admission and generation recovery",
        "benchmark_version": "1.1.0",
        "roadmap_alignment": {
            "norm": "IA Roadmap Generation Efficiency GE-003, GE-010 and Backend BE-007",
            "benchmark_protocol": "IA Roadmap experiments/generation-efficiency-benchmark.md",
            "primary_metric": "accepted context admission without changing required task content",
            "secondary_metrics": [
                "context preparation latency",
                "bounded retry policy correctness",
                "explicit omitted-context accounting",
            ],
        },
        "execution_mode": "deterministic_synthetic_cpu_harness",
        "semantic_quality_measured": False,
        "ollama_inference_executed": False,
        "gpu_inference_executed": False,
        "token_estimator": chat_context_budget.TOKEN_ESTIMATOR_ID,
        "configured_profile": {
            "model": "benchmark-qwen:latest (synthetic label; no model loaded)",
            "context_windows_tested": [4096, 8192, 16384],
            "baseline_output_reserve_tokens": 2048,
            "corrected_output_reserve_tokens": 1024,
            "corrected_audit_packet_char_limit": agents_runtime.MAX_TEAM_AUDIT_INPUT_CHARS,
        },
        "repeats_per_context_window": repeats,
        "packet_sizes_chars": {
            "legacy": len(legacy_packet),
            "system_envelope": len(system_message),
        },
        "baseline": {
            "context_window_tokens": 8192,
            "context_admission_rejections": baseline_rejections,
            "accepted": repeats - baseline_rejections,
            "preparation_latency_ms": {
                "p50": round(statistics.median(baseline_latencies), 4),
                "p95": round(percentile(baseline_latencies, 0.95), 4),
            },
        },
        "corrected": {
            "context_admissions": total_admissions,
            "rejections": total_rejections,
            "attempts": repeats * len(corrected_by_window),
            "by_context_window": corrected_summary,
            "preparation_latency_ms": {
                "p50": round(statistics.median(total_corrected_latencies), 4),
                "p95": round(percentile(total_corrected_latencies, 0.95), 4),
            },
        },
        "empty_response_recovery": {
            "bounded_retry_policy_successes": bounded_retry_successes,
            "second_retry_attempts_blocked": unbounded_retry_blocks,
            "max_additional_requests_per_empty_response": 1,
            "preserves_context_and_output_budget": True,
            "recovery_strategy": "disable_thinking_and_use_deterministic_sampling_once",
            "semantic_recovery_measured": False,
        },
        "status": "passed" if (
            baseline_rejections == repeats
            and total_admissions == repeats * len(corrected_by_window)
            and total_rejections == 0
            and bounded_retry_successes == repeats
            and unbounded_retry_blocks == repeats
        ) else "failed",
        "limitations": [
            "Synthetic text and deterministic CPU-side policy checks only.",
            "No Ollama process, model weights, GPU, RAM pressure, KV cache or model quality was exercised.",
            "Token counts are estimates from the repository's UTF-8 heuristic, not provider tokenizer counts.",
            "This benchmark does not replace a local Zyphon benchmark with the installed model and observed hardware.",
        ],
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=30)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    report = run_benchmark(args.repeats)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")
    print(
        f"CONTEXT/RECOVERY BENCHMARK {report['status'].upper()} · "
        f"baseline rejects={report['baseline']['context_admission_rejections']}/{args.repeats} · "
        f"corrected admits={report['corrected']['context_admissions']}/{args.repeats} · "
        f"bounded retries={report['empty_response_recovery']['bounded_retry_policy_successes']}/{args.repeats}",
        flush=True,
    )
    if report["status"] != "passed":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
