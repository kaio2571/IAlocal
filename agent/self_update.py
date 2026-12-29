#!/usr/bin/env python3
"""Pinned IAlocal updater with a low-frequency systemd user-timer check."""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

REPOSITORY = "kaio2571/IAlocal"
BRANCH = "main"
API_URL = f"https://api.github.com/repos/{REPOSITORY}/commits/{BRANCH}"
RAW_BASE = f"https://raw.githubusercontent.com/{REPOSITORY}"
MANIFEST_URL = f"{RAW_BASE}/{BRANCH}/agent/environment-manifest.json"
AUTO_UPDATE_TIMER = "ialocal-agent-update.timer"
AUTO_UPDATE_INTERVAL_HOURS = 12
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?$")
_PENDING_STATUSES = frozenset({"scheduled", "running"})


def _request(url: str, limit: int = 2_000_000) -> bytes:
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "IAlocal-Updater/1.1",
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


def _installed_commit(ai_root: Path) -> str:
    _, state_dir, _ = _paths(ai_root)
    try:
        installed = (state_dir / "source_commit").read_text(encoding="ascii").strip()
    except OSError:
        return ""
    return installed if _SHA_RE.fullmatch(installed) else ""


def _installed_agent_version(ai_root: Path) -> str:
    app_dir, _, _ = _paths(ai_root)
    try:
        source = (app_dir / "ialocal_agent.py").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ""
    match = re.search(r'^VERSION\s*=\s*"([^"]+)"\s*$', source, re.M)
    return match.group(1) if match else ""


def latest_agent_manifest() -> dict[str, Any]:
    payload = json.loads(_request(MANIFEST_URL, 256_000).decode("utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise RuntimeError("github_agent_manifest_invalid")
    version = payload.get("agent_version")
    if not isinstance(version, str) or not _VERSION_RE.fullmatch(version):
        raise RuntimeError("github_agent_version_invalid")
    _manifest_agent_package_paths(payload)
    return payload


def latest_agent_version() -> str:
    return str(latest_agent_manifest()["agent_version"])


_AGENT_CORE_FILES = frozenset({
    "agent/ialocal_agent.py",
    "agent/environment-manifest.json",
    "agent/install.sh",
    "agent/install_release.py",
})
_MODULE_NAME_RE = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]*/)*[A-Za-z0-9_][A-Za-z0-9_.-]*\.py$")
_LEGACY_MODULE_NAME_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*\.py$")
_SUPPORT_NAME_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*\.(?:sh|json|toml|yaml|yml)$")


def _manifest_agent_package_paths(manifest: dict[str, Any]) -> set[str]:
    legacy_modules = manifest.get("agent_python_modules")
    modules = (
        manifest.get("agent_python_package_modules")
        if "agent_python_package_modules" in manifest
        else legacy_modules
    )
    support = manifest.get("agent_support_files", [])
    if not isinstance(modules, list) or not modules or not isinstance(support, list):
        raise RuntimeError("agent_manifest_package_list_invalid")
    if "agent_python_package_modules" in manifest:
        if (
            not isinstance(legacy_modules, list)
            or not legacy_modules
            or any(not isinstance(name, str) or not _LEGACY_MODULE_NAME_RE.fullmatch(name) for name in legacy_modules)
            or len(legacy_modules) != len(set(legacy_modules))
            or "environment_provisioner.py" not in legacy_modules
            or not set(legacy_modules).issubset(set(modules))
        ):
            raise RuntimeError("agent_manifest_legacy_module_list_invalid")
    if (
        any(not isinstance(name, str) or not _MODULE_NAME_RE.fullmatch(name) for name in modules)
        or any(not isinstance(name, str) or not _SUPPORT_NAME_RE.fullmatch(name) for name in support)
        or len(modules) != len(set(modules))
        or len(support) != len(set(support))
    ):
        raise RuntimeError("agent_manifest_package_path_invalid")
    module_set = set(modules)
    for name in modules:
        parts = name.split("/")
        for depth in range(1, len(parts)):
            initializer = "/".join([*parts[:depth], "__init__.py"])
            if initializer not in module_set:
                raise RuntimeError("agent_manifest_package_initializer_missing:" + initializer)
    return _AGENT_CORE_FILES | {"agent/" + name for name in modules} | {"agent/" + name for name in support}


def _installed_agent_manifest(ai_root: Path) -> dict[str, Any]:
    app_dir, _, _ = _paths(ai_root)
    try:
        payload = json.loads((app_dir / "environment-manifest.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise RuntimeError("installed_agent_manifest_missing") from None
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise RuntimeError("installed_agent_manifest_invalid")
    _manifest_agent_package_paths(payload)
    return payload


def changed_agent_package_files(
    ai_root: Path, installed_commit: str, latest: str,
    latest_manifest: dict[str, Any] | None = None,
) -> list[str]:
    """Return changed files that belong to the installed Agent package.

    Website, documentation and test-only commits do not require reinstalling the
    local Agent. The source_commit marker remains the exact installed revision,
    so a later Agent change is still compared against the real installed package.
    """
    if not _SHA_RE.fullmatch(installed_commit) or not _SHA_RE.fullmatch(latest):
        raise ValueError("invalid_commit_sha")
    if installed_commit == latest:
        return []
    installed_paths = _manifest_agent_package_paths(_installed_agent_manifest(ai_root))
    candidate_manifest = latest_manifest or latest_agent_manifest()
    package_paths = installed_paths | _manifest_agent_package_paths(candidate_manifest)
    compare_url = f"https://api.github.com/repos/{REPOSITORY}/compare/{installed_commit}...{latest}"
    payload = json.loads(_request(compare_url, 2_000_000).decode("utf-8"))
    files = payload.get("files") if isinstance(payload, dict) else None
    if not isinstance(files, list):
        raise RuntimeError("github_compare_files_missing")
    # GitHub caps compare-file details at 300 entries. Fail closed rather than
    # claim that an oversized comparison contains no Agent changes.
    if len(files) >= 300:
        raise RuntimeError("github_compare_file_limit_reached")
    changed: set[str] = set()
    for item in files:
        if not isinstance(item, dict) or not isinstance(item.get("filename"), str):
            raise RuntimeError("github_compare_file_entry_invalid")
        filename = item["filename"]
        if filename in package_paths:
            changed.add(filename)
        previous = item.get("previous_filename")
        if isinstance(previous, str) and previous in package_paths:
            changed.add(previous)
    return sorted(changed)


def _write_status(ai_root: Path, status: str, **details: Any) -> None:
    _, state_dir, status_file = _paths(ai_root)
    state_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "status": status,
        "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        **details,
    }
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix=status_file.name + ".",
            suffix=".tmp",
            dir=state_dir,
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            json.dump(payload, handle, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary_path, 0o600)
        temporary_path.replace(status_file)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def read_status(ai_root: Path) -> dict[str, Any]:
    _, _, status_file = _paths(ai_root)
    try:
        payload = json.loads(status_file.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {"status": "unknown"}
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {"status": "idle"}


def _status_is_recent(status: dict[str, Any], *, max_age_minutes: int = 45) -> bool:
    value = status.get("updated_at")
    if not isinstance(value, str):
        return False
    try:
        updated = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return False
    age = dt.datetime.now(dt.timezone.utc) - updated.astimezone(dt.timezone.utc)
    return dt.timedelta(0) <= age <= dt.timedelta(minutes=max_age_minutes)


def automatic_update_info() -> dict[str, Any]:
    systemctl = shutil.which("systemctl")
    if not systemctl:
        return {
            "enabled": False,
            "active": False,
            "interval_hours": AUTO_UPDATE_INTERVAL_HOURS,
            "timer": AUTO_UPDATE_TIMER,
        }
    try:
        enabled = subprocess.run(
            [systemctl, "--user", "is-enabled", "--quiet", AUTO_UPDATE_TIMER],
            capture_output=True, timeout=3, check=False,
        ).returncode == 0
        active = subprocess.run(
            [systemctl, "--user", "is-active", "--quiet", AUTO_UPDATE_TIMER],
            capture_output=True, timeout=3, check=False,
        ).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        enabled = active = False
    return {
        "enabled": enabled,
        "active": active,
        "interval_hours": AUTO_UPDATE_INTERVAL_HOURS,
        "timer": AUTO_UPDATE_TIMER,
    }


def check_update(ai_root: Path, current_version: str) -> dict[str, Any]:
    installed = _installed_commit(ai_root)
    installed_version = _installed_agent_version(ai_root) or current_version
    manifest = latest_agent_manifest()
    latest_version = str(manifest["agent_version"])
    latest = latest_commit()
    changed_files = (
        changed_agent_package_files(ai_root, installed, latest, manifest)
        if installed and installed_version == latest_version else []
    )
    version_changed = not installed or installed_version != latest_version
    return {
        "current_version": current_version,
        "installed_version": installed_version,
        "latest_agent_version": latest_version,
        "installed_commit": installed or None,
        "latest_commit": latest,
        "changed_agent_files": changed_files,
        "update_available": version_changed or bool(changed_files),
        "repository": f"https://github.com/{REPOSITORY}",
        "last_update": read_status(ai_root),
        "automatic_updates": automatic_update_info(),
    }


def schedule_update(ai_root: Path, commit_sha: Any) -> dict[str, str]:
    if not isinstance(commit_sha, str) or not _SHA_RE.fullmatch(commit_sha):
        raise ValueError("invalid_commit_sha")
    if latest_commit() != commit_sha:
        raise RuntimeError("github_main_moved_refresh_check")

    ai_root = ai_root.expanduser().resolve()
    _, state_dir, _ = _paths(ai_root)
    state_dir.mkdir(parents=True, exist_ok=True)
    lock_path = state_dir / "update-schedule.lock"
    with lock_path.open("a", encoding="ascii") as lock:
        os.chmod(lock_path, 0o600)
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        previous = read_status(ai_root)
        if (
            previous.get("status") in _PENDING_STATUSES
            and previous.get("commit") == commit_sha
            and _status_is_recent(previous)
        ):
            unit = f"ialocal-self-update-{commit_sha[:8]}"
            return {"status": str(previous["status"]), "commit": commit_sha, "unit": unit}

        systemd_run = shutil.which("systemd-run")
        if not systemd_run:
            raise RuntimeError("systemd_user_update_unavailable")
        unit = f"ialocal-self-update-{commit_sha[:8]}"
        command = [
            systemd_run, "--user", "--unit=" + unit, "--collect", "--no-block",
            "--setenv=IALOCAL_AI_ROOT=" + str(ai_root),
            "--setenv=IALOCAL_UPDATE_COMMIT=" + commit_sha,
            *(["--setenv=IALOCAL_SYSTEMD_USER_DIR=" + os.environ["IALOCAL_SYSTEMD_USER_DIR"]]
              if os.environ.get("IALOCAL_SYSTEMD_USER_DIR") else []),
            sys.executable, str(Path(__file__).resolve()), "--apply",
        ]
        _write_status(ai_root, "scheduled", commit=commit_sha, message="Atualização agendada")
        result = subprocess.run(command, capture_output=True, text=True, timeout=8, check=False)
        if result.returncode != 0:
            _write_status(ai_root, "failed", commit=commit_sha, error="systemd_update_launch_failed")
            raise RuntimeError("systemd_update_launch_failed")
        return {"status": "scheduled", "commit": commit_sha, "unit": unit}

def automatic_check(ai_root: Path) -> dict[str, Any]:
    """Update on Agent package changes, not website-only repository commits."""
    _, state_dir, _ = _paths(ai_root)
    state_dir.mkdir(parents=True, exist_ok=True)
    lock_path = state_dir / "automatic-update-check.lock"
    with lock_path.open("a", encoding="ascii") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "check_in_progress"}

        try:
            installed_commit = _installed_commit(ai_root)
            installed_version = _installed_agent_version(ai_root)
            if not installed_commit or not installed_version:
                _write_status(
                    ai_root,
                    "bootstrap_required",
                    message="Instalação inicial ou atualização manual necessária para registrar a revisão instalada.",
                )
                return {"status": "bootstrap_required"}

            manifest = latest_agent_manifest()
            latest_version = str(manifest["agent_version"])
            latest = latest_commit()
            previous = read_status(ai_root)

            # Reuse a recent no-package-change result for the same main revision.
            # Never advance source_commit here: it records what is truly installed.
            if (
                installed_version == latest_version
                and previous.get("status") == "up_to_date"
                and previous.get("commit") == installed_commit
                and previous.get("latest_commit") == latest
                and _status_is_recent(previous, max_age_minutes=24 * 60)
            ):
                return {
                    "status": "up_to_date",
                    "commit": installed_commit,
                    "latest_commit": latest,
                    "version": latest_version,
                    "changed_agent_files": [],
                }

            changed_files: list[str] = []
            version_changed = installed_version != latest_version
            if not version_changed and installed_commit != latest:
                changed_files = changed_agent_package_files(
                    ai_root, installed_commit, latest, manifest
                )

            if not version_changed and not changed_files:
                _write_status(
                    ai_root,
                    "up_to_date",
                    commit=installed_commit,
                    latest_commit=latest,
                    installed_version=installed_version,
                    latest_agent_version=latest_version,
                    changed_agent_files=[],
                    automatic=True,
                    message="O pacote do Agent está atualizado; commits somente do site não exigem reinstalação.",
                )
                return {
                    "status": "up_to_date",
                    "commit": installed_commit,
                    "latest_commit": latest,
                    "version": latest_version,
                    "changed_agent_files": [],
                }

            if (
                previous.get("status") in _PENDING_STATUSES
                and previous.get("commit") == latest
                and _status_is_recent(previous)
            ):
                return {
                    "status": str(previous["status"]),
                    "commit": latest,
                    "version": latest_version,
                    "changed_agent_files": changed_files,
                }

            result = schedule_update(ai_root, latest)
            return {
                **result,
                "automatic": True,
                "version": latest_version,
                "changed_agent_files": changed_files,
            }
        except Exception as exc:
            _write_status(
                ai_root,
                "check_failed",
                automatic=True,
                error=type(exc).__name__,
                message="A verificação automática falhou; haverá nova tentativa no próximo ciclo.",
            )
            return {"status": "check_failed", "error": type(exc).__name__}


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
        syntax = subprocess.run([ "bash", "-n", str(installer_file)], capture_output=True, text=True, timeout=10, check=False)
        if syntax.returncode != 0:
            raise RuntimeError("github_installer_syntax_invalid")
        _write_status(ai_root, "running", commit=commit, message="Instalando arquivos do commit verificado")
        env = os.environ.copy()
        env["IALOCAL_AGENT_SOURCE_REF"] = commit
        env["IALOCAL_AI_ROOT"] = str(ai_root)
        env["IALOCAL_SELF_UPDATE"] = "1"
        result = subprocess.run([ "bash", str(installer_file)], env=env, timeout=900, check=False)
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
            subprocess.run([ "systemctl", "--user", "restart", "ialocal-agent.service"],
                           capture_output=True, timeout=12, check=False)
        _write_status(ai_root, "failed", commit=commit, error=str(exc)[:180])
        return 1
    finally:
        if installer_file:
            installer_file.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--auto", action="store_true", help="check main and schedule a safe update when needed")
    arguments = parser.parse_args()
    if arguments.apply:
        raise SystemExit(apply_update())
    if arguments.auto:
        root = Path(os.environ.get("IALOCAL_AI_ROOT", str(Path.home() / ".local" / "share" / "ialocal" / "AI"))).expanduser()
        result = automatic_check(root)
        print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
        raise SystemExit(0 if result.get("status") != "check_failed" else 1)
    raise SystemExit(0)
