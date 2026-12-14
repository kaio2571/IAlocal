from __future__ import annotations
from pathlib import Path, PurePosixPath
import json, os, re, stat, hashlib, uuid
from typing import Any, Mapping
from artifact_workspace_base import (ArtifactWorkspaceError, SCHEMA_VERSION, MAX_BRANCHES_HARD, MAX_COMMITS_HARD, MAX_FILES_HARD, MAX_FILE_BYTES_HARD, MAX_TOTAL_BYTES_HARD, MAX_PATH_CHARS, MAX_MESSAGE_CHARS, MAX_AUTHOR_CHARS, _ID_RE, _BRANCH_RE, _now, _canonical, _digest)

class _WorkspaceObjects:

    def _branch_name(self, branch: str) -> str:
        if not isinstance(branch, str) or not _BRANCH_RE.fullmatch(branch):
            raise ArtifactWorkspaceError('artifact_workspace_invalid_branch')
        parts = branch.split('/')
        if any((part in {'', '.', '..'} or part.endswith('.lock') for part in parts)):
            raise ArtifactWorkspaceError('artifact_workspace_invalid_branch')
        return branch

    def _branch_path(self, branch: str) -> Path:
        name = self._branch_name(branch)
        return self.branches_dir / (_digest(name.encode('utf-8')) + '.json')

    @staticmethod
    def _validate_relative_path(value: Any) -> str:
        if not isinstance(value, str) or not value or len(value) > MAX_PATH_CHARS or ('\x00' in value) or ('\\' in value):
            raise ArtifactWorkspaceError('artifact_workspace_invalid_path')
        path = PurePosixPath(value)
        if path.is_absolute() or any((part in {'', '.', '..'} for part in value.split('/'))):
            raise ArtifactWorkspaceError('artifact_workspace_path_rejected')
        if re.match('^[A-Za-z]:', value) or any((ord(c) < 32 or ord(c) == 127 for c in value)):
            raise ArtifactWorkspaceError('artifact_workspace_path_rejected')
        return path.as_posix()

    def _validate_files(self, files: Mapping[str, bytes | str]) -> dict[str, bytes]:
        if not isinstance(files, Mapping) or len(files) > self.limits['max_files_per_commit']:
            raise ArtifactWorkspaceError('artifact_workspace_file_count_limit', 413)
        normalized: dict[str, bytes] = {}
        total = 0
        for path, content in files.items():
            relative = self._validate_relative_path(path)
            if isinstance(content, str):
                try:
                    data = content.encode('utf-8', errors='strict')
                except UnicodeEncodeError:
                    raise ArtifactWorkspaceError('artifact_workspace_invalid_encoding') from None
            elif isinstance(content, bytes):
                data = content
            else:
                raise ArtifactWorkspaceError('artifact_workspace_invalid_content')
            if len(data) > self.limits['max_file_bytes']:
                raise ArtifactWorkspaceError('artifact_workspace_file_size_limit', 413)
            total += len(data)
            if total > self.limits['max_total_bytes']:
                raise ArtifactWorkspaceError('artifact_workspace_total_size_limit', 413)
            if relative in normalized:
                raise ArtifactWorkspaceError('artifact_workspace_duplicate_path')
            normalized[relative] = data
        return dict(sorted(normalized.items()))

    def _blob_path(self, digest: str) -> Path:
        if not isinstance(digest, str) or not _ID_RE.fullmatch(digest):
            raise ArtifactWorkspaceError('artifact_workspace_invalid_hash')
        return self.blobs_dir / digest[:2] / digest

    def _ensure_blob_capacity(self, files: Mapping[str, bytes]) -> None:
        existing: set[str] = set()
        used = 0
        for prefix in self.blobs_dir.iterdir():
            if prefix.is_symlink() or not prefix.is_dir():
                raise ArtifactWorkspaceError('artifact_workspace_symlink_rejected', 400)
            self._check_directory_chain(prefix)
            for path in prefix.iterdir():
                self._check_regular(path)
                digest = path.name
                if not _ID_RE.fullmatch(digest) or digest[:2] != prefix.name:
                    raise ArtifactWorkspaceError('artifact_workspace_blob_index_invalid', 500)
                existing.add(digest)
                used += path.stat().st_size
        additional = 0
        for data in files.values():
            digest = _digest(data)
            if digest not in existing:
                additional += len(data)
                existing.add(digest)
        if used + additional > self.limits['max_workspace_bytes']:
            raise ArtifactWorkspaceError('artifact_workspace_storage_limit', 413, diagnostics={'used_bytes': used, 'requested_additional_bytes': additional, 'limit_bytes': self.limits['max_workspace_bytes']})

    def _put_blob(self, data: bytes) -> str:
        digest = _digest(data)
        self._atomic_write(self._blob_path(digest), data, immutable=True)
        return digest

    def _get_blob(self, digest: str) -> bytes:
        data = self._read_bytes(self._blob_path(digest), self.limits['max_file_bytes'])
        if _digest(data) != digest:
            raise ArtifactWorkspaceError('artifact_workspace_blob_integrity_failed', 500, diagnostics={'sha256': digest})
        return data

    def _commit_payload(self, commit: dict[str, Any]) -> dict[str, Any]:
        return {key: value for key, value in commit.items() if key != 'commit_id'}

    def _commit_id(self, payload: dict[str, Any]) -> str:
        return _digest(_canonical(payload))

    def _load_commit(self, commit_id: str) -> dict[str, Any]:
        if not isinstance(commit_id, str) or not _ID_RE.fullmatch(commit_id):
            raise ArtifactWorkspaceError('artifact_workspace_invalid_commit')
        commit = self._read_json(self.commits_dir / (commit_id + '.json'))
        if commit.get('schema_version') != SCHEMA_VERSION or commit.get('workspace_id') != self.workspace_id:
            raise ArtifactWorkspaceError('artifact_workspace_commit_invalid', 500)
        if commit.get('commit_id') != commit_id or self._commit_id(self._commit_payload(commit)) != commit_id:
            raise ArtifactWorkspaceError('artifact_workspace_commit_integrity_failed', 500)
        files = commit.get('files')
        parents = commit.get('parents')
        if not isinstance(files, dict) or len(files) > self.limits['max_files_per_commit'] or (not isinstance(parents, list)) or (len(parents) > 1) or any((not isinstance(parent, str) or not _ID_RE.fullmatch(parent) for parent in parents)) or (not isinstance(commit.get('message'), str)) or (not isinstance(commit.get('author'), str)) or (not isinstance(commit.get('created_at'), str)):
            raise ArtifactWorkspaceError('artifact_workspace_commit_invalid', 500)
        total_bytes = 0
        for path, metadata in files.items():
            self._validate_relative_path(path)
            if not isinstance(metadata, dict) or set(metadata) != {'sha256', 'byte_length'} or (not isinstance(metadata.get('sha256'), str)) or (not _ID_RE.fullmatch(metadata['sha256'])) or (type(metadata.get('byte_length')) is not int) or (metadata['byte_length'] < 0) or (metadata['byte_length'] > self.limits['max_file_bytes']):
                raise ArtifactWorkspaceError('artifact_workspace_commit_invalid', 500)
            total_bytes += metadata['byte_length']
        if total_bytes > self.limits['max_total_bytes']:
            raise ArtifactWorkspaceError('artifact_workspace_commit_invalid', 500)
        return commit

    def _branch_ref(self, branch: str) -> dict[str, Any]:
        ref = self._read_json(self._branch_path(branch), 64 * 1024)
        if ref.get('schema_version') != SCHEMA_VERSION or ref.get('workspace_id') != self.workspace_id or ref.get('name') != branch:
            raise ArtifactWorkspaceError('artifact_workspace_branch_invalid', 500)
        if not isinstance(ref.get('head'), str) or not _ID_RE.fullmatch(ref['head']):
            raise ArtifactWorkspaceError('artifact_workspace_branch_invalid', 500)
        if type(ref.get('revision')) is not int or ref['revision'] < 0:
            raise ArtifactWorkspaceError('artifact_workspace_branch_invalid', 500)
        return ref

    def _write_branch_ref(self, branch: str, head: str, revision: int, *, created_at: str | None=None) -> None:
        value = {'schema_version': SCHEMA_VERSION, 'workspace_id': self.workspace_id, 'name': branch, 'head': head, 'revision': revision, 'created_at': created_at or _now(), 'updated_at': _now()}
        self._atomic_write(self._branch_path(branch), _canonical(value))

    def initialize(self, *, initial_files: Mapping[str, bytes | str] | None=None, default_branch: str='main') -> dict[str, Any]:
        branch = self._branch_name(default_branch)
        with self._exclusive():
            if self.manifest_path.exists() or self.manifest_path.is_symlink():
                manifest = self._read_json(self.manifest_path)
                if manifest.get('workspace_id') != self.workspace_id or manifest.get('schema_version') != SCHEMA_VERSION:
                    raise ArtifactWorkspaceError('artifact_workspace_manifest_invalid', 500)
                if not self._branch_path(branch).exists():
                    raise ArtifactWorkspaceError('artifact_workspace_default_branch_missing', 500)
                return {'created': False, 'manifest': manifest, 'head': self._branch_ref(branch)['head']}
            prepared_files = self._validate_files(initial_files or {})
            created = _now()
            manifest = {'schema_version': SCHEMA_VERSION, 'workspace_id': self.workspace_id, 'created_at': created, 'default_branch': branch, 'limits': self.limits, 'retention': {'automatic_deletion': 'never', 'prune_policy': 'unreachable_only'}}
            self._ensure_blob_capacity(prepared_files)
            entries = {path: {'sha256': self._put_blob(data), 'byte_length': len(data)} for path, data in prepared_files.items()}
            payload = {'schema_version': SCHEMA_VERSION, 'workspace_id': self.workspace_id, 'parents': [], 'message': 'Initial snapshot', 'author': 'IAlocal', 'created_at': created, 'files': entries}
            commit_id = self._commit_id(payload)
            commit = {'commit_id': commit_id, **payload}
            self._atomic_write(self.commits_dir / (commit_id + '.json'), _canonical(commit), immutable=True)
            self._write_branch_ref(branch, commit_id, 0, created_at=created)
            self._atomic_write(self.manifest_path, _canonical(manifest), immutable=True)
            return {'created': True, 'manifest': manifest, 'head': commit_id}

    def manifest(self) -> dict[str, Any]:
        with self._exclusive():
            manifest = self._read_json(self.manifest_path)
            if manifest.get('workspace_id') != self.workspace_id or manifest.get('schema_version') != SCHEMA_VERSION:
                raise ArtifactWorkspaceError('artifact_workspace_manifest_invalid', 500)
            return manifest

    def head(self, branch: str='main') -> dict[str, Any]:
        with self._exclusive():
            ref = self._branch_ref(self._branch_name(branch))
            return {'branch': branch, 'head': ref['head'], 'revision': ref['revision']}

    def list_branches(self) -> list[dict[str, Any]]:
        with self._exclusive():
            result = []
            for path in sorted(self.branches_dir.glob('*.json')):
                self._check_regular(path)
                ref = self._read_json(path, 64 * 1024)
                if ref.get('workspace_id') != self.workspace_id or not isinstance(ref.get('name'), str):
                    raise ArtifactWorkspaceError('artifact_workspace_branch_invalid', 500)
                checked = self._branch_ref(ref['name'])
                if path != self._branch_path(checked['name']):
                    raise ArtifactWorkspaceError('artifact_workspace_branch_invalid', 500)
                result.append({'name': checked['name'], 'head': checked['head'], 'revision': checked['revision']})
            return sorted(result, key=lambda item: item['name'])

    def list_branches_unlocked(self) -> list[dict[str, Any]]:
        result = []
        for path in self.branches_dir.glob('*.json'):
            self._check_regular(path)
            ref = self._read_json(path, 64 * 1024)
            if ref.get('workspace_id') != self.workspace_id or not isinstance(ref.get('name'), str):
                raise ArtifactWorkspaceError('artifact_workspace_branch_invalid', 500)
            checked = self._branch_ref(ref['name'])
            if path != self._branch_path(checked['name']):
                raise ArtifactWorkspaceError('artifact_workspace_branch_invalid', 500)
            result.append({'name': checked['name'], 'head': checked['head']})
        return sorted(result, key=lambda item: item['name'])
