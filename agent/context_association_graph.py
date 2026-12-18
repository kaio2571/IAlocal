"""Local weighted associations between conversations and CodeHub workspaces.

This is a lightweight, reversible memory layer. It stores terms and association
strengths, never conversation transcripts or repository file contents.
"""
from __future__ import annotations

from contextlib import contextmanager

import math
import os
import re
import sqlite3
import time
import unicodedata
from pathlib import Path
from typing import Iterable

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_./-]{1,}", re.IGNORECASE)
_STOP_WORDS = {
    "para", "por", "com", "uma", "umas", "uns", "dos", "das", "que", "como",
    "isso", "essa", "esse", "esta", "este", "mais", "menos", "sobre", "entre",
    "from", "with", "that", "this", "what", "when", "where", "which", "there",
    "their", "have", "will", "would", "could", "should", "into", "your", "about",
}
_MAX_TERMS = 128
_MAX_WEIGHT = 8.0
_HALF_LIFE_SECONDS = 30 * 24 * 60 * 60


def normalize_terms(value: str | Iterable[str]) -> list[str]:
    """Normalize Portuguese/English text while retaining useful code identifiers."""
    if isinstance(value, str):
        source = value
    else:
        source = " ".join(str(item) for item in value if isinstance(item, str))
    normalized = unicodedata.normalize("NFKD", source)
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    found: list[str] = []
    seen: set[str] = set()
    for raw in _TOKEN_RE.findall(normalized.lower()):
        token = raw.strip("._/-")
        candidates = [token]
        candidates.extend(part for part in re.split(r"[_./-]+", token) if len(part) >= 3)
        for term in candidates:
            if len(term) < 3 or term in _STOP_WORDS or term in seen:
                continue
            seen.add(term)
            found.append(term)
            if len(found) >= _MAX_TERMS:
                return found
    return found


class ContextAssociationGraph:
    """SQLite-backed adaptive association graph with bounded exponential decay."""

    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path).expanduser()
        self.database_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(self.database_path.parent, 0o700)
        except OSError:
            pass
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS associations (
                    scope TEXT NOT NULL,
                    scope_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    worktree_id TEXT NOT NULL,
                    term TEXT NOT NULL,
                    weight REAL NOT NULL,
                    observations INTEGER NOT NULL,
                    last_seen REAL NOT NULL,
                    PRIMARY KEY(scope, scope_id, project_id, worktree_id, term)
                )
            """)
            db.execute(
                "CREATE INDEX IF NOT EXISTS associations_project_idx "
                "ON associations(project_id, worktree_id)"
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
    def _validate_id(value: str, name: str) -> str:
        if not isinstance(value, str) or not value or len(value) > 160:
            raise ValueError("context_graph_invalid_" + name)
        if any(ord(char) < 32 for char in value):
            raise ValueError("context_graph_invalid_" + name)
        return value

    def reinforce(
        self,
        conversation_id: str,
        project_id: str,
        worktree_id: str,
        terms: str | Iterable[str],
        *,
        weight: float = 1.0,
        now: float | None = None,
    ) -> int:
        """Strengthen observed conversation→workspace and global term→workspace edges."""
        conversation = self._validate_id(conversation_id, "conversation_id")
        project = self._validate_id(project_id, "project_id")
        worktree = self._validate_id(worktree_id, "worktree_id")
        if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not 0 < weight <= 4:
            raise ValueError("context_graph_invalid_weight")
        selected = normalize_terms(terms)
        if not selected:
            return 0
        timestamp = float(time.time() if now is None else now)
        records = []
        for scope, scope_id, factor in (
            ("conversation", conversation, 1.0),
            ("global", "*", 0.55),
        ):
            for term in selected:
                records.append((scope, scope_id, project, worktree, term, float(weight) * factor, timestamp))
        with self._connect() as db:
            db.executemany("""
                INSERT INTO associations(
                    scope, scope_id, project_id, worktree_id, term,
                    weight, observations, last_seen
                ) VALUES(?,?,?,?,?,?,1,?)
                ON CONFLICT(scope, scope_id, project_id, worktree_id, term)
                DO UPDATE SET
                    weight=MIN(?, associations.weight + excluded.weight),
                    observations=associations.observations + 1,
                    last_seen=excluded.last_seen
            """, [(*record, _MAX_WEIGHT) for record in records])
        return len(selected)

    def score(
        self,
        conversation_id: str | None,
        project_id: str,
        worktree_id: str,
        terms: str | Iterable[str],
        *,
        now: float | None = None,
    ) -> float:
        """Return a normalized association score in [0,1], with recency decay."""
        project = self._validate_id(project_id, "project_id")
        worktree = self._validate_id(worktree_id, "worktree_id")
        selected = set(normalize_terms(terms))
        if not selected:
            return 0.0
        scopes = [("global", "*", 0.55)]
        if conversation_id:
            scopes.insert(0, ("conversation", self._validate_id(conversation_id, "conversation_id"), 1.0))
        timestamp = float(time.time() if now is None else now)
        total = 0.0
        with self._connect() as db:
            for scope, scope_id, factor in scopes:
                rows = db.execute("""
                    SELECT term, weight, last_seen
                    FROM associations
                    WHERE scope=? AND scope_id=? AND project_id=? AND worktree_id=?
                """, (scope, scope_id, project, worktree)).fetchall()
                for row in rows:
                    if row["term"] not in selected:
                        continue
                    age = max(0.0, timestamp - float(row["last_seen"]))
                    decay = math.pow(0.5, age / _HALF_LIFE_SECONDS)
                    total += min(_MAX_WEIGHT, float(row["weight"])) * factor * decay
        return max(0.0, min(1.0, 1.0 - math.exp(-total / 4.0)))

    def forget_conversation(self, conversation_id: str) -> int:
        """Remove conversation-scoped associations without erasing global learning."""
        conversation = self._validate_id(conversation_id, "conversation_id")
        with self._connect() as db:
            cursor = db.execute(
                "DELETE FROM associations WHERE scope='conversation' AND scope_id=?",
                (conversation,),
            )
            return int(cursor.rowcount)
