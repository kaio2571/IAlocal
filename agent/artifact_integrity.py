# SPDX-License-Identifier: GPL-2.0-only
"""Atomic model artifact staging, streaming SHA-256 verification, manifests, and rollback.

Closes the download integrity and atomic publication gap documented in
docs/roadmap/model-downloads-professional-gap-audit-2026-12-12.md using
Python 3.10+ standard library primitives only.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import secrets
import stat
from pathlib import Path
from typing import Any, BinaryIO

MANIFEST_FILENAME = ".ialocal-manifest.json"
MANIFEST_SCHEMA_VERSION = 1
BACKUP_SUFFIX = ".ialocal-prev"
DEFAULT_CHUNK_SIZE = 1024 * 1024  # 1 MiB


class IntegrityError(RuntimeError):
    """Structured error raised on artifact verification, staging, or rollback failures."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code
        self.message = message or code


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _fsync_directory(directory: Path) -> None:
    """Best-effort directory fsync so atomic renames are durable on Linux filesystems."""
    try:
        fd = os.open(str(directory), os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".{path.name}.part.{os.getpid()}.{secrets.token_hex(6)}"
    encoded = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    try:
        with open(tmp_path, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, path)
        _fsync_directory(path.parent)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _normalize_sha256(digest: str) -> str:
    cleaned = digest.strip().lower()
    if len(cleaned) != 64 or any(ch not in "0123456789abcdef" for ch in cleaned):
        raise IntegrityError("invalid_sha256", f"Invalid SHA-256 hex digest: {digest!r}")
    return cleaned


def compute_sha256(path: Path, *, chunk_size: int = DEFAULT_CHUNK_SIZE) -> tuple[str, int]:
    """Stream-hash a regular file and return (sha256_hex, byte_size)."""
    target = Path(path)
    if target.is_symlink():
        raise IntegrityError("symlink_not_allowed", f"Refusing to hash symlink: {target}")
    if not target.is_file():
        raise IntegrityError("artifact_missing", f"Artifact not found: {target}")
    hasher = hashlib.sha256()
    total = 0
    with open(target, "rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
            total += len(chunk)
    return hasher.hexdigest(), total


def file_manifest_path(destination: Path) -> Path:
    """Return the sidecar manifest path for a single published artifact file."""
    return destination.parent / f"{destination.name}{MANIFEST_FILENAME}"


def backup_path_for(destination: Path) -> Path:
    """Return the backup path used for atomic rollback of a published artifact."""
    return destination.parent / f"{destination.name}{BACKUP_SUFFIX}"


def stage_and_publish_file(
    source: Path | BinaryIO,
    destination: Path,
    *,
    expected_sha256: str | None = None,
    metadata: dict[str, Any] | None = None,
    keep_backup: bool = True,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> dict[str, Any]:
    """Stage an artifact to a .part file, verify SHA-256, and atomically publish it.

    If expected_sha256 does not match, the staged .part file is removed
    and destination is left completely untouched.
    """
    dest = Path(destination)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink():
        raise IntegrityError("symlink_not_allowed", f"Destination cannot be a symlink: {dest}")

    expected = _normalize_sha256(expected_sha256) if expected_sha256 is not None else None
    part_path = dest.parent / f".{dest.name}.part.{os.getpid()}.{secrets.token_hex(6)}"
    hasher = hashlib.sha256()
    total_bytes = 0

    try:
        if isinstance(source, (str, os.PathLike)):
            src_path = Path(source)
            if src_path.is_symlink() or not src_path.is_file():
                raise IntegrityError("source_missing", f"Source artifact not found: {src_path}")
            with open(src_path, "rb") as reader, open(part_path, "wb") as writer:
                while True:
                    chunk = reader.read(chunk_size)
                    if not chunk:
                        break
                    hasher.update(chunk)
                    writer.write(chunk)
                    total_bytes += len(chunk)
                writer.flush()
                os.fsync(writer.fileno())
        else:
            with open(part_path, "wb") as writer:
                while True:
                    chunk = source.read(chunk_size)
                    if not chunk:
                        break
                    hasher.update(chunk)
                    writer.write(chunk)
                    total_bytes += len(chunk)
                writer.flush()
                os.fsync(writer.fileno())

        actual_sha256 = hasher.hexdigest()
        if expected is not None and actual_sha256 != expected:
            raise IntegrityError(
                "sha256_mismatch",
                f"SHA-256 mismatch for {dest.name}: expected {expected}, got {actual_sha256}",
            )

        backup_created = False
        backup_file = backup_path_for(dest)
        manifest_file = file_manifest_path(dest)
        backup_manifest_file = backup_path_for(manifest_file)

        if keep_backup and dest.exists():
            os.replace(dest, backup_file)
            backup_created = True
            if manifest_file.exists():
                os.replace(manifest_file, backup_manifest_file)

        os.replace(part_path, dest)
        _fsync_directory(dest.parent)

        manifest = {
            "schema_version": MANIFEST_SCHEMA_VERSION,
            "kind": "single_file",
            "filename": dest.name,
            "sha256": actual_sha256,
            "size_bytes": total_bytes,
            "verified": True,
            "expected_sha256_checked": expected is not None,
            "backup_available": backup_created or backup_file.exists(),
            "published_at": _utc_now(),
            "metadata": dict(metadata or {}),
        }
        _atomic_write_json(manifest_file, manifest)
        return manifest
    except Exception:
        try:
            part_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def rollback_file(destination: Path) -> dict[str, Any]:
    """Atomically restore the previous backup of a published artifact file."""
    dest = Path(destination)
    backup_file = backup_path_for(dest)
    manifest_file = file_manifest_path(dest)
    backup_manifest_file = backup_path_for(manifest_file)

    if not backup_file.is_file() or backup_file.is_symlink():
        raise IntegrityError("rollback_unavailable", f"No rollback backup available for {dest}")

    sha256_hex, size_bytes = compute_sha256(backup_file)
    os.replace(backup_file, dest)
    if backup_manifest_file.is_file() and not backup_manifest_file.is_symlink():
        os.replace(backup_manifest_file, manifest_file)
    else:
        _atomic_write_json(
            manifest_file,
            {
                "schema_version": MANIFEST_SCHEMA_VERSION,
                "kind": "single_file",
                "filename": dest.name,
                "sha256": sha256_hex,
                "size_bytes": size_bytes,
                "verified": True,
                "rolled_back_at": _utc_now(),
                "backup_available": False,
                "metadata": {},
            },
        )
    _fsync_directory(dest.parent)
    return {
        "status": "rolled_back",
        "path": str(dest),
        "sha256": sha256_hex,
        "size_bytes": size_bytes,
        "rolled_back_at": _utc_now(),
    }


def write_directory_manifest(
    directory: Path,
    *,
    source_info: dict[str, Any] | None = None,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> dict[str, Any]:
    """Compute streaming SHA-256 digests for all regular files in directory and write .ialocal-manifest.json."""
    root = Path(directory).resolve()
    if not root.is_dir():
        raise IntegrityError("directory_missing", f"Artifact directory not found: {root}")

    entries: list[dict[str, Any]] = []
    total_bytes = 0
    aggregate = hashlib.sha256()

    for current_root, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        filenames.sort()
        current_path = Path(current_root)
        dirnames[:] = [d for d in dirnames if not d.startswith(".cache")]
        for name in filenames:
            if name == MANIFEST_FILENAME or name.endswith(BACKUP_SUFFIX) or ".part." in name:
                continue
            file_path = current_path / name
            try:
                st = os.lstat(file_path)
            except OSError as exc:
                raise IntegrityError("stat_failed", str(exc)) from exc
            if stat.S_ISLNK(st.st_mode):
                resolved = file_path.resolve()
                try:
                    resolved.relative_to(root)
                except ValueError as exc:
                    raise IntegrityError(
                        "path_escape",
                        f"Symlink escapes artifact directory: {file_path}",
                    ) from exc
                continue
            if not stat.S_ISREG(st.st_mode):
                continue

            rel_path = file_path.relative_to(root).as_posix()
            digest, size = compute_sha256(file_path, chunk_size=chunk_size)
            entries.append({
                "path": rel_path,
                "sha256": digest,
                "size_bytes": size,
            })
            total_bytes += size
            aggregate.update(f"{rel_path}:{size}:{digest}\n".encode("utf-8"))

    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "kind": "directory",
        "file_count": len(entries),
        "total_bytes": total_bytes,
        "manifest_digest": aggregate.hexdigest(),
        "published_at": _utc_now(),
        "source": dict(source_info or {}),
        "files": entries,
    }
    _atomic_write_json(root / MANIFEST_FILENAME, manifest)
    return manifest


def verify_directory_manifest(
    directory: Path,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> dict[str, Any]:
    """Verify all files listed in directory/.ialocal-manifest.json against their SHA-256 digests."""
    root = Path(directory).resolve()
    manifest_path = root / MANIFEST_FILENAME
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise IntegrityError("manifest_missing", f"Manifest not found in {root}")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise IntegrityError("manifest_corrupt", str(exc)) from exc

    files = manifest.get("files")
    if not isinstance(files, list):
        raise IntegrityError("manifest_invalid", "Manifest missing 'files' list")

    verified_count = 0
    missing_files: list[str] = []
    mismatches: list[dict[str, Any]] = []

    for item in files:
        if not isinstance(item, dict):
            continue
        rel = str(item.get("path") or "")
        expected = str(item.get("sha256") or "").lower()
        target = (root / rel).resolve()
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise IntegrityError("path_escape", f"Manifest path escapes root: {rel}") from exc
        if not target.is_file() or target.is_symlink():
            missing_files.append(rel)
            continue
        actual, size = compute_sha256(target, chunk_size=chunk_size)
        if actual != expected:
            mismatches.append({
                "path": rel,
                "expected_sha256": expected,
                "actual_sha256": actual,
                "size_bytes": size,
            })
        else:
            verified_count += 1

    ok = not missing_files and not mismatches and verified_count == len(files)
    return {
        "ok": ok,
        "directory": str(root),
        "manifest_digest": manifest.get("manifest_digest", ""),
        "expected_files": len(files),
        "verified_files": verified_count,
        "missing_files": missing_files,
        "mismatches": mismatches,
    }
