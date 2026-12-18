#!/usr/bin/env python3
"""Internal capability-scoped Tool Broker for Codehub Gate A.

This module is not registered in the model-facing SAFE_TOOLS catalog and owns
no HTTP handler. The local Agent exposes an explicit session-bound execution
transport for grants already issued by trusted host code; it never issues
grants on behalf of a browser or model. Opaque tokens must stay out of prompts
and logs and must not be persisted in browser storage.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import stat
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

import codehub
import platform_contracts

CONTRACT_VERSION = "0.2.0"
MANIFEST_VERSION = "1.0.0"
POLICY_REVISION = "codehub-agent-policy-v1"
BROKER_SCHEMA_VERSION = 2
DEFAULT_TTL_SECONDS = 900
MAX_TTL_SECONDS = 3600
DEFAULT_MAX_CALLS = 80
MAX_CALLS = 200
MAX_GRANT_BYTES = 20 * 1024 * 1024
MAX_APPROVAL_TTL_SECONDS = 900
MAX_READ_BYTES = 256 * 1024
MAX_WRITE_BYTES = 1024 * 1024
MAX_DIFF_BYTES = 256 * 1024
MAX_LIST_ENTRIES = 200
MAX_ARGUMENT_BYTES = 64 * 1024
_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}$")
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
_SCHEMA_PATH = Path(__file__).with_name("agent-platform-contracts-v0.2.0.schema.json")
_INIT_LOCK = threading.RLock()


class CodehubBrokerError(codehub.CodehubError):
    """Stable, sanitized broker error."""


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _ts(value: dt.datetime | None = None) -> str:
    return (value or _now()).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse_ts(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sensitive(parts: tuple[str, ...]) -> bool:
    safe_env_examples = {".env.example", ".env.sample", ".env.template"}
    secret_names = {
        ".env", ".netrc", ".npmrc", ".pypirc", ".git-credentials",
        "id_rsa", "id_ed25519", "id_ecdsa", "credentials",
        "secrets.json", "service-account.json",
    }
    for part in parts:
        name = part.casefold()
        if name in {".ssh", ".aws", ".gnupg"} or name in secret_names:
            return True
        if name.startswith(".env") and name not in safe_env_examples:
            return True
        if name.endswith((".pem", ".key", ".p12", ".pfx", ".keystore")):
            return True
    return False


def _parts(value: str) -> tuple[str, ...]:
    try:
        result = codehub._safe_relative(value)
    except codehub.CodehubError as exc:
        raise CodehubBrokerError("invalid_relative_path", 400) from exc
    parts = tuple(result.parts)
    lowered = {item.casefold() for item in parts}
    if lowered.intersection({".git", ".codehub"}):
        raise CodehubBrokerError("protected_repository_path", 403)
    if _sensitive(parts):
        raise CodehubBrokerError("sensitive_path_blocked", 403)
    return parts


def _schema(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


def _validate_tool_manifest(item: dict[str, Any]) -> None:
    """Validate the broker's fixed local manifest format.

    ToolManifest is present as a reusable $defs schema in Agent Platform v0.2,
    but is not listed as a top-level envelope entity. Do not pretend that
    validate_record("ToolManifest") is supported by that contract revision.
    """
    required = {
        "schema_version", "tool_id", "version", "title", "description",
        "input_schema", "output_schema", "required_capabilities", "risk_class",
        "effects", "mutating", "sandbox_profile", "timeout_ms", "resource_limits",
        "idempotency", "supports_cancellation", "network_policy", "audit_required", "status",
    }
    if set(item) != required or item.get("schema_version") != CONTRACT_VERSION:
        raise CodehubBrokerError("invalid_tool_manifest_shape", 500)
    if not isinstance(item["tool_id"], str) or not re.fullmatch(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$", item["tool_id"]):
        raise CodehubBrokerError("invalid_tool_manifest_id", 500)
    if item["version"] != MANIFEST_VERSION or not isinstance(item["title"], str) or not item["title"]:
        raise CodehubBrokerError("invalid_tool_manifest_version", 500)
    if not isinstance(item["description"], str) or not item["description"]:
        raise CodehubBrokerError("invalid_tool_manifest_description", 500)
    if not isinstance(item["input_schema"], dict) or not isinstance(item["output_schema"], dict):
        raise CodehubBrokerError("invalid_tool_manifest_schema", 500)
    input_schema = item["input_schema"]
    if input_schema.get("type") != "object" or input_schema.get("additionalProperties") is not False:
        raise CodehubBrokerError("tool_manifest_input_must_be_strict_object", 500)
    if set(input_schema.get("required", [])) - set(input_schema.get("properties", {})):
        raise CodehubBrokerError("tool_manifest_required_field_missing", 500)
    capabilities = item["required_capabilities"]
    if not isinstance(capabilities, list) or not capabilities or len(set(capabilities)) != len(capabilities):
        raise CodehubBrokerError("invalid_tool_manifest_capabilities", 500)
    if any(not isinstance(value, str) or not re.fullmatch(r"^[a-z][a-z0-9_.-]{1,127}$", value) for value in capabilities):
        raise CodehubBrokerError("invalid_tool_manifest_capabilities", 500)
    if item["risk_class"] not in {"read", "mutate", "execute", "external", "destructive", "admin"}:
        raise CodehubBrokerError("invalid_tool_manifest_risk", 500)
    if not isinstance(item["effects"], list) or any(
        value not in {"read", "create", "update", "delete", "execute", "network", "publish", "financial", "physical"}
        for value in item["effects"]
    ):
        raise CodehubBrokerError("invalid_tool_manifest_effects", 500)
    if type(item["mutating"]) is not bool or type(item["supports_cancellation"]) is not bool or type(item["audit_required"]) is not bool:
        raise CodehubBrokerError("invalid_tool_manifest_boolean", 500)
    if type(item["timeout_ms"]) is not int or not 1 <= item["timeout_ms"] <= 86400000:
        raise CodehubBrokerError("invalid_tool_manifest_timeout", 500)
    if not isinstance(item["resource_limits"], dict):
        raise CodehubBrokerError("invalid_tool_manifest_resource_limits", 500)
    if item["idempotency"] not in {"required", "supported", "not_supported"}:
        raise CodehubBrokerError("invalid_tool_manifest_idempotency", 500)
    if item["network_policy"] not in {"disabled", "allowlisted", "required"}:
        raise CodehubBrokerError("invalid_tool_manifest_network_policy", 500)
    if item["status"] not in {"experimental", "active", "deprecated", "disabled"}:
        raise CodehubBrokerError("invalid_tool_manifest_status", 500)


def _manifests() -> list[dict[str, Any]]:
    return [
        {
            "schema_version": CONTRACT_VERSION, "tool_id": "codehub.project_status",
            "version": MANIFEST_VERSION, "title": "Project status",
            "description": "Read status and Git identity of the assigned development worktree.",
            "input_schema": _schema({}, []), "output_schema": {"type": "object"},
            "required_capabilities": ["project.status"], "risk_class": "read", "effects": ["read"],
            "mutating": False, "sandbox_profile": None, "timeout_ms": 10000,
            "resource_limits": {"max_output_bytes": 65536, "max_concurrency": 4},
            "idempotency": "supported", "supports_cancellation": False,
            "network_policy": "disabled", "audit_required": True, "status": "active",
        },
        {
            "schema_version": CONTRACT_VERSION, "tool_id": "codehub.list_files",
            "version": MANIFEST_VERSION, "title": "List worktree files",
            "description": "List one directory level; symlinks and sensitive paths are omitted.",
            "input_schema": _schema({
                "path": {"type": "string", "maxLength": 4096},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIST_ENTRIES},
            }, []), "output_schema": {"type": "object"},
            "required_capabilities": ["repo.manifest"], "risk_class": "read", "effects": ["read"],
            "mutating": False, "sandbox_profile": None, "timeout_ms": 10000,
            "resource_limits": {"max_output_bytes": 65536, "max_concurrency": 4},
            "idempotency": "supported", "supports_cancellation": False,
            "network_policy": "disabled", "audit_required": True, "status": "active",
        },
        {
            "schema_version": CONTRACT_VERSION, "tool_id": "codehub.read_file",
            "version": MANIFEST_VERSION, "title": "Read worktree file",
            "description": "Read one regular UTF-8 file through no-follow handles with a bounded payload.",
            "input_schema": _schema({
                "path": {"type": "string", "minLength": 1, "maxLength": 4096},
                "max_bytes": {"type": "integer", "minimum": 1, "maximum": MAX_READ_BYTES},
            }, ["path"]), "output_schema": {"type": "object"},
            "required_capabilities": ["repo.read"], "risk_class": "read", "effects": ["read"],
            "mutating": False, "sandbox_profile": None, "timeout_ms": 10000,
            "resource_limits": {"max_output_bytes": MAX_READ_BYTES, "max_concurrency": 4},
            "idempotency": "supported", "supports_cancellation": False,
            "network_policy": "disabled", "audit_required": True, "status": "active",
        },
        {
            "schema_version": CONTRACT_VERSION, "tool_id": "codehub.get_diff",
            "version": MANIFEST_VERSION, "title": "Get worktree diff",
            "description": "Read staged and unstaged text diffs, excluding sensitive paths and bounding output.",
            "input_schema": _schema({}, []), "output_schema": {"type": "object"},
            "required_capabilities": ["repo.diff"], "risk_class": "read", "effects": ["read"],
            "mutating": False, "sandbox_profile": None, "timeout_ms": 15000,
            "resource_limits": {"max_output_bytes": MAX_DIFF_BYTES, "max_concurrency": 2},
            "idempotency": "supported", "supports_cancellation": False,
            "network_policy": "disabled", "audit_required": True, "status": "active",
        },
        {
            "schema_version": CONTRACT_VERSION, "tool_id": "codehub.write_file",
            "version": MANIFEST_VERSION, "title": "Write worktree file",
            "description": "Create or replace one UTF-8 file using an explicit no-overwrite or SHA-256 precondition.",
            "input_schema": _schema({
                "path": {"type": "string", "minLength": 1, "maxLength": 4096},
                "content": {"type": "string", "maxLength": MAX_WRITE_BYTES},
                "expected_sha256": {"type": ["string", "null"], "pattern": "^[a-f0-9]{64}$"},
                "must_not_exist": {"type": "boolean"},
                "operation_id": {"type": "string", "minLength": 8, "maxLength": 128},
            }, ["path", "content", "expected_sha256", "must_not_exist", "operation_id"]),
            "output_schema": {"type": "object"}, "required_capabilities": ["repo.write"],
            "risk_class": "mutate", "effects": ["create", "update"], "mutating": True,
            "sandbox_profile": None, "timeout_ms": 15000,
            "resource_limits": {"max_output_bytes": 8192, "max_concurrency": 1},
            "idempotency": "required", "supports_cancellation": False,
            "network_policy": "disabled", "audit_required": True, "status": "active",
        },
        {
            "schema_version": CONTRACT_VERSION, "tool_id": "codehub.stage_paths",
            "version": MANIFEST_VERSION, "title": "Stage selected files",
            "description": "Stage an explicit list of regular files; never stages the entire repository.",
            "input_schema": _schema({
                "paths": {"type": "array", "minItems": 1, "maxItems": 100,
                          "items": {"type": "string", "minLength": 1, "maxLength": 4096}},
                "operation_id": {"type": "string", "minLength": 8, "maxLength": 128},
            }, ["paths", "operation_id"]), "output_schema": {"type": "object"},
            "required_capabilities": ["git.stage"], "risk_class": "mutate", "effects": ["update"],
            "mutating": True, "sandbox_profile": None, "timeout_ms": 30000,
            "resource_limits": {"max_output_bytes": 65536, "max_concurrency": 1},
            "idempotency": "required", "supports_cancellation": False,
            "network_policy": "disabled", "audit_required": True, "status": "active",
        },
        {
            "schema_version": CONTRACT_VERSION, "tool_id": "codehub.create_commit",
            "version": MANIFEST_VERSION, "title": "Create worktree commit",
            "description": "Commit only the staged index on the assigned non-protected development branch.",
            "input_schema": _schema({
                "message": {"type": "string", "minLength": 1, "maxLength": 2000},
                "operation_id": {"type": "string", "minLength": 8, "maxLength": 128},
            }, ["message", "operation_id"]), "output_schema": {"type": "object"},
            "required_capabilities": ["git.commit"], "risk_class": "mutate",
            "effects": ["create", "update"], "mutating": True, "sandbox_profile": None,
            "timeout_ms": 60000, "resource_limits": {"max_output_bytes": 16384, "max_concurrency": 1},
            "idempotency": "required", "supports_cancellation": False,
            "network_policy": "disabled", "audit_required": True, "status": "active",
        },
    ]


class CodehubToolBroker:
    """Internal broker. Only a trusted local orchestrator may issue grants."""

    def __init__(
        self,
        service: codehub.Codehub,
        policy_revision: str = POLICY_REVISION,
        approval_verifier: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self.service = service
        self.policy_revision = policy_revision
        # Mutation grants fail closed unless the trusted host injects an
        # verifier that authenticates the issuer and validates explicit approval.
        self.approval_verifier = approval_verifier
        self._initialize_schema()

    def _initialize_schema(self) -> None:
        with _INIT_LOCK, self.service._db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS codehub_broker_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            row = db.execute("SELECT value FROM codehub_broker_meta WHERE key='schema_version'").fetchone()
            version = int(row["value"]) if row else 0
            if version > BROKER_SCHEMA_VERSION:
                raise CodehubBrokerError("broker_database_newer_than_runtime", 500)
            db.executescript("""
                CREATE TABLE IF NOT EXISTS codehub_tasks (
                    task_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL REFERENCES projects(project_id),
                    worktree_id TEXT NOT NULL REFERENCES worktrees(worktree_id),
                    goal TEXT NOT NULL CHECK(length(goal) BETWEEN 1 AND 2000),
                    branch_name TEXT NOT NULL,
                    base_commit TEXT NOT NULL,
                    current_head TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('active','completed','cancelled')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_codehub_tasks_project
                    ON codehub_tasks(project_id,status,created_at);
                CREATE TABLE IF NOT EXISTS codehub_tool_manifests (
                    tool_id TEXT PRIMARY KEY, version TEXT NOT NULL, manifest_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('active','disabled','deprecated')),
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS codehub_execution_grants (
                    grant_id TEXT PRIMARY KEY, token_sha256 TEXT NOT NULL UNIQUE,
                    envelope_json TEXT NOT NULL, project_id TEXT NOT NULL REFERENCES projects(project_id),
                    task_id TEXT NOT NULL REFERENCES codehub_tasks(task_id),
                    worktree_id TEXT NOT NULL REFERENCES worktrees(worktree_id),
                    status TEXT NOT NULL CHECK(status IN ('issued','revoked')),
                    max_calls INTEGER NOT NULL CHECK(max_calls BETWEEN 1 AND 200),
                    calls_used INTEGER NOT NULL DEFAULT 0 CHECK(calls_used >= 0),
                    max_bytes INTEGER NOT NULL CHECK(max_bytes >= 1),
                    bytes_used INTEGER NOT NULL DEFAULT 0 CHECK(bytes_used >= 0),
                    bytes_reserved INTEGER NOT NULL DEFAULT 0 CHECK(bytes_reserved >= 0),
                    issued_at TEXT NOT NULL, expires_at TEXT NOT NULL, revoked_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_codehub_grants_task
                    ON codehub_execution_grants(task_id,status,expires_at);
                CREATE UNIQUE INDEX IF NOT EXISTS idx_codehub_one_live_grant_per_task
                    ON codehub_execution_grants(task_id) WHERE status='issued';
                CREATE TABLE IF NOT EXISTS codehub_tool_invocations (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    invocation_id TEXT NOT NULL,
                    phase TEXT NOT NULL CHECK(phase IN ('started','succeeded','failed','blocked')),
                    grant_id TEXT NOT NULL, task_id TEXT NOT NULL, project_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL, tool_id TEXT NOT NULL, operation_id TEXT,
                    arguments_sha256 TEXT NOT NULL, status_code TEXT, result_sha256 TEXT,
                    started_at TEXT NOT NULL, finished_at TEXT, duration_ms INTEGER, created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_codehub_invocations_grant
                    ON codehub_tool_invocations(grant_id,event_id);
                CREATE TRIGGER IF NOT EXISTS codehub_invocations_no_update
                    BEFORE UPDATE ON codehub_tool_invocations
                    BEGIN SELECT RAISE(ABORT,'tool_invocations_are_append_only'); END;
                CREATE TRIGGER IF NOT EXISTS codehub_invocations_no_delete
                    BEFORE DELETE ON codehub_tool_invocations
                    BEGIN SELECT RAISE(ABORT,'tool_invocations_are_append_only'); END;
                CREATE TABLE IF NOT EXISTS codehub_tool_operations (
                    grant_id TEXT NOT NULL REFERENCES codehub_execution_grants(grant_id),
                    operation_id TEXT NOT NULL, tool_id TEXT NOT NULL, arguments_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('started','succeeded','failed')),
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    PRIMARY KEY(grant_id,operation_id)
                );
                CREATE TABLE IF NOT EXISTS codehub_tool_active_invocations (
                    invocation_id TEXT PRIMARY KEY, grant_id TEXT NOT NULL,
                    tool_id TEXT NOT NULL, reserved_bytes INTEGER NOT NULL DEFAULT 0,
                    expires_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_codehub_active_tool
                    ON codehub_tool_active_invocations(grant_id,tool_id,expires_at);
                CREATE TABLE IF NOT EXISTS codehub_approval_uses (
                    approval_id TEXT PRIMARY KEY, grant_id TEXT NOT NULL,
                    approved_by TEXT NOT NULL, used_at TEXT NOT NULL
                );
                CREATE TRIGGER IF NOT EXISTS codehub_approval_uses_no_update
                    BEFORE UPDATE ON codehub_approval_uses
                    BEGIN SELECT RAISE(ABORT,'approval_uses_are_append_only'); END;
                CREATE TRIGGER IF NOT EXISTS codehub_approval_uses_no_delete
                    BEFORE DELETE ON codehub_approval_uses
                    BEGIN SELECT RAISE(ABORT,'approval_uses_are_append_only'); END;
            """)
            grant_columns = {row["name"] for row in db.execute("PRAGMA table_info(codehub_execution_grants)")}
            if "bytes_reserved" not in grant_columns:
                db.execute("ALTER TABLE codehub_execution_grants ADD COLUMN bytes_reserved INTEGER NOT NULL DEFAULT 0 CHECK(bytes_reserved >= 0)")
            db.execute(
                "INSERT OR REPLACE INTO codehub_broker_meta(key,value) VALUES('schema_version',?)",
                (str(BROKER_SCHEMA_VERSION),),
            )
            for item in _manifests():
                _validate_tool_manifest(item)
                platform_contracts.validate_record("tool_manifest", item, schema_path=_SCHEMA_PATH)
                encoded = _json(item)
                existing = db.execute(
                    "SELECT version,manifest_json FROM codehub_tool_manifests WHERE tool_id=?",
                    (item["tool_id"],),
                ).fetchone()
                if existing is None:
                    db.execute(
                        "INSERT INTO codehub_tool_manifests VALUES(?,?,?,?,?)",
                        (item["tool_id"], item["version"], encoded, "active", _ts()),
                    )
                elif existing["version"] != item["version"] or existing["manifest_json"] != encoded:
                    raise CodehubBrokerError("tool_manifest_version_conflict", 500)

    def catalog(self) -> list[dict[str, Any]]:
        with self.service._db() as db:
            rows = db.execute(
                "SELECT manifest_json FROM codehub_tool_manifests WHERE status='active' ORDER BY tool_id"
            ).fetchall()
        return [json.loads(row["manifest_json"]) for row in rows]

    def _verified_approval(
        self, approval_ref: str, expected: dict[str, Any]
    ) -> dict[str, Any]:
        """Validate a host-authenticated, explicit, short-lived approval receipt.

        The callback is a trust boundary: it must authenticate the principal and
        verify the signature/decision issued by the local approval UI or authority.
        A free-form reference is never accepted as proof by this broker.
        """
        if self.approval_verifier is None:
            raise CodehubBrokerError("authenticated_approval_authority_unavailable", 503)
        if not isinstance(approval_ref, str) or not approval_ref.strip() or len(approval_ref) > 512:
            raise CodehubBrokerError("mutation_approval_reference_required", 403)
        try:
            decision = self.approval_verifier(approval_ref, dict(expected))
        except Exception:
            raise CodehubBrokerError("approval_verification_failed", 403) from None
        if not isinstance(decision, dict) or decision.get("approved") is not True:
            raise CodehubBrokerError("approval_not_granted", 403)
        approval_id = decision.get("approval_id")
        if not isinstance(approval_id, str) or not codehub._ID_RE.fullmatch(approval_id):
            raise CodehubBrokerError("approval_receipt_invalid", 403)
        required_match = (
            "approved_by", "task_id", "project_id", "worktree_id", "snapshot_id"
        )
        if any(decision.get(key) != expected[key] for key in required_match):
            raise CodehubBrokerError("approval_scope_mismatch", 403)
        approved_tools = decision.get("tool_ids")
        if (
            not isinstance(approved_tools, list)
            or any(not isinstance(tool, str) for tool in approved_tools)
            or len(set(approved_tools)) != len(approved_tools)
            or not set(expected["tool_ids"]).issubset(set(approved_tools))
        ):
            raise CodehubBrokerError("approval_tool_scope_mismatch", 403)
        try:
            issued_at = _parse_ts(decision["issued_at"])
            expires_at = _parse_ts(decision["expires_at"])
        except (KeyError, TypeError, ValueError):
            raise CodehubBrokerError("approval_expiry_invalid", 403) from None
        now = _now()
        if (
            issued_at.tzinfo is None
            or expires_at.tzinfo is None
            or issued_at > now + dt.timedelta(seconds=5)
            or expires_at <= now
            or expires_at > issued_at + dt.timedelta(seconds=MAX_APPROVAL_TTL_SECONDS)
        ):
            raise CodehubBrokerError("approval_expired_or_too_long", 403)
        return {"approval_id": approval_id, "approved_by": decision["approved_by"]}

    def create_task(self, project_id: str, worktree_id: str, goal: str) -> dict[str, Any]:
        """Create the minimal Gate A task anchor. This is not a public/model tool."""
        if not isinstance(goal, str) or not goal.strip() or len(goal) > 2000:
            raise CodehubBrokerError("invalid_task_goal")
        project_row, root, workspace = self.service._workspace_root(project_id, worktree_id)
        if workspace is None or workspace["purpose"] != "development":
            raise CodehubBrokerError("development_worktree_required", 403)
        branch = self.service._text(root, "branch", "--show-current")
        if not branch or branch in {"main", "master"} or branch != workspace["branch_name"]:
            raise CodehubBrokerError("protected_or_unbound_branch", 403)
        if self.service._text(root, "status", "--porcelain", "--untracked-files=all").strip():
            raise CodehubBrokerError("worktree_must_be_clean_before_task", 409)
        head = self.service._text(root, "rev-parse", "HEAD")
        task_id, now = uuid.uuid4().hex, _ts()
        with self.service._db() as db:
            db.execute(
                """INSERT INTO codehub_tasks(task_id,project_id,worktree_id,goal,branch_name,
                   base_commit,current_head,status,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?,'active',?,?)""",
                (task_id, project_row["project_id"], worktree_id, goal.strip(), branch, head, head, now, now),
            )
            self.service._record_event(db, project_id, "AGENT_TASK_CREATED", {
                "task_id": task_id, "worktree_id": worktree_id, "branch_name": branch, "base_commit": head,
            })
        return {"task_id": task_id, "project_id": project_id, "worktree_id": worktree_id,
                "branch_name": branch, "base_commit": head, "status": "active"}

    def issue_grant(
        self, task_id: str, agent_id: str, issuer_id: str, *, issuer_type: str = "user",
        allowed_tools: list[str] | None = None, approval_ref: str | None = None,
        ttl_seconds: int = DEFAULT_TTL_SECONDS, max_calls: int = DEFAULT_MAX_CALLS,
        max_bytes: int = MAX_GRANT_BYTES,
    ) -> dict[str, Any]:
        """Issue an opaque grant from trusted host context; never expose to the model."""
        if not isinstance(task_id, str) or not codehub._ID_RE.fullmatch(task_id):
            raise CodehubBrokerError("invalid_task_id")
        if not isinstance(agent_id, str) or not agent_id.strip() or len(agent_id) > 128:
            raise CodehubBrokerError("invalid_agent_id")
        if not isinstance(issuer_id, str) or not issuer_id.strip() or len(issuer_id) > 128:
            raise CodehubBrokerError("invalid_grant_issuer")
        if issuer_type not in {"user", "service", "system"}:
            raise CodehubBrokerError("invalid_grant_issuer_type")
        if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= MAX_TTL_SECONDS:
            raise CodehubBrokerError("invalid_grant_ttl")
        if type(max_calls) is not int or not 1 <= max_calls <= MAX_CALLS:
            raise CodehubBrokerError("invalid_grant_call_budget")
        if type(max_bytes) is not int or not 1 <= max_bytes <= MAX_GRANT_BYTES:
            raise CodehubBrokerError("invalid_grant_byte_budget")

        with self.service._db() as db:
            task = db.execute("SELECT * FROM codehub_tasks WHERE task_id=?", (task_id,)).fetchone()
        if task is None or task["status"] != "active":
            raise CodehubBrokerError("task_not_active", 404)
        _, root, workspace = self.service._workspace_root(task["project_id"], task["worktree_id"])
        if workspace is None or workspace["purpose"] != "development":
            raise CodehubBrokerError("development_worktree_required", 403)
        branch = self.service._text(root, "branch", "--show-current")
        head = self.service._text(root, "rev-parse", "HEAD")
        if branch in {"main", "master"} or branch != task["branch_name"] or head != task["current_head"]:
            raise CodehubBrokerError("task_workspace_stale", 409)

        manifests = {item["tool_id"]: item for item in self.catalog()}
        selected = list(allowed_tools) if allowed_tools is not None else list(manifests)
        if not selected or len(set(selected)) != len(selected) or any(item not in manifests for item in selected):
            raise CodehubBrokerError("invalid_tool_selection")
        mutating = any(manifests[item]["mutating"] for item in selected)
        approval = None
        if mutating:
            approval = self._verified_approval(approval_ref or "", {
                "approved_by": issuer_id,
                "task_id": task_id,
                "project_id": task["project_id"],
                "worktree_id": task["worktree_id"],
                "snapshot_id": head,
                "tool_ids": sorted(selected),
            })

        issued, expires = _now(), _now() + dt.timedelta(seconds=ttl_seconds)
        grant_id, token = uuid.uuid4().hex, secrets.token_urlsafe(32)
        capabilities = sorted({
            cap for tool in selected for cap in manifests[tool]["required_capabilities"]
        })
        envelope = {
            "schema_version": CONTRACT_VERSION,
            "grant_id": grant_id,
            "grant_version": "1.0.0",
            "status": "issued",
            "issuer": {"principal_id": issuer_id, "principal_type": issuer_type,
                       "authenticated_identity_ref": None},
            "subject": {"principal_id": agent_id, "principal_type": "agent",
                        "authenticated_identity_ref": None},
            "project_id": task["project_id"],
            "task_id": task_id,
            "workspace_id": task["worktree_id"],
            "snapshot_id": head,
            "capabilities": capabilities,
            "operations": [{"tool_id": tool, "operation": "execute"} for tool in sorted(selected)],
            "resource_scope": {"root_id": task["project_id"], "relative_paths": [],
                               "resource_ids": [task["worktree_id"]], "include_children": True},
            "constraints": {"max_calls": max_calls, "max_bytes": max_bytes,
                            "max_duration_ms": ttl_seconds * 1000, "max_cpu_seconds": None,
                            "max_memory_bytes": None, "network_policy": "disabled"},
            "approval_refs": [approval["approval_id"]] if approval else [],
            "issued_at": _ts(issued), "expires_at": _ts(expires), "revoked_at": None,
            "policy_revision": self.policy_revision, "decision_ref": None,
        }
        platform_contracts.validate_record("execution_grant", envelope, schema_path=_SCHEMA_PATH)
        now = _ts(issued)
        with self.service._db() as db:
            # One live grant per task. Expired grants are closed before inserting a replacement.
            expired = db.execute(
                "SELECT grant_id,envelope_json FROM codehub_execution_grants WHERE task_id=? AND status='issued' AND expires_at<=?",
                (task_id, now),
            ).fetchall()
            for old in expired:
                old_env = json.loads(old["envelope_json"])
                old_env["status"] = "expired"
                old_env["decision_ref"] = "grant_expired"
                db.execute(
                    "UPDATE codehub_execution_grants SET status='revoked',envelope_json=?,revoked_at=? WHERE grant_id=?",
                    (_json(old_env), now, old["grant_id"]),
                )
            active = db.execute(
                "SELECT 1 FROM codehub_execution_grants WHERE task_id=? AND status='issued'",
                (task_id,),
            ).fetchone()
            if active:
                raise CodehubBrokerError("active_grant_already_exists", 409)
            db.execute(
                """INSERT INTO codehub_execution_grants(
                    grant_id,token_sha256,envelope_json,project_id,task_id,worktree_id,status,
                    max_calls,calls_used,max_bytes,bytes_used,bytes_reserved,issued_at,expires_at,revoked_at
                ) VALUES(?,?,?,?,?,?,'issued',?,0,?,0,0,?,?,NULL)""",
                (grant_id, _sha(token.encode()), _json(envelope), task["project_id"], task_id,
                 task["worktree_id"], max_calls, max_bytes, now, _ts(expires)),
            )
            if approval:
                try:
                    db.execute(
                        "INSERT INTO codehub_approval_uses(approval_id,grant_id,approved_by,used_at) VALUES(?,?,?,?)",
                        (approval["approval_id"], grant_id, approval["approved_by"], now),
                    )
                except sqlite3.IntegrityError:
                    raise CodehubBrokerError("approval_already_used", 409) from None
            self.service._record_event(db, task["project_id"], "EXECUTION_GRANT_ISSUED", {
                "grant_id": grant_id, "task_id": task_id, "agent_id": agent_id,
                "capabilities": capabilities, "tool_ids": sorted(selected),
                "expires_at": _ts(expires), "approval_ref_present": bool(approval_ref),
            })
        return {"grant": envelope, "grant_token": token}

    def revoke_grant(self, grant_id: str, actor_id: str, reason: str = "revoked_by_authority") -> None:
        if not isinstance(grant_id, str) or not codehub._ID_RE.fullmatch(grant_id):
            raise CodehubBrokerError("invalid_grant_id")
        if not isinstance(actor_id, str) or not actor_id.strip() or len(actor_id) > 128:
            raise CodehubBrokerError("invalid_revocation_actor")
        with self.service._db() as db:
            row = db.execute(
                "SELECT * FROM codehub_execution_grants WHERE grant_id=?", (grant_id,)
            ).fetchone()
            if row is None:
                raise CodehubBrokerError("grant_not_found", 404)
            if row["status"] == "revoked":
                return
            envelope = json.loads(row["envelope_json"])
            envelope["status"] = "revoked"
            envelope["revoked_at"] = _ts()
            envelope["decision_ref"] = reason[:256]
            platform_contracts.validate_record("execution_grant", envelope, schema_path=_SCHEMA_PATH)
            db.execute(
                "UPDATE codehub_execution_grants SET status='revoked',revoked_at=?,envelope_json=? WHERE grant_id=? AND status='issued'",
                (envelope["revoked_at"], _json(envelope), grant_id),
            )
            self.service._record_event(db, row["project_id"], "EXECUTION_GRANT_REVOKED", {
                "grant_id": grant_id, "actor_id": actor_id, "reason": reason[:256],
            })

    def finish_task(
        self, task_id: str, actor_id: str, *, status: str = "completed"
    ) -> None:
        """Close a host-managed task and revoke any remaining grant atomically."""
        if not isinstance(task_id, str) or not codehub._ID_RE.fullmatch(task_id):
            raise CodehubBrokerError("invalid_task_id")
        if not isinstance(actor_id, str) or not actor_id.strip() or len(actor_id) > 128:
            raise CodehubBrokerError("invalid_task_actor")
        if status not in {"completed", "cancelled"}:
            raise CodehubBrokerError("invalid_task_terminal_status")
        now = _ts()
        with self.service._db() as db:
            db.execute("BEGIN IMMEDIATE")
            task = db.execute(
                "SELECT * FROM codehub_tasks WHERE task_id=?", (task_id,)
            ).fetchone()
            if task is None:
                raise CodehubBrokerError("task_not_found", 404)
            if task["status"] == status:
                return
            if task["status"] != "active":
                raise CodehubBrokerError("task_not_active", 409)
            active_invocation = db.execute(
                """
                SELECT 1 FROM codehub_tool_active_invocations
                WHERE grant_id IN (
                    SELECT grant_id FROM codehub_execution_grants
                    WHERE task_id=? AND status='issued'
                ) AND expires_at>?
                LIMIT 1
                """,
                (task_id, now),
            ).fetchone()
            if active_invocation:
                raise CodehubBrokerError("task_invocation_still_active", 409)
            grants = db.execute(
                """
                SELECT grant_id,envelope_json FROM codehub_execution_grants
                WHERE task_id=? AND status='issued'
                """,
                (task_id,),
            ).fetchall()
            for grant in grants:
                envelope = json.loads(grant["envelope_json"])
                envelope["status"] = "revoked"
                envelope["revoked_at"] = now
                envelope["decision_ref"] = "task_" + status
                platform_contracts.validate_record(
                    "execution_grant", envelope, schema_path=_SCHEMA_PATH
                )
                db.execute(
                    """
                    UPDATE codehub_execution_grants
                    SET status='revoked',revoked_at=?,envelope_json=?
                    WHERE grant_id=? AND status='issued'
                    """,
                    (now, _json(envelope), grant["grant_id"]),
                )
            db.execute(
                "UPDATE codehub_tasks SET status=?,updated_at=? WHERE task_id=? AND status='active'",
                (status, now, task_id),
            )
            self.service._record_event(db, task["project_id"], "AGENT_TASK_" + status.upper(), {
                "task_id": task_id,
                "actor_id": actor_id,
                "status": status,
                "revoked_grants": len(grants),
            })

    def execute(self, grant_token: str, tool_id: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(grant_token, str) or not 32 <= len(grant_token) <= 256:
            raise CodehubBrokerError("invalid_grant_token", 401)
        manifests = {item["tool_id"]: item for item in self.catalog()}
        manifest = manifests.get(tool_id) if isinstance(tool_id, str) else None
        if manifest is None:
            raise CodehubBrokerError("tool_not_found", 404)
        args = self._validate_arguments(manifest, arguments)
        encoded = _json(args).encode("utf-8")
        if len(encoded) > MAX_ARGUMENT_BYTES:
            raise CodehubBrokerError("tool_arguments_too_large", 413)
        operation_id = args.get("operation_id") if manifest["mutating"] else None
        if manifest["mutating"] and (
            not isinstance(operation_id, str) or not _IDEMPOTENCY_RE.fullmatch(operation_id)
        ):
            raise CodehubBrokerError("idempotency_key_required")
        invocation_id, arguments_hash = uuid.uuid4().hex, _sha(encoded)
        grant, envelope, reserved_bytes = self._reserve(
            grant_token, manifest, arguments_hash, invocation_id, operation_id, args
        )
        started, started_at = time.monotonic(), _ts()
        try:
            result = self._dispatch(tool_id, args, grant, envelope)
            result_bytes = _json(result).encode("utf-8")
            if len(result_bytes) > MAX_READ_BYTES + MAX_DIFF_BYTES + 16384:
                raise CodehubBrokerError("tool_output_too_large", 413)
            byte_count = self._bytes_for_result(tool_id, result)
            self._finish(grant, invocation_id, operation_id, tool_id, arguments_hash,
                         "succeeded", None, _sha(result_bytes), int((time.monotonic()-started)*1000), byte_count, reserved_bytes)
            return {"ok": True, "invocation_id": invocation_id, "tool_id": tool_id, "data": result}
        except codehub.CodehubError as exc:
            self._finish(grant, invocation_id, operation_id, tool_id, arguments_hash,
                         "failed", exc.code, None, int((time.monotonic()-started)*1000), 0, reserved_bytes)
            raise CodehubBrokerError(exc.code, exc.status, exc.detail) from None
        except Exception:
            self._finish(grant, invocation_id, operation_id, tool_id, arguments_hash,
                         "failed", "tool_execution_failed", None, int((time.monotonic()-started)*1000), 0, reserved_bytes)
            raise CodehubBrokerError("tool_execution_failed", 500) from None

    def _validate_arguments(self, manifest: dict[str, Any], arguments: Any) -> dict[str, Any]:
        if not isinstance(arguments, dict):
            raise CodehubBrokerError("tool_arguments_must_be_object")
        schema = manifest["input_schema"]
        props, required = schema.get("properties", {}), set(schema.get("required", []))
        if set(arguments) - set(props) or required - set(arguments):
            raise CodehubBrokerError("tool_arguments_schema_mismatch")
        for key, value in arguments.items():
            spec, expected = props[key], props[key].get("type")
            if expected == "string" and not isinstance(value, str):
                raise CodehubBrokerError("tool_argument_type_invalid")
            if expected == "integer" and type(value) is not int:
                raise CodehubBrokerError("tool_argument_type_invalid")
            if expected == "boolean" and type(value) is not bool:
                raise CodehubBrokerError("tool_argument_type_invalid")
            if expected == "array" and not isinstance(value, list):
                raise CodehubBrokerError("tool_argument_type_invalid")
            if isinstance(expected, list):
                if value is None and "null" in expected:
                    continue
                if "string" in expected and isinstance(value, str):
                    continue
                raise CodehubBrokerError("tool_argument_type_invalid")
            if isinstance(value, str):
                if len(value) < spec.get("minLength", 0) or len(value) > spec.get("maxLength", 10**9):
                    raise CodehubBrokerError("tool_argument_length_invalid")
            if key == "expected_sha256" and value is not None and not _SHA256_RE.fullmatch(value):
                raise CodehubBrokerError("invalid_expected_sha256")
            if key == "operation_id" and not _IDEMPOTENCY_RE.fullmatch(value):
                raise CodehubBrokerError("invalid_idempotency_key")
            if key == "paths" and (
                not 1 <= len(value) <= 100 or any(not isinstance(item, str) for item in value)
            ):
                raise CodehubBrokerError("invalid_stage_paths")
        return dict(arguments)

    def _reservation_bytes(self, manifest: dict[str, Any], arguments: dict[str, Any]) -> int:
        tool_id = manifest["tool_id"]
        if tool_id == "codehub.read_file":
            return int(arguments.get("max_bytes", MAX_READ_BYTES))
        if tool_id == "codehub.get_diff":
            return MAX_DIFF_BYTES
        if tool_id == "codehub.write_file":
            return len(arguments["content"].encode("utf-8"))
        return 0

    def _reserve(
        self, token: str, manifest: dict[str, Any], arguments_hash: str,
        invocation_id: str, operation_id: str | None, arguments: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any], int]:
        token_hash = _sha(token.encode("utf-8"))
        reservation_bytes = self._reservation_bytes(manifest, arguments)
        now = _now()
        expires_at = _ts(now + dt.timedelta(milliseconds=int(manifest["timeout_ms"]) + 5000))
        with self.service._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM codehub_execution_grants WHERE token_sha256=?", (token_hash,)
            ).fetchone()
            if row is None or not hmac.compare_digest(row["token_sha256"], token_hash):
                raise CodehubBrokerError("grant_not_found_or_invalid", 401)
            if row["status"] != "issued":
                raise CodehubBrokerError("grant_not_active", 403)
            envelope = json.loads(row["envelope_json"])
            platform_contracts.validate_record("execution_grant", envelope, schema_path=_SCHEMA_PATH)
            if envelope["status"] != "issued" or envelope["policy_revision"] != self.policy_revision:
                raise CodehubBrokerError("grant_policy_mismatch", 403)
            if now >= _parse_ts(row["expires_at"]):
                raise CodehubBrokerError("grant_expired", 403)
            elapsed = int((now - _parse_ts(row["issued_at"])).total_seconds() * 1000)
            if elapsed > envelope["constraints"]["max_duration_ms"]:
                raise CodehubBrokerError("grant_duration_exceeded", 403)
            allowed = {item["tool_id"] for item in envelope["operations"] if item["operation"] == "execute"}
            if manifest["tool_id"] not in allowed:
                raise CodehubBrokerError("tool_not_granted", 403)
            if not set(manifest["required_capabilities"]).issubset(set(envelope["capabilities"])):
                raise CodehubBrokerError("capability_not_granted", 403)

            # Expired leases recover reservations left by a process crash.
            expired = db.execute(
                "SELECT invocation_id,reserved_bytes FROM codehub_tool_active_invocations "
                "WHERE grant_id=? AND expires_at<=?",
                (row["grant_id"], _ts(now)),
            ).fetchall()
            for lease in expired:
                db.execute(
                    "UPDATE codehub_execution_grants SET bytes_reserved=MAX(0,bytes_reserved-?) WHERE grant_id=?",
                    (lease["reserved_bytes"], row["grant_id"]),
                )
                db.execute(
                    "DELETE FROM codehub_tool_active_invocations WHERE invocation_id=?",
                    (lease["invocation_id"],),
                )

            # Refresh counters after expired lease cleanup; the initial row
            # snapshot predates the transactional reservation recovery above.
            row = db.execute(
                "SELECT * FROM codehub_execution_grants WHERE grant_id=?", (row["grant_id"],)
            ).fetchone()
            active_count = db.execute(
                "SELECT COUNT(*) FROM codehub_tool_active_invocations WHERE grant_id=? AND tool_id=?",
                (row["grant_id"], manifest["tool_id"]),
            ).fetchone()[0]
            concurrency_limit = int(manifest["resource_limits"].get("max_concurrency", 1))
            if active_count >= concurrency_limit:
                raise CodehubBrokerError("tool_concurrency_limit", 429)
            if row["bytes_used"] + row["bytes_reserved"] + reservation_bytes > row["max_bytes"]:
                raise CodehubBrokerError("grant_byte_budget_exceeded", 429)
            if row["calls_used"] >= row["max_calls"]:
                raise CodehubBrokerError("grant_call_budget_exceeded", 429)

            if operation_id:
                previous = db.execute(
                    "SELECT * FROM codehub_tool_operations WHERE grant_id=? AND operation_id=?",
                    (row["grant_id"], operation_id),
                ).fetchone()
                if previous:
                    if previous["tool_id"] != manifest["tool_id"] or previous["arguments_sha256"] != arguments_hash:
                        raise CodehubBrokerError("idempotency_key_reused_with_different_request", 409)
                    raise CodehubBrokerError("operation_already_processed", 409)
                db.execute(
                    """INSERT INTO codehub_tool_operations
                       (grant_id,operation_id,tool_id,arguments_sha256,status,created_at,updated_at)
                       VALUES(?,?,?,?, 'started', ?, ?)""",
                    (row["grant_id"], operation_id, manifest["tool_id"], arguments_hash, _ts(), _ts()),
                )

            updated = db.execute(
                """UPDATE codehub_execution_grants
                   SET calls_used=calls_used+1,bytes_reserved=bytes_reserved+?
                   WHERE grant_id=? AND status='issued' AND calls_used<max_calls
                     AND bytes_used+bytes_reserved+?<=max_bytes""",
                (reservation_bytes, row["grant_id"], reservation_bytes),
            )
            if updated.rowcount != 1:
                raise CodehubBrokerError("grant_budget_or_call_limit_exceeded", 429)

            db.execute(
                """INSERT INTO codehub_tool_invocations(
                    invocation_id,phase,grant_id,task_id,project_id,actor_id,tool_id,
                    operation_id,arguments_sha256,status_code,started_at,created_at
                ) VALUES(?,'started',?,?,?,?,?,?,?,?,?,?)""",
                (invocation_id, row["grant_id"], row["task_id"], row["project_id"],
                 envelope["subject"]["principal_id"], manifest["tool_id"], operation_id,
                 arguments_hash, "accepted", _ts(), _ts()),
            )
            db.execute(
                """INSERT INTO codehub_tool_active_invocations(
                    invocation_id,grant_id,tool_id,reserved_bytes,expires_at
                ) VALUES(?,?,?,?,?)""",
                (invocation_id, row["grant_id"], manifest["tool_id"], reservation_bytes, expires_at),
            )
            grant = dict(row)

        try:
            self._workspace(grant, envelope)
        except codehub.CodehubError as exc:
            with self.service._db() as db:
                db.execute(
                    """INSERT INTO codehub_tool_invocations(
                        invocation_id,phase,grant_id,task_id,project_id,actor_id,tool_id,
                        operation_id,arguments_sha256,status_code,started_at,finished_at,created_at
                    ) VALUES(?,'blocked',?,?,?,?,?,?,?,?,?,?,?)""",
                    (invocation_id, grant["grant_id"], grant["task_id"], grant["project_id"],
                     envelope["subject"]["principal_id"], manifest["tool_id"], operation_id,
                     arguments_hash, exc.code, _ts(), _ts(), _ts()),
                )
                db.execute(
                    "UPDATE codehub_execution_grants SET bytes_reserved=MAX(0,bytes_reserved-?) WHERE grant_id=?",
                    (reservation_bytes, grant["grant_id"]),
                )
                db.execute(
                    "DELETE FROM codehub_tool_active_invocations WHERE invocation_id=?",
                    (invocation_id,),
                )
                if operation_id:
                    db.execute(
                        "UPDATE codehub_tool_operations SET status='failed',updated_at=? WHERE grant_id=? AND operation_id=?",
                        (_ts(), grant["grant_id"], operation_id),
                    )
            raise
        return grant, envelope, reservation_bytes

    def _workspace(self, grant: dict[str, Any], envelope: dict[str, Any]) -> tuple[Path, dict[str, Any]]:
        with self.service._db() as db:
            task = db.execute(
                "SELECT * FROM codehub_tasks WHERE task_id=? AND project_id=? AND worktree_id=?",
                (grant["task_id"], grant["project_id"], grant["worktree_id"]),
            ).fetchone()
        if task is None or task["status"] != "active":
            raise CodehubBrokerError("task_not_active", 403)
        _, root, workspace = self.service._workspace_root(grant["project_id"], grant["worktree_id"])
        if workspace is None or workspace["purpose"] != "development":
            raise CodehubBrokerError("development_worktree_required", 403)
        branch = self.service._text(root, "branch", "--show-current")
        head = self.service._text(root, "rev-parse", "HEAD")
        if branch in {"main", "master"} or branch != task["branch_name"] or branch != workspace["branch_name"]:
            raise CodehubBrokerError("protected_or_unbound_branch", 403)
        if head != task["current_head"] or head != envelope["snapshot_id"]:
            raise CodehubBrokerError("stale_workspace_head", 409)
        return root, dict(task)

    def _dispatch(self, tool_id: str, args: dict[str, Any], grant: dict[str, Any], envelope: dict[str, Any]) -> dict[str, Any]:
        root, _ = self._workspace(grant, envelope)
        if tool_id == "codehub.project_status":
            current = self.service.project(grant["project_id"], grant["worktree_id"])
            return {
                "project_id": grant["project_id"], "project_name": current["project"]["name"],
                "worktree_id": grant["worktree_id"], "branch": current["workspace"]["branch_name"],
                "head": current["git"]["head"], "status": current["git"]["status"],
                "changes": current["git"]["changes"][:100],
                "changes_truncated": current["git"]["changes_truncated"],
            }
        if tool_id == "codehub.list_files":
            return self._list_files(root, args)
        if tool_id == "codehub.read_file":
            return self._read_file(root, args)
        if tool_id == "codehub.get_diff":
            return self._diff(root)
        if tool_id == "codehub.write_file":
            return self._write_file(root, args)
        if tool_id == "codehub.stage_paths":
            return self._stage(grant, root, args)
        if tool_id == "codehub.create_commit":
            result = self._commit(grant, root, args)
            self._after_commit(grant, result["commit"]["sha"])
            return result
        raise CodehubBrokerError("tool_not_implemented", 501)

    def _open_dir(self, root: Path, parts: tuple[str, ...] = ()) -> int:
        flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(root, flags)
        device = os.fstat(fd).st_dev
        try:
            for part in parts:
                child = os.open(part, flags, dir_fd=fd)
                if os.fstat(child).st_dev != device:
                    os.close(child)
                    raise CodehubBrokerError("mount_point_traversal_blocked", 403)
                os.close(fd)
                fd = child
            return fd
        except Exception:
            os.close(fd)
            raise

    def _open_parent(self, root: Path, parts: tuple[str, ...]) -> tuple[int, str]:
        if not parts:
            raise CodehubBrokerError("invalid_relative_path")
        return self._open_dir(root, parts[:-1]), parts[-1]

    def _list_files(self, root: Path, args: dict[str, Any]) -> dict[str, Any]:
        path = args.get("path")
        parts = _parts(path) if path else ()
        limit = args.get("limit", MAX_LIST_ENTRIES)
        if type(limit) is not int or not 1 <= limit <= MAX_LIST_ENTRIES:
            raise CodehubBrokerError("invalid_list_limit")
        fd = self._open_dir(root, parts)
        try:
            items = []
            for name in sorted(os.listdir(fd), key=lambda value: value.casefold()):
                if name.casefold() in {".git", ".codehub"} or _sensitive((name,)):
                    continue
                try:
                    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
                except OSError:
                    continue
                if stat.S_ISLNK(info.st_mode):
                    continue
                if stat.S_ISDIR(info.st_mode):
                    kind, size = "directory", None
                elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                    kind, size = "file", info.st_size
                else:
                    continue
                items.append({"name": name, "kind": kind, "size_bytes": size})
                if len(items) >= limit:
                    break
            return {"path": "/".join(parts), "entries": items, "limit": limit}
        finally:
            os.close(fd)

    def _read_file(self, root: Path, args: dict[str, Any]) -> dict[str, Any]:
        parts = _parts(args["path"])
        limit = args.get("max_bytes", MAX_READ_BYTES)
        if type(limit) is not int or not 1 <= limit <= MAX_READ_BYTES:
            raise CodehubBrokerError("invalid_read_limit")
        parent, name = self._open_parent(root, parts)
        fd = None
        try:
            fd = os.open(name, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0), dir_fd=parent)
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                raise CodehubBrokerError("regular_single_link_file_required", 403)
            if before.st_size > limit:
                raise CodehubBrokerError("file_read_limit_exceeded", 413)
            data = bytearray()
            while len(data) <= limit:
                chunk = os.read(fd, min(65536, limit + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
            after = os.fstat(fd)
            if len(data) > limit:
                raise CodehubBrokerError("file_read_limit_exceeded", 413)
            if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns
            ):
                raise CodehubBrokerError("file_changed_during_read", 409)
            try:
                content = bytes(data).decode("utf-8")
            except UnicodeDecodeError:
                raise CodehubBrokerError("file_not_utf8", 415) from None
            return {"path": "/".join(parts), "content": content, "sha256": _sha(bytes(data)),
                    "size_bytes": len(data), "head": self.service._text(root, "rev-parse", "HEAD")}
        except OSError:
            raise CodehubBrokerError("file_unavailable_or_symlink", 403) from None
        finally:
            if fd is not None:
                os.close(fd)
            os.close(parent)

    def _diff(self, root: Path) -> dict[str, Any]:
        def names(staged: bool) -> list[str]:
            args = ["diff", "--no-ext-diff", "--no-textconv", "--name-only", "-z"]
            if staged:
                args.append("--cached")
            raw = self.service._run_git(root, args).stdout
            values = []
            for item in raw.split(b"\0"):
                if not item:
                    continue
                try:
                    values.append("/".join(_parts(item.decode("utf-8"))))
                except (UnicodeDecodeError, CodehubBrokerError):
                    continue
            return values[:100]

        staged_paths, unstaged_paths = names(True), names(False)
        def read(paths: list[str], staged: bool) -> bytes:
            if not paths:
                return b""
            command = ["diff", "--no-ext-diff", "--no-textconv", "--no-color"]
            if staged:
                command.append("--cached")
            command.extend(["--", *paths])
            return self.service._run_git(root, command).stdout

        combined = b"=== STAGED ===\n" + read(staged_paths, True) + b"\n=== UNSTAGED ===\n" + read(unstaged_paths, False)
        truncated = len(combined) > MAX_DIFF_BYTES
        bounded = combined[:MAX_DIFF_BYTES]
        return {"diff": bounded.decode("utf-8", "replace"), "sha256": _sha(bounded),
                "size_bytes": len(bounded), "truncated": truncated,
                "staged_paths": staged_paths, "unstaged_paths": unstaged_paths}

    @contextlib.contextmanager
    def _write_lock(self, root: Path, parts: tuple[str, ...]):
        """Serialize Codehub writes to the same repository path across processes."""
        lock_root = self.service.write_locks_root
        if lock_root.is_symlink():
            raise CodehubBrokerError("write_lock_directory_symlink_rejected", 500)
        lock_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        key = _sha((str(root.resolve(strict=True)) + "\\0" + "/".join(parts)).encode("utf-8"))
        lock_path = lock_root / (key + ".lock")
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        descriptor = os.open(lock_path, flags, 0o600)
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise CodehubBrokerError("write_lock_file_invalid", 500)
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)

    def _write_file(self, root: Path, args: dict[str, Any]) -> dict[str, Any]:
        parts = _parts(args["path"])
        data = args["content"].encode("utf-8")
        if len(data) > MAX_WRITE_BYTES:
            raise CodehubBrokerError("file_write_limit_exceeded", 413)
        expected, create_only = args["expected_sha256"], args["must_not_exist"]
        if type(create_only) is not bool or create_only == (expected is not None):
            raise CodehubBrokerError("exactly_one_file_precondition_required")
        parent, name = self._open_parent(root, parts)
        temp = ".codehub-write-" + uuid.uuid4().hex
        temp_fd = None

        def read_and_verify(expected_info: os.stat_result) -> bytes:
            fd = None
            try:
                fd = os.open(name, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0), dir_fd=parent)
                before = os.fstat(fd)
                identity = (expected_info.st_dev, expected_info.st_ino, expected_info.st_size,
                            expected_info.st_mtime_ns, expected_info.st_ctime_ns)
                observed = (before.st_dev, before.st_ino, before.st_size,
                            before.st_mtime_ns, before.st_ctime_ns)
                if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or observed != identity:
                    raise CodehubBrokerError("file_changed_before_replace", 409)
                chunks = bytearray()
                while True:
                    chunk = os.read(fd, 65536)
                    if not chunk:
                        break
                    chunks.extend(chunk)
                    if len(chunks) > MAX_WRITE_BYTES * 4:
                        raise CodehubBrokerError("file_replace_limit_exceeded", 413)
                after = os.fstat(fd)
                final = (after.st_dev, after.st_ino, after.st_size,
                         after.st_mtime_ns, after.st_ctime_ns)
                if final != observed or len(chunks) != after.st_size:
                    raise CodehubBrokerError("file_changed_before_replace", 409)
                return bytes(chunks)
            except OSError:
                raise CodehubBrokerError("file_changed_before_replace", 409) from None
            finally:
                if fd is not None:
                    os.close(fd)

        try:
            with self._write_lock(root, parts):
                try:
                    info = os.stat(name, dir_fd=parent, follow_symlinks=False)
                except FileNotFoundError:
                    info = None
                if create_only and info is not None:
                    raise CodehubBrokerError("file_already_exists", 409)
                if not create_only:
                    if info is None or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                        raise CodehubBrokerError("replace_regular_file_required", 409)
                    old = read_and_verify(info)
                    if not hmac.compare_digest(_sha(old), expected):
                        raise CodehubBrokerError("stale_file_version", 409)
                    mode = stat.S_IMODE(info.st_mode) & 0o777
                else:
                    mode = 0o600

                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
                temp_fd = os.open(temp, flags, mode or 0o600, dir_fd=parent)
                view = memoryview(data)
                while view:
                    written = os.write(temp_fd, view)
                    if written <= 0:
                        raise CodehubBrokerError("file_write_failed", 409)
                    view = view[written:]
                os.fsync(temp_fd)
                os.close(temp_fd)
                temp_fd = None

                if create_only:
                    # Atomic no-overwrite creation; concurrent creation fails closed.
                    os.link(temp, name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
                    os.unlink(temp, dir_fd=parent)
                else:
                    latest = os.stat(name, dir_fd=parent, follow_symlinks=False)
                    latest_identity = (latest.st_dev, latest.st_ino, latest.st_size,
                                       latest.st_mtime_ns, latest.st_ctime_ns)
                    original_identity = (info.st_dev, info.st_ino, info.st_size,
                                         info.st_mtime_ns, info.st_ctime_ns)
                    if latest_identity != original_identity:
                        raise CodehubBrokerError("file_changed_before_replace", 409)
                    latest_bytes = read_and_verify(info)
                    if not hmac.compare_digest(_sha(latest_bytes), expected):
                        raise CodehubBrokerError("stale_file_version", 409)
                    os.replace(temp, name, src_dir_fd=parent, dst_dir_fd=parent)

                os.fsync(parent)
                return {"path": "/".join(parts), "changed": True, "sha256": _sha(data), "size_bytes": len(data)}
        except FileExistsError:
            raise CodehubBrokerError("file_already_exists", 409) from None
        except OSError:
            raise CodehubBrokerError("file_write_failed", 409) from None
        finally:
            if temp_fd is not None:
                os.close(temp_fd)
            try:
                os.unlink(temp, dir_fd=parent)
            except OSError:
                pass
            os.close(parent)

    def _stage(self, grant: dict[str, Any], root: Path, args: dict[str, Any]) -> dict[str, Any]:
        paths = args["paths"]
        if not isinstance(paths, list) or not 1 <= len(paths) <= 100 or len(set(paths)) != len(paths):
            raise CodehubBrokerError("invalid_stage_paths")
        cached = self.service._run_git(root, ["diff", "--cached", "--quiet"], accepted=(0, 1))
        if cached.returncode != 0:
            raise CodehubBrokerError("index_must_be_clean_before_agent_stage", 409)
        safe_paths = []
        for value in paths:
            parts = _parts(value)
            parent, name = self._open_parent(root, parts)
            try:
                info = os.stat(name, dir_fd=parent, follow_symlinks=False)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise CodehubBrokerError("stage_regular_single_link_file_required", 403)
            except OSError:
                raise CodehubBrokerError("stage_file_unavailable", 404) from None
            finally:
                os.close(parent)
            safe_paths.append("/".join(parts))
        result = self.service.stage_paths(grant["project_id"], safe_paths, grant["worktree_id"])
        return {"staged_paths": safe_paths, "head": self.service._text(root, "rev-parse", "HEAD"),
                "status": result["git"]["status"]}

    def _commit(self, grant: dict[str, Any], root: Path, args: dict[str, Any]) -> dict[str, Any]:
        raw = self.service._run_git(root, ["diff", "--cached", "--name-only", "-z"]).stdout
        staged = []
        for item in raw.split(b"\0"):
            if not item:
                continue
            try:
                parts = _parts(item.decode("utf-8"))
            except (UnicodeDecodeError, CodehubBrokerError):
                raise CodehubBrokerError("staged_path_not_allowed", 403) from None
            parent, name = self._open_parent(root, parts)
            try:
                info = os.stat(name, dir_fd=parent, follow_symlinks=False)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise CodehubBrokerError("staged_non_regular_file_blocked", 403)
            except OSError:
                raise CodehubBrokerError("staged_deletion_not_enabled", 403) from None
            finally:
                os.close(parent)
            staged.append("/".join(parts))
        if not staged:
            raise CodehubBrokerError("nothing_staged_for_commit", 409)
        result = self.service.create_commit(grant["project_id"], args["message"].strip(), grant["worktree_id"])
        return {"commit": result["commit"], "hooks_executed": False}

    def _after_commit(self, grant: dict[str, Any], new_head: str) -> None:
        now = _ts()
        with self.service._db() as db:
            db.execute(
                "UPDATE codehub_tasks SET current_head=?,updated_at=? WHERE task_id=? AND status='active'",
                (new_head, now, grant["task_id"]),
            )
            row = db.execute(
                "SELECT envelope_json FROM codehub_execution_grants WHERE grant_id=?", (grant["grant_id"],)
            ).fetchone()
            if row:
                envelope = json.loads(row["envelope_json"])
                envelope["status"] = "revoked"
                envelope["revoked_at"] = now
                envelope["decision_ref"] = "commit_created_refresh_required"
                platform_contracts.validate_record("execution_grant", envelope, schema_path=_SCHEMA_PATH)
                db.execute(
                    "UPDATE codehub_execution_grants SET status='revoked',revoked_at=?,envelope_json=? WHERE grant_id=? AND status='issued'",
                    (now, _json(envelope), grant["grant_id"]),
                )
            self.service._record_event(db, grant["project_id"], "TASK_HEAD_ADVANCED", {
                "task_id": grant["task_id"], "head": new_head, "old_grant_revoked": True,
            })

    def _bytes_for_result(self, tool_id: str, result: dict[str, Any]) -> int:
        if tool_id in {"codehub.read_file", "codehub.write_file", "codehub.get_diff"}:
            return int(result.get("size_bytes", 0))
        return 0

    def _finish(
        self, grant: dict[str, Any], invocation_id: str, operation_id: str | None,
        tool_id: str, arguments_hash: str, phase: str, error_code: str | None,
        result_hash: str | None, duration_ms: int, byte_count: int, reserved_bytes: int,
    ) -> None:
        with self.service._db() as db:
            db.execute(
                "UPDATE codehub_execution_grants SET bytes_reserved=MAX(0,bytes_reserved-?),bytes_used=bytes_used+? WHERE grant_id=?",
                (reserved_bytes, byte_count, grant["grant_id"]),
            )
            db.execute(
                "DELETE FROM codehub_tool_active_invocations WHERE invocation_id=?",
                (invocation_id,),
            )
            db.execute(
                """INSERT INTO codehub_tool_invocations(
                    invocation_id,phase,grant_id,task_id,project_id,actor_id,tool_id,
                    operation_id,arguments_sha256,status_code,result_sha256,started_at,
                    finished_at,duration_ms,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (invocation_id, phase, grant["grant_id"], grant["task_id"], grant["project_id"],
                 json.loads(grant["envelope_json"])["subject"]["principal_id"], tool_id,
                 operation_id, arguments_hash, error_code or "ok", result_hash,
                 _ts(), _ts(), max(0, duration_ms), _ts()),
            )
            if operation_id:
                db.execute(
                    "UPDATE codehub_tool_operations SET status=?,updated_at=? WHERE grant_id=? AND operation_id=?",
                    (phase, _ts(), grant["grant_id"], operation_id),
                )
            self.service._record_event(db, grant["project_id"], "TOOL_INVOCATION_" + phase.upper(), {
                "invocation_id": invocation_id, "grant_id": grant["grant_id"],
                "task_id": grant["task_id"], "tool_id": tool_id,
                "status_code": error_code or "ok", "duration_ms": max(0, duration_ms),
                "result_sha256": result_hash,
            })

    def _bytes_for_result(self, tool_id: str, result: dict[str, Any]) -> int:
        if tool_id in {"codehub.read_file", "codehub.write_file", "codehub.get_diff"}:
            return int(result.get("size_bytes", 0))
        return 0
