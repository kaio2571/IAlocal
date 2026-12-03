import unittest

from agent import adaptive_token_manager


class AdaptiveTokenManagerTests(unittest.TestCase):
    def test_defaults_are_explicit_and_bounded(self):
        self.assertEqual(
            adaptive_token_manager.build_generation_options(),
            {"num_ctx": 8192, "num_predict": 2048},
        )

    def test_context_and_output_are_clamped(self):
        self.assertEqual(
            adaptive_token_manager.build_generation_options(
                context_tokens=100000, output_tokens=9000
            ),
            {"num_ctx": 16384, "num_predict": 4096},
        )

    def test_output_is_bounded_by_half_context(self):
        self.assertEqual(
            adaptive_token_manager.build_generation_options(
                context_tokens=2048, output_tokens=4096
            ),
            {"num_ctx": 2048, "num_predict": 1024},
        )

    def test_output_is_reclamped_after_context_override(self):
        self.assertEqual(
            adaptive_token_manager.build_generation_options(
                overrides={"num_ctx": 2048, "num_predict": 4096}
            ),
            {"num_ctx": 2048, "num_predict": 1024},
        )

    def test_temperature_override_is_preserved(self):
        self.assertEqual(
            adaptive_token_manager.build_generation_options(
                overrides={"temperature": 0.1}
            ),
            {"num_ctx": 8192, "num_predict": 2048, "temperature": 0.1},
        )

    def test_invalid_budgets_are_rejected(self):
        for kwargs in (
            {"context_tokens": True},
            {"output_tokens": False},
            {"output_tokens": -1},
            {"overrides": {"num_predict": -1}},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    adaptive_token_manager.build_generation_options(**kwargs)


if __name__ == "__main__":
    unittest.main()
