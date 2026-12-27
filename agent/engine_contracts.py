# SPDX-License-Identifier: GPL-2.0-only
"""Versioned, framework-free contracts for the IA Engine core.

This module defines records and provider protocols only. Importing it must not
load ML frameworks, inspect hardware, start runtimes, install dependencies, or
execute provider code.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
from datetime import datetime, timezone
import math
import re
import types
from collections.abc import Mapping as ABCMapping, Sequence as ABCSequence
from dataclasses import MISSING, dataclass, field
from enum import Enum
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import Any, Mapping, Protocol, Sequence, Union, get_args, get_origin, get_type_hints, runtime_checkable

ENGINE_CONTRACT_API = "1"
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_SLUG_RE = re.compile(r"^[a-z][a-z0-9_.-]{1,63}$")
_MEDIA_TYPE_RE = re.compile(r"^[a-z0-9][a-z0-9!#$&^_.+-]*/[a-z0-9][a-z0-9!#$&^_.+-]*$", re.I)


class ContractError(ValueError):
    """Stable error raised when an Engine contract is malformed."""


class ContractRecord:
    """Canonical JSON codec shared by serializable Engine contracts."""
    def to_dict(self) -> dict[str, Any]:
        if not dataclasses.is_dataclass(self):
            raise ContractError("engine_codec_requires_dataclass")
        return {item.name: _encode_contract_value(getattr(self, item.name)) for item in dataclasses.fields(self)}

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]):
        if not isinstance(payload, Mapping) or not dataclasses.is_dataclass(cls):
            raise ContractError("engine_codec_expected_dataclass_object")
        known = {item.name: item for item in dataclasses.fields(cls)}
        unknown = set(payload) - set(known)
        if unknown:
            raise ContractError("engine_codec_unknown_fields:" + ",".join(sorted(str(x) for x in unknown)))
        hints = get_type_hints(cls)
        values: dict[str, Any] = {}
        for name, item in known.items():
            if name not in payload:
                if item.default is MISSING and item.default_factory is MISSING:
                    raise ContractError("engine_codec_missing_field:" + name)
                continue
            values[name] = _decode_contract_value(hints.get(name, Any), payload[name], name)
        try:
            return cls(**values)
        except ContractError:
            raise
        except (TypeError, ValueError) as exc:
            raise ContractError("engine_codec_invalid_record:" + cls.__name__) from exc



class _ContractEnum(str, Enum):
    @classmethod
    def parse(cls, value: Any, field_name: str):
        try:
            return cls(value)
        except (TypeError, ValueError) as exc:
            raise ContractError("engine_invalid_" + field_name) from exc


class AssetKind(_ContractEnum):
    BASE_MODEL = "base_model"
    DATASET_SOURCE = "dataset_source"
    DATASET_REVISION = "dataset_revision"
    ADAPTER = "adapter"
    CHECKPOINT = "checkpoint"
    COMPOSED_ADAPTER = "composed_adapter"
    MERGED_MODEL = "merged_model"
    TRAINING_RECIPE = "training_recipe"
    EVALUATION_REPORT = "evaluation_report"
    BENCHMARK = "benchmark"
    MODEL_WEIGHTS = "model_weights"
    TRAINING_CHECKPOINT = "training_checkpoint"
    QUANTIZED_MODEL = "quantized_model"
    MODEL_BUNDLE = "model_bundle"
    ARCHITECTURE_DEFINITION = "architecture_definition"
    EXECUTABLE_COMPONENT = "executable_component"
    EXECUTABLE_SYSTEM = "executable_system"


class SampleKind(_ContractEnum):
    CONVERSATION = "conversation"
    INSTRUCTION = "instruction"
    COMPLETION = "completion"
    PREFERENCE_PAIR = "preference_pair"
    CODE = "code"
    DOCUMENT = "document"
    CLASSIFICATION = "classification"
    MULTIMODAL = "multimodal"


class ContentModality(_ContractEnum):
    TEXT = "text"
    CODE = "code"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"
    STRUCTURED = "structured"
    TOOL_CALL = "tool_call"


class AdapterMethod(_ContractEnum):
    LORA = "lora"
    QLORA = "qlora"
    DORA = "dora"
    IA3 = "ia3"
    LOHA = "loha"
    ADALORA = "adalora"
    VERA = "vera"
    OTHER = "other"


class ProviderKind(_ContractEnum):
    DATA_TRANSFORM = "data_transform"
    TRAINING = "training"
    COMPOSITION = "composition"
    INFERENCE = "inference"
    EVALUATION = "evaluation"
    EXPORT = "export"


class ProviderReadiness(_ContractEnum):
    DISABLED = "disabled"
    UNAVAILABLE = "unavailable"
    CANDIDATE = "candidate"
    VALIDATED = "validated"


class ProviderTrust(_ContractEnum):
    BUILTIN = "builtin"
    TRUSTED_LOCAL = "trusted_local"
    UNTRUSTED = "untrusted"


class CompatibilityStatus(_ContractEnum):
    COMPATIBLE = "compatible"
    CONVERSION_REQUIRED = "conversion_required"
    INCOMPATIBLE = "incompatible"
    UNKNOWN = "unknown"


class CompatibilityAxis(_ContractEnum):
    STRUCTURAL = "structural"
    RUNTIME = "runtime"
    COMPOSITION = "composition"


class JobState(_ContractEnum):
    DRAFT = "draft"
    QUEUED = "queued"
    PREFLIGHT = "preflight"
    RUNNING = "running"
    CHECKPOINTING = "checkpointing"
    CANCELLING = "cancelling"
    CANCELLED = "cancelled"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REJECTED = "rejected"


class EvaluationDecision(_ContractEnum):
    PENDING = "pending"
    PROMOTE = "promote"
    REJECT = "reject"
    HUMAN_REVIEW = "human_review"
    INCONCLUSIVE = "inconclusive"


class EntityCategory(_ContractEnum):
    """Domain category; unlike AssetKind, this does not imply one lifecycle."""
    EXECUTABLE_COMPONENT = "executable_component"
    COMPUTATIONAL_ASSET = "computational_asset"
    EXECUTABLE_SYSTEM = "executable_system"
    ARCHITECTURE_DEFINITION = "architecture_definition"


class ValidationState(_ContractEnum):
    DRAFT = "draft"
    VALIDATING = "validating"
    VALIDATED = "validated"
    REJECTED = "rejected"


class InstallationState(_ContractEnum):
    ABSENT = "absent"
    INSTALLING = "installing"
    INSTALLED = "installed"
    UNINSTALLING = "uninstalling"
    FAILED = "failed"


class AvailabilityState(_ContractEnum):
    ENABLED = "enabled"
    DISABLED = "disabled"
    QUARANTINED = "quarantined"


class ExecutionLifecycleState(_ContractEnum):
    STOPPED = "stopped"
    STARTING = "starting"
    READY = "ready"
    RUNNING = "running"
    STOPPING = "stopping"


class HealthState(_ContractEnum):
    UNKNOWN = "unknown"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


class ResourceConfidence(_ContractEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ReservationState(_ContractEnum):
    HELD = "held"
    ACTIVE = "active"
    RELEASED = "released"
    EXPIRED = "expired"
    REVOKED = "revoked"


class CheckpointKind(_ContractEnum):
    WEIGHTS_ONLY = "weights_only"
    RESUME_TRAINING = "resume_training"


def _identifier(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise ContractError("engine_invalid_" + field_name)
    return value


def _slug(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not _SLUG_RE.fullmatch(value):
        raise ContractError("engine_invalid_" + field_name)
    return value


def _sha256(value: Any, field_name: str, *, optional: bool = False) -> str | None:
    if optional and value is None:
        return None
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise ContractError("engine_invalid_" + field_name)
    return value


def _positive_integer(value: Any, field_name: str, *, optional: bool = False) -> int | None:
    if optional and value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ContractError("engine_invalid_" + field_name)
    return value


def _non_negative_integer(value: Any, field_name: str, *, optional: bool = False) -> int | None:
    if optional and value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ContractError("engine_invalid_" + field_name)
    return value


def _finite_number(value: Any, field_name: str, *, minimum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ContractError("engine_invalid_" + field_name)
    number = float(value)
    if minimum is not None and number < minimum:
        raise ContractError("engine_invalid_" + field_name)
    return number


def _string_tuple(values: Sequence[Any], field_name: str, *, minimum: int = 0) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise ContractError("engine_invalid_" + field_name)
    result = tuple(values)
    if len(result) < minimum or any(not isinstance(item, str) or not item.strip() for item in result):
        raise ContractError("engine_invalid_" + field_name)
    if len(result) != len(set(result)):
        raise ContractError("engine_duplicate_" + field_name)
    return result


@dataclass(frozen=True)
class ArtifactRef(ContractRecord):
    """Immutable reference to bytes in the Engine content-addressed object store."""

    asset_id: str
    revision: str
    sha256: str
    size_bytes: int
    media_type: str
    object_key: str

    def __post_init__(self) -> None:
        _identifier(self.asset_id, "asset_id")
        _identifier(self.revision, "asset_revision")
        digest = _sha256(self.sha256, "artifact_sha256")
        _positive_integer(self.size_bytes, "artifact_size_bytes")
        if not isinstance(self.media_type, str) or not _MEDIA_TYPE_RE.fullmatch(self.media_type):
            raise ContractError("engine_invalid_artifact_media_type")
        expected = "sha256/" + digest[:2] + "/" + digest
        if self.object_key != expected or ".." in PurePosixPath(self.object_key).parts:
            raise ContractError("engine_invalid_artifact_object_key")


@dataclass(frozen=True)
class ModelIdentity(ContractRecord):
    """Fingerprint of a base model, not merely its display name or mutable tag."""

    model_id: str
    revision: str
    architecture: str
    config_sha256: str | None = None
    tokenizer_sha256: str | None = None
    weights_sha256: str | None = None

    def __post_init__(self) -> None:
        _identifier(self.model_id, "base_model_id")
        _identifier(self.revision, "base_model_revision")
        _identifier(self.architecture, "base_model_architecture")
        _sha256(self.config_sha256, "config_sha256", optional=True)
        _sha256(self.tokenizer_sha256, "tokenizer_sha256", optional=True)
        _sha256(self.weights_sha256, "weights_sha256", optional=True)


def _iso_timestamp(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractError("engine_invalid_" + field_name)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError("engine_invalid_" + field_name) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ContractError("engine_timezone_required_" + field_name)
    return value


def _plain_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _plain_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_plain_json(item) for item in value]
    return value


def _freeze_json(value: Any, *, depth: int = 0, counter: list[int] | None = None) -> Any:
    """Defensively freeze bounded JSON metadata; never retain caller-owned containers."""
    if counter is None:
        counter = [0]
    counter[0] += 1
    if depth > 16 or counter[0] > 2048:
        raise ContractError("engine_json_metadata_too_complex")
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ContractError("engine_json_metadata_non_finite_number")
        return value
    if isinstance(value, Mapping):
        frozen: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str) or not key or len(key) > 256:
                raise ContractError("engine_json_metadata_invalid_key")
            frozen[key] = _freeze_json(item, depth=depth + 1, counter=counter)
        return MappingProxyType(frozen)
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return tuple(_freeze_json(item, depth=depth + 1, counter=counter) for item in value)
    raise ContractError("engine_json_metadata_invalid_value")


def _encode_contract_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if dataclasses.is_dataclass(value):
        return {item.name: _encode_contract_value(getattr(value, item.name)) for item in dataclasses.fields(value)}
    if isinstance(value, Mapping):
        return {str(key): _encode_contract_value(item) for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))}
    if isinstance(value, (tuple, list)):
        return [_encode_contract_value(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        raise ContractError("engine_codec_non_finite_number")
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise ContractError("engine_codec_unsupported_value:" + type(value).__name__)


def _decode_contract_value(annotation: Any, value: Any, field_name: str) -> Any:
    if annotation is Any:
        return value
    origin, args = get_origin(annotation), get_args(annotation)
    if origin in (Union, types.UnionType):
        if value is None and type(None) in args:
            return None
        errors = []
        for option in args:
            if option is type(None):
                continue
            try:
                return _decode_contract_value(option, value, field_name)
            except (ContractError, TypeError, ValueError) as exc:
                errors.append(exc)
        raise ContractError("engine_codec_invalid_field:" + field_name) from (errors[-1] if errors else None)
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        try:
            return annotation(value)
        except (TypeError, ValueError) as exc:
            raise ContractError("engine_codec_invalid_enum:" + field_name) from exc
    if isinstance(annotation, type) and dataclasses.is_dataclass(annotation):
        return annotation.from_dict(value)
    if origin in (tuple, list, ABCSequence):
        if not isinstance(value, (list, tuple)):
            raise ContractError("engine_codec_expected_array:" + field_name)
        if origin is tuple and len(args) == 2 and args[1] is Ellipsis:
            return tuple(_decode_contract_value(args[0], item, field_name) for item in value)
        if origin is tuple and args and len(args) != len(value):
            raise ContractError("engine_codec_array_length:" + field_name)
        if origin is tuple and args:
            return tuple(_decode_contract_value(kind, item, field_name) for kind, item in zip(args, value))
        decoded = [_decode_contract_value(args[0] if args else Any, item, field_name) for item in value]
        return tuple(decoded) if origin is tuple else decoded
    if origin in (dict, ABCMapping):
        if not isinstance(value, Mapping):
            raise ContractError("engine_codec_expected_object:" + field_name)
        key_type, value_type = args if len(args) == 2 else (Any, Any)
        return {
            _decode_contract_value(key_type, key, field_name): _decode_contract_value(value_type, item, field_name)
            for key, item in value.items()
        }
    if annotation is str and not isinstance(value, str):
        raise ContractError("engine_codec_expected_string:" + field_name)
    if annotation is bool and not isinstance(value, bool):
        raise ContractError("engine_codec_expected_boolean:" + field_name)
    if annotation is int and (not isinstance(value, int) or isinstance(value, bool)):
        raise ContractError("engine_codec_expected_integer:" + field_name)
    if annotation is float and (not isinstance(value, (int, float)) or isinstance(value, bool)):
        raise ContractError("engine_codec_expected_number:" + field_name)
    return value


@dataclass(frozen=True)
class CanonicalProvenance(ContractRecord):
    """Source and transformation lineage for one canonical sample."""

    source_asset_id: str
    source_record_id: str
    source_sha256: str
    importer_provider_id: str
    transform_ids: tuple[str, ...] = ()
    generated_by_model: ModelIdentity | None = None
    generation_prompt_sha256: str | None = None

    def __post_init__(self) -> None:
        _identifier(self.source_asset_id, "sample_source_asset_id")
        _identifier(self.source_record_id, "sample_source_record_id")
        _sha256(self.source_sha256, "sample_source_sha256")
        _slug(self.importer_provider_id, "sample_importer_provider_id")
        object.__setattr__(self, "transform_ids", _string_tuple(self.transform_ids, "sample_transform_ids"))
        _sha256(self.generation_prompt_sha256, "generation_prompt_sha256", optional=True)
        if self.generated_by_model is not None:
            if not isinstance(self.generated_by_model, ModelIdentity):
                raise ContractError("engine_invalid_generated_by_model")
            if self.generation_prompt_sha256 is None:
                raise ContractError("engine_synthetic_sample_requires_prompt_fingerprint")
        elif self.generation_prompt_sha256 is not None:
            raise ContractError("engine_prompt_fingerprint_requires_generator")


@dataclass(frozen=True)
class CanonicalSegment(ContractRecord):
    """One ordered text, code, structured or media segment in a sample."""

    segment_id: str
    sequence_index: int
    modality: ContentModality | str
    content: str | None = None
    artifact: ArtifactRef | None = None
    structured_data: Mapping[str, Any] | None = None
    speaker: str | None = None
    label: str | None = None

    def __post_init__(self) -> None:
        _identifier(self.segment_id, "canonical_segment_id")
        _non_negative_integer(self.sequence_index, "canonical_segment_sequence")
        modality = ContentModality.parse(self.modality, "canonical_segment_modality")
        object.__setattr__(self, "modality", modality)
        if self.speaker is not None and self.speaker not in {"system", "user", "assistant", "tool", "document", "unknown"}:
            raise ContractError("engine_invalid_canonical_segment_speaker")
        if self.label is not None and self.label not in {"chosen", "rejected", "context", "reference"}:
            raise ContractError("engine_invalid_canonical_segment_label")
        payload_count = sum(value is not None for value in (self.content, self.artifact, self.structured_data))
        if payload_count != 1:
            raise ContractError("engine_canonical_segment_requires_one_payload")
        if modality in {ContentModality.TEXT, ContentModality.CODE}:
            if not isinstance(self.content, str) or not self.content.strip():
                raise ContractError("engine_text_segment_requires_content")
            try:
                self.content.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise ContractError("engine_canonical_segment_invalid_unicode") from exc
        elif modality in {ContentModality.IMAGE, ContentModality.AUDIO, ContentModality.VIDEO}:
            if not isinstance(self.artifact, ArtifactRef):
                raise ContractError("engine_media_segment_requires_artifact")
        elif modality in {ContentModality.STRUCTURED, ContentModality.TOOL_CALL}:
            if not isinstance(self.structured_data, Mapping):
                raise ContractError("engine_structured_segment_requires_object")
            object.__setattr__(self, "structured_data", _freeze_json(self.structured_data))


@dataclass(frozen=True)
class CanonicalSample(ContractRecord):
    """Universal sample envelope; source formats are projections, not storage formats."""

    sample_id: str
    schema_version: int
    kind: SampleKind | str
    segments: tuple[CanonicalSegment, ...]
    provenance: CanonicalProvenance
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _identifier(self.sample_id, "canonical_sample_id")
        _positive_integer(self.schema_version, "canonical_sample_schema_version")
        kind = SampleKind.parse(self.kind, "canonical_sample_kind")
        object.__setattr__(self, "kind", kind)
        segments = tuple(self.segments)
        if not segments or any(not isinstance(item, CanonicalSegment) for item in segments):
            raise ContractError("engine_canonical_sample_requires_segments")
        if len({item.segment_id for item in segments}) != len(segments):
            raise ContractError("engine_canonical_sample_duplicate_segment_id")
        indexes = [item.sequence_index for item in segments]
        if sorted(indexes) != list(range(len(segments))):
            raise ContractError("engine_canonical_sample_sequence_must_be_contiguous")
        if kind == SampleKind.CONVERSATION:
            speakers = {item.speaker for item in segments}
            if not {"user", "assistant"}.issubset(speakers):
                raise ContractError("engine_conversation_requires_user_and_assistant")
        if kind == SampleKind.PREFERENCE_PAIR:
            labels = {item.label for item in segments}
            if not {"chosen", "rejected"}.issubset(labels):
                raise ContractError("engine_preference_pair_requires_chosen_and_rejected")
        if kind == SampleKind.CODE and not any(item.modality == ContentModality.CODE for item in segments):
            raise ContractError("engine_code_sample_requires_code_segment")
        if not isinstance(self.provenance, CanonicalProvenance):
            raise ContractError("engine_canonical_sample_provenance_required")
        if not isinstance(self.metadata, Mapping):
            raise ContractError("engine_canonical_sample_metadata_must_be_object")
        object.__setattr__(self, "segments", segments)
        object.__setattr__(self, "metadata", _freeze_json(self.metadata))


@dataclass(frozen=True)
class AssetDescriptor(ContractRecord):
    """Stable logical identity for an asset in the local registry."""

    asset_id: str
    kind: AssetKind | str
    project_id: str
    display_name: str
    created_at: str
    tags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _identifier(self.asset_id, "asset_id")
        _identifier(self.project_id, "asset_project_id")
        object.__setattr__(self, "kind", AssetKind.parse(self.kind, "asset_kind"))
        if not isinstance(self.display_name, str) or not self.display_name.strip() or len(self.display_name) > 200:
            raise ContractError("engine_invalid_asset_display_name")
        _iso_timestamp(self.created_at, "asset_created_at")
        object.__setattr__(self, "tags", _string_tuple(self.tags, "asset_tags"))


@dataclass(frozen=True)
class AssetRevisionRef(ContractRecord):
    """Immutable reference to an exact asset revision."""

    asset_id: str
    revision: str
    manifest_sha256: str

    def __post_init__(self) -> None:
        _identifier(self.asset_id, "asset_revision_asset_id")
        _identifier(self.revision, "asset_revision")
        _sha256(self.manifest_sha256, "asset_revision_manifest_sha256")


@dataclass(frozen=True)
class AssetRevisionRecord(ContractRecord):
    """Immutable registry revision and its direct parent revisions."""

    ref: AssetRevisionRef
    artifacts: tuple[ArtifactRef, ...]
    created_at: str
    parent_revisions: tuple[AssetRevisionRef, ...] = ()
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.ref, AssetRevisionRef):
            raise ContractError("engine_asset_revision_ref_required")
        artifacts = tuple(self.artifacts)
        if not artifacts or any(not isinstance(item, ArtifactRef) for item in artifacts):
            raise ContractError("engine_asset_revision_requires_artifacts")
        object.__setattr__(self, "artifacts", artifacts)
        parents = tuple(self.parent_revisions)
        if any(not isinstance(item, AssetRevisionRef) for item in parents):
            raise ContractError("engine_invalid_parent_asset_revisions")
        if len({(item.asset_id, item.revision) for item in parents}) != len(parents):
            raise ContractError("engine_duplicate_parent_asset_revision")
        if any(item.asset_id == self.ref.asset_id and item.revision == self.ref.revision for item in parents):
            raise ContractError("engine_asset_revision_self_parent")
        object.__setattr__(self, "parent_revisions", parents)
        _iso_timestamp(self.created_at, "asset_revision_created_at")
        if not isinstance(self.metadata, Mapping):
            raise ContractError("engine_asset_revision_metadata_must_be_object")
        object.__setattr__(self, "metadata", _freeze_json(self.metadata))


@dataclass(frozen=True)
class DatasetRevisionRef(ContractRecord):
    """Immutable dataset revision with independent hashes for each split."""

    dataset_id: str
    revision: str
    schema_version: int
    content_sha256: str
    split_sha256: Mapping[str, str] = field(default_factory=dict)
    task_types: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _identifier(self.dataset_id, "dataset_id")
        _identifier(self.revision, "dataset_revision")
        _positive_integer(self.schema_version, "dataset_schema_version")
        _sha256(self.content_sha256, "dataset_content_sha256")
        if not isinstance(self.split_sha256, Mapping):
            raise ContractError("engine_invalid_dataset_split_hashes")
        allowed_splits = {"train", "validation", "test"}
        if not self.split_sha256 or set(self.split_sha256) - allowed_splits:
            raise ContractError("engine_invalid_dataset_split_names")
        for name, digest in self.split_sha256.items():
            _sha256(digest, "dataset_" + str(name) + "_sha256")
        if "train" not in self.split_sha256:
            raise ContractError("engine_dataset_train_split_required")
        object.__setattr__(self, "split_sha256", MappingProxyType(dict(self.split_sha256)))
        object.__setattr__(self, "task_types", _string_tuple(self.task_types, "dataset_task_types"))


@dataclass(frozen=True)
class TrainingRecipe(ContractRecord):
    """Backend-neutral training intent; providers translate it into native config."""

    method: AdapterMethod | str
    sequence_length: int
    micro_batch_size: int
    gradient_accumulation_steps: int
    epochs: float
    learning_rate: float
    precision: str
    target_modules: tuple[str, ...]
    rank: int | None = None
    alpha: float | None = None
    quantization: str | None = None
    weight_decay: float = 0.0
    warmup_ratio: float = 0.0
    assistant_only_loss: bool = True
    packing: bool = False

    def __post_init__(self) -> None:
        method = AdapterMethod.parse(self.method, "training_method")
        object.__setattr__(self, "method", method)
        _positive_integer(self.sequence_length, "sequence_length")
        _positive_integer(self.micro_batch_size, "micro_batch_size")
        _positive_integer(self.gradient_accumulation_steps, "gradient_accumulation_steps")
        _finite_number(self.epochs, "epochs", minimum=0.000001)
        _finite_number(self.learning_rate, "learning_rate", minimum=0.000000000001)
        _finite_number(self.weight_decay, "weight_decay", minimum=0.0)
        warmup = _finite_number(self.warmup_ratio, "warmup_ratio", minimum=0.0)
        if warmup > 1:
            raise ContractError("engine_invalid_warmup_ratio")
        if self.precision not in {"auto", "fp32", "fp16", "bf16", "fp8"}:
            raise ContractError("engine_invalid_precision")
        if self.quantization is not None and self.quantization not in {"none", "nf4", "fp4", "int8", "int4"}:
            raise ContractError("engine_invalid_quantization")
        target_modules = _string_tuple(self.target_modules, "target_modules", minimum=1)
        object.__setattr__(self, "target_modules", target_modules)
        if method in {AdapterMethod.LORA, AdapterMethod.QLORA, AdapterMethod.DORA, AdapterMethod.ADALORA}:
            _positive_integer(self.rank, "adapter_rank")
            _finite_number(self.alpha, "adapter_alpha", minimum=0.000001)
        elif self.rank is not None:
            _positive_integer(self.rank, "adapter_rank")
        if method == AdapterMethod.QLORA and self.quantization not in {"nf4", "fp4"}:
            raise ContractError("engine_qlora_requires_4bit_quantization")
        if not isinstance(self.assistant_only_loss, bool) or not isinstance(self.packing, bool):
            raise ContractError("engine_invalid_training_boolean_options")


@dataclass(frozen=True)
class HardwareBudget(ContractRecord):
    """Admission ceilings. A budget is not proof that a backend can reserve VRAM."""

    max_ram_bytes: int
    max_vram_bytes: int
    max_cpu_threads: int
    device_targets: tuple[str, ...] = ()
    max_temperature_celsius: float | None = None
    inference_policy: str = "share_if_safe"

    def __post_init__(self) -> None:
        _positive_integer(self.max_ram_bytes, "max_ram_bytes")
        _non_negative_integer(self.max_vram_bytes, "max_vram_bytes")
        _positive_integer(self.max_cpu_threads, "max_cpu_threads")
        object.__setattr__(self, "device_targets", _string_tuple(self.device_targets, "device_targets"))
        if self.max_temperature_celsius is not None:
            temperature = _finite_number(self.max_temperature_celsius, "max_temperature_celsius", minimum=1)
            if temperature > 150:
                raise ContractError("engine_invalid_max_temperature_celsius")
        if self.inference_policy not in {"pause_inference", "share_if_safe", "never_disrupt"}:
            raise ContractError("engine_invalid_inference_policy")



@dataclass(frozen=True)
class LifecycleSnapshot(ContractRecord):
    """Independent lifecycle dimensions; no single status string conflates them."""

    validation: ValidationState | str = ValidationState.DRAFT
    installation: InstallationState | str = InstallationState.ABSENT
    availability: AvailabilityState | str = AvailabilityState.DISABLED
    execution: ExecutionLifecycleState | str = ExecutionLifecycleState.STOPPED
    health: HealthState | str = HealthState.UNKNOWN
    updated_at: str = ""
    generation: int = 0

    def __post_init__(self) -> None:
        for field_name, enum_type in (
            ("validation", ValidationState),
            ("installation", InstallationState),
            ("availability", AvailabilityState),
            ("execution", ExecutionLifecycleState),
            ("health", HealthState),
        ):
            object.__setattr__(self, field_name, enum_type.parse(getattr(self, field_name), field_name))
        _iso_timestamp(self.updated_at, "lifecycle_updated_at")
        _non_negative_integer(self.generation, "lifecycle_generation")


_LIFECYCLE_TRANSITIONS = {
    "validation": {
        ValidationState.DRAFT: {ValidationState.VALIDATING},
        ValidationState.VALIDATING: {ValidationState.DRAFT, ValidationState.VALIDATED, ValidationState.REJECTED},
        ValidationState.VALIDATED: {ValidationState.VALIDATING, ValidationState.REJECTED},
        ValidationState.REJECTED: {ValidationState.DRAFT},
    },
    "installation": {
        InstallationState.ABSENT: {InstallationState.INSTALLING},
        InstallationState.INSTALLING: {InstallationState.INSTALLED, InstallationState.FAILED, InstallationState.ABSENT},
        InstallationState.INSTALLED: {InstallationState.UNINSTALLING, InstallationState.FAILED},
        InstallationState.UNINSTALLING: {InstallationState.ABSENT, InstallationState.INSTALLED, InstallationState.FAILED},
        InstallationState.FAILED: {InstallationState.INSTALLING, InstallationState.ABSENT},
    },
    "availability": {
        AvailabilityState.ENABLED: {AvailabilityState.DISABLED, AvailabilityState.QUARANTINED},
        AvailabilityState.DISABLED: {AvailabilityState.ENABLED, AvailabilityState.QUARANTINED},
        AvailabilityState.QUARANTINED: {AvailabilityState.DISABLED},
    },
    "execution": {
        ExecutionLifecycleState.STOPPED: {ExecutionLifecycleState.STARTING},
        ExecutionLifecycleState.STARTING: {ExecutionLifecycleState.READY, ExecutionLifecycleState.STOPPING, ExecutionLifecycleState.STOPPED},
        ExecutionLifecycleState.READY: {ExecutionLifecycleState.RUNNING, ExecutionLifecycleState.STOPPING},
        ExecutionLifecycleState.RUNNING: {ExecutionLifecycleState.READY, ExecutionLifecycleState.STOPPING},
        ExecutionLifecycleState.STOPPING: {ExecutionLifecycleState.STOPPED},
    },
}


def validate_lifecycle_transition(dimension: str, current: Any, target: Any) -> tuple[Enum, Enum]:
    """Validate one lifecycle dimension without coupling unrelated dimensions."""
    enum_by_dimension = {
        "validation": ValidationState,
        "installation": InstallationState,
        "availability": AvailabilityState,
        "execution": ExecutionLifecycleState,
        "health": HealthState,
    }
    enum_type = enum_by_dimension.get(dimension)
    if enum_type is None:
        raise ContractError("engine_invalid_lifecycle_dimension")
    current_state = enum_type.parse(current, "current_" + dimension)
    target_state = enum_type.parse(target, "target_" + dimension)
    if dimension == "health":
        return current_state, target_state
    if target_state not in _LIFECYCLE_TRANSITIONS[dimension][current_state]:
        raise ContractError("engine_invalid_lifecycle_transition:" + dimension)
    return current_state, target_state



_RESERVATION_TRANSITIONS = {
    ReservationState.HELD: {ReservationState.ACTIVE, ReservationState.RELEASED, ReservationState.EXPIRED, ReservationState.REVOKED},
    ReservationState.ACTIVE: {ReservationState.RELEASED, ReservationState.EXPIRED, ReservationState.REVOKED},
    ReservationState.RELEASED: set(),
    ReservationState.EXPIRED: set(),
    ReservationState.REVOKED: set(),
}


def validate_reservation_transition(current: ReservationState | str, target: ReservationState | str) -> tuple[ReservationState, ReservationState]:
    current_state = ReservationState.parse(current, "current_reservation_state")
    target_state = ReservationState.parse(target, "target_reservation_state")
    if target_state not in _RESERVATION_TRANSITIONS[current_state]:
        raise ContractError("engine_invalid_reservation_transition")
    return current_state, target_state


@dataclass(frozen=True)
class SecurityPolicy(ContractRecord):
    """Deny-by-default capabilities and limits; paths are logical scopes, not host paths."""

    policy_id: str
    revision: str
    filesystem_read_scopes: tuple[str, ...] = ()
    filesystem_write_scopes: tuple[str, ...] = ()
    network_endpoints: tuple[str, ...] = ()
    device_scopes: tuple[str, ...] = ()
    secret_scopes: tuple[str, ...] = ()
    side_effects: tuple[str, ...] = ()
    max_ram_bytes: int = 1
    max_vram_bytes: int = 0
    max_cpu_threads: int = 1
    max_disk_bytes: int = 0
    max_processes: int = 1
    timeout_seconds: int = 60
    allow_subprocess: bool = False
    cancellation_policy: str = "cooperative"
    signature_sha256: str | None = None
    provenance_sha256: str | None = None

    def __post_init__(self) -> None:
        _identifier(self.policy_id, "security_policy_id")
        _identifier(self.revision, "security_policy_revision")
        for name in ("filesystem_read_scopes", "filesystem_write_scopes", "network_endpoints", "device_scopes", "secret_scopes", "side_effects"):
            values = _string_tuple(getattr(self, name), "security_" + name)
            if any("*" in value or value.startswith("/") or ".." in PurePosixPath(value).parts for value in values):
                raise ContractError("engine_security_scope_must_be_narrow:" + name)
            object.__setattr__(self, name, values)
        _positive_integer(self.max_ram_bytes, "security_max_ram_bytes")
        _non_negative_integer(self.max_vram_bytes, "security_max_vram_bytes")
        _positive_integer(self.max_cpu_threads, "security_max_cpu_threads")
        _non_negative_integer(self.max_disk_bytes, "security_max_disk_bytes")
        _positive_integer(self.max_processes, "security_max_processes")
        _positive_integer(self.timeout_seconds, "security_timeout_seconds")
        if not isinstance(self.allow_subprocess, bool):
            raise ContractError("engine_invalid_security_allow_subprocess")
        if self.cancellation_policy not in {"cooperative", "terminate_process_group", "non_cancellable"}:
            raise ContractError("engine_invalid_security_cancellation_policy")
        _sha256(self.signature_sha256, "security_signature_sha256", optional=True)
        _sha256(self.provenance_sha256, "security_provenance_sha256", optional=True)


@dataclass(frozen=True)
class CapabilityDescriptor(ContractRecord):
    """A versioned capability with schemas, constraints and validation evidence."""

    capability_id: str
    version: str
    input_schema_sha256: str | None = None
    output_schema_sha256: str | None = None
    readiness: ProviderReadiness | str = ProviderReadiness.CANDIDATE
    runtime_targets: tuple[str, ...] = ()
    hardware_targets: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    constraints: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _slug(self.capability_id, "capability_id")
        if not isinstance(self.version, str) or not self.version.strip():
            raise ContractError("engine_capability_version_required")
        object.__setattr__(self, "readiness", ProviderReadiness.parse(self.readiness, "capability_readiness"))
        _sha256(self.input_schema_sha256, "capability_input_schema_sha256", optional=True)
        _sha256(self.output_schema_sha256, "capability_output_schema_sha256", optional=True)
        for name in ("runtime_targets", "hardware_targets", "evidence_ids"):
            object.__setattr__(self, name, _string_tuple(getattr(self, name), "capability_" + name))
        if self.readiness == ProviderReadiness.VALIDATED and not self.evidence_ids:
            raise ContractError("engine_validated_capability_requires_evidence")
        if not isinstance(self.constraints, Mapping):
            raise ContractError("engine_capability_constraints_must_be_object")
        object.__setattr__(self, "constraints", _freeze_json(self.constraints))


@dataclass(frozen=True)
class ComponentManifest(ContractRecord):
    """Manifest for executable components only; assets and systems use other manifests."""

    component_id: str
    revision: str
    version: str
    component_type: str
    api_version: str
    capabilities: tuple[str, ...]
    security_policy_id: str
    trust: ProviderTrust | str
    dependencies: tuple[str, ...] = ()
    entrypoint: str | None = None
    signature_sha256: str | None = None
    provenance_sha256: str | None = None

    def __post_init__(self) -> None:
        _identifier(self.component_id, "component_id")
        _identifier(self.revision, "component_revision")
        _slug(self.component_type, "component_type")
        _identifier(self.security_policy_id, "component_security_policy_id")
        if not isinstance(self.version, str) or not self.version.strip():
            raise ContractError("engine_component_version_required")
        if self.api_version != ENGINE_CONTRACT_API:
            raise ContractError("engine_component_api_version_unsupported")
        object.__setattr__(self, "trust", ProviderTrust.parse(self.trust, "component_trust"))
        object.__setattr__(self, "capabilities", tuple(_slug(item, "component_capability") for item in self.capabilities))
        object.__setattr__(self, "dependencies", tuple(_identifier(item, "component_dependency") for item in self.dependencies))
        if len(set(self.capabilities)) != len(self.capabilities) or len(set(self.dependencies)) != len(self.dependencies):
            raise ContractError("engine_component_duplicate_reference")
        if self.entrypoint is not None and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*:[A-Za-z_][A-Za-z0-9_]*", self.entrypoint):
            raise ContractError("engine_component_entrypoint_invalid")
        _sha256(self.signature_sha256, "component_signature_sha256", optional=True)
        _sha256(self.provenance_sha256, "component_provenance_sha256", optional=True)


@dataclass(frozen=True)
class ResourceProfile(ContractRecord):
    """Estimated or measured resource demand/capacity, not a physical reservation."""

    profile_id: str
    ram_bytes: int
    pinned_ram_bytes: int
    cpu_threads: int
    disk_bytes: int
    device_memory_bytes: Mapping[str, int] = field(default_factory=dict)
    confidence: ResourceConfidence | str = ResourceConfidence.LOW
    estimator_id: str = "unknown"
    estimator_version: str = "unknown"
    evidence_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _identifier(self.profile_id, "resource_profile_id")
        _positive_integer(self.ram_bytes, "resource_ram_bytes")
        _non_negative_integer(self.pinned_ram_bytes, "resource_pinned_ram_bytes")
        if self.pinned_ram_bytes > self.ram_bytes:
            raise ContractError("engine_resource_pinned_ram_exceeds_ram")
        _positive_integer(self.cpu_threads, "resource_cpu_threads")
        _non_negative_integer(self.disk_bytes, "resource_disk_bytes")
        object.__setattr__(self, "confidence", ResourceConfidence.parse(self.confidence, "resource_confidence"))
        _slug(self.estimator_id, "resource_estimator_id")
        if not isinstance(self.estimator_version, str) or not self.estimator_version.strip():
            raise ContractError("engine_resource_estimator_version_required")
        if not isinstance(self.device_memory_bytes, Mapping):
            raise ContractError("engine_resource_device_memory_must_be_object")
        devices: dict[str, int] = {}
        for device_id, amount in self.device_memory_bytes.items():
            _identifier(device_id, "resource_device_id")
            devices[device_id] = _non_negative_integer(amount, "resource_device_memory")  # type: ignore[assignment]
        object.__setattr__(self, "device_memory_bytes", MappingProxyType(devices))
        object.__setattr__(self, "evidence_ids", _string_tuple(self.evidence_ids, "resource_evidence_ids"))


@dataclass(frozen=True)
class ResourceReservation(ContractRecord):
    """Durable lease identity; the monotonic epoch is the fencing authority."""
    reservation_id: str
    owner_id: str
    resource_scope: str
    consumer_id: str
    profile: ResourceProfile
    state: ReservationState | str
    issued_at: str
    expires_at: str | None = None
    hard: bool = False
    lease_epoch: int = 0

    def __post_init__(self) -> None:
        _identifier(self.reservation_id, "resource_reservation_id")
        _identifier(self.owner_id, "resource_reservation_owner_id")
        _identifier(self.resource_scope, "resource_scope")
        _identifier(self.consumer_id, "resource_consumer_id")
        if not isinstance(self.profile, ResourceProfile):
            raise ContractError("engine_resource_reservation_profile_required")
        object.__setattr__(self, "state", ReservationState.parse(self.state, "reservation_state"))
        _iso_timestamp(self.issued_at, "reservation_issued_at")
        if self.expires_at is not None:
            _iso_timestamp(self.expires_at, "reservation_expires_at")
            issued = datetime.fromisoformat(self.issued_at.replace("Z", "+00:00"))
            expires = datetime.fromisoformat(self.expires_at.replace("Z", "+00:00"))
            if expires <= issued:
                raise ContractError("engine_reservation_expiry_must_follow_issue")
        if not isinstance(self.hard, bool):
            raise ContractError("engine_invalid_reservation_hard_flag")
        _non_negative_integer(self.lease_epoch, "reservation_lease_epoch")
        if self.hard and (self.expires_at is None or self.lease_epoch < 1):
            raise ContractError("engine_hard_reservation_requires_positive_epoch_and_expiry")


class ResourceLeaseGrant:
    """Ephemeral reference only; the shared ledger verifies epoch and ownership at each write."""
    __slots__ = ("reservation", "__sealed")

    def __init__(self, reservation: ResourceReservation) -> None:
        if not isinstance(reservation, ResourceReservation) or not reservation.hard:
            raise ContractError("engine_lease_grant_requires_hard_reservation")
        object.__setattr__(self, "reservation", reservation)
        object.__setattr__(self, "_ResourceLeaseGrant__sealed", True)

    def __setattr__(self, name: str, value: Any) -> None:
        if getattr(self, "_ResourceLeaseGrant__sealed", False):
            raise AttributeError("ResourceLeaseGrant is immutable")
        object.__setattr__(self, name, value)

    def __repr__(self) -> str:
        return f"ResourceLeaseGrant(reservation={self.reservation!r})"


@dataclass(frozen=True)
class WorkerManifest(ContractRecord):
    """Observed worker identity, capacity and proven capabilities for one host/process pool."""

    worker_id: str
    version: str
    host_fingerprint_sha256: str
    os_name: str
    os_version: str
    architecture: str
    resource_capacity: ResourceProfile
    security_policy_id: str
    runtime_versions: Mapping[str, str] = field(default_factory=dict)
    device_targets: tuple[str, ...] = ()
    capability_ids: tuple[str, ...] = ()
    trust: ProviderTrust | str = ProviderTrust.TRUSTED_LOCAL
    evidence_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _identifier(self.worker_id, "worker_id")
        _sha256(self.host_fingerprint_sha256, "worker_host_fingerprint_sha256")
        _identifier(self.security_policy_id, "worker_security_policy_id")
        if not isinstance(self.version, str) or not self.version.strip():
            raise ContractError("engine_worker_version_required")
        for name in ("os_name", "os_version", "architecture"):
            if not isinstance(getattr(self, name), str) or not getattr(self, name).strip():
                raise ContractError("engine_worker_" + name + "_required")
        if not isinstance(self.resource_capacity, ResourceProfile):
            raise ContractError("engine_worker_resource_capacity_required")
        if not isinstance(self.runtime_versions, Mapping):
            raise ContractError("engine_worker_runtime_versions_must_be_object")
        versions: dict[str, str] = {}
        for name, version in self.runtime_versions.items():
            _slug(name, "worker_runtime_name")
            if not isinstance(version, str) or not version.strip():
                raise ContractError("engine_worker_runtime_version_required")
            versions[name] = version
        object.__setattr__(self, "runtime_versions", MappingProxyType(versions))
        object.__setattr__(self, "device_targets", _string_tuple(self.device_targets, "worker_device_targets"))
        object.__setattr__(self, "capability_ids", tuple(_slug(item, "worker_capability_id") for item in self.capability_ids))
        object.__setattr__(self, "trust", ProviderTrust.parse(self.trust, "worker_trust"))
        object.__setattr__(self, "evidence_ids", _string_tuple(self.evidence_ids, "worker_evidence_ids"))


@dataclass(frozen=True)
class ExecutionRequest(ContractRecord):
    """Immutable request to schedule one operation against exact inputs and policies."""

    request_id: str
    project_id: str
    operation_kind: str
    provider_id: str
    input_revisions: tuple[AssetRevisionRef, ...]
    resource_profile: ResourceProfile
    security_policy_id: str
    idempotency_key: str
    created_at: str
    timeout_seconds: int
    max_attempts: int = 1
    priority: int = 0

    def __post_init__(self) -> None:
        for name in ("request_id", "project_id", "security_policy_id", "idempotency_key"):
            _identifier(getattr(self, name), "execution_" + name)
        _slug(self.operation_kind, "execution_operation_kind")
        _slug(self.provider_id, "execution_provider_id")
        inputs = tuple(self.input_revisions)
        if any(not isinstance(item, AssetRevisionRef) for item in inputs):
            raise ContractError("engine_execution_inputs_must_be_exact_asset_revisions")
        if len({(item.asset_id, item.revision) for item in inputs}) != len(inputs):
            raise ContractError("engine_execution_duplicate_input_revision")
        object.__setattr__(self, "input_revisions", inputs)
        if not isinstance(self.resource_profile, ResourceProfile):
            raise ContractError("engine_execution_resource_profile_required")
        _iso_timestamp(self.created_at, "execution_created_at")
        _positive_integer(self.timeout_seconds, "execution_timeout_seconds")
        _positive_integer(self.max_attempts, "execution_max_attempts")
        _non_negative_integer(self.priority, "execution_priority")


@dataclass(frozen=True)
class TrainingPlan(ContractRecord):
    """Orthogonal training taxonomy; TrainingRecipe.method remains adapter-method metadata."""

    objective: str
    parameter_update: str
    optimizer: str
    execution_strategy: str
    recipe: TrainingRecipe
    teacher_model: ModelIdentity | None = None
    determinism: str = "best_effort"

    def __post_init__(self) -> None:
        _slug(self.objective, "training_objective")
        _slug(self.parameter_update, "training_parameter_update")
        _slug(self.optimizer, "training_optimizer")
        _slug(self.execution_strategy, "training_execution_strategy")
        if not isinstance(self.recipe, TrainingRecipe):
            raise ContractError("engine_training_plan_recipe_required")
        if self.teacher_model is not None and not isinstance(self.teacher_model, ModelIdentity):
            raise ContractError("engine_training_plan_teacher_model_invalid")
        if self.objective == "distillation" and self.teacher_model is None:
            raise ContractError("engine_distillation_requires_teacher_model")
        if self.determinism not in {"strict", "best_effort", "nondeterministic"}:
            raise ContractError("engine_invalid_training_determinism")


@dataclass(frozen=True)
class TrainingCheckpointManifest(ContractRecord):
    """Separates inference weights from the state needed to resume an optimizer run."""

    checkpoint_id: str
    revision: str
    kind: CheckpointKind | str
    global_step: int
    epoch: float
    model_state_artifacts: tuple[ArtifactRef, ...]
    state_manifest_sha256: str
    environment_sha256: str
    format: str
    created_at: str
    world_size: int = 1
    optimizer_state_artifacts: tuple[ArtifactRef, ...] = ()
    scheduler_state: ArtifactRef | None = None
    precision_state: ArtifactRef | None = None
    rng_state_artifacts: tuple[ArtifactRef, ...] = ()
    input_pipeline_state: ArtifactRef | None = None
    provider_state: ArtifactRef | None = None
    required_state: tuple[str, ...] = ("model",)

    def __post_init__(self) -> None:
        _identifier(self.checkpoint_id, "checkpoint_id")
        _identifier(self.revision, "checkpoint_revision")
        object.__setattr__(self, "kind", CheckpointKind.parse(self.kind, "checkpoint_kind"))
        _non_negative_integer(self.global_step, "checkpoint_global_step")
        _finite_number(self.epoch, "checkpoint_epoch", minimum=0.0)
        for name in ("model_state_artifacts", "optimizer_state_artifacts", "rng_state_artifacts"):
            refs = tuple(getattr(self, name))
            if any(not isinstance(item, ArtifactRef) for item in refs):
                raise ContractError("engine_checkpoint_invalid_" + name)
            object.__setattr__(self, name, refs)
        if not self.model_state_artifacts:
            raise ContractError("engine_checkpoint_model_state_required")
        for name in ("scheduler_state", "precision_state", "input_pipeline_state", "provider_state"):
            ref = getattr(self, name)
            if ref is not None and not isinstance(ref, ArtifactRef):
                raise ContractError("engine_checkpoint_invalid_" + name)
        allowed = {"model", "optimizer", "scheduler", "precision", "rng", "input_pipeline", "provider"}
        required = _string_tuple(self.required_state, "checkpoint_required_state", minimum=1)
        if set(required) - allowed or "model" not in required:
            raise ContractError("engine_checkpoint_invalid_required_state")
        object.__setattr__(self, "required_state", required)
        available = {"model"}
        if self.optimizer_state_artifacts:
            available.add("optimizer")
        if self.scheduler_state is not None:
            available.add("scheduler")
        if self.precision_state is not None:
            available.add("precision")
        if self.rng_state_artifacts:
            available.add("rng")
        if self.input_pipeline_state is not None:
            available.add("input_pipeline")
        if self.provider_state is not None:
            available.add("provider")
        if set(required) - available:
            raise ContractError("engine_checkpoint_missing_required_resume_state")
        if self.kind == CheckpointKind.RESUME_TRAINING and not {"optimizer", "rng"}.issubset(required):
            raise ContractError("engine_resume_checkpoint_requires_optimizer_and_rng")
        _sha256(self.state_manifest_sha256, "checkpoint_state_manifest_sha256")
        _sha256(self.environment_sha256, "checkpoint_environment_sha256")
        _slug(self.format, "checkpoint_format")
        _iso_timestamp(self.created_at, "checkpoint_created_at")
        _positive_integer(self.world_size, "checkpoint_world_size")


@dataclass(frozen=True)
class ExecutionEnvironmentSnapshot(ContractRecord):
    """Versioned evidence about the environment used by a run; not a determinism guarantee."""

    snapshot_id: str
    python_version: str
    os_name: str
    os_version: str
    architecture: str
    precision: str
    determinism: str
    kernel_version: str
    captured_at: str
    framework_versions: Mapping[str, str] = field(default_factory=dict)
    runtime_versions: Mapping[str, str] = field(default_factory=dict)
    compiler_versions: Mapping[str, str] = field(default_factory=dict)
    driver_versions: Mapping[str, str] = field(default_factory=dict)
    device_fingerprints: tuple[str, ...] = ()
    deterministic_settings: Mapping[str, bool] = field(default_factory=dict)
    source_commit_sha: str | None = None
    seed: int | None = None

    def __post_init__(self) -> None:
        _identifier(self.snapshot_id, "environment_snapshot_id")
        for name in ("python_version", "os_name", "os_version", "architecture", "precision", "kernel_version"):
            if not isinstance(getattr(self, name), str) or not getattr(self, name).strip():
                raise ContractError("engine_environment_" + name + "_required")
        if self.determinism not in {"strict", "best_effort", "nondeterministic"}:
            raise ContractError("engine_invalid_environment_determinism")
        _iso_timestamp(self.captured_at, "environment_captured_at")
        for name in ("framework_versions", "runtime_versions", "compiler_versions", "driver_versions"):
            mapping = getattr(self, name)
            if not isinstance(mapping, Mapping):
                raise ContractError("engine_environment_" + name + "_must_be_object")
            normalized: dict[str, str] = {}
            for key, value in mapping.items():
                _slug(key, "environment_version_name")
                if not isinstance(value, str) or not value.strip():
                    raise ContractError("engine_environment_version_required")
                normalized[key] = value
            object.__setattr__(self, name, MappingProxyType(normalized))
        devices = tuple(self.device_fingerprints)
        for digest in devices:
            _sha256(digest, "environment_device_fingerprint")
        object.__setattr__(self, "device_fingerprints", devices)
        if not isinstance(self.deterministic_settings, Mapping):
            raise ContractError("engine_environment_deterministic_settings_must_be_object")
        deterministic: dict[str, bool] = {}
        for key, value in self.deterministic_settings.items():
            _slug(key, "environment_deterministic_setting")
            if not isinstance(value, bool):
                raise ContractError("engine_environment_deterministic_setting_must_be_boolean")
            deterministic[key] = value
        object.__setattr__(self, "deterministic_settings", MappingProxyType(deterministic))
        if self.source_commit_sha is not None and not re.fullmatch(r"[0-9a-f]{40}", self.source_commit_sha):
            raise ContractError("engine_invalid_environment_source_commit")
        _non_negative_integer(self.seed, "environment_seed", optional=True)

    @property
    def fingerprint_sha256(self) -> str:
        payload = {
            "python_version": self.python_version,
            "os_name": self.os_name,
            "os_version": self.os_version,
            "architecture": self.architecture,
            "precision": self.precision,
            "determinism": self.determinism,
            "kernel_version": self.kernel_version,
            "framework_versions": _plain_json(self.framework_versions),
            "runtime_versions": _plain_json(self.runtime_versions),
            "compiler_versions": _plain_json(self.compiler_versions),
            "driver_versions": _plain_json(self.driver_versions),
            "device_fingerprints": list(self.device_fingerprints),
            "deterministic_settings": _plain_json(self.deterministic_settings),
            "source_commit_sha": self.source_commit_sha,
            "seed": self.seed,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ArchitectureManifest(ContractRecord):
    """Computational graph definition; distinct from workflow and agent control-flow graphs."""

    architecture_id: str
    revision: str
    definition_format: str
    definition: ArtifactRef
    input_schema_sha256: str
    output_schema_sha256: str
    operator_set: tuple[str, ...]
    target_backends: tuple[str, ...] = ()
    source_commit_sha: str | None = None

    def __post_init__(self) -> None:
        _identifier(self.architecture_id, "architecture_id")
        _identifier(self.revision, "architecture_revision")
        _slug(self.definition_format, "architecture_definition_format")
        if not isinstance(self.definition, ArtifactRef):
            raise ContractError("engine_architecture_definition_artifact_required")
        _sha256(self.input_schema_sha256, "architecture_input_schema_sha256")
        _sha256(self.output_schema_sha256, "architecture_output_schema_sha256")
        object.__setattr__(self, "operator_set", tuple(_slug(item, "architecture_operator") for item in self.operator_set))
        object.__setattr__(self, "target_backends", _string_tuple(self.target_backends, "architecture_target_backends"))
        if self.source_commit_sha is not None and not re.fullmatch(r"[0-9a-f]{40}", self.source_commit_sha):
            raise ContractError("engine_invalid_architecture_source_commit")


@dataclass(frozen=True)
class ModelManifest(ContractRecord):
    """Model asset projection connecting identity to its independently stored artifacts."""

    identity: ModelIdentity
    revision: AssetRevisionRef
    weights: tuple[ArtifactRef, ...]
    config: ArtifactRef | None = None
    tokenizer: ArtifactRef | None = None
    architecture: AssetRevisionRef | None = None
    quantization: str | None = None
    precision: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.identity, ModelIdentity) or not isinstance(self.revision, AssetRevisionRef):
            raise ContractError("engine_model_manifest_identity_and_revision_required")
        weights = tuple(self.weights)
        if not weights or any(not isinstance(item, ArtifactRef) for item in weights):
            raise ContractError("engine_model_manifest_weights_required")
        object.__setattr__(self, "weights", weights)
        for name in ("config", "tokenizer"):
            ref = getattr(self, name)
            if ref is not None and not isinstance(ref, ArtifactRef):
                raise ContractError("engine_model_manifest_invalid_" + name)
        if self.architecture is not None and not isinstance(self.architecture, AssetRevisionRef):
            raise ContractError("engine_model_manifest_invalid_architecture_ref")
        if self.quantization is not None:
            _slug(self.quantization, "model_quantization")
        if self.precision is not None and self.precision not in {"fp32", "fp16", "bf16", "fp8", "int8", "int4"}:
            raise ContractError("engine_model_manifest_invalid_precision")


@dataclass(frozen=True)
class WorkflowManifest(ContractRecord):
    """Versioned workflow graph artifact; it is not an AgentGraph or tensor ArchitectureGraph."""

    workflow_id: str
    revision: str
    definition: ArtifactRef
    definition_format: str
    definition_schema_sha256: str
    node_count: int
    edge_count: int
    required_capabilities: tuple[str, ...] = ()
    control_flow_features: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _identifier(self.workflow_id, "workflow_id")
        _identifier(self.revision, "workflow_revision")
        if not isinstance(self.definition, ArtifactRef):
            raise ContractError("engine_workflow_definition_artifact_required")
        _slug(self.definition_format, "workflow_definition_format")
        _sha256(self.definition_schema_sha256, "workflow_definition_schema_sha256")
        _positive_integer(self.node_count, "workflow_node_count")
        _non_negative_integer(self.edge_count, "workflow_edge_count")
        object.__setattr__(self, "required_capabilities", tuple(_slug(item, "workflow_capability") for item in self.required_capabilities))
        object.__setattr__(self, "control_flow_features", tuple(_slug(item, "workflow_control_flow_feature") for item in self.control_flow_features))


@dataclass(frozen=True)
class ToolContract(ContractRecord):
    """Tool I/O and effect contract, bound to an explicit security policy."""

    tool_id: str
    version: str
    input_schema_sha256: str
    output_schema_sha256: str
    security_policy_id: str
    side_effects: tuple[str, ...] = ()
    idempotent: bool = False
    cancellation_policy: str = "cooperative"
    timeout_seconds: int = 60

    def __post_init__(self) -> None:
        _slug(self.tool_id, "tool_id")
        for name, value in (("input", self.input_schema_sha256), ("output", self.output_schema_sha256)):
            _sha256(value, "tool_" + name + "_schema_sha256")
        _identifier(self.security_policy_id, "tool_security_policy_id")
        if not isinstance(self.version, str) or not self.version.strip():
            raise ContractError("engine_tool_version_required")
        object.__setattr__(self, "side_effects", tuple(_slug(item, "tool_side_effect") for item in self.side_effects))
        if not isinstance(self.idempotent, bool):
            raise ContractError("engine_tool_idempotent_must_be_boolean")
        if self.cancellation_policy not in {"cooperative", "terminate_process_group", "non_cancellable"}:
            raise ContractError("engine_tool_invalid_cancellation_policy")
        _positive_integer(self.timeout_seconds, "tool_timeout_seconds")


@dataclass(frozen=True)
class TelemetrySample(ContractRecord):
    """High-volume observation sample; unlike EngineEvent it is not the domain event ledger."""

    sample_id: str
    source_kind: str
    source_id: str
    metric: str
    value: float
    unit: str
    observed_at: str
    attributes: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _identifier(self.sample_id, "telemetry_sample_id")
        _slug(self.source_kind, "telemetry_source_kind")
        _identifier(self.source_id, "telemetry_source_id")
        _slug(self.metric, "telemetry_metric")
        _finite_number(self.value, "telemetry_value")
        if not isinstance(self.unit, str) or not self.unit.strip():
            raise ContractError("engine_telemetry_unit_required")
        _iso_timestamp(self.observed_at, "telemetry_observed_at")
        if not isinstance(self.attributes, Mapping):
            raise ContractError("engine_telemetry_attributes_must_be_object")
        object.__setattr__(self, "attributes", _freeze_json(self.attributes))


@dataclass(frozen=True)
class EngineEvent(ContractRecord):
    """Append-only SHA-256 event with UTC-normalized timestamps."""
    event_id: str
    aggregate_type: str
    aggregate_id: str
    sequence: int
    event_type: str
    occurred_at: str
    payload: Mapping[str, Any]
    event_sha256: str
    previous_event_sha256: str | None = None
    hash_algorithm: str = "sha256"

    def __post_init__(self) -> None:
        _identifier(self.event_id, "event_id")
        _slug(self.aggregate_type, "event_aggregate_type")
        _identifier(self.aggregate_id, "event_aggregate_id")
        _positive_integer(self.sequence, "event_sequence")
        _slug(self.event_type, "event_type")
        object.__setattr__(self, "occurred_at", _canonical_utc_timestamp(self.occurred_at, "event_occurred_at"))
        if not isinstance(self.payload, Mapping):
            raise ContractError("engine_event_payload_must_be_object")
        payload = _freeze_json(self.payload)
        object.__setattr__(self, "payload", payload)
        _sha256(self.event_sha256, "event_sha256")
        _sha256(self.previous_event_sha256, "previous_event_sha256", optional=True)
        if self.hash_algorithm != "sha256":
            raise ContractError("engine_event_hash_algorithm_unsupported")
        expected = self.calculate_sha256(
            event_id=self.event_id, aggregate_type=self.aggregate_type, aggregate_id=self.aggregate_id,
            sequence=self.sequence, event_type=self.event_type, occurred_at=self.occurred_at,
            payload=payload, previous_event_sha256=self.previous_event_sha256,
            hash_algorithm=self.hash_algorithm,
        )
        if expected != self.event_sha256:
            raise ContractError("engine_event_hash_mismatch")

    @staticmethod
    def calculate_sha256(
        *, event_id: str, aggregate_type: str, aggregate_id: str, sequence: int,
        event_type: str, occurred_at: str, payload: Mapping[str, Any],
        previous_event_sha256: str | None = None, hash_algorithm: str = "sha256",
    ) -> str:
        if hash_algorithm != "sha256":
            raise ContractError("engine_event_hash_algorithm_unsupported")
        canonical = {
            "hash_algorithm": hash_algorithm,
            "event_id": event_id, "aggregate_type": aggregate_type, "aggregate_id": aggregate_id,
            "sequence": sequence, "event_type": event_type,
            "occurred_at": _canonical_utc_timestamp(occurred_at, "event_occurred_at"),
            "payload": _plain_json(_freeze_json(payload)),
            "previous_event_sha256": previous_event_sha256,
        }
        return hashlib.sha256(
            json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()


def _canonical_utc_timestamp(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractError("engine_invalid_" + field_name)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError("engine_invalid_" + field_name) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ContractError("engine_timezone_required_" + field_name)
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def verify_engine_event_chain(
    events: Sequence[EngineEvent], *, expected_head_sha256: str | None = None,
    expected_sequence: int | None = None,
) -> Mapping[str, Any]:
    """Verify sequence, aggregate, timestamps and SHA-256 links for a complete chain."""
    items = tuple(events)
    if not items:
        raise ContractError("engine_event_chain_empty")
    if any(not isinstance(item, EngineEvent) for item in items):
        raise ContractError("engine_event_chain_invalid_item")
    first = items[0]
    aggregate = (first.aggregate_type, first.aggregate_id)
    seen: set[str] = set()
    previous_hash: str | None = None
    previous_time: datetime | None = None
    for index, event in enumerate(items, start=1):
        if (event.aggregate_type, event.aggregate_id) != aggregate:
            raise ContractError("engine_event_chain_aggregate_mismatch")
        if event.event_id in seen:
            raise ContractError("engine_event_chain_duplicate_event")
        seen.add(event.event_id)
        if event.sequence != index:
            raise ContractError("engine_event_chain_sequence_gap_or_reorder")
        if event.previous_event_sha256 != previous_hash:
            raise ContractError("engine_event_chain_previous_hash_mismatch")
        timestamp = _canonical_utc_timestamp(event.occurred_at, "event_occurred_at")
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if previous_time is not None and parsed < previous_time:
            raise ContractError("engine_event_chain_timestamp_regression")
        digest = EngineEvent.calculate_sha256(
            event_id=event.event_id, aggregate_type=event.aggregate_type, aggregate_id=event.aggregate_id,
            sequence=event.sequence, event_type=event.event_type, occurred_at=timestamp,
            payload=event.payload, previous_event_sha256=event.previous_event_sha256,
            hash_algorithm=event.hash_algorithm,
        )
        if digest != event.event_sha256:
            raise ContractError("engine_event_chain_hash_mismatch")
        previous_hash, previous_time = event.event_sha256, parsed
    if expected_sequence is not None and items[-1].sequence != expected_sequence:
        raise ContractError("engine_event_chain_truncated_sequence")
    if expected_head_sha256 is not None:
        _sha256(expected_head_sha256, "expected_event_chain_head")
        if previous_hash != expected_head_sha256:
            raise ContractError("engine_event_chain_truncated_or_wrong_head")
    return {
        "valid": True, "aggregate_type": aggregate[0], "aggregate_id": aggregate[1],
        "event_count": len(items), "head_sha256": previous_hash,
        "hash_algorithm": "sha256", "last_occurred_at": items[-1].occurred_at,
    }


@dataclass(frozen=True)
class ExperimentSpec(ContractRecord):
    """Immutable inputs for one experiment attempt."""

    experiment_id: str
    project_id: str
    base_model: ModelIdentity
    dataset: DatasetRevisionRef
    recipe: TrainingRecipe
    training_provider_id: str
    hardware_budget: HardwareBudget
    evaluation_profile_id: str
    seed: int

    def __post_init__(self) -> None:
        _identifier(self.experiment_id, "experiment_id")
        _identifier(self.project_id, "project_id")
        if not isinstance(self.base_model, ModelIdentity):
            raise ContractError("engine_experiment_base_model_required")
        if not isinstance(self.dataset, DatasetRevisionRef):
            raise ContractError("engine_experiment_dataset_revision_required")
        if not isinstance(self.recipe, TrainingRecipe):
            raise ContractError("engine_experiment_training_recipe_required")
        if not isinstance(self.hardware_budget, HardwareBudget):
            raise ContractError("engine_experiment_hardware_budget_required")
        _slug(self.training_provider_id, "training_provider_id")
        _identifier(self.evaluation_profile_id, "evaluation_profile_id")
        _non_negative_integer(self.seed, "seed")


@dataclass(frozen=True)
class ProviderDescriptor(ContractRecord):
    """Declarative provider manifest. Discovery does not import provider code."""

    provider_id: str
    api_version: str
    kind: ProviderKind | str
    version: str
    readiness: ProviderReadiness | str
    trust: ProviderTrust | str
    capabilities: tuple[str, ...] = ()
    methods: tuple[str, ...] = ()
    architecture_families: tuple[str, ...] = ()
    hardware_targets: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    entrypoint: str | None = None

    def __post_init__(self) -> None:
        _slug(self.provider_id, "provider_id")
        if self.api_version != ENGINE_CONTRACT_API:
            raise ContractError("engine_provider_api_version_unsupported")
        if not isinstance(self.version, str) or not self.version.strip():
            raise ContractError("engine_provider_version_required")
        kind = ProviderKind.parse(self.kind, "provider_kind")
        readiness = ProviderReadiness.parse(self.readiness, "provider_readiness")
        trust = ProviderTrust.parse(self.trust, "provider_trust")
        object.__setattr__(self, "kind", kind)
        object.__setattr__(self, "readiness", readiness)
        object.__setattr__(self, "trust", trust)
        for name in ("capabilities", "methods", "architecture_families", "hardware_targets", "evidence_ids"):
            object.__setattr__(self, name, _string_tuple(getattr(self, name), "provider_" + name))
        if readiness == ProviderReadiness.VALIDATED and not self.evidence_ids:
            raise ContractError("engine_validated_provider_requires_evidence")
        if trust == ProviderTrust.UNTRUSTED and readiness == ProviderReadiness.VALIDATED:
            raise ContractError("engine_untrusted_provider_cannot_be_validated")
        if self.entrypoint is not None and (
            not isinstance(self.entrypoint, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*:[A-Za-z_][A-Za-z0-9_]*", self.entrypoint)
        ):
            raise ContractError("engine_provider_entrypoint_invalid")


@dataclass(frozen=True)
class AdapterManifest(ContractRecord):
    """Portable technical identity for an adapter asset."""

    adapter_id: str
    revision: str
    method: AdapterMethod | str
    format: str
    base_model: ModelIdentity
    weights: ArtifactRef
    dataset: DatasetRevisionRef
    recipe_sha256: str
    target_modules: tuple[str, ...]
    rank: int | None = None
    alpha: float | None = None
    quantization: str | None = None
    precision: str = "auto"
    task_type: str | None = None
    framework_versions: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _identifier(self.adapter_id, "adapter_id")
        _identifier(self.revision, "adapter_revision")
        if not isinstance(self.base_model, ModelIdentity):
            raise ContractError("engine_adapter_base_model_required")
        if not isinstance(self.weights, ArtifactRef):
            raise ContractError("engine_adapter_weights_required")
        if not isinstance(self.dataset, DatasetRevisionRef):
            raise ContractError("engine_adapter_dataset_revision_required")
        method = AdapterMethod.parse(self.method, "adapter_method")
        object.__setattr__(self, "method", method)
        _slug(self.format, "adapter_format")
        _sha256(self.recipe_sha256, "recipe_sha256")
        targets = _string_tuple(self.target_modules, "adapter_target_modules", minimum=1)
        object.__setattr__(self, "target_modules", targets)
        if method in {AdapterMethod.LORA, AdapterMethod.QLORA, AdapterMethod.DORA, AdapterMethod.ADALORA}:
            _positive_integer(self.rank, "adapter_rank")
            _finite_number(self.alpha, "adapter_alpha", minimum=0.000001)
        if method == AdapterMethod.QLORA and self.quantization not in {"nf4", "fp4"}:
            raise ContractError("engine_adapter_qlora_requires_4bit_quantization")
        if self.quantization is not None and self.quantization not in {"none", "nf4", "fp4", "int8", "int4"}:
            raise ContractError("engine_invalid_adapter_quantization")
        if self.precision not in {"auto", "fp32", "fp16", "bf16", "fp8"}:
            raise ContractError("engine_invalid_adapter_precision")
        if self.task_type is not None and self.task_type not in {
            "causal_lm", "seq2seq_lm", "sequence_classification",
            "token_classification", "feature_extraction",
        }:
            raise ContractError("engine_invalid_adapter_task_type")
        if not isinstance(self.framework_versions, Mapping):
            raise ContractError("engine_invalid_framework_versions")
        versions: dict[str, str] = {}
        for name, version in self.framework_versions.items():
            _slug(name, "framework_name")
            if not isinstance(version, str) or not version.strip():
                raise ContractError("engine_invalid_framework_version")
            versions[name] = version
        object.__setattr__(self, "framework_versions", MappingProxyType(versions))


@dataclass(frozen=True)
class CompatibilityCheck(ContractRecord):
    check_id: str
    passed: bool | None
    summary: str
    evidence_id: str | None = None

    def __post_init__(self) -> None:
        _identifier(self.check_id, "compatibility_check_id")
        if self.passed not in {True, False, None}:
            raise ContractError("engine_invalid_compatibility_check_result")
        if not isinstance(self.summary, str) or not self.summary.strip():
            raise ContractError("engine_compatibility_check_summary_required")
        if self.evidence_id is not None:
            _identifier(self.evidence_id, "compatibility_evidence_id")


@dataclass(frozen=True)
class CompatibilityReport(ContractRecord):
    report_id: str
    status: CompatibilityStatus | str
    checks: tuple[CompatibilityCheck, ...]
    axis: CompatibilityAxis | str = CompatibilityAxis.STRUCTURAL
    blockers: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    conversions: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _identifier(self.report_id, "compatibility_report_id")
        status = CompatibilityStatus.parse(self.status, "compatibility_status")
        axis = CompatibilityAxis.parse(self.axis, "compatibility_axis")
        object.__setattr__(self, "status", status)
        object.__setattr__(self, "axis", axis)
        if status == CompatibilityStatus.COMPATIBLE and (
            not self.checks or any(item.passed is not True for item in self.checks)
        ):
            raise ContractError("engine_compatible_report_requires_passed_checks")
        if status == CompatibilityStatus.INCOMPATIBLE and not self.blockers:
            raise ContractError("engine_incompatible_report_requires_blocker")
        for name in ("checks", "blockers", "warnings", "conversions"):
            values = tuple(getattr(self, name))
            if name == "checks" and any(not isinstance(item, CompatibilityCheck) for item in values):
                raise ContractError("engine_invalid_compatibility_checks")
            if name != "checks" and any(not isinstance(item, str) or not item.strip() for item in values):
                raise ContractError("engine_invalid_compatibility_" + name)
            object.__setattr__(self, name, values)
        if status == CompatibilityStatus.CONVERSION_REQUIRED and not self.conversions:
            raise ContractError("engine_conversion_report_requires_plan")


@dataclass(frozen=True)
class ProviderPreflight(ContractRecord):
    accepted: bool
    readiness: ProviderReadiness | str
    blockers: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    resource_estimate: Mapping[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        readiness = ProviderReadiness.parse(self.readiness, "preflight_readiness")
        object.__setattr__(self, "readiness", readiness)
        for name in ("blockers", "warnings", "evidence_ids"):
            values = _string_tuple(getattr(self, name), "preflight_" + name)
            object.__setattr__(self, name, values)
        if self.accepted and (readiness != ProviderReadiness.VALIDATED or self.blockers or not self.evidence_ids):
            raise ContractError("engine_preflight_acceptance_requires_validated_provider")
        if not self.accepted and not self.blockers:
            raise ContractError("engine_preflight_rejection_requires_blocker")
        if not isinstance(self.resource_estimate, Mapping):
            raise ContractError("engine_invalid_resource_estimate")
        estimate: dict[str, int] = {}
        for name, value in self.resource_estimate.items():
            _slug(name, "resource_estimate_name")
            estimate[name] = _non_negative_integer(value, "resource_estimate_" + name)  # type: ignore[assignment]
        object.__setattr__(self, "resource_estimate", MappingProxyType(estimate))


@dataclass(frozen=True)
class JobHandle(ContractRecord):
    job_id: str
    provider_id: str
    state: JobState | str = JobState.QUEUED

    def __post_init__(self) -> None:
        _identifier(self.job_id, "job_id")
        _slug(self.provider_id, "provider_id")
        object.__setattr__(self, "state", JobState.parse(self.state, "job_state"))


@dataclass(frozen=True)
class JobSnapshot(ContractRecord):
    job_id: str
    state: JobState | str
    progress: float | None = None
    output_artifacts: tuple[ArtifactRef, ...] = ()
    metrics: Mapping[str, float] = field(default_factory=dict)
    error_code: str | None = None

    def __post_init__(self) -> None:
        _identifier(self.job_id, "job_id")
        state = JobState.parse(self.state, "job_state")
        object.__setattr__(self, "state", state)
        if self.progress is not None:
            progress = _finite_number(self.progress, "job_progress", minimum=0.0)
            if progress > 1:
                raise ContractError("engine_invalid_job_progress")
        outputs = tuple(self.output_artifacts)
        if any(not isinstance(item, ArtifactRef) for item in outputs):
            raise ContractError("engine_invalid_job_output_artifacts")
        object.__setattr__(self, "output_artifacts", outputs)
        if not isinstance(self.metrics, Mapping):
            raise ContractError("engine_invalid_job_metrics")
        metrics: dict[str, float] = {}
        for name, value in self.metrics.items():
            _slug(name, "job_metric_name")
            metrics[name] = _finite_number(value, "job_metric_" + name)
        object.__setattr__(self, "metrics", MappingProxyType(metrics))
        if self.error_code is not None:
            _slug(self.error_code, "job_error_code")


@dataclass(frozen=True)
class ProvenanceEdge(ContractRecord):
    source: AssetRevisionRef
    target: AssetRevisionRef
    relation: str
    experiment_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.source, AssetRevisionRef) or not isinstance(self.target, AssetRevisionRef):
            raise ContractError("engine_provenance_revision_refs_required")
        if self.source.asset_id == self.target.asset_id and self.source.revision == self.target.revision:
            raise ContractError("engine_provenance_self_edge")
        _slug(self.relation, "provenance_relation")
        if self.experiment_id is not None:
            _identifier(self.experiment_id, "provenance_experiment_id")


@dataclass(frozen=True)
class EvaluationMetric(ContractRecord):
    """Candidate metric plus paired baseline delta and uncertainty when available."""

    name: str
    value: float
    direction: str
    sample_count: int
    evidence_sha256: str | None = None
    decision_role: str | None = None
    baseline_value: float | None = None
    delta: float | None = None
    confidence_lower: float | None = None
    confidence_upper: float | None = None
    confidence_level: float | None = None
    standard_error: float | None = None
    replicate_count: int = 1
    non_inferiority_margin: float | None = None

    def __post_init__(self) -> None:
        _slug(self.name, "evaluation_metric_name")
        candidate_value = _finite_number(self.value, "evaluation_metric_value")
        if self.direction not in {"higher_is_better", "lower_is_better", "informational"}:
            raise ContractError("engine_invalid_metric_direction")
        role = self.decision_role
        if role is None:
            role = "informational" if self.direction == "informational" else "objective"
        if role not in {"objective", "guardrail", "informational"}:
            raise ContractError("engine_invalid_metric_decision_role")
        object.__setattr__(self, "decision_role", role)
        _positive_integer(self.sample_count, "evaluation_sample_count")
        _positive_integer(self.replicate_count, "evaluation_replicate_count")
        _sha256(self.evidence_sha256, "evaluation_evidence_sha256", optional=True)

        comparison_fields = (
            self.baseline_value, self.delta, self.confidence_lower, self.confidence_upper,
            self.confidence_level, self.standard_error,
        )
        supplied = tuple(value is not None for value in comparison_fields)
        if any(supplied) and not all(supplied):
            raise ContractError("engine_evaluation_comparison_evidence_incomplete")
        if all(supplied):
            baseline = _finite_number(self.baseline_value, "evaluation_baseline_value")
            delta = _finite_number(self.delta, "evaluation_delta")
            lower = _finite_number(self.confidence_lower, "evaluation_confidence_lower")
            upper = _finite_number(self.confidence_upper, "evaluation_confidence_upper")
            level = _finite_number(self.confidence_level, "evaluation_confidence_level", minimum=0.000001)
            standard_error = _finite_number(self.standard_error, "evaluation_standard_error", minimum=0.0)
            if level >= 1.0 or lower > upper or not lower <= delta <= upper:
                raise ContractError("engine_evaluation_confidence_interval_invalid")
            if not math.isclose(candidate_value - baseline, delta, rel_tol=1e-6, abs_tol=1e-9):
                raise ContractError("engine_evaluation_delta_mismatch")
            if self.replicate_count < 2:
                raise ContractError("engine_evaluation_interval_requires_replicates")
            if standard_error < 0:
                raise ContractError("engine_evaluation_standard_error_invalid")
        if self.decision_role == "guardrail":
            _finite_number(self.non_inferiority_margin, "evaluation_non_inferiority_margin", minimum=0.0)
        elif self.non_inferiority_margin is not None:
            raise ContractError("engine_non_inferiority_margin_only_applies_to_guardrails")
        if self.direction == "informational" and self.decision_role != "informational":
            raise ContractError("engine_informational_metric_cannot_gate_promotion")
        if self.decision_role == "informational" and self.direction != "informational":
            raise ContractError("engine_decision_metric_requires_direction")


@dataclass(frozen=True)
class EvaluationReport(ContractRecord):
    report_id: str
    experiment_id: str
    baseline_model: ModelIdentity
    candidate_adapter_id: str
    decision: EvaluationDecision | str
    metrics: tuple[EvaluationMetric, ...]
    candidate_adapter_revision: AssetRevisionRef | None = None
    regressions: tuple[str, ...] = ()
    reviewer: str | None = None
    suite_sha256: str | None = None
    holdout_sha256: str | None = None
    prompt_template_sha256: str | None = None
    generation_config_sha256: str | None = None
    environment_sha256: str | None = None
    evaluator_version: str | None = None
    repetitions: int = 1
    run_seeds: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        _identifier(self.report_id, "evaluation_report_id")
        _identifier(self.experiment_id, "evaluation_experiment_id")
        _identifier(self.candidate_adapter_id, "evaluation_candidate_adapter_id")
        if self.candidate_adapter_revision is not None:
            if not isinstance(self.candidate_adapter_revision, AssetRevisionRef):
                raise ContractError("engine_evaluation_candidate_revision_invalid")
            if self.candidate_adapter_revision.asset_id != self.candidate_adapter_id:
                raise ContractError("engine_evaluation_candidate_revision_id_mismatch")
        decision = EvaluationDecision.parse(self.decision, "evaluation_decision")
        object.__setattr__(self, "decision", decision)
        metrics = tuple(self.metrics)
        if any(not isinstance(item, EvaluationMetric) for item in metrics):
            raise ContractError("engine_invalid_evaluation_metrics")
        object.__setattr__(self, "metrics", metrics)
        regressions = _string_tuple(self.regressions, "evaluation_regressions")
        object.__setattr__(self, "regressions", regressions)
        if len({item.name for item in metrics}) != len(metrics):
            raise ContractError("engine_duplicate_evaluation_metric")
        for field_name in (
            "suite_sha256", "holdout_sha256", "prompt_template_sha256",
            "generation_config_sha256", "environment_sha256",
        ):
            _sha256(getattr(self, field_name), "evaluation_" + field_name, optional=True)
        if self.evaluator_version is not None and (
            not isinstance(self.evaluator_version, str) or not self.evaluator_version.strip()
        ):
            raise ContractError("engine_invalid_evaluator_version")
        _positive_integer(self.repetitions, "evaluation_repetitions")
        seeds = tuple(self.run_seeds)
        if any(isinstance(seed, bool) or not isinstance(seed, int) or seed < 0 for seed in seeds):
            raise ContractError("engine_invalid_evaluation_run_seed")
        if seeds and (len(seeds) != self.repetitions or len(set(seeds)) != len(seeds)):
            raise ContractError("engine_evaluation_run_seeds_must_be_unique_and_match_repetitions")
        object.__setattr__(self, "run_seeds", seeds)
        if decision == EvaluationDecision.PROMOTE:
            inputs_complete = all(getattr(self, name) is not None for name in (
                "suite_sha256", "holdout_sha256", "prompt_template_sha256",
                "generation_config_sha256", "environment_sha256",
            )) and bool(self.evaluator_version)
            objectives = [metric for metric in metrics if metric.decision_role == "objective"]
            gates_valid = bool(objectives)
            for metric in metrics:
                if metric.evidence_sha256 is None:
                    gates_valid = False
                    break
                if metric.decision_role == "informational":
                    continue
                if (
                    metric.baseline_value is None or metric.delta is None
                    or metric.confidence_lower is None or metric.confidence_upper is None
                    or metric.standard_error is None or metric.replicate_count != self.repetitions
                ):
                    gates_valid = False
                    break
                if metric.decision_role == "objective":
                    significant = (
                        metric.confidence_lower > 0
                        if metric.direction == "higher_is_better"
                        else metric.confidence_upper < 0
                    )
                    if not significant:
                        gates_valid = False
                        break
                elif metric.decision_role == "guardrail":
                    margin = metric.non_inferiority_margin
                    non_inferior = (
                        metric.confidence_lower >= -margin
                        if metric.direction == "higher_is_better"
                        else metric.confidence_upper <= margin
                    )
                    if not non_inferior:
                        gates_valid = False
                        break
            if (
                not inputs_complete or self.candidate_adapter_revision is None
                or self.repetitions < 2 or len(seeds) != self.repetitions or not metrics
                or regressions or not gates_valid
            ):
                raise ContractError("engine_promotion_requires_reproducible_statistical_evidence")
        if decision == EvaluationDecision.HUMAN_REVIEW and not self.reviewer:
            raise ContractError("engine_human_review_requires_reviewer")


class CancellationToken(Protocol):
    def is_cancelled(self) -> bool: ...

    def raise_if_cancelled(self) -> None: ...


@dataclass(frozen=True)
class ProviderJobContext(ContractRecord):
    job_id: str
    input_artifacts: tuple[ArtifactRef, ...]
    output_directory: str
    hardware_budget: HardwareBudget
    cancellation: CancellationToken

    def __post_init__(self) -> None:
        _identifier(self.job_id, "provider_job_id")
        if not isinstance(self.output_directory, str) or not self.output_directory.startswith("/"):
            raise ContractError("engine_provider_output_directory_must_be_absolute")
        object.__setattr__(self, "input_artifacts", tuple(self.input_artifacts))


_ALLOWED_JOB_TRANSITIONS = {
    JobState.DRAFT: {JobState.QUEUED, JobState.CANCELLED, JobState.REJECTED},
    JobState.QUEUED: {JobState.PREFLIGHT, JobState.CANCELLED, JobState.REJECTED},
    JobState.PREFLIGHT: {JobState.RUNNING, JobState.CANCELLED, JobState.FAILED, JobState.REJECTED},
    JobState.RUNNING: {JobState.CHECKPOINTING, JobState.CANCELLING, JobState.SUCCEEDED, JobState.FAILED},
    JobState.CHECKPOINTING: {JobState.RUNNING, JobState.CANCELLING, JobState.SUCCEEDED, JobState.FAILED},
    JobState.CANCELLING: {JobState.CANCELLED, JobState.FAILED},
    JobState.CANCELLED: set(),
    JobState.SUCCEEDED: set(),
    JobState.FAILED: set(),
    JobState.REJECTED: set(),
}


def validate_job_transition(current: JobState | str, target: JobState | str) -> tuple[JobState, JobState]:
    """Return the normalized transition or reject illegal lifecycle movement."""
    current_state = JobState.parse(current, "current_job_state")
    target_state = JobState.parse(target, "target_job_state")
    if target_state not in _ALLOWED_JOB_TRANSITIONS[current_state]:
        raise ContractError("engine_invalid_job_transition:" + current_state.value + ":" + target_state.value)
    return current_state, target_state


def compare_base_models(left: ModelIdentity, right: ModelIdentity) -> CompatibilityReport:
    """Conservative base identity comparison; absent fingerprints never imply compatibility."""
    checks: list[CompatibilityCheck] = []
    blockers: list[str] = []
    unknown: list[str] = []

    for key, left_value, right_value in (
        ("model_id", left.model_id, right.model_id),
        ("revision", left.revision, right.revision),
        ("architecture", left.architecture, right.architecture),
        ("config_sha256", left.config_sha256, right.config_sha256),
        ("tokenizer_sha256", left.tokenizer_sha256, right.tokenizer_sha256),
        ("weights_sha256", left.weights_sha256, right.weights_sha256),
    ):
        if left_value is None or right_value is None:
            checks.append(CompatibilityCheck(key, None, "Fingerprint ausente; identidade não comprovada."))
            unknown.append(key)
        elif left_value != right_value:
            checks.append(CompatibilityCheck(key, False, "Fingerprints divergentes: " + key))
            blockers.append(key)
        else:
            checks.append(CompatibilityCheck(key, True, "Fingerprint correspondente: " + key))

    if blockers:
        status = CompatibilityStatus.INCOMPATIBLE
    elif unknown:
        status = CompatibilityStatus.UNKNOWN
    else:
        status = CompatibilityStatus.COMPATIBLE
    identity_pair = [
        [left.model_id, left.revision, left.architecture, left.config_sha256, left.tokenizer_sha256, left.weights_sha256],
        [right.model_id, right.revision, right.architecture, right.config_sha256, right.tokenizer_sha256, right.weights_sha256],
    ]
    report_key = hashlib.sha256(
        json.dumps(identity_pair, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:20]
    return CompatibilityReport(
        report_id="base-identity-" + report_key,
        status=status,
        checks=tuple(checks),
        axis=CompatibilityAxis.STRUCTURAL,
        blockers=tuple(blockers),
        warnings=tuple("missing_fingerprint:" + name for name in unknown),
    )


@runtime_checkable
class TrainingProvider(Protocol):
    """Trusted provider contract. Provider code runs outside the HTTP request thread."""

    @property
    def descriptor(self) -> ProviderDescriptor: ...

    def preflight(self, spec: ExperimentSpec) -> ProviderPreflight: ...

    def start(self, spec: ExperimentSpec, context: ProviderJobContext) -> JobHandle: ...

    def poll(self, job_id: str) -> JobSnapshot: ...

    def cancel(self, job_id: str) -> JobSnapshot: ...


@runtime_checkable
class InferenceProvider(Protocol):
    @property
    def descriptor(self) -> ProviderDescriptor: ...

    def preflight(self, model: ModelIdentity, adapters: Sequence[AdapterManifest]) -> CompatibilityReport: ...

    def preview(self, model: ModelIdentity, adapters: Sequence[AdapterManifest], prompt: str) -> Mapping[str, Any]: ...


@runtime_checkable
class CompositionProvider(Protocol):
    @property
    def descriptor(self) -> ProviderDescriptor: ...

    def validate(self, adapters: Sequence[AdapterManifest]) -> CompatibilityReport: ...

    def compose(self, adapters: Sequence[AdapterManifest], recipe: Mapping[str, Any]) -> ArtifactRef: ...


@runtime_checkable
class EvaluationProvider(Protocol):
    @property
    def descriptor(self) -> ProviderDescriptor: ...

    def evaluate(
        self,
        baseline: ModelIdentity,
        candidate: AdapterManifest,
        evaluation_profile_id: str,
    ) -> EvaluationReport: ...


@runtime_checkable
class DatasetTransformer(Protocol):
    @property
    def descriptor(self) -> ProviderDescriptor: ...

    def transform(self, source: ArtifactRef, transform_spec: Mapping[str, Any]) -> ArtifactRef: ...


@runtime_checkable
class ArtifactStore(Protocol):
    def put(self, content: bytes, *, media_type: str) -> ArtifactRef: ...

    def verify(self, artifact: ArtifactRef) -> bool: ...

    def read(self, artifact: ArtifactRef) -> bytes: ...


@runtime_checkable
class ResourceCoordinator(Protocol):
    """A future shared admission interface; snapshot-only is advisory, not a hard reservation."""

    def snapshot(self) -> Mapping[str, Any]: ...

    def admit(self, budget: HardwareBudget, *, owner_id: str) -> Mapping[str, Any]: ...

    def release(self, reservation_id: str) -> None: ...


@runtime_checkable
class ResourceLeaseCoordinator(Protocol):
    """Fenced leases. Protected consumers validate grants at each mutation boundary."""
    def reserve(self, profile: ResourceProfile, *, resource_scope: str, owner_id: str,
                consumer_id: str, ttl_seconds: int) -> ResourceLeaseGrant: ...
    def renew(self, grant: ResourceLeaseGrant, *, consumer_id: str, ttl_seconds: int) -> ResourceLeaseGrant: ...
    def get_reservation(self, reservation_id: str) -> ResourceReservation | None: ...
    def release(self, grant: ResourceLeaseGrant, *, consumer_id: str) -> ResourceReservation: ...
    def run_guarded(self, grant: ResourceLeaseGrant, *, consumer_id: str, operation: Any) -> Any: ...


__all__ = [
    "ENGINE_CONTRACT_API", "ContractRecord", "AdapterManifest", "AdapterMethod", "ArchitectureManifest", "ArtifactRef", "ArtifactStore",
    "AssetDescriptor", "AssetKind", "AssetRevisionRecord", "AssetRevisionRef", "AvailabilityState", "CancellationToken",
    "CanonicalProvenance", "CanonicalSample", "CanonicalSegment", "CapabilityDescriptor", "CheckpointKind",
    "CompatibilityAxis", "CompatibilityCheck", "CompatibilityReport", "ComponentManifest", "ContentModality",
    "CompatibilityStatus", "CompositionProvider", "ContractError", "DatasetRevisionRef", "DatasetTransformer", "EntityCategory",
    "ExecutionEnvironmentSnapshot", "ExecutionLifecycleState", "ExecutionRequest", "EvaluationDecision",
    "EvaluationMetric", "EvaluationProvider", "EngineEvent", "EvaluationReport", "ExperimentSpec",
    "HealthState", "HardwareBudget", "InferenceProvider", "InstallationState", "JobHandle",
    "JobSnapshot", "JobState", "LifecycleSnapshot", "ModelIdentity", "ModelManifest", "ProviderDescriptor",
    "ProviderJobContext", "ProviderKind", "ProviderPreflight", "ProviderReadiness", "ProviderTrust",
    "ProvenanceEdge", "ReservationState", "ResourceConfidence", "ResourceCoordinator", "ResourceProfile",
    "ResourceLeaseCoordinator", "ResourceLeaseGrant", "ResourceReservation", "SampleKind", "SecurityPolicy", "TelemetrySample", "ToolContract",
    "TrainingCheckpointManifest", "TrainingPlan", "TrainingProvider", "TrainingRecipe", "ValidationState",
    "WorkerManifest", "WorkflowManifest", "compare_base_models", "validate_job_transition",
    "validate_lifecycle_transition", "validate_reservation_transition", "verify_engine_event_chain",
]
