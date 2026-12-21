import json
import os
import stat
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings_store


class IAlocalSettingsStoreTests(unittest.TestCase):
    def test_first_read_returns_defaults_without_creating_a_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = settings_store.IAlocalSettingsStore(temporary)
            result = store.read()
            self.assertFalse(result["exists"])
            self.assertEqual(result["settings"], settings_store.DEFAULT_SETTINGS)
            self.assertFalse(Path(result["settings_file"]).exists())

    def test_preferences_survive_a_new_store_instance(self):
        with tempfile.TemporaryDirectory() as temporary:
            first = settings_store.IAlocalSettingsStore(temporary)
            saved = first.update({
                "chat_font_size": 18,
                "chat_think_enabled": True,
                "think_mode": "deep",
                "chat_auto_speak": True,
                "sidebar_pinned_open": True,
                "gpu_power_percent": 80,
                "gpu_fan": dict(settings_store.DEFAULT_GPU_FAN_SETTINGS),
                "image_generation": dict(settings_store.DEFAULT_IMAGE_GENERATION_SETTINGS),
            })
            second = settings_store.IAlocalSettingsStore(temporary)
            loaded = second.read()
            self.assertTrue(saved["exists"])
            self.assertEqual(loaded["settings"], {
                "chat_font_size": 18,
                "chat_think_enabled": True,
                "think_mode": "deep",
                "chat_auto_speak": True,
                "sidebar_pinned_open": True,
                "gpu_power_percent": 80,
                "gpu_fan": dict(settings_store.DEFAULT_GPU_FAN_SETTINGS),
                "image_generation": dict(settings_store.DEFAULT_IMAGE_GENERATION_SETTINGS),
            })
            self.assertTrue(loaded["settings_file"].endswith("config/preferences.json"))
            self.assertEqual(loaded["settings"]["image_generation"]["chat_model"], "auto")

    def test_partial_update_preserves_other_preferences(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = settings_store.IAlocalSettingsStore(temporary)
            store.update({"chat_font_size": 16, "chat_think_enabled": True, "chat_auto_speak": True})
            result = store.update({"chat_font_size": 19})
            self.assertEqual(result["settings"], {
                "chat_font_size": 19,
                "chat_think_enabled": True,
                "think_mode": "normal",
                "chat_auto_speak": True,
                "sidebar_pinned_open": False,
                "gpu_power_percent": None,
                "gpu_fan": dict(settings_store.DEFAULT_GPU_FAN_SETTINGS),
                "image_generation": dict(settings_store.DEFAULT_IMAGE_GENERATION_SETTINGS),
            })

    def test_invalid_and_unknown_settings_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = settings_store.IAlocalSettingsStore(temporary)
            invalid = [
                {"chat_font_size": 11},
                {"chat_font_size": 21},
                {"chat_font_size": True},
                {"chat_think_enabled": 1},
                {"think_mode": "fast"},
                {"think_mode": True},
                {"chat_auto_speak": "true"},
                {"sidebar_pinned_open": "true"},
                {"gpu_power_percent": 29},
                {"gpu_power_percent": 101},
                {"gpu_power_percent": True},
                {"gpu_power_percent": "80"},
                {"unknown_option": True},
                {},
                [],
            ]
            for patch in invalid:
                with self.subTest(patch=patch):
                    with self.assertRaises(ValueError):
                        store.update(patch)

    def test_gpu_power_preference_is_optional_and_survives_partial_updates(self):
        with tempfile.TemporaryDirectory() as temporary:
            first = settings_store.IAlocalSettingsStore(temporary)
            self.assertIsNone(first.read()["settings"]["gpu_power_percent"])
            first.update({"gpu_power_percent": 75})
            second = settings_store.IAlocalSettingsStore(temporary)
            loaded = second.read()
            self.assertEqual(loaded["settings"]["gpu_power_percent"], 75)
            second.update({"chat_font_size": 17})
            self.assertEqual(second.read()["settings"]["gpu_power_percent"], 75)

    def test_image_generation_preferences_survive_partial_updates(self):
        with tempfile.TemporaryDirectory() as temporary:
            first = settings_store.IAlocalSettingsStore(temporary)
            first.update({"image_generation": {
                "chat_model": "sdcpp|sdxl-checkpoint|@shared/checkpoints/model.safetensors",
                "chat_edit_strength": "0.42", "studio_model": "checkpoint|portrait/model.safetensors",
                "studio_prompt": "cinematic forest", "studio_negative_prompt": "blurry",
                "studio_width": 1024, "studio_height": 768, "studio_steps": 30,
                "studio_cfg": 6.5, "studio_seed": 12345,
            }})
            first.update({"chat_font_size": 18})
            second = settings_store.IAlocalSettingsStore(temporary)
            loaded = second.read()["settings"]["image_generation"]
            self.assertEqual(loaded["chat_model"], "sdcpp|sdxl-checkpoint|@shared/checkpoints/model.safetensors")
            self.assertEqual(loaded["chat_edit_strength"], "0.42")
            self.assertEqual(loaded["studio_model"], "checkpoint|portrait/model.safetensors")
            self.assertEqual(loaded["studio_prompt"], "cinematic forest")
            self.assertEqual(loaded["studio_negative_prompt"], "blurry")
            self.assertEqual(loaded["studio_width"], 1024)
            self.assertEqual(loaded["studio_height"], 768)
            self.assertEqual(loaded["studio_steps"], 30)
            self.assertEqual(loaded["studio_cfg"], 6.5)
            self.assertEqual(loaded["studio_seed"], 12345)
            second.update({"image_generation": {"studio_steps": 12}})
            again = second.read()["settings"]["image_generation"]
            self.assertEqual(again["studio_steps"], 12)
            self.assertEqual(again["studio_prompt"], "cinematic forest")
            self.assertEqual(again["chat_model"], "sdcpp|sdxl-checkpoint|@shared/checkpoints/model.safetensors")

    def test_chat_preference_updates_do_not_reset_studio_generation_profile(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = settings_store.IAlocalSettingsStore(temporary)
            store.update({"image_generation": {
                "studio_model": "checkpoint|illustration/model.safetensors",
                "studio_prompt": "A detailed forest at dusk",
                "studio_negative_prompt": "blurry, low detail",
                "studio_width": 1024, "studio_height": 768,
                "studio_steps": 32, "studio_cfg": 6.5, "studio_seed": 24680,
            }})
            store.update({"image_generation": {
                "chat_model": "sdcpp|sdxl-checkpoint|@shared/checkpoints/model.safetensors",
                "chat_edit_strength": "0.42",
            }})
            persisted = store.read()["settings"]["image_generation"]
            self.assertEqual(persisted["studio_model"], "checkpoint|illustration/model.safetensors")
            self.assertEqual(persisted["studio_prompt"], "A detailed forest at dusk")
            self.assertEqual(persisted["studio_negative_prompt"], "blurry, low detail")
            self.assertEqual(persisted["studio_width"], 1024)
            self.assertEqual(persisted["studio_height"], 768)
            self.assertEqual(persisted["studio_steps"], 32)
            self.assertEqual(persisted["studio_cfg"], 6.5)
            self.assertEqual(persisted["studio_seed"], 24680)
            self.assertEqual(persisted["chat_edit_strength"], "0.42")

    def test_schema_v1_preferences_are_read_and_upgraded_without_losing_values(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = settings_store.IAlocalSettingsStore(temporary)
            store.config_dir.mkdir(parents=True)
            store.settings_file.write_text(json.dumps({"schema_version": 1, "settings": {
                "chat_font_size": 19, "chat_think_enabled": True
            }}), encoding="utf-8")
            loaded = store.read()
            self.assertEqual(loaded["settings"]["chat_font_size"], 19)
            self.assertTrue(loaded["settings"]["chat_think_enabled"])
            self.assertEqual(loaded["settings"]["image_generation"]["studio_width"], 512)
            store.update({"image_generation": {"studio_width": 1024}})
            persisted = json.loads(store.settings_file.read_text(encoding="utf-8"))
            self.assertEqual(persisted["schema_version"], 4)
            self.assertEqual(persisted["settings"]["chat_font_size"], 19)
            self.assertEqual(persisted["settings"]["image_generation"]["studio_width"], 1024)

    def test_gpu_fan_preferences_are_validated_and_preserved_by_partial_updates(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = settings_store.IAlocalSettingsStore(temporary)
            self.assertEqual(store.read()["settings"]["gpu_fan"], {"enabled": False, "profile": "balanced", "max_rpm": None})
            store.update({"gpu_fan": {"enabled": True, "profile": "cooling", "max_rpm": 2350}})
            store.update({"chat_font_size": 18})
            loaded = settings_store.IAlocalSettingsStore(temporary).read()["settings"]["gpu_fan"]
            self.assertEqual(loaded, {"enabled": True, "profile": "cooling", "max_rpm": 2350})
            for value in (
                {"enabled": 1}, {"enabled": "true"}, {"profile": "turbo"}, {"profile": []},
                {"max_rpm": True}, {"max_rpm": "2500"}, {"max_rpm": 499}, {"max_rpm": 50001},
                {"unknown": True}, {}, [],
            ):
                with self.subTest(value=value):
                    with self.assertRaises(ValueError):
                        store.update({"gpu_fan": value})

    def test_schema_v2_preferences_are_read_and_upgraded_without_losing_existing_values(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = settings_store.IAlocalSettingsStore(temporary)
            store.config_dir.mkdir(parents=True)
            store.settings_file.write_text(json.dumps({"schema_version": 2, "settings": {
                "chat_font_size": 18, "gpu_power_percent": 75,
            }}), encoding="utf-8")
            loaded = store.read()["settings"]
            self.assertEqual(loaded["chat_font_size"], 18)
            self.assertEqual(loaded["gpu_power_percent"], 75)
            self.assertEqual(loaded["gpu_fan"], {"enabled": False, "profile": "balanced", "max_rpm": None})
            store.update({"gpu_fan": {"profile": "quiet"}})
            persisted = json.loads(store.settings_file.read_text(encoding="utf-8"))
            self.assertEqual(persisted["schema_version"], 4)
            self.assertEqual(persisted["settings"]["chat_font_size"], 18)
            self.assertEqual(persisted["settings"]["gpu_power_percent"], 75)
            self.assertEqual(persisted["settings"]["gpu_fan"], {"enabled": False, "profile": "quiet", "max_rpm": None})
    def test_schema_v3_preferences_are_read_and_upgraded_without_losing_existing_values(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = settings_store.IAlocalSettingsStore(temporary)
            store.config_dir.mkdir(parents=True)
            store.settings_file.write_text(json.dumps({
                "schema_version": 3,
                "settings": {
                    "chat_font_size": 17,
                    "chat_think_enabled": True,
                    "chat_auto_speak": True,
                    "sidebar_pinned_open": True,
                    "gpu_power_percent": 80,
                    "gpu_fan": {"enabled": True, "profile": "cooling", "max_rpm": 2500},
                    "image_generation": {"chat_model": "qwen", "studio_width": 1024},
                },
            }), encoding="utf-8")

            loaded = store.read()["settings"]
            self.assertEqual(loaded["chat_font_size"], 17)
            self.assertTrue(loaded["chat_think_enabled"])
            self.assertTrue(loaded["chat_auto_speak"])
            self.assertTrue(loaded["sidebar_pinned_open"])
            self.assertEqual(loaded["gpu_power_percent"], 80)
            self.assertEqual(loaded["gpu_fan"], {"enabled": True, "profile": "cooling", "max_rpm": 2500})
            self.assertEqual(loaded["image_generation"]["chat_model"], "qwen")
            self.assertEqual(loaded["image_generation"]["studio_width"], 1024)
            self.assertEqual(loaded["think_mode"], "normal")

            store.update({"think_mode": "extended"})
            persisted = json.loads(store.settings_file.read_text(encoding="utf-8"))
            self.assertEqual(persisted["schema_version"], 4)
            self.assertEqual(persisted["settings"]["think_mode"], "extended")
            self.assertEqual(persisted["settings"]["chat_font_size"], 17)
            self.assertEqual(persisted["settings"]["gpu_fan"]["max_rpm"], 2500)
            self.assertEqual(persisted["settings"]["image_generation"]["studio_width"], 1024)

    def test_image_generation_preferences_reject_invalid_values(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = settings_store.IAlocalSettingsStore(temporary)
            invalid = [
                {"chat_model": "../escape"}, {"chat_edit_strength": "0.99"},
                {"studio_width": 1000}, {"studio_height": 2048}, {"studio_steps": 0},
                {"studio_cfg": float("nan")}, {"studio_seed": -1},
                {"studio_prompt": "x" * 4001}, {"unexpected": True},
            ]
            for patch in invalid:
                with self.subTest(patch=list(patch)):
                    with self.assertRaises(ValueError):
                        store.update({"image_generation": patch})

    def test_settings_file_and_directory_have_private_permissions(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = settings_store.IAlocalSettingsStore(temporary).update({"chat_auto_speak": True})
            directory_mode = stat.S_IMODE(Path(result["config_directory"]).stat().st_mode)
            file_mode = stat.S_IMODE(Path(result["settings_file"]).stat().st_mode)
            self.assertEqual(directory_mode, 0o700)
            self.assertEqual(file_mode, 0o600)

    def test_read_does_not_change_config_permissions_in_read_only_context(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = settings_store.IAlocalSettingsStore(temporary)
            store.config_dir.mkdir(parents=True)
            os.chmod(store.config_dir, 0o755)

            # A read-only systemd service must be able to load preferences without
            # attempting chmod on the config directory (which would fail with EROFS).
            with mock.patch.object(
                settings_store.os, "chmod", side_effect=OSError(30, "Read-only file system")
            ) as chmod:
                result = store.read()

            chmod.assert_not_called()
            self.assertFalse(result["exists"])
            self.assertEqual(stat.S_IMODE(store.config_dir.stat().st_mode), 0o755)

            # The writer still applies the private directory mode before mutation.
            store.update({"chat_auto_speak": True})
            self.assertEqual(stat.S_IMODE(store.config_dir.stat().st_mode), 0o700)

    def test_corrupt_file_is_backed_up_before_replacement(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = settings_store.IAlocalSettingsStore(temporary)
            store.config_dir.mkdir(parents=True)
            store.settings_file.write_text("{invalid json", encoding="utf-8")
            recovered = store.read()
            self.assertTrue(recovered["recovered"])
            saved = store.update({"chat_font_size": 17})
            backups = list(store.config_dir.glob("preferences.corrupt-*.json"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), "{invalid json")
            self.assertEqual(saved["settings"]["chat_font_size"], 17)
            self.assertFalse(saved["recovered"])

    def test_settings_file_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = settings_store.IAlocalSettingsStore(temporary)
            store.config_dir.mkdir(parents=True)
            outside = Path(temporary) / "outside.json"
            outside.write_text("{}", encoding="utf-8")
            try:
                store.settings_file.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks are unavailable on this platform")
            with self.assertRaises(RuntimeError):
                store.read()


if __name__ == "__main__":
    unittest.main(verbosity=2)
