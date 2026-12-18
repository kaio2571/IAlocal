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
