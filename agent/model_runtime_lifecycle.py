"""Serialize model generations against explicit runtime switches.

A switch never kills an in-flight inference. It closes admission, waits for all
active local generations to leave their adapters, then allows the caller to
release the old runtime before reopening admission.
"""
from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from functools import wraps
from typing import Any, Callable, Iterator

_CONDITION = threading.Condition(threading.RLock())
_ACTIVE_GENERATIONS = 0
_SWITCHING = False
_LOCAL = threading.local()


@contextmanager
def generation_lease(timeout: float = 120.0) -> Iterator[None]:
    """Hold a shared lease while a backend uses model memory."""
    global _ACTIVE_GENERATIONS
    depth = int(getattr(_LOCAL, "generation_depth", 0) or 0)
    if depth:
        _LOCAL.generation_depth = depth + 1
        try:
            yield
        finally:
            _LOCAL.generation_depth -= 1
        return

    deadline = time.monotonic() + max(0.0, float(timeout))
    with _CONDITION:
        while _SWITCHING:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError("chat_model_switch_in_progress")
            _CONDITION.wait(remaining)
        _ACTIVE_GENERATIONS += 1
        _LOCAL.generation_depth = 1
    try:
        yield
    finally:
        with _CONDITION:
            _LOCAL.generation_depth = 0
            _ACTIVE_GENERATIONS = max(0, _ACTIVE_GENERATIONS - 1)
            _CONDITION.notify_all()


@contextmanager
def model_switch(timeout: float = 90.0) -> Iterator[None]:
    """Exclude new generations and wait for existing generations to finish."""
    global _SWITCHING
    deadline = time.monotonic() + max(0.0, float(timeout))
    with _CONDITION:
        if _SWITCHING:
            raise RuntimeError("chat_model_switch_in_progress")
        _SWITCHING = True
        while _ACTIVE_GENERATIONS:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                _SWITCHING = False
                _CONDITION.notify_all()
                raise RuntimeError("chat_runtime_generation_busy")
            _CONDITION.wait(remaining)
    try:
        yield
    finally:
        with _CONDITION:
            _SWITCHING = False
            _CONDITION.notify_all()


def generation_leased(function: Callable[..., Any]) -> Callable[..., Any]:
    """Decorate a backend entry point with a shared generation lease."""
    @wraps(function)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        with generation_lease():
            return function(*args, **kwargs)
    return wrapped


def state_snapshot() -> dict[str, Any]:
    """Expose a read-only state snapshot for diagnostics and tests."""
    with _CONDITION:
        return {
            "active_generations": _ACTIVE_GENERATIONS,
            "switching": _SWITCHING,
        }


@contextmanager
def exclusive_runtime_lease(timeout: float = 5.0) -> Iterator[None]:
    """Run a memory-intensive auxiliary model operation without concurrent chat generations.

    This reuses the existing admission barrier; it does not create a second
    lifecycle authority or terminate any active runtime.
    """
    with model_switch(timeout=timeout):
        yield
