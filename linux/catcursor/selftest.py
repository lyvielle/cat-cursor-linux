"""Automated logic, rendering, and Studio UI tests."""

from __future__ import annotations

import math
import os
import tempfile
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QTimer
from PySide6.QtGui import QImage

from .duck import POINTER, bill_tip
from .follower import Follower, MouseSample
from .maths import V2
from .model import Model
from .pose import ACT_LIST, Act
from .powers import Powers
from .renderer import Renderer
from .rig import CANVAS_H, CANVAS_W, build_rig
from .still import Still
from .style import BUILTINS, Animal, Power, Style


def _nonzero_pixels(img: QImage) -> int:
    img = img.convertToFormat(QImage.Format.Format_ARGB32)
    b = img.constBits()
    # Count pixels with alpha > 16
    mv = memoryview(b)
    return sum(1 for i in range(3, len(mv), 4) if mv[i] > 16)


def run_logic_tests() -> bool:
    ok = True

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal ok
        if cond:
            print(f"  PASS  {name}")
        else:
            ok = False
            print(f"  FAIL  {name}" + (f": {detail}" if detail else ""))

    # 1. All 19 built-in characters render non-empty images
    rendered_ok = True
    for s in BUILTINS:
        img = Still.image(s, act=Act.IDLE, t=0.2, scale=0.6)
        if img.isNull() or _nonzero_pixels(img) < 50:
            rendered_ok = False
            check(f"render builtin {s.id}", False, "empty image")
    check(f"all {len(BUILTINS)} built-in characters render", rendered_ok)

    # 2. All 16 acts step cleanly and render
    acts_ok = True
    for act in ACT_LIST:
        img = Still.image(BUILTINS[0], act=act, t=0.25, scale=0.5)
        if img.isNull() or _nonzero_pixels(img) < 30:
            acts_ok = False
            check(f"render act {act.value}", False)
    check(f"all {len(ACT_LIST)} animation acts render", acts_ok)

    # 3. Follower state machine reactions
    f = Follower()
    f.jump(V2(200.0, 200.0))
    dt = 1.0 / 60.0

    # Walk/Run chase
    for i in range(45):
        f.step(dt, MouseSample(p=V2(200.0 + i * 14.0, 200.0)))
    check("chases moving pointer", f.pos.x > 500.0 and f.anim.act in (Act.WALK, Act.RUN), f"pos={f.pos.x:.1f} act={f.anim.act}")

    # Left click -> LEFT_PAW
    f.step(dt, MouseSample(p=V2(f.pos.x + 20.0, f.pos.y), left=True, left_clicks=1))
    check("left click triggers paw tap", f.anim.act is Act.LEFT_PAW and f.cue is Act.LEFT_PAW)

    # Drag (hold left button and move > 6px) -> DRAG
    drag_p = V2(f.pos.x + 20.0, f.pos.y)
    for i in range(1, 10):
        f.step(dt, MouseSample(p=V2(drag_p.x + i * 4.0, drag_p.y), left=True))
    check("drag triggers drag animation", f.anim.act is Act.DRAG, f"act={f.anim.act}")

    # Release and right click -> RIGHT_PAW
    for _ in range(35):
        f.step(dt, MouseSample(p=V2(f.pos.x, f.pos.y)))
    f.step(dt, MouseSample(p=V2(f.pos.x, f.pos.y), right=True, right_clicks=1))
    check("right click triggers right paw tap", f.anim.act is Act.RIGHT_PAW and f.cue is Act.RIGHT_PAW)

    # Release and middle/other click -> BOTH_PAWS
    for _ in range(35):
        f.step(dt, MouseSample(p=V2(f.pos.x, f.pos.y)))
    f.step(dt, MouseSample(p=V2(f.pos.x, f.pos.y), other=True, other_clicks=1))
    check("middle click triggers both paws", f.anim.act is Act.BOTH_PAWS and f.cue is Act.BOTH_PAWS)

    # Release and scroll -> ROLL
    for _ in range(35):
        f.step(dt, MouseSample(p=V2(f.pos.x, f.pos.y)))
    f.step(dt, MouseSample(p=V2(f.pos.x, f.pos.y), scroll=6.0))
    check("scroll triggers roll", f.anim.act is Act.ROLL)

    # Busy (opening an app) -> LOADING (mouse stationary while waiting for app)
    still_p = V2(f.pos.x, f.pos.y)
    for _ in range(90):
        f.step(dt, MouseSample(p=still_p))
    for _ in range(10):
        f.step(dt, MouseSample(p=still_p, busy=True))
    check("opening an app triggers loading spinner", f.anim.act is Act.LOADING, f"act={f.anim.act}")

    # Volume change -> MEOW
    f.step(dt, MouseSample(p=V2(f.pos.x, f.pos.y), volume=0.75))
    check("volume change triggers meow", f.anim.act is Act.MEOW and f.cue is Act.MEOW)

    # Hard shake -> FALL
    f2 = Follower()
    f2.jump(V2(400.0, 400.0))
    hit_fall = False
    for i in range(60):
        x = 400.0 + (90.0 if (i // 3) % 2 == 0 else -90.0)
        f2.step(dt, MouseSample(p=V2(x, 400.0)))
        if f2.anim.act is Act.FALL:
            hit_fall = True
            break
    check("hard shake triggers dizzy fall", hit_fall)

    # Gentle shake -> PURR
    f3 = Follower()
    f3.jump(V2(400.0, 400.0))
    hit_purr = False
    for i in range(180):
        x = 400.0 + 26.0 * math.sin(i * 0.45)
        f3.step(dt, MouseSample(p=V2(x, 400.0)))
        if f3.anim.act is Act.PURR:
            hit_purr = True
            break
    check("gentle shake triggers purr", hit_purr)

    # Idle -> Sit -> Sleep
    f4 = Follower()
    f4.jump(V2(300.0, 300.0))
    saw_sit = False
    saw_sleep = False
    for _ in range(500):
        f4.step(0.1, MouseSample(p=V2(300.0, 300.0)))
        if f4.anim.act is Act.SIT:
            saw_sit = True
        if f4.anim.act is Act.SLEEP:
            saw_sleep = True
    check("idle transitions to sit and sleep", saw_sit and saw_sleep)

    # Left alone with a toy: plays, then stops as soon as the mouse moves; sleeps later than without one
    from .pose import Animator
    from .toys import REAL, TOY_LIST, Plaything

    f5 = Follower()
    f5.toy = Plaything.ANY
    f5.jump(V2(300.0, 300.0))
    played_at = None
    for i in range(400):
        f5.step(0.1, MouseSample(p=V2(300.0, 300.0)))
        if f5.anim.act is Act.PLAY and played_at is None:
            played_at = i * 0.1
    slept = f5.anim.act is Act.SLEEP
    for _ in range(3):
        f5.step(0.1, MouseSample(p=V2(420.0, 300.0)))
    check("left alone it plays with a toy, then stops when the mouse moves",
          played_at is not None and 10.0 < played_at < 15.0 and not slept and f5.anim.act is not Act.PLAY and f5.calm < 0.5,
          f"played at {played_at}, act {f5.anim.act}")
    f6 = Follower()
    f6.toy = Plaything.YARN
    f6.jump(V2(300.0, 300.0))
    played = False
    for _ in range(400):
        f6.step(0.1, MouseSample(p=V2(300.0, 300.0), typed=True))
        played = played or f6.anim.act is Act.PLAY
    check("typing keeps it from playing", not played)

    toys_ok = True
    for k in REAL:
        for t in (0.3, 1.9, 3.5, 5.0):
            a = Animator()
            a.toys = k
            a.play(Act.PLAY)
            a.seek(t)
            sp = k.spot(t)
            if a.toy is not k or a.toy_show != 1.0 or not all(math.isfinite(x) for x in (sp.p.x, sp.p.y, sp.p.z, sp.turn)):
                toys_ok = False
    pics = [_nonzero_pixels(Plaything.picture(k, 46)) for k in TOY_LIST]
    check("all toys move, pose and draw", toys_ok and all(n > 20 for n in pics), str(pics))

    # The duck pecks at the pointer once per click, also while the button stays down
    pecks_ok = True
    for act in (Act.LEFT_PAW, Act.RIGHT_PAW, Act.BOTH_PAWS):
        a = Animator()
        a.animal, a.held = Animal.DUCK, True
        a.play(act)
        near = []
        for _ in range(60):
            a.step(1.0 / 60.0)
            near.append(math.dist(bill_tip(a.pose), (POINTER.x, POINTER.y, POINTER.z)))
        down = [d < 12.0 for d in near]
        pecks_ok &= min(near) < 4.0 and sum(b and not n for n, b in zip([False] + down, down)) == 1 and not down[-1]
    check("the duck pecks once per click", pecks_ok)

    # 4. All 6 superhero powers generate and render sparks
    heroes = [s for s in BUILTINS if s.power is not Power.NONE]
    powers_ok = True
    for s in heroes:
        pw = Powers()
        for i in range(25):
            feet = V2(60.0 + i * 12.0, 100.0)
            pw.step(dt, s.power, s, feet, 0.9, Act.RUN, Act.LEFT_PAW if i == 10 else None, V2(feet.x + 25.0, feet.y))
        sp = pw.sparks(s, 0.9)
        img = Renderer.shared().render_sparks(sp, 0.0, 0.0, 400.0, 220.0, 200, 110)
        if len(sp) == 0 or _nonzero_pixels(img) < 10:
            powers_ok = False
            check(f"hero power {s.id}", False)
    check(f"all {len(heroes)} superhero powers render sparks", powers_ok)

    # 5. Settings & custom style persistence
    old_env = os.environ.get("CATCURSOR_DIR")
    with tempfile.TemporaryDirectory(prefix="catcursor-test-") as td:
        os.environ["CATCURSOR_DIR"] = td
        try:
            m1 = Model()
            m1.edit(lambda st: setattr(st, "fur", "123456"))
            m1.update_setting("size", 96.0)
            m1.save()
            m2 = Model()
            check(
                "settings and custom styles persist across restart",
                len(m2.custom) == 1 and m2.current.fur == "123456" and abs(m2.set.size - 96.0) < 0.1,
            )
            m2.remove(m2.current)
            check("delete custom style falls back to Midnight", len(m2.custom) == 0 and m2.current.id == "midnight")
        finally:
            if old_env is None:
                os.environ.pop("CATCURSOR_DIR", None)
            else:
                os.environ["CATCURSOR_DIR"] = old_env

    # 6. App icon & head icon render cleanly
    icon_img = Still.app_icon(BUILTINS[0], 128)
    head_img = Still.head(BUILTINS[0], 64)
    check("app icon and tray head render", _nonzero_pixels(icon_img) > 4000 and _nonzero_pixels(head_img) > 500)

    # 7. Wayland XCursor + Plasma 6 scalable SVG cursor theme generator
    from .cursor_hide import BLANK_THEME, DOT_THEME, build_xcursor_bytes, install_cursor_themes
    dot_cur = build_xcursor_bytes(dot=True)
    blank_cur = build_xcursor_bytes(dot=False)
    check(
        "Wayland XCursor dot and blank binaries are valid",
        dot_cur[:4] == b"Xcur" and blank_cur[:4] == b"Xcur" and len(dot_cur) == len(blank_cur) and dot_cur != blank_cur,
    )
    pic = QImage(10, 20, QImage.Format.Format_ARGB32_Premultiplied)
    pic.fill(0xFFFF0000)
    pic_center = build_xcursor_bytes(dot=True, sizes=(24,), picture=pic)
    pic_tip = build_xcursor_bytes(dot=True, sizes=(24,), picture=pic, tip=True)
    import struct as _struct
    # image chunk starts after 16-byte header + 12-byte TOC; xhot/yhot are its 7th/8th uint32
    hot_c = _struct.unpack_from("<II", pic_center, 28 + 24)
    hot_t = _struct.unpack_from("<II", pic_tip, 28 + 24)
    check(
        "own pointer picture replaces the dot with the right click point",
        pic_center[:4] == b"Xcur" and hot_c == (12, 12) and hot_t == (0, 0)
        and pic_center != build_xcursor_bytes(dot=True, sizes=(24,)),
    )
    old_icons = os.environ.get("CATCURSOR_ICONS_DIR")
    with tempfile.TemporaryDirectory(prefix="catcursor-icons-") as td:
        os.environ["CATCURSOR_ICONS_DIR"] = td
        try:
            install_cursor_themes("breeze_cursors")
            ok_themes = all(
                (Path(td) / name / "cursors" / "default").is_file()
                and (Path(td) / name / "cursors_scalable" / "default" / "default.svg").is_file()
                and (Path(td) / name / "cursors_scalable" / "default" / "metadata.json").is_file()
                for name in (DOT_THEME, BLANK_THEME)
            )
            check("cursor themes include both XCursor and Plasma 6 SVG", ok_themes)
            install_cursor_themes("breeze_cursors", pic, True)
            svg = (Path(td) / DOT_THEME / "cursors_scalable" / "default" / "default.svg").read_text()
            meta = (Path(td) / DOT_THEME / "cursors_scalable" / "default" / "metadata.json").read_text()
            check("own pointer picture goes into the Plasma 6 SVG", "data:image/png;base64," in svg and '"hotspot_x": 0' in meta)
        finally:
            if old_icons is None:
                os.environ.pop("CATCURSOR_ICONS_DIR", None)
            else:
                os.environ["CATCURSOR_ICONS_DIR"] = old_icons

    # 7a. Languages: every shipped one loads, and a file from anyone is checked before use
    from .lang import L, Lang, Language, Problem

    Lang.load()
    codes = sorted(l.code for l in Lang.all)
    en = Lang.english.texts if Lang.english else {}
    check("shipped languages load", {"en", "es", "fr", "ja", "zh-Hans"} <= set(codes), str(codes))
    Lang.use("ja")
    ja_menu = L("menu.quit")
    Lang.use("")
    Lang.now = Lang.english
    check("texts follow the language, and Linux-only ones fall back to English",
          ja_menu != "Quit Cat Cursor" and L("menu.quit") == "Quit Cat Cursor" and L("edit.copyName", name="Fox") == "My Fox"
          and L("pointer.dot") == "Use the dot" and Lang.match(["zh-TW"]) is None and Lang.match(["zh-CN"]).code == "zh-Hans")

    def refused(data: bytes) -> str:
        try:
            Language(data, "x", english=en)
            return ""
        except Problem as e:
            return str(e)

    good = Language(
        b'{"language": "Test\\u0007", "code": "tt", "texts": {"menu.quit": "Q", "nope": "x", "delete.ask": "no slot", '
        b'"edit.copyName": "Mine {name}", "menu.off": "' + b"x" * 700 + b'", "state.on": 5}}', "x", english=en)
    check("untrusted language files are checked",
          refused(b"{oops") == "language.badJson" and refused(b"[1]") == "language.badJson"
          and refused(b'{"language": "X", "texts": {}}') == "language.badEmpty" and refused(b" " * 1_000_001) == "language.badJson"
          and good.name == "Test" and set(good.texts) == {"menu.quit", "edit.copyName"},
          str(good.texts.keys()))
    from .model import Model as _M

    check("copy names don't pile up", _M.copy_name("Fox") == "My Fox" and _M.copy_name("My Fox") == "My Fox")

    from .sounds import Sounds

    acts = (Act.LEFT_PAW, Act.RIGHT_PAW, Act.BOTH_PAWS, Act.ROLL, Act.PURR, Act.FALL, Act.MEOW)
    names = {a: [Sounds.shared()._name_for(x, a) for x in acts] for a in (Animal.CAT, Animal.DUCK)}
    check("the duck quacks where the others purr, the cat keeps its own",
          names[Animal.CAT] == ["tap", "tap2", "tap2", "roll", "purr", "fall", "voice-cat"]
          and names[Animal.DUCK] == ["tap", "tap2", "tap2", "roll-duck", "voice-duck", "fall", "voice-duck"], str(names))

    # 7b. Own pointer picture is copied in, replaced cleanly, and survives a restart
    old_env = os.environ.get("CATCURSOR_DIR")
    with tempfile.TemporaryDirectory(prefix="catcursor-pointer-") as td:
        os.environ["CATCURSOR_DIR"] = td
        try:
            src = Path(td) / "src" / "arrow.png"
            src.parent.mkdir()
            pic.save(str(src), "PNG")
            bad = Path(td) / "src" / "bad.png"
            bad.write_text("not a picture")
            pm = Model()
            ok_pick = pm.set_pointer_picture(str(src)) and pm.set_pointer_picture(str(src))
            first = pm.set.pointer_image
            ok_bad = not pm.set_pointer_picture(str(bad)) and pm.set.pointer_image == first
            pm.update_setting("pointer_tip", True)
            pm.save()
            pm2 = Model()
            kept = pm2.set.pointer_image == first and pm2.set.pointer_tip
            pm2.set_pointer_picture("")
            leftovers = [f for f in Path(td).iterdir() if f.suffix == ".png"]
            check(
                "own pointer picture is stored, kept, and removed cleanly",
                ok_pick and ok_bad and kept and pm2.set.pointer_image == "" and not leftovers,
            )
        finally:
            if old_env is None:
                os.environ.pop("CATCURSOR_DIR", None)
            else:
                os.environ["CATCURSOR_DIR"] = old_env

    # 8. Native Wayland ext_idle_notifier_v1 symbols exported from _catshader.so
    sh_lib = Renderer.shared()._lib
    has_idle_syms = all(
        hasattr(sh_lib, sym)
        for sym in ("wl_idle_start", "wl_idle_is_active", "wl_idle_version", "wl_idle_poll", "wl_idle_stop")
    )
    check("native Wayland ext_idle_notifier_v1 symbols present", has_idle_syms)

    print("ALL LOGIC TESTS PASSED" if ok else "SOME LOGIC TESTS FAILED")
    return ok


def run_studio_test(out_dir: str) -> bool:
    from .studio import StudioWindow

    Path(out_dir).mkdir(parents=True, exist_ok=True)
    old_env = os.environ.get("CATCURSOR_DIR")
    with tempfile.TemporaryDirectory(prefix="catcursor-studio-") as td:
        os.environ["CATCURSOR_DIR"] = td
        try:
            m = Model()
            win = StudioWindow(m, backend_label="Test", can_hide_cursor=True)
            win.show()
            QCoreApplication.processEvents()
            # Every move, tab, tile, slider, look and style
            done = win.press_everything()
            m.select("voltpaw")
            m.update_setting("language", "fr")
            QCoreApplication.processEvents()
            french = win._moves[Act.PLAY].text() == "Jouer"
            m.update_setting("language", "")
            QCoreApplication.processEvents()
            win.open_tab(3)
            QCoreApplication.processEvents()
            pix = win.grab()
            shot = Path(out_dir) / "studio-test.png"
            pix.save(str(shot), "PNG")
            win.close()
            QCoreApplication.processEvents()
            ok = shot.is_file() and shot.stat().st_size > 5000 and len(done) > 60 and french
            print(f"Studio test: {'PASS' if ok else 'FAIL'} ({len(done)} presses, {shot})")
            return ok
        finally:
            if old_env is None:
                os.environ.pop("CATCURSOR_DIR", None)
            else:
                os.environ["CATCURSOR_DIR"] = old_env
