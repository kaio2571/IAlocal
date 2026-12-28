import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.api.routes import images as images_routes


class FakeRequestHandler:
    def __init__(self, path="/v1/images/runtime"):
        self.path = path
        self.responses = []
        self.binary_responses = []

    def _json(self, status, payload):
        self.responses.append((status, payload))

    def _binary(self, status, body, content_type):
        self.binary_responses.append((status, body, content_type))


class ImageRoutesTests(unittest.TestCase):
    def setUp(self):
        self.ai_root = Path("/tmp/ialocal-image-routes-test")
        self.handler = FakeRequestHandler()

    def _dispatch(self, route):
        return images_routes.handle_get(
            self.handler,
            route,
            ai_root=self.ai_root,
            comfyui_runtime_manager=self.comfyui_factory,
            stable_diffusion_cpp_runtime_manager=self.sdcpp_factory,
            image_generation_manager=self.image_factory,
            image_model_bridge=self.bridge_factory,
        )

    def setUpFactories(self):
        self.comfyui_factory = mock.Mock()
        self.sdcpp_factory = mock.Mock()
        self.image_factory = mock.Mock()
        self.bridge_factory = mock.Mock()

    def test_comfyui_runtime_returns_local_manager_status(self):
        self.setUpFactories()
        expected = {"available": True, "backend": "ComfyUI"}
        self.comfyui_factory.return_value.status.return_value = expected
        self.assertTrue(self._dispatch("/v1/images/runtime"))
        self.assertEqual(self.handler.responses, [(200, expected)])
        self.comfyui_factory.assert_called_once_with(self.ai_root)

    def test_comfyui_runtime_failure_keeps_unavailable_response_shape(self):
        self.setUpFactories()
        self.comfyui_factory.side_effect = RuntimeError("manager unavailable")
        self.assertTrue(self._dispatch("/v1/images/runtime"))
        status, payload = self.handler.responses[0]
        self.assertEqual(status, 503)
        self.assertEqual(payload["state"], "error")
        self.assertFalse(payload["available"])
        self.assertFalse(payload["can_start"])
        self.assertEqual(payload["reason"], "manager unavailable")

    def test_sdcpp_runtime_returns_status(self):
        self.setUpFactories()
        expected = {"backend": "stable-diffusion.cpp", "available": True}
        self.sdcpp_factory.return_value.status.return_value = expected
        self.assertTrue(self._dispatch("/v1/images/sd-cpp/runtime"))
        self.assertEqual(self.handler.responses, [(200, expected)])
        self.sdcpp_factory.assert_called_once_with(self.ai_root)

    def test_sdcpp_runtime_failure_preserves_backend_marker(self):
        self.setUpFactories()
        self.sdcpp_factory.side_effect = RuntimeError("binary not installed")
        self._dispatch("/v1/images/sd-cpp/runtime")
        self.assertEqual(self.handler.responses, [(503, {
            "backend": "stable-diffusion.cpp",
            "available": False,
            "state": "error",
            "reason": "binary not installed",
        })])

    def test_sdcpp_models_returns_catalog(self):
        self.setUpFactories()
        expected = {"backend": "stable-diffusion.cpp", "recipes": []}
        self.sdcpp_factory.return_value.models.return_value = expected
        self._dispatch("/v1/images/sd-cpp/models")
        self.assertEqual(self.handler.responses, [(200, expected)])

    def test_sdcpp_models_runtime_error_is_service_unavailable(self):
        self.setUpFactories()
        self.sdcpp_factory.return_value.models.side_effect = RuntimeError("catalog unavailable")
        self._dispatch("/v1/images/sd-cpp/models")
        self.assertEqual(self.handler.responses, [(503, {"error": "catalog unavailable"})])

    def test_sdcpp_models_unexpected_error_uses_stable_error_code(self):
        self.setUpFactories()
        self.sdcpp_factory.return_value.models.side_effect = OSError("read failed")
        self._dispatch("/v1/images/sd-cpp/models")
        self.assertEqual(self.handler.responses, [(500, {"error": "sd_cpp_model_catalog_failed"})])

    def test_image_status_returns_comfyui_status(self):
        self.setUpFactories()
        expected = {"available": True, "backend": "ComfyUI"}
        self.image_factory.return_value.status.return_value = expected
        self._dispatch("/v1/images/status")
        self.assertEqual(self.handler.responses, [(200, expected)])

    def test_image_status_maps_invalid_url(self):
        self.setUpFactories()
        self.image_factory.return_value.status.side_effect = ValueError("invalid URL")
        self._dispatch("/v1/images/status")
        self.assertEqual(self.handler.responses, [(503, {"available": False, "error": "invalid_comfyui_url"})])

    def test_image_models_returns_comfyui_catalog(self):
        self.setUpFactories()
        expected = {"checkpoints": ["sd15.safetensors"]}
        self.image_factory.return_value.models.return_value = expected
        self._dispatch("/v1/images/models")
        self.assertEqual(self.handler.responses, [(200, expected)])

    def test_image_models_maps_runtime_error(self):
        self.setUpFactories()
        self.image_factory.return_value.models.side_effect = RuntimeError("ComfyUI offline")
        self._dispatch("/v1/images/models")
        self.assertEqual(self.handler.responses, [(503, {"error": "ComfyUI offline"})])

    def test_library_lists_managed_image_models(self):
        self.setUpFactories()
        expected = {"models": [], "requires_comfyui_restart": False}
        self.bridge_factory.return_value.list_models.return_value = expected
        self._dispatch("/v1/images/library")
        self.assertEqual(self.handler.responses, [(200, expected)])
        self.bridge_factory.assert_called_once_with(self.ai_root)

    def test_library_maps_unexpected_error_to_local_error_code(self):
        self.setUpFactories()
        self.bridge_factory.return_value.list_models.side_effect = OSError("storage unavailable")
        self._dispatch("/v1/images/library")
        self.assertEqual(self.handler.responses, [(500, {
            "error": "image_model_library_failed",
            "message": "OSError",
        })])

    def test_history_routes_sdcpp_prefix_to_stable_manager(self):
        self.setUpFactories()
        expected = {"status": "completed", "images": []}
        self.sdcpp_factory.return_value.history.return_value = expected
        self._dispatch("/v1/images/history/sdcpp_job_19ab")
        self.assertEqual(self.handler.responses, [(200, expected)])
        self.sdcpp_factory.return_value.history.assert_called_once_with("sdcpp_job_19ab")
        self.image_factory.assert_not_called()

    def test_history_routes_comfyui_prompt_to_image_manager(self):
        self.setUpFactories()
        expected = {"status": "completed", "images": []}
        self.image_factory.return_value.history.return_value = expected
        self._dispatch("/v1/images/history/" + "a" * 32)
        self.assertEqual(self.handler.responses, [(200, expected)])
        self.image_factory.return_value.history.assert_called_once_with("a" * 32)
        self.sdcpp_factory.assert_not_called()

    def test_history_maps_invalid_prompt_id(self):
        self.setUpFactories()
        self.image_factory.return_value.history.side_effect = ValueError("invalid id")
        self._dispatch("/v1/images/history/invalid")
        self.assertEqual(self.handler.responses, [(400, {"error": "invalid_image_prompt_id"})])

    def test_view_streams_comfyui_image_as_binary(self):
        self.setUpFactories()
        self.handler.path = "/v1/images/view?filename=result.png&subfolder=folder&type=output"
        body = b"PNG payload"
        self.image_factory.return_value.view_image.return_value = (body, "image/png")
        self._dispatch("/v1/images/view")
        self.assertEqual(self.handler.binary_responses, [(200, body, "image/png")])
        self.image_factory.return_value.view_image.assert_called_once_with(
            "result.png", "folder", "output"
        )

    def test_view_streams_sdcpp_image_as_binary(self):
        self.setUpFactories()
        self.handler.path = "/v1/images/view?filename=result.png&subfolder=sdcpp&type=output"
        body = b"PNG payload"
        self.sdcpp_factory.return_value.view_image.return_value = (body, "image/png")
        self._dispatch("/v1/images/view")
        self.assertEqual(self.handler.binary_responses, [(200, body, "image/png")])
        self.sdcpp_factory.return_value.view_image.assert_called_once_with(
            "result.png", "sdcpp", "output"
        )
        self.image_factory.assert_not_called()

    def test_view_maps_invalid_reference(self):
        self.setUpFactories()
        self.image_factory.return_value.view_image.side_effect = ValueError("invalid image")
        self._dispatch("/v1/images/view")
        self.assertEqual(self.handler.responses, [(400, {"error": "invalid_image_reference"})])

    def test_view_maps_backend_runtime_error(self):
        self.setUpFactories()
        self.image_factory.return_value.view_image.side_effect = RuntimeError("image backend offline")
        self._dispatch("/v1/images/view")
        self.assertEqual(self.handler.responses, [(503, {"error": "image backend offline"})])

    def test_unknown_route_is_left_for_http_handler(self):
        self.setUpFactories()
        self.assertFalse(self._dispatch("/v1/images/activate"))
        self.assertEqual(self.handler.responses, [])
        self.assertEqual(self.handler.binary_responses, [])


if __name__ == "__main__":
    unittest.main()
