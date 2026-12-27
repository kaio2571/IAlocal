#!/usr/bin/env python3
"""Deterministic 1,000-scenario integration campaign for the shared Agent team.

The fake model callback exercises orchestration, protocol recovery, HTML chunk
assembly, artifact verification and persistence. It does not measure semantic
model quality, Ollama inference, GPU acceleration, or weight training.
"""
from __future__ import annotations

import argparse
import hashlib
import json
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


HTML_PREFIX = (
    "<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'>"
    "<meta name='viewport' content='width=device-width,initial-scale=1'>"
    "<title>Projeto de cenário</title></head><body><main>"
    "<h1>Entrega do cenário"
)
HTML_SUFFIX = "</h1><p class='status'>Artefato verificado.</p></main></body></html>"


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * percentile))))
    return ordered[index]


def _scenario_message(step: int) -> tuple[str, str]:
    kind = step % 10
    if kind == 0:
        return (
            "html",
            f"Crie um HTML5 completo e autocontido para um painel de progresso do cenário {step}. "
            "Inclua estrutura, estilo responsivo e uma área principal.",
        )
    if kind == 1:
        return (
            "software",
            f"Implemente em Python uma função testável para calcular o checksum lógico do cenário {step}.",
        )
    if kind == 2:
        return (
            "hardware",
            f"Analise os limites de CPU, RAM, GPU, VRAM e concorrência para o cenário {step}.",
        )
    if kind == 3:
        return (
            "research",
            f"Pesquise riscos técnicos e critérios verificáveis para a arquitetura hipotética {step}.",
        )
    if kind == 4:
        return (
            "planning",
            f"Divida em etapas, dependências e critérios de aceitação o plano de trabalho {step}.",
        )
    if kind == 5:
        return (
            "security",
            f"Faça análise de segurança, fronteiras de confiança e casos negativos do componente {step}.",
        )
    if kind == 6:
        return (
            "data",
            f"Defina um esquema JSON e validações para o fluxo de dados do cenário {step}.",
        )
    if kind == 7:
        return (
            "recovery",
            f"Analise recuperação, idempotência e retomada após falhas na operação {step}.",
        )
    if kind == 8:
        return (
            "integration",
            f"Analise contratos e integração entre frontend e backend do sistema {step}.",
        )
    return (
        "quality",
        f"Prepare critérios de revisão cruzada e qualidade mensurável para a entrega {step}.",
    )


def run_campaign(steps: int = 1000, checkpoint_size: int = 100) -> dict[str, Any]:
    if steps < 1 or checkpoint_size < 1 or steps % checkpoint_size:
        raise ValueError("steps must be positive and divisible by checkpoint_size")

    started = time.perf_counter()
    latencies_ms: list[float] = []
    checkpoints: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    scenario_counts: dict[str, int] = {}
    artifact_count = 0
    artifact_chunks = 0
    planner_fallbacks = 0
    protocol_repairs = 0
    synthesis_retries = 0
    active_step = 0
    per_step: dict[str, Any] = {}

    with tempfile.TemporaryDirectory(prefix="ialocal-team-1k-") as temporary:
        workspace = agents_runtime.AgentWorkspace(Path(temporary) / "AI")
        workspace.install_predefined_agents()
        profiles = workspace.list_agents()["agents"]
        by_preset = {item["preset_id"]: item for item in profiles}
        if set(by_preset) != set(agents_runtime.PREDEFINED_AGENT_PRESET_IDS):
            raise RuntimeError("team_benchmark_requires_all_predefined_roles")

        model = {"name": "benchmark-qwen:latest", "ready": True, "size_bytes": 2 * 1024**3, "backend": "ollama"}

        def fake_generate(_model: str, messages: list[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
            nonlocal protocol_repairs, synthesis_retries
            system = messages[0]["content"]
            latest = messages[-1]["content"]
            identity = next(
                (line.split(":", 1)[1].strip() for line in system.splitlines() if line.startswith("IDENTIDADE:")),
                "",
            )

            # The coordinator's structured planner.
            if "Você é o Coordenador de uma equipe" in system:
                if active_step % 20 == 2:
                    return {"content": "{planner response intentionally malformed", "metrics": {}}
                plan = {
                    "objective": f"Executar cenário {active_step}",
                    "tasks": [
                        {
                            "agent_id": by_preset["pesquisador-tecnico"]["id"],
                            "task": "Identifique fatos, critérios e riscos específicos do pedido.",
                        },
                        {
                            "agent_id": by_preset["analista-hardware"]["id"],
                            "task": "Avalie recursos, restrições e limites relevantes ao pedido.",
                        },
                    ],
                }
                return {"content": json.dumps(plan, ensure_ascii=False), "metrics": {"eval_count": 12}}

            # Bounded protocol repair is injected every 25 scenarios.
            if latest.startswith("CORREÇÃO DO PROTOCOLO:"):
                protocol_repairs += 1
                return {
                    "content": json.dumps({
                        "action": "final",
                        "content": f"Relatório especializado recuperado no cenário {active_step}.",
                    }, ensure_ascii=False),
                    "metrics": {"eval_count": 16},
                }

            # HTML is delivered in two chunks to exercise continuation, merge and EOF checks.
            if identity == "Engenheiro de Software" and "PROTOCOLO DE GERAÇÃO DE ARTEFATO HTML EM PARTES" in system:
                if "CONTINUAÇÃO DO ARTEFATO HTML" in latest:
                    artifact_chunks_increment = 1
                    per_step["artifact_chunks"] = per_step.get("artifact_chunks", 0) + artifact_chunks_increment
                    payload = {"action": "final", "content": HTML_SUFFIX}
                else:
                    payload = {
                        "action": "artifact_chunk",
                        "content": HTML_PREFIX + f" {active_step}",
                    }
                return {
                    "content": json.dumps(payload, ensure_ascii=False),
                    "metrics": {"eval_count": len(payload["content"]) // 4},
                }

            # Engineer implementation for non-HTML software requests.
            if identity == "Engenheiro de Software":
                answer = (
                    "def scenario_checksum(value: str) -> int:\n"
                    "    return sum(value.encode('utf-8')) % 65521\n"
                    f"# cenário {active_step}\n"
                )
                return {
                    "content": json.dumps({"action": "final", "content": answer}, ensure_ascii=False),
                    "metrics": {"eval_count": 20},
                }


            if identity == "Testador de Software":
                inspect_prefix = "RESULTADO DA FERRAMENTA artifact_inspect: "
                read_prefix = "RESULTADO DA FERRAMENTA artifact_read: "
                if latest.startswith(inspect_prefix):
                    inspection = json.loads(latest[len(inspect_prefix):])
                    artifacts = inspection.get("artifacts", [])
                    if artifacts:
                        artifact = artifacts[0]
                        return {
                            "content": json.dumps({
                                "action": "tool",
                                "tool": "artifact_read",
                                "arguments": {
                                    "artifact_id": artifact["artifact_id"],
                                    "offset": 0,
                                    "length": min(3000, int(artifact["characters_scanned"])),
                                },
                            }),
                            "metrics": {"eval_count": 8},
                        }
                    return {
                        "content": json.dumps({
                            "action": "final",
                            "content": "Nenhum artefato persistido. Revisão estática do código e casos de teste registrados; execução real não realizada.",
                        }),
                        "metrics": {"eval_count": 16},
                    }
                if latest.startswith(read_prefix):
                    read_result = json.loads(latest[len(read_prefix):])
                    next_offset = read_result.get("next_offset")
                    if next_offset is not None:
                        remaining = int(read_result["total_characters"]) - int(next_offset)
                        return {
                            "content": json.dumps({
                                "action": "tool",
                                "tool": "artifact_read",
                                "arguments": {
                                    "artifact_id": read_result["artifact_id"],
                                    "offset": int(next_offset),
                                    "length": min(3000, remaining),
                                },
                            }),
                            "metrics": {"eval_count": 8},
                        }
                    return {
                        "content": json.dumps({
                            "action": "final",
                            "content": "Leitura integral do artefato concluída. Estrutura revisada estaticamente; casos positivos, negativos e de limite registrados. Testes em navegador não foram executados.",
                        }),
                        "metrics": {"eval_count": 18},
                    }
                if "<!doctype html" in latest.casefold():
                    return {
                        "content": json.dumps({
                            "action": "tool",
                            "tool": "artifact_inspect",
                            "arguments": {},
                        }),
                        "metrics": {"eval_count": 8},
                    }
                return {
                    "content": json.dumps({
                        "action": "final",
                        "content": "Implementação revisada estaticamente; casos positivos, negativos e de limite registrados. Execução real não realizada.",
                    }),
                    "metrics": {"eval_count": 16},
                }

            if identity == "Auditor de Qualidade e Segurança" and latest.startswith("RESULTADO DA FERRAMENTA artifact_inspect: "):
                inspection = json.loads(latest.split(": ", 1)[1])
                artifacts = inspection.get("artifacts", [])
                if artifacts:
                    artifact = artifacts[0]
                    return {
                        "content": json.dumps({
                            "action": "tool",
                            "tool": "artifact_read",
                            "arguments": {
                                "artifact_id": artifact["artifact_id"],
                                "offset": 0,
                                "length": min(3000, int(artifact["characters_scanned"])),
                            },
                        }),
                        "metrics": {"eval_count": 8},
                    }

            if identity == "Auditor de Qualidade e Segurança" and latest.startswith("RESULTADO DA FERRAMENTA artifact_read: "):
                read_result = json.loads(latest.split(": ", 1)[1])
                next_offset = read_result.get("next_offset")
                if next_offset is not None:
                    remaining = int(read_result["total_characters"]) - int(next_offset)
                    return {
                        "content": json.dumps({
                            "action": "tool",
                            "tool": "artifact_read",
                            "arguments": {
                                "artifact_id": read_result["artifact_id"],
                                "offset": int(next_offset),
                                "length": min(3000, remaining),
                            },
                        }),
                        "metrics": {"eval_count": 8},
                    }
                review = {
                    "verdict": "approve",
                    "summary": f"Revisão integral do artefato e evidências do cenário {active_step}.",
                    "findings": [],
                    "must_fix": [],
                }
                return {
                    "content": json.dumps({
                        "action": "final",
                        "content": json.dumps(review, ensure_ascii=False),
                    }, ensure_ascii=False),
                    "metrics": {"eval_count": 18},
                }

            if "REVISÃO CRUZADA DA EQUIPE" in latest:
                has_artifact = "VARREDURA DETERMINÍSTICA INTEGRAL" in latest
                if has_artifact:
                    artifact_match = re.search(r'"artifact_id":"([a-f0-9]{32})"', latest)
                    if artifact_match:
                        return {
                            "content": json.dumps({
                                "action": "tool",
                                "tool": "artifact_inspect",
                                "arguments": {},
                            }),
                            "metrics": {"eval_count": 8},
                        }
                review = {
                    "verdict": "approve",
                    "summary": f"Revisão independente do cenário {active_step}: evidências e lacunas registradas.",
                    "findings": [],
                    "must_fix": [],
                }
                return {
                    "content": json.dumps({
                        "action": "final",
                        "content": json.dumps(review, ensure_ascii=False),
                    }, ensure_ascii=False),
                    "metrics": {"eval_count": 18},
                }

            if "SÍNTESE FINAL DA EQUIPE" in latest:
                if active_step % 25 == 0 and "REPETIÇÃO DE CONTINGÊNCIA" not in system:
                    raise ValueError("synthetic_context_budget_retry")
                if active_step % 25 == 0:
                    synthesis_retries += 1
                return {
                    "content": json.dumps({
                        "action": "final",
                        "content": f"Síntese consolidada e rastreável do cenário {active_step}.",
                    }, ensure_ascii=False),
                    "metrics": {"eval_count": 22},
                }

            return {
                "content": json.dumps({
                    "action": "final",
                    "content": f"Relatório de {identity or 'especialista'} no cenário {active_step}: análise, riscos e critérios registrados.",
                }, ensure_ascii=False),
                "metrics": {"eval_count": 14},
            }

        # Valid host telemetry lets the conservative admission controller assess
        # the benchmark model. Team inference remains serial until backend slots
        # and reservations are proven by the inference runtime.
        resource_snapshot = {
            "cpu": {"logical_threads": 2},
            "memory": {"available_bytes": 16 * 1024**3},
            "gpus": [],
        }

        for step in range(1, steps + 1):
            active_step = step
            message_kind, message = _scenario_message(step)
            scenario_counts[message_kind] = scenario_counts.get(message_kind, 0) + 1
            per_step = {"artifact_chunks": 0}
            step_started = time.perf_counter()
            try:
                result = workspace.run_team(
                    f"{message} Identificador determinístico: {step}.",
                    available_models=[model],
                    generate=fake_generate,
                    resource_snapshot=resource_snapshot,
                )
                session = result["session"]
                if result.get("success") is not True:
                    raise AssertionError("team_run_did_not_return_success")
                if session.get("status") != "completed":
                    review_summary = [
                        {
                            "status": item.get("status"),
                            "verdict": item.get("verdict"),
                            "summary": str(item.get("summary") or "")[:300],
                            "artifact_coverage": item.get("artifact_coverage"),
                        }
                        for item in session.get("reviews", [])
                        if isinstance(item, dict)
                    ]
                    participant_summary = [
                        {
                            "agent": item.get("name"),
                            "status": item.get("status"),
                            "error": str(item.get("error") or "")[:240],
                            "phase": item.get("stage"),
                        }
                        for item in session.get("participants", [])
                        if isinstance(item, dict) and item.get("status") != "completed"
                    ]
                    diagnostics = {
                        "errors": session.get("errors", [])[:8],
                        "reviews": review_summary[:4],
                        "failed_participants": participant_summary[:6],
                        "plan_source": session.get("plan_source"),
                        "finalization_mode": session.get("finalization_mode"),
                    }
                    raise AssertionError(
                        f"unexpected_session_status:{session.get('status')}:{json.dumps(diagnostics, ensure_ascii=False)[:2400]}"
                    )
                minimum_specialists = 2 if session.get("plan_source") == "policy_direct_engineer" else 2
                if len(session.get("participants", [])) < minimum_specialists:
                    raise AssertionError("software_workflow_requires_engineer_and_tester")
                if not session.get("reviews") or session["reviews"][0].get("status") != "completed":
                    raise AssertionError("peer_review_missing")
                if "Síntese consolidada" not in session.get("final_output", ""):
                    raise AssertionError("coordinator_synthesis_missing")
                if step % 20 == 2 and session.get("plan_source") != "fallback_specialty_policy":
                    raise AssertionError("invalid_planner_fault_not_recovered")
                if message_kind in {"html", "software"}:
                    if session.get("plan_source") != "policy_direct_engineer":
                        raise AssertionError("simple_software_request_not_routed_directly")
                    participant_names = [
                        item.get("name") for item in session.get("participants", [])
                        if isinstance(item, dict)
                    ]
                    if "Engenheiro de Software" not in participant_names or "Testador de Software" not in participant_names:
                        raise AssertionError("software_workflow_missing_engineer_or_tester")
                    if participant_names.index("Engenheiro de Software") >= participant_names.index("Testador de Software"):
                        raise AssertionError("tester_started_before_engineer")

                if message_kind == "html":
                    artifacts = session.get("artifacts", [])
                    if len(artifacts) != 1:
                        raise AssertionError("html_artifact_missing")
                    artifact = artifacts[0]
                    content = artifact.get("content", "")
                    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
                    if digest != artifact.get("sha256"):
                        raise AssertionError("html_artifact_hash_mismatch")
                    if artifact.get("validation", {}).get("status") == "failed":
                        raise AssertionError("html_artifact_static_validation_failed")
                    if not agents_runtime.AgentWorkspace._is_complete_html_document(content):
                        raise AssertionError("html_artifact_incomplete")
                    if artifact.get("size_bytes") != len(content.encode("utf-8")):
                        raise AssertionError("html_artifact_size_mismatch")
                    saved = workspace.get_team_session(session["id"])["session"]
                    if saved.get("artifacts", [{}])[0].get("sha256") != digest:
                        raise AssertionError("html_artifact_persistence_mismatch")
                    artifact_count += 1
                    artifact_chunks += int(artifact.get("validation", {}).get("checks", {}).get("artifact_chunks", 0) or 0)
                    artifact_chunks += int(per_step.get("artifact_chunks", 0))
                elif session.get("artifacts"):
                    raise AssertionError("unexpected_artifact_for_non_html_scenario")

                if step % 25 == 0 and session.get("synthesis_retry") != "reduced_output_budget":
                    raise AssertionError("synthesis_retry_not_recorded")
                if step % 25 != 0 and session.get("synthesis_retry"):
                    raise AssertionError("unexpected_synthesis_retry")

                saved_session = workspace.get_team_session(session["id"])["session"]
                if saved_session.get("final_output") != session.get("final_output"):
                    raise AssertionError("session_final_output_persistence_mismatch")
                if step % 20 == 2:
                    planner_fallbacks += 1

            except Exception as exc:
                failures.append({
                    "step": step,
                    "kind": message_kind,
                    "error": type(exc).__name__,
                    "detail": str(exc)[:240],
                })
            finally:
                latencies_ms.append((time.perf_counter() - step_started) * 1000)

            if step % checkpoint_size == 0:
                checkpoint = {
                    "checkpoint": step // checkpoint_size,
                    "completed_steps": step,
                    "steps_in_block": checkpoint_size,
                    "p50_latency_ms": round(_percentile(latencies_ms[-checkpoint_size:], 0.50), 3),
                    "p95_latency_ms": round(_percentile(latencies_ms[-checkpoint_size:], 0.95), 3),
                    "failures_total": len(failures),
                    "artifacts_persisted": artifact_count,
                    "planner_fallbacks": planner_fallbacks,
                    "protocol_repairs": protocol_repairs,
                    "synthesis_retries": synthesis_retries,
                }
                checkpoints.append(checkpoint)
                print(
                    f"[{step:04d}/{steps}] p95={checkpoint['p95_latency_ms']:.2f}ms "
                    f"artifacts={artifact_count} fallbacks={planner_fallbacks} "
                    f"repairs={protocol_repairs} retries={synthesis_retries} "
                    f"failures={len(failures)}",
                    flush=True,
                )

        elapsed = time.perf_counter() - started
        expected_html = scenario_counts.get("html", 0)
        report = {
            "benchmark": "IAlocal shared Agent team scenario campaign",
            "benchmark_version": "1.0.0",
            "execution_mode": "deterministic_fake_model_callback",
            "steps_requested": steps,
            "steps_completed": steps - len(failures),
            "checkpoint_size": checkpoint_size,
            "checkpoints_completed": len(checkpoints),
            "scenario_counts": scenario_counts,
            "html_artifacts_expected": expected_html,
            "html_artifacts_persisted": artifact_count,
            "html_continuation_chunks": artifact_chunks,
            "planner_fallbacks_expected": steps // 20,
            "planner_fallbacks_observed": planner_fallbacks,
            "protocol_repairs_observed": protocol_repairs,
            "synthesis_retries_expected": steps // 25,
            "synthesis_retries_observed": synthesis_retries,
            "semantic_model_quality_measured": False,
            "ollama_or_gpu_inference_executed": False,
            "model_weight_training_executed": False,
            "latency_ms": {
                "p50": round(_percentile(latencies_ms, 0.50), 3),
                "p95": round(_percentile(latencies_ms, 0.95), 3),
                "max": round(max(latencies_ms, default=0.0), 3),
            },
            "throughput_steps_per_second": round((steps - len(failures)) / max(1e-9, elapsed), 2),
            "elapsed_seconds": round(elapsed, 3),
            "failures": failures,
            "status": "passed" if (
                len(failures) == 0
                and artifact_count == expected_html
                and planner_fallbacks == steps // 20
                and protocol_repairs == 0
                and synthesis_retries == steps // 25
            ) else "failed",
            "checkpoints": checkpoints,
            "notes": [
                "One thousand unique deterministic team requests exercise planning, specialist execution, peer review and coordinator synthesis.",
                "Ten scenario classes include HTML generation, Python implementation, hardware, research, planning, security, data, recovery, integration and quality.",
                "HTML scenarios return two chunks and verify assembled content, SHA-256, static validation and persisted session reload.",
                "Every twentieth hardware-planning request (step modulo 20 equals 2) is malformed to verify the deterministic fallback plan; simple code requests bypass planning and route directly to the Engineer.",
                "Every twenty-fifth coordinator synthesis raises one ValueError and must recover using the reduced-output retry path.",
                "A deterministic fake callback is used; this is a runtime correctness campaign, not semantic model evaluation or neural-network training.",
            ],
        }
        return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=1000)
    parser.add_argument("--checkpoint", type=int, default=100)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    report = run_campaign(args.steps, args.checkpoint)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")
    print(
        f"TEAM CAMPAIGN {report['status'].upper()} · "
        f"{report['steps_completed']}/{report['steps_requested']} cenários · "
        f"artefatos HTML {report['html_artifacts_persisted']}/{report['html_artifacts_expected']} · "
        f"fallbacks {report['planner_fallbacks_observed']} · "
        f"retries {report['synthesis_retries_observed']} · "
        f"{report['elapsed_seconds']}s",
        flush=True,
    )
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
