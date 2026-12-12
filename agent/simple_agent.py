# SPDX-License-Identifier: GPL-2.0-only
"""Minimal, persistent single-agent runtime for IAlocal.

The agent is a profile plus a bounded conversation history. Model weights remain
owned by the configured inference provider (Ollama); this module never downloads
or duplicates them.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

SCHEMA_VERSION = 1
MAX_AGENTS = 32
MAX_NAME_CHARS = 64
MAX_INSTRUCTIONS_CHARS = 6_000
MAX_MESSAGE_CHARS = 16_000
MAX_HISTORY_MESSAGES = 16
AGENT_ID_RE = re.compile(r"^[a-f0-9]{32}$")
MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,199}$")
DEFAULT_INSTRUCTIONS = (
    "Você é um agente local do IAlocal. Responda em português, com clareza e "
    "objetividade. Entenda o objetivo antes de responder, explique incertezas "
    "e não afirme que executou ações que não realizou. Você não possui "
    "ferramentas externas nesta versão."
)
_WRITE_LOCK = threading.RLock()


class SimpleAgentError(ValueError):
    """Invalid agent profile, identity, or message."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _valid_text(value: Any, *, field: str, maximum: int, allow_newlines: bool = False) -> str:
    if not isinstance(value, str):
        raise SimpleAgentError("invalid_" + field)
    value = value.strip()
    if not value or len(value) > maximum:
        raise SimpleAgentError("invalid_" + field)
    if any(ord(char) < 32 and char not in ("\n", "\r", "\t") for char in value):
        raise SimpleAgentError("invalid_" + field)
    if not allow_newlines and any(char in value for char in ("\n", "\r", "\t")):
        raise SimpleAgentError("invalid_" + field)
    return value


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=".agent-", suffix=".tmp", dir=str(path.parent))
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, separators=(",", ":"))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


class SimpleAgentStore:
    """Store profiles and isolated, bounded conversation history under AI/Agents."""

    def __init__(self, ai_root: str | Path) -> None:
        self.ai_root = Path(ai_root).expanduser()
        self.registry_path = self.ai_root / "Agents" / "Registry" / "simple-agents.json"

    def _read_registry(self) -> list[dict[str, Any]]:
        if not self.registry_path.exists():
            return []
        try:
            payload = json.loads(self.registry_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise RuntimeError("agent_registry_unreadable") from exc
        if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA_VERSION:
            raise RuntimeError("agent_registry_schema_invalid")
        agents = payload.get("agents")
        if not isinstance(agents, list) or len(agents) > MAX_AGENTS:
            raise RuntimeError("agent_registry_invalid")
        return [item for item in agents if isinstance(item, dict)]

    def _write_registry(self, agents: list[dict[str, Any]]) -> None:
        _atomic_write_json(self.registry_path, {
            "schema_version": SCHEMA_VERSION,
            "updated_at": _now(),
            "agents": agents,
        })

    def list_agents(self) -> list[dict[str, Any]]:
        with _WRITE_LOCK:
            return [dict(item) for item in self._read_registry()]

    def create_agent(
        self,
        name: str,
        model: str = "auto",
        instructions: str = DEFAULT_INSTRUCTIONS,
    ) -> dict[str, Any]:
        clean_name = _valid_text(name, field="name", maximum=MAX_NAME_CHARS)
        if "/" in clean_name or "\\" in clean_name or clean_name in {".", ".."}:
            raise SimpleAgentError("invalid_name")
        clean_model = _valid_text(model, field="model", maximum=200)
        if clean_model != "auto" and not MODEL_RE.fullmatch(clean_model):
            raise SimpleAgentError("invalid_model")
        clean_instructions = _valid_text(
            instructions, field="instructions", maximum=MAX_INSTRUCTIONS_CHARS,
            allow_newlines=True,
        )
        with _WRITE_LOCK:
            agents = self._read_registry()
            if len(agents) >= MAX_AGENTS:
                raise SimpleAgentError("agent_limit_reached")
            now = _now()
            agent = {
                "id": uuid.uuid4().hex,
                "name": clean_name,
                "model": clean_model,
                "instructions": clean_instructions,
                "created_at": now,
                "updated_at": now,
            }
            agents.append(agent)
            self._write_registry(agents)
            return dict(agent)

    def ensure_default_agent(self) -> dict[str, Any]:
        with _WRITE_LOCK:
            agents = self._read_registry()
            if agents:
                return dict(agents[0])
            now = _now()
            agent = {
                "id": uuid.uuid4().hex,
                "name": "Agente inicial",
                "model": "auto",
                "instructions": DEFAULT_INSTRUCTIONS,
                "created_at": now,
                "updated_at": now,
            }
            self._write_registry([agent])
            return dict(agent)

    def get_agent(self, agent_id: str) -> dict[str, Any]:
        if not isinstance(agent_id, str) or not AGENT_ID_RE.fullmatch(agent_id):
            raise SimpleAgentError("invalid_agent_id")
        with _WRITE_LOCK:
            for agent in self._read_registry():
                if agent.get("id") == agent_id:
                    return dict(agent)
        raise FileNotFoundError("agent_not_found")

    def _history_path(self, agent_id: str) -> Path:
        if not isinstance(agent_id, str) or not AGENT_ID_RE.fullmatch(agent_id):
            raise SimpleAgentError("invalid_agent_id")
        return self.ai_root / "Agents" / agent_id / "state" / "conversation.json"

    def read_history(self, agent_id: str) -> list[dict[str, str]]:
        path = self._history_path(agent_id)
        if not path.exists():
            return []
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise RuntimeError("agent_history_unreadable") from exc
        messages = payload.get("messages") if isinstance(payload, dict) else None
        if not isinstance(messages, list):
            raise RuntimeError("agent_history_invalid")
        clean: list[dict[str, str]] = []
        for item in messages[-MAX_HISTORY_MESSAGES:]:
            if (
                isinstance(item, dict)
                and item.get("role") in {"user", "assistant"}
                and isinstance(item.get("content"), str)
            ):
                clean.append({"role": item["role"], "content": item["content"]})
        return clean

    def run(
        self,
        agent_id: str,
        message: str,
        *,
        resolve_model: Callable[[], str],
        chat: Callable[[str, list[dict[str, str]]], dict[str, Any]],
    ) -> dict[str, Any]:
        clean_message = _valid_text(
            message, field="message", maximum=MAX_MESSAGE_CHARS, allow_newlines=True
        )
        # Serialize turns so two simultaneous requests cannot overwrite memory.
        with _WRITE_LOCK:
            agent = self.get_agent(agent_id)
            model = agent.get("model") or "auto"
            if model == "auto":
                model = resolve_model()
            model = _valid_text(model, field="model", maximum=200)
            if not MODEL_RE.fullmatch(model):
                raise SimpleAgentError("invalid_model")

            history = self.read_history(agent_id)
            messages = [
                {"role": "system", "content": agent["instructions"]},
                *history,
                {"role": "user", "content": clean_message},
            ]
            result = chat(model, messages)
            answer = result.get("content") if isinstance(result, dict) else None
            if not isinstance(answer, str) or not answer.strip():
                raise RuntimeError("agent_empty_response")

            updated_history = [
                *history,
                {"role": "user", "content": clean_message},
                {"role": "assistant", "content": answer.strip()},
            ][-MAX_HISTORY_MESSAGES:]
            history_path = self._history_path(agent_id)
            _atomic_write_json(history_path, {
                "schema_version": SCHEMA_VERSION,
                "updated_at": _now(),
                "messages": updated_history,
            })
            return {
                "agent": agent,
                "model": model,
                "reply": answer.strip(),
                "history": updated_history,
                "metrics": result.get("metrics") if isinstance(result, dict) else None,
            }
