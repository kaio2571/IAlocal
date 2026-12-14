from __future__ import annotations
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import threading
import uuid
from typing import Any, Iterator, Mapping

SCHEMA_VERSION = 1
MAX_BRANCHES_HARD = 64
MAX_COMMITS_HARD = 10000
MAX_FILES_HARD = 512
MAX_FILE_BYTES_HARD = 16 * 1024 * 1024
MAX_TOTAL_BYTES_HARD = 64 * 1024 * 1024
MAX_PATH_CHARS = 240
MAX_BRANCH_CHARS = 80
MAX_MESSAGE_CHARS = 500
MAX_AUTHOR_CHARS = 120
_ID_RE = re.compile('^[a-f0-9]{64}$')
_WORKSPACE_RE = re.compile('^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
_BRANCH_RE = re.compile('^[A-Za-z0-9][A-Za-z0-9._/-]{0,79}$')
_LOCKS_GUARD = threading.Lock()
_LOCKS: dict[str, threading.RLock] = {}
def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')
def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

class ArtifactWorkspaceError(RuntimeError):
    def __init__(self, code: str, status: int=400, *, diagnostics: dict[str, Any] | None=None):
        super().__init__(code)
        self.code=code
        self.status=status
        self.diagnostics=dict(diagnostics or {})

class _WorkspaceBase:
    DEFAULT_LIMITS = {
        "max_branches": 32,
        "max_commits": 2000,
        "max_files_per_commit": 256,
        "max_file_bytes": 8 * 1024 * 1024,
        "max_total_bytes": 32 * 1024 * 1024,
        "max_workspace_bytes": 256 * 1024 * 1024,
    }

    def __init__(self, root: str | Path, workspace_id: str, *, limits: Mapping[str, int] | None=None):
        if not isinstance(workspace_id, str) or not _WORKSPACE_RE.fullmatch(workspace_id):
            raise ArtifactWorkspaceError('artifact_workspace_invalid_id')
        raw_root = Path(root).expanduser().absolute()
        if raw_root.is_symlink():
            raise ArtifactWorkspaceError('artifact_workspace_symlink_rejected', 400)
        self.root = raw_root.resolve(strict=False)
        self.workspace_id = workspace_id
        self.limits = dict(self.DEFAULT_LIMITS)
        if limits is not None:
            if not isinstance(limits, Mapping) or set(limits) - set(self.DEFAULT_LIMITS):
                raise ArtifactWorkspaceError('artifact_workspace_invalid_limits')
            for key, value in limits.items():
                if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                    raise ArtifactWorkspaceError('artifact_workspace_invalid_limits')
                hard = {'max_branches': MAX_BRANCHES_HARD, 'max_commits': MAX_COMMITS_HARD, 'max_files_per_commit': MAX_FILES_HARD, 'max_file_bytes': MAX_FILE_BYTES_HARD, 'max_total_bytes': MAX_TOTAL_BYTES_HARD, 'max_workspace_bytes': 4 * 1024 * 1024 * 1024}[key]
                if value > hard:
                    raise ArtifactWorkspaceError('artifact_workspace_invalid_limits')
                self.limits[key] = value
        self.blobs_dir = self.root / 'blobs' / 'sha256'
        self.commits_dir = self.root / 'commits'
        self.branches_dir = self.root / 'branches'
        self.tmp_dir = self.root / 'tmp'
        self.manifest_path = self.root / 'manifest.json'
        self.lock_path = self.root / '.workspace.lock'

    @staticmethod
    def _check_regular(path: Path) -> None:
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            raise
        if stat.S_ISLNK(mode):
            raise ArtifactWorkspaceError('artifact_workspace_symlink_rejected', 400)
        if not stat.S_ISREG(mode):
            raise ArtifactWorkspaceError('artifact_workspace_file_invalid', 400)

    def _mkdir(self, path: Path) -> None:
        if path == self.root:
            path.mkdir(parents=True, exist_ok=True, mode=448)
            self._secure_directory_mode(path)
            return
        try:
            relative = path.relative_to(self.root)
        except ValueError:
            raise ArtifactWorkspaceError('artifact_workspace_path_escape', 400) from None
        current = self.root
        self._secure_directory_mode(current)
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise ArtifactWorkspaceError('artifact_workspace_symlink_rejected', 400)
            try:
                current.mkdir(mode=448)
            except FileExistsError:
                pass
            self._secure_directory_mode(current)

    @staticmethod
    def _secure_directory_mode(path: Path) -> None:
        if path.is_symlink():
            raise ArtifactWorkspaceError('artifact_workspace_symlink_rejected', 400)
        try:
            metadata = path.lstat()
        except FileNotFoundError:
            raise ArtifactWorkspaceError('artifact_workspace_directory_invalid', 500) from None
        if not stat.S_ISDIR(metadata.st_mode):
            raise ArtifactWorkspaceError('artifact_workspace_directory_invalid', 500)
        try:
            if stat.S_IMODE(metadata.st_mode) != 448:
                os.chmod(path, 448)
        except OSError:
            if stat.S_IMODE(path.stat().st_mode) != 448:
                raise ArtifactWorkspaceError('artifact_workspace_permissions_unsupported', 507) from None
        if stat.S_IMODE(path.stat().st_mode) != 448:
            raise ArtifactWorkspaceError('artifact_workspace_permissions_unsupported', 507)

    def _prepare(self) -> None:
        if self.root.is_symlink():
            raise ArtifactWorkspaceError('artifact_workspace_symlink_rejected', 400)
        self._mkdir(self.root)
        for path in (self.blobs_dir, self.commits_dir, self.branches_dir, self.tmp_dir):
            self._mkdir(path)

    @contextmanager
    def _exclusive(self) -> Iterator[None]:
        self._prepare()
        key = str(self.lock_path)
        with _LOCKS_GUARD:
            lock = _LOCKS.setdefault(key, threading.RLock())
        with lock:
            flags = os.O_CREAT | os.O_RDWR
            if hasattr(os, 'O_NOFOLLOW'):
                flags |= os.O_NOFOLLOW
            try:
                fd = os.open(self.lock_path, flags, 384)
            except OSError as exc:
                raise ArtifactWorkspaceError('artifact_workspace_lock_failed', 507) from exc
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                if self.manifest_path.exists() or self.manifest_path.is_symlink():
                    manifest = self._read_json(self.manifest_path)
                    persisted_limits = manifest.get('limits')
                    if not isinstance(persisted_limits, dict) or set(persisted_limits) != set(self.DEFAULT_LIMITS):
                        raise ArtifactWorkspaceError('artifact_workspace_manifest_invalid', 500)
                    for key, value in persisted_limits.items():
                        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                            raise ArtifactWorkspaceError('artifact_workspace_manifest_invalid', 500)
                        hard = {'max_branches': MAX_BRANCHES_HARD, 'max_commits': MAX_COMMITS_HARD, 'max_files_per_commit': MAX_FILES_HARD, 'max_file_bytes': MAX_FILE_BYTES_HARD, 'max_total_bytes': MAX_TOTAL_BYTES_HARD, 'max_workspace_bytes': 4 * 1024 * 1024 * 1024}[key]
                        if value > hard:
                            raise ArtifactWorkspaceError('artifact_workspace_manifest_invalid', 500)
                    self.limits = dict(persisted_limits)
                yield
            finally:
                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                finally:
                    os.close(fd)

    def _atomic_write(self, path: Path, data: bytes, *, immutable: bool=False) -> None:
        if len(data) > self.limits['max_total_bytes'] + 2 * 1024 * 1024:
            raise ArtifactWorkspaceError('artifact_workspace_metadata_too_large', 413)
        self._mkdir(path.parent)
        self._check_directory_chain(path.parent)
        if path.exists() or path.is_symlink():
            self._check_regular(path)
            existing = path.read_bytes()
            if immutable:
                if existing != data:
                    raise ArtifactWorkspaceError('artifact_workspace_immutable_collision', 500)
                return
        temp = path.parent / ('.tmp-' + uuid.uuid4().hex)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, 'O_NOFOLLOW'):
            flags |= os.O_NOFOLLOW
        fd = os.open(temp, flags, 384)
        try:
            with os.fdopen(fd, 'wb') as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            if immutable:
                try:
                    os.link(temp, path, follow_symlinks=False)
                except FileExistsError:
                    self._check_regular(path)
                    if path.read_bytes() != data:
                        raise ArtifactWorkspaceError('artifact_workspace_immutable_collision', 500)
            else:
                os.replace(temp, path)
            directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            try:
                temp.unlink()
            except FileNotFoundError:
                pass

    def _check_directory_chain(self, directory: Path) -> None:
        try:
            relative = directory.relative_to(self.root)
        except ValueError:
            raise ArtifactWorkspaceError('artifact_workspace_path_escape', 400) from None
        current = self.root
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise ArtifactWorkspaceError('artifact_workspace_symlink_rejected', 400)
            if not current.is_dir():
                raise ArtifactWorkspaceError('artifact_workspace_directory_invalid', 500)

    def _read_bytes(self, path: Path, maximum: int) -> bytes:
        self._check_directory_chain(path.parent)
        self._check_regular(path)
        size = path.stat().st_size
        if size > maximum:
            raise ArtifactWorkspaceError('artifact_workspace_file_too_large', 413)
        try:
            return path.read_bytes()
        except OSError as exc:
            raise ArtifactWorkspaceError('artifact_workspace_io_error', 507) from exc

    def _read_json(self, path: Path, maximum: int=2 * 1024 * 1024) -> dict[str, Any]:
        try:
            value = json.loads(self._read_bytes(path, maximum).decode('utf-8'))
        except FileNotFoundError:
            raise ArtifactWorkspaceError('artifact_workspace_not_found', 404) from None
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ArtifactWorkspaceError('artifact_workspace_corrupt', 500) from None
        if not isinstance(value, dict):
            raise ArtifactWorkspaceError('artifact_workspace_corrupt', 500)
        return value
