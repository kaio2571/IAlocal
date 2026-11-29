"""Private Python dependency environments for IAlocal."""
from __future__ import annotations
import ast
import ctypes
import importlib.util
import os
import re
import subprocess
import sys
import venv
from pathlib import Path
from typing import Any

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
_IMPORT_TO_DIST = {
    "PIL": "Pillow", "cv2": "opencv-python", "sklearn": "scikit-learn",
    "yaml": "PyYAML", "bs4": "beautifulsoup4", "dotenv": "python-dotenv",
    "serial": "pyserial",
}
_SYSTEM = {"tkinter": {"package": "tk", "manager": "pacman", "command": "sudo pacman -S tk"}}
_VENV_NAME = "ialocal-python-envs"

def venv_python(runtime_dir: str) -> Path:
    return Path(runtime_dir) / "ialocal-agent" / _VENV_NAME / "python" / "bin" / "python"

def inspect_source(source: str, runtime_dir: str) -> dict[str, Any]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return {"valid": False, "python": [], "system": [], "unknown": []}
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(a.name.split(".", 1)[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module.split(".", 1)[0])
    missing = []
    for name in sorted(modules):
        if name in getattr(sys, "stdlib_module_names", set()) and name != "tkinter":
            continue
        try:
            spec = importlib.util.find_spec(name)
            if spec is None:
                missing.append(name)
            elif name == "tkinter":
                try:
                    ctypes.CDLL("libtk8.6.so")
                except OSError:
                    missing.append(name)
        except (ImportError, ValueError, ModuleNotFoundError):
            missing.append(name)
    pip, system, unknown = set(), [], []
    for module in missing:
        if module in _SYSTEM:
            system.append({"module": module, **_SYSTEM[module]})
        elif module in _IMPORT_TO_DIST:
            pip.add(_IMPORT_TO_DIST[module])
        else:
            unknown.append(module)
    return {"valid": True, "python": sorted(pip), "system": system,
            "unknown": unknown, "environment_ready": venv_python(runtime_dir).exists()}

def install_packages(packages: Any, runtime_dir: str) -> dict[str, Any]:
    if not isinstance(packages, list) or not packages or len(packages) > 20:
        raise ValueError("invalid_dependency_list")
    names = []
    for name in packages:
        if not isinstance(name, str) or not _NAME.fullmatch(name):
            raise ValueError("invalid_dependency_name")
        if name not in names:
            names.append(name)
    root = Path(runtime_dir) / "ialocal-agent" / _VENV_NAME
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.stat().st_uid != os.getuid():
        raise RuntimeError("dependency_environment_unavailable")
    root.chmod(0o700)
    env_dir = root / "python"
    if not (env_dir / "bin" / "python").exists():
        venv.EnvBuilder(with_pip=True, system_site_packages=True).create(env_dir)
    command = [str(env_dir / "bin" / "python"), "-m", "pip", "install",
               "--disable-pip-version-check", "--no-input", "--only-binary=:all:", *names]
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=180, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("dependency_install_failed") from exc
    output = (result.stdout + "\n" + result.stderr)[-12000:]
    return {"success": result.returncode == 0, "packages": names, "output": output}
