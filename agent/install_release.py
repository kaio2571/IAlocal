#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Activate a fully validated IAlocal Agent release with an atomic directory exchange."""
from __future__ import annotations

import argparse
import ctypes
import errno
import hashlib
import json
import os
import time
from pathlib import Path

_AT_FDCWD = -100
_RENAME_EXCHANGE = 2


def _rename_exchange(left: Path, right: Path) -> None:
    """Atomically exchange two directory names on the same filesystem (Linux)."""
    libc = ctypes.CDLL(None, use_errno=True)
    renameat2 = getattr(libc, "renameat2", None)
    if renameat2 is None:
        raise OSError(errno.ENOSYS, "renameat2(RENAME_EXCHANGE) is unavailable")
    renameat2.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    renameat2.restype = ctypes.c_int
    result = renameat2(
        _AT_FDCWD, os.fsencode(left),
        _AT_FDCWD, os.fsencode(right),
        _RENAME_EXCHANGE,
    )
    if result != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(right))


def _release_digest(directory: Path, *, require_agent: bool = False) -> str:
    agent_file = directory / "ialocal_agent.py"
    if require_agent and (not agent_file.is_file() or agent_file.is_symlink()):
        raise ValueError("release_agent_entrypoint_missing")
    digest = hashlib.sha256()
    for path in sorted(directory.rglob("*")):
        relative = path.relative_to(directory).as_posix().encode("utf-8")
        if path.is_symlink():
            digest.update(relative)
            digest.update(b"\\0symlink\\0")
            digest.update(os.fsencode(os.readlink(path)))
        elif path.is_file():
            digest.update(relative)
            digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def _fsync_directory(directory: Path) -> None:
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    descriptor = os.open(directory, flags)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def activate_release(staging_dir: Path, active_dir: Path, archive_dir: Path) -> dict[str, str | None]:
    staging = Path(staging_dir)
    active = Path(active_dir)
    archive = Path(archive_dir)
    root = active.parent.resolve()

    if staging.is_symlink() or active.is_symlink() or archive.is_symlink():
        raise ValueError("unsafe_release_symlink")
    if staging.parent.resolve() != root or active.parent.resolve() != root or archive.parent.resolve() != root:
        raise ValueError("release_paths_must_share_agent_root")
    if not staging.is_dir():
        raise ValueError("staged_release_missing")
    _release_digest(staging, require_agent=True)
    if active.exists() and not active.is_dir():
        raise ValueError("active_release_not_directory")
    archive.mkdir(parents=True, exist_ok=True)

    if not active.exists():
        os.replace(staging, active)
        _fsync_directory(root)
        return {"active_release": str(active), "previous_release": None, "archive_warning": None}

    # RENAME_EXCHANGE prevents a crash from leaving the active application path absent
    # or containing a mixture of old and new modules.
    _rename_exchange(staging, active)
    _fsync_directory(root)

    previous_digest = _release_digest(staging)
    backup = archive / f"app-{previous_digest}"
    if backup.exists():
        backup = archive / f"app-{previous_digest}-{time.time_ns()}"
    try:
        os.replace(staging, backup)
        _fsync_directory(archive)
        previous_path = str(backup)
        warning = None
    except OSError as exc:
        # The new release is already active. Keep the old directory at staging rather
        # than deleting the only rollback copy when archive storage is unavailable.
        previous_path = str(staging)
        warning = f"previous_release_not_archived:{type(exc).__name__}"
    return {"active_release": str(active), "previous_release": previous_path, "archive_warning": warning}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("staging_dir", type=Path)
    parser.add_argument("active_dir", type=Path)
    parser.add_argument("archive_dir", type=Path)
    args = parser.parse_args()
    result = activate_release(args.staging_dir, args.active_dir, args.archive_dir)
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
