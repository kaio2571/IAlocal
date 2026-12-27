"""Resolve a safe CodeHub workspace from conversation and project evidence."""
from __future__ import annotations

import re
import unicodedata
from typing import Any

import context_association_graph
import task_context_manager

MIN_CONTEXT_CONFIDENCE = 0.72
MAX_PROJECTS_TO_SCAN = 4
MAX_WORKTREES_PER_PROJECT = 3

_DEVELOPMENT_SIGNALS = re.compile(
    r"\b(codehub|repositor(?:io|y)|projeto|c[oó]digo|arquivo(?:s)?|"
    r"m[oó]dulo(?:s)?|implementa[cç][aã]o|classe|fun[cç][aã]o|bug|"
    r"depura[cç][aã]o|refatora[cç][aã]o|pull request|merge|branch|commit|"
    r"diff|git|ci|testes? do projeto|test suite|stack trace|traceback|"
    r"rag|recupera[cç][aã]o|documenta[cç][aã]o|arquitetura|context engine|knowledge base|"
    r"integra[cç][aã]o|sincroniza[cç][aã]o|endpoint|api|runtime|frontend|backend|"
    r"pipeline|workflow|compila[cç][aã]o|build|deploy|"
    r"\.py|\.rs|\.js|\.ts|\.toml|\.yaml|\.yml)\b",
    re.IGNORECASE,
)
_CONTINUATION_SIGNALS = re.compile(
    r"\b(continue|continua|continuar|e agora|isso|esse projeto|nesse projeto|"
    r"a partir disso|explique melhor|detalhe|corrija|corrige|corrigir|"
    r"conserte|consertar|arrume|arrumar|modifique|modificar|altere|alterar|"
    r"ajuste|ajustar|revise|revisar|implemente|implementar|integre|integrar|"
    r"sincronize|sincronizar|otimize|otimizar|teste|testar|valide|validar|"
    r"erros?|falhas?|problemas?|bugs?|quebrou|falhando|nao funciona|não funciona|"
    r"investigue|investigar|analise|analisar|qual o proximo|pr[oó]ximo passo)\b",
    re.IGNORECASE,
)


_PROJECT_OVERVIEW_SIGNALS = re.compile(
    r"\b(voce sabe|sabe o que|o que e|oque e|me fale|fale sobre|"
    r"explique|descreva|apresente|conceito|capacidades|estrutura|"
    r"arquitetura|componentes|responsabilidades|objetivo|finalidade)\b",
    re.IGNORECASE,
)

_LOCAL_REFERENCE_SIGNALS = re.compile(
    r"\b(?:meu|minha|nosso|nossa|este|esta|esse|essa|neste|nessa|nesse|"
    r"deste|dessa|do|da|no|na|o|a)\s+(?:projeto|repositorio|c[oó]digo|"
    r"arquivo|m[oó]dulo|branch|commit|diff|rag|documenta[cç][aã]o|arquitetura)\b"
    r"|\b(?:repo|reposit[oó]rio|project)\s+[\w.-]+\b"
    r"|\b[\w./-]+\.(?:py|rs|js|ts|toml|json|ya?ml|html|css)\b"
    r"|\b(?:codehub|ialocal)\b",
    re.IGNORECASE,
)


def _normalize(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    return "".join(char for char in normalized if not unicodedata.combining(char)).lower()


def _project_mention_matches(
    projects: list[dict[str, Any]], text: str
) -> list[dict[str, Any]]:
    """Resolve explicit @project mentions, preferring the longest registered label.

    Project and root-directory labels both work. Spaces, dots, underscores and
    hyphens are interchangeable inside a mention, while word boundaries prevent
    matching a project name as a substring of a larger identifier.
    """
    matches: list[tuple[int, int, dict[str, Any]]] = []
    for project in projects:
        if not isinstance(project, dict):
            continue
        labels = {
            str(project.get("name") or "").strip(),
            str(project.get("root_path") or "").rstrip("/").split("/")[-1].strip(),
        }
        for label in labels:
            normalized = _normalize(label)
            tokens = re.findall(r"[a-z0-9]+", normalized)
            if not tokens or len("".join(tokens)) < 3:
                continue
            separators = r"[\\s._-]+"
            pattern = (
                r"(?<![\\w@])@"
                + separators.join(re.escape(token) for token in tokens)
                + r"(?![\\w-])"
            )
            for match in re.finditer(pattern, text):
                matches.append((match.start(), match.end(), project))

    if not matches:
        return []

    # When "@Alpha IAlocal" could also match "@Alpha", retain only the
    # longest registered label beginning at that same mention position.
    longest_by_start: dict[int, int] = {}
    for start, end, _project in matches:
        longest_by_start[start] = max(end, longest_by_start.get(start, 0))

    selected: list[dict[str, Any]] = []
    seen: set[str] = set()
    for start, end, project in matches:
        if end != longest_by_start[start]:
            continue
        identity = str(project.get("project_id") or "")
        if not identity:
            identity = str(id(project))
        if identity not in seen:
            seen.add(identity)
            selected.append(project)
    return selected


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
    def _candidate_worktrees(
        service: Any,
        project: dict[str, Any],
        *,
        preferred_worktree_id: str | None = None,
        normalized_text: str = "",
    ) -> list[dict[str, Any]]:
        project_id = str(project.get("project_id") or "")
        if not project_id:
            return []

        if preferred_worktree_id:
            # A conversation binding is already a precise workspace reference:
            # validate just that worktree instead of enumerating every project.
            snapshots = [
                (preferred_worktree_id, service.project(project_id, preferred_worktree_id))
            ]
        else:
            snapshot = service.project(project_id)
            managed = snapshot.get("managed_worktrees")
            if not isinstance(managed, list):
                return []
            development = [
                item for item in managed
                if isinstance(item, dict)
                and item.get("purpose") == "development"
                and isinstance(item.get("worktree_id"), str)
                and item.get("worktree_id")
            ]
            branch_matches = [
                item for item in development
                if normalized_text
                and _normalize(str(item.get("branch_name") or "")) in normalized_text
            ]
            if branch_matches:
                development = branch_matches
                worktree_inventory_truncated = (
                    len(branch_matches) > MAX_WORKTREES_PER_PROJECT
                )
            else:
                worktree_inventory_truncated = len(development) > MAX_WORKTREES_PER_PROJECT
            snapshots = [
                (item["worktree_id"], service.project(project_id, item["worktree_id"]))
                for item in development[:MAX_WORKTREES_PER_PROJECT]
            ]

        candidates: list[dict[str, Any]] = []
        for worktree_id, selected in snapshots:
            workspace = selected.get("workspace") if isinstance(selected, dict) else None
            git = selected.get("git") if isinstance(selected, dict) else None
            if not isinstance(workspace, dict) or not isinstance(git, dict):
                continue
            branch = str(workspace.get("branch_name") or "")
            changes = git.get("changes")
            if (
                workspace.get("worktree_id") != worktree_id
                or workspace.get("purpose") != "development"
                or workspace.get("is_original_checkout") is not False
                or not branch
                or branch.casefold() in {"main", "master"}
                or not isinstance(changes, list)
                or changes
            ):
                continue
            selected_project = selected.get("project")
            selected_name = (
                selected_project.get("name")
                if isinstance(selected_project, dict)
                else None
            ) or project.get("name") or ""
            selected_root = (
                selected_project.get("root_path")
                if isinstance(selected_project, dict)
                else None
            ) or project.get("root_path") or ""
            candidates.append({
                "worktree_inventory_truncated": (
                    worktree_inventory_truncated if not preferred_worktree_id else False
                ),
                "project_id": project_id,
                "worktree_id": worktree_id,
                "name": str(selected_name),
                "root_path": str(selected_root),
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
        latest_normalized = _normalize(latest)
        binding = None
        if isinstance(conversation_id, str) and conversation_id:
            try:
                binding = self.task_contexts.get_binding(conversation_id)
            except ValueError:
                return {"status": "skipped", "reason": "invalid_conversation_id"}

        combined = " ".join(user_texts)
        normalized_text = _normalize(combined)
        latest_compact = re.sub(r"[^a-z0-9]", "", latest_normalized)
        combined_compact = re.sub(r"[^a-z0-9]", "", normalized_text)

        # Resolve registered project names before deciding whether this turn
        # belongs to the local codebase. This supports natural aliases such as
        # "IA Local" for a registered project named "IAlocal".
        try:
            listed = self.codehub.list_projects()
            projects = listed.get("projects") if isinstance(listed, dict) else None
            if not isinstance(projects, list):
                return {"status": "unavailable", "reason": "project_inventory_invalid"}
        except Exception:
            return {"status": "unavailable", "reason": "project_inventory_unavailable"}

        def project_matches(project: dict[str, Any], text: str, compact: str) -> bool:
            name = str(project.get("name") or "")
            root_name = str(project.get("root_path") or "").rstrip("/").split("/")[-1]
            normalized_name = _normalize(name)
            normalized_root = _normalize(root_name)
            compact_name = re.sub(r"[^a-z0-9]", "", normalized_name)
            compact_root = re.sub(r"[^a-z0-9]", "", normalized_root)
            return bool(
                (len(normalized_name) >= 3 and normalized_name in text)
                or (len(normalized_root) >= 3 and normalized_root in text)
                or (len(compact_name) >= 4 and compact_name in compact)
                or (len(compact_root) >= 4 and compact_root in compact)
            )

        latest_project_matches = [
            item for item in projects
            if isinstance(item, dict)
            and project_matches(item, latest_normalized, latest_compact)
        ]
        historical_project_matches = [
            item for item in projects
            if isinstance(item, dict)
            and project_matches(item, normalized_text, combined_compact)
        ]
        mentioned_projects = _project_mention_matches(projects, latest_normalized)
        if len(mentioned_projects) > 1:
            return {
                "status": "ambiguous",
                "reason": "multiple_explicit_project_mentions",
                "candidate_count": len(mentioned_projects),
            }
        # A direct mention takes precedence over fuzzy substring matches such
        # as "Alpha" also matching "Alpha IAlocal".
        explicit_project_matches = mentioned_projects or latest_project_matches
        project_knowledge_intent = bool(
            _PROJECT_OVERVIEW_SIGNALS.search(latest_normalized)
            and explicit_project_matches
        )
        explicit_intent = bool(
            mentioned_projects
            or (
                _DEVELOPMENT_SIGNALS.search(latest)
                and _LOCAL_REFERENCE_SIGNALS.search(latest)
            )
            or project_knowledge_intent
        )
        component_followup = bool(re.search(
            r"\b(codehub|rag|launcher|runtime|chat|mem[oó]ria|memoria|"
            r"roteador|orquestrador|retrieval|tool calling)\b",
            latest_normalized,
            re.IGNORECASE,
        ))
        if component_followup and historical_project_matches:
            explicit_intent = True
        continuation = bool(
            _CONTINUATION_SIGNALS.search(latest) or component_followup
        )
        if not explicit_intent and not (binding and continuation):
            return {"status": "skipped", "reason": "no_development_intent"}

        # Preserve an established conversation binding, unless the current
        # user turn explicitly names a different registered project.
        if binding:
            bound_project = next((
                item for item in projects
                if isinstance(item, dict)
                and item.get("project_id") == binding["project_id"]
            ), None)
            names_different_project = any(
                item.get("project_id") != binding["project_id"]
                for item in explicit_project_matches
            )
            if bound_project is not None and not names_different_project:
                try:
                    pinned = self._candidate_worktrees(
                        self.codehub,
                        bound_project,
                        preferred_worktree_id=str(binding.get("worktree_id") or ""),
                    )
                except Exception:
                    pinned = []
                if pinned:
                    stored_evidence = binding.get("evidence")
                    stored_branch = (
                        stored_evidence.get("branch")
                        if isinstance(stored_evidence, dict)
                        else None
                    )
                    branch_unchanged = (
                        not stored_branch or pinned[0].get("branch") == stored_branch
                    )
                    if branch_unchanged:
                        return {
                            "status": "resolved",
                            "candidate": pinned[0],
                            "confidence": max(0.98, float(binding.get("confidence") or 0.0)),
                            "source": "conversation_affinity",
                            "evidence": ["persistent_conversation_binding"],
                        }
            self.task_contexts.clear_binding(conversation_id)
            binding = None
            if continuation and not explicit_intent and not names_different_project:
                return {
                    "status": "unavailable",
                    "reason": "bound_workspace_no_longer_safe",
                }

        # Match project labels before starting Git subprocesses. If the user
        # names a project/repository, only inspect matching projects.
        # A project explicitly named in the current turn overrides historical
        # mentions; otherwise prior turns can disambiguate a generic follow-up.
        named_projects = explicit_project_matches or historical_project_matches
        if named_projects:
            projects_to_scan = named_projects
            inventory_truncated = False
        elif len(projects) > MAX_PROJECTS_TO_SCAN:
            # Do not launch Git subprocesses against an arbitrary subset when
            # the project inventory is too large and no project was identified.
            return {
                "status": "ambiguous",
                "reason": "project_inventory_truncated",
                "candidate_count": len(projects),
            }
        else:
            projects_to_scan = [
                item for item in projects[:MAX_PROJECTS_TO_SCAN]
                if isinstance(item, dict)
            ]
            inventory_truncated = False

        candidates: list[dict[str, Any]] = []
        for project in projects_to_scan:
            try:
                candidates.extend(
                    self._candidate_worktrees(
                        self.codehub, project, normalized_text=normalized_text
                    )
                )
            except Exception:
                # A stale/unavailable project is not a candidate and cannot block Chat.
                continue

        if not candidates:
            # Project RAG is read-only over committed HEAD and may work even
            # without a clean, managed development worktree. No CodeHub tools
            # are enabled for this snapshot-only candidate.
            if len(projects_to_scan) == 1 and (
                explicit_intent or project_knowledge_intent or binding
            ):
                project = projects_to_scan[0]
                try:
                    snapshot = self.codehub.project(str(project.get("project_id") or ""))
                    project_info = snapshot.get("project") if isinstance(snapshot, dict) else None
                    workspace_info = snapshot.get("workspace") if isinstance(snapshot, dict) else None
                    git_info = snapshot.get("git") if isinstance(snapshot, dict) else None
                    if not all(isinstance(value, dict) for value in (
                        project_info, workspace_info, git_info
                    )):
                        raise ValueError("project_snapshot_invalid")
                    head = str(git_info.get("head") or "")
                    root_path = str(project_info.get("root_path") or "")
                    if not re.fullmatch(r"[a-f0-9]{40,64}", head) or not root_path:
                        raise ValueError("project_snapshot_identity_invalid")
                    return {
                        "status": "resolved",
                        "candidate": {
                            "project_id": str(
                                project_info.get("project_id")
                                or project.get("project_id") or ""
                            ),
                            "name": str(
                                project_info.get("name") or project.get("name") or ""
                            ),
                            "root_path": root_path,
                            "worktree_id": None,
                            "branch": str(
                                workspace_info.get("branch_name")
                                or git_info.get("branch") or ""
                            ),
                            "head": head,
                            "project_snapshot_only": True,
                        },
                        "confidence": 0.90,
                        "source": "registered_project_head_snapshot",
                        "evidence": ["registered_project", "committed_git_head_only"],
                    }
                except Exception:
                    pass
            return {"status": "unavailable", "reason": "no_clean_development_worktree"}

        # A truncated inventory cannot support a reliable automatic choice.
        if inventory_truncated:
            return {
                "status": "ambiguous",
                "reason": "project_inventory_truncated",
                "candidate_count": len(candidates),
            }
        if any(item.get("worktree_inventory_truncated") for item in candidates):
            return {
                "status": "ambiguous",
                "reason": "worktree_inventory_truncated",
                "candidate_count": len(candidates),
            }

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
            direct_root = bool(root_name and len(_normalize(root_name)) >= 3 and _normalize(root_name) in normalized_text)
            direct_branch = bool(branch and _normalize(branch) in normalized_text)
            lexical = 0.99 if direct_name or direct_root or direct_branch else min(0.82, overlap * 0.82)
            learned = self.associations.score(
                conversation_id, candidate["project_id"], candidate["worktree_id"], terms
            )
            score = max(lexical, learned)
            evidence: list[str] = []
            if direct_name:
                evidence.append("project_name_mentioned")
            if direct_root:
                evidence.append("repository_directory_mentioned")
            if direct_branch:
                evidence.append("development_branch_mentioned")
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
