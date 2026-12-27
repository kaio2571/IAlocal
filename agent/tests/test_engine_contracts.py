from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import MappingProxyType

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import engine_contracts as contracts


SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64


def artifact_ref(digest: str = SHA_A) -> contracts.ArtifactRef:
    return contracts.ArtifactRef(
        asset_id="adapter-weights",
        revision="r1",
        sha256=digest,
        size_bytes=1024,
        media_type="application/octet-stream",
        object_key=f"sha256/{digest[:2]}/{digest}",
    )


def model_identity(
    *,
    model_id: str = "qwen3-1.7b",
    revision: str = "revision-1",
    tokenizer_sha256: str | None = SHA_B,
    weights_sha256: str | None = SHA_C,
) -> contracts.ModelIdentity:
    return contracts.ModelIdentity(
        model_id=model_id,
        revision=revision,
        architecture="qwen3",
        config_sha256=SHA_A,
        tokenizer_sha256=tokenizer_sha256,
        weights_sha256=weights_sha256,
    )


def dataset_ref() -> contracts.DatasetRevisionRef:
    return contracts.DatasetRevisionRef(
        dataset_id="dataset-python",
        revision="rev-001",
        schema_version=1,
        content_sha256=SHA_A,
        split_sha256={"train": SHA_A, "validation": SHA_B, "test": SHA_C},
        task_types=("chat_sft",),
    )


def training_recipe(method: str = "lora", quantization: str | None = None) -> contracts.TrainingRecipe:
    return contracts.TrainingRecipe(
        method=method,
        sequence_length=512,
        micro_batch_size=1,
        gradient_accumulation_steps=4,
        epochs=1,
        learning_rate=0.0002,
        precision="fp16",
        target_modules=("q_proj", "v_proj"),
        rank=8 if method in {"lora", "qlora", "dora", "adalora"} else None,
        alpha=16 if method in {"lora", "qlora", "dora", "adalora"} else None,
        quantization=quantization,
    )


def hardware_budget(vram: int = 0) -> contracts.HardwareBudget:
    return contracts.HardwareBudget(
        max_ram_bytes=8 * 1024**3,
        max_vram_bytes=vram,
        max_cpu_threads=4,
        device_targets=("gfx1010",),
        max_temperature_celsius=88,
        inference_policy="never_disrupt",
    )


def provenance() -> contracts.CanonicalProvenance:
    return contracts.CanonicalProvenance(
        source_asset_id="source-docs",
        source_record_id="record-0001",
        source_sha256=SHA_A,
        importer_provider_id="builtin_jsonl",
    )


class CoreRecordTests(unittest.TestCase):
    def test_artifact_ref_enforces_content_addressed_key(self):
        ref = artifact_ref()
        self.assertEqual(ref.object_key, "sha256/aa/" + SHA_A)
        with self.assertRaisesRegex(contracts.ContractError, "object_key"):
            contracts.ArtifactRef(
                asset_id="adapter-weights",
                revision="r1",
                sha256=SHA_A,
                size_bytes=1024,
                media_type="application/octet-stream",
                object_key="../../outside",
            )

    def test_artifact_ref_rejects_malformed_digest(self):
        with self.assertRaisesRegex(contracts.ContractError, "sha256"):
            contracts.ArtifactRef(
                asset_id="adapter-weights",
                revision="r1",
                sha256="not-a-hash",
                size_bytes=10,
                media_type="application/octet-stream",
                object_key="sha256/no/not-a-hash",
            )

    def test_dataset_revision_requires_train_split_and_valid_hashes(self):
        with self.assertRaisesRegex(contracts.ContractError, "train_split"):
            contracts.DatasetRevisionRef(
                dataset_id="dataset-a",
                revision="r1",
                schema_version=1,
                content_sha256=SHA_A,
                split_sha256={"test": SHA_B},
            )
        with self.assertRaisesRegex(contracts.ContractError, "sha256"):
            contracts.DatasetRevisionRef(
                dataset_id="dataset-a",
                revision="r1",
                schema_version=1,
                content_sha256=SHA_A,
                split_sha256={"train": "invalid"},
            )

    def test_dataset_revision_copies_and_freezes_split_map(self):
        splits = {"train": SHA_A}
        ref = contracts.DatasetRevisionRef(
            dataset_id="dataset-a",
            revision="r1",
            schema_version=1,
            content_sha256=SHA_A,
            split_sha256=splits,
        )
        splits["train"] = SHA_B
        self.assertEqual(ref.split_sha256["train"], SHA_A)
        self.assertIsInstance(ref.split_sha256, MappingProxyType)
        with self.assertRaises(TypeError):
            ref.split_sha256["train"] = SHA_B

    def test_training_recipe_requires_rank_and_alpha_for_lora(self):
        with self.assertRaisesRegex(contracts.ContractError, "adapter_rank"):
            contracts.TrainingRecipe(
                method="lora",
                sequence_length=512,
                micro_batch_size=1,
                gradient_accumulation_steps=1,
                epochs=1,
                learning_rate=0.0001,
                precision="fp16",
                target_modules=("q_proj",),
            )

    def test_qlora_requires_4bit_quantization(self):
        with self.assertRaisesRegex(contracts.ContractError, "qlora_requires"):
            training_recipe("qlora", "int8")
        self.assertEqual(training_recipe("qlora", "nf4").method, contracts.AdapterMethod.QLORA)

    def test_hardware_budget_allows_explicit_cpu_only_vram_budget(self):
        self.assertEqual(hardware_budget(vram=0).max_vram_bytes, 0)
        with self.assertRaisesRegex(contracts.ContractError, "max_cpu_threads"):
            contracts.HardwareBudget(1024, 1024, 0)

    def test_experiment_spec_requires_resolved_typed_inputs(self):
        spec = contracts.ExperimentSpec(
            experiment_id="exp-001",
            project_id="project-001",
            base_model=model_identity(),
            dataset=dataset_ref(),
            recipe=training_recipe(),
            training_provider_id="transformers_peft",
            hardware_budget=hardware_budget(),
            evaluation_profile_id="eval-default",
            seed=42,
        )
        self.assertEqual(spec.seed, 42)
        with self.assertRaisesRegex(contracts.ContractError, "dataset_revision_required"):
            contracts.ExperimentSpec(
                experiment_id="exp-002",
                project_id="project-001",
                base_model=model_identity(),
                dataset={},
                recipe=training_recipe(),
                training_provider_id="transformers_peft",
                hardware_budget=hardware_budget(),
                evaluation_profile_id="eval-default",
                seed=42,
            )

    def test_adapter_manifest_requires_base_dataset_and_artifact(self):
        manifest = contracts.AdapterManifest(
            adapter_id="adapter-code",
            revision="r1",
            method="lora",
            format="peft_safetensors",
            base_model=model_identity(),
            weights=artifact_ref(),
            dataset=dataset_ref(),
            recipe_sha256=SHA_B,
            target_modules=("q_proj", "v_proj"),
            rank=8,
            alpha=16,
            framework_versions={"peft": "0.18.0"},
        )
        self.assertEqual(manifest.method, contracts.AdapterMethod.LORA)
        self.assertEqual(manifest.framework_versions["peft"], "0.18.0")
        with self.assertRaisesRegex(contracts.ContractError, "adapter_qlora_requires_4bit"):
            contracts.AdapterManifest(
                adapter_id="adapter-qlora-invalid",
                revision="r1",
                method="qlora",
                format="peft_safetensors",
                base_model=model_identity(),
                weights=artifact_ref(),
                dataset=dataset_ref(),
                recipe_sha256=SHA_B,
                target_modules=("q_proj",),
                rank=8,
                alpha=16,
            )
        qlora = contracts.AdapterManifest(
            adapter_id="adapter-qlora",
            revision="r1",
            method="qlora",
            format="peft_safetensors",
            base_model=model_identity(),
            weights=artifact_ref(),
            dataset=dataset_ref(),
            recipe_sha256=SHA_B,
            target_modules=("q_proj",),
            rank=8,
            alpha=16,
            quantization="nf4",
            precision="fp16",
        )
        self.assertEqual(qlora.quantization, "nf4")
        with self.assertRaises(TypeError):
            manifest.framework_versions["peft"] = "changed"

    def test_provider_validated_state_requires_evidence(self):
        with self.assertRaisesRegex(contracts.ContractError, "requires_evidence"):
            contracts.ProviderDescriptor(
                provider_id="test_backend",
                api_version="1",
                kind="training",
                version="1.0",
                readiness="validated",
                trust="builtin",
            )
        descriptor = contracts.ProviderDescriptor(
            provider_id="test_backend",
            api_version="1",
            kind="training",
            version="1.0",
            readiness="validated",
            trust="builtin",
            evidence_ids=("probe-001",),
        )
        self.assertEqual(descriptor.readiness, contracts.ProviderReadiness.VALIDATED)

    def test_untrusted_provider_cannot_claim_validated(self):
        with self.assertRaisesRegex(contracts.ContractError, "untrusted_provider"):
            contracts.ProviderDescriptor(
                provider_id="user_backend",
                api_version="1",
                kind="training",
                version="1.0",
                readiness="validated",
                trust="untrusted",
                evidence_ids=("probe-001",),
            )

    def test_provider_preflight_acceptance_requires_validated_provider(self):
        with self.assertRaisesRegex(contracts.ContractError, "preflight_acceptance"):
            contracts.ProviderPreflight(accepted=True, readiness="candidate")
        with self.assertRaisesRegex(contracts.ContractError, "preflight_acceptance"):
            contracts.ProviderPreflight(accepted=True, readiness="validated")
        accepted = contracts.ProviderPreflight(
            accepted=True,
            readiness="validated",
            evidence_ids=("probe-001",),
            resource_estimate={"vram_bytes": 1024},
        )
        self.assertTrue(accepted.accepted)
        rejected = contracts.ProviderPreflight(
            accepted=False,
            readiness="candidate",
            blockers=("kernel_probe_not_run",),
        )
        self.assertFalse(rejected.accepted)

    def test_job_snapshot_rejects_progress_outside_zero_to_one(self):
        with self.assertRaisesRegex(contracts.ContractError, "progress"):
            contracts.JobSnapshot(job_id="job-001", state="running", progress=1.1)

    def test_job_state_machine_allows_expected_training_path(self):
        path = [
            ("draft", "queued"),
            ("queued", "preflight"),
            ("preflight", "running"),
            ("running", "checkpointing"),
            ("checkpointing", "running"),
            ("running", "succeeded"),
        ]
        for current, target in path:
            with self.subTest(current=current, target=target):
                self.assertEqual(
                    contracts.validate_job_transition(current, target),
                    (contracts.JobState(current), contracts.JobState(target)),
                )

    def test_job_state_machine_rejects_terminal_restarts(self):
        with self.assertRaisesRegex(contracts.ContractError, "invalid_job_transition"):
            contracts.validate_job_transition("succeeded", "running")
        with self.assertRaisesRegex(contracts.ContractError, "invalid_job_transition"):
            contracts.validate_job_transition("cancelled", "queued")

    def test_asset_revision_records_pin_artifacts_and_parent_revisions(self):
        source = contracts.AssetRevisionRef("source-docs", "rev-1", SHA_A)
        derived = contracts.AssetRevisionRef("dataset-canonical", "rev-2", SHA_B)
        record = contracts.AssetRevisionRecord(
            ref=derived,
            artifacts=(artifact_ref(),),
            created_at="2026-12-27T12:00:00+00:00",
            parent_revisions=(source,),
            metadata={"transform": "normalize-chat"},
        )
        self.assertEqual(record.parent_revisions[0].revision, "rev-1")
        with self.assertRaisesRegex(contracts.ContractError, "self_parent"):
            contracts.AssetRevisionRecord(
                ref=derived,
                artifacts=(artifact_ref(),),
                created_at="2026-12-27T12:00:00+00:00",
                parent_revisions=(derived,),
            )

    def test_provenance_edges_link_exact_asset_revisions(self):
        source = contracts.AssetRevisionRef("source-docs", "rev-1", SHA_A)
        target = contracts.AssetRevisionRef("dataset-canonical", "rev-2", SHA_B)
        edge = contracts.ProvenanceEdge(source=source, target=target, relation="derived_from")
        self.assertEqual(edge.source.revision, "rev-1")
        with self.assertRaisesRegex(contracts.ContractError, "self_edge"):
            contracts.ProvenanceEdge(source=source, target=source, relation="derived_from")

    def test_experiment_event_hash_chain_detects_tampering(self):
        first_fields = {
            "event_id": "event-001",
            "aggregate_type": "experiment",
            "aggregate_id": "exp-001",
            "sequence": 1,
            "event_type": "experiment_created",
            "occurred_at": "2026-12-27T12:00:00+00:00",
            "payload": {"project_id": "project-001", "seed": 42},
        }
        first_hash = contracts.EngineEvent.calculate_sha256(**first_fields)
        first = contracts.EngineEvent(**first_fields, event_sha256=first_hash)
        self.assertEqual(first.event_sha256, first_hash)
        with self.assertRaisesRegex(contracts.ContractError, "event_hash_mismatch"):
            tampered_fields = dict(first_fields)
            tampered_fields["payload"] = {"project_id": "tampered"}
            contracts.EngineEvent(**tampered_fields, event_sha256=first_hash)
        second_fields = {
            "event_id": "event-002",
            "aggregate_type": "experiment",
            "aggregate_id": "exp-001",
            "sequence": 2,
            "event_type": "job_queued",
            "occurred_at": "2026-12-27T12:01:00+00:00",
            "payload": {"job_id": "job-001"},
            "previous_event_sha256": first_hash,
        }
        second_hash = contracts.EngineEvent.calculate_sha256(**second_fields)
        second = contracts.EngineEvent(**second_fields, event_sha256=second_hash)
        self.assertEqual(second.previous_event_sha256, first.event_sha256)

    def test_evaluation_promotion_requires_metrics_and_no_regressions(self):
        with self.assertRaisesRegex(contracts.ContractError, "requires_evidence_metrics"):
            contracts.EvaluationReport(
                report_id="report-001",
                experiment_id="exp-001",
                baseline_model=model_identity(),
                candidate_adapter_id="adapter-001",
                decision="promote",
                metrics=(),
            )
        with self.assertRaisesRegex(contracts.ContractError, "requires_evidence_metrics"):
            contracts.EvaluationReport(
                report_id="report-002",
                experiment_id="exp-001",
                baseline_model=model_identity(),
                candidate_adapter_id="adapter-001",
                decision="promote",
                metrics=(
                    contracts.EvaluationMetric(
                        name="instruction_accuracy",
                        value=0.91,
                        direction="higher_is_better",
                        sample_count=100,
                    ),
                ),
                regressions=("tool_use_regression",),
            )

    def test_evaluation_promotion_requires_metric_evidence(self):
        metric = contracts.EvaluationMetric(
            name="instruction_accuracy",
            value=0.91,
            direction="higher_is_better",
            sample_count=100,
        )
        with self.assertRaisesRegex(contracts.ContractError, "requires_evidence_metrics"):
            contracts.EvaluationReport(
                report_id="report-no-evidence",
                experiment_id="exp-001",
                baseline_model=model_identity(),
                candidate_adapter_id="adapter-001",
                decision="promote",
                metrics=(metric,),
            )
        approved_metric = contracts.EvaluationMetric(
            name="instruction_accuracy",
            value=0.91,
            direction="higher_is_better",
            sample_count=100,
            evidence_sha256=SHA_A,
        )
        report = contracts.EvaluationReport(
            report_id="report-promotable",
            experiment_id="exp-001",
            baseline_model=model_identity(),
            candidate_adapter_id="adapter-001",
            decision="promote",
            metrics=(approved_metric,),
        )
        self.assertEqual(report.decision, contracts.EvaluationDecision.PROMOTE)

    def test_human_review_requires_reviewer(self):
        with self.assertRaisesRegex(contracts.ContractError, "requires_reviewer"):
            contracts.EvaluationReport(
                report_id="report-003",
                experiment_id="exp-001",
                baseline_model=model_identity(),
                candidate_adapter_id="adapter-001",
                decision="human_review",
                metrics=(),
            )

    def test_evaluation_metric_rejects_nan_and_invalid_direction(self):
        with self.assertRaisesRegex(contracts.ContractError, "metric_value"):
            contracts.EvaluationMetric("loss", float("nan"), "lower_is_better", 10)
        with self.assertRaisesRegex(contracts.ContractError, "metric_direction"):
            contracts.EvaluationMetric("loss", 1.0, "maybe", 10)


class CanonicalDataTests(unittest.TestCase):
    def test_conversation_sample_requires_user_and_assistant_turns(self):
        with self.assertRaisesRegex(contracts.ContractError, "requires_user_and_assistant"):
            contracts.CanonicalSample(
                sample_id="sample-user-only",
                schema_version=1,
                kind="conversation",
                segments=(
                    contracts.CanonicalSegment(
                        "segment-user", 0, "text", content="pergunta", speaker="user"
                    ),
                ),
                provenance=provenance(),
            )

    def test_conversation_sample_preserves_speakers_and_provenance(self):
        sample = contracts.CanonicalSample(
            sample_id="sample-001",
            schema_version=1,
            kind="conversation",
            segments=(
                contracts.CanonicalSegment(
                    segment_id="segment-0",
                    sequence_index=0,
                    modality="text",
                    content="Olá",
                    speaker="user",
                ),
                contracts.CanonicalSegment(
                    segment_id="segment-1",
                    sequence_index=1,
                    modality="text",
                    content="Oi!",
                    speaker="assistant",
                ),
            ),
            provenance=provenance(),
            metadata={"language": "pt-BR", "source_group": "conversation-01"},
        )
        self.assertEqual(sample.kind, contracts.SampleKind.CONVERSATION)
        self.assertEqual(sample.segments[1].speaker, "assistant")
        self.assertEqual(sample.provenance.source_sha256, SHA_A)

    def test_canonical_sample_rejects_non_contiguous_sequence(self):
        with self.assertRaisesRegex(contracts.ContractError, "sequence_must_be_contiguous"):
            contracts.CanonicalSample(
                sample_id="sample-002",
                schema_version=1,
                kind="conversation",
                segments=(
                    contracts.CanonicalSegment("s0", 1, "text", content="Oi", speaker="user"),
                    contracts.CanonicalSegment("s1", 2, "text", content="Olá", speaker="assistant"),
                ),
                provenance=provenance(),
            )

    def test_media_segment_requires_artifact_reference(self):
        with self.assertRaisesRegex(contracts.ContractError, "media_segment_requires_artifact"):
            contracts.CanonicalSegment(
                segment_id="image-0",
                sequence_index=0,
                modality="image",
                content="base64-not-accepted",
            )
        segment = contracts.CanonicalSegment(
            segment_id="image-1",
            sequence_index=0,
            modality="image",
            artifact=artifact_ref(),
        )
        self.assertIsNotNone(segment.artifact)

    def test_structured_tool_call_is_data_not_executable_code(self):
        segment = contracts.CanonicalSegment(
            segment_id="tool-0",
            sequence_index=0,
            modality="tool_call",
            structured_data={"name": "search", "arguments": {"query": "IAlocal"}},
            speaker="assistant",
        )
        self.assertEqual(segment.modality, contracts.ContentModality.TOOL_CALL)
        self.assertIsInstance(segment.structured_data, MappingProxyType)

    def test_preference_pair_requires_chosen_and_rejected(self):
        with self.assertRaisesRegex(contracts.ContractError, "requires_chosen_and_rejected"):
            contracts.CanonicalSample(
                sample_id="sample-pref",
                schema_version=1,
                kind="preference_pair",
                segments=(
                    contracts.CanonicalSegment(
                        "chosen", 0, "text", content="resposta boa", label="chosen"
                    ),
                ),
                provenance=provenance(),
            )

    def test_code_sample_requires_code_segment(self):
        with self.assertRaisesRegex(contracts.ContractError, "requires_code_segment"):
            contracts.CanonicalSample(
                sample_id="sample-code",
                schema_version=1,
                kind="code",
                segments=(
                    contracts.CanonicalSegment("text-0", 0, "text", content="texto"),
                ),
                provenance=provenance(),
            )

    def test_synthetic_sample_requires_generator_and_prompt_fingerprint(self):
        with self.assertRaisesRegex(contracts.ContractError, "requires_prompt_fingerprint"):
            contracts.CanonicalProvenance(
                source_asset_id="synthetic-source",
                source_record_id="record-synthetic",
                source_sha256=SHA_A,
                importer_provider_id="synthetic_generator",
                generated_by_model=model_identity(),
            )

    def test_sample_metadata_is_deeply_frozen(self):
        source = {"nested": {"labels": ["a", "b"]}}
        sample = contracts.CanonicalSample(
            sample_id="sample-meta",
            schema_version=1,
            kind="document",
            segments=(
                contracts.CanonicalSegment("doc-0", 0, "text", content="conteúdo"),
            ),
            provenance=provenance(),
            metadata=source,
        )
        source["nested"]["labels"].append("mutated")
        self.assertEqual(sample.metadata["nested"]["labels"], ("a", "b"))
        with self.assertRaises(TypeError):
            sample.metadata["nested"]["other"] = "value"

    def test_unpaired_surrogate_in_canonical_text_is_rejected(self):
        with self.assertRaisesRegex(contracts.ContractError, "invalid_unicode"):
            contracts.CanonicalSegment(
                segment_id="bad-text",
                sequence_index=0,
                modality="text",
                content="\ud800",
            )


class CompatibilityTests(unittest.TestCase):
    def test_complete_matching_base_fingerprints_are_compatible(self):
        result = contracts.compare_base_models(model_identity(), model_identity())
        self.assertEqual(result.status, contracts.CompatibilityStatus.COMPATIBLE)
        self.assertEqual(result.blockers, ())

    def test_missing_base_fingerprint_is_unknown_not_compatible(self):
        incomplete = model_identity(tokenizer_sha256=None)
        result = contracts.compare_base_models(model_identity(), incomplete)
        self.assertEqual(result.status, contracts.CompatibilityStatus.UNKNOWN)
        self.assertTrue(any(item.startswith("missing_fingerprint:") for item in result.warnings))

    def test_base_identity_report_id_changes_when_revision_changes(self):
        baseline = model_identity(revision="revision-1")
        candidate = model_identity(revision="revision-2")
        self.assertNotEqual(
            contracts.compare_base_models(baseline, baseline).report_id,
            contracts.compare_base_models(baseline, candidate).report_id,
        )

    def test_base_weight_mismatch_is_incompatible(self):
        different = model_identity(weights_sha256="d" * 64)
        result = contracts.compare_base_models(model_identity(), different)
        self.assertEqual(result.status, contracts.CompatibilityStatus.INCOMPATIBLE)
        self.assertIn("weights_sha256", result.blockers)

    def test_compatible_report_requires_at_least_one_passing_check(self):
        with self.assertRaisesRegex(contracts.ContractError, "requires_passed_checks"):
            contracts.CompatibilityReport(
                report_id="compat-empty",
                status="compatible",
                checks=(),
            )

    def test_compatible_report_rejects_unpassed_checks(self):
        with self.assertRaisesRegex(contracts.ContractError, "requires_passed_checks"):
            contracts.CompatibilityReport(
                report_id="compat-001",
                status="compatible",
                checks=(contracts.CompatibilityCheck("tokenizer", None, "not checked"),),
            )

    def test_conversion_required_report_requires_conversion_plan(self):
        with self.assertRaisesRegex(contracts.ContractError, "requires_plan"):
            contracts.CompatibilityReport(
                report_id="compat-002",
                status="conversion_required",
                checks=(),
            )


class SchemaTests(unittest.TestCase):
    def test_v1_schema_contains_core_records_and_no_nonstandard_data_reference(self):
        schema_path = Path(__file__).resolve().parents[1] / "engine-contracts-v1.schema.json"
        payload = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["$schema"], "https://json-schema.org/draft/2020-12/schema")
        expected = {
            "ArtifactRef",
            "AssetDescriptor",
            "AssetRevisionRef",
            "AssetRevisionRecord",
            "EngineEvent",
            "ModelIdentity",
            "DatasetRevisionRef",
            "CanonicalProvenance",
            "CanonicalSegment",
            "CanonicalSample",
            "TrainingRecipe",
            "HardwareBudget",
            "ExperimentSpec",
            "ProviderDescriptor",
            "AdapterManifest",
            "CompatibilityReport",
            "EvaluationReport",
            "JobSnapshot",
            "ProvenanceEdge",
        }
        self.assertTrue(expected.issubset(set(payload["$defs"])))
        self.assertNotIn("$data", json.dumps(payload))

    def test_schema_rejects_unknown_fields_by_default_for_core_records(self):
        schema_path = Path(__file__).resolve().parents[1] / "engine-contracts-v1.schema.json"
        payload = json.loads(schema_path.read_text(encoding="utf-8"))
        for name in ("ArtifactRef", "ModelIdentity", "DatasetRevisionRef", "CanonicalSample", "ExperimentSpec"):
            self.assertFalse(payload["$defs"][name]["additionalProperties"])


if __name__ == "__main__":
    unittest.main()
