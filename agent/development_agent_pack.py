"""Five sequential local specialists exposed as one virtual IAlocal Chat model."""
from __future__ import annotations
import json
import unicodedata
from collections.abc import Callable
from typing import Any

import chat_context_budget
import artifact_validator
import artifact_runtime_verifier
import gpu_resource_manager
import model_runtime_lifecycle

PACK_ID = "ialocal-pack:development-five"
PACK_LABEL = "Equipe de Desenvolvimento · 5 especialistas"
PACK_FAMILY = "Desenvolvimento cooperativo · 5 modelos locais"
CONTEXT_TOKENS = 4096

# Selector order is the order requested by the user.
MODEL_SPECS: tuple[dict[str, str], ...] = (
    {"id": "gemma4:e4b-it-q4_K_M", "label": "Gemma 4 E4B IT",
     "role": "HTML, CSS e avaliação de interface",
     "focus": "HTML semântico, CSS, acessibilidade e responsividade."},
    {"id": "granite4.2:8b", "label": "Granite 4.2 8B",
     "role": "Implementação e correção de JavaScript",
     "focus": "JavaScript, eventos, estado, depuração e integração."},
    {"id": "oamazonasgabriel/nemotron-nano-9b-v2:q4-km-16gbGPU",
     "label": "Nemotron Nano 9B v2 · Q4_K_M comunitário",
     "role": "Revisão e auditoria de código",
     "focus": "Auditoria independente, bugs, segurança e regressões."},
    {"id": "qwen3.5:4b", "label": "Qwen3.5 4B",
     "role": "Lógica, implementação e apoio",
     "focus": "Arquitetura, algoritmos, dados, estados e casos-limite."},
    {"id": "nanbeige/Nanbeige4.3-3B:q6_k", "label": "Nanbeige4.3-3B Q6_K",
     "role": "Raciocínio e tarefas agênticas",
     "focus": "Planejamento, decomposição e critérios de aceitação."},
)

# Dependency order: planner -> logic -> interface -> behavior -> independent audit.
_PIPELINE = (
    (4, "Planejamento e decomposição", 720, 6200),
    (3, "Lógica e contratos", 960, 7600),
    (0, "HTML, CSS e interface", 1250, 11500),
    (1, "JavaScript e integração", 1450, 11500),
    (2, "Auditoria e consolidação final", 1700, 12500),
)


class DevelopmentAgentPackError(RuntimeError):
    def __init__(self, code: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.details = dict(details or {})


def model_entry(api_models: list[dict[str, Any]], *, online: bool) -> dict[str, Any]:
    installed = {
        str(item.get("name") or ""): item for item in api_models
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    }
    missing = [spec for spec in MODEL_SPECS if spec["id"] not in installed]
    ready = bool(online) and not missing
    size = sum(max(0, int(installed[s["id"]].get("size_bytes") or 0))
               for s in MODEL_SPECS if s["id"] in installed)
    if ready:
        status = "Equipe disponível"
        detail = "Cinco especialistas instalados · execução sequencial · um modelo residente por vez."
    elif not online:
        status = "Ollama offline"
        detail = "Inicie o Ollama para verificar os cinco especialistas locais."
    else:
        status = "Instale os especialistas"
        detail = "Faltam: " + ", ".join(s["id"] for s in missing)
    return {
        "name": PACK_ID, "label": PACK_LABEL, "backend": "agent-pack",
        "family": PACK_FAMILY, "familyLabel": PACK_FAMILY, "ready": ready,
        "availability_status": status, "availability_detail": detail,
        "size_bytes": size, "specialist_count": len(MODEL_SPECS),
        "pack_id": "development-five", "source": "IAlocal",
    }


def _bounded(value: Any, limit: int) -> str:
    text = str(value or "").strip()
    return text if len(text) <= limit else text[:limit - 24].rstrip() + "\n[… conteúdo limitado …]"


def _bounded_utf8(value: Any, byte_limit: int, *, from_end: bool = False) -> str:
    """Bound prompt fragments by UTF-8 bytes, matching the shared token estimator."""
    text = str(value or "").strip()
    if byte_limit < 0:
        raise ValueError("invalid_prompt_byte_limit")
    encoded = text.encode("utf-8", errors="replace")
    if len(encoded) <= byte_limit:
        return text
    suffix = "\n[… trecho compacto …]"
    suffix_bytes = suffix.encode("utf-8")
    available = max(0, byte_limit - len(suffix_bytes))
    if from_end:
        fragment = encoded[-available:] if available else b""
        return suffix + fragment.decode("utf-8", errors="ignore")
    fragment = encoded[:available] if available else b""
    return fragment.decode("utf-8", errors="ignore").rstrip() + suffix


def _conversation_parts(messages: list[dict[str, Any]]) -> tuple[str, str]:
    """Separate the current request from optional history so compaction never drops it."""
    latest_user_index = next(
        (index for index in range(len(messages) - 1, -1, -1)
         if isinstance(messages[index], dict) and messages[index].get("role") == "user"),
        None,
    )
    if latest_user_index is None:
        raise DevelopmentAgentPackError("development_pack_invalid_conversation")
    latest_request = messages[latest_user_index].get("content")
    if not isinstance(latest_request, str) or not latest_request.strip():
        raise DevelopmentAgentPackError("development_pack_invalid_conversation")

    history_parts: list[str] = []
    for message in messages[max(0, latest_user_index - 6):latest_user_index]:
        if not isinstance(message, dict) or message.get("role") not in {"user", "assistant"}:
            continue
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            role = "USUÁRIO" if message["role"] == "user" else "ASSISTENTE"
            history_parts.append(role + ":\n" + content.strip())
    return latest_request.strip(), "\n\n".join(history_parts)


def _prompt(
    stage: str,
    instructions: str,
    latest_request: str,
    history: str,
    previous: list[tuple[str, str]],
    *,
    context_tokens: int,
    output_tokens: int,
    previous_limit: int,
    handoff_max_bytes: int = 2400,
) -> list[dict[str, str]]:
    """Build a context-admitted prompt, compacting history/handoffs before rejecting."""
    system = (
        "Você é um especialista da equipe de desenvolvimento do IAlocal. "
        "Respeite os requisitos explícitos e o escopo. Trabalhe na responsabilidade "
        "atribuída, não invente arquivos, APIs ou testes executados. Declare suposições."
    )
    system_message = {"role": "system", "content": system}
    history_budget = min(900, len(history.encode("utf-8", errors="replace")))
    available_handoff_bytes = min(
        max(480, min(12000, handoff_max_bytes)),
        max(0, previous_limit) * max(1, len(previous)),
        sum(len(content.encode("utf-8", errors="replace")) for _, content in previous),
    )

    def render() -> list[dict[str, str]]:
        compact_history = _bounded_utf8(history, history_budget, from_end=True) if history_budget else ""
        if previous and available_handoff_bytes:
            weights = list(range(1, len(previous) + 1))
            total_weight = sum(weights)
            handoff_parts = []
            for (name, content), weight in zip(previous, weights):
                allocation = max(120, available_handoff_bytes * weight // total_weight)
                compact_content = _bounded_utf8(content, allocation)
                handoff_parts.append(f"RESULTADO DE {name}:\n{compact_content}")
            handoff = "\n\n".join(handoff_parts)
        else:
            handoff = ""
        sections = [f"PEDIDO ATUAL DO USUÁRIO:\n{latest_request}"]
        if compact_history:
            sections.append("HISTÓRICO RECENTE (CONTEXTO AUXILIAR):\n" + compact_history)
        if handoff:
            sections.append("RESULTADOS DAS ETAPAS ANTERIORES:\n" + handoff)
        # Stage and instructions are always last and are never truncated.
        sections.append("SUA ETAPA: " + stage + "\n" + instructions)
        return [system_message, {"role": "user", "content": "\n\n".join(sections)}]

    last_budget_error: chat_context_budget.ChatContextBudgetError | None = None
    while True:
        prompt = render()
        try:
            chat_context_budget.plan_chat_context(
                prompt,
                context_tokens=context_tokens,
                output_tokens=output_tokens,
            )
            return prompt
        except chat_context_budget.ChatContextBudgetError as exc:
            last_budget_error = exc
            if history_budget:
                history_budget = 0
                continue
            minimum_handoff = 120 * len(previous)
            if available_handoff_bytes > minimum_handoff:
                available_handoff_bytes = max(
                    minimum_handoff,
                    available_handoff_bytes * 2 // 3,
                )
                continue
            break

    details = dict(last_budget_error.details) if last_budget_error is not None else {}
    details.update({
        "context_window_tokens": context_tokens,
        "output_reserve_tokens": output_tokens,
        "stage": stage,
    })
    raise DevelopmentAgentPackError(
        "development_pack_prompt_exceeds_context", details=details
    ) from last_budget_error


def _prefer_single_html_output(messages: list[dict[str, Any]]) -> bool:
    """Use the shared, accent-insensitive intent contract for browser tools."""
    return artifact_validator.prefers_single_html_output(messages)


def _artifact_schema(single_file: bool, single_html: bool) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "summary": {"type": "string"},
            "files": {
                "type": "array",
                "minItems": 1,
                "maxItems": 1 if single_file else 12,
                "items": {
                    "type": "object",
                    "properties": {
                        "filename": (
                            {"type": "string", "enum": ["index.html"]}
                            if single_html else {"type": "string"}
                        ),
                        "language": {"type": "string"},
                        "content": {"type": "string"},
                    },
                    "required": ["filename", "language", "content"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["summary", "files"],
        "additionalProperties": False,
    }


def _normalize_artifact_files(raw_files: Any, single_file: bool, single_html: bool) -> list[dict[str, str]]:
    if not isinstance(raw_files, list) or not 1 <= len(raw_files) <= 12:
        raise DevelopmentAgentPackError("development_pack_artifact_payload_invalid")
    if single_file and len(raw_files) != 1:
        raise DevelopmentAgentPackError("development_pack_single_file_contract_failed")
    extensions = {
        "html": ".html", "htm": ".html", "css": ".css",
        "js": ".js", "javascript": ".js", "mjs": ".mjs",
        "json": ".json", "python": ".py", "py": ".py",
        "typescript": ".ts", "ts": ".ts", "markdown": ".md", "md": ".md",
        "svg": ".svg", "xml": ".xml", "text": ".txt",
    }
    files: list[dict[str, str]] = []
    seen: set[str] = set()
    total_bytes = 0
    for index, item in enumerate(raw_files):
        if not isinstance(item, dict):
            raise DevelopmentAgentPackError("development_pack_artifact_payload_invalid")
        filename = item.get("filename")
        language = item.get("language")
        content = item.get("content")
        if not all(isinstance(value, str) for value in (filename, language, content)):
            raise DevelopmentAgentPackError("development_pack_artifact_payload_invalid")
        name = filename.replace("\\", "/").split("/")[-1]
        allowed = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-"
        name = "".join(char if char in allowed else "_" for char in name).strip("._")[:100]
        if not name:
            name = "artifact-" + str(index + 1)
        clean_language = "".join(
            char for char in language.lower()
            if char.isalnum() or char in "_+#.-"
        )[:24] or "text"
        if "." not in name.rsplit("/", 1)[-1]:
            name += extensions.get(clean_language, ".txt")
        if not content.strip():
            raise DevelopmentAgentPackError(
                "development_pack_artifact_empty",
                details={"filename": name},
            )
        size = len(content.encode("utf-8", errors="strict"))
        total_bytes += size
        if size > 1_500_000 or total_bytes > 6_000_000:
            raise DevelopmentAgentPackError("development_pack_artifacts_too_large")
        if name.casefold() in seen:
            raise DevelopmentAgentPackError("development_pack_artifact_duplicate_name")
        seen.add(name.casefold())
        files.append({"filename": name, "language": clean_language, "content": content})
    if single_html:
        if not single_file:
            raise DevelopmentAgentPackError("development_pack_invalid_single_html_contract")
        if not files[0]["filename"].lower().endswith((".html", ".htm")):
            raise DevelopmentAgentPackError("development_pack_single_file_must_be_html")
        files[0]["filename"] = "index.html"
        files[0]["language"] = "html"
    return files


def run_pack_files(
    messages: list[dict[str, Any]],
    api_models: list[dict[str, Any]],
    *,
    generate: Callable[..., dict[str, Any]],
    on_status: Callable[[dict[str, Any]], None] | None = None,
    on_activity: Callable[[str | None], None] | None = None,
    think: bool = False,
    timeout_per_model: float = 240.0,
    context_window_for_model: Callable[[str], int] | None = None,
    think_output_tokens: int = 2048,
    gpu_snapshot_provider: Callable[[], dict[str, Any]] | None = None,
    after_generate: Callable[[str], dict[str, Any]] | None = None,
    runtime_verifier: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run the five specialists and return a structured, statically and dynamically validated bundle."""
    single_html = _prefer_single_html_output(messages)
    single_file = single_html or artifact_validator.single_file_output_requested(messages)
    if runtime_verifier is None:
        runtime_verifier = artifact_runtime_verifier.verify_artifact_bundle
    if not callable(runtime_verifier):
        raise DevelopmentAgentPackError("development_pack_invalid_runtime_verifier")
    return run_pack(
        messages,
        api_models,
        generate=generate,
        on_status=on_status,
        on_activity=on_activity,
        think=think,
        timeout_per_model=timeout_per_model,
        context_window_for_model=context_window_for_model,
        think_output_tokens=think_output_tokens,
        gpu_snapshot_provider=gpu_snapshot_provider,
        after_generate=after_generate,
        structured_output_schema=_artifact_schema(single_file, single_html),
        structured_output_validator=lambda files: artifact_validator.validate_artifact_bundle(
            files, require_single_html=single_html
        ),
        structured_output_tokens=4096,
        single_file_output=single_file,
        single_html_output=single_html,
        runtime_verifier=runtime_verifier,
    )


@model_runtime_lifecycle.generation_leased
def run_pack(messages: list[dict[str, Any]], api_models: list[dict[str, Any]], *,
             generate: Callable[..., dict[str, Any]],
             on_status: Callable[[dict[str, Any]], None] | None = None,
             on_activity: Callable[[str | None], None] | None = None,
             think: bool = False, timeout_per_model: float = 240.0,
             context_window_for_model: Callable[[str], int] | None = None,
             think_output_tokens: int = 2048,
             gpu_snapshot_provider: Callable[[], dict[str, Any]] | None = None,
             after_generate: Callable[[str], dict[str, Any]] | None = None,
             structured_output_schema: dict[str, Any] | None = None,
             structured_output_validator: Callable[[list[dict[str, str]]], dict[str, Any]] | None = None,
             structured_output_tokens: int = 2048,
             single_file_output: bool = False,
             single_html_output: bool = False,
             runtime_verifier: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    """Run the five agents serially; all Ollama calls request immediate unload."""
    if not isinstance(messages, list) or not messages or type(think) is not bool:
        raise DevelopmentAgentPackError("development_pack_invalid_conversation")
    installed_ids = {str(x.get("name") or "") for x in api_models if isinstance(x, dict)}
    missing = [s["id"] for s in MODEL_SPECS if s["id"] not in installed_ids]
    if missing:
        raise DevelopmentAgentPackError(
            "development_pack_models_missing", details={"missing_models": missing})
    latest_request, history = _conversation_parts(messages)
    if artifact_runtime_verifier.tic_tac_toe_requested(messages):
        latest_request += (
            "\\n\\nCONTRATO FUNCIONAL DO JOGO DA VELHA (TESTE CHROMIUM): "
            "use nove botões data-cell de 0 a 8, cada um com data-mark vazio/X/O; "
            "um elemento data-game-state com playing/won/draw e data-winner; "
            "uma mensagem data-game-status com aria-live=polite; e um botão data-game-reset. "
            "Implemente X primeiro, alternância de turnos, vitória em linhas/colunas/diagonais, "
            "células ocupadas imutáveis, bloqueio após vitória, empate e reinício completo. "
            "Mantenha os atributos sincronizados com o estado."
        )
    if (
        isinstance(think_output_tokens, bool)
        or not isinstance(think_output_tokens, int)
        or not 512 <= think_output_tokens <= chat_context_budget.MAX_OUTPUT_TOKENS
    ):
        raise DevelopmentAgentPackError("development_pack_invalid_output_budget")
    if context_window_for_model is not None and not callable(context_window_for_model):
        raise DevelopmentAgentPackError("development_pack_invalid_context_provider")
    if gpu_snapshot_provider is not None and not callable(gpu_snapshot_provider):
        raise DevelopmentAgentPackError("development_pack_invalid_gpu_snapshot_provider")
    if after_generate is not None and not callable(after_generate):
        raise DevelopmentAgentPackError("development_pack_invalid_after_generate")
    if structured_output_schema is not None and not isinstance(structured_output_schema, dict):
        raise DevelopmentAgentPackError("development_pack_invalid_output_schema")
    if structured_output_schema is not None and not callable(structured_output_validator):
        raise DevelopmentAgentPackError("development_pack_invalid_output_validator")
    if runtime_verifier is not None and not callable(runtime_verifier):
        raise DevelopmentAgentPackError("development_pack_invalid_runtime_verifier")
    if (
        isinstance(structured_output_tokens, bool)
        or not isinstance(structured_output_tokens, int)
        or not 512 <= structured_output_tokens <= chat_context_budget.MAX_OUTPUT_TOKENS
    ):
        raise DevelopmentAgentPackError("development_pack_invalid_structured_output_budget")
    if structured_output_schema is None and (
        structured_output_validator is not None or single_file_output or single_html_output
    ):
        raise DevelopmentAgentPackError("development_pack_invalid_structured_output_contract")
    if single_html_output and not single_file_output:
        raise DevelopmentAgentPackError("development_pack_invalid_single_html_contract")

    instructions = {
        1: ("Atue como coordenador técnico. Defina objetivo, escopo solicitado, "
            "entregáveis, dependências, ordem, critérios de aceitação e riscos. "
            "Não implemente a solução completa nem acrescente funcionalidades."),
        2: ("Projete lógica, dados, estados, algoritmos, contratos, validações e casos-limite. "
            "Identifique seletores/IDs e interfaces que as etapas seguintes devem respeitar. "
            "Não invente uma UI que não foi solicitada."),
        3: ("Quando houver interface solicitada, entregue HTML semântico e CSS responsivo "
            "e acessível. Registre IDs, classes e contratos DOM para o JavaScript. Não invente "
            "funcionalidades. Se não houver UI, declare isso e não gere interface desnecessária."),
        4: ("Implemente JavaScript e integração conforme o plano, contratos e interface anteriores. "
            "Respeite IDs/classes existentes, trate estados, eventos e erros. Não reescreva a UI "
            "sem necessidade. Se JS não for pertinente, declare e justifique."),
        5: ("Audite independentemente todos os resultados: requisitos omitidos, conflitos HTML/CSS/JS, "
            "seletores inexistentes, bugs, segurança, acessibilidade, responsividade e regressões. "
            "Corrija inconsistências e entregue resposta consolidada, com código completo quando "
            "solicitado. Separe produzido de não testado. Nunca alegue que executou testes."),
    }
    if structured_output_schema is not None:
        instructions[5] = (
            "Gere a entrega final como JSON no schema fornecido, com summary e files. "
            "Cada arquivo deve conter o código-fonte integral e utilizável, nunca trechos, TODO, "
            "reticências, pseudocódigo ou comentários mandando adicionar código. Integre os contratos "
            "entre HTML, CSS e JavaScript; confira todos os IDs, classes, eventos e dependências locais. "
            + (
                "Entregue EXATAMENTE UM index.html autocontido, com CSS em <style> e JavaScript em <script>; "
                "não crie arquivos .css ou .js separados. "
                if single_html_output else
                "Entregue exatamente um arquivo completo no formato e extensão apropriados ao pedido. "
                if single_file_output else
                "Quando houver vários arquivos, conecte todos por src/href e não deixe dependências órfãs. "
            )
            + instructions[5]
        )
    previous: list[tuple[str, str]] = []
    completed: list[dict[str, Any]] = []
    structured_result: dict[str, Any] | None = None
    for step, (spec_index, stage, output_tokens, prior_limit) in enumerate(_PIPELINE, 1):
        spec = MODEL_SPECS[spec_index]
        if on_status:
            on_status({"step": step, "total": 5, "specialist": spec["label"],
                       "role": spec["role"], "model": spec["id"], "phase": "starting",
                       "message": f"Especialista {step}/5 · {spec['label']} — {stage}."})
        sampler = gpu_resource_manager.TelemetrySampler(
            snapshot_reader=gpu_snapshot_provider or gpu_resource_manager.read_snapshot,
        )
        gpu_before = sampler.sample(force=True) or {}
        def activity(delta: str, metadata: dict[str, Any] | None) -> None:
            sampler.sample()
            if on_activity:
                channel = metadata.get("channel") if isinstance(metadata, dict) else None
                on_activity(None if channel == "thinking" or not delta else delta)

        generation_started = False
        cleanup_attempted = False
        try:
            context_tokens = (
                context_window_for_model(spec["id"])
                if context_window_for_model is not None else CONTEXT_TOKENS
            )
            if (
                isinstance(context_tokens, bool)
                or not isinstance(context_tokens, int)
                or context_tokens < 2048
                or context_tokens > chat_context_budget.MAX_CONTEXT_TOKENS
            ):
                raise RuntimeError("development_pack_invalid_safe_context")
            effective_output_tokens = max(
                output_tokens,
                think_output_tokens if think else output_tokens,
            )
            if structured_output_schema is not None and step == 5:
                effective_output_tokens = max(effective_output_tokens, structured_output_tokens)
            effective_output_tokens = min(
                effective_output_tokens,
                context_tokens // 2,
                chat_context_budget.MAX_OUTPUT_TOKENS,
            )
            prompt = _prompt(
                stage,
                instructions[step],
                latest_request,
                history,
                previous,
                context_tokens=context_tokens,
                output_tokens=effective_output_tokens,
                previous_limit=prior_limit,
                handoff_max_bytes=6500 if structured_output_schema is not None and step == 5 else 2400,
            )
            opts: dict[str, Any] = {
                "num_ctx": context_tokens,
                "num_predict": effective_output_tokens,
                "temperature": 0.2,
            }
            # GPU-first: -1 delegates per-request layer placement to Ollama's
            # current VRAM scheduler instead of pinning any specialist to CPU.
            gpu_options = gpu_resource_manager.ollama_inference_options(gpu_before)
            opts.update(gpu_options)
            generation_started = True
            generation_kwargs: dict[str, Any] = {
                "options": opts,
                "timeout": timeout_per_model,
                "think": think,
                "on_chunk": activity,
                "keep_alive": "30s" if after_generate is not None else 0,
            }
            if structured_output_schema is not None and step == 5:
                generation_kwargs["format_schema"] = structured_output_schema
            result = generate(spec["id"], prompt, **generation_kwargs)
            # Capture Ollama's per-model size_vram while the runner is still
            # resident, then explicitly unload it before the next specialist.
            sampler.sample(force=True)
            if after_generate is not None:
                cleanup_attempted = True
                placement = after_generate(spec["id"])
            else:
                placement = {"available": False, "reason": "placement_probe_not_configured"}
            if not isinstance(placement, dict):
                placement = {"available": False, "reason": "invalid_placement_probe"}
            sampler.sample(force=True)
            gpu_telemetry = sampler.summary()

        except Exception as exc:
            # A failed generation can still leave an Ollama runner resident.
            # Release it before aborting the pipeline so the next Chat task is
            # not forced to compete with a stale specialist allocation.
            if generation_started and after_generate is not None and not cleanup_attempted:
                cleanup_attempted = True
                try:
                    after_generate(spec["id"])
                except Exception as unload_exc:
                    cause = (
                        " ".join(str(exc).split())[:160]
                        + " · cleanup: "
                        + " ".join(str(unload_exc).split())[:80]
                    )
                else:
                    cause = " ".join(str(exc).split())[:240]
            else:
                cause = " ".join(str(exc).split())[:240]
            if isinstance(exc, DevelopmentAgentPackError):
                raise
            cause = cause or type(exc).__name__
            raise DevelopmentAgentPackError(
                "development_pack_specialist_failed",
                details={
                    "step": step,
                    "stage": stage,
                    "specialist": spec["label"],
                    "model": spec["id"],
                    "cause_type": type(exc).__name__,
                    "cause": cause,
                }) from exc
        if structured_output_schema is not None and step == 5:
            def parse_artifact_result(raw_result: dict[str, Any]) -> tuple[str, list[dict[str, str]], dict[str, Any]]:
                try:
                    payload = json.loads(raw_result.get("content") if isinstance(raw_result, dict) else "")
                except (TypeError, json.JSONDecodeError) as exc:
                    raise DevelopmentAgentPackError("development_pack_artifact_json_invalid") from exc
                if not isinstance(payload, dict) or not isinstance(payload.get("summary"), str):
                    raise DevelopmentAgentPackError("development_pack_artifact_payload_invalid")
                files = _normalize_artifact_files(
                    payload.get("files"), single_file_output, single_html_output
                )
                report = structured_output_validator(files) if structured_output_validator else {}
                if not isinstance(report, dict):
                    raise DevelopmentAgentPackError("development_pack_artifact_validator_invalid")
                if runtime_verifier is not None and artifact_validator.artifact_validation_is_acceptable(report):
                    runtime = runtime_verifier(files, messages=messages)
                    if not isinstance(runtime, dict):
                        raise DevelopmentAgentPackError("development_pack_artifact_runtime_verifier_invalid")
                    if runtime.get("status") == "unavailable" and runtime.get("required") is True:
                        raise DevelopmentAgentPackError(
                            "development_pack_browser_verifier_unavailable",
                            details={"runtime": runtime, "validation": report},
                        )
                    report = artifact_runtime_verifier.merge_runtime_report(report, runtime)
                elif runtime_verifier is not None:
                    report["runtime"] = {
                        "status": "skipped",
                        "reason": "static_validation_failed",
                    }
                return payload["summary"].strip()[:4000], files, report

            def parse_artifact_for_repair(
                raw_result: dict[str, Any]
            ) -> tuple[str, list[dict[str, str]], dict[str, Any]]:
                try:
                    return parse_artifact_result(raw_result)
                except DevelopmentAgentPackError as exc:
                    if not artifact_validator.is_artifact_repairable_error(exc.code):
                        raise
                    detail = {
                        "code": exc.code,
                        "details": exc.details if isinstance(exc.details, dict) else {},
                    }
                    finding = {
                        "severity": "error",
                        "code": "artifact_output_contract_invalid",
                        "detail": json.dumps(detail, ensure_ascii=False, default=str)[:1600],
                    }
                    return "", [], {
                        "status": "failed",
                        "error_count": 1,
                        "warning_count": 0,
                        "findings": [finding],
                        "files": [{
                            "filename": "<structured-output>",
                            "status": "failed",
                            "findings": [finding],
                        }],
                        "checks": {"structured_output": "failed"},
                        "parse_error": detail,
                    }

            artifact_summary, artifact_files, artifact_validation = parse_artifact_for_repair(result)
            initial_artifact_validation = artifact_validation
            repair_attempted = False
            if not artifact_validator.artifact_validation_is_acceptable(artifact_validation):
                repair_attempted = True
                if on_status:
                    on_status({
                        "step": step, "total": 5, "specialist": spec["label"],
                        "role": spec["role"], "model": spec["id"], "phase": "validating",
                        "message": "A validação encontrou inconsistências; o auditor está corrigindo o pacote antes da entrega.",
                    })
                findings = artifact_validation.get("findings")
                if not isinstance(findings, list):
                    findings = []
                else:
                    findings = list(findings)
                runtime_evidence = artifact_validation.get("runtime")
                if isinstance(runtime_evidence, dict) and runtime_evidence.get("status") == "failed":
                    findings.append({
                        "severity": "error",
                        "code": "browser_runtime_evidence",
                        "detail": json.dumps({
                            "checks": runtime_evidence.get("checks", {}),
                            "findings": runtime_evidence.get("findings", []),
                        }, ensure_ascii=False)[:2600],
                    })
                repair_feedback = artifact_validator.build_artifact_repair_feedback(
                    "development_pack_artifact_validation_failed", artifact_validation
                )
                compact_findings = json.dumps(repair_feedback, ensure_ascii=False)[:5000]
                repair_messages = [
                    *prompt,
                    {
                        "role": "user",
                        "content": (
                            "O pacote gerado foi reprovado pela validação estática ou pela execução isolada no navegador. "
                            "Gere novamente o PACOTE COMPLETO em JSON conforme o schema, corrigindo "
                            "todos os problemas abaixo. Não devolva patches, explicações ou trechos. "
                            "Preserve o pedido original e todos os requisitos.\nACHADOS:\n"
                            + compact_findings
                        ),
                    },
                ]
                try:
                    chat_context_budget.plan_chat_context(
                        repair_messages,
                        context_tokens=context_tokens,
                        output_tokens=effective_output_tokens,
                    )
                except chat_context_budget.ChatContextBudgetError as exc:
                    raise DevelopmentAgentPackError(
                        "development_pack_artifact_repair_context_exceeded",
                        details={"validation": artifact_validation},
                    ) from exc
                try:
                    repaired = generate(
                        spec["id"],
                        repair_messages,
                        options=opts,
                        format_schema=structured_output_schema,
                        timeout=timeout_per_model,
                        think=think,
                        on_chunk=activity,
                        keep_alive="30s" if after_generate is not None else 0,
                    )
                except Exception as exc:
                    cleanup_error = None
                    if after_generate is not None:
                        try:
                            after_generate(spec["id"])
                        except Exception as unload_exc:
                            cleanup_error = type(unload_exc).__name__
                    raise DevelopmentAgentPackError(
                        "development_pack_artifact_repair_failed",
                        details={
                            "cause_type": type(exc).__name__,
                            "cleanup_error": cleanup_error,
                            "validation": artifact_validation,
                        },
                    ) from exc
                if after_generate is not None:
                    try:
                        after_generate(spec["id"])
                    except Exception as exc:
                        raise DevelopmentAgentPackError(
                            "development_pack_artifact_repair_unload_failed",
                            details={"cause_type": type(exc).__name__},
                        ) from exc
                sampler.sample(force=True)
                result = repaired
                artifact_summary, artifact_files, artifact_validation = parse_artifact_for_repair(result)

            if not artifact_validator.artifact_validation_is_acceptable(artifact_validation):
                failure_details: dict[str, Any] = {
                    "validation": initial_artifact_validation if repair_attempted else artifact_validation,
                    "repair_attempted": repair_attempted,
                }
                if repair_attempted and artifact_validation != initial_artifact_validation:
                    failure_details["repair_validation"] = artifact_validation
                raise DevelopmentAgentPackError(
                    "development_pack_artifact_validation_failed",
                    details=failure_details,
                )
            structured_result = {
                "summary": artifact_summary or f"{len(artifact_files)} arquivo(s) gerado(s).",
                "files": artifact_files,
                "file_count": len(artifact_files),
                "validation": artifact_validation,
                "single_file": single_file_output,
                "single_html": single_html_output,
                "repair_attempted": repair_attempted,
            }
            content = structured_result["summary"]
        else:
            content = _bounded(result.get("content") if isinstance(result, dict) else "", 12000)
        if not content:
            raise DevelopmentAgentPackError(
                "development_pack_empty_specialist_response",
                details={"specialist": spec["label"], "model": spec["id"]})
        previous.append((spec["label"], content))
        completed.append({
            "step": step, "specialist": spec["label"], "role": spec["role"],
            "model": spec["id"], "status": "completed",
            "gpu_options": gpu_options,
            "gpu_snapshot_before": gpu_before,
            "gpu_placement": placement,
            "gpu_telemetry": gpu_telemetry,
        })
        if on_status:
            offload = placement.get("gpu_offload_percent") if placement.get("available") is True else None
            busy_peak = gpu_telemetry.get("gpu_busy_peak_percent")
            if isinstance(offload, (int, float)):
                gpu_message = f" · offload do modelo em VRAM: {offload:.0f}%"
            elif gpu_before.get("detected") is True:
                gpu_message = " · GPU-first solicitado; offload real não informado pelo Ollama"
            else:
                gpu_message = " · GPU não detectada pelo sysfs; seleção automática do Ollama"
            vram_peak = gpu_telemetry.get("vram_peak_occupancy_percent")
            if isinstance(vram_peak, (int, float)):
                gpu_message += f" · VRAM ocupada no pico: {vram_peak:.0f}%"
            planned_vram = gpu_before.get("planned_additional_vram_bytes")
            if isinstance(planned_vram, int) and not isinstance(planned_vram, bool):
                gpu_message += f" · margem inicial até a meta: {planned_vram / (1024 ** 3):.1f} GiB"
            if isinstance(busy_peak, (int, float)):
                gpu_message += f" · atividade GPU no pico: {busy_peak:.0f}%"
            on_status({"step": step, "total": 5, "specialist": spec["label"],
                       "role": spec["role"], "model": spec["id"], "phase": "completed",
                       "gpu_placement": placement, "gpu_telemetry": gpu_telemetry,
                       "message": f"Etapa {step}/5 concluída · {spec['label']}{gpu_message}."})
    response = {
        "model": PACK_ID, "content": previous[-1][1],
        "backend": "IAlocal · Equipe de Desenvolvimento",
        "specialists": completed, "sequential_execution": True,
        "resident_model_limit": 1,
        "gpu_first_policy": True,
        "target_vram_occupancy_percent": gpu_resource_manager.TARGET_VRAM_OCCUPANCY_PERCENT,
    }
    if structured_result is not None:
        response.update(structured_result)
    return response
