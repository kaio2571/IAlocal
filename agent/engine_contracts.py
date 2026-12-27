# SPDX-License-Identifier: GPL-2.0-only
"""Versioned, framework-free contracts for the IA Engine core.

This module defines records and provider protocols only. Importing it must not
load ML frameworks, inspect hardware, start runtimes, install dependencies, or
execute provider code.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
import math
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import Any, Mapping, Protocol, Sequence, runtime_checkable

ENGINE_CONTRACT_API = "1"
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_SLUG_RE = re.compile(r"^[a-z][a-z0-9_.-]{1,63}$")
_MEDIA_TYPE_RE = re.compile(r"^[a-z0-9][a-z0-9!#$&^_.+-]*/[a-z0-9][a-z0-9!#$&^_.+-]*$", re.I)


class ContractError(ValueError):
    """Stable error raised when an Engine contract is malformed."""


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
class ArtifactRef:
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
class ModelIdentity:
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


@dataclass(frozen=True)
class CanonicalProvenance:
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
class CanonicalSegment:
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
class CanonicalSample:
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
class AssetDescriptor:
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
class AssetRevisionRef:
    """Immutable reference to an exact asset revision."""

    asset_id: str
    revision: str
    manifest_sha256: str

    def __post_init__(self) -> None:
        _identifier(self.asset_id, "asset_revision_asset_id")
        _identifier(self.revision, "asset_revision")
        _sha256(self.manifest_sha256, "asset_revision_manifest_sha256")


@dataclass(frozen=True)
class AssetRevisionRecord:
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
class DatasetRevisionRef:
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
class TrainingRecipe:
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
class HardwareBudget:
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
class EngineEvent:
    """Append-only, hash-chained event for an experiment or registry aggregate."""

    event_id: str
    aggregate_type: str
    aggregate_id: str
    sequence: int
    event_type: str
    occurred_at: str
    payload: Mapping[str, Any]
    event_sha256: str
    previous_event_sha256: str | None = None

    def __post_init__(self) -> None:
        _identifier(self.event_id, "event_id")
        _slug(self.aggregate_type, "event_aggregate_type")
        _identifier(self.aggregate_id, "event_aggregate_id")
        _positive_integer(self.sequence, "event_sequence")
        _slug(self.event_type, "event_type")
        _iso_timestamp(self.occurred_at, "event_occurred_at")
        if not isinstance(self.payload, Mapping):
            raise ContractError("engine_event_payload_must_be_object")
        payload = _freeze_json(self.payload)
        object.__setattr__(self, "payload", payload)
        _sha256(self.event_sha256, "event_sha256")
        _sha256(self.previous_event_sha256, "previous_event_sha256", optional=True)
        expected = self.calculate_sha256(
            event_id=self.event_id,
            aggregate_type=self.aggregate_type,
            aggregate_id=self.aggregate_id,
            sequence=self.sequence,
            event_type=self.event_type,
            occurred_at=self.occurred_at,
            payload=payload,
            previous_event_sha256=self.previous_event_sha256,
        )
        if expected != self.event_sha256:
            raise ContractError("engine_event_hash_mismatch")

    @staticmethod
    def calculate_sha256(
        *,
        event_id: str,
        aggregate_type: str,
        aggregate_id: str,
        sequence: int,
        event_type: str,
        occurred_at: str,
        payload: Mapping[str, Any],
        previous_event_sha256: str | None = None,
    ) -> str:
        canonical = {
            "event_id": event_id,
            "aggregate_type": aggregate_type,
            "aggregate_id": aggregate_id,
            "sequence": sequence,
            "event_type": event_type,
            "occurred_at": occurred_at,
            "payload": _plain_json(_freeze_json(payload)),
            "previous_event_sha256": previous_event_sha256,
        }
        return hashlib.sha256(
            json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()


@dataclass(frozen=True)
class ExperimentSpec:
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
class ProviderDescriptor:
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
class AdapterManifest:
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
class CompatibilityCheck:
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
class CompatibilityReport:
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
class ProviderPreflight:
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
class JobHandle:
    job_id: str
    provider_id: str
    state: JobState | str = JobState.QUEUED

    def __post_init__(self) -> None:
        _identifier(self.job_id, "job_id")
        _slug(self.provider_id, "provider_id")
        object.__setattr__(self, "state", JobState.parse(self.state, "job_state"))


@dataclass(frozen=True)
class JobSnapshot:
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
class ProvenanceEdge:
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
class EvaluationMetric:
    name: str
    value: float
    direction: str
    sample_count: int
    evidence_sha256: str | None = None

    def __post_init__(self) -> None:
        _slug(self.name, "evaluation_metric_name")
        _finite_number(self.value, "evaluation_metric_value")
        if self.direction not in {"higher_is_better", "lower_is_better", "informational"}:
            raise ContractError("engine_invalid_metric_direction")
        _positive_integer(self.sample_count, "evaluation_sample_count")
        _sha256(self.evidence_sha256, "evaluation_evidence_sha256", optional=True)


@dataclass(frozen=True)
class EvaluationReport:
    report_id: str
    experiment_id: str
    baseline_model: ModelIdentity
    candidate_adapter_id: str
    decision: EvaluationDecision | str
    metrics: tuple[EvaluationMetric, ...]
    regressions: tuple[str, ...] = ()
    reviewer: str | None = None

    def __post_init__(self) -> None:
        _identifier(self.report_id, "evaluation_report_id")
        _identifier(self.experiment_id, "evaluation_experiment_id")
        _identifier(self.candidate_adapter_id, "evaluation_candidate_adapter_id")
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
        if decision == EvaluationDecision.PROMOTE and (
            not metrics or regressions or any(item.evidence_sha256 is None for item in metrics)
        ):
            raise ContractError("engine_promotion_requires_evidence_metrics_without_regressions")
        if decision == EvaluationDecision.HUMAN_REVIEW and not self.reviewer:
            raise ContractError("engine_human_review_requires_reviewer")


class CancellationToken(Protocol):
    def is_cancelled(self) -> bool: ...

    def raise_if_cancelled(self) -> None: ...


@dataclass(frozen=True)
class ProviderJobContext:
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


__all__ = [
    "ENGINE_CONTRACT_API", "AdapterManifest", "AdapterMethod", "ArtifactRef", "ArtifactStore",
    "AssetDescriptor", "AssetKind", "AssetRevisionRecord", "AssetRevisionRef", "CancellationToken",
    "CanonicalProvenance", "CanonicalSample", "CanonicalSegment",
    "CompatibilityAxis", "CompatibilityCheck", "CompatibilityReport", "ContentModality",
    "CompatibilityStatus", "CompositionProvider", "ContractError", "DatasetRevisionRef",
    "DatasetTransformer", "EvaluationDecision", "EvaluationMetric", "EvaluationProvider",
    "EngineEvent", "EvaluationReport", "ExperimentSpec", "HardwareBudget", "InferenceProvider", "JobHandle",
    "JobSnapshot", "JobState", "ModelIdentity", "ProviderDescriptor", "ProviderJobContext",
    "ProviderKind", "ProviderPreflight", "ProviderReadiness", "ProviderTrust", "ProvenanceEdge",
    "ResourceCoordinator", "TrainingProvider", "TrainingRecipe", "SampleKind", "compare_base_models",
    "validate_job_transition",
]
