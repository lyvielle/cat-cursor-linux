"""Still pictures: gallery thumbnails, app icon, tray icon, sticker emoji/pictures, test sheets."""

from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
)

from .effects import draw_effects, qcolor_hex, with_toy_under
from .look import Look
from .follower import Follower, MouseSample
from .maths import PI, TAU, V2, frac
from .pose import Act, Animator, Pose
from .powers import Powers
from .renderer import Renderer
from .rig import CANVAS_H, CANVAS_W, ORIGIN_X, ORIGIN_Y, build_rig
from .style import BUILTINS, Animal, Power, Style
from .toys import draw_toy, toy_behind


class Store:
    @staticmethod
    def folder() -> Path:
        env = os.environ.get("CATCURSOR_DIR")
        if env:
            p = Path(env)
        else:
            cfg = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
            p = cfg / "cat-cursor"
        p.mkdir(parents=True, exist_ok=True)
        return p


class Sticker:
    """Picture / emoji character with a crisp rounded sticker edge."""
    _cache: dict[str, QImage] = {}

    @classmethod
    def image(cls, s: Style) -> QImage:
        key = f"{s.emoji}|{s.image_file or ''}|{s.outline}|{s.outline_width:.2f}"
        cached = cls._cache.get(key)
        if cached is not None:
            return cached

        N = 360
        art = QImage(N, N, QImage.Format.Format_ARGB32_Premultiplied)
        art.fill(Qt.GlobalColor.transparent)
        p = QPainter(art)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        loaded = False
        if s.image_file:
            img_path = Store.folder() / Path(s.image_file).name
            if img_path.is_file():
                src = QImage(str(img_path))
                if not src.isNull():
                    k = min(300.0 / max(1, src.width()), 300.0 / max(1, src.height()))
                    w, h = src.width() * k, src.height() * k
                    p.drawImage(QRectF(180.0 - w * 0.5, 330.0 - h, w, h), src)
                    loaded = True
        if not loaded:
            emoji = s.emoji if s.emoji else "🐾"
            font = QFont("Noto Color Emoji")
            font.setPixelSize(210)
            p.setFont(font)
            p.setPen(QColor(30, 30, 30))
            p.drawText(QRectF(0, 0, N, N), Qt.AlignmentFlag.AlignCenter, emoji)
        p.end()

        # Solid silhouette mask in outline color
        mask = QImage(N, N, QImage.Format.Format_ARGB32_Premultiplied)
        mask.fill(Qt.GlobalColor.transparent)
        mp = QPainter(mask)
        mp.drawImage(0, 0, art)
        mp.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        mp.fillRect(0, 0, N, N, qcolor_hex(s.outline))
        mp.end()

        out = QImage(N, N, QImage.Format.Format_ARGB32_Premultiplied)
        out.fill(Qt.GlobalColor.transparent)
        op = QPainter(out)
        op.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        r = 10.0 * s.outline_width
        if r > 0.2:
            for i in range(32):
                g = i / 32.0 * TAU
                op.drawImage(QPointF(math.cos(g) * r, math.sin(g) * r), mask)
        op.drawImage(0, 0, art)
        op.end()

        if len(cls._cache) > 30:
            cls._cache.clear()
        cls._cache[key] = out
        return out

    @classmethod
    def draw_live(cls, painter: QPainter, a: Animator, s: Style, scale: float, off_x: float = 0.0, off_y: float = 0.0, h_px: Optional[float] = None) -> None:
        img = cls.image(s)
        h_total = h_px if h_px is not None else CANVAS_H * scale
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        tx = -off_x * scale
        ty = h_total - (CANVAS_H - off_y) * scale
        painter.translate(tx, ty)
        painter.scale(scale, scale)

        # Ground shadow
        sx = 1.0 - a.pose.squash * 0.4
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 33))
        painter.drawEllipse(QRectF(122.0 - 30.0 * sx, CANVAS_H - 66.0, 60.0 * sx, 16.0))
        toy = a.toy_show > 0.02
        if toy and toy_behind(a):
            draw_toy(painter, a)

        # Animated sticker transform
        playing = a.act is Act.PLAY
        hop = abs(math.sin(a.time * 4.0)) * 7.0 if playing else a.pose.lift * 0.8
        cx, cy = 120.0, CANVAS_H - (106.0 + hop)
        painter.save()
        painter.translate(cx, cy)
        if playing:  # bounces along with the toy
            left = 1.0 if math.cos(a.heading) <= 0.0 else -1.0
            painter.rotate(-math.degrees(left * 0.08 + math.sin(a.time * 8.0) * 0.1))
        elif abs(a.pose.roll_y) > 0.01:
            painter.rotate(math.degrees(a.pose.roll_y))
        elif abs(a.pose.roll_x) > 0.01:
            painter.rotate(math.degrees(a.pose.roll_x))
        else:
            painter.rotate(-math.degrees(a.pose.head_roll * 0.8))
        flip = -1.0 if math.cos(a.heading + a.spin) > 0.0 else 1.0
        sq = math.sin(a.time * 8.0) * 0.05 if playing else a.pose.squash
        painter.scale(flip * (1.0 - sq * 0.5), 1.0 + sq)
        painter.drawImage(QRectF(-60.0, -60.0, 120.0, 120.0), img)
        painter.restore()
        if toy and not toy_behind(a):
            draw_toy(painter, a)
        painter.restore()


class Still:
    @staticmethod
    def image(
        s: Style,
        act: Act = Act.IDLE,
        t: float = 0.0,
        heading: float = -2.3,
        scale: float = 2.0,
        crop: tuple[float, float, float, float] = (0.0, 0.0, CANVAS_W, CANVAS_H),
        shadow: float = 1.0,
        bones: bool = False,
        tweak: Optional[Callable[[Pose], None]] = None,
    ) -> QImage:
        cx, cy, cw, ch = crop
        w = max(1, int(round(cw * scale)))
        h = max(1, int(round(ch * scale)))

        a = Animator()
        a.heading = heading
        a.animal = s.animal
        if act is Act.WALK:
            a.gait = 1.6
        elif act is Act.RUN:
            a.gait = 2.6
        a.play(act)
        a.seek(t)

        if s.animal is Animal.PICTURE:
            out = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
            out.fill(Qt.GlobalColor.transparent)
            p = QPainter(out)
            Sticker.draw_live(p, a, s, scale, off_x=cx, off_y=cy, h_px=float(h))
            p.end()
            return out

        pose = a.pose.copy()
        if tweak is not None:
            tweak(pose)
        frame = build_rig(
            pose, s,
            heading=heading + a.spin,
            eyes=a.eyes,
            spinner=frac(t) if act is Act.LOADING else -1.0,
            time=t,
            shadow=shadow,
            wind=a.wind,
        )
        img = Renderer.shared().render_character(frame, w, h, scale, off_x=cx, off_y=cy)
        img = with_toy_under(img, a, scale, off_x=cx, off_y=cy, canvas_h_px=float(h))
        p = QPainter(img)
        draw_effects(p, a, frame, s, scale, off_x=cx, off_y=cy, canvas_h_px=float(h), bones=bones)
        p.end()
        return img

    @staticmethod
    def head(s: Style, px: int) -> QImage:
        if s.animal is Animal.PICTURE:
            return Sticker.image(s).scaled(px, px, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        side, y = {Animal.BUNNY: (106.0, 92.0), Animal.DUCK: (62.0, 82.0)}.get(s.animal, (78.0, 92.0))

        def _tweak(p: Pose) -> None:
            p.head_pitch = 0.3
            p.head_roll = 0.1
            p.eye_open = 1.0
            p.ear_back = 0.0

        return Still.image(
            s, act=Act.SIT, heading=-1.75, scale=px / side,
            crop=(120.0 - side * 0.5, y, side, side),
            shadow=0.0, tweak=_tweak,
        )

    @staticmethod
    def badge(s: Style, px: int, look: Optional[Look] = None) -> QImage:
        """The head in a round badge. Its middle is the picture's middle, so text beside it lines up."""
        look = look or Look.now
        out = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
        out.fill(Qt.GlobalColor.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        r = QRectF(0.0, 0.0, px, px)
        clip = QPainterPath()
        clip.addEllipse(r)
        p.setClipPath(clip)
        p.fillRect(r, qcolor_hex(look.badge))
        if s.animal is Animal.PICTURE:
            i = px * 0.12
            p.drawImage(r.adjusted(i, i, -i, -i), Sticker.image(s))
        else:
            side, y = {Animal.BUNNY: (124.0, 78.0), Animal.DUCK: (78.0, 72.0)}.get(s.animal, (96.0, 74.0))

            def _tweak(po: Pose) -> None:
                po.head_pitch = 0.3
                po.head_roll = 0.1
                po.eye_open = 1.0
                po.ear_back = 0.0
                po.tail_side = 0.0
                po.tail_up = 0.0

            p.drawImage(r, Still.image(s, act=Act.SIT, heading=-1.75, scale=px / side, crop=(120.0 - side * 0.5, y, side, side), shadow=0.0, tweak=_tweak))
        p.end()
        return out

    @staticmethod
    def app_icon(s: Style, px: int, look: Optional[Look] = None) -> QImage:
        look = look or Look.now
        out = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
        out.fill(Qt.GlobalColor.transparent)
        S = px / 1024.0
        p = QPainter(out)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        r = QRectF(100.0 * S, 100.0 * S, 824.0 * S, 824.0 * S)
        path = QPainterPath()
        path.addRoundedRect(r, 186.0 * S, 186.0 * S)

        # Subtle drop shadow
        p.save()
        p.translate(0.0, 12.0 * S)
        p.fillPath(path, QColor(0, 0, 0, 55))
        p.restore()

        p.setClipPath(path)
        grad = QLinearGradient(0.0, 100.0 * S, 0.0, 924.0 * S)
        grad.setColorAt(0.0, qcolor_hex(look.icon[0]))
        grad.setColorAt(1.0, qcolor_hex(look.icon[1]))
        p.fillPath(path, grad)

        if s.animal is Animal.PICTURE:
            st = Sticker.image(s)
            inset = 110.0 * S
            p.drawImage(r.adjusted(inset, inset, -inset, -inset), st)
        else:
            side, y = {Animal.BUNNY: (132.0, 80.0), Animal.DUCK: (76.0, 73.0)}.get(s.animal, (95.0, 80.0))

            def _tweak(po: Pose) -> None:
                po.head_roll = 0.1
                po.head_pitch = 0.3
                po.tail_side = 0.0
                po.tail_up = 0.0
                po.eye_open = 1.0
                po.ear_back = 0.0

            head_img = Still.image(
                s, act=Act.SIT, heading=-1.85,
                scale=824.0 * S / side,
                crop=(120.0 - side * 0.5, y, side, side),
                shadow=0.0, tweak=_tweak,
            )
            p.drawImage(r, head_img)
        p.end()
        return out

    @staticmethod
    def sheet(path: str) -> None:
        acts = [
            (Act.IDLE, [0.0, 0.6, 1.2, 1.7]), (Act.WALK, [0.0, 0.15, 0.3, 0.45]),
            (Act.RUN, [0.0, 0.1, 0.2, 0.3]), (Act.SIT, [0.0, 0.8, 1.6, 2.4]),
            (Act.LOADING, [0.0, 0.4, 0.9, 1.3]), (Act.SLEEP, [0.6, 1.5, 2.4, 3.3]),
            (Act.LEFT_PAW, [0.03, 0.12, 0.2, 0.4]), (Act.RIGHT_PAW, [0.03, 0.12, 0.2, 0.4]),
            (Act.BOTH_PAWS, [0.03, 0.12, 0.2, 0.4]), (Act.FALL, [0.2, 0.5, 1.4, 2.4]),
            (Act.PURR, [0.2, 0.7, 1.0, 1.5]), (Act.STRETCH, [0.1, 0.3, 0.6, 1.0]),
            (Act.MEOW, [0.08, 0.3, 0.6, 1.0]), (Act.ROLL, [0.0, 0.3, 0.7, 1.0]),
            (Act.DRAG, [0.0, 0.2, 0.4, 0.6]), (Act.WAKE, [0.05, 0.3, 0.5, 0.8]),
        ]
        cw, chh = 200, 184
        W, H = cw * 8, chh * 13
        out = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
        out.fill(qcolor_hex("E8E8E8"))
        p = QPainter(out)

        def put(img: QImage, col: int, row: int) -> None:
            p.drawImage(QRectF(col * cw, row * chh, cw, chh), img)

        for n, (act, ts) in enumerate(acts):
            for k, t in enumerate(ts):
                put(Still.image(BUILTINS[0], act=act, t=t, scale=1.0), (n % 2) * 4 + k, n // 2)
        for k in range(8):
            put(Still.image(BUILTINS[0], act=Act.WALK, t=0.2, heading=k * PI / 4.0, scale=1.0), k, 8)
            put(Still.image(BUILTINS[1], act=Act.WALK, t=0.2, heading=k * PI / 4.0, scale=1.0), k, 9)
        for k, s in enumerate(BUILTINS[:12]):
            put(Still.image(s, act=Act.IDLE if k < 8 else Act.SIT, scale=1.0), k % 8, 10 + k // 8)
        for k in range(4):
            put(Still.image(BUILTINS[k + 6], act=Act.WALK, t=0.2, heading=-0.6, scale=1.0), 4 + k, 11)
        row12_acts = [Act.SIT, Act.SLEEP, Act.MEOW, Act.RUN]
        for k in range(8):
            st = BUILTINS[k if k + 2 > 10 else k + 2]
            put(Still.image(st, act=row12_acts[k % 4], t=0.3 if k % 4 == 2 else 1.5, scale=1.0, bones=(k == 7)), k, 12)
        p.end()
        out.save(path, "PNG")

    @staticmethod
    def heroes(path: str) -> None:
        heroes = [s for s in BUILTINS if s.power is not Power.NONE]
        W, H, k = 1560, 260 * len(heroes), 0.9
        out = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
        out.fill(qcolor_hex("F4F4F2"))
        p = QPainter(out)
        for n, s in enumerate(heroes):
            y0 = n * 260
            p.fillRect(0, y0, 1040, 260, qcolor_hex("F4F4F2"))
            p.fillRect(1040, y0, 520, 260, qcolor_hex("23252B"))
            for col in range(3):
                f = Follower()
                pw = Powers()
                f.size = k
                f.jump(V2(60.0, 90.0))
                dt = 1.0 / 60.0
                end = 70 if col == 1 else 34
                for i in range(end):
                    m = MouseSample()
                    if col == 1:
                        m.p = V2(260.0, 90.0)
                        m.left_clicks = 1 if i == 60 else 0
                        if i == 0:
                            f.jump(V2(230.0, 90.0))
                    else:
                        m.p = V2(60.0 + i * 12.5, 95.0 + 45.0 * math.sin(i * 0.12))
                    f.step(dt, m)
                    h = f.anim.heading
                    pw.step(
                        dt, s.power, s, f.pos, k, f.anim.act, f.cue,
                        V2(f.pos.x + math.cos(h) * 33.0 * k, f.pos.y + math.sin(h) * 14.0 * k),
                    )
                sp_img = Renderer.shared().render_sparks(pw.sparks(s, k), 0.0, 0.0, 520.0, 260.0, 520, 260)
                p.drawImage(col * 520, y0, sp_img)
                a = f.anim
                rf = build_rig(a.pose, s, a.heading, a.eyes, -1.0, a.time, wind=a.wind)
                cw = int(round(CANVAS_W * k))
                ch = int(round(CANVAS_H * k))
                ch_img = Renderer.shared().render_character(rf, cw, ch, k)
                # Convert Y-up position in the 520x260 cell to QImage Y-down
                dx = col * 520 + int(round(f.pos.x - ORIGIN_X * k))
                dy = y0 + int(round(260.0 - (f.pos.y - ORIGIN_Y * k) - ch))
                p.drawImage(dx, dy, ch_img)
        p.end()
        out.save(path, "PNG")


class Thumbs:
    _cache: dict[str, QPixmap] = {}

    @classmethod
    def pixmap(cls, s: Style) -> QPixmap:
        key = s.cache_key
        px = cls._cache.get(key)
        if px is not None:
            return px
        if len(cls._cache) > 150:
            cls._cache.clear()
        crop = (52.0, 40.0, 136.0, 136.0) if s.animal is Animal.PICTURE else (52.0, 38.0, 142.0, 142.0)
        img = Still.image(s, heading=-2.2, scale=1.0, crop=crop)
        px = QPixmap.fromImage(img)
        cls._cache[key] = px
        return px
