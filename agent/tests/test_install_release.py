import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import install_release


class AtomicReleaseActivationTests(unittest.TestCase):
    def write_release(self, directory: Path, version: str) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "ialocal_agent.py").write_text(f"VERSION = {version!r}\n", encoding="utf-8")
        (directory / "voice_install_manager.py").write_text(f"# {version}\n", encoding="utf-8")

    def test_first_install_moves_a_complete_staged_release_into_place(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staging = root / ".app-staging"
            active = root / "app"
            archive = root / "releases"
            self.write_release(staging, "0.25.1")

            result = install_release.activate_release(staging, active, archive)

            self.assertEqual((active / "ialocal_agent.py").read_text(encoding="utf-8"), "VERSION = '0.25.1'\n")
            self.assertFalse(staging.exists())
            self.assertIsNone(result["previous_release"])

    def test_update_atomically_replaces_app_and_preserves_previous_release(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staging = root / ".app-staging"
            active = root / "app"
            archive = root / "releases"
            self.write_release(active, "0.25.0")
            self.write_release(staging, "0.25.1")

            result = install_release.activate_release(staging, active, archive)

            self.assertIn("0.25.1", (active / "ialocal_agent.py").read_text(encoding="utf-8"))
            previous = Path(result["previous_release"])
            self.assertTrue(previous.is_dir())
            self.assertIn("0.25.0", (previous / "ialocal_agent.py").read_text(encoding="utf-8"))
            self.assertFalse(staging.exists())

    def test_exchange_failure_keeps_the_previous_app_and_staging_intact(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staging = root / ".app-staging"
            active = root / "app"
            archive = root / "releases"
            self.write_release(active, "0.25.0")
            self.write_release(staging, "0.25.1")
            with mock.patch.object(install_release, "_rename_exchange", side_effect=OSError("unsupported")):
                with self.assertRaises(OSError):
                    install_release.activate_release(staging, active, archive)

            self.assertIn("0.25.0", (active / "ialocal_agent.py").read_text(encoding="utf-8"))
            self.assertIn("0.25.1", (staging / "ialocal_agent.py").read_text(encoding="utf-8"))

    def test_archive_failure_keeps_previous_release_in_staging_for_rollback(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staging = root / ".app-staging"
            active = root / "app"
            archive = root / "releases"
            self.write_release(active, "0.25.0")
            self.write_release(staging, "0.25.1")

            with mock.patch.object(install_release.os, "replace", side_effect=OSError("archive unavailable")):
                result = install_release.activate_release(staging, active, archive)

            self.assertEqual(result["previous_release"], str(staging))
            self.assertTrue(result["archive_warning"].startswith("previous_release_not_archived:"))
            self.assertIn("0.25.1", (active / "ialocal_agent.py").read_text(encoding="utf-8"))
            self.assertIn("0.25.0", (staging / "ialocal_agent.py").read_text(encoding="utf-8"))

    def test_symlink_paths_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staging = root / ".app-staging"
            active = root / "app"
            archive = root / "releases"
            self.write_release(staging, "0.25.1")
            target = root / "outside"
            self.write_release(target, "outside")
            active.symlink_to(target, target_is_directory=True)

            with self.assertRaisesRegex(ValueError, "unsafe_release_symlink"):
                install_release.activate_release(staging, active, archive)


if __name__ == "__main__":
    unittest.main()
