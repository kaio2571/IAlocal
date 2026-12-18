from __future__ import annotations

import datetime as dt
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import codehub
import codehub_broker


@unittest.skipUnless(shutil.which("git"), "Git is required for Codehub broker integration tests")
class CodehubToolBrokerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repository"
        self.repo.mkdir()
        self.ai_root = self.root / "ai-root"
        self._git(self.repo, "init", "-q")
        self._git(self.repo, "config", "user.name", "Broker Test")
        self._git(self.repo, "config", "user.email", "broker@example.invalid")
        (self.repo / "tracked.txt").write_text("base\n", encoding="utf-8")
        self._git(self.repo, "add", "--", "tracked.txt")
        self._git(self.repo, "commit", "-m", "initial")
        self.service = codehub.Codehub(self.ai_root)
        self.project_id = self.service.register_project(str(self.repo))["project"]["project_id"]
        self.worktree = self.service.create_worktree(self.project_id, "agent/broker-test")
        self.workspace = Path(self.worktree["path"])
        self.broker = codehub_broker.CodehubToolBroker(self.service, approval_verifier=self._approval_verifier)
        self.task = self.broker.create_task(self.project_id, self.worktree["worktree_id"], "Broker integration test")

    def tearDown(self):
        self.temp.cleanup()

    def _approval_verifier(self, approval_ref, expected_scope):
        if not isinstance(approval_ref, str) or not approval_ref.startswith("test-approval:"):
            raise ValueError("untrusted approval reference")
        return {
            **expected_scope,
            "approved": True,
            "approval_id": hashlib.sha256(approval_ref.encode("utf-8")).hexdigest()[:32],
            "issued_at": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
            "expires_at": (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)).isoformat().replace("+00:00", "Z"),
        }

    @staticmethod
    def _git(root: Path, *args: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            check=True, capture_output=True, text=True, timeout=10, shell=False,
        )
        return result.stdout.strip()

    def _grant(self, tools=None, approval_ref=None, **kwargs):
        allowed_tools = kwargs.pop("allowed_tools", tools)
        if allowed_tools is None:
            allowed_tools = [item["tool_id"] for item in self.broker.catalog()]
        if approval_ref is None and any(
            item["tool_id"] in allowed_tools and item["mutating"]
            for item in self.broker.catalog()
        ):
            approval_ref = "test-approval:broker-suite"
        return self.broker.issue_grant(
            self.task["task_id"], "agent-test", "user-test",
            allowed_tools=allowed_tools, approval_ref=approval_ref, **kwargs,
        )

    def test_catalog_is_versioned_and_excludes_shell_tests_and_merge(self):
        catalog = self.broker.catalog()
        ids = {item["tool_id"] for item in catalog}
        self.assertIn("codehub.read_file", ids)
        self.assertIn("codehub.write_file", ids)
        self.assertNotIn("shell", ids)
        self.assertFalse(any("test_run" in item["tool_id"] or "merge" in item["tool_id"] for item in catalog))
        self.assertTrue(all(item["schema_version"] == "0.2.0" for item in catalog))

    def test_read_and_list_are_scoped_to_assigned_worktree(self):
        (self.workspace / "src").mkdir()
        (self.workspace / "src" / "module.py").write_text("answer = 42\n", encoding="utf-8")
        (self.workspace / ".env").write_text("SECRET=do-not-read\n", encoding="utf-8")
        grant = self._grant(allowed_tools=["codehub.project_status", "codehub.list_files", "codehub.read_file"])
        status = self.broker.execute(grant["grant_token"], "codehub.project_status", {})
        self.assertEqual(status["data"]["branch"], "agent/broker-test")
        listing = self.broker.execute(grant["grant_token"], "codehub.list_files", {"path": "src"})
        self.assertEqual(listing["data"]["entries"][0]["name"], "module.py")
        read = self.broker.execute(grant["grant_token"], "codehub.read_file", {"path": "src/module.py"})
        self.assertEqual(read["data"]["content"], "answer = 42\n")
        with self.assertRaisesRegex(codehub_broker.CodehubBrokerError, "sensitive_path_blocked"):
            self.broker.execute(grant["grant_token"], "codehub.read_file", {"path": ".env"})
        self.assertFalse((self.repo / "src").exists())

    def test_write_requires_grant_approval_hash_precondition_and_idempotency(self):
        grant = self._grant(approval_ref="test-approval:task-1")
        args = {
            "path": "created.txt", "content": "first\n", "expected_sha256": None,
            "must_not_exist": True, "operation_id": "write-created-file-0001",
        }
        result = self.broker.execute(grant["grant_token"], "codehub.write_file", args)
        self.assertTrue(result["data"]["changed"])
        self.assertEqual((self.workspace / "created.txt").read_text(encoding="utf-8"), "first\n")
        with self.assertRaisesRegex(codehub_broker.CodehubBrokerError, "operation_already_processed"):
            self.broker.execute(grant["grant_token"], "codehub.write_file", args)

        current_hash = hashlib.sha256((self.workspace / "created.txt").read_bytes()).hexdigest()
        replace_args = {
            "path": "created.txt", "content": "second\n", "expected_sha256": current_hash,
            "must_not_exist": False, "operation_id": "write-created-file-0002",
        }
        self.broker.execute(grant["grant_token"], "codehub.write_file", replace_args)
        self.assertEqual((self.workspace / "created.txt").read_text(encoding="utf-8"), "second\n")
        stale_args = dict(replace_args, content="third\n", expected_sha256="0" * 64,
                          operation_id="write-created-file-0003")
        with self.assertRaisesRegex(codehub_broker.CodehubBrokerError, "stale_file_version"):
            self.broker.execute(grant["grant_token"], "codehub.write_file", stale_args)

    def test_mutation_grant_requires_approval_reference(self):
        with self.assertRaisesRegex(codehub_broker.CodehubBrokerError, "mutation_approval_reference_required"):
            self.broker.issue_grant(
                self.task["task_id"], "agent-test", "user-test",
                allowed_tools=["codehub.write_file"],
            )
        read_only = self._grant(allowed_tools=["codehub.read_file"])
        self.assertTrue(read_only["grant"]["approval_refs"] == [])

    def test_stage_commit_uses_only_selected_files_and_revokes_grant_after_head_moves(self):
        (self.workspace / "selected.txt").write_text("selected\n", encoding="utf-8")
        (self.workspace / "not-selected.txt").write_text("leave unstaged\n", encoding="utf-8")
        grant = self._grant()
        staged = self.broker.execute(
            grant["grant_token"], "codehub.stage_paths",
            {"paths": ["selected.txt"], "operation_id": "stage-selected-file-0001"},
        )
        self.assertEqual(staged["data"]["staged_paths"], ["selected.txt"])
        self.assertEqual(self._git(self.workspace, "diff", "--cached", "--name-only"), "selected.txt")
        commit = self.broker.execute(
            grant["grant_token"], "codehub.create_commit",
            {"message": "Add selected file", "operation_id": "commit-selected-file-0001"},
        )
        self.assertTrue(commit["data"]["commit"]["sha"])
        self.assertEqual(self._git(self.workspace, "show", "HEAD:selected.txt"), "selected")
        self.assertEqual(self._git(self.workspace, "status", "--short"), "?? not-selected.txt")
        self.assertFalse((self.repo / "selected.txt").exists())
        with self.assertRaisesRegex(codehub_broker.CodehubBrokerError, "grant_not_active"):
            self.broker.execute(grant["grant_token"], "codehub.project_status", {})

    def test_traversal_and_unknown_tools_are_rejected(self):
        grant = self._grant(allowed_tools=["codehub.read_file"])
        with self.assertRaises(codehub_broker.CodehubBrokerError):
            self.broker.execute(grant["grant_token"], "shell", {"command": "id"})
        with self.assertRaisesRegex(codehub_broker.CodehubBrokerError, "invalid_relative_path"):
            self.broker.execute(grant["grant_token"], "codehub.read_file", {"path": "../outside.txt"})

    def test_symlink_and_hardlink_reads_are_rejected(self):
        outside = self.root / "outside.txt"
        outside.write_text("outside\n", encoding="utf-8")
        (self.workspace / "link.txt").symlink_to(outside)
        (self.workspace / "hardlink.txt").hardlink_to(self.workspace / "tracked.txt")
        grant = self._grant(allowed_tools=["codehub.read_file"])
        with self.assertRaises(codehub_broker.CodehubBrokerError):
            self.broker.execute(grant["grant_token"], "codehub.read_file", {"path": "link.txt"})
        with self.assertRaisesRegex(codehub_broker.CodehubBrokerError, "regular_single_link_file_required"):
            self.broker.execute(grant["grant_token"], "codehub.read_file", {"path": "hardlink.txt"})

    def test_revoked_grant_is_rejected_and_invocation_log_is_append_only(self):
        grant = self._grant(allowed_tools=["codehub.project_status"])
        self.broker.execute(grant["grant_token"], "codehub.project_status", {})
        self.broker.revoke_grant(grant["grant"]["grant_id"], "user-test", "test-revoke")
        with self.assertRaisesRegex(codehub_broker.CodehubBrokerError, "grant_not_active"):
            self.broker.execute(grant["grant_token"], "codehub.project_status", {})
        with self.service._db() as db:
            count = db.execute("SELECT COUNT(*) FROM codehub_tool_invocations").fetchone()[0]
            with self.assertRaisesRegex(Exception, "tool_invocations_are_append_only"):
                db.execute("DELETE FROM codehub_tool_invocations")

    def test_grant_token_is_not_persisted_in_plaintext(self):
        grant = self._grant(allowed_tools=["codehub.project_status"])
        with self.service._db() as db:
            row = db.execute(
                "SELECT token_sha256,envelope_json FROM codehub_execution_grants WHERE grant_id=?",
                (grant["grant"]["grant_id"],),
            ).fetchone()
        self.assertNotIn(grant["grant_token"], row["envelope_json"])
        self.assertEqual(row["token_sha256"], hashlib.sha256(grant["grant_token"].encode()).hexdigest())

    def test_workspace_head_mismatch_blocks_old_grant(self):
        grant = self._grant(allowed_tools=["codehub.project_status"])
        (self.workspace / "external.txt").write_text("external\n", encoding="utf-8")
        self._git(self.workspace, "add", "--", "external.txt")
        self._git(self.workspace, "commit", "-m", "external commit")
        with self.assertRaisesRegex(codehub_broker.CodehubBrokerError, "stale_workspace_head"):
            self.broker.execute(grant["grant_token"], "codehub.project_status", {})


    def test_mutating_grant_fails_closed_without_trusted_approval_verifier(self):
        broker_without_verifier = codehub_broker.CodehubToolBroker(self.service)
        with self.assertRaisesRegex(
            codehub_broker.CodehubBrokerError, "authenticated_approval_authority_unavailable"
        ):
            broker_without_verifier.issue_grant(
                self.task["task_id"], "agent-test", "user-test",
                allowed_tools=["codehub.write_file"], approval_ref="test-approval:forged",
            )

    def test_approval_receipt_is_scope_bound_and_single_use(self):
        def wrong_principal(reference, expected_scope):
            return {
                **expected_scope,
                "approved": True,
                "approved_by": "another-user",
                "approval_id": hashlib.sha256(reference.encode("utf-8")).hexdigest()[:32],
                "issued_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                "expires_at": (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)).isoformat(),
            }

        broker_with_bad_verifier = codehub_broker.CodehubToolBroker(
            self.service, approval_verifier=wrong_principal
        )
        with self.assertRaisesRegex(codehub_broker.CodehubBrokerError, "approval_scope_mismatch"):
            broker_with_bad_verifier.issue_grant(
                self.task["task_id"], "agent-test", "user-test",
                allowed_tools=["codehub.write_file"], approval_ref="test-approval:wrong-principal",
            )

        reference = "test-approval:one-time"
        grant = self._grant(allowed_tools=["codehub.write_file"], approval_ref=reference)
        self.broker.revoke_grant(grant["grant"]["grant_id"], "user-test", "test-revoke")
        with self.assertRaisesRegex(codehub_broker.CodehubBrokerError, "approval_already_used"):
            self.broker.issue_grant(
                self.task["task_id"], "agent-test", "user-test",
                allowed_tools=["codehub.write_file"], approval_ref=reference,
            )

    def test_concurrent_compare_and_replace_accepts_only_one_matching_hash(self):
        target = self.workspace / "same.txt"
        target.write_text("original\n", encoding="utf-8")
        expected = hashlib.sha256(target.read_bytes()).hexdigest()
        barrier = threading.Barrier(3)
        outcomes = []
        failures = []

        def replace(content):
            barrier.wait(timeout=3)
            try:
                outcomes.append(self.broker._write_file(self.workspace, {
                    "path": "same.txt", "content": content, "expected_sha256": expected,
                    "must_not_exist": False,
                }))
            except Exception as exc:
                failures.append(exc)

        workers = [
            threading.Thread(target=replace, args=("first\n",)),
            threading.Thread(target=replace, args=("second\n",)),
        ]
        for worker in workers:
            worker.start()
        barrier.wait(timeout=3)
        for worker in workers:
            worker.join(timeout=5)
        self.assertTrue(all(not worker.is_alive() for worker in workers))
        self.assertEqual(len(outcomes), 1)
        self.assertEqual(len(failures), 1)
        self.assertIsInstance(failures[0], codehub_broker.CodehubBrokerError)
        self.assertIn(failures[0].code, {"stale_file_version", "file_changed_before_replace"})
        self.assertIn(target.read_text(encoding="utf-8"), {"first\n", "second\n"})

    def test_byte_budget_reservation_blocks_concurrent_overcommit(self):
        payload = self.workspace / "payload.bin"
        payload.write_bytes(b"12345678")
        grant = self._grant(allowed_tools=["codehub.read_file"], max_bytes=10)
        entered = threading.Event()
        release = threading.Event()
        original_dispatch = self.broker._dispatch
        first_result, first_error = [], []

        def delayed_dispatch(tool_id, args, grant_row, envelope):
            entered.set()
            if not release.wait(timeout=5):
                raise RuntimeError("test dispatch release timed out")
            return original_dispatch(tool_id, args, grant_row, envelope)

        self.broker._dispatch = delayed_dispatch

        def first_read():
            try:
                first_result.append(self.broker.execute(
                    grant["grant_token"], "codehub.read_file", {"path": "payload.bin", "max_bytes": 8}
                ))
            except Exception as exc:
                first_error.append(exc)

        worker = threading.Thread(target=first_read)
        worker.start()
        self.assertTrue(entered.wait(timeout=3))
        with self.assertRaisesRegex(codehub_broker.CodehubBrokerError, "grant_byte_budget_exceeded"):
            self.broker.execute(
                grant["grant_token"], "codehub.read_file", {"path": "payload.bin", "max_bytes": 8}
            )
        release.set()
        worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.assertFalse(first_error)
        self.assertEqual(first_result[0]["data"]["size_bytes"], 8)
        with self.service._db() as db:
            row = db.execute(
                "SELECT bytes_used,bytes_reserved FROM codehub_execution_grants WHERE grant_id=?",
                (grant["grant"]["grant_id"],),
            ).fetchone()
        self.assertEqual(row["bytes_used"], 8)
        self.assertEqual(row["bytes_reserved"], 0)

    def test_finish_task_revokes_grant_and_marks_task_terminal(self):
        grant = self._grant(allowed_tools=["codehub.project_status"])
        grant_id = grant["grant"]["grant_id"]

        self.broker.finish_task(self.task["task_id"], "user-test", status="completed")
        self.broker.finish_task(self.task["task_id"], "user-test", status="completed")

        with self.service._db() as db:
            task = db.execute(
                "SELECT status FROM codehub_tasks WHERE task_id=?",
                (self.task["task_id"],),
            ).fetchone()
            stored_grant = db.execute(
                "SELECT status FROM codehub_execution_grants WHERE grant_id=?",
                (grant_id,),
            ).fetchone()
        self.assertEqual(task["status"], "completed")
        self.assertEqual(stored_grant["status"], "revoked")
        with self.assertRaises(codehub_broker.CodehubBrokerError):
            self.broker.execute(
                grant["grant_token"], "codehub.project_status", {}
            )

    def test_finish_task_rejects_terminal_transition_while_invocation_is_active(self):
        grant = self._grant(allowed_tools=["codehub.project_status"])
        with self.service._db() as db:
            db.execute(
                """
                INSERT INTO codehub_tool_active_invocations(
                    invocation_id,grant_id,tool_id,reserved_bytes,expires_at
                ) VALUES(?,?,?,?,?)
                """,
                ("f" * 32, grant["grant"]["grant_id"], "codehub.project_status", 0,
                 (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=1)).isoformat().replace("+00:00", "Z")),
            )
        with self.assertRaisesRegex(
            codehub_broker.CodehubBrokerError, "task_invocation_still_active"
        ):
            self.broker.finish_task(self.task["task_id"], "user-test", status="completed")

    def test_manifest_concurrency_limit_is_enforced(self):
        grant = self._grant(allowed_tools=["codehub.write_file"], max_bytes=16)
        entered = threading.Event()
        release = threading.Event()
        original_dispatch = self.broker._dispatch
        first_result, first_error = [], []

        def delayed_dispatch(tool_id, args, grant_row, envelope):
            entered.set()
            if not release.wait(timeout=5):
                raise RuntimeError("test dispatch release timed out")
            return original_dispatch(tool_id, args, grant_row, envelope)

        self.broker._dispatch = delayed_dispatch

        def first_write():
            try:
                first_result.append(self.broker.execute(
                    grant["grant_token"], "codehub.write_file", {
                        "path": "first.txt", "content": "first", "expected_sha256": None,
                        "must_not_exist": True, "operation_id": "concurrency-write-0001",
                    }
                ))
            except Exception as exc:
                first_error.append(exc)

        worker = threading.Thread(target=first_write)
        worker.start()
        self.assertTrue(entered.wait(timeout=3))
        with self.assertRaisesRegex(codehub_broker.CodehubBrokerError, "tool_concurrency_limit"):
            self.broker.execute(
                grant["grant_token"], "codehub.write_file", {
                    "path": "second.txt", "content": "other", "expected_sha256": None,
                    "must_not_exist": True, "operation_id": "concurrency-write-0002",
                }
            )
        release.set()
        worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.assertFalse(first_error)
        self.assertTrue(first_result[0]["data"]["changed"])
        self.assertTrue((self.workspace / "first.txt").exists())
        self.assertFalse((self.workspace / "second.txt").exists())


if __name__ == "__main__":
    unittest.main()
