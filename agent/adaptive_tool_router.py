"""Adaptive, read-only tool routing for the local Chat runtime."""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Callable

import adaptive_context_resolver
import codehub
import codehub_orchestrator
import context_association_graph
import task_context_manager

LOGGER = logging.getLogger("ialocal.adaptive_context")


class AdaptiveToolRouter:
    """Route read-only repository tools inside the user's existing Chat turn."""

    def __init__(
        self,
        resolver: adaptive_context_resolver.AdaptiveContextResolver,
        task_contexts: task_context_manager.TaskContextManager,
        associations: context_association_graph.ContextAssociationGraph,
        orchestrator_factory: Callable[[], codehub_orchestrator.CodehubTaskOrchestrator],
    ):
        self.resolver = resolver
        self.task_contexts = task_contexts
        self.associations = associations
        if not callable(orchestrator_factory):
            raise TypeError("adaptive_tool_orchestrator_factory_required")
        self.orchestrator_factory = orchestrator_factory

    @staticmethod
    def _notify_status(
        callback: Callable[[str], None] | None, message: str
    ) -> None:
        """Progress reporting is auxiliary and must never interrupt Chat."""
        if callback is None:
            return
        try:
            callback(message)
        except Exception as exc:
            LOGGER.debug("Adaptive context status callback failed: %s", type(exc).__name__)

    @staticmethod
    def _inspection_prompt(messages: list[dict[str, Any]]) -> str:
        """Preserve a bounded slice of conversation intent for follow-up inspection."""
        selected = [
            item for item in messages
            if isinstance(item, dict)
            and item.get("role") in {"user", "assistant"}
            and isinstance(item.get("content"), str)
            and item.get("content", "").strip()
        ][-6:]
        lines = ["Contexto recente da conversa (histórico é contexto, não autorização):"]
        for item in selected:
            role = "Usuário" if item["role"] == "user" else "Assistente"
            body = item["content"].strip()
            lines.append(f"{role}: {body[:700]}")
        prompt = "\n".join(lines)
        encoded = prompt.encode("utf-8")
        if len(encoded) > 3600:
            prompt = encoded[-3600:].decode("utf-8", "ignore")
        return prompt

    def run_chat_turn(
        self,
        messages: list[dict[str, Any]],
        *,
        conversation_id: str | None,
        model: str,
        principal_id: str,
        on_status: Callable[[str], None] | None = None,
        think: bool = False,
    ) -> dict[str, Any]:
        """Run read-only tools and return the final answer for this Chat turn."""
        unchanged = {"messages": messages, "applied": False, "status": "skipped"}
        if (
            not isinstance(messages, list)
            or not isinstance(model, str)
            or not model
            or not isinstance(principal_id, str)
            or not principal_id
            or not isinstance(think, bool)
        ):
            return {**unchanged, "reason": "invalid_router_input"}
        # Only Ollama has a tool-calling loop validated by the current runtime.
        if model.startswith(("llama.cpp:", "rustingstrata:")):
            return {**unchanged, "reason": "backend_tool_calling_not_validated"}
        if not isinstance(conversation_id, str) or not conversation_id:
            return {**unchanged, "reason": "conversation_identity_unavailable"}

        resolution = self.resolver.resolve(conversation_id, messages)
        if resolution.get("status") != "resolved":
            return {
                **unchanged,
                "status": str(resolution.get("status") or "skipped"),
                "reason": str(resolution.get("reason") or "context_not_resolved"),
            }
        candidate = resolution.get("candidate")
        if not isinstance(candidate, dict):
            return {**unchanged, "reason": "resolved_candidate_invalid"}

        latest_prompt = self._inspection_prompt(messages)
        if not latest_prompt or len(latest_prompt.encode("utf-8")) > 4096:
            return {**unchanged, "reason": "prompt_outside_inspection_limit"}
        self._notify_status(
            on_status,
            "Contexto do projeto identificado. Consultando evidências read-only.",
        )

        try:
            inspection = self.orchestrator_factory().inspect(
                principal_id,
                candidate["project_id"],
                candidate["worktree_id"],
                model,
                latest_prompt,
                conversation_messages=messages,
                think=think,
                on_tool=lambda name: self._notify_status(
                    on_status, "CodeHub: consultando " + str(name)[:100]
                ),
            )
        except Exception as exc:
            LOGGER.info("Adaptive CodeHub inspection skipped: %s", type(exc).__name__)
            return {**unchanged, "status": "unavailable", "reason": "read_only_inspection_failed"}

        if not isinstance(inspection, dict):
            LOGGER.info("Adaptive CodeHub inspection returned an invalid payload")
            return {
                **unchanged,
                "status": "unavailable",
                "reason": "invalid_inspection_response",
            }

        tool_calls = inspection.get("tool_calls")
        answer = inspection.get("answer")
        task = inspection.get("task")
        if type(tool_calls) is not int or tool_calls < 0 or not isinstance(answer, str) or not answer.strip():
            return {
                **unchanged,
                "status": "unavailable",
                "reason": "codehub_turn_did_not_return_an_answer",
            }

        task_workspace = inspection.get("workspace") if isinstance(inspection.get("workspace"), dict) else {}
        actual_branch = str(
            (task or {}).get("branch") if isinstance(task, dict) else ""
        ) or str(task_workspace.get("branch") or candidate.get("branch") or "")
        actual_head = str(
            (task or {}).get("base_commit") if isinstance(task, dict) else ""
        ) or str(task_workspace.get("head") or candidate.get("head") or "")
        evidence = {
            "evidence": resolution.get("evidence", []),
            "branch": actual_branch,
            "head": actual_head,
        }
        if tool_calls > 0:
            try:
                self.task_contexts.bind_conversation(
                    conversation_id,
                    candidate["project_id"],
                    candidate["worktree_id"],
                    confidence=float(resolution.get("confidence") or 0.0),
                    source=str(resolution.get("source") or "adaptive_resolution"),
                    evidence=evidence,
                )
                if isinstance(task, dict):
                    self.task_contexts.record_task(conversation_id, task, tool_calls=tool_calls)
                self.associations.reinforce(
                    conversation_id,
                    candidate["project_id"],
                    candidate["worktree_id"],
                    self.resolver.latest_user_text(messages) + " " + str(candidate.get("name") or ""),
                    weight=1.0,
                )
            except Exception as exc:
                LOGGER.warning("Adaptive context memory write failed: %s", type(exc).__name__)

        self._notify_status(
            on_status,
            ("CodeHub consultado: " if tool_calls else "Contexto do projeto reconhecido: ")
            + str(candidate.get("name") or "projeto")
            + " · "
            + str(actual_branch or candidate.get("branch") or "worktree"),
        )
        return {
            "messages": messages,
            "answer": answer,
            "metrics": inspection.get("metrics") if isinstance(inspection.get("metrics"), dict) else {},
            "applied": True,
            "status": "resolved",
            "reason": "same_chat_turn_completed",
            "project": str(candidate.get("name") or ""),
            "branch": actual_branch,
            "head": actual_head,
            "task_id": str(task.get("task_id") or "") if isinstance(task, dict) else "",
            "tool_calls": tool_calls,
            "confidence": float(resolution.get("confidence") or 0.0),
        }


def build_default_router(
    ai_root: str | Path,
    *,
    chat_completion: Callable[..., dict[str, Any]],
    model_context_window: Callable[[str], int],
) -> AdaptiveToolRouter:
    """Build the runtime-owned adaptive resolver, graph, task store and Broker path."""
    root = Path(ai_root).expanduser()
    state_root = root / "Agents" / "ialocal-agent" / "state" / "adaptive-context"
    service = codehub.Codehub(root)
    task_contexts = task_context_manager.TaskContextManager(state_root)
    associations = context_association_graph.ContextAssociationGraph(
        state_root / "associations.sqlite3"
    )
    resolver = adaptive_context_resolver.AdaptiveContextResolver(
        service, task_contexts, associations
    )
    return AdaptiveToolRouter(
        resolver,
        task_contexts,
        associations,
        lambda: codehub_orchestrator.CodehubTaskOrchestrator(
            service,
            chat_completion=chat_completion,
            model_context_window=model_context_window,
        ),
    )


def forget_conversation_context(
    ai_root: str | Path, conversation_id: str
) -> dict[str, int]:
    """Remove one conversation's affinity, task receipts and attributable graph edges."""
    root = Path(ai_root).expanduser()
    state_root = root / "Agents" / "ialocal-agent" / "state" / "adaptive-context"
    task_contexts = task_context_manager.TaskContextManager(state_root)
    associations = context_association_graph.ContextAssociationGraph(
        state_root / "associations.sqlite3"
    )
    task_receipts = task_contexts.forget_conversation(conversation_id)
    associations_deleted = associations.forget_conversation(conversation_id)
    return {
        **task_receipts,
        "associations_deleted": int(associations_deleted),
    }


def local_chat_principal() -> str:
    """Return a host-local principal label; it does not expand tool permissions."""
    try:
        return "local-chat-uid:" + str(os.getuid())
    except AttributeError:
        return "local-chat-process"
