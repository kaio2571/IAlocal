from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest import mock
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import adaptive_context_resolver
import adaptive_tool_router
import codehub
import context_association_graph
import project_rag
import project_rag_semantic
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
        self.semantic_env = mock.patch.dict(
            os.environ, {"IALOCAL_SEMANTIC_RETRIEVAL": "0"}
        )
        self.semantic_env.start()
        self.addCleanup(self.semantic_env.stop)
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

    def test_hybrid_semantic_search_finds_related_code_without_shared_keywords(self):
        class FakeProjectEmbeddingClient:
            model = "fake-project-embedding-v1"
            embedding_profile = "fake-project-profile-v1"

            def __init__(self):
                self.batch_sizes = []

            def model_identity(self):
                return {
                    "model": self.model,
                    "digest": hashlib.sha256(self.model.encode("utf-8")).hexdigest(),
                    "size_bytes": 64 * 1024 * 1024,
                }

            def embed(self, texts, *, task="document", title=None):
                self.batch_sizes.append(len(texts))
                vectors = []
                for value in texts:
                    normalized = value.casefold()
                    if task == "query" and "transient inference state" in normalized:
                        vectors.append([1.0, 0.0, 0.0])
                    elif task == "document" and "kv cache pages" in normalized:
                        vectors.append([1.0, 0.0, 0.0])
                    else:
                        vectors.append([0.0, 1.0, 0.0])
                return vectors

        (self.repo / "kv_lifecycle.py").write_text(
            "class KVCacheLifecycle:\n"
            "    description = 'KV cache pages are evicted by the model lifecycle coordinator.'\n",
            encoding="utf-8",
        )
        git(self.repo, "add", "kv_lifecycle.py")
        git(self.repo, "commit", "-m", "add KV cache lifecycle reference")

        embedding_client = FakeProjectEmbeddingClient()
        semantic_index = project_rag.ProjectRagIndex(
            self.ai_root,
            self.service,
            semantic_client=embedding_client,
            semantic_batch_size=1,
        )
        with (
            mock.patch.dict(os.environ, {"IALOCAL_SEMANTIC_RETRIEVAL": "1"}),
            mock.patch.object(
                project_rag_semantic.adaptive_memory_controller,
                "plan_embedding_admission",
                return_value={"admitted": True, "reason": "test"},
            ),
            mock.patch.object(
                project_rag_semantic.model_runtime_lifecycle,
                "exclusive_runtime_lease",
                return_value=nullcontext(),
            ),
        ):
            result = semantic_index.retrieve(
                self.project_id,
                worktree_id=None,
                query="Where is transient inference state retained after each output token?",
                limit=5,
            )
        self.assertEqual(result["retriever"], "hybrid_bm25_semantic")
        self.assertEqual(result["semantic_status"], "active")
        self.assertIn("kv_lifecycle.py", {item["path"] for item in result["results"]})
        self.assertTrue(embedding_client.batch_sizes)
        self.assertEqual(max(embedding_client.batch_sizes), 1)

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
