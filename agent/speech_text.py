"""Pure text normalization helpers for local text-to-speech input.

This module deliberately has no dependency on the Agent runtime so it can be
tested and reused independently.
"""
from __future__ import annotations

import re

_EMOJI_RANGES = (
    (0x1F000, 0x1FAFF),  # Flags, pictographs, modifiers and supplemental emoji.
    (0x2600, 0x27BF),    # Miscellaneous symbols and dingbats.
    (0x2300, 0x23FF),    # Technical symbols with emoji presentation.
    (0x2B00, 0x2BFF),    # Arrows and geometric emoji.
    (0x2194, 0x21AA),
    (0x25AA, 0x25FE),
    (0x2934, 0x2935),
)
_EMOJI_TEXT_PRESENTATION_SINGLETONS = frozenset({
    0x00A9, 0x00AE, 0x203C, 0x2049, 0x2122, 0x2139,
    0x24C2, 0x3030, 0x303D, 0x3297, 0x3299,
})
def _is_emoji_codepoint(codepoint: int) -> bool:
    return any(start <= codepoint <= end for start, end in _EMOJI_RANGES)


def normalize_speech_text(value: str) -> str:
    """Remove pictographic emoji clusters before text reaches a local TTS engine."""
    source = str(value or "")
    source = re.sub(r"[#*0-9]\ufe0f?\u20e3", " ", source)
    chars = list(source)
    result: list[str] = []

    def adjacent_emoji(index: int, step: int) -> bool:
        index += step
        while 0 <= index < len(chars):
            point = ord(chars[index])
            if point in {0x200D, 0xFE0E, 0xFE0F, 0x20E3} or 0x1F3FB <= point <= 0x1F3FF:
                index += step
                continue
            return _is_emoji_codepoint(point)
        return False

    for index, char in enumerate(chars):
        codepoint = ord(char)
        if codepoint in _EMOJI_TEXT_PRESENTATION_SINGLETONS:
            if index + 1 < len(chars) and ord(chars[index + 1]) == 0xFE0F:
                result.append(" ")
            else:
                result.append(char)
            continue
        if _is_emoji_codepoint(codepoint):
            result.append(" ")
            continue
        if codepoint in {0xFE0E, 0xFE0F, 0x20E3} or 0xE0020 <= codepoint <= 0xE007F:
            continue
        if codepoint == 0x200D and (adjacent_emoji(index, -1) or adjacent_emoji(index, 1)):
            continue
        result.append(char)

    cleaned = "".join(result)
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()
