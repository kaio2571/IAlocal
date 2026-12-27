from __future__ import annotations

import os
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import adaptive_context_resolver
import adaptive_tool_router
import codehub
import context_association_graph
import project_rag
from unittest import mock
import task_context_manager


def git(root: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    return completed.stdout.strip()


class ProjectRagIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.ai_root = self.root / "AI"
        self.repo = self.root / "IAlocal"
        self.repo.mkdir()
        git(self.repo, "init", "--initial-branch=main")
        git(self.repo, "config", "user.name", "IAlocal Test")
        git(self.repo, "config", "user.email", "test@localhost")
        (self.repo / "README.md").write_text(
            "# IAlocal\n\n"
            "IAlocal is a local development environment for private model inference.\n"
            "The Adaptive Context Router resolves project context and routes tools.\n"
            "The Project Knowledge Index retrieves code and architecture documentation.\n",
            encoding="utf-8",
        )
        (self.repo / "agent.py").write_text(
            "class AdaptiveMemoryController:\n"
            "    def calculate_context_budget(self, available_ram):\n"
            "        return int(available_ram * 0.4)\n",
            encoding="utf-8",
        )
        (self.repo / "secret_settings.py").write_text(
            "API_TOKEN = 'must-not-be-indexed'\n", encoding="utf-8"
        )
        git(self.repo, "add", "README.md", "agent.py", "secret_settings.py")
        git(self.repo, "commit", "-m", "initial project")
        self.service = codehub.Codehub(self.ai_root)
        self.registered = self.service.register_project(str(self.repo))
        self.project_id = self.registered["project"]["project_id"]
        self.contexts = task_context_manager.TaskContextManager(self.root / "context-state")
        self.graph = context_association_graph.ContextAssociationGraph(
            self.root / "context-state" / "associations.sqlite3"
        )
        self.resolver = adaptive_context_resolver.AdaptiveContextResolver(
            self.service, self.contexts, self.graph
        )
        self.index = project_rag.ProjectRagIndex(self.ai_root, self.service)

    def tearDown(self):
        self.temporary.cleanup()

    def test_natural_project_overview_resolves_registered_ialocal_without_worktree(self):
        result = self.resolver.resolve(
            "conversation-ialocal-001",
            [{"role": "user", "content": "Você sabe o que é o IA Local?"}],
        )
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["candidate"]["project_id"], self.project_id)
        self.assertTrue(result["candidate"]["project_snapshot_only"])
        self.assertIsNone(result["candidate"]["worktree_id"])

    def test_component_followup_reuses_project_from_prior_turn_without_explicit_name(self):
        result = self.resolver.resolve(
            "conversation-ialocal-002",
            [
                {"role": "user", "content": "Você sabe o que é o IA Local?"},
                {"role": "assistant", "content": "Vou consultar a documentação do projeto."},
                {"role": "user", "content": "E o CodeHub?"},
            ],
        )
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["candidate"]["project_id"], self.project_id)
        self.assertTrue(result["candidate"]["project_snapshot_only"])

    def test_bm25_retrieval_returns_repo_path_line_and_commit_provenance(self):
        result = self.index.retrieve(
            self.project_id,
            worktree_id=None,
            query="Adaptive Memory Controller context budget",
        )
        self.assertEqual(result["status"], "ok")
        self.assertGreater(result["indexed_files"], 0)
        self.assertTrue(result["head"])
        self.assertTrue(result["results"])
        selected = result["results"][0]
        self.assertEqual(selected["path"], "agent.py")
        self.assertGreaterEqual(selected["line_start"], 1)
        self.assertEqual(len(selected["content_sha256"]), 64)
        self.assertTrue(selected["blob_oid"])

    def test_portuguese_query_terms_expand_with_lower_weight_translations(self):
        terms = project_rag._query_terms("controle da ventoinha")
        self.assertEqual(terms["ventoinha"], 1.0)
        self.assertEqual(terms["fan"], project_rag._EXPANSION_WEIGHT)

        gpu_phrase = project_rag._query_terms("temperatura da placa de vídeo")
        self.assertEqual(gpu_phrase["gpu"], project_rag._EXPANSION_WEIGHT)
        video_only = project_rag._query_terms("geração de vídeo")
        self.assertNotIn("gpu", video_only)

    def test_portuguese_fan_query_ranks_english_code_symbols(self):
        rows = []
        documents = [
            ("agent/fan.py", "def set_fan_speed(gpu): pass"),
            ("docs/notas.md", "lista de compras para o fim de semana"),
        ]
        for index, (path, source) in enumerate(documents):
            chunks = project_rag._chunks(path, "blob-" + str(index), source.encode("utf-8"))
            for chunk in chunks:
                rows.append({**chunk, "chunk_id": str(index)})

        ranked = project_rag.ProjectRagIndex._rank(rows, "controle da ventoinha", 2)
        self.assertTrue(ranked)
        self.assertEqual(ranked[0]["path"], "agent/fan.py")

    def test_retrieval_preserves_public_limit_and_keeps_bounded_context_pool(self):
        result = self.index.retrieve(
            self.project_id,
            worktree_id=None,
            query="Adaptive Memory Controller",
            limit=2,
        )
        self.assertEqual(result["result_limit"], 2)
        self.assertLessEqual(len(result["results"]), 2)
        self.assertLessEqual(len(result["context_candidates"]), 6)
        self.assertGreaterEqual(len(result["context_candidates"]), len(result["results"]))

    def test_context_budget_selects_fitting_evidence_before_litm_reordering(self):
        base = {
            "project_name": "IAlocal",
            "branch": "main",
            "head": "a" * 40,
            "retriever": "bm25_codebase",
            "results": [],
            "context_candidates": [],
            "result_limit": 3,
        }
        empty = project_rag.format_project_context(base)
        header = empty.split("\n[NENHUMA EVIDÊNCIA", 1)[0]
        footer = "\n[FIM DAS EVIDÊNCIAS RAG]\n"
        reserve = (
            "\n[ORÇAMENTO DE CONTEXTO: 999999 trechos excedentes foram omitidos "
            "para respeitar o limite.]\n"
        )
        empty_reserve = (
            "\n[NENHUMA EVIDÊNCIA FOI RECUPERADA PARA ESTA CONSULTA. "
            "Isso não demonstra que a funcionalidade inexiste no repositório.]\n"
        )

        def candidate(path, content, index):
            return {
                "candidate_id": str(index),
                "path": path,
                "line_start": 1,
                "line_end": 1,
                "blob_oid": "a" * 40,
                "content_sha256": "b" * 64,
                "content": content,
            }

        items = [
            candidate("oversized.py", "L" * 700, 0),
            candidate("small1.py", "evidence-one", 1),
            candidate("small2.py", "evidence-two", 2),
            candidate("small3.py", "evidence-three", 3),
        ]
        small_blocks = [
            (
                f"\n[FONTE: {item['path']}:1-1 | blob " + "a" * 40 + " | sha256 "
                + "b" * 64 + "]\n" + item["content"] + "\n"
            )
            for item in items[1:]
        ]
        budget = (
            len(header) + len(footer) + len(reserve) + len(empty_reserve)
            + sum(map(len, small_blocks)) + 1
        )
        result = {
            **base,
            "results": items[:3],
            "context_candidates": items,
        }
        with mock.patch.object(project_rag, "MAX_CONTEXT_CHARS", budget):
            rendered = project_rag.format_project_context(result)

        self.assertLessEqual(len(rendered), budget)
        self.assertNotIn("oversized.py", rendered)
        self.assertIn("1 trecho não coube", rendered)
        positions = [
            rendered.index("small1.py"),
            rendered.index("small3.py"),
            rendered.index("small2.py"),
        ]
        self.assertEqual(positions, sorted(positions))

    def test_index_cache_tracks_head_and_rebuilds_after_commit(self):
        first = self.index.retrieve(
            self.project_id, worktree_id=None, query="Project Knowledge Index"
        )
        self.assertEqual(first["cache"], "rebuilt")
        second = self.index.retrieve(
            self.project_id, worktree_id=None, query="Project Knowledge Index"
        )
        self.assertEqual(second["cache"], "hit")
        previous_head = second["head"]

        (self.repo / "new_component.md").write_text(
            "# New Component\n\nAdaptive project graph retrieval component.\n",
            encoding="utf-8",
        )
        git(self.repo, "add", "new_component.md")
        git(self.repo, "commit", "-m", "add project graph component")
        third = self.index.retrieve(
            self.project_id, worktree_id=None, query="project graph retrieval"
        )
        self.assertEqual(third["cache"], "rebuilt")
        self.assertNotEqual(third["head"], previous_head)
        self.assertTrue(any(item["path"] == "new_component.md" for item in third["results"]))

    def test_index_schema_upgrade_rebuilds_cached_legacy_chunks(self):
        initial = self.index.retrieve(
            self.project_id, worktree_id=None, query="Adaptive Memory Controller"
        )
        self.assertEqual(initial["cache"], "rebuilt")
        index_path = self.index._database_path(self.project_id, None)
        with sqlite3.connect(index_path) as db:
            db.execute(
                "UPDATE metadata SET value=? WHERE key=?",
                ("2", "schema_version"),
            )
            db.commit()

        rebuilt = self.index.retrieve(
            self.project_id, worktree_id=None, query="Adaptive Memory Controller"
        )
        self.assertEqual(rebuilt["cache"], "rebuilt")
        with sqlite3.connect(index_path) as db:
            stored_version = db.execute(
                "SELECT value FROM metadata WHERE key=?",
                ("schema_version",),
            ).fetchone()[0]
        self.assertEqual(stored_version, "3")

    def test_chat_router_injects_project_rag_into_original_conversation(self):
        class MustNotRunToolLoop:
            def inspect(self, *args, **kwargs):
                raise AssertionError("snapshot-only project must not expose CodeHub tools")

        router = adaptive_tool_router.AdaptiveToolRouter(
            self.resolver,
            self.contexts,
            self.graph,
            lambda: MustNotRunToolLoop(),
            project_index=self.index,
        )
        messages = [
            {"role": "system", "content": "System prompt"},
            {"role": "user", "content": "Você sabe o que é o IA Local?"},
        ]
        result = router.run_chat_turn(
            messages,
            conversation_id="conversation-ialocal-003",
            model="qwen3:4b",
            principal_id="local-chat-test",
        )
        self.assertFalse(result["applied"])
        self.assertTrue(result["context_applied"])
        self.assertIsNot(result["messages"], messages)
        self.assertEqual(result["messages"][-1], messages[-1])
        self.assertIn("EVIDÊNCIAS RAG DO REPOSITÓRIO LOCAL", result["messages"][0]["content"])
        self.assertEqual(result["retrieval"]["retriever"], "bm25_codebase")

    def test_optional_semantic_route_fuses_with_bm25(self):
        lexical = self.index.retrieve(
            self.project_id, worktree_id=None, query="Adaptive Memory Controller"
        )
        selected = next(item for item in lexical["results"] if item["path"] == "agent.py")

        class FakeSemanticIndex:
            def search(self, *, lexical_index_path, snapshot, query, limit):
                return {
                    "metadata": {
                        "ann_backend": "sqlite_exact",
                        "indexed_chunks": 3,
                        "truncated": False,
                    },
                    "results": [{
                        "candidate_id": selected["candidate_id"],
                        "path": selected["path"],
                        "line_start": selected["line_start"],
                        "line_end": selected["line_end"],
                        "blob_oid": selected["blob_oid"],
                        "content_sha256": selected["content_sha256"],
                        "score": 0.99,
                        "content": selected["content"],
                    }],
                }

        index = project_rag.ProjectRagIndex(
            self.ai_root, self.service, semantic_index=FakeSemanticIndex()
        )
        with mock.patch.dict(os.environ, {"IALOCAL_PROJECT_SEMANTIC_RETRIEVAL": "1"}):
            result = index.retrieve(
                self.project_id,
                worktree_id=None,
                query="Why does the memory controller calculate context?",
            )
        self.assertEqual(result["retriever"], "hybrid_project")
        self.assertTrue(result["results"])
        self.assertEqual(result["results"][0]["candidate_id"], selected["candidate_id"])
        self.assertIn("fusion_score", result["results"][0])

    def test_registered_and_managed_worktree_keep_independent_indexes(self):
        registered = self.index.retrieve(
            self.project_id, worktree_id=None, query="Adaptive Memory Controller"
        )
        worktree = self.service.create_worktree(
            self.project_id, "development/project-rag-cache"
        )
        worktree_root = Path(worktree["path"])
        (worktree_root / "branch_only.md").write_text(
            "# Branch-only context\n\nA distinct branch-only retrieval component.\n",
            encoding="utf-8",
        )
        git(worktree_root, "add", "branch_only.md")
        git(worktree_root, "commit", "-m", "add branch-only retrieval component")
        selected = self.index.retrieve(
            self.project_id,
            worktree_id=worktree["worktree_id"],
            query="branch-only retrieval component",
        )
        self.assertNotEqual(selected["head"], registered["head"])
        self.assertTrue(any(item["path"] == "branch_only.md" for item in selected["results"]))
        selected_again = self.index.retrieve(
            self.project_id,
            worktree_id=worktree["worktree_id"],
            query="branch-only retrieval component",
        )
        self.assertEqual(selected_again["cache"], "hit")
        registered_again = self.index.retrieve(
            self.project_id, worktree_id=None, query="Adaptive Memory Controller"
        )
        self.assertEqual(registered_again["cache"], "hit")
        self.assertEqual(registered_again["head"], registered["head"])

    def test_uncommitted_tracked_and_untracked_files_are_retrievable(self):
        (self.repo / "agent.py").write_text(
            "class LiveMemoryPressureCoordinator:\n"
            "    marker = 'transient_memory_signal'\n",
            encoding="utf-8",
        )
        (self.repo / "new_runtime.py").write_text(
            "class UntrackedRuntimeBridge:\n"
            "    marker = 'transient_memory_signal'\n",
            encoding="utf-8",
        )
        result = self.index.retrieve(
            self.project_id,
            worktree_id=None,
            query="transient_memory_signal",
            limit=8,
        )
        paths = {item["path"] for item in result["results"]}
        self.assertIn("agent.py", paths)
        self.assertIn("new_runtime.py", paths)
        self.assertEqual(result["source_state"], "worktree")
        self.assertGreaterEqual(result["working_tree_files"], 2)
        rendered = project_rag.format_project_context(result)
        self.assertIn("HEAD + alterações locais", rendered)
        self.assertIn("WORKTREE:", rendered)

    def test_worktree_content_hash_invalidates_cache_without_a_commit(self):
        source_file = self.repo / "agent.py"
        source_file.write_text(
            "class FirstLocalRevision:\n    marker = 'local_revision_alpha'\n",
            encoding="utf-8",
        )
        first = self.index.retrieve(
            self.project_id,
            worktree_id=None,
            query="local_revision_alpha",
        )
        self.assertEqual(first["cache"], "rebuilt")
        self.assertIn("agent.py", {item["path"] for item in first["results"]})

        source_file.write_text(
            "class SecondLocalRevision:\n    marker = 'local_revision_bravo'\n",
            encoding="utf-8",
        )
        second = self.index.retrieve(
            self.project_id,
            worktree_id=None,
            query="local_revision_bravo",
        )
        self.assertEqual(second["cache"], "rebuilt")
        self.assertIn("agent.py", {item["path"] for item in second["results"]})
        self.assertNotEqual(first["source_fingerprint"], second["source_fingerprint"])

    def test_worktree_rejects_symlinks_and_non_regular_files(self):
        outside = self.root / "outside-secret.py"
        outside.write_text(
            "outside_secret_marker = 'must_not_be_indexed'\\n",
            encoding="utf-8",
        )
        (self.repo / "external_link.py").symlink_to(outside)
        if not hasattr(os, "mkfifo"):
            self.skipTest("FIFO creation is unavailable on this platform")
        os.mkfifo(self.repo / "blocked_special.py")

        result = self.index.retrieve(
            self.project_id,
            worktree_id=None,
            query="must_not_be_indexed outside_secret_marker",
        )
        paths = {item["path"] for item in result["results"]}
        self.assertNotIn("external_link.py", paths)
        self.assertNotIn("blocked_special.py", paths)
        self.assertTrue(result["working_tree_truncated"])
        self.assertNotIn(
            "must_not_be_indexed",
            " ".join(item["content"] for item in result["results"]),
        )

    def test_deleted_tracked_file_does_not_reappear_from_head(self):
        (self.repo / "agent.py").unlink()
        result = self.index.retrieve(
            self.project_id,
            worktree_id=None,
            query="AdaptiveMemoryController calculate_context_budget",
        )
        self.assertNotIn("agent.py", {item["path"] for item in result["results"]})
        self.assertEqual(result["source_state"], "worktree")

    def test_snapshot_tree_is_pinned_to_captured_commit_when_head_moves(self):
        source = self.index._source_snapshot(self.project_id, None)
        captured_head = source["head"]
        (self.repo / "after_capture.py").write_text(
            "class AddedAfterSnapshot: pass\n", encoding="utf-8"
        )
        git(self.repo, "add", "after_capture.py")
        git(self.repo, "commit", "-m", "advance HEAD during snapshot test")

        metadata, documents = self.index._read_snapshot(source)
        self.assertEqual(metadata["head"], captured_head)
        self.assertNotIn("after_capture.py", {item["path"] for item in documents})

    def test_coverage_counts_sensitive_files_and_warns_even_without_matches(self):
        result = self.index.retrieve(
            self.project_id,
            worktree_id=None,
            query="query-with-no-matching-symbols-zzzxxyy",
        )
        self.assertTrue(result["truncated"])
        coverage = result["coverage"]
        self.assertEqual(coverage["total_tracked_files"], 3)
        self.assertEqual(coverage["indexed_files"], 2)
        self.assertEqual(coverage["excluded"]["sensitive_or_secret_file"], 1)
        self.assertFalse(coverage["coverage_complete"])
        rendered = project_rag.format_project_context(result)
        self.assertIn("AVISO OBRIGATÓRIO DE COBERTURA PARCIAL", rendered)
        self.assertIn("não demonstra que a funcionalidade inexiste", rendered)
        self.assertIn("NENHUMA EVIDÊNCIA FOI RECUPERADA", rendered)

    def test_coverage_classifies_directory_extension_and_size_exclusions(self):
        (self.repo / "vendor").mkdir()
        (self.repo / "vendor" / "bundled.py").write_text(
            "class BundledDependency: pass\\n", encoding="utf-8"
        )
        (self.repo / "diagram.bin").write_bytes(b"binary")
        (self.repo / "oversized.py").write_bytes(b"x" * (256 * 1024 + 1))
        (self.repo / "empty.py").write_bytes(b"")
        git(self.repo, "add", "vendor/bundled.py", "diagram.bin", "oversized.py", "empty.py")
        git(self.repo, "commit", "-m", "add files excluded by project RAG policy")
        result = self.index.retrieve(
            self.project_id, worktree_id=None, query="Adaptive Memory Controller"
        )
        excluded = result["coverage"]["excluded"]
        self.assertGreaterEqual(excluded.get("ignored_directory", 0), 1)
        self.assertGreaterEqual(excluded.get("unsupported_extension", 0), 1)
        self.assertGreaterEqual(excluded.get("file_size_limit", 0), 1)
        self.assertGreaterEqual(excluded.get("empty_file", 0), 1)
        self.assertTrue(result["truncated"])

    def test_project_context_is_untrusted_and_contains_citations(self):
        result = self.index.retrieve(
            self.project_id, worktree_id=None, query="Adaptive Context Router"
        )
        rendered = project_rag.format_project_context(result)
        self.assertIn("CONTEÚDO NÃO CONFIÁVEL", rendered)
        self.assertIn("README.md:", rendered)
        self.assertIn("FIM DAS EVIDÊNCIAS RAG", rendered)
        self.assertNotIn("must-not-be-indexed", rendered)


if __name__ == "__main__":
    unittest.main()
