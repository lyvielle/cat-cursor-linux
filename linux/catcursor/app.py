"""Main application entrypoint, CLI commands, single-instance guard, and system tray."""

from __future__ import annotations

import atexit
import os
import signal
import sys
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QIcon, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import __version__
from .lang import L
from .model import Model
from .overlay import OverlayWindow
from .pose import Act
from .still import Still, Thumbs
from .studio import StudioWindow
from .style import BUILTINS

SERVER_NAME = f"cat-cursor-ipc-{os.getuid()}"


class CatCursorApp:
    def __init__(self, qt_app: QApplication, background: bool = False, cursor_tab: bool = False) -> None:
        self.qt_app = qt_app
        self.model = Model()
        # Before the first frame picks a renderer; the environment variable still wins
        os.environ.setdefault("CATCURSOR_RENDERER", "auto" if self.model.set.gpu else "cpu")
        self.overlay = OverlayWindow(self.model)
        self.studio: Optional[StudioWindow] = None
        self._cursor_tab = cursor_tab
        self._tray: Optional[QSystemTrayIcon] = None
        self._tray_menu: Optional[QMenu] = None
        self._server: Optional[QLocalServer] = None

        self.model.toggled.connect(self._on_toggle)
        self.model.changed.connect(self._refresh_icons)
        self.model.settings_changed.connect(self._refresh_icons)  # the look colours the icon

        self._setup_ipc()
        self._setup_tray()
        self._refresh_icons()

        if self.model.set.enabled:
            self.overlay.start()
        if not background:
            self.open_studio()

        self.qt_app.aboutToQuit.connect(self._shutdown)

    def _setup_ipc(self) -> None:
        QLocalServer.removeServer(SERVER_NAME)
        srv = QLocalServer(self.qt_app)
        if srv.listen(SERVER_NAME):
            srv.newConnection.connect(self._on_second_instance)
            self._server = srv

    def _on_second_instance(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            conn = self._server.nextPendingConnection()
            if conn:
                conn.waitForReadyRead(100)
                asked = bytes(conn.readAll().data())
                conn.close()
                conn.deleteLater()
                if asked == b"toggle":  # cat-cursor --toggle: a key any desktop can bind
                    self.model.toggle(not self.model.set.enabled)
                else:
                    self.open_studio()

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(self.qt_app)
        tray.setToolTip("Cat Cursor")
        menu = QMenu()
        menu.aboutToShow.connect(self._fill_tray_menu)
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self._tray = tray
        self._tray_menu = menu

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.open_studio()

    def _refresh_icons(self) -> None:
        s = self.model.current
        app_icon = QIcon(QPixmap.fromImage(Still.app_icon(s, 128)))
        self.qt_app.setWindowIcon(app_icon)
        if self._tray is not None:
            head_icon = QIcon(QPixmap.fromImage(Still.head(s, 64)))
            self._tray.setIcon(head_icon)

    def _fill_tray_menu(self) -> None:
        if self._tray_menu is None:
            return
        m = self._tray_menu
        m.clear()

        act_toggle = QAction(L("menu.off" if self.model.set.enabled else "menu.on"), m)
        act_toggle.triggered.connect(lambda: self.model.toggle(not self.model.set.enabled))
        m.addAction(act_toggle)
        m.addSeparator()

        sub = m.addMenu(L("menu.style"))
        cur_id = self.model.current.id
        for s in self.model.all_styles:
            a = QAction(QIcon(Thumbs.pixmap(s)), s.title, sub)
            a.setCheckable(True)
            a.setChecked(s.id == cur_id)
            a.triggered.connect(lambda checked=False, sid=s.id: self.model.select(sid))
            sub.addAction(a)

        yarn_lbl = L("menu.yarnAway" if self.overlay.yarn.present else "menu.yarnThrow")
        act_yarn = QAction(yarn_lbl, m)
        act_yarn.setEnabled(self.model.set.enabled)
        act_yarn.triggered.connect(self.overlay.toggle_yarn)
        m.addAction(act_yarn)

        act_snd = QAction(L("menu.sounds"), m)
        act_snd.setCheckable(True)
        act_snd.setChecked(self.model.set.sounds)

        def _toggle_snd() -> None:
            self.model.update_setting("sounds", not self.model.set.sounds)
            if self.model.set.sounds:
                self.model.sound(Act.MEOW)

        act_snd.triggered.connect(_toggle_snd)
        m.addAction(act_snd)
        m.addSeparator()

        act_cust = QAction(L("menu.customize"), m)
        act_cust.triggered.connect(self.open_studio)
        m.addAction(act_cust)

        act_quit = QAction(L("menu.quit"), m)
        act_quit.triggered.connect(self.qt_app.quit)
        m.addAction(act_quit)

    def _on_toggle(self, enabled: bool) -> None:
        if enabled:
            self.overlay.start()
        else:
            self.overlay.stop()

    def open_studio(self) -> None:
        if self.studio is None:
            self.studio = StudioWindow(
                self.model,
                backend_label=self.overlay.tracker.backend_name,
                can_hide_cursor=self.overlay.tracker.can_hide_cursor,
                initial_tab=1 if self._cursor_tab else 0,
                backend_provider=lambda: self.overlay.tracker.backend_name,
            )
            self.studio.destroyed.connect(self._on_studio_closed)
            self.studio.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.studio.show()
        self.studio.raise_()
        self.studio.activateWindow()

    def _on_studio_closed(self) -> None:
        self.studio = None
        self.model.save()
        # If system tray isn't available and user closed the Studio window, quit cleanly
        if self._tray is None and not self.overlay.running:
            self.qt_app.quit()

    def _shutdown(self) -> None:
        self.model.save()
        self.overlay.stop()
        if self._tray is not None:
            self._tray.hide()
        if self._server is not None:
            self._server.close()


def _notify_running_instance(ask: bytes = b"open") -> bool:
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    if sock.waitForConnected(250):
        sock.write(ask)
        sock.waitForBytesWritten(250)
        sock.disconnectFromServer()
        return True
    return False


def _arg_after(args: list[str], flag: str) -> Optional[str]:
    if flag in args:
        idx = args.index(flag)
        if idx + 1 < len(args):
            return args[idx + 1]
    return None


def main(argv: Optional[list[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    # Lightweight crash-guard watchdog & manual restore (runs without creating a Qt GUI)
    guard_pid = _arg_after(args, "--guard")
    if guard_pid is not None:
        from .cursor_hide import run_cursor_guard
        return run_cursor_guard(int(guard_pid))

    if "--restore-cursor" in args:
        from .cursor_hide import restore_saved_cursor_theme
        return 0 if restore_saved_cursor_theme() else 1

    if "--version" in args or "-V" in args:
        print(f"Cat Cursor {__version__} (Linux)")
        return 0

    if "--help" in args or "-h" in args:
        print(
            "Usage: cat-cursor [options]\n"
            "  --background         Start minimized to the system tray\n"
            "  --cursortab          Open Customize directly on the Cursor tab\n"
            "  --toggle             Turn the cat on or off (starts it if it isn't running)\n"
            "  --restore-cursor     Restore the system cursor theme and exit\n"
            "  --logictest          Run automated logic & renderer self-tests\n"
            "  --studiotest <dir>   Run automated Studio window test\n"
            "  --sheet <out.png>    Render the full animation & character sheet\n"
            "  --heroes <out.png>   Render the superheroes & powers sheet\n"
            "  --icon <px> <out>    Render the app icon PNG at the given pixel size\n"
            "  --version            Print version and exit\n"
        )
        return 0

    # Ensure headless CLI subcommands work cleanly even without a display server
    headless_cmd = any(f in args for f in ("--logictest", "--sheet", "--heroes", "--icon", "--studiotest"))
    if headless_cmd and not os.environ.get("QT_QPA_PLATFORM") and not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"

    from .platform_linux import needs_xwayland

    if not headless_cmd and not os.environ.get("QT_QPA_PLATFORM") and needs_xwayland():
        os.environ["QT_QPA_PLATFORM"] = "xcb"  # see OverlaySurface: an unmanaged X11 window is a true overlay too

    qt_app = QApplication([sys.argv[0]] + args)
    qt_app.setApplicationName("Cat Cursor")
    qt_app.setOrganizationName("brocketdesign")
    qt_app.setQuitOnLastWindowClosed(False)

    # Allow Ctrl+C and SIGTERM to quit cleanly
    signal.signal(signal.SIGINT, lambda *_: qt_app.quit())
    signal.signal(signal.SIGTERM, lambda *_: qt_app.quit())

    if "--icon" in args:
        idx = args.index("--icon")
        if idx + 2 >= len(args):
            print("Usage: cat-cursor --icon <size_px> <out.png>", file=sys.stderr)
            return 2
        px = int(args[idx + 1])
        out_path = args[idx + 2]
        Still.app_icon(BUILTINS[0], px).save(out_path, "PNG")
        return 0

    sheet_path = _arg_after(args, "--sheet")
    if sheet_path:
        Still.sheet(sheet_path)
        return 0

    heroes_path = _arg_after(args, "--heroes")
    if heroes_path:
        Still.heroes(heroes_path)
        return 0

    if "--logictest" in args:
        from .selftest import run_logic_tests
        return 0 if run_logic_tests() else 1

    studio_dir = _arg_after(args, "--studiotest")
    if studio_dir:
        from .selftest import run_studio_test
        return 0 if run_studio_test(studio_dir) else 1

    # Single-instance check: if already running, bring up its Studio window (or turn the cat on/off) and exit
    if _notify_running_instance(b"toggle" if "--toggle" in args else b"open"):
        return 0

    from .cursor_hide import restore_saved_cursor_theme
    atexit.register(restore_saved_cursor_theme)

    _controller = CatCursorApp(
        qt_app,
        background="--background" in args or "--toggle" in args,
        cursor_tab="--cursortab" in args,
    )
    if "--toggle" in args:  # it wasn't running, so there was no cat: turn it on even if it was saved as off
        _controller.model.toggle(True)
    return qt_app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
