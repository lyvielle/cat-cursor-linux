"""Session and mouse detection tests. No desktop or devices needed."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import PySide6

from catcursor.platform_linux import LayerShellHelper, PointerTracker, _EvdevMouseListener, needs_xwayland


class NeedsXWaylandTests(unittest.TestCase):
    def check(self, desktop, files, layer_shell):
        with tempfile.TemporaryDirectory() as d:
            lib = Path(d) / "Qt" / "lib"
            lib.mkdir(parents=True)
            for f in files:
                (lib / f).touch()
            with patch.dict(os.environ, XDG_CURRENT_DESKTOP=desktop, WAYLAND_DISPLAY="wayland-0", DISPLAY=":0"), \
                    patch.object(PySide6, "__file__", f"{d}/__init__.py"), \
                    patch.object(LayerShellHelper, "_load", return_value=layer_shell):
                return needs_xwayland()

    def test_detection(self):
        self.assertFalse(self.check("KDE", [], object()))  # Ubuntu 26.04: the folder is there, Qt isn't
        self.assertTrue(self.check("KDE", [], None))  # Debian 13: layer-shell-qt is too old
        self.assertTrue(self.check("KDE", ["libQt6Core.so.6"], object()))  # PySide6 from pip
        self.assertTrue(self.check("GNOME", [], object()))


class PointerDeviceTests(unittest.TestCase):
    def test_keyboards_are_rejected(self):
        try:
            from evdev import ecodes as e
        except ImportError:
            self.skipTest("needs python-evdev")
        buttons, wheel = {e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE}, {e.REL_X, e.REL_Y, e.REL_WHEEL}
        ok = _EvdevMouseListener._is_pointer
        self.assertTrue(ok(buttons, wheel, set()))
        self.assertTrue(ok({e.BTN_LEFT}, set(), {e.ABS_X}))  # touchpad
        self.assertTrue(ok(buttons | {e.KEY_A}, wheel, set()))  # Logitech G604
        self.assertFalse(ok({e.KEY_A}, set(), set()))
        self.assertFalse(ok({e.KEY_A, e.BTN_LEFT}, {e.REL_X, e.REL_Y}, set()))  # keyboard with a pointing stick
        self.assertFalse(ok({e.KEY_A, e.BTN_LEFT}, set(), {e.ABS_X}))  # keyboard with a touchpad


class X11ClickTests(unittest.TestCase):
    def test_one_click_reported_twice(self):
        t = PointerTracker()
        t._x11.active = t._evdev.active = True
        none, click = (False, False, False, 0, 0, 0, 0.0, 0.0, 0.0), (False, False, False, 1, 0, 0, 0.0, 0.0, 0.0)

        def frame(now, x11, evdev):
            with patch.object(t._x11, "poll", return_value=(5.0, 5.0, bool(x11), False, False, x11, 0, 0)), \
                    patch.object(t._evdev, "drain", return_value=click if evdev else none), \
                    patch("catcursor.platform_linux.time.monotonic", return_value=now):
                return t.sample(0, 0, 100, 100).left_clicks

        self.assertEqual([frame(10.0, 0, 1), frame(10.016, 1, 0)], [1, 0])  # evdev first, X11 a frame later
        self.assertEqual([frame(11.0, 1, 0), frame(11.016, 0, 1)], [1, 0])
        self.assertEqual([frame(12.0, 1, 1), frame(12.1, 1, 1)], [1, 1])  # a real double click


if __name__ == "__main__":
    unittest.main()
