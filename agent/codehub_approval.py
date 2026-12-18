#!/usr/bin/env python3
"""Local approval authority for CodeHub Execution Grants.

The authority records explicit decisions from an origin-bound local CodeHub
session. It signs append-only approval events with a private host key and
exposes verification only to trusted server-side code. The browser never
receives an approval reference usable by the Broker.
"""
from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import stat
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA_VERSION = 1
MAX_APPROVAL_TTL_SECONDS = 900
MAX_PENDING_APPROVALS = 100
_APPROVAL_ID_RE = re.compile(r"^[a-f0-9]{32}$")
_PRINCIPAL_RE = re.compile(r"^[A-Za-z0-9:._-]{1,128}$")
_TASK_ID_RE = re.compile(r"^[a-f0-9]{32}$")
_SNAPSHOT_RE = re.compile(r"^[a-f0-9]{7,128}$")
_TOOL_ID_RE = re.compile(r"^[a-z][a-z0-9_.-]{1,127}$")
_DB_LOCK = threading.RLock()


class CodehubApprovalError(RuntimeError):
    """Stable, sanitized failure from the CodeHub approval authority."""

    def __init__(self, code: str, status: int = 400):
        super().__init__(code)
        self.code = code
        self.status = status


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or len(value) > 64:
        raise ValueError("invalid_timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("naive_timestamp")
    return parsed.astimezone(timezone.utc)


def _canonical(value: dict[str, Any]) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _validate_scope(scope: Any) -> dict[str, Any]:
    if not isinstance(scope, dict) or set(scope) != {
        "task_id", "project_id", "worktree_id", "snapshot_id", "tool_ids"
    }:
        raise CodehubApprovalError("approval_scope_invalid")
    for field in ("task_id", "project_id", "worktree_id"):
        value = scope.get(field)
        if not isinstance(value, str) or not _TASK_ID_RE.fullmatch(value):
            raise CodehubApprovalError("approval_scope_invalid")
    snapshot = scope.get("snapshot_id")
    if not isinstance(snapshot, str) or not _SNAPSHOT_RE.fullmatch(snapshot):
        raise CodehubApprovalError("approval_scope_invalid")
    tool_ids = scope.get("tool_ids")
    if (
        not isinstance(tool_ids, list)
        or not tool_ids
        or len(tool_ids) > 32
        or any(not isinstance(item, str) or not _TOOL_ID_RE.fullmatch(item) for item in tool_ids)
        or len(set(tool_ids)) != len(tool_ids)
    ):
        raise CodehubApprovalError("approval_tool_scope_invalid")
    return {
        "task_id": scope["task_id"],
        "project_id": scope["project_id"],
        "worktree_id": scope["worktree_id"],
        "snapshot_id": snapshot,
        "tool_ids": sorted(tool_ids),
    }


class CodehubApprovalAuthority:
    """Append-only, signed and single-decision local approval authority."""

    def __init__(self, state_root: str | Path):
        self.state_root = Path(state_root)
        self.database_path = self.state_root / "approval-authority.sqlite3"
        self.key_path = self.state_root / "approval-authority.key"
        self._lock = threading.RLock()
        self._prepare_storage()
        self._key = self._load_or_create_key()
        self._initialize_database()

    def _prepare_storage(self) -> None:
        if self.state_root.is_symlink():
            raise CodehubApprovalError("approval_storage_symlink_rejected", 500)
        try:
            self.state_root.mkdir(parents=True, exist_ok=True, mode=0o700)
            info = self.state_root.stat(follow_symlinks=False)
        except OSError:
            raise CodehubApprovalError("approval_storage_unavailable", 500) from None
        if (
            not stat.S_ISDIR(info.st_mode)
            or (hasattr(os, "getuid") and info.st_uid != os.getuid())
        ):
            raise CodehubApprovalError("approval_storage_invalid", 500)
        try:
            os.chmod(self.state_root, 0o700, follow_symlinks=False)
            info = self.state_root.stat(follow_symlinks=False)
        except OSError:
            raise CodehubApprovalError("approval_storage_permissions_failed", 500) from None
        if stat.S_IMODE(info.st_mode) != 0o700:
            raise CodehubApprovalError("approval_storage_permissions_failed", 500)
        self._prepare_private_file(self.database_path)

    @staticmethod
    def _prepare_private_file(path: Path) -> None:
        if path.is_symlink():
            raise CodehubApprovalError("approval_storage_file_unsafe", 500)
        try:
            descriptor = os.open(
                path,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY
                | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
                0o600,
            )
        except FileExistsError:
            try:
                info = path.stat(follow_symlinks=False)
            except OSError:
                raise CodehubApprovalError("approval_storage_file_unavailable", 500) from None
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or (hasattr(os, "getuid") and info.st_uid != os.getuid())
            ):
                raise CodehubApprovalError("approval_storage_file_unsafe", 500)
            try:
                os.chmod(path, 0o600, follow_symlinks=False)
            except OSError:
                raise CodehubApprovalError("approval_storage_permissions_failed", 500) from None
            return
        except OSError:
            raise CodehubApprovalError("approval_storage_file_unavailable", 500) from None
        else:
            try:
                os.fchmod(descriptor, 0o600)
                os.fsync(descriptor)
            except OSError:
                raise CodehubApprovalError("approval_storage_permissions_failed", 500) from None
            finally:
                os.close(descriptor)

    def _load_or_create_key(self) -> bytes:
        if self.key_path.is_symlink():
            raise CodehubApprovalError("approval_signing_key_unsafe", 500)
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        try:
            descriptor = os.open(self.key_path, flags)
        except FileNotFoundError:
            try:
                descriptor = os.open(
                    self.key_path,
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY
                    | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
                    0o600,
                )
            except FileExistsError:
                return self._load_or_create_key()
            except OSError:
                raise CodehubApprovalError("approval_signing_key_unavailable", 500) from None
            key = secrets.token_bytes(32)
            try:
                os.fchmod(descriptor, 0o600)
                view = memoryview(key)
                while view:
                    written = os.write(descriptor, view)
                    if written <= 0:
                        raise OSError("short key write")
                    view = view[written:]
                os.fsync(descriptor)
            except OSError:
                raise CodehubApprovalError("approval_signing_key_create_failed", 500) from None
            finally:
                os.close(descriptor)
            return key
        except OSError:
            raise CodehubApprovalError("approval_signing_key_unavailable", 500) from None

        try:
            info = os.fstat(descriptor)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or (hasattr(os, "getuid") and info.st_uid != os.getuid())
                or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_size != 32
            ):
                raise CodehubApprovalError("approval_signing_key_unsafe", 500)
            chunks = bytearray()
            while len(chunks) < 33:
                part = os.read(descriptor, 33 - len(chunks))
                if not part:
                    break
                chunks.extend(part)
            if len(chunks) != 32:
                raise CodehubApprovalError("approval_signing_key_invalid", 500)
            return bytes(chunks)
        finally:
            os.close(descriptor)

    @contextlib.contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        with _DB_LOCK, self._lock:
            try:
                info = self.database_path.stat(follow_symlinks=False)
            except OSError:
                raise CodehubApprovalError("approval_database_unavailable", 500) from None
            if (
                self.database_path.is_symlink()
                or not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or (hasattr(os, "getuid") and info.st_uid != os.getuid())
                or stat.S_IMODE(info.st_mode) != 0o600
            ):
                raise CodehubApprovalError("approval_database_unsafe", 500)
            connection = sqlite3.connect(self.database_path, timeout=5.0)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA busy_timeout = 5000")
            try:
                yield connection
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                connection.close()

    def _initialize_database(self) -> None:
        with self._db() as db:
            version = int(db.execute("PRAGMA user_version").fetchone()[0])
            if version > SCHEMA_VERSION:
                raise CodehubApprovalError("approval_database_newer_than_runtime", 500)
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS approval_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    request_id TEXT NOT NULL,
                    principal_id TEXT NOT NULL,
                    event_type TEXT NOT NULL CHECK(event_type IN ('REQUESTED','APPROVED','DENIED')),
                    approval_id TEXT,
                    event_json TEXT NOT NULL,
                    signature TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS approval_events_request
                    ON approval_events(request_id, event_id);
                CREATE INDEX IF NOT EXISTS approval_events_principal
                    ON approval_events(principal_id,event_type,event_id);
                CREATE UNIQUE INDEX IF NOT EXISTS approval_events_approval_id
                    ON approval_events(approval_id) WHERE approval_id IS NOT NULL;
                CREATE UNIQUE INDEX IF NOT EXISTS approval_events_single_decision
                    ON approval_events(request_id) WHERE event_type IN ('APPROVED','DENIED');
                CREATE TRIGGER IF NOT EXISTS approval_events_no_update
                BEFORE UPDATE ON approval_events
                BEGIN SELECT RAISE(ABORT, 'approval_events_append_only'); END;
                CREATE TRIGGER IF NOT EXISTS approval_events_no_delete
                BEFORE DELETE ON approval_events
                BEGIN SELECT RAISE(ABORT, 'approval_events_append_only'); END;
                """
            )
            db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def _sign(self, payload: dict[str, Any]) -> str:
        return hmac.new(self._key, _canonical(payload), hashlib.sha256).hexdigest()

    def _append_event(
        self,
        db: sqlite3.Connection,
        request_id: str,
        event_type: str,
        principal_id: str,
        payload: dict[str, Any],
        approval_id: str | None = None,
    ) -> None:
        envelope = {
            "schema_version": SCHEMA_VERSION,
            "event_type": event_type,
            "request_id": request_id,
            "payload": payload,
        }
        db.execute(
            """
            INSERT INTO approval_events(
                request_id,principal_id,event_type,approval_id,event_json,signature,created_at
            ) VALUES(?,?,?,?,?,?,?)
            """,
            (
                request_id,
                principal_id,
                event_type,
                approval_id,
                _canonical(envelope).decode("utf-8"),
                self._sign(envelope),
                _timestamp(_now()),
            ),
        )

    def _verified_event(self, row: sqlite3.Row) -> dict[str, Any]:
        try:
            envelope = json.loads(row["event_json"])
        except (TypeError, json.JSONDecodeError):
            raise CodehubApprovalError("approval_event_corrupt", 500) from None
        if (
            not isinstance(envelope, dict)
            or envelope.get("schema_version") != SCHEMA_VERSION
            or envelope.get("event_type") != row["event_type"]
            or envelope.get("request_id") != row["request_id"]
            or not isinstance(envelope.get("payload"), dict)
        ):
            raise CodehubApprovalError("approval_event_corrupt", 500)
        principal_key = "requested_by" if row["event_type"] == "REQUESTED" else "approved_by"
        if envelope["payload"].get(principal_key) != row["principal_id"]:
            raise CodehubApprovalError("approval_event_corrupt", 500)
        expected = self._sign(envelope)
        if not hmac.compare_digest(expected, str(row["signature"])):
            raise CodehubApprovalError("approval_event_signature_invalid", 500)
        return envelope["payload"]

    @staticmethod
    def _validate_principal(principal_id: Any) -> str:
        if not isinstance(principal_id, str) or not _PRINCIPAL_RE.fullmatch(principal_id):
            raise CodehubApprovalError("approval_principal_invalid", 403)
        return principal_id

    def request_approval(
        self,
        principal_id: str,
        scope: dict[str, Any],
        *,
        summary: str,
        ttl_seconds: int = MAX_APPROVAL_TTL_SECONDS,
    ) -> dict[str, Any]:
        """Create a pending request from trusted host code, never from the browser/model."""
        principal = self._validate_principal(principal_id)
        normalized_scope = _validate_scope(scope)
        if (
            not isinstance(summary, str)
            or not summary.strip()
            or len(summary) > 500
            or any(ord(char) < 32 and char not in "\n\r\t" for char in summary)
        ):
            raise CodehubApprovalError("approval_summary_invalid")
        if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= MAX_APPROVAL_TTL_SECONDS:
            raise CodehubApprovalError("approval_ttl_invalid")
        now = _now()
        request_id = uuid.uuid4().hex
        payload = {
            "requested_by": principal,
            "summary": summary.strip(),
            "scope": normalized_scope,
            "issued_at": _timestamp(now),
            "expires_at": _timestamp(now + timedelta(seconds=ttl_seconds)),
        }
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            pending_rows = db.execute(
                """
                SELECT requested.* FROM approval_events AS requested
                WHERE requested.event_type='REQUESTED'
                  AND requested.principal_id=?
                  AND NOT EXISTS (
                    SELECT 1 FROM approval_events AS decision
                    WHERE decision.request_id=requested.request_id
                      AND decision.event_type IN ('APPROVED','DENIED')
                  )
                ORDER BY requested.event_id DESC
                """,
                (principal,),
            ).fetchall()
            pending = 0
            for pending_row in pending_rows:
                pending_payload = self._verified_event(pending_row)
                if _parse_timestamp(pending_payload["expires_at"]) > now:
                    pending += 1
            if pending >= MAX_PENDING_APPROVALS:
                raise CodehubApprovalError("approval_pending_limit_reached", 429)
            self._append_event(db, request_id, "REQUESTED", principal, payload)
        return {
            "request_id": request_id,
            "status": "pending",
            "summary": payload["summary"],
            "scope": normalized_scope,
            "expires_at": payload["expires_at"],
        }

    def list_pending_requests(self, principal_id: str) -> list[dict[str, Any]]:
        principal = self._validate_principal(principal_id)
        now = _now()
        results: list[dict[str, Any]] = []
        with self._db() as db:
            rows = db.execute(
                """
                SELECT requested.* FROM approval_events AS requested
                WHERE requested.event_type='REQUESTED'
                  AND requested.principal_id=?
                  AND NOT EXISTS (
                    SELECT 1 FROM approval_events AS decision
                    WHERE decision.request_id=requested.request_id
                      AND decision.event_type IN ('APPROVED','DENIED')
                  )
                ORDER BY requested.event_id DESC LIMIT ?
                """,
                (principal, MAX_PENDING_APPROVALS),
            ).fetchall()
            for row in rows:
                payload = self._verified_event(row)
                expires = _parse_timestamp(payload["expires_at"])
                if expires > now:
                    results.append({
                        "request_id": row["request_id"],
                        "summary": payload["summary"],
                        "scope": payload["scope"],
                        "expires_at": payload["expires_at"],
                    })
        return results

    def decide_request(
        self, request_id: str, principal_id: str, *, approved: bool
    ) -> dict[str, Any]:
        if not isinstance(request_id, str) or not _APPROVAL_ID_RE.fullmatch(request_id):
            raise CodehubApprovalError("approval_request_invalid")
        principal = self._validate_principal(principal_id)
        if type(approved) is not bool:
            raise CodehubApprovalError("approval_decision_invalid")
        now = _now()
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            requested = db.execute(
                """
                SELECT * FROM approval_events
                WHERE request_id=? AND event_type='REQUESTED'
                """,
                (request_id,),
            ).fetchone()
            if requested is None:
                raise CodehubApprovalError("approval_request_not_found", 404)
            payload = self._verified_event(requested)
            if payload.get("requested_by") != principal:
                raise CodehubApprovalError("approval_principal_mismatch", 403)
            if _parse_timestamp(payload["expires_at"]) <= now:
                raise CodehubApprovalError("approval_request_expired", 410)
            decision = db.execute(
                """
                SELECT 1 FROM approval_events
                WHERE request_id=? AND event_type IN ('APPROVED','DENIED')
                """,
                (request_id,),
            ).fetchone()
            if decision is not None:
                raise CodehubApprovalError("approval_request_already_decided", 409)
            approval_id = uuid.uuid4().hex if approved else None
            decision_payload = {
                "approved": approved,
                "approved_by": principal,
                "scope": payload["scope"],
                "issued_at": _timestamp(now),
                "expires_at": payload["expires_at"],
                "approval_id": approval_id,
            }
            self._append_event(
                db,
                request_id,
                "APPROVED" if approved else "DENIED",
                principal,
                decision_payload,
                approval_id,
            )
        return {
            "request_id": request_id,
            "status": "approved" if approved else "denied",
        }

    def approval_ref_for_request(self, request_id: str, principal_id: str) -> str:
        """Return the internal Broker reference to trusted server-side callers only."""
        if not isinstance(request_id, str) or not _APPROVAL_ID_RE.fullmatch(request_id):
            raise CodehubApprovalError("approval_request_invalid")
        principal = self._validate_principal(principal_id)
        with self._db() as db:
            requested = db.execute(
                "SELECT * FROM approval_events WHERE request_id=? AND event_type='REQUESTED'",
                (request_id,),
            ).fetchone()
            decision = db.execute(
                "SELECT * FROM approval_events WHERE request_id=? AND event_type='APPROVED'",
                (request_id,),
            ).fetchone()
            if requested is None or decision is None:
                raise CodehubApprovalError("approval_not_granted", 403)
            request_payload = self._verified_event(requested)
            decision_payload = self._verified_event(decision)
        if request_payload.get("requested_by") != principal or decision_payload.get("approved_by") != principal:
            raise CodehubApprovalError("approval_principal_mismatch", 403)
        if _parse_timestamp(decision_payload["expires_at"]) <= _now():
            raise CodehubApprovalError("approval_request_expired", 410)
        approval_id = decision_payload.get("approval_id")
        if not isinstance(approval_id, str) or not _APPROVAL_ID_RE.fullmatch(approval_id):
            raise CodehubApprovalError("approval_event_corrupt", 500)
        return approval_id

    def verify_approval_ref(
        self, approval_ref: str, expected: dict[str, Any]
    ) -> dict[str, Any]:
        """Broker callback: verify signature, principal, exact task/worktree/snapshot/tools."""
        if not isinstance(approval_ref, str) or not _APPROVAL_ID_RE.fullmatch(approval_ref):
            raise CodehubApprovalError("approval_reference_invalid", 403)
        if not isinstance(expected, dict):
            raise CodehubApprovalError("approval_scope_invalid", 403)
        principal = self._validate_principal(expected.get("approved_by"))
        expected_scope = _validate_scope({
            "task_id": expected.get("task_id"),
            "project_id": expected.get("project_id"),
            "worktree_id": expected.get("worktree_id"),
            "snapshot_id": expected.get("snapshot_id"),
            "tool_ids": expected.get("tool_ids"),
        })
        with self._db() as db:
            row = db.execute(
                """
                SELECT * FROM approval_events
                WHERE approval_id=? AND event_type='APPROVED'
                """,
                (approval_ref,),
            ).fetchone()
            if row is None:
                raise CodehubApprovalError("approval_reference_not_found", 403)
            decision = self._verified_event(row)
            requested = db.execute(
                """
                SELECT * FROM approval_events
                WHERE request_id=? AND event_type='REQUESTED'
                """,
                (row["request_id"],),
            ).fetchone()
            if requested is None:
                raise CodehubApprovalError("approval_request_missing", 500)
            request_payload = self._verified_event(requested)
        if decision.get("approved") is not True or decision.get("approval_id") != approval_ref:
            raise CodehubApprovalError("approval_not_granted", 403)
        if (
            decision.get("approved_by") != principal
            or request_payload.get("requested_by") != principal
            or decision.get("scope") != request_payload.get("scope")
            or decision.get("scope") != expected_scope
        ):
            raise CodehubApprovalError("approval_scope_mismatch", 403)
        issued_at = _parse_timestamp(decision.get("issued_at"))
        expires_at = _parse_timestamp(decision.get("expires_at"))
        now = _now()
        if (
            issued_at > now + timedelta(seconds=5)
            or expires_at <= now
            or expires_at > issued_at + timedelta(seconds=MAX_APPROVAL_TTL_SECONDS)
        ):
            raise CodehubApprovalError("approval_expired_or_invalid", 403)
        return {
            "approved": True,
            "approval_id": approval_ref,
            "approved_by": principal,
            "task_id": expected_scope["task_id"],
            "project_id": expected_scope["project_id"],
            "worktree_id": expected_scope["worktree_id"],
            "snapshot_id": expected_scope["snapshot_id"],
            "tool_ids": expected_scope["tool_ids"],
            "issued_at": decision["issued_at"],
            "expires_at": decision["expires_at"],
        }
