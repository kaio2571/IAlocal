"""Resolve a safe CodeHub workspace from conversation and project evidence."""
from __future__ import annotations

import re
import unicodedata
from typing import Any

import context_association_graph
import task_context_manager

MIN_CONTEXT_CONFIDENCE = 0.72
MAX_PROJECTS_TO_SCAN = 24
MAX_WORKTREES_PER_PROJECT = 6

_DEVELOPMENT_SIGNALS = re.compile(
    r"\b(codehub|repositor(?:io|y)|projeto|c[oó]digo|arquivo(?:s)?|"
    r"m[oó]dulo(?:s)?|implementa[cç][aã]o|classe|fun[cç][aã]o|bug|"
    r"depura[cç][aã]o|refatora[cç][aã]o|pull request|merge|branch|commit|"
    r"diff|git|ci|testes? do projeto|test suite|stack trace|traceback|"
    r"\.py|\.rs|\.js|\.ts|\.toml|\.yaml|\.yml)\b",
    re.IGNORECASE,
)
_CONTINUATION_SIGNALS = re.compile(
    r"\b(continue|continua|continuar|e agora|isso|esse projeto|nesse projeto|"
    r"a partir disso|explique melhor|detalhe|corrija|corrigir|investigue|"
    r"investigar|analise|analisar|qual o proximo|pr[oó]ximo passo)\b",
    re.IGNORECASE,
)


_LOCAL_REFERENCE_SIGNALS = re.compile(
    r"\b(?:meu|minha|nosso|nossa|este|esta|esse|essa|neste|nessa|nesse|"
    r"deste|dessa|do|da|no|na|o|a)\s+(?:projeto|repositorio|c[oó]digo|"
    r"arquivo|m[oó]dulo|branch|commit|diff)\b"
    r"|\b(?:repo|reposit[oó]rio|project)\s+[\w.-]+\b"
    r"|\b[\w./-]+\.(?:py|rs|js|ts|toml|json|ya?ml|html|css)\b"
    r"|\b(?:codehub|ialocal)\b",
    re.IGNORECASE,
)


def _normalize(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    return "".join(char for char in normalized if not unicodedata.combining(char)).lower()


def _user_texts(messages: list[dict[str, Any]], limit: int = 8) -> list[str]:
    selected = [
        item.get("content", "")
        for item in messages
        if isinstance(item, dict)
        and item.get("role") == "user"
        and isinstance(item.get("content"), str)
    ]
    return [value[-6000:] for value in selected[-limit:]]


class AdaptiveContextResolver:
    """Select only a uniquely supported, clean development worktree.

    Conversation affinity and learned associations rank candidates; they never
    grant capabilities. Dirty, original, missing and ambiguous worktrees are
    excluded before any tool orchestration can start.
    """

    def __init__(
        self,
        codehub_service: Any,
        task_contexts: task_context_manager.TaskContextManager,
        associations: context_association_graph.ContextAssociationGraph,
        *,
        minimum_confidence: float = MIN_CONTEXT_CONFIDENCE,
    ):
        self.codehub = codehub_service
        self.task_contexts = task_contexts
        self.associations = associations
        if (
            isinstance(minimum_confidence, bool)
            or not isinstance(minimum_confidence, (int, float))
            or not 0.5 <= minimum_confidence <= 1.0
        ):
            raise ValueError("adaptive_context_invalid_confidence")
        self.minimum_confidence = float(minimum_confidence)

    @staticmethod
    def latest_user_text(messages: list[dict[str, Any]]) -> str:
        values = _user_texts(messages, limit=1)
        return values[-1] if values else ""

    @staticmethod
    def _candidate_worktrees(service: Any, project: dict[str, Any]) -> list[dict[str, Any]]:
        project_id = str(project.get("project_id") or "")
        if not project_id:
            return []
        snapshot = service.project(project_id)
        managed = snapshot.get("managed_worktrees")
        if not isinstance(managed, list):
            return []
        candidates: list[dict[str, Any]] = []
        for worktree in managed[:MAX_WORKTREES_PER_PROJECT]:
            if not isinstance(worktree, dict) or worktree.get("purpose") != "development":
                continue
            worktree_id = worktree.get("worktree_id")
            if not isinstance(worktree_id, str) or not worktree_id:
                continue
            selected = service.project(project_id, worktree_id)
            workspace = selected.get("workspace") if isinstance(selected, dict) else None
            git = selected.get("git") if isinstance(selected, dict) else None
            if not isinstance(workspace, dict) or not isinstance(git, dict):
                continue
            branch = str(workspace.get("branch_name") or "")
            if (
                workspace.get("worktree_id") != worktree_id
                or workspace.get("purpose") != "development"
                or workspace.get("is_original_checkout") is not False
                or not branch
                or branch in {"main", "master"}
                or git.get("changes")
            ):
                continue
            candidates.append({
                "project_id": project_id,
                "worktree_id": worktree_id,
                "name": str((selected.get("project") or {}).get("name") or project.get("name") or ""),
                "root_path": str((selected.get("project") or {}).get("root_path") or project.get("root_path") or ""),
                "branch": branch,
                "head": str(git.get("head") or ""),
                "workspace": workspace,
            })
        return candidates

    def resolve(self, conversation_id: str | None, messages: list[dict[str, Any]]) -> dict[str, Any]:
        """Return a candidate only when intent and workspace evidence are sufficient."""
        if not isinstance(messages, list):
            return {"status": "skipped", "reason": "invalid_messages"}
        user_texts = _user_texts(messages)
        if not user_texts:
            return {"status": "skipped", "reason": "no_user_message"}
        latest = user_texts[-1]
        binding = None
        if isinstance(conversation_id, str) and conversation_id:
            try:
                binding = self.task_contexts.get_binding(conversation_id)
            except ValueError:
                return {"status": "skipped", "reason": "invalid_conversation_id"}

        combined = " ".join(user_texts)
        normalized_text = _normalize(combined)
        # Only the current user turn can start a new CodeHub inspection.
        # Earlier turns disambiguate projects but cannot force repository access
        # for an unrelated question later in the same conversation.
        explicit_intent = bool(
            _DEVELOPMENT_SIGNALS.search(latest)
            and _LOCAL_REFERENCE_SIGNALS.search(latest)
        )
        continuation = bool(_CONTINUATION_SIGNALS.search(latest))
        if not explicit_intent and not (binding and continuation):
            return {"status": "skipped", "reason": "no_development_intent"}

        try:
            listed = self.codehub.list_projects()
            projects = listed.get("projects") if isinstance(listed, dict) else None
            if not isinstance(projects, list):
                return {"status": "unavailable", "reason": "project_inventory_invalid"}
        except Exception:
            return {"status": "unavailable", "reason": "project_inventory_unavailable"}

        candidates: list[dict[str, Any]] = []
        for project in projects[:MAX_PROJECTS_TO_SCAN]:
            if not isinstance(project, dict):
                continue
            try:
                candidates.extend(self._candidate_worktrees(self.codehub, project))
            except Exception:
                # A stale/unavailable project is not a candidate and cannot block Chat.
                continue

        if not candidates:
            if binding and isinstance(conversation_id, str):
                self.task_contexts.clear_binding(conversation_id)
            return {"status": "unavailable", "reason": "no_clean_development_worktree"}

        if binding:
            pinned = next((
                item for item in candidates
                if item["project_id"] == binding["project_id"]
                and item["worktree_id"] == binding["worktree_id"]
            ), None)
            if pinned is not None:
                return {
                    "status": "resolved",
                    "candidate": pinned,
                    "confidence": max(0.98, float(binding.get("confidence") or 0.0)),
                    "source": "conversation_affinity",
                    "evidence": ["persistent_conversation_binding"],
                }
            self.task_contexts.clear_binding(conversation_id)

        terms = context_association_graph.normalize_terms(combined)
        ranked: list[tuple[float, dict[str, Any], list[str]]] = []
        for candidate in candidates:
            name = str(candidate.get("name") or "")
            root_name = str(candidate.get("root_path") or "").rstrip("/").split("/")[-1]
            branch = str(candidate.get("branch") or "")
            labels = " ".join((name, root_name, branch))
            label_terms = set(context_association_graph.normalize_terms(labels))
            overlap = len(label_terms.intersection(terms)) / max(1, len(label_terms))
            direct_name = bool(name and len(_normalize(name)) >= 3 and _normalize(name) in normalized_text)
            direct_root = bool(root_name and len(root_name) >= 3 and _normalize(root_name) in normalized_text)
            lexical = 0.99 if direct_name or direct_root else min(0.82, overlap * 0.82)
            learned = self.associations.score(
                conversation_id, candidate["project_id"], candidate["worktree_id"], terms
            )
            score = max(lexical, learned)
            evidence: list[str] = []
            if direct_name:
                evidence.append("project_name_mentioned")
            if direct_root:
                evidence.append("repository_directory_mentioned")
            if overlap:
                evidence.append("project_or_branch_terms_matched")
            if learned > 0:
                evidence.append("learned_association")
            ranked.append((score, candidate, evidence))

        ranked.sort(key=lambda item: item[0], reverse=True)
        if len(ranked) == 1:
            score, candidate, evidence = ranked[0]
            confidence = max(0.78, score)
            source = "single_safe_workspace" if not evidence else "evidence_match"
        else:
            score, candidate, evidence = ranked[0]
            next_score = ranked[1][0]
            gap = score - next_score
            if score < self.minimum_confidence or gap < 0.16:
                return {
                    "status": "ambiguous",
                    "reason": "workspace_candidates_not_distinguishable",
                    "candidate_count": len(ranked),
                    "confidence": score,
                }
            confidence = score
            source = "evidence_match"

        if confidence < self.minimum_confidence:
            return {
                "status": "ambiguous",
                "reason": "context_confidence_below_threshold",
                "candidate_count": len(ranked),
                "confidence": confidence,
            }
        return {
            "status": "resolved",
            "candidate": candidate,
            "confidence": min(1.0, confidence),
            "source": source,
            "evidence": evidence or ["only_one_safe_development_workspace"],
        }
