import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QSettings

from deezr_player import APP_ID
from deezr_player.app import LEGACY_APP_ID, migrate_legacy_data


class LegacyMigrationTests(unittest.TestCase):
    def test_moves_profile_and_settings_to_new_names(self):
        with tempfile.TemporaryDirectory() as home:
            config_dir = str(Path(home) / ".config")
            with patch.dict(os.environ, {"HOME": home, "XDG_CONFIG_HOME": config_dir}):
                old_dir = Path(home) / ".local" / "share" / LEGACY_APP_ID
                cookie = old_dir / "storage" / "cookie-test"
                cookie.parent.mkdir(parents=True)
                cookie.write_text("session")

                old_settings = QSettings(LEGACY_APP_ID, LEGACY_APP_ID)
                old_settings.setValue("geometry", "saved")
                old_settings.sync()

                migrate_legacy_data()

                new_dir = Path(home) / ".local" / "share" / APP_ID
                self.assertEqual((new_dir / "storage" / "cookie-test").read_text(), "session")
                self.assertFalse(old_dir.exists())
                self.assertEqual(QSettings(APP_ID, APP_ID).value("geometry"), "saved")
                self.assertEqual(old_settings.allKeys(), [])

    def test_preserves_existing_new_profile_and_leaves_conflicting_old_cache(self):
        with tempfile.TemporaryDirectory() as home:
            config_dir = str(Path(home) / ".config")
            with patch.dict(os.environ, {"HOME": home, "XDG_CONFIG_HOME": config_dir}):
                root = Path(home) / ".local" / "share"
                old_dir = root / LEGACY_APP_ID
                new_dir = root / APP_ID
                (old_dir / "storage").mkdir(parents=True)
                (old_dir / "storage" / "cookie-test").write_text("session")
                (old_dir / "cache").mkdir()
                (old_dir / "cache" / "old").write_text("old")
                (new_dir / "cache").mkdir(parents=True)
                (new_dir / "cache" / "current").write_text("current")

                migrate_legacy_data()

                self.assertEqual((new_dir / "storage" / "cookie-test").read_text(), "session")
                self.assertEqual((new_dir / "cache" / "current").read_text(), "current")
                self.assertEqual((old_dir / "cache" / "old").read_text(), "old")


if __name__ == "__main__":
    unittest.main()
