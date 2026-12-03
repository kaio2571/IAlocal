import json
import os
import stat
import tempfile
import unittest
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
                "chat_auto_speak": True,
                "sidebar_pinned_open": True,
                "gpu_power_percent": 80,
            })
            second = settings_store.IAlocalSettingsStore(temporary)
            loaded = second.read()
            self.assertTrue(saved["exists"])
            self.assertEqual(loaded["settings"], {
                "chat_font_size": 18,
                "chat_think_enabled": True,
                "chat_auto_speak": True,
                "sidebar_pinned_open": True,
                "gpu_power_percent": 80,
            })
            self.assertTrue(loaded["settings_file"].endswith("config/preferences.json"))

    def test_partial_update_preserves_other_preferences(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = settings_store.IAlocalSettingsStore(temporary)
            store.update({"chat_font_size": 16, "chat_think_enabled": True, "chat_auto_speak": True})
            result = store.update({"chat_font_size": 19})
            self.assertEqual(result["settings"], {
                "chat_font_size": 19,
                "chat_think_enabled": True,
                "chat_auto_speak": True,
                "sidebar_pinned_open": False,
                "gpu_power_percent": None,
            })

    def test_invalid_and_unknown_settings_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = settings_store.IAlocalSettingsStore(temporary)
            invalid = [
                {"chat_font_size": 11},
                {"chat_font_size": 21},
                {"chat_font_size": True},
                {"chat_think_enabled": 1},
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

    def test_settings_file_and_directory_have_private_permissions(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = settings_store.IAlocalSettingsStore(temporary).update({"chat_auto_speak": True})
            directory_mode = stat.S_IMODE(Path(result["config_directory"]).stat().st_mode)
            file_mode = stat.S_IMODE(Path(result["settings_file"]).stat().st_mode)
            self.assertEqual(directory_mode, 0o700)
            self.assertEqual(file_mode, 0o600)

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
