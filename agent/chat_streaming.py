"""Bounded batching for token events sent over the local chat stream.

The model callback remains synchronous and feeds every fragment to the
generation guard. This helper only coalesces transport writes; it never drops,
reorders, or delays a fragment behind a timer.
"""
from __future__ import annotations

import time
from collections.abc import Callable


class TextDeltaBatcher:
    """Coalesce adjacent text events while preserving event/channel order."""

    ALLOWED_EVENT_TYPES = frozenset({"delta", "thinking"})

    def __init__(
        self,
        emit: Callable[[str, str], None],
        *,
        max_chars: int = 768,
        max_interval_seconds: float = 0.016,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not callable(emit):
            raise ValueError("invalid_stream_emitter")
        if isinstance(max_chars, bool) or not isinstance(max_chars, int) or max_chars < 1:
            raise ValueError("invalid_stream_batch_size")
        if isinstance(max_interval_seconds, bool) or not isinstance(max_interval_seconds, (int, float)):
            raise ValueError("invalid_stream_batch_interval")
        if max_interval_seconds <= 0:
            raise ValueError("invalid_stream_batch_interval")
        if not callable(clock):
            raise ValueError("invalid_stream_clock")
        self._emit = emit
        self._max_chars = max_chars
        self._max_interval_seconds = float(max_interval_seconds)
        self._clock = clock
        self._pending_type: str | None = None
        self._pending: list[str] = []
        self._pending_chars = 0
        self._last_emit_at = self._clock()
        self.emitted_batches = 0
        self.coalesced_fragments = 0

    @property
    def pending_chars(self) -> int:
        return self._pending_chars

    def push(self, event_type: str, text: str, *, immediate: bool = False) -> None:
        if event_type not in self.ALLOWED_EVENT_TYPES:
            raise ValueError("invalid_stream_event_type")
        if not isinstance(text, str):
            raise ValueError("invalid_stream_text")
        if not text:
            return

        if self._pending_type is not None and self._pending_type != event_type:
            self.flush()

        if immediate:
            self.flush()
            self._emit(event_type, text)
            self.emitted_batches += 1
            self._last_emit_at = self._clock()
            return

        if self._pending_type is None:
            self._pending_type = event_type
        self._pending.append(text)
        self._pending_chars += len(text)
        self.coalesced_fragments += 1

        now = self._clock()
        if (
            self._pending_chars >= self._max_chars
            or now - self._last_emit_at >= self._max_interval_seconds
        ):
            self.flush()

    def flush(self) -> bool:
        if not self._pending:
            return False
        event_type = self._pending_type
        text = "".join(self._pending)
        self._pending.clear()
        self._pending_type = None
        self._pending_chars = 0
        self._emit(event_type or "delta", text)
        self.emitted_batches += 1
        self._last_emit_at = self._clock()
        return True
