#!/usr/bin/env python3
"""Git-native project registry, worktrees and recovery for the local Codehub UI.

Codehub is deliberately separate from ArtifactWorkspace and from the read-only
Browser–Repository Bridge. Mutations are exposed only to the local UI through
explicit, fixed operations; no generic shell or model-facing tool is provided.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import tempfile
import threading
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, Iterator

SCHEMA_VERSION = 2
MAX_GIT_OUTPUT_BYTES = 2 * 1024 * 1024
MAX_REQUEST_PATHS = 100
MAX_UNTRACKED_FILES = 500
MAX_UNTRACKED_FILE_BYTES = 20 * 1024 * 1024
MAX_UNTRACKED_TOTAL_BYTES = 100 * 1024 * 1024
MAX_CHECKPOINT_ARCHIVE_BYTES = 120 * 1024 * 1024
GIT_TIMEOUT_SECONDS = 20
WRITE_TIMEOUT_SECONDS = 60
_ID_RE = re.compile(r"^[a-f0-9]{32}$")
_BRANCH_RE = re.compile(r"^[^\x00-\x20\x7f]{1,240}$")
_DB_LOCK = threading.RLock()


class CodehubError(RuntimeError):
    def __init__(self, code: str, status: int = 400, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.status = status
        self.detail = detail[:300]


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _safe_relative(value: str) -> PurePosixPath:
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise CodehubError("invalid_relative_path")
    if "\x00" in value or "\\" in value:
        raise CodehubError("invalid_relative_path")
    raw_parts = value.split("/")
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in raw_parts):
        raise CodehubError("invalid_relative_path")
    if path.parts and re.match(r"^[A-Za-z]:", path.parts[0]):
        raise CodehubError("invalid_relative_path")
    return path


class Codehub:
    """Manages explicitly registered Git checkouts and Codehub-owned worktrees."""

    def __init__(self, ai_root: str | Path) -> None:
        self.ai_root = Path(ai_root).expanduser()
        self.state_root = self.ai_root / "Agents" / "ialocal-agent" / "state" / "codehub"
        self.database_path = self.state_root / "codehub.sqlite3"
        self.worktrees_root = self.state_root / "worktrees"
        self.checkpoints_root = self.state_root / "checkpoints"
        self.write_locks_root = self.state_root / "write-locks"
        self._prepare_storage()
        self._initialize_database()

    def _prepare_storage(self) -> None:
        self.ai_root.mkdir(parents=True, exist_ok=True)
        for directory in (self.state_root, self.worktrees_root, self.checkpoints_root, self.write_locks_root):
            if directory.is_symlink():
                raise CodehubError("codehub_storage_symlink_rejected", 500)
            directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            if not directory.is_dir():
                raise CodehubError("codehub_storage_invalid", 500)
            os.chmod(directory, 0o700)
        if self.database_path.is_symlink():
            raise CodehubError("codehub_database_symlink_rejected", 500)
        if self.database_path.exists():
            info = self.database_path.stat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise CodehubError("codehub_database_invalid", 500)
            os.chmod(self.database_path, 0o600)
        else:
            descriptor = os.open(
                self.database_path,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
            os.close(descriptor)

    @contextlib.contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        with _DB_LOCK:
            connection = sqlite3.connect(self.database_path, timeout=5.0)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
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
                raise CodehubError("codehub_database_newer_than_runtime", 500)
            if version == 0:
                db.executescript(
                    """
                    CREATE TABLE projects (
                        project_id TEXT PRIMARY KEY,
                        name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 180),
                        root_path TEXT NOT NULL UNIQUE,
                        created_at TEXT NOT NULL,
                        last_opened_at TEXT NOT NULL
                    );
                    CREATE TABLE worktrees (
                        worktree_id TEXT PRIMARY KEY,
                        project_id TEXT NOT NULL REFERENCES projects(project_id),
                        path TEXT NOT NULL UNIQUE,
                        branch_name TEXT NOT NULL DEFAULT '',
                        base_sha TEXT NOT NULL,
                        purpose TEXT NOT NULL CHECK(purpose IN ('development','recovery')),
                        created_at TEXT NOT NULL,
                        checkpoint_id TEXT
                    );
                    CREATE TABLE checkpoints (
                        checkpoint_id TEXT PRIMARY KEY,
                        project_id TEXT NOT NULL REFERENCES projects(project_id),
                        worktree_id TEXT,
                        base_sha TEXT NOT NULL,
                        branch_name TEXT NOT NULL DEFAULT '',
                        directory TEXT NOT NULL UNIQUE,
                        staged_sha256 TEXT NOT NULL,
                        unstaged_sha256 TEXT NOT NULL,
                        untracked_sha256 TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    CREATE TABLE events (
                        event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_id TEXT REFERENCES projects(project_id),
                        event_type TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    CREATE TRIGGER events_no_update BEFORE UPDATE ON events
                    BEGIN SELECT RAISE(ABORT, 'codehub_events_are_append_only'); END;
                    CREATE TRIGGER events_no_delete BEFORE DELETE ON events
                    BEGIN SELECT RAISE(ABORT, 'codehub_events_are_append_only'); END;
                    PRAGMA user_version = 2;
                    """
                )
            elif version == 1:
                db.execute("ALTER TABLE checkpoints ADD COLUMN worktree_id TEXT")
                db.execute("PRAGMA user_version = 2")

    def _git_path(self) -> str:
        executable = shutil.which("git")
        if not executable:
            raise CodehubError("git_not_installed", 503)
        return executable

    def _git_filter_override_args(self, root: Path) -> list[str]:
        """Disable ambient Git filter drivers without discarding benign user config."""
        env = os.environ.copy()
        allowed_git_environment = {"GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_TERMINAL_PROMPT"}
        for key in tuple(env):
            if key.startswith("GIT_") and key not in allowed_git_environment:
                env.pop(key, None)
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["LC_ALL"] = "C.UTF-8"
        try:
            configured = subprocess.run(
                [
                    self._git_path(), "-C", str(root), "config",
                    "--show-origin", "--null", "--name-only", "--get-regexp", r"^filter\.",
                ],
                capture_output=True,
                timeout=min(GIT_TIMEOUT_SECONDS, 5),
                check=False,
                shell=False,
                env=env,
            )
        except subprocess.TimeoutExpired:
            raise CodehubError("git_filter_config_inspection_timeout", 504) from None
        except OSError:
            raise CodehubError("git_filter_config_inspection_failed", 503) from None
        if len(configured.stdout) > MAX_GIT_OUTPUT_BYTES or len(configured.stderr) > MAX_GIT_OUTPUT_BYTES:
            raise CodehubError("git_filter_config_output_limit", 413)
        if configured.returncode not in (0, 1):
            raise CodehubError("git_filter_config_inspection_failed", 503)
        records = configured.stdout.split(b"\0")
        if records and records[-1] == b"":
            records.pop()
        if len(records) % 2:
            raise CodehubError("git_filter_config_parse_failed", 503)
        drivers: set[str] = set()
        for key_bytes in records[1::2]:
            try:
                key = key_bytes.decode("utf-8")
            except UnicodeDecodeError:
                raise CodehubError("git_filter_config_parse_failed", 503) from None
            if not key.casefold().startswith("filter."):
                continue
            driver, separator, setting = key[7:].rpartition(".")
            if not separator or not driver or setting.casefold() not in {"clean", "smudge", "process", "required"}:
                continue
            if any(ord(char) < 32 or ord(char) == 127 for char in driver):
                raise CodehubError("git_filter_config_parse_failed", 503)
            drivers.add(driver)
        overrides: list[str] = []
        for driver in sorted(drivers):
            overrides.extend([
                "-c", f"filter.{driver}.clean=",
                "-c", f"filter.{driver}.smudge=",
                "-c", f"filter.{driver}.process=",
                "-c", f"filter.{driver}.required=false",
            ])
        return overrides

    def _run_git(
        self,
        root: Path,
        args: list[str],
        *,
        input_bytes: bytes | None = None,
        timeout: int = GIT_TIMEOUT_SECONDS,
        accepted: tuple[int, ...] = (0,),
        output_limit: int = MAX_GIT_OUTPUT_BYTES,
    ) -> subprocess.CompletedProcess[bytes]:
        if not isinstance(args, list) or not args or any(not isinstance(arg, str) or "\x00" in arg for arg in args):
            raise CodehubError("invalid_git_operation")
        if type(output_limit) is not int or not MAX_GIT_OUTPUT_BYTES <= output_limit <= 32 * 1024 * 1024:
            raise CodehubError("invalid_git_output_limit")
        env = os.environ.copy()
        # Inherited repository/index/object overrides could redirect a fixed
        # Git command away from the explicitly registered checkout.
        allowed_git_environment = {
            "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM",
            "GIT_TERMINAL_PROMPT", "GIT_OPTIONAL_LOCKS",
        }
        for key in tuple(env):
            if key.startswith("GIT_") and key not in allowed_git_environment:
                env.pop(key, None)
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["GIT_OPTIONAL_LOCKS"] = "0"
        env["LC_ALL"] = "C.UTF-8"
        filter_overrides = self._git_filter_override_args(root)
        try:
            result = subprocess.run(
                [
                    self._git_path(),
                    "-c", "core.hooksPath=" + os.devnull,
                    "-c", "core.fsmonitor=false",
                    *filter_overrides,
                    "-C", str(root),
                    *args,
                ],
                input=input_bytes,
                capture_output=True,
                timeout=timeout,
                check=False,
                shell=False,
                env=env,
            )
        except subprocess.TimeoutExpired:
            raise CodehubError("git_operation_timeout", 504) from None
        except OSError:
            raise CodehubError("git_execution_failed", 503) from None
        if len(result.stdout) > output_limit or len(result.stderr) > output_limit:
            raise CodehubError("git_output_limit_exceeded", 413)
        if result.returncode not in accepted:
            detail = result.stderr.decode("utf-8", "replace").strip()
            raise CodehubError("git_operation_failed", 409, detail)
        return result

    def _text(self, root: Path, *args: str, timeout: int = GIT_TIMEOUT_SECONDS) -> str:
        return self._run_git(root, list(args), timeout=timeout).stdout.decode("utf-8", "replace").strip()

    def status(self) -> dict[str, Any]:
        executable = shutil.which("git")
        if not executable:
            return {"available": False, "version": None, "storage": str(self.state_root)}
        try:
            version = subprocess.run(
                [executable, "--version"], capture_output=True, timeout=5, check=False,
                shell=False, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
            )
            text = version.stdout.decode("utf-8", "replace").strip() if version.returncode == 0 else None
        except (OSError, subprocess.TimeoutExpired):
            text = None
        return {"available": bool(text), "version": text, "storage": str(self.state_root)}

    def create_repository(
        self, parent_path: str, name: str, initial_branch: str = "main"
    ) -> dict[str, Any]:
        """Create and register a new local Git repository with a small initial commit.

        The parent directory must already exist. The repository directory is
        created exclusively, initialized without user/system Git templates,
        and bootstrapped with README.md so Codehub has a valid HEAD to bind to.
        """
        if (
            not isinstance(parent_path, str)
            or not parent_path
            or len(parent_path) > 4096
            or "\x00" in parent_path
        ):
            raise CodehubError("invalid_repository_parent")
        requested_parent = Path(parent_path).expanduser()
        if not requested_parent.is_absolute():
            raise CodehubError("repository_parent_must_be_absolute")
        try:
            canonical_parent = requested_parent.resolve(strict=True)
        except OSError:
            raise CodehubError("repository_parent_not_found", 404) from None
        if not canonical_parent.is_dir():
            raise CodehubError("repository_parent_not_directory", 400)

        if (
            not isinstance(name, str)
            or not name
            or len(name) > 180
            or name != name.strip()
            or name in {".", "..", ".git", ".codehub"}
            or any(char in name for char in ("/", "\\", "\x00"))
            or any(ord(char) < 32 or ord(char) == 127 for char in name)
        ):
            raise CodehubError("invalid_repository_name")
        if not isinstance(initial_branch, str) or not _BRANCH_RE.fullmatch(initial_branch):
            raise CodehubError("invalid_initial_branch")
        self._run_git(
            canonical_parent, ["check-ref-format", "--branch", initial_branch]
        )

        parent_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
        try:
            parent_fd = os.open(canonical_parent, parent_flags)
        except OSError:
            raise CodehubError("repository_parent_unavailable", 409) from None

        repository_path = canonical_parent / name
        created_identity: tuple[int, int] | None = None
        try:
            try:
                os.mkdir(name, mode=0o700, dir_fd=parent_fd)
            except FileExistsError:
                raise CodehubError("repository_path_already_exists", 409) from None
            created = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
            if not stat.S_ISDIR(created.st_mode):
                raise CodehubError("repository_directory_creation_failed", 500)
            created_identity = (created.st_dev, created.st_ino)
            os.chmod(name, 0o700, dir_fd=parent_fd, follow_symlinks=False)

            self._run_git(
                canonical_parent,
                [
                    "init", "--quiet", "--template=/dev/null",
                    "--initial-branch=" + initial_branch, str(repository_path),
                ],
                timeout=WRITE_TIMEOUT_SECONDS,
            )

            repository_fd = os.open(repository_path, parent_flags)
            try:
                readme_fd = os.open(
                    "README.md",
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL
                    | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
                    0o600,
                    dir_fd=repository_fd,
                )
                try:
                    readme = (
                        f"# {name}\n\n"
                        "Repositório criado localmente pelo IALocal CodeHub.\n"
                    ).encode("utf-8")
                    view = memoryview(readme)
                    while view:
                        written = os.write(readme_fd, view)
                        if written <= 0:
                            raise OSError("short README write")
                        view = view[written:]
                    os.fsync(readme_fd)
                finally:
                    os.close(readme_fd)
            finally:
                os.close(repository_fd)

            self._run_git(repository_path, ["add", "--", "README.md"])
            self._run_git(
                repository_path,
                [
                    "-c", "user.name=IAlocal CodeHub",
                    "-c", "user.email=codehub@localhost",
                    "-c", "commit.gpgsign=false",
                    "commit", "-m", "Initial commit",
                ],
                timeout=WRITE_TIMEOUT_SECONDS,
            )
            return self.register_project(str(repository_path))
        except Exception:
            if created_identity is not None:
                try:
                    current = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
                    if (
                        stat.S_ISDIR(current.st_mode)
                        and (current.st_dev, current.st_ino) == created_identity
                    ):
                        shutil.rmtree(repository_path)
                except OSError:
                    pass
            raise
        finally:
            os.close(parent_fd)

    def _record_event(self, db: sqlite3.Connection, project_id: str | None, event_type: str, payload: dict[str, Any]) -> None:
        db.execute(
            "INSERT INTO events(project_id,event_type,payload_json,created_at) VALUES(?,?,?,?)",
            (project_id, event_type, json.dumps(payload, ensure_ascii=False, sort_keys=True), _now()),
        )

    def _assert_no_custom_filters(self, root: Path) -> None:
        configured = self._run_git(
            root, ["config", "--local", "--get-regexp", r"^filter\."], accepted=(0, 1)
        )
        if configured.returncode == 0 and configured.stdout.strip():
            raise CodehubError("custom_git_filters_not_supported", 409)

    def _inspect_repository(self, root_value: str | Path) -> tuple[Path, str, str]:
        if not isinstance(root_value, (str, Path)) or len(str(root_value)) > 4096 or "\x00" in str(root_value):
            raise CodehubError("invalid_repository_path")
        requested = Path(root_value).expanduser()
        if not requested.is_absolute():
            raise CodehubError("repository_path_must_be_absolute")
        try:
            root = requested.resolve(strict=True)
        except OSError:
            raise CodehubError("repository_path_not_found", 404) from None
        if not root.is_dir() or requested.is_symlink():
            raise CodehubError("repository_root_invalid")
        dot_git = root / ".git"
        if dot_git.is_symlink():
            raise CodehubError("repository_git_directory_symlink_rejected", 403)
        is_bare = self._text(root, "rev-parse", "--is-bare-repository")
        if is_bare != "false":
            raise CodehubError("bare_repositories_not_supported")
        self._assert_no_custom_filters(root)
        actual_root = Path(self._text(root, "rev-parse", "--show-toplevel")).resolve(strict=True)
        if actual_root != root:
            raise CodehubError("select_repository_root_not_subdirectory", 409)
        head = self._text(root, "rev-parse", "HEAD")
        name = root.name[:180] or "Repositório"
        return root, name, head

    def register_project(self, root_value: str) -> dict[str, Any]:
        root, name, head = self._inspect_repository(root_value)
        now = _now()
        with self._db() as db:
            existing = db.execute("SELECT * FROM projects WHERE root_path=?", (str(root),)).fetchone()
            if existing:
                db.execute("UPDATE projects SET last_opened_at=? WHERE project_id=?", (now, existing["project_id"]))
                self._record_event(db, existing["project_id"], "PROJECT_REOPENED", {"head": head})
                project_id = existing["project_id"]
            else:
                project_id = uuid.uuid4().hex
                db.execute(
                    "INSERT INTO projects(project_id,name,root_path,created_at,last_opened_at) VALUES(?,?,?,?,?)",
                    (project_id, name, str(root), now, now),
                )
                self._record_event(db, project_id, "PROJECT_REGISTERED", {"name": name, "head": head})
        return self.project(project_id)

    def _project_row(self, project_id: str) -> sqlite3.Row:
        if not isinstance(project_id, str) or not _ID_RE.fullmatch(project_id):
            raise CodehubError("invalid_project_id")
        with self._db() as db:
            row = db.execute("SELECT * FROM projects WHERE project_id=?", (project_id,)).fetchone()
        if row is None:
            raise CodehubError("project_not_found", 404)
        return row

    def _project_root(self, project_id: str) -> tuple[sqlite3.Row, Path]:
        row = self._project_row(project_id)
        root = Path(row["root_path"])
        try:
            canonical = root.resolve(strict=True)
        except OSError:
            raise CodehubError("registered_repository_unavailable", 404) from None
        if canonical != root or not canonical.is_dir() or root.is_symlink():
            raise CodehubError("registered_repository_identity_changed", 409)
        try:
            actual = Path(self._text(canonical, "rev-parse", "--show-toplevel")).resolve(strict=True)
            if actual != canonical:
                raise CodehubError("registered_repository_identity_changed", 409)
            self._assert_no_custom_filters(canonical)
        except CodehubError:
            raise
        return row, canonical

    def list_projects(self) -> dict[str, Any]:
        with self._db() as db:
            rows = db.execute(
                "SELECT project_id,name,root_path,created_at,last_opened_at FROM projects ORDER BY last_opened_at DESC"
            ).fetchall()
        projects = []
        for row in rows:
            projects.append(dict(row))
        return {"projects": projects, "count": len(projects)}

    def _git_changes(self, root: Path) -> tuple[list[dict[str, str]], bool]:
        raw = self._run_git(root, ["status", "--porcelain=v1", "-z", "--untracked-files=all"]).stdout
        parts = raw.split(b"\0")
        changes: list[dict[str, str]] = []
        index = 0
        while index < len(parts) and parts[index]:
            item = parts[index]
            status = item[:2].decode("ascii", "replace")
            path = item[3:].decode("utf-8", "replace")
            if path:
                changes.append({"status": status, "path": path})
            index += 1
            if "R" in status or "C" in status:
                index += 1
            if len(changes) >= 200:
                return changes, True
        return changes, False

    def _branches(self, root: Path) -> list[str]:
        value = self._text(root, "for-each-ref", "--format=%(refname:short)", "refs/heads")
        return [line for line in value.splitlines() if line][:300]

    def _commits(self, root: Path, limit: int = 40) -> list[dict[str, str]]:
        limit = max(1, min(int(limit), 100))
        value = self._text(
            root, "log", "--all", f"--max-count={limit}",
            "--date=iso-strict", "--format=%H%x1f%h%x1f%an%x1f%aI%x1f%s",
        )
        commits = []
        for line in value.splitlines():
            fields = line.split("\x1f", 4)
            if len(fields) == 5:
                commits.append({
                    "sha": fields[0], "short_sha": fields[1], "author": fields[2],
                    "date": fields[3], "subject": fields[4],
                })
        return commits

    def _worktrees(self, root: Path) -> list[dict[str, str]]:
        value = self._text(root, "worktree", "list", "--porcelain")
        result: list[dict[str, str]] = []
        current: dict[str, str] = {}
        for line in value.splitlines() + [""]:
            if not line:
                if current:
                    result.append(current)
                    current = {}
                continue
            if line == "detached":
                current["detached"] = "true"
                continue
            if line == "bare":
                current["bare"] = "true"
                continue
            key, _, item = line.partition(" ")
            current[key] = item
        return result[:100]

    def _workspace_root(self, project_id: str, worktree_id: str | None = None) -> tuple[sqlite3.Row, Path, sqlite3.Row | None]:
        project_row, project_root = self._project_root(project_id)
        if worktree_id in (None, ""):
            return project_row, project_root, None
        if not isinstance(worktree_id, str) or not _ID_RE.fullmatch(worktree_id):
            raise CodehubError("invalid_worktree_id")
        with self._db() as db:
            record = db.execute(
                "SELECT * FROM worktrees WHERE worktree_id=? AND project_id=?",
                (worktree_id, project_id),
            ).fetchone()
        if record is None:
            raise CodehubError("worktree_not_found", 404)
        workspace_path = Path(record["path"])
        parent = (self.worktrees_root / project_id).resolve(strict=True)
        try:
            canonical = workspace_path.resolve(strict=True)
        except OSError:
            raise CodehubError("managed_worktree_unavailable", 404) from None
        if (
            workspace_path.is_symlink()
            or canonical != workspace_path
            or not _inside(canonical, parent)
            or not canonical.is_dir()
        ):
            raise CodehubError("managed_worktree_identity_changed", 409)
        actual_root = Path(self._text(canonical, "rev-parse", "--show-toplevel")).resolve(strict=True)
        if actual_root != canonical:
            raise CodehubError("managed_worktree_identity_changed", 409)
        original_common = Path(self._text(project_root, "rev-parse", "--git-common-dir"))
        workspace_common = Path(self._text(canonical, "rev-parse", "--git-common-dir"))
        if not original_common.is_absolute():
            original_common = project_root / original_common
        if not workspace_common.is_absolute():
            workspace_common = canonical / workspace_common
        if original_common.resolve(strict=True) != workspace_common.resolve(strict=True):
            raise CodehubError("managed_worktree_repository_mismatch", 409)
        self._assert_no_custom_filters(canonical)
        return project_row, canonical, record

    def _checkpoint_rows(self, project_id: str, worktree_id: str | None = None) -> list[dict[str, str]]:
        with self._db() as db:
            rows = db.execute(
                """SELECT checkpoint_id,worktree_id,base_sha,branch_name,created_at
                   FROM checkpoints WHERE project_id=? AND worktree_id IS ?
                   ORDER BY created_at DESC LIMIT 30""",
                (project_id, worktree_id),
            ).fetchall()
        return [dict(row) for row in rows]

    def project(self, project_id: str, worktree_id: str | None = None) -> dict[str, Any]:
        row, root, workspace_record = self._workspace_root(project_id, worktree_id)
        status = self._text(root, "status", "--short", "--branch")
        head = self._text(root, "rev-parse", "HEAD")
        branch = self._text(root, "branch", "--show-current")
        changes, truncated = self._git_changes(root)
        worktrees = self._worktrees(root)
        with self._db() as db:
            managed = db.execute(
                "SELECT worktree_id,path,branch_name,base_sha,purpose,created_at FROM worktrees WHERE project_id=? ORDER BY created_at DESC",
                (project_id,),
            ).fetchall()
        return {
            "project": {
                "project_id": row["project_id"], "name": row["name"], "root_path": row["root_path"],
                "created_at": row["created_at"], "last_opened_at": row["last_opened_at"],
            },
            "workspace": {
                "worktree_id": workspace_record["worktree_id"] if workspace_record else None,
                "path": str(root),
                "branch_name": branch,
                "purpose": workspace_record["purpose"] if workspace_record else "original",
                "is_original_checkout": workspace_record is None,
            },
            "git": {
                "head": head, "branch": branch, "status": status,
                "changes": changes, "changes_truncated": truncated,
                "branches": self._branches(root), "commits": self._commits(root),
                "worktrees": worktrees,
            },
            "managed_worktrees": [dict(item) for item in managed],
            "checkpoints": self._checkpoint_rows(project_id, worktree_id),
        }

    def create_worktree(
        self, project_id: str, branch_name: str, base_worktree_id: str | None = None
    ) -> dict[str, Any]:
        row, root, _ = self._workspace_root(project_id, base_worktree_id)
        if not isinstance(branch_name, str) or not _BRANCH_RE.fullmatch(branch_name):
            raise CodehubError("invalid_branch_name")
        self._run_git(root, ["check-ref-format", "--branch", branch_name])
        branch_exists = self._run_git(
            root, ["show-ref", "--verify", "--quiet", "refs/heads/" + branch_name],
            accepted=(0, 1),
        ).returncode == 0
        if branch_exists:
            raise CodehubError("branch_already_exists", 409)
        worktree_id = uuid.uuid4().hex
        slug = re.sub(r"[^A-Za-z0-9._-]+", "-", branch_name).strip(".-")[:48] or "branch"
        parent = self.worktrees_root / project_id
        parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if parent.is_symlink():
            raise CodehubError("codehub_worktree_parent_symlink_rejected", 500)
        path = parent / (slug + "-" + worktree_id[:8])
        if path.exists() or path.is_symlink():
            raise CodehubError("worktree_path_collision", 409)
        base_sha = self._text(root, "rev-parse", "HEAD")
        worktree_created = False
        try:
            self._run_git(root, ["worktree", "add", "-b", branch_name, str(path), "HEAD"], timeout=WRITE_TIMEOUT_SECONDS)
            worktree_created = True
            created_head = self._text(path, "rev-parse", "HEAD")
            with self._db() as db:
                db.execute(
                    "INSERT INTO worktrees(worktree_id,project_id,path,branch_name,base_sha,purpose,created_at) VALUES(?,?,?,?,?,?,?)",
                    (worktree_id, project_id, str(path), branch_name, base_sha, "development", _now()),
                )
                self._record_event(db, project_id, "WORKTREE_CREATED", {
                    "worktree_id": worktree_id, "branch_name": branch_name,
                    "base_sha": base_sha, "head": created_head,
                })
        except Exception:
            if worktree_created:
                try:
                    self._run_git(root, ["worktree", "remove", "--force", str(path)], timeout=WRITE_TIMEOUT_SECONDS)
                except CodehubError:
                    pass
                try:
                    self._run_git(root, ["branch", "-D", branch_name], timeout=WRITE_TIMEOUT_SECONDS)
                except CodehubError:
                    pass
            raise
        return {"worktree_id": worktree_id, "path": str(path), "branch": branch_name, "base_sha": created_head}

    def stage_paths(
        self, project_id: str, paths: list[str], worktree_id: str | None = None
    ) -> dict[str, Any]:
        _, root, _ = self._workspace_root(project_id, worktree_id)
        if not isinstance(paths, list) or not paths or len(paths) > MAX_REQUEST_PATHS:
            raise CodehubError("invalid_stage_paths")
        normalized: list[str] = []
        for value in paths:
            relative = _safe_relative(value)
            candidate = root.joinpath(*relative.parts)
            cursor = root
            for part in relative.parts[:-1]:
                cursor = cursor / part
                if cursor.is_symlink():
                    raise CodehubError("stage_symlink_parent_rejected", 403, value)
                if cursor.exists() and not cursor.is_dir():
                    raise CodehubError("stage_parent_not_directory", 409, value)
            resolved = candidate.resolve(strict=False)
            if not _inside(resolved, root):
                raise CodehubError("stage_path_outside_repository", 403)
            normalized.append(relative.as_posix())
        if len(set(normalized)) != len(normalized):
            raise CodehubError("duplicate_stage_path")
        self._run_git(root, ["add", "--", *normalized], timeout=WRITE_TIMEOUT_SECONDS)
        with self._db() as db:
            self._record_event(db, project_id, "FILES_STAGED", {
                "paths": normalized, "worktree_id": worktree_id,
            })
        return {
            "staged_paths": normalized,
            "git": self.project(project_id, worktree_id)["git"],
        }

    def create_commit(
        self, project_id: str, message: str, worktree_id: str | None = None
    ) -> dict[str, Any]:
        _, root, workspace_record = self._workspace_root(project_id, worktree_id)
        if not isinstance(message, str) or not message.strip() or len(message) > 2000:
            raise CodehubError("invalid_commit_message")
        branch = self._text(root, "branch", "--show-current")
        if not branch:
            raise CodehubError("detached_head_requires_development_branch", 409)
        if branch in {"main", "master"}:
            raise CodehubError("protected_branch_requires_new_worktree", 409)
        staged = self._run_git(root, ["diff", "--cached", "--name-only", "-z"]).stdout
        if not staged.strip(b"\0"):
            raise CodehubError("nothing_staged_for_commit", 409)
        # Repository hooks can execute arbitrary code. The local UI commit action
        # therefore skips hooks in this foundation release and reports that fact.
        self._run_git(
            root,
            ["-c", "core.hooksPath=" + os.devnull, "-c", "commit.gpgsign=false", "commit", "-m", message.strip()],
            timeout=WRITE_TIMEOUT_SECONDS,
        )
        head = self._text(root, "rev-parse", "HEAD")
        with self._db() as db:
            self._record_event(db, project_id, "COMMIT_CREATED", {
                "head": head, "hooks_executed": False,
                "worktree_id": workspace_record["worktree_id"] if workspace_record else None,
            })
        return {"commit": next((item for item in self._commits(root, 100) if item["sha"] == head), None),
                "head": head, "hooks_executed": False}

    def _untracked_files(self, root: Path) -> list[tuple[str, Path, os.stat_result]]:
        raw = self._run_git(root, ["ls-files", "--others", "--exclude-standard", "-z"]).stdout
        entries = [part for part in raw.split(b"\0") if part]
        if len(entries) > MAX_UNTRACKED_FILES:
            raise CodehubError("checkpoint_untracked_file_count_limit", 413)
        result: list[tuple[str, Path, os.stat_result]] = []
        total = 0
        for raw_path in entries:
            try:
                value = raw_path.decode("utf-8", "strict")
            except UnicodeDecodeError:
                raise CodehubError("checkpoint_untracked_filename_encoding_unsupported", 409) from None
            relative = _safe_relative(value)
            candidate = root.joinpath(*relative.parts)
            if candidate.is_symlink():
                raise CodehubError("checkpoint_untracked_symlink_not_supported", 409, value)
            resolved = candidate.resolve(strict=True)
            if not _inside(resolved, root):
                raise CodehubError("checkpoint_untracked_path_escape", 403, value)
            cursor = root
            for part in relative.parts[:-1]:
                cursor = cursor / part
                if cursor.is_symlink():
                    raise CodehubError("checkpoint_untracked_symlink_not_supported", 409, value)
            metadata = candidate.stat()
            if not stat.S_ISREG(metadata.st_mode):
                raise CodehubError("checkpoint_untracked_non_regular_file", 409, value)
            if metadata.st_size > MAX_UNTRACKED_FILE_BYTES:
                raise CodehubError("checkpoint_untracked_file_too_large", 413, value)
            total += metadata.st_size
            if total > MAX_UNTRACKED_TOTAL_BYTES:
                raise CodehubError("checkpoint_untracked_total_limit", 413)
            result.append((relative.as_posix(), candidate, metadata))
        return result

    def _read_untracked_file(self, root: Path, relative_value: str, expected: os.stat_result) -> bytes:
        relative = _safe_relative(relative_value)
        nofollow = getattr(os, "O_NOFOLLOW", 0)
        directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | nofollow | getattr(os, "O_CLOEXEC", 0)
        file_flags = os.O_RDONLY | nofollow | getattr(os, "O_CLOEXEC", 0)
        opened_directories: list[int] = []
        descriptor: int | None = None
        try:
            current = os.open(root, directory_flags)
            opened_directories.append(current)
            for part in relative.parts[:-1]:
                current = os.open(part, directory_flags, dir_fd=current)
                opened_directories.append(current)
            descriptor = os.open(relative.parts[-1], file_flags, dir_fd=current)
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_dev != expected.st_dev
                or before.st_ino != expected.st_ino
                or before.st_size != expected.st_size
                or before.st_mtime_ns != expected.st_mtime_ns
            ):
                raise CodehubError("checkpoint_untracked_file_changed", 409, relative_value)
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = os.read(descriptor, 64 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_UNTRACKED_FILE_BYTES:
                    raise CodehubError("checkpoint_untracked_file_too_large", 413, relative_value)
                chunks.append(chunk)
            after = os.fstat(descriptor)
            if (
                after.st_dev != before.st_dev
                or after.st_ino != before.st_ino
                or after.st_size != before.st_size
                or after.st_mtime_ns != before.st_mtime_ns
                or total != before.st_size
            ):
                raise CodehubError("checkpoint_untracked_file_changed", 409, relative_value)
            return b"".join(chunks)
        except CodehubError:
            raise
        except OSError:
            raise CodehubError("checkpoint_untracked_path_changed", 409, relative_value) from None
        finally:
            if descriptor is not None:
                os.close(descriptor)
            for opened in reversed(opened_directories):
                os.close(opened)

    def create_checkpoint(
        self, project_id: str, worktree_id: str | None = None
    ) -> dict[str, Any]:
        row, root, workspace_record = self._workspace_root(project_id, worktree_id)
        base_sha = self._text(root, "rev-parse", "HEAD")
        branch = self._text(root, "branch", "--show-current")
        staged_patch = self._run_git(root, ["diff", "--cached", "--no-ext-diff", "--no-textconv", "--binary", "HEAD"]).stdout
        unstaged_patch = self._run_git(root, ["diff", "--no-ext-diff", "--no-textconv", "--binary"]).stdout
        untracked = self._untracked_files(root)
        checkpoint_id = uuid.uuid4().hex
        parent = self.checkpoints_root / project_id
        parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if parent.is_symlink():
            raise CodehubError("codehub_checkpoint_parent_symlink_rejected", 500)
        temporary = Path(tempfile.mkdtemp(prefix=".checkpoint-", dir=parent))
        final_directory = parent / checkpoint_id
        try:
            (temporary / "staged.patch").write_bytes(staged_patch)
            (temporary / "unstaged.patch").write_bytes(unstaged_patch)
            archive_path = temporary / "untracked.zip"
            with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                for relative, source, metadata in untracked:
                    info = zipfile.ZipInfo(relative)
                    info.external_attr = (stat.S_IFREG | (metadata.st_mode & 0o777)) << 16
                    archive.writestr(info, self._read_untracked_file(root, relative, metadata))
            archive_bytes = archive_path.read_bytes()
            if len(archive_bytes) > MAX_CHECKPOINT_ARCHIVE_BYTES:
                raise CodehubError("checkpoint_archive_size_limit", 413)
            manifest = {
                "schema_version": SCHEMA_VERSION, "checkpoint_id": checkpoint_id,
                "project_id": project_id, "worktree_id": worktree_id,
                "base_sha": base_sha, "branch_name": branch,
                "created_at": _now(), "tracked_staged_sha256": _digest(staged_patch),
                "tracked_unstaged_sha256": _digest(unstaged_patch),
                "untracked_sha256": _digest(archive_bytes),
                "untracked_files": [item[0] for item in untracked],
                "untracked_count": len(untracked),
            }
            (temporary / "metadata.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            os.chmod(temporary / "metadata.json", 0o600)
            for filename in ("staged.patch", "unstaged.patch", "untracked.zip"):
                os.chmod(temporary / filename, 0o600)
            os.replace(temporary, final_directory)
            with self._db() as db:
                db.execute(
                    """INSERT INTO checkpoints(
                       checkpoint_id,project_id,worktree_id,base_sha,branch_name,directory,
                       staged_sha256,unstaged_sha256,untracked_sha256,created_at
                       ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (checkpoint_id, project_id, worktree_id, base_sha, branch, str(final_directory),
                     manifest["tracked_staged_sha256"], manifest["tracked_unstaged_sha256"],
                     manifest["untracked_sha256"], manifest["created_at"]),
                )
                self._record_event(db, project_id, "CHECKPOINT_CREATED", {
                    "checkpoint_id": checkpoint_id, "base_sha": base_sha,
                    "worktree_id": worktree_id, "untracked_count": len(untracked),
                })
        except Exception:
            if temporary.exists():
                shutil.rmtree(temporary, ignore_errors=True)
            if final_directory.exists():
                shutil.rmtree(final_directory, ignore_errors=True)
            raise
        return {"checkpoint_id": checkpoint_id, "base_sha": base_sha, "branch": branch,
                "worktree_id": worktree_id,
                "untracked_count": len(untracked), "created_at": manifest["created_at"]}

    def _read_checkpoint(self, project_id: str, checkpoint_id: str) -> tuple[sqlite3.Row, dict[str, Any], bytes, bytes, bytes]:
        if not isinstance(checkpoint_id, str) or not _ID_RE.fullmatch(checkpoint_id):
            raise CodehubError("invalid_checkpoint_id")
        with self._db() as db:
            row = db.execute(
                "SELECT * FROM checkpoints WHERE checkpoint_id=? AND project_id=?",
                (checkpoint_id, project_id),
            ).fetchone()
        if row is None:
            raise CodehubError("checkpoint_not_found", 404)
        directory = Path(row["directory"])
        expected_parent = (self.checkpoints_root / project_id).resolve(strict=True)
        try:
            resolved = directory.resolve(strict=True)
        except OSError:
            raise CodehubError("checkpoint_files_missing", 404) from None
        if not _inside(resolved, expected_parent) or directory.is_symlink():
            raise CodehubError("checkpoint_path_invalid", 403)
        try:
            metadata = json.loads((resolved / "metadata.json").read_text(encoding="utf-8"))
            staged = (resolved / "staged.patch").read_bytes()
            unstaged = (resolved / "unstaged.patch").read_bytes()
            archive = (resolved / "untracked.zip").read_bytes()
        except (OSError, UnicodeError, json.JSONDecodeError):
            raise CodehubError("checkpoint_files_invalid", 409) from None
        if (
            metadata.get("checkpoint_id") != checkpoint_id
            or metadata.get("project_id") != project_id
            or metadata.get("base_sha") != row["base_sha"]
            or metadata.get("worktree_id") != row["worktree_id"]
            or _digest(staged) != row["staged_sha256"]
            or _digest(unstaged) != row["unstaged_sha256"]
            or _digest(archive) != row["untracked_sha256"]
            or len(archive) > MAX_CHECKPOINT_ARCHIVE_BYTES
        ):
            raise CodehubError("checkpoint_integrity_mismatch", 409)
        return row, metadata, staged, unstaged, archive

    def _extract_untracked(self, archive_bytes: bytes, destination: Path) -> list[str]:
        root = destination.resolve(strict=True)
        restored: list[str] = []
        total = 0
        nofollow = getattr(os, "O_NOFOLLOW", 0)
        directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | nofollow | getattr(os, "O_CLOEXEC", 0)
        try:
            archive_context = zipfile.ZipFile(__import__("io").BytesIO(archive_bytes), "r")
        except (OSError, zipfile.BadZipFile):
            raise CodehubError("checkpoint_archive_invalid", 409) from None
        try:
            root_descriptor = os.open(root, directory_flags)
        except OSError:
            raise CodehubError("checkpoint_restore_root_invalid", 409) from None
        with archive_context as archive:
            try:
                infos = archive.infolist()
                if len(infos) > MAX_UNTRACKED_FILES:
                    raise CodehubError("checkpoint_archive_file_count_limit", 413)
                seen: set[str] = set()
                for info in infos:
                    if info.is_dir():
                        continue
                    relative = _safe_relative(info.filename)
                    name = relative.as_posix()
                    if name in seen:
                        raise CodehubError("checkpoint_archive_duplicate_path", 409)
                    seen.add(name)
                    total += info.file_size
                    if info.file_size > MAX_UNTRACKED_FILE_BYTES or total > MAX_UNTRACKED_TOTAL_BYTES:
                        raise CodehubError("checkpoint_archive_size_limit", 413)
                    mode = (info.external_attr >> 16) & 0o170000
                    if mode not in {0, stat.S_IFREG}:
                        raise CodehubError("checkpoint_archive_unsupported_file_type", 409)
                    current = root_descriptor
                    opened: list[int] = []
                    file_descriptor: int | None = None
                    try:
                        for part in relative.parts[:-1]:
                            try:
                                os.mkdir(part, mode=0o700, dir_fd=current)
                            except FileExistsError:
                                pass
                            current = os.open(part, directory_flags, dir_fd=current)
                            opened.append(current)
                        file_descriptor = os.open(
                            relative.parts[-1],
                            os.O_WRONLY | os.O_CREAT | os.O_EXCL | nofollow | getattr(os, "O_CLOEXEC", 0),
                            0o600,
                            dir_fd=current,
                        )
                        permissions = (info.external_attr >> 16) & 0o777
                        os.fchmod(file_descriptor, permissions if permissions else 0o600)
                        data = archive.read(info)
                        if len(data) != info.file_size:
                            raise CodehubError("checkpoint_archive_size_mismatch", 409)
                        view = memoryview(data)
                        while view:
                            written = os.write(file_descriptor, view)
                            if written <= 0:
                                raise CodehubError("checkpoint_restore_write_failed", 507)
                            view = view[written:]
                        os.fsync(file_descriptor)
                        restored.append(name)
                    except CodehubError:
                        raise
                    except FileExistsError:
                        raise CodehubError("checkpoint_restore_path_conflict", 409, name) from None
                    except OSError:
                        raise CodehubError("checkpoint_restore_path_invalid", 409, name) from None
                    finally:
                        if file_descriptor is not None:
                            os.close(file_descriptor)
                        for opened_descriptor in reversed(opened):
                            os.close(opened_descriptor)
            finally:
                os.close(root_descriptor)
        return restored

    def restore_checkpoint(self, project_id: str, checkpoint_id: str) -> dict[str, Any]:
        _, root = self._project_root(project_id)
        row, metadata, staged, unstaged, archive = self._read_checkpoint(project_id, checkpoint_id)
        worktree_id = uuid.uuid4().hex
        parent = self.worktrees_root / project_id
        parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if parent.is_symlink():
            raise CodehubError("codehub_worktree_parent_symlink_rejected", 500)
        path = parent / ("recovery-" + worktree_id[:12])
        if path.exists() or path.is_symlink():
            raise CodehubError("worktree_path_collision", 409)
        created = False
        try:
            self._run_git(root, ["worktree", "add", "--detach", str(path), row["base_sha"]], timeout=WRITE_TIMEOUT_SECONDS)
            created = True
            if staged:
                self._run_git(path, ["apply", "--index", "--binary"], input_bytes=staged, timeout=WRITE_TIMEOUT_SECONDS)
            if unstaged:
                self._run_git(path, ["apply", "--binary"], input_bytes=unstaged, timeout=WRITE_TIMEOUT_SECONDS)
            restored = self._extract_untracked(archive, path)
            with self._db() as db:
                db.execute(
                    "INSERT INTO worktrees(worktree_id,project_id,path,branch_name,base_sha,purpose,created_at,checkpoint_id) VALUES(?,?,?,?,?,?,?,?)",
                    (worktree_id, project_id, str(path), "", row["base_sha"], "recovery", _now(), checkpoint_id),
                )
                self._record_event(db, project_id, "CHECKPOINT_RESTORED_TO_WORKTREE", {
                    "checkpoint_id": checkpoint_id, "worktree_id": worktree_id,
                    "base_sha": row["base_sha"], "restored_untracked": len(restored),
                })
        except Exception:
            if created:
                try:
                    self._run_git(root, ["worktree", "remove", "--force", str(path)], timeout=WRITE_TIMEOUT_SECONDS)
                except CodehubError:
                    pass
            raise
        return {
            "worktree_id": worktree_id, "path": str(path), "checkpoint_id": checkpoint_id,
            "base_sha": row["base_sha"], "restored_untracked": restored,
            "note": "A restauração foi criada em uma nova worktree; o checkout original não foi alterado.",
        }

    def recent_events(self, project_id: str, limit: int = 30) -> list[dict[str, Any]]:
        self._project_row(project_id)
        limit = max(1, min(int(limit), 100))
        with self._db() as db:
            rows = db.execute(
                "SELECT event_id,event_type,payload_json,created_at FROM events WHERE project_id=? ORDER BY event_id DESC LIMIT ?",
                (project_id, limit),
            ).fetchall()
        return [
            {"event_id": row["event_id"], "event_type": row["event_type"],
             "payload": json.loads(row["payload_json"]), "created_at": row["created_at"]}
            for row in rows
        ]


__all__ = ["Codehub", "CodehubError", "SCHEMA_VERSION"]
