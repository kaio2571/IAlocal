"""Safe, metadata-only compatibility inspection for local image checkpoints.

This module never deserializes pickle checkpoints or loads tensor payloads.
It reads only bounded SafeTensors/GGUF headers and fails closed when the
architecture cannot be identified with sufficient confidence.
"""
from __future__ import annotations

import json
import re
import struct
from pathlib import Path, PurePosixPath
from typing import Any

SAFE_HEADER_MAX_BYTES = 16 * 1024 * 1024
GGUF_STRING_MAX_BYTES = 1024 * 1024
GGUF_METADATA_MAX_ITEMS = 50000
GGUF_ARRAY_MAX_ITEMS = 100000
CHECKPOINT_EXTENSIONS = {".safetensors", ".gguf", ".ckpt", ".pt", ".pth"}
ROOT_ID_RE = re.compile(r"^@[A-Za-z0-9_-]{1,80}$")
QUALIFIED_ID_RE = re.compile(r"^(@[A-Za-z0-9_-]{1,80})/(.+)$")


def _canonical(path: str | Path) -> Path:
    return Path(path).expanduser().resolve(strict=False)


def model_root_id(path: str | Path) -> str:
    """Match stable-diffusion.cpp's FNV-1a ID for a canonical model root."""
    value = _canonical(path).as_posix().encode("utf-8")
    result = 14695981039346656037
    for byte in value:
        result ^= byte
        result = (result * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return "@" + format(result, "016x")


def _safe_relative_path(value: Any) -> PurePosixPath | None:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        return None
    path = PurePosixPath(value)
    if path.is_absolute() or path.as_posix() != value:
        return None
    if any(part in {"", ".", ".."} for part in path.parts):
        return None
    return path


def _read_exact(handle: Any, size: int) -> bytes:
    if size < 0 or size > SAFE_HEADER_MAX_BYTES:
        raise ValueError("header_size_out_of_range")
    data = handle.read(size)
    if len(data) != size:
        raise ValueError("truncated_model_header")
    return data


def _read_safetensors_header(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    size = path.stat().st_size
    if size < 10:
        raise ValueError("safetensors_header_missing")
    with path.open("rb") as handle:
        raw_length = handle.read(8)
        if len(raw_length) != 8:
            raise ValueError("safetensors_header_missing")
        header_length = int.from_bytes(raw_length, "little", signed=False)
        if header_length < 2 or header_length > SAFE_HEADER_MAX_BYTES:
            raise ValueError("safetensors_header_size_invalid")
        if header_length > size - 8:
            raise ValueError("safetensors_header_truncated")
        header_bytes = _read_exact(handle, header_length)
    try:
        header = json.loads(header_bytes.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError("safetensors_header_invalid_json") from None
    if not isinstance(header, dict):
        raise ValueError("safetensors_header_invalid")
    metadata = header.get("__metadata__", {})
    if not isinstance(metadata, dict):
        metadata = {}
    tensors: dict[str, Any] = {}
    for name, item in header.items():
        if name == "__metadata__" or not isinstance(name, str) or not isinstance(item, dict):
            continue
        shape = item.get("shape")
        if isinstance(shape, list) and len(shape) <= 8 and all(
            isinstance(dimension, int) and not isinstance(dimension, bool) and 0 <= dimension <= 2**31
            for dimension in shape
        ):
            tensors[name[:256]] = shape
        if len(tensors) >= 10000:
            break
    return metadata, tensors


def _gguf_read_string(handle: Any) -> str:
    raw_length = _read_exact(handle, 8)
    length = struct.unpack("<Q", raw_length)[0]
    if length > GGUF_STRING_MAX_BYTES:
        raise ValueError("gguf_string_too_large")
    return _read_exact(handle, int(length)).decode("utf-8", errors="strict")


def _gguf_read_scalar(handle: Any, value_type: int) -> Any:
    formats = {
        0: ("<B", 1), 1: ("<b", 1), 2: ("<H", 2), 3: ("<h", 2),
        4: ("<I", 4), 5: ("<i", 4), 6: ("<f", 4), 7: ("<?", 1),
        10: ("<Q", 8), 11: ("<q", 8), 12: ("<d", 8),
    }
    if value_type == 8:
        return _gguf_read_string(handle)
    if value_type not in formats:
        raise ValueError("gguf_metadata_type_unsupported")
    fmt, size = formats[value_type]
    return struct.unpack(fmt, _read_exact(handle, size))[0]


def _gguf_read_value(handle: Any, value_type: int) -> Any:
    if value_type != 9:
        return _gguf_read_scalar(handle, value_type)
    element_type = struct.unpack("<I", _read_exact(handle, 4))[0]
    count = struct.unpack("<Q", _read_exact(handle, 8))[0]
    if count > GGUF_ARRAY_MAX_ITEMS:
        raise ValueError("gguf_array_too_large")
    values = []
    for index in range(int(count)):
        value = _gguf_read_scalar(handle, element_type)
        if index < 64:
            values.append(value)
    return values


def _read_gguf_header(path: Path) -> dict[str, Any]:
    with path.open("rb") as handle:
        if _read_exact(handle, 4) != b"GGUF":
            raise ValueError("gguf_magic_invalid")
        version = struct.unpack("<I", _read_exact(handle, 4))[0]
        if version not in {2, 3}:
            raise ValueError("gguf_version_unsupported")
        tensor_count = struct.unpack("<Q", _read_exact(handle, 8))[0]
        metadata_count = struct.unpack("<Q", _read_exact(handle, 8))[0]
        if tensor_count > 1_000_000 or metadata_count > GGUF_METADATA_MAX_ITEMS:
            raise ValueError("gguf_header_count_out_of_range")
        metadata: dict[str, Any] = {}
        for _ in range(int(metadata_count)):
            key = _gguf_read_string(handle)
            value_type = struct.unpack("<I", _read_exact(handle, 4))[0]
            value = _gguf_read_value(handle, value_type)
            if key.startswith("general.") or key.startswith("stable-diffusion.") or "model" in key or "arch" in key:
                metadata[key[:160]] = value
    return metadata


def _metadata_text(metadata: dict[str, Any]) -> str:
    pieces = []
    for key, value in metadata.items():
        lowered = key.lower()
        if any(part in lowered for part in ("architecture", "base_model", "model", "name", "title", "resolution", "finetune")):
            if isinstance(value, (str, int, float)):
                pieces.append(str(value))
    return " ".join(pieces).lower()


def _classify(
    filename: str,
    metadata: dict[str, Any] | None = None,
    tensors: dict[str, Any] | None = None,
    method: str = "filename",
) -> dict[str, Any]:
    metadata = metadata or {}
    tensors = tensors or {}
    lower_name = filename.lower().replace("_", " ").replace("-", " ")
    metadata_text = _metadata_text(metadata)
    combined = lower_name + " " + metadata_text
    architecture = str(metadata.get("general.architecture", "")).lower()
    metadata_family = "unknown"

    # FLUX/Chroma is not a single-file SD checkpoint recipe.
    if "flux" in architecture or re.search(r"\b(?:flux|chroma)\w*\b", combined):
        return {
            "supported": False, "family": "flux", "variant": "multi-component",
            "resolution": None, "confidence": "high" if "flux" in architecture else "medium",
            "method": "gguf-metadata" if method == "gguf-metadata" else method,
            "reason": "FLUX/Chroma não é um checkpoint SD de arquivo único; requer receita e componentes próprios.",
            "recipe_ids": [],
        }

    architecture_hints = " ".join(
        str(value).lower() for key, value in metadata.items()
        if isinstance(value, (str, int, float))
        and any(part in key.lower() for part in ("architecture", "base_model", "model_type", "name", "title"))
    )
    tensor_names = " ".join(tensors.keys()).lower()

    if (
        "sdxl" in architecture_hints or "stable-diffusion-xl" in architecture_hints
        or "sdxl" in combined or "stable diffusion xl" in combined
        or "conditioner.embedders.1." in tensor_names
        or "text_encoder_2" in tensor_names
    ):
        metadata_family = "sdxl"
    elif (
        "sd_v2" in architecture_hints or "stable-diffusion-v2" in architecture_hints
        or re.search(r"\b(?:sd ?2|sd2|v2 1|stable diffusion 2)\b", combined)
        or any(shape == [77, 1024] or shape == [1024, 77] for shape in tensors.values())
    ):
        metadata_family = "sd2"
    elif (
        "sd_v1" in architecture_hints or "stable-diffusion-v1" in architecture_hints
        or re.search(r"\b(?:sd ?1|sd15|v1 4|v1 5|stable diffusion 1)\b", combined)
        or any(shape == [77, 768] or shape == [768, 77] for shape in tensors.values())
    ):
        metadata_family = "sd1"

    confidence = "high" if metadata_family != "unknown" else "unknown"
    classification_method = method
    if metadata_family == "unknown":
        if re.search(r"\b(?:sdxl|stable diffusion xl)\b", combined):
            metadata_family = "sdxl"
        elif re.search(r"\b(?:sd turbo|stable diffusion turbo|sd1 turbo)\b", combined):
            metadata_family = "sd1"
        elif re.search(r"\b(?:sd 1 5|sd15|realistic vision|dreamshaper|stable diffusion 1 5|v1 5)\b", combined):
            metadata_family = "sd1"
        elif re.search(r"\b(?:sd 2 1|sd21|stable diffusion 2 1|v2 1)\b", combined):
            metadata_family = "sd2"
        if metadata_family != "unknown":
            confidence = "medium"
            classification_method = "curated-filename"

    if metadata_family == "unknown":
        return {
            "supported": False, "family": "unknown", "variant": "unknown",
            "resolution": None, "confidence": "unknown", "method": classification_method,
            "reason": "Arquitetura não identificada com segurança; o arquivo não será associado a uma receita por suposição.",
            "recipe_ids": [],
        }

    resolution_text = " ".join((filename, metadata_text))
    if re.search(r"\b768\b", resolution_text):
        resolution = 768
    elif re.search(r"\b512\b", resolution_text):
        resolution = 512
    else:
        resolution = 1024 if metadata_family == "sdxl" else 512 if metadata_family == "sd1" else None

    is_turbo = bool(re.search(r"\b(?:sd turbo|sdxl turbo|turbo)\b", combined))
    variant = "turbo" if is_turbo else "base"
    if metadata_family == "sd1":
        recipe_ids = ["sd-turbo"] if is_turbo else ["sd1-checkpoint"]
        reason = "Arquitetura SD 1.x identificada; receita de checkpoint único compatível."
        if is_turbo:
            reason = "Variante SD Turbo identificada; receita Turbo correspondente."
    elif metadata_family == "sdxl":
        recipe_ids = ["sdxl-turbo"] if is_turbo else ["sdxl-checkpoint"]
        reason = "Arquitetura SDXL identificada; receita correspondente."
        if is_turbo:
            reason = "Variante SDXL Turbo identificada; receita Turbo correspondente."
    else:
        if resolution not in {512, 768}:
            return {
                "supported": False, "family": "sd2", "variant": variant,
                "resolution": None, "confidence": confidence, "method": classification_method,
                "reason": "SD 2.x foi identificado, mas não foi possível distinguir a variante 512/768.",
                "recipe_ids": [],
            }
        recipe_ids = ["sd2-768-checkpoint"] if resolution == 768 else ["sd2-512-checkpoint"]
        reason = "Arquitetura SD 2.x identificada com resolução-base de " + str(resolution) + "."
    return {
        "supported": True, "family": metadata_family, "variant": variant,
        "resolution": resolution, "confidence": confidence, "method": classification_method,
        "reason": reason, "recipe_ids": recipe_ids,
    }


def inspect_model_file(file_record: dict[str, Any], model_roots: list[str | Path] | dict[str, str | Path]) -> dict[str, Any]:
    """Resolve and inspect one upstream model-files entry without loading weights."""
    unsupported = {
        "supported": False, "family": "unknown", "variant": "unknown", "resolution": None,
        "confidence": "unknown", "method": "none",
        "reason": "Metadados de origem/caminho insuficientes para inspeção segura.", "recipe_ids": [],
    }
    if not isinstance(file_record, dict) or file_record.get("category") != "checkpoints":
        return unsupported
    file_id = file_record.get("id")
    root_id = file_record.get("root")
    relative = _safe_relative_path(file_record.get("relative_path"))
    if not isinstance(file_id, str) or not isinstance(root_id, str) or not ROOT_ID_RE.fullmatch(root_id) or relative is None:
        return unsupported
    qualified = QUALIFIED_ID_RE.fullmatch(file_id)
    if qualified:
        if qualified.group(1) != root_id or qualified.group(2) != relative.as_posix():
            return {**unsupported, "reason": "ID qualificado não corresponde à raiz e ao caminho informado."}
    elif file_id != relative.as_posix():
        return {**unsupported, "reason": "ID do arquivo não corresponde ao caminho relativo informado."}

    if isinstance(model_roots, dict):
        roots = {str(key): _canonical(value) for key, value in model_roots.items()}
    else:
        roots = {model_root_id(value): _canonical(value) for value in model_roots}
    root = roots.get(root_id)
    if root is None:
        return {**unsupported, "reason": "Raiz do arquivo não pertence aos diretórios de modelos administrados pelo Agent."}
    try:
        target = (root / Path(*relative.parts)).resolve(strict=True)
        target.relative_to(root.resolve(strict=True))
        if not target.is_file() or target.suffix.lower() not in CHECKPOINT_EXTENSIONS:
            return {**unsupported, "reason": "Arquivo ausente, fora do diretório permitido ou com formato não suportado."}
        suffix = target.suffix.lower()
        if suffix == ".safetensors":
            metadata, tensors = _read_safetensors_header(target)
            result = _classify(str(file_record.get("name") or target.name), metadata, tensors, "safetensors-metadata")
        elif suffix == ".gguf":
            metadata = _read_gguf_header(target)
            result = _classify(str(file_record.get("name") or target.name), metadata, {}, "gguf-metadata")
        else:
            # PyTorch .ckpt/.pt/.pth files can contain pickle payloads. Never
            # deserialize them for discovery; only accept curated exact names.
            result = _classify(str(file_record.get("name") or target.name), {}, {}, "curated-filename")
            if result["confidence"] == "unknown":
                result["reason"] = "Checkpoint PyTorch sem metadados seguros; não será desserializado nem inferido."
    except (OSError, ValueError, UnicodeError, struct.error):
        return {**unsupported, "reason": "Cabeçalho do modelo inválido, truncado ou acima dos limites seguros de leitura."}
    return result
