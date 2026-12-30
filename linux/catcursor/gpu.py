"""Desktop GL renderer. Only imported on the Qt GUI thread."""
from __future__ import annotations

import math
from array import array
from contextlib import contextmanager
from ctypes import c_float
from pathlib import Path

from PySide6.QtGui import QImage, QOffscreenSurface, QOpenGLContext, QSurfaceFormat
from PySide6.QtOpenGL import (
    QOpenGLBuffer, QOpenGLFramebufferObject, QOpenGLFunctions_3_3_Core,
    QOpenGLShader, QOpenGLShaderProgram, QOpenGLVertexArrayObject,
)
from shiboken6 import VoidPtr

from .rig import RigFrame

GL_RENDERER, GL_VERSION = 0x1F01, 0x1F02
GL_UNIFORM_BUFFER = 0x8A11
GL_BLEND, GL_ONE, GL_ONE_MINUS_SRC_ALPHA = 0x0BE2, 1, 0x0303
GL_COLOR_BUFFER_BIT = 0x4000
GL_TRIANGLE_STRIP = 5
GL_BGRA, GL_UNSIGNED_INT_8_8_8_8_REV = 0x80E1, 0x8367
MAX_PRIMS = 128
SPARK_BATCH = 256


def _spots() -> list[float]:
    # The spot hash amplifies tiny differences between GLSL sin and C sinf.
    # Cache the rig's finite grid once, rounding at the same steps as hash2().
    def f(x):
        return c_float(x).value

    values = []
    for y in range(16):
        for x in range(48):
            phase = f(f(x * f(41.3)) + f(y * f(289.1)))
            values.append(f(f(math.sin(phase)) * 43758.5) % 1)
    return values


def _program(name: str) -> QOpenGLShaderProgram:
    folder = Path(__file__).with_name("shaders")
    program = QOpenGLShaderProgram()
    kind = QOpenGLShader.ShaderTypeBit
    for stage, ext in ((kind.Vertex, "vert"), (kind.Fragment, "frag")):
        source = (folder / f"{name}.{ext}").read_text(encoding="utf-8")
        if not program.addShaderFromSourceCode(stage, source):
            raise RuntimeError(f"{name}.{ext} compilation failed: {program.log()}")
    if not program.link():
        raise RuntimeError(f"{name} link failed: {program.log()}")
    return program


class GpuRenderer:
    def __init__(self) -> None:
        fmt = QSurfaceFormat()
        fmt.setRenderableType(QSurfaceFormat.RenderableType.OpenGL)
        fmt.setVersion(3, 3)
        fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
        self.context = QOpenGLContext()
        self.context.setFormat(fmt)
        if not self.context.create() or self.context.isOpenGLES() or self.context.format().version() < (3, 3):
            raise RuntimeError("desktop OpenGL 3.3 unavailable")
        self.surface = QOffscreenSurface()
        self.surface.setFormat(self.context.format())
        self.surface.create()
        self.targets = {}
        with self._current():
            self.gl = gl = QOpenGLFunctions_3_3_Core()
            if not gl.initializeOpenGLFunctions():
                raise RuntimeError("OpenGL functions unavailable")
            device = gl.glGetString(GL_RENDERER)
            if not device or any(s in device.lower() for s in (
                "llvmpipe", "softpipe", "swrast", "software", "swiftshader", "lavapipe",
            )):
                raise RuntimeError(f"no hardware acceleration ({device})")
            self.description = f"{device}, OpenGL {gl.glGetString(GL_VERSION)}"
            self.character = _program("character")
            self.sparks = _program("sparks")
            if not self.character.bind():
                raise RuntimeError("cannot bind character shader")
            spots = _spots()
            gl.glUniform4fv(self.character.uniformLocation("spots[0]"), len(spots) // 4, spots)
            self.vao = QOpenGLVertexArrayObject()
            self.data = QOpenGLBuffer()
            if not self.vao.create() or not self.data.create() or not self.data.bind():
                raise RuntimeError("OpenGL buffer creation failed")
            self.vao.bind()
            # All std140 blocks use binding 0. Both rig and particle data
            # fit in GL 3.3's minimum 16 KiB block size.
            self.data.setUsagePattern(QOpenGLBuffer.UsagePattern.StreamDraw)
            self.data.allocate(max(64 + MAX_PRIMS * 20, SPARK_BATCH * 12) * 4)
            gl.glBindBufferBase(GL_UNIFORM_BUFFER, 0, self.data.bufferId())
            gl.glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)
            self._check()

    @contextmanager
    def _current(self):
        previous = QOpenGLContext.currentContext()
        surface = previous.surface() if previous else None
        if not self.context.isValid() or not self.surface.isValid() or not self.context.makeCurrent(self.surface):
            raise RuntimeError("OpenGL context unavailable")
        try:
            yield
        finally:
            self.context.doneCurrent()
            if previous and surface:
                previous.makeCurrent(surface)

    def _check(self):
        error = self.gl.glGetError()
        if error:
            raise RuntimeError(f"OpenGL error 0x{error:x}")

    def _begin(self, program, width, height):
        target = self.targets.get(program)
        if target is None or target.width() < width or target.height() < height:
            # Particle bounds can change on every tick. Grow in tiles.
            w = max(target.width() if target else 0, (width + 63) & ~63)
            h = max(target.height() if target else 0, (height + 63) & ~63)
            target = QOpenGLFramebufferObject(w, h)
            self.targets[program] = target
        if not target.isValid() or not target.bind() or not program.bind():
            raise RuntimeError("cannot bind OpenGL render target")
        self.gl.glViewport(0, 0, width, height)
        self.gl.glClear(GL_COLOR_BUFFER_BIT)

    def _image(self, width, height):
        # Row zero is already at the top. Read just the viewport directly
        # into Qt-owned storage, even if the cached FBO is much larger.
        image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
        if image.isNull():
            raise RuntimeError("empty OpenGL readback buffer")
        self.gl.glReadPixels(0, 0, width, height, GL_BGRA, GL_UNSIGNED_INT_8_8_8_8_REV,
                             VoidPtr(image.bits()))
        self._check()
        return image

    def render_character(self, frame: RigFrame, width: int, height: int,
                         scale: float, off_x: float, off_y: float) -> QImage:
        with self._current():
            self._begin(self.character, width, height)
            self.gl.glDisable(GL_BLEND)
            count = min(frame.prim_count, MAX_PRIMS)
            values = array("f", (scale, height, count))
            values.extend(frame.uniforms[3:])
            values.extend(frame.prims[:count * 20])
            self.data.write(0, values.tobytes(), len(values) * 4)
            self.gl.glUniform2f(self.character.uniformLocation("offset"), off_x, off_y)
            self.gl.glUniform2f(self.character.uniformLocation("pixels"), width, height)
            self.gl.glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)
            return self._image(width, height)

    def render_sparks(self, sparks: list[float], view_x: float, view_y: float,
                      view_w: float, view_h: float, width: int, height: int) -> QImage:
        with self._current():
            self._begin(self.sparks, width, height)
            self.gl.glEnable(GL_BLEND)
            self.gl.glUniform4f(self.sparks.uniformLocation("view"), view_x, view_y, view_w, view_h)
            self.gl.glUniform2f(self.sparks.uniformLocation("pixels"), width, height)
            for i in range(0, len(sparks), SPARK_BATCH * 12):
                batch = array("f", sparks[i:i + SPARK_BATCH * 12])
                self.data.write(0, batch.tobytes(), len(batch) * 4)
                self.gl.glDrawArraysInstanced(GL_TRIANGLE_STRIP, 0, 4, len(batch) // 12)
            return self._image(width, height)
