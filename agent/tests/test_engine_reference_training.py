import json
import math
import tempfile
import unittest
from pathlib import Path
from engine_reference_training import BigramModel

class ReferenceTrainingTests(unittest.TestCase):
    def test_learning_and_checkpoint(self):
        model = BigramModel(["a", "b"])
        before = model.probabilities(0)[1]
        losses = model.train("ab"*100, 500)
        self.assertTrue(all(math.isfinite(x) for x in losses))
        self.assertGreater(model.probabilities(0)[1], before)
        self.assertLess(sum(losses[-50:]), sum(losses[:50]))
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/"model.json"
            model.save(path)
            self.assertEqual(json.loads(path.read_text())["weights"], model.weights)
            with self.assertRaises(FileExistsError):
                model.save(path)

    def test_limits(self):
        with self.assertRaises(ValueError):
            BigramModel(["a"])
        with self.assertRaises(ValueError):
            BigramModel(["a","b"]).train("ab", 10001)
