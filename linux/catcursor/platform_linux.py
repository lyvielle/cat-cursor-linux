"""Linux desktop integration: LayerShellQt Wayland overlay, KDE KWin/X11/evdev pointer tracking, app-launch & PipeWire volume."""

from __future__ import annotations

import ctypes
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, SLOT, QTimer, Slot
from PySide6.QtGui import QCursor, QGuiApplication, QScreen, QWindow

from .cursor_hide import WaylandCursorHider
from .follower import MouseSample
from .maths import V2


def is_wayland() -> bool:
    plat = QGuiApplication.platformName().lower()
    if plat:
        return "wayland" in plat
    return os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY"))


def is_niri() -> bool:
    desk = (os.environ.get("XDG_CURRENT_DESKTOP", "") + " " + os.environ.get("DESKTOP_SESSION", "")).lower()
    return bool(os.environ.get("NIRI_SOCKET")) or "niri" in desk


def wayland_session() -> bool:
    """The session, not the Qt platform: on GNOME the app runs through XWayland inside a Wayland session."""
    return os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY"))


def is_gnome() -> bool:
    return "gnome" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower()  # also ubuntu:GNOME, zorin:GNOME


def xwayland() -> bool:
    return wayland_session() and not is_wayland()


def needs_xwayland() -> bool:
    """Wayland sessions where no layer-shell overlay can be made, so the overlay is an X11 window through XWayland:
    GNOME (no layer-shell), no or too old layer-shell-qt for Qt 6, or PySide6 from pip, whose own Qt can't load the system's."""
    if not (wayland_session() and os.environ.get("DISPLAY")):
        return False
    if is_gnome():
        return True
    import PySide6

    # Debian and Ubuntu packages have this folder too, but without Qt's libraries in it
    if any((Path(PySide6.__file__).parent / "Qt" / "lib").glob("libQt6Core.so*")):
        return True
    return LayerShellHelper._load() is None


class LayerShellHelper:
    """Attaches a per-window zwlr_layer_shell_v1 surface via layer-shell-qt's libLayerShellQtInterface.so.6."""

    ANCHOR_NONE = 0
    ANCHOR_TOP = 1
    ANCHOR_BOTTOM = 2
    ANCHOR_LEFT = 4
    ANCHOR_RIGHT = 8
    ANCHOR_ALL = 15

    LAYER_BACKGROUND = 0
    LAYER_BOTTOM = 1
    LAYER_TOP = 2
    LAYER_OVERLAY = 3

    KB_NONE = 0
    KB_EXCLUSIVE = 1
    KB_ON_DEMAND = 2

    _lib: Optional[ctypes.CDLL] = None
    _checked: bool = False

    @classmethod
    def _load(cls) -> Optional[ctypes.CDLL]:
        if cls._checked:
            return cls._lib
        cls._checked = True
        try:
            lib = ctypes.CDLL("libLayerShellQtInterface.so.6")
            lib._ZN12LayerShellQt6Window3getEP7QWindow.argtypes = [ctypes.c_void_p]
            lib._ZN12LayerShellQt6Window3getEP7QWindow.restype = ctypes.c_void_p

            lib._ZN12LayerShellQt6Window8setLayerENS0_5LayerE.argtypes = [ctypes.c_void_p, ctypes.c_int]
            lib._ZN12LayerShellQt6Window8setLayerENS0_5LayerE.restype = None

            lib._ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE.argtypes = [ctypes.c_void_p, ctypes.c_int]
            lib._ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE.restype = None

            lib._ZN12LayerShellQt6Window16setExclusiveZoneEi.argtypes = [ctypes.c_void_p, ctypes.c_int]
            lib._ZN12LayerShellQt6Window16setExclusiveZoneEi.restype = None

            lib._ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE.argtypes = [ctypes.c_void_p, ctypes.c_int]
            lib._ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE.restype = None

            lib._ZN12LayerShellQt6Window17setActivateOnShowEb.argtypes = [ctypes.c_void_p, ctypes.c_bool]
            lib._ZN12LayerShellQt6Window17setActivateOnShowEb.restype = None

            lib._ZN12LayerShellQt6Window9setScreenEP7QScreen.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            lib._ZN12LayerShellQt6Window9setScreenEP7QScreen.restype = None

            cls._lib = lib
        except Exception:
            cls._lib = None
        return cls._lib

    @classmethod
    def configure_overlay(cls, qwin: Optional[QWindow], screen: Optional[QScreen] = None) -> bool:
        if qwin is None or not is_wayland():
            return False
        lib = cls._load()
        if lib is None:
            return False
        try:
            import shiboken6
            if screen is not None:
                qwin.setScreen(screen)
            ptr = shiboken6.getCppPointer(qwin)[0]
            if not ptr:
                return False
            ls_win = lib._ZN12LayerShellQt6Window3getEP7QWindow(ctypes.c_void_p(ptr))
            if not ls_win:
                return False
            if screen is not None:
                scr_ptr = shiboken6.getCppPointer(screen)[0]
                if scr_ptr:
                    lib._ZN12LayerShellQt6Window9setScreenEP7QScreen(ctypes.c_void_p(ls_win), ctypes.c_void_p(scr_ptr))
            lib._ZN12LayerShellQt6Window8setLayerENS0_5LayerE(ctypes.c_void_p(ls_win), cls.LAYER_OVERLAY)
            lib._ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE(ctypes.c_void_p(ls_win), cls.ANCHOR_ALL)
            lib._ZN12LayerShellQt6Window16setExclusiveZoneEi(ctypes.c_void_p(ls_win), -1)
            lib._ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE(ctypes.c_void_p(ls_win), cls.KB_NONE)
            lib._ZN12LayerShellQt6Window17setActivateOnShowEb(ctypes.c_void_p(ls_win), False)
            return True
        except Exception:
            return False


class _KWinCursorReceiver(QObject):
    """DBus endpoint receiving cursor coords, app window launches, popup state, and global toggle from KWin."""

    def __init__(self, on_pos, on_window_added, on_menu, on_toggle=None, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._on_pos = on_pos
        self._on_window_added = on_window_added
        self._on_menu = on_menu
        self._on_toggle = on_toggle

    @Slot(int, int)
    def SetPos(self, x: int, y: int) -> None:
        self._on_pos(float(x), float(y))

    @Slot()
    def WindowAdded(self) -> None:
        self._on_window_added()

    @Slot(bool)
    def SetMenuOpen(self, open_: bool) -> None:
        self._on_menu(bool(open_))

    @Slot()
    def Toggle(self) -> None:
        if self._on_toggle is not None:
            self._on_toggle()


class _KWinWaylandBridge:
    """Loads a temporary KWin JS script over Session DBus for global cursorPos, window launches, popup menus, and hotkey."""

    SERVICE = "org.catcursor.App"
    PATH = "/Cursor"
    SCRIPT_NAME = "catcursor_pointer_bridge"

    def __init__(self, on_pos, on_window_added, on_menu, on_toggle=None) -> None:
        self._on_pos = on_pos
        self._on_window_added = on_window_added
        self._on_menu = on_menu
        self._on_toggle = on_toggle
        self._receiver: Optional[_KWinCursorReceiver] = None
        self._script_file: Optional[Path] = None
        self._active: bool = False

    @property
    def active(self) -> bool:
        return self._active

    def start(self) -> bool:
        if not is_wayland():
            return False
        try:
            from PySide6.QtDBus import QDBusConnection, QDBusInterface

            bus = QDBusConnection.sessionBus()
            if not bus.isConnected():
                return False

            # Ask for KWin itself: the session variables are missing when started over ssh or as a service
            iface = QDBusInterface("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", bus)
            if not iface.isValid():
                return False

            bus.registerService(self.SERVICE)
            self._receiver = _KWinCursorReceiver(self._on_pos, self._on_window_added, self._on_menu, self._on_toggle)
            bus.registerObject(
                self.PATH,
                self._receiver,
                QDBusConnection.RegisterOption.ExportAllSlots,
            )

            iface.call("unloadScript", self.SCRIPT_NAME)

            js = (
                "var lastX = -99999, lastY = -99999, popups = 0;\n"
                "function sendPos() {\n"
                "  var p = workspace.cursorPos;\n"
                "  if (!p) return;\n"
                "  var x = Math.round(p.x), y = Math.round(p.y);\n"
                "  if (x !== lastX || y !== lastY) {\n"
                "    lastX = x; lastY = y;\n"
                f'    callDBus("{self.SERVICE}", "{self.PATH}", "", "SetPos", x, y);\n'
                "  }\n"
                "}\n"
                "if (workspace.cursorPosChanged) {\n"
                "  workspace.cursorPosChanged.connect(sendPos);\n"
                "}\n"
                "if (workspace.windowAdded) {\n"
                "  workspace.windowAdded.connect(function(w) {\n"
                "    if (!w) return;\n"
                "    if (w.popupWindow) {\n"
                "      popups++;\n"
                f'      callDBus("{self.SERVICE}", "{self.PATH}", "", "SetMenuOpen", true);\n'
                "      w.closed.connect(function() {\n"
                "        popups = Math.max(0, popups - 1);\n"
                f'        callDBus("{self.SERVICE}", "{self.PATH}", "", "SetMenuOpen", popups > 0);\n'
                "      });\n"
                "    } else if (!w.skipTaskbar && !w.specialWindow && w.caption !== 'Cat Cursor Overlay' && w.caption !== 'Cat Cursor') {\n"
                f'      callDBus("{self.SERVICE}", "{self.PATH}", "", "WindowAdded");\n'
                "    }\n"
                "  });\n"
                "}\n"
                "if (typeof registerShortcut === 'function') {\n"
                '  registerShortcut("CatCursorToggle", "Toggle Cat Cursor", "Ctrl+Alt+Shift+C", function() {\n'
                f'    callDBus("{self.SERVICE}", "{self.PATH}", "", "Toggle");\n'
                "  });\n"
                "}\n"
                "sendPos();\n"
            )
            fd, tmp_name = tempfile.mkstemp(prefix="catcursor-kwin-", suffix=".js")
            os.close(fd)
            self._script_file = Path(tmp_name)
            self._script_file.write_text(js, encoding="utf-8")

            reply = iface.call("loadScript", str(self._script_file), self.SCRIPT_NAME)
            script_id = reply.arguments()[0] if reply.arguments() else -1
            if isinstance(script_id, int) and script_id >= 0:
                s_iface = QDBusInterface("org.kde.KWin", f"/Scripting/Script{script_id}", "org.kde.kwin.Script", bus)
                if s_iface.isValid():
                    s_iface.call("run")
                else:
                    iface.call("start")
                self._active = True
                return True
        except Exception:
            pass
        self.stop()
        return False

    def stop(self) -> None:
        self._active = False
        try:
            from PySide6.QtDBus import QDBusConnection, QDBusInterface
            bus = QDBusConnection.sessionBus()
            if bus.isConnected():
                iface = QDBusInterface("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", bus)
                if iface.isValid():
                    iface.call("unloadScript", self.SCRIPT_NAME)
                bus.unregisterObject(self.PATH)
                bus.unregisterService(self.SERVICE)
        except Exception:
            pass
        if self._script_file is not None:
            try:
                self._script_file.unlink()
            except OSError:
                pass
            self._script_file = None
        self._receiver = None


class _AppLaunchMonitor(QObject):
    """Detects desktop application launches via systemd user session DBus (app-*.scope / app-*.service)."""

    def __init__(self, on_launch, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._on_launch = on_launch
        self.active = False

    def start(self) -> bool:
        try:
            from PySide6.QtDBus import QDBusConnection, QDBusInterface

            bus = QDBusConnection.sessionBus()
            if not bus.isConnected():
                return False
            mgr = QDBusInterface(
                "org.freedesktop.systemd1",
                "/org/freedesktop/systemd1",
                "org.freedesktop.systemd1.Manager",
                bus,
            )
            if not mgr.isValid():
                return False
            mgr.call("Subscribe")
            ok1 = bus.connect(
                "org.freedesktop.systemd1",
                "/org/freedesktop/systemd1",
                "org.freedesktop.systemd1.Manager",
                "JobNew",
                self,
                SLOT("on_job_new(uint,QDBusObjectPath,QString)"),
            )
            ok2 = bus.connect(
                "org.freedesktop.systemd1",
                "/org/freedesktop/systemd1",
                "org.freedesktop.systemd1.Manager",
                "UnitNew",
                self,
                SLOT("on_unit_new(QString,QDBusObjectPath)"),
            )
            self.active = bool(ok1 or ok2)
            return self.active
        except Exception:
            self.active = False
            return False

    @staticmethod
    def _is_user_app_unit(unit: str) -> bool:
        if not unit.startswith("app-"):
            return False
        low = unit.lower()
        for ignore in ("cat-cursor", "catcursor", "xdg-desktop-portal", "kwallet", "kglobalaccel", "plasmashell", "kwin", "dbus"):
            if ignore in low:
                return False
        return unit.endswith(".scope") or unit.endswith(".service")

    @Slot("uint", "QDBusObjectPath", str)
    def on_job_new(self, _job_id: int, _path, unit: str) -> None:
        if self._is_user_app_unit(unit):
            self._on_launch()

    @Slot(str, "QDBusObjectPath")
    def on_unit_new(self, unit: str, _path) -> None:
        if self._is_user_app_unit(unit):
            self._on_launch()

    def stop(self) -> None:
        if not self.active:
            return
        try:
            from PySide6.QtDBus import QDBusConnection
            bus = QDBusConnection.sessionBus()
            if bus.isConnected():
                bus.disconnect(
                    "org.freedesktop.systemd1",
                    "/org/freedesktop/systemd1",
                    "org.freedesktop.systemd1.Manager",
                    "JobNew",
                    self,
                    SLOT("on_job_new(uint,QDBusObjectPath,QString)"),
                )
                bus.disconnect(
                    "org.freedesktop.systemd1",
                    "/org/freedesktop/systemd1",
                    "org.freedesktop.systemd1.Manager",
                    "UnitNew",
                    self,
                    SLOT("on_unit_new(QString,QDBusObjectPath)"),
                )
        except Exception:
            pass
        self.active = False


class _TouchpadState:
    """Converts EV_ABS touchpad single-finger motion and two-finger vertical scroll into relative deltas.
    Supports both standard ABS_X/ABS_Y and Type-B ABS_MT_POSITION_X/Y (slot 0) fallback,
    with gentle velocity-based acceleration to better approximate libinput."""

    DEFAULT_PX_PER_MM = 14.0
    DEFAULT_SCROLL_PER_MM = 0.6
    TAP_MAX_SEC = 0.22
    TAP_MAX_MM = 3.0

    def __init__(
        self,
        scale_x: float,
        scale_y: float,
        scroll_scale: float,
        has_tool_keys: bool = True,
        res_x: float = 0.0,
        res_y: float = 0.0,
    ) -> None:
        self.scale_x = scale_x
        self.scale_y = scale_y
        self.scroll_scale = scroll_scale
        self.has_tool_keys = has_tool_keys
        self._res_x = res_x
        self._res_y = res_y
        self._tap_enabled = os.environ.get("CATCURSOR_TOUCHPAD_TAP", "1") != "0"
        self._touching = False
        self._one_finger = False
        self._two_finger = False
        self._other_finger = False
        self._mt_slot = 0
        self._saw_abs_xy = False
        self._cur_x: Optional[int] = None
        self._cur_y: Optional[int] = None
        self._mt_x: Optional[int] = None
        self._mt_y: Optional[int] = None
        self._prev_x: Optional[int] = None
        self._prev_y: Optional[int] = None
        self._mode: Optional[str] = None
        self._last_syn_t: float = 0.0
        self._tap_down_t: Optional[float] = None
        self._tap_down_x: Optional[int] = None
        self._tap_down_y: Optional[int] = None
        self._tap_max_dist_mm: float = 0.0
        self._tap_max_fingers: int = 0
        self._tap_saw_physical_btn: bool = False
        self._pending_tap: int = 0

    @classmethod
    def from_abs_info(cls, abs_x, abs_y, has_tool_keys: bool = True) -> _TouchpadState:
        px_per_mm = cls.DEFAULT_PX_PER_MM
        env_speed = os.environ.get("CATCURSOR_TOUCHPAD_PX_PER_MM", "")
        if env_speed:
            try:
                val = float(env_speed)
                if val > 0.0:
                    px_per_mm = val
            except ValueError:
                pass

        res_x = float(getattr(abs_x, "resolution", 0) or 0)
        res_y = float(getattr(abs_y, "resolution", 0) or 0)
        if res_x > 0.0:
            scale_x = px_per_mm / res_x
        else:
            span_x = max(1, int(getattr(abs_x, "max", 1000)) - int(getattr(abs_x, "min", 0)))
            scale_x = 1200.0 / float(span_x)

        if res_y > 0.0:
            scale_y = px_per_mm / res_y
            scroll_scale = cls.DEFAULT_SCROLL_PER_MM / res_y
        else:
            span_y = max(1, int(getattr(abs_y, "max", 1000)) - int(getattr(abs_y, "min", 0)))
            scale_y = 800.0 / float(span_y)
            scroll_scale = 36.0 / float(span_y)

        return cls(scale_x, scale_y, scroll_scale, has_tool_keys=has_tool_keys, res_x=res_x, res_y=res_y)

    def reset(self) -> None:
        self._mode = None
        self._prev_x = None
        self._prev_y = None
        self._last_syn_t = 0.0
        self._tap_down_t = None
        self._tap_down_x = None
        self._tap_down_y = None
        self._tap_max_dist_mm = 0.0
        self._tap_max_fingers = 0
        self._tap_saw_physical_btn = False

    def notify_physical_button(self) -> None:
        self._tap_saw_physical_btn = True

    def pop_tap(self) -> int:
        btn = self._pending_tap
        self._pending_tap = 0
        return btn

    def feed_key(self, code: int, value: int, ecodes) -> None:
        down = value != 0
        if code == ecodes.BTN_TOUCH:
            self._touching = down
        elif code == getattr(ecodes, "BTN_TOOL_FINGER", -1):
            self._one_finger = down
        elif code == getattr(ecodes, "BTN_TOOL_DOUBLETAP", -1):
            self._two_finger = down
        elif code in (
            getattr(ecodes, "BTN_TOOL_TRIPLETAP", -1),
            getattr(ecodes, "BTN_TOOL_QUADTAP", -1),
            getattr(ecodes, "BTN_TOOL_QUINTTAP", -1),
        ):
            self._other_finger = down

    def feed_abs(self, code: int, value: int, ecodes) -> None:
        if code == ecodes.ABS_X:
            self._cur_x = int(value)
            self._saw_abs_xy = True
        elif code == ecodes.ABS_Y:
            self._cur_y = int(value)
            self._saw_abs_xy = True
        elif code == getattr(ecodes, "ABS_MT_SLOT", -1):
            self._mt_slot = int(value)
        elif code == getattr(ecodes, "ABS_MT_POSITION_X", -1) and self._mt_slot == 0:
            self._mt_x = int(value)
        elif code == getattr(ecodes, "ABS_MT_POSITION_Y", -1) and self._mt_slot == 0:
            self._mt_y = int(value)
        elif code == getattr(ecodes, "ABS_MT_TRACKING_ID", -1) and self._mt_slot == 0 and int(value) < 0:
            self._mt_x = None
            self._mt_y = None

    def commit_frame(self, now: Optional[float] = None) -> tuple[float, float, float]:
        """Call on EV_SYN/SYN_REPORT. Returns (dx, dy, scroll)."""
        if now is None:
            now = time.monotonic()

        use_x = self._cur_x if self._saw_abs_xy else self._mt_x
        use_y = self._cur_y if self._saw_abs_xy else self._mt_y
        if use_x is None:
            use_x = self._mt_x
        if use_y is None:
            use_y = self._mt_y

        # Track quick taps (1/2/3-finger) because libinput synthesizes tap-to-click
        # inside the compositor without emitting BTN_LEFT/BTN_RIGHT on evdev.
        if self._touching:
            fingers = 3 if self._other_finger else (2 if self._two_finger else (1 if self._one_finger else 0))
            if self._tap_down_t is None:
                self._tap_down_t = now
                self._tap_down_x = use_x
                self._tap_down_y = use_y
                self._tap_max_dist_mm = 0.0
                self._tap_max_fingers = fingers
                self._tap_saw_physical_btn = False
            else:
                if fingers > self._tap_max_fingers:
                    self._tap_max_fingers = fingers
                if self._tap_down_x is None and use_x is not None:
                    self._tap_down_x = use_x
                if self._tap_down_y is None and use_y is not None:
                    self._tap_down_y = use_y
                if (
                    self._tap_down_x is not None
                    and self._tap_down_y is not None
                    and use_x is not None
                    and use_y is not None
                ):
                    dx_mm = (use_x - self._tap_down_x) / (self._res_x if self._res_x > 0.0 else 32.0)
                    dy_mm = (use_y - self._tap_down_y) / (self._res_y if self._res_y > 0.0 else 32.0)
                    dist_mm = (dx_mm * dx_mm + dy_mm * dy_mm) ** 0.5
                    if dist_mm > self._tap_max_dist_mm:
                        self._tap_max_dist_mm = dist_mm
        elif self._tap_down_t is not None:
            dur = now - self._tap_down_t
            fingers = self._tap_max_fingers or (1 if not self.has_tool_keys else 0)
            if (
                self._tap_enabled
                and not self._tap_saw_physical_btn
                and 0.0 <= dur <= self.TAP_MAX_SEC
                and self._tap_max_dist_mm <= self.TAP_MAX_MM
                and fingers in (1, 2, 3)
            ):
                self._pending_tap = fingers
            self._tap_down_t = None
            self._tap_down_x = None
            self._tap_down_y = None
            self._tap_max_dist_mm = 0.0
            self._tap_max_fingers = 0
            self._tap_saw_physical_btn = False

        if not self._touching or self._other_finger:
            mode = None
        elif self._two_finger:
            mode = "scroll"
        elif self._one_finger or not self.has_tool_keys:
            mode = "move"
        else:
            mode = None

        if mode is None:
            self._mode = None
            self._prev_x = None
            self._prev_y = None
            self._last_syn_t = 0.0
            return (0.0, 0.0, 0.0)

        if use_x is None or use_y is None:
            self._mode = mode
            return (0.0, 0.0, 0.0)

        if mode != self._mode or self._prev_x is None or self._prev_y is None:
            self._mode = mode
            self._prev_x = use_x
            self._prev_y = use_y
            self._last_syn_t = now
            return (0.0, 0.0, 0.0)

        raw_dx = use_x - self._prev_x
        raw_dy = use_y - self._prev_y
        self._prev_x = use_x
        self._prev_y = use_y
        dt = max(0.004, min(0.05, now - self._last_syn_t)) if self._last_syn_t > 0.0 else 0.008
        self._last_syn_t = now

        if mode == "move":
            dx = raw_dx * self.scale_x
            dy = raw_dy * self.scale_y
            # Mild velocity-based gain so slow moves stay steady and quick swipes cross the screen
            if self._res_x > 0.0 and self._res_y > 0.0:
                mm_s = ((raw_dx / self._res_x) ** 2 + (raw_dy / self._res_y) ** 2) ** 0.5 / dt
                gain = max(0.75, min(2.2, 0.75 + mm_s / 180.0))
                dx *= gain
                dy *= gain
            return (dx, dy, 0.0)
        return (0.0, 0.0, -raw_dy * self.scroll_scale)


class _EvdevMouseListener:
    """Pointer-only evdev listener for global clicks, right-clicks, drag holds, standard/hi-res scroll wheel,
    and relative motion (including EV_ABS touchpad fallback).
    Rejects keyboards and hotplug-rescans for mice."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.active = False
        self.device_count = 0
        self._left = False
        self._right = False
        self._other = False
        self._left_clicks = 0
        self._right_clicks = 0
        self._other_clicks = 0
        self._scroll = 0.0
        self._rel_dx = 0.0
        self._rel_dy = 0.0
        self._last_activity = 0.0

    @staticmethod
    def _is_pointer(keys: set, rels: set, abss: set) -> bool:
        from evdev import ecodes as e

        if e.BTN_LEFT not in keys or not (e.REL_X in rels or e.REL_WHEEL in rels or e.ABS_X in abss):
            return False
        # Some gaming mice (Logitech G604) also list every keyboard key: with those it must be a full wheel mouse.
        # _loop only looks at mouse buttons and movement, never at other keys.
        return e.KEY_A not in keys or ({e.REL_X, e.REL_Y, e.REL_WHEEL} <= rels and {e.BTN_RIGHT, e.BTN_MIDDLE} <= keys)

    @classmethod
    def _open_pointer_devices(cls):
        import evdev
        from evdev import ecodes

        rel_wheel_hi = getattr(ecodes, "REL_WHEEL_HI_RES", 11)
        rel_hwheel_hi = getattr(ecodes, "REL_HWHEEL_HI_RES", 12)
        devices = []
        for path in evdev.list_devices():
            try:
                dev = evdev.InputDevice(path)
                caps = dev.capabilities()
                keys = set(caps.get(ecodes.EV_KEY, []))
                rels = set(caps.get(ecodes.EV_REL, []))
                abs_info = {}
                for item in caps.get(ecodes.EV_ABS, []):
                    if isinstance(item, tuple) and len(item) == 2:
                        abs_info[item[0]] = item[1]
                    else:
                        abs_info[item] = None
                if cls._is_pointer(keys, rels, set(abs_info)):
                    has_hi_res = (rel_wheel_hi in rels) or (rel_hwheel_hi in rels)
                    touchpad: Optional[_TouchpadState] = None
                    if (
                        ecodes.REL_X not in rels
                        and ecodes.REL_Y not in rels
                        and ecodes.ABS_X in abs_info
                        and ecodes.ABS_Y in abs_info
                        and (ecodes.BTN_TOUCH in keys or ecodes.BTN_TOOL_FINGER in keys)
                    ):
                        has_tool_keys = (ecodes.BTN_TOOL_FINGER in keys) or (ecodes.BTN_TOOL_DOUBLETAP in keys)
                        touchpad = _TouchpadState.from_abs_info(
                            abs_info[ecodes.ABS_X],
                            abs_info[ecodes.ABS_Y],
                            has_tool_keys=has_tool_keys,
                        )
                    devices.append((dev, has_hi_res, touchpad))
                else:
                    dev.close()
            except Exception:
                continue
        return devices

    def start(self) -> bool:
        try:
            import evdev  # noqa: F401
        except Exception:
            return False

        devices = self._open_pointer_devices()
        self.device_count = len(devices)
        self.active = self.device_count > 0
        self._stop.clear()
        # Run listener thread even if 0 devices initially so hotplugged / newly permitted mice appear automatically
        self._thread = threading.Thread(target=self._loop, args=(devices,), daemon=True, name="catcursor-evdev")
        self._thread.start()
        return self.active

    def _loop(self, initial_devices) -> None:
        import select
        from evdev import ecodes

        rel_wheel_hi = getattr(ecodes, "REL_WHEEL_HI_RES", 11)
        rel_hwheel_hi = getattr(ecodes, "REL_HWHEEL_HI_RES", 12)
        other_btns = {
            ecodes.BTN_MIDDLE,
            getattr(ecodes, "BTN_SIDE", 275),
            getattr(ecodes, "BTN_EXTRA", 276),
        }
        syn_dropped = getattr(ecodes, "SYN_DROPPED", 3)

        fd_map: dict[int, tuple] = {d.fd: (d, hi, tp) for d, hi, tp in initial_devices}
        last_scan = time.monotonic()

        try:
            while not self._stop.is_set():
                now = time.monotonic()
                if (not fd_map and now - last_scan >= 2.0) or (now - last_scan >= 8.0):
                    last_scan = now
                    known_paths = {d.path for d, _, _ in fd_map.values()}
                    for dev, hi, tp in self._open_pointer_devices():
                        if dev.path in known_paths:
                            dev.close()
                        else:
                            fd_map[dev.fd] = (dev, hi, tp)
                    self.device_count = len(fd_map)
                    self.active = self.device_count > 0

                if not fd_map:
                    self._stop.wait(0.25)
                    continue

                try:
                    r, _, _ = select.select(list(fd_map.keys()), [], [], 0.1)
                except OSError:
                    # Clean up closed descriptors
                    for fd in list(fd_map.keys()):
                        dev, _, _ = fd_map[fd]
                        try:
                            os.fstat(fd)
                        except OSError:
                            fd_map.pop(fd, None)
                            try:
                                dev.close()
                            except Exception:
                                pass
                    self.device_count = len(fd_map)
                    self.active = self.device_count > 0
                    continue

                for fd in r:
                    entry = fd_map.get(fd)
                    if entry is None:
                        continue
                    dev, has_hi_res, touchpad = entry
                    try:
                        for ev in dev.read():
                            if ev.type == ecodes.EV_KEY:
                                if touchpad is not None:
                                    touchpad.feed_key(ev.code, ev.value, ecodes)
                                    if ev.value != 0 and ev.code in (ecodes.BTN_LEFT, ecodes.BTN_RIGHT, ecodes.BTN_MIDDLE):
                                        touchpad.notify_physical_button()
                                with self._lock:
                                    self._last_activity = time.monotonic()
                                    down = ev.value != 0
                                    if ev.code == ecodes.BTN_LEFT:
                                        if down and not self._left:
                                            self._left_clicks += 1
                                        self._left = down
                                    elif ev.code == ecodes.BTN_RIGHT:
                                        if down and not self._right:
                                            self._right_clicks += 1
                                        self._right = down
                                    elif ev.code in other_btns:
                                        if down and not self._other:
                                            self._other_clicks += 1
                                        self._other = down
                            elif ev.type == ecodes.EV_REL:
                                with self._lock:
                                    self._last_activity = time.monotonic()
                                    if ev.code == rel_wheel_hi:
                                        self._scroll += (ev.value / 120.0) * 6.0
                                    elif ev.code == rel_hwheel_hi:
                                        self._scroll += (ev.value / 120.0) * 4.0
                                    elif ev.code == ecodes.REL_WHEEL and not has_hi_res:
                                        self._scroll += ev.value * 6.0
                                    elif ev.code == ecodes.REL_HWHEEL and not has_hi_res:
                                        self._scroll += ev.value * 4.0
                                    elif ev.code == ecodes.REL_X:
                                        self._rel_dx += ev.value
                                    elif ev.code == ecodes.REL_Y:
                                        self._rel_dy += ev.value
                            elif ev.type == ecodes.EV_ABS and touchpad is not None:
                                touchpad.feed_abs(ev.code, ev.value, ecodes)
                                with self._lock:
                                    self._last_activity = time.monotonic()
                            elif ev.type == ecodes.EV_SYN and touchpad is not None:
                                if ev.code == syn_dropped:
                                    touchpad.reset()
                                elif ev.code == ecodes.SYN_REPORT:
                                    tdx, tdv, tsc = touchpad.commit_frame()
                                    tap_btn = touchpad.pop_tap()
                                    if tdx != 0.0 or tdv != 0.0 or tsc != 0.0 or tap_btn:
                                        with self._lock:
                                            self._last_activity = time.monotonic()
                                            self._rel_dx += tdx
                                            self._rel_dy += tdv
                                            self._scroll += tsc
                                            if tap_btn == 1:
                                                self._left_clicks += 1
                                            elif tap_btn == 2:
                                                self._right_clicks += 1
                                            elif tap_btn == 3:
                                                self._other_clicks += 1
                    except BlockingIOError:
                        continue
                    except OSError:
                        fd_map.pop(fd, None)
                        try:
                            dev.close()
                        except Exception:
                            pass
                        self.device_count = len(fd_map)
                        self.active = self.device_count > 0
        finally:
            for dev, _, _ in fd_map.values():
                try:
                    dev.close()
                except Exception:
                    pass

    @property
    def last_activity(self) -> float:
        with self._lock:
            return self._last_activity

    def drain(self) -> tuple[bool, bool, bool, int, int, int, float, float, float]:
        with self._lock:
            res = (
                self._left, self._right, self._other,
                self._left_clicks, self._right_clicks, self._other_clicks,
                self._scroll, self._rel_dx, self._rel_dy,
            )
            self._left_clicks = 0
            self._right_clicks = 0
            self._other_clicks = 0
            self._scroll = 0.0
            self._rel_dx = 0.0
            self._rel_dy = 0.0
            return res

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=0.5)
            self._thread = None
        self.active = False
        self.device_count = 0


GNOME_EXTENSION = "cat-cursor@lyvielle.github.io"


class _GnomeShellPointer:
    """GNOME on Wayland tells no app where the pointer is. Our small GNOME Shell extension does, over D-Bus.
    Asked once a frame without waiting: the answer is used when it arrives."""

    NAME, PATH, IFACE = "io.github.lyvielle.CatCursor", "/io/github/lyvielle/CatCursor", "io.github.lyvielle.CatCursor"

    def __init__(self) -> None:
        self.active = False
        self.missing = False
        self.pos: Optional[tuple[float, float]] = None
        self._bus = None
        self._watch = None
        self._next_look = 0.0

    def start(self) -> bool:
        if not (is_gnome() and wayland_session()):
            return False
        try:
            from PySide6.QtDBus import QDBusConnection
        except ImportError:
            return False
        self._bus = QDBusConnection.sessionBus()
        if not self._bus.isConnected():
            return False
        tool = shutil.which("gnome-extensions")
        if tool:  # installed with the app; GNOME only sees new extensions after logging in again
            subprocess.Popen([tool, "enable", GNOME_EXTENSION], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.active = True
        return True

    def poll(self) -> None:
        if not self.active or self._watch is not None:
            return
        if self.missing and time.monotonic() < self._next_look:
            return
        from PySide6.QtDBus import QDBusMessage, QDBusPendingCallWatcher

        msg = QDBusMessage.createMethodCall(self.NAME, self.PATH, self.IFACE, "Pointer")
        self._watch = QDBusPendingCallWatcher(self._bus.asyncCall(msg, 100))
        self._watch.finished.connect(self._answer)

    def _answer(self, w) -> None:
        self._watch = None
        reply = w.reply()
        args = reply.arguments() if reply.type() == reply.MessageType.ReplyMessage else []
        if len(args) >= 2:
            self.pos = (float(args[0]), float(args[1]))
            self.missing = False
        else:  # not enabled (yet): look again in a few seconds
            self.missing = True
            self._next_look = time.monotonic() + 3.0
        w.deleteLater()

    def stop(self) -> None:
        self.active = False


class _X11Backend:
    """Global cursor position, buttons, and optional cursor hiding on X11."""

    def __init__(self) -> None:
        self._x11 = None
        self._xfixes = None
        self._dpy = None
        self._root = 0
        self._hidden = False
        self._prev_mask = 0
        self.active = False

    def start(self) -> bool:
        if is_wayland() or wayland_session() or not os.environ.get("DISPLAY"):
            return False  # under XWayland the X server only sees the pointer over its own windows
        try:
            x11 = ctypes.CDLL("libX11.so.6")
            x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
            x11.XOpenDisplay.restype = ctypes.c_void_p
            x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
            x11.XDefaultRootWindow.restype = ctypes.c_ulong
            x11.XQueryPointer.argtypes = [
                ctypes.c_void_p, ctypes.c_ulong,
                ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_uint),
            ]
            x11.XQueryPointer.restype = ctypes.c_int
            x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
            x11.XFlush.argtypes = [ctypes.c_void_p]

            dpy = x11.XOpenDisplay(None)
            if not dpy:
                return False
            self._x11 = x11
            self._dpy = dpy
            self._root = x11.XDefaultRootWindow(dpy)
            try:
                xf = ctypes.CDLL("libXfixes.so.3")
                xf.XFixesHideCursor.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
                xf.XFixesShowCursor.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
                self._xfixes = xf
            except Exception:
                self._xfixes = None
            self.active = True
            return True
        except Exception:
            return False

    def poll(self) -> Optional[tuple[float, float, bool, bool, bool, int, int, int]]:
        if not self.active or not self._dpy:
            return None
        root_ret = ctypes.c_ulong()
        child_ret = ctypes.c_ulong()
        rx = ctypes.c_int()
        ry = ctypes.c_int()
        wx = ctypes.c_int()
        wy = ctypes.c_int()
        mask = ctypes.c_uint()
        ok = self._x11.XQueryPointer(
            self._dpy, self._root,
            ctypes.byref(root_ret), ctypes.byref(child_ret),
            ctypes.byref(rx), ctypes.byref(ry),
            ctypes.byref(wx), ctypes.byref(wy),
            ctypes.byref(mask),
        )
        if not ok:
            return None
        m = mask.value
        left = bool(m & (1 << 8))
        other = bool(m & (1 << 9))
        right = bool(m & (1 << 10))
        prev_l = bool(self._prev_mask & (1 << 8))
        prev_o = bool(self._prev_mask & (1 << 9))
        prev_r = bool(self._prev_mask & (1 << 10))
        self._prev_mask = m
        return (
            float(rx.value), float(ry.value),
            left, right, other,
            1 if (left and not prev_l) else 0,
            1 if (right and not prev_r) else 0,
            1 if (other and not prev_o) else 0,
        )

    def set_cursor_hidden(self, hide: bool) -> None:
        if not self.active or not self._xfixes or not self._dpy:
            return
        if hide and not self._hidden:
            self._xfixes.XFixesHideCursor(self._dpy, self._root)
            self._x11.XFlush(self._dpy)
            self._hidden = True
        elif not hide and self._hidden:
            self._xfixes.XFixesShowCursor(self._dpy, self._root)
            self._x11.XFlush(self._dpy)
            self._hidden = False

    def stop(self) -> None:
        self.set_cursor_hidden(False)
        if self._dpy and self._x11:
            try:
                self._x11.XCloseDisplay(self._dpy)
            except Exception:
                pass
        self._dpy = None
        self.active = False


class VolumeMonitor:
    """Polls PipeWire (wpctl) or PulseAudio (pactl) default audio sink volume in a background thread."""

    def __init__(self) -> None:
        self._wpctl = shutil.which("wpctl")
        self._pactl = shutil.which("pactl")
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last: Optional[float] = None
        self._event: Optional[float] = None

    def start(self) -> None:
        if not self._wpctl and not self._pactl:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="catcursor-vol")
        self._thread.start()

    def _read_volume(self) -> Optional[float]:
        try:
            if self._wpctl:
                out = subprocess.check_output(
                    [self._wpctl, "get-volume", "@DEFAULT_AUDIO_SINK@"],
                    stderr=subprocess.DEVNULL,
                    timeout=0.5,
                    text=True,
                )
                if "MUTED" in out.upper():
                    return 0.0
                m = re.search(r"([0-9]+(?:\.[0-9]+)?)", out)
                if m:
                    return max(0.0, min(1.0, float(m.group(1))))
            elif self._pactl:
                out = subprocess.check_output(
                    [self._pactl, "get-sink-volume", "@DEFAULT_SINK@"],
                    stderr=subprocess.DEVNULL,
                    timeout=0.5,
                    text=True,
                )
                m = re.search(r"(\d+)%", out)
                if m:
                    return max(0.0, min(1.0, int(m.group(1)) / 100.0))
        except Exception:
            pass
        return None

    def _loop(self) -> None:
        self._last = self._read_volume()
        while not self._stop.wait(0.28):
            v = self._read_volume()
            if v is not None:
                with self._lock:
                    if self._last is not None and abs(v - self._last) > 0.004:
                        self._event = v
                    self._last = v

    def pop_event(self) -> Optional[float]:
        with self._lock:
            e = self._event
            self._event = None
            return e

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=0.5)
            self._thread = None


class _IdleTypingMonitor:
    """Detects typing activity via native Wayland ext_idle_notifier_v1 (zero keyboard access).
    When KWin reports input resume (or continuous non-idle) while the mouse is stationary, user is typing."""

    def __init__(self) -> None:
        self._lib = None
        self._started = False
        self._last_resumes: int = 0

    def start(self) -> None:
        if self._started or not wayland_session():  # own Wayland connection: works beside an XWayland overlay too
            return
        try:
            from .renderer import Renderer
            lib = Renderer.shared()._lib
            lib.wl_idle_start.argtypes = [ctypes.c_int]
            lib.wl_idle_start.restype = ctypes.c_int
            lib.wl_idle_is_active.argtypes = []
            lib.wl_idle_is_active.restype = ctypes.c_int
            lib.wl_idle_version.argtypes = []
            lib.wl_idle_version.restype = ctypes.c_int
            lib.wl_idle_poll.argtypes = [ctypes.POINTER(ctypes.c_int)]
            lib.wl_idle_poll.restype = ctypes.c_uint64
            lib.wl_idle_stop.argtypes = []
            lib.wl_idle_stop.restype = None
            self._lib = lib
            if lib.wl_idle_start(150):
                self._started = True
                is_idle = ctypes.c_int(0)
                self._last_resumes = int(lib.wl_idle_poll(ctypes.byref(is_idle)))
        except Exception:
            self._lib = None

    @property
    def active(self) -> bool:
        if not self._started or self._lib is None:
            return False
        try:
            return bool(self._lib.wl_idle_is_active())
        except Exception:
            return False

    def poll_typing_pulse(self, mouse_idle_sec: float) -> bool:
        if not self._started or self._lib is None or not self.active:
            return False
        is_idle = ctypes.c_int(0)
        resumes = int(self._lib.wl_idle_poll(ctypes.byref(is_idle)))
        changed = resumes != self._last_resumes
        self._last_resumes = resumes
        # Case 1: Wayland seat resumed from >=150ms idle while mouse has been stationary => keystroke!
        if changed and mouse_idle_sec > 0.18:
            return True
        # Case 2 (v2 input-only idle, immune to media inhibitors): mouse still >0.38s yet seat still active => typing!
        if is_idle.value == 0 and mouse_idle_sec > 0.38 and int(self._lib.wl_idle_version()) >= 2:
            return True
        return False

    def stop(self) -> None:
        if self._started and self._lib is not None:
            try:
                self._lib.wl_idle_stop()
            except Exception:
                pass
        self._started = False


class _WlCursorCapture:
    """Exact cursor position via Wayland ext_image_copy_capture_cursor_session_v1.
    Creates cursor-only sessions (no frame capture, no portal dialog) on compositors
    such as niri, Sway/wlroots, and COSMIC."""

    def __init__(self) -> None:
        self._lib = None
        self._started = False
        self._last_seq: int = 0

    def start(self) -> bool:
        if self._started or not wayland_session():
            return False
        if is_gnome() or os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
            return False
        try:
            from .renderer import Renderer
            lib = Renderer.shared()._lib
            lib.wl_cursor_start.argtypes = []
            lib.wl_cursor_start.restype = ctypes.c_int
            lib.wl_cursor_is_active.argtypes = []
            lib.wl_cursor_is_active.restype = ctypes.c_int
            lib.wl_cursor_has_pos.argtypes = []
            lib.wl_cursor_has_pos.restype = ctypes.c_int
            lib.wl_cursor_poll.argtypes = [
                ctypes.c_char_p, ctypes.c_int,
                ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32),
                ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32),
                ctypes.POINTER(ctypes.c_int32),
                ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32),
                ctypes.POINTER(ctypes.c_int32),
            ]
            lib.wl_cursor_poll.restype = ctypes.c_uint64
            lib.wl_cursor_stop.argtypes = []
            lib.wl_cursor_stop.restype = None
            self._lib = lib
            self._started = bool(lib.wl_cursor_start())
            if os.environ.get("CATCURSOR_DEBUG") == "1":
                print(f"[wlcursor] start() -> {self._started}", flush=True)
            return self._started
        except Exception as exc:
            if os.environ.get("CATCURSOR_DEBUG") == "1":
                print(f"[wlcursor] start() error: {exc}", flush=True)
            self._lib = None
            self._started = False
            return False

    @property
    def active(self) -> bool:
        if not self._started or self._lib is None:
            return False
        try:
            return bool(self._lib.wl_cursor_is_active())
        except Exception:
            return False

    @property
    def has_pos(self) -> bool:
        if not self._started or self._lib is None:
            return False
        try:
            return bool(self._lib.wl_cursor_has_pos())
        except Exception:
            return False

    @staticmethod
    def _to_global_logical(
        out_name: str,
        raw_x: int,
        raw_y: int,
        buf_w: int,
        buf_h: int,
        transform: int,
        out_x: int,
        out_y: int,
        scale: int,
        screens: list[QScreen],
    ) -> tuple[float, float]:
        tw, th = (buf_h, buf_w) if transform in (1, 3, 5, 7) else (buf_w, buf_h)
        target: Optional[QScreen] = None
        if out_name:
            for sc in screens:
                if sc.name() == out_name:
                    target = sc
                    break
        if target is None and len(screens) == 1:
            target = screens[0]

        if target is not None:
            sg = target.geometry()
            if tw > 0 and th > 0:
                return (
                    float(sg.x()) + raw_x * (float(sg.width()) / float(tw)),
                    float(sg.y()) + raw_y * (float(sg.height()) / float(th)),
                )
            dpr = max(1.0, float(target.devicePixelRatio()))
            return (float(sg.x()) + raw_x / dpr, float(sg.y()) + raw_y / dpr)

        s = float(max(1, scale))
        return (float(out_x) + raw_x / s, float(out_y) + raw_y / s)

    def poll(self) -> Optional[tuple[float, float, bool]]:
        """Returns (global_x, global_y, moved_since_last_poll) or None if no position yet."""
        if not self._started or self._lib is None:
            return None
        name_buf = ctypes.create_string_buffer(64)
        rx = ctypes.c_int32(0)
        ry = ctypes.c_int32(0)
        bw = ctypes.c_int32(0)
        bh = ctypes.c_int32(0)
        tr = ctypes.c_int32(0)
        ox = ctypes.c_int32(0)
        oy = ctypes.c_int32(0)
        sc = ctypes.c_int32(1)
        seq = int(self._lib.wl_cursor_poll(
            name_buf, 64,
            ctypes.byref(rx), ctypes.byref(ry),
            ctypes.byref(bw), ctypes.byref(bh),
            ctypes.byref(tr),
            ctypes.byref(ox), ctypes.byref(oy),
            ctypes.byref(sc),
        ))
        if seq == 0:
            return None
        changed = seq != self._last_seq
        self._last_seq = seq
        out_name = name_buf.value.decode("utf-8", "replace")
        gx, gy = self._to_global_logical(
            out_name,
            int(rx.value), int(ry.value),
            int(bw.value), int(bh.value),
            int(tr.value),
            int(ox.value), int(oy.value),
            int(sc.value),
            QGuiApplication.screens(),
        )
        return (gx, gy, changed)

    def stop(self) -> None:
        if self._started and self._lib is not None:
            try:
                self._lib.wl_cursor_stop()
            except Exception:
                pass
        self._started = False
        self._last_seq = 0


def _hyprland_socket() -> Optional[str]:
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if not sig:
        return None
    for base in (os.environ.get("XDG_RUNTIME_DIR", "") + "/hypr", "/tmp/hypr"):  # the second one before Hyprland 0.40
        p = f"{base}/{sig}/.socket.sock"
        if os.path.exists(p):
            return p
    return None


def _hyprland_ask(path: str, request: bytes) -> str:
    """One request on Hyprland's own IPC socket: what hyprctl does, without starting a process every frame."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(0.05)
            s.connect(path)
            s.sendall(request)
            return s.recv(256).decode("ascii", "replace")
    except OSError:
        return ""


class PointerTracker:
    """Unified Linux pointer/click/drag/scroll/app-launch/volume tracker."""

    def __init__(self, on_toggle=None) -> None:
        self._x11 = _X11Backend()
        self._kwin = _KWinWaylandBridge(self._on_kwin_pos, self._on_window_added, self._on_menu_open, on_toggle=on_toggle)
        self._gnome = _GnomeShellPointer()
        self._evdev = _EvdevMouseListener()
        self._launches = _AppLaunchMonitor(self._on_app_launch)
        self._vol = VolumeMonitor()
        self._typing = _IdleTypingMonitor()
        self._wl_cursor_pos = _WlCursorCapture()
        self._wl_cursor = WaylandCursorHider()
        self._hyprctl = shutil.which("hyprctl") if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") else None
        self._hypr_sock = _hyprland_socket()
        self._pos_x: float = 400.0
        self._pos_y: float = 400.0
        self._last_qt_pos: Optional[tuple[float, float]] = None
        self._has_kwin_pos: bool = False
        self._screen_h: float = 1080.0
        self._busy_until: float = 0.0
        self._menu_open: bool = False
        self._last_pointer_activity: float = 0.0
        self._last_click: dict[str, float] = {}
        self._debug_pointer: bool = os.environ.get("CATCURSOR_DEBUG") == "1"
        self._last_debug_t: float = 0.0

    def poll_typing_pulse(self, mouse_idle_sec: float) -> bool:
        now = time.monotonic()
        last_ptr = max(self._last_pointer_activity, self._evdev.last_activity)
        # Always consume wl_idle_poll so pointer-triggered resumes cannot fire later as fake typing.
        pulse = self._typing.poll_typing_pulse(mouse_idle_sec)
        if not pulse:
            return False
        # Wayland ext_idle_notifier_v1 fires on clicks, releases, touchpad taps, and edge-clamped moves.
        if (now - last_ptr) < 0.75 or mouse_idle_sec < 0.45:
            return False
        return True

    @property
    def backend_name(self) -> str:
        parts: list[str] = []
        if self._x11.active:
            parts.append("X11")
        elif self._kwin.active:
            parts.append("KDE Plasma Wayland (KWin)")
        elif self._hyprctl:
            parts.append("Hyprland Wayland")
        elif self._gnome.active:
            parts.append("GNOME Wayland (extension off: log out and in once)" if self._gnome.missing else "GNOME Wayland (extension)")
        elif is_niri():
            parts.append("niri Wayland (ext-capture cursor)" if self._wl_cursor_pos.active else "niri Wayland")
        elif self._wl_cursor_pos.active:
            parts.append("Wayland (ext-capture cursor)")
        else:
            parts.append("Wayland (Qt)" if is_wayland() else "Qt")

        if self._evdev.active:
            parts.append(f"evdev mouse ({self._evdev.device_count})")
        if self._launches.active:
            parts.append("systemd app-launch")
        if self._typing.active:
            parts.append("Wayland idle")
        return " + ".join(parts)

    @property
    def can_hide_cursor(self) -> bool:
        return self._x11.active or self._wl_cursor.available

    @property
    def uses_software_dot(self) -> bool:
        return self._x11.active

    def _on_kwin_pos(self, x: float, y: float) -> None:
        self._pos_x = x
        self._pos_y = y
        self._has_kwin_pos = True

    def _on_app_launch(self) -> None:
        self._busy_until = max(self._busy_until, time.monotonic() + 8.0)

    def _on_window_added(self) -> None:
        now = time.monotonic()
        if now < self._busy_until:
            self._busy_until = min(self._busy_until, now + 0.9)
        else:
            self._busy_until = now + 1.4

    def _on_menu_open(self, open_: bool) -> None:
        self._menu_open = open_

    def start(self, screen_h: float) -> None:
        self._screen_h = max(1.0, screen_h)
        qp = QCursor.pos()
        cur_qt = (float(qp.x()), float(qp.y()))
        self._last_qt_pos = cur_qt
        if cur_qt != (0.0, 0.0) or not is_wayland():
            self._pos_x, self._pos_y = cur_qt

        if not self._x11.start() and not self._gnome.start():
            if not self._kwin.start() and not self._hypr_sock and not self._hyprctl:
                self._wl_cursor_pos.start()
        # Start pointer-only evdev on both Wayland and X11 for clicks, drags, and hi-res scroll wheel
        self._evdev.start()
        self._launches.start()
        self._typing.start()
        self._vol.start()

    def set_cursor_mode(self, hide: bool, dot: bool, picture: str = "", tip: bool = False) -> None:
        if self._x11.active:
            # X11: the overlay draws the dot or the pointer picture itself (OverlaySurface.pointer)
            self._x11.set_cursor_hidden(hide)
        else:
            self._wl_cursor.set_mode(hide, dot, picture, tip)

    def sample(self, screen_x: float, screen_y: float, screen_w: float, screen_h: float) -> MouseSample:
        self._screen_h = max(1.0, screen_h)
        m = MouseSample()
        px, py = self._pos_x, self._pos_y

        wl_exact = False
        if self._x11.active:
            res = self._x11.poll()
            if res is not None:
                px, py, m.left, m.right, m.other, m.left_clicks, m.right_clicks, m.other_clicks = res
                self._pos_x, self._pos_y = px, py
        else:
            if self._gnome.active:
                self._gnome.poll()
                if self._gnome.pos is not None:
                    px, py = self._gnome.pos
                    self._pos_x, self._pos_y = px, py
            elif (self._hypr_sock or self._hyprctl) and not self._has_kwin_pos:
                try:
                    out = _hyprland_ask(self._hypr_sock, b"cursorpos") if self._hypr_sock else ""
                    if not out:  # no socket (very old Hyprland): ask hyprctl, about 150 times slower
                        out = subprocess.check_output([self._hyprctl, "cursorpos"], timeout=0.05, text=True)
                    parts = out.strip().split(",")
                    if len(parts) == 2:
                        px, py = float(parts[0].strip()), float(parts[1].strip())
                        self._pos_x, self._pos_y = px, py
                except Exception:
                    pass
            elif self._wl_cursor_pos.active and not self._has_kwin_pos:
                res = self._wl_cursor_pos.poll()
                if res is not None:
                    gx, gy, changed = res
                    px, py = gx, gy
                    self._pos_x, self._pos_y = px, py
                    wl_exact = True
                    if changed:
                        self._last_pointer_activity = time.monotonic()
            elif not self._has_kwin_pos:
                qp = QCursor.pos()
                cur_qt = (float(qp.x()), float(qp.y()))
                if cur_qt != (0.0, 0.0) and cur_qt != self._last_qt_pos:
                    px, py = cur_qt
                    self._pos_x, self._pos_y = px, py
                    self._last_qt_pos = cur_qt
                    self._last_pointer_activity = time.monotonic()

        if self._evdev.active:
            l, r, o, lc, rc, oc, sc, rdx, rdy = self._evdev.drain()
            m.left = m.left or l
            m.right = m.right or r
            m.other = m.other or o
            m.left_clicks = max(m.left_clicks, lc)
            m.right_clicks = max(m.right_clicks, rc)
            m.other_clicks = max(m.other_clicks, oc)
            m.scroll += sc
            if self._x11.active:  # X11 and evdev report the same click, sometimes one frame apart
                now = time.monotonic()
                for button in ("left_clicks", "right_clicks", "other_clicks"):
                    if getattr(m, button):
                        if now - self._last_click.get(button, 0.0) < 0.05:
                            setattr(m, button, 0)
                        else:
                            self._last_click[button] = now
            if l or r or o or lc or rc or oc or sc != 0.0 or rdx != 0.0 or rdy != 0.0:
                self._last_pointer_activity = time.monotonic()
            exact = self._x11.active or self._has_kwin_pos or self._hyprctl or wl_exact or (self._gnome.active and not self._gnome.missing)
            if not exact and (rdx != 0.0 or rdy != 0.0):  # no compositor will tell: follow the mouse's own movement
                px = max(screen_x, min(screen_x + screen_w, self._pos_x + rdx))
                py = max(screen_y, min(screen_y + screen_h, self._pos_y + rdy))
                self._pos_x, self._pos_y = px, py
            if self._debug_pointer and (rdx != 0.0 or rdy != 0.0 or lc or rc or oc or sc != 0.0 or wl_exact):
                now = time.monotonic()
                if now - self._last_debug_t > 0.15:
                    self._last_debug_t = now
                    print(
                        f"[cat-cursor] exact={exact} wl={wl_exact} pos=({px:.1f},{py:.1f}) rel=({rdx:.2f},{rdy:.2f}) "
                        f"clicks=({lc},{rc},{oc}) held=({l},{r},{o}) scroll={sc:.2f}",
                        flush=True,
                    )

        local_x = px - screen_x
        local_y_up = screen_h - (py - screen_y)
        m.p = V2(local_x, local_y_up)
        m.volume = self._vol.pop_event()
        m.busy = time.monotonic() < self._busy_until
        m.small = self._menu_open
        return m

    def stop(self) -> None:
        self._wl_cursor.restore()
        self._vol.stop()
        self._typing.stop()
        self._wl_cursor_pos.stop()
        self._launches.stop()
        self._evdev.stop()
        self._kwin.stop()
        self._gnome.stop()
        self._x11.stop()
