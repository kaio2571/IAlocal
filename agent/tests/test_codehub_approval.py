from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import codehub_approval
import codehub
import codehub_broker


class CodehubApprovalAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "state" / "codehub"
        self.authority = codehub_approval.CodehubApprovalAuthority(self.root)
        self.principal = "local-user:1000:origin:" + ("a" * 32)
        self.scope = {
            "task_id": "1" * 32,
            "project_id": "2" * 32,
            "worktree_id": "3" * 32,
            "snapshot_id": "a" * 40,
            "tool_ids": ["codehub.write_file", "codehub.stage_paths"],
        }

    def tearDown(self):
        self.temporary.cleanup()

    def _request_and_approve(self):
        request = self.authority.request_approval(
            self.principal,
            self.scope,
            summary="Modificar dois arquivos na worktree autorizada.",
        )
        self.authority.decide_request(
            request["request_id"], self.principal, approved=True
        )
        return request, self.authority.approval_ref_for_request(
            request["request_id"], self.principal
        )

    def _expected(self, **overrides):
        expected = {
            "approved_by": self.principal,
            **self.scope,
        }
        expected.update(overrides)
        return expected

    def test_signed_approval_is_bound_to_exact_principal_task_worktree_snapshot_and_tools(self):
        request, reference = self._request_and_approve()
        decision = self.authority.verify_approval_ref(reference, self._expected())

        self.assertRegex(reference, r"^[a-f0-9]{32}$")
        self.assertTrue(decision["approved"])
        self.assertEqual(decision["approval_id"], reference)
        self.assertEqual(decision["task_id"], self.scope["task_id"])
        self.assertEqual(decision["worktree_id"], self.scope["worktree_id"])
        self.assertEqual(decision["tool_ids"], sorted(self.scope["tool_ids"]))
        self.assertEqual(request["status"], "pending")

    def test_approval_reference_is_not_returned_by_browser_decision_response(self):
        request = self.authority.request_approval(
            self.principal, self.scope, summary="Operação delimitada."
        )
        result = self.authority.decide_request(
            request["request_id"], self.principal, approved=True
        )
        self.assertEqual(result, {
            "request_id": request["request_id"],
            "status": "approved",
        })
        self.assertNotIn("approval_id", result)
        self.assertNotIn("approval_ref", result)

    def test_pending_requests_are_visible_only_to_requesting_principal(self):
        request = self.authority.request_approval(
            self.principal, self.scope, summary="Revisar a alteração proposta."
        )
        visible = self.authority.list_pending_requests(self.principal)
        hidden = self.authority.list_pending_requests(
            "local-user:1000:origin:" + ("b" * 32)
        )

        self.assertEqual(len(visible), 1)
        self.assertEqual(visible[0]["request_id"], request["request_id"])
        self.assertEqual(hidden, [])

    def test_another_principal_cannot_approve_a_request(self):
        request = self.authority.request_approval(
            self.principal, self.scope, summary="Operação protegida."
        )
        with self.assertRaisesRegex(
            codehub_approval.CodehubApprovalError, "approval_principal_mismatch"
        ):
            self.authority.decide_request(
                request["request_id"],
                "local-user:1000:origin:" + ("b" * 32),
                approved=True,
            )
        self.assertEqual(len(self.authority.list_pending_requests(self.principal)), 1)

    def test_denied_request_never_produces_broker_reference(self):
        request = self.authority.request_approval(
            self.principal, self.scope, summary="Operação que pode ser negada."
        )
        self.authority.decide_request(
            request["request_id"], self.principal, approved=False
        )
        with self.assertRaisesRegex(
            codehub_approval.CodehubApprovalError, "approval_not_granted"
        ):
            self.authority.approval_ref_for_request(
                request["request_id"], self.principal
            )

    def test_a_request_accepts_only_one_decision(self):
        request = self.authority.request_approval(
            self.principal, self.scope, summary="Uma única decisão."
        )
        self.authority.decide_request(
            request["request_id"], self.principal, approved=True
        )
        with self.assertRaisesRegex(
            codehub_approval.CodehubApprovalError, "approval_request_already_decided"
        ):
            self.authority.decide_request(
                request["request_id"], self.principal, approved=False
            )

    def test_approval_rejects_changed_snapshot_or_tool_scope(self):
        _request, reference = self._request_and_approve()
        with self.assertRaisesRegex(
            codehub_approval.CodehubApprovalError, "approval_scope_mismatch"
        ):
            self.authority.verify_approval_ref(
                reference, self._expected(snapshot_id="b" * 40)
            )
        with self.assertRaisesRegex(
            codehub_approval.CodehubApprovalError, "approval_scope_mismatch"
        ):
            self.authority.verify_approval_ref(
                reference,
                self._expected(tool_ids=["codehub.write_file"]),
            )

    def test_approval_is_invalid_after_expiry(self):
        fixed = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
        with mock.patch.object(codehub_approval, "_now", return_value=fixed):
            request = self.authority.request_approval(
                self.principal, self.scope,
                summary="Aprovação de validade limitada.",
                ttl_seconds=30,
            )
            self.authority.decide_request(
                request["request_id"], self.principal, approved=True
            )
            reference = self.authority.approval_ref_for_request(
                request["request_id"], self.principal
            )
        with mock.patch.object(
            codehub_approval, "_now", return_value=fixed + timedelta(seconds=31)
        ):
            with self.assertRaisesRegex(
                codehub_approval.CodehubApprovalError, "approval_expired_or_invalid"
            ):
                self.authority.verify_approval_ref(reference, self._expected())

    def test_approval_signature_detects_database_tampering(self):
        request, reference = self._request_and_approve()
        connection = sqlite3.connect(self.authority.database_path)
        try:
            connection.execute("DROP TRIGGER approval_events_no_update")
            row = connection.execute(
                """
                SELECT event_json FROM approval_events
                WHERE request_id=? AND event_type='APPROVED'
                """,
                (request["request_id"],),
            ).fetchone()
            envelope = json.loads(row[0])
            envelope["payload"]["approved"] = False
            connection.execute(
                """
                UPDATE approval_events SET event_json=?
                WHERE request_id=? AND event_type='APPROVED'
                """,
                (json.dumps(envelope, sort_keys=True, separators=(",", ":")),
                 request["request_id"]),
            )
            connection.commit()
        finally:
            connection.close()

        with self.assertRaisesRegex(
            codehub_approval.CodehubApprovalError, "approval_event_signature_invalid"
        ):
            self.authority.verify_approval_ref(reference, self._expected())

    def test_event_ledger_is_append_only_under_normal_sql_operations(self):
        self.authority.request_approval(
            self.principal, self.scope, summary="Ledger imutável."
        )
        connection = sqlite3.connect(self.authority.database_path)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "UPDATE approval_events SET event_type='DENIED' WHERE event_id=1"
                )
            connection.rollback()
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("DELETE FROM approval_events WHERE event_id=1")
            connection.rollback()
        finally:
            connection.close()

    def test_signing_key_persists_and_is_private(self):
        first_key = self.authority._key
        second = codehub_approval.CodehubApprovalAuthority(self.root)
        self.assertEqual(first_key, second._key)
        mode = self.authority.key_path.stat().st_mode & 0o777
        self.assertEqual(mode, 0o600)
        self.assertEqual(self.authority.state_root.stat().st_mode & 0o777, 0o700)

    @unittest.skipUnless(shutil.which("git"), "Git is required for Broker approval integration")
    def test_signed_approval_authorizes_only_the_exact_mutating_broker_grant(self):
        parent = self.root.parent / "repositories"
        parent.mkdir()
        service = codehub.Codehub(self.root.parent / "ai-root")
        project = service.create_repository(str(parent), "approval-project")
        project_id = project["project"]["project_id"]
        worktree = service.create_worktree(project_id, "agent/approval-test")
        approval_authority = codehub_approval.CodehubApprovalAuthority(service.state_root)
        broker = codehub_broker.CodehubToolBroker(
            service, approval_verifier=approval_authority.verify_approval_ref
        )
        task = broker.create_task(
            project_id, worktree["worktree_id"], "Write one authorized file"
        )
        scope = {
            "task_id": task["task_id"],
            "project_id": project_id,
            "worktree_id": worktree["worktree_id"],
            "snapshot_id": task["base_commit"],
            "tool_ids": ["codehub.write_file"],
        }
        request = approval_authority.request_approval(
            self.principal, scope, summary="Criar um arquivo na worktree aprovada."
        )
        approval_authority.decide_request(
            request["request_id"], self.principal, approved=True
        )
        reference = approval_authority.approval_ref_for_request(
            request["request_id"], self.principal
        )

        grant = broker.issue_grant(
            task["task_id"],
            "codehub-agent-test",
            self.principal,
            allowed_tools=["codehub.write_file"],
            approval_ref=reference,
        )
        self.assertTrue(grant["grant_token"])
        self.assertEqual(grant["grant"]["approval_refs"], [reference])
        broker.revoke_grant(
            grant["grant"]["grant_id"], self.principal, reason="approval-replay-test"
        )

        with self.assertRaises(codehub_broker.CodehubBrokerError) as raised:
            broker.issue_grant(
                task["task_id"],
                "codehub-agent-test-replay",
                self.principal,
                allowed_tools=["codehub.write_file"],
                approval_ref=reference,
            )
        self.assertEqual(raised.exception.code, "approval_already_used")


    def test_signing_key_symlink_is_rejected(self):
        other_root = Path(self.temporary.name) / "other"
        other_root.mkdir()
        key = other_root / "key"
        key.write_bytes(b"x" * 32)
        linked_root = Path(self.temporary.name) / "linked"
        linked_root.mkdir()
        (linked_root / "approval-authority.key").symlink_to(key)
        with self.assertRaisesRegex(
            codehub_approval.CodehubApprovalError, "approval_signing_key_unsafe"
        ):
            codehub_approval.CodehubApprovalAuthority(linked_root)


if __name__ == "__main__":
    unittest.main()
