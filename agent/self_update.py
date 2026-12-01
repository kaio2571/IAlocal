#!/usr/bin/env python3
"""Pinned, user-confirmed IAlocal self-updater. No browser-supplied URLs or commands."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REPOSITORY = "kaio2571/IAlocal"
BRANCH = "main"
API_URL = f"https://api.github.com/repos/{REPOSITORY}/commits/{BRANCH}"
RAW_BASE = f"https://raw.githubusercontent.com/{REPOSITORY}"
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def _request(url: str, limit: int = 2_000_000) -> bytes:
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "IAlocal-Updater/1.0",
    })
    with urllib.request.urlopen(request, timeout=12) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise RuntimeError("update_payload_too_large")
    return data


def latest_commit() -> str:
    payload = json.loads(_request(API_URL, 256_000).decode("utf-8"))
    sha = payload.get("sha") if isinstance(payload, dict) else None
    if not isinstance(sha, str) or not _SHA_RE.fullmatch(sha):
        raise RuntimeError("github_commit_invalid")
    return sha


def _paths(ai_root: Path) -> tuple[Path, Path, Path]:
    agent_root = ai_root / "Agents" / "ialocal-agent"
    return agent_root / "app", agent_root / "state", agent_root / "state" / "update-status.json"


def _write_status(ai_root: Path, status: str, **details: Any) -> None:
    _, state_dir, status_file = _paths(ai_root)
    state_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "status": status,
        "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        **details,
    }
    temporary = status_file.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.chmod(temporary, 0o600)
    temporary.replace(status_file)


def read_status(ai_root: Path) -> dict[str, Any]:
    _, _, status_file = _paths(ai_root)
    try:
        payload = json.loads(status_file.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {"status": "unknown"}
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {"status": "idle"}


def check_update(ai_root: Path, current_version: str) -> dict[str, Any]:
    _, state_dir, _ = _paths(ai_root)
    marker = state_dir / "source_commit"
    try:
        installed = marker.read_text(encoding="ascii").strip()
    except OSError:
        installed = ""
    if installed and not _SHA_RE.fullmatch(installed):
        installed = ""
    latest = latest_commit()
    return {
        "current_version": current_version,
        "installed_commit": installed or None,
        "latest_commit": latest,
        "update_available": installed != latest,
        "repository": f"https://github.com/{REPOSITORY}",
        "last_update": read_status(ai_root),
    }


def schedule_update(ai_root: Path, commit_sha: Any) -> dict[str, str]:
    if not isinstance(commit_sha, str) or not _SHA_RE.fullmatch(commit_sha):
        raise ValueError("invalid_commit_sha")
    if latest_commit() != commit_sha:
        raise RuntimeError("github_main_moved_refresh_check")
    systemd_run = shutil.which("systemd-run")
    if not systemd_run:
        raise RuntimeError("systemd_user_update_unavailable")
    ai_root = ai_root.expanduser().resolve()
    unit = f"ialocal-self-update-{commit_sha[:8]}"
    command = [
        systemd_run, "--user", "--unit=" + unit, "--collect", "--no-block",
        "--setenv=IALOCAL_AI_ROOT=" + str(ai_root),
        "--setenv=IALOCAL_UPDATE_COMMIT=" + commit_sha,
        sys.executable, str(Path(__file__).resolve()), "--apply",
    ]
    _write_status(ai_root, "scheduled", commit=commit_sha, message="Atualização agendada")
    result = subprocess.run(command, capture_output=True, text=True, timeout=8, check=False)
    if result.returncode != 0:
        _write_status(ai_root, "failed", commit=commit_sha, error="systemd_update_launch_failed")
        raise RuntimeError("systemd_update_launch_failed")
    return {"status": "scheduled", "commit": commit_sha, "unit": unit}


def apply_update() -> int:
    commit = os.environ.get("IALOCAL_UPDATE_COMMIT", "")
    root_value = os.environ.get("IALOCAL_AI_ROOT", "")
    if not _SHA_RE.fullmatch(commit) or not root_value:
        return 2
    ai_root = Path(root_value).expanduser().resolve()
    app_dir, state_dir, _ = _paths(ai_root)
    backup_root = state_dir / "update-backups"
    backup_dir = backup_root / (dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + commit[:8])
    installer_file: Path | None = None
    backup_ready = False
    _write_status(ai_root, "running", commit=commit, message="Validando o commit e preparando backup")
    try:
        if latest_commit() != commit:
            raise RuntimeError("github_main_moved_before_apply")
        if not app_dir.is_dir():
            raise RuntimeError("agent_installation_not_found")
        backup_root.mkdir(parents=True, exist_ok=True)
        shutil.copytree(app_dir, backup_dir)
        backup_ready = True
        installer_bytes = _request(f"{RAW_BASE}/{commit}/agent/install.sh", 1_000_000)
        state_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix="ialocal-update-", suffix=".sh", dir=state_dir, delete=False) as handle:
            handle.write(installer_bytes)
            installer_file = Path(handle.name)
        syntax = subprocess.run(["bash", "-n", str(installer_file)], capture_output=True, text=True, timeout=10, check=False)
        if syntax.returncode != 0:
            raise RuntimeError("github_installer_syntax_invalid")
        _write_status(ai_root, "running", commit=commit, message="Instalando arquivos do commit verificado")
        env = os.environ.copy()
        env["IALOCAL_AGENT_SOURCE_REF"] = commit
        env["IALOCAL_AI_ROOT"] = str(ai_root)
        result = subprocess.run(["bash", str(installer_file)], env=env, timeout=900, check=False)
        if result.returncode != 0:
            raise RuntimeError("installer_failed_" + str(result.returncode))
        marker = state_dir / "source_commit"
        temporary = marker.with_suffix(".tmp")
        temporary.write_text(commit + "\n", encoding="ascii")
        os.chmod(temporary, 0o600)
        temporary.replace(marker)
        _write_status(ai_root, "success", commit=commit, message="Atualização instalada e serviço reiniciado")
        return 0
    except Exception as exc:
        if backup_ready and backup_dir.is_dir():
            failed_dir = app_dir.with_name("app.failed")
            if failed_dir.exists():
                shutil.rmtree(failed_dir)
            if app_dir.exists():
                app_dir.rename(failed_dir)
            shutil.copytree(backup_dir, app_dir)
            shutil.rmtree(failed_dir, ignore_errors=True)
            subprocess.run(["systemctl", "--user", "restart", "ialocal-agent.service"],
                           capture_output=True, timeout=12, check=False)
        _write_status(ai_root, "failed", commit=commit, error=str(exc)[:180])
        return 1
    finally:
        if installer_file:
            installer_file.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    arguments = parser.parse_args()
    raise SystemExit(apply_update() if arguments.apply else 0)
