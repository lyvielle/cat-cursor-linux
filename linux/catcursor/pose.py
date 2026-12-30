"""Animation acts, spring-driven 3D pose state, and Animator state machine."""

from __future__ import annotations

import math
import random
from enum import Enum
from typing import Optional

from .maths import PI, TAU, V3, clamp01, frac, smooth, wrap_angle
from .style import Animal
from .toys import Plaything


class Act(str, Enum):
    IDLE = "idle"
    WALK = "walk"
    RUN = "run"
    SIT = "sit"
    LOADING = "loading"
    SLEEP = "sleep"
    WAKE = "wake"
    LEFT_PAW = "leftPaw"
    RIGHT_PAW = "rightPaw"
    BOTH_PAWS = "bothPaws"
    DRAG = "drag"
    FALL = "fall"
    PURR = "purr"
    STRETCH = "stretch"
    MEOW = "meow"
    ROLL = "roll"
    PLAY = "play"

    @property
    def label(self) -> str:
        from .lang import L

        return L(f"move.{self.value}")

    @property
    def duration(self) -> Optional[float]:
        return {
            Act.LEFT_PAW: 0.42,
            Act.RIGHT_PAW: 0.42,
            Act.BOTH_PAWS: 0.5,
            Act.FALL: 2.6,
            Act.PURR: 2.0,
            Act.STRETCH: 1.3,
            Act.WAKE: 0.9,
            Act.MEOW: 1.1,
        }.get(self, None)


ACT_LIST = list(Act)


class EyeMode(Enum):
    OPEN = 0.0
    HAPPY = 1.0
    CLOSED = 2.0
    DIZZY = 3.0


# Flat 42-float layout for ultra-fast spring integration
# 0..2: hip, 3..5: chest, 6..8: head, 9..11: fl, 12..14: fr, 15..17: hl, 18..20: hr, 21..23: tail_base
# 24: head_yaw, 25: head_pitch, 26: head_roll, 27: ear_back
# 28: tail_up, 29: tail_curl, 30: tail_side, 31: tail_side_curl
# 32: roll_x, 33: roll_y, 34: lift, 35: hip_r, 36: chest_r
# 37: eye_open, 38: mouth, 39: tuck, 40: squash, 41: tail_wave

_DEFAULT_POSE = [
    -17.0, 0.0, 33.0,    # hip
    11.0, 0.0, 34.0,     # chest
    23.0, 0.0, 58.0,     # head
    13.0, 7.0, 5.0,      # fl
    13.0, -7.0, 5.0,     # fr
    -20.0, 7.5, 5.0,     # hl
    -20.0, -7.5, 5.0,    # hr
    -11.0, 0.0, 7.0,     # tail_base
    0.0, 0.24, 0.0, 0.0,             # head_yaw, head_pitch, head_roll, ear_back
    0.98, 0.135, 0.0, 0.0,           # tail_up, tail_curl, tail_side, tail_side_curl
    0.0, 0.0, 0.0, 14.5, 13.5,       # roll_x, roll_y, lift, hip_r, chest_r
    1.0, 0.0, 0.0, 0.0, 0.1,         # eye_open, mouth, tuck, squash, tail_wave
]

_SPRING_SPEED = [
    1.0, 1.0, 1.0,       # hip
    1.0, 1.0, 1.0,       # chest
    0.82, 0.82, 0.82,    # head
    1.5, 1.5, 1.5,       # fl
    1.5, 1.5, 1.5,       # fr
    1.5, 1.5, 1.5,       # hl
    1.5, 1.5, 1.5,       # hr
    1.0, 1.0, 1.0,       # tail_base
    0.8, 0.8, 0.7, 0.95,
    0.55, 0.42, 0.5, 0.4,
    0.8, 0.8, 1.0, 1.0, 1.0,
    2.0, 1.4, 1.2, 0.9, 0.6,
]

_SPRING_CALM = [
    0.68, 0.68, 0.68,    # hip
    0.68, 0.68, 0.68,    # chest
    0.55, 0.55, 0.55,    # head
    1.0, 1.0, 1.0,       # fl
    1.0, 1.0, 1.0,       # fr
    1.0, 1.0, 1.0,       # hl
    1.0, 1.0, 1.0,       # hr
    1.0, 1.0, 1.0,       # tail_base
    0.6, 0.5, 0.5, 0.35,
    0.75, 0.7, 0.5, 0.55,
    0.8, 1.0, 0.8, 0.6, 0.6,
    1.0, 0.7, 1.0, 0.34, 1.0,
]


class Pose:
    __slots__ = ("v",)

    def __init__(self, vals: Optional[list[float]] = None) -> None:
        self.v: list[float] = list(_DEFAULT_POSE) if vals is None else list(vals)

    @classmethod
    def still(cls) -> Pose:
        return cls([0.0] * 42)

    def copy(self) -> Pose:
        return Pose(self.v)

    @property
    def hip(self) -> V3:
        v = self.v
        return V3(v[0], v[1], v[2])

    @hip.setter
    def hip(self, p: V3) -> None:
        self.v[0], self.v[1], self.v[2] = p.x, p.y, p.z

    @property
    def chest(self) -> V3:
        v = self.v
        return V3(v[3], v[4], v[5])

    @chest.setter
    def chest(self, p: V3) -> None:
        self.v[3], self.v[4], self.v[5] = p.x, p.y, p.z

    @property
    def head(self) -> V3:
        v = self.v
        return V3(v[6], v[7], v[8])

    @head.setter
    def head(self, p: V3) -> None:
        self.v[6], self.v[7], self.v[8] = p.x, p.y, p.z

    @property
    def fl(self) -> V3:
        v = self.v
        return V3(v[9], v[10], v[11])

    @fl.setter
    def fl(self, p: V3) -> None:
        self.v[9], self.v[10], self.v[11] = p.x, p.y, p.z

    @property
    def fr(self) -> V3:
        v = self.v
        return V3(v[12], v[13], v[14])

    @fr.setter
    def fr(self, p: V3) -> None:
        self.v[12], self.v[13], self.v[14] = p.x, p.y, p.z

    @property
    def hl(self) -> V3:
        v = self.v
        return V3(v[15], v[16], v[17])

    @hl.setter
    def hl(self, p: V3) -> None:
        self.v[15], self.v[16], self.v[17] = p.x, p.y, p.z

    @property
    def hr(self) -> V3:
        v = self.v
        return V3(v[18], v[19], v[20])

    @hr.setter
    def hr(self, p: V3) -> None:
        self.v[18], self.v[19], self.v[20] = p.x, p.y, p.z

    @property
    def tail_base(self) -> V3:
        v = self.v
        return V3(v[21], v[22], v[23])

    @tail_base.setter
    def tail_base(self, p: V3) -> None:
        self.v[21], self.v[22], self.v[23] = p.x, p.y, p.z

    @property
    def head_yaw(self) -> float: return self.v[24]
    @head_yaw.setter
    def head_yaw(self, x: float) -> None: self.v[24] = x

    @property
    def head_pitch(self) -> float: return self.v[25]
    @head_pitch.setter
    def head_pitch(self, x: float) -> None: self.v[25] = x

    @property
    def head_roll(self) -> float: return self.v[26]
    @head_roll.setter
    def head_roll(self, x: float) -> None: self.v[26] = x

    @property
    def ear_back(self) -> float: return self.v[27]
    @ear_back.setter
    def ear_back(self, x: float) -> None: self.v[27] = x

    @property
    def tail_up(self) -> float: return self.v[28]
    @tail_up.setter
    def tail_up(self, x: float) -> None: self.v[28] = x

    @property
    def tail_curl(self) -> float: return self.v[29]
    @tail_curl.setter
    def tail_curl(self, x: float) -> None: self.v[29] = x

    @property
    def tail_side(self) -> float: return self.v[30]
    @tail_side.setter
    def tail_side(self, x: float) -> None: self.v[30] = x

    @property
    def tail_side_curl(self) -> float: return self.v[31]
    @tail_side_curl.setter
    def tail_side_curl(self, x: float) -> None: self.v[31] = x

    @property
    def roll_x(self) -> float: return self.v[32]
    @roll_x.setter
    def roll_x(self, x: float) -> None: self.v[32] = x

    @property
    def roll_y(self) -> float: return self.v[33]
    @roll_y.setter
    def roll_y(self, x: float) -> None: self.v[33] = x

    @property
    def lift(self) -> float: return self.v[34]
    @lift.setter
    def lift(self, x: float) -> None: self.v[34] = x

    @property
    def hip_r(self) -> float: return self.v[35]
    @hip_r.setter
    def hip_r(self, x: float) -> None: self.v[35] = x

    @property
    def chest_r(self) -> float: return self.v[36]
    @chest_r.setter
    def chest_r(self, x: float) -> None: self.v[36] = x

    @property
    def eye_open(self) -> float: return self.v[37]
    @eye_open.setter
    def eye_open(self, x: float) -> None: self.v[37] = x

    @property
    def mouth(self) -> float: return self.v[38]
    @mouth.setter
    def mouth(self, x: float) -> None: self.v[38] = x

    @property
    def tuck(self) -> float: return self.v[39]
    @tuck.setter
    def tuck(self, x: float) -> None: self.v[39] = x

    @property
    def squash(self) -> float: return self.v[40]
    @squash.setter
    def squash(self, x: float) -> None: self.v[40] = x

    @property
    def tail_wave(self) -> float: return self.v[41]
    @tail_wave.setter
    def tail_wave(self, x: float) -> None: self.v[41] = x

    @staticmethod
    def spring(a: Pose, v: Pose, goal: Pose, rate: float, dt: float) -> None:
        steps = max(1, math.ceil(dt * 240.0))
        h = dt / steps
        x = a.v
        u = v.v
        g = goal.v
        s = _SPRING_SPEED
        c = _SPRING_CALM
        for i in range(42):
            w = rate * s[i]
            wwh = w * w * h
            denom = 1.0 + 2.0 * c[i] * w * h
            xi = x[i]
            ui = u[i]
            gi = g[i]
            for _ in range(steps):
                ui = (ui + wwh * (gi - xi)) / denom
                xi += ui * h
            x[i] = xi
            u[i] = ui


class Animator:
    def __init__(self) -> None:
        self.act: Act = Act.IDLE
        self.t: float = 0.0
        self.time: float = 0.0
        self.pose: Pose = Pose()
        self._motion: Pose = Pose.still()
        self.turn_rate: float = 0.0
        self.push: float = 0.0
        self.heading: float = -2.3
        self.animal: Animal = Animal.CAT  # a duck moves in its own way
        self.phase: float = 0.0
        self.gait: float = 1.3
        self.held: bool = False
        self.roll_angle: float = 0.0
        self.roll_speed: float = 5.0
        self.loudness: float = 0.7
        self.wind: float = 0.0
        self._blink_at: float = 2.0
        self._twitch_at: float = 3.0
        self.toys: Plaything = Plaything.YARN  # what it may play with
        self.toy: Plaything = Plaything.YARN  # the toy in use
        self.toy_time: float = 0.0
        self.toy_show: float = 0.0  # it pops in, and shrinks away when play stops

    @property
    def finished(self) -> bool:
        d = self.act.duration
        return d is not None and self.t >= d

    def play(self, a: Act, restart: bool = False) -> None:
        if a is self.act and not restart:
            return
        old = self.act
        if (old is Act.RUN and a in (Act.IDLE, Act.WALK)) or old is Act.ROLL:
            self._motion.squash -= 2.6
        elif a is Act.RUN:
            self._motion.squash -= 1.6
        elif a in (Act.SIT, Act.SLEEP):
            self._motion.squash -= 1.4
        elif a in (Act.MEOW, Act.PURR):
            self._motion.squash += 1.8
        elif a is Act.BOTH_PAWS:
            self._motion.squash += 2.4
        elif a in (Act.STRETCH, Act.WAKE):
            self._motion.squash += 1.0
        self.act = a
        self.t = 0.0
        if a is Act.PLAY:
            self.toy = self.toys.pick
        if a is Act.ROLL:
            self.roll_angle = 0.0

    def snap(self) -> None:
        self.pose = self._target()
        self._motion = Pose.still()

    def seek(self, x: float) -> None:
        self.t = x
        self.toy_time = x
        self.toy_show = 1.0 if self.act is Act.PLAY else 0.0
        self.time = x
        self.phase = x * self.gait
        self.roll_angle = x * self.roll_speed
        self.wind = 1.0 if self.act is Act.RUN else (0.45 if self.act is Act.WALK else 0.0)
        self.snap()

    def step(self, dt: float) -> None:
        self.time += dt
        want_wind = (
            1.0 if self.act is Act.RUN
            else (0.45 if self.act in (Act.WALK, Act.DRAG)
                  else (0.7 if self.act is Act.FALL else 0.0))
        )
        self.wind += (want_wind - self.wind) * (1.0 - math.exp(-7.0 * dt))
        d = self.act.duration
        # A paw stays down as long as the button does; a duck pecks once
        if self.held and self.animal is not Animal.DUCK and self.act in (Act.LEFT_PAW, Act.RIGHT_PAW, Act.BOTH_PAWS) and self.t > 0.16:
            self.t = 0.16
        else:
            self.t += dt
        if d is not None and self.t > d:
            self.t = d
        playing = self.act is Act.PLAY
        if playing:
            self.toy_time = self.t
        self.toy_show += ((1.0 if playing else 0.0) - self.toy_show) * (1.0 - math.exp(-(9.0 if playing else 16.0) * dt))
        self.phase = frac(self.phase + self.gait * dt)
        if self.act is Act.ROLL:
            self.roll_angle += self.roll_speed * dt
        if self.time > self._blink_at + 0.16:
            self._blink_at = self.time + random.uniform(1.8, 4.5)
        if self.time > self._twitch_at + 0.25:
            self._twitch_at = self.time + random.uniform(2.5, 6.0)

        if self.act in (Act.LEFT_PAW, Act.RIGHT_PAW, Act.BOTH_PAWS):
            rate = 46.0
        elif self.act in (Act.WALK, Act.RUN, Act.DRAG, Act.ROLL):
            rate = 34.0
        elif self.act in (Act.SLEEP, Act.SIT, Act.LOADING):
            rate = 11.0
        elif self.act is Act.PLAY:
            rate = 24.0
        else:
            rate = 19.0

        if self.act is not Act.ROLL and abs(self.pose.roll_y) > PI:
            self.pose.roll_y = wrap_angle(self.pose.roll_y)
            self._motion.roll_y = 0.0

        goal = self._target()
        keep_roll = self.act is Act.ROLL
        Pose.spring(self.pose, self._motion, goal, rate, min(dt, 0.05))
        if keep_roll:
            self.pose.roll_y = goal.roll_y
            self._motion.roll_y = 0.0

        self.pose.squash = max(-0.22, min(0.2, self.pose.squash))
        self.pose.eye_open = clamp01(self.pose.eye_open)
        self.pose.mouth = max(0.0, self.pose.mouth)
        self.pose.tuck = clamp01(self.pose.tuck)
        self.pose.ear_back = max(-0.15, min(1.0, self.pose.ear_back))
        if self.act is not Act.ROLL:
            self.pose.tail_up = max(-0.35, self.pose.tail_up)
            self.pose.tail_curl = max(-0.12, self.pose.tail_curl)

    @property
    def eyes(self) -> EyeMode:
        if self.act is Act.SLEEP:
            return EyeMode.CLOSED if self.t > 0.8 else EyeMode.OPEN
        if self.act in (Act.PURR, Act.MEOW):
            return EyeMode.HAPPY
        if self.act is Act.PLAY:
            return EyeMode.HAPPY if self.toy.happy(self.t) else EyeMode.OPEN
        if self.act is Act.FALL:
            return EyeMode.DIZZY
        if self.act is Act.WAKE:
            return EyeMode.CLOSED if self.t < 0.55 else EyeMode.OPEN
        if self.act is Act.STRETCH:
            return EyeMode.CLOSED if (0.35 < self.t < 0.95) else EyeMode.OPEN
        return EyeMode.OPEN

    @property
    def spin(self) -> float:
        if self.act is Act.PURR:
            return smooth(self.t / 2.0) * TAU
        if self.act is Act.FALL:
            return smooth(self.t / 0.8) * 2.0 * TAU
        return 0.0

    @property
    def _view_side(self) -> float:
        return 1.0 if math.cos(self.heading) <= 0.0 else -1.0

    @staticmethod
    def _foot(p: float, amp: float, lift: float) -> V3:
        p = frac(p)
        if p < 0.55:
            return V3(amp * (1.0 - 2.0 * p / 0.55), 0.0, 0.0)
        q = (p - 0.55) / 0.45
        return V3(amp * (-1.0 + 2.0 * smooth(q)), 0.0, lift * math.sin(PI * q))

    def _moves(self, p: Pose) -> None:
        act = self.act
        t = self.t
        tm = self.time
        breathe = math.sin(tm * 2.4)

        if act in (Act.IDLE, Act.PURR, Act.MEOW, Act.LEFT_PAW, Act.RIGHT_PAW, Act.BOTH_PAWS):
            p.v[8] += breathe * 0.7
            p.v[5] += breathe * 0.4
            p.tail_up += math.sin(tm * 1.7) * 0.14
            p.tail_curl += math.sin(tm * 1.7 - 0.9) * 0.1
            p.tail_side = math.sin(tm * 1.1) * 0.3
        elif act is Act.WALK:
            self._walk(p)
        elif act is Act.RUN:
            self._run(p)
        elif act is Act.SIT:
            self._sit(p)
        elif act is Act.PLAY:
            self.toy.pose(p, t)
        elif act is Act.LOADING:
            self._sit(p)
            p.head_roll = math.sin(tm * 2.6) * 0.2
            p.v[7] = -math.sin(tm * 2.6) * 2.5
        elif act is Act.SLEEP:
            if t < 0.45:
                self._sit(p)
            else:
                self._loaf(p)
        elif act is Act.WAKE:
            if t < 0.12:
                self._loaf(p)
            elif t < 0.65:
                self._bow(p)
        elif act is Act.STRETCH:
            if t < 1.1:
                self._bow(p)
                p.tail_up += math.sin(tm * 6.0) * 0.1
        elif act is Act.DRAG:
            self._walk(p)
            hl, hr = p.hl, p.hr
            self._bow(p)
            p.hl, p.hr = hl, hr
            p.hip = V3(-13.0, 0.0, 35.0)
            p.chest = V3(15.0, 0.0, 24.0)
            p.head = V3(25.0, 0.0, 41.0)
            p.fl = V3(32.0, 5.0, 7.0)
            p.fr = V3(32.0, -5.0, 7.0)
        elif act is Act.ROLL:
            p.hip = V3(-6.0, 0.0, 21.0)
            p.chest = V3(6.0, 0.0, 23.0)
            p.head = V3(9.0, 0.0, 27.0)
            p.hip_r = 18.5
            p.chest_r = 18.0
            p.fl = V3(12.0, 5.0, 11.0)
            p.fr = V3(12.0, -5.0, 11.0)
            p.hl = V3(3.0, 7.0, 7.0)
            p.hr = V3(3.0, -7.0, 7.0)
            p.head_pitch = -0.7
            p.ear_back = 0.8
            p.tuck = 1.0
            p.tail_base = V3(-13.0, 0.0, -4.0)
            p.tail_up = -1.2
            p.tail_curl = 0.62
            p.tail_wave = 0.0
            p.roll_y = self.roll_angle
        elif act is Act.FALL:
            p.tail_up = 0.5
            if t < 0.8:
                self._run(p)
                p.v[8] += 4.0
            elif t < 2.15:
                k = math.sin(tm * 9.0) * 1.5
                p.roll_x = PI * 0.9
                p.lift = 2.0
                p.hip = V3(-16.0, 0.0, 33.0)
                p.chest = V3(12.0, 0.0, 34.0)
                p.head = V3(34.0, 0.0, 37.0)
                p.head_pitch = -0.85
                p.head_yaw = 0.35 * self._view_side
                p.fl = V3(14.0 + k, 8.0, 1.0)
                p.fr = V3(10.0 - k, -8.0, 1.0)
                p.hl = V3(-20.0 - k, 8.0, 1.0)
                p.hr = V3(-16.0 + k, -8.0, 1.0)
                p.tail_up = 0.0
                p.tail_curl = 0.02
            else:
                self._loaf(p)
                p.v[8] += 8.0

        if act in (Act.LEFT_PAW, Act.RIGHT_PAW, Act.BOTH_PAWS):
            both = act is Act.BOTH_PAWS
            hit = 0.07
            if t < hit:
                up = V3(25.0, 0.0, 32.0)
                p.squash = 0.07
                if both:
                    p.lift = 9.0
                    p.fl = up + V3(4.0, 6.0, -6.0)
                    p.fr = up + V3(4.0, -6.0, -6.0)
                    p.v[5] += 6.0
                    p.v[8] += 5.0
                else:
                    p.v[5] += 4.0
                    p.v[6] -= 2.0
                    p.v[8] += 4.0
                    if act is Act.LEFT_PAW:
                        p.fl = up + V3(0.0, 7.0, 0.0)
                    else:
                        p.fr = up + V3(0.0, -7.0, 0.0)
            elif t < 0.3:
                p.chest = V3(16.0, 0.0, 26.0)
                p.head = V3(28.0, 0.0, 45.0)
                p.head_pitch = 0.05
                if both or act is Act.LEFT_PAW:
                    p.fl = V3(32.0, 4.0, 5.0)
                if both or act is Act.RIGHT_PAW:
                    p.fr = V3(32.0, -4.0, 5.0)
                p.tail_up = 1.5
                p.squash = -0.12 if both else -0.07
        elif act is Act.MEOW:
            k = smooth(t / 0.12) * (1.0 - smooth((t - 0.8) / 0.25))
            p.squash = 0.07 * k
            p.head_pitch = 0.24 + 0.3 * k
            p.v[8] += 3.0 * k
            p.mouth = k
            p.ear_back = 0.35 * k
        elif act is Act.PURR:
            p.v[7] = math.sin(tm * 40.0) * 0.5
            p.v[1] = -math.sin(tm * 40.0) * 0.5
            p.head_pitch = 0.22
            f = self.phase
            p.fl = p.fl + self._foot(f, 3.0, 4.0)
            p.hr = p.hr + self._foot(f, 3.0, 4.0)
            p.fr = p.fr + self._foot(f + 0.5, 3.0, 4.0)
            p.hl = p.hl + self._foot(f + 0.5, 3.0, 4.0)

    def _target(self) -> Pose:
        p = Pose()
        act = self.act
        tm = self.time
        if self.animal is Animal.DUCK:
            from .duck import moves

            moves(p, self)
        else:
            self._moves(p)

        look = wrap_angle(-PI * 0.5 - self.heading)
        if act in (Act.SIT, Act.LOADING, Act.SLEEP):
            p.head_yaw = max(-0.5, min(0.5, look))
            p.tail_side *= self._view_side
            p.tail_side_curl *= self._view_side
        elif act is Act.IDLE:
            p.head_yaw = max(-0.25, min(0.25, look))

        if act in (Act.IDLE, Act.WALK, Act.RUN):
            lean = self.push * 6.0
            bend = max(-1.0, min(1.0, self.turn_rate * 0.09))
            p.v[3] -= lean * 0.4
            p.v[6] -= lean
            p.v[8] -= abs(lean) * 0.3
            p.v[2] -= max(0.0, -lean) * 0.6
            p.ear_back += max(0.0, self.push) * 0.5
            p.tail_up -= self.push * 0.12
            p.tail_side -= bend * 0.8
            p.tail_side_curl -= bend * 0.05
            p.head_yaw += bend * 0.35
            p.head_roll -= bend * 0.16
            p.v[7] += bend * 3.0
            p.v[1] -= bend * 2.0

        if act in (Act.IDLE, Act.SIT, Act.WALK, Act.LOADING, Act.PLAY):
            if tm > self._blink_at:
                p.eye_open = 0.0
            if tm > self._twitch_at:
                p.ear_back += 0.3

        return p

    def _walk(self, p: Pose) -> None:
        a = 11.0
        w = self.phase * TAU
        p.fl = p.fl + self._foot(self.phase, a, 8.0)
        p.hr = p.hr + self._foot(self.phase + 0.08, a, 7.0)
        p.fr = p.fr + self._foot(self.phase + 0.5, a, 8.0)
        p.hl = p.hl + self._foot(self.phase + 0.58, a, 7.0)
        bob = math.sin(w * 2.0) * 1.6
        p.v[2] += bob
        p.v[5] -= bob * 0.6
        p.v[8] -= bob * 0.5
        p.v[6] += math.sin(w * 2.0 + 0.6) * 0.9
        p.v[1] = math.sin(w) * 1.2
        p.v[4] = -math.sin(w) * 1.0
        p.tail_up = 0.95 + math.sin(w * 2.0) * 0.07
        p.tail_side = math.sin(w) * 0.32
        p.tail_curl = 0.15
        p.tail_wave = 0.14
        p.squash = math.sin(w * 2.0 + 0.5) * 0.022
        p.head_roll = math.sin(w) * 0.045

    def _run(self, p: Pose) -> None:
        w = self.phase * TAU
        s = math.sin(w)
        c = math.cos(w)
        p.hip = V3(-18.0 - s * 4.0, 0.0, 29.0 + c * 4.0)
        p.chest = V3(12.0 + s * 4.0, 0.0, 30.0 - c * 3.0)
        p.head = V3(27.0 + s * 3.0, 0.0, 50.0 - c * 2.5)
        p.lift = max(0.0, s) * 7.0
        p.fl = V3(14.0 + s * 20.0, 6.0, 5.0 + max(0.0, c) * 9.0)
        p.fr = V3(14.0 + math.sin(w - 0.5) * 20.0, -6.0, 5.0 + max(0.0, math.cos(w - 0.5)) * 9.0)
        p.hl = V3(-17.0 - s * 19.0, 6.5, 5.0 + max(0.0, -c) * 7.0)
        p.hr = V3(-17.0 - math.sin(w - 0.4) * 19.0, -6.5, 5.0 + max(0.0, -math.cos(w - 0.4)) * 7.0)
        p.squash = s * 0.05
        p.tail_up = 0.6 + c * 0.2
        p.tail_curl = 0.07 + s * 0.05
        p.tail_wave = 0.16
        p.ear_back = 0.35
        p.hip_r = 13.5
        p.chest_r = 12.5

    def _sit(self, p: Pose) -> None:
        tm = self.time
        b = math.sin(tm * 2.1)
        p.hip = V3(-8.0, 0.0, 17.0)
        p.chest = V3(4.0, 0.0, 38.0 + b * 0.5)
        p.head = V3(9.0, 0.0, 63.0 + b * 0.8)
        p.hip_r = 18.5 + b * 0.2
        p.chest_r = 14.5
        p.fl = V3(12.0, 5.0, 5.0)
        p.fr = V3(12.0, -5.0, 5.0)
        p.hl = V3(5.0, 11.0, 5.0)
        p.hr = V3(5.0, -11.0, 5.0)
        p.tail_base = V3(-13.0, 0.0, -10.0)
        p.tail_up = -0.1
        p.tail_curl = 0.07 + max(0.0, math.sin(tm * 1.3)) * 0.09
        p.tail_side = 0.85 + math.sin(tm * 0.9) * 0.12
        p.tail_side_curl = 0.25 + math.sin(tm * 0.9 - 0.8) * 0.07
        p.tail_wave = 0.0

    def _loaf(self, p: Pose) -> None:
        tm = self.time
        b = math.sin(tm * 1.6)
        p.hip = V3(-12.0, 0.0, 15.0 + b * 0.5)
        p.chest = V3(6.0, 0.0, 14.0)
        p.head = V3(17.0, 3.0, 20.0 + b * 0.5)
        p.hip_r = 16.0 + b * 0.5
        p.chest_r = 14.0
        p.fl = V3(14.0, 7.0, 5.0)
        p.fr = V3(14.0, -7.0, 5.0)
        p.hl = V3(-6.0, 11.0, 5.0)
        p.hr = V3(-6.0, -11.0, 5.0)
        p.head_pitch = 0.1
        p.head_roll = 0.13
        p.tail_base = V3(-13.0, 0.0, -9.0)
        p.tail_up = 0.0
        p.tail_curl = 0.0
        p.tail_side = 1.0
        p.tail_side_curl = 0.42
        p.tail_wave = 0.0

    def _bow(self, p: Pose) -> None:
        p.hip = V3(-14.0, 0.0, 37.0)
        p.chest = V3(15.0, 0.0, 19.0)
        p.head = V3(24.0, 0.0, 34.0)
        p.head_pitch = 0.2
        p.fl = V3(35.0, 6.0, 5.0)
        p.fr = V3(35.0, -6.0, 5.0)
        p.tail_up = 1.2
        p.tail_curl = 0.1
