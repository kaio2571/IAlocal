from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import evaluate_conversation_memory


class ConversationMemoryEvaluationTests(unittest.TestCase):
    def test_ranking_metrics_reward_relevant_items_at_the_top(self):
        relevant = {"answer-1", "answer-2"}
        best = evaluate_conversation_memory.ranking_metrics(
            ["answer-1", "answer-2", "noise"], relevant, k=3
        )
        worse = evaluate_conversation_memory.ranking_metrics(
            ["noise", "answer-1", "noise-2"], relevant, k=3
        )
        self.assertEqual(best["recall"], 1.0)
        self.assertEqual(best["mrr"], 1.0)
        self.assertGreater(best["ndcg"], worse["ndcg"])
        self.assertGreater(best["precision"], worse["precision"])

    def test_evaluator_measures_trigger_recall_and_abstention(self):
        cases = [
            {
                "conversation_id": "eval-recall",
                "history": [
                    {"id": "gpu-choice", "role": "assistant",
                     "content": "Escolhemos a RX 5700 XT com 8 GB de VRAM para o runtime."}
                ],
                "query": "Qual era aquela GPU que escolhemos?",
                "relevant_message_ids": ["gpu-choice"],
            },
            {
                "conversation_id": "eval-abstain",
                "history": [
                    {"id": "old-topic", "role": "assistant",
                     "content": "A conversa registrou apenas um teste de SQLite."}
                ],
                "query": "Qual era aquela placa de vídeo?",
                "relevant_message_ids": [],
                "should_abstain": True,
            },
        ]
        with tempfile.TemporaryDirectory() as temporary:
            result = evaluate_conversation_memory.evaluate_dataset(
                cases, temporary, limit=6
            )
        metrics = result["metrics"]
        self.assertEqual(result["cases"], 2)
        self.assertEqual(metrics["recall_at_6"], 1.0)
        self.assertEqual(metrics["trigger_recall"], 1.0)
        self.assertGreaterEqual(metrics["abstention_accuracy"], 0.5)
        self.assertIn("latency_ms_p95", metrics)


if __name__ == "__main__":
    unittest.main()
