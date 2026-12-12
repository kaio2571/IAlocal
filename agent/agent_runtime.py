#!/usr/bin/env python3
"""Persistent local agent profiles, isolated memory and a durable task queue.

The first runtime intentionally serializes model inference through one worker.
Profiles and queued tasks have no configured count ceiling; storage and the
local executor's real capacity remain the natural constraints.
"""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import queue
import re
import stat
import threading
import time
import uuid
from typing import Any, Callable

import adaptive_token_manager
import chat_context_budget

AGENT_ID_RE = re.compile(r"^[0-9a-f]{32}$")
MODEL_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}$")
PROFILE_FIELDS = frozenset({
    "name", "purpose", "instructions", "model", "context_tokens",
    "output_tokens", "temperature", "enabled",
})
MAX_PROFILE_BYTES = 64 * 1024
MAX_RUN_BYTES = 2 * 1024 * 1024
MAX_TASK_CHARS = 20_000
MAX_MEMORY_MESSAGE_CHARS = 8_000
MAX_MEMORY_READ_BYTES = 512 * 1024
MEMORY_TURNS_TO_LOAD = 4


class AgentRuntimeError(Exception):
    """Expected agent-runtime error carrying a stable API code and HTTP status."""

    def __init__(self, code: str, status: int = 400):
        super().__init__(code)
        self.code = code
        self.status = status


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ensure_directory(path: Path) -> None:
    # Walk every component with lstat: a symlink in an ancestor such as
    # AI/Agents must not redirect profile or memory writes elsewhere.
    path = Path(os.path.abspath(path))
    parts = path.parts
    cursor = Path(parts[0])
    for part in parts[1:]:
        cursor = cursor / part
        try:
            info = cursor.lstat()
        except FileNotFoundError:
            try:
                cursor.mkdir(mode=0o700)
                info = cursor.lstat()
            except OSError:
                raise AgentRuntimeError("agent_storage_unavailable", 503) from None
        except OSError:
            raise AgentRuntimeError("agent_storage_unavailable", 503) from None
        if stat.S_ISLNK(info.st_mode):
            raise AgentRuntimeError("agent_storage_symlink_rejected", 503)
        if not stat.S_ISDIR(info.st_mode):
            raise AgentRuntimeError("agent_storage_path_invalid", 503)
    try:
        os.chmod(path, 0o700)
    except OSError:
        raise AgentRuntimeError("agent_storage_permissions_failed", 503) from None


def _read_json(path: Path, max_bytes: int) -> dict[str, Any]:
    _ensure_directory(path.parent)
    try:
        info = path.lstat()
    except FileNotFoundError:
        raise
    except OSError:
        raise AgentRuntimeError("agent_state_read_failed", 503) from None
    if not stat.S_ISREG(info.st_mode) or info.st_size > max_bytes:
        raise AgentRuntimeError("agent_state_file_invalid", 503)
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise AgentRuntimeError("agent_state_file_corrupt", 503) from None
    if not isinstance(value, dict):
        raise AgentRuntimeError("agent_state_file_corrupt", 503)
    return value


def _write_json(path: Path, document: dict[str, Any]) -> None:
    _ensure_directory(path.parent)
    if path.is_symlink():
        raise AgentRuntimeError("agent_state_symlink_rejected", 503)
    try:
        encoded = (json.dumps(
            document, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False,
        ) + "\n").encode("utf-8")
    except (TypeError, ValueError):
        raise AgentRuntimeError("agent_state_serialization_failed", 500) from None
    if len(encoded) > MAX_RUN_BYTES:
        raise AgentRuntimeError("agent_state_too_large", 413)
    temporary = path.parent / (".agent-state-" + uuid.uuid4().hex + ".tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(temporary, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600)
        try:
            directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError:
            pass
    except OSError:
        raise AgentRuntimeError("agent_state_write_failed", 503) from None
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


class AgentRuntimeManager:
    """Manage persistent agent profiles and serial, restart-recoverable Ollama jobs."""

    def __init__(
        self,
        ai_root: str | Path,
        chat: Callable[..., dict[str, Any]],
        model_catalog: Callable[[], tuple[list[dict[str, Any]], bool]],
        context_window: Callable[[str], int] | None = None,
    ) -> None:
        self.ai_root = Path(ai_root).expanduser().resolve()
        self.agents_root = self.ai_root / "Agents"
        self.registry_dir = self.agents_root / "Registry"
        self.memory_dir = self.agents_root / "Memory"
        self.runtime_dir = self.agents_root / "Runtime"
        self.runs_dir = self.runtime_dir / "runs"
        self.chat = chat
        self.model_catalog = model_catalog
        self.context_window = context_window
        self._lock = threading.RLock()
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._closed = threading.Event()
        self._active_run_id = ""
        for directory in (
            self.agents_root, self.registry_dir, self.memory_dir,
            self.runtime_dir, self.runs_dir,
        ):
            _ensure_directory(directory)
        self._recover_runs()
        self._worker = threading.Thread(
            target=self._worker_loop, name="ialocal-agent-task-worker", daemon=True,
        )
        self._worker.start()

    @staticmethod
    def _validate_agent_id(agent_id: Any) -> str:
        if not isinstance(agent_id, str) or not AGENT_ID_RE.fullmatch(agent_id):
            raise AgentRuntimeError("invalid_agent_id", 400)
        return agent_id

    def _profile_path(self, agent_id: str) -> Path:
        return self.registry_dir / (self._validate_agent_id(agent_id) + ".json")

    def _memory_path(self, agent_id: str) -> Path:
        return self.memory_dir / (self._validate_agent_id(agent_id) + ".jsonl")

    def _run_path(self, run_id: str) -> Path:
        if not isinstance(run_id, str) or not AGENT_ID_RE.fullmatch(run_id):
            raise AgentRuntimeError("invalid_agent_run_id", 400)
        return self.runs_dir / (run_id + ".json")

    def _load_profile(self, agent_id: str) -> dict[str, Any]:
        try:
            return _read_json(self._profile_path(agent_id), MAX_PROFILE_BYTES)
        except FileNotFoundError:
            raise AgentRuntimeError("agent_not_found", 404) from None

    def _load_run(self, run_id: str) -> dict[str, Any]:
        try:
            return _read_json(self._run_path(run_id), MAX_RUN_BYTES)
        except FileNotFoundError:
            raise AgentRuntimeError("agent_run_not_found", 404) from None

    def _validate_model(self, value: Any) -> str:
        if not isinstance(value, str) or not MODEL_NAME_RE.fullmatch(value):
            raise AgentRuntimeError("invalid_agent_model", 400)
        try:
            models, online = self.model_catalog()
        except Exception:
            raise AgentRuntimeError("ollama_unavailable", 503) from None
        if not online:
            raise AgentRuntimeError("ollama_unavailable", 503)
        if not any(isinstance(item, dict) and item.get("name") == value for item in models):
            raise AgentRuntimeError("agent_model_not_available", 409)
        return value

    @staticmethod
    def _normalize_profile(payload: Any, previous: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(payload, dict) or not payload:
            raise AgentRuntimeError("agent_profile_required", 400)
        unknown = set(payload) - PROFILE_FIELDS
        if unknown:
            raise AgentRuntimeError("unknown_agent_profile_field", 400)
        values = dict(previous or {})
        values.update(payload)

        name = values.get("name")
        purpose = values.get("purpose", "Assistente geral")
        instructions = values.get("instructions")
        model = values.get("model")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise AgentRuntimeError("invalid_agent_name", 400)
        if not isinstance(purpose, str) or not 1 <= len(purpose.strip()) <= 120:
            raise AgentRuntimeError("invalid_agent_purpose", 400)
        if not isinstance(instructions, str) or not 1 <= len(instructions.strip()) <= 12_000:
            raise AgentRuntimeError("invalid_agent_instructions", 400)
        if not isinstance(model, str) or not MODEL_NAME_RE.fullmatch(model):
            raise AgentRuntimeError("invalid_agent_model", 400)

        context_tokens = values.get("context_tokens", 4096)
        output_tokens = values.get("output_tokens", 1024)
        temperature = values.get("temperature", 0.2)
        enabled = values.get("enabled", True)
        if (
            type(context_tokens) is not int
            or not 2048 <= context_tokens <= chat_context_budget.MAX_CONTEXT_TOKENS
        ):
            raise AgentRuntimeError("invalid_agent_context_tokens", 400)
        if (
            type(output_tokens) is not int
            or not adaptive_token_manager.MIN_OUTPUT_TOKENS <= output_tokens <= chat_context_budget.MAX_OUTPUT_TOKENS
            or output_tokens >= context_tokens
        ):
            raise AgentRuntimeError("invalid_agent_output_tokens", 400)
        if isinstance(temperature, bool) or not isinstance(temperature, (int, float)):
            raise AgentRuntimeError("invalid_agent_temperature", 400)
        if not math.isfinite(float(temperature)) or not 0 <= float(temperature) <= 2:
            raise AgentRuntimeError("invalid_agent_temperature", 400)
        if type(enabled) is not bool:
            raise AgentRuntimeError("invalid_agent_enabled", 400)
        return {
            "name": name.strip(),
            "purpose": purpose.strip(),
            "instructions": instructions.strip(),
            "model": model,
            "context_tokens": context_tokens,
            "output_tokens": output_tokens,
            "temperature": float(temperature),
            "enabled": enabled,
        }

    def list_agents(self) -> list[dict[str, Any]]:
        agents: list[dict[str, Any]] = []
        for path in self.registry_dir.glob("*.json"):
            if path.is_symlink() or not AGENT_ID_RE.fullmatch(path.stem):
                continue
            try:
                profile = _read_json(path, MAX_PROFILE_BYTES)
            except (AgentRuntimeError, OSError):
                continue
            if profile.get("id") != path.stem:
                continue
            agents.append(profile)
        return sorted(agents, key=lambda item: (str(item.get("name") or "").casefold(), str(item.get("id") or "")))

    def create_agent(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise AgentRuntimeError("agent_profile_required", 400)
        profile_fields = {key: value for key, value in payload.items() if key in PROFILE_FIELDS}
        profile = self._normalize_profile(profile_fields)
        profile["model"] = self._validate_model(profile["model"])
        agent_id = uuid.uuid4().hex
        now = _now()
        document = {
            "id": agent_id, **profile,
            "created_at": now, "updated_at": now, "runtime_version": 1,
        }
        with self._lock:
            _write_json(self._profile_path(agent_id), document)
        return document

    def _has_pending_runs(self, agent_id: str) -> bool:
        for path in self.runs_dir.glob("*.json"):
            if path.is_symlink() or not AGENT_ID_RE.fullmatch(path.stem):
                continue
            try:
                run = _read_json(path, MAX_RUN_BYTES)
            except (AgentRuntimeError, OSError):
                continue
            if run.get("agent_id") == agent_id and run.get("status") in {"queued", "running"}:
                return True
        return False

    def update_agent(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise AgentRuntimeError("agent_profile_required", 400)
        agent_id = self._validate_agent_id(payload.get("agent_id"))
        patch = {key: value for key, value in payload.items() if key in PROFILE_FIELDS}
        if not patch:
            raise AgentRuntimeError("agent_profile_patch_required", 400)
        with self._lock:
            previous = self._load_profile(agent_id)
            if self._has_pending_runs(agent_id):
                # Profile snapshots make queued work safe; disabling is still allowed,
                # but changing identity/model while work waits is confusing.
                if "model" in patch:
                    raise AgentRuntimeError("agent_has_pending_tasks", 409)
            profile = self._normalize_profile(patch, previous)
            if "model" in patch:
                profile["model"] = self._validate_model(profile["model"])
            document = {
                "id": agent_id, **profile,
                "created_at": previous.get("created_at") or _now(),
                "updated_at": _now(), "runtime_version": 1,
            }
            _write_json(self._profile_path(agent_id), document)
        return document

    def delete_agent(self, agent_id: Any) -> dict[str, Any]:
        agent_id = self._validate_agent_id(agent_id)
        with self._lock:
            profile = self._load_profile(agent_id)
            if self._has_pending_runs(agent_id):
                raise AgentRuntimeError("agent_has_pending_tasks", 409)
            for path in (self._profile_path(agent_id), self._memory_path(agent_id)):
                if path.is_symlink():
                    raise AgentRuntimeError("agent_state_symlink_rejected", 503)
                try:
                    path.unlink()
                except FileNotFoundError:
                    pass
                except OSError:
                    raise AgentRuntimeError("agent_delete_failed", 503) from None
        return {"deleted": True, "agent_id": agent_id, "name": profile.get("name", "")}

    def submit_task(self, agent_id: Any, task: Any) -> dict[str, Any]:
        agent_id = self._validate_agent_id(agent_id)
        if not isinstance(task, str) or not task.strip() or len(task) > MAX_TASK_CHARS:
            raise AgentRuntimeError("invalid_agent_task", 400)
        encoded_size = len(task.encode("utf-8"))
        if encoded_size > 64 * 1024:
            raise AgentRuntimeError("agent_task_too_large", 413)
        with self._lock:
            profile = self._load_profile(agent_id)
            if profile.get("enabled") is not True:
                raise AgentRuntimeError("agent_disabled", 409)
            self._validate_model(profile.get("model"))
            run_id = uuid.uuid4().hex
            run = {
                "id": run_id,
                "agent_id": agent_id,
                "agent_name": profile["name"],
                "model": profile["model"],
                "input": task.strip(),
                "output": "",
                "status": "queued",
                "error": "",
                "created_at": _now(),
                "started_at": None,
                "finished_at": None,
                "metrics": {},
                "profile_snapshot": {
                    key: profile[key] for key in (
                        "name", "purpose", "instructions", "model",
                        "context_tokens", "output_tokens", "temperature",
                    )
                },
            }
            _write_json(self._run_path(run_id), run)
            self._queue.put(run_id)
        return self._public_run(run)

    @staticmethod
    def _public_run(run: dict[str, Any], include_output: bool = True) -> dict[str, Any]:
        public = {key: value for key, value in run.items() if key != "profile_snapshot"}
        if not include_output:
            task = str(public.pop("input", "") or "")
            public["input_preview"] = task[:500]
            output = str(public.get("output") or "")
            public["output_preview"] = output[:1800]
            public.pop("output", None)
        return public

    def get_run(self, run_id: Any) -> dict[str, Any]:
        return self._public_run(self._load_run(run_id))

    def list_runs(self, agent_id: Any = None, limit: int = 20) -> list[dict[str, Any]]:
        if agent_id not in (None, ""):
            agent_id = self._validate_agent_id(agent_id)
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise AgentRuntimeError("invalid_agent_run_limit", 400)
        runs: list[dict[str, Any]] = []
        for path in self.runs_dir.glob("*.json"):
            if path.is_symlink() or not AGENT_ID_RE.fullmatch(path.stem):
                continue
            try:
                run = _read_json(path, MAX_RUN_BYTES)
            except (AgentRuntimeError, OSError):
                continue
            if run.get("id") != path.stem:
                continue
            if agent_id and run.get("agent_id") != agent_id:
                continue
            runs.append(run)
        runs.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return [self._public_run(run, include_output=False) for run in runs[:limit]]

    def runtime_status(self) -> dict[str, Any]:
        return {
            "scheduler": "single-local-inference-worker",
            "concurrency": 1,
            "pending_tasks": self._queue.qsize(),
            "active_run_id": self._active_run_id or None,
            "agent_count": len(self.list_agents()),
            "agent_count_limit": None,
            "queue_limit": None,
        }

    def _read_memory(self, agent_id: str) -> list[dict[str, str]]:
        path = self._memory_path(agent_id)
        _ensure_directory(path.parent)
        if path.is_symlink():
            raise AgentRuntimeError("agent_memory_symlink_rejected", 503)
        if not path.exists():
            return []
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode):
                raise AgentRuntimeError("agent_memory_file_invalid", 503)
            recent: deque[dict[str, str]] = deque(maxlen=MEMORY_TURNS_TO_LOAD * 2)
            # Read only the tail. The complete history remains durable, while
            # the context admission cost stays bounded as the agent learns.
            with path.open("rb") as stream:
                if info.st_size > MAX_MEMORY_READ_BYTES:
                    stream.seek(info.st_size - MAX_MEMORY_READ_BYTES)
                    stream.readline()  # Drop a possibly truncated first record.
                for raw_line in stream:
                    try:
                        entry = json.loads(raw_line.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        continue
                    if (
                        isinstance(entry, dict)
                        and entry.get("role") in {"user", "assistant"}
                        and isinstance(entry.get("content"), str)
                    ):
                        recent.append({
                            "role": entry["role"],
                            "content": entry["content"][:MAX_MEMORY_MESSAGE_CHARS],
                        })
            return list(recent)
        except AgentRuntimeError:
            raise
        except (OSError, UnicodeError):
            raise AgentRuntimeError("agent_memory_read_failed", 503) from None

    def _effective_generation_budgets(self, profile: dict[str, Any]) -> tuple[int, int]:
        requested_context = int(profile["context_tokens"])
        requested_output = int(profile["output_tokens"])
        selected_context = requested_context
        if self.context_window is not None:
            try:
                model_context = self.context_window(str(profile["model"]))
            except Exception:
                model_context = 4096
            if type(model_context) is not int or model_context < adaptive_token_manager.MIN_CONTEXT_TOKENS:
                model_context = 4096
            selected_context = min(
                requested_context,
                model_context,
                chat_context_budget.MAX_CONTEXT_TOKENS,
            )
        selected_output = min(
            requested_output,
            chat_context_budget.MAX_OUTPUT_TOKENS,
            selected_context // 2,
        )
        return selected_context, selected_output

    def _build_messages(
        self, profile: dict[str, Any], task: str, agent_id: str,
    ) -> tuple[list[dict[str, str]], int, int]:
        system_prompt = (
            "Você é o agente local identificado pelo perfil abaixo.\n"
            "Função: " + str(profile.get("purpose") or "") + "\n"
            "Nome: " + str(profile.get("name") or "") + "\n\n"
            "Instruções permanentes do perfil:\n" + str(profile.get("instructions") or "") + "\n\n"
            "Limites operacionais: nesta primeira versão você só pode responder por texto. "
            "Não afirme ter executado ferramentas, comandos, alterações de arquivos ou ações externas. "
            "Quando a tarefa exigir uma capacidade que não foi conectada, explique isso claramente."
        )
        memory = self._read_memory(agent_id)
        context_tokens, output_tokens = self._effective_generation_budgets(profile)
        user_message = {"role": "user", "content": task}
        while True:
            messages = [
                {"role": "system", "content": system_prompt},
                *memory,
                user_message,
            ]
            try:
                # Use the exact shared Chat admission contract, not a character
                # guess. Drop oldest memory turns until the current task fits.
                chat_context_budget.plan_chat_context(
                    messages,
                    context_tokens=context_tokens,
                    output_tokens=output_tokens,
                )
                return messages, context_tokens, output_tokens
            except chat_context_budget.ChatContextBudgetError:
                if not memory:
                    raise AgentRuntimeError("agent_task_exceeds_context_budget", 413) from None
                memory = memory[2:] if len(memory) >= 2 else memory[1:]

    def _append_memory(self, agent_id: str, run_id: str, task: str, answer: str) -> None:
        path = self._memory_path(agent_id)
        _ensure_directory(path.parent)
        if path.is_symlink():
            raise AgentRuntimeError("agent_memory_symlink_rejected", 503)
        # Claimed runs are never replayed automatically after an interruption,
        # so the worker appends each run's memory once without rescanning history.
        entries = (
            {"run_id": run_id, "role": "user", "content": task[:MAX_MEMORY_MESSAGE_CHARS], "created_at": _now()},
            {"run_id": run_id, "role": "assistant", "content": answer[:MAX_MEMORY_MESSAGE_CHARS], "created_at": _now()},
        )
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        try:
            descriptor = os.open(path, flags, 0o600)
            try:
                os.fchmod(descriptor, 0o600)
                for entry in entries:
                    data = (json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
                    offset = 0
                    while offset < len(data):
                        offset += os.write(descriptor, data[offset:])
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        except OSError:
            raise AgentRuntimeError("agent_memory_write_failed", 503) from None

    def _recover_runs(self) -> None:
        queued: list[tuple[str, str]] = []
        for path in self.runs_dir.glob("*.json"):
            if path.is_symlink() or not AGENT_ID_RE.fullmatch(path.stem):
                continue
            try:
                run = _read_json(path, MAX_RUN_BYTES)
            except (AgentRuntimeError, OSError):
                continue
            status = run.get("status")
            if status == "queued":
                queued.append((str(run.get("created_at") or ""), path.stem))
            elif status == "running":
                run.update({
                    "status": "failed",
                    "error": "agent_runtime_restarted",
                    "finished_at": _now(),
                })
                _write_json(path, run)
        # Rebuild the in-memory queue in durable creation order.
        for _, run_id in sorted(queued):
            self._queue.put(run_id)

    def _worker_loop(self) -> None:
        while not self._closed.is_set():
            run_id = self._queue.get()
            try:
                if run_id is None or self._closed.is_set():
                    # Leave any unclaimed durable task in "queued" state so
                    # the next Agent process can recover it from disk.
                    return
                self._execute_run(run_id)
            finally:
                self._queue.task_done()

    def _execute_run(self, run_id: str) -> None:
        try:
            # Claim a queued run under the same lock used by profile deletion.
            # This closes the race where a queued task starts as its profile is
            # being deleted, which could otherwise recreate orphaned memory.
            with self._lock:
                run = self._load_run(run_id)
                if run.get("status") != "queued":
                    return
                profile = run.get("profile_snapshot")
                if not isinstance(profile, dict):
                    raise AgentRuntimeError("agent_run_profile_missing", 500)
                self._active_run_id = run_id
                run.update({"status": "running", "started_at": _now(), "error": ""})
                _write_json(self._run_path(run_id), run)

            agent_id = str(run.get("agent_id") or "")
            task = str(run.get("input") or "")
            messages, effective_context, effective_output = self._build_messages(profile, task, agent_id)
            run["runtime_parameters"] = {
                "context_tokens": effective_context,
                "output_tokens": effective_output,
            }
            _write_json(self._run_path(run_id), run)
            result = self.chat(
                str(profile["model"]),
                messages,
                options={
                    "num_ctx": effective_context,
                    "num_predict": effective_output,
                    "temperature": float(profile["temperature"]),
                },
                timeout=900.0,
            )
            output = result.get("content") if isinstance(result, dict) else None
            if not isinstance(output, str) or not output.strip():
                raise AgentRuntimeError("agent_empty_response", 502)
            self._append_memory(agent_id, run_id, task, output)
            run.update({
                "status": "completed",
                "output": output,
                "error": "",
                "finished_at": _now(),
                "metrics": result.get("metrics") if isinstance(result.get("metrics"), dict) else {},
            })
            _write_json(self._run_path(run_id), run)
        except FileNotFoundError:
            self._fail_run(run_id, "agent_model_not_available")
        except ConnectionError:
            self._fail_run(run_id, "ollama_unavailable")
        except AgentRuntimeError as exc:
            self._fail_run(run_id, exc.code)
        except chat_context_budget.ChatContextBudgetError:
            self._fail_run(run_id, "agent_task_exceeds_context_budget")
        except (TimeoutError, OSError):
            self._fail_run(run_id, "agent_execution_timeout_or_io_error")
        except Exception:
            self._fail_run(run_id, "agent_execution_failed")
        finally:
            self._active_run_id = ""

    def _fail_run(self, run_id: str, error: str) -> None:
        try:
            run = self._load_run(run_id)
            run.update({
                "status": "failed",
                "error": str(error)[:240],
                "finished_at": _now(),
            })
            _write_json(self._run_path(run_id), run)
        except Exception:
            return

    def shutdown(self, timeout: float = 2.0) -> None:
        if self._closed.is_set():
            return
        self._closed.set()
        self._queue.put(None)
        worker = getattr(self, "_worker", None)
        if worker is not None and worker.is_alive():
            worker.join(timeout=max(0.0, float(timeout)))
