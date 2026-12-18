from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import codehub
import codehub_broker
import codehub_tool_adapter


@unittest.skipUnless(shutil.which("git"), "Git is required for CodeHub tool adapter tests")
class CodehubToolAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.repository = self.root / "repository"
        self.repository.mkdir()
        self.ai_root = self.root / "ai-root"
        self._git(self.repository, "init", "-q")
        self._git(self.repository, "config", "user.name", "Tool Adapter Test")
        self._git(self.repository, "config", "user.email", "tool-adapter@example.invalid")
        (self.repository / "README.md").write_text("# adapter fixture\n", encoding="utf-8")
        self._git(self.repository, "add", "--", "README.md")
        self._git(self.repository, "commit", "-m", "initial")
        self.service = codehub.Codehub(self.ai_root)
        self.project_id = self.service.register_project(str(self.repository))["project"]["project_id"]
        self.worktree = self.service.create_worktree(self.project_id, "agent/tool-adapter-test")
        self.broker = codehub_broker.CodehubToolBroker(self.service)
        self.task = self.broker.create_task(
            self.project_id, self.worktree["worktree_id"], "Read repository files"
        )
        self.adapter = codehub_tool_adapter.CodehubToolAdapter(self.broker)

    def tearDown(self):
        self.temporary.cleanup()

    @staticmethod
    def _git(root: Path, *args: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            raise AssertionError(result.stderr)
        return result.stdout.strip()

    def test_describe_exposes_only_read_only_broker_manifests(self):
        specs = self.adapter.describe([
            "codehub.project_status",
            "codehub.list_files",
            "codehub.read_file",
            "codehub.get_diff",
        ])
        self.assertEqual(len(specs), 4)
        self.assertTrue(all(item["mutating"] is False for item in specs))
        self.assertEqual(
            {item["tool_id"] for item in specs},
            codehub_tool_adapter.READ_ONLY_TOOL_IDS,
        )
        self.assertTrue(all(item["parameters"]["type"] == "object" for item in specs))

    def test_ollama_tool_translation_preserves_schema_and_safe_names(self):
        tools = self.adapter.to_ollama_tools(["codehub.read_file"])
        self.assertEqual(len(tools), 1)
        self.assertEqual(tools[0]["type"], "function")
        function = tools[0]["function"]
        self.assertEqual(function["name"], "codehub_read_file")
        self.assertIn("path", function["parameters"]["properties"])
        self.assertEqual(function["parameters"]["required"], ["path"])

    def test_mutating_tool_ids_are_rejected_before_provider_exposure(self):
        for tool_id in ("codehub.write_file", "codehub.stage_paths", "codehub.create_commit"):
            with self.subTest(tool_id=tool_id):
                with self.assertRaisesRegex(
                    codehub_tool_adapter.CodehubToolAdapterError,
                    "codehub_mutating_tool_not_exposable",
                ):
                    self.adapter.describe([tool_id])

    def test_unknown_duplicate_and_empty_selections_are_rejected(self):
        for selection in ([], ["codehub.shell"], ["codehub.read_file", "codehub.read_file"]):
            with self.subTest(selection=selection):
                with self.assertRaises(codehub_tool_adapter.CodehubToolAdapterError):
                    self.adapter.describe(selection)

    def test_manifest_cannot_be_downgraded_from_mutating_to_read_only(self):
        original = self.broker.catalog

        def altered_catalog():
            items = original()
            for item in items:
                if item["tool_id"] == "codehub.read_file":
                    item["mutating"] = True
                    item["risk_class"] = "mutate"
                    item["effects"] = ["update"]
            return items

        self.broker.catalog = altered_catalog
        with self.assertRaisesRegex(
            codehub_tool_adapter.CodehubToolAdapterError,
            "codehub_tool_manifest_not_read_only",
        ):
            self.adapter.describe(["codehub.write_file"])

    def test_provider_tool_name_resolves_only_inside_the_selected_subset(self):
        self.assertEqual(
            self.adapter.resolve_tool_id("codehub_read_file", ["codehub.read_file"]),
            "codehub.read_file",
        )
        with self.assertRaisesRegex(
            codehub_tool_adapter.CodehubToolAdapterError, "codehub_tool_not_exposed"
        ):
            self.adapter.resolve_tool_id(
                "codehub_write_file", ["codehub.read_file"]
            )

    def test_execute_uses_host_grant_and_returns_broker_result_without_token(self):
        grant = self.broker.issue_grant(
            self.task["task_id"],
            "tool-adapter-agent",
            "trusted-host",
            allowed_tools=["codehub.read_file"],
        )
        result = self.adapter.execute(
            grant["grant_token"],
            "codehub_read_file",
            {"path": "README.md"},
            allowed_tool_ids=["codehub.read_file"],
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["tool_id"], "codehub.read_file")
        self.assertEqual(result["data"]["content"], "# adapter fixture\n")
        self.assertNotIn(grant["grant_token"], str(result))

    def test_execute_rejects_provider_tool_not_in_current_allowlist(self):
        grant = self.broker.issue_grant(
            self.task["task_id"],
            "tool-adapter-agent",
            "trusted-host",
            allowed_tools=["codehub.read_file"],
        )
        with self.assertRaisesRegex(
            codehub_tool_adapter.CodehubToolAdapterError, "codehub_tool_not_exposed"
        ):
            self.adapter.execute(
                grant["grant_token"],
                "codehub_project_status",
                {},
                allowed_tool_ids=["codehub.read_file"],
            )


if __name__ == "__main__":
    unittest.main()
