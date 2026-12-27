"""Vector and math helpers matching Cat Cursor's Swift/C# math primitives."""

from __future__ import annotations

import math
from dataclasses import dataclass

PI = math.pi
TAU = 2.0 * math.pi


def mix(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else (hi if x > hi else x)


def clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def smooth(x: float) -> float:
    t = clamp01(x)
    return t * t * (3.0 - 2.0 * t)


def frac(x: float) -> float:
    return x - math.floor(x)


def wrap_angle(a: float) -> float:
    x = math.fmod(a, TAU)
    if x > PI:
        x -= TAU
    if x < -PI:
        x += TAU
    return x


@dataclass
class V2:
    x: float = 0.0
    y: float = 0.0

    def __add__(self, o: V2) -> V2:
        return V2(self.x + o.x, self.y + o.y)

    def __sub__(self, o: V2) -> V2:
        return V2(self.x - o.x, self.y - o.y)

    def __mul__(self, s: float) -> V2:
        return V2(self.x * s, self.y * s)

    def copy(self) -> V2:
        return V2(self.x, self.y)


@dataclass
class V3:
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    def __add__(self, o: V3) -> V3:
        return V3(self.x + o.x, self.y + o.y, self.z + o.z)

    def __sub__(self, o: V3) -> V3:
        return V3(self.x - o.x, self.y - o.y, self.z - o.z)

    def __mul__(self, s: float) -> V3:
        return V3(self.x * s, self.y * s, self.z * s)

    def __rmul__(self, s: float) -> V3:
        return V3(self.x * s, self.y * s, self.z * s)

    def copy(self) -> V3:
        return V3(self.x, self.y, self.z)


def v3_mix(a: V3, b: V3, t: float) -> V3:
    return V3(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, a.z + (b.z - a.z) * t)


def v3_dot(a: V3, b: V3) -> float:
    return a.x * b.x + a.y * b.y + a.z * b.z


def v3_cross(a: V3, b: V3) -> V3:
    return V3(
        a.y * b.z - a.z * b.y,
        a.z * b.x - a.x * b.z,
        a.x * b.y - a.y * b.x,
    )


def v3_norm(a: V3) -> V3:
    l = math.sqrt(a.x * a.x + a.y * a.y + a.z * a.z)
    if l < 1e-8:
        return V3(0.0, 0.0, 1.0)
    inv = 1.0 / l
    return V3(a.x * inv, a.y * inv, a.z * inv)


def hex_to_rgba(h: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    h = h.lstrip("#").strip()
    try:
        v = int(h, 16)
    except ValueError:
        v = 0
    return (
        ((v >> 16) & 255) / 255.0,
        ((v >> 8) & 255) / 255.0,
        (v & 255) / 255.0,
        alpha,
    )


def hsv_to_hex(h: float, s: float, v: float) -> str:
    h = h % 1.0
    i = int(h * 6.0)
    f = h * 6.0 - i
    p = v * (1.0 - s)
    q = v * (1.0 - f * s)
    t = v * (1.0 - (1.0 - f) * s)
    i %= 6
    if i == 0:
        r, g, b = v, t, p
    elif i == 1:
        r, g, b = q, v, p
    elif i == 2:
        r, g, b = p, v, t
    elif i == 3:
        r, g, b = p, q, v
    elif i == 4:
        r, g, b = t, p, v
    else:
        r, g, b = v, p, q
    return f"{int(round(clamp01(r)*255)):02X}{int(round(clamp01(g)*255)):02X}{int(round(clamp01(b)*255)):02X}"
