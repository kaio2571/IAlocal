# SPDX-License-Identifier: GPL-2.0-only
"""Integration tests for cross-conversation memory, Adaptive-RAG gating, dynamic budgets, and benchmark."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parents[1]
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

import conversation_memory  # noqa: E402
import rag_benchmark  # noqa: E402


class RagUpgradesTests(unittest.TestCase):
    def test_cross_conversation_memory_with_current_boost(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            mgr = conversation_memory.ConversationMemoryManager(Path(tmpdir))
            mgr.persist_incoming(
                "conv_past",
                [
                    {"role": "user", "content": "Qual porta usamos no servidor MCP?"},
                    {"role": "assistant", "content": "Configuramos o servidor MCP na porta 47653 com JSON-RPC 2.0."},
                ],
            )
            mgr.persist_incoming(
                "conv_now",
                [
                    {"role": "user", "content": "Vamos continuar trabalhando no projeto."},
                    {"role": "assistant", "content": "Certo, pronto para continuar."},
                ],
            )
            prepared = mgr.prepare_context(
                "conv_now",
                [{"role": "user", "content": "Lembra qual porta configuramos para o servidor MCP?"}],
                include_cross_conversation=True,
            )
            self.assertTrue(prepared["retrieval_performed"])
            self.assertGreaterEqual(prepared["retrieval_results"], 1)
            system_msg = prepared["messages"][0]["content"]
            self.assertIn("47653", system_msg)

    def test_adaptive_rag_gating_multilingual_and_chitchat_abstention(self) -> None:
        self.assertFalse(conversation_memory.ConversationMemoryManager.should_retrieve("oi"))
        self.assertFalse(conversation_memory.ConversationMemoryManager.should_retrieve("Obrigado!"))
        self.assertFalse(conversation_memory.ConversationMemoryManager.should_retrieve("Explique como funciona uma GPU."))
        self.assertTrue(conversation_memory.ConversationMemoryManager.should_retrieve("What did we decide about the RAG pipeline earlier?"))
        self.assertTrue(conversation_memory.ConversationMemoryManager.should_retrieve("Como está a arquitetura do meu projeto?"))
        self.assertTrue(conversation_memory.ConversationMemoryManager.should_retrieve("Check the bug we saw in our setup."))

    def test_dynamic_rag_token_budget_scales_with_context_window(self) -> None:
        b4 = conversation_memory.compute_rag_token_budget(4096)
        b8 = conversation_memory.compute_rag_token_budget(8192)
        b16 = conversation_memory.compute_rag_token_budget(16384)
        b32 = conversation_memory.compute_rag_token_budget(32768)
        self.assertLess(b4["retrieval_budget_tokens"], b8["retrieval_budget_tokens"])
        self.assertLess(b8["retrieval_budget_tokens"], b16["retrieval_budget_tokens"])
        self.assertLess(b16["retrieval_budget_tokens"], b32["retrieval_budget_tokens"])

    def test_scientific_benchmark_runs_offline_and_improves_over_baseline(self) -> None:
        report = rag_benchmark.run_benchmark()
        self.assertEqual(report["queries_evaluated"], 12)
        by_mode = {row["mode"]: row for row in report["results"]}
        base = by_mode["1. BM25-only (baseline)"]
        ctx = by_mode["2. Contextual BM25 (Anthropic 2024)"]
        pro = by_mode["4. Hybrid + Contextual + MMR + Lost-in-the-Middle"]
        self.assertGreater(ctx["recall_at_5"], base["recall_at_5"])
        self.assertGreater(pro["recall_at_5"], base["recall_at_5"])
        self.assertGreater(pro["diversity_at_5"], base["diversity_at_5"])
        self.assertGreater(pro["mrr"], base["mrr"])


if __name__ == "__main__":
    unittest.main()
