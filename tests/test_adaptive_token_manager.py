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
            {"num_ctx": 16384, "num_predict": 6144},
        )

    def test_output_is_bounded_by_half_context(self):
        self.assertEqual(
            adaptive_token_manager.build_generation_options(
                context_tokens=2048, output_tokens=4096
            ),
            {"num_ctx": 2048, "num_predict": 1024},
        )

    def test_think_profiles_define_bounded_token_and_time_budgets(self):
        expected = {
            "normal": (2048, 600, 90),
            "deep": (4096, 900, 120),
            "extended": (6144, 1200, 180),
        }
        for mode, (tokens, seconds, idle) in expected.items():
            with self.subTest(mode=mode):
                profile = adaptive_token_manager.resolve_think_profile(mode)
                self.assertEqual(profile["output_tokens"], tokens)
                self.assertEqual(profile["max_seconds"], seconds)
                self.assertEqual(profile["idle_seconds"], idle)
        self.assertEqual(adaptive_token_manager.resolve_think_profile("unknown")["output_tokens"], 2048)

    def test_extended_profile_selects_context_for_full_output_budget(self):
        self.assertEqual(
            adaptive_token_manager.select_context_window(
                max_context_tokens=16384,
                estimated_prompt_tokens=900,
                output_tokens=6144,
                margin_tokens=256,
            ),
            16384,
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



    def test_select_context_window_uses_smallest_safe_tier(self):
        self.assertEqual(
            adaptive_token_manager.select_context_window(
                max_context_tokens=8192,
                estimated_prompt_tokens=900,
                output_tokens=2048,
                margin_tokens=256,
            ),
            4096,
        )

    def test_select_context_window_grows_for_larger_prompt_and_preserves_maximum(self):
        self.assertEqual(
            adaptive_token_manager.select_context_window(
                max_context_tokens=16384,
                estimated_prompt_tokens=6000,
                output_tokens=2048,
                margin_tokens=256,
            ),
            16384,
        )
        self.assertEqual(
            adaptive_token_manager.select_context_window(
                max_context_tokens=8192,
                estimated_prompt_tokens=7000,
                output_tokens=2048,
                margin_tokens=256,
            ),
            8192,
        )

    def test_empty_response_retry_is_bounded_and_preserves_admitted_budget(self):
        options = {"num_ctx": 8192, "num_predict": 1536, "temperature": 0.7}
        retry = adaptive_token_manager.build_empty_response_retry_options(options)
        self.assertEqual(retry["num_ctx"], options["num_ctx"])
        self.assertEqual(retry["num_predict"], options["num_predict"])
        self.assertEqual(retry["temperature"], 0.0)
        self.assertIsNone(adaptive_token_manager.build_empty_response_retry_options(retry, attempt_index=1))
        self.assertIsNone(adaptive_token_manager.build_empty_response_retry_options(retry, attempt_index=2))
        self.assertEqual(options["temperature"], 0.7)

    def test_empty_response_retry_rejects_unadmitted_or_invalid_budgets(self):
        for options in ({}, {"num_ctx": 1024, "num_predict": 512}, {"num_ctx": 4096, "num_predict": 4096}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                adaptive_token_manager.build_empty_response_retry_options(options)

    def test_select_context_window_rejects_invalid_inputs(self):
        for kwargs in (
            {"max_context_tokens": True, "estimated_prompt_tokens": 10, "output_tokens": 512},
            {"max_context_tokens": 8192, "estimated_prompt_tokens": -1, "output_tokens": 512},
            {"max_context_tokens": 8192, "estimated_prompt_tokens": 10, "output_tokens": False},
            {"max_context_tokens": 8192, "estimated_prompt_tokens": 10, "output_tokens": 512, "margin_tokens": -1},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                adaptive_token_manager.select_context_window(**kwargs)

if __name__ == "__main__":
    unittest.main()
