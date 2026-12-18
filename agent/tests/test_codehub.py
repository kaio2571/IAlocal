from __future__ import annotations

import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import codehub


@unittest.skipUnless(shutil.which("git"), "Git is required for Codehub integration tests")
class CodehubTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.repo = self.root / "repository"
        self.repo.mkdir()
        self.ai_root = self.root / "ai-root"
        self._git(self.repo, "init", "-q")
        self._git(self.repo, "config", "user.name", "Codehub Test")
        self._git(self.repo, "config", "user.email", "codehub-test@example.invalid")
        (self.repo / "tracked.txt").write_text("base\n", encoding="utf-8")
        self._git(self.repo, "add", "--", "tracked.txt")
        self._git(self.repo, "commit", "-m", "initial")
        self.service = codehub.Codehub(self.ai_root)
        registered = self.service.register_project(str(self.repo))
        self.project_id = registered["project"]["project_id"]

    def tearDown(self):
        self.temporary.cleanup()

    @staticmethod
    def _git(root: Path, *args: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            check=True, capture_output=True, text=True, timeout=10, shell=False,
        )
        return result.stdout.strip()

    def test_database_is_private_and_project_registration_is_idempotent(self):
        database = self.ai_root / "Agents" / "ialocal-agent" / "state" / "codehub" / "codehub.sqlite3"
        directory = database.parent
        self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(database.stat().st_mode), 0o600)
        first = self.service.register_project(str(self.repo))
        second = self.service.register_project(str(self.repo))
        self.assertEqual(first["project"]["project_id"], second["project"]["project_id"])
        self.assertEqual(self.service.list_projects()["count"], 1)

    def test_repository_subdirectory_and_bare_repository_are_rejected(self):
        nested = self.repo / "nested"
        nested.mkdir()
        with self.assertRaisesRegex(codehub.CodehubError, "select_repository_root_not_subdirectory"):
            self.service.register_project(str(nested))
        bare = self.root / "bare.git"
        self._git(self.root, "init", "--bare", str(bare))
        with self.assertRaisesRegex(codehub.CodehubError, "bare_repositories_not_supported"):
            self.service.register_project(str(bare))

    def test_branch_and_worktree_are_created_without_switching_original_checkout(self):
        original_head = self._git(self.repo, "rev-parse", "HEAD")
        original_branch = self._git(self.repo, "branch", "--show-current")
        result = self.service.create_worktree(self.project_id, "feature/codehub-test")
        self.assertEqual(result["branch"], "feature/codehub-test")
        self.assertEqual(self._git(self.repo, "rev-parse", "HEAD"), original_head)
        self.assertEqual(self._git(self.repo, "branch", "--show-current"), original_branch)
        self.assertTrue(Path(result["path"]).is_dir())
        self.assertEqual(self._git(Path(result["path"]), "branch", "--show-current"), "feature/codehub-test")
        with self.assertRaisesRegex(codehub.CodehubError, "branch_already_exists"):
            self.service.create_worktree(self.project_id, "feature/codehub-test")

    def test_create_repository_from_scratch_bootstraps_and_registers_initial_commit(self):
        parent = self.root / "new-projects"
        parent.mkdir()
        result = self.service.create_repository(str(parent), "fresh-project")

        repository = parent / "fresh-project"
        self.assertEqual(result["project"]["name"], "fresh-project")
        self.assertEqual(Path(result["project"]["root_path"]), repository.resolve())
        self.assertEqual(self._git(repository, "branch", "--show-current"), "main")
        self.assertEqual(self._git(repository, "log", "-1", "--pretty=%s"), "Initial commit")
        self.assertEqual(
            (repository / "README.md").read_text(encoding="utf-8"),
            "# fresh-project\\n\\nRepositório criado localmente pelo IALocal CodeHub.\\n",
        )
        self.assertEqual(self._git(repository, "status", "--short"), "")
        self.assertEqual(self.service.list_projects()["count"], 2)

    def test_create_repository_rejects_unsafe_names_and_existing_destinations(self):
        parent = self.root / "new-projects"
        parent.mkdir()
        for invalid_name in ("", ".", "..", "../outside", "nested/repository", ".git", " bad"):
            with self.subTest(name=invalid_name):
                with self.assertRaisesRegex(codehub.CodehubError, "invalid_repository_name"):
                    self.service.create_repository(str(parent), invalid_name)

        existing = parent / "already-there"
        existing.mkdir()
        with self.assertRaisesRegex(codehub.CodehubError, "repository_path_already_exists"):
            self.service.create_repository(str(parent), "already-there")

    def test_create_repository_rejects_invalid_parent_and_branch(self):
        with self.assertRaisesRegex(codehub.CodehubError, "repository_parent_must_be_absolute"):
            self.service.create_repository("relative/path", "fresh")
        with self.assertRaisesRegex(codehub.CodehubError, "invalid_initial_branch"):
            self.service.create_repository(str(self.root), "fresh", "invalid branch")

    def test_path_traversal_is_rejected_before_git_add(self):
        with self.assertRaisesRegex(codehub.CodehubError, "invalid_relative_path"):
            self.service.stage_paths(self.project_id, ["../outside.txt"])
        self.assertEqual(self._git(self.repo, "diff", "--cached", "--name-only"), "")

    def test_staging_rejects_symlinked_parent_directories(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "secret.txt").write_text("do not stage\\n", encoding="utf-8")
        (self.repo / "linked-dir").symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(codehub.CodehubError, "stage_symlink_parent_rejected"):
            self.service.stage_paths(self.project_id, ["linked-dir/secret.txt"])
        self.assertEqual(self._git(self.repo, "diff", "--cached", "--name-only"), "")

    def test_custom_git_filters_are_rejected(self):
        self._git(self.repo, "config", "filter.external.clean", "cat")
        self._git(self.repo, "config", "filter.external.smudge", "cat")
        with self.assertRaisesRegex(codehub.CodehubError, "custom_git_filters_not_supported"):
            self.service.project(self.project_id)

    def test_global_git_filter_drivers_are_neutralized_before_staging(self):
        global_config = self.root / "global-gitconfig"
        marker = self.root / "global-filter-was-executed"
        filter_command = self.root / "global-filter.sh"
        filter_command.write_text(
            "#!/bin/sh\ncat\ntouch " + str(marker) + "\n",
            encoding="utf-8",
        )
        filter_command.chmod(0o700)
        subprocess.run(
            ["git", "config", "--file", str(global_config), "filter.globaltest.clean", str(filter_command)],
            check=True, capture_output=True, timeout=10, shell=False,
        )
        subprocess.run(
            ["git", "config", "--file", str(global_config), "filter.globaltest.required", "true"],
            check=True, capture_output=True, timeout=10, shell=False,
        )
        (self.repo / ".gitattributes").write_text("payload.txt filter=globaltest\n", encoding="utf-8")
        (self.repo / "payload.txt").write_text("raw payload\n", encoding="utf-8")
        previous_global = os.environ.get("GIT_CONFIG_GLOBAL")
        os.environ["GIT_CONFIG_GLOBAL"] = str(global_config)
        try:
            self.service.stage_paths(self.project_id, ["payload.txt"])
        finally:
            if previous_global is None:
                os.environ.pop("GIT_CONFIG_GLOBAL", None)
            else:
                os.environ["GIT_CONFIG_GLOBAL"] = previous_global
        self.assertFalse(marker.exists(), "A host-global Git filter must never execute inside Codehub")
        self.assertEqual(self._git(self.repo, "diff", "--cached", "--name-only"), "payload.txt")

    def test_fsmonitor_command_is_not_executed_by_codehub(self):
        marker = self.root / "fsmonitor-was-executed"
        hook = self.root / "fsmonitor.sh"
        hook.write_text("#!/bin/sh\\ntouch " + str(marker) + "\\n", encoding="utf-8")
        hook.chmod(0o700)
        self._git(self.repo, "config", "core.fsmonitor", str(hook))
        self.service.project(self.project_id)
        self.assertFalse(marker.exists())

    def test_inherited_git_dir_cannot_redirect_registered_repository_commands(self):
        other = self.root / "other-repository"
        other.mkdir()
        self._git(other, "init", "-q")
        (other / "different.txt").write_text("different repository\n", encoding="utf-8")
        self._git(other, "add", "--", "different.txt")
        self._git(other, "config", "user.name", "Other")
        self._git(other, "config", "user.email", "other@example.invalid")
        self._git(other, "commit", "-m", "other repository")
        previous = os.environ.get("GIT_DIR")
        os.environ["GIT_DIR"] = str(other / ".git")
        try:
            current = self.service.project(self.project_id)
        finally:
            if previous is None:
                os.environ.pop("GIT_DIR", None)
            else:
                os.environ["GIT_DIR"] = previous
        self.assertEqual(current["project"]["root_path"], str(self.repo.resolve()))
        self.assertNotEqual(current["git"]["head"], self._git(other, "rev-parse", "HEAD"))

    def test_selected_files_can_be_staged_and_committed_in_isolated_worktree_without_hooks(self):
        worktree = self.service.create_worktree(self.project_id, "feature/codehub-stage")
        workspace = Path(worktree["path"])
        (workspace / "selected.txt").write_text("selected\n", encoding="utf-8")
        (workspace / "not-selected.txt").write_text("not staged\n", encoding="utf-8")
        hooks = self.repo / ".git" / "hooks"
        hooks.mkdir(exist_ok=True)
        marker = self.root / "hook-ran"
        hook = hooks / "pre-commit"
        hook.write_text("#!/bin/sh\ntouch " + str(marker) + "\n", encoding="utf-8")
        hook.chmod(0o700)

        staged = self.service.stage_paths(self.project_id, ["selected.txt"], worktree["worktree_id"])
        self.assertIn("selected.txt", staged["git"]["status"])
        self.assertNotIn("not-selected.txt", self._git(workspace, "diff", "--cached", "--name-only"))

        result = self.service.create_commit(
            self.project_id, "Add selected file", worktree["worktree_id"]
        )
        self.assertFalse(result["hooks_executed"])
        self.assertEqual(self._git(workspace, "show", "HEAD:selected.txt"), "selected")
        self.assertEqual(self._git(workspace, "status", "--short"), "?? not-selected.txt")
        self.assertFalse(marker.exists())
        self.assertFalse((self.repo / "selected.txt").exists())

    def test_commit_on_main_or_master_requires_a_development_worktree(self):
        (self.repo / "blocked.txt").write_text("do not commit on main\n", encoding="utf-8")
        self.service.stage_paths(self.project_id, ["blocked.txt"])
        with self.assertRaisesRegex(codehub.CodehubError, "protected_branch_requires_new_worktree"):
            self.service.create_commit(self.project_id, "Blocked direct main commit")
        self.assertEqual(self._git(self.repo, "rev-parse", "HEAD"), self.service.project(self.project_id)["git"]["head"])

    def test_checkpoint_restores_staged_unstaged_and_untracked_state_in_new_worktree(self):
        tracked = self.repo / "tracked.txt"
        tracked.write_text("staged version\n", encoding="utf-8")
        self._git(self.repo, "add", "--", "tracked.txt")
        tracked.write_text("working tree version\n", encoding="utf-8")
        new_file = self.repo / "new-file.txt"
        new_file.write_text("untracked payload\n", encoding="utf-8")
        original_head = self._git(self.repo, "rev-parse", "HEAD")

        checkpoint = self.service.create_checkpoint(self.project_id)
        restored = self.service.restore_checkpoint(self.project_id, checkpoint["checkpoint_id"])
        destination = Path(restored["path"])
        self.assertTrue(destination.is_dir())
        self.assertEqual(tracked.read_text(encoding="utf-8"), "working tree version\n")
        self.assertEqual(self._git(self.repo, "rev-parse", "HEAD"), original_head)
        self.assertEqual((destination / "tracked.txt").read_text(encoding="utf-8"), "working tree version\n")
        self.assertEqual((destination / "new-file.txt").read_text(encoding="utf-8"), "untracked payload\n")
        self.assertEqual(self._git(destination, "show", ":tracked.txt"), "staged version")
        self.assertIn("MM tracked.txt", self._git(destination, "status", "--short"))
        self.assertIn("?? new-file.txt", self._git(destination, "status", "--short"))
        self.assertEqual(restored["checkpoint_id"], checkpoint["checkpoint_id"])

    def test_checkpoint_is_scoped_to_selected_worktree(self):
        worktree = self.service.create_worktree(self.project_id, "feature/checkpoint-scope")
        workspace = Path(worktree["path"])
        (workspace / "workspace-only.txt").write_text("isolated state\n", encoding="utf-8")
        checkpoint = self.service.create_checkpoint(self.project_id, worktree["worktree_id"])
        self.assertEqual(len(self.service.project(self.project_id)["checkpoints"]), 0)
        self.assertEqual(
            self.service.project(self.project_id, worktree["worktree_id"])["checkpoints"][0]["checkpoint_id"],
            checkpoint["checkpoint_id"],
        )
        restored = self.service.restore_checkpoint(self.project_id, checkpoint["checkpoint_id"])
        self.assertEqual((Path(restored["path"]) / "workspace-only.txt").read_text(encoding="utf-8"), "isolated state\n")
        self.assertFalse((self.repo / "workspace-only.txt").exists())

    def test_checkpoint_preserves_untracked_file_permissions(self):
        file_path = self.repo / "executable.sh"
        file_path.write_text("#!/bin/sh\\necho safe\\n", encoding="utf-8")
        file_path.chmod(0o750)
        checkpoint = self.service.create_checkpoint(self.project_id)
        restored = self.service.restore_checkpoint(self.project_id, checkpoint["checkpoint_id"])
        result = Path(restored["path"]) / "executable.sh"
        self.assertEqual(stat.S_IMODE(result.stat().st_mode), 0o750)

    def test_checkpoint_rejects_untracked_symlinks_and_does_not_follow_them(self):
        outside = self.root / "outside.txt"
        outside.write_text("secret\n", encoding="utf-8")
        (self.repo / "linked.txt").symlink_to(outside)
        with self.assertRaisesRegex(codehub.CodehubError, "checkpoint_untracked_symlink_not_supported"):
            self.service.create_checkpoint(self.project_id)
        self.assertEqual(outside.read_text(encoding="utf-8"), "secret\n")

    def test_checkpoint_integrity_is_verified_before_restore(self):
        checkpoint = self.service.create_checkpoint(self.project_id)
        database = self.ai_root / "Agents" / "ialocal-agent" / "state" / "codehub"
        file_path = database / "checkpoints" / self.project_id / checkpoint["checkpoint_id"] / "staged.patch"
        file_path.write_bytes(b"tampered")
        with self.assertRaisesRegex(codehub.CodehubError, "checkpoint_integrity_mismatch"):
            self.service.restore_checkpoint(self.project_id, checkpoint["checkpoint_id"])

    def test_events_are_append_only(self):
        import sqlite3
        database = self.ai_root / "Agents" / "ialocal-agent" / "state" / "codehub" / "codehub.sqlite3"
        connection = sqlite3.connect(database)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE events SET event_type='ALTERED' WHERE event_id=1")
            connection.rollback()
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("DELETE FROM events WHERE event_id=1")
            connection.rollback()
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
