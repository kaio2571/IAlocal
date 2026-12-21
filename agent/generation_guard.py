"""Bounded watchdog for local text-generation streams.

Repeated-pattern detection is intentionally conservative: ordinary markup,
templates, UI controls and repeated structural elements are not a generation
loop until at least 400 characters have been emitted as the same pattern.
"""
from __future__ import annotations

import re
import time
from typing import Any


class GenerationGuardError(RuntimeError):
    """Generation exceeded a safety budget or entered a high-confidence loop."""

    def __init__(self, code: str, *, diagnostics: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.diagnostics = dict(diagnostics or {})


class GenerationGuard:
    def __init__(
        self,
        *,
        max_seconds: float = 600.0,
        idle_seconds: float = 90.0,
        max_chars: int = 2_500_000,
        repeat_block_chars: int = 192,
        repeat_count: int = 4,
        repeat_min_chars: int = 400,
        repeat_detection: bool = True,
    ) -> None:
        if type(repeat_min_chars) is not int or repeat_min_chars < 1:
            raise ValueError("repeat_min_chars_must_be_positive")
        self.started = time.monotonic()
        self.last_progress = self.started
        self.max_seconds = max_seconds
        self.idle_seconds = idle_seconds
        self.max_chars = max_chars
        self.repeat_block_chars = repeat_block_chars
        self.repeat_count = max(2, int(repeat_count))
        self.repeat_min_chars = repeat_min_chars
        self.repeat_detection = bool(repeat_detection)
        self.total_chars = 0
        self._tail = ""

    @staticmethod
    def _diagnostic_excerpt(value: str, maximum: int = 160) -> str:
        excerpt = re.sub(
            r"(?i)\b(token|password|passwd|authorization|api[_-]?key|secret)\s*[:=]\s*[^\s,;]+",
            r"\1=[REDACTED]",
            value,
        )
        return excerpt[:maximum]

    def touch(self) -> None:
        """Record model activity without counting private reasoning as visible output."""
        now = time.monotonic()
        if now - self.started > self.max_seconds:
            raise GenerationGuardError("generation_timeout")
        if now - self.last_progress > self.idle_seconds:
            raise GenerationGuardError("generation_idle_timeout")
        self.last_progress = now

    def feed(self, chunk: str) -> None:
        if not isinstance(chunk, str):
            raise GenerationGuardError("generation_invalid_chunk")
        if not chunk:
            return
        self.touch()
        self.total_chars += len(chunk)
        if self.total_chars > self.max_chars:
            raise GenerationGuardError("generation_output_limit")

        # HTML/code generation has a separate bounded artifact protocol:
        # per-call token limits, an artifact byte ceiling and MAX_ARTIFACT_CHUNKS.
        # Its legitimate repeated tags/cells must not be treated as prose loops.
        if self.repeat_detection:
            window_chars = max(
                1024,
                self.repeat_min_chars + 512,
                self.repeat_block_chars * self.repeat_count,
            )
            combined = self._tail + chunk
            suffix = combined[-window_chars:]
            max_period = min(256, len(suffix) // self.repeat_count)
            for period in range(8, max_period + 1):
                repeated_block = suffix[-period:]
                repetitions = max(
                    self.repeat_count,
                    (self.repeat_min_chars + period - 1) // period,
                )
                repeated_chars = period * repetitions
                if (
                    len(repeated_block.strip()) >= 8
                    and repeated_chars >= self.repeat_min_chars
                    and suffix.endswith(repeated_block * repetitions)
                ):
                    raise GenerationGuardError(
                        "generation_loop_detected",
                        diagnostics={
                            "observed_chars": self.total_chars,
                            "repeat_period_chars": period,
                            "repetitions": repetitions,
                            "repeated_chars": repeated_chars,
                            "sample_excerpt": self._diagnostic_excerpt(repeated_block),
                        },
                    )
            self._tail = combined[-window_chars:]
        else:
            # Retain only a bounded tail for consistent memory usage.
            self._tail = (self._tail + chunk)[-1024:]

    def finish(self) -> None:
        if time.monotonic() - self.started > self.max_seconds:
            raise GenerationGuardError("generation_timeout")
