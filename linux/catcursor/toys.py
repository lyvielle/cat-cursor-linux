"""What the character plays with when it is left alone: where the toy goes, how the body follows, and the drawings."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from enum import Enum

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QTransform

from .look import Look
from .maths import PI, V3, frac, smooth

CANVAS_H = 220.0  # rig canvas height; rig.py imports too much to pull in here


def _hex(h: str, a: float = 1.0) -> QColor:
    c = QColor("#" + h)
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


@dataclass
class Spot:
    p: V3 = field(default_factory=lambda: V3(42.0, 0.0, 8.0))
    turn: float = 0.0
    back: bool = False


class Plaything(str, Enum):
    NONE = "none"
    ANY = "any"
    YARN = "yarn"
    MOUSE = "mouse"
    FEATHER = "feather"
    FISH = "fish"

    @property
    def label(self) -> str:
        from .lang import L

        return L(f"toy.{self.value}")

    @property
    def pick(self) -> "Plaything":
        if self is Plaything.ANY:
            return random.choice(REAL)
        return Plaything.YARN if self is Plaything.NONE else self

    @staticmethod
    def read(v: object) -> "Plaything":
        try:
            return Plaything(str(v))
        except ValueError:
            return Plaything.YARN

    @staticmethod
    def bat(t: float) -> tuple[float, float, bool]:
        """One tap of the ball: from which side, how far along, and whether it flies up this time."""
        c = t / 0.75
        n = int(c)
        return (1.0 if n % 2 == 0 else -1.0), frac(c), n % 5 == 4

    def spot(self, t: float) -> Spot:
        """Where the toy is after t seconds of play, in cat space (x forward, y left, z up). The pose follows the same clock."""
        s = Spot()
        if self is Plaything.MOUSE:
            u = math.fmod(t, 5.6)
            g = 2.0 * PI * smooth(u / 2.8)
            s.p = V3(48.0 + 7.0 * math.sin(2.0 * g), 22.0 * math.sin(g), 5.0)
            s.back = u < 2.8 and math.cos(g) < 0.0
            if 3.1 < u < 4.6:
                s.p.y = math.sin(t * 42.0) * 0.7
                s.turn = math.sin(t * 31.0) * 0.05
        elif self is Plaything.FEATHER:
            s.p = V3(37.0 + 3.0 * math.sin(t * 2.3), 15.0 * math.sin(t * 1.9), 47.0 + 9.0 * math.sin(t * 3.1))
            s.turn = 0.45 * math.sin(t * 1.9 + 1.2) + 0.12 * math.sin(t * 9.0)
        elif self is Plaything.FISH:
            u = math.fmod(t, 6.4)
            floor, held = V3(42.0, 0.0, 6.0), V3(-1.0, 0.0, 53.0)
            if u < 2.1:
                q = frac(u / 0.7)
                s.p = floor + V3(0.0, 0.0, 13.0 * 4.0 * q * (1.0 - q))
                s.turn = math.sin(q * 2.0 * PI) * 0.5
            elif u < 5.4:
                k = smooth((u - 2.1) / 0.4)
                w = math.sin(t * 15.0)
                s.p = floor + (held - floor) * k + V3(0.0, w * 0.8 * k, w * 1.2 * k + 10.0 * math.sin(k * PI))
                s.turn = k * (0.25 + w * 0.09)
            else:
                k = smooth((u - 5.4) / 0.5)
                s.p = held + (floor - held) * k + V3(0.0, 0.0, 10.0 * math.sin(k * PI))
                s.turn = (1.0 - k) * 0.25
        else:
            a, q, high = Plaything.bat(t)
            e = 1.0 - (1.0 - q) * (1.0 - q)
            s.p = V3(42.0, a * 12.0 * (1.0 - 2.0 * e), 8.5 + (34.0 if high else 4.0) * 4.0 * q * (1.0 - q))
            s.turn = -s.p.y / 8.5
        return s

    def happy(self, t: float) -> bool:
        if self is Plaything.MOUSE:
            return 3.2 < math.fmod(t, 5.6) < 4.6
        if self is Plaything.FISH:
            return 2.6 < math.fmod(t, 6.4) < 5.3
        return False

    # ---- the body
    def pose(self, p, t: float) -> None:
        """The pose that goes with the toy. p is a pose.Pose."""
        sp = self.spot(t).p
        y, z = sp.y, sp.z
        p.tail_base = V3(-13.0, 0.0, -4.0)
        p.tail_up = 0.35
        p.tail_curl = 0.1
        p.tail_side = math.sin(t * 5.0) * 0.6
        p.tail_side_curl = math.sin(t * 5.0 - 0.9) * 0.12
        if self is Plaything.MOUSE:
            u = math.fmod(t, 5.6)
            p.tail_base = V3(-11.0, 0.0, 5.0)
            p.tail_up = 1.0
            if u < 2.8:  # low in front, back end wiggling
                w = 1.0 if u > 1.7 else 0.3
                p.hip = V3(-15.0, math.sin(t * 17.0) * 2.6 * w, 33.0)
                p.chest = V3(9.0, 0.0, 20.0)
                p.head = V3(20.0, y * 0.22, 35.0)
                p.head_pitch = -0.12
                p.head_yaw = y * 0.034
                p.fl = V3(25.0, 6.0, 5.0)
                p.fr = V3(25.0, -6.0, 5.0)
                p.tail_side = math.sin(t * 9.0) * 0.5
            elif u < 3.1:  # jump
                p.lift = 15.0 * math.sin((u - 2.8) / 0.3 * PI)
                p.squash = 0.07
                p.hip = V3(-10.0, 0.0, 35.0)
                p.chest = V3(15.0, 0.0, 33.0)
                p.head = V3(28.0, 0.0, 49.0)
                p.head_pitch = -0.25
                p.fl = V3(36.0, 6.0, 20.0)
                p.fr = V3(36.0, -6.0, 20.0)
            elif u < 4.6:  # got it
                b = math.sin(t * 12.0) * 1.3
                p.hip = V3(-13.0, 0.0, 36.0)
                p.chest = V3(15.0, 0.0, 21.0)
                p.head = V3(25.0, 0.0, 38.0 + b)
                p.head_pitch = -0.3 + b * 0.04
                p.head_roll = math.sin(t * 6.0) * 0.12
                p.fl = V3(42.0, 6.0, 7.0)
                p.fr = V3(42.0, -6.0, 7.0)
                p.squash = -0.1 if u < 3.25 else 0.0
                p.tail_side = math.sin(t * 11.0) * 0.5
            else:  # let it go
                p.hip = V3(-14.0, 0.0, 28.0)
                p.chest = V3(6.0, 0.0, 29.0)
                p.head = V3(17.0, 0.0, 51.0)
                p.head_roll = 0.2
                p.head_pitch = -0.1
                p.fl = V3(24.0, 7.0, 5.0)
                p.fr = V3(20.0, -7.0, 5.0)
        elif self is Plaything.FEATHER:
            c = t / 0.7
            q = frac(c)
            jump = int(c) % 4 == 3
            left = y > 0.0
            p.hip = V3(-9.0, 0.0, 18.0)
            p.chest = V3(3.0, 0.0, 38.0)
            p.head = V3(9.0, y * 0.18, 63.0)
            p.hip_r = 18.0
            p.chest_r = 14.0
            p.fl = V3(13.0, 6.0, 5.0)
            p.fr = V3(13.0, -6.0, 5.0)
            p.hl = V3(3.0, 11.0, 5.0)
            p.hr = V3(3.0, -11.0, 5.0)
            p.head_yaw = y * 0.03
            p.head_pitch = 0.1 + (z - 47.0) * 0.02
            p.head_roll = y * 0.01
            if jump and q < 0.6:
                k = math.sin(q / 0.6 * PI)
                p.lift = 9.0 * k
                p.v[2] += 8.0 * k  # hip.z
                p.squash = 0.06 * k
                p.fl = V3(31.0, y + 5.0, z - 8.0)
                p.fr = V3(31.0, y - 5.0, z - 8.0)
            elif q < 0.45:
                to = V3(30.0, y, z - 6.0 + 6.0 * math.cos(q / 0.45 * PI))
                if left:
                    p.fl = to
                else:
                    p.fr = to
            else:
                up = V3(23.0, 8.0 if left else -8.0, 27.0)
                if left:
                    p.fl = up
                else:
                    p.fr = up
        elif self is Plaything.FISH:
            u = math.fmod(t, 6.4)
            if u < 2.1:
                q = frac(u / 0.7)
                left = int(u / 0.7) % 2 == 0
                _crouch(p)
                p.v[8] += (z - 6.0) * 0.35  # head.z
                p.head_pitch = -0.3 + (z - 6.0) * 0.025
                if q < 0.25:
                    paw = V3(38.0, 3.0 if left else -3.0, 9.0)
                else:
                    paw = V3(28.0, 7.0 if left else -7.0, 5.0 + 14.0 * smooth((q - 0.6) / 0.3))
                if left:
                    p.fl = paw
                else:
                    p.fr = paw
            elif u < 5.4:  # on its back, hugging and kicking
                k = math.sin(t * 15.0) * 6.0
                p.roll_x = PI * 0.92
                p.lift = 2.0
                p.hip = V3(-16.0, 0.0, 33.0)
                p.chest = V3(12.0, 0.0, 34.0)
                p.head = V3(31.0, 0.0, 33.0)
                p.head_pitch = -0.6
                p.head_yaw = 0.3
                p.fl = V3(13.0, 9.0, -4.0)
                p.fr = V3(13.0, -9.0, -4.0)
                p.hl = V3(-15.0 + k, 7.0, -2.0)
                p.hr = V3(-15.0 - k, -7.0, -2.0)
                p.tail_up = 0.0
                p.tail_curl = 0.03
                p.tail_base = V3(-13.0, 0.0, 0.0)
            else:
                _crouch(p)
        else:
            a, q, high = Plaything.bat(t)
            _crouch(p)
            p.v[7] = y * 0.3  # head.y
            p.head_yaw = y * 0.035
            p.head_roll = -y * 0.008
            if high:
                p.v[8] += (z - 8.0) * 0.3
                p.head_pitch = p.head_pitch + (z - 8.0) * 0.022
            hit = V3(36.0, a * (12.0 - 10.0 * min(1.0, q / 0.25)), 11.0)
            wait = V3(30.0, -a * 13.0, 7.0 + 11.0 * smooth((q - 0.45) / 0.3))
            if q < 0.35:
                if a > 0.0:
                    p.fl = hit
                else:
                    p.fr = hit
            if q > 0.45:
                if a > 0.0:
                    p.fr = wait
                else:
                    p.fl = wait

    # ---- the drawings
    def paint(self, c: QPainter, t: float) -> None:
        """One toy around (0, 0), about 26 units wide, y up."""

        def oval(x: float, y: float, rx: float, ry: float) -> QPainterPath:
            q = QPainterPath()
            q.addEllipse(QRectF(x - rx, y - ry, 2.0 * rx, 2.0 * ry))
            return q

        def edge(paths: list[QPainterPath]) -> None:
            c.setPen(QPen(_hex("FAFAF7"), 3.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            c.setBrush(Qt.BrushStyle.NoBrush)
            for q in paths:
                c.drawPath(q)

        def fill(q: QPainterPath, k: str) -> None:
            c.setPen(QPen(QColor(0, 0, 0, 56), 0.7))
            c.setBrush(_hex(k))
            c.drawPath(q)

        def line(q: QPainterPath, k: str, w: float, al: float = 1.0) -> None:
            c.setPen(QPen(_hex(k, al), w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            c.setBrush(Qt.BrushStyle.NoBrush)
            c.drawPath(q)

        P = QPointF
        if self is Plaything.MOUSE:
            wag = math.sin(t * 14.0) * 3.0
            tail = QPainterPath(P(-10, -2))
            tail.cubicTo(P(-15, -5), P(-18, 5 - wag), P(-23, 1 + wag))
            body = QPainterPath(P(13, -2))
            body.cubicTo(P(8, 11), P(-11, 12), P(-11, -4))
            body.cubicTo(P(-9, -6), P(10, -6), P(13, -2))
            body.closeSubpath()
            w = 1.2 + abs(math.cos(t * 9.0)) * 3.4
            key = QPainterPath(P(-3, 6))
            key.lineTo(P(-3, 10))
            key.addEllipse(QRectF(-3 - w, 10, w, 4.4))
            key.addEllipse(QRectF(-3, 10, w, 4.4))
            ear = oval(3.5, 6, 3.6, 3.8)
            edge([tail, body, ear, key])
            line(tail, "E58B98", 1.8)
            line(key, "D9A02B", 1.7)
            fill(body, "9AA6B5")
            fill(ear, "B9C3CF")
            fill(oval(3.7, 5.8, 2, 2.2), "F0A9B4")
            c.setPen(Qt.PenStyle.NoPen)
            c.setBrush(_hex("1D1D1F"))
            c.drawPath(oval(8, 1.6, 1.2, 1.4))
            fill(oval(13, -1.6, 1.4, 1.3), "E58B98")
        elif self is Plaything.FEATHER:
            def plume(g: float, l: float) -> QPainterPath:
                q = QPainterPath(P(0, 0))
                q.cubicTo(P(-6.5, -l * 0.35), P(-4, -l * 0.9), P(0, -l))
                q.cubicTo(P(4, -l * 0.9), P(6.5, -l * 0.35), P(0, 0))
                q.closeSubpath()
                return QTransform().rotateRadians(g).map(q)

            f = math.sin(t * 11.0) * 0.06
            gs = [-0.62 - f, 0.62 + f, 0.0]
            pl = [plume(gs[0], 15), plume(gs[1], 15), plume(gs[2], 19)]
            edge(pl + [oval(0, 0, 2.8, 2.8)])
            for q, k in zip(pl, ("37A6A0", "F0A33A", "E0567A")):
                fill(q, k)
            for g in gs:
                q = QPainterPath(P(0, 0))
                q.lineTo(P(math.sin(g) * 11, -math.cos(g) * 11))
                line(q, "FFFFFF", 0.9, 0.7)
            fill(oval(0, 0, 2.8, 2.8), "7A4B2E")
        elif self is Plaything.FISH:
            w = math.sin(t * 13.0) * 2.0
            fin = QPainterPath(P(-8, 0))
            fin.lineTo(P(-16.5, 6.5 + w))
            fin.quadTo(P(-12.5, w), P(-16.5, -6.5 + w))
            fin.closeSubpath()
            body = QPainterPath(P(14, 0))
            body.cubicTo(P(8, 10.5), P(-4, 9), P(-10, 0))
            body.cubicTo(P(-4, -9), P(8, -10.5), P(14, 0))
            body.closeSubpath()
            edge([fin, body])
            fill(fin, "F08A4B")
            fill(body, "4FA9D8")
            for x in (-4.5, -0.5, 3.5):
                q = QPainterPath(P(x, 4.6))
                q.quadTo(P(x + 2.6, 0), P(x, -4.6))
                line(q, "FFFFFF", 1.2, 0.75)
            q = QPainterPath(P(7.6, 3))
            q.lineTo(P(10, 0.6))
            q.moveTo(P(10, 3))
            q.lineTo(P(7.6, 0.6))
            line(q, "1D1D1F", 1.1)
        else:
            k = Look.now.accent
            o = oval(0, 0, 8.5, 8.5)
            end = QPainterPath(P(6, -6))
            end.cubicTo(P(10, -11), P(12, -1), P(17, -5))
            edge([o, end])
            line(end, k, 1.5)
            fill(o, k)
            c.save()
            c.setClipPath(o)
            for a, b, d, white in (
                (P(-2, -8), P(-6, -1), P(-1, 8), False), (P(2, -8), P(-1, -1), P(4, 7), False),
                (P(-8, 3), P(1, 8), P(8, 1), True), (P(-8, -1), P(1, 4), P(8, -2), True), (P(-7, -5), P(1, 0), P(7, -5), True),
            ):
                q = QPainterPath(a)
                q.quadTo(b, d)
                line(q, "FFFFFF" if white else "000000", 1.0, 0.6 if white else 0.25)
            c.restore()

    @staticmethod
    def picture(k: "Plaything", side: int) -> QImage:
        """For the tiles in the settings."""
        img = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        c = QPainter(img)
        c.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        one = side / 38.0
        if k is Plaything.ANY:
            for i, toy in enumerate(REAL):
                c.save()
                c.translate(side * (0.27 if i % 2 == 0 else 0.73), side * (1.0 - (0.74 if i < 2 else 0.25)))
                c.scale(one * 0.52, -one * 0.52)
                if toy is Plaything.FEATHER:
                    c.translate(0.0, 9.0)
                toy.paint(c, 0.1)
                c.restore()
        elif k is Plaything.NONE:
            c.setPen(QPen(QColor(0, 0, 0, 89), 2.0))
            c.setBrush(Qt.BrushStyle.NoBrush)
            c.drawEllipse(QRectF(side * 0.26, side * 0.26, side * 0.48, side * 0.48))
            c.drawLine(QPointF(side * 0.33, side * 0.67), QPointF(side * 0.67, side * 0.33))
        else:
            dx = 3.0 if k is Plaything.MOUSE else 0.0
            dy = 9.0 if k is Plaything.FEATHER else (-3.0 if k is Plaything.MOUSE else 0.0)
            c.translate(side / 2.0 + dx * one, side / 2.0 - dy * one)
            c.scale(one * 1.05, -one * 1.05)
            k.paint(c, 0.1)
        c.end()
        return img


REAL = [Plaything.YARN, Plaything.MOUSE, Plaything.FEATHER, Plaything.FISH]
TOY_LIST = list(Plaything)


def _crouch(p) -> None:
    p.hip = V3(-11.0, 0.0, 18.0)
    p.chest = V3(6.0, 0.0, 30.0)
    p.head = V3(17.0, 0.0, 50.0)
    p.hip_r = 18.0
    p.chest_r = 14.0
    p.head_pitch = -0.22
    p.fl = V3(19.0, 7.0, 5.0)
    p.fr = V3(19.0, -7.0, 5.0)
    p.hl = V3(-1.0, 11.0, 5.0)
    p.hr = V3(-1.0, -11.0, 5.0)


def toy_behind(a) -> bool:
    """A toy on the far side goes behind the cat. a is a pose.Animator."""
    return a.act.value == "play" and math.sin(a.heading) > 0.1


def draw_toy(c: QPainter, a) -> None:
    """The toy in play, on a painter set up in canvas units with y down (as effects.draw_effects does)."""
    s = a.toy.spot(a.toy_time)
    h = a.heading
    k = a.toy_show

    def on(v: V3) -> QPointF:  # canvas, y up
        return QPointF(
            120.0 + (v.x * math.cos(h) - v.y * math.sin(h)),
            58.0 + ((v.x * math.sin(h) + v.y * math.cos(h)) * 0.42 + v.z * 0.9075),
        )

    def down(q: QPointF) -> QPointF:
        return QPointF(q.x(), CANVAS_H - q.y())

    p, low = on(s.p), on(V3(s.p.x, s.p.y, 0.0))
    far = max(0.4, 1.0 - s.p.z / 90.0)
    c.save()
    c.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    c.setPen(Qt.PenStyle.NoPen)
    c.setBrush(QColor(0, 0, 0, int(255 * 0.15 * k * far)))
    w = 26.0 if a.toy is Plaything.FISH else 19.0
    c.drawEllipse(QRectF(low.x() - w / 2.0 * far + 2.0, CANVAS_H - (low.y() - 4.0 + 6.5 * far), w * far, 6.5 * far))
    if a.toy is Plaything.FEATHER:  # the string goes up and fades
        top = QPointF(120.0 + (p.x() - 120.0) * 0.45, CANVAS_H - 4.0)

        def at(q: float) -> QPointF:
            return down(QPointF(p.x() + (top.x() - p.x()) * q * q, p.y() + (top.y() - p.y()) * q))

        for i in range(14):
            f, g = i / 14.0, (i + 1) / 14.0
            c.setPen(QPen(_hex("8A6A5A", (1.0 - f) * 0.9 * k), 1.3))
            c.drawLine(at(f), at(g))
    c.translate(down(p))
    c.scale(k * (-1.0 if s.back else 1.0), -k)
    c.rotate(math.degrees(s.turn * (-1.0 if math.cos(h) <= 0.0 else 1.0)))
    a.toy.paint(c, a.toy_time)
    c.restore()
