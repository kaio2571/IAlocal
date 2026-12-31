# SPDX-License-Identifier: GPL-2.0-only
"""Typed bridge from verified Model Studio JSONL to IA Engine canonical contracts."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator, Mapping
from typing import Any

from engine_contracts import (
    CanonicalProvenance, CanonicalSample, CanonicalSegment,
    ContentModality, ContractError, DatasetRevisionRef, SampleKind,
)


class DatasetBridgeError(ValueError):
    """Stable bridge validation failure."""
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _identity(record: Mapping[str, Any], content: bytes) -> tuple[str, str, int]:
    dataset_id, expected = record.get("dataset_id"), record.get("sha256")
    if not isinstance(dataset_id, str) or not isinstance(expected, str):
        raise DatasetBridgeError("engine_dataset_record_identity_invalid")
    actual = hashlib.sha256(content).hexdigest()
    if actual != expected:
        raise DatasetBridgeError("engine_dataset_content_hash_mismatch")
    count = record.get("example_count")
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise DatasetBridgeError("engine_dataset_example_count_invalid")
    return dataset_id, actual, count


def dataset_revision_ref(record: Mapping[str, Any], content: bytes) -> DatasetRevisionRef:
    dataset_id, digest, _ = _identity(record, content)
    try:
        return DatasetRevisionRef(
            dataset_id=dataset_id, revision="sha256:" + digest, schema_version=1,
            content_sha256=digest, split_sha256={"train": digest}, task_types=("chat_sft",),
        )
    except ContractError as exc:
        raise DatasetBridgeError("engine_dataset_contract_invalid") from exc


def iter_canonical_samples(record: Mapping[str, Any], content: bytes) -> Iterator[CanonicalSample]:
    dataset_id, digest, expected_count = _identity(record, content)
    count = 0
    for line_number, raw_line in enumerate(content.splitlines(), start=1):
        if not raw_line:
            continue
        try:
            item = json.loads(raw_line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError) as exc:
            raise DatasetBridgeError("engine_dataset_canonical_jsonl_invalid") from exc
        messages = item.get("messages") if isinstance(item, dict) else None
        if not isinstance(messages, list):
            raise DatasetBridgeError("engine_dataset_canonical_messages_invalid")
        line_sha = hashlib.sha256(raw_line).hexdigest()
        segments = []
        for index, message in enumerate(messages):
            if not isinstance(message, dict) or set(message) != {"role", "content"}:
                raise DatasetBridgeError("engine_dataset_canonical_message_invalid")
            role, text = message["role"], message["content"]
            if (not isinstance(role, str) or role not in {"system", "user", "assistant"}
                    or not isinstance(text, str) or not text.strip()):
                raise DatasetBridgeError("engine_dataset_canonical_message_invalid")
            seed = f"{dataset_id}:{line_number}:{index}:{line_sha}"
            segment_id = "seg-" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]
            try:
                segments.append(CanonicalSegment(
                    segment_id=segment_id, sequence_index=index, modality=ContentModality.TEXT,
                    content=text, speaker=role,
                ))
            except ContractError as exc:
                raise DatasetBridgeError("engine_dataset_canonical_message_invalid") from exc
        sample_seed = f"{dataset_id}:{line_number}:{line_sha}"
        sample_id = "sample-" + hashlib.sha256(sample_seed.encode("utf-8")).hexdigest()[:40]
        dataset_metadata = {
            "dataset_sha256": digest,
            "source_line": line_number,
        }
        for metadata_key, record_key in (
            ("dataset_name", "name"),
            ("dataset_format", "format"),
            ("dataset_source", "source"),
            ("dataset_license", "license"),
            ("dataset_created_at", "created_at"),
        ):
            metadata_value = record.get(record_key)
            if metadata_value is not None:
                if not isinstance(metadata_value, str):
                    raise DatasetBridgeError("engine_dataset_metadata_invalid")
                dataset_metadata[metadata_key] = metadata_value
        try:
            sample = CanonicalSample(
                sample_id=sample_id, schema_version=1, kind=SampleKind.CONVERSATION,
                segments=tuple(segments),
                provenance=CanonicalProvenance(
                    source_asset_id=dataset_id, source_record_id=f"record-{line_number:08d}",
                    source_sha256=line_sha, importer_provider_id="model_studio",
                    transform_ids=("normalize_jsonl_chatml_v1",),
                ),
                metadata=dataset_metadata,
            )
        except ContractError as exc:
            raise DatasetBridgeError("engine_dataset_canonical_sample_invalid") from exc
        yield sample
        count += 1
    if count != expected_count:
        raise DatasetBridgeError("engine_dataset_sample_count_mismatch")


def validate_dataset_record(record: Mapping[str, Any], content: bytes) -> tuple[DatasetRevisionRef, int]:
    revision = dataset_revision_ref(record, content)
    sample_count = sum(1 for _ in iter_canonical_samples(record, content))
    return revision, sample_count
