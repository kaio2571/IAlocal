# SPDX-License-Identifier: GPL-3.0-or-later
"""Streaming local and upstream integrity verification for downloaded artifacts.

A locally computed digest proves only the current bytes' identity. Source
integrity is reported separately and requires a digest obtained from the
immutable upstream revision (HF LFS SHA-256 or Git blob SHA-1).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import secrets
import stat
from pathlib import Path
from typing import Any

MANIFEST_FILENAME = ".ialocal-manifest.json"
CHUNK_SIZE = 1024 * 1024
LARGE_ARTIFACT_THRESHOLD = 64 * 1024 * 1024
WEIGHT_SUFFIXES = {".safetensors", ".gguf", ".bin", ".onnx", ".pt", ".pth", ".ckpt"}


class IntegrityError(RuntimeError):
    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


def _safe_relative(value: Any) -> Path:
    if not isinstance(value, str) or not value or "\\" in value:
        raise IntegrityError("invalid_manifest_path")
    relative = Path(value)
    if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
        raise IntegrityError("invalid_manifest_path")
    return relative


def _sha256_stream(path: Path, chunk_size: int = CHUNK_SIZE) -> tuple[str, int]:
    if path.is_symlink() or not path.is_file():
        raise IntegrityError("artifact_not_regular_file", str(path))
    digest = hashlib.sha256()
    count = 0
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
            count += len(chunk)
    return digest.hexdigest(), count


def _git_blob_sha1(path: Path, size: int) -> str:
    digest = hashlib.sha1()
    digest.update(f"blob {size}\0".encode("ascii"))
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def verify_source_files(directory: Path, files: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify a downloaded snapshot against immutable hashes collected from HF metadata."""
    requested_root = Path(directory)
    if requested_root.is_symlink():
        raise IntegrityError("directory_symlink")
    root = requested_root.resolve(strict=True)
    if not root.is_dir():
        raise IntegrityError("directory_invalid")
    verified: list[dict[str, Any]] = []
    mismatches: list[dict[str, str]] = []
    missing: list[str] = []
    unavailable: list[str] = []
    for item in files:
        if not isinstance(item, dict):
            raise IntegrityError("invalid_source_file_entry")
        relative = _safe_relative(item.get("path"))
        target = root / relative
        try:
            target.resolve(strict=True).relative_to(root)
        except (OSError, ValueError):
            missing.append(relative.as_posix())
            continue
        try:
            actual_sha256, actual_size = _sha256_stream(target)
        except IntegrityError:
            missing.append(relative.as_posix())
            continue
        expected_size = item.get("size_bytes")
        if isinstance(expected_size, bool) or not isinstance(expected_size, int) or actual_size != expected_size:
            mismatches.append({"path": relative.as_posix(), "kind": "size"})
            continue
        expected_sha256 = item.get("source_sha256")
        expected_sha1 = item.get("source_git_blob_sha1")
        if isinstance(expected_sha256, str) and expected_sha256:
            if actual_sha256 != expected_sha256.lower():
                mismatches.append({"path": relative.as_posix(), "kind": "sha256"})
                continue
            algorithm = "sha256"
        elif isinstance(expected_sha1, str) and expected_sha1:
            if _git_blob_sha1(target, actual_size) != expected_sha1.lower():
                mismatches.append({"path": relative.as_posix(), "kind": "git_blob_sha1"})
                continue
            # Large model weights must have SHA-256 from LFS, not only Git SHA-1.
            suffix = target.suffix.lower()
            if actual_size >= LARGE_ARTIFACT_THRESHOLD or suffix in WEIGHT_SUFFIXES:
                unavailable.append(relative.as_posix())
                continue
            algorithm = "git_blob_sha1"
        else:
            unavailable.append(relative.as_posix())
            continue
        verified.append({
            "path": relative.as_posix(),
            "size_bytes": actual_size,
            "local_sha256": actual_sha256,
            "source_algorithm": algorithm,
        })
    return {
        "ok": not missing and not mismatches and not unavailable and len(verified) == len(files),
        "expected_files": len(files),
        "verified_files": len(verified),
        "missing_files": missing,
        "mismatches": mismatches,
        "source_digest_unavailable": unavailable,
        "files": verified,
    }


def compute_sha256(path: Path) -> tuple[str, int]:
    return _sha256_stream(Path(path))


def write_directory_manifest(
    directory: Path,
    *,
    source_info: dict[str, Any] | None = None,
    source_verification: dict[str, Any] | None = None,
    source_files: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Atomically publish a local manifest and verify upstream digests in one file walk.

    Source-file paths are relative to the artifact directory. A source SHA-256
    (Hugging Face LFS) is required for weights and large files. Small ordinary
    Git files may use the canonical Git blob SHA-1.
    """
    import re

    requested_root = Path(directory)
    if requested_root.is_symlink():
        raise IntegrityError("directory_symlink")
    root = requested_root.resolve(strict=True)
    if not root.is_dir():
        raise IntegrityError("directory_invalid")

    if source_files is not None and not source_files:
        raise IntegrityError("source_file_plan_empty")
    source_map: dict[str, dict[str, Any]] = {}
    for item in source_files or []:
        if not isinstance(item, dict):
            raise IntegrityError("invalid_source_file_entry")
        relative = _safe_relative(item.get("path")).as_posix()
        if relative in source_map:
            raise IntegrityError("duplicate_source_plan_path", relative)
        size = item.get("size_bytes")
        if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
            raise IntegrityError("invalid_source_file_size", relative)
        sha256 = item.get("source_sha256")
        sha1 = item.get("source_git_blob_sha1")
        if sha256 is not None and (not isinstance(sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256.lower())):
            raise IntegrityError("invalid_source_sha256", relative)
        if sha1 is not None and (not isinstance(sha1, str) or not re.fullmatch(r"[0-9a-f]{40}", sha1.lower())):
            raise IntegrityError("invalid_source_git_blob_sha1", relative)
        if not sha256 and not sha1:
            raise IntegrityError("source_digest_missing", relative)
        source_map[relative] = {
            "size_bytes": size,
            "source_sha256": sha256.lower() if isinstance(sha256, str) else None,
            "source_git_blob_sha1": sha1.lower() if isinstance(sha1, str) else None,
        }

    entries: list[dict[str, Any]] = []
    verified_sources: list[dict[str, Any]] = []
    seen_sources: set[str] = set()
    total = 0
    aggregate = hashlib.sha256()
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        for dirname in list(dirnames):
            child = Path(current) / dirname
            if child.is_symlink():
                raise IntegrityError("symlink_in_artifact_tree", str(child))
            if dirname == ".cache" or dirname.endswith(".staging"):
                dirnames.remove(dirname)
        for filename in sorted(filenames):
            if filename == MANIFEST_FILENAME or ".part." in filename:
                continue
            path = Path(current) / filename
            mode = os.lstat(path).st_mode
            if stat.S_ISLNK(mode):
                raise IntegrityError("symlink_in_artifact_tree", str(path))
            if not stat.S_ISREG(mode):
                continue
            relative = path.relative_to(root).as_posix()
            digest, size = _sha256_stream(path)
            expected = source_map.get(relative)
            if expected is not None:
                if size != expected["size_bytes"]:
                    raise IntegrityError("source_file_size_mismatch", relative)
                source_sha256 = expected["source_sha256"]
                source_sha1 = expected["source_git_blob_sha1"]
                if source_sha256:
                    if digest != source_sha256:
                        raise IntegrityError("source_sha256_mismatch", relative)
                    algorithm = "sha256"
                else:
                    suffix = path.suffix.lower()
                    if size >= LARGE_ARTIFACT_THRESHOLD or suffix in WEIGHT_SUFFIXES:
                        raise IntegrityError("source_weight_requires_lfs_sha256", relative)
                    if _git_blob_sha1(path, size) != source_sha1:
                        raise IntegrityError("source_git_blob_sha1_mismatch", relative)
                    algorithm = "git_blob_sha1"
                seen_sources.add(relative)
                verified_sources.append({
                    "path": relative,
                    "size_bytes": size,
                    "local_sha256": digest,
                    "source_digest": source_sha256 or source_sha1,
                    "source_algorithm": algorithm,
                })
            entries.append({"path": relative, "size_bytes": size, "sha256": digest})
            total += size
            aggregate.update(f"{relative}:{size}:{digest}\n".encode("utf-8"))

    missing = sorted(set(source_map).difference(seen_sources))
    if missing:
        raise IntegrityError("source_file_missing", ",".join(missing[:8]))
    if source_files is not None:
        manifested_paths = {item["path"] for item in entries}
        unplanned = sorted(manifested_paths.difference(source_map))
        if unplanned:
            raise IntegrityError("source_unplanned_file", ",".join(unplanned[:8]))
        if manifested_paths != set(source_map):
            raise IntegrityError("source_file_set_mismatch")
    upstream = dict(source_verification or {})
    if source_files is not None:
        upstream = {
            "ok": len(verified_sources) == len(source_map) == len(entries),
            "expected_files": len(source_map),
            "verified_files": len(verified_sources),
            "files": verified_sources,
        }
    source_ok = source_files is not None and upstream.get("ok") is True
    manifest = {
        "schema_version": 2,
        "kind": "directory",
        "file_count": len(entries),
        "total_bytes": total,
        "manifest_digest": aggregate.hexdigest(),
        "local_integrity_verified": True,
        "source_integrity_verified": source_ok,
        "source_verification": upstream,
        "source": dict(source_info or {}),
        "files": entries,
        "published_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    target = root / MANIFEST_FILENAME
    temp = root / f".{MANIFEST_FILENAME}.part.{os.getpid()}.{secrets.token_hex(6)}"
    try:
        with temp.open("x", encoding="utf-8") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, target)
        try:
            fd = os.open(root, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError:
            pass
    finally:
        temp.unlink(missing_ok=True)
    return manifest

def verify_directory_manifest(directory: Path) -> dict[str, Any]:
    requested_root = Path(directory)
    if requested_root.is_symlink():
        raise IntegrityError("directory_symlink")
    root = requested_root.resolve(strict=True)
    if not root.is_dir():
        raise IntegrityError("directory_invalid")
    manifest_path = root / MANIFEST_FILENAME
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise IntegrityError("manifest_missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (
        not isinstance(manifest, dict)
        or manifest.get("schema_version") != 2
        or manifest.get("local_integrity_verified") is not True
    ):
        raise IntegrityError("manifest_invalid")
    files = manifest.get("files")
    if not isinstance(files, list) or manifest.get("file_count") != len(files):
        raise IntegrityError("manifest_invalid")
    checked = 0
    mismatches: list[str] = []
    seen: set[str] = set()
    entries_by_path: dict[str, dict[str, Any]] = {}
    aggregate = hashlib.sha256()
    for item in files:
        if not isinstance(item, dict):
            raise IntegrityError("manifest_invalid_entry")
        rel = _safe_relative(item.get("path"))
        relative = rel.as_posix()
        if relative in seen:
            raise IntegrityError("manifest_duplicate_path")
        seen.add(relative)
        expected_size = item.get("size_bytes")
        expected_digest = item.get("sha256")
        if (
            isinstance(expected_size, bool) or not isinstance(expected_size, int) or expected_size < 0
            or not isinstance(expected_digest, str)
            or len(expected_digest) != 64
            or any(character not in "0123456789abcdef" for character in expected_digest)
        ):
            raise IntegrityError("manifest_invalid_entry")
        entries_by_path[relative] = item
        target = root / rel
        try:
            target.resolve(strict=True).relative_to(root)
        except (OSError, ValueError):
            mismatches.append(relative)
            continue
        digest, size = _sha256_stream(target)
        aggregate.update(f"{relative}:{expected_size}:{expected_digest}\n".encode("utf-8"))
        if digest != expected_digest or size != expected_size:
            mismatches.append(relative)
        else:
            checked += 1
    # Detect files added after publication without reading their contents.
    actual_paths: set[str] = set()
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        for dirname in list(dirnames):
            child = Path(current) / dirname
            if child.is_symlink():
                raise IntegrityError("symlink_in_artifact_tree", str(child))
            if dirname == ".cache" or dirname.endswith(".staging"):
                dirnames.remove(dirname)
        for filename in filenames:
            if filename == MANIFEST_FILENAME or ".part." in filename:
                continue
            path = Path(current) / filename
            mode = os.lstat(path).st_mode
            if stat.S_ISLNK(mode):
                raise IntegrityError("symlink_in_artifact_tree", str(path))
            if stat.S_ISREG(mode):
                actual_paths.add(path.relative_to(root).as_posix())
    unmanifested = sorted(actual_paths.difference(seen))
    missing_paths = sorted(seen.difference(actual_paths))
    path_set_ok = not unmanifested and not missing_paths
    if not path_set_ok:
        mismatches.extend(unmanifested[:16])
        mismatches.extend(missing_paths[:16])

    manifest_digest = manifest.get("manifest_digest")
    aggregate_ok = (
        isinstance(manifest_digest, str)
        and len(manifest_digest) == 64
        and aggregate.hexdigest() == manifest_digest
    )

    source_claim = manifest.get("source_integrity_verified") is True
    source_details = manifest.get("source_verification")
    source_proofs: dict[str, dict[str, Any]] = {}
    source_proof_ok = False
    if source_claim and isinstance(source_details, dict):
        proof_items = source_details.get("files")
        expected_count = len(entries_by_path)
        if (
            source_details.get("ok") is True
            and source_details.get("expected_files") == expected_count
            and source_details.get("verified_files") == expected_count
            and isinstance(proof_items, list)
            and len(proof_items) == expected_count
        ):
            valid = True
            for proof in proof_items:
                if not isinstance(proof, dict) or not isinstance(proof.get("path"), str):
                    valid = False
                    break
                relative = proof["path"]
                if relative in source_proofs or relative not in entries_by_path:
                    valid = False
                    break
                entry = entries_by_path[relative]
                proof_size = proof.get("size_bytes")
                source_digest = proof.get("source_digest")
                algorithm = proof.get("source_algorithm")
                if (
                    isinstance(proof_size, bool)
                    or not isinstance(proof_size, int)
                    or proof_size != entry.get("size_bytes")
                    or proof.get("local_sha256") != entry.get("sha256")
                    or not isinstance(source_digest, str)
                ):
                    valid = False
                    break
                if algorithm == "sha256":
                    if source_digest != entry.get("sha256"):
                        valid = False
                        break
                elif algorithm == "git_blob_sha1":
                    suffix = Path(relative).suffix.lower()
                    target = root / Path(relative)
                    if (
                        len(source_digest) != 40
                        or any(character not in "0123456789abcdef" for character in source_digest)
                        or proof_size >= LARGE_ARTIFACT_THRESHOLD
                        or suffix in WEIGHT_SUFFIXES
                        or _git_blob_sha1(target, proof_size) != source_digest
                    ):
                        valid = False
                        break
                else:
                    valid = False
                    break
                source_proofs[relative] = proof
            source_proof_ok = valid and path_set_ok and set(source_proofs) == set(entries_by_path)

    return {
        "ok": checked == len(files) and not mismatches and aggregate_ok and path_set_ok,
        "verified_files": checked,
        "expected_files": len(files),
        "mismatches": mismatches,
        "manifest_digest_valid": aggregate_ok,
        "source_integrity_verified": source_proof_ok,
        "source_proof_valid": source_proof_ok if source_claim else False,
        "manifest_digest": manifest_digest,
    }
