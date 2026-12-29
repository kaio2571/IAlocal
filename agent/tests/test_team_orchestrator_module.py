import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agents_runtime
from backend.agents.team_orchestrator import TeamOrchestrator


class TeamOrchestratorExtractionTests(unittest.TestCase):
    def test_legacy_constructor_returns_the_extracted_orchestrator(self):
        workspace = object()

        orchestrator = agents_runtime._TeamOrchestrator(workspace)

        self.assertIsInstance(orchestrator, TeamOrchestrator)
        self.assertIs(orchestrator._workspace, workspace)

    def test_workspace_run_team_delegates_without_rewriting_arguments(self):
        workspace = object()
        generator = lambda *_args, **_kwargs: {"response": "ok"}
        expected = {"success": True, "session": {"status": "completed"}}

        with mock.patch.object(TeamOrchestrator, "run", return_value=expected) as run:
            result = agents_runtime.AgentWorkspace.run_team(
                workspace,
                "Execute the task",
                available_models=[{"name": "qwen3:4b"}],
                generate=generator,
                requested_model="auto",
                think_enabled=True,
                create_conversation=True,
            )

        self.assertIs(result, expected)
        run.assert_called_once_with(
            "Execute the task",
            available_models=[{"name": "qwen3:4b"}],
            generate=generator,
            tool_handlers=None,
            resource_snapshot=None,
            resource_snapshot_provider=None,
            max_parallel="auto",
            server_parallelism=1,
            server_parallelism_details=None,
            conversation_id=None,
            context_window_resolver=None,
            requested_model="auto",
            think_enabled=True,
            attachment_context="",
            input_attachments=None,
            create_conversation=True,
        )

    def test_workspace_resource_lifecycle_delegates_to_extracted_orchestrator(self):
        workspace = object()
        report = {"gpu": {"offloaded_layers": 12}, "unload": {"verified": True}}
        expected = {"session": {"id": "a" * 32, "resource_lifecycle": report}}
        with mock.patch.object(
            TeamOrchestrator,
            "record_team_resource_lifecycle",
            return_value=expected,
        ) as record:
            result = agents_runtime.AgentWorkspace.record_team_resource_lifecycle(
                workspace, "a" * 32, report
            )
        self.assertIs(result, expected)
        record.assert_called_once_with("a" * 32, report)

    def test_orchestrator_reuses_workspace_shared_locks_and_cancel_events(self):
        from backend.agents import team_orchestrator

        self.assertIs(team_orchestrator._TEAM_EXECUTION_LOCK, agents_runtime._TEAM_EXECUTION_LOCK)
        self.assertIs(team_orchestrator._TEAM_CANCEL_EVENTS, agents_runtime._TEAM_CANCEL_EVENTS)
        self.assertIs(team_orchestrator._TEAM_CANCEL_EVENTS_GUARD, agents_runtime._TEAM_CANCEL_EVENTS_GUARD)


if __name__ == "__main__":
    unittest.main()
