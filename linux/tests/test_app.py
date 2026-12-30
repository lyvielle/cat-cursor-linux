"""Startup and settings regression tests. Run with QT_QPA_PLATFORM=offscreen."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from catcursor import app
from catcursor.model import Settings


class StartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def starts_with_cat(self, flag, enabled):
        # Never reach a running cat's socket or the real cursor theme
        with tempfile.TemporaryDirectory() as folder, \
                patch.dict(os.environ, CATCURSOR_DIR=folder), \
                patch.object(app, "_notify_running_instance", return_value=False), \
                patch.object(app.CatCursorApp, "_setup_ipc"), \
                patch.object(app.CatCursorApp, "_setup_tray"), \
                patch.object(app, "QApplication"), \
                patch.object(app, "atexit"), \
                patch.object(app, "signal"), \
                patch.object(app, "OverlayWindow") as overlay:
            Path(folder, "settings.json").write_text(json.dumps({"enabled": enabled}))
            app.main([flag])
            return overlay.return_value.start.call_count == 1

    def test_toggle_starts_with_the_cat_on(self):
        self.assertTrue(self.starts_with_cat("--toggle", enabled=False))
        self.assertTrue(self.starts_with_cat("--toggle", enabled=True))

    def test_background_keeps_the_saved_state(self):
        self.assertFalse(self.starts_with_cat("--background", enabled=False))
        self.assertTrue(self.starts_with_cat("--background", enabled=True))


class SettingsTests(unittest.TestCase):
    def test_missing_entries_use_the_defaults(self):
        self.assertEqual(Settings.from_json({}), Settings())


if __name__ == "__main__":
    unittest.main()
