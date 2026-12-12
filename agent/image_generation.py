"""Local ComfyUI image-generation adapter for IAlocal.

Only loopback ComfyUI instances are accepted. The adapter submits a bounded,
standard checkpoint workflow and never downloads, imports, or executes models.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any
from urllib.parse import urlparse

DEFAULT_URL = "http://127.0.0.1:8188"
MAX_RESPONSE_BYTES = 20 * 1024 * 1024
PROMPT_ID_RE = re.compile(r"^[a-fA-F0-9-]{16,64}$")
FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,180}$")
CHECKPOINT_EXTENSIONS = (".safetensors", ".ckpt", ".pt", ".pth")


def _safe_checkpoint_name(value: Any) -> bool:
    if not isinstance(value, str) or not value.lower().endswith(CHECKPOINT_EXTENSIONS):
        return False
    parts = value.split("/")
    return all(
        part not in ("", ".", "..") and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,180}", part)
        for part in parts
    )


def _validated_base_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme != "http" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("invalid_comfyui_url")
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        raise ValueError("invalid_comfyui_url")
    host = parsed.hostname.lower()
    if host != "localhost":
        try:
            if not ipaddress.ip_address(host).is_loopback:
                raise ValueError("comfyui_must_use_loopback")
        except ValueError as exc:
            if str(exc) == "comfyui_must_use_loopback":
                raise
            raise ValueError("comfyui_must_use_loopback") from None
    return "http://" + ("[" + host + "]" if ":" in host else host) + (":" + str(parsed.port) if parsed.port else "")


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


class ImageGenerationManager:
    def __init__(self, base_url: str | None = None, timeout: float = 8.0):
        self.base_url = _validated_base_url(base_url or os.environ.get("IALOCAL_COMFYUI_URL", DEFAULT_URL))
        self.timeout = max(1.0, min(float(timeout), 30.0))
        # Local backend requests bypass proxy settings and reject redirects.
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            _NoRedirectHandler(),
        )

    def _request(self, path: str, payload: dict[str, Any] | None = None, max_bytes: int = MAX_RESPONSE_BYTES) -> tuple[bytes, str]:
        url = self.base_url + path
        data = json.dumps(payload, separators=(",", ":")).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data is not None else {})
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                body = response.read(max_bytes + 1)
                if len(body) > max_bytes:
                    raise RuntimeError("comfyui_response_too_large")
                return body, response.headers.get("Content-Type", "application/octet-stream")
        except RuntimeError:
            raise
        except (OSError, urllib.error.URLError, urllib.error.HTTPError, TimeoutError):
            raise RuntimeError("comfyui_unavailable") from None

    def _json(self, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any] | list[Any]:
        body, _ = self._request(path, payload)
        try:
            result = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise RuntimeError("comfyui_invalid_response") from None
        if not isinstance(result, (dict, list)):
            raise RuntimeError("comfyui_invalid_response")
        return result

    def status(self) -> dict[str, Any]:
        try:
            self._json("/system_stats")
            return {"available": True, "backend": "ComfyUI"}
        except RuntimeError as exc:
            return {"available": False, "backend": "ComfyUI", "error": str(exc)}

    def models(self) -> dict[str, Any]:
        result = self._json("/models/checkpoints")
        if not isinstance(result, list):
            raise RuntimeError("comfyui_invalid_model_list")
        checkpoints = sorted({item for item in result if _safe_checkpoint_name(item)})
        return {"backend": "ComfyUI", "checkpoints": checkpoints}

    @staticmethod
    def _positive_int(value: Any, field: str, minimum: int, maximum: int, multiple: int | None = None) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise ValueError("invalid_" + field)
        if multiple and value % multiple:
            raise ValueError("invalid_" + field)
        return value

    def _upload_input_image(self, raw: bytes, content_type: str) -> str:
        """Upload a validated reference image into ComfyUI's input directory."""
        mime = str(content_type or "").split(";", 1)[0].strip().lower()
        extensions = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
        if not isinstance(raw, bytes) or not raw or len(raw) > MAX_RESPONSE_BYTES or mime not in extensions:
            raise ValueError("invalid_image_edit_source")
        valid_signature = (
            (mime == "image/png" and raw.startswith(b"\x89PNG\r\n\x1a\n")) or
            (mime == "image/jpeg" and raw.startswith(b"\xff\xd8\xff")) or
            (mime == "image/webp" and len(raw) >= 12 and raw.startswith(b"RIFF") and raw[8:12] == b"WEBP")
        )
        if not valid_signature:
            raise ValueError("invalid_image_edit_source")

        filename = "ialocal-edit-" + uuid.uuid4().hex + extensions[mime]
        boundary = "----IAlocal" + uuid.uuid4().hex
        chunks = []
        for field, value in (("type", "input"), ("overwrite", "false")):
            chunks.append(
                ("--" + boundary + "\r\n"
                 + 'Content-Disposition: form-data; name="' + field + '"\r\n\r\n'
                 + value + "\r\n").encode("utf-8")
            )
        chunks.append(
            ("--" + boundary + "\r\n"
             + 'Content-Disposition: form-data; name="image"; filename="' + filename + '"\r\n'
             + "Content-Type: " + mime + "\r\n\r\n").encode("utf-8")
        )
        chunks.extend((raw, b"\r\n", ("--" + boundary + "--\r\n").encode("ascii")))
        request = urllib.request.Request(
            self.base_url + "/upload/image",
            data=b"".join(chunks),
            headers={
                "Content-Type": "multipart/form-data; boundary=" + boundary,
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                body = response.read(131073)
                if len(body) > 131072:
                    raise RuntimeError("comfyui_invalid_image_upload_response")
        except RuntimeError:
            raise
        except (OSError, urllib.error.URLError, urllib.error.HTTPError, TimeoutError):
            raise RuntimeError("comfyui_image_upload_failed") from None
        try:
            result = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise RuntimeError("comfyui_invalid_image_upload_response") from None
        if not isinstance(result, dict):
            raise RuntimeError("comfyui_invalid_image_upload_response")
        uploaded_name = result.get("name")
        uploaded_subfolder = result.get("subfolder", "")
        if (not isinstance(uploaded_name, str) or not FILENAME_RE.fullmatch(uploaded_name)
                or uploaded_name in (".", "..") or not isinstance(uploaded_subfolder, str)):
            raise RuntimeError("comfyui_invalid_image_upload_response")
        subfolder_parts = uploaded_subfolder.replace("\\", "/").split("/") if uploaded_subfolder else []
        if not all(part not in ("", ".", "..") and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,100}", part)
                   for part in subfolder_parts):
            raise RuntimeError("comfyui_invalid_image_upload_response")
        if result.get("type") not in (None, "input"):
            raise RuntimeError("comfyui_invalid_image_upload_response")
        return "/".join([*subfolder_parts, uploaded_name])

    def generate(
        self,
        payload: dict[str, Any],
        *,
        source_image_data: tuple[bytes, str] | None = None,
    ) -> dict[str, Any]:
        prompt = payload.get("prompt")
        negative = payload.get("negative_prompt", "")
        model_type = payload.get("model_type", "checkpoint")
        checkpoint = payload.get("checkpoint")
        model_path = payload.get("model")
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 4000:
            raise ValueError("invalid_prompt")
        if not isinstance(negative, str) or len(negative) > 2000:
            raise ValueError("invalid_negative_prompt")
        if model_type == "checkpoint":
            if not _safe_checkpoint_name(checkpoint):
                raise ValueError("invalid_checkpoint")
        elif model_type == "diffusers":
            if not isinstance(model_path, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}", model_path):
                raise ValueError("invalid_diffusers_model")
        else:
            raise ValueError("invalid_image_model_type")
        width = self._positive_int(payload.get("width", 512), "width", 256, 1536, 64)
        height = self._positive_int(payload.get("height", 512), "height", 256, 1536, 64)
        steps = self._positive_int(payload.get("steps", 20), "steps", 1, 50)
        seed = payload.get("seed", 0)
        seed = self._positive_int(seed, "seed", 0, 2**32 - 1)
        if seed == 0:
            seed = secrets.randbelow(2**32)
        cfg = payload.get("cfg", 7.0)
        if isinstance(cfg, bool) or not isinstance(cfg, (int, float)) or not 1 <= float(cfg) <= 20:
            raise ValueError("invalid_cfg")

        source = payload.get("source_image")
        edit_strength = payload.get("edit_strength", 0.30)
        uploaded_image = None
        if source is not None:
            if (isinstance(edit_strength, bool) or not isinstance(edit_strength, (int, float))
                    or not 0.15 <= float(edit_strength) <= 0.75):
                raise ValueError("invalid_image_edit_strength")
            if not isinstance(source, dict) or set(source) != {"filename", "subfolder", "type", "backend"}:
                raise ValueError("invalid_image_edit_source")
            filename = source.get("filename")
            subfolder = source.get("subfolder")
            image_type = source.get("type")
            source_backend = source.get("backend")
            if (not isinstance(filename, str) or not FILENAME_RE.fullmatch(filename) or filename in (".", "..")
                    or not isinstance(subfolder, str) or image_type != "output"
                    or source_backend not in {"ComfyUI", "stable-diffusion.cpp"}):
                raise ValueError("invalid_image_edit_source")
            source_parts = subfolder.replace("\\", "/").split("/") if subfolder else []
            if not all(part not in ("", ".", "..") and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,100}", part)
                       for part in source_parts):
                raise ValueError("invalid_image_edit_source")
            if source_image_data is None:
                if source_backend != "ComfyUI":
                    raise ValueError("image_edit_source_unavailable")
                source_image_data = self.view_image(filename, "/".join(source_parts), image_type)
            elif source_backend != "stable-diffusion.cpp":
                raise ValueError("invalid_image_edit_source")
            if (not isinstance(source_image_data, tuple) or len(source_image_data) != 2
                    or not isinstance(source_image_data[0], bytes)):
                raise ValueError("invalid_image_edit_source")
            uploaded_image = self._upload_input_image(source_image_data[0], source_image_data[1])

        available = self.models()["checkpoints"]
        if model_type == "checkpoint" and checkpoint not in available:
            raise ValueError("checkpoint_not_available")
        loader = (
            {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoint}}
            if model_type == "checkpoint" else
            {"class_type": "DiffusersLoader", "inputs": {"model_path": model_path}}
        )
        workflow = {
            "1": loader,
            "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt.strip(), "clip": ["1", 1]}},
            "3": {"class_type": "CLIPTextEncode", "inputs": {"text": negative.strip(), "clip": ["1", 1]}},
        }
        if uploaded_image:
            workflow.update({
                "4": {"class_type": "LoadImage", "inputs": {"image": uploaded_image}},
                "5": {"class_type": "VAEEncode", "inputs": {"pixels": ["4", 0], "vae": ["1", 2]}},
                "6": {"class_type": "KSampler", "inputs": {
                    "seed": seed, "steps": steps, "cfg": float(cfg), "sampler_name": "euler",
                    "scheduler": "normal", "denoise": float(edit_strength), "model": ["1", 0],
                    "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["5", 0],
                }},
                "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
                "8": {"class_type": "SaveImage", "inputs": {"filename_prefix": "IAlocal", "images": ["7", 0]}},
            })
        else:
            workflow.update({
                "4": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
                "5": {"class_type": "KSampler", "inputs": {
                    "seed": seed, "steps": steps, "cfg": float(cfg), "sampler_name": "euler",
                    "scheduler": "normal", "denoise": 1.0, "model": ["1", 0],
                    "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0],
                }},
                "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
                "7": {"class_type": "SaveImage", "inputs": {"filename_prefix": "IAlocal", "images": ["6", 0]}},
            })
        result = self._json("/prompt", {"prompt": workflow, "client_id": str(uuid.uuid4())})
        prompt_id = result.get("prompt_id") if isinstance(result, dict) else None
        if not isinstance(prompt_id, str) or not PROMPT_ID_RE.fullmatch(prompt_id):
            raise RuntimeError("comfyui_invalid_prompt_response")
        return { "backend": "ComfyUI", "prompt_id": prompt_id, "status": "queued", "seed": seed }

    def history(self, prompt_id: str) -> dict[str, Any]:
        if not isinstance(prompt_id, str) or not PROMPT_ID_RE.fullmatch(prompt_id):
            raise ValueError("invalid_image_prompt_id")
        result = self._json("/history/" + urllib.parse.quote(prompt_id, safe=""))
        item = result.get(prompt_id) if isinstance(result, dict) else None
        if not isinstance(item, dict):
            return {"prompt_id": prompt_id, "status": "running", "images": []}
        status = item.get("status") if isinstance(item.get("status"), dict) else {}
        status_str = status.get("status_str")
        if status_str == "error":
            return {"prompt_id": prompt_id, "status": "failed", "error": "comfyui_generation_failed", "images": []}
        outputs = item.get("outputs") if isinstance(item.get("outputs"), dict) else {}
        images: list[dict[str, str]] = []
        for node in outputs.values():
            if not isinstance(node, dict):
                continue
            for image in node.get("images", []):
                if not isinstance(image, dict):
                    continue
                filename = image.get("filename")
                subfolder = image.get("subfolder", "")
                image_type = image.get("type", "output")
                if isinstance(filename, str) and FILENAME_RE.fullmatch(filename) and isinstance(subfolder, str) and image_type == "output":
                    parts = subfolder.replace("\\", "/").split("/") if subfolder else []
                    if all(part not in ("", ".", "..") and re.fullmatch(r"[A-Za-z0-9._ -]{1,100}", part) for part in parts):
                        images.append({"filename": filename, "subfolder": subfolder, "type": "output"})
        if status_str == "success" and images:
            return {"prompt_id": prompt_id, "status": "completed", "images": images}
        return {"prompt_id": prompt_id, "status": "running", "images": images}

    def view_image(self, filename: str, subfolder: str = "", image_type: str = "output") -> tuple[bytes, str]:
        if not isinstance(filename, str) or not FILENAME_RE.fullmatch(filename) or filename in (".", ".."):
            raise ValueError("invalid_image_reference")
        if image_type != "output":
            raise ValueError("invalid_image_reference")
        if not isinstance(subfolder, str):
            raise ValueError("invalid_image_reference")
        parts = subfolder.replace("\\", "/").split("/") if subfolder else []
        if not all(part not in ("", ".", "..") and re.fullmatch(r"[A-Za-z0-9._ -]{1,100}", part) for part in parts):
            raise ValueError("invalid_image_reference")
        query = urllib.parse.urlencode({"filename": filename, "subfolder": subfolder, "type": "output"})
        body, content_type = self._request("/view?" + query, max_bytes=MAX_RESPONSE_BYTES)
        media_type = content_type.split(";", 1)[0].strip().lower()
        if media_type not in {"image/png", "image/jpeg", "image/webp"}:
            raise RuntimeError("comfyui_invalid_image_response")
        return body, content_type
