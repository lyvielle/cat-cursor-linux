"""Regression tests for niri desktop handling, frozen QCursor.pos(), and EV_ABS touchpads."""
from __future__ import annotations

import os
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from PySide6.QtCore import QPoint, QRect

from catcursor.cursor_hide import WaylandCursorHider, _detect_desktop_kind
from catcursor.platform_linux import PointerTracker, _TouchpadState, _WlCursorCapture

os.environ.pop("HYPRLAND_INSTANCE_SIGNATURE", None)  # on Hyprland the tracker would ask for the real pointer


class _FakeEcodes:
    BTN_TOUCH = 330
    BTN_TOOL_FINGER = 325
    BTN_TOOL_DOUBLETAP = 333
    BTN_TOOL_TRIPLETAP = 334
    BTN_TOOL_QUADTAP = 335
    BTN_TOOL_QUINTTAP = 328
    ABS_X = 0
    ABS_Y = 1
    ABS_MT_SLOT = 47
    ABS_MT_POSITION_X = 53
    ABS_MT_POSITION_Y = 54
    ABS_MT_TRACKING_ID = 57


class NiriCursorHideTests(unittest.TestCase):
    def test_niri_detected_before_tool_fallbacks(self) -> None:
        with patch.dict(
            os.environ,
            {"XDG_CURRENT_DESKTOP": "niri", "DESKTOP_SESSION": "", "NIRI_SOCKET": "", "HYPRLAND_INSTANCE_SIGNATURE": ""},
            clear=False,
        ), patch("catcursor.cursor_hide.shutil.which", return_value="/usr/bin/plasma-apply-cursortheme"):
            self.assertEqual(_detect_desktop_kind(), "niri")
            hider = WaylandCursorHider()
            self.assertFalse(hider.available)
            with patch("catcursor.cursor_hide.subprocess.run") as mock_run:
                hider.set_mode(True, True)
                mock_run.assert_not_called()

    def test_niri_socket_detected_even_without_xdg_desktop(self) -> None:
        with patch.dict(
            os.environ,
            {"XDG_CURRENT_DESKTOP": "", "DESKTOP_SESSION": "", "NIRI_SOCKET": "/run/user/1000/niri.sock", "HYPRLAND_INSTANCE_SIGNATURE": ""},
            clear=False,
        ), patch("catcursor.cursor_hide.shutil.which", return_value="/usr/bin/gsettings"):
            self.assertEqual(_detect_desktop_kind(), "niri")
            self.assertFalse(WaylandCursorHider().available)


class PointerTrackerNiriTests(unittest.TestCase):
    def test_backend_name_reports_niri(self) -> None:
        tracker = PointerTracker()
        with patch.dict(
            os.environ,
            {"XDG_CURRENT_DESKTOP": "niri", "NIRI_SOCKET": "/run/user/1000/niri.sock", "HYPRLAND_INSTANCE_SIGNATURE": ""},
            clear=False,
        ):
            self.assertEqual(tracker.backend_name, "niri Wayland")

    def test_frozen_qcursor_does_not_overwrite_evdev_deltas(self) -> None:
        tracker = PointerTracker()
        tracker._pos_x = 500.0
        tracker._pos_y = 400.0
        tracker._last_qt_pos = (500.0, 400.0)
        tracker._evdev.active = True

        # Frame 1: QCursor.pos() stays frozen at (500, 400) while evdev moves (+20, +10)
        with patch("catcursor.platform_linux.QCursor.pos", return_value=QPoint(500, 400)), \
                patch.object(tracker._evdev, "drain", return_value=(False, False, False, 0, 0, 0, 0.0, 20.0, 10.0)):
            m1 = tracker.sample(0.0, 0.0, 1920.0, 1080.0)
        self.assertAlmostEqual(m1.p.x, 520.0)
        self.assertAlmostEqual(m1.p.y, 1080.0 - 410.0)

        # Frame 2: QCursor.pos() still frozen at (500, 400) while evdev moves (+15, -5)
        with patch("catcursor.platform_linux.QCursor.pos", return_value=QPoint(500, 400)), \
                patch.object(tracker._evdev, "drain", return_value=(False, False, False, 0, 0, 0, 0.0, 15.0, -5.0)):
            m2 = tracker.sample(0.0, 0.0, 1920.0, 1080.0)
        self.assertAlmostEqual(m2.p.x, 535.0)
        self.assertAlmostEqual(m2.p.y, 1080.0 - 405.0)

        # Frame 3: QCursor.pos() actually changes (pointer re-entered a Qt window) -> recalibrates!
        with patch("catcursor.platform_linux.QCursor.pos", return_value=QPoint(800, 300)), \
                patch.object(tracker._evdev, "drain", return_value=(False, False, False, 0, 0, 0, 0.0, 0.0, 0.0)):
            m3 = tracker.sample(0.0, 0.0, 1920.0, 1080.0)
        self.assertAlmostEqual(m3.p.x, 800.0)
        self.assertAlmostEqual(m3.p.y, 1080.0 - 300.0)

    def test_typing_pulse_suppressed_after_pointer_activity(self) -> None:
        tracker = PointerTracker()
        tracker._last_pointer_activity = time.monotonic()
        with patch.object(tracker._typing, "poll_typing_pulse", return_value=True) as mock_poll:
            # Even if Wayland reports resume/active while idle > 0.5s, recent click/touch suppresses it
            self.assertFalse(tracker.poll_typing_pulse(1.0))
            mock_poll.assert_called_once()

        # Once pointer has been quiet for >0.75s and mouse_idle_sec >= 0.45, typing is allowed through
        tracker._last_pointer_activity = time.monotonic() - 1.0
        with patch.object(tracker._typing, "poll_typing_pulse", return_value=True):
            self.assertTrue(tracker.poll_typing_pulse(1.0))
            # Short idle window (<0.45s) still suppresses
            self.assertFalse(tracker.poll_typing_pulse(0.3))


class TouchpadAbsStateTests(unittest.TestCase):
    def _make_tp(self, res_x: int = 32, res_y: int = 32) -> _TouchpadState:
        ax = SimpleNamespace(min=0, max=4026, resolution=res_x)
        ay = SimpleNamespace(min=0, max=2348, resolution=res_y)
        return _TouchpadState.from_abs_info(ax, ay, has_tool_keys=True)

    def test_single_finger_move_and_no_jump_on_touch_or_mode_switch(self) -> None:
        ec = _FakeEcodes
        tp = self._make_tp(res_x=32, res_y=32)

        # Initial finger down -> anchor only, no delta
        tp.feed_key(ec.BTN_TOUCH, 1, ec)
        tp.feed_key(ec.BTN_TOOL_FINGER, 1, ec)
        tp.feed_abs(ec.ABS_X, 1000, ec)
        tp.feed_abs(ec.ABS_Y, 500, ec)
        self.assertEqual(tp.commit_frame(now=1.000), (0.0, 0.0, 0.0))

        # Single-finger move by +32 units (+1 mm) X, +64 units (+2 mm) Y in 0.05s
        tp.feed_abs(ec.ABS_X, 1032, ec)
        tp.feed_abs(ec.ABS_Y, 564, ec)
        dx, dy, sc = tp.commit_frame(now=1.050)
        mm_s = (1.0 ** 2 + 2.0 ** 2) ** 0.5 / 0.050
        gain = max(0.75, min(2.2, 0.75 + mm_s / 180.0))
        self.assertAlmostEqual(dx, _TouchpadState.DEFAULT_PX_PER_MM * 1.0 * gain)
        self.assertAlmostEqual(dy, _TouchpadState.DEFAULT_PX_PER_MM * 2.0 * gain)
        self.assertAlmostEqual(sc, 0.0)

        # Switch to two fingers -> mode change resets anchor, no jump
        tp.feed_key(ec.BTN_TOOL_FINGER, 0, ec)
        tp.feed_key(ec.BTN_TOOL_DOUBLETAP, 1, ec)
        tp.feed_abs(ec.ABS_X, 1500, ec)
        tp.feed_abs(ec.ABS_Y, 900, ec)
        self.assertEqual(tp.commit_frame(now=1.060), (0.0, 0.0, 0.0))

        # Two-finger scroll up (ABS_Y decreases by 320 units = 10 mm)
        tp.feed_abs(ec.ABS_Y, 580, ec)
        dx, dy, sc = tp.commit_frame(now=1.070)
        self.assertEqual((dx, dy), (0.0, 0.0))
        self.assertAlmostEqual(sc, _TouchpadState.DEFAULT_SCROLL_PER_MM * 10.0)

        # Lift back to one finger -> resets anchor, no jump
        tp.feed_key(ec.BTN_TOOL_DOUBLETAP, 0, ec)
        tp.feed_key(ec.BTN_TOOL_FINGER, 1, ec)
        tp.feed_abs(ec.ABS_X, 2000, ec)
        self.assertEqual(tp.commit_frame(now=1.080), (0.0, 0.0, 0.0))

        # Lift all fingers -> reset
        tp.feed_key(ec.BTN_TOUCH, 0, ec)
        tp.feed_key(ec.BTN_TOOL_FINGER, 0, ec)
        self.assertEqual(tp.commit_frame(now=1.090), (0.0, 0.0, 0.0))

        # Next touch far away -> no jump
        tp.feed_key(ec.BTN_TOUCH, 1, ec)
        tp.feed_key(ec.BTN_TOOL_FINGER, 1, ec)
        tp.feed_abs(ec.ABS_X, 300, ec)
        tp.feed_abs(ec.ABS_Y, 200, ec)
        self.assertEqual(tp.commit_frame(now=1.100), (0.0, 0.0, 0.0))

    def test_mt_position_slot0_fallback(self) -> None:
        ec = _FakeEcodes
        tp = self._make_tp(res_x=32, res_y=32)
        tp.feed_key(ec.BTN_TOUCH, 1, ec)
        tp.feed_key(ec.BTN_TOOL_FINGER, 1, ec)
        tp.feed_abs(ec.ABS_MT_SLOT, 0, ec)
        tp.feed_abs(ec.ABS_MT_TRACKING_ID, 42, ec)
        tp.feed_abs(ec.ABS_MT_POSITION_X, 500, ec)
        tp.feed_abs(ec.ABS_MT_POSITION_Y, 500, ec)
        self.assertEqual(tp.commit_frame(now=2.000), (0.0, 0.0, 0.0))

        # Slot 1 movement must not perturb slot 0 fallback
        tp.feed_abs(ec.ABS_MT_SLOT, 1, ec)
        tp.feed_abs(ec.ABS_MT_POSITION_X, 2000, ec)
        tp.feed_abs(ec.ABS_MT_SLOT, 0, ec)
        tp.feed_abs(ec.ABS_MT_POSITION_X, 532, ec)
        dx, dy, sc = tp.commit_frame(now=2.050)
        self.assertGreater(dx, 0.0)
        self.assertAlmostEqual(dy, 0.0)
        self.assertAlmostEqual(sc, 0.0)

    def test_tap_to_click_single_double_triple_and_physical_button_guard(self) -> None:
        ec = _FakeEcodes
        tp = self._make_tp(res_x=32, res_y=32)

        # Quick 1-finger tap -> left click (1)
        tp.feed_key(ec.BTN_TOUCH, 1, ec)
        tp.feed_key(ec.BTN_TOOL_FINGER, 1, ec)
        tp.feed_abs(ec.ABS_X, 1000, ec)
        tp.feed_abs(ec.ABS_Y, 1000, ec)
        tp.commit_frame(now=1.000)
        tp.feed_key(ec.BTN_TOUCH, 0, ec)
        tp.feed_key(ec.BTN_TOOL_FINGER, 0, ec)
        tp.commit_frame(now=1.090)
        self.assertEqual(tp.pop_tap(), 1)
        self.assertEqual(tp.pop_tap(), 0)

        # Quick 2-finger tap -> right click (2)
        tp.feed_key(ec.BTN_TOUCH, 1, ec)
        tp.feed_key(ec.BTN_TOOL_DOUBLETAP, 1, ec)
        tp.commit_frame(now=2.000)
        tp.feed_key(ec.BTN_TOUCH, 0, ec)
        tp.feed_key(ec.BTN_TOOL_DOUBLETAP, 0, ec)
        tp.commit_frame(now=2.080)
        self.assertEqual(tp.pop_tap(), 2)

        # Physical button press during touch must NOT emit duplicate tap click
        tp.feed_key(ec.BTN_TOUCH, 1, ec)
        tp.feed_key(ec.BTN_TOOL_FINGER, 1, ec)
        tp.commit_frame(now=3.000)
        tp.notify_physical_button()
        tp.feed_key(ec.BTN_TOUCH, 0, ec)
        tp.feed_key(ec.BTN_TOOL_FINGER, 0, ec)
        tp.commit_frame(now=3.100)
        self.assertEqual(tp.pop_tap(), 0)

        # Moving >3mm before lift is a swipe, not a tap
        tp.feed_key(ec.BTN_TOUCH, 1, ec)
        tp.feed_key(ec.BTN_TOOL_FINGER, 1, ec)
        tp.feed_abs(ec.ABS_X, 1000, ec)
        tp.feed_abs(ec.ABS_Y, 1000, ec)
        tp.commit_frame(now=4.000)
        tp.feed_abs(ec.ABS_X, 1200, ec)  # >6mm
        tp.commit_frame(now=4.050)
        tp.feed_key(ec.BTN_TOUCH, 0, ec)
        tp.feed_key(ec.BTN_TOOL_FINGER, 0, ec)
        tp.commit_frame(now=4.090)
        self.assertEqual(tp.pop_tap(), 0)

    def test_zero_resolution_fallback_and_speed_override(self) -> None:
        ec = _FakeEcodes
        tp = self._make_tp(res_x=0, res_y=0)
        tp.feed_key(ec.BTN_TOUCH, 1, ec)
        tp.feed_key(ec.BTN_TOOL_FINGER, 1, ec)
        tp.feed_abs(ec.ABS_X, 0, ec)
        tp.feed_abs(ec.ABS_Y, 0, ec)
        tp.commit_frame()
        tp.feed_abs(ec.ABS_X, 4026, ec)
        dx, dy, sc = tp.commit_frame()
        self.assertAlmostEqual(dx, 1200.0)
        self.assertAlmostEqual(dy, 0.0)
        self.assertAlmostEqual(sc, 0.0)

        with patch.dict(os.environ, {"CATCURSOR_TOUCHPAD_PX_PER_MM": "20.0"}, clear=False):
            tp2 = self._make_tp(res_x=32, res_y=32)
            self.assertAlmostEqual(tp2.scale_x, 20.0 / 32.0)


class WlCursorCaptureTests(unittest.TestCase):
    def _screen(self, name: str, x: int, y: int, w: int, h: int, dpr: float = 1.0):
        return SimpleNamespace(
            name=lambda: name,
            geometry=lambda: QRect(x, y, w, h),
            devicePixelRatio=lambda: dpr,
        )

    def test_fractional_scale_and_transform_and_multimonitor(self) -> None:
        s1 = self._screen("eDP-1", 0, 0, 1536, 960, 1.25)
        s2 = self._screen("DP-1", 1536, 0, 1080, 1920, 1.0)
        screens = [s1, s2]

        # 1920x1200 buffer at 1.25x -> 1536x960 logical
        gx, gy = _WlCursorCapture._to_global_logical("eDP-1", 960, 600, 1920, 1200, 0, 0, 0, 1, screens)
        self.assertAlmostEqual(gx, 768.0)
        self.assertAlmostEqual(gy, 480.0)

        # Rotated 90deg monitor (transform=1): buffer 1920x1080 -> transformed 1080x1920
        gx2, gy2 = _WlCursorCapture._to_global_logical("DP-1", 540, 960, 1920, 1080, 1, 1536, 0, 1, screens)
        self.assertAlmostEqual(gx2, 1536.0 + 540.0)
        self.assertAlmostEqual(gy2, 960.0)

    def test_pointer_tracker_uses_wl_cursor_exact_without_evdev_drift(self) -> None:
        tracker = PointerTracker()
        tracker._wl_cursor_pos._started = True
        tracker._wl_cursor_pos._lib = object()  # non-None dummy
        tracker._evdev.active = True
        with patch.object(_WlCursorCapture, "active", new_callable=lambda: property(lambda self: True)), \
                patch.object(tracker._wl_cursor_pos, "poll", return_value=(640.0, 360.0, True)), \
                patch.object(tracker._evdev, "drain", return_value=(False, False, False, 1, 0, 0, 0.0, 999.0, -500.0)):
            m = tracker.sample(0.0, 0.0, 1920.0, 1080.0)
        # Must use exact ext-capture coords, ignoring evdev relative drift, while keeping clicks
        self.assertAlmostEqual(m.p.x, 640.0)
        self.assertAlmostEqual(m.p.y, 1080.0 - 360.0)
        self.assertEqual(m.left_clicks, 1)


if __name__ == "__main__":
    unittest.main()
