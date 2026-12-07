"""Bounded, read-only inspection of GGUF headers and split-file sets.

This module intentionally never mmaps or reads tensor payloads. It reads only
the first shard's GGUF metadata section and validates the presence and sizes of
all expected sibling shards.
"""
from __future__ import annotations

import os
import re
import struct
from pathlib import Path
from typing import Any, BinaryIO

GGUF_MAGIC = b"GGUF"
SUPPORTED_VERSIONS = {2, 3}
MAX_HEADER_BYTES = 64 * 1024 * 1024
MAX_METADATA_FIELDS = 8192
MAX_STRING_BYTES = 4 * 1024 * 1024
MAX_ARRAY_ITEMS = 1_000_000
MAX_SHARDS = 256

SHARD_RE = re.compile(r"^(?P<prefix>.+?)-(?P<index>[0-9]{5})-of-(?P<count>[0-9]{5})\.gguf$", re.IGNORECASE)

# GGUF metadata scalar types from ggml/include/gguf.h.
SCALAR_TYPES: dict[int, tuple[str, int]] = {
    0: ("B", 1),   # UINT8
    1: ("b", 1),   # INT8
    2: ("H", 2),   # UINT16
    3: ("h", 2),   # INT16
    4: ("I", 4),   # UINT32
    5: ("i", 4),   # INT32
    6: ("f", 4),   # FLOAT32
    7: ("b", 1),   # BOOL (int8 on disk)
    10: ("Q", 8),  # UINT64
    11: ("q", 8),  # INT64
    12: ("d", 8),  # FLOAT64
}
STRING_TYPE = 8
ARRAY_TYPE = 9
# Values documented for GGUF general.file_type; unknown/future enums remain unknown.
FILE_TYPE_LABELS = {
    0: "MOSTLY_F32",
    1: "MOSTLY_F16",
    2: "MOSTLY_Q4_0",
    3: "MOSTLY_Q4_1",
    4: "MOSTLY_Q4_1_SOME_F16",
    7: "MOSTLY_Q8_0",
    8: "MOSTLY_Q5_0",
    9: "MOSTLY_Q5_1",
    10: "MOSTLY_Q2_K",
    11: "MOSTLY_Q3_K_S",
    12: "MOSTLY_Q3_K_M",
    13: "MOSTLY_Q3_K_L",
    14: "MOSTLY_Q4_K_S",
    15: "MOSTLY_Q4_K_M",
    16: "MOSTLY_Q5_K_S",
    17: "MOSTLY_Q5_K_M",
    18: "MOSTLY_Q6_K",
}

CAPTURE_EXACT = {
    "general.architecture",
    "general.name",
    "general.type",
    "general.file_type",
    "general.quantization_version",
    "general.alignment",
    "general.parameter_count",
    "general.size_label",
    "split.no",
    "split.count",
    "split.tensors.count",
    "tokenizer.ggml.model",
    "tokenizer.ggml.pre",
}
ARCHITECTURE_SUFFIXES = {
    ".context_length",
    ".block_count",
    ".embedding_length",
    ".expert_count",
    ".expert_used_count",
    ".attention.head_count",
    ".attention.head_count_kv",
    ".rope.dimension_count",
    ".ssm.conv_kernel",
    ".ssm.state_size",
    ".ssm.inner_size",
    ".ssm.time_step_rank",
}


class GGUFInspectionError(ValueError):
    """A bounded GGUF inspection failed for a specific, safe-to-display reason."""


class _BoundedReader:
    def __init__(self, stream: BinaryIO, file_size: int):
        self.stream = stream
        self.file_size = int(file_size)
        self.limit = min(self.file_size, MAX_HEADER_BYTES)

    def _check_range(self, size: int) -> None:
        if not isinstance(size, int) or size < 0:
            raise GGUFInspectionError("gguf_invalid_length")
        start = self.stream.tell()
        end = start + size
        if end < start or end > self.file_size:
            raise GGUFInspectionError("gguf_truncated_header")
        if end > self.limit:
            raise GGUFInspectionError("gguf_header_safety_limit_exceeded")

    def read_exact(self, size: int) -> bytes:
        self._check_range(size)
        data = self.stream.read(size)
        if len(data) != size:
            raise GGUFInspectionError("gguf_truncated_header")
        return data

    def unpack(self, fmt: str) -> Any:
        size = struct.calcsize("<" + fmt)
        return struct.unpack("<" + fmt, self.read_exact(size))[0]

    def read_string(self, *, key: bool = False) -> str:
        length = self.unpack("Q")
        limit = 256 * 1024 if key else MAX_STRING_BYTES
        if length > limit:
            raise GGUFInspectionError("gguf_string_safety_limit_exceeded")
        raw = self.read_exact(int(length))
        try:
            value = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise GGUFInspectionError("gguf_invalid_utf8") from exc
        if key and ("\x00" in value or not value):
            raise GGUFInspectionError("gguf_invalid_metadata_key")
        return value

    def skip(self, size: int) -> None:
        self._check_range(size)
        self.stream.seek(size, os.SEEK_CUR)

    def read_value(self, value_type: int, *, capture: bool = False) -> Any:
        if value_type in SCALAR_TYPES:
            fmt, size = SCALAR_TYPES[value_type]
            value = self.unpack(fmt)
            return bool(value) if value_type == 7 else value
        if value_type == STRING_TYPE:
            value = self.read_string()
            return value if capture else None
        if value_type != ARRAY_TYPE:
            raise GGUFInspectionError("gguf_unknown_metadata_type")

        element_type = self.unpack("I")
        count = self.unpack("Q")
        if count > MAX_ARRAY_ITEMS:
            raise GGUFInspectionError("gguf_array_safety_limit_exceeded")
        if element_type in SCALAR_TYPES:
            _, element_size = SCALAR_TYPES[element_type]
            self.skip(int(count) * element_size)
            return None
        if element_type == STRING_TYPE:
            for _ in range(int(count)):
                length = self.unpack("Q")
                if length > MAX_STRING_BYTES:
                    raise GGUFInspectionError("gguf_string_safety_limit_exceeded")
                self.skip(int(length))
            return None
        # GGUF arrays are one-dimensional and do not allow nested arrays.
        raise GGUFInspectionError("gguf_unsupported_array_type")


def _capture_key(key: str, architecture: str) -> bool:
    if key in CAPTURE_EXACT:
        return True
    # Metadata ordering is not assumed: architecture-specific keys may precede
    # general.architecture in a valid GGUF header.
    return key.endswith(tuple(ARCHITECTURE_SUFFIXES))


def read_gguf_header(path: str | Path) -> dict[str, Any]:
    """Read GGUF metadata only; tensor payload bytes are never touched."""
    target = Path(path)
    if target.is_symlink() or not target.is_file():
        raise GGUFInspectionError("gguf_file_not_regular")
    try:
        file_size = target.stat(follow_symlinks=False).st_size
        with target.open("rb") as stream:
            reader = _BoundedReader(stream, file_size)
            if reader.read_exact(4) != GGUF_MAGIC:
                raise GGUFInspectionError("gguf_magic_invalid")
            version = reader.unpack("I")
            if version not in SUPPORTED_VERSIONS:
                raise GGUFInspectionError("gguf_version_unsupported")
            tensor_count = reader.unpack("Q")
            metadata_count = reader.unpack("Q")
            if tensor_count > 2_000_000 or metadata_count > MAX_METADATA_FIELDS:
                raise GGUFInspectionError("gguf_header_count_safety_limit_exceeded")

            metadata: dict[str, Any] = {}
            architecture = ""
            for _ in range(int(metadata_count)):
                key = reader.read_string(key=True)
                value_type = reader.unpack("I")
                capture = _capture_key(key, architecture)
                value = reader.read_value(value_type, capture=capture)
                if capture:
                    metadata[key] = value
                    if key == "general.architecture" and isinstance(value, str):
                        architecture = value

            header_bytes = stream.tell()
    except GGUFInspectionError:
        raise
    except OSError as exc:
        raise GGUFInspectionError("gguf_file_unreadable") from exc
    except (OverflowError, struct.error, ValueError) as exc:
        raise GGUFInspectionError("gguf_header_malformed") from exc

    architecture = metadata.get("general.architecture")
    if not isinstance(architecture, str) or not architecture:
        raise GGUFInspectionError("gguf_architecture_missing")

    def number(suffix: str) -> int | None:
        value = metadata.get(architecture + suffix)
        return int(value) if isinstance(value, (int, float)) and value >= 0 else None

    selected = {
        key: value for key, value in metadata.items()
        if isinstance(value, (str, int, float, bool)) and value is not None
    }
    return {
        "format": "GGUF",
        "version": version,
        "architecture": architecture,
        "name": metadata.get("general.name") if isinstance(metadata.get("general.name"), str) else "",
        "file_type": metadata.get("general.file_type"),
        "file_type_label": FILE_TYPE_LABELS.get(metadata.get("general.file_type"), "UNKNOWN_OR_UNDECLARED"),
        "file_type_description": (
            "MOSTLY_F16 — F16 predominante; o enum descreve a maioria dos tensores e admite tensores 1D em outro tipo"
            if metadata.get("general.file_type") == 1 else ""
        ),
        "quantization_version": metadata.get("general.quantization_version"),
        "parameter_count": metadata.get("general.parameter_count"),
        "context_length": number(".context_length"),
        "block_count": number(".block_count"),
        "embedding_length": number(".embedding_length"),
        "expert_count": number(".expert_count"),
        "expert_used_count": number(".expert_used_count"),
        "attention_head_count": number(".attention.head_count"),
        "attention_head_count_kv": number(".attention.head_count_kv"),
        "rope_dimension_count": number(".rope.dimension_count"),
        "ssm_conv_kernel": number(".ssm.conv_kernel"),
        "ssm_state_size": number(".ssm.state_size"),
        "ssm_inner_size": number(".ssm.inner_size"),
        "ssm_time_step_rank": number(".ssm.time_step_rank"),
        "tensor_count_in_first_shard": int(tensor_count),
        "metadata_field_count": int(metadata_count),
        "header_bytes_read": int(header_bytes),
        "metadata": selected,
    }


def _resolve_inside_roots(path: Path, roots: list[Path]) -> tuple[Path, Path]:
    if path.is_symlink():
        raise GGUFInspectionError("gguf_symlink_not_allowed")
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise GGUFInspectionError("gguf_file_not_found") from exc
    if not resolved.is_file() or resolved.suffix.lower() != ".gguf":
        raise GGUFInspectionError("gguf_file_not_regular")
    for root_candidate in roots:
        try:
            root = Path(root_candidate).resolve(strict=True)
            relative = resolved.relative_to(root)
        except (OSError, ValueError):
            continue
        current = root
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise GGUFInspectionError("gguf_symlink_not_allowed")
        return root, resolved
    raise GGUFInspectionError("gguf_path_outside_model_roots")


def inspect_gguf_sharded_model(first_shard_path: str | Path, roots: list[Path]) -> dict[str, Any]:
    """Validate a GGUF shard set and inspect only the first shard's metadata."""
    _, selected = _resolve_inside_roots(Path(first_shard_path), roots)
    match = SHARD_RE.fullmatch(selected.name)
    shard_paths: list[Path] = []
    first_shard = selected
    shard_count = 1
    if match:
        prefix = match.group("prefix")
        extension = selected.suffix
        shard_index = int(match.group("index"))
        shard_count = int(match.group("count"))
        if shard_count < 1 or shard_count > MAX_SHARDS:
            raise GGUFInspectionError("gguf_shard_count_unsupported")
        if shard_index < 1 or shard_index > shard_count:
            raise GGUFInspectionError("gguf_shard_index_out_of_range")
        first_shard = selected.parent / f"{prefix}-00001-of-{shard_count:05d}{extension}"
        if not first_shard.exists():
            raise GGUFInspectionError("gguf_first_shard_missing")
        shard_paths = [
            selected.parent / f"{prefix}-{index:05d}-of-{shard_count:05d}{extension}"
            for index in range(1, shard_count + 1)
        ]
    else:
        shard_paths = [selected]

    shard_records: list[dict[str, Any]] = []
    total_size = 0
    for shard in shard_paths:
        _, resolved_shard = _resolve_inside_roots(shard, roots)
        try:
            stat_result = resolved_shard.stat(follow_symlinks=False)
            size = stat_result.st_size
        except OSError as exc:
            raise GGUFInspectionError("gguf_shard_unreadable") from exc
        if size <= 0:
            raise GGUFInspectionError("gguf_shard_empty")
        total_size += size
        shard_records.append({
            "name": resolved_shard.name,
            "size_bytes": int(size),
            "mtime_ns": str(stat_result.st_mtime_ns),
            "ctime_ns": str(stat_result.st_ctime_ns),
        })

    header = read_gguf_header(first_shard)
    declared_shards = header["metadata"].get("split.count")
    if isinstance(declared_shards, int) and declared_shards != shard_count:
        raise GGUFInspectionError("gguf_split_count_mismatch")

    return {
        "status": "metadata_inspected",
        "model_directory": selected.parent.name,
        "first_shard": first_shard.name,
        "shard_count": shard_count,
        "shards": shard_records,
        "total_size_bytes": total_size,
        "header": header,
        "inspection": {
            "scope": "first-shard-header-and-metadata",
            "header_bytes_read": header["header_bytes_read"],
            "tensor_payloads_read": False,
            "weights_loaded": False,
            "checksums_computed": False,
        },
    }
