"""Follower state machine — decides where the character stands and how it reacts to mouse input."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Optional

from .maths import PI, TAU, V2, wrap_angle
from .pose import Act, Animator
from .rig import project_ground
from .toys import Plaything


@dataclass
class MouseSample:
    p: V2 = field(default_factory=V2)
    left: bool = False
    right: bool = False
    other: bool = False
    left_clicks: int = 0
    right_clicks: int = 0
    other_clicks: int = 0
    scroll: float = 0.0
    volume: Optional[float] = None
    busy: bool = False
    small: bool = False
    typed: bool = False  # a key was pressed since the last frame


class Follower:
    """Decides what the cat does and where it stands. Position is the cat's feet in points (Y-up)."""

    def __init__(self) -> None:
        self.anim: Animator = Animator()
        self.pos: V2 = V2(400.0, 400.0)
        self.size: float = 1.0
        self.allow_sleep: bool = True
        self.toy: Plaything = Plaything.NONE  # what it plays with when nothing happens
        self.calm: float = 0.0  # no mouse and no keyboard
        self._play_from: float = 12.0
        self._play_for: float = 15.0
        self.shrink: float = 1.0
        self.idle: float = 0.0
        self.gap: float = 0.0
        self.cue: Optional[Act] = None

        self._last: Optional[V2] = None
        self._trail: Optional[V2] = None
        self._velocity: float = 0.0
        self._wanted: float = -2.3
        self._down_at: Optional[V2] = None
        self._dragging: bool = False
        self._scroll_idle: float = 9.0
        self._reversals: list[tuple[float, float]] = []
        self._dir_x: float = 0.0
        self._run_x: float = 0.0
        self._run_start: float = 0.0
        self._clock: float = 0.0
        self._cooldown: float = 0.0
        self._next_stretch: float = 14.0

    def step(self, dt: float, m: MouseSample) -> None:
        if dt <= 0.0:
            dt = 1.0 / 60.0
        self._clock += dt
        self._cooldown -= dt
        self.cue = None

        frm = self._last if self._last is not None else m.p
        self._last = V2(m.p.x, m.p.y)
        dx = m.p.x - frm.x
        moved = math.hypot(dx, m.p.y - frm.y)
        was_idle = self.idle
        if moved > 0.5 or (m.left_clicks + m.right_clicks + m.other_clicks) > 0 or m.scroll != 0.0:
            self.idle = 0.0
        else:
            self.idle += dt
        if self.idle < was_idle:
            self._next_stretch = random.uniform(12.0, 17.0)
        if self.idle == 0.0 or m.typed:
            if self.calm > 0.0:
                self._play_from = random.uniform(11.0, 14.0)
                self._play_for = random.uniform(14.0, 20.0)
            self.calm = 0.0
        else:
            self.calm += dt

        self.shrink += ((0.62 if m.small else 1.0) - self.shrink) * (1.0 - math.exp(-12.0 * dt))
        k = self.size * self.shrink
        act = self.anim.act

        # Shake detection: quick left-right reversals
        if dx != 0.0:
            if dx * self._dir_x < 0.0:
                if abs(self._run_x) > 14.0 and (self._clock - self._run_start) < 0.6:
                    self._reversals.append((self._clock, abs(self._run_x) / max(0.01, self._clock - self._run_start)))
                self._run_x = 0.0
                self._run_start = self._clock
            if self._run_x == 0.0:
                self._run_start = self._clock - dt
            self._run_x += dx
            self._dir_x = dx

        self._reversals = [r for r in self._reversals if self._clock - r[0] <= 1.3]
        shake: Optional[Act] = None
        if len(self._reversals) >= 5 and self._cooldown <= 0.0 and not m.left:
            avg_v = sum(r[1] for r in self._reversals) / len(self._reversals)
            shake = Act.FALL if avg_v > 1100.0 else Act.PURR
            self._reversals.clear()
            self._cooldown = 3.0

        # Heading & leash
        reach = 33.0
        to_x = m.p.x - self.pos.x
        to_y = m.p.y - self.pos.y
        dist = math.hypot(to_x, to_y)

        tail = self._trail if self._trail is not None else V2(m.p.x, m.p.y)
        pull_x = m.p.x - tail.x
        pull_y = m.p.y - tail.y
        leash = math.hypot(pull_x, pull_y)
        reach_leash = 12.0 * k
        self._trail = tail
        if leash > reach_leash:
            self._trail = V2(m.p.x - pull_x / leash * reach_leash, m.p.y - pull_y / leash * reach_leash)
            self._wanted = math.atan2(pull_y / 0.62, pull_x)
        elif self.idle > 0.35 and not m.left and act not in (Act.FALL, Act.PURR):
            self._wanted = -2.35 if math.cos(self._wanted) <= 0.0 else -0.8

        locked = act in (Act.FALL, Act.PURR) and not self.anim.finished
        if not locked:
            turn = wrap_angle(self._wanted - self.anim.heading)
            if abs(turn) > 2.2 and math.sin(self._wanted) < 0.4 and math.sin(self.anim.heading + turn * 0.5) > 0.1:
                turn -= TAU if turn > 0.0 else -TAU
            max_turn = dt * 15.0
            now_turn = max(-max_turn, min(max_turn, turn * (1.0 - math.exp(-18.0 * dt))))
            self.anim.heading = wrap_angle(self.anim.heading + now_turn)
            self.anim.turn_rate += (now_turn / dt - self.anim.turn_rate) * (1.0 - math.exp(-20.0 * dt))
        else:
            self.anim.turn_rate = 0.0

        g = project_ground(math.cos(self.anim.heading) * reach, math.sin(self.anim.heading) * reach)
        qx = g.x * k
        qy = g.y * k - 1.0
        goal_x = m.p.x - qx
        goal_y = m.p.y - qy
        ex = goal_x - self.pos.x
        ey = goal_y - self.pos.y
        err = math.hypot(ex, ey)
        self.gap = dist
        speed = 0.0
        # Busy spinning or purring: stay put, but glide along if the pointer leaves.
        pull_in = max(0.0, 1.0 - 90.0 / max(err, 1.0)) if locked else 1.0
        if pull_in > 0.0:
            f = (1.0 - math.exp(-(22.0 if m.left else 11.0) * dt)) * pull_in
            self.pos.x += ex * f
            self.pos.y += ey * f
            speed = err * f / dt

        unit = speed / max(k, 1e-4)
        push = (unit - self._velocity) * (1.0 - math.exp(-9.0 * dt))
        self._velocity += push
        self.anim.push = max(-1.0, min(1.0, (push / dt) / 2200.0))

        # Action selection (priority order)
        self.anim.held = m.left or m.right or m.other
        if m.left_clicks > 0:
            self._down_at = V2(m.p.x, m.p.y)
        if not m.left:
            self._down_at = None
            self._dragging = False
        elif self._down_at is not None and math.hypot(m.p.x - self._down_at.x, m.p.y - self._down_at.y) > 6.0:
            self._dragging = True

        self._scroll_idle = 0.0 if m.scroll != 0.0 else self._scroll_idle + dt
        moving = unit > 26.0 or err > 9.0 * k

        if shake is not None:
            if shake is Act.FALL:
                self.anim.heading = -2.75 if math.cos(self.anim.heading) <= 0.0 else -0.4
                self._wanted = self.anim.heading
            self.anim.play(shake, restart=True)
            self.cue = shake
        elif m.left_clicks > 0:
            self.anim.play(Act.LEFT_PAW, restart=True)
            self.cue = Act.LEFT_PAW
        elif m.right_clicks > 0:
            self.anim.play(Act.RIGHT_PAW, restart=True)
            self.cue = Act.RIGHT_PAW
        elif m.other_clicks > 0:
            self.anim.play(Act.BOTH_PAWS, restart=True)
            self.cue = Act.BOTH_PAWS
        elif self._dragging:
            self.anim.play(Act.DRAG)
        elif m.volume is not None:
            self.anim.loudness = m.volume
            again = act is Act.MEOW
            self.anim.play(Act.MEOW, restart=True)
            self.cue = Act.MEOW
            if again:
                self.anim.step(0.13)
        elif act.duration is not None and not self.anim.finished and not (moving and act in (Act.STRETCH, Act.WAKE) and dist > 70.0 * k):
            pass
        elif self._scroll_idle < 0.32 and (abs(m.scroll) > 0.0 or act is Act.ROLL):
            if act is not Act.ROLL:
                self.cue = Act.ROLL
            self.anim.play(Act.ROLL)
        elif moving:
            if act is Act.SLEEP and self.anim.t > 3.0 and dist < 90.0 * k:
                self.anim.play(Act.WAKE)
            else:
                self.anim.play(Act.RUN if unit > (190.0 if act is Act.RUN else 260.0) else Act.WALK)
        elif m.busy:
            self.anim.play(Act.LOADING)
        elif act is Act.SLEEP and self.idle < 0.1:
            self.anim.play(Act.WAKE)
        elif self.idle > (40.0 if self.toy is Plaything.NONE else 80.0) and self.allow_sleep:
            self.anim.play(Act.SLEEP)
        elif self.toy is not Plaything.NONE and self.calm > self._play_from:
            self.anim.toys = self.toy
            if self.calm < self._play_from + self._play_for:
                self.anim.play(Act.PLAY)
            else:
                self._play_from = self.calm + random.uniform(8.0, 14.0)
                self._play_for = random.uniform(14.0, 20.0)
                self.anim.play(Act.SIT)
        elif self.idle > 6.0:
            if self.idle > self._next_stretch:
                self._next_stretch = self.idle + random.uniform(14.0, 24.0)
                self.anim.play(Act.STRETCH, restart=True)
            else:
                self.anim.play(Act.SIT)
        else:
            self.anim.play(Act.IDLE)

        self.anim.gait = (
            min(3.4, max(2.0, unit / 120.0)) if self.anim.act is Act.RUN
            else min(2.6, max(1.1, unit / 55.0))
        )
        if m.scroll != 0.0:
            self.anim.roll_speed = max(4.0, min(16.0, abs(m.scroll) * 1.1 + 4.0)) * (-1.0 if m.scroll > 0.0 else 1.0)
        self.anim.step(dt)

    def jump(self, p: V2) -> None:
        self.pos = V2(p.x, p.y)
        self._last = V2(p.x, p.y)
