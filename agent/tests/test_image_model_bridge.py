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
        self.assertTrue(bridge.list_models()["models"][0]["activated"])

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
        value = str(self.root) + "\\n  injected: true"
        encoded = image_model_bridge._yaml_quote(value)
        self.assertNotIn("\\n", encoded)
        self.assertEqual(json.loads(encoded), value)

    def test_non_object_receipt_is_ignored(self):
        (self.registry / "malformed.json").write_text("[]", encoding="utf-8")
        bridge = image_model_bridge.ImageModelBridge(self.root)
        self.assertEqual(bridge.list_models()["models"], [])


if __name__ == "__main__":
    unittest.main()
