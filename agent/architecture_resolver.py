"""Architecture-aware model identification and execution-path planning.

The resolver is metadata-first and deliberately does not execute model code,
infer support from display names, or silently change an inference backend.
Unknown architectures remain routable only through an explicitly available
backend and are marked as requiring validation.
"""
from __future__ import annotations

import re
from typing import Any

SCHEMA_VERSION = 1

# Structural compute families. Modalities and task types are separate axes.
FAMILY_DENSE = "dense_transformer"
FAMILY_MOE = "moe_transformer"
FAMILY_LINEAR = "hybrid_linear_attention"
FAMILY_MAMBA = "hybrid_mamba_transformer"
FAMILY_MAMBA_MOE = "hybrid_mamba_moe"
FAMILY_STATE_SPACE = "state_space"
FAMILY_ENCODER = "encoder_transformer"
FAMILY_ENCODER_DECODER = "encoder_decoder_transformer"
FAMILY_DIFFUSION = "diffusion"
FAMILY_AUDIO = "audio_sequence"
FAMILY_VIDEO = "video_sequence"
FAMILY_UNKNOWN = "unknown"

_TASK_ALIASES = {
    "text-generation": "text_generation",
    "text-generation-inference": "text_generation",
    "conversational": "text_generation",
    "feature-extraction": "embeddings",
    "sentence-similarity": "embeddings",
    "text-embedding": "embeddings",
    "image-text-to-text": "vision_chat",
    "visual-question-answering": "vision_chat",
    "image-to-text": "vision_chat",
    "automatic-speech-recognition": "speech_to_text",
    "audio-to-text": "speech_to_text",
    "text-to-speech": "text_to_speech",
    "text-to-audio": "audio_generation",
    "audio-to-audio": "audio_generation",
    "text-to-image": "image_generation",
    "image-to-image": "image_generation",
    "text-to-video": "video_generation",
    "image-to-video": "video_generation",
    "reranking": "reranking",
    "text-ranking": "reranking",
}

_ENCODER_ARCHITECTURES = {
    "bert", "nomic-bert", "jina-bert-v2", "modernbert", "modern_bert",
    "bge", "gte", "e5", "snowflake-arctic-embed",
}
_ENCODER_DECODER_ARCHITECTURES = {"t5", "mt5", "flan-t5", "bart", "mbart"}
_SSM_MARKERS = (
    ".ssm.state_size", ".ssm.inner_size", ".ssm.conv_kernel",
    ".ssm.time_step_rank", "mamba", "rwkv", "falcon_h1", "jamba",
    "nemotron_h",
)
_LINEAR_MARKERS = (
    "gated_deltanet", "linear_attention", "linear_attn",
    "qwen3next", "qwen3_5", "qwen3.5",
)
_DIFFUSION_MARKERS = ("diffusion", "stable-diffusion", "sdxl", "flux", "dit")
_AUDIO_MARKERS = ("whisper", "audio", "speech", "parler", "encodec", "vits", "xtts")
_VIDEO_MARKERS = ("video", "wan", "hunyuanvideo", "cogvideo", "ltx")


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _clean_identifier(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9._-]+", "_", value)
    return value[:128]


def _positive_int(*values: Any) -> int | None:
    for value in values:
        if isinstance(value, bool):
            continue
        if isinstance(value, int) and value > 0:
            return value
        if isinstance(value, str) and value.isdigit() and int(value) > 0:
            return int(value)
    return None


def _contains(value: str, markers: tuple[str, ...]) -> bool:
    lowered = value.lower()
    return any(marker in lowered for marker in markers)


def _model_info(show: dict[str, Any]) -> dict[str, Any]:
    return _mapping(show.get("model_info"))


def _select_config(hf_config: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    text_config = _mapping(hf_config.get("text_config"))
    config = text_config if text_config else hf_config
    return config, _mapping(hf_config.get("vision_config"))


def _metadata_value(
    name: str,
    architecture: str,
    sources: list[dict[str, Any]],
    aliases: tuple[str, ...] = (),
) -> Any:
    keys = (name, architecture + "." + name if architecture else "") + aliases
    for source in sources:
        for key in keys:
            if key and key in source and source[key] is not None:
                return source[key]
    return None


def _normalise_capabilities(show: dict[str, Any], model_details: dict[str, Any]) -> set[str]:
    raw = show.get("capabilities")
    values = set()
    if isinstance(raw, list):
        values.update(str(item).strip().lower() for item in raw if isinstance(item, str))
    for key in ("capabilities", "tasks", "modalities"):
        candidate = model_details.get(key)
        if isinstance(candidate, (list, tuple, set)):
            values.update(str(item).strip().lower() for item in candidate if isinstance(item, str))
        elif isinstance(candidate, str):
            values.add(candidate.strip().lower())
    return values


def resolve_architecture(
    *,
    ollama_show: dict[str, Any] | None = None,
    gguf_header: dict[str, Any] | None = None,
    hf_config: dict[str, Any] | None = None,
    model_details: dict[str, Any] | None = None,
    task_hint: str | None = None,
) -> dict[str, Any]:
    """Identify model structure from local metadata; never trust a model display name."""
    show = _mapping(ollama_show)
    header = _mapping(gguf_header)
    details = _mapping(model_details)
    config_root = _mapping(hf_config)
    config, vision_config = _select_config(config_root)
    info = _model_info(show)
    model_details_nested = _mapping(details.get("details"))

    architecture = (
        _clean_identifier(header.get("architecture"))
        or _clean_identifier(info.get("general.architecture"))
        or _clean_identifier(config.get("model_type"))
        or _clean_identifier(details.get("architecture"))
        or _clean_identifier(model_details_nested.get("family"))
        or _clean_identifier(details.get("family"))
    )
    sources = [header, _mapping(header.get("metadata")), info, config, config_root, details, model_details_nested]
    capabilities = _normalise_capabilities(show, details)
    architecture_text = " ".join(
        part for part in (architecture, str(config_root.get("architectures") or "")) if part
    ).lower()

    block_count = _positive_int(
        _metadata_value("block_count", architecture, sources),
        config.get("num_hidden_layers"),
        config.get("n_layer"),
    )
    expert_count = _positive_int(
        _metadata_value("expert_count", architecture, sources),
        config.get("num_local_experts"),
        config.get("n_routed_experts"),
    )
    experts_per_token = _positive_int(
        _metadata_value("expert_used_count", architecture, sources),
        config.get("num_experts_per_tok"),
        config.get("num_experts_per_token"),
        config.get("top_k"),
    )
    kv_heads = _positive_int(
        _metadata_value("attention.head_count_kv", architecture, sources),
        config.get("num_key_value_heads"),
        config.get("num_kv_heads"),
    )
    attention_heads = _positive_int(
        _metadata_value("attention.head_count", architecture, sources),
        config.get("num_attention_heads"),
        config.get("n_head"),
    )
    attention_head_dimension = _positive_int(
        _metadata_value(
            "attention.key_length", architecture, sources,
            ("attention.head_dimension", "attention.head_dim", "head_dim"),
        ),
        config.get("head_dim"),
        config.get("attention_head_dim"),
    )
    full_attention_interval = _positive_int(
        _metadata_value("full_attention_interval", architecture, sources),
        config.get("full_attention_interval"),
    )
    embedding_length = _positive_int(
        _metadata_value("embedding_length", architecture, sources),
        config.get("hidden_size"),
        config.get("d_model"),
    )
    feed_forward_length = _positive_int(
        _metadata_value("feed_forward_length", architecture, sources,
                        ("ffn_length", "intermediate_size", "mlp_hidden_size", "ffn_dim")),
        config.get("intermediate_size"), config.get("ffn_dim"), config.get("mlp_hidden_size"),
    )
    vocabulary_size = _positive_int(
        _metadata_value("vocab_size", architecture, sources, ("tokenizer.ggml.vocab_size",)),
        config.get("vocab_size"),
    )
    context_length = _positive_int(
        _metadata_value("context_length", architecture, sources,
                        ("n_ctx", "max_position_embeddings", "max_sequence_length")),
        config.get("max_position_embeddings"), config.get("max_sequence_length"),
    )
    parameter_count = _positive_int(
        _metadata_value("parameter_count", architecture, sources, ("general.parameter_count",)),
        config.get("num_parameters"),
    )
    topology_source = "model_metadata"
    # Validated Qwen3.5-4B reference topology. The preset is applied only when
    # the complete architecture dimensions match the official 4B config;
    # it is not inferred from a model display name.
    if (
        architecture in {"qwen3_5", "qwen3_5_text"}
        and block_count == 32
        and embedding_length == 2560
        and attention_heads == 16
        and kv_heads == 4
    ):
        preset_applied = False
        if full_attention_interval is None:
            full_attention_interval = 4
            preset_applied = True
        if attention_head_dimension is None:
            attention_head_dimension = 256
            preset_applied = True
        if preset_applied:
            topology_source = "qwen3_5_4b_reference_config"
    layer_types = _metadata_value("layer_types", architecture, sources, ("layers_block_type",))
    if not isinstance(layer_types, list):
        layer_types = config.get("layer_types") if isinstance(config.get("layer_types"), list) else None
    layer_types = (
        [str(item).strip().lower()[:48] for item in layer_types[:512] if isinstance(item, str) and item.strip()]
        if isinstance(layer_types, list) else None
    )

    metadata_keys = " ".join(str(key).lower() for source in sources for key in source.keys())
    has_ssm = _contains(architecture_text + " " + metadata_keys, _SSM_MARKERS)
    has_linear_attention = _contains(architecture_text + " " + metadata_keys, _LINEAR_MARKERS)
    has_moe = bool(expert_count and experts_per_token and experts_per_token <= expert_count)
    if expert_count and not experts_per_token:
        # Presence of an expert bank is enough to identify MoE structure; the
        # active-expert count remains unknown and is not fabricated.
        has_moe = True

    full_attention_layers = None
    linear_attention_layers = None
    if layer_types and block_count:
        full_types = {"attention", "full_attention", "self_attention", "attn", "full_attn"}
        full_attention_layers = sum(
            1 for item in layer_types
            if isinstance(item, str) and item.strip().lower() in full_types
        )
        if full_attention_layers > 0:
            linear_attention_layers = max(0, block_count - full_attention_layers)
    elif block_count and full_attention_interval:
        full_attention_layers = max(1, block_count // full_attention_interval)
        linear_attention_layers = max(0, block_count - full_attention_layers)

    if has_ssm and has_moe:
        family = FAMILY_MAMBA_MOE
    elif has_ssm and (
        attention_heads or kv_heads or architecture in {"nemotron_h", "jamba", "falcon_h1"}
    ):
        family = FAMILY_MAMBA
    elif has_ssm:
        family = FAMILY_STATE_SPACE
    elif has_linear_attention and has_moe:
        family = "hybrid_linear_attention_moe"
    elif has_linear_attention:
        family = FAMILY_LINEAR
    elif has_moe:
        family = FAMILY_MOE
    elif architecture in _ENCODER_DECODER_ARCHITECTURES:
        family = FAMILY_ENCODER_DECODER
    elif architecture in _ENCODER_ARCHITECTURES or any(
        marker in architecture for marker in ("bert", "embed", "rerank")
    ):
        family = FAMILY_ENCODER
    elif architecture:
        family = FAMILY_DENSE
    else:
        family = FAMILY_UNKNOWN

    declared_tasks: set[str] = set()
    pipeline_tag = str(config_root.get("pipeline_tag") or details.get("pipeline_tag") or "").lower()
    if pipeline_tag in _TASK_ALIASES:
        declared_tasks.add(_TASK_ALIASES[pipeline_tag])
    for capability in capabilities:
        if capability in {"completion", "generate", "text-generation"}:
            declared_tasks.add("text_generation")
        elif capability in {"embedding", "embeddings"}:
            declared_tasks.add("embeddings")
        elif capability in {"vision", "image"}:
            declared_tasks.add("vision_chat")
        elif capability in {"audio", "speech"}:
            declared_tasks.update({"speech_to_text", "text_to_speech"})
        elif capability in {"tools", "tool_use"}:
            declared_tasks.add("tool_calling")
        elif capability in _TASK_ALIASES:
            declared_tasks.add(_TASK_ALIASES[capability])
        elif capability in {"text_generation", "embeddings", "vision_chat", "reranking",
                             "image_generation", "speech_to_text", "text_to_speech",
                             "audio_generation", "video_generation", "tool_calling"}:
            declared_tasks.add(capability)
    if task_hint and task_hint in _TASK_ALIASES:
        declared_tasks.add(_TASK_ALIASES[task_hint])
    if not declared_tasks and family not in {FAMILY_UNKNOWN, FAMILY_ENCODER}:
        declared_tasks.add("text_generation")

    vision_declared = (
        bool(vision_config)
        or bool(config.get("vision_config"))
        or "vision" in capabilities
        or "image" in capabilities
        or "vision_tower" in metadata_keys
        or "vision_encoder" in metadata_keys
    )
    audio_declared = (
        "audio" in capabilities or "speech" in capabilities
        or _contains(architecture_text, _AUDIO_MARKERS)
    )
    video_declared = "video" in capabilities or _contains(architecture_text, _VIDEO_MARKERS)
    if not video_declared and _contains(pipeline_tag, _VIDEO_MARKERS):
        video_declared = True
    diffusion_declared = (
        _contains(architecture_text, _DIFFUSION_MARKERS)
        or _TASK_ALIASES.get(pipeline_tag) == "image_generation"
    )

    if diffusion_declared:
        model_class = "diffusion_model"
        declared_tasks.add("image_generation")
    elif video_declared:
        model_class = "video_model"
        declared_tasks.add("video_generation")
    elif audio_declared:
        model_class = "audio_model"
    elif vision_declared:
        model_class = "vision_language_model"
        declared_tasks.add("vision_chat")
    elif "reranking" in declared_tasks:
        model_class = "reranker"
    elif "embeddings" in declared_tasks or family == FAMILY_ENCODER:
        model_class = "embedding_or_encoder"
    elif declared_tasks:
        model_class = "causal_language_model"
    else:
        model_class = "unknown"

    if model_class == "diffusion_model":
        family = FAMILY_DIFFUSION
    elif model_class == "audio_model":
        family = FAMILY_AUDIO
    elif model_class == "video_model":
        family = FAMILY_VIDEO

    if model_class == "diffusion_model":
        kv_strategy = "not_applicable_latent_activation_memory"
    elif model_class in {"audio_model", "video_model"}:
        kv_strategy = "task_specific_sequence_state"
    elif family in {FAMILY_LINEAR, "hybrid_linear_attention_moe"}:
        kv_strategy = "mixed_linear_state_plus_attention_kv"
    elif family in {FAMILY_MAMBA, FAMILY_MAMBA_MOE}:
        kv_strategy = "recurrent_state_plus_sparse_attention_kv"
    elif family == FAMILY_STATE_SPACE:
        kv_strategy = "recurrent_state_no_standard_kv"
    elif family in {FAMILY_DENSE, FAMILY_MOE}:
        kv_strategy = "standard_attention_kv"
    elif family in {FAMILY_ENCODER, FAMILY_ENCODER_DECODER}:
        kv_strategy = "encoder_activation_memory"
    else:
        kv_strategy = "unknown_backend_managed"

    if family in {FAMILY_MOE, FAMILY_MAMBA_MOE, "hybrid_linear_attention_moe"}:
        weight_strategy = "expert_aware_residency"
    elif family == FAMILY_UNKNOWN:
        weight_strategy = "backend_managed_unknown"
    else:
        weight_strategy = "layerwise_weight_offload"

    source = (
        "gguf_header" if header.get("architecture")
        else "ollama_model_info" if info.get("general.architecture")
        else "huggingface_config" if config.get("model_type")
        else "model_family_metadata" if details.get("family") or model_details_nested.get("family") or details.get("architecture")
        else "unknown"
    )
    confidence = "high" if source in {"gguf_header", "ollama_model_info", "huggingface_config"} else (
        "medium" if source == "model_family_metadata" else "unknown"
    )
    active_expert_ratio = (
        round(experts_per_token / expert_count, 4)
        if expert_count and experts_per_token and experts_per_token <= expert_count else None
    )

    return {
        "schema_version": SCHEMA_VERSION,
        "architecture_id": architecture or "unknown",
        "architecture_family": family,
        "model_class": model_class,
        "confidence": confidence,
        "detected_from": source,
        "traits": {
            "mixture_of_experts": has_moe,
            "state_space_or_mamba": has_ssm,
            "linear_attention": has_linear_attention,
            "vision_input": vision_declared,
            "audio": audio_declared,
            "video": video_declared,
            "diffusion": diffusion_declared,
        },
        "dimensions": {
            "block_count": block_count,
            "embedding_length": embedding_length,
            "feed_forward_length": feed_forward_length,
            "vocabulary_size": vocabulary_size,
            "context_length": context_length,
            "parameter_count": parameter_count,
            "layer_types": layer_types,
            "expert_count": expert_count,
            "experts_per_token": experts_per_token,
            "active_expert_ratio": active_expert_ratio,
            "attention_heads": attention_heads,
            "kv_heads": kv_heads,
            "attention_head_dimension": attention_head_dimension,
            "full_attention_interval": full_attention_interval,
            "topology_source": topology_source,
            "full_attention_layers": full_attention_layers,
            "linear_attention_layers": linear_attention_layers,
        },
        "memory_profile": {
            "kv_strategy": kv_strategy,
            "weight_residency": weight_strategy,
            "warning": (
                "Parâmetros ativos do MoE não representam o tamanho total dos pesos residentes."
                if has_moe else None
            ),
        },
        "supported_tasks": sorted(declared_tasks),
        "tuning_axes": _tuning_axes(family, model_class),
    }


def _tuning_axes(family: str, model_class: str) -> dict[str, list[str]]:
    """Expose architecture-relevant knobs without assigning unsafe values."""
    common = ["gpu_layer_placement", "cpu_thread_count", "num_batch", "num_ctx"]
    if family in {FAMILY_DENSE, FAMILY_MOE}:
        return {
            "safe_to_benchmark": common + ["kv_cache_precision", "flash_attention"],
            "requires_backend_proof": ["flash_attention", "kv_cache_precision", "gpu_layer_placement"],
        }
    if family in {FAMILY_LINEAR, "hybrid_linear_attention_moe", FAMILY_MAMBA, FAMILY_MAMBA_MOE}:
        return {
            "safe_to_benchmark": common + ["attention_layer_map", "recurrent_state_memory"],
            "requires_backend_proof": ["attention_layer_map", "recurrent_state_memory", "kv_cache_precision"],
        }
    if family == FAMILY_STATE_SPACE:
        return {
            "safe_to_benchmark": common + ["recurrent_state_memory", "state_cache_layout"],
            "requires_backend_proof": ["recurrent_state_memory", "state_cache_layout"],
        }
    if model_class == "diffusion_model":
        return {
            "safe_to_benchmark": ["resolution", "batch_size", "steps", "vae_tiling", "attention_backend"],
            "requires_backend_proof": ["attention_backend", "vae_tiling"],
        }
    if model_class in {"audio_model", "video_model"}:
        return {
            "safe_to_benchmark": ["batch_size", "chunk_size", "sequence_length", "precision"],
            "requires_backend_proof": ["precision", "chunk_size"],
        }
    return {
        "safe_to_benchmark": common,
        "requires_backend_proof": ["gpu_layer_placement", "num_batch"],
    }


def plan_execution_path(
    architecture: dict[str, Any],
    *,
    task: str,
    backends: list[dict[str, Any]],
) -> dict[str, Any]:
    """Choose only from caller-supplied backend facts; never invent backend support."""
    if not isinstance(architecture, dict) or not isinstance(backends, list):
        raise ValueError("invalid_execution_route_input")
    profile_family = str(architecture.get("architecture_family") or FAMILY_UNKNOWN)
    profile_id = str(architecture.get("architecture_id") or "unknown")
    supported_tasks = set(architecture.get("supported_tasks") or [])
    task = str(task or "").strip().lower()
    if task not in {"text_generation", "vision_chat", "embeddings", "reranking",
                    "image_generation", "speech_to_text", "text_to_speech",
                    "audio_generation", "video_generation", "tool_calling"}:
        raise ValueError("unsupported_inference_task")
    if task not in supported_tasks:
        return {
            "status": "task_not_declared",
            "task": task,
            "selected_backend": None,
            "candidates": [],
            "reason": "model_metadata_does_not_declare_requested_task",
        }

    candidates: list[dict[str, Any]] = []
    for item in backends:
        if not isinstance(item, dict):
            continue
        backend_id = _clean_identifier(item.get("id"))
        if not backend_id or item.get("available") is not True:
            continue
        tasks = item.get("tasks")
        if isinstance(tasks, list) and task not in tasks:
            continue
        architecture_ids = item.get("architectures")
        families = item.get("architecture_families")
        exact_match = isinstance(architecture_ids, list) and profile_id in architecture_ids
        family_match = isinstance(families, list) and profile_family in families
        explicitly_validated = item.get("validated_model") is True
        accepts_generic = item.get("accepts_unknown_architecture") is True
        if architecture_ids is not None or families is not None:
            if not (exact_match or family_match or explicitly_validated):
                continue
        elif profile_family == FAMILY_UNKNOWN and not (explicitly_validated or accepts_generic):
            continue
        candidates.append({
            "backend": backend_id,
            "status": "validated" if explicitly_validated else "available_unverified",
            "architecture_match": "exact" if exact_match else "family" if family_match else (
                "model_smoke_test" if explicitly_validated else "generic"
            ),
            "priority": int(item.get("priority") or 100),
        })

    candidates.sort(key=lambda item: (item["priority"], item["backend"]))
    selected = candidates[0] if candidates else None
    return {
        "status": "selected" if selected and selected["status"] == "validated" else (
            "candidate_requires_validation" if selected else "no_compatible_backend"
        ),
        "task": task,
        "selected_backend": selected["backend"] if selected else None,
        "candidates": candidates,
        "reason": "validated_backend_selected" if selected and selected["status"] == "validated" else (
            "backend_available_but_not_smoke_tested" if selected else "no_backend_declared_for_architecture_and_task"
        ),
    }


def public_architecture_summary(profile: dict[str, Any]) -> dict[str, Any]:
    """Return a small stable subset suitable for the model inventory and telemetry."""
    dimensions = _mapping(profile.get("dimensions"))
    memory = _mapping(profile.get("memory_profile"))
    traits = _mapping(profile.get("traits"))
    return {
        "schema_version": int(profile.get("schema_version") or SCHEMA_VERSION),
        "architecture_id": str(profile.get("architecture_id") or "unknown"),
        "architecture_family": str(profile.get("architecture_family") or FAMILY_UNKNOWN),
        "model_class": str(profile.get("model_class") or "unknown"),
        "confidence": str(profile.get("confidence") or "unknown"),
        "detected_from": str(profile.get("detected_from") or "unknown"),
        "traits": {
            key: bool(traits.get(key))
            for key in ("mixture_of_experts", "state_space_or_mamba", "linear_attention",
                        "vision_input", "audio", "video", "diffusion")
        },
        "dimensions": {
            key: dimensions.get(key)
            for key in ("block_count", "embedding_length", "feed_forward_length",
                        "vocabulary_size", "context_length", "parameter_count", "layer_types",
                        "expert_count", "experts_per_token", "attention_heads", "kv_heads",
                        "attention_head_dimension", "full_attention_interval",
                        "full_attention_layers", "linear_attention_layers", "topology_source")
        },
        "memory_profile": {
            "kv_strategy": str(memory.get("kv_strategy") or "unknown_backend_managed"),
            "weight_residency": str(memory.get("weight_residency") or "backend_managed_unknown"),
        },
        "supported_tasks": list(profile.get("supported_tasks") or []),
    }
