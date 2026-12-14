from __future__ import annotations
from pathlib import Path, PurePosixPath
import json, os, re, stat, hashlib, uuid
from typing import Any, Mapping
from artifact_workspace_base import (ArtifactWorkspaceError, SCHEMA_VERSION, MAX_BRANCHES_HARD, MAX_COMMITS_HARD, MAX_FILES_HARD, MAX_FILE_BYTES_HARD, MAX_TOTAL_BYTES_HARD, MAX_PATH_CHARS, MAX_MESSAGE_CHARS, MAX_AUTHOR_CHARS, _ID_RE, _BRANCH_RE, _now, _canonical, _digest)

class _WorkspaceOperations:

    def create_branch(self, name: str, *, from_branch: str='main', expected_source_head: str, expected_source_revision: int | None=None) -> dict[str, Any]:
        target = self._branch_name(name)
        source = self._branch_name(from_branch)
        if not isinstance(expected_source_head, str) or not _ID_RE.fullmatch(expected_source_head):
            raise ArtifactWorkspaceError('artifact_workspace_expected_head_required')
        with self._exclusive():
            source_ref = self._branch_ref(source)
            if source_ref['head'] != expected_source_head or (expected_source_revision is not None and source_ref['revision'] != expected_source_revision):
                raise ArtifactWorkspaceError('artifact_workspace_stale_revision', 409, diagnostics={'current_head': source_ref['head'], 'current_revision': source_ref['revision']})
            target_path = self._branch_path(target)
            if target_path.exists() or target_path.is_symlink():
                raise ArtifactWorkspaceError('artifact_workspace_branch_exists', 409)
            if len(list(self.branches_dir.glob('*.json'))) >= self.limits['max_branches']:
                raise ArtifactWorkspaceError('artifact_workspace_branch_limit', 413)
            self._load_commit(source_ref['head'])
            self._write_branch_ref(target, source_ref['head'], 0)
            return {'branch': target, 'head': source_ref['head'], 'revision': 0}

    def delete_branch(self, branch: str, *, expected_head: str) -> dict[str, Any]:
        """Delete a non-default branch only when its observed head still matches."""
        name = self._branch_name(branch)
        with self._exclusive():
            manifest = self._read_json(self.manifest_path)
            if name == manifest.get('default_branch'):
                raise ArtifactWorkspaceError('artifact_workspace_default_branch_protected', 409)
            ref = self._branch_ref(name)
            if ref['head'] != expected_head:
                raise ArtifactWorkspaceError('artifact_workspace_stale_revision', 409, diagnostics={'current_head': ref['head']})
            path = self._branch_path(name)
            self._check_directory_chain(path.parent)
            self._check_regular(path)
            path.unlink()
            directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
            return {'deleted': True, 'branch': name, 'head': ref['head']}

    def compact_branch_history(self, branch: str, *, expected_head: str, message: str='Retention checkpoint', author: str='IAlocal') -> dict[str, Any]:
        """Create an explicit root snapshot, retaining current files while dropping this branch's ancestry.

        This is a history-pruning operation, not a normal commit. It is deliberately explicit;
        callers must decide when losing this branch's older commit ancestry is acceptable.
        Blobs remain content-addressed and are collected only when no branch references them.
        """
        name = self._branch_name(branch)
        if not isinstance(expected_head, str) or not _ID_RE.fullmatch(expected_head):
            raise ArtifactWorkspaceError('artifact_workspace_expected_head_required')
        if not isinstance(message, str) or not message.strip() or len(message) > MAX_MESSAGE_CHARS:
            raise ArtifactWorkspaceError('artifact_workspace_invalid_message')
        if not isinstance(author, str) or not author.strip() or len(author) > MAX_AUTHOR_CHARS:
            raise ArtifactWorkspaceError('artifact_workspace_invalid_author')
        with self._exclusive():
            ref = self._branch_ref(name)
            if ref['head'] != expected_head:
                raise ArtifactWorkspaceError('artifact_workspace_stale_revision', 409, diagnostics={'current_head': ref['head']})
            if len(list(self.commits_dir.glob('*.json'))) >= MAX_COMMITS_HARD:
                raise ArtifactWorkspaceError('artifact_workspace_hard_commit_limit', 413)
            previous = self._load_commit(ref['head'])
            payload = {'schema_version': SCHEMA_VERSION, 'workspace_id': self.workspace_id, 'parents': [], 'message': message.strip(), 'author': author.strip(), 'created_at': _now(), 'files': previous['files']}
            commit_id = self._commit_id(payload)
            self._atomic_write(self.commits_dir / (commit_id + '.json'), _canonical({'commit_id': commit_id, **payload}), immutable=True)
            revision = ref['revision'] + 1
            self._write_branch_ref(name, commit_id, revision, created_at=ref['created_at'])
            return {'commit_id': commit_id, 'branch': name, 'revision': revision, 'parent': None, 'checkpointed_from': expected_head, 'file_count': len(previous['files']), 'created_at': payload['created_at']}

    def _build_entries(self, files: dict[str, bytes]) -> dict[str, dict[str, Any]]:
        return {path: {'sha256': self._put_blob(data), 'byte_length': len(data)} for path, data in files.items()}

    def commit_files(self, branch: str, files: Mapping[str, bytes | str], *, expected_head: str, message: str, author: str='IAlocal', expected_revision: int | None=None) -> dict[str, Any]:
        branch = self._branch_name(branch)
        if not isinstance(expected_head, str) or not _ID_RE.fullmatch(expected_head):
            raise ArtifactWorkspaceError('artifact_workspace_expected_head_required')
        if not isinstance(message, str) or not message.strip() or len(message) > MAX_MESSAGE_CHARS:
            raise ArtifactWorkspaceError('artifact_workspace_invalid_message')
        if not isinstance(author, str) or not author.strip() or len(author) > MAX_AUTHOR_CHARS:
            raise ArtifactWorkspaceError('artifact_workspace_invalid_author')
        with self._exclusive():
            # Load persisted manifest limits under the same lock before validating input.
            normalized = self._validate_files(files)
            ref = self._branch_ref(branch)
            if ref['head'] != expected_head or (expected_revision is not None and ref['revision'] != expected_revision):
                raise ArtifactWorkspaceError('artifact_workspace_stale_revision', 409, diagnostics={'current_head': ref['head'], 'current_revision': ref['revision']})
            commit_paths = list(self.commits_dir.glob('*.json'))
            if len(commit_paths) >= self.limits['max_commits']:
                raise ArtifactWorkspaceError('artifact_workspace_retention_limit', 413, diagnostics={'policy': 'unreachable_only', 'hint': 'Prune unreachable history or archive the workspace; reachable history is never deleted automatically.'})
            self._ensure_blob_capacity(normalized)
            entries = self._build_entries(normalized)
            payload = {'schema_version': SCHEMA_VERSION, 'workspace_id': self.workspace_id, 'parents': [ref['head']], 'message': message.strip(), 'author': author.strip(), 'created_at': _now(), 'files': entries}
            commit_id = self._commit_id(payload)
            commit = {'commit_id': commit_id, **payload}
            self._atomic_write(self.commits_dir / (commit_id + '.json'), _canonical(commit), immutable=True)
            new_revision = ref['revision'] + 1
            self._write_branch_ref(branch, commit_id, new_revision, created_at=ref['created_at'])
            return {'commit_id': commit_id, 'branch': branch, 'revision': new_revision, 'parent': ref['head'], 'file_count': len(entries), 'total_bytes': sum((item['byte_length'] for item in entries.values())), 'files': entries, 'created_at': payload['created_at']}

    def read_snapshot(self, branch: str='main', *, commit_id: str | None=None) -> dict[str, Any]:
        with self._exclusive():
            ref = self._branch_ref(self._branch_name(branch))
            target = commit_id or ref['head']
            commit = self._load_commit(target)
            files: dict[str, bytes] = {}
            for path, metadata in commit['files'].items():
                self._validate_relative_path(path)
                if not isinstance(metadata, dict) or type(metadata.get('byte_length')) is not int:
                    raise ArtifactWorkspaceError('artifact_workspace_commit_invalid', 500)
                blob = self._get_blob(metadata.get('sha256'))
                if len(blob) != metadata['byte_length']:
                    raise ArtifactWorkspaceError('artifact_workspace_blob_integrity_failed', 500)
                files[path] = blob
            return {'workspace_id': self.workspace_id, 'branch': branch, 'head': target, 'revision': ref['revision'], 'commit': commit, 'files': files}

    def read_file(self, branch: str, path: str) -> bytes:
        relative = self._validate_relative_path(path)
        snapshot = self.read_snapshot(branch)
        try:
            return snapshot['files'][relative]
        except KeyError:
            raise ArtifactWorkspaceError('artifact_workspace_file_not_found', 404) from None

    def commit_surgical_edits(self, branch: str, raw_files: list[dict[str, Any]], raw_edits: Any, *, expected_head: str, message: str, author: str='IAlocal') -> dict[str, Any]:
        """Reuse artifact_editing's exact-anchor transaction; do not implement another patcher."""
        if not isinstance(raw_files, list) or not raw_files:
            raise ArtifactWorkspaceError('artifact_workspace_edit_context_invalid')
        snapshot = self.read_snapshot(branch)
        if snapshot['head'] != expected_head:
            raise ArtifactWorkspaceError('artifact_workspace_stale_revision', 409, diagnostics={'current_head': snapshot['head']})
        selected: list[dict[str, Any]] = []
        for item in raw_files:
            if not isinstance(item, dict):
                raise ArtifactWorkspaceError('artifact_workspace_edit_context_invalid')
            path = self._validate_relative_path(item.get('filename'))
            if '/' in path:
                raise ArtifactWorkspaceError('artifact_workspace_surgical_nested_path_unsupported', 400)
            content = snapshot['files'].get(path)
            if content is None:
                raise ArtifactWorkspaceError('artifact_workspace_file_not_found', 404)
            try:
                text_content = content.decode('utf-8', errors='strict')
            except UnicodeDecodeError:
                raise ArtifactWorkspaceError('artifact_workspace_surgical_binary_file', 400) from None
            selected.append({'filename': path, 'language': item.get('language'), 'content': text_content, 'editable': item.get('editable')})
        try:
            import artifact_editing
            context = artifact_editing.normalize_artifact_context(selected)
            applied = artifact_editing.apply_surgical_edits(context, raw_edits)
        except Exception as exc:
            code = getattr(exc, 'code', 'artifact_workspace_surgical_edit_failed')
            raise ArtifactWorkspaceError(str(code), 409) from exc
        updated = dict(snapshot['files'])
        for item in applied['files']:
            updated[item['filename']] = item['content'].encode('utf-8')
        receipt = self.commit_files(branch, updated, expected_head=expected_head, message=message, author=author)
        return {'commit': receipt, 'edit': applied}

    def restore_commit(self, branch: str, target_commit: str, *, expected_head: str, message: str='Restore previous snapshot', author: str='IAlocal') -> dict[str, Any]:
        target = self.read_snapshot(branch, commit_id=target_commit)
        return self.commit_files(branch, target['files'], expected_head=expected_head, message=message, author=author)
