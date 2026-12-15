from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import platform_contracts


NOW = "2026-12-15T12:00:00Z"
HASH = "a" * 64


class PlatformContractTests(unittest.TestCase):
    def test_schema_metadata_declares_v020_and_never_authorizes(self):
        metadata = platform_contracts.schema_metadata()
        self.assertEqual(metadata["schema_version"], "0.2.0")
        self.assertEqual(metadata["contract_version"], "0.2.0")
        self.assertIn("patch_proposal", metadata["entity_types"])
        self.assertIn("patch_apply_receipt", metadata["entity_types"])
        self.assertIn("verification_report", metadata["entity_types"])
        self.assertTrue(metadata["validation_does_not_authorize"])

    def test_valid_task_record_passes(self):
        platform_contracts.validate_record("task", {
            "schema_version": "0.2.0",
            "task_id": "task-001",
            "revision": 1,
            "goal": "Add a parser",
            "requirement_ids": ["REQ-001"],
            "constraints": [],
            "non_goals": [],
            "status": "received",
            "project_id": "project-001",
            "dependencies": [],
            "inputs": [],
            "outputs": [],
            "acceptance": [],
            "budget": {},
            "created_at": NOW,
            "updated_at": NOW
        })

    def test_patch_proposal_validates_create_and_update_preconditions(self):
        create = {
            "schema_version": "0.2.0",
            "patch_id": "patch-001",
            "task_id": "task-001",
            "requirement_ids": ["REQ-001"],
            "base_snapshot_id": "git:abc123",
            "changes": [{
                "path": "agent/new_parser.py",
                "operation": "create",
                "expected_content_hash": None,
                "hash_algorithm": "sha256",
                "diff": "+def parse(): pass"
            }],
            "risk_class": "low",
            "expected_effect": "Add a parser module",
            "verification_plan": ["compile", "focused_tests"]
        }
        platform_contracts.validate_record("patch_proposal", create)

        update = dict(create)
        update["changes"] = [{
            "path": "agent/parser.py",
            "operation": "update",
            "expected_content_hash": HASH,
            "hash_algorithm": "sha256",
            "diff": "@@ -1 +1 @@"
        }]
        platform_contracts.validate_record("patch_proposal", update)

        invalid_create = dict(create)
        invalid_create["changes"] = [dict(create["changes"][0], expected_content_hash=HASH)]
        with self.assertRaises(platform_contracts.ContractValidationError):
            platform_contracts.validate_record("patch_proposal", invalid_create)

        invalid_update = dict(update)
        invalid_update["changes"] = [dict(update["changes"][0], expected_content_hash="not-a-hash")]
        with self.assertRaises(platform_contracts.ContractValidationError):
            platform_contracts.validate_record("patch_proposal", invalid_update)

    def test_patch_proposal_rejects_traversal_and_unknown_fields(self):
        record = {
            "schema_version": "0.2.0",
            "patch_id": "patch-001",
            "task_id": "task-001",
            "requirement_ids": [],
            "base_snapshot_id": "snapshot-1",
            "changes": [{
                "path": "../outside.py",
                "operation": "create",
                "expected_content_hash": None,
                "hash_algorithm": "sha256",
                "diff": "+unsafe"
            }],
            "risk_class": "low",
            "expected_effect": "Unsafe path",
            "verification_plan": ["test"],
            "admin": True
        }
        with self.assertRaises(platform_contracts.ContractValidationError):
            platform_contracts.validate_record("patch_proposal", record)

    def test_patch_apply_receipt_requires_hashes_and_checkpoint_reference_field(self):
        record = {
            "schema_version": "0.2.0",
            "receipt_id": "receipt-001",
            "patch_id": "patch-001",
            "base_snapshot_id": "snapshot-before",
            "resulting_snapshot_id": "snapshot-after",
            "applied_files": [{"path":"agent/parser.py","sha256":HASH}],
            "rejected_files": [],
            "before_hashes": [{"path":"agent/parser.py","sha256":HASH}],
            "after_hashes": [{"path":"agent/parser.py","sha256":"b" * 64}],
            "checkpoint_ref": "checkpoint-001",
            "rollback_ref": None,
            "conflict_details": [],
            "evidence_refs": ["evidence-001"],
            "started_at": NOW,
            "finished_at": NOW,
            "result": "applied",
            "limitations": []
        }
        platform_contracts.validate_record("patch_apply_receipt", record)
        invalid = dict(record)
        invalid["after_hashes"] = [{"path":"agent/parser.py","sha256":"invalid"}]
        with self.assertRaises(platform_contracts.ContractValidationError):
            platform_contracts.validate_record("patch_apply_receipt", invalid)

    def test_verification_report_accepts_inconclusive_and_records_regressions(self):
        record = {
            "schema_version": "0.2.0",
            "task_id": "task-001",
            "workspace_revision": "worktree:abc",
            "snapshot_id": "snapshot-2",
            "checks": [{
                "check_id": "compile",
                "result": "pass",
                "evidence_refs": ["evidence-compile"]
            }],
            "requirements_status": [{
                "requirement_id": "REQ-001",
                "status": "inconclusive",
                "evidence_refs": [],
                "details": "Browser validation not run"
            }],
            "regressions": [],
            "verdict": "inconclusive",
            "verifier_version": "0.1.0",
            "generated_at": NOW
        }
        platform_contracts.validate_record("verification_report", record)

    def test_envelope_rejects_entity_record_mismatch_and_stale_version(self):
        envelope = {
            "schema_version": "0.2.0",
            "contract_version": "0.2.0",
            "entity_type": "task",
            "record": {"schema_version": "0.2.0", "patch_id": "x"}
        }
        with self.assertRaises(platform_contracts.ContractValidationError):
            platform_contracts.validate_envelope(envelope)
        envelope["entity_type"] = "patch_proposal"
        envelope["schema_version"] = "0.1.0"
        with self.assertRaises(platform_contracts.ContractValidationError):
            platform_contracts.validate_envelope(envelope)

    def test_schema_loader_fails_closed_on_unsupported_keyword(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "unsupported.json"
            path.write_text(json.dumps({
                "$schema": platform_contracts.DRAFT_2020_12,
                "properties": {"schema_version": {"const":"0.2.0"}, "contract_version":{"const":"0.2.0"}},
                "patternProperties": {}
            }), encoding="utf-8")
            with self.assertRaises(platform_contracts.ContractSchemaError):
                platform_contracts.schema_metadata(path)

    def test_schema_loader_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            real = root / "real.json"
            real.write_text(json.dumps({
                "$schema": platform_contracts.DRAFT_2020_12,
                "properties": {"schema_version": {"const":"0.2.0"}, "contract_version":{"const":"0.2.0"}}
            }), encoding="utf-8")
            link = root / "link.json"
            link.symlink_to(real)
            with self.assertRaises(platform_contracts.ContractSchemaError):
                platform_contracts.schema_metadata(link)


if __name__ == "__main__":
    unittest.main()
