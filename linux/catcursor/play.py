"""The playful parts of the settings: drawn sliders, switches, swatches and tiles, in either look (yarn or cat parts)."""

from __future__ import annotations

import math
import time
from typing import Callable, Optional

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QColorDialog, QHBoxLayout, QLabel, QLayout, QSizePolicy, QWidget, QWidgetItem

from .look import Look
from .style import Power, Style


def C(h: str, a: float = 1.0) -> QColor:
    c = QColor("#" + h.lstrip("#"))
    if not c.isValid():
        c = QColor(0, 0, 0)
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


def _pen(c: QColor, w: float) -> QPen:
    return QPen(c, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)


def _poly(*p: float) -> QPainterPath:
    q = QPainterPath(QPointF(p[0], p[1]))
    for i in range(2, len(p), 2):
        q.lineTo(QPointF(p[i], p[i + 1]))
    q.closeSubpath()
    return q


def _curve(ax, ay, bx, by, cx, cy, dx, dy) -> QPainterPath:
    q = QPainterPath(QPointF(ax, ay))
    q.cubicTo(QPointF(bx, by), QPointF(cx, cy), QPointF(dx, dy))
    return q


def _bow(ax, ay, bx, by, cx, cy) -> QPainterPath:
    q = QPainterPath(QPointF(ax, ay))
    q.quadTo(QPointF(bx, by), QPointF(cx, cy))
    return q


def _oval(g: QPainter, fill: Optional[QColor], pen: Optional[QPen], x: float, y: float, rx: float, ry: float) -> None:
    g.setBrush(fill if fill is not None else Qt.BrushStyle.NoBrush)
    g.setPen(pen if pen is not None else Qt.PenStyle.NoPen)
    g.drawEllipse(QPointF(x, y), rx, ry)


def _path(g: QPainter, q: QPainterPath, fill: Optional[QColor], pen: Optional[QPen]) -> None:
    g.setBrush(fill if fill is not None else Qt.BrushStyle.NoBrush)
    g.setPen(pen if pen is not None else Qt.PenStyle.NoPen)
    g.drawPath(q)


# ---- small drawings
def draw_bit(g: QPainter, bit: str, side: float, f: float, s: Style) -> None:
    """The handles of the "cat parts" sliders, and the tabs. Drawn on a square of 52."""
    g.save()
    g.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    g.scale(side / 52.0, side / 52.0)
    fur, two, dark, shade = C(s.fur), C(s.fur2), C(s.pupil), C("000000", 0.2)
    rim = _pen(shade, 1.0)

    def paw(z: float) -> None:
        g.save()
        g.translate(26.0, 27.0)
        g.scale(z, z)
        for x, y, rx, ry in ((0, 7, 13, 10.5), (-15, -4, 4.8, 6.5), (-5.5, -12, 4.8, 6.5), (5.5, -12, 4.8, 6.5), (15, -4, 4.8, 6.5)):
            _oval(g, fur, rim, x, y, rx, ry)
        g.restore()

    if bit == "eyeSize":
        r = 8.0 + 13.0 * f
        _oval(g, C(s.eye), _pen(shade, 1.5), 26, 26, r, r)
        _oval(g, dark, None, 26, 26, r * 0.6, r * 0.6)
        _oval(g, QColor(255, 255, 255), None, 28 + 3 * f, 23 - 3 * f, 2 + 2 * f, 2 + 2 * f)
    elif bit == "pupilSize":
        _oval(g, C(s.eye), _pen(shade, 1.5), 26, 26, 20, 20)
        _oval(g, dark, None, 26, 26, 3 + 13 * f, 16)
        _oval(g, QColor(255, 255, 255), None, 31, 19, 3.5, 3.5)
    elif bit == "body":
        for x in (20 - 6 * f, 32 + 6 * f):
            _oval(g, two, rim, x, 39, 4.5, 4.5)
        g.setBrush(fur)
        g.setPen(rim)
        g.drawRoundedRect(QRectF(16 - 10 * f, 13, 20 + 20 * f, 26), 13, 13)
    elif bit == "head":
        draw_face(g, 26, 29, 0.62 + 0.5 * f, s)
    elif bit == "ears":
        t = 30 - 25 * f
        for x in (14.0, 38.0):
            e = _poly(x - 9, 42, x, t, x + 9, 42)
            _path(g, e, None, _pen(shade, 6))
            _path(g, e, fur, _pen(fur, 4))
            _path(g, _poly(x - 4, 40, x, t + 10, x + 4, 40), C(s.inner), None)
    elif bit == "tail":
        p = _curve(10, 42, 14 + 22 * f, 46, 22 + 22 * f, 40 - 10 * f, 18 + 18 * f, 34 - 26 * f)
        _path(g, p, None, _pen(shade, 9.5))
        _path(g, p, None, _pen(fur, 8))
    elif bit == "fluff":
        p = _curve(13, 40, 32, 43, 39, 30, 32, 15)
        _path(g, p, None, _pen(shade, 6.5 + 17 * f))
        _path(g, p, None, _pen(fur, 5 + 17 * f))
        g.setPen(_pen(two, 3 + 14 * f))
        g.drawLine(QPointF(33, 18), QPointF(32, 14))
    elif bit == "edge":
        r = 13 + 4 * f
        _oval(g, None, _pen(C("000000", 0.22), 2.5 + 8 * f), 26, 26, r, r)
        _oval(g, None, _pen(C(s.outline), 1 + 8 * f), 26, 26, r, r)
        _oval(g, fur, None, 26, 26, 12, 12)
    elif bit == "size":
        paw(0.45 + 0.6 * f)
    elif bit == "opacity":
        g.setOpacity(g.opacity() * (0.15 + 0.85 * f))
        paw(0.95)
    elif bit == "volume":
        _oval(g, dark, None, 14, 26, 4 + 3 * f, 4 + 3 * f)
        for i in range(3):
            x, h = 23 + i * 7, 7 + i * 4
            _path(g, _bow(x, 26 - h, x + 7, 26, x, 26 + h), None, _pen(C(s.pupil, 1.0 if f > i * 0.33 else 0.15), 4))
    elif bit == "coat":
        r = QRectF(8, 11, 36, 30)
        g.setBrush(fur)
        g.setPen(rim)
        g.drawRoundedRect(r, 12, 12)
        clip = QPainterPath()
        clip.addRoundedRect(r, 12, 12)
        g.save()
        g.setClipPath(clip)
        for x in (17.0, 26.0, 35.0):
            _path(g, _bow(x + 3, 9, x - 4, 20, x + 1, 30), None, _pen(two, 4.5))
        g.restore()
    elif bit == "extras":
        k = C(s.accessory_color)
        for p in (_poly(26, 26, 8, 15, 8, 37), _poly(26, 26, 44, 15, 44, 37)):
            _path(g, p, None, _pen(shade, 6))
            _path(g, p, k, _pen(k, 4))
        _oval(g, k, _pen(C("000000", 0.35), 1.5), 26, 26, 6, 6)
    g.restore()


def draw_face(g: QPainter, x: float, y: float, z: float, s: Style) -> None:
    g.save()
    g.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    g.translate(x, y)
    g.scale(z, z)
    e = _poly(-17, -2, -14, -23, -3, -13, 3, -13, 14, -23, 17, -2)
    fur, shade = C(s.fur), C("000000", 0.22)
    _path(g, e, None, _pen(shade, 5))
    _oval(g, None, _pen(shade, 2.4), 0, 0, 18, 15)
    _path(g, e, fur, _pen(fur, 3))
    _oval(g, fur, None, 0, 0, 18, 15)
    for m in (-7.5, 7.5):
        _oval(g, C(s.eye), None, m, 0, 4.5, 4.5)
        _oval(g, C(s.pupil), None, m, 0, 2.8, 2.8)
    g.restore()


def draw_ball(g: QPainter, x: float, y: float, r: float, hex_: str, turn: float) -> None:
    g.save()
    g.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    g.translate(x, y)
    g.rotate(turn)
    g.scale(r / 21.0, r / 21.0)
    _oval(g, C(hex_), _pen(C("000000", 0.18), 1.0), 0, 0, 21, 21)
    clip = QPainterPath()
    clip.addEllipse(QPointF(0, 0), 21, 21)
    g.setClipPath(clip)
    for a in ((-6.0, 20, -14, 2, -2, -20), (5.0, 20, -2, 2, 9, -18)):
        _path(g, _bow(*a), None, _pen(C("000000", 0.22), 2.2))
    for a in ((-18.0, -8, 2, -18, 18, -4), (-20.0, 1, 2, -11, 21, 4), (-17.0, 10, 2, -2, 18, 11)):
        _path(g, _bow(*a), None, _pen(C("FFFFFF", 0.55), 2.2))
    g.restore()


def draw_bubble(g: QPainter, w: float, h: float, fill: QColor) -> None:
    """A speech bubble with a tail."""
    bh, bw = h - 7.0, w - 1.0
    if bh < 4 or bw < 4:
        return
    body = QPainterPath()
    rr = min(13.0, bh / 2.0)
    body.addRoundedRect(QRectF(0.5, 0.5, bw, bh), rr, rr)
    body = body.united(_poly(bw * 0.24, bh - 3, bw * 0.2, bh + 6, bw * 0.42, bh - 3))
    g.save()
    g.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    _path(g, body, fill, QPen(C("000000", 0.16), 1.0))
    g.restore()


def draw_power(g: QPainter, p: Power, cx: float, cy: float, r: float, col: QColor) -> None:
    """Small symbols for the power tiles, tinted like the power."""
    g.save()
    g.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    g.translate(cx, cy)
    g.scale(r / 12.0, r / 12.0)
    halo = _pen(QColor(0, 0, 0, 90), 1.2)
    if p is Power.NONE:
        _oval(g, None, _pen(col, 2.2), 0, 0, 9, 9)
        g.drawLine(QPointF(-6.4, 6.4), QPointF(6.4, -6.4))
    elif p is Power.LIGHTNING:
        _path(g, _poly(2, -12, -7, 1, -1, 1, -3, 12, 7, -2, 1, -2), col, halo)
    elif p is Power.FIRE:
        q = QPainterPath(QPointF(0, 12))
        q.cubicTo(QPointF(-9, 12), QPointF(-10, 2), QPointF(-4, -4))
        q.cubicTo(QPointF(-4, 0), QPointF(-2, 1), QPointF(-1, 0))
        q.cubicTo(QPointF(-3, -6), QPointF(1, -10), QPointF(2, -12))
        q.cubicTo(QPointF(3, -6), QPointF(10, -2), QPointF(9, 4))
        q.cubicTo(QPointF(8, 10), QPointF(4, 12), QPointF(0, 12))
        q.closeSubpath()
        _path(g, q, col, halo)
    elif p is Power.ICE:
        pen = _pen(col, 2.2)
        g.setPen(pen)
        for i in range(3):
            a = i * math.pi / 3.0
            dx, dy = math.cos(a) * 11, math.sin(a) * 11
            g.drawLine(QPointF(-dx, -dy), QPointF(dx, dy))
            for sgn in (1.0, -1.0):
                bx, by = dx * 0.6 * sgn, dy * 0.6 * sgn
                for t in (0.6, -0.6):
                    g.drawLine(QPointF(bx, by), QPointF(bx + math.cos(a + t + (0 if sgn > 0 else math.pi)) * 3.5, by + math.sin(a + t + (0 if sgn > 0 else math.pi)) * 3.5))
    elif p is Power.QUAKE:
        _path(g, _poly(-12, 9, -4, -6, 1, 2, 5, -3, 12, 9), col, halo)
        _path(g, _poly(-6.5, -1.3, -4, -6, -1.6, -1.6), QColor(255, 255, 255, 200), None)
    elif p is Power.SHADOW:
        q = QPainterPath()
        q.setFillRule(Qt.FillRule.WindingFill)
        for x, y, rr in ((-5, 2, 6), (1, -2, 7.5), (7, 3, 5)):
            q.addEllipse(QPointF(x, y), rr, rr)
        q.addRoundedRect(QRectF(-11, 2, 22, 7), 3.5, 3.5)
        _path(g, q.simplified(), col, halo)
    else:  # stars
        def star(x: float, y: float, k: float) -> QPainterPath:
            return _poly(x, y - k, x + k * 0.28, y - k * 0.28, x + k, y, x + k * 0.28, y + k * 0.28, x, y + k, x - k * 0.28, y + k * 0.28, x - k, y, x - k * 0.28, y - k * 0.28)

        _path(g, star(-2, 1, 10), col, halo)
        _path(g, star(7, -7, 4.5), col, halo)
    g.restore()


# ---- widgets
class Ring:
    """Focus rings only for keyboard users: a click gives focus too, but needs no ring."""

    _kb = False

    def focusInEvent(self, e) -> None:
        self._kb = e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason, Qt.FocusReason.ShortcutFocusReason)
        super().focusInEvent(e)

    def ring(self) -> bool:
        return self.hasFocus() and self._kb


class PlaySlider(Ring, QWidget):
    """A slider drawn as a rolling ball of yarn, or as a part of the cat. Arrow keys work as with any slider."""

    valueChanged = Signal(float)
    released = Signal()

    def __init__(self, style: Callable[[], Style], bit: str, lo: float, hi: float, value: float, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._style, self.bit, self.lo, self.hi = style, bit, lo, hi
        self._value = max(lo, min(hi, value))
        self._grab: Optional[float] = None
        self._push, self._from, self._live = 0.0, 0.0, False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self.setFixedHeight(40)
        self.setMinimumWidth(120)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    @property
    def value(self) -> float:
        return self._value

    def set_value(self, v: float, emit: bool = False) -> None:
        v = max(self.lo, min(self.hi, v))
        if abs(v - self._value) < 1e-9:
            return
        old, self._value = self._value, v
        if Look.now.id == "yarn" and self.isVisible():  # the strand wobbles for a moment
            self._push = max(-1.0, min(1.0, self._wave(False) + (v - old) / (self.hi - self.lo) * 5.0))
            self._from, self._live = time.monotonic(), True
            if not self._timer.isActive():
                self._timer.start(16)
        self.update()
        if emit:
            self.valueChanged.emit(v)

    def _f(self) -> float:
        return max(0.0, min(1.0, (self._value - self.lo) / (self.hi - self.lo)))

    def _r(self) -> float:
        return 18.0 if Look.now.id == "yarn" else 20.0

    def _run(self) -> float:
        return max(1.0, self.width() - 2.0 * self._r())

    def _wave(self, swing: bool) -> float:
        if not self._live:
            return 0.0
        t = time.monotonic() - self._from
        return self._push * math.exp(-t * 3.6) * (math.cos(t * 26.0) if swing else 1.0)

    def _tick(self) -> None:
        if time.monotonic() - self._from > 1.4:
            self._live = False
            self._timer.stop()
        self.update()

    def _put(self, x: float) -> None:
        self.set_value(self.lo + max(0.0, min(1.0, (x - (self._grab or 0.0) - self._r()) / self._run())) * (self.hi - self.lo), emit=True)

    def mousePressEvent(self, e) -> None:
        if e.button() != Qt.MouseButton.LeftButton:
            return
        x = e.position().x()
        off = x - (self._r() + self._f() * self._run())
        self._grab = off if abs(off) <= self._r() else 0.0
        self._put(x)

    def mouseMoveEvent(self, e) -> None:
        if self._grab is not None:
            self._put(e.position().x())

    def mouseReleaseEvent(self, e) -> None:
        if self._grab is not None:
            self._grab = None
            self.released.emit()

    def keyPressEvent(self, e) -> None:
        step = {Qt.Key.Key_Left: -0.02, Qt.Key.Key_Down: -0.02, Qt.Key.Key_Right: 0.02, Qt.Key.Key_Up: 0.02,
                Qt.Key.Key_PageDown: -0.1, Qt.Key.Key_PageUp: 0.1}.get(Qt.Key(e.key()))
        if step is None:
            return super().keyPressEvent(e)
        self.set_value(self._value + step * (self.hi - self.lo), emit=True)
        self.released.emit()

    def wheelEvent(self, e) -> None:
        e.ignore()  # the settings scroll instead

    def paintEvent(self, _e) -> None:
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h, f = float(self.width()), float(self.height()), self._f()
        R = self._r()
        x, y = R + f * self._run(), h / 2.0
        if not self.isEnabled():
            g.setOpacity(0.45)
        acc = Look.now.accent
        if Look.now.id == "yarn":
            y += 7.0
            n = max(1, round(x / 20.0))
            s = (x - 4.0) / n
            a = (4.5 + self._wave(True) * 12.0) * (1.0 + (1.0 - f) * 0.5)
            rest = QPen(C("D9C6B1"), 3.0, Qt.PenStyle.CustomDashLine, Qt.PenCapStyle.RoundCap)
            rest.setDashPattern([0.01, 3.0])
            g.setPen(rest)
            g.drawLine(QPointF(x, y), QPointF(w - 4.0, y))
            q = QPainterPath(QPointF(4.0, y))
            for i in range(n):
                q.quadTo(QPointF(4.0 + s * (i + 0.5), y + (a if i % 2 == 0 else -a)), QPointF(4.0 + s * (i + 1), y))
            _path(g, q, None, _pen(C(acc), 5.5))
            dash = QPen(C("FFFFFF", 0.4), 1.8, Qt.PenStyle.CustomDashLine, Qt.PenCapStyle.FlatCap)
            dash.setDashPattern([1.7 / 1.8, 3.3 / 1.8])
            _path(g, q, None, dash)
            _oval(g, C("8B6A4A"), None, 4.5, y, 4.5, 4.5)
            draw_ball(g, x, h / 2.0, R - 1.0, acc, x / R * 57.0)
        else:
            def wedge(to: float) -> QPainterPath:
                t = 1.5 + 5.5 * to / w
                return _poly(0, y - 1.5, to, y - t, to, y + t, 0, y + 1.5)

            _path(g, wedge(w), C("E2E0DB"), None)
            _path(g, wedge(x), C(acc), None)
            for i in (3, 2, 1):
                _oval(g, C("000000", 0.07), None, x, y + 1, R - 1 + i * 0.8, R - 1 + i * 0.8)
            _oval(g, QColor(255, 255, 255), None, x, y, R - 0.5, R - 0.5)
            g.save()
            g.translate(x - 17.0, y - 17.0)
            draw_bit(g, self.bit, 34.0, f, self._style())
            g.restore()
        if self.ring():
            g.setOpacity(1.0)
            g.setPen(QPen(C("1D1D1F"), 2.0))
            g.setBrush(Qt.BrushStyle.NoBrush)
            g.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 10, 10)
        g.end()


class _Knob(QWidget):
    def __init__(self, owner: "PlaySwitch") -> None:
        super().__init__(owner)
        self._owner = owner
        self.setFixedSize(54, 30)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, _e) -> None:
        o = self._owner
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        at, on = o.at, o.isChecked()
        if not o.isEnabled():
            g.setOpacity(0.45)
        if Look.now.id == "yarn":
            g.setPen(Qt.PenStyle.NoPen)
            g.setBrush(C(Look.now.accent if on else "D9C6B1"))
            g.drawRoundedRect(QRectF(3, 13, 48, 4), 2, 2)
            draw_ball(g, 13.5 + 27.0 * at, 15.0, 12.5, Look.now.accent if on else "B9A58F", 250.0 * at)
        else:
            g.setPen(Qt.PenStyle.NoPen)
            g.setBrush(C(Look.now.accent if on else "D2CFC8"))
            g.drawRoundedRect(QRectF(2, 2, 50, 26), 13, 13)
            draw_face(g, 14.0 + 26.0 * at, 16.4, 0.68, o.cat())
        g.end()


class PlaySwitch(Ring, QAbstractButton):
    """A switch: the ball rolls along its strand, or the cat's head slides across."""

    def __init__(self, text: str, style: Callable[[], Style], plain: bool = False, size: float = 12.5, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.cat = style  # not .style: that is QWidget's
        self._size = size
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.at = 0.0
        self.words = QLabel(text)
        self.words.setWordWrap(not plain)
        self.words.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._ink()
        self.knob = _Knob(self)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(9 if plain else 8)
        row.addWidget(self.words, 0 if plain else 1)
        row.addWidget(self.knob, 0, Qt.AlignmentFlag.AlignVCenter)
        self.setAccessibleName(text)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(320)
        curve = QEasingCurve(QEasingCurve.Type.OutBack)
        curve.setAmplitude(0.3)
        self._anim.setEasingCurve(curve)
        self._anim.valueChanged.connect(self._moved)
        self.toggled.connect(self._go)
        self.setSizePolicy(QSizePolicy.Policy.Preferred if plain else QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_quietly(self, on: bool) -> None:
        self.blockSignals(True)
        self.setChecked(on)
        self.blockSignals(False)
        self._anim.stop()
        self.at = 1.0 if on else 0.0
        self.knob.update()

    def _moved(self, v) -> None:
        self.at = float(v)
        self.knob.update()

    def _go(self, on: bool) -> None:
        self._anim.stop()
        if self.isVisible():
            self._anim.setStartValue(self.at)
            self._anim.setEndValue(1.0 if on else 0.0)
            self._anim.start()
        else:
            self._moved(1.0 if on else 0.0)

    def _ink(self) -> None:
        a = 255 if self.isEnabled() else 115
        self.words.setStyleSheet(f"font-size: {self._size}px; font-weight: 600; background: transparent; color: rgba(17,17,17,{a});")

    def changeEvent(self, e) -> None:
        super().changeEvent(e)
        if e.type() == e.Type.EnabledChange and hasattr(self, "knob"):
            self._ink()
            self.knob.update()

    def paintEvent(self, _e) -> None:
        if self.ring():
            g = QPainter(self)
            g.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            g.setPen(QPen(C("1D1D1F"), 2.0))
            g.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10, 10)
            g.end()

    def sizeHint(self) -> QSize:
        return self.layout().sizeHint().expandedTo(QSize(54, 32))


class Drawn(Ring, QAbstractButton):
    """Any small drawn button: draw(painter, rect, on) paints it."""

    def __init__(self, w: int, h: int, draw: Callable[[QPainter, QRectF, bool], None], name: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._draw = draw
        self.on = False
        if w > 0:
            self.setFixedSize(w, h)
        else:  # as wide as there is room for
            self.setFixedHeight(h)
            self.setMinimumWidth(36)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        if name:
            self.setAccessibleName(name)
            self.setToolTip(name)

    def paintEvent(self, _e) -> None:
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self.isDown():
            g.setOpacity(0.65)
        elif self.underMouse():
            g.setOpacity(0.86)
        self._draw(g, QRectF(self.rect()), self.on)
        if self.ring():
            g.setOpacity(1.0)
            g.setBrush(Qt.BrushStyle.NoBrush)
            g.setPen(QPen(C("1D1D1F"), 2.0))
            g.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10, 10)
        g.end()


PAINTS = ["050505", "FFFFFF", "8A5A3C", "F08A2C", "F3CB57", "D8382E", "F2A0B5", "8E4FD0", "3E86D0"]


class Swatches(QWidget):
    """Ready-made colours, and a dialog for any other one."""

    def __init__(self, label: str, get: Callable[[], str], put: Callable[[str], None], any_name: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._get, self._put = get, put
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(3)

        def ring(g: QPainter, r: QRectF, _on: bool) -> None:
            c = r.center()
            for i in range(24):
                hue = QColor.fromHsvF(i / 24.0, 1.0, 1.0)
                q = QPainterPath(c)
                a, b = i * math.pi / 12.0, i * math.pi / 12.0 + 0.3
                q.lineTo(c + QPointF(13.5 * math.sin(a), -13.5 * math.cos(a)))
                q.lineTo(c + QPointF(13.5 * math.sin(b), -13.5 * math.cos(b)))
                q.closeSubpath()
                _path(g, q, hue, None)
            _oval(g, C(self._get()), QPen(QColor(255, 255, 255), 1.5), c.x(), c.y(), 8.5, 8.5)

        b = Drawn(27, 27, ring, f"{label}: {any_name}")
        b.clicked.connect(self._pick)
        row.addWidget(b)
        self._dots: list[Drawn] = [b]
        for hx in PAINTS:
            def dot(g: QPainter, r: QRectF, _on: bool, hx=hx) -> None:
                c = r.center()
                if Look.now.id == "yarn":
                    draw_ball(g, c.x(), c.y(), 11.0, hx, 0.0)
                else:
                    _oval(g, C(hx), QPen(C("000000", 0.18), 1.0), c.x(), c.y(), 11, 11)
                if self._get().upper() == hx:
                    _oval(g, None, QPen(C("111111"), 2.0), c.x(), c.y(), 12.5, 12.5)

            d = Drawn(27, 27, dot, f"{label} #{hx}")
            d.clicked.connect(lambda _c=False, hx=hx: self._put(hx))
            row.addWidget(d)
            self._dots.append(d)
        row.addStretch(1)

    def _pick(self) -> None:
        # Not getColor(): a dialog that blocks the whole app also stops the desktop cat repainting on Wayland
        # (7 frames a second instead of 31 while it was open).
        d = QColorDialog(C(self._get()), self.window())
        d.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        put = self._put
        d.colorSelected.connect(lambda col: put(f"{col.red():02X}{col.green():02X}{col.blue():02X}"))
        d.show()

    def refresh(self) -> None:
        for d in self._dots:
            d.update()


class Tile(Ring, QAbstractButton):
    """A choice shown as a picture with its name under it."""

    def __init__(self, label: str, picture: Optional[QPixmap] = None, side: int = 50, draw: Optional[Callable[[QPainter, QRectF], None]] = None, lines: int = 2, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.label, self.picture, self.side, self._draw, self.lines = label, picture, side, draw, lines
        self.on = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(label)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        f = QFont(self.font())
        f.setPixelSize(11)
        self._font = f
        # Room for every line even when the name is short, so tiles in a row line up.
        self.setFixedHeight(side + 10 + QFontMetrics(f).lineSpacing() * lines + 2)

    def paintEvent(self, _e) -> None:
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        g.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        r = QRectF(self.rect())
        if self.isDown():
            g.setOpacity(0.7)
        g.setPen(Qt.PenStyle.NoPen)
        g.setBrush(C(Look.now.accent if self.on else Look.now.tile))
        g.drawRoundedRect(r, 10, 10)
        pr = QRectF((r.width() - self.side) / 2.0, 4.0, self.side, self.side)
        if self.picture is not None:
            g.drawPixmap(pr.toRect(), self.picture)
        elif self._draw is not None:
            self._draw(g, pr)
        f = QFont(self._font)
        f.setBold(self.on)
        g.setFont(f)
        g.setPen(C(Look.now.ink if self.on else "111111"))
        box = QRectF(3, pr.bottom() + 2, r.width() - 6, r.height() - pr.bottom() - 4)
        if self.lines == 1:
            g.drawText(box, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, QFontMetrics(f).elidedText(self.label, Qt.TextElideMode.ElideRight, int(box.width())))
        else:
            g.drawText(box, Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, self.label)
        if self.ring():
            g.setOpacity(1.0)
            g.setBrush(Qt.BrushStyle.NoBrush)
            g.setPen(QPen(C("1D1D1F"), 2.0))
            g.drawRoundedRect(r.adjusted(1, 1, -1, -1), 10, 10)
        g.end()


class FlowLayout(QLayout):
    """Rows that wrap, each one centred."""

    def __init__(self, parent: Optional[QWidget] = None, gap: int = 6) -> None:
        super().__init__(parent)
        self._items: list[QWidgetItem] = []
        self._gap = gap
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i: int):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i: int):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, w: int) -> int:
        return self._place(QRect(0, 0, w, 0), False)

    def setGeometry(self, r: QRect) -> None:
        super().setGeometry(r)
        self._place(r, True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        s = QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        return s

    def _place(self, r: QRect, put: bool) -> int:
        rows: list[list] = [[]]
        x = 0
        for it in self._items:
            z = it.sizeHint()
            if x + z.width() > r.width() and rows[-1]:
                rows.append([])
                x = 0
            rows[-1].append((it, z))
            x += z.width() + self._gap
        y = r.y()
        for row in rows:
            if not row:
                continue
            total = sum(z.width() for _, z in row) + self._gap * (len(row) - 1)
            px = r.x() + (r.width() - total) // 2
            h = max(z.height() for _, z in row)
            for it, z in row:
                if put:
                    it.setGeometry(QRect(QPoint(px, y), z))
                px += z.width() + self._gap
            y += h + self._gap
        return y - self._gap - r.y()
