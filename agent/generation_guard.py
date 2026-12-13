"""Deterministic watchdog for Ollama generation streams."""
from __future__ import annotations

import time


class GenerationGuardError(RuntimeError):
    """Generation exceeded a safety budget or entered a high-confidence loop."""


class GenerationGuard:
    def __init__(self, *, max_seconds: float = 600.0, idle_seconds: float = 90.0,
                 max_chars: int = 2_500_000, repeat_block_chars: int = 192,
                 repeat_count: int = 4) -> None:
        self.started = time.monotonic()
        self.last_progress = self.started
        self.max_seconds = max_seconds
        self.idle_seconds = idle_seconds
        self.max_chars = max_chars
        self.repeat_block_chars = repeat_block_chars
        self.repeat_count = repeat_count
        self.total_chars = 0
        self._tail = ""

    def feed(self, chunk: str) -> None:
        now = time.monotonic()
        if now - self.started > self.max_seconds:
            raise GenerationGuardError("generation_timeout")
        if now - self.last_progress > self.idle_seconds:
            raise GenerationGuardError("generation_idle_timeout")
        if not isinstance(chunk, str):
            raise GenerationGuardError("generation_invalid_chunk")
        if not chunk:
            return
        self.last_progress = now
        self.total_chars += len(chunk)
        if self.total_chars > self.max_chars:
            raise GenerationGuardError("generation_output_limit")
        block_size = self.repeat_block_chars
        combined = self._tail + chunk
        # Catch short phrase loops as well as large repeated blocks. This check
        # uses a bounded suffix, so streaming cost does not grow with total output.
        suffix = combined[-768:]
        max_period = min(128, len(suffix) // self.repeat_count)
        for period in range(8, max_period + 1):
            repeated_block = suffix[-period:]
            if (
                len(repeated_block.strip()) >= 8
                and suffix.endswith(repeated_block * self.repeat_count)
            ):
                raise GenerationGuardError("generation_loop_detected")
        block = combined[-block_size:]
        if len(block) == block_size:
            repeated = 1
            cursor = len(combined) - block_size
            while cursor - block_size >= 0 and combined[cursor - block_size:cursor] == block:
                repeated += 1
                cursor -= block_size
            if repeated >= self.repeat_count:
                raise GenerationGuardError("generation_loop_detected")
        self._tail = combined[-(block_size * self.repeat_count):]

    def finish(self) -> None:
        if time.monotonic() - self.started > self.max_seconds:
            raise GenerationGuardError("generation_timeout")
