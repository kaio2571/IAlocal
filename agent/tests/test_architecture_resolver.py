import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import architecture_resolver as resolver


class ArchitectureResolverTests(unittest.TestCase):
    def test_qwen35_is_detected_as_hybrid_linear_attention_from_metadata(self):
        profile = resolver.resolve_architecture(
            ollama_show={
                "capabilities": ["completion", "vision", "tools"],
                "model_info": {
                    "general.architecture": "qwen3_5",
                    "qwen3_5.block_count": 32,
                    "qwen3_5.full_attention_interval": 4,
                    "qwen3_5.attention.head_count": 16,
                    "qwen3_5.attention.head_count_kv": 4,
                    "qwen3_5.embedding_length": 2560,
                    "qwen3_5.feed_forward_length": 9728,
                    "qwen3_5.attention.key_length": 256,
                    "qwen3_5.vocab_size": 151936,
                    "qwen3_5.context_length": 32768,
                },
            },
            model_details={"family": "qwen3_5"},
        )
        self.assertEqual(profile["architecture_id"], "qwen3_5")
        self.assertEqual(profile["architecture_family"], resolver.FAMILY_LINEAR)
        self.assertEqual(profile["confidence"], "high")
        self.assertEqual(profile["dimensions"]["block_count"], 32)
        self.assertEqual(profile["dimensions"]["embedding_length"], 2560)
        self.assertEqual(profile["dimensions"]["feed_forward_length"], 9728)
        self.assertEqual(profile["dimensions"]["attention_heads"], 16)
        self.assertEqual(profile["dimensions"]["kv_heads"], 4)
        self.assertEqual(profile["dimensions"]["attention_head_dimension"], 256)
        self.assertEqual(profile["dimensions"]["vocabulary_size"], 151936)
        self.assertEqual(profile["dimensions"]["context_length"], 32768)
        self.assertEqual(profile["dimensions"]["full_attention_layers"], 8)
        self.assertEqual(profile["dimensions"]["linear_attention_layers"], 24)
        self.assertTrue(profile["traits"]["linear_attention"])
        self.assertTrue(profile["traits"]["vision_input"])
        self.assertEqual(
            profile["memory_profile"]["kv_strategy"],
            "mixed_linear_state_plus_attention_kv",
        )
        self.assertIn("text_generation", profile["supported_tasks"])
        self.assertIn("vision_chat", profile["supported_tasks"])

    def test_architecture_dimensions_include_hidden_ffn_context_vocab_and_layer_map(self):
        profile = resolver.resolve_architecture(
            ollama_show={
                "capabilities": ["completion"],
                "model_info": {
                    "general.architecture": "llama",
                    "llama.block_count": 32,
                    "llama.embedding_length": 4096,
                    "llama.feed_forward_length": 14336,
                    "llama.context_length": 32768,
                    "llama.vocab_size": 128256,
                    "general.parameter_count": 8000000000,
                    "llama.layer_types": ["full_attention", "full_attention"],
                },
            }
        )
        dimensions = resolver.public_architecture_summary(profile)["dimensions"]
        self.assertEqual(dimensions["block_count"], 32)
        self.assertEqual(dimensions["embedding_length"], 4096)
        self.assertEqual(dimensions["feed_forward_length"], 14336)
        self.assertEqual(dimensions["context_length"], 32768)
        self.assertEqual(dimensions["vocabulary_size"], 128256)
        self.assertEqual(dimensions["parameter_count"], 8000000000)
        self.assertEqual(dimensions["layer_types"], ["full_attention", "full_attention"])

    def test_nemotron_h_mamba_and_moe_are_independent_traits(self):
        profile = resolver.resolve_architecture(
            ollama_show={
                "capabilities": ["completion", "tools"],
                "model_info": {
                    "general.architecture": "nemotron_h",
                    "nemotron_h.block_count": 52,
                    "nemotron_h.expert_count": 128,
                    "nemotron_h.expert_used_count": 6,
                    "nemotron_h.ssm.state_size": 128,
                    "nemotron_h.ssm.conv_kernel": 4,
                    "nemotron_h.attention.head_count": 32,
                    "nemotron_h.attention.head_count_kv": 2,
                },
            }
        )
        self.assertEqual(profile["architecture_family"], resolver.FAMILY_MAMBA_MOE)
        self.assertTrue(profile["traits"]["state_space_or_mamba"])
        self.assertTrue(profile["traits"]["mixture_of_experts"])
        self.assertAlmostEqual(profile["dimensions"]["active_expert_ratio"], 6 / 128, places=4)
        self.assertEqual(
            profile["memory_profile"]["kv_strategy"],
            "recurrent_state_plus_sparse_attention_kv",
        )
        self.assertIn("text_generation", profile["supported_tasks"])

    def test_qwen35_4b_uses_reference_topology_when_optional_keys_are_absent(self):
        profile = resolver.resolve_architecture(
            ollama_show={
                "model_info": {
                    "general.architecture": "qwen3_5",
                    "qwen3_5.block_count": 32,
                    "qwen3_5.embedding_length": 2560,
                    "qwen3_5.attention.head_count": 16,
                    "qwen3_5.attention.head_count_kv": 4,
                }
            }
        )
        self.assertEqual(profile["architecture_family"], resolver.FAMILY_LINEAR)
        self.assertEqual(profile["dimensions"]["full_attention_interval"], 4)
        self.assertEqual(profile["dimensions"]["full_attention_layers"], 8)
        self.assertEqual(profile["dimensions"]["linear_attention_layers"], 24)
        self.assertEqual(profile["dimensions"]["attention_head_dimension"], 256)
        self.assertEqual(profile["dimensions"]["topology_source"], "qwen3_5_4b_reference_config")

    def test_qwen35_4b_reads_actual_head_dimension_from_ollama_metadata(self):
        profile = resolver.resolve_architecture(
            ollama_show={
                "model_info": {
                    "general.architecture": "qwen3_5",
                    "qwen3_5.block_count": 32,
                    "qwen3_5.full_attention_interval": 4,
                    "qwen3_5.embedding_length": 2560,
                    "qwen3_5.attention.head_count": 16,
                    "qwen3_5.attention.head_count_kv": 4,
                    "qwen3_5.attention.key_length": 256,
                }
            }
        )
        self.assertEqual(profile["dimensions"]["attention_head_dimension"], 256)
        self.assertEqual(profile["dimensions"]["topology_source"], "model_metadata")

    def test_nemotron_h_is_hybrid_even_when_optional_attention_counts_are_missing(self):
        profile = resolver.resolve_architecture(
            ollama_show={
                "capabilities": ["completion"],
                "model_info": {
                    "general.architecture": "nemotron_h",
                    "nemotron_h.block_count": 52,
                    "nemotron_h.ssm.state_size": 128,
                    "nemotron_h.ssm.conv_kernel": 4,
                },
            }
        )
        self.assertEqual(profile["architecture_family"], resolver.FAMILY_MAMBA)
        self.assertEqual(
            profile["memory_profile"]["kv_strategy"],
            "recurrent_state_plus_sparse_attention_kv",
        )

    def test_dense_transformer_uses_standard_attention_cache(self):
        profile = resolver.resolve_architecture(
            gguf_header={
                "architecture": "llama",
                "block_count": 32,
                "file_type": 15,
            }
        )
        self.assertEqual(profile["architecture_family"], resolver.FAMILY_DENSE)
        self.assertEqual(profile["confidence"], "high")
        self.assertEqual(profile["memory_profile"]["kv_strategy"], "standard_attention_kv")

    def test_moe_only_architecture_does_not_confuse_active_weights_with_resident_weights(self):
        profile = resolver.resolve_architecture(
            gguf_header={
                "architecture": "mixtral",
                "block_count": 32,
                "expert_count": 8,
                "expert_used_count": 2,
            }
        )
        self.assertEqual(profile["architecture_family"], resolver.FAMILY_MOE)
        self.assertEqual(profile["memory_profile"]["weight_residency"], "expert_aware_residency")
        self.assertIn("não representam o tamanho total", profile["memory_profile"]["warning"])

    def test_huggingface_encoder_config_is_not_routed_as_chat_by_default(self):
        profile = resolver.resolve_architecture(
            hf_config={"model_type": "bert", "architectures": ["BertModel"], "num_hidden_layers": 12}
        )
        self.assertEqual(profile["architecture_family"], resolver.FAMILY_ENCODER)
        self.assertEqual(profile["model_class"], "embedding_or_encoder")
        self.assertNotIn("text_generation", profile["supported_tasks"])

    def test_unknown_architecture_does_not_use_display_name_heuristics(self):
        profile = resolver.resolve_architecture(
            model_details={"name": "qwen3.5:4b", "family": ""}
        )
        self.assertEqual(profile["architecture_id"], "unknown")
        self.assertEqual(profile["architecture_family"], resolver.FAMILY_UNKNOWN)
        self.assertEqual(profile["confidence"], "unknown")
        self.assertEqual(profile["supported_tasks"], [])

    def test_family_only_metadata_is_medium_confidence(self):
        profile = resolver.resolve_architecture(model_details={"family": "qwen3_5"})
        self.assertEqual(profile["architecture_id"], "qwen3_5")
        self.assertEqual(profile["architecture_family"], resolver.FAMILY_LINEAR)
        self.assertEqual(profile["confidence"], "medium")

    def test_execution_path_requires_explicit_backend_evidence(self):
        profile = resolver.resolve_architecture(
            ollama_show={
                "capabilities": ["completion"],
                "model_info": {"general.architecture": "llama", "llama.block_count": 32},
            }
        )
        no_backend = resolver.plan_execution_path(profile, task="text_generation", backends=[])
        self.assertEqual(no_backend["status"], "no_compatible_backend")
        self.assertIsNone(no_backend["selected_backend"])

        unsupported = resolver.plan_execution_path(
            profile,
            task="text_generation",
            backends=[{
                "id": "rustingstrata",
                "available": True,
                "architecture_families": [resolver.FAMILY_MOE],
            }],
        )
        self.assertEqual(unsupported["status"], "no_compatible_backend")

        available = resolver.plan_execution_path(
            profile,
            task="text_generation",
            backends=[{
                "id": "ollama",
                "available": True,
                "architecture_families": [resolver.FAMILY_DENSE],
                "tasks": ["text_generation"],
            }],
        )
        self.assertEqual(available["status"], "candidate_requires_validation")
        self.assertEqual(available["selected_backend"], "ollama")

        validated = resolver.plan_execution_path(
            profile,
            task="text_generation",
            backends=[{
                "id": "llama.cpp",
                "available": True,
                "validated_model": True,
                "tasks": ["text_generation"],
                "priority": 20,
            }],
        )
        self.assertEqual(validated["status"], "selected")
        self.assertEqual(validated["selected_backend"], "llama.cpp")

    def test_unknown_architecture_requires_explicit_validation_or_generic_acceptance(self):
        profile = resolver.resolve_architecture(task_hint="text-generation")
        denied = resolver.plan_execution_path(
            profile,
            task="text_generation",
            backends=[{"id": "custom", "available": True, "tasks": ["text_generation"]}],
        )
        self.assertEqual(denied["status"], "no_compatible_backend")

    def test_diffusion_and_audio_tasks_use_non_decoder_execution_profiles(self):
        diffusion = resolver.resolve_architecture(
            hf_config={"model_type": "flux", "pipeline_tag": "text-to-image"}
        )
        self.assertEqual(diffusion["model_class"], "diffusion_model")
        self.assertEqual(diffusion["architecture_family"], resolver.FAMILY_DIFFUSION)
        self.assertEqual(
            diffusion["memory_profile"]["kv_strategy"],
            "not_applicable_latent_activation_memory",
        )
        self.assertIn("image_generation", diffusion["supported_tasks"])
        diffusion_route = resolver.plan_execution_path(
            diffusion,
            task="image_generation",
            backends=[{
                "id": "comfyui",
                "available": True,
                "validated_model": True,
                "tasks": ["image_generation"],
            }],
        )
        self.assertEqual(diffusion_route["selected_backend"], "comfyui")

        audio = resolver.resolve_architecture(
            hf_config={
                "model_type": "whisper",
                "pipeline_tag": "automatic-speech-recognition",
            }
        )
        self.assertEqual(audio["model_class"], "audio_model")
        self.assertEqual(audio["architecture_family"], resolver.FAMILY_AUDIO)
        self.assertEqual(
            audio["memory_profile"]["kv_strategy"],
            "task_specific_sequence_state",
        )
        self.assertIn("speech_to_text", audio["supported_tasks"])

    def test_embedding_encoder_is_routed_to_embedding_task_not_chat(self):
        profile = resolver.resolve_architecture(
            hf_config={"model_type": "bge", "pipeline_tag": "feature-extraction"}
        )
        self.assertEqual(profile["model_class"], "embedding_or_encoder")
        self.assertIn("embeddings", profile["supported_tasks"])
        self.assertNotIn("text_generation", profile["supported_tasks"])
        route = resolver.plan_execution_path(
            profile,
            task="embeddings",
            backends=[{
                "id": "ollama-embeddings",
                "available": True,
                "validated_model": True,
                "tasks": ["embeddings"],
            }],
        )
        self.assertEqual(route["status"], "selected")
        self.assertEqual(route["selected_backend"], "ollama-embeddings")

    def test_public_summary_is_small_and_json_safe(self):
        profile = resolver.resolve_architecture(
            gguf_header={"architecture": "qwen3next", "block_count": 48, "expert_count": 512, "expert_used_count": 10}
        )
        summary = resolver.public_architecture_summary(profile)
        self.assertEqual(summary["schema_version"], resolver.SCHEMA_VERSION)
        self.assertEqual(summary["architecture_family"], "hybrid_linear_attention_moe")
        self.assertNotIn("tuning_axes", summary)


if __name__ == "__main__":
    unittest.main()
