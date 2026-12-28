import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.api.routes import chat_models as chat_model_routes


class FakeRequestHandler:
    def __init__(self, path="/v1/chat/models"):
        self.path = path
        self.responses = []

    def _json(self, status, payload):
        self.responses.append((status, payload))


class ChatModelRoutesTests(unittest.TestCase):
    def setUp(self):
        self.handler = FakeRequestHandler()
        self.inspect_model = mock.Mock()
        self.list_models = mock.Mock()

    def _dispatch(self, route):
        return chat_model_routes.handle_get(
            self.handler,
            route,
            inspect_model=self.inspect_model,
            list_models=self.list_models,
        )

    def test_selected_model_inspection_uses_only_requested_model(self):
        self.handler.path = "/v1/chat/models/inspect?model=qwen3.5%3A4b"
        expected = {
            "model": "qwen3.5:4b",
            "source": "ollama_api_show",
            "status": "received",
            "measured": False,
        }
        self.inspect_model.return_value = expected
        self.assertTrue(self._dispatch("/v1/chat/models/inspect"))
        self.assertEqual(self.handler.responses, [(200, expected)])
        self.inspect_model.assert_called_once_with("qwen3.5:4b")
        self.list_models.assert_not_called()

    def test_inspection_rejects_missing_model_parameter(self):
        self.handler.path = "/v1/chat/models/inspect"
        self.assertTrue(self._dispatch("/v1/chat/models/inspect"))
        self.assertEqual(
            self.handler.responses,
            [(400, {"error": "invalid_model_inspection_request"})],
        )
        self.inspect_model.assert_not_called()

    def test_inspection_rejects_blank_model_parameter(self):
        self.handler.path = "/v1/chat/models/inspect?model="
        self.assertTrue(self._dispatch("/v1/chat/models/inspect"))
        self.assertEqual(
            self.handler.responses,
            [(400, {"error": "invalid_model_inspection_request"})],
        )

    def test_inspection_rejects_repeated_model_parameters(self):
        self.handler.path = "/v1/chat/models/inspect?model=qwen3%3A4b&model=gemma4%3Ae4b"
        self.assertTrue(self._dispatch("/v1/chat/models/inspect"))
        self.assertEqual(
            self.handler.responses,
            [(400, {"error": "invalid_model_inspection_request"})],
        )
        self.inspect_model.assert_not_called()

    def test_inspection_maps_invalid_or_unavailable_model(self):
        self.inspect_model.side_effect = ValueError("model unavailable")
        self.handler.path = "/v1/chat/models/inspect?model=missing"
        self._dispatch("/v1/chat/models/inspect")
        self.assertEqual(
            self.handler.responses,
            [(400, {"error": "invalid_or_unavailable_model"})],
        )

    def test_inspection_maps_unexpected_error(self):
        self.inspect_model.side_effect = OSError("Ollama show failed")
        self.handler.path = "/v1/chat/models/inspect?model=qwen3%3A4b"
        self._dispatch("/v1/chat/models/inspect")
        self.assertEqual(
            self.handler.responses,
            [(500, {"error": "model_inspection_failed", "message": "OSError"})],
        )

    def test_model_listing_without_inspection_passes_none(self):
        expected = {"online": True, "models": [{"name": "qwen3:4b"}]}
        self.list_models.return_value = expected
        self.assertTrue(self._dispatch("/v1/chat/models"))
        self.assertEqual(self.handler.responses, [(200, expected)])
        self.list_models.assert_called_once_with(inspect_model=None)
        self.inspect_model.assert_not_called()

    def test_model_listing_can_include_one_selected_inspection(self):
        self.handler.path = "/v1/chat/models?inspect=qwen3.5%3A4b"
        expected = {
            "online": True,
            "models": [],
            "architecture_inspection": {"model": "qwen3.5:4b"},
        }
        self.list_models.return_value = expected
        self._dispatch("/v1/chat/models")
        self.assertEqual(self.handler.responses, [(200, expected)])
        self.list_models.assert_called_once_with(inspect_model="qwen3.5:4b")

    def test_model_listing_rejects_repeated_inspection_parameter(self):
        self.handler.path = "/v1/chat/models?inspect=qwen3%3A4b&inspect=gemma4%3Ae4b"
        self._dispatch("/v1/chat/models")
        self.assertEqual(
            self.handler.responses,
            [(400, {"error": "invalid_model_inspection_request"})],
        )
        self.list_models.assert_not_called()

    def test_model_listing_rejects_blank_inspection_parameter(self):
        self.handler.path = "/v1/chat/models?inspect="
        self._dispatch("/v1/chat/models")
        self.assertEqual(
            self.handler.responses,
            [(400, {"error": "invalid_model_inspection_request"})],
        )
        self.list_models.assert_not_called()

    def test_model_listing_maps_invalid_or_unavailable_model(self):
        self.list_models.side_effect = ValueError("invalid model")
        self.handler.path = "/v1/chat/models?inspect=missing"
        self._dispatch("/v1/chat/models")
        self.assertEqual(
            self.handler.responses,
            [(400, {"error": "invalid_or_unavailable_model"})],
        )

    def test_model_listing_maps_unexpected_error(self):
        self.list_models.side_effect = RuntimeError("catalog failed")
        self._dispatch("/v1/chat/models")
        self.assertEqual(
            self.handler.responses,
            [(500, {"error": "chat_models_failed", "message": "RuntimeError"})],
        )

    def test_unrelated_route_is_not_claimed(self):
        self.assertFalse(self._dispatch("/v1/models/gguf/runtime"))
        self.assertEqual(self.handler.responses, [])


if __name__ == "__main__":
    unittest.main()
