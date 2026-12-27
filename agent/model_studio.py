# SPDX-License-Identifier: GPL-2.0-only
"""Dataset preparation and training-readiness inspection for IA Engine Model Studio.

This module deliberately does not import ML frameworks, install packages, execute
training, or alter model/runtime state. Dataset ingestion is a local, bounded,
transactional normalization step.
"""
from __future__ import annotations

import hashlib
from contextlib import closing
import importlib.metadata
import json
import os
import platform
import re
import shutil
import sqlite3
import stat
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import http_router
import openai_compat
import model_studio_engine_bridge as engine_bridge

MAX_DATASET_BYTES = 16 * 1024 * 1024
MAX_REQUEST_BYTES = MAX_DATASET_BYTES * 2 + 128 * 1024
MAX_LINE_BYTES = 512 * 1024
MAX_EXAMPLES = 10_000
MAX_MESSAGES_PER_EXAMPLE = 64
MAX_MESSAGE_CHARS = 32_768
MAX_EXAMPLE_CHARS = 65_536
MAX_DATASETS = 50
MAX_STORAGE_BYTES = 128 * 1024 * 1024
SUPPORTED_FORMATS = frozenset({"auto", "chatml", "alpaca", "sharegpt"})
ROLES = frozenset({"system", "user", "assistant"})
_DATABASE_NAME = "datasets.sqlite3"
_PROBE_LOCK = threading.Lock()
_PROBE_CACHE: tuple[float, dict[str, Any]] | None = None


class ModelStudioError(ValueError):
    """Expected validation or storage error with a stable API code."""

    def __init__(self, code: str, status: int = 400) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _bounded_text(value: Any, *, field: str, maximum: int, required: bool = False) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ModelStudioError(field + "_must_be_text")
    value = value.strip()
    if required and not value:
        raise ModelStudioError(field + "_required")
    if len(value) > maximum:
        raise ModelStudioError(field + "_too_long")
    if any(ord(char) < 32 and char not in "\t\n\r" for char in value):
        raise ModelStudioError(field + "_contains_control_characters")
    return value


def _reject_json_constant(value: str) -> None:
    raise ValueError("non_standard_json_constant:" + value)


def _reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key:" + key)
        result[key] = value
    return result


def _validate_message_text(content: str, field: str) -> str:
    try:
        content.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ModelStudioError(field + "_invalid_unicode") from exc
    if any(ord(char) < 32 and char not in "\t\n\r" for char in content):
        raise ModelStudioError(field + "_contains_control_characters")
    return content


def _detect_format(record: dict[str, Any]) -> str:
    if "messages" in record:
        return "chatml"
    if "instruction" in record and "output" in record:
        return "alpaca"
    if "conversations" in record:
        return "sharegpt"
    raise ModelStudioError("dataset_format_not_recognized")


def _normalize_chatml(record: dict[str, Any]) -> dict[str, Any]:
    if set(record) != {"messages"}:
        raise ModelStudioError("chatml_record_fields_unsupported")
    messages = record.get("messages")
    if not isinstance(messages, list):
        raise ModelStudioError("chatml_messages_must_be_array")
    normalized: list[dict[str, str]] = []
    for item in messages:
        if not isinstance(item, dict):
            raise ModelStudioError("chatml_message_must_be_object")
        if set(item) - {"role", "content"}:
            raise ModelStudioError("chatml_message_fields_unsupported")
        role = item.get("role")
        content = item.get("content")
        if not isinstance(role, str) or role not in ROLES:
            raise ModelStudioError("chatml_role_unsupported")
        if not isinstance(content, str):
            raise ModelStudioError("chatml_content_must_be_text")
        content = content.strip()
        if not content:
            raise ModelStudioError("chatml_content_empty")
        content = _validate_message_text(content, "chatml_content")
        if len(content) > MAX_MESSAGE_CHARS:
            raise ModelStudioError("chatml_message_too_long")
        normalized.append({"role": role, "content": content})
    return _validate_messages(normalized)


def _normalize_alpaca(record: dict[str, Any]) -> dict[str, Any]:
    if set(record) - {"instruction", "input", "output", "system"}:
        raise ModelStudioError("alpaca_fields_unsupported")
    instruction = record.get("instruction")
    extra_input = record.get("input", "")
    output = record.get("output")
    system = record.get("system", "")
    if not isinstance(instruction, str) or not instruction.strip():
        raise ModelStudioError("alpaca_instruction_required")
    if not isinstance(extra_input, str):
        raise ModelStudioError("alpaca_input_must_be_text")
    if not isinstance(output, str) or not output.strip():
        raise ModelStudioError("alpaca_output_required")
    if not isinstance(system, str):
        raise ModelStudioError("alpaca_system_must_be_text")
    user_content = _validate_message_text(instruction.strip(), "alpaca_instruction")
    if extra_input.strip():
        user_content += "\n\nInput:\n" + extra_input.strip()
    user_content = _validate_message_text(user_content, "alpaca_input")
    output_text = _validate_message_text(output.strip(), "alpaca_output")
    system_text = _validate_message_text(system.strip(), "alpaca_system")
    if len(user_content) > MAX_MESSAGE_CHARS or len(output_text) > MAX_MESSAGE_CHARS:
        raise ModelStudioError("alpaca_message_too_long")
    messages: list[dict[str, str]] = []
    if system_text:
        if len(system_text) > MAX_MESSAGE_CHARS:
            raise ModelStudioError("alpaca_message_too_long")
        messages.append({"role": "system", "content": system_text})
    messages.extend([
        {"role": "user", "content": user_content},
        {"role": "assistant", "content": output_text},
    ])
    return _validate_messages(messages)


def _normalize_sharegpt(record: dict[str, Any]) -> dict[str, Any]:
    if set(record) != {"conversations"}:
        raise ModelStudioError("sharegpt_record_fields_unsupported")
    conversations = record.get("conversations")
    if not isinstance(conversations, list):
        raise ModelStudioError("sharegpt_conversations_must_be_array")
    aliases = {
        "human": "user", "user": "user",
        "gpt": "assistant", "assistant": "assistant", "bot": "assistant",
        "system": "system",
    }
    normalized: list[dict[str, str]] = []
    for item in conversations:
        if not isinstance(item, dict):
            raise ModelStudioError("sharegpt_message_must_be_object")
        if set(item) - {"from", "role", "value", "content"}:
            raise ModelStudioError("sharegpt_message_fields_unsupported")
        if ("from" in item and "role" in item) or ("value" in item and "content" in item):
            raise ModelStudioError("sharegpt_message_fields_ambiguous")
        raw_role = item.get("from", item.get("role"))
        raw_content = item.get("value", item.get("content"))
        role = aliases.get(str(raw_role).strip().lower()) if isinstance(raw_role, str) else None
        if role is None:
            raise ModelStudioError("sharegpt_role_unsupported")
        if not isinstance(raw_content, str):
            raise ModelStudioError("sharegpt_content_must_be_text")
        content = raw_content.strip()
        if not content:
            raise ModelStudioError("sharegpt_content_empty")
        content = _validate_message_text(content, "sharegpt_content")
        if len(content) > MAX_MESSAGE_CHARS:
            raise ModelStudioError("sharegpt_message_too_long")
        normalized.append({"role": role, "content": content})
    return _validate_messages(normalized)


def _validate_messages(messages: list[dict[str, str]]) -> dict[str, Any]:
    if len(messages) < 2:
        raise ModelStudioError("example_requires_at_least_two_messages")
    if len(messages) > MAX_MESSAGES_PER_EXAMPLE:
        raise ModelStudioError("example_has_too_many_messages")
    if not any(item["role"] == "user" for item in messages):
        raise ModelStudioError("example_missing_user_message")
    if not any(item["role"] == "assistant" for item in messages):
        raise ModelStudioError("example_missing_assistant_message")
    if sum(len(item["content"]) for item in messages) > MAX_EXAMPLE_CHARS:
        raise ModelStudioError("example_text_too_long")
    return {"messages": messages}


def normalize_jsonl(content: str, data_format: str = "auto") -> dict[str, Any]:
    """Validate JSONL and return canonical ChatML plus import diagnostics."""
    if not isinstance(data_format, str) or data_format not in SUPPORTED_FORMATS:
        raise ModelStudioError("dataset_format_unsupported")
    if not isinstance(content, str):
        raise ModelStudioError("dataset_content_must_be_text")
    try:
        raw = content.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ModelStudioError("dataset_content_invalid_unicode") from exc
    if not raw or len(raw) > MAX_DATASET_BYTES:
        raise ModelStudioError("dataset_size_invalid", 413)
    if content.startswith("\ufeff"):
        content = content[1:]

    normalized_records: list[str] = []
    seen: set[str] = set()
    detected: set[str] = set()
    duplicate_count = 0
    empty_line_count = 0
    source_line_count = 0

    for line_number, line in enumerate(content.splitlines(), start=1):
        if not line.strip():
            empty_line_count += 1
            continue
        source_line_count += 1
        if len(line.encode("utf-8")) > MAX_LINE_BYTES:
            raise ModelStudioError("dataset_line_too_large:" + str(line_number), 413)
        if source_line_count > MAX_EXAMPLES:
            raise ModelStudioError("dataset_example_limit_exceeded", 413)
        try:
            record = json.loads(
                line,
                parse_constant=_reject_json_constant,
                object_pairs_hook=_reject_duplicate_json_keys,
            )
        except (json.JSONDecodeError, ValueError, RecursionError) as exc:
            raise ModelStudioError("dataset_invalid_json_line:" + str(line_number)) from exc
        if not isinstance(record, dict):
            raise ModelStudioError("dataset_record_must_be_object:" + str(line_number))
        detected_format = _detect_format(record) if data_format == "auto" else data_format
        if data_format != "auto":
            actual = _detect_format(record)
            if actual != data_format:
                raise ModelStudioError("dataset_format_mismatch:" + str(line_number))
        detected.add(detected_format)
        try:
            if detected_format == "chatml":
                normalized = _normalize_chatml(record)
            elif detected_format == "alpaca":
                normalized = _normalize_alpaca(record)
            else:
                normalized = _normalize_sharegpt(record)
        except ModelStudioError as exc:
            raise ModelStudioError(exc.code + ":" + str(line_number), exc.status) from exc
        canonical = json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if digest in seen:
            duplicate_count += 1
            continue
        seen.add(digest)
        normalized_records.append(canonical)

    if not normalized_records:
        raise ModelStudioError("dataset_has_no_valid_examples")
    canonical_jsonl = ("\n".join(normalized_records) + "\n").encode("utf-8")
    if len(canonical_jsonl) > MAX_STORAGE_BYTES:
        raise ModelStudioError("normalized_dataset_too_large", 413)
    format_label = next(iter(detected)) if len(detected) == 1 else "mixed"
    warnings: list[str] = []
    if empty_line_count:
        warnings.append("empty_lines_ignored:" + str(empty_line_count))
    if duplicate_count:
        warnings.append("duplicate_examples_removed:" + str(duplicate_count))
    return {
        "canonical_jsonl": canonical_jsonl,
        "format": format_label,
        "detected_formats": sorted(detected),
        "example_count": len(normalized_records),
        "source_record_count": source_line_count,
        "duplicate_count": duplicate_count,
        "empty_line_count": empty_line_count,
        "warnings": warnings,
        "sha256": hashlib.sha256(canonical_jsonl).hexdigest(),
        "size_bytes": len(canonical_jsonl),
    }


class DatasetStore:
    """Private SQLite registry; caller-supplied paths are never accepted."""

    def __init__(
        self,
        state_root: str | Path,
        *,
        max_datasets: int = MAX_DATASETS,
        max_storage_bytes: int = MAX_STORAGE_BYTES,
    ) -> None:
        self.root = Path(state_root) / "model-studio"
        self.db_path = self.root / _DATABASE_NAME
        self.max_datasets = max_datasets
        self.max_storage_bytes = max_storage_bytes
        self._prepare_storage()

    def _prepare_storage(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.root.is_symlink() or not self.root.is_dir():
            raise ModelStudioError("dataset_storage_not_private", 503)
        try:
            os.chmod(self.root, 0o700)
        except OSError as exc:
            raise ModelStudioError("dataset_storage_permissions_failed", 503) from exc
        if self.db_path.is_symlink():
            raise ModelStudioError("dataset_database_symlink_rejected", 503)
        if self.db_path.exists():
            try:
                metadata = self.db_path.stat()
            except OSError as exc:
                raise ModelStudioError("dataset_database_unavailable", 503) from exc
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != getattr(os, "getuid", lambda: metadata.st_uid)():
                raise ModelStudioError("dataset_database_owner_invalid", 503)
            if metadata.st_mode & 0o077:
                raise ModelStudioError("dataset_database_permissions_invalid", 503)
        else:
            try:
                descriptor = os.open(self.db_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(descriptor)
            except FileExistsError:
                if self.db_path.is_symlink():
                    raise ModelStudioError("dataset_database_symlink_rejected", 503)
            except OSError as exc:
                raise ModelStudioError("dataset_database_create_failed", 503) from exc
        try:
            with closing(self._connect()) as connection, connection:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS datasets (
                        dataset_id TEXT PRIMARY KEY,
                        name TEXT NOT NULL,
                        format TEXT NOT NULL,
                        source TEXT NOT NULL,
                        license TEXT NOT NULL,
                        example_count INTEGER NOT NULL,
                        duplicate_count INTEGER NOT NULL,
                        sha256 TEXT NOT NULL,
                        size_bytes INTEGER NOT NULL,
                        created_at TEXT NOT NULL,
                        canonical_jsonl BLOB NOT NULL
                    )
                    """
                )
                connection.execute("CREATE INDEX IF NOT EXISTS datasets_created_at ON datasets(created_at)")
            os.chmod(self.db_path, 0o600)
        except (OSError, sqlite3.Error) as exc:
            raise ModelStudioError("dataset_database_initialize_failed", 503) from exc

    def _connect(self) -> sqlite3.Connection:
        if self.db_path.is_symlink():
            raise ModelStudioError("dataset_database_symlink_rejected", 503)
        connection = sqlite3.connect(str(self.db_path), timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def create(
        self,
        *,
        name: str,
        data_format: str,
        content: str,
        source: str = "",
        license_name: str = "",
    ) -> dict[str, Any]:
        normalized = normalize_jsonl(content, data_format)
        safe_name = _bounded_text(name or "Dataset " + _utc_now(), field="dataset_name", maximum=80, required=True)
        safe_source = _bounded_text(source, field="dataset_source", maximum=200)
        safe_license = _bounded_text(license_name, field="dataset_license", maximum=100)
        dataset_id = uuid.uuid4().hex
        created_at = _utc_now()
        payload = normalized["canonical_jsonl"]
        try:
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                count, total = connection.execute(
                    "SELECT COUNT(*), COALESCE(SUM(size_bytes), 0) FROM datasets"
                ).fetchone()
                if int(count) >= self.max_datasets:
                    raise ModelStudioError("dataset_count_limit_reached", 409)
                if int(total) + len(payload) > self.max_storage_bytes:
                    raise ModelStudioError("dataset_storage_quota_exceeded", 413)
                existing = connection.execute(
                    "SELECT dataset_id FROM datasets WHERE sha256 = ? LIMIT 1",
                    (normalized["sha256"],),
                ).fetchone()
                if existing:
                    raise ModelStudioError("dataset_already_registered", 409)
                connection.execute(
                    """
                    INSERT INTO datasets (
                        dataset_id, name, format, source, license, example_count,
                        duplicate_count, sha256, size_bytes, created_at, canonical_jsonl
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        dataset_id, safe_name, normalized["format"], safe_source, safe_license,
                        normalized["example_count"], normalized["duplicate_count"],
                        normalized["sha256"], len(payload), created_at, sqlite3.Binary(payload),
                    ),
                )
        except ModelStudioError:
            raise
        except sqlite3.Error as exc:
            raise ModelStudioError("dataset_registry_write_failed", 503) from exc
        return {
            "dataset_id": dataset_id,
            "name": safe_name,
            "format": normalized["format"],
            "detected_formats": normalized["detected_formats"],
            "example_count": normalized["example_count"],
            "duplicate_count": normalized["duplicate_count"],
            "sha256": normalized["sha256"],
            "size_bytes": len(payload),
            "source": safe_source,
            "license": safe_license,
            "created_at": created_at,
            "warnings": normalized["warnings"],
        }

    def delete(self, dataset_id: str) -> dict[str, Any]:
        """Remove one dataset from the local registry. This is logical deletion, not secure erasure."""
        if not isinstance(dataset_id, str) or not re.fullmatch(r"[a-f0-9]{32}", dataset_id):
            raise ModelStudioError("dataset_id_invalid")
        try:
            with closing(self._connect()) as connection, connection:
                connection.execute("BEGIN IMMEDIATE")
                row = connection.execute(
                    "SELECT name FROM datasets WHERE dataset_id = ?", (dataset_id,)
                ).fetchone()
                if row is None:
                    raise ModelStudioError("dataset_not_found", 404)
                connection.execute("DELETE FROM datasets WHERE dataset_id = ?", (dataset_id,))
        except ModelStudioError:
            raise
        except sqlite3.Error as exc:
            raise ModelStudioError("dataset_registry_delete_failed", 503) from exc
        return {"dataset_id": dataset_id, "name": str(row["name"]), "deleted": True}

    def read_content(self, dataset_id: str) -> bytes:
        """Return only a registered normalized dataset after verifying its digest."""
        if not isinstance(dataset_id, str) or not re.fullmatch(r"[a-f0-9]{32}", dataset_id):
            raise ModelStudioError("dataset_id_invalid")
        try:
            with closing(self._connect()) as connection:
                row = connection.execute(
                    "SELECT canonical_jsonl, sha256, size_bytes FROM datasets WHERE dataset_id = ?",
                    (dataset_id,),
                ).fetchone()
        except sqlite3.Error as exc:
            raise ModelStudioError("dataset_registry_read_failed", 503) from exc
        if row is None:
            raise ModelStudioError("dataset_not_found", 404)
        content = bytes(row["canonical_jsonl"])
        if len(content) != int(row["size_bytes"]) or hashlib.sha256(content).hexdigest() != row["sha256"]:
            raise ModelStudioError("dataset_integrity_check_failed", 503)
        return content

    def list(self) -> list[dict[str, Any]]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT dataset_id, name, format, source, license, example_count,
                           duplicate_count, sha256, size_bytes, created_at
                    FROM datasets ORDER BY created_at DESC, dataset_id DESC
                    LIMIT ?
                    """,
                    (self.max_datasets,),
                ).fetchall()
        except sqlite3.Error as exc:
            raise ModelStudioError("dataset_registry_read_failed", 503) from exc
        return [dict(row) for row in rows]


    def engine_dataset(self, dataset_id: str):
        """Return the immutable Engine revision and validate the stored samples."""
        record = next((item for item in self.list() if item["dataset_id"] == dataset_id), None)
        if record is None:
            raise ModelStudioError("dataset_not_found", 404)
        content = self.read_content(dataset_id)
        try:
            return engine_bridge.validate_dataset_record(record, content)
        except engine_bridge.DatasetBridgeError as exc:
            raise ModelStudioError(exc.code, 503) from exc

    def iter_engine_samples(self, dataset_id: str):
        """Yield canonical contract objects from the existing normalized JSONL."""
        record = next((item for item in self.list() if item["dataset_id"] == dataset_id), None)
        if record is None:
            raise ModelStudioError("dataset_not_found", 404)
        content = self.read_content(dataset_id)
        return engine_bridge.iter_canonical_samples(record, content)


def _state_root() -> Path:
    ai_root = Path(
        os.environ.get(
            "IALOCAL_AI_ROOT",
            str(Path.home() / ".local" / "share" / "ialocal" / "AI"),
        )
    ).expanduser()
    return ai_root / "Agents" / "ialocal-agent" / "state"


def _package_versions() -> dict[str, str | None]:
    packages = ("torch", "transformers", "peft", "trl", "bitsandbytes", "unsloth", "datasets")
    result: dict[str, str | None] = {}
    for package in packages:
        try:
            result[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            result[package] = None
        except (OSError, ValueError):
            result[package] = None
    return result


def _rocminfo_targets() -> list[str]:
    executable = shutil.which("rocminfo")
    if not executable:
        return []
    try:
        result = subprocess.run(
            [executable],
            capture_output=True,
            text=True,
            timeout=4.0,
            check=False,
            env={"PATH": os.environ.get("PATH", os.defpath), "HOME": str(Path.home()), "LANG": "C"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if result.returncode != 0:
        return []
    targets = sorted(set(re.findall(r"\bgfx[0-9]{4}\b", result.stdout[:1_000_000], flags=re.IGNORECASE)))
    return [item.lower() for item in targets[:32]]


def _infer_amd_target_from_sysfs() -> list[dict[str, str]]:
    inferred: list[dict[str, str]] = []
    for device_path in sorted(Path("/sys/class/drm").glob("card[0-9]*/device")):
        try:
            if (device_path / "vendor").read_text(encoding="ascii").strip().lower() != "0x1002":
                continue
            device_id = (device_path / "device").read_text(encoding="ascii").strip().lower()
        except (OSError, UnicodeError):
            continue
        # Navi 10 PCI ID 1002:731F is the RX 5700 XT / gfx1010 family.
        if device_id == "0x731f":
            inferred.append({
                "target": "gfx1010",
                "method": "pci_device_id",
                "confidence": "hardware_id_inference",
            })
    return inferred


def _probe_compatibility() -> dict[str, Any]:
    global _PROBE_CACHE
    now = time.monotonic()
    with _PROBE_LOCK:
        if _PROBE_CACHE and now - _PROBE_CACHE[0] < 30.0:
            return dict(_PROBE_CACHE[1])
        targets = _rocminfo_targets()
        inferred = _infer_amd_target_from_sysfs()
        merged_targets = sorted(set(targets + [item["target"] for item in inferred]))
        versions = _package_versions()
        _PROBE_CACHE = (now, {
            "platform": platform.system(),
            "python": platform.python_version(),
            "rocm_targets": targets,
            "inferred_targets": inferred,
            "gpu_targets": merged_targets,
            "package_versions": versions,
        })
        return dict(_PROBE_CACHE[1])


def _backend_readiness(probe: dict[str, Any]) -> dict[str, Any]:
    targets = set(probe.get("gpu_targets") or [])
    is_linux = str(probe.get("platform", "")).lower() == "linux"
    gfx1010 = "gfx1010" in targets
    packages = probe.get("package_versions") or {}

    if gfx1010 and is_linux:
        qlora_state = "not_validated_for_detected_target"
        qlora_reason = (
            "A documentação atual do bitsandbytes lista wheels Linux ROCm 7.14.0 e 10.0.0 "
            "com alvo gfx1010, e a matriz TheRock marca esse alvo como Release Ready. "
            "Isso torna QLoRA um candidato técnico, mas o ROCm Radeon 7.2.1 de produção "
            "não lista a RX 5000 e este host ainda não passou por testes de operação NF4, "
            "backpropagation, optimizer e loss finita. A compatibilidade da pilha instalada "
            "continua sem homologação."
        )
        unsloth_state = "not_validated_for_detected_target"
        unsloth_reason = (
            "Há evidência de LoRA/QLoRA da RX 5700 XT no Windows com uma pilha ROCm específica. "
            "O próprio rastreador do Unsloth declara Linux bare-metal não testado; WSL2 não é "
            "uma prova substituta. Não presumir suporte no Arch Linux."
        )
    else:
        qlora_state = "not_validated_for_detected_target"
        qlora_reason = "O alvo atual não possui homologação de treinamento neste Model Studio."
        unsloth_state = "not_validated_for_detected_target"
        unsloth_reason = "O backend não foi homologado automaticamente para este alvo."

    return {
        "execution_enabled": False,
        "training_state": "not_enabled",
        "default_strategy": "LoRA adapter separado; QLoRA apenas após compatibilidade numérica e de kernels comprovada",
        "backends": {
            "transformers_peft_trl": {
                "state": "not_integrated",
                "installed_packages": {
                    key: packages.get(key) for key in ("torch", "transformers", "peft", "trl")
                },
                "reason": (
                    "A presença de pacotes não prova compatibilidade do PyTorch, ROCm, Triton, "
                    "kernels e modelo. Ainda não há executor SFT conectado ao gerenciador de jobs."
                ),
            },
            "qlora_bitsandbytes": {
                "state": qlora_state,
                "installed_version": packages.get("bitsandbytes"),
                "reason": qlora_reason,
            },
            "unsloth": {
                "state": unsloth_state,
                "installed_version": packages.get("unsloth"),
                "reason": unsloth_reason,
            },
        },
        "guardrails": [
            "Nenhum pacote será instalado automaticamente.",
            "Nenhum modelo ou runtime será carregado para inspecionar compatibilidade.",
            "Nenhum treinamento pode ser iniciado nesta versão.",
            "A presença de uma biblioteca Python não é tratada como prova de suporte a GPU.",
        ],
    }


def status_payload(agent_module: Any) -> dict[str, Any]:
    probe = _probe_compatibility()
    try:
        hardware = agent_module.collect_hardware_snapshot()
    except Exception:
        hardware = {"scope": "unavailable", "hardware": {}}
    try:
        telemetry = agent_module.collect_resource_telemetry()
    except Exception:
        telemetry = {"scope": "unavailable"}
    return {
        "schema_version": 1,
        "generated_at": _utc_now(),
        "limits": {
            "max_dataset_bytes": MAX_DATASET_BYTES,
            "max_line_bytes": MAX_LINE_BYTES,
            "max_examples": MAX_EXAMPLES,
            "max_datasets": MAX_DATASETS,
            "max_storage_bytes": MAX_STORAGE_BYTES,
        },
        "hardware": hardware,
        "resource_telemetry": telemetry,
        "compatibility_probe": probe,
        "training": _backend_readiness(probe),
        "data_pipeline": {
            "accepted_formats": sorted(SUPPORTED_FORMATS - {"auto"}),
            "canonical_format": "chatml_messages",
            "deduplicates_examples": True,
            "stores_original_paths": False,
            "stores_dataset_content_locally": True,
        },
    }


def _authorize(handler: Any) -> bool:
    allowed, status, error = openai_compat.authorize(handler)
    if not allowed:
        handler._json(status, error or openai_compat.error_payload("Unauthorized"), cors=bool(handler.headers.get("Origin")))
    return allowed


def _handle_status(handler: Any, _params: dict[str, str], agent_module: Any) -> None:
    if not _authorize(handler):
        return
    try:
        handler._json(200, status_payload(agent_module))
    except Exception as exc:
        handler._json(503, {"error": "model_studio_status_failed", "detail": type(exc).__name__})


def _handle_list_datasets(handler: Any, _params: dict[str, str], _agent_module: Any) -> None:
    if not _authorize(handler):
        return
    try:
        datasets = DatasetStore(_state_root()).list()
        handler._json(200, {"datasets": datasets, "count": len(datasets)})
    except ModelStudioError as exc:
        handler._json(exc.status, {"error": exc.code})
    except Exception as exc:
        handler._json(503, {"error": "dataset_registry_unavailable", "detail": type(exc).__name__})


def _handle_delete_dataset(handler: Any, _params: dict[str, str], _agent_module: Any) -> None:
    if not _authorize(handler):
        return
    media_type = handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    if media_type != "application/json":
        handler._json(415, {"error": "application_json_required"})
        return
    try:
        payload = openai_compat.read_json_body(handler, maximum=16 * 1024)
        if set(payload) != {"dataset_id"}:
            raise ModelStudioError("dataset_delete_payload_invalid")
        result = DatasetStore(_state_root()).delete(payload.get("dataset_id"))
        handler._json(200, {"dataset": result})
    except ModelStudioError as exc:
        handler._json(exc.status, {"error": exc.code})
    except ValueError as exc:
        handler._json(400, {"error": str(exc)[:120]})
    except Exception as exc:
        handler._json(503, {"error": "dataset_delete_failed", "detail": type(exc).__name__})


def _handle_create_dataset(handler: Any, _params: dict[str, str], _agent_module: Any) -> None:
    if not _authorize(handler):
        return
    media_type = handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    if media_type != "application/json":
        handler._json(415, {"error": "application_json_required"})
        return
    try:
        payload = openai_compat.read_json_body(handler, maximum=MAX_REQUEST_BYTES)
        allowed_fields = {"name", "format", "content", "source", "license"}
        if set(payload) - allowed_fields:
            raise ModelStudioError("dataset_payload_has_unknown_fields")
        if "content" not in payload:
            raise ModelStudioError("dataset_content_required")
        store = DatasetStore(_state_root())
        result = store.create(
            name=payload.get("name", ""),
            data_format=payload.get("format", "auto"),
            content=payload.get("content", ""),
            source=payload.get("source", ""),
            license_name=payload.get("license", ""),
        )
        revision, sample_count = store.engine_dataset(result["dataset_id"])
        result["engine_dataset_revision"] = revision.to_dict()
        result["engine_canonical_sample_count"] = sample_count
        handler._json(201, {"dataset": result})
    except ModelStudioError as exc:
        handler._json(exc.status, {"error": exc.code})
    except ValueError as exc:
        handler._json(400, {"error": str(exc)[:120]})
    except Exception as exc:
        handler._json(503, {"error": "dataset_import_failed", "detail": type(exc).__name__})


def register_routes(registry: http_router.RouteRegistry, agent_module: Any) -> None:
    registry.register(
        "GET", "/v1/engine/model-studio/status",
        lambda handler, params: _handle_status(handler, params, agent_module),
        summary="Read local Model Studio hardware and training compatibility",
        tags=("Model Studio",), auth="bearer_or_loopback",
    )
    registry.register(
        "GET", "/v1/engine/model-studio/datasets",
        lambda handler, params: _handle_list_datasets(handler, params, agent_module),
        summary="List locally registered datasets without exposing their contents",
        tags=("Model Studio",), auth="bearer_or_loopback",
    )
    registry.register(
        "POST", "/v1/engine/model-studio/datasets/delete",
        lambda handler, params: _handle_delete_dataset(handler, params, agent_module),
        summary="Remove one dataset from the local Model Studio registry",
        tags=("Model Studio",), auth="bearer_or_loopback",
        request_schema={
            "type": "object",
            "properties": {"dataset_id": {"type": "string", "pattern": "^[a-f0-9]{32}$"}},
            "required": ["dataset_id"],
            "additionalProperties": False,
        },
    )
    registry.register(
        "POST", "/v1/engine/model-studio/datasets",
        lambda handler, params: _handle_create_dataset(handler, params, agent_module),
        summary="Validate, normalize and register a local JSONL dataset",
        tags=("Model Studio",), auth="bearer_or_loopback",
        request_schema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "maxLength": 80},
                "format": {"type": "string", "enum": sorted(SUPPORTED_FORMATS)},
                "content": {"type": "string"},
                "source": {"type": "string", "maxLength": 200},
                "license": {"type": "string", "maxLength": 100},
            },
            "required": ["content"],
            "additionalProperties": False,
        },
        response_schema={"type": "object", "properties": {"dataset": {"type": "object"}}},
    )
