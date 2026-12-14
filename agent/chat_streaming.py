"""Bounded batching for token events sent over the local chat stream.

The model callback remains synchronous and feeds every fragment to the
generation guard. This helper only coalesces transport writes; it never drops,
reorders, or delays a fragment behind a timer.
"""
from __future__ import annotations

import math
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



class LiveGenerationMetrics:
    """Report explicitly estimated output tokens/rate while exact usage is pending.

    Ollama and the local OpenAI-compatible llama.cpp endpoint publish authoritative
    usage in the final stream event. Intermediate chunks contain text only, so this
    tracker derives a bounded display estimate from transmitted characters and
    leaves final reconciliation to the backend's eval_count/eval_duration.
    """

    def __init__(
        self,
        *,
        chars_per_token: float = 4.0,
        min_emit_interval_seconds: float = 0.25,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if isinstance(chars_per_token, bool) or not isinstance(chars_per_token, (int, float)):
            raise ValueError("invalid_live_metrics_token_ratio")
        if not math.isfinite(float(chars_per_token)) or chars_per_token <= 0:
            raise ValueError("invalid_live_metrics_token_ratio")
        if isinstance(min_emit_interval_seconds, bool) or not isinstance(min_emit_interval_seconds, (int, float)):
            raise ValueError("invalid_live_metrics_interval")
        if not math.isfinite(float(min_emit_interval_seconds)) or min_emit_interval_seconds <= 0:
            raise ValueError("invalid_live_metrics_interval")
        if not callable(clock):
            raise ValueError("invalid_live_metrics_clock")
        self._chars_per_token = float(chars_per_token)
        self._min_emit_interval_seconds = float(min_emit_interval_seconds)
        self._clock = clock
        self._content_chars = 0
        self._streamed_text_chars = 0
        self._first_output_at: float | None = None
        self._last_emit_at: float | None = None

    @property
    def generated_characters(self) -> int:
        return self._content_chars + self._streamed_text_chars

    def observe_text(self, text: str) -> dict[str, object] | None:
        if not isinstance(text, str):
            raise ValueError("invalid_live_metrics_text")
        if not text:
            return None
        self._streamed_text_chars += len(text)
        return self._snapshot()

    def observe_content_characters(self, total_characters: int) -> dict[str, object] | None:
        if isinstance(total_characters, bool) or not isinstance(total_characters, int) or total_characters < 0:
            raise ValueError("invalid_live_metrics_character_count")
        if total_characters <= self._content_chars:
            return None
        self._content_chars = total_characters
        return self._snapshot()

    def _snapshot(self) -> dict[str, object] | None:
        total_characters = self.generated_characters
        if total_characters <= 0:
            return None

        now = float(self._clock())
        if self._first_output_at is None:
            self._first_output_at = now
        if (
            self._last_emit_at is not None
            and now - self._last_emit_at < self._min_emit_interval_seconds
        ):
            return None

        elapsed = max(0.0, now - self._first_output_at)
        estimated_tokens = max(1, int((total_characters + self._chars_per_token - 1) // self._chars_per_token))
        estimated_rate = (
            round(estimated_tokens / elapsed, 2)
            if elapsed >= 0.5 else None
        )
        self._last_emit_at = now
        return {
            "phase": "streaming",
            "estimated_eval_count": estimated_tokens,
            "estimated_output_tokens_per_second": estimated_rate,
            "generation_elapsed_ms": round(elapsed * 1000.0, 1),
            "metrics_estimated": True,
        }
