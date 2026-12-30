"""How the duck moves. It walks on two legs (hl, hr), its front "paws" (fl, fr) are the tips of its wings,
and what the others do with a paw it does with its bill."""

from __future__ import annotations

import math

from .maths import PI, TAU, V3, frac, smooth
from .pose import Act, Animator, Pose
from .toys import Plaything

HEAD_SIZE = 0.8  # against a cat's 1.1
POINTER = V3(33.0, 0.0, 0.0)  # where the mouse pointer is when it stands still (Follower's reach)
_TIP_F, _TIP_U = 35.0 * HEAD_SIZE, -8.0 * HEAD_SIZE  # tip of the bill, from the middle of the head


def bill_to(p: Pose, at: V3, pitch: float) -> None:
    """Moves the head so that the tip of the bill touches a point."""
    yaw = math.atan2(at.y, at.x) * 0.6
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    along = _TIP_F * cp - _TIP_U * sp
    p.head = V3(at.x - cy * along, at.y - sy * along, at.z - _TIP_F * sp - _TIP_U * cp)
    p.head_yaw, p.head_pitch = yaw, pitch


def bill_tip(p: Pose) -> tuple[float, float, float]:
    cy, sy, cp, sp = math.cos(p.head_yaw), math.sin(p.head_yaw), math.cos(p.head_pitch), math.sin(p.head_pitch)
    along = _TIP_F * cp - _TIP_U * sp
    return p.head.x + cy * along, p.head.y + sy * along, p.head.z + _TIP_F * sp + _TIP_U * cp + p.lift


def _wings(p: Pose, x: float, y: float, z: float) -> None:
    p.fl, p.fr = V3(x, y, z), V3(x, -y, z)


def _feet(p: Pose, x: float, y: float, z: float) -> None:
    p.hl, p.hr = V3(x, y, z), V3(x, -y, z)


def _stand(p: Pose) -> None:
    p.hip, p.chest, p.head = V3(-11.0, 0.0, 35.0), V3(4.0, 0.0, 33.0), V3(11.0, 0.0, 74.0)
    p.hip_r, p.chest_r = 14.5, 18.5
    p.head_pitch = 0.06
    p.tail_up, p.tail_side = 0.58, 0.0
    _wings(p, -28.0, 15.0, 34.0)
    _feet(p, 0.0, 7.5, 2.5)


def _lean(p: Pose) -> None:
    """Front down, tail up: from here the bill reaches the floor."""
    p.hip, p.chest = V3(-14.0, 0.0, 37.0), V3(2.0, 0.0, 30.0)
    p.tail_up = 0.95


def _waddle(p: Pose, a: Animator, stride: float, up: float) -> None:
    w = a.phase * TAU
    p.hl = p.hl + a._foot(a.phase, stride, up)
    p.hr = p.hr + a._foot(a.phase + 0.5, stride, up)
    side = math.sin(w)
    p.v[1] = side * 2.4  # hip.y, chest.y, head.y: the weight goes from leg to leg
    p.v[4] = side * 2.0
    p.v[7] = -side * 1.6
    p.v[2] += math.sin(w * 2.0) * 1.2
    p.head_roll = side * 0.07
    p.tail_side = side * 0.45


def _run(p: Pose, a: Animator) -> None:
    w = a.phase * TAU
    _waddle(p, a, 15.0, 10.0)
    p.v[0], p.v[3], p.v[5] = -13.0, 6.0, 32.0  # hip.x, chest.x, chest.z
    p.v[6], p.v[8] = 23.0 + math.sin(w * 2.0) * 1.5, 65.0  # head.x, head.z
    p.lift = abs(math.sin(w)) * 3.5
    flap = math.sin(w * 2.0)
    _wings(p, -14.0, 32.0 - abs(flap) * 3.0, 44.0 + flap * 15.0)
    p.tail_up = 0.45


def _sit(p: Pose, tm: float) -> None:
    b = math.sin(tm * 2.1)
    p.hip, p.chest, p.head = V3(-10.0, 0.0, 18.0), V3(4.0, 0.0, 19.5 + b * 0.4), V3(10.0, 0.0, 59.0 + b * 0.8)
    _wings(p, -27.0, 16.0, 21.0)
    _feet(p, 9.0, 8.5, 2.5)
    p.tail_side = math.sin(tm * 1.3) * 0.15


def _loaf(p: Pose, tm: float) -> None:
    b = math.sin(tm * 1.6)
    _sit(p, 0.0)
    p.hip, p.chest, p.head = V3(-10.0, 0.0, 16.0 + b * 0.5), V3(4.0, 0.0, 18.0 + b * 0.5), V3(9.0, 2.0, 41.0 + b * 0.9)
    p.chest_r = 18.5 + b * 0.4
    p.head_pitch, p.head_roll = -0.22, 0.12
    p.tail_up = 0.4


def _stretch(p: Pose, tm: float) -> None:
    p.chest, p.head = V3(3.0, 0.0, 36.0), V3(8.0, 0.0, 80.0)
    p.head_pitch, p.tail_up = 0.4, 0.95
    _wings(p, -8.0, 33.0, 60.0 + math.sin(tm * 14.0) * 4.0)


def _on_its_back(p: Pose) -> None:
    p.roll_x, p.lift = PI * 0.92, 4.0
    p.hip, p.chest, p.head = V3(-12.0, 0.0, 31.0), V3(4.0, 0.0, 30.0), V3(33.0, 0.0, 29.0)
    p.head_pitch = -0.6
    _wings(p, -6.0, 37.0, 36.0)
    p.tail_up = 0.1


def moves(p: Pose, a: Animator) -> None:
    act, t, tm = a.act, a.t, a.time
    _stand(p)
    if act in (Act.IDLE, Act.MEOW, Act.LEFT_PAW, Act.RIGHT_PAW, Act.BOTH_PAWS):
        breathe = math.sin(tm * 2.4)
        p.v[8] += breathe * 0.8
        p.v[5] += breathe * 0.4
        if frac(tm / 3.7) < 0.17:  # a quick shake of the tail now and then
            p.tail_side = math.sin(tm * 26.0) * 0.5

    if act is Act.WALK:
        _waddle(p, a, 8.0, 6.0)
        p.v[6] += math.sin(a.phase * TAU * 2.0) * 2.6  # the head nods along
    elif act is Act.RUN:
        _run(p, a)
    elif act is Act.SIT:
        _sit(p, tm)
    elif act is Act.PLAY:
        _play(p, a.toy, t)
    elif act is Act.LOADING:
        _sit(p, tm)
        p.head_roll = math.sin(tm * 2.6) * 0.2
        p.v[7] = -math.sin(tm * 2.6) * 2.5
    elif act is Act.SLEEP:
        _sit(p, tm) if t < 0.45 else _loaf(p, tm)
    elif act is Act.WAKE:
        if t < 0.12:
            _loaf(p, tm)
        elif t < 0.65:
            _stretch(p, tm)
    elif act is Act.STRETCH:
        if t < 1.1:
            _stretch(p, tm)
    elif act is Act.DRAG:  # carries the pointer in its bill
        _waddle(p, a, 8.0, 6.0)
        _lean(p)
        bill_to(p, POINTER, -1.0)
    elif act is Act.ROLL:
        p.hip, p.chest, p.head = V3(-5.0, 0.0, 21.0), V3(5.0, 0.0, 22.0), V3(13.0, 0.0, 33.0)
        p.hip_r = p.chest_r = 18.5
        p.head_pitch, p.tail_up = -0.9, 0.0
        _wings(p, -16.0, 16.0, 20.0)
        _feet(p, 2.0, 7.0, 5.0)
        p.roll_y = a.roll_angle
    elif act is Act.FALL:
        if t < 0.8:
            _run(p, a)
        elif t < 2.15:
            k = math.sin(tm * 9.0) * 3.0
            _on_its_back(p)
            p.head_yaw = 0.35 * a._view_side
            p.hl, p.hr = V3(-4.0 + k, 8.0, 1.0), V3(-4.0 - k, -8.0, 1.0)
        else:
            _loaf(p, tm)
            p.v[8] += 8.0
    elif act in (Act.LEFT_PAW, Act.RIGHT_PAW, Act.BOTH_PAWS):  # one peck at the pointer
        both = act is Act.BOTH_PAWS
        down = 0.12 if both else 0.05
        if t < down:
            p.v[6] -= 5.0
            p.v[8] += 4.0
            p.squash = 0.06
            if both:
                p.lift = 9.0
                _wings(p, -10.0, 33.0, 58.0)
        elif t < down + 0.15:
            _lean(p)
            bill_to(p, POINTER + V3(0.0, 0.0, 4.0), -1.0)  # it swings a little lower than this
            p.squash = -0.06
            if both:
                _wings(p, -14.0, 33.0, 36.0)
    elif act is Act.MEOW:
        k = smooth(t / 0.12) * (1.0 - smooth((t - 0.8) / 0.25))
        p.squash = 0.05 * k
        p.v[8] += 3.0 * k
        p.head_pitch += 0.2 * k
        p.mouth = k * (0.35 + 0.65 * abs(math.sin(t * 9.0)))  # quack, quack
        _wings(p, -26.0, 15.0 + 11.0 * k, 34.0 + 8.0 * k)
    elif act is Act.PURR:  # a little dance on the spot
        _waddle(p, a, 0.0, 6.0)
        p.v[8] += math.sin(a.phase * TAU * 2.0) * 2.5
        p.head_pitch = 0.2
        p.tail_side = math.sin(tm * 30.0) * 0.5
        _wings(p, -24.0, 25.0, 40.0 + math.sin(a.phase * TAU * 2.0) * 4.0)


def _play(p: Pose, toy: Plaything, t: float) -> None:
    """Follows the same clock as Plaything.spot, which moves the toy."""
    at = toy.spot(t).p
    p.tail_side = math.sin(t * 9.0) * 0.4
    _lean(p)
    p.head = V3(15.0, at.y * 0.15, 56.0)  # watching it
    p.head_yaw, p.head_pitch = at.y * 0.03, -0.35
    if toy is Plaything.MOUSE:
        u = math.fmod(t, 5.6)
        if u < 2.8:  # low in front, back end wiggling
            p.v[1] = math.sin(t * 17.0) * (2.6 if u > 1.7 else 0.8)
            p.head = V3(22.0, at.y * 0.22, 41.0)
            p.head_pitch = -0.15
        elif u < 3.1:  # jump
            p.lift = 15.0 * math.sin((u - 2.8) / 0.3 * PI)
            p.squash = 0.07
            _wings(p, -10.0, 32.0, 60.0)
        elif u < 4.6:  # got it: nibble, nibble
            p.v[3] = 9.0  # chest.x
            bill_to(p, V3(45.0, 0.0, 6.0 + 5.0 * abs(math.sin(t * 9.0))), -0.75)
            _wings(p, -20.0, 25.0, 40.0)
        else:  # let it go
            p.head, p.head_yaw, p.head_pitch, p.head_roll = V3(11.0, 0.0, 66.0), 0.0, -0.1, 0.2
    elif toy is Plaything.FEATHER:
        c = t / 0.7
        q = frac(c)
        _sit(p, t)
        p.head = V3(8.0, at.y * 0.15, 58.0)
        p.head_yaw, p.head_pitch = at.y * 0.03, 0.05 + (at.z - 47.0) * 0.02
        if q < 0.45:  # snap at it
            bill_to(p, at - V3(1.0, 0.0, 0.0), 0.1)
            p.mouth = math.sin(q / 0.45 * PI) * 0.8
        if int(c) % 4 == 3 and q < 0.6:
            k = math.sin(q / 0.6 * PI)
            p.lift = 9.0 * k
            _wings(p, -14.0, 20.0 + 13.0 * k, 24.0 + 30.0 * k)
    elif toy is Plaything.FISH:
        u = math.fmod(t, 6.4)
        if u < 2.1:  # tosses it up, three times
            q = frac(u / 0.7)
            if q < 0.2 or q > 0.8:
                bill_to(p, V3(39.0, 0.0, 8.0), -0.8)
            else:
                p.head_pitch = -0.35 + (at.z - 6.0) * 0.03
        elif u < 5.4:  # on its back, juggling with its feet
            k = math.sin(t * 15.0)
            _on_its_back(p)
            p.head_yaw = 0.3
            p.hl, p.hr = V3(-6.0, 5.0, 1.0 + k * 2.0), V3(-6.0, -5.0, 1.0 - k * 2.0)
    else:
        side, q, high = Plaything.bat(t)
        if q < 0.12 or q > 0.8:  # the ball comes to one side, then the other: peck it back
            bill_to(p, V3(37.0, (side if q < 0.5 else -side) * 11.0, 10.0), -0.75)
        elif high:
            p.v[8] += (at.z - 8.0) * 0.3
            p.head_pitch += (at.z - 8.0) * 0.022
