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


if __name__ == "__main__":
    unittest.main()
