from __future__ import annotations

import hashlib
import multiprocessing
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from artifact_workspace import ArtifactWorkspace, ArtifactWorkspaceError


def _process_writer(root: str, workspace_id: str, expected_head: str, content: str, queue) -> None:
    workspace = ArtifactWorkspace(root, workspace_id)
    try:
        receipt = workspace.commit_files("main", {"index.html": content},
                                         expected_head=expected_head, message=content)
        queue.put(("pass", receipt["commit_id"]))
    except ArtifactWorkspaceError as exc:
        queue.put(("fail", exc.code))


class ArtifactWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspace"
        self.workspace = ArtifactWorkspace(self.root, "session-001")
        created = self.workspace.initialize(initial_files={"index.html": "<h1>Initial</h1>", "assets/site.css": "body{}"})
        self.head = created["head"]

    def tearDown(self):
        self.temp.cleanup()

    def test_manifest_and_initial_snapshot_are_persisted(self):
        self.assertTrue((self.root / "manifest.json").is_file())
        snapshot = self.workspace.read_snapshot()
        self.assertEqual(snapshot["head"], self.head)
        self.assertEqual(snapshot["files"]["index.html"], b"<h1>Initial</h1>")
        self.assertEqual(snapshot["files"]["assets/site.css"], b"body{}")

    def test_blob_is_content_addressed_and_commit_is_immutable(self):
        result = self.workspace.commit_files("main", {"index.html": "<h1>Updated</h1>"},
                                             expected_head=self.head, message="Update heading")
        digest = hashlib.sha256(b"<h1>Updated</h1>").hexdigest()
        blob = self.root / "blobs" / "sha256" / digest[:2] / digest
        self.assertTrue(blob.is_file())
        commit_path = self.root / "commits" / (result["commit_id"] + ".json")
        original = commit_path.read_bytes()
        with self.assertRaises(ArtifactWorkspaceError):
            self.workspace._atomic_write(commit_path, b"tampered", immutable=True)
        self.assertEqual(commit_path.read_bytes(), original)

    def test_branch_starts_at_exact_source_head_and_is_isolated(self):
        branch = self.workspace.create_branch("feature/ui", expected_source_head=self.head)
        self.assertEqual(branch["head"], self.head)
        result = self.workspace.commit_files("feature/ui", {"index.html": "feature"},
                                             expected_head=self.head, message="Feature change")
        self.assertEqual(self.workspace.head("main")["head"], self.head)
        self.assertEqual(self.workspace.head("feature/ui")["head"], result["commit_id"])

    def test_stale_head_and_revision_are_rejected(self):
        first = self.workspace.commit_files("main", {"index.html": "one"},
                                            expected_head=self.head, expected_revision=0, message="First")
        with self.assertRaisesRegex(ArtifactWorkspaceError, "artifact_workspace_stale_revision"):
            self.workspace.commit_files("main", {"index.html": "stale"},
                                        expected_head=self.head, message="Stale write")
        with self.assertRaisesRegex(ArtifactWorkspaceError, "artifact_workspace_stale_revision"):
            self.workspace.create_branch("stale", expected_source_head=first["commit_id"],
                                         expected_source_revision=0)

    def test_invalid_paths_and_symlinks_are_rejected(self):
        for path in ("../escape", "/absolute", "a/../../b", "C:/outside", "a\\b"):
            with self.subTest(path=path), self.assertRaises(ArtifactWorkspaceError):
                self.workspace.commit_files("main", {path: "x"}, expected_head=self.head, message="Bad path")
        external = Path(self.temp.name) / "external"
        external.mkdir()
        link = self.root / "blobs" / "sha256" / "aa"
        link.symlink_to(external, target_is_directory=True)
        with self.assertRaisesRegex(ArtifactWorkspaceError, "artifact_workspace_symlink_rejected"):
            self.workspace._get_blob("aa" + "0" * 62)

    def test_limits_are_persisted_across_reopen(self):
        custom_root = Path(self.temp.name) / "custom"
        custom = ArtifactWorkspace(custom_root, "custom", limits={"max_file_bytes": 32})
        custom.initialize()
        reopened = ArtifactWorkspace(custom_root, "custom")
        with self.assertRaisesRegex(ArtifactWorkspaceError, "artifact_workspace_file_size_limit"):
            reopened.commit_files("main", {"large.txt": "x" * 33},
                                  expected_head=reopened.head()["head"], message="Too large")

    def test_workspace_storage_quota_counts_unique_blobs_and_persists(self):
        quota_root = Path(self.temp.name) / "quota"
        limited = ArtifactWorkspace(quota_root, "quota", limits={"max_workspace_bytes": 64})
        limited.initialize(initial_files={"a.txt": "a" * 32})
        reopened = ArtifactWorkspace(quota_root, "quota")
        head = reopened.head()["head"]
        with self.assertRaisesRegex(ArtifactWorkspaceError, "artifact_workspace_storage_limit"):
            reopened.commit_files("main", {"b.txt": "b" * 40}, expected_head=head, message="Exceed disk quota")
        ok = reopened.commit_files("main", {"a.txt": "a" * 32}, expected_head=head, message="Reuse blob")
        self.assertTrue(ok["commit_id"])

    def test_recovery_verifies_reachable_data_and_cleans_only_temp_files(self):
        temp_file = self.root / "tmp" / ".tmp-abandoned"
        temp_file.write_text("partial", encoding="utf-8")
        result = self.workspace.recover()
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["temporary_files_removed"], 1)
        self.assertFalse(temp_file.exists())

    def test_blob_corruption_is_detected(self):
        snapshot = self.workspace.read_snapshot()
        digest = snapshot["commit"]["files"]["index.html"]["sha256"]
        blob = self.root / "blobs" / "sha256" / digest[:2] / digest
        blob.write_bytes(b"corrupt")
        with self.assertRaisesRegex(ArtifactWorkspaceError, "artifact_workspace_blob_integrity_failed"):
            self.workspace.verify()

    def test_retention_prunes_only_unreachable_objects(self):
        first = self.workspace.commit_files("main", {"index.html": "v1"},
                                             expected_head=self.head, message="v1")
        self.workspace.commit_files("main", {"index.html": "v2"},
                                     expected_head=first["commit_id"], message="v2")
        removed = self.workspace.prune_unreachable()
        self.assertEqual(removed, {"removed_commits": 0, "removed_blobs": 0})
        self.assertEqual(self.workspace.read_file("main", "index.html"), b"v2")
        self.assertEqual(self.workspace.verify()["status"], "passed")

    def test_surgical_edits_reuse_existing_artifact_editing_contract(self):
        result = self.workspace.commit_surgical_edits(
            "main", [{"filename": "index.html", "language": "html", "editable": True}],
            [{"filename": "index.html", "operations": [{
                "find": "<h1>Initial</h1>", "replace": "<h1>Revised</h1>",
                "reason": "Update title only",
            }]}], expected_head=self.head, message="Surgical title update")
        self.assertEqual(self.workspace.read_file("main", "index.html"), b"<h1>Revised</h1>")
        self.assertEqual(result["edit"]["operation_count"], 1)

    def test_reopen_after_process_restart_recovers_same_commit(self):
        first = self.workspace.commit_files("main", {"index.html": "durable"},
                                            expected_head=self.head, message="Durable commit")
        reopened = ArtifactWorkspace(self.root, "session-001")
        recovered = reopened.recover()
        self.assertEqual(recovered["status"], "passed")
        self.assertEqual(reopened.head()["head"], first["commit_id"])
        self.assertEqual(reopened.read_file("main", "index.html"), b"durable")

    def test_explicit_compaction_preserves_tree_and_prunes_old_history(self):
        first = self.workspace.commit_files("main", {"index.html": "v1"},
                                            expected_head=self.head, message="v1")
        branch = self.workspace.create_branch("keep/history", expected_source_head=first["commit_id"])
        second = self.workspace.commit_files("main", {"index.html": "v2"},
                                             expected_head=first["commit_id"], message="v2")
        checkpoint = self.workspace.compact_branch_history("main", expected_head=second["commit_id"])
        checkpoint_commit = self.workspace._load_commit(checkpoint["commit_id"])
        self.assertEqual(checkpoint_commit["parents"], [])
        self.assertEqual(self.workspace.read_file("main", "index.html"), b"v2")
        self.workspace.delete_branch("keep/history", expected_head=branch["head"])
        removed = self.workspace.prune_unreachable()
        self.assertGreaterEqual(removed["removed_commits"], 3)
        self.assertEqual(self.workspace.verify()["status"], "passed")

    def test_default_branch_cannot_be_deleted_and_branch_delete_checks_head(self):
        with self.assertRaisesRegex(ArtifactWorkspaceError, "artifact_workspace_default_branch_protected"):
            self.workspace.delete_branch("main", expected_head=self.head)
        branch = self.workspace.create_branch("temporary", expected_source_head=self.head)
        with self.assertRaisesRegex(ArtifactWorkspaceError, "artifact_workspace_stale_revision"):
            self.workspace.delete_branch("temporary", expected_head="0" * 64)
        self.workspace.delete_branch("temporary", expected_head=branch["head"])

    def test_cross_process_compare_and_swap_serializes_writers(self):
        context = multiprocessing.get_context("spawn")
        queue = context.Queue()
        processes = [context.Process(target=_process_writer,
                                     args=(str(self.root), "session-001", self.head, value, queue))
                     for value in ("process-a", "process-b")]
        for process in processes:
            process.start()
        for process in processes:
            process.join(timeout=10)
        results = [queue.get(timeout=2) for _ in processes]
        self.assertTrue(all(process.exitcode == 0 for process in processes))
        self.assertEqual(sum(item[0] == "pass" for item in results), 1)
        self.assertEqual(sum(item[0] == "fail" for item in results), 1)
        self.assertEqual(self.workspace.verify()["status"], "passed")

    def test_concurrent_compare_and_swap_allows_only_one_writer(self):
        outcomes = []
        barrier = threading.Barrier(3)
        def writer(content: str):
            barrier.wait()
            try:
                receipt = self.workspace.commit_files("main", {"index.html": content},
                                                      expected_head=self.head, message=content)
                outcomes.append(("pass", receipt["commit_id"]))
            except ArtifactWorkspaceError as exc:
                outcomes.append(("fail", exc.code))
        threads = [threading.Thread(target=writer, args=(value,)) for value in ("alpha", "beta")]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join(timeout=5)
        self.assertEqual(sum(item[0] == "pass" for item in outcomes), 1)
        self.assertEqual(sum(item[0] == "fail" for item in outcomes), 1)
        self.assertEqual(self.workspace.verify()["status"], "passed")


if __name__ == "__main__":
    unittest.main()
