from __future__ import annotations

import hashlib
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
        with self.assertRaisesRegex(contracts.ContractError, "reproducible_statistical_evidence"):
            contracts.EvaluationReport(
                report_id="report-001",
                experiment_id="exp-001",
                baseline_model=model_identity(),
                candidate_adapter_id="adapter-001",
                decision="promote",
                metrics=(),
            )
        with self.assertRaisesRegex(contracts.ContractError, "reproducible_statistical_evidence"):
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
        with self.assertRaisesRegex(contracts.ContractError, "reproducible_statistical_evidence"):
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
            decision_role="objective",
            baseline_value=0.86,
            delta=0.05,
            confidence_lower=0.02,
            confidence_upper=0.08,
            confidence_level=0.95,
            standard_error=0.01,
            replicate_count=3,
        )
        report = contracts.EvaluationReport(
            report_id="report-promotable",
            experiment_id="exp-001",
            baseline_model=model_identity(),
            candidate_adapter_id="adapter-001",
            decision="promote",
            metrics=(approved_metric,),
            candidate_adapter_revision=contracts.AssetRevisionRef("adapter-001", "r1", SHA_A),
            suite_sha256=SHA_A,
            holdout_sha256=SHA_B,
            prompt_template_sha256=SHA_C,
            generation_config_sha256=SHA_A,
            environment_sha256=SHA_B,
            evaluator_version="eval-suite-1.0",
            repetitions=3,
            run_seeds=(11, 12, 13),
        )
        self.assertEqual(report.decision, contracts.EvaluationDecision.PROMOTE)

    def test_evaluation_metric_infers_legacy_decision_role_from_direction(self):
        higher = contracts.EvaluationMetric("accuracy", 0.9, "higher_is_better", 10)
        informational = contracts.EvaluationMetric("latency_note", 1.0, "informational", 10)
        self.assertEqual(higher.decision_role, "objective")
        self.assertEqual(informational.decision_role, "informational")

    def test_schema_keeps_new_evaluation_fields_optional_for_historical_nonpromotion_records(self):
        schema_path = Path(__file__).resolve().parents[1] / "engine-contracts-v1.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        metric_required = set(schema["$defs"]["EvaluationMetric"]["required"])
        report_required = set(schema["$defs"]["EvaluationReport"]["required"])
        self.assertNotIn("decision_role", metric_required)
        self.assertNotIn("suite_sha256", report_required)
        promote = schema["$defs"]["EvaluationReport"]["allOf"][0]["then"]
        self.assertIn("suite_sha256", promote["required"])
        self.assertIn("repetitions", promote["required"])
        self.assertIn("run_seeds", promote["required"])
        self.assertIn("candidate_adapter_revision", promote["required"])

    def test_evaluation_confidence_interval_must_enclose_paired_delta(self):
        with self.assertRaisesRegex(contracts.ContractError, "confidence_interval_invalid"):
            contracts.EvaluationMetric(
                name="instruction_accuracy", value=0.91, direction="higher_is_better",
                sample_count=100, decision_role="objective", baseline_value=0.86,
                delta=0.05, confidence_lower=0.06, confidence_upper=0.08,
                confidence_level=0.95, standard_error=0.01, replicate_count=3,
            )

    def test_evaluation_report_requires_candidate_revision_to_match_adapter_id(self):
        with self.assertRaisesRegex(contracts.ContractError, "candidate_revision_id_mismatch"):
            contracts.EvaluationReport(
                report_id="report-revision-mismatch", experiment_id="exp-001",
                baseline_model=model_identity(), candidate_adapter_id="adapter-001",
                decision="inconclusive", metrics=(),
                candidate_adapter_revision=contracts.AssetRevisionRef("adapter-other", "r1", SHA_A),
            )

    def test_evaluation_report_rejects_objective_without_statistical_improvement(self):
        metric = contracts.EvaluationMetric(
            name="instruction_accuracy", value=0.91, direction="higher_is_better",
            sample_count=100, evidence_sha256=SHA_A, decision_role="objective",
            baseline_value=0.86, delta=0.05, confidence_lower=-0.01,
            confidence_upper=0.08, confidence_level=0.95, standard_error=0.02,
            replicate_count=3,
        )
        with self.assertRaisesRegex(contracts.ContractError, "reproducible_statistical_evidence"):
            contracts.EvaluationReport(
                report_id="report-inconclusive", experiment_id="exp-001",
                baseline_model=model_identity(), candidate_adapter_id="adapter-001",
                decision="promote", metrics=(metric,), suite_sha256=SHA_A,
                holdout_sha256=SHA_B, prompt_template_sha256=SHA_C,
                generation_config_sha256=SHA_A, environment_sha256=SHA_B,
                evaluator_version="eval-suite-1.0", repetitions=3, run_seeds=(1, 2, 3),
            )

    def test_evaluation_report_supports_noninferiority_guardrail(self):
        objective = contracts.EvaluationMetric(
            name="instruction_accuracy", value=0.91, direction="higher_is_better",
            sample_count=100, evidence_sha256=SHA_A, decision_role="objective",
            baseline_value=0.86, delta=0.05, confidence_lower=0.02,
            confidence_upper=0.08, confidence_level=0.95, standard_error=0.01,
            replicate_count=3,
        )
        guardrail = contracts.EvaluationMetric(
            name="tool_use_success", value=0.94, direction="higher_is_better",
            sample_count=100, evidence_sha256=SHA_B, decision_role="guardrail",
            baseline_value=0.95, delta=-0.01, confidence_lower=-0.02,
            confidence_upper=0.0, confidence_level=0.95, standard_error=0.005,
            replicate_count=3, non_inferiority_margin=0.03,
        )
        report = contracts.EvaluationReport(
            report_id="report-with-guardrail", experiment_id="exp-001",
            baseline_model=model_identity(), candidate_adapter_id="adapter-001",
            decision="promote", metrics=(objective, guardrail),
            candidate_adapter_revision=contracts.AssetRevisionRef("adapter-001", "r1", SHA_A),
            suite_sha256=SHA_A,
            holdout_sha256=SHA_B, prompt_template_sha256=SHA_C,
            generation_config_sha256=SHA_A, environment_sha256=SHA_B,
            evaluator_version="eval-suite-1.0", repetitions=3, run_seeds=(1, 2, 3),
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

    def test_jsonschema_validates_real_contract_instances_and_rejects_invalid_data(self):
        import jsonschema
        schema_path = Path(__file__).resolve().parents[1] / "engine-contracts-v1.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        record_schema = {"$schema": schema["$schema"], "$ref": "#/$defs/ModelIdentity", "$defs": schema["$defs"]}
        validator = jsonschema.Draft202012Validator(record_schema, format_checker=jsonschema.FormatChecker())
        instance = contracts.ModelIdentity("model-1", "revision-1", "llama", SHA_A, SHA_B, SHA_C).to_dict()
        validator.validate(instance)
        invalid = dict(instance)
        invalid["unknown"] = True
        with self.assertRaises(jsonschema.ValidationError):
            validator.validate(invalid)



class RevisedArchitectureContractTests(unittest.TestCase):
    NOW = "2026-12-27T10:00:00-03:00"
    LATER = "2026-12-27T11:00:00-03:00"

    def resource_profile(self, **overrides):
        values = {
            "profile_id": "profile-1",
            "ram_bytes": 8 * 1024**3,
            "pinned_ram_bytes": 512 * 1024**2,
            "cpu_threads": 4,
            "disk_bytes": 1024**3,
            "device_memory_bytes": {"gpu-0": 6 * 1024**3},
            "confidence": "medium",
            "estimator_id": "heuristic_estimator",
            "estimator_version": "0.1",
            "evidence_ids": (),
        }
        values.update(overrides)
        return contracts.ResourceProfile(**values)

    def security_policy(self, **overrides):
        values = {
            "policy_id": "policy-1",
            "revision": "r1",
            "filesystem_read_scopes": ("project:read",),
            "filesystem_write_scopes": ("workspace:write",),
            "network_endpoints": (),
            "device_scopes": (),
            "secret_scopes": (),
            "side_effects": ("artifact_create",),
            "max_ram_bytes": 8 * 1024**3,
            "max_vram_bytes": 6 * 1024**3,
            "max_cpu_threads": 4,
            "max_disk_bytes": 2 * 1024**3,
            "max_processes": 4,
            "timeout_seconds": 300,
            "allow_subprocess": False,
            "cancellation_policy": "cooperative",
        }
        values.update(overrides)
        return contracts.SecurityPolicy(**values)

    def test_lifecycle_dimensions_are_independent(self):
        snapshot = contracts.LifecycleSnapshot(
            validation="validated",
            installation="installed",
            availability="disabled",
            execution="running",
            health="degraded",
            updated_at=self.NOW,
            generation=7,
        )
        self.assertEqual(snapshot.validation, contracts.ValidationState.VALIDATED)
        self.assertEqual(snapshot.availability, contracts.AvailabilityState.DISABLED)
        self.assertEqual(snapshot.execution, contracts.ExecutionLifecycleState.RUNNING)
        self.assertEqual(snapshot.health, contracts.HealthState.DEGRADED)

    def test_lifecycle_transition_validates_each_dimension_separately(self):
        current, target = contracts.validate_lifecycle_transition("installation", "installed", "uninstalling")
        self.assertEqual((current, target), (contracts.InstallationState.INSTALLED, contracts.InstallationState.UNINSTALLING))
        with self.assertRaisesRegex(contracts.ContractError, "lifecycle_transition"):
            contracts.validate_lifecycle_transition("installation", "installed", "installing")
        with self.assertRaisesRegex(contracts.ContractError, "lifecycle_dimension"):
            contracts.validate_lifecycle_transition("component", "draft", "validated")

    def test_health_is_observational_and_can_change_independently(self):
        current, target = contracts.validate_lifecycle_transition("health", "healthy", "unhealthy")
        self.assertEqual((current, target), (contracts.HealthState.HEALTHY, contracts.HealthState.UNHEALTHY))

    def test_security_policy_is_deny_by_default_and_rejects_broad_scopes(self):
        policy = self.security_policy(network_endpoints=(), device_scopes=(), secret_scopes=())
        self.assertEqual(policy.network_endpoints, ())
        self.assertFalse(policy.allow_subprocess)
        with self.assertRaisesRegex(contracts.ContractError, "scope_must_be_narrow"):
            self.security_policy(filesystem_read_scopes=("*",))

    def test_security_policy_rejects_invalid_resource_limits(self):
        with self.assertRaisesRegex(contracts.ContractError, "max_cpu_threads"):
            self.security_policy(max_cpu_threads=0)

    def test_security_policy_limits_disk_and_process_count(self):
        policy = self.security_policy(max_disk_bytes=4096, max_processes=2)
        self.assertEqual(policy.max_disk_bytes, 4096)
        self.assertEqual(policy.max_processes, 2)
        with self.assertRaisesRegex(contracts.ContractError, "max_processes"):
            self.security_policy(max_processes=0)

    def test_validated_capability_requires_evidence(self):
        with self.assertRaisesRegex(contracts.ContractError, "capability_requires_evidence"):
            contracts.CapabilityDescriptor("text.generate", "1.0", readiness="validated")
        capability = contracts.CapabilityDescriptor(
            "text.generate", "1.0", readiness="validated", evidence_ids=("probe-1",)
        )
        self.assertEqual(capability.readiness, contracts.ProviderReadiness.VALIDATED)

    def test_component_manifest_is_executable_component_specific(self):
        manifest = contracts.ComponentManifest(
            component_id="native.runtime",
            revision="r1",
            version="1.0.0",
            component_type="runtime_adapter",
            api_version=contracts.ENGINE_CONTRACT_API,
            capabilities=("text.generate",),
            security_policy_id="policy-1",
            trust="trusted_local",
            entrypoint="runtime_adapter:Provider",
        )
        self.assertEqual(manifest.trust, contracts.ProviderTrust.TRUSTED_LOCAL)
        with self.assertRaisesRegex(contracts.ContractError, "api_version"):
            contracts.ComponentManifest(
                component_id="native.runtime", revision="r1", version="1.0",
                component_type="runtime_adapter", api_version="2", capabilities=(),
                security_policy_id="policy-1", trust="trusted_local",
            )

    def test_resource_profile_keeps_per_device_memory_and_confidence(self):
        profile = self.resource_profile()
        self.assertEqual(profile.device_memory_bytes["gpu-0"], 6 * 1024**3)
        self.assertEqual(profile.confidence, contracts.ResourceConfidence.MEDIUM)
        with self.assertRaisesRegex(contracts.ContractError, "pinned_ram_exceeds_ram"):
            self.resource_profile(ram_bytes=100, pinned_ram_bytes=101)

    def test_hard_resource_reservation_requires_expiry_and_monotonic_epoch(self):
        values = {
            "reservation_id": "reservation-1", "owner_id": "job-1",
            "resource_scope": "gpu-0", "consumer_id": "runtime-worker",
            "profile": self.resource_profile(), "state": "active",
            "issued_at": self.NOW, "expires_at": self.LATER, "hard": True,
        }
        with self.assertRaisesRegex(contracts.ContractError, "positive_epoch"):
            contracts.ResourceReservation(**values, lease_epoch=0)
        reservation = contracts.ResourceReservation(**values, lease_epoch=3)
        self.assertTrue(reservation.hard)
        self.assertEqual(reservation.lease_epoch, 3)

    def test_resource_reservation_transition_is_terminal_after_release(self):
        self.assertEqual(contracts.validate_reservation_transition("held", "active"),
                         (contracts.ReservationState.HELD, contracts.ReservationState.ACTIVE))
        with self.assertRaisesRegex(contracts.ContractError, "reservation_transition"):
            contracts.validate_reservation_transition("released", "active")

    def test_shared_resource_lease_protocol_has_a_protected_write_boundary(self):
        self.assertTrue(hasattr(contracts.ResourceLeaseCoordinator, "run_guarded"))
        self.assertTrue(hasattr(contracts.ResourceReservation, "lease_epoch"))
        self.assertFalse(hasattr(contracts.ResourceReservation, "lease_token_sha256"))

    def test_resource_lease_grant_is_an_immutable_reference_not_a_bearer_token(self):
        reservation = contracts.ResourceReservation(
            reservation_id="reservation-token", owner_id="job-token",
            resource_scope="gpu-0", consumer_id="runtime-worker",
            profile=self.resource_profile(), state="active", issued_at=self.NOW,
            expires_at=self.LATER, hard=True, lease_epoch=4,
        )
        grant = contracts.ResourceLeaseGrant(reservation=reservation)
        self.assertEqual(grant.reservation.lease_epoch, 4)
        self.assertFalse(hasattr(grant, "__dict__"))
        self.assertNotIn("fencing_token", repr(grant))
        with self.assertRaises(AttributeError):
            grant.reservation = reservation

    def test_worker_manifest_requires_host_fingerprint_and_security_policy(self):
        worker = contracts.WorkerManifest(
            worker_id="worker-local-1", version="1.0", host_fingerprint_sha256=SHA_A,
            os_name="linux", os_version="arch", architecture="x86_64",
            resource_capacity=self.resource_profile(), security_policy_id="policy-1",
            runtime_versions={"ollama": "0.14.0"}, device_targets=("gfx1010",),
            capability_ids=("text.generate",), evidence_ids=("inventory-1",),
        )
        self.assertEqual(worker.runtime_versions["ollama"], "0.14.0")

    def test_execution_request_requires_exact_revision_inputs(self):
        request = contracts.ExecutionRequest(
            request_id="execution-1", project_id="project-1", operation_kind="inference",
            provider_id="ollama.local", input_revisions=(
                contracts.AssetRevisionRef("model-a", "r1", SHA_A),
            ),
            resource_profile=self.resource_profile(), security_policy_id="policy-1",
            idempotency_key="request-key-1", created_at=self.NOW,
            timeout_seconds=60, max_attempts=2, priority=1,
        )
        self.assertEqual(request.input_revisions[0].revision, "r1")

    def test_training_plan_separates_objective_from_parameter_update_and_optimizer(self):
        plan = contracts.TrainingPlan(
            objective="supervised_finetuning",
            parameter_update="lora",
            optimizer="adamw",
            execution_strategy="single_device",
            recipe=training_recipe("lora"),
        )
        self.assertEqual(plan.objective, "supervised_finetuning")
        self.assertEqual(plan.parameter_update, "lora")
        self.assertEqual(plan.optimizer, "adamw")

    def test_distillation_training_plan_requires_teacher(self):
        with self.assertRaisesRegex(contracts.ContractError, "requires_teacher_model"):
            contracts.TrainingPlan(
                objective="distillation", parameter_update="full", optimizer="adamw",
                execution_strategy="single_device", recipe=training_recipe("other"),
            )

    def test_weights_only_checkpoint_does_not_claim_training_resume_state(self):
        checkpoint = contracts.TrainingCheckpointManifest(
            checkpoint_id="checkpoint-weights", revision="r1", kind="weights_only",
            global_step=100, epoch=1.0, model_state_artifacts=(artifact_ref(),),
            state_manifest_sha256=SHA_A, environment_sha256=SHA_B,
            format="safetensors", created_at=self.NOW, required_state=("model",),
        )
        self.assertEqual(checkpoint.kind, contracts.CheckpointKind.WEIGHTS_ONLY)

    def test_resume_checkpoint_requires_optimizer_and_rng_state(self):
        with self.assertRaisesRegex(contracts.ContractError, "requires_optimizer_and_rng"):
            contracts.TrainingCheckpointManifest(
                checkpoint_id="checkpoint-resume", revision="r1", kind="resume_training",
                global_step=100, epoch=1.0, model_state_artifacts=(artifact_ref(),),
                state_manifest_sha256=SHA_A, environment_sha256=SHA_B,
                format="pytorch_dcp", created_at=self.NOW, required_state=("model",),
            )
        checkpoint = contracts.TrainingCheckpointManifest(
            checkpoint_id="checkpoint-resume", revision="r1", kind="resume_training",
            global_step=100, epoch=1.0, model_state_artifacts=(artifact_ref(),),
            optimizer_state_artifacts=(artifact_ref(SHA_B),),
            rng_state_artifacts=(artifact_ref(SHA_C),),
            state_manifest_sha256=SHA_A, environment_sha256=SHA_B,
            format="pytorch_dcp", created_at=self.NOW, required_state=("model", "optimizer", "rng"),
            world_size=2,
        )
        self.assertEqual(checkpoint.world_size, 2)

    def test_execution_environment_fingerprint_captures_versions_and_devices(self):
        first = contracts.ExecutionEnvironmentSnapshot(
            snapshot_id="env-a", python_version="3.12", os_name="linux",
            os_version="arch", architecture="x86_64", precision="bf16",
            determinism="best_effort", kernel_version="6.12.1", captured_at=self.NOW,
            framework_versions={"torch": "2.10"}, runtime_versions={"llama_cpp": "b1"},
            compiler_versions={"clang": "19.1"}, driver_versions={"amdgpu": "1"}, device_fingerprints=(SHA_A,),
            deterministic_settings={"cudnn_deterministic": True}, source_commit_sha="a" * 40, seed=123,
        )
        same_environment = contracts.ExecutionEnvironmentSnapshot(
            snapshot_id="env-b", python_version="3.12", os_name="linux",
            os_version="arch", architecture="x86_64", precision="bf16",
            determinism="best_effort", kernel_version="6.12.1", captured_at=self.LATER,
            framework_versions={"torch": "2.10"}, runtime_versions={"llama_cpp": "b1"},
            compiler_versions={"clang": "19.1"}, driver_versions={"amdgpu": "1"}, device_fingerprints=(SHA_A,),
            deterministic_settings={"cudnn_deterministic": True}, source_commit_sha="a" * 40, seed=123,
        )
        self.assertEqual(first.fingerprint_sha256, same_environment.fingerprint_sha256)
        changed_driver = contracts.ExecutionEnvironmentSnapshot(
            snapshot_id="env-c", python_version="3.12", os_name="linux",
            os_version="arch", architecture="x86_64", precision="bf16",
            determinism="best_effort", kernel_version="6.12.1", captured_at=self.NOW,
            framework_versions={"torch": "2.10"}, runtime_versions={"llama_cpp": "b1"},
            compiler_versions={"clang": "19.1"}, driver_versions={"amdgpu": "2"}, device_fingerprints=(SHA_A,),
            deterministic_settings={"cudnn_deterministic": True}, source_commit_sha="a" * 40, seed=123,
        )
        self.assertNotEqual(first.fingerprint_sha256, changed_driver.fingerprint_sha256)

    def test_environment_snapshot_records_kernel_and_compiler_versions(self):
        snapshot = contracts.ExecutionEnvironmentSnapshot(
            snapshot_id="env-kernel", python_version="3.12", os_name="linux",
            os_version="arch", architecture="x86_64", precision="bf16",
            determinism="best_effort", kernel_version="6.12.1", captured_at=self.NOW,
            compiler_versions={"clang": "19.1"},
        )
        self.assertEqual(snapshot.kernel_version, "6.12.1")
        self.assertEqual(snapshot.compiler_versions["clang"], "19.1")

    def test_architecture_manifest_is_not_a_workflow_or_agent_graph(self):
        manifest = contracts.ArchitectureManifest(
            architecture_id="transformer-small", revision="r1", definition_format="torch_export",
            definition=artifact_ref(), input_schema_sha256=SHA_A, output_schema_sha256=SHA_B,
            operator_set=("aten.linear", "aten.softmax"), target_backends=("cpu", "vulkan"),
        )
        self.assertEqual(manifest.definition_format, "torch_export")

    def test_model_manifest_references_weights_and_optional_tokenizer(self):
        manifest = contracts.ModelManifest(
            identity=model_identity(), revision=contracts.AssetRevisionRef("model-1", "r1", SHA_A),
            weights=(artifact_ref(),), tokenizer=artifact_ref(SHA_B), quantization="q4_k_m",
        )
        self.assertIsNotNone(manifest.tokenizer)

    def test_workflow_manifest_is_separate_from_agent_graph(self):
        manifest = contracts.WorkflowManifest(
            workflow_id="workflow-1", revision="r1", definition=artifact_ref(),
            definition_format="workflow_graph_v1", definition_schema_sha256=SHA_A,
            node_count=3, edge_count=2, required_capabilities=("dataset.validate",),
            control_flow_features=("branch", "retry"),
        )
        self.assertEqual(manifest.node_count, 3)

    def test_tool_contract_binds_io_schemas_to_security_policy(self):
        tool = contracts.ToolContract(
            tool_id="repo.read", version="1.0", input_schema_sha256=SHA_A,
            output_schema_sha256=SHA_B, security_policy_id="policy-1",
            side_effects=("filesystem_read",), idempotent=True,
        )
        self.assertTrue(tool.idempotent)

    def test_telemetry_sample_is_distinct_from_domain_event_and_rejects_nonfinite_values(self):
        sample = contracts.TelemetrySample(
            sample_id="telemetry-1", source_kind="gpu", source_id="gpu-0",
            metric="memory_used", value=1024.0, unit="bytes", observed_at=self.NOW,
        )
        self.assertEqual(sample.unit, "bytes")
        with self.assertRaisesRegex(contracts.ContractError, "invalid_telemetry_value"):
            contracts.TelemetrySample(
                sample_id="telemetry-2", source_kind="gpu", source_id="gpu-0",
                metric="temperature", value=float("nan"), unit="celsius", observed_at=self.NOW,
            )


    def test_contract_codec_round_trips_nested_and_enum_records(self):
        model = model_identity()
        self.assertEqual(contracts.ModelIdentity.from_dict(model.to_dict()), model)
        profile = self.resource_profile()
        restored = contracts.ResourceProfile.from_dict(profile.to_dict())
        self.assertEqual(restored.device_memory_bytes, profile.device_memory_bytes)
        self.assertEqual(restored.confidence, profile.confidence)

    def test_contract_codec_rejects_unknown_fields_and_invalid_types(self):
        invalid = model_identity().to_dict()
        invalid["unexpected"] = True
        with self.assertRaisesRegex(contracts.ContractError, "unknown_fields"):
            contracts.ModelIdentity.from_dict(invalid)
        with self.assertRaisesRegex(contracts.ContractError, "expected_string"):
            contracts.ModelIdentity.from_dict({"model_id": 7, "revision": "r1", "architecture": "llama"})

    def test_event_timestamps_are_normalized_to_utc_and_naive_values_rejected(self):
        fields = {"event_id":"event-utc","aggregate_type":"experiment","aggregate_id":"exp-utc",
                  "sequence":1,"event_type":"created","occurred_at":"2026-12-27T09:00:00-03:00","payload":{}}
        digest = contracts.EngineEvent.calculate_sha256(**fields)
        event = contracts.EngineEvent(**fields,event_sha256=digest)
        self.assertEqual(event.occurred_at,"2026-12-27T12:00:00.000000Z")
        with self.assertRaisesRegex(contracts.ContractError,"timezone_required"):
            contracts.EngineEvent.calculate_sha256(**{**fields,"occurred_at":"2026-12-27T12:00:00"})

    def test_event_chain_verifier_detects_order_gaps_and_untrusted_heads(self):
        first_fields = {"event_id":"chain-event-1","aggregate_type":"experiment","aggregate_id":"chain-1",
                        "sequence":1,"event_type":"created","occurred_at":"2026-12-27T12:00:00Z","payload":{}}
        first_hash=contracts.EngineEvent.calculate_sha256(**first_fields)
        first=contracts.EngineEvent(**first_fields,event_sha256=first_hash)
        second_fields = {"event_id":"chain-event-2","aggregate_type":"experiment","aggregate_id":"chain-1",
                         "sequence":2,"event_type":"queued","occurred_at":"2026-12-27T12:00:01Z",
                         "payload":{"job":"1"},"previous_event_sha256":first_hash}
        second_hash=contracts.EngineEvent.calculate_sha256(**second_fields)
        second=contracts.EngineEvent(**second_fields,event_sha256=second_hash)
        self.assertTrue(contracts.verify_engine_event_chain([first,second],expected_head_sha256=second_hash,expected_sequence=2)["valid"])
        with self.assertRaisesRegex(contracts.ContractError,"sequence_gap_or_reorder"):
            contracts.verify_engine_event_chain([second,first])
        with self.assertRaisesRegex(contracts.ContractError,"wrong_head"):
            contracts.verify_engine_event_chain([first,second],expected_head_sha256=SHA_C)


    def test_jsonschema_validates_fenced_reservation_and_hash_identified_events(self):
        import jsonschema
        schema_path = Path(__file__).resolve().parents[1] / "engine-contracts-v1.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        for definition in ("ResourceReservation", "EngineEvent"):
            validator = jsonschema.Draft202012Validator(
                {"$schema": schema["$schema"], "$ref": "#/$defs/" + definition, "$defs": schema["$defs"]},
                format_checker=jsonschema.FormatChecker(),
            )
            if definition == "ResourceReservation":
                instance = contracts.ResourceReservation(
                    reservation_id="reservation-schema", owner_id="worker-schema",
                    resource_scope="gpu-0", consumer_id="runtime-worker",
                    profile=self.resource_profile(), state="active", issued_at=self.NOW,
                    expires_at=self.LATER, hard=True, lease_epoch=1,
                ).to_dict()
            else:
                values = {"event_id":"event-schema","aggregate_type":"experiment","aggregate_id":"exp-schema",
                          "sequence":1,"event_type":"created","occurred_at":self.NOW,"payload":{}}
                digest = contracts.EngineEvent.calculate_sha256(**values)
                instance = contracts.EngineEvent(**values,event_sha256=digest).to_dict()
            validator.validate(instance)
            invalid = dict(instance)
            invalid["unexpected"] = True
            with self.assertRaises(jsonschema.ValidationError):
                validator.validate(invalid)

    def test_schema_exposes_new_revision_contracts(self):
        schema_path = Path(__file__).resolve().parents[1] / "engine-contracts-v1.schema.json"
        payload = json.loads(schema_path.read_text(encoding="utf-8"))
        expected = {
            "LifecycleSnapshot", "SecurityPolicy", "CapabilityDescriptor", "ComponentManifest",
            "ResourceProfile", "ResourceReservation", "WorkerManifest", "ExecutionRequest",
            "TrainingPlan", "TrainingCheckpointManifest", "ExecutionEnvironmentSnapshot",
            "ArchitectureManifest", "ModelManifest", "WorkflowManifest", "ToolContract", "TelemetrySample",
        }
        self.assertTrue(expected.issubset(set(payload["$defs"])))
        self.assertEqual(payload["x-engine-contract-revision"], "1.2")


if __name__ == "__main__":
    unittest.main()
