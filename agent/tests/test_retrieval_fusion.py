import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import retrieval_fusion


class ReciprocalRankFusionTests(unittest.TestCase):
    def test_fuses_two_rankings_using_one_based_reciprocal_ranks(self):
        lexical = [
            {"candidate_id": "A", "content": "lexical A"},
            {"candidate_id": "B", "content": "lexical B"},
        ]
        semantic = [
            {"candidate_id": "B", "content": "semantic B"},
            {"candidate_id": "C", "content": "semantic C"},
        ]
        result = retrieval_fusion.reciprocal_rank_fusion(
            [lexical, semantic], rank_constant=60
        )
        self.assertEqual([item["candidate_id"] for item in result], ["B", "A", "C"])
        self.assertAlmostEqual(result[0]["fusion_score"], (1 / 62) + (1 / 61))
        self.assertEqual(result[0]["retrieval_sources"], [0, 1])
        self.assertEqual(result[0]["preferred_retriever"], 1)
        self.assertEqual(result[0]["content"], "semantic B")

    def test_payload_preference_preserves_semantic_window_without_changing_rank(self):
        lexical = [
            {"candidate_id": "A", "content": "lexical short", "retrieval_source": "lexical"}
        ]
        semantic = [
            {"candidate_id": "A", "content": "semantic full window", "retrieval_source": "semantic"},
            {"candidate_id": "B", "content": "semantic B", "retrieval_source": "semantic"},
        ]
        result = retrieval_fusion.reciprocal_rank_fusion(
            [lexical, semantic],
            rank_constant=60,
            payload_preference=(1, 0),
        )
        selected = next(item for item in result if item["candidate_id"] == "A")
        self.assertEqual(selected["content"], "semantic full window")
        self.assertEqual(selected["preferred_retriever"], 0)
        self.assertEqual(selected["payload_retriever"], 1)
        self.assertEqual(selected["retrieval_sources"], [0, 1])

    def test_invalid_payload_preference_is_rejected(self):
        for preference in ([2, 0], [0, 0], [-1], "semantic"):
            with self.subTest(preference=preference):
                with self.assertRaises(retrieval_fusion.RetrievalFusionError):
                    retrieval_fusion.reciprocal_rank_fusion(
                        [[], []], payload_preference=preference
                    )

    def test_deduplicates_within_one_route_without_changing_original_rank(self):
        result = retrieval_fusion.reciprocal_rank_fusion([[
            {"candidate_id": "A", "content": "first"},
            {"candidate_id": "A", "content": "duplicate"},
            {"candidate_id": "B", "content": "second"},
        ]], rank_constant=0)
        self.assertEqual([item["candidate_id"] for item in result], ["A", "B"])
        self.assertAlmostEqual(result[1]["fusion_score"], 1 / 3)

    def test_weights_allow_an_ablation_or_route_preference(self):
        result = retrieval_fusion.reciprocal_rank_fusion(
            [
                [{"candidate_id": "lexical"}],
                [{"candidate_id": "semantic"}],
            ],
            weights=[1.0, 0.0],
        )
        self.assertEqual([item["candidate_id"] for item in result], ["lexical"])

    def test_equal_scores_have_stable_candidate_id_order(self):
        result = retrieval_fusion.reciprocal_rank_fusion([
            [{"candidate_id": "z"}],
            [{"candidate_id": "a"}],
        ], rank_constant=60)
        self.assertEqual([item["candidate_id"] for item in result], ["a", "z"])

    def test_limit_is_applied_after_global_fusion(self):
        result = retrieval_fusion.reciprocal_rank_fusion(
            [
                [{"candidate_id": "a"}, {"candidate_id": "b"}],
                [{"candidate_id": "b"}, {"candidate_id": "c"}],
            ],
            limit=2,
        )
        self.assertEqual([item["candidate_id"] for item in result], ["b", "a"])

    def test_empty_rankings_return_empty(self):
        self.assertEqual(retrieval_fusion.reciprocal_rank_fusion([]), [])
        self.assertEqual(retrieval_fusion.reciprocal_rank_fusion([[], []]), [])

    def test_invalid_weights_are_rejected(self):
        for weights in ([1.0], [-1.0, 1.0], [float("nan"), 1.0], [0.0, 0.0]):
            with self.subTest(weights=weights):
                with self.assertRaises(retrieval_fusion.RetrievalFusionError):
                    retrieval_fusion.reciprocal_rank_fusion([[], []], weights=weights)

    def test_invalid_parameters_are_rejected(self):
        with self.assertRaises(retrieval_fusion.RetrievalFusionError):
            retrieval_fusion.reciprocal_rank_fusion([], rank_constant=-1)
        with self.assertRaises(retrieval_fusion.RetrievalFusionError):
            retrieval_fusion.reciprocal_rank_fusion([], limit=0)
        with self.assertRaises(retrieval_fusion.RetrievalFusionError):
            retrieval_fusion.reciprocal_rank_fusion([[{"content": "missing id"}]])


if __name__ == "__main__":
    unittest.main()
