import json
import unittest
from unittest import mock

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import image_generation


class ImageGenerationTests(unittest.TestCase):
    def test_rejects_non_loopback_comfyui_url(self):
        with self.assertRaisesRegex(ValueError, "comfyui_must_use_loopback"):
            image_generation.ImageGenerationManager("http://example.com:8188")

    def test_rejects_url_credentials_and_non_http(self):
        for value in ("https://127.0.0.1:8188", "http://user:pass@127.0.0.1:8188"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                image_generation.ImageGenerationManager(value)

    def test_status_exposes_only_connection_state_not_backend_inventory(self):
        manager = image_generation.ImageGenerationManager()
        with mock.patch.object(manager, "_json", return_value={
            "system": {"os": "sensitive-host-os"}, "devices": [{"name": "private-gpu-name"}]
        }):
            result = manager.status()
        self.assertEqual(result, {"available": True, "backend": "ComfyUI"})
        self.assertNotIn("system", result)
        self.assertNotIn("url", result)

    def test_status_reports_unavailable_without_raising(self):
        manager = image_generation.ImageGenerationManager()
        with mock.patch.object(manager, "_json", side_effect=RuntimeError("comfyui_unavailable")):
            self.assertFalse(manager.status()["available"])

    def test_model_list_filters_untrusted_paths_and_extensions(self):
        manager = image_generation.ImageGenerationManager()
        with mock.patch.object(manager, "_json", return_value=[
            "sd15.safetensors", "model.ckpt", "../escape.safetensors",
            "folder/model.safetensors", "folder/../escape.safetensors",
            "readme.txt", "fake\\\\path.safetensors",
        ]):
            self.assertEqual(manager.models()["checkpoints"], ["folder/model.safetensors", "model.ckpt", "sd15.safetensors"])

    def test_generate_builds_checkpoint_workflow_and_returns_prompt_id(self):
        manager = image_generation.ImageGenerationManager()
        with mock.patch.object(manager, "models", return_value={"checkpoints": ["sd15.safetensors"]}), \
             mock.patch.object(manager, "_json", return_value={"prompt_id": "a" * 32}) as request:
            result = manager.generate({
                "prompt": "a mountain landscape", "checkpoint": "sd15.safetensors",
                "width": 512, "height": 512, "steps": 20, "cfg": 7.0, "seed": 42,
            })
        self.assertEqual(result["status"], "queued")
        self.assertGreater(result["seed"], 0)
        payload = request.call_args.args[1]
        self.assertEqual(payload["prompt"]["1"]["inputs"]["ckpt_name"], "sd15.safetensors")
        self.assertEqual(payload["prompt"]["4"]["inputs"]["width"], 512)
        self.assertEqual(payload["prompt"]["2"]["inputs"]["text"], "a mountain landscape")

    def test_generate_accepts_safe_nested_checkpoint_name(self):
        manager = image_generation.ImageGenerationManager()
        with mock.patch.object(manager, "models", return_value={"checkpoints": ["sdxl/base.safetensors"]}), \
             mock.patch.object(manager, "_json", return_value={"prompt_id": "c" * 32}) as request:
            manager.generate({"prompt": "test", "checkpoint": "sdxl/base.safetensors"})
        self.assertEqual(request.call_args.args[1]["prompt"]["1"]["inputs"]["ckpt_name"], "sdxl/base.safetensors")

    def test_generate_rejects_checkpoint_not_reported_by_comfyui(self):
        manager = image_generation.ImageGenerationManager()
        with mock.patch.object(manager, "models", return_value={"checkpoints": []}):
            with self.assertRaisesRegex(ValueError, "checkpoint_not_available"):
                manager.generate({"prompt": "test", "checkpoint": "missing.safetensors"})

    def test_generate_rejects_invalid_dimensions_and_prompt(self):
        manager = image_generation.ImageGenerationManager()
        with mock.patch.object(manager, "models", return_value={"checkpoints": ["sd15.safetensors"]}):
            for payload in (
                {"prompt": "test", "checkpoint": "sd15.safetensors", "width": 513},
                {"prompt": " ", "checkpoint": "sd15.safetensors"},
                {"prompt": "test", "checkpoint": "sd15.safetensors", "steps": 99},
            ):
                with self.subTest(payload=payload), self.assertRaises(ValueError):
                    manager.generate(payload)

    def test_generate_builds_diffusers_workflow(self):
        manager = image_generation.ImageGenerationManager()
        with mock.patch.object(manager, "models", return_value={"checkpoints": []}) as _models, mock.patch.object(manager, "_json", return_value={"prompt_id": "d" * 32}) as request:
            manager.generate({"prompt": "test", "model_type": "diffusers", "model": "sdxl-base"})
        workflow = request.call_args.args[1]["prompt"]
        self.assertEqual(workflow["1"]["class_type"], "DiffusersLoader")
        self.assertEqual(workflow["1"]["inputs"]["model_path"], "sdxl-base")

    def test_generate_rejects_unsafe_diffusers_model_name(self):
        manager = image_generation.ImageGenerationManager()
        for name in ("../escape", "/tmp/model", "model/name"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "invalid_diffusers_model"):
                manager.generate({"prompt": "test", "model_type": "diffusers", "model": name})

    def test_history_extracts_only_safe_output_images(self):
        manager = image_generation.ImageGenerationManager()
        prompt_id = "b" * 32
        with mock.patch.object(manager, "_json", return_value={
            prompt_id: {"status": {"status_str": "success"}, "outputs": {
                "7": {"images": [
                    {"filename": "IAlocal_00001_.png", "subfolder": "", "type": "output"},
                    {"filename": "../secret.png", "subfolder": "", "type": "output"},
                ]}
            }}
        }):
            result = manager.history(prompt_id)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(result["images"]), 1)

    def test_view_image_rejects_traversal_and_non_output_type(self):
        manager = image_generation.ImageGenerationManager()
        with self.assertRaises(ValueError):
            manager.view_image("../secret.png")
        with self.assertRaises(ValueError):
            manager.view_image("image.png", image_type="input")

    def test_view_image_returns_only_image_content(self):
        manager = image_generation.ImageGenerationManager()
        with mock.patch.object(manager, "_request", return_value=(b"png-data", "image/png")):
            body, content_type = manager.view_image("IAlocal_00001_.png")
        self.assertEqual(body, b"png-data")
        self.assertEqual(content_type, "image/png")


    def test_backend_opener_disables_proxies_and_redirects(self):
        manager = image_generation.ImageGenerationManager()
        handlers = manager._opener.handlers
        proxy_handlers = [handler for handler in handlers if isinstance(handler, image_generation.urllib.request.ProxyHandler)]
        redirect_handlers = [handler for handler in handlers if isinstance(handler, image_generation._NoRedirectHandler)]
        # build_opener omits an empty ProxyHandler({}) entirely; this is intentional.
        self.assertFalse(proxy_handlers, "no proxy handler may be installed for the loopback backend")
        self.assertTrue(redirect_handlers)
        self.assertFalse(hasattr(manager._opener, "proxy_open"))

    def test_view_rejects_active_svg_content(self):
        manager = image_generation.ImageGenerationManager()
        with mock.patch.object(manager, "_request", return_value=(b"<svg/>", "image/svg+xml")):
            with self.assertRaisesRegex(RuntimeError, "comfyui_invalid_image_response"):
                manager.view_image("IAlocal_00001_.svg")



if __name__ == "__main__":
    unittest.main()
