"""Durable, private conversation→workspace bindings and task receipts."""
from __future__ import annotations

from contextlib import contextmanager

import json
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

_CONVERSATION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


class TaskContextManager:
    """Persist workspace affinity and completed read-only task metadata locally."""

    def __init__(self, state_root: str | Path):
        self.state_root = Path(state_root).expanduser()
        self.state_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(self.state_root, 0o700)
        except OSError:
            pass
        self.database_path = self.state_root / "task-context.sqlite3"
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS conversation_bindings (
                    conversation_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    worktree_id TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    source TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    updated_at REAL NOT NULL,
                    expires_at REAL NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS task_receipts (
                    task_id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    worktree_id TEXT NOT NULL,
                    branch TEXT NOT NULL,
                    base_commit TEXT NOT NULL,
                    status TEXT NOT NULL,
                    tool_calls INTEGER NOT NULL,
                    created_at REAL NOT NULL
                )
            """)
            db.execute(
                "CREATE INDEX IF NOT EXISTS task_receipts_conversation_idx "
                "ON task_receipts(conversation_id, created_at DESC)"
            )
        try:
            os.chmod(self.database_path, 0o600)
        except OSError:
            pass

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=5.0)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=5000")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _validate_conversation_id(conversation_id: str) -> str:
        if not isinstance(conversation_id, str) or not _CONVERSATION_ID_RE.fullmatch(conversation_id):
            raise ValueError("task_context_invalid_conversation_id")
        return conversation_id

    @staticmethod
    def _validate_text(value: str, name: str, maximum: int = 160) -> str:
        if not isinstance(value, str) or not value or len(value) > maximum:
            raise ValueError("task_context_invalid_" + name)
        if any(ord(char) < 32 for char in value):
            raise ValueError("task_context_invalid_" + name)
        return value

    def bind_conversation(
        self,
        conversation_id: str,
        project_id: str,
        worktree_id: str,
        *,
        confidence: float,
        source: str,
        evidence: dict[str, Any] | None = None,
        ttl_seconds: int = 90 * 24 * 60 * 60,
        now: float | None = None,
    ) -> dict[str, Any]:
        conversation = self._validate_conversation_id(conversation_id)
        project = self._validate_text(project_id, "project_id")
        worktree = self._validate_text(worktree_id, "worktree_id")
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
            raise ValueError("task_context_invalid_confidence")
        if type(ttl_seconds) is not int or not 60 <= ttl_seconds <= 180 * 24 * 60 * 60:
            raise ValueError("task_context_invalid_ttl")
        selected_evidence = evidence if isinstance(evidence, dict) else {}
        evidence_json = json.dumps(selected_evidence, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if len(evidence_json.encode("utf-8")) > 4096:
            raise ValueError("task_context_evidence_too_large")
        timestamp = float(time.time() if now is None else now)
        with self._connect() as db:
            db.execute("""
                INSERT INTO conversation_bindings(
                    conversation_id, project_id, worktree_id, confidence,
                    source, evidence_json, updated_at, expires_at
                ) VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(conversation_id) DO UPDATE SET
                    project_id=excluded.project_id,
                    worktree_id=excluded.worktree_id,
                    confidence=excluded.confidence,
                    source=excluded.source,
                    evidence_json=excluded.evidence_json,
                    updated_at=excluded.updated_at,
                    expires_at=excluded.expires_at
            """, (
                conversation, project, worktree, float(confidence), str(source)[:80],
                evidence_json, timestamp, timestamp + ttl_seconds,
            ))
        return self.get_binding(conversation, now=timestamp) or {}

    def get_binding(
        self, conversation_id: str, *, now: float | None = None
    ) -> dict[str, Any] | None:
        conversation = self._validate_conversation_id(conversation_id)
        timestamp = float(time.time() if now is None else now)
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM conversation_bindings WHERE conversation_id=?",
                (conversation,),
            ).fetchone()
            if row is None:
                return None
            if float(row["expires_at"]) <= timestamp:
                db.execute(
                    "DELETE FROM conversation_bindings WHERE conversation_id=?",
                    (conversation,),
                )
                return None
        try:
            evidence = json.loads(row["evidence_json"])
        except (TypeError, json.JSONDecodeError):
            evidence = {}
        return {
            "conversation_id": row["conversation_id"],
            "project_id": row["project_id"],
            "worktree_id": row["worktree_id"],
            "confidence": float(row["confidence"]),
            "source": row["source"],
            "evidence": evidence if isinstance(evidence, dict) else {},
            "updated_at": float(row["updated_at"]),
            "expires_at": float(row["expires_at"]),
        }

    def clear_binding(self, conversation_id: str) -> bool:
        conversation = self._validate_conversation_id(conversation_id)
        with self._connect() as db:
            cursor = db.execute(
                "DELETE FROM conversation_bindings WHERE conversation_id=?",
                (conversation,),
            )
            return cursor.rowcount > 0

    def forget_conversation(self, conversation_id: str) -> dict[str, int]:
        """Delete all persisted workspace affinity and task receipts for a chat."""
        conversation = self._validate_conversation_id(conversation_id)
        with self._connect() as db:
            binding = db.execute(
                "DELETE FROM conversation_bindings WHERE conversation_id=?",
                (conversation,),
            )
            receipts = db.execute(
                "DELETE FROM task_receipts WHERE conversation_id=?",
                (conversation,),
            )
            return {
                "bindings_deleted": int(binding.rowcount),
                "task_receipts_deleted": int(receipts.rowcount),
            }

    def record_task(self, conversation_id: str, task: dict[str, Any], *, tool_calls: int) -> None:
        conversation = self._validate_conversation_id(conversation_id)
        if not isinstance(task, dict):
            raise ValueError("task_context_invalid_task")
        task_id = self._validate_text(str(task.get("task_id") or ""), "task_id")
        project_id = self._validate_text(str(task.get("project_id") or ""), "project_id")
        worktree_id = self._validate_text(str(task.get("worktree_id") or ""), "worktree_id")
        branch = self._validate_text(str(task.get("branch") or ""), "branch", 240)
        base_commit = self._validate_text(str(task.get("base_commit") or ""), "base_commit", 80)
        if type(tool_calls) is not int or not 0 <= tool_calls <= 4:
            raise ValueError("task_context_invalid_tool_calls")
        with self._connect() as db:
            db.execute("""
                INSERT OR REPLACE INTO task_receipts(
                    task_id, conversation_id, project_id, worktree_id,
                    branch, base_commit, status, tool_calls, created_at
                ) VALUES(?,?,?,?,?,?,?,?,?)
            """, (
                task_id, conversation, project_id, worktree_id,
                branch, base_commit, str(task.get("status") or "unknown")[:40],
                tool_calls, time.time(),
            ))
            db.execute("""
                DELETE FROM task_receipts
                WHERE task_id NOT IN (
                    SELECT task_id FROM task_receipts
                    ORDER BY created_at DESC LIMIT 500
                )
            """)

    def latest_task(self, conversation_id: str) -> dict[str, Any] | None:
        conversation = self._validate_conversation_id(conversation_id)
        with self._connect() as db:
            row = db.execute("""
                SELECT * FROM task_receipts
                WHERE conversation_id=?
                ORDER BY created_at DESC LIMIT 1
            """, (conversation,)).fetchone()
        return dict(row) if row is not None else None
