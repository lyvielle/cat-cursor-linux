"""Superhero power particle/trail simulation (lightning, fire, ice, quake, shadow, stars)."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Optional

from .maths import TAU, V2, hex_to_rgba
from .pose import Act
from .style import Power, Style

GLOW_BOLT = 0.0
GLOW_FLAME = 1.0
GLOW_FLAKE = 2.0
GLOW_STAR = 3.0
GLOW_RING = 4.0
GLOW_SMOKE = 5.0
GLOW_ROCK = 6.0
GLOW_CORE = 7.0


@dataclass
class _Bit:
    px: float
    py: float
    vx: float
    vy: float
    life: float
    r: float
    grow: float
    turn: float
    spin: float
    kind: float
    color: tuple[float, float, float, float]
    age: float = 0.0
    fall: float = 0.0
    floor: float = -1e9


@dataclass
class _Arc:
    pts: list[tuple[float, float]]
    life: float
    w: float
    color: tuple[float, float, float, float]
    age: float = 0.0


class Powers:
    """What a hero leaves behind: lightning, flames, snow, stones, smoke or stars. Works in points, Y-up."""

    def __init__(self) -> None:
        self._bits: list[_Bit] = []
        self._arcs: list[_Arc] = []
        self._trail: list[list] = []  # [px, py, t, on]
        self._clock: float = 0.0
        self._owed: float = 0.0
        self._next_idle: float = 1.5
        self._strands: list[list[float]] = []
        self._strand_at: float = 0.0
        self._kind: Power = Power.NONE

    @property
    def empty(self) -> bool:
        return not self._bits and not self._arcs and not any(tr[3] for tr in self._trail)

    def clear(self) -> None:
        self._bits.clear()
        self._arcs.clear()
        self._trail.clear()

    @staticmethod
    def _c(h: str, a: float = 1.0) -> tuple[float, float, float, float]:
        return hex_to_rgba(h, a)

    @staticmethod
    def _r(a: float, b: float) -> float:
        return random.uniform(a, b)

    def step(
        self,
        dt: float,
        power: Power,
        s: Style,
        feet: V2,
        k: float,
        act: Act,
        cue: Optional[Act],
        paw: V2,
        drift: V2 = V2(0.0, 0.0),
        quiet: bool = False,
    ) -> None:
        if power is not self._kind:
            self.clear()
            self._kind = power
        self._clock += dt
        main = self._c(s.accent)
        second = self._c(s.accessory_color)

        f_damp = math.exp(-2.2 * dt)
        alive_bits: list[_Bit] = []
        for b in self._bits:
            b.age += dt
            b.vy -= b.fall * k * dt
            b.px += (b.vx + drift.x) * dt
            b.py += (b.vy + drift.y) * dt
            if b.fall > 0.0 and b.py < b.floor:
                b.py = b.floor
                b.vy *= -0.35
                b.vx *= 0.6
            b.vx *= f_damp
            if b.fall == 0.0:
                b.vy *= f_damp
            b.r += b.grow * k * dt
            b.turn += b.spin * dt
            if b.age < b.life and b.r > 0.0:
                alive_bits.append(b)
        self._bits = alive_bits

        alive_arcs: list[_Arc] = []
        for a in self._arcs:
            a.age += dt
            if a.age < a.life:
                if drift.x != 0.0 or drift.y != 0.0:
                    a.pts = [(x + drift.x * dt, y + drift.y * dt) for x, y in a.pts]
                alive_arcs.append(a)
        self._arcs = alive_arcs

        if drift.x != 0.0 or drift.y != 0.0:
            for tr in self._trail:
                tr[0] += drift.x * dt
                tr[1] += drift.y * dt
        self._trail = [tr for tr in self._trail if self._clock - tr[2] <= 0.34]

        if power is Power.NONE or quiet:
            return

        last_x, last_y = (self._trail[-1][0], self._trail[-1][1]) if self._trail else (feet.x, feet.y)
        dx = feet.x - last_x
        dy = feet.y - last_y
        dist = math.hypot(dx, dy)
        speed = dist / max(dt, 0.001) / max(k, 1e-4)
        fast = act is Act.RUN or (act in (Act.DRAG, Act.WALK) and speed > 170.0)
        self._trail.append([feet.x, feet.y, self._clock, fast])
        body_x, body_y = feet.x, feet.y + 30.0 * k

        if fast and power is not Power.LIGHTNING and dist < 600.0:
            div = 3.2 if power is Power.FIRE else (4.5 if power is Power.SHADOW else 6.0)
            self._owed += min(16.0, dist / max(k, 1e-4) / div + 0.25)
            while self._owed >= 1.0:
                self._owed -= 1.0
                u = self._r(0.0, 1.0)
                atx = last_x + dx * u + self._r(-9.0, 9.0) * k
                aty = last_y + dy * u + self._r(8.0, 48.0) * k
                if power is Power.FIRE:
                    self._flame(atx, aty, k, main, second)
                elif power is Power.ICE:
                    if self._r(0.0, 1.0) < 0.55:
                        self._bits.append(_Bit(
                            atx, aty, self._r(-20.0, 20.0) * k, self._r(-25.0, 15.0) * k,
                            self._r(0.6, 1.1), self._r(3.0, 6.5) * k, -1.0,
                            self._r(0.0, 3.0), self._r(-2.0, 2.0), GLOW_FLAKE, main,
                        ))
                    else:
                        self._bits.append(_Bit(
                            atx, feet.y + self._r(-2.0, 5.0) * k, 0.0, 0.0,
                            0.9, self._r(4.0, 8.0) * k, -4.0, 0.0, 0.0,
                            GLOW_SMOKE, self._c("EAF8FF", 0.55),
                        ))
                elif power is Power.QUAKE:
                    if self._r(0.0, 1.0) < 0.35:
                        self._rock(
                            atx, feet.y + 3.0 * k, k,
                            self._r(-60.0, 60.0) * k, self._r(60.0, 150.0) * k,
                            feet.y + self._r(-6.0, 4.0) * k,
                        )
                    else:
                        self._bits.append(_Bit(
                            atx, feet.y + self._r(0.0, 6.0) * k,
                            self._r(-14.0, 14.0) * k, self._r(5.0, 24.0) * k,
                            0.55, self._r(4.0, 8.0) * k, 12.0, 0.0, 0.0,
                            GLOW_SMOKE, self._c("CBB79C", 0.5),
                        ))
                elif power is Power.SHADOW:
                    self._smoke(atx, aty, k, main, second)
                elif power is Power.STARS:
                    self._bits.append(_Bit(
                        atx, aty, self._r(-18.0, 18.0) * k, self._r(-18.0, 18.0) * k,
                        self._r(0.5, 1.0), self._r(6.0, 13.0) * k, -7.0,
                        self._r(-0.4, 0.4), self._r(-1.0, 1.0), GLOW_STAR,
                        main if self._r(0.0, 1.0) < 0.65 else second,
                    ))

        if self._clock - self._strand_at > 0.045:
            self._strand_at = self._clock
            self._strands = [[self._r(-1.0, 1.0) for _ in range(64)] for _ in range(4)]

        if cue in (Act.LEFT_PAW, Act.RIGHT_PAW, Act.BOTH_PAWS):
            self._burst(paw.x, paw.y, k, main, second, 1.5 if cue is Act.BOTH_PAWS else 1.0, feet.y)
        if cue in (Act.MEOW, Act.FALL):
            self._burst(body_x, body_y, k, main, second, 1.3, feet.y)

        if act in (Act.IDLE, Act.SIT) and self._clock > self._next_idle:
            self._next_idle = self._clock + self._r(0.35, 1.1)
            side = 1.0 if random.random() < 0.5 else -1.0
            atx = body_x + side * self._r(16.0, 34.0) * k
            aty = body_y + self._r(-18.0, 26.0) * k
            if power is Power.LIGHTNING:
                self._arc(
                    atx, aty, atx + side * self._r(8.0, 20.0) * k, aty + self._r(-20.0, 20.0) * k,
                    1.0 * k, 0.16, main if random.random() < 0.5 else second, k,
                )
            elif power is Power.FIRE:
                self._flame(atx, aty, k * 0.7, main, second)
            elif power is Power.ICE:
                self._bits.append(_Bit(
                    atx, aty + 26.0 * k, self._r(-6.0, 6.0) * k, -22.0 * k,
                    1.6, 4.0 * k, -1.5, 0.0, 1.0, GLOW_FLAKE, main,
                ))
            elif power is Power.SHADOW:
                self._smoke(atx, feet.y + 6.0 * k, k * 0.8, main, second)
            elif power is Power.STARS:
                self._bits.append(_Bit(atx, aty, 0.0, 9.0 * k, 0.9, 9.0 * k, -5.0, 0.0, 0.8, GLOW_STAR, main))

    def _flame(self, px: float, py: float, k: float, a, b) -> None:
        self._bits.append(_Bit(
            px, py, self._r(-14.0, 14.0) * k, self._r(28.0, 85.0) * k,
            self._r(0.3, 0.62), self._r(9.0, 17.0) * k, -20.0, 0.0, 0.0,
            GLOW_FLAME, a if self._r(0.0, 1.0) < 0.6 else b,
        ))

    def _smoke(self, px: float, py: float, k: float, a, b) -> None:
        c = b if self._r(0.0, 1.0) < 0.7 else a
        self._bits.append(_Bit(
            px, py, self._r(-16.0, 16.0) * k, self._r(2.0, 26.0) * k,
            self._r(0.5, 0.95), self._r(9.0, 16.0) * k, 12.0,
            self._r(0.0, 6.0), self._r(-2.0, 2.0), GLOW_SMOKE, (c[0], c[1], c[2], 0.55),
        ))

    def _rock(self, px: float, py: float, k: float, vx: float, vy: float, floor: float) -> None:
        self._bits.append(_Bit(
            px, py, vx, vy, self._r(0.55, 0.9), self._r(4.0, 8.0) * k, -1.0,
            self._r(0.0, 6.0), self._r(-9.0, 9.0), GLOW_ROCK, self._c("8B7B6B"),
            fall=620.0, floor=floor,
        ))

    def _arc(self, ax: float, ay: float, bx: float, by: float, w: float, life: float, c, k: float) -> None:
        n = 7
        dx = bx - ax
        dy = by - ay
        l = max(math.hypot(dx, dy), 1.0)
        pts = []
        for i in range(n + 1):
            u = i / n
            j = 0.0 if (i == 0 or i == n) else self._r(-1.0, 1.0) * min(9.0 * k, l * 0.2)
            pts.append((ax + dx * u - dy / l * j, ay + dy * u + dx / l * j))
        self._arcs.append(_Arc(pts, life, w, c))

    def _burst(self, px: float, py: float, k: float, a, b, big: float, floor: float) -> None:
        def around(n: int):
            off = self._r(0.0, 6.0)
            for i in range(n):
                yield off + i / n * TAU + self._r(-0.2, 0.2), i

        kind = self._kind
        if kind is Power.LIGHTNING:
            for g, i in around(int(7 * big)):
                l = self._r(26.0, 52.0) * k * big
                self._arc(px, py, px + math.cos(g) * l, py + math.sin(g) * l * 0.75, 1.5 * k, self._r(0.14, 0.3), a if i % 2 == 0 else b, k)
            self._bits.append(_Bit(px, py, 0.0, 0.0, 0.22, 6.0 * k, 130.0 * big, 0.0, 0.0, GLOW_RING, a))
        elif kind is Power.FIRE:
            for g, _ in around(int(16 * big)):
                self._flame(px, py, k, a, b)
                self._bits[-1].vx = math.cos(g) * self._r(50.0, 130.0) * k * big
                self._bits[-1].vy = math.sin(g) * self._r(30.0, 80.0) * k * big + 35.0 * k
        elif kind is Power.ICE:
            for g, _ in around(int(8 * big)):
                l = self._r(16.0, 30.0) * k * big
                self._arcs.append(_Arc([(px, py), (px + math.cos(g) * l, py + math.sin(g) * l * 0.7)], 0.4, 2.6 * k, a))
            for g, _ in around(int(8 * big)):
                self._bits.append(_Bit(
                    px, py, math.cos(g) * self._r(40.0, 110.0) * k, math.sin(g) * self._r(30.0, 80.0) * k + 20.0 * k,
                    0.75, self._r(4.0, 7.0) * k, -3.0, 0.0, self._r(-4.0, 4.0), GLOW_FLAKE, a,
                ))
        elif kind is Power.QUAKE:
            for i in range(2):
                self._bits.append(_Bit(
                    px, py, 0.0, 0.0, 0.42 + i * 0.14, (4.0 - i * 2.0) * k + 1.0,
                    (120.0 - i * 35.0) * big, 0.0, 0.0, GLOW_RING, a if i == 0 else b,
                ))
            for g, _ in around(int(9 * big)):
                self._rock(px, py, k, math.cos(g) * self._r(50.0, 130.0) * k, self._r(110.0, 230.0) * k * big, floor + self._r(-10.0, 4.0) * k)
        elif kind is Power.SHADOW:
            for g, _ in around(int(12 * big)):
                self._smoke(px, py, k, a, b)
                self._bits[-1].vx = math.cos(g) * self._r(40.0, 100.0) * k * big
                self._bits[-1].vy = math.sin(g) * self._r(25.0, 60.0) * k * big
        elif kind is Power.STARS:
            for g, i in around(int(12 * big)):
                self._bits.append(_Bit(
                    px, py, math.cos(g) * self._r(60.0, 150.0) * k * big, math.sin(g) * self._r(50.0, 110.0) * k * big,
                    self._r(0.45, 0.8), self._r(8.0, 15.0) * k, -9.0, self._r(-0.5, 0.5), self._r(-2.0, 2.0),
                    GLOW_STAR, b if i % 3 == 0 else a,
                ))

    def sparks(self, s: Style, k: float) -> list[float]:
        """Returns flat float list: N * 12 floats (ab4, color4, shape4)."""
        out: list[float] = []
        cores: list[float] = []
        main = self._c(s.accent)
        second = self._c(s.accessory_color)

        def seg(ax: float, ay: float, bx: float, by: float, ra: float, rb: float, c, kind: float, turn: float = 0.0) -> None:
            out.extend((ax, ay, bx, by, c[0], c[1], c[2], c[3], ra, rb, kind, turn))
            if kind == GLOW_BOLT:
                cores.extend((ax, ay, bx, by, c[0], c[1], c[2], c[3], ra, rb, GLOW_CORE, turn))

        if self._kind is Power.LIGHTNING and len(self._trail) > 2 and len(self._strands) == 4:
            path: list[tuple[float, float, float]] = []
            carry = 0.0
            gap = 13.0 * k
            for i in range(len(self._trail) - 1, 0, -1):
                if not self._trail[i][3]:
                    continue
                ax, ay, t_i, _ = self._trail[i]
                bx, by = self._trail[i - 1][0], self._trail[i - 1][1]
                l = math.hypot(bx - ax, by - ay)
                if l <= 0.01 or l >= 900.0:
                    continue
                while carry <= l and len(path) < 62:
                    u = carry / l
                    path.append((ax + (bx - ax) * u, ay + (by - ay) * u, self._clock - t_i))
                    carry += gap
                carry -= l

            if len(path) > 1:
                strands = self._strands
                for n, high in enumerate((50.0, 34.0, 20.0, 8.0)):
                    def at(idx: int) -> tuple[float, float]:
                        j = strands[n][idx]
                        o_s = min(1.0, idx / 3.0)
                        return (
                            path[idx][0] + strands[(n + 1) % 4][idx] * 6.0 * k * o_s,
                            path[idx][1] + (high + j * 11.0 * o_s) * k,
                        )
                    c_base = main if n % 2 == 0 else second
                    w_base = 3.0 if n == 1 else 2.0
                    for i in range(len(path) - 1):
                        f = max(0.0, 1.0 - path[i][2] / 0.34)
                        g = max(0.0, 1.0 - path[i + 1][2] / 0.34)
                        if f <= 0.02:
                            break
                        c = (c_base[0], c_base[1], c_base[2], min(1.0, f * 1.6))
                        p0 = at(i)
                        p1 = at(i + 1)
                        seg(p0[0], p0[1], p1[0], p1[1], w_base * k * f, w_base * k * g, c, GLOW_BOLT)
                        if i > 1 and abs(strands[(n + 2) % 4][i]) > 0.86:
                            seg(
                                p0[0], p0[1],
                                p0[0] + strands[n][i + 1] * 18.0 * k,
                                p0[1] + strands[(n + 3) % 4][i] * 20.0 * k,
                                1.1 * k * f, 0.3 * k, c, GLOW_BOLT,
                            )

        for b in self._bits:
            u = b.age / b.life
            a_scale = min(1.0, (1.0 - u) * (1.2 if b.kind == GLOW_SMOKE else 2.2))
            c = (b.color[0], b.color[1], b.color[2], b.color[3] * a_scale)
            seg(b.px, b.py, b.px, b.py, b.r, b.r, c, b.kind, b.turn)

        for a in self._arcs:
            f = 1.0 - a.age / a.life
            c = (a.color[0], a.color[1], a.color[2], min(1.0, f * 1.8))
            n_seg = len(a.pts) - 1
            if n_seg > 0:
                for i in range(n_seg):
                    p0, p1 = a.pts[i], a.pts[i + 1]
                    seg(p0[0], p0[1], p1[0], p1[1], a.w * (1.0 - i / n_seg * 0.8), a.w * (1.0 - (i + 1) / n_seg * 0.8), c, GLOW_BOLT)

        out.extend(cores)
        return out
