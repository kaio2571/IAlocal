import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.api.routes import codehub as codehub_routes


class FakeRequestHandler:
    def __init__(self, *, path="/v1/codehub/status", principal_id="test-principal"):
        self.path = path
        self.principal_id = principal_id
        self.responses = []

    def _json(self, status, payload):
        self.responses.append((status, payload))

    def _codehub_session_principal(self):
        return self.principal_id


def _dependencies():
    return {
        "session_principal": lambda: "test-principal",
        "model_inventory": lambda: ([{"name": "qwen3:4b"}], True),
        "chat_completion": lambda *_args, **_kwargs: {},
        "model_context_window": lambda *_args, **_kwargs: 8192,
    }


class CodehubRouteTests(unittest.TestCase):
    def setUp(self):
        self.handler = FakeRequestHandler()
        self.ai_root = Path("/tmp/ialocal-codehub-routes-test")

    def test_get_status_preserves_existing_response_shape(self):
        with mock.patch.object(codehub_routes.codehub, "Codehub") as constructor:
            constructor.return_value.status.return_value = {"ready": True}
            handled = codehub_routes.handle_get(
                self.handler, "/v1/codehub/status", ai_root=self.ai_root,
                session_principal=self.handler._codehub_session_principal,
                model_inventory=lambda: ([], False),
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, {"status": {"ready": True}})])
        constructor.assert_called_once_with(self.ai_root)

    def test_get_agent_models_requires_a_valid_session_principal(self):
        self.handler.principal_id = None
        inventory = mock.Mock(return_value=([{"name": "qwen3:4b"}], True))
        handled = codehub_routes.handle_get(
            self.handler, "/v1/codehub/agent/models", ai_root=self.ai_root,
            session_principal=self.handler._codehub_session_principal,
            model_inventory=inventory,
        )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(401, {"error": "codehub_session_required"})])
        inventory.assert_not_called()

    def test_get_agent_models_sorts_unique_local_model_names(self):
        inventory = lambda: ([{"name": "qwen3:4b"}, {"name": "gemma4:e4b"}, {"name": "qwen3:4b"}], True)
        handled = codehub_routes.handle_get(
            self.handler, "/v1/codehub/agent/models", ai_root=self.ai_root,
            session_principal=self.handler._codehub_session_principal,
            model_inventory=inventory,
        )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, {
            "online": True, "provider": "ollama", "models": ["gemma4:e4b", "qwen3:4b"],
        })])

    def test_unknown_get_route_is_left_for_the_http_handler(self):
        handled = codehub_routes.handle_get(
            self.handler, "/v1/codehub/unknown", ai_root=self.ai_root,
            session_principal=self.handler._codehub_session_principal,
            model_inventory=lambda: ([], False),
        )
        self.assertFalse(handled)
        self.assertEqual(self.handler.responses, [])

    def test_project_creation_keeps_created_status_code(self):
        expected = {"project": {"name": "example"}}
        with mock.patch.object(codehub_routes.codehub, "Codehub") as constructor:
            constructor.return_value.create_repository.return_value = expected
            handled = codehub_routes.handle_post(
                self.handler, "/v1/codehub/projects/create",
                {"parent_path": str(self.ai_root), "name": "example"},
                ai_root=self.ai_root, **_dependencies(),
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(201, expected)])
        constructor.return_value.create_repository.assert_called_once_with(
            str(self.ai_root), "example", "main"
        )

    def test_approval_decision_rechecks_the_session_principal(self):
        self.handler.principal_id = None
        deps = _dependencies()
        with mock.patch.object(codehub_routes.codehub, "Codehub"):
            handled = codehub_routes.handle_post(
                self.handler, "/v1/codehub/approvals/decide",
                {"request_id": "a" * 32, "approved": True},
                ai_root=self.ai_root,
                session_principal=self.handler._codehub_session_principal,
                model_inventory=deps["model_inventory"],
                chat_completion=deps["chat_completion"],
                model_context_window=deps["model_context_window"],
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(401, {"error": "codehub_session_required"})])

    def test_broker_execute_uses_existing_grant_and_approval_verifier(self):
        expected = {"ok": True, "tool_id": "codehub.project_status"}
        with (
            mock.patch.object(codehub_routes.codehub, "Codehub") as constructor,
            mock.patch.object(codehub_routes.codehub_approval, "CodehubApprovalAuthority") as authority_constructor,
            mock.patch.object(codehub_routes.codehub_broker, "CodehubToolBroker") as broker_constructor,
        ):
            authority = authority_constructor.return_value
            broker = broker_constructor.return_value
            broker.execute.return_value = expected
            handled = codehub_routes.handle_post(
                self.handler, "/v1/codehub/broker/execute",
                {"grant_token": "g" * 48, "tool_id": "codehub.project_status", "arguments": {}},
                ai_root=self.ai_root, **_dependencies(),
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(200, expected)])
        authority_constructor.assert_called_once_with(constructor.return_value.state_root)
        broker_constructor.assert_called_once_with(
            constructor.return_value, approval_verifier=authority.verify_approval_ref,
        )
        broker.execute.assert_called_once_with("g" * 48, "codehub.project_status", {})

    def test_post_rejects_extra_fields_without_dispatching_an_operation(self):
        with mock.patch.object(codehub_routes.codehub, "Codehub"):
            handled = codehub_routes.handle_post(
                self.handler, "/v1/codehub/broker/execute",
                {"grant_token": "g" * 48, "tool_id": "codehub.project_status",
                 "arguments": {}, "shell": "forbidden"},
                ai_root=self.ai_root, **_dependencies(),
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(400, {"error": "invalid_codehub_request"})])

    def test_unknown_post_route_under_codehub_keeps_invalid_request_contract(self):
        with mock.patch.object(codehub_routes.codehub, "Codehub"):
            handled = codehub_routes.handle_post(
                self.handler, "/v1/codehub/not-a-route", {},
                ai_root=self.ai_root, **_dependencies(),
            )
        self.assertTrue(handled)
        self.assertEqual(self.handler.responses, [(400, {"error": "invalid_codehub_request"})])

    def test_non_codehub_post_route_is_not_claimed(self):
        handled = codehub_routes.handle_post(
            self.handler, "/v1/chat", {}, ai_root=self.ai_root, **_dependencies(),
        )
        self.assertFalse(handled)
        self.assertEqual(self.handler.responses, [])


if __name__ == "__main__":
    unittest.main()
