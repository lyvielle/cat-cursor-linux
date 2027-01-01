"""Shared character and spark renderer with a native CPU fallback."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QThread
from PySide6.QtGui import QGuiApplication, QImage

from .rig import RigFrame


def _find_or_build_lib() -> ctypes.CDLL:
    # libgomp reads this when the library loads. By default its helper threads keep spinning after every frame:
    # 125% of a core at 60 FPS, against 47% when they sleep, for the same render time.
    os.environ.setdefault("OMP_WAIT_POLICY", "PASSIVE")
    here = Path(__file__).resolve().parent
    # Installed: PREFIX/share/cat-cursor/catcursor -> PREFIX/lib. Not /usr/lib/cat-cursor in general: a checkout
    # would then draw with the installed copy's old code.
    installed = here.parents[2] / "lib" / "cat-cursor" / "_catshader.so"
    if installed.is_file():
        return ctypes.CDLL(str(installed))

    # A checkout: build _shader.c + _wlidle.c + _wlcursor.c next to them (or in the cache), again whenever they change
    src = here / "_shader.c"
    idle_src = here / "_wlidle.c"
    cursor_src = here / "_wlcursor.c"
    if not src.is_file():
        raise RuntimeError(f"Missing native shader library and source: {src}")
    target = here / "_catshader.so"
    if not os.access(here, os.W_OK):
        cache_dir = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "cat-cursor"
        cache_dir.mkdir(parents=True, exist_ok=True)
        target = cache_dir / "_catshader.so"
    newest = max(
        src.stat().st_mtime,
        idle_src.stat().st_mtime if idle_src.is_file() else 0.0,
        cursor_src.stat().st_mtime if cursor_src.is_file() else 0.0,
    )
    if not target.is_file() or target.stat().st_mtime < newest:
        tmp = target.with_suffix(".so.tmp")
        sources = [str(src)]
        if idle_src.is_file():
            sources.append(str(idle_src))
        if cursor_src.is_file():
            sources.append(str(cursor_src))
        subprocess.run(
            ["gcc", "-O3", "-fopenmp", "-shared", "-fPIC", *sources, "-lm", "-ldl", "-lpthread", "-o", str(tmp)],
            check=True,
        )
        os.replace(tmp, target)
    return ctypes.CDLL(str(target))


class Renderer:
    _instance: Optional[Renderer] = None

    def __init__(self) -> None:
        self._mode = os.environ.get("CATCURSOR_RENDERER", "auto").strip().lower()
        self._gpu = None
        self.in_use = ""  # what draws, once known: the graphics card's name or "" for the processor
        self.decided = False
        self._pending = self._mode != "cpu"
        if not self._pending:
            self._fallback("forced by CATCURSOR_RENDERER")
        elif self._mode not in ("auto", "gpu"):
            self._fallback("invalid CATCURSOR_RENDERER (use auto, cpu or gpu)")
        self._lib = _find_or_build_lib()
        self._render_char = self._lib.render_character
        self._render_char.argtypes = [
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_float,
            ctypes.c_float,
            ctypes.c_float,
            ctypes.c_void_p,
        ]
        self._render_char.restype = None

        self._render_sparks = self._lib.render_sparks
        self._render_sparks.argtypes = [
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_int,
            ctypes.c_float,
            ctypes.c_float,
            ctypes.c_float,
            ctypes.c_float,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_void_p,
        ]
        self._render_sparks.restype = None

    def _fallback(self, reason) -> None:
        self._pending = False
        self._gpu = None
        self.in_use, self.decided = "", True
        print(f"Cat Cursor renderer: CPU ({reason})", file=sys.stderr)

    def _backend(self):
        if not self._pending and self._gpu is None:
            return None
        # The idle monitor can load the native library before the first frame.
        # Workers and callers without a GUI must never touch a GUI thread context.
        app = QGuiApplication.instance()
        if not isinstance(app, QGuiApplication) or QThread.currentThread() != app.thread():
            return None
        if self._pending:
            self._pending = False
            if app.platformName() in ("offscreen", "minimal"):
                self._fallback(f"Qt {app.platformName()}")
                return None
            try:
                from .gpu import GpuRenderer

                self._gpu = GpuRenderer()
                # Keep the card's name: "AMD Radeon RX 9070 XT (radeonsi, ...), OpenGL ...", "NVIDIA GeForce RTX 4070/PCIe/SSE2, ..."
                self.in_use, self.decided = self._gpu.description.partition(" (")[0].partition(", OpenGL")[0].partition("/PCIe")[0], True
                print(f"Cat Cursor renderer: GPU ({self._mode}, {app.platformName()}, "
                      f"{self._gpu.description})", file=sys.stderr)
            except Exception as exc:
                self._fallback(exc)
        return self._gpu

    @classmethod
    def shared(cls) -> Renderer:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def render_character(
        self,
        frame: RigFrame,
        width: int,
        height: int,
        scale: float,
        off_x: float = 0.0,
        off_y: float = 0.0,
    ) -> QImage:
        width = max(1, int(width))
        height = max(1, int(height))
        if frame.prim_count > 0 and (gpu := self._backend()) is not None:
            try:
                return gpu.render_character(frame, width, height, scale, off_x, off_y)
            except Exception as exc:
                self._fallback(exc)
        buf = bytearray(width * height * 4)
        if frame.prim_count > 0:
            u_arr = (ctypes.c_float * 64)(*frame.uniforms)
            p_arr = (ctypes.c_float * len(frame.prims))(*frame.prims)
            out_ptr = (ctypes.c_uint8 * len(buf)).from_buffer(buf)
            self._render_char(
                u_arr, p_arr, frame.prim_count,
                width, height,
                float(scale), float(off_x), float(off_y),
                ctypes.byref(out_ptr),
            )
        img = QImage(buf, width, height, width * 4, QImage.Format.Format_ARGB32_Premultiplied)
        return img.copy()

    def render_sparks(
        self,
        sparks: list[float],
        view_x: float,
        view_y: float,
        view_w: float,
        view_h: float,
        width: int,
        height: int,
    ) -> QImage:
        width = max(1, int(width))
        height = max(1, int(height))
        count = len(sparks) // 12
        if count and view_w > 0 and view_h > 0 and (gpu := self._backend()) is not None:
            try:
                return gpu.render_sparks(sparks, view_x, view_y, view_w, view_h, width, height)
            except Exception as exc:
                self._fallback(exc)
        buf = bytearray(width * height * 4)
        if count > 0:
            s_arr = (ctypes.c_float * len(sparks))(*sparks)
            out_ptr = (ctypes.c_uint8 * len(buf)).from_buffer(buf)
            self._render_sparks(
                s_arr, count,
                float(view_x), float(view_y), float(view_w), float(view_h),
                width, height,
                ctypes.byref(out_ptr),
            )
        img = QImage(buf, width, height, width * 4, QImage.Format.Format_ARGB32_Premultiplied)
        return img.copy()
