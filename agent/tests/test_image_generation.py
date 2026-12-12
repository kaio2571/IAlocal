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

    def test_generate_builds_reference_image_edit_workflow_for_comfyui_source(self):
        manager = image_generation.ImageGenerationManager()
        source_png = b"\x89PNG\r\n\x1a\n" + b"reference"
        payload = {
            "prompt": "Preserve the beach and add two people.",
            "checkpoint": "sd15.safetensors",
            "source_image": {
                "filename": "IAlocal_00001_.png", "subfolder": "", "type": "output",
                "backend": "ComfyUI",
            },
        }
        with mock.patch.object(manager, "models", return_value={"checkpoints": ["sd15.safetensors"]}), \
             mock.patch.object(manager, "view_image", return_value=(source_png, "image/png")) as view, \
             mock.patch.object(manager, "_upload_input_image", return_value="ialocal-edit-reference.png") as upload, \
             mock.patch.object(manager, "_json", return_value={"prompt_id": "e" * 32}) as request:
            result = manager.generate(payload)
        self.assertEqual(result["status"], "queued")
        view.assert_called_once_with("IAlocal_00001_.png", "", "output")
        upload.assert_called_once_with(source_png, "image/png")
        workflow = request.call_args.args[1]["prompt"]
        self.assertEqual(workflow["4"]["class_type"], "LoadImage")
        self.assertEqual(workflow["4"]["inputs"]["image"], "ialocal-edit-reference.png")
        self.assertEqual(workflow["5"]["class_type"], "VAEEncode")
        self.assertEqual(workflow["5"]["inputs"]["pixels"], ["4", 0])
        self.assertEqual(workflow["6"]["class_type"], "KSampler")
        self.assertEqual(workflow["6"]["inputs"]["latent_image"], ["5", 0])
        self.assertEqual(workflow["6"]["inputs"]["denoise"], 0.30)
        self.assertEqual(workflow["8"]["class_type"], "SaveImage")


    def test_generate_uses_requested_image_edit_strength(self):
        manager = image_generation.ImageGenerationManager()
        source_png = b"\x89PNG\r\n\x1a\n" + b"reference"
        payload = {
            "prompt": "Keep the forest layout and add controlled flames.",
            "checkpoint": "sd15.safetensors",
            "edit_strength": 0.42,
            "source_image": {
                "filename": "IAlocal_00001_.png", "subfolder": "", "type": "output", "backend": "ComfyUI",
            },
        }
        with mock.patch.object(manager, "models", return_value={"checkpoints": ["sd15.safetensors"]}), \
             mock.patch.object(manager, "view_image", return_value=(source_png, "image/png")), \
             mock.patch.object(manager, "_upload_input_image", return_value="ialocal-edit-reference.png"), \
             mock.patch.object(manager, "_json", return_value={"prompt_id": "9" * 32}) as request:
            manager.generate(payload)
        self.assertEqual(request.call_args.args[1]["prompt"]["6"]["inputs"]["denoise"], 0.42)

    def test_generate_rejects_out_of_range_image_edit_strength(self):
        manager = image_generation.ImageGenerationManager()
        for value in (True, "0.4", 0.0, 0.149, 0.751, 1.0):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "invalid_image_edit_strength"):
                manager.generate({
                    "prompt": "edit",
                    "checkpoint": "sd15.safetensors",
                    "edit_strength": value,
                    "source_image": {
                        "filename": "IAlocal_00001_.png", "subfolder": "", "type": "output", "backend": "ComfyUI",
                    },
                })

    def test_generate_accepts_validated_image_bytes_from_stable_diffusion_cpp(self):
        manager = image_generation.ImageGenerationManager()
        source_png = b"\x89PNG\r\n\x1a\n" + b"reference"
        payload = {
            "prompt": "Preserve the original composition and add a person.",
            "checkpoint": "sd15.safetensors",
            "source_image": {
                "filename": "sdcpp_job_0.png", "subfolder": "sdcpp", "type": "output",
                "backend": "stable-diffusion.cpp",
            },
        }
        with mock.patch.object(manager, "models", return_value={"checkpoints": ["sd15.safetensors"]}), \
             mock.patch.object(manager, "view_image") as view, \
             mock.patch.object(manager, "_upload_input_image", return_value="ialocal-edit-reference.png") as upload, \
             mock.patch.object(manager, "_json", return_value={"prompt_id": "f" * 32}):
            manager.generate(payload, source_image_data=(source_png, "image/png"))
        view.assert_not_called()
        upload.assert_called_once_with(source_png, "image/png")

    def test_generate_rejects_unsafe_or_incomplete_reference_images(self):
        manager = image_generation.ImageGenerationManager()
        invalid_sources = (
            {"filename": "../outside.png", "subfolder": "", "type": "output", "backend": "ComfyUI"},
            {"filename": "image.png", "subfolder": "../outside", "type": "output", "backend": "ComfyUI"},
            {"filename": "image.png", "subfolder": "", "type": "input", "backend": "ComfyUI"},
            {"filename": "image.png", "subfolder": "", "type": "output", "backend": "external"},
            {"filename": "image.png", "subfolder": "", "type": "output"},
        )
        for source in invalid_sources:
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "invalid_image_edit_source"):
                manager.generate({"prompt": "edit", "checkpoint": "sd15.safetensors", "source_image": source})

    def test_upload_input_image_rejects_unsafe_mime_and_bad_signatures(self):
        manager = image_generation.ImageGenerationManager()
        for raw, mime in (
            (b"<svg/>", "image/svg+xml"),
            (b"not an image", "image/png"),
            (b"\x89PNG\r\n\x1a\n", "image/jpeg"),
        ):
            with self.subTest(mime=mime), self.assertRaisesRegex(ValueError, "invalid_image_edit_source"):
                manager._upload_input_image(raw, mime)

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
