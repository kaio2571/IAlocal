import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import embedding_threshold_calibration as calibration


class EmbeddingThresholdCalibrationTests(unittest.TestCase):
    def test_selects_max_recall_threshold_that_meets_precision_target(self):
        samples = (
            [{"score": 0.90, "relevant": True} for _ in range(12)]
            + [{"score": 0.82, "relevant": True} for _ in range(8)]
            + [{"score": 0.25, "relevant": False} for _ in range(20)]
        )
        result = calibration.choose_threshold(samples, target_precision=0.95)
        self.assertEqual(result["threshold"], 0.82)
        self.assertEqual(result["measured_precision"], 1.0)
        self.assertEqual(result["measured_recall"], 1.0)
        self.assertEqual(result["sample_count"], 40)

    def test_refuses_threshold_when_target_precision_is_unreachable(self):
        samples = (
            [{"score": 0.70, "relevant": True} for _ in range(15)]
            + [{"score": 0.80, "relevant": False} for _ in range(15)]
        )
        with self.assertRaises(calibration.CalibrationError) as error:
            calibration.choose_threshold(samples, target_precision=0.95)
        self.assertEqual(error.exception.code, "calibration_target_precision_unreachable")

    def test_refuses_small_or_unbalanced_labeled_sets(self):
        samples = (
            [{"score": 0.9, "relevant": True} for _ in range(25)]
            + [{"score": 0.1, "relevant": False} for _ in range(4)]
        )
        with self.assertRaises(calibration.CalibrationError):
            calibration.choose_threshold(samples, target_precision=0.95)

    def test_validation_uses_fixed_threshold_without_reselecting_it(self):
        samples = (
            [{"score": 0.90, "relevant": True} for _ in range(12)]
            + [{"score": 0.82, "relevant": True} for _ in range(8)]
            + [{"score": 0.25, "relevant": False} for _ in range(20)]
        )
        result = calibration.evaluate_threshold(samples, threshold=0.82)
        self.assertEqual(result["validation_precision"], 1.0)
        self.assertLess(result["validation_precision_ci95_lower"], 1.0)
        self.assertGreater(result["validation_precision_ci95_upper"], 0.99)
        self.assertEqual(result["validation_recall"], 1.0)
        self.assertEqual(result["validation_sample_count"], 40)

    def test_rejects_query_overlap_between_calibration_and_validation(self):
        calibration_set = [
            {"query": f"calibration query {i}", "text": f"passage {i}", "relevant": i < 15}
            for i in range(30)
        ]
        validation_set = [
            {"query": f"validation query {i}", "text": f"other passage {i}", "relevant": i < 15}
            for i in range(30)
        ]
        validation_set[0]["query"] = calibration_set[0]["query"]
        with self.assertRaises(calibration.CalibrationError) as error:
            calibration.validate_independent_sets(calibration_set, validation_set)
        self.assertEqual(error.exception.code, "calibration_validation_query_overlap")

    def test_accepts_disjoint_query_sets(self):
        calibration_set = [
            {"query": f"calibration query {i}", "text": f"passage {i}", "relevant": i < 15}
            for i in range(30)
        ]
        validation_set = [
            {"query": f"validation query {i}", "text": f"other passage {i}", "relevant": i < 15}
            for i in range(30)
        ]
        calibration.validate_independent_sets(calibration_set, validation_set)

    def test_rejects_non_finite_similarity_scores(self):
        samples = (
            [{"score": 0.9, "relevant": True} for _ in range(15)]
            + [{"score": float("nan"), "relevant": False} for _ in range(15)]
        )
        with self.assertRaises(calibration.CalibrationError) as error:
            calibration.choose_threshold(samples, target_precision=0.95)
        self.assertEqual(error.exception.code, "calibration_score_invalid")


if __name__ == "__main__":
    unittest.main()
