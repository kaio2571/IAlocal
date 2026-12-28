import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.api.routes import agents as agents_routes


class FakeRequestHandler:
    def __init__(self, path="/v1/agents/team/conversations"):
        self.path = path
        self.responses = []

    def _json(self, status, payload):
        self.responses.append((status, payload))


class AgentTeamRoutesTests(unittest.TestCase):
    def setUp(self):
        self.ai_root = Path("/tmp/ialocal-agent-routes-test")
        self.handler = FakeRequestHandler()

    def test_list_conversations_forwards_valid_limit_and_cursor(self):
        expected = {"conversations": [], "count": 0}
        self.handler.path = "/v1/agents/team/conversations?limit=10&cursor=opaque"
        with mock.patch.object(agents_routes.agents_runtime, "AgentWorkspace") as factory:
            factory.return_value.list_team_conversations.return_value = expected
            handled = agents_routes.handle_get(
                self.handler, "/v1/agents/team/conversations", ai_root=self.ai_root
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, expected)])
        factory.assert_called_once_with(self.ai_root)
        factory.return_value.list_team_conversations.assert_called_once_with(
            limit=10, cursor="opaque"
        )

    def test_list_conversations_rejects_unknown_query_parameter(self):
        self.handler.path = "/v1/agents/team/conversations?limit=10&offset=20"
        handled = agents_routes.handle_get(
            self.handler, "/v1/agents/team/conversations", ai_root=self.ai_root
        )
        self.assertTrue(handled)
        self.assertEqual(
            self.handler.responses,
            [(400, {"error": "invalid_agent_team_conversation_query"})],
        )

    def test_get_conversation_uses_exact_path_identifier(self):
        conversation_id = "a" * 32
        expected = {"conversation": {"id": conversation_id}}
        with mock.patch.object(agents_routes.agents_runtime, "AgentWorkspace") as factory:
            factory.return_value.get_team_conversation.return_value = expected
            handled = agents_routes.handle_get(
                self.handler,
                "/v1/agents/team/conversations/" + conversation_id,
                ai_root=self.ai_root,
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, expected)])
        factory.return_value.get_team_conversation.assert_called_once_with(conversation_id)

    def test_list_sessions_forwards_cursor_and_default_limit(self):
        expected = {"sessions": [], "count": 0}
        self.handler.path = "/v1/agents/team/sessions?cursor=next"
        with mock.patch.object(agents_routes.agents_runtime, "AgentWorkspace") as factory:
            factory.return_value.list_team_sessions.return_value = expected
            handled = agents_routes.handle_get(
                self.handler, "/v1/agents/team/sessions", ai_root=self.ai_root
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, expected)])
        factory.return_value.list_team_sessions.assert_called_once_with(
            limit=30, cursor="next"
        )

    def test_list_sessions_rejects_non_numeric_limit(self):
        self.handler.path = "/v1/agents/team/sessions?limit=recent"
        handled = agents_routes.handle_get(
            self.handler, "/v1/agents/team/sessions", ai_root=self.ai_root
        )
        self.assertTrue(handled)
        self.assertEqual(
            self.handler.responses,
            [(400, {"error": "invalid_agent_team_session_limit"})],
        )

    def test_get_session_returns_workspace_snapshot(self):
        session_id = "b" * 32
        expected = {"session": {"id": session_id}}
        with mock.patch.object(agents_routes.agents_runtime, "AgentWorkspace") as factory:
            factory.return_value.get_team_session.return_value = expected
            handled = agents_routes.handle_get(
                self.handler,
                "/v1/agents/team/sessions/" + session_id,
                ai_root=self.ai_root,
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, expected)])
        factory.return_value.get_team_session.assert_called_once_with(session_id)

    def test_list_backups_returns_workspace_inventory(self):
        expected = {"backups": [], "count": 0}
        with mock.patch.object(agents_routes.agents_runtime, "AgentWorkspace") as factory:
            factory.return_value.list_team_migration_backups.return_value = expected
            handled = agents_routes.handle_get(
                self.handler, "/v1/agents/team/backups", ai_root=self.ai_root
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, expected)])

    def test_delete_conversation_dispatches_exact_identifier(self):
        conversation_id = "c" * 32
        expected = {"deleted": True, "conversation_id": conversation_id}
        with mock.patch.object(agents_routes.agents_runtime, "AgentWorkspace") as factory:
            factory.return_value.delete_team_conversation.return_value = expected
            handled = agents_routes.handle_delete(
                self.handler,
                "/v1/agents/team/conversations/" + conversation_id,
                ai_root=self.ai_root,
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, expected)])
        factory.return_value.delete_team_conversation.assert_called_once_with(conversation_id)

    def test_delete_unknown_route_is_left_for_http_handler(self):
        handled = agents_routes.handle_delete(
            self.handler, "/v1/agents/team/conversations/not-an-id", ai_root=self.ai_root
        )
        self.assertFalse(handled)
        self.assertEqual(self.handler.responses, [])

    def test_backup_restore_requires_an_empty_payload(self):
        backup_id = "team-only-20261225T151200Z-" + "a" * 12
        with mock.patch.object(agents_routes.agents_runtime, "AgentWorkspace") as factory:
            handled = agents_routes.handle_post(
                self.handler,
                f"/v1/agents/team/backups/{backup_id}/restore",
                {"force": True},
                ai_root=self.ai_root,
            )
        self.assertTrue(handled)
        self.assertEqual(
            self.handler.responses,
            [(400, {"error": "agent_team_backup_restore_payload_must_be_empty"})],
        )
        factory.return_value.restore_team_migration_backup.assert_not_called()

    def test_backup_restore_returns_verified_workspace_result(self):
        backup_id = "team-only-20261225T151200Z-" + "b" * 12
        expected = {"success": True, "backup_id": backup_id}
        with mock.patch.object(agents_routes.agents_runtime, "AgentWorkspace") as factory:
            factory.return_value.restore_team_migration_backup.return_value = expected
            handled = agents_routes.handle_post(
                self.handler,
                f"/v1/agents/team/backups/{backup_id}/restore",
                {},
                ai_root=self.ai_root,
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, expected)])
        factory.return_value.restore_team_migration_backup.assert_called_once_with(backup_id)

    def test_bootstrap_runs_workspace_migration_with_empty_payload(self):
        expected = {"success": True}
        with mock.patch.object(agents_routes.agents_runtime, "AgentWorkspace") as factory:
            factory.return_value.migrate_to_team_only.return_value = expected
            handled = agents_routes.handle_post(
                self.handler, "/v1/agents/team/bootstrap", {}, ai_root=self.ai_root
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, expected)])
        factory.return_value.migrate_to_team_only.assert_called_once_with()

    def test_cancel_maps_cooperative_cancellation_to_accepted(self):
        session_id = "d" * 32
        expected = {"session_id": session_id, "status": "cancelling"}
        with mock.patch.object(agents_routes.agents_runtime, "AgentWorkspace") as factory:
            factory.return_value.cancel_team_session.return_value = expected
            handled = agents_routes.handle_post(
                self.handler,
                f"/v1/agents/team/sessions/{session_id}/cancel",
                {},
                ai_root=self.ai_root,
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(202, expected)])
        factory.return_value.cancel_team_session.assert_called_once_with(session_id)

    def test_team_run_remains_owned_by_the_http_handler(self):
        handled = agents_routes.handle_post(
            self.handler, "/v1/agents/team/run", {"message": "execute the team"},
            ai_root=self.ai_root,
        )
        self.assertFalse(handled)
        self.assertEqual(self.handler.responses, [])

    def test_unrelated_routes_are_not_claimed(self):
        self.assertFalse(
            agents_routes.handle_get(self.handler, "/v1/chat/models", ai_root=self.ai_root)
        )
        self.assertFalse(
            agents_routes.handle_post(self.handler, "/v1/chat", {}, ai_root=self.ai_root)
        )


if __name__ == "__main__":
    unittest.main()
