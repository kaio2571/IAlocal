#!/usr/bin/env python3
"""Create and maintain IAlocal's per-user AI workspace and provider catalog.

Ollama continues to own model weights in its single content-addressed store.
This module creates lightweight metadata directories; it never copies or moves
large model blobs.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LAYOUT = (
    "Agents/Registry",
    "Agents/Profiles",
    "Agents/Instances",
    "Agents/Memory",
    "Agents/Tools",
    "Agents/Workflows",
    "Agents/Logs",
    "Backups",
    "Caches/HuggingFace",
    "Caches/PyTorch",
    "Catalog",
    "Datasets",
    "Embeddings",
    "Environments",
    "Environments/TTS",
    "Environments/Image",
    "Environments/MediaDownloader",
    "Executors/Ollama/models",
    "Executors/Ollama/config",
    "Executors/Ollama/logs",
    "Executors/TTS/Piper",
    "Executors/TTS/eSpeak-NG",
    "Executors/TTS/Kokoro",
    "Executors/TTS/Coqui-XTTS",
    "Executors/TTS/F5-TTS",
    "Executors/TTS/GPT-SoVITS",
    "Executors/TTS/Qwen3-TTS",
    "Executors/TTS/CosyVoice",
    "Executors/TTS/Fish-Speech",
    "Executors/Image/Diffusers",
    "Executors/Image/ComfyUI",
    "Executors/Image/ONNX",
    "FineTuning",
    "Logs",
    "Memory/AI-Memory",
    "Models/Downloads",
    "Models/Downloads/TTS",
    "Models/Downloads/Image",
    "Models/Installers",
    "Models/Registry",
    "Models/Registry/TTS",
    "Models/Registry/Image",
    "Providers",
)

_INSTALLATION_LOCK = threading.Lock()

PROVIDERS = (
    (("qwen",), "Alibaba", "Qwen"),
    (("gemma",), "Google", "Gemma"),
    (("llama",), "Meta", "Llama"),
    (("deepseek",), "DeepSeek", "DeepSeek"),
    (("nomic",), "Nomic", "Nomic"),
    (("mistral", "mixtral", "devstral", "codestral"), "Mistral AI", "Mistral"),
    (("phi",), "Microsoft", "Phi"),
    (("command-r", "aya"), "Cohere", "Cohere"),
    (("granite",), "IBM", "Granite"),
    (("intern",), "Shanghai AI Lab", "Intern"),
    (("yi",), "01.AI", "Yi"),
    (("falcon",), "Technology Innovation Institute", "Falcon"),
)


def _slug(value: str) -> str:
    value = value.strip().lower().replace("_", "-")
    value = re.sub(r"[^a-z0-9.-]+", "-", value)
    value = re.sub(r"-{2,}", "-", value).strip("-.")
    return value[:80] or "unknown"


def identify_model(model_name: str) -> dict[str, str]:
    name = model_name.strip()
    if not name or len(name) > 256 or any(ord(ch) < 32 for ch in name):
        raise ValueError("invalid_model_name")
    repository = name.split("@", 1)[0]
    base = repository.rsplit("/", 1)[-1].split(":", 1)[0]
    lowered = base.lower()
    provider, family = "Other", "Other"
    for prefixes, candidate_provider, candidate_family in PROVIDERS:
        if any(lowered == prefix or lowered.startswith(prefix + "-") or lowered.startswith(prefix + ".") or lowered.startswith(prefix) for prefix in prefixes):
            provider, family = candidate_provider, candidate_family
            break
    model_dir = _slug(base)
    tag = name.rsplit(":", 1)[1] if ":" in name else "latest"
    return {
        "name": name,
        "provider": provider,
        "family": family,
        "model": model_dir,
        "tag": _slug(tag),
    }


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".model-", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def create_layout(root: Path) -> list[Path]:
    root = root.expanduser()
    if not root.is_absolute():
        raise ValueError("ai_root_must_be_absolute")
    root.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    for relative in LAYOUT:
        path = root / relative
        path.mkdir(parents=True, exist_ok=True)
        created.append(path)
    readme = root / "README.txt"
    if not readme.exists():
        readme.write_text(
            "IAlocal AI workspace\n"
            "Agents/Registry/: indexes and versioned metadata for locally managed specialized agents.\n"
            "Agents/Profiles/: agent configuration profiles; model weights remain owned by their executor.\n"
            "Agents/Instances/: runtime instance state and execution metadata.\n"
            "Agents/Memory/: agent-scoped memory, isolated from shared application data.\n"
            "Agents/Tools/ and Agents/Workflows/: definitions for reviewed tools and reusable workflows.\n"
            "Agents/Logs/: local agent execution records; never store credentials or secrets.\n"
            "Providers/: provider/family/model metadata; model weights are not stored here.\n"
            "Models/Installers/: installer definitions and installation tooling; no model weights.\n"
            "Models/Downloads/TTS/ and Models/Downloads/Image/: separate staging areas for media model downloads.\n"
            "Models/Registry/TTS/ and Models/Registry/Image/: specialized model metadata; Catalog/ remains the compatibility catalog.\n"
            "Executors/Ollama/models/: Ollama's shared content-addressed weight store.\n"
            "Executors/TTS/ and Executors/Image/: isolated engine/backend runtime boundaries; layout creation does not install models.\n"
            "Environments/TTS/ and Environments/Image/: dedicated environments; media dependencies stay separate from the agent interpreter.\n"
            "Environments/MediaDownloader/: isolated Hugging Face client used only to inspect and download approved model snapshots.\n"
            "Caches/, Datasets/, Embeddings/, Environments/, FineTuning/, Memory/, Logs/ and Backups/: dedicated resources.\n"
            "Existing model files are never moved by the installer.\n",
            encoding="utf-8",
        )
    return created


def register_model(root: Path, model_name: str, weights_root: str = "") -> Path:
    identity = identify_model(model_name)
    provider_dir = root / "Providers" / identity["provider"] / identity["family"] / identity["model"]
    metadata = {
        **identity,
        "executor": "Ollama",
        "weights_managed_by": "Ollama",
        "weights_root": weights_root or None,
        "metadata_only": True,
        "registered_at": datetime.now(timezone.utc).isoformat(),
    }
    _atomic_json(provider_dir / "model.json", metadata)
    catalog_path = root / "Catalog" / "ollama-models.json"
    catalog: dict[str, Any] = {"schema_version": 1, "models": []}
    if catalog_path.is_file():
        try:
            existing = json.loads(catalog_path.read_text(encoding="utf-8"))
            if isinstance(existing, dict) and isinstance(existing.get("models"), list):
                catalog = existing
        except (OSError, ValueError):
            pass
    models = [item for item in catalog["models"] if not isinstance(item, dict) or item.get("name") != model_name]
    models.append({
        "name": model_name,
        "provider": identity["provider"],
        "family": identity["family"],
        "metadata": str((provider_dir / "model.json").relative_to(root)),
        "executor": "Ollama",
    })
    catalog["models"] = sorted(models, key=lambda item: str(item.get("name", "")).lower())
    _atomic_json(catalog_path, catalog)
    return provider_dir


def record_installation(root: Path, model_name: str, weights_root: str = "") -> dict[str, Any]:
    """Record provenance only after an Ollama pull initiated by IAlocal succeeds."""
    identity = identify_model(model_name)
    path = Path(root).expanduser() / "Catalog" / "ollama-installations.json"
    with _INSTALLATION_LOCK:
        payload: dict[str, Any] = {"schema_version": 1, "models": {}}
        if path.is_file():
            try:
                current = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(current, dict) and isinstance(current.get("models"), dict):
                    payload = current
            except (OSError, ValueError):
                pass
        record = {
            "name": identity["name"],
            "executor": "Ollama",
            "installed_by": "IAlocal",
            "source": "IAlocal Model Store",
            "installed_at": datetime.now(timezone.utc).isoformat(),
            "weights_root": weights_root or None,
        }
        payload.setdefault("models", {})[identity["name"]] = record
        _atomic_json(path, payload)
        return record


def reconcile_installations(root: Path, installed_models: list[str] | set[str] | tuple[str, ...]) -> list[str]:
    """Forget IAlocal provenance records absent from an authoritative live Ollama inventory.

    This changes only installation provenance, not the provider metadata catalog or
    Ollama-owned weights. It must only be called when /api/tags was reachable.
    """
    root = Path(root).expanduser()
    path = root / "Catalog" / "ollama-installations.json"
    installed = {str(name).strip().casefold() for name in installed_models if str(name).strip()}
    if not path.is_file() or path.is_symlink():
        return []
    with _INSTALLATION_LOCK:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if not isinstance(payload, dict) or not isinstance(payload.get("models"), dict):
            return []
        records = payload["models"]
        stale = [
            name for name in list(records)
            if isinstance(name, str) and name.casefold() not in installed
        ]
        if stale:
            for name in stale:
                records.pop(name, None)
            payload["models"] = records
            payload["reconciled_at"] = datetime.now(timezone.utc).isoformat()
            payload["reconciliation_source"] = "ollama_api_tags"
            _atomic_json(path, payload)
        return stale


def installation_provenance(root: Path, model_name: str) -> dict[str, Any]:
    path = Path(root).expanduser() / "Catalog" / "ollama-installations.json"
    if not path.is_file():
        return {"origin": "unknown", "origin_label": "Origem não verificada",
                "managed_by_ialocal": False, "provenance_status": "not_recorded"}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        record = payload.get("models", {}).get(model_name) if isinstance(payload, dict) else None
    except (OSError, ValueError):
        record = None
    if not isinstance(record, dict):
        return {"origin": "unknown", "origin_label": "Origem não verificada",
                "managed_by_ialocal": False, "provenance_status": "not_recorded"}
    return {"origin": "ialocal", "origin_label": "Instalado pelo IAlocal",
            "managed_by_ialocal": True, "provenance_status": "recorded",
            "installed_at": record.get("installed_at"), "installed_by": "IAlocal"}


def discover_ollama_models() -> list[str]:
    request = urllib.request.Request(
        "http://127.0.0.1:11434/api/tags",
        headers={"Accept": "application/json"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=3) as response:
            payload = json.loads(response.read(2_000_001).decode("utf-8"))
    except (OSError, urllib.error.URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError):
        return []
    models = payload.get("models", []) if isinstance(payload, dict) else []
    return [
        str(item.get("name") or item.get("model") or "")
        for item in models
        if isinstance(item, dict) and (item.get("name") or item.get("model"))
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare the IAlocal AI workspace")
    parser.add_argument("--root", required=True, help="absolute AI workspace directory")
    parser.add_argument("--seed-ollama", action="store_true", help="register currently installed Ollama models")
    parser.add_argument("--weights-root", default="", help="actual Ollama weights directory, when known")
    args = parser.parse_args()
    root = Path(args.root).expanduser()
    created = create_layout(root)
    registered = 0
    if args.seed_ollama:
        for model_name in discover_ollama_models():
            try:
                register_model(root, model_name, args.weights_root)
                registered += 1
            except (OSError, ValueError):
                continue
    print(json.dumps({
        "root": str(root),
        "directories": len(created),
        "registered_models": registered,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
