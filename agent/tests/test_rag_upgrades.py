# SPDX-License-Identifier: GPL-2.0-only
"""Regression tests for the recovered RAG capabilities integrated on current main."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parents[1]
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

import conversation_memory  # noqa: E402
import project_rag  # noqa: E402
import rag_benchmark  # noqa: E402


class RagRecoveryIntegrationTests(unittest.TestCase):
    def test_cross_conversation_memory_requires_explicit_intent(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            manager = conversation_memory.ConversationMemoryManager(Path(tmpdir))
            manager.persist_incoming(
                "conv_past",
                [
                    {"role": "user", "content": "Qual porta usamos no servidor MCP?"},
                    {"role": "assistant", "content": "O servidor MCP foi configurado na porta 47653."},
                ],
            )
            manager.persist_incoming(
                "conv_now",
                [
                    {"role": "user", "content": "Vamos continuar o projeto."},
                    {"role": "assistant", "content": "Certo, vamos continuar."},
                ],
            )
            request = [{"role": "user", "content": "Lembra qual porta configuramos em outra conversa?"}]
            self.assertTrue(manager.should_search_cross_conversation(request[-1]["content"]))
            prepared = manager.prepare_context(
                "conv_now", request, include_cross_conversation=True
            )
            self.assertTrue(prepared["retrieval_performed"])
            self.assertTrue(prepared["cross_conversation_search"])
            self.assertGreaterEqual(prepared["retrieval_results"], 1)
            self.assertIn("47653", prepared["messages"][0]["content"])
            self.assertIn("conversa conv_past", prepared["messages"][0]["content"])

    def test_cross_conversation_search_is_off_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            manager = conversation_memory.ConversationMemoryManager(Path(tmpdir))
            prepared = manager.prepare_context(
                "conv_current",
                [{"role": "user", "content": "Lembra qual modelo usamos?"}],
            )
            self.assertFalse(prepared["cross_conversation_search"])

    def test_adaptive_gate_abstains_on_chitchat_and_understands_project_references(self) -> None:
        self.assertFalse(conversation_memory.ConversationMemoryManager.should_retrieve("oi"))
        self.assertFalse(conversation_memory.ConversationMemoryManager.should_retrieve("Obrigado!"))
        self.assertFalse(conversation_memory.ConversationMemoryManager.should_retrieve("Explique como funciona uma GPU."))
        self.assertTrue(conversation_memory.ConversationMemoryManager.should_retrieve(
            "What did we decide about the RAG pipeline earlier?"
        ))
        self.assertTrue(conversation_memory.ConversationMemoryManager.should_retrieve(
            "Como está a arquitetura do meu projeto?"
        ))
        self.assertTrue(conversation_memory.ConversationMemoryManager.should_retrieve(
            "Check the bug we saw in our setup."
        ))
        self.assertFalse(conversation_memory.ConversationMemoryManager.should_search_cross_conversation(
            "Lembra qual modelo usamos?"
        ))

    def test_dynamic_budget_scales_with_valid_context_windows(self) -> None:
        budgets = [
            conversation_memory.compute_rag_token_budget(size)
            for size in (4096, 8192, 16384, 32768)
        ]
        self.assertEqual([item["retrieval_limit"] for item in budgets], [4, 6, 8, 10])
        self.assertEqual(
            [item["retrieval_budget_tokens"] for item in budgets],
            [512, 900, 1800, 3072],
        )
        with self.assertRaises(ValueError):
            conversation_memory.compute_rag_token_budget(True)

    def test_project_chunks_index_context_headers_without_polluting_source_evidence(self) -> None:
        raw = (
            b"class AdaptiveMemoryController:\n"
            b"    def calculate_context_budget(self, available_ram):\n"
            b"        return int(available_ram * 0.4)\n"
        )
        chunks = project_rag._chunks("agent/memory.py", "a" * 40, raw)
        self.assertTrue(chunks)
        self.assertNotIn("[Contexto:", chunks[0]["content"])
        terms = json.loads(chunks[0]["terms_json"])
        self.assertTrue(any("memory" in token or "python" in token for token in terms))

    def test_memory_evidence_includes_cross_conversation_provenance(self) -> None:
        evidence = conversation_memory.ConversationMemoryManager._format_evidence(
            [{
                "conversation_id": "conv_past",
                "message_id": "message-42",
                "role": "assistant",
                "created_at": 0,
                "content": "O endpoint MCP foi configurado na porta 47653.",
            }],
            token_budget=120,
        )
        self.assertIn("conversa conv_past", evidence)
        self.assertIn("mensagem message-42", evidence)
        self.assertIn("47653", evidence)

    def test_synthetic_offline_benchmark_is_deterministic_and_regression_only(self) -> None:
        first = rag_benchmark.run_benchmark()
        second = rag_benchmark.run_benchmark()
        self.assertEqual(first["queries_evaluated"], 12)
        self.assertEqual(
            [row["recall_at_5"] for row in first["results"]],
            [row["recall_at_5"] for row in second["results"]],
        )
        self.assertGreaterEqual(first["results"][-1]["recall_at_5"], first["results"][0]["recall_at_5"])


if __name__ == "__main__":
    unittest.main()
