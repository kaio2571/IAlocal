import unittest

import chat_context_budget as budget


class ChatContextBudgetTests(unittest.TestCase):
    def test_small_prompt_is_admitted_with_explicit_reserves(self):
        plan = budget.plan_chat_context(
            [{"role": "user", "content": "Responda em português."}],
            context_tokens=4096,
            output_tokens=1024,
        )
        self.assertEqual(plan["status"], "accepted")
        self.assertEqual(plan["context_window_tokens"], 4096)
        self.assertEqual(plan["output_reserve_tokens"], 1024)
        self.assertEqual(plan["instruction_margin_tokens"], 256)
        self.assertEqual(plan["estimator"], budget.TOKEN_ESTIMATOR_ID)
        self.assertFalse(plan["estimate_is_exact_token_count"])
        self.assertGreaterEqual(plan["remaining_prompt_tokens"], 0)

    def test_prompt_that_exceeds_window_is_rejected_before_dispatch(self):
        messages = [{"role": "user", "content": "A" * 6000}]
        with self.assertRaises(budget.ChatContextBudgetError) as raised:
            budget.plan_chat_context(messages, context_tokens=4096, output_tokens=2048)
        self.assertEqual(raised.exception.code, "chat_context_budget_exceeded")
        self.assertGreater(raised.exception.details["estimated_excess_tokens"], 0)
        self.assertEqual(raised.exception.details["context_window_tokens"], 4096)
        self.assertIn("token_estimator", raised.exception.details)

    def test_output_reserve_is_included_in_admission(self):
        messages = [{"role": "user", "content": "A" * 1500}]
        with self.assertRaises(budget.ChatContextBudgetError):
            budget.plan_chat_context(messages, context_tokens=2048, output_tokens=1024)
        plan = budget.plan_chat_context(
            messages, context_tokens=2048, output_tokens=512,
        )
        self.assertLessEqual(plan["estimated_total_with_reserve"], 2048)

    def test_margin_scales_down_for_small_validated_windows(self):
        plan = budget.plan_chat_context(
            [{"role": "user", "content": "ok"}],
            context_tokens=512,
            output_tokens=128,
        )
        self.assertEqual(plan["instruction_margin_tokens"], 64)

    def test_rejects_invalid_context_output_and_message_shapes(self):
        messages = [{"role": "user", "content": "ok"}]
        for value in (True, 0, -1, "2048"):
            with self.subTest(context=value), self.assertRaises(ValueError):
                budget.plan_chat_context(messages, context_tokens=value, output_tokens=128)
        for value in (True, 0, -1, 4097, "512"):
            with self.subTest(output=value), self.assertRaises(ValueError):
                budget.plan_chat_context(messages, context_tokens=4096, output_tokens=value)
        for invalid in (
            [],
            [{"role": "tool", "content": "not allowed"}],
            [{"role": "user", "content": ""}],
            [{"role": "user", "content": chr(0xD800)}],
            [{"role": "user", "content": "A" * (budget.MAX_MESSAGE_BYTES + 1)}],
        ):
            with self.subTest(invalid=type(invalid).__name__), self.assertRaises(ValueError):
                budget.plan_chat_context(invalid, context_tokens=4096, output_tokens=512)

    def test_tool_call_history_and_tool_results_are_counted_in_context_budget(self):
        messages = [
            {"role": "user", "content": "Leia o README."},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "type": "function",
                    "function": {
                        "name": "codehub_read_file",
                        "arguments": {"path": "README.md"},
                    },
                }],
            },
            {
                "role": "tool",
                "tool_name": "codehub_read_file",
                "content": '{"content":"# Projeto"}',
            },
        ]
        estimate = budget.estimate_prompt_tokens(messages)
        self.assertEqual(estimate["message_count"], 3)
        self.assertGreater(estimate["content_bytes"], len('{"content":"# Projeto"}'.encode("utf-8")))
        plan = budget.plan_chat_context(
            messages, context_tokens=4096, output_tokens=1024
        )
        self.assertEqual(plan["status"], "accepted")
        self.assertGreater(plan["estimated_prompt_tokens"], 0)

    def test_tool_result_and_assistant_tool_call_shapes_are_strict(self):
        invalid_messages = [
            [
                {"role": "user", "content": "Leia."},
                {"role": "tool", "content": "resultado sem tool_name"},
            ],
            [
                {"role": "user", "content": "Leia."},
                {"role": "assistant", "content": "", "tool_calls": []},
            ],
            [
                {"role": "user", "content": "Leia."},
                {"role": "user", "content": "Não pode declarar tool_calls", "tool_calls": [{"x": 1}]},
            ],
        ]
        for messages in invalid_messages:
            with self.subTest(messages=messages), self.assertRaises(ValueError):
                budget.estimate_prompt_tokens(messages)

    def test_conversation_byte_ceiling_is_enforced(self):
        messages = [
            {"role": "user", "content": "A" * 104_858},
            {"role": "assistant", "content": "B" * 104_858},
            {"role": "user", "content": "C" * 104_858},
            {"role": "assistant", "content": "D" * 104_858},
            {"role": "user", "content": "E" * 104_858},
        ]
        with self.assertRaisesRegex(ValueError, "conversation_too_large"):
            budget.plan_chat_context(messages, context_tokens=16_384, output_tokens=1024)


if __name__ == "__main__":
    unittest.main()
