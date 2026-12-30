"""3D skeleton rig builder: turns Pose + Style into projected SDF primitives & uniforms."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .duck import HEAD_SIZE, POINTER
from .maths import PI, TAU, V2, V3, clamp01, hex_to_rgba, v3_cross, v3_mix, v3_norm
from .pose import EyeMode, Pose
from .style import Accessory, Animal, Style

CANVAS_W = 240.0
CANVAS_H = 220.0
ORIGIN_X = 120.0
ORIGIN_Y = 58.0
CAM_S = 0.42
CAM_C = 0.9075

# Part IDs matching the shader
PART_BODY = 0.0
PART_NECK = 1.0
PART_HEAD = 2.0
PART_FORELEG = 3.0
PART_FORELOW = 4.0
PART_HINDLEG = 5.0
PART_HINDLOW = 6.0
PART_PAW = 7.0
PART_EAR = 8.0
PART_TAIL = 9.0
PART_ACC = 10.0
PART_WHITE = 11.0
PART_MUZZLE = 12.0
PART_BILL = 13.0  # a duck's bill and legs; side -1: lower half, 2: inside of the mouth
PART_CAP = 14.0
PART_BRIM = 15.0


def project_ground(x: float, y: float) -> V2:
    return V2(x, y * CAM_S)


@dataclass
class RigFrame:
    # Flat float lists matching C struct layout:
    # prims: N * 20 floats (a4, b4, sh4, up4, info4)
    # uniforms: 64 floats (16 * vec4)
    prims: list[float] = field(default_factory=list)
    prim_count: int = 0
    uniforms: list[float] = field(default_factory=lambda: [0.0] * 64)
    head: V2 = field(default_factory=V2)
    ear_top: V2 = field(default_factory=V2)
    paw: V2 = field(default_factory=V2)
    bones: list[list[V2]] = field(default_factory=list)


_COLOR_CACHE: dict[str, tuple[float, float, float, float]] = {}


def _rgba(h: str) -> tuple[float, float, float, float]:
    c = _COLOR_CACHE.get(h)
    if c is None:
        if len(_COLOR_CACHE) > 400:
            _COLOR_CACHE.clear()
        c = hex_to_rgba(h)
        _COLOR_CACHE[h] = c
    return c


def build_rig(
    pose: Pose,
    s: Style,
    heading: float,
    eyes: EyeMode,
    spinner: float,
    time: float,
    shadow: float = 1.0,
    wind: float = 0.0,
) -> RigFrame:
    out = RigFrame()
    prims = out.prims
    ch = math.cos(heading)
    sh = math.sin(heading)
    cx = math.cos(pose.roll_x)
    sx = math.sin(pose.roll_x)
    cy = math.cos(pose.roll_y)
    sy = math.sin(pose.roll_y)
    pivot = 23.0
    rolling = abs(pose.roll_x) > 0.01 or abs(pose.roll_y) > 0.01
    sq_xy = 1.0 - pose.squash * 0.5
    sq_z = 1.0 + pose.squash
    lift = pose.lift

    def rot(v: V3) -> V3:
        if not rolling:
            return v
        ax = v.x * cy + v.z * sy
        ay = v.y
        az = -v.x * sy + v.z * cy
        return V3(ax, ay * cx - az * sx, ay * sx + az * cx)

    def world(p: V3) -> V3:
        if rolling:
            q = rot(V3(p.x, p.y, p.z - pivot))
            qx = q.x * sq_xy
            qy = q.y * sq_xy
            qz = (q.z + pivot) * sq_z + lift
        else:
            qx = p.x * sq_xy
            qy = p.y * sq_xy
            qz = p.z * sq_z + lift
        return V3(qx * ch - qy * sh, qx * sh + qy * ch, qz)

    def view_dir(d: V3) -> V3:
        q = rot(d)
        wx = q.x * ch - q.y * sh
        wy = q.x * sh + q.y * ch
        wz = q.z
        return V3(wx, wy * CAM_S + wz * CAM_C, -wy * CAM_C + wz * CAM_S)

    def proj(w: V3) -> V3:
        return V3(w.x + ORIGIN_X, w.y * CAM_S + w.z * CAM_C + ORIGIN_Y, -w.y * CAM_C + w.z * CAM_S)

    def ground(w: V3) -> tuple[float, float]:
        return (w.x + w.z * 0.24 + ORIGIN_X, (w.y - w.z * 0.02) * CAM_S + ORIGIN_Y - 1.0)

    def flat(p: V3) -> V2:
        q = proj(world(p))
        return V2(q.x, q.y)

    up_z = V3(0.0, 0.0, 1.0)

    def add(
        a: V3, ra: float, b: V3, rb: float, part: float, k: float,
        up: V3 = up_z, t0: float = 0.0, t1: float = 1.0, side: float = 0.0,
    ) -> None:
        wa = world(a)
        wb = world(b)
        pa = proj(wa)
        pb = proj(wb)
        gax, gay = ground(wa)
        gbx, gby = ground(wb)
        u = view_dir(up)
        prims.extend((
            pa.x, pa.y, pa.z, ra,
            pb.x, pb.y, pb.z, rb,
            gax, gay, gbx, gby,
            u.x, u.y, u.z, k,
            part, t0, t1, side,
        ))
        out.prim_count += 1

    def sheet(rows: list[tuple[float, float, float, float]], part: float, side: float = 0.0) -> None:
        """A flat shape on the head with round edges: tubes along its outline, a smooth face over them.
        rows: how far forward, half its width, how high, half its thickness."""
        for (f0, w0, u0, r0), (f1, w1, u1, r1) in zip(rows, rows[1:]):
            for e in (1.0, -1.0):
                add(H(f0, e * w0, u0), r0 * hs, H(f1, e * w1, u1), r1 * hs, part, 0.0, U, side=side)
            n = v3_norm(F * (u0 - u1) + U * (f1 - f0))
            if view_dir(n).z < 0.0:
                n = n * -1.0
            # The shaders know a face by its negative k: radius is half the width, up goes across
            add(H(f0, 0.0, u0) + n * (r0 * hs), w0 * hs, H(f1, 0.0, u1) + n * (r1 * hs), w1 * hs, part, -1.0, L, side=side)
        f, w, u, r = rows[-1]
        add(H(f, w, u), r * hs, H(f, -w, u), r * hs, part, 0.0, U, side=side)

    # Torso
    hip = pose.hip
    chest = pose.chest
    head = pose.head
    axis = v3_norm(chest - hip)
    dorsal = v3_norm(V3(-axis.z, 0.0, axis.x + 0.0) + V3(0.0, 0.0, 0.001))
    hr = pose.hip_r * s.chub
    cr = pose.chest_r * s.chub
    add(hip, hr, chest, cr, PART_BODY, 0.0, dorsal)

    # Head frame
    cyaw = math.cos(pose.head_yaw)
    syaw = math.sin(pose.head_yaw)
    cp = math.cos(pose.head_pitch)
    sp = math.sin(pose.head_pitch)
    cr2 = math.cos(pose.head_roll)
    sr = math.sin(pose.head_roll)
    F = V3(cyaw * cp, syaw * cp, sp)
    L0 = V3(-syaw, cyaw, 0.0)
    U0 = v3_cross(F, L0)
    L = L0 * cr2 + U0 * sr
    U = U0 * cr2 - L0 * sr
    duck = s.animal is Animal.DUCK
    hs = s.head * (HEAD_SIZE if duck else 1.1)

    def H(f: float, l: float, u: float) -> V3:
        return V3(
            head.x + (F.x * f + L.x * l + U.x * u) * hs,
            head.y + (F.y * f + L.y * l + U.y * u) * hs,
            head.z + (F.z * f + L.z * l + U.z * u) * hs,
        )

    if duck:  # a long neck in two parts
        neck = chest + v3_norm(head - chest) * 10.0 + V3(3.0, 0.0, 0.0)
        neck_end = v3_mix(neck, head, 0.47)
        add(neck, 12.0, neck_end, 7.6, PART_NECK, 9.0, dorsal)
        add(neck_end, 7.6, H(-1.0, 0.0, -5.0), 9.5, PART_NECK, 6.0, dorsal)
    else:
        neck_end = v3_mix(chest, head, 0.6)
        add(chest, cr * 0.92, neck_end, 13.0 * hs, PART_NECK, 9.0, dorsal)
    R = 19.0 * hs
    add(H(-1.5, 0.0, 2.0), 18.0 * hs, H(3.0, 0.0, -3.0), 16.0 * hs, PART_HEAD, 8.0, U)
    if s.animal in (Animal.FOX, Animal.DOG):
        add(
            H(8.0, 0.0, -6.0), 10.0 * hs,
            H(23.0 if s.animal is Animal.FOX else 19.0, 0.0, -7.0),
            (3.2 if s.animal is Animal.FOX else 7.0) * hs,
            PART_MUZZLE, 5.0, U,
        )
    elif duck:
        o = pose.mouth
        if o > 0.03:
            sheet([(9.0, 4.0, -7.5, 3.4), (24.0, 3.6, -9.0 - 5.0 * o, 2.0)], PART_BILL, 2.0)
        sheet([(9.0, 2.8, -9.5, 4.2), (26.5 - 5.0 * o, 3.0, -11.0 - 14.0 * o, 2.5)], PART_BILL, -1.0)
        sheet([(9.0, 3.0, -4.0, 5.2), (22.0, 4.8, -6.2 + o, 3.7), (31.0, 3.0, -7.7 + 2.0 * o, 2.9)], PART_BILL)
    elif s.animal is Animal.BEAR:
        add(H(8.0, 0.0, -6.0), 9.0 * hs, H(15.0, 0.0, -6.0), 7.0 * hs, PART_MUZZLE, 3.0, U)

    # Ears
    e = s.ears
    back = pose.ear_back
    for side in () if duck else (1.0, -1.0):
        if s.animal is Animal.BUNNY:
            flop = 0.12 + back * 0.7
            mid = H(-3.0 - 18.0 * flop, side * 9.0, 12.0 + 22.0 * e)
            tip = H(-4.0 - 46.0 * flop, side * (11.0 + 6.0 * flop), 10.0 + 46.0 * e * (1.0 - flop * 0.5))
            add(H(-1.0, side * 7.0, 11.0), 6.0, mid, 7.2, PART_EAR, 5.0, F, 0.0, 0.5, side)
            add(mid, 7.2, tip, 3.6, PART_EAR, 3.0, F, 0.5, 1.0, side)
        elif s.animal is Animal.BEAR:
            add(H(-2.0, side * 12.0, 12.0), 7.0 * e, H(-3.0 - 4.0 * back, side * 14.0, 17.0), 7.0 * e, PART_EAR, 2.0, F, 0.0, 1.0, side)
        elif s.animal is Animal.DOG:
            ear_mid = H(-3.0 - 6.0 * back, side * 20.0, 6.0)
            add(H(-2.0, side * 13.0, 12.0), 6.0, ear_mid, 7.5 * e, PART_EAR, 3.0, F, 0.0, 0.5, side)
            add(ear_mid, 7.5 * e, H(-2.0 - 12.0 * back, side * 21.0, 6.0 - 15.0 * e), 6.0 * e, PART_EAR, 2.0, F, 0.5, 1.0, side)
        else:
            tall = (24.0 - 6.0 * back) * e * (1.0 - pose.tuck * 0.55)
            mid = H(-2.5 - 4.0 * back, side * (11.0 + 2.0 * back), 9.0 + tall * 0.5)
            tip = H(-4.0 - 11.0 * back, side * (13.0 + 6.0 * back), 9.0 + tall)
            add(H(-2.0, side * 9.0, 7.0), 10.5, mid, 6.9, PART_EAR, 6.0, F, 0.0, 0.5, side)
            add(mid, 6.9, tip, 1.5 + pose.tuck * 3.0, PART_EAR, 5.0, F, 0.5, 1.0, side)

    # Legs
    def leg(root: V3, paw: V3, front: bool) -> None:
        bend = -2.0 if front else 4.0
        knee = v3_mix(root, paw, 0.52) + V3(bend, 0.0, 0.0)
        foot = paw + V3(3.2, 0.0, 0.0)
        add(root, 8.0 if front else 9.4, knee, 6.7, PART_FORELEG if front else PART_HINDLEG, 6.0, up_z, 0.0, 0.5)
        add(knee, 6.7, paw, 6.0, PART_FORELOW if front else PART_HINDLOW, 4.0, up_z, 0.5, 1.0)
        add(paw, 6.2, foot, 6.0, PART_PAW, 2.0)
        out.bones.append([flat(root), flat(knee), flat(paw), flat(foot)])

    def wing(tip: V3, side: float) -> None:
        root = chest + V3(-2.0, side * cr * 0.7, 4.0)
        mid = v3_mix(root, tip, 0.47) + V3(0.0, side * 1.5, 0.0)
        out_v = v3_norm(tip - mid)
        fan = v3_norm(v3_cross(out_v, V3(0.0, 1.0, 0.0)) + V3(0.0, 0.0, -0.001))
        size = math.sqrt((tip.x - mid.x) ** 2 + (tip.y - mid.y) ** 2 + (tip.z - mid.z) ** 2)
        add(root, 7.5, mid, 8.0, PART_FORELEG, 6.0, up_z, 0.0, 0.5)
        for at, spread, reach, r in ((-2.0, -6.0, 1.05, 6.5), (0.0, 0.5, 1.0, 7.0), (3.0, 6.5, 0.68, 6.5)):  # feathers
            add(mid + fan * at, r, mid + out_v * (size * reach) + fan * spread, 3.0, PART_FORELOW, 3.0, up_z, 0.5, 1.0)
        out.bones.append([flat(root), flat(mid), flat(tip)])

    def duck_leg(foot: V3, side: float) -> None:
        root = v3_mix(hip, chest, 0.5) + V3(0.0, side * 7.0, -12.0)
        ankle = foot + V3(-1.0, 0.0, 1.5)
        add(root, 3.4, ankle, 2.7, PART_BILL, 2.0)
        for y in (0.0, -4.6, 4.6):  # toes; the web between them comes from melting them together
            add(foot + V3(-2.5, 0.0, 0.0), 2.6, foot + V3(11.0 - abs(y) * 0.4, y, -0.5), 2.1, PART_PAW, 3.0)
        out.bones.append([flat(root), flat(ankle), flat(foot + V3(11.0, 0.0, 0.0))])

    if duck:
        wing(pose.fl, 1.0)
        wing(pose.fr, -1.0)
        duck_leg(pose.hl, 1.0)
        duck_leg(pose.hr, -1.0)
    else:
        leg(chest + V3(0.0, 6.0, -3.0), pose.fl, True)
        leg(chest + V3(0.0, -6.0, -3.0), pose.fr, True)
        leg(hip + V3(-1.0, 7.0, -3.0), pose.hl, False)
        leg(hip + V3(-1.0, -7.0, -3.0), pose.hr, False)

    # Tail
    tp = hip + pose.tail_base
    el = pose.tail_up
    sd = pose.tail_side
    tail_bones = [flat(hip), flat(tp)]
    if duck:
        def aft(d: float, turn: float) -> V3:
            return V3(-math.cos(el + turn) * math.cos(sd), math.cos(el + turn) * math.sin(sd), math.sin(el + turn)) * (d * s.tail)

        tp = hip + V3(-5.0, 0.0, 3.0)
        add(tp, 11.0, tp + aft(18.0, 0.0), 4.5, PART_TAIL, 7.0, up_z, 0.0, 0.6)
        for side in (1.0, -1.0):
            tip = tp + aft(26.0, 0.12) + V3(0.0, side * 5.0, 0.0)
            add(tp + aft(12.0, 0.0) + V3(0.0, side * 4.0, 0.0), 4.5, tip, 2.4, PART_TAIL, 3.0, up_z, 0.6, 1.0)
        tail_bones.append(flat(tp + aft(26.0, 0.12)))
    elif s.animal in (Animal.BUNNY, Animal.BEAR):
        n_pos = hip + V3(-hr * 0.95, 0.0, 4.0)
        add(n_pos, 7.0 * s.tail, n_pos + V3(-1.0, 0.0, 1.0), 7.0 * s.tail, PART_WHITE if s.animal is Animal.BUNNY else PART_TAIL, 1.0)
    else:
        n = 18
        seg = 60.0 * s.tail * (1.0 - pose.tuck * 0.55) / n
        up_tail = V3(-1.0, 0.0, 0.0)
        for i in range(n):
            cel = math.cos(el)
            dir_v = V3(-cel * math.cos(sd), cel * math.sin(sd), math.sin(el))
            q = tp + dir_v * seg
            if not rolling and q.z < 4.5:
                q.z = 4.5
            t0 = i / n
            t1 = (i + 1) / n
            r0 = (5.2 - 2.2 * t0) + (s.fluff - 1.0) * 4.2 * math.sin(PI * min(1.0, 0.12 + t0 * 0.86)) + (0.8 if i == 0 else 0.0)
            r1 = (5.2 - 2.2 * t1) + (s.fluff - 1.0) * 4.2 * math.sin(PI * min(1.0, 0.12 + t1 * 0.86))
            add(tp, r0, q, r1, PART_TAIL, 7.0 if i == 0 else 1.5, up_tail, t0, t1)
            tp = q
            tail_bones.append(flat(q))
            u = i / (n - 1)
            share = 7.0 / n * (0.55 + 0.9 * u)
            el += pose.tail_curl * 1.16 * share
            sd += (pose.tail_side_curl + pose.tail_wave * math.sin(time * 3.2 - u * 3.4)) * share

    # Accessories
    neck_r = 9.6 if duck else 12.6 * max(s.chub, hs)
    if s.accessory in (Accessory.COLLAR, Accessory.BOW):
        n_pos = v3_mix(chest, head, 0.56 if duck else 0.42)
        f_dir = v3_norm(head - chest)
        fw = v3_norm(V3(f_dir.z, 0.0, -f_dir.x) + V3(0.001, 0.0, 0.0))
        r_acc = neck_r
        prev = n_pos + fw * (r_acc * 0.9)
        for i in range(1, 11):
            a = i / 10.0 * TAU
            q = n_pos + (fw * (math.cos(a) * 0.9) + V3(0.0, math.sin(a), 0.0)) * r_acc
            add(prev, 2.6, q, 2.6, PART_ACC, 0.0)
            prev = q
        c_pos = n_pos + fw * (r_acc + 2.5) - f_dir
        if s.accessory is Accessory.COLLAR:
            add(c_pos - f_dir * 2.5, 4.0, c_pos - f_dir * 3.0, 4.0, PART_WHITE, 0.0)
        else:
            for y in (1.0, -1.0):
                add(c_pos + V3(0.0, y, 0.0), 1.6, c_pos + V3(0.0, y * 8.5, 0.0) + f_dir * 0.5, 5.0, PART_ACC, 0.0)
            add(c_pos + fw * 2.0, 2.6, c_pos + fw * 2.0, 2.5, PART_WHITE, 0.0)
    elif s.accessory is Accessory.CAPE:
        back_v = v3_norm(hip - chest)
        n_pos = v3_mix(chest, head, 0.3)
        for y in (0.0, -1.0, 1.0):
            flap = math.sin(time * (4.0 + 13.0 * wind) + y * 1.3) * (0.6 + 4.4 * wind)
            a = n_pos + V3(-3.0, y * 7.0, 3.0)
            b = v3_mix(chest, hip, 0.55) + dorsal * (hr + 1.5 + 5.0 * wind) + V3(0.0, y * 9.0, flap * 0.4)
            c = hip + dorsal * (hr + 0.5 + 9.0 * wind) + back_v * (6.0 + 10.0 * wind) + V3(0.0, y * 12.0, flap)
            d = c + v3_mix(V3(-5.0, y * 2.0, -14.0), V3(-19.0, y * 3.0, 3.0 - flap * 1.7), wind)
            if not rolling:
                if c.z < 7.0:
                    c.z = 7.0
                if d.z < 5.0:
                    d.z = 5.0
            add(a, 5.0, b, 5.5, PART_ACC, 3.0)
            add(b, 5.5, c, 6.0, PART_ACC, 3.0)
            add(c, 6.0, d, 5.0, PART_ACC, 3.0)
        f_dir = v3_norm(head - chest)
        fw = v3_norm(V3(f_dir.z, 0.0, -f_dir.x) + V3(0.001, 0.0, 0.0))
        r_acc = neck_r if duck else 12.4 * max(s.chub, hs)
        o_pos = v3_mix(chest, head, 0.5 if duck else 0.4)
        prev = o_pos + fw * (r_acc * 0.9)
        for i in range(1, 11):
            g = i / 10.0 * TAU
            q = o_pos + (fw * (math.cos(g) * 0.9) + V3(0.0, math.sin(g), 0.0)) * r_acc
            add(prev, 2.8, q, 2.8, PART_ACC, 0.0)
            prev = q
    elif s.accessory is Accessory.SANTA:
        tilt = math.sin(time * 2.0) * 2.0
        prev = H(1.0, 12.5, 14.5)
        for i in range(1, 11):
            a = i / 10.0 * TAU
            q = H(1.0 + 10.0 * -math.sin(a), 12.5 * math.cos(a), 14.5)
            add(prev, 3.6, q, 3.6, PART_WHITE, 0.0)
            prev = q
        add(H(0.0, 0.0, 17.0), 11.5, H(-5.0, 4.0, 33.0), 5.5, PART_ACC, 0.0)
        add(H(-5.0, 4.0, 33.0), 5.5, H(-12.0, 14.0 + tilt, 34.0), 2.6, PART_ACC, 1.0)
        add(H(-13.0, 18.0 + tilt, 30.0), 4.8, H(-13.0, 18.0 + tilt, 30.1), 4.8, PART_WHITE, 0.0)
    elif s.accessory is Accessory.CAP:  # worn backwards
        sheet([(-12.0, 10.5, 9.8, 1.9), (-25.0, 11.2, 6.5, 1.9), (-32.0, 8.6, 4.8, 1.9), (-35.5, 4.5, 3.9, 1.9)], PART_BRIM)
        # A ball a little above the head's own. The shaders cut it off below the band
        add(H(-2.5, 0.0, 10.0), 17.0 * hs, H(-2.5, 0.0, 10.0), 17.0 * hs, PART_CAP, 0.0)
        add(H(-2.5, 0.0, 27.0), 2.4 * hs, H(-2.5, 0.0, 27.5), 2.2 * hs, PART_ACC, 0.0)

    # Uniforms
    hc = proj(world(H(1.2, 0.0, 0.0)))
    vF = view_dir(F)
    vL = view_dir(L)
    vU = view_dir(U)
    furC = _rgba(s.fur)
    fur2C = _rgba(s.fur2)
    eyeC = _rgba(s.eye)
    pupilC = _rgba(s.pupil)
    outlineC = _rgba(s.outline)
    innerC = _rgba(s.inner)
    accC = _rgba(s.accessory_color)
    trimC = _rgba(s.accent)
    lum = furC[0] * 0.3 + furC[1] * 0.59 + furC[2] * 0.11
    if lum < 0.25:
        lineC = (furC[0] + (1.0 - furC[0]) * 0.26, furC[1] + (1.0 - furC[1]) * 0.26, furC[2] + (1.0 - furC[2]) * 0.26, 1.0)
    else:
        lineC = (furC[0] * 0.72, furC[1] * 0.72, furC[2] * 0.72, 1.0)

    wears = {Accessory.COLLAR: 1.0, Accessory.CAP: 2.0}.get(s.accessory, 0.0)
    out.uniforms = [
        1.0, CANVAS_H, float(out.prim_count), time,                      # view
        hc.x, hc.y, hc.z, R,                                             # headC
        vF.x, vF.y, vF.z, trimC[0],                                      # headF; the three w are the cap's trim
        vL.x, vL.y, vL.z, trimC[1],                                      # headL
        vU.x, vU.y, vU.z, trimC[2],                                      # headU
        furC[0], furC[1], furC[2], 1.0,                                  # fur
        fur2C[0], fur2C[1], fur2C[2], 1.0,                               # fur2
        eyeC[0], eyeC[1], eyeC[2], 1.0,                                  # eye
        pupilC[0], pupilC[1], pupilC[2], 1.0,                            # pupil
        outlineC[0], outlineC[1], outlineC[2], 1.0,                      # outline
        lineC[0], lineC[1], lineC[2], 1.0,                               # line
        innerC[0], innerC[1], innerC[2], 1.0,                            # inner
        accC[0], accC[1], accC[2], 1.0,                                  # acc
        float(s.pattern.value), 3.4 * s.outline_width, eyes.value, pose.eye_open,  # p1
        # A duck's bill opens and closes, so nothing is painted on its face for the mouth and nose
        0.0 if duck else pose.mouth, spinner, 1.0 if s.nose and not duck else 0.0, s.eye_size,  # p2
        0.17 * shadow, s.pupil_size, float(s.animal.index), wears,       # p3
    ]

    out.head = V2(hc.x, hc.y)
    if duck:
        out.ear_top = flat(H(0.0, 0.0, 20.0 if s.accessory is Accessory.NONE else 30.0))
        wx, wy = POINTER.x * ch, POINTER.x * sh
        q = proj(V3(wx, wy, POINTER.z))
        out.paw = V2(q.x, q.y)
        out.bones.append(tail_bones)
        out.bones.append([flat(hip), flat(chest), flat(neck_end), flat(head), flat(H(35.0, 0.0, -8.0))])
        return out
    e1 = flat(H(-4.0, 13.0, 38.0))
    e2 = flat(H(-4.0, -13.0, 38.0))
    out.ear_top = V2(hc.x, max(e1.y, e2.y))
    lead = clamp01((pose.fr.x - pose.fl.x) / 12.0 + 0.5)
    out.paw = flat(v3_mix(pose.fl, pose.fr, lead) + V3(5.0, 0.0, -4.0))
    out.bones.append(tail_bones)
    out.bones.append([flat(hip), flat(v3_mix(hip, chest, 0.5)), flat(chest), flat(neck_end), flat(head)])
    out.bones.append([flat(head), flat(H(-2.0, 9.0, 14.0)), flat(H(-4.0, 13.0, 36.0))])
    out.bones.append([flat(head), flat(H(-2.0, -9.0, 14.0)), flat(H(-4.0, -13.0, 36.0))])
    return out
