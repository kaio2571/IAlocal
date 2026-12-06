import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import image_model_bridge


class ImageModelBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.downloads = self.root / "Models" / "Downloads" / "Image"
        self.registry = self.root / "Models" / "Registry" / "Image"
        self.downloads.mkdir(parents=True)
        self.registry.mkdir(parents=True)

    def tearDown(self):
        self.temp.cleanup()

    def receipt(self, model_id, path):
        (self.registry / (model_id + ".json")).write_text(json.dumps({
            "status": "downloaded", "model_id": model_id, "name": model_id,
            "repo_id": "example/" + model_id, "path": str(path), "license": "test"
        }), encoding="utf-8")

    def test_discovers_single_root_checkpoint_with_nested_component_weights(self):
        model = self.downloads / "stable-diffusion-1-5"
        model.mkdir()
        checkpoint = model / "v1-5-pruned-emaonly.safetensors"
        checkpoint.write_bytes(b"root checkpoint")

        for relative, payload in (
            ("text_encoder/model.safetensors", b"text encoder"),
            ("text_encoder/model.fp16.safetensors", b"text encoder fp16"),
            ("safety_checker/model.safetensors", b"safety checker"),
            ("safety_checker/model.fp16.safetensors", b"safety checker fp16"),
        ):
            component = model / relative
            component.parent.mkdir(parents=True, exist_ok=True)
            component.write_bytes(payload)

        self.receipt("stable-diffusion-1-5", model)
        bridge = image_model_bridge.ImageModelBridge(self.root)
        item = bridge.list_models()["models"][0]

        self.assertEqual(item["format"], "checkpoints")
        self.assertTrue(item["supported"])
        bridge.activate("stable-diffusion-1-5")
        link = (
            self.root / "Models" / "ComfyUI" / "checkpoints"
            / "stable-diffusion-1-5.safetensors"
        )
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), checkpoint.resolve())
        sd_cpp_link = self.downloads / "checkpoints" / "stable-diffusion-1-5.safetensors"
        self.assertTrue(sd_cpp_link.is_symlink())
        self.assertFalse(sd_cpp_link.readlink().is_absolute())
        self.assertEqual(sd_cpp_link.resolve(), checkpoint.resolve())
        self.assertTrue(image_model_bridge._inside(sd_cpp_link.resolve(), self.downloads))
        listed = bridge.list_models()["models"][0]
        self.assertTrue(listed["comfyui_activated"])
        self.assertTrue(listed["sd_cpp_activated"])
        self.assertTrue(listed["activated"])

    def test_multiple_root_checkpoints_remain_ambiguous(self):
        model = self.downloads / "ambiguous"
        model.mkdir()
        (model / "model-a.safetensors").write_bytes(b"a")
        (model / "model-b.ckpt").write_bytes(b"b")
        (model / "text_encoder").mkdir()
        (model / "text_encoder" / "model.safetensors").write_bytes(b"nested")
        self.receipt("ambiguous", model)

        bridge = image_model_bridge.ImageModelBridge(self.root)
        item = bridge.list_models()["models"][0]
        self.assertEqual(item["format"], "unsupported")
        self.assertFalse(item["supported"])
        with self.assertRaisesRegex(ValueError, "image_model_format_not_supported"):
            bridge.activate("ambiguous")

    def test_discovers_diffusers_and_activates_without_copying(self):
        model = self.downloads / "sdxl-base"
        model.mkdir()
        (model / "model_index.json").write_text("{}", encoding="utf-8")
        (model / "unet").mkdir()
        (model / "unet" / "diffusion_pytorch_model.safetensors").write_bytes(b"weights")
        (model / "vae").mkdir()
        (model / "vae" / "diffusion_pytorch_model.safetensors").write_bytes(b"vae")
        (model / "text_encoder").mkdir()
        (model / "text_encoder" / "model.safetensors").write_bytes(b"text")
        self.receipt("sdxl-base", model)
        bridge = image_model_bridge.ImageModelBridge(self.root)
        self.assertEqual(bridge.list_models()["models"][0]["format"], "diffusers")
        result = bridge.activate("sdxl-base")
        link = self.root / "Models" / "ComfyUI" / "diffusers" / "sdxl-base"
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), model.resolve())
        self.assertFalse(result["weights_copied"])
        self.assertTrue(bridge.list_models()["models"][0]["activated"])
        self.assertFalse(bridge.list_models()["models"][0]["sd_cpp_activated"])
        self.assertIn("diffusers: diffusers", bridge.config_path.read_text(encoding="utf-8"))

    def test_discovers_single_checkpoint(self):
        model = self.downloads / "sd15"
        model.mkdir()
        (model / "model.safetensors").write_bytes(b"weights")
        self.receipt("sd15", model)
        bridge = image_model_bridge.ImageModelBridge(self.root)
        item = bridge.list_models()["models"][0]
        self.assertEqual(item["format"], "checkpoints")
        bridge.activate("sd15")
        link = self.root / "Models" / "ComfyUI" / "checkpoints" / "sd15.safetensors"
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), (model / "model.safetensors").resolve())
        sd_cpp_link = self.downloads / "checkpoints" / "sd15.safetensors"
        self.assertTrue(sd_cpp_link.is_symlink())
        self.assertEqual(sd_cpp_link.resolve(), (model / "model.safetensors").resolve())
        self.assertTrue(bridge.list_models()["models"][0]["activated"])

    def test_reactivation_repairs_missing_sd_cpp_index_without_copying_weights(self):
        model = self.downloads / "sd15"
        model.mkdir()
        checkpoint = model / "model.safetensors"
        checkpoint.write_bytes(b"weights")
        self.receipt("sd15", model)
        bridge = image_model_bridge.ImageModelBridge(self.root)

        bridge.activate("sd15")
        sd_cpp_link = self.downloads / "checkpoints" / "sd15.safetensors"
        sd_cpp_link.unlink()
        partial = bridge.list_models()["models"][0]
        self.assertTrue(partial["comfyui_activated"])
        self.assertFalse(partial["sd_cpp_activated"])
        self.assertFalse(partial["activated"])

        bridge.activate("sd15")
        repaired = bridge.list_models()["models"][0]
        self.assertTrue(repaired["comfyui_activated"])
        self.assertTrue(repaired["sd_cpp_activated"])
        self.assertTrue(repaired["activated"])
        self.assertTrue(sd_cpp_link.is_symlink())
        self.assertEqual(sd_cpp_link.resolve(), checkpoint.resolve())
        self.assertEqual(checkpoint.read_bytes(), b"weights")

    def test_rejects_unsupported_multi_component_directory(self):
        model = self.downloads / "flux"
        model.mkdir()
        (model / "model_index.json").write_text("{}", encoding="utf-8")
        (model / "transformer").mkdir()
        (model / "transformer" / "diffusion_pytorch_model.safetensors").write_bytes(b"x")
        self.receipt("flux", model)
        bridge = image_model_bridge.ImageModelBridge(self.root)
        self.assertFalse(bridge.list_models()["models"][0]["supported"])
        with self.assertRaisesRegex(ValueError, "image_model_format_not_supported"):
            bridge.activate("flux")

    def test_rejects_path_escape_and_conflicting_destination(self):
        outside = self.root / "outside"
        outside.mkdir()
        self.receipt("escape", outside)
        bridge = image_model_bridge.ImageModelBridge(self.root)
        with self.assertRaises(FileNotFoundError):
            bridge.activate("escape")
        model = self.downloads / "sd15"
        model.mkdir()
        (model / "model.safetensors").write_bytes(b"x")
        self.receipt("sd15", model)
        target = self.root / "Models" / "ComfyUI" / "checkpoints" / "sd15.safetensors"
        target.parent.mkdir(parents=True)
        target.write_text("do not overwrite", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            bridge.activate("sd15")
        self.assertEqual(target.read_text(encoding="utf-8"), "do not overwrite")


    def test_workspace_symlink_escape_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "workspace"
            outside = Path(temporary) / "outside"
            root.mkdir()
            outside.mkdir()
            (root / "Models").symlink_to(outside, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "comfyui_managed_path_outside_workspace"):
                image_model_bridge.ImageModelBridge(root)



    def test_yaml_path_is_encoded_as_one_scalar(self):
        value = str(self.root) + chr(10) + "  injected: true"
        encoded = image_model_bridge._yaml_quote(value)
        self.assertNotIn(chr(10), encoded)
        self.assertEqual(json.loads(encoded), value)

    def test_non_object_receipt_is_ignored(self):
        (self.registry / "malformed.json").write_text("[]", encoding="utf-8")
        bridge = image_model_bridge.ImageModelBridge(self.root)
        self.assertEqual(bridge.list_models()["models"], [])


    def test_diffusers_symlink_escape_is_not_supported(self):
        model = self.downloads / "sdxl-link"
        outside = self.root / "outside"
        model.mkdir()
        outside.mkdir()
        (model / "model_index.json").write_text("{}", encoding="utf-8")
        for name in ("unet", "vae", "text_encoder"):
            (outside / name).mkdir()
        (outside / "unet" / "diffusion_pytorch_model.safetensors").write_bytes(b"x")
        (outside / "vae" / "diffusion_pytorch_model.safetensors").write_bytes(b"x")
        (outside / "text_encoder" / "model.safetensors").write_bytes(b"x")
        (model / "unet").symlink_to(outside / "unet", target_is_directory=True)
        (model / "vae").mkdir()
        (model / "vae" / "diffusion_pytorch_model.safetensors").write_bytes(b"x")
        (model / "text_encoder").mkdir()
        (model / "text_encoder" / "model.safetensors").write_bytes(b"x")
        self.receipt("sdxl-link", model)
        bridge = image_model_bridge.ImageModelBridge(self.root)
        item = next(item for item in bridge.list_models()["models"] if item["model_id"] == "sdxl-link")
        self.assertFalse(item["supported"])

    def test_receipt_symlink_is_ignored(self):
        model = self.downloads / "sd15"
        model.mkdir()
        (model / "model.safetensors").write_bytes(b"x")
        outside = self.root / "outside-receipt.json"
        outside.write_text(json.dumps({
            "status": "downloaded", "model_id": "sd15", "path": str(model)
        }), encoding="utf-8")
        (self.registry / "sd15.json").symlink_to(outside)
        bridge = image_model_bridge.ImageModelBridge(self.root)
        self.assertEqual(bridge.list_models()["models"], [])

    def test_library_response_does_not_disclose_absolute_model_or_config_paths(self):
        model = self.downloads / "private-model"
        model.mkdir()
        (model / "model.safetensors").write_bytes(b"weights")
        self.receipt("private-model", model)
        bridge = image_model_bridge.ImageModelBridge(self.root)
        result = bridge.list_models()
        serialized = json.dumps(result)
        self.assertNotIn(str(self.root), serialized)
        self.assertNotIn("config_path", result)
        self.assertNotIn("path", result["models"][0])

    def test_existing_unmanaged_config_is_never_overwritten(self):
        model = self.downloads / "sd15"
        model.mkdir()
        (model / "model.safetensors").write_bytes(b"x")
        self.receipt("sd15", model)
        bridge = image_model_bridge.ImageModelBridge(self.root)
        bridge.managed.mkdir(parents=True)
        original = "other_tool:" + chr(10) + "  base_path: /custom"
        bridge.config_path.write_text(original, encoding="utf-8")
        with self.assertRaisesRegex(FileExistsError, "comfyui_config_owned_by_user"):
            bridge.activate("sd15")
        target = bridge.managed / "checkpoints" / "sd15.safetensors"
        self.assertFalse(target.exists())
        self.assertEqual(bridge.config_path.read_text(encoding="utf-8"), original)

if __name__ == "__main__":
    unittest.main()
