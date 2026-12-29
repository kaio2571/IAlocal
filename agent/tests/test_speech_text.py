"""Focused unit tests for text-to-speech input normalization."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import speech_text


class SpeechTextNormalizationTests(unittest.TestCase):
    def test_removes_emoji_clusters_without_corrupting_words_or_punctuation(self):
        self.assertEqual(
            speech_text.normalize_speech_text("Olá 👋🏽, tudo bem? 😀🚀"),
            "Olá, tudo bem?",
        )
        self.assertEqual(
            speech_text.normalize_speech_text("Família 👨‍👩‍👧‍👦 e bandeira 🇧🇷."),
            "Família e bandeira.",
        )

    def test_removes_keycap_emoji_but_preserves_numbers_and_units(self):
        self.assertEqual(
            speech_text.normalize_speech_text("Passo 1️⃣: avance 2.5°C."),
            "Passo: avance 2.5°C.",
        )

    def test_preserves_text_presentation_symbols_and_accented_text(self):
        value = "Texto sem emoji mantém acentos: ação, coração. Copyright © 2026. A marca é ™."
        self.assertEqual(speech_text.normalize_speech_text(value), value)

    def test_removes_emoji_only_input(self):
        self.assertEqual(speech_text.normalize_speech_text("😀🚀👋"), "")

    def test_empty_and_none_input_return_empty_text(self):
        self.assertEqual(speech_text.normalize_speech_text(""), "")
        self.assertEqual(speech_text.normalize_speech_text(None), "")


if __name__ == "__main__":
    unittest.main()
