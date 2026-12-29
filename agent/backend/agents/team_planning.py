# SPDX-License-Identifier: GPL-2.0-only
"""Team request classification, planning policy and dependency validation."""
from __future__ import annotations

import json
import re
import threading
import unicodedata
from typing import Any, Callable

import artifact_validator



class TeamPlanningService:
    """Plan and validate team work without owning persistence or execution state."""

    def __init__(
        self,
        *,
        select_auto_model: Callable[..., Any],
        error_type: type[Exception],
        max_team_parallelism: int,
        max_team_specialists: int,
        model_pattern: re.Pattern[str],
        fit_agent_generation_context: Callable[..., Any],
        resolve_model_context_window: Callable[..., Any],
        valid_text: Callable[..., Any],
    ) -> None:
        dependencies = {
            "select_auto_model": select_auto_model,
            "fit_agent_generation_context": fit_agent_generation_context,
            "resolve_model_context_window": resolve_model_context_window,
            "valid_text": valid_text,
        }
        if not all(callable(value) for value in dependencies.values()):
            raise TypeError("team_planning_runtime_dependencies_must_be_callable")
        if not isinstance(error_type, type) or not issubclass(error_type, Exception):
            raise TypeError("team_planning_error_type_must_extend_exception")
        if type(max_team_parallelism) is not int or max_team_parallelism < 1:
            raise ValueError("team_planning_parallelism_limit_invalid")
        if type(max_team_specialists) is not int or max_team_specialists < 1:
            raise ValueError("team_planning_specialist_limit_invalid")
        if not isinstance(model_pattern, re.Pattern):
            raise TypeError("team_planning_model_pattern_invalid")
        self._select_auto_model = select_auto_model
        self._error_type = error_type
        self._max_team_parallelism = max_team_parallelism
        self._max_team_specialists = max_team_specialists
        self._model_pattern = model_pattern
        self._fit_agent_generation_context = fit_agent_generation_context
        self._resolve_model_context_window = resolve_model_context_window
        self._valid_text = valid_text

    def _team_parallelism(self, resource_snapshot: Any,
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

    @staticmethod
    def _is_trivial_conversation_message(message: Any) -> bool:
        """Recognize only exact, short greetings/acknowledgements that need no inference."""
        if not isinstance(message, str):
            return False
        raw = " ".join(message.strip().casefold().split())
        if not raw or len(raw) > 80:
            return False
        normalized = unicodedata.normalize("NFKD", raw)
        normalized = "".join(char for char in normalized if not unicodedata.combining(char))
        normalized = re.sub(r"[.!?,;:]+$", "", normalized).strip()
        return normalized in {
            "oi", "ola", "ola tudo bem", "oi tudo bem", "bom dia", "boa tarde",
            "boa noite", "e ai", "eai", "tudo bem", "obrigado", "obrigada",
            "valeu", "obg",
        }

    def _team_fallback_tasks(self, specialists: list[dict[str, Any]],specialists: list[dict[str, Any]], user_message: str) -> list[dict[str, Any]]:
        """Role-aware safety net; the Coordinator model remains the primary planner."""
        by_role = {item.get("preset_id"): item for item in specialists}
        software_request = self._is_software_artifact_request(user_message)
        hardware_request = bool(re.search(
            r"\b(cpu|gpu|vram|ram|memoria|memória|hardware|zyphon|placa de video|placa de vídeo)\b",
            user_message,
            re.IGNORECASE,
        ))
        tasks: list[dict[str, Any]] = []
        researcher = by_role.get("pesquisador-tecnico")
        engineer = by_role.get("engenheiro-software")
        hardware = by_role.get("analista-hardware")
        if researcher is not None:
            tasks.append({
                "agent_id": researcher["id"],
                "task": (
                    "Investigue o pedido. Extraia requisitos explícitos e implícitos, regras do domínio, restrições, "
                    "casos de borda e critérios de aceitação. Separe dados fornecidos de hipóteses; entregue uma "
                    "especificação técnica que outro especialista consiga executar."
                ),
                "depends_on": [],
                "deliverable": "Especificação técnica, requisitos e critérios de aceitação.",
                "acceptance_criteria": ["Requisitos rastreáveis ao pedido", "Hipóteses e lacunas identificadas"],
            })
        if engineer is not None and software_request:
            tasks.append({
                "agent_id": engineer["id"],
                "task": (
                    "Implemente o artefato solicitado usando os requisitos e relatórios das dependências. "
                    "Entregue o trabalho completo, explique as decisões e declare o que não foi executado ou testado."
                ),
                "depends_on": [researcher["id"]] if researcher is not None else [],
                "deliverable": "Código ou artefato utilizável, instruções e limitações.",
                "acceptance_criteria": ["Entregável corresponde ao pedido", "Estrutura e conteúdo completos"],
            })
        if hardware_request and hardware is not None:
            tasks.append({
                "agent_id": hardware["id"],
                "task": (
                    "Avalie requisitos de recursos e viabilidade no hardware informado. Quantifique memória, CPU/GPU, "
                    "armazenamento, concorrência e margens; não presuma medições não fornecidas."
                ),
                "depends_on": [],
                "deliverable": "Avaliação de viabilidade e orçamento de recursos.",
                "acceptance_criteria": ["Capacidade nominal e livre separadas", "Premissas explicitadas"],
            })
        if not tasks:
            # A failed planner must not fan out to every role by default.
            # Choose one broad specialist and preserve a single accountable owner.
            primary = researcher or engineer or hardware or (specialists[0] if specialists else None)
            if primary is not None:
                tasks = [{
                    "agent_id": primary["id"],
                    "task": (
                        "Analise o pedido sob sua especialidade. Entregue uma resposta objetiva com evidências, "
                        "incertezas e próximos passos estritamente necessários. Não invente execução nem repita o enunciado."
                    ),
                    "depends_on": [],
                    "deliverable": "Resposta especializada, evidências e limitações.",
                    "acceptance_criteria": ["Pedido atendido", "Fatos e hipóteses separados", "Lacunas declaradas"],
                }]
        return tasks[:self._max_team_specialists]

    @staticmethod
    def _parse_team_audit_output(output: str) -> dict[str, Any] | None:
        """Only a validated review object counts as an Auditor approval."""
        try:
            value = json.loads(output)
        except (TypeError, json.JSONDecodeError):
            return None
        if not isinstance(value, dict) or value.get("verdict") not in {"approve", "revise", "blocked"}:
            return None
        summary = value.get("summary")
        findings = value.get("findings", [])
        must_fix = value.get("must_fix", [])
        if not isinstance(summary, str) or not summary.strip():
            return None
        if not isinstance(findings, list) or not isinstance(must_fix, list):
            return None
        normalized_findings = []
        for finding in findings[:20]:
            if not isinstance(finding, dict):
                return None
            if finding.get("severity") not in {"critical", "high", "medium", "low", "info"}:
                return None
            if (
                not isinstance(finding.get("title"), str) or not finding["title"].strip()
                or not isinstance(finding.get("evidence"), str) or not finding["evidence"].strip()
            ):
                return None
            normalized_findings.append({
                "severity": finding["severity"],
                "title": finding["title"][:240],
                "evidence": finding["evidence"][:1200],
                "recommendation": str(finding.get("recommendation") or "")[:800],
            })
        if any(not isinstance(item, str) or not item.strip() for item in must_fix[:12]):
            return None
        normalized_must_fix = [item.strip()[:800] for item in must_fix[:12]]
        if value["verdict"] == "approve" and (
            normalized_must_fix
            or any(item["severity"] in {"critical", "high"} for item in normalized_findings)
        ):
            return None
        if value["verdict"] == "revise" and not normalized_must_fix:
            return None
        return {
            "verdict": value["verdict"],
            "summary": summary.strip()[:1200],
            "findings": normalized_findings,
            "must_fix": normalized_must_fix,
        }

    @staticmethod
    def _is_planning_request(message: str) -> bool:
        """Recognize requests whose deliverable is a plan/design, not an implementation."""
        normalized = " ".join(message.casefold().split())
        return bool(re.search(
            r"^(?:por favor,?\s*)?(?:crie|elabore|monte|prepare|desenhe|estruture|faca|faça|planeje|planejar)\s+"
            r"(?:um|uma|o|a)?\s*(?:plano|planejamento|roadmap|roteiro|arquitetura|especificacao|especificação|"
            r"analise|análise|documento de requisitos)\b",
            normalized,
        ) or re.search(
            r"\b(?:plano de trabalho|plano de desenvolvimento|planejamento|roadmap|roteiro de desenvolvimento)\b",
            normalized,
        ))

    @staticmethod
    def _is_software_artifact_request(message: str) -> bool:
        """Return true only for an explicit request to produce or implement software."""
        normalized = " ".join(message.casefold().split())
        if artifact_validator.prefers_single_html_output([
            {"role": "user", "content": message},
        ]):
            return True
        plan_first = TeamPlanningService._is_planning_request(normalized)
        direct_action = re.search(
            r"\b(?:crie|criar|faca|faça|fazer|gere|gerar|implemente|implementar|programe|programar|"
            r"codifique|codificar|construa|construir|desenvolva|desenvolver|produza|produzir|"
            r"entregue|entregar|escreva|escrever)\b",
            normalized,
        )
        software_object = re.search(
            r"\b(?:html5?|css|javascript|typescript|python|rust|java|c\+\+|c#|codigo|código|"
            r"software|site|pagina web|página web|jogo|game|aplicativo|aplicacao|aplicação|script|"
            r"programa|programação|app)\b",
            normalized,
        )
        if not direct_action or not software_object:
            return False
        if plan_first:
            explicit_build = re.search(
                r"\b(?:gere|gerar|implemente|implementar|programe|programar|codifique|codificar|"
                r"construa|construir|produza|produzir|entregue|entregar)\s+"
                r"(?:(?:o|a|um|uma)\s+)?(?:html|codigo|código|site|jogo|game|aplicativo|aplicação|script|app)\b",
                normalized,
            )
            return bool(explicit_build)
        return True

    @staticmethod
    def _is_simple_software_request(message: str) -> bool:
        """Route small, self-contained implementation requests directly to the Engineer."""
        if not TeamPlanningService._is_software_artifact_request(message):
            return False
        normalized = " ".join(message.casefold().split())
        if len(normalized.split()) > 36:
            return False
        complexity_markers = re.compile(
            r"\b(api|backend|back-end|database|banco de dados|sql|oauth|autenticacao|autenticação|"
            r"login|multiusuario|multiusuário|integracao|integração|integrar|sincronizacao|sincronização|"
            r"deploy|docker|kubernetes|microservico|microserviço|websocket|tempo real|pagamento|"
            r"gateway|servidor|nuvem|cloud|infraestrutura|migracao|migração|pipeline|fila|queue)\b",
            re.IGNORECASE,
        )
        return complexity_markers.search(normalized) is None

    def _ensure_software_engineer_assignment(self, plan: dict[str, Any],
        plan: dict[str, Any],
        specialists: list[dict[str, Any]],
        *,
        html_artifact: bool = False,
    ) -> bool:
        """Guarantee that a software deliverable has an Engineer owner and concrete acceptance criteria."""
        if not isinstance(plan, dict) or not isinstance(plan.get("assignments"), list):
            raise self._error_type("agent_team_software_plan_invalid", 502)
        engineer = next(
            (item for item in specialists if item.get("preset_id") == "engenheiro-software"),
            None,
        )
        if engineer is None:
            raise self._error_type("agent_team_software_engineer_missing", 409)
        assignments = [
            item for item in plan["assignments"]
            if isinstance(item, dict) and isinstance(item.get("agent_id"), str)
        ]
        engineer_assignment = next(
            (item for item in assignments if item.get("agent_id") == engineer["id"]),
            None,
        )
        if engineer_assignment is None:
            if len(assignments) >= self._max_team_specialists:
                assignments = assignments[:self._max_team_specialists - 1]
            dependencies = [
                item["agent_id"] for item in assignments
                if item.get("agent_id") != engineer["id"]
            ]
            engineer_assignment = {
                "agent_id": engineer["id"],
                "task": "Implemente o entregável solicitado; não encerre na análise ou no plano.",
                "depends_on": dependencies,
                "deliverable": "Implementação completa, instruções mínimas de uso e limitações.",
                "acceptance_criteria": [
                    "Implementação corresponde ao pedido original",
                    "Funcionalidades principais estão presentes",
                    "Limitações e dependências estão declaradas",
                ],
            }
            assignments.append(engineer_assignment)
        task = str(engineer_assignment.get("task") or "").strip()
        if html_artifact:
            required_task = (
                " IMPLEMENTAÇÃO OBRIGATÓRIA: produza um único documento HTML5 completo em index.html, "
                "autocontido, responsivo e funcional. Inclua CSS e JavaScript inline quando necessários, "
                "implemente a interação principal, não entregue somente uma descrição e use placeholders "
                "explícitos para informações que o usuário não forneceu."
            )
            engineer_assignment["deliverable"] = "index.html completo, autocontido e validável."
            engineer_assignment["acceptance_criteria"] = [
                "HTML5 completo com doctype, head, body e fechamento",
                "Interação principal implementada, não apenas descrita",
                "Layout utilizável em desktop e dispositivos móveis",
                "Sem preços, marcas ou resultados comerciais inventados",
            ]
        else:
            required_task = (
                " IMPLEMENTAÇÃO OBRIGATÓRIA: produza código ou artefato de software completo e utilizável, "
                "com instruções de execução, dependências e limitações; não entregue somente um plano."
            )
            engineer_assignment["deliverable"] = "Implementação completa, instruções mínimas de uso e limitações."
            engineer_assignment["acceptance_criteria"] = [
                "Implementação corresponde ao pedido original",
                "Funcionalidades principais estão presentes",
                "Instruções e dependências estão declaradas",
                "Limitações conhecidas estão registradas",
            ]
        if required_task.strip() not in task:
            engineer_assignment["task"] = (task + required_task).strip()
        plan["assignments"] = assignments[:self._max_team_specialists]
        return True

    def _ensure_software_tester_assignment(self, plan: dict[str, Any],
        plan: dict[str, Any],
        specialists: list[dict[str, Any]],
        *,
        html_artifact: bool = False,
    ) -> bool:
        """Place the software Tester after the Engineer as a mandatory DAG quality gate."""
        if not isinstance(plan, dict) or not isinstance(plan.get("assignments"), list):
            raise self._error_type("agent_team_software_plan_invalid", 502)
        engineer = next(
            (item for item in specialists if item.get("preset_id") == "engenheiro-software"),
            None,
        )
        tester = next(
            (item for item in specialists if item.get("preset_id") == "testador-software"),
            None,
        )
        if engineer is None:
            raise self._error_type("agent_team_software_engineer_missing", 409)
        if tester is None:
            raise self._error_type("agent_team_software_tester_missing", 409)

        assignments = [
            item for item in plan["assignments"]
            if isinstance(item, dict) and isinstance(item.get("agent_id"), str)
        ]
        engineer_assignment = next(
            (item for item in assignments if item.get("agent_id") == engineer["id"]),
            None,
        )
        if engineer_assignment is None:
            raise self._error_type("agent_team_software_engineer_assignment_missing", 409)

        tester_assignment = next(
            (item for item in assignments if item.get("agent_id") == tester["id"]),
            None,
        )
        if tester_assignment is None:
            if len(assignments) >= self._max_team_specialists:
                protected_ids = {engineer["id"]}
                researcher = next(
                    (item for item in specialists if item.get("preset_id") == "pesquisador-tecnico"),
                    None,
                )
                if researcher is not None and any(
                    item.get("agent_id") == researcher["id"] for item in assignments
                ):
                    protected_ids.add(researcher["id"])
                removable_index = next(
                    (
                        index for index in range(len(assignments) - 1, -1, -1)
                        if assignments[index].get("agent_id") not in protected_ids
                    ),
                    None,
                )
                if removable_index is None:
                    raise self._error_type("agent_team_software_specialist_capacity_exceeded", 409)
                assignments.pop(removable_index)
            tester_assignment = {
                "agent_id": tester["id"],
                "task": "Teste a implementação concluída de forma independente; não confunda análise estática com execução real.",
                "depends_on": [engineer["id"]],
                "deliverable": "Relatório rastreável de testes, cobertura, defeitos e limitações.",
                "acceptance_criteria": [
                    "Critérios de aceitação mapeados para casos positivos, negativos e de limite",
                    "Implementação revisada após a etapa do Engenheiro",
                    "Execução real separada de análise estática e testes não executados",
                    "Defeitos e evidências registrados sem resultados inventados",
                ],
            }
            assignments.append(tester_assignment)

        # This edge is mandatory: the Tester cannot start before the Engineer finishes.
        # Upstream research remains transitively ordered through the Engineer.
        tester_assignment["depends_on"] = [engineer["id"]]
        task = str(tester_assignment.get("task") or "").strip()
        required_task = (
            " TESTES OBRIGATÓRIOS: valide a implementação entregue pelo Engenheiro, derive casos positivos, "
            "negativos, de limite e regressão dos critérios de aceitação, registre evidências e classifique cada "
            "verificação como execução real, análise estática ou não executada. Nunca simule execução. "
            "Para HTML interativo, execute artifact_runtime_test em Chromium isolado; para calculadoras e jogos use os testes "
            "determinísticos integrados, e para outros aplicativos crie casos de interação e asserção. "
            "A tarefa só pode ser considerada validada quando o relatório runtime estiver passed e corresponder ao hash atual."
        )
        if required_task.strip() not in task:
            tester_assignment["task"] = (task + required_task).strip()

        if html_artifact:
            tester_assignment["deliverable"] = (
                "Relatório de validação de index.html, leitura integral do artefato, casos de teste e defeitos encontrados."
            )
            tester_assignment["acceptance_criteria"] = [
                "Artefato localizado por artifact_inspect e integridade conferida",
                "Conteúdo integral lido por artifact_read antes de concluir",
                "Testes funcionais executados em Chromium isolado quando o HTML for interativo",
                "Calculadora: soma, subtração, multiplicação, divisão e divisão por zero exercitadas; outros domínios possuem casos de interação e asserção",
                "Hash do relatório runtime corresponde exatamente ao hash do artefato entregue",
                "Verificações estáticas separadas de execução em navegador",
                "Falhas, riscos e limitações registrados com evidências",
            ]
        else:
            tester_assignment["deliverable"] = (
                "Relatório de testes com matriz requisito-caso, evidências, defeitos e limitações."
            )
            tester_assignment["acceptance_criteria"] = [
                "Requisitos mapeados para casos positivos, negativos e de limite",
                "Código/implementação revisado após a entrega do Engenheiro",
                "Quando houver interface interativa, execução Chromium com casos de ação e asserção observável",
                "Execução real separada de análise estática e testes não executados",
                "Defeitos e lacunas de cobertura registrados sem resultados inventados",
            ]

        plan["assignments"] = assignments[:self._max_team_specialists]
        return True

    @staticmethod
    def _is_html_artifact_request(message: str) -> bool:
        lowered = message.casefold()
        return artifact_validator.prefers_single_html_output([
            {"role": "user", "content": message},
        ]) or (
            "html" in lowered
            or "landing page" in lowered
            or "página de vendas" in lowered
            or "pagina de vendas" in lowered
            or "página web" in lowered
            or "pagina web" in lowered
        )

    def _plan_team(
        self,
        coordinator: dict[str, Any],
        specialists: list[dict[str, Any]],
        user_message: str,
        *,
        available_models: list[dict[str, Any]],
        generate: Callable[..., dict[str, Any]],
        context_window_resolver: Callable[[str], int] | None = None,
        resource_snapshot: Any = None,
        cancel_event: threading.Event | None = None,
        admission_context_tokens: int | None = None,
        requested_model: str = "auto",
        attachment_security_context: str = "",
        artifact_intent_message: str | None = None,
    ) -> tuple[dict[str, Any], str, dict[str, Any]]:
        if not isinstance(requested_model, str) or (
            requested_model != "auto" and not self._model_pattern.fullmatch(requested_model)
        ):
            raise self._error_type("invalid_agent_team_model", 400)
        ready = [
            item for item in available_models
            if isinstance(item, dict) and item.get("ready") is True and item.get("backend") in (None, "ollama")
            and isinstance(item.get("name"), str) and self._model_pattern.fullmatch(item["name"])
        ]
        if not ready:
            raise self._error_type("agent_ollama_model_unavailable", 503)
        # The UI selection is authoritative: "auto" must never inherit a stale
        # coordinator-profile preference that is invisible to the user.
        configured_model = requested_model
        admission_tokens = admission_context_tokens or int(coordinator.get("context_tokens", 4096))
        if type(admission_tokens) is not int or not 2048 <= admission_tokens <= 16384:
            raise self._error_type("invalid_agent_context_tokens", 400)
        if configured_model == "auto":
            model_admission = self._select_auto_model(
                ready,
                resource_snapshot=resource_snapshot,
                context_window_resolver=context_window_resolver,
                context_tokens=admission_tokens,
                return_details=True,
            )
        else:
            configured = next((item for item in ready if item["name"] == configured_model), None)
            if configured is None:
                raise self._error_type("agent_model_not_available", 409)
            try:
                model_admission = self._select_auto_model(
                    [configured],
                    resource_snapshot=resource_snapshot,
                    context_window_resolver=context_window_resolver,
                    context_tokens=admission_tokens,
                    return_details=True,
                )
            except self._error_type as exc:
                if exc.code != "agent_auto_model_exceeds_safe_memory_budget":
                    raise
                raise self._error_type(
                    "agent_selected_model_exceeds_safe_memory_budget",
                    409,
                    diagnostics={**exc.diagnostics, "requested_model": configured_model},
                ) from exc
        model = str(model_admission.get("name") or "")
        if not self._model_pattern.fullmatch(model):
            raise self._error_type("agent_model_not_available", 409)

        policy_message = (
            artifact_intent_message
            if isinstance(artifact_intent_message, str) and artifact_intent_message.strip()
            else user_message
        )
        if self._is_simple_software_request(policy_message):
            engineer = next(
                (item for item in specialists if item.get("preset_id") == "engenheiro-software"),
                None,
            )
            if engineer is not None:
                html_request = self._is_html_artifact_request(policy_message)
                assignment = {
                    "agent_id": engineer["id"],
                    "task": (
                        "Implemente diretamente o pedido, sem aguardar pesquisa prévia. "
                        "Escolha padrões simples e usuais para detalhes não especificados, marque premissas no código "
                        "ou na entrega e produza um artefato completo, utilizável e verificável. "
                        "Não responda com um plano ou com uma solicitação de mais dados quando for possível adotar "
                        "um padrão seguro."
                    ),
                    "depends_on": [],
                    "deliverable": "Artefato completo, instruções mínimas de uso e limitações verificáveis.",
                    "acceptance_criteria": [
                        "Entrega corresponde diretamente ao pedido",
                        "Interações principais funcionam",
                        "Código completo e sem dependência de pesquisa bloqueadora",
                    ],
                }
                if html_request:
                    assignment["deliverable"] = "Documento HTML5 autocontido, funcional e validável."
                    assignment["acceptance_criteria"] = [
                        "Documento HTML completo com head e body",
                        "Interação principal implementada em JavaScript",
                        "Layout utilizável e responsivo",
                        "Sem dependência de serviços externos não solicitados",
                    ]
                return {
                    "objective": user_message[:500],
                    "assignments": [assignment],
                }, "policy_direct_engineer", {
                    "model_selection_policy": model_admission.get("policy") if isinstance(model_admission, dict) else "configured_model",
                    "selected_model": model,
                    "model_admission": model_admission or {},
                    "planning_policy": "direct_engineer_for_simple_software",
                }

        candidates = [
            {"agent_id": item["id"], "name": item["name"], "role": item["role"], "description": item.get("description", "")}
            for item in specialists[:self._max_team_specialists]
        ]
        schema = {
            "type": "object",
            "properties": {
                "objective": {"type": "string"},
                "tasks": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": self._max_team_specialists,
                    "items": {
                        "type": "object",
                        "properties": {
                            "agent_id": {"type": "string", "enum": [item["id"] for item in specialists[:self._max_team_specialists]]},
                            "task": {"type": "string", "minLength": 12},
                            "depends_on": {
                                "type": "array",
                                "items": {"type": "string", "enum": [item["id"] for item in specialists[:self._max_team_specialists]]},
                            },
                            "deliverable": {"type": "string"},
                            "acceptance_criteria": {
                                "type": "array",
                                "items": {"type": "string"},
                                "maxItems": 6,
                            },
                        },
                        "required": ["agent_id", "task"],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["objective", "tasks"],
            "additionalProperties": False,
        }
        planner_messages = [
            {
                "role": "system",
                "content": (
                    attachment_security_context
                    + "Você é o Coordenador de uma equipe de agentes locais do IAlocal. "
                    "Decomponha o pedido em um fluxo de trabalho explícito. Cada tarefa deve ter responsável, "
                    "entregável, critérios de aceitação e depends_on quando depender de outra tarefa. "
                    "Use dependências para criar uma ordem real: pesquisa e requisitos antes de implementação somente quando "
                    "o Engenheiro realmente depender deles; mantenha implementação simples e autocontida diretamente "
                    "com o Engenheiro, sem bloquear por pesquisa genérica. Mantenha paralelas apenas tarefas realmente "
                    "independentes. Escolha somente IDs da lista de especialistas fornecida; não invente agentes. "
                    "Prefira incluir todos os especialistas quando forem relevantes, sem criar tarefas redundantes. "
                    "Inclua obrigatoriamente o Engenheiro de Software quando o pedido solicitar explicitamente gerar, "
                    "programar ou implementar um artefato. Menções a HTML, sites, jogos ou aplicativos dentro de pedidos "
                    "de planejamento, pesquisa, arquitetura ou requisitos NÃO significam pedido de implementação. "
                    "Nesses casos, atribua trabalho de análise e planejamento, sem forçar a geração de arquivos. "
                    "Não atribua trabalho de hardware se o pedido não envolver hardware. "
                    "Cada tarefa deve ser específica, não redundante e verificável. Cada especialista receberá o pedido "
                    "original e os relatórios concluídos de suas dependências. Não finja colaboração: declare depends_on "
                    "no JSON para que o runtime aguarde os relatórios. Retorne JSON conforme o schema, sem Markdown."
                ),
            },
            {
                "role": "user",
                "content": (
                    "PEDIDO ORIGINAL DO USUÁRIO:\n" + user_message + "\n\n"
                    "ESPECIALISTAS DISPONÍVEIS:\n" + json.dumps(candidates, ensure_ascii=False) + "\n\n"
                    "Crie o DAG de trabalho e atribua somente os especialistas necessários, com pelo menos um responsável. Cada dependência deve "
                    "apontar para um agent_id incluído no plano; não crie ciclos."
                ),
            },
        ]
        planner_error = ""
        try:
            planner_context = max(4096, min(int(coordinator.get("context_tokens", 4096)), 8192))
            planner_output = max(512, min(int(coordinator.get("output_tokens", 1536)), 1536))
            planner_messages_to_send = planner_messages
            if context_window_resolver is not None:
                planner_context, _context_source = self._resolve_model_context_window(
                    context_window_resolver, model, planner_context,
                )
                planner_messages_to_send, planner_admission = self._fit_agent_generation_context(
                    planner_messages,
                    anchor_message=planner_messages[-1]["content"],
                    maximum_context_tokens=planner_context,
                    output_tokens=planner_output,
                )
                planner_context = planner_admission["context_window_tokens"]
                planner_output = planner_admission["output_reserve_tokens"]
            def observe_planner_chunk(_chunk: str, _metadata: dict[str, Any] | None = None) -> None:
                if cancel_event is not None and cancel_event.is_set():
                    raise self._error_type("agent_team_cancelled", 409)
            planner_options = {
                "temperature": min(float(coordinator.get("temperature", 0.2)), 0.2),
                "num_ctx": planner_context,
                "num_predict": planner_output,
            }
            # Never force CPU-only execution because the complete model does not fit in VRAM.
            generation_kwargs = {
                "format_schema": schema,
                "options": planner_options,
            }
            if cancel_event is not None:
                generation_kwargs["on_chunk"] = observe_planner_chunk
                generation_kwargs["timeout"] = 90.0
            result = generate(model, planner_messages_to_send, **generation_kwargs)
            raw = result.get("content") if isinstance(result, dict) else None
            metrics = result.get("metrics") if isinstance(result, dict) and isinstance(result.get("metrics"), dict) else {}
            try:
                plan = json.loads(raw) if isinstance(raw, str) else None
            except json.JSONDecodeError:
                plan = None
        except Exception as exc:
            if cancel_event is not None and cancel_event.is_set():
                raise self._error_type("agent_team_cancelled", 409) from exc
            planner_error = str(getattr(exc, "code", type(exc).__name__))[:160]
            metrics = {"planner_error": planner_error}
            plan = None

        candidate_ids = {item["id"] for item in specialists[:self._max_team_specialists]}

        def parse_assignments(candidate_plan: Any) -> list[dict[str, Any]]:
            parsed: list[dict[str, Any]] = []
            if not isinstance(candidate_plan, dict) or not isinstance(candidate_plan.get("tasks"), list):
                return parsed
            seen: set[str] = set()
            for task in candidate_plan["tasks"]:
                if not isinstance(task, dict):
                    continue
                agent_id = task.get("agent_id")
                task_text = task.get("task")
                if (
                    not isinstance(agent_id, str) or agent_id not in candidate_ids or agent_id in seen
                    or not isinstance(task_text, str) or not task_text.strip()
                ):
                    continue
                try:
                    cleaned = self._valid_text(task_text, minimum=12, maximum=2400, field="agent_team_task")
                except ValueError:
                    continue
                raw_dependencies = task.get("depends_on", [])
                if not isinstance(raw_dependencies, list):
                    continue
                if any(
                    not isinstance(item, str) or item not in candidate_ids or item == agent_id
                    for item in raw_dependencies
                ):
                    continue
                dependencies = list(dict.fromkeys(raw_dependencies))
                deliverable = task.get("deliverable", "")
                if not isinstance(deliverable, str):
                    deliverable = ""
                criteria = task.get("acceptance_criteria", [])
                if not isinstance(criteria, list):
                    criteria = []
                criteria = [item.strip()[:300] for item in criteria if isinstance(item, str) and item.strip()][:6]
                parsed.append({
                    "agent_id": agent_id,
                    "task": cleaned,
                    "depends_on": dependencies,
                    "deliverable": deliverable.strip()[:600],
                    "acceptance_criteria": criteria,
                })
                seen.add(agent_id)
                if len(parsed) >= self._max_team_specialists:
                    break
            return parsed

        def has_dependency_cycle(items: list[dict[str, Any]]) -> bool:
            graph = {item["agent_id"]: set(item.get("depends_on", [])) for item in items}
            resolved: set[str] = set()
            while len(resolved) < len(graph):
                ready_ids = {
                    agent_id for agent_id, dependencies in graph.items()
                    if agent_id not in resolved and dependencies.issubset(resolved)
                }
                if not ready_ids:
                    return True
                resolved.update(ready_ids)
            return False

        assignments = parse_assignments(plan)
        assigned_ids_before_fallback = {item["agent_id"] for item in assignments}
        missing_dependency_targets = sorted({
            dependency
            for item in assignments
            for dependency in item.get("depends_on", [])
            if dependency not in assigned_ids_before_fallback
        })
        if missing_dependency_targets:
            assignments = []
            planner_error = planner_error or "planner_dependency_target_missing"
            metrics = {
                **(metrics if isinstance(metrics, dict) else {}),
                "planner_validation_error": "planner_dependency_target_missing",
                "missing_dependency_targets": missing_dependency_targets[:self._max_team_specialists],
            }
        if len(assignments) >= 2 and has_dependency_cycle(assignments):
            assignments = []
            planner_error = planner_error or "planner_dependency_cycle"
            metrics = {**metrics, "planner_validation_error": "planner_dependency_cycle"}

        if len(assignments) < 1:
            assignments = self._team_fallback_tasks(specialists, user_message)
            plan_source = "fallback_planner_error" if planner_error else "fallback_specialty_policy"
            plan_objective = user_message[:500]
        else:
            plan_source = "coordinator_model"
            try:
                plan_objective = self._valid_text(plan.get("objective"), minimum=1, maximum=500, field="agent_team_objective")
            except ValueError:
                plan_objective = user_message[:500]

        if self._is_software_artifact_request(user_message) and not self._is_simple_software_request(user_message):
            engineer = next(
                (item for item in specialists if item.get("preset_id") == "engenheiro-software"),
                None,
            )
            researcher = next(
                (item for item in specialists if item.get("preset_id") == "pesquisador-tecnico"),
                None,
            )
            if engineer is not None and not any(item["agent_id"] == engineer["id"] for item in assignments):
                engineer_task = (
                    "Implemente diretamente o artefato solicitado. Consuma os relatórios das dependências, "
                    "transforme requisitos em critérios verificáveis, entregue código completo e inclua instruções "
                    "de execução e casos de teste. Não responda apenas com um plano."
                )
                forced = {
                    "agent_id": engineer["id"],
                    "task": engineer_task,
                    "depends_on": [researcher["id"]] if researcher is not None else [],
                    "deliverable": "Implementação executável, instruções e evidências disponíveis.",
                    "acceptance_criteria": ["Requisitos atendidos", "Casos de borda tratados", "Limitações declaradas"],
                }
                if len(assignments) >= self._max_team_specialists:
                    assignments[-1] = forced
                else:
                    assignments.append(forced)
                if plan_source == "coordinator_model":
                    plan_source = "coordinator_model_with_required_software_specialist"
            if researcher is not None:
                researcher_id = researcher["id"]
                if not any(item["agent_id"] == researcher_id for item in assignments):
                    research_task = {
                        "agent_id": researcher_id,
                        "task": (
                            "Extraia requisitos, regras do domínio, restrições e critérios de aceitação para a "
                            "implementação solicitada. Entregue uma especificação que o Engenheiro possa executar."
                        ),
                        "depends_on": [],
                        "deliverable": "Requisitos e especificação técnica.",
                        "acceptance_criteria": ["Requisitos rastreáveis", "Regras e casos de borda identificados"],
                    }
                    if len(assignments) >= self._max_team_specialists:
                        replace_index = next(
                            (index for index, item in enumerate(assignments) if item["agent_id"] != (engineer or {}).get("id")),
                            None,
                        )
                        if replace_index is not None:
                            assignments[replace_index] = research_task
                    else:
                        assignments.append(research_task)
                engineer_assignment = next(
                    (item for item in assignments if item["agent_id"] == (engineer or {}).get("id")),
                    None,
                )
                if engineer_assignment is not None and any(item["agent_id"] == researcher_id for item in assignments):
                    engineer_assignment["depends_on"] = list(dict.fromkeys(
                        engineer_assignment.get("depends_on", []) + [researcher_id]
                    ))

        assigned_ids = {item["agent_id"] for item in assignments}
        for assignment in assignments:
            assignment["depends_on"] = [
                dependency for dependency in assignment.get("depends_on", []) if dependency in assigned_ids
            ]
        if len(assignments) >= 2 and has_dependency_cycle(assignments):
            assignments = self._team_fallback_tasks(specialists, user_message)
            plan_source = "fallback_invalid_dependency_graph"
            plan_objective = user_message[:500]
        metrics = dict(metrics) if isinstance(metrics, dict) else {}
        metrics["model_admission"] = model_admission or {}
        metrics["model_selection_policy"] = (
            model_admission.get("policy") if isinstance(model_admission, dict) else "configured_model"
        )
        metrics["selected_model"] = model
        return {"objective": plan_objective, "assignments": assignments}, plan_source, metrics
