from __future__ import annotations
from pathlib import Path, PurePosixPath
import json, os, re, stat, hashlib, uuid
from typing import Any, Mapping
from artifact_workspace_base import (ArtifactWorkspaceError, SCHEMA_VERSION, MAX_BRANCHES_HARD, MAX_COMMITS_HARD, MAX_FILES_HARD, MAX_FILE_BYTES_HARD, MAX_TOTAL_BYTES_HARD, MAX_PATH_CHARS, MAX_MESSAGE_CHARS, MAX_AUTHOR_CHARS, _ID_RE, _BRANCH_RE, _now, _canonical, _digest)

class _WorkspaceRecovery:

    def verify(self) -> dict[str, Any]:
        with self._exclusive():
            manifest = self._read_json(self.manifest_path)
            if manifest.get('schema_version') != SCHEMA_VERSION or manifest.get('workspace_id') != self.workspace_id:
                raise ArtifactWorkspaceError('artifact_workspace_manifest_invalid', 500)
            branch_refs = self.list_branches_unlocked()
            reachable: set[str] = set()
            blob_hashes: set[str] = set()
            pending = [item['head'] for item in branch_refs]
            while pending:
                commit_id = pending.pop()
                if commit_id in reachable:
                    continue
                commit = self._load_commit(commit_id)
                reachable.add(commit_id)
                for path, metadata in commit['files'].items():
                    self._validate_relative_path(path)
                    blob_hashes.add(metadata['sha256'])
                    data = self._get_blob(metadata['sha256'])
                    if len(data) != metadata['byte_length']:
                        raise ArtifactWorkspaceError('artifact_workspace_blob_integrity_failed', 500)
                parents = commit.get('parents')
                if not isinstance(parents, list) or len(parents) > 1 or any((not isinstance(x, str) for x in parents)):
                    raise ArtifactWorkspaceError('artifact_workspace_commit_invalid', 500)
                pending.extend(parents)
            return {'status': 'passed', 'branch_count': len(branch_refs), 'reachable_commit_count': len(reachable), 'reachable_blob_count': len(blob_hashes)}

    def recover(self) -> dict[str, Any]:
        """Remove only abandoned temporary files, then verify every reachable object."""
        with self._exclusive():
            removed = 0
            for folder in (self.tmp_dir, self.blobs_dir, self.commits_dir, self.branches_dir):
                for path in folder.rglob('.tmp-*'):
                    self._check_directory_chain(path.parent)
                    self._check_regular(path)
                    path.unlink()
                    removed += 1
            verification = self.verify_unlocked()
            return {'recovered': True, 'temporary_files_removed': removed, **verification}

    def verify_unlocked(self) -> dict[str, Any]:
        manifest = self._read_json(self.manifest_path)
        if manifest.get('schema_version') != SCHEMA_VERSION or manifest.get('workspace_id') != self.workspace_id:
            raise ArtifactWorkspaceError('artifact_workspace_manifest_invalid', 500)
        refs = self.list_branches_unlocked()
        reachable: set[str] = set()
        blobs: set[str] = set()
        pending = [item['head'] for item in refs]
        while pending:
            commit_id = pending.pop()
            if commit_id in reachable:
                continue
            commit = self._load_commit(commit_id)
            reachable.add(commit_id)
            for path, metadata in commit['files'].items():
                self._validate_relative_path(path)
                data = self._get_blob(metadata['sha256'])
                if len(data) != metadata['byte_length']:
                    raise ArtifactWorkspaceError('artifact_workspace_blob_integrity_failed', 500)
                blobs.add(metadata['sha256'])
            parents = commit.get('parents')
            if not isinstance(parents, list) or len(parents) > 1:
                raise ArtifactWorkspaceError('artifact_workspace_commit_invalid', 500)
            pending.extend(parents)
        return {'status': 'passed', 'branch_count': len(refs), 'reachable_commit_count': len(reachable), 'reachable_blob_count': len(blobs)}

    def prune_unreachable(self) -> dict[str, int]:
        """Delete only commits/blobs unreachable from every branch; never truncate live history."""
        with self._exclusive():
            self.verify_unlocked()
            reachable_commits: set[str] = set()
            reachable_blobs: set[str] = set()
            pending = [item['head'] for item in self.list_branches_unlocked()]
            while pending:
                commit_id = pending.pop()
                if commit_id in reachable_commits:
                    continue
                commit = self._load_commit(commit_id)
                reachable_commits.add(commit_id)
                for metadata in commit['files'].values():
                    reachable_blobs.add(metadata['sha256'])
                pending.extend(commit['parents'])
            removed_commits = 0
            for path in self.commits_dir.glob('*.json'):
                self._check_regular(path)
                if path.stem not in reachable_commits:
                    path.unlink()
                    removed_commits += 1
            removed_blobs = 0
            for path in self.blobs_dir.glob('*/*'):
                self._check_directory_chain(path.parent)
                self._check_regular(path)
                if path.name not in reachable_blobs:
                    path.unlink()
                    removed_blobs += 1
            return {'removed_commits': removed_commits, 'removed_blobs': removed_blobs}
