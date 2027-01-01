"""Wayland/Linux cursor theme generator (XCursor + KDE Plasma 6 scalable SVG) & crash-safe cursor hider.

Replaces ONLY the default arrow cursor (default / left_ptr / arrow / top_left_arrow / progress)
with either a crisp dot or an invisible cursor while inheriting all other cursors
(text I-beam, hand pointer, resize arrows, etc.) from the user's active theme.
"""

from __future__ import annotations

import base64
import json
import os
import re
import select
import shutil
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QBuffer, QIODevice, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from .still import Store

DOT_THEME = "cat-cursor-dot"
BLANK_THEME = "cat-cursor-blank"
OUR_THEMES = {DOT_THEME, BLANK_THEME}
ARROW_NAMES = (
    "default",
    "left_ptr",
    "arrow",
    "top_left_arrow",
    "left_ptr_watch",
    "progress",
    "half-busy",
)
XCURSOR_IMAGE_TYPE = 0xFFFD0002

DOT_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">\n'
    '  <circle cx="12" cy="12" r="5.4" fill="#000000" fill-opacity="0.24"/>\n'
    '  <circle cx="12" cy="12" r="4.6" fill="#FFFFFF"/>\n'
    '  <circle cx="12" cy="12" r="3.1" fill="#3A3A3A"/>\n'
    '</svg>\n'
)

# 1px virtually-transparent rect ensures KWin's SVG loader treats the cursor as valid instead of falling back
BLANK_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">\n'
    '  <rect x="0" y="0" width="1" height="1" fill="#000000" fill-opacity="0.004"/>\n'
    '</svg>\n'
)


def load_pointer_picture(name: str) -> Optional[QImage]:
    """The user's own pointer picture (a file in the settings folder), or None for the built-in dot."""
    if not name:
        return None
    img = QImage(str(Store.folder() / Path(name).name))
    return None if img.isNull() else img


def _picture_svg(picture: QImage, tip: bool) -> str:
    """Plasma 6 scalable cursor wrapping the picture as an embedded PNG."""
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    picture.scaled(96, 96, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation).save(buf, "PNG")
    b64 = base64.b64encode(bytes(buf.data())).decode("ascii")
    align = "xMinYMin" if tip else "xMidYMid"
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        'width="24" height="24" viewBox="0 0 24 24">\n'
        f'  <image width="24" height="24" preserveAspectRatio="{align} meet" xlink:href="data:image/png;base64,{b64}"/>\n'
        "</svg>\n"
    )


def build_xcursor_bytes(
    dot: bool,
    sizes: tuple[int, ...] = (24, 32, 48, 64),
    picture: Optional[QImage] = None,
    tip: bool = False,
) -> bytes:
    """Generate a valid multi-size XCursor binary (32-bit premultiplied ARGB).
    With a picture, the dot is replaced by it; tip puts the click point at its top-left instead of its center."""
    images: list[tuple[int, int, int, bytes]] = []
    for sz in sizes:
        img = QImage(sz, sz, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        if dot and picture is not None:
            pic = picture.scaled(sz, sz, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            p = QPainter(img)
            p.drawImage(0 if tip else (sz - pic.width()) // 2, 0 if tip else (sz - pic.height()) // 2, pic)
            p.end()
        elif dot:
            scale = sz / 24.0
            p = QPainter(img)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            c = sz * 0.5
            r_outer = 4.6 * scale
            r_inner = 3.1 * scale
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 55))
            p.drawEllipse(QPointF(c, c), r_outer + 0.9 * scale, r_outer + 0.9 * scale)
            p.setBrush(QColor(255, 255, 255, 250))
            p.drawEllipse(QPointF(c, c), r_outer, r_outer)
            p.setBrush(QColor(58, 58, 58, 245))
            p.drawEllipse(QPointF(c, c), r_inner, r_inner)
            p.end()
        raw = bytes(img.constBits())
        hot = 0 if (not dot or (picture is not None and tip)) else sz // 2
        images.append((sz, hot, hot, raw))

    ntoc = len(images)
    header_size = 16
    toc_size = ntoc * 12
    offset = header_size + toc_size

    toc_parts: list[bytes] = []
    chunk_parts: list[bytes] = []
    for sz, xhot, yhot, raw in images:
        toc_parts.append(struct.pack("<III", XCURSOR_IMAGE_TYPE, sz, offset))
        chunk_hdr = struct.pack(
            "<IIIIIIIII",
            36,
            XCURSOR_IMAGE_TYPE,
            sz,
            1,
            sz,
            sz,
            xhot,
            yhot,
            0,
        )
        chunk = chunk_hdr + raw
        chunk_parts.append(chunk)
        offset += len(chunk)

    file_hdr = struct.pack("<4sIII", b"Xcur", header_size, 0x00010000, ntoc)
    return file_hdr + b"".join(toc_parts) + b"".join(chunk_parts)


def _icons_dirs() -> list[Path]:
    """Return both ~/.icons (searched by plasma-apply-cursortheme & libXcursor) and ~/.local/share/icons."""
    override = os.environ.get("CATCURSOR_ICONS_DIR")
    if override:
        return [Path(override)]
    data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    out: list[Path] = []
    for p in (Path.home() / ".icons", data_home / "icons"):
        if p not in out:
            out.append(p)
    return out


def _saved_theme_file(create_dir: bool = False) -> Path:
    if create_dir:
        return Store.folder() / "saved-cursor-theme.txt"
    env = os.environ.get("CATCURSOR_DIR")
    if env:
        base = Path(env)
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "cat-cursor"
    return base / "saved-cursor-theme.txt"


def _detect_desktop_kind() -> str:
    desk = (os.environ.get("XDG_CURRENT_DESKTOP", "") + " " + os.environ.get("DESKTOP_SESSION", "")).lower()
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    if os.environ.get("NIRI_SOCKET") or "niri" in desk:
        return "niri"
    if "kde" in desk or "plasma" in desk:
        return "kde"
    if "gnome" in desk or "ubuntu" in desk or "cinnamon" in desk:
        return "gnome"
    if shutil.which("plasma-apply-cursortheme"):
        return "kde"
    if shutil.which("gsettings"):
        return "gnome"
    return "unknown"


def _read_active_cursor_theme(kind: str) -> str:
    try:
        if kind == "kde":
            kread = shutil.which("kreadconfig6") or shutil.which("kreadconfig5")
            if kread:
                out = subprocess.check_output(
                    [kread, "--file", "kcminputrc", "--group", "Mouse", "--key", "cursorTheme"],
                    stderr=subprocess.DEVNULL, timeout=1.5, text=True,
                ).strip()
                if out:
                    return out
            rc = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "kcminputrc"
            if rc.is_file():
                m = re.search(r"^\s*cursorTheme\s*=\s*(.+)$", rc.read_text(errors="ignore"), re.M)
                if m and m.group(1).strip():
                    return m.group(1).strip()
            return "breeze_cursors"
        if kind == "gnome":
            out = subprocess.check_output(
                ["gsettings", "get", "org.gnome.desktop.interface", "cursor-theme"],
                stderr=subprocess.DEVNULL, timeout=1.5, text=True,
            ).strip().strip("'\"")
            if out:
                return out
            return "Adwaita"
        if kind == "hyprland":
            return os.environ.get("XCURSOR_THEME", "Adwaita")
    except Exception:
        pass
    return "breeze_cursors" if kind == "kde" else "Adwaita"


def _read_cursor_size(kind: str) -> int:
    try:
        if kind == "kde":
            kread = shutil.which("kreadconfig6") or shutil.which("kreadconfig5")
            if kread:
                out = subprocess.check_output(
                    [kread, "--file", "kcminputrc", "--group", "Mouse", "--key", "cursorSize"],
                    stderr=subprocess.DEVNULL, timeout=1.5, text=True,
                ).strip()
                if out.isdigit() and int(out) > 0:
                    return int(out)
        elif kind == "gnome":
            out = subprocess.check_output(
                ["gsettings", "get", "org.gnome.desktop.interface", "cursor-size"],
                stderr=subprocess.DEVNULL, timeout=1.5, text=True,
            ).strip()
            if out.isdigit() and int(out) > 0:
                return int(out)
    except Exception:
        pass
    env_sz = os.environ.get("XCURSOR_SIZE", "")
    return int(env_sz) if env_sz.isdigit() and int(env_sz) > 0 else 24


def _apply_cursor_theme(kind: str, theme: str) -> bool:
    try:
        if kind == "kde":
            ok = False
            tool = shutil.which("plasma-apply-cursortheme")
            if tool:
                res = subprocess.run(
                    [tool, theme],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=4.0,
                )
                ok = res.returncode == 0
            if not ok:
                kwrite = shutil.which("kwriteconfig6") or shutil.which("kwriteconfig5")
                if kwrite:
                    res = subprocess.run(
                        [kwrite, "--file", "kcminputrc", "--group", "Mouse", "--key", "cursorTheme", theme],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2.0,
                    )
                    ok = res.returncode == 0
                dbus_send = shutil.which("dbus-send")
                if dbus_send:
                    subprocess.run(
                        [
                            dbus_send, "--session", "--type=signal",
                            "/KGlobalSettings", "org.kde.KGlobalSettings.notifyChange",
                            "int32:5", "int32:0",
                        ],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2.0,
                    )
            return ok
        elif kind == "gnome":
            tool = shutil.which("gsettings")
            if tool:
                res = subprocess.run(
                    [tool, "set", "org.gnome.desktop.interface", "cursor-theme", theme],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3.0,
                )
                return res.returncode == 0
        elif kind == "hyprland":
            tool = shutil.which("hyprctl")
            if tool:
                sz = _read_cursor_size(kind)
                res = subprocess.run(
                    [tool, "setcursor", theme, str(sz)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3.0,
                )
                return res.returncode == 0
    except Exception:
        pass
    return False


def install_cursor_themes(inherits: str, picture: Optional[QImage] = None, tip: bool = False) -> None:
    """Install/update cat-cursor-dot and cat-cursor-blank under ~/.icons and ~/.local/share/icons
    with BOTH XCursor binaries (cursors/) and KDE Plasma 6 scalable SVGs (cursors_scalable/)."""
    inh_list = [t for t in (inherits, "breeze_cursors", "Adwaita", "default") if t and t not in OUR_THEMES]
    inh = ",".join(dict.fromkeys(inh_list))
    dot_bytes = build_xcursor_bytes(dot=True, picture=picture, tip=tip)
    dot_svg = _picture_svg(picture, tip) if picture is not None else DOT_SVG
    dot_hot = 0 if (picture is not None and tip) else 12
    blank_bytes = build_xcursor_bytes(dot=False)

    for base in _icons_dirs():
        for theme_name, dot, data in ((DOT_THEME, True, dot_bytes), (BLANK_THEME, False, blank_bytes)):
            tdir = base / theme_name
            cdir = tdir / "cursors"
            sdir = tdir / "cursors_scalable"
            sdef = sdir / "default"
            cdir.mkdir(parents=True, exist_ok=True)
            sdef.mkdir(parents=True, exist_ok=True)

            index_txt = (
                "[Icon Theme]\n"
                f"Name={'Cat Cursor Dot' if dot else 'Cat Cursor Blank'}\n"
                "Comment=Temporary arrow replacement for Cat Cursor\n"
                f"Inherits={inh}\n"
            )
            (tdir / "index.theme").write_text(index_txt, encoding="utf-8")

            # 1. Multi-size XCursor binaries (XWayland, GTK, GNOME, Hyprland, X11)
            (cdir / "default").write_bytes(data)
            for alias in ARROW_NAMES[1:]:
                link = cdir / alias
                try:
                    if link.is_symlink() or link.exists():
                        link.unlink()
                    os.symlink("default", link)
                except OSError:
                    link.write_bytes(data)

            # 2. KDE Plasma 6 native SVG scalable cursors (takes precedence over XCursor in KWin 6!)
            (sdef / "default.svg").write_text(dot_svg if dot else BLANK_SVG, encoding="utf-8")
            meta = [
                {
                    "filename": "default.svg",
                    "hotspot_x": dot_hot if dot else 1,
                    "hotspot_y": dot_hot if dot else 1,
                    "nominal_size": 24,
                }
            ]
            (sdef / "metadata.json").write_text(json.dumps(meta, indent=4) + "\n", encoding="utf-8")
            for alias in ARROW_NAMES[1:]:
                link = sdir / alias
                try:
                    if link.is_symlink():
                        link.unlink()
                    elif link.is_dir():
                        shutil.rmtree(link)
                    elif link.exists():
                        link.unlink()
                    os.symlink("default", link)
                except OSError:
                    pass


def restore_saved_cursor_theme() -> bool:
    """Restore the user's saved cursor theme (safe to call from main process or --guard)."""
    sf = _saved_theme_file(create_dir=False)
    kind = _detect_desktop_kind()
    saved: Optional[str] = None
    if sf.is_file():
        try:
            saved = sf.read_text(encoding="utf-8").strip()
        except OSError:
            saved = None
    if not saved or saved in OUR_THEMES:
        cur = _read_active_cursor_theme(kind)
        if cur in OUR_THEMES:
            saved = "breeze_cursors" if kind == "kde" else "Adwaita"
        else:
            saved = None

    ok = True
    if saved:
        ok = _apply_cursor_theme(kind, saved)
    try:
        sf.unlink()
    except OSError:
        pass
    return ok


def run_cursor_guard(parent_pid: int) -> int:
    """Sleeping watchdog process: restores the user's cursor theme if the main app crashes or is killed."""
    try:
        if hasattr(os, "pidfd_open"):
            try:
                fd = os.pidfd_open(parent_pid, 0)
                try:
                    select.select([fd], [], [])
                finally:
                    os.close(fd)
            except OSError:
                pass
        else:
            while True:
                try:
                    os.kill(parent_pid, 0)
                except OSError:
                    break
                time.sleep(0.35)
    except KeyboardInterrupt:
        pass

    time.sleep(0.15)
    if _saved_theme_file(create_dir=False).is_file():
        restore_saved_cursor_theme()
    return 0


class WaylandCursorHider:
    """Non-blocking Wayland cursor theme switcher with serialized background apply and crash guard."""

    def __init__(self) -> None:
        self._kind = _detect_desktop_kind()
        self._mode = "own"
        self._look: tuple[str, bool] = ("", False)  # (pointer picture file, click point at tip)
        self._guard_proc: Optional[subprocess.Popen] = None
        self._themes_ready = False
        self._lock = threading.Lock()
        self._pending_theme: Optional[str] = None
        self._worker: Optional[threading.Thread] = None

    @property
    def available(self) -> bool:
        if self._kind == "kde":
            return bool(shutil.which("plasma-apply-cursortheme"))
        if self._kind == "gnome":
            return bool(shutil.which("gsettings"))
        if self._kind == "hyprland":
            return bool(shutil.which("hyprctl"))
        return False

    def _ensure_saved_and_themes(self) -> str:
        sf = _saved_theme_file(create_dir=False)
        saved = ""
        if sf.is_file():
            try:
                saved = sf.read_text(encoding="utf-8").strip()
            except OSError:
                saved = ""
        if not saved or saved in OUR_THEMES:
            cur = _read_active_cursor_theme(self._kind)
            saved = cur if (cur and cur not in OUR_THEMES) else ("breeze_cursors" if self._kind == "kde" else "Adwaita")
            try:
                _saved_theme_file(create_dir=True).write_text(saved + "\n", encoding="utf-8")
            except OSError:
                pass
        if not self._themes_ready:
            install_cursor_themes(saved, load_pointer_picture(self._look[0]), self._look[1])
            self._themes_ready = True
        return saved

    def _spawn_guard(self) -> None:
        if self._guard_proc is not None and self._guard_proc.poll() is None:
            return
        try:
            exe = shutil.which("cat-cursor")
            if exe:
                cmd = [exe, "--guard", str(os.getpid())]
            else:
                cmd = [sys.executable, "-m", "catcursor.app", "--guard", str(os.getpid())]
            self._guard_proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError:
            pass

    def _schedule_apply(self, theme: str) -> None:
        with self._lock:
            self._pending_theme = theme
            if self._worker is not None and self._worker.is_alive():
                return
            self._worker = threading.Thread(target=self._worker_loop, daemon=True, name="catcursor-theme")
            self._worker.start()

    def _worker_loop(self) -> None:
        while True:
            with self._lock:
                theme = self._pending_theme
                self._pending_theme = None
            if theme is None:
                return
            if theme == "__RESTORE__":
                restore_saved_cursor_theme()
            elif theme == "__RELOAD__":
                # Setting the theme that is already active may keep the old images cached
                _apply_cursor_theme(self._kind, BLANK_THEME)
                _apply_cursor_theme(self._kind, DOT_THEME)
            else:
                _apply_cursor_theme(self._kind, theme)

    def set_mode(self, hide: bool, dot: bool, picture: str = "", tip: bool = False) -> None:
        if not self.available:
            return
        want = "own" if not hide else ("dot" if dot else "blank")
        new_look = (picture, tip) != self._look
        if new_look:
            self._look, self._themes_ready = (picture, tip), False
        if want == self._mode and not (want == "dot" and new_look):
            return
        reload = want == "dot" and self._mode == "dot"
        # Update desired mode immediately so we NEVER retry every frame
        self._mode = want
        if want == "own":
            self._schedule_apply("__RESTORE__")
            return
        self._ensure_saved_and_themes()
        self._spawn_guard()
        self._schedule_apply("__RELOAD__" if reload else (DOT_THEME if want == "dot" else BLANK_THEME))

    def restore(self) -> None:
        with self._lock:
            self._pending_theme = None
        if self._worker is not None and self._worker.is_alive():
            self._worker.join(timeout=1.5)
        if self._mode != "own" or _saved_theme_file(create_dir=False).is_file():
            restore_saved_cursor_theme()
        self._mode = "own"
