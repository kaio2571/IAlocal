import json
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import image_model_compatibility as compatibility


def write_safetensors(path, metadata=None, tensors=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    header = dict(tensors or {})
    if metadata is not None:
        header["__metadata__"] = metadata
    encoded = json.dumps(header, separators=(",", ":")).encode("utf-8")
    path.write_bytes(len(encoded).to_bytes(8, "little") + encoded)


def write_gguf(path, metadata):
    path.parent.mkdir(parents=True, exist_ok=True)
    output = bytearray(b"GGUF")
    output.extend((3).to_bytes(4, "little"))
    output.extend((0).to_bytes(8, "little"))
    output.extend(len(metadata).to_bytes(8, "little"))
    for key, value in metadata.items():
        key_bytes = key.encode("utf-8")
        value_bytes = str(value).encode("utf-8")
        output.extend(len(key_bytes).to_bytes(8, "little"))
        output.extend(key_bytes)
        output.extend((8).to_bytes(4, "little"))
        output.extend(len(value_bytes).to_bytes(8, "little"))
        output.extend(value_bytes)
    path.write_bytes(output)


class ModelRootTests(unittest.TestCase):
    def test_root_id_is_stable_and_uses_upstream_fnv1a_shape(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "Models"
            root.mkdir()
            first = compatibility.model_root_id(root)
            self.assertEqual(first, compatibility.model_root_id(root / "."))
            self.assertRegex(first, r"^@[0-9a-f]{16}$")


class SafeCheckpointInspectionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "models"
        self.root.mkdir()
        self.root_id = compatibility.model_root_id(self.root)

    def tearDown(self):
        self.temporary.cleanup()

    def inspect(self, relative, name=None):
        path = self.root / relative
        record = {
            "id": relative, "root": self.root_id, "relative_path": relative,
            "name": name or path.name, "category": "checkpoints",
        }
        return compatibility.inspect_model_file(record, [self.root])

    def test_safetensors_metadata_identifies_sd1_and_realistic_vision(self):
        write_safetensors(
            self.root / "checkpoints/realistic-vision-v6.safetensors",
            {"ss_base_model_version": "sd_v1"},
            {"cond_stage_model.transformer.text_model.embeddings.position_embedding.weight": {
                "dtype": "F16", "shape": [77, 768], "data_offsets": [0, 0]
            }},
        )
        result = self.inspect("checkpoints/realistic-vision-v6.safetensors")
        self.assertTrue(result["supported"])
        self.assertEqual(result["family"], "sd1")
        self.assertEqual(result["recipe_ids"], ["sd1-checkpoint"])
        self.assertEqual(result["confidence"], "high")

    def test_safetensors_metadata_identifies_sdxl_without_pairing_sd1_recipe(self):
        write_safetensors(
            self.root / "checkpoints/sdxl-base.safetensors",
            {"modelspec.architecture": "stable-diffusion-xl-v1-base"},
            {"conditioner.embedders.1.model.transformer.text_model.embeddings.position_embedding.weight": {
                "dtype": "F16", "shape": [77, 1280], "data_offsets": [0, 0]
            }},
        )
        result = self.inspect("checkpoints/sdxl-base.safetensors")
        self.assertTrue(result["supported"])
        self.assertEqual(result["family"], "sdxl")
        self.assertEqual(result["recipe_ids"], ["sdxl-checkpoint"])

    def test_safetensors_metadata_distinguishes_sd2_512_and_768(self):
        write_safetensors(
            self.root / "checkpoints/sd21-512.safetensors",
            {"ss_base_model_version": "sd_v2", "ss_resolution": "512"},
        )
        write_safetensors(
            self.root / "checkpoints/sd21-768.safetensors",
            {"ss_base_model_version": "sd_v2", "ss_resolution": "768"},
        )
        self.assertEqual(self.inspect("checkpoints/sd21-512.safetensors")["recipe_ids"], ["sd2-512-checkpoint"])
        self.assertEqual(self.inspect("checkpoints/sd21-768.safetensors")["recipe_ids"], ["sd2-768-checkpoint"])

    def test_curated_sd_turbo_filename_gets_only_turbo_recipe(self):
        write_safetensors(self.root / "checkpoints/sd-turbo.safetensors", {})
        result = self.inspect("checkpoints/sd-turbo.safetensors")
        self.assertEqual(result["recipe_ids"], ["sd-turbo"])
        self.assertEqual(result["variant"], "turbo")

    def test_chroma_gguf_is_detected_as_flux_and_fails_closed(self):
        write_gguf(
            self.root / "checkpoints/Chroma1-HD-Q4_K_S.gguf",
            {"general.architecture": "flux", "general.name": "Chroma1-HD Q4_K_S"},
        )
        result = self.inspect("checkpoints/Chroma1-HD-Q4_K_S.gguf")
        self.assertFalse(result["supported"])
        self.assertEqual(result["family"], "flux")
        self.assertEqual(result["recipe_ids"], [])
        self.assertIn("FLUX/Chroma", result["reason"])

    def test_unknown_pickle_checkpoint_is_never_deserialized_or_assumed(self):
        path = self.root / "checkpoints/unknown-model.ckpt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"not a pickle")
        result = self.inspect("checkpoints/unknown-model.ckpt")
        self.assertFalse(result["supported"])
        self.assertEqual(result["recipe_ids"], [])
        self.assertIn("não será desserializado", result["reason"])

    def test_malformed_safetensors_header_is_rejected(self):
        path = self.root / "checkpoints/broken.safetensors"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((4096).to_bytes(8, "little") + b"{}")
        result = self.inspect("checkpoints/broken.safetensors")
        self.assertFalse(result["supported"])
        self.assertIn("Cabeçalho", result["reason"])

    def test_path_traversal_and_wrong_root_are_rejected(self):
        record = {
            "id": "../outside.safetensors", "root": self.root_id,
            "relative_path": "../outside.safetensors", "name": "outside.safetensors",
            "category": "checkpoints",
        }
        self.assertFalse(compatibility.inspect_model_file(record, [self.root])["supported"])
        write_safetensors(self.root / "checkpoints/sd15.safetensors", {"ss_base_model_version": "sd_v1"})
        record = {
            "id": "checkpoints/sd15.safetensors", "root": "@0000000000000000",
            "relative_path": "checkpoints/sd15.safetensors", "name": "sd15.safetensors",
            "category": "checkpoints",
        }
        self.assertFalse(compatibility.inspect_model_file(record, [self.root])["supported"])

    def test_qualified_ids_must_match_the_reported_root(self):
        write_safetensors(self.root / "checkpoints/sd15.safetensors", {"ss_base_model_version": "sd_v1"})
        record = {
            "id": "@0000000000000000/checkpoints/sd15.safetensors",
            "root": self.root_id, "relative_path": "checkpoints/sd15.safetensors",
            "name": "sd15.safetensors", "category": "checkpoints",
        }
        self.assertFalse(compatibility.inspect_model_file(record, [self.root])["supported"])


if __name__ == "__main__":
    unittest.main()
