"""Bridge between IAlocal's verified image downloads and ComfyUI model paths.

The bridge never copies model weights. It creates managed symlinks and emits a
ComfyUI extra_model_paths.yaml fragment. ComfyUI must be launched with that
configuration (or the file merged into its existing configuration).
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

MODEL_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
IMAGE_CATEGORIES = {
    "checkpoints": "checkpoints",
    "diffusers": "diffusers",
}


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (OSError, ValueError):
        return False


def _yaml_quote(value: str) -> str:
    # JSON escaping is compatible with YAML double-quoted scalars and prevents
    # newline/control characters in a workspace path from changing YAML structure.
    return json.dumps(value, ensure_ascii=False)


def _has_diffusers_component(root: Path, component: str, filenames: set[str]) -> bool:
    directory = root / component
    return directory.is_dir() and any((directory / name).is_file() for name in filenames)


def _is_supported_diffusers(root: Path) -> bool:
    weights = {
        "diffusion_pytorch_model.safetensors",
        "diffusion_pytorch_model.fp16.safetensors",
        "diffusion_pytorch_model.bin",
        "diffusion_pytorch_model.fp16.bin",
    }
    text_weights = {"model.safetensors", "model.fp16.safetensors", "pytorch_model.bin", "pytorch_model.fp16.bin"}
    return (
        (root / "model_index.json").is_file()
        and _has_diffusers_component(root, "unet", weights)
        and _has_diffusers_component(root, "vae", weights)
        and _has_diffusers_component(root, "text_encoder", text_weights)
    )


class ImageModelBridge:
    def __init__(self, ai_root: Path):
        self.root = Path(ai_root).expanduser().resolve()
        self.downloads = self.root / "Models" / "Downloads" / "Image"
        self.registry = self.root / "Models" / "Registry" / "Image"
        self.managed = self.root / "Models" / "ComfyUI"
        self.config_path = self.managed / "extra_model_paths.yaml"
        self._assert_workspace_path(self.downloads)
        self._assert_workspace_path(self.registry)
        self._assert_workspace_path(self.managed)

    def _assert_workspace_path(self, path: Path) -> None:
        try:
            relative = path.relative_to(self.root)
        except ValueError:
            raise ValueError("comfyui_managed_path_outside_workspace") from None
        current = self.root
        for part in relative.parts:
            current = current / part
            if current.is_symlink() or not _inside(current, self.root):
                raise ValueError("comfyui_managed_path_outside_workspace")

    def _receipt_models(self) -> list[dict[str, Any]]:
        models = []
        if not self.registry.is_dir():
            return models
        for receipt_path in sorted(self.registry.glob("*.json")):
            try:
                receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(receipt, dict):
                continue
            model_id = receipt.get("model_id")
            if receipt.get("status") != "downloaded" or not isinstance(model_id, str) or not MODEL_ID_RE.fullmatch(model_id):
                continue
            target = (self.downloads / model_id).resolve()
            if not _inside(target, self.downloads) or not target.is_dir():
                continue
            if receipt.get("path") and Path(receipt["path"]).resolve() != target:
                continue
            if _is_supported_diffusers(target):
                model_type = "diffusers"
                entry = target
                extension = ""
            else:
                candidates = []
                for current, dirs, files in os.walk(target, followlinks=False):
                    dirs[:] = [d for d in dirs if not (Path(current) / d).is_symlink()]
                    for filename in files:
                        path = Path(current) / filename
                        if path.suffix.lower() in {".safetensors", ".ckpt"} and not path.is_symlink():
                            candidates.append(path)
                model_type = "checkpoints" if len(candidates) == 1 and candidates[0].parent == target else "unsupported"
                entry = candidates[0] if model_type == "checkpoints" else target
                extension = entry.suffix.lower() if model_type == "checkpoints" else ""
            models.append({
                "model_id": model_id,
                "name": str(receipt.get("name") or model_id)[:160],
                "repo_id": str(receipt.get("repo_id") or "")[:200],
                "license": str(receipt.get("license") or "")[:120],
                "path": str(entry),
                "format": model_type,
                "extension": extension,
                "supported": model_type in IMAGE_CATEGORIES,
                "activated": False,
            })
        return models

    def list_models(self) -> dict[str, Any]:
        models = self._receipt_models()
        for model in models:
            category = IMAGE_CATEGORIES.get(model["format"])
            if category:
                name = model["model_id"] + model["extension"] if category == "checkpoints" else model["model_id"]
                link = self.managed / category / name
                model["activated"] = link.is_symlink() and link.resolve() == Path(model["path"]).resolve()
        return {
            "models": models,
            "config_path": str(self.config_path),
            "requires_comfyui_restart": True,
            "supported_formats": ["diffusers-directory", "single-file-checkpoint"],
        }

    def activate(self, model_id: str) -> dict[str, Any]:
        if not isinstance(model_id, str) or not MODEL_ID_RE.fullmatch(model_id):
            raise ValueError("invalid_image_model_id")
        model = next((m for m in self._receipt_models() if m["model_id"] == model_id), None)
        if model is None:
            raise FileNotFoundError("image_model_not_registered")
        category = IMAGE_CATEGORIES.get(model["format"])
        if not category:
            raise ValueError("image_model_format_not_supported")
        source = Path(model["path"]).resolve()
        allowed_root = self.downloads.resolve()
        if not _inside(source, allowed_root):
            raise ValueError("image_model_path_outside_workspace")
        destination_dir = self.managed / category
        self._assert_workspace_path(destination_dir)
        destination_dir.mkdir(parents=True, exist_ok=True)
        destination_name = model_id + model["extension"] if category == "checkpoints" else model_id
        destination = destination_dir / destination_name
        if destination.exists() or destination.is_symlink():
            if destination.is_symlink() and destination.resolve() == source:
                pass
            else:
                raise FileExistsError("image_model_activation_conflict")
        else:
            destination.symlink_to(source, target_is_directory=source.is_dir())
        self._write_config()
        return {
            "model_id": model_id,
            "format": model["format"],
            "activated": True,
            "config_path": str(self.config_path),
            "requires_comfyui_restart": True,
            "weights_copied": False,
        }

    def _write_config(self) -> None:
        self._assert_workspace_path(self.managed)
        self._assert_workspace_path(self.config_path)
        if self.config_path.is_symlink():
            raise ValueError("comfyui_config_path_is_symlink")
        self.managed.mkdir(parents=True, exist_ok=True)
        lines = [
            "# Generated by IAlocal. Do not edit; regenerate from the IAlocal model bridge.",
            "ialocal:",
            "  base_path: " + _yaml_quote(str(self.managed)),
            "  checkpoints: checkpoints",
            "  diffusers: diffusers",
            "",
        ]
        fd, temporary = tempfile.mkstemp(prefix=".extra-model-paths-", dir=str(self.managed), text=True)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write("\n".join(lines))
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, self.config_path)
        except BaseException:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise
