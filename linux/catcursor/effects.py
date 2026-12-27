"""Hand-drawn effects around the character: speech bubble, Zzz, hearts, stars, tap marks, bones."""

from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPen,
)

from .maths import PI, TAU
from .pose import Act, Animator
from .rig import CANVAS_H, CANVAS_W, RigFrame
from .style import Style
from .toys import draw_toy, toy_behind


def qcolor_hex(h: str, alpha: float = 1.0) -> QColor:
    h = h.lstrip("#").strip()
    try:
        v = int(h, 16)
    except ValueError:
        v = 0
    c = QColor((v >> 16) & 255, (v >> 8) & 255, v & 255)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


def _bubble_font(size: float, text: str = "") -> QFont:
    f = QFont()
    if any(0x2E80 <= ord(ch) < 0x10000 for ch in text):
        # The hand-written font has no Chinese, Japanese or Korean, and a heavy font suits a shout better.
        from .lang import Lang

        f.setFamilies(Lang.font_families()[2:] + ["Noto Sans CJK SC", "Noto Sans"])
        f.setWeight(QFont.Weight.Black)
    else:
        f.setFamilies(["Comic Neue", "Noto Sans", "DejaVu Sans"])
        f.setBold(True)
    f.setPointSizeF(size * 0.78)
    return f


def _y(u_y: float) -> float:
    """Convert rig Y-up coordinate to QPainter Y-down coordinate in 240x220 canvas space."""
    return CANVAS_H - u_y


def _draw_line(p: QPainter, pts: list[QPointF], col: QColor, width: float, halo: Optional[QColor] = None) -> None:
    if len(pts) < 2:
        return
    path = QPainterPath(pts[0])
    for pt in pts[1:]:
        path.lineTo(pt)
    if halo is not None:
        pen = QPen(halo, width + 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
    pen = QPen(col, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)


def _draw_oval(p: QPainter, r: QRectF, width: float) -> None:
    p.setBrush(QColor(255, 255, 255))
    ink = QColor(10, 10, 10)
    p.setPen(QPen(ink, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawEllipse(r)
    if r.width() > 30.0:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(ink, width * 0.55))
        r2 = r.adjusted(0.6, -1.0, -0.6, 1.0).translated(1.1, 0.8)
        p.drawEllipse(r2)


def _draw_text(
    p: QPainter,
    text: str,
    x: float,
    y_down: float,
    size: float,
    color: QColor,
    halo: Optional[QColor],
    tilt_rad: float,
) -> None:
    font = _bubble_font(size, text)
    p.save()
    p.translate(x, y_down)
    p.rotate(-math.degrees(tilt_rad))
    fm = QFontMetricsF(font)
    br = fm.tightBoundingRect(text)
    path = QPainterPath()
    path.addText(-br.width() * 0.5 - br.left(), -br.height() * 0.5 - br.top(), font, text)
    if halo is not None:
        hc = QColor(halo)
        hc.setAlphaF(color.alphaF() * 0.9)
        p.setPen(QPen(hc, max(2.2, size * 0.22), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawPath(path)
    p.restore()


def _draw_shape(p: QPainter, path: QPainterPath, col: QColor, halo: QColor) -> None:
    p.setPen(QPen(halo, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(col)
    p.drawPath(path)


def _draw_heart(p: QPainter, ox: float, oy_up: float, r: float, col: QColor, halo: QColor) -> None:
    def q(dx: float, dy: float) -> QPointF:
        return QPointF(ox + dx * r, _y(oy_up + dy * r))

    path = QPainterPath(q(0.0, -0.9))
    path.cubicTo(q(-1.5, 0.1), q(-0.8, 1.25), q(0.0, 0.5))
    path.cubicTo(q(0.8, 1.25), q(1.5, 0.1), q(0.0, -0.9))
    path.closeSubpath()
    _draw_shape(p, path, col, halo)


def _draw_star(p: QPainter, ox: float, oy_up: float, r: float, col: QColor, halo: QColor) -> None:
    path = QPainterPath()
    for i in range(10):
        g = i / 10.0 * TAU + PI * 0.5
        k = r if i % 2 == 0 else r * 0.48
        pt = QPointF(ox + math.cos(g) * k, _y(oy_up + math.sin(g) * k))
        if i == 0:
            path.moveTo(pt)
        else:
            path.lineTo(pt)
    path.closeSubpath()
    _draw_shape(p, path, col, halo)


def effects_active(a: Animator) -> bool:
    if a.toy_show > 0.02:
        return True
    return a.act in (
        Act.LEFT_PAW, Act.RIGHT_PAW, Act.BOTH_PAWS,
        Act.SLEEP, Act.MEOW, Act.PURR, Act.FALL,
    )


def draw_effects(
    painter: QPainter,
    a: Animator,
    f: RigFrame,
    s: Style,
    scale: float,
    off_x: float = 0.0,
    off_y: float = 0.0,
    canvas_h_px: Optional[float] = None,
    bones: bool = False,
) -> None:
    """Draw effects into a QPainter whose origin is top-left of the target crop/image."""
    if not effects_active(a) and not bones:
        return

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

    # Map canvas coords (x in [0..240], y_down = CANVAS_H - y_up) to target pixels:
    # Target pixel (px, py) corresponds to canvas_x = px/scale + off_x, canvas_y_up = (H_px - py)/scale + off_y
    # => px = (canvas_x - off_x) * scale
    # => py = H_px - (canvas_y_up - off_y) * scale
    #       = (H_px - (CANVAS_H - off_y) * scale) + (CANVAS_H - canvas_y_up) * scale
    h_px = canvas_h_px if canvas_h_px is not None else CANVAS_H * scale
    tx = -off_x * scale
    ty = h_px - (CANVAS_H - off_y) * scale
    painter.translate(tx, ty)
    painter.scale(scale, scale)

    if a.toy_show > 0.02 and not toy_behind(a):
        draw_toy(painter, a)

    t = a.t
    hx, hy = f.head.x, f.head.y
    top = f.ear_top.y
    accent = qcolor_hex(s.accent)
    white = qcolor_hex("FAFAF7")

    if a.act in (Act.LEFT_PAW, Act.RIGHT_PAW, Act.BOTH_PAWS):
        k = (t - 0.09) / 0.3
        if 0.0 < k < 1.0:
            px, py = f.paw.x, f.paw.y
            base = math.atan2(math.sin(a.heading) * 0.42, math.cos(a.heading))
            ink = QColor(25, 25, 25, int(255 * (1.0 - k)))
            hw = QColor(white)
            hw.setAlphaF(0.8 * (1.0 - k))
            for i in range(-2, 3):
                g = base + i * 0.5
                r0 = 9.0 + 7.0 * k
                r1 = r0 + 7.0 * (1.0 - k * 0.6)
                ux, uy = math.cos(g), math.sin(g) * 0.75
                _draw_line(
                    painter,
                    [QPointF(px + ux * r0, _y(py + uy * r0)), QPointF(px + ux * r1, _y(py + uy * r1))],
                    ink, 1.7, halo=hw,
                )
    elif a.act is Act.SLEEP and t > 1.2:
        for i in range(3):
            k = ((t - 1.2) / 2.7 + i / 3.0) % 1.0
            al = min(1.0, k * 6.0) * (1.0 - k)
            col = QColor(38, 38, 38)
            col.setAlphaF(max(0.0, min(1.0, al)))
            _draw_text(
                painter, "Z",
                hx + 12.0 + 17.0 * k + math.sin(k * 7.0) * 2.0,
                _y(top + 2.0 + 36.0 * k),
                9.0 + 9.0 * k, col, white, 0.15,
            )
    elif a.act is Act.MEOW:
        pop = min(1.0, t / 0.13)
        out = max(0.0, (t - 0.88) / 0.22)
        k = (pop * 1.12 if pop < 1.0 else 1.0) * (1.0 - out * 0.35)
        size = (0.62 + 0.5 * a.loudness) * k
        alpha = max(0.0, min(1.0, 1.0 - out))
        if size > 0.05 and alpha > 0.01:
            painter.save()
            painter.setOpacity(painter.opacity() * alpha)
            left = 1.0 if math.cos(a.heading) > 0.2 else -1.0
            says = s.says
            font = _bubble_font(23.0, says)
            fm = QFontMetricsF(font)
            w = max(60.0, fm.horizontalAdvance(says) + 28.0)
            half = w * 0.5 * size
            cx = min(max(hx + left * 26.0, half + 4.0), CANVAS_W - half - 4.0)
            cy_up = min(top + 24.0, CANVAS_H - 21.0)
            painter.translate(cx, _y(cy_up))
            painter.scale(size, size)
            for bx, by_up, br in ((-left * 14.0, -24.0, 4.2), (-left * 18.0, -32.0, 2.6)):
                _draw_oval(painter, QRectF(bx - br, -by_up - br * 0.85, 2.0 * br, 1.7 * br), 2.0)
            wob = math.sin(t * 18.0) * 0.02
            painter.rotate(-math.degrees(wob + 0.02))
            _draw_oval(painter, QRectF(-w * 0.5, -17.0, w, 34.0), 3.0)
            _draw_text(painter, says, 0.0, 0.0, 23.0, QColor(10, 10, 10), None, 0.03)
            painter.restore()
    elif a.act is Act.PURR:
        for i in range(4):
            k = t / 1.5 - i * 0.16
            if 0.0 < k < 1.0:
                side = 1.0 if i % 2 == 0 else -1.0
                c = QColor(accent)
                c.setAlphaF(max(0.0, 1.0 - k * k))
                h = QColor(white)
                h.setAlphaF(max(0.0, 1.0 - k * k))
                _draw_heart(
                    painter,
                    hx + side * (17.0 + i * 4.0) + math.sin(k * 8.0) * 2.0,
                    top - 8.0 + 34.0 * k,
                    5.5 + (i % 3) * 1.6,
                    c, h,
                )
        v = math.sin(t * 45.0)
        for side in (-1.0, 1.0):
            for i, r in enumerate((46.0, 51.0)):
                x = 120.0 + side * (r + v)
                q = QPainterPath(QPointF(x, _y(82.0)))
                q.quadTo(QPointF(x + side * 5.0, _y(93.0)), QPointF(x, _y(104.0)))
                c = QColor(115, 115, 115, int(255 * (0.75 if i == 0 else 0.35)))
                painter.setPen(QPen(c, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(q)
    elif a.act is Act.FALL and t > 0.8:
        fade = min(1.0, (t - 0.8) * 5.0) * min(1.0, max(0.0, (2.6 - t) * 4.0))
        if fade > 0.01:
            c = QColor(accent)
            c.setAlphaF(fade)
            h = QColor(white)
            h.setAlphaF(fade)
            for i in range(5):
                g = i / 5.0 * TAU + t * 4.0
                _draw_star(
                    painter,
                    hx + math.cos(g) * 23.0,
                    hy + 27.0 + math.sin(g) * 7.0,
                    4.2 - math.sin(g),
                    c, h,
                )

    if bones:
        cols = ["E8536B", "4FB3E0", "E8536B", "4FB3E0", "9A6BE8", "E5B437", "62D08C", "62D08C"]
        for i, b in enumerate(f.bones):
            col = qcolor_hex(cols[i % len(cols)])
            pts = [QPointF(pt.x, _y(pt.y)) for pt in b]
            _draw_line(painter, pts, col, 1.3, halo=None)
            for pt in pts:
                painter.setBrush(QColor(255, 255, 255))
                painter.setPen(QPen(col, 0.7))
                painter.drawEllipse(pt, 1.5, 1.5)

    painter.restore()


def with_toy_under(img, a: Animator, scale: float, off_x: float = 0.0, off_y: float = 0.0, canvas_h_px: Optional[float] = None):
    """When the toy is on the far side, put it under the rendered character. Returns the image to show."""
    if a.toy_show <= 0.02 or not toy_behind(a):
        return img
    from PySide6.QtGui import QImage

    out = QImage(img.size(), QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    h_px = canvas_h_px if canvas_h_px is not None else CANVAS_H * scale
    p.translate(-off_x * scale, h_px - (CANVAS_H - off_y) * scale)
    p.scale(scale, scale)
    draw_toy(p, a)
    p.resetTransform()
    p.drawImage(0, 0, img)
    p.end()
    out.setDevicePixelRatio(img.devicePixelRatio())
    return out
