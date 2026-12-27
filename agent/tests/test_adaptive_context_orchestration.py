from __future__ import annotations

import stat
import tempfile
import unittest
from unittest import mock
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import adaptive_context_resolver
import adaptive_tool_router
import context_association_graph
import task_context_manager
import ialocal_agent as agent


class FakeCodehub:
    def __init__(self, projects):
        self._projects = projects
        self.list_projects_calls = 0
        self.project_calls = []

    def list_projects(self):
        self.list_projects_calls += 1
        return {"projects": [
            {"project_id": item["project_id"], "name": item["name"], "root_path": item["root_path"]}
            for item in self._projects
        ]}

    def project(self, project_id, worktree_id=None):
        self.project_calls.append((project_id, worktree_id))
        project = next(item for item in self._projects if item["project_id"] == project_id)
        if worktree_id is None:
            return {
                "project": {
                    "project_id": project["project_id"],
                    "name": project["name"],
                    "root_path": project["root_path"],
                },
                "managed_worktrees": [{
                    "worktree_id": project["worktree_id"],
                    "purpose": "development",
                    "branch_name": project["branch"],
                }],
            }
        if worktree_id != project["worktree_id"]:
            raise KeyError("worktree_not_found")
        return {
            "project": {
                "project_id": project["project_id"],
                "name": project["name"],
                "root_path": project["root_path"],
            },
            "workspace": {
                "worktree_id": worktree_id,
                "purpose": "development",
                "is_original_checkout": False,
                "branch_name": project["branch"],
            },
            "git": {
                "head": project.get("head", "a" * 40),
                "changes": [{"path": "dirty.py"}] if project.get("dirty") else [],
            },
        }


def make_project(project_id="project-alpha", name="Alpha IAlocal", **overrides):
    value = {
        "project_id": project_id,
        "name": name,
        "root_path": "/srv/projects/" + name.lower().replace(" ", "-"),
        "worktree_id": "worktree-" + project_id,
        "branch": "development/adaptive-context",
        "head": "a" * 40,
        "dirty": False,
    }
    value.update(overrides)
    return value


class AdaptiveContextStorageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def test_task_context_binding_persists_and_expires(self):
        manager = task_context_manager.TaskContextManager(self.root / "state")
        manager.bind_conversation(
            "conversation-1",
            "project-1",
            "worktree-1",
            confidence=0.91,
            source="evidence_match",
            evidence={"matched": ["project_name"]},
            ttl_seconds=120,
            now=1000,
        )
        reopened = task_context_manager.TaskContextManager(self.root / "state")
        binding = reopened.get_binding("conversation-1", now=1050)
        self.assertEqual(binding["project_id"], "project-1")
        self.assertEqual(binding["worktree_id"], "worktree-1")
        self.assertEqual(binding["source"], "evidence_match")
        self.assertIsNone(reopened.get_binding("conversation-1", now=1121))

    def test_task_receipt_is_persisted_with_bounded_metadata(self):
        manager = task_context_manager.TaskContextManager(self.root / "state")
        manager.record_task("conversation-1", {
            "task_id": "task-1",
            "project_id": "project-1",
            "worktree_id": "worktree-1",
            "branch": "development/context",
            "base_commit": "a" * 40,
            "status": "completed",
        }, tool_calls=2)
        self.assertEqual(manager.latest_task("conversation-1")["tool_calls"], 2)

    def test_private_state_permissions_are_applied(self):
        manager = task_context_manager.TaskContextManager(self.root / "state")
        self.assertEqual(stat.S_IMODE(manager.state_root.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(manager.database_path.stat().st_mode), 0o600)

    def test_association_graph_reinforces_and_decays_edges(self):
        graph = context_association_graph.ContextAssociationGraph(self.root / "graph.sqlite3")
        learned = graph.reinforce(
            "conversation-1", "project-1", "worktree-1",
            "Alpha autenticação adaptive_memory_controller.py",
            now=1000,
        )
        self.assertGreater(learned, 2)
        same_conversation = graph.score(
            "conversation-1", "project-1", "worktree-1",
            "autenticacao adaptive memory",
            now=1001,
        )
        other_conversation = graph.score(
            "conversation-2", "project-1", "worktree-1",
            "autenticacao adaptive memory",
            now=1001,
        )
        old_association = graph.score(
            "conversation-1", "project-1", "worktree-1",
            "autenticacao adaptive memory",
            now=1000 + 180 * 24 * 60 * 60,
        )
        self.assertGreater(same_conversation, other_conversation)
        self.assertGreater(same_conversation, old_association)


    def test_forgetting_one_conversation_reverses_only_its_global_contribution(self):
        graph = context_association_graph.ContextAssociationGraph(self.root / "graph.sqlite3")
        terms = "adaptive memory association"
        graph.reinforce("conversation-1", "project-1", "worktree-1", terms, now=1000)
        graph.reinforce("conversation-2", "project-1", "worktree-1", terms, now=1001)
        before = graph.score(None, "project-1", "worktree-1", terms, now=1002)
        self.assertGreater(before, 0)
        deleted_first = graph.forget_conversation("conversation-1")
        after_first = graph.score(None, "project-1", "worktree-1", terms, now=1002)
        self.assertGreater(deleted_first, 0)
        self.assertGreater(after_first, 0)
        self.assertLess(after_first, before)
        graph.forget_conversation("conversation-2")
        after_all = graph.score(None, "project-1", "worktree-1", terms, now=1002)
        self.assertEqual(after_all, 0.0)

    def test_invalid_conversation_identifiers_are_rejected(self):
        manager = task_context_manager.TaskContextManager(self.root / "state")
        with self.assertRaisesRegex(ValueError, "task_context_invalid_conversation_id"):
            manager.get_binding("../outside")


    def test_forget_conversation_removes_binding_and_task_receipts(self):
        manager = task_context_manager.TaskContextManager(self.root / "state")
        manager.bind_conversation(
            "conversation-1", "project-1", "worktree-1",
            confidence=0.9, source="evidence_match",
        )
        manager.record_task("conversation-1", {
            "task_id": "task-1",
            "project_id": "project-1",
            "worktree_id": "worktree-1",
            "branch": "development/context",
            "base_commit": "a" * 40,
            "status": "completed",
        }, tool_calls=1)
        deleted = manager.forget_conversation("conversation-1")
        self.assertEqual(deleted, {"bindings_deleted": 1, "task_receipts_deleted": 1})
        self.assertIsNone(manager.get_binding("conversation-1"))
        self.assertIsNone(manager.latest_task("conversation-1"))


class AdaptiveContextResolverTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.contexts = task_context_manager.TaskContextManager(self.root / "state")
        self.graph = context_association_graph.ContextAssociationGraph(self.root / "graph.sqlite3")

    def tearDown(self):
        self.temporary.cleanup()

    def resolver(self, projects):
        return adaptive_context_resolver.AdaptiveContextResolver(
            FakeCodehub(projects), self.contexts, self.graph
        )

    def test_single_clean_development_workspace_is_resolved_automatically(self):
        result = self.resolver([make_project()]).resolve(
            "conversation-1",
            [{"role": "user", "content": "Analise o repositório e o código do projeto."}],
        )
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["candidate"]["project_id"], "project-alpha")
        self.assertGreaterEqual(result["confidence"], 0.72)

    def test_explicit_project_request_recognizes_synchronization_work(self):
        result = self.resolver([make_project()]).resolve(
            "conversation-sync",
            [{
                "role": "user",
                "content": "Corrija a sincronização no projeto Alpha IAlocal.",
            }],
        )
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["candidate"]["project_id"], "project-alpha")

    def test_our_rag_question_resolves_the_local_project(self):
        result = self.resolver([make_project()]).resolve(
            "conversation-rag",
            [{"role": "user", "content": "O que é o nosso RAG e onde está integrado?"}],
        )
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["candidate"]["project_id"], "project-alpha")

    def test_project_name_evidence_selects_between_multiple_projects(self):
        result = self.resolver([
            make_project("project-alpha", "Alpha IAlocal"),
            make_project("project-beta", "Beta Studio"),
        ]).resolve(
            "conversation-1",
            [{"role": "user", "content": "Investigue o repositório Alpha IAlocal e seus módulos."}],
        )
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["candidate"]["project_id"], "project-alpha")

    def test_at_mention_resolves_project_without_development_keywords(self):
        result = self.resolver([make_project()]).resolve(
            "conversation-at-mention",
            [{"role": "user", "content": "@Alpha IAlocal"}],
        )
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["candidate"]["project_id"], "project-alpha")

    def test_at_mention_accepts_hyphenated_project_alias(self):
        result = self.resolver([make_project()]).resolve(
            "conversation-at-hyphen",
            [{"role": "user", "content": "@Alpha-IAlocal"}],
        )
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["candidate"]["project_id"], "project-alpha")

    def test_at_mention_prefers_longest_project_label_over_prefix(self):
        result = self.resolver([
            make_project("project-alpha-short", "Alpha"),
            make_project("project-alpha-full", "Alpha IAlocal"),
        ]).resolve(
            "conversation-at-longest",
            [{"role": "user", "content": "@Alpha IAlocal"}],
        )
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["candidate"]["project_id"], "project-alpha-full")

    def test_multiple_at_mentions_return_ambiguous_without_scanning(self):
        service = FakeCodehub([
            make_project("project-alpha", "Alpha"),
            make_project("project-beta", "Beta"),
        ])
        resolver = adaptive_context_resolver.AdaptiveContextResolver(
            service, self.contexts, self.graph
        )
        result = resolver.resolve(
            "conversation-at-multiple",
            [{"role": "user", "content": "@Alpha e @Beta"}],
        )
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["reason"], "multiple_explicit_project_mentions")
        self.assertEqual(service.project_calls, [])

    def test_unknown_at_mention_does_not_enable_project_context(self):
        service = FakeCodehub([make_project()])
        resolver = adaptive_context_resolver.AdaptiveContextResolver(
            service, self.contexts, self.graph
        )
        result = resolver.resolve(
            "conversation-at-unknown",
            [{"role": "user", "content": "@UnknownProject"}],
        )
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["reason"], "no_development_intent")
        self.assertEqual(service.project_calls, [])

    def test_at_mention_switches_away_from_an_existing_project_binding(self):
        self.contexts.bind_conversation(
            "conversation-at-switch", "project-alpha", "worktree-project-alpha",
            confidence=0.96, source="evidence_match",
        )
        result = self.resolver([
            make_project("project-alpha", "Alpha"),
            make_project("project-beta", "Beta"),
        ]).resolve(
            "conversation-at-switch",
            [{"role": "user", "content": "@Beta"}],
        )
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["candidate"]["project_id"], "project-beta")

    def test_ambiguous_projects_are_not_selected_by_recency(self):
        result = self.resolver([
            make_project("project-alpha", "Alpha"),
            make_project("project-beta", "Beta"),
        ]).resolve(
            "conversation-1",
            [{"role": "user", "content": "Analise o repositório e identifique os módulos."}],
        )
        self.assertEqual(result["status"], "ambiguous")

    def test_dirty_development_worktree_is_excluded(self):
        result = self.resolver([
            make_project(dirty=True),
        ]).resolve(
            "conversation-1",
            [{"role": "user", "content": "Analise o código deste projeto."}],
        )
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["reason"], "no_clean_development_worktree")

    def test_non_development_request_does_not_scan_projects(self):
        result = self.resolver([make_project()]).resolve(
            "conversation-1",
            [{"role": "user", "content": "Qual é a capital da Argentina?"}],
        )
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["reason"], "no_development_intent")

    def test_unrelated_current_turn_does_not_reuse_old_development_intent(self):
        result = self.resolver([make_project()]).resolve(
            "conversation-1",
            [
                {"role": "user", "content": "Analise o repositório Alpha IAlocal."},
                {"role": "assistant", "content": "Encontrei o módulo principal."},
                {"role": "user", "content": "Qual é a capital da Argentina?"},
            ],
        )
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["reason"], "no_development_intent")

    def test_generic_git_learning_question_does_not_attach_a_local_project(self):
        result = self.resolver([make_project()]).resolve(
            "conversation-1",
            [{"role": "user", "content": "Como funcionam branches, commits e merges no Git?"}],
        )
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["reason"], "no_development_intent")

    def test_bound_conversation_does_not_inspect_unrelated_current_turn(self):
        self.contexts.bind_conversation(
            "conversation-1", "project-alpha", "worktree-project-alpha",
            confidence=0.96, source="evidence_match",
        )
        result = self.resolver([make_project()]).resolve(
            "conversation-1",
            [
                {"role": "user", "content": "Analise o código do projeto Alpha."},
                {"role": "assistant", "content": "Encontrei a estrutura."},
                {"role": "user", "content": "Recomende filmes de ficção científica."},
            ],
        )
        self.assertEqual(result["status"], "skipped")

    def test_bound_conversation_accepts_natural_technical_correction_follow_up(self):
        self.contexts.bind_conversation(
            "conversation-1", "project-alpha", "worktree-project-alpha",
            confidence=0.96, source="evidence_match",
        )
        result = self.resolver([make_project()]).resolve(
            "conversation-1",
            [
                {"role": "user", "content": "Analise o código do projeto Alpha IAlocal."},
                {"role": "assistant", "content": "Encontrei o módulo de persistência."},
                {"role": "user", "content": "Corrige a sincronização entre conversas."},
            ],
        )
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["source"], "conversation_affinity")
        self.assertEqual(result["candidate"]["project_id"], "project-alpha")

    def test_stale_conversation_binding_is_invalidated_when_branch_changes(self):
        self.contexts.bind_conversation(
            "conversation-1",
            "project-alpha",
            "worktree-project-alpha",
            confidence=0.96,
            source="evidence_match",
            evidence={"branch": "development/old-branch"},
        )
        resolver = self.resolver([make_project()])
        result = resolver.resolve(
            "conversation-1",
            [
                {"role": "user", "content": "Analise o código do projeto Alpha IAlocal."},
                {"role": "assistant", "content": "Encontrei a estrutura."},
                {"role": "user", "content": "E agora, detalhe isso."},
            ],
        )
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["reason"], "bound_workspace_no_longer_safe")
        self.assertIsNone(self.contexts.get_binding("conversation-1"))

    def test_explicit_new_project_overrides_existing_conversation_binding(self):
        self.contexts.bind_conversation(
            "conversation-1",
            "project-alpha",
            "worktree-project-alpha",
            confidence=0.96,
            source="evidence_match",
            evidence={"branch": "development/adaptive-context"},
        )
        resolver = self.resolver([
            make_project("project-alpha", "Alpha IAlocal"),
            make_project("project-beta", "Beta Studio"),
        ])
        result = resolver.resolve(
            "conversation-1",
            [
                {"role": "user", "content": "Analise o código do projeto Alpha IAlocal."},
                {"role": "assistant", "content": "Encontrei a estrutura."},
                {"role": "user", "content": "Analise o repositório do projeto Beta Studio."},
            ],
        )
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["candidate"]["project_id"], "project-beta")

    def test_large_unidentified_project_inventory_is_not_scanned(self):
        projects = [
            make_project(f"project-{index}", f"Project {index}")
            for index in range(5)
        ]
        service = FakeCodehub(projects)
        resolver = adaptive_context_resolver.AdaptiveContextResolver(
            service, self.contexts, self.graph
        )
        result = resolver.resolve(
            "conversation-1",
            [{"role": "user", "content": "Analise o repositório do projeto."}],
        )
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["reason"], "project_inventory_truncated")
        self.assertEqual(service.project_calls, [])

    def test_large_worktree_inventory_requires_explicit_branch(self):
        project = make_project()
        worktrees = [
            {
                "worktree_id": f"worktree-{index}",
                "purpose": "development",
                "branch_name": f"development/branch-{index}",
            }
            for index in range(4)
        ]

        class MultiWorktreeCodehub(FakeCodehub):
            def project(inner, project_id, worktree_id=None):
                inner.project_calls.append((project_id, worktree_id))
                selected_project = next(
                    item for item in inner._projects if item["project_id"] == project_id
                )
                if worktree_id is None:
                    return {
                        "project": {
                            "project_id": project_id,
                            "name": selected_project["name"],
                            "root_path": selected_project["root_path"],
                        },
                        "managed_worktrees": worktrees,
                    }
                item = next(item for item in worktrees if item["worktree_id"] == worktree_id)
                return {
                    "project": {
                        "project_id": project_id,
                        "name": selected_project["name"],
                        "root_path": selected_project["root_path"],
                    },
                    "workspace": {
                        "worktree_id": worktree_id,
                        "purpose": "development",
                        "is_original_checkout": False,
                        "branch_name": item["branch_name"],
                    },
                    "git": {"head": "a" * 40, "changes": []},
                }

        service = MultiWorktreeCodehub([project])
        resolver = adaptive_context_resolver.AdaptiveContextResolver(
            service, self.contexts, self.graph
        )
        ambiguous = resolver.resolve(
            "conversation-1",
            [{"role": "user", "content": "Analise o repositório do projeto Alpha IAlocal."}],
        )
        self.assertEqual(ambiguous["status"], "ambiguous")
        self.assertEqual(ambiguous["reason"], "worktree_inventory_truncated")

        service.project_calls.clear()
        selected = resolver.resolve(
            "conversation-2",
            [{
                "role": "user",
                "content": "Analise o código do projeto Alpha IAlocal na branch development/branch-3.",
            }],
        )
        self.assertEqual(selected["status"], "resolved")
        self.assertEqual(selected["candidate"]["worktree_id"], "worktree-3")

    def test_conversation_binding_survives_and_resolves_follow_up(self):
        self.contexts.bind_conversation(
            "conversation-1", "project-alpha", "worktree-project-alpha",
            confidence=0.96, source="evidence_match",
        )
        result = self.resolver([
            make_project("project-alpha", "Alpha IAlocal"),
            make_project("project-beta", "Beta Studio"),
        ]).resolve(
            "conversation-1",
            [
                {"role": "user", "content": "Analise o código do projeto Alpha IAlocal."},
                {"role": "assistant", "content": "Encontrei a estrutura."},
                {"role": "user", "content": "E agora, detalhe isso."},
            ],
        )
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["source"], "conversation_affinity")
        self.assertEqual(result["candidate"]["project_id"], "project-alpha")


class AdaptiveToolRouterTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.contexts = task_context_manager.TaskContextManager(self.root / "state")
        self.graph = context_association_graph.ContextAssociationGraph(self.root / "graph.sqlite3")
        self.projects = [make_project()]
        self.resolver = adaptive_context_resolver.AdaptiveContextResolver(
            FakeCodehub(self.projects), self.contexts, self.graph
        )

    def tearDown(self):
        self.temporary.cleanup()

    def router(self, inspection=None, error=None):
        class FakeOrchestrator:
            def inspect(inner, principal, project_id, worktree_id, model, prompt, **kwargs):
                self.last_inspection_kwargs = kwargs
                if error:
                    raise error
                return inspection if inspection is not None else {}

        return adaptive_tool_router.AdaptiveToolRouter(
            self.resolver,
            self.contexts,
            self.graph,
            lambda: FakeOrchestrator(),
        )

    def test_read_only_evidence_finishes_original_chat_turn_and_learns(self):
        inspection = {
            "answer": "A sincronização é coordenada pelo módulo de persistência.",
            "tool_calls": 2,
            "task": {
                "task_id": "task-1",
                "project_id": "project-alpha",
                "worktree_id": "worktree-project-alpha",
                "branch": "development/adaptive-context",
                "base_commit": "a" * 40,
                "status": "completed",
            },
        }
        messages = [
            {"role": "system", "content": "Instruções do Chat."},
            {"role": "user", "content": "Analise o código do projeto Alpha IAlocal."},
        ]
        result = self.router(inspection=inspection).run_chat_turn(
            messages,
            conversation_id="conversation-1",
            model="qwen3:4b",
            principal_id="local-chat-uid:1000",
        )
        self.assertTrue(result["applied"])
        self.assertEqual(result["tool_calls"], 2)
        self.assertIs(result["messages"], messages)
        self.assertEqual(result["answer"], inspection["answer"])
        self.assertIs(self.last_inspection_kwargs["conversation_messages"], messages)
        self.assertEqual(
            self.contexts.get_binding("conversation-1")["project_id"],
            "project-alpha",
        )
        self.assertEqual(
            self.contexts.latest_task("conversation-1")["task_id"],
            "task-1",
        )

    def test_incompatible_backend_skips_tools(self):
        result = self.router(inspection={"tool_calls": 1, "answer": "ok"}).run_chat_turn(
            [{"role": "user", "content": "Analise o projeto Alpha."}],
            conversation_id="conversation-1",
            model="llama.cpp:/models/model.gguf",
            principal_id="local-chat-uid:1000",
        )
        self.assertFalse(result["applied"])
        self.assertEqual(result["reason"], "backend_tool_calling_not_validated")

    def test_invalid_inspection_payload_falls_back_to_normal_chat(self):
        result = self.router(inspection=[]).run_chat_turn(
            [{"role": "user", "content": "Analise o código do projeto Alpha."}],
            conversation_id="conversation-1",
            model="qwen3:4b",
            principal_id="local-chat-uid:1000",
        )
        self.assertFalse(result["applied"])
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["reason"], "invalid_inspection_response")

    def test_status_callback_failure_does_not_interrupt_chat(self):
        inspection = {
            "answer": "A sincronização é coordenada pelo módulo de persistência.",
            "tool_calls": 1,
            "task": None,
        }

        def failing_status(_message):
            raise RuntimeError("status channel unavailable")

        result = self.router(inspection=inspection).run_chat_turn(
            [{"role": "user", "content": "Analise o código do projeto Alpha."}],
            conversation_id="conversation-status",
            model="qwen3:4b",
            principal_id="local-chat-uid:1000",
            on_status=failing_status,
        )
        self.assertTrue(result["applied"])

    def test_model_can_answer_same_turn_without_tools_and_does_not_bind_context(self):
        result = self.router(inspection={
            "answer": "Não consegui inspecionar.",
            "tool_calls": 0,
            "task": None,
        }).run_chat_turn(
            [{"role": "user", "content": "Analise o código do projeto Alpha."}],
            conversation_id="conversation-1",
            model="qwen3:4b",
            principal_id="local-chat-uid:1000",
        )
        self.assertTrue(result["applied"])
        self.assertEqual(result["answer"], "Não consegui inspecionar.")
        self.assertIsNone(self.contexts.get_binding("conversation-1"))

    def test_inspection_failure_falls_back_to_normal_chat(self):
        result = self.router(error=RuntimeError("broker unavailable")).run_chat_turn(
            [{"role": "user", "content": "Analise o código do projeto Alpha."}],
            conversation_id="conversation-1",
            model="qwen3:4b",
            principal_id="local-chat-uid:1000",
        )
        self.assertFalse(result["applied"])
        self.assertEqual(result["reason"], "read_only_inspection_failed")


    def test_forget_helper_removes_all_conversation_context(self):
        state_root = self.root / "AI" / "Agents" / "ialocal-agent" / "state" / "adaptive-context"
        manager = task_context_manager.TaskContextManager(state_root)
        graph = context_association_graph.ContextAssociationGraph(state_root / "associations.sqlite3")
        manager.bind_conversation(
            "conversation-1", "project-alpha", "worktree-project-alpha",
            confidence=0.9, source="evidence_match",
        )
        manager.record_task("conversation-1", {
            "task_id": "task-1",
            "project_id": "project-alpha",
            "worktree_id": "worktree-project-alpha",
            "branch": "development/adaptive-context",
            "base_commit": "a" * 40,
            "status": "completed",
        }, tool_calls=1)
        graph.reinforce(
            "conversation-1", "project-alpha", "worktree-project-alpha", "adaptive context"
        )
        deleted = adaptive_tool_router.forget_conversation_context(
            self.root / "AI", "conversation-1"
        )
        self.assertEqual(deleted["bindings_deleted"], 1)
        self.assertEqual(deleted["task_receipts_deleted"], 1)
        self.assertGreater(deleted["associations_deleted"], 0)

    def test_inspection_prompt_carries_recent_user_and_assistant_context(self):
        prompt = adaptive_tool_router.AdaptiveToolRouter._inspection_prompt([
            {"role": "system", "content": "Não incluir instruções do sistema."},
            {"role": "user", "content": "Analise a sincronização de conversas."},
            {"role": "assistant", "content": "A persistência está envolvida."},
            {"role": "user", "content": "Investigue a causa."},
        ])
        self.assertIn("Usuário: Analise a sincronização", prompt)
        self.assertIn("Assistente: A persistência", prompt)
        self.assertIn("Usuário: Investigue a causa", prompt)
        self.assertNotIn("Não incluir instruções do sistema", prompt)

    def test_router_keeps_the_original_chat_messages(self):
        messages = [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "Analise o código do projeto Alpha IAlocal."},
        ]
        result = self.router(inspection={
            "answer": "Resposta final da mesma conversa.",
            "tool_calls": 1,
            "task": None,
        }).run_chat_turn(
            messages,
            conversation_id="conversation-1",
            model="qwen3:4b",
            principal_id="local-chat-uid:1000",
        )
        self.assertIs(result["messages"], messages)
        self.assertEqual(result["answer"], "Resposta final da mesma conversa.")



class ChatRuntimeHookTests(unittest.TestCase):
    def test_chat_hook_delegates_to_runtime_router_with_conversation_identity(self):
        messages = [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "Analise o código do projeto."},
        ]

        class FakeRouter:
            def run_chat_turn(self, supplied_messages, **kwargs):
                self.messages = supplied_messages
                self.kwargs = kwargs
                return {"messages": supplied_messages, "applied": False, "status": "skipped"}

        router = FakeRouter()
        with mock.patch.object(
            agent.adaptive_tool_router, "build_default_router", return_value=router
        ) as builder, mock.patch.object(
            agent.adaptive_tool_router, "local_chat_principal", return_value="local-chat-test"
        ):
            result = agent._run_codehub_chat_turn(
                messages, "qwen3:4b", "conversation-123"
            )

        self.assertFalse(result["applied"])
        self.assertEqual(router.kwargs["conversation_id"], "conversation-123")
        self.assertEqual(router.kwargs["principal_id"], "local-chat-test")
        self.assertEqual(router.kwargs["model"], "qwen3:4b")
        self.assertIs(builder.call_args.kwargs["chat_completion"], agent.ollama_chat)
        self.assertIs(
            builder.call_args.kwargs["model_context_window"],
            agent.ollama_attachment_context_window,
        )

    def test_chat_hook_without_conversation_id_does_not_construct_router(self):
        with mock.patch.object(agent.adaptive_tool_router, "build_default_router") as builder:
            result = agent._run_codehub_chat_turn(
                [{"role": "user", "content": "Analise o código."}],
                "qwen3:4b",
                None,
            )
        builder.assert_not_called()
        self.assertFalse(result["applied"])

    def test_chat_hook_fails_open_when_router_initialization_fails(self):
        messages = [{"role": "user", "content": "Analise o código do projeto."}]
        with mock.patch.object(
            agent.adaptive_tool_router,
            "build_default_router",
            side_effect=OSError("state storage unavailable"),
        ):
            result = agent._run_codehub_chat_turn(
                messages, "qwen3:4b", "conversation-123"
            )
        self.assertFalse(result["applied"])
        self.assertIs(result["messages"], messages)
        self.assertEqual(result["status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
