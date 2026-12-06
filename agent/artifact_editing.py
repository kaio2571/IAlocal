"""Strict, in-memory edits for artifacts previously generated in chat.

Edits are accepted only as exact, unique and non-overlapping replacements.
No fuzzy matching, filesystem writes, execution, or partial multi-file commits.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import re
from typing import Any

import artifact_validator

MAX_ARTIFACTS = 12
MAX_FILE_BYTES = 120_000
MAX_TOTAL_BYTES = 300_000
MAX_OPERATIONS_PER_FILE = 24
MAX_ANCHOR_BYTES = 64_000
MAX_REPLACEMENT_BYTES = 64_000
MAX_REASON_CHARS = 240


class ArtifactEditError(ValueError):
    """A surgical edit could not be applied without ambiguity or regression."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _sha256(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def normalize_artifact_context(raw_files: Any) -> list[dict[str, Any]]:
    """Validate the immutable source bundle sent by the chat client."""
    if not isinstance(raw_files, list) or not 1 <= len(raw_files) <= MAX_ARTIFACTS:
        raise ArtifactEditError("artifact_context_invalid")

    files: list[dict[str, Any]] = []
    seen: set[str] = set()
    total_bytes = 0
    editable_count = 0

    for item in raw_files:
        if not isinstance(item, dict):
            raise ArtifactEditError("artifact_context_invalid")
        filename = item.get("filename")
        language = item.get("language")
        content = item.get("content")
        editable = item.get("editable")
        if (
            not isinstance(filename, str)
            or not filename
            or len(filename) > 100
            or "/" in filename
            or "\\" in filename
            or filename in {".", ".."}
            or any(ord(char) < 32 or ord(char) == 127 for char in filename)
            or not isinstance(language, str)
            or not re.fullmatch(r"[A-Za-z0-9_+#.-]{1,24}", language)
            or not isinstance(content, str)
            or not content.strip()
            or "\x00" in content
            or not isinstance(editable, bool)
        ):
            raise ArtifactEditError("artifact_context_invalid")
        try:
            encoded = content.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise ArtifactEditError("artifact_context_invalid") from exc
        if len(encoded) > MAX_FILE_BYTES:
            raise ArtifactEditError("artifact_context_too_large")
        total_bytes += len(encoded)
        if total_bytes > MAX_TOTAL_BYTES:
            raise ArtifactEditError("artifact_context_too_large")

        key = filename.casefold()
        if key in seen:
            raise ArtifactEditError("artifact_context_invalid")
        seen.add(key)

        digest = _sha256(content)
        supplied_digest = item.get("sha256")
        if supplied_digest is not None and supplied_digest != digest:
            raise ArtifactEditError("artifact_base_integrity_mismatch")

        if editable:
            editable_count += 1
        generated_at = item.get("generated_at")
        if isinstance(generated_at, bool) or not isinstance(generated_at, (int, float)):
            generated_at = None
        else:
            generated_at = int(generated_at)
            if generated_at <= 0:
                generated_at = None

        files.append({
            "filename": filename,
            "language": language.lower(),
            "content": content,
            "editable": editable,
            "base_sha256": digest,
            "generated_at": generated_at,
        })

    if editable_count == 0:
        raise ArtifactEditError("artifact_edit_target_not_allowed")
    return files


def _error_counts(filename: str, language: str, content: str) -> Counter[tuple[str, str]]:
    report = artifact_validator.validate_artifact(filename, language, content)
    return Counter(
        (str(item.get("code") or ""), str(item.get("detail") or ""))
        for item in report.get("findings", [])
        if item.get("severity") == "error"
    )


def apply_surgical_edits(
    source_files: list[dict[str, Any]],
    raw_edits: Any,
) -> dict[str, Any]:
    """Apply exact replacements as one logical transaction across the bundle."""
    if not isinstance(raw_edits, list) or not 1 <= len(raw_edits) <= MAX_ARTIFACTS:
        raise ArtifactEditError("artifact_edit_no_changes")

    by_name = {item["filename"].casefold(): item for item in source_files}
    prepared: dict[str, tuple[dict[str, Any], str, list[str], int]] = {}
    seen_files: set[str] = set()

    for edit in raw_edits:
        if not isinstance(edit, dict):
            raise ArtifactEditError("artifact_patch_invalid")
        filename = edit.get("filename")
        operations = edit.get("operations")
        if not isinstance(filename, str) or not isinstance(operations, list):
            raise ArtifactEditError("artifact_patch_invalid")
        key = filename.casefold()
        source = by_name.get(key)
        if source is None or not source["editable"]:
            raise ArtifactEditError("artifact_edit_target_not_allowed")
        if key in seen_files:
            raise ArtifactEditError("artifact_patch_invalid")
        seen_files.add(key)
        if not 1 <= len(operations) <= MAX_OPERATIONS_PER_FILE:
            raise ArtifactEditError("artifact_patch_invalid")

        original = source["content"]
        spans: list[tuple[int, int, str]] = []
        reasons: list[str] = []
        for operation in operations:
            if not isinstance(operation, dict):
                raise ArtifactEditError("artifact_patch_invalid")
            find = operation.get("find")
            replace = operation.get("replace")
            reason = operation.get("reason", "")
            if (
                not isinstance(find, str)
                or not find.strip()
                or "\x00" in find
                or not isinstance(replace, str)
                or "\x00" in replace
                or find == replace
                or not isinstance(reason, str)
            ):
                raise ArtifactEditError("artifact_patch_invalid")
            try:
                find_size = len(find.encode("utf-8", errors="strict"))
                replace_size = len(replace.encode("utf-8", errors="strict"))
            except UnicodeEncodeError as exc:
                raise ArtifactEditError("artifact_patch_invalid") from exc
            if find_size > MAX_ANCHOR_BYTES or replace_size > MAX_REPLACEMENT_BYTES:
                raise ArtifactEditError("artifact_patch_too_large")
            occurrences = original.count(find)
            if occurrences == 0:
                raise ArtifactEditError("artifact_patch_anchor_missing")
            if occurrences != 1:
                raise ArtifactEditError("artifact_patch_anchor_ambiguous")
            start = original.find(find)
            spans.append((start, start + len(find), replace))
            if reason.strip():
                reasons.append(reason.strip()[:MAX_REASON_CHARS])

        ordered = sorted(spans, key=lambda item: item[0])
        for previous, current in zip(ordered, ordered[1:]):
            if current[0] < previous[1]:
                raise ArtifactEditError("artifact_patch_overlap")

        patched = original
        for start, end, replacement in sorted(spans, key=lambda item: item[0], reverse=True):
            patched = patched[:start] + replacement + patched[end:]

        if patched == original:
            raise ArtifactEditError("artifact_edit_no_changes")
        if not patched.strip() or len(patched.encode("utf-8")) > MAX_FILE_BYTES:
            raise ArtifactEditError("artifact_patch_too_large")

        before_errors = _error_counts(source["filename"], source["language"], original)
        after_errors = _error_counts(source["filename"], source["language"], patched)
        if any(after_errors[key] > before_errors[key] for key in after_errors):
            raise ArtifactEditError("artifact_patch_validation_failed")

        prepared[key] = (source, patched, reasons, len(operations))

    # All anchors and static checks must pass before any resulting file is returned.
    output_files: list[dict[str, Any]] = []
    file_edits: list[dict[str, Any]] = []
    for source in source_files:
        result_file = {
            "filename": source["filename"],
            "language": source["language"],
            "content": source["content"],
        }
        changed = prepared.get(source["filename"].casefold())
        if changed is not None:
            _, patched, reasons, operation_count = changed
            metadata = {
                "mode": "surgical",
                "base_sha256": source["base_sha256"],
                "result_sha256": _sha256(patched),
                "operation_count": operation_count,
                "changes": reasons[:MAX_OPERATIONS_PER_FILE],
            }
            result_file["content"] = patched
            result_file["edit"] = metadata
            file_edits.append({"filename": source["filename"], **metadata})
        output_files.append(result_file)

    if not file_edits:
        raise ArtifactEditError("artifact_edit_no_changes")

    snapshot_material = json.dumps(
        [{"filename": item["filename"], "base_sha256": item["base_sha256"]} for item in source_files],
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return {
        "files": output_files,
        "file_edits": file_edits,
        "operation_count": sum(item["operation_count"] for item in file_edits),
        "snapshot_id": _sha256(snapshot_material),
    }
