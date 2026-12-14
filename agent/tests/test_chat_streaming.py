import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import chat_streaming


class TextDeltaBatcherTests(unittest.TestCase):
    def test_adjacent_fragments_are_coalesced_without_loss(self):
        emitted = []
        batcher = chat_streaming.TextDeltaBatcher(
            lambda kind, text: emitted.append((kind, text)),
            max_chars=100,
            max_interval_seconds=1.0,
            clock=lambda: 0.0,
        )
        fragments = ["Olá", " ", "mundo", " 🌱", "!"]
        for fragment in fragments:
            batcher.push("delta", fragment)
        self.assertEqual(emitted, [])
        self.assertEqual(batcher.pending_chars, sum(map(len, fragments)))
        self.assertTrue(batcher.flush())
        self.assertEqual(emitted, [("delta", "".join(fragments))])
        self.assertFalse(batcher.flush())

    def test_first_fragment_can_be_emitted_immediately(self):
        emitted = []
        batcher = chat_streaming.TextDeltaBatcher(
            lambda kind, text: emitted.append((kind, text)),
            max_chars=100,
            max_interval_seconds=1.0,
            clock=lambda: 0.0,
        )
        batcher.push("delta", "primeiro")
        batcher.push("delta", " token", immediate=True)
        self.assertEqual(emitted, [
            ("delta", "primeiro"),
            ("delta", " token"),
        ])
        self.assertEqual(batcher.pending_chars, 0)

    def test_channel_switch_flushes_previous_text_before_new_channel(self):
        emitted = []
        batcher = chat_streaming.TextDeltaBatcher(
            lambda kind, text: emitted.append((kind, text)),
            max_chars=100,
            max_interval_seconds=1.0,
            clock=lambda: 0.0,
        )
        batcher.push("thinking", "planejando ")
        batcher.push("delta", "resposta")
        self.assertEqual(emitted, [("thinking", "planejando ")])
        batcher.flush()
        self.assertEqual(emitted, [
            ("thinking", "planejando "),
            ("delta", "resposta"),
        ])

    def test_size_threshold_flushes_large_bursts(self):
        emitted = []
        batcher = chat_streaming.TextDeltaBatcher(
            lambda kind, text: emitted.append((kind, text)),
            max_chars=8,
            max_interval_seconds=10.0,
            clock=lambda: 1.0,
        )
        batcher.push("delta", "1234")
        batcher.push("delta", "5678")
        self.assertEqual(emitted, [("delta", "12345678")])
        self.assertEqual(batcher.pending_chars, 0)

    def test_time_threshold_flushes_without_a_timer(self):
        now = [0.0]
        emitted = []
        batcher = chat_streaming.TextDeltaBatcher(
            lambda kind, text: emitted.append((kind, text)),
            max_chars=100,
            max_interval_seconds=0.016,
            clock=lambda: now[0],
        )
        batcher.push("delta", "a")
        now[0] = 0.017
        batcher.push("delta", "b")
        self.assertEqual(emitted, [("delta", "ab")])

    def test_unicode_is_preserved_when_batching(self):
        emitted = []
        batcher = chat_streaming.TextDeltaBatcher(
            lambda kind, text: emitted.append((kind, text)),
            max_chars=100,
            max_interval_seconds=1.0,
            clock=lambda: 0.0,
        )
        expected = "ação 🧠 — coração"
        for char in expected:
            batcher.push("delta", char)
        batcher.flush()
        self.assertEqual(emitted[0][1], expected)

    def test_invalid_configuration_and_channels_are_rejected(self):
        with self.assertRaises(ValueError):
            chat_streaming.TextDeltaBatcher(None)
        with self.assertRaises(ValueError):
            chat_streaming.TextDeltaBatcher(lambda _kind, _text: None, max_chars=0)
        batcher = chat_streaming.TextDeltaBatcher(lambda _kind, _text: None)
        with self.assertRaises(ValueError):
            batcher.push("status", "not text")
        with self.assertRaises(ValueError):
            batcher.push("delta", object())




class LiveGenerationMetricsTests(unittest.TestCase):
    def test_live_count_is_explicitly_estimated_and_rate_appears_after_warmup(self):
        now = [10.0]
        tracker = chat_streaming.LiveGenerationMetrics(clock=lambda: now[0])

        first = tracker.observe_text("abcd")
        self.assertEqual(first["phase"], "streaming")
        self.assertEqual(first["estimated_eval_count"], 1)
        self.assertIsNone(first["estimated_output_tokens_per_second"])
        self.assertTrue(first["metrics_estimated"])

        now[0] = 10.3
        second = tracker.observe_text("efgh")
        self.assertEqual(second["estimated_eval_count"], 2)
        self.assertIsNone(second["estimated_output_tokens_per_second"])

        now[0] = 10.8
        third = tracker.observe_text("ijklmnop")
        self.assertEqual(third["estimated_eval_count"], 4)
        self.assertEqual(third["estimated_output_tokens_per_second"], 5.0)
        self.assertEqual(third["generation_elapsed_ms"], 800.0)

    def test_content_character_progress_is_monotonic_and_combines_with_thinking(self):
        now = [2.0]
        tracker = chat_streaming.LiveGenerationMetrics(clock=lambda: now[0])
        first = tracker.observe_content_characters(8)
        self.assertEqual(first["estimated_eval_count"], 2)
        now[0] += 0.3
        self.assertIsNone(tracker.observe_content_characters(4))
        self.assertEqual(tracker.generated_characters, 8)
        now[0] += 0.3
        snapshot = tracker.observe_text("abcd")
        self.assertEqual(snapshot["estimated_eval_count"], 3)
        self.assertEqual(tracker.generated_characters, 12)

    def test_live_metrics_throttles_transport_events_without_losing_count(self):
        now = [0.0]
        tracker = chat_streaming.LiveGenerationMetrics(clock=lambda: now[0])
        self.assertIsNotNone(tracker.observe_text("abcd"))
        now[0] = 0.1
        self.assertIsNone(tracker.observe_text("efgh"))
        self.assertEqual(tracker.generated_characters, 8)
        now[0] = 0.25
        snapshot = tracker.observe_text("ijkl")
        self.assertEqual(snapshot["estimated_eval_count"], 3)

    def test_invalid_live_metrics_configuration_and_input_are_rejected(self):
        with self.assertRaises(ValueError):
            chat_streaming.LiveGenerationMetrics(chars_per_token=0)
        with self.assertRaises(ValueError):
            chat_streaming.LiveGenerationMetrics(min_emit_interval_seconds=0)
        with self.assertRaises(ValueError):
            chat_streaming.LiveGenerationMetrics(chars_per_token=float("nan"))
        with self.assertRaises(ValueError):
            chat_streaming.LiveGenerationMetrics(min_emit_interval_seconds=float("inf"))
        tracker = chat_streaming.LiveGenerationMetrics()
        with self.assertRaises(ValueError):
            tracker.observe_text(object())
        with self.assertRaises(ValueError):
            tracker.observe_content_characters(True)
        with self.assertRaises(ValueError):
            tracker.observe_content_characters(-1)


if __name__ == "__main__":
    unittest.main()
