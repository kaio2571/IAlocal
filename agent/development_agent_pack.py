"""Five sequential local specialists exposed as one virtual IAlocal Chat model."""
from __future__ import annotations
from collections.abc import Callable
from typing import Any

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


def _context(messages: list[dict[str, Any]]) -> str:
    parts = []
    for message in messages[-8:]:
        if not isinstance(message, dict) or message.get("role") not in {"user", "assistant"}:
            continue
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            role = "USUÁRIO" if message["role"] == "user" else "ASSISTENTE"
            parts.append(role + ":\n" + _bounded(content, 1800))
    return _bounded("\n\n".join(parts), 6200)


def _prompt(stage: str, instructions: str, context: str,
            previous: list[tuple[str, str]], previous_limit: int) -> list[dict[str, str]]:
    handoff = "\n\n".join(
        f"RESULTADO DE {name}:\n{_bounded(content, previous_limit)}"
        for name, content in previous
    )
    content = "SOLICITAÇÃO E CONTEXTO:\n" + context
    if handoff:
        content += "\n\nRESULTADOS DAS ETAPAS ANTERIORES:\n" + handoff
    content += "\n\nSUA ETAPA: " + stage + "\n" + instructions
    return [
        {"role": "system", "content": (
            "Você é um especialista da equipe de desenvolvimento do IAlocal. "
            "Respeite os requisitos explícitos e o escopo. Trabalhe na responsabilidade "
            "atribuída, não invente arquivos, APIs ou testes executados. Declare suposições."
        )},
        {"role": "user", "content": _bounded(content, 11500)},
    ]


@model_runtime_lifecycle.generation_leased
def run_pack(messages: list[dict[str, Any]], api_models: list[dict[str, Any]], *,
             generate: Callable[..., dict[str, Any]],
             on_status: Callable[[dict[str, Any]], None] | None = None,
             on_activity: Callable[[str | None], None] | None = None,
             think: bool = False, timeout_per_model: float = 240.0) -> dict[str, Any]:
    """Run the five agents serially; all Ollama calls request immediate unload."""
    if not isinstance(messages, list) or not messages or type(think) is not bool:
        raise DevelopmentAgentPackError("development_pack_invalid_conversation")
    installed_ids = {str(x.get("name") or "") for x in api_models if isinstance(x, dict)}
    missing = [s["id"] for s in MODEL_SPECS if s["id"] not in installed_ids]
    if missing:
        raise DevelopmentAgentPackError(
            "development_pack_models_missing", details={"missing_models": missing})
    context = _context(messages)
    if not context:
        raise DevelopmentAgentPackError("development_pack_invalid_conversation")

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
    previous: list[tuple[str, str]] = []
    completed: list[dict[str, Any]] = []
    for step, (spec_index, stage, output_tokens, prior_limit) in enumerate(_PIPELINE, 1):
        spec = MODEL_SPECS[spec_index]
        if on_status:
            on_status({"step": step, "total": 5, "specialist": spec["label"],
                       "role": spec["role"], "model": spec["id"], "phase": "starting",
                       "message": f"Especialista {step}/5 · {spec['label']} — {stage}."})
        opts: dict[str, Any] = {
            "num_ctx": CONTEXT_TOKENS, "num_predict": output_tokens, "temperature": 0.2}
        # The public community Nemotron preset targets 16 GB GPU. Keep it on CPU
        # until an AMD/Vulkan offload profile has passed physical validation.
        if spec_index == 2:
            opts["num_gpu"] = 0

        def activity(delta: str, metadata: dict[str, Any] | None) -> None:
            if on_activity:
                channel = metadata.get("channel") if isinstance(metadata, dict) else None
                on_activity(None if channel == "thinking" or not delta else delta)

        try:
            result = generate(
                spec["id"],
                _prompt(stage, instructions[step], context, previous, prior_limit),
                options=opts, timeout=timeout_per_model, think=think,
                on_chunk=activity, keep_alive=0,
            )
        except Exception as exc:
            if isinstance(exc, DevelopmentAgentPackError):
                raise
            cause = " ".join(str(exc).split())[:240] or type(exc).__name__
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
        content = _bounded(result.get("content") if isinstance(result, dict) else "", 12000)
        if not content:
            raise DevelopmentAgentPackError(
                "development_pack_empty_specialist_response",
                details={"specialist": spec["label"], "model": spec["id"]})
        previous.append((spec["label"], content))
        completed.append({"step": step, "specialist": spec["label"],
                          "role": spec["role"], "model": spec["id"], "status": "completed"})
        if on_status:
            on_status({"step": step, "total": 5, "specialist": spec["label"],
                       "role": spec["role"], "model": spec["id"], "phase": "completed",
                       "message": f"Etapa {step}/5 concluída · {spec['label']}."})
    return {
        "model": PACK_ID, "content": previous[-1][1],
        "backend": "IAlocal · Equipe de Desenvolvimento",
        "specialists": completed, "sequential_execution": True,
        "resident_model_limit": 1,
    }
