"""The settings window: a live preview with every move, the style and cursor settings in six drawn tabs, and the shelf of styles."""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QCoreApplication, QLocale, QPoint, QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontMetrics, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .effects import draw_effects, with_toy_under
from .lang import L, Lang, Problem, base
from .look import Look
from .maths import V2, frac, wrap_angle
from .model import Model
from .play import C, Drawn, Ring, FlowLayout, PlaySlider, PlaySwitch, Swatches, Tile, draw_ball, draw_bit, draw_bubble, draw_face, draw_power
from .pose import ACT_LIST, Act, Animator
from .powers import Powers
from .renderer import Renderer
from .rig import CANVAS_W, build_rig
from .still import Sticker, Still, Thumbs
from .style import ACCESSORY_LIST, ANIMAL_LIST, BILL, BUILTINS, PATTERN_LIST, POWER_LIST, Accessory, Animal, Pattern, Power, Style
from .toys import TOY_LIST, Plaything

EMOJI_CHOICES = [
    "🐸", "🐱", "🦊", "🐰", "🐻", "🐶", "🐼", "🐨",
    "🐯", "🦁", "🐮", "🐷", "🐙", "🦋", "🐝", "🦄",
    "🦖", "🦕", "🐧", "🦉", "👻", "🤖", "👾", "🚀",
    "⭐", "🔥", "⚡", "❄️", "🍕", "🍩", "🌮", "🎮",
]

# The six tabs: what each is called, and the part of the cat drawn on it.
TABS = [("edit.coat", "coat"), ("edit.face", "pupilSize"), ("edit.shape", "ears"), ("edit.extras", "extras"), ("edit.sticker", "edge"), ("tab.cursor", "size")]
CURSOR_TAB = 5


def _mix(a: str, b: str, k: float) -> str:
    x, y = C(a), C(b)
    return "%02X%02X%02X" % tuple(round(p + (q - p) * k) for p, q in ((x.red(), y.red()), (x.green(), y.green()), (x.blue(), y.blue())))


def studio_qss(k: Look) -> str:
    return f"""
QMainWindow, QWidget#StudioRoot {{ background-color: #{k.page}; color: #111111; font-size: 13px; }}
QWidget#StudioRoot QLabel {{ background: transparent; color: #111111; }}
QFrame#PanelCard {{ background-color: #{k.card}; border-radius: 16px; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 6px 2px 6px 0; }}
QScrollBar::handle:vertical {{ background: rgba(0,0,0,51); min-height: 28px; border-radius: 3px; }}
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{ background: rgba(0,0,0,102); }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0 4px 2px 4px; }}
QScrollBar::handle:horizontal {{ background: rgba(0,0,0,51); min-width: 28px; border-radius: 3px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QPushButton.pill {{ background-color: #{k.card}; color: #111111; border: 2px solid transparent; border-radius: 14px; padding: 0 11px; min-height: 24px; max-height: 24px; font-size: 12.5px; }}
QPushButton.pill:hover {{ background-color: #{_mix(k.card, '000000', 0.08)}; }}
QPushButton.pill:pressed {{ background-color: #{_mix(k.card, '000000', 0.16)}; }}
QPushButton.pill[on="true"] {{ background-color: #{k.accent}; color: #{k.ink}; font-weight: 600; }}
QPushButton.pill[soft="true"] {{ background-color: rgba(0,0,0,20); }}
QPushButton.pill:disabled {{ color: rgba(17,17,17,115); }}
QPushButton.pill:focus {{ border-color: #1D1D1F; }}
QLineEdit {{ background: #FFFFFF; color: #111111; border: 1px solid rgba(0,0,0,51); border-radius: 10px; padding: 0 7px; min-height: 30px; }}
QLineEdit:focus {{ border: 2px solid #{k.accent}; }}
QToolTip {{ color: #111111; background: #FFFFFF; border: 1px solid rgba(0,0,0,40); }}
"""


def _flip(w: QWidget, key: str, on: bool) -> None:
    if w.property(key) == ("true" if on else "false"):
        return
    w.setProperty(key, "true" if on else "false")
    w.style().unpolish(w)
    w.style().polish(w)


class HorizontalWheelScrollArea(QScrollArea):
    """The shelf of styles scrolls sideways with the wheel."""

    def wheelEvent(self, event) -> None:
        d = event.angleDelta()
        step = d.y() if abs(d.y()) > abs(d.x()) else d.x()
        bar = self.horizontalScrollBar()
        bar.setValue(bar.value() - step)
        event.accept()


class EmojiPickerDialog(QDialog):
    def __init__(self, on_pick: Callable[[str], None], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(L("edit.emojiList"))
        self.setStyleSheet(f"background-color: #{Look.now.card}; color: #181818;")
        grid = QGridLayout(self)
        grid.setSpacing(6)
        grid.setContentsMargins(12, 12, 12, 12)
        for i, em in enumerate(EMOJI_CHOICES):
            b = QPushButton(em)
            b.setFixedSize(42, 42)
            b.setStyleSheet(
                "QPushButton { font-size: 22px; background: #FFFFFF; border: 1px solid #D8D8D4; border-radius: 8px; }"
                f"QPushButton:hover {{ background: #{Look.now.accent}; }}"
            )
            b.clicked.connect(lambda checked=False, e=em: (on_pick(e), self.accept()))
            grid.addWidget(b, i // 8, i % 8)


def window_modal(d: QDialog, then: Callable[[], None] = lambda: None) -> QDialog:
    """Shows a dialog that blocks only its own window, and calls then() when it is accepted.
    exec() and the static getters block the whole app, and on Wayland that also stops the desktop cat repainting."""
    d.setWindowModality(Qt.WindowModality.WindowModal)
    d.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
    d.accepted.connect(then)
    d.show()
    return d


class StageWidget(QWidget):
    """The live preview: drag to turn it; powers and toys show here too."""

    def __init__(self, model: Model, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.model = model
        self.anim = Animator()
        self.act = Act.IDLE
        self.bones = False
        self._cue: Optional[Act] = None
        self.powers = Powers()
        self._last_t = time.monotonic()
        self._drag_x: Optional[float] = None
        self.setFixedHeight(326)
        self.setMinimumWidth(436)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        # 30 FPS keeps the window smooth without starving the 60 FPS desktop overlay
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    def play(self, a: Act) -> None:
        self.act = a
        self._cue = a
        if a is Act.PLAY:
            self.anim.toys = Plaything.read(self.model.set.toy)
        self.anim.play(a, restart=True)
        self.update()

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag_x = e.position().x()

    def mouseMoveEvent(self, e) -> None:
        if self._drag_x is not None:
            dx = e.position().x() - self._drag_x
            self._drag_x = e.position().x()
            self.anim.heading = wrap_angle(self.anim.heading + dx * 0.014)
            self.update()

    def mouseReleaseEvent(self, e) -> None:
        self._drag_x = None

    def _tick(self) -> None:
        h = self.window().windowHandle()
        if not self.isVisible() or self.window().isMinimized() or (h is not None and not h.isExposed()):
            return  # nobody sees it (another workspace, minimised): 4 to 5 ms a frame saved
        now = time.monotonic()
        dt = max(0.001, min(0.05, now - self._last_t))
        self._last_t = now
        self.anim.gait = 2.7 if self.act is Act.RUN else 1.5
        if self.anim.finished:
            self.anim.play(self.act, restart=True)
        s = self.model.current
        self.anim.animal = s.animal
        self.anim.step(dt)
        k = 436.0 / CANVAS_W
        h = self.anim.heading
        v = 420.0 if self.anim.act is Act.RUN else 0.0
        feet = V2(120.0 * k, 58.0 * k)
        paw = V2(feet.x + math.cos(h) * 33.0 * k, feet.y + math.sin(h) * 14.0 * k)
        drift = V2(-math.cos(h) * v * k, -math.sin(h) * v * 0.42 * k)
        self.powers.step(dt, Power.NONE if s.animal is Animal.PICTURE else s.power, s, feet, k, self.anim.act, self._cue, paw, drift=drift)
        self._cue = None
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        w = float(self.width())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 14))
        p.drawEllipse(QRectF(w * 0.5 - 150.0, 174.0, 300.0, 126.0))
        stage_w, stage_h = 436.0, 400.0
        dest = QRectF((w - stage_w) * 0.5, -57.0, stage_w, stage_h)
        s = self.model.current
        rw, rh = 280, 256  # drawn smaller and scaled up: much faster, and still sharp enough
        rk = rw / CANVAS_W
        if not self.powers.empty:
            sp = self.powers.sparks(s, stage_w / CANVAS_W)
            p.drawImage(dest, Renderer.shared().render_sparks(sp, 0.0, 0.0, stage_w, stage_h, rw, rh))
        if s.animal is Animal.PICTURE:
            img = QImage(rw, rh, QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(Qt.GlobalColor.transparent)
            ip = QPainter(img)
            Sticker.draw_live(ip, self.anim, s, rk, h_px=float(rh))
            ip.end()
        else:
            rf = build_rig(
                self.anim.pose, s,
                heading=self.anim.heading + self.anim.spin,
                eyes=self.anim.eyes,
                spinner=frac(self.anim.time) if self.anim.act is Act.LOADING else -1.0,
                time=self.anim.time,
                wind=self.anim.wind,
            )
            img = Renderer.shared().render_character(rf, rw, rh, rk)
            img = with_toy_under(img, self.anim, rk, canvas_h_px=float(rh))
            ip = QPainter(img)
            draw_effects(ip, self.anim, rf, s, rk, canvas_h_px=float(rh), bones=self.bones)
            ip.end()
        p.drawImage(dest, img)
        p.end()


class Hello(Ring, QAbstractButton):
    """The language button: the cat says hello in the language it speaks, and the language's name follows, for people who can't read it."""

    def __init__(self, word: str, name: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.word, self.name = word, name
        self._wf = QFont(self.font())
        self._wf.setPixelSize(13)
        self._wf.setWeight(QFont.Weight.Black)
        self._nf = QFont(self.font())
        self._nf.setPixelSize(13)
        self._nf.setWeight(QFont.Weight.DemiBold)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(f"{L('language.title')}: {name}")
        self.setToolTip(L("language.title"))

    def _bubble_w(self) -> int:
        return QFontMetrics(self._wf).horizontalAdvance(self.word) + 22

    def sizeHint(self) -> QSize:
        return QSize(self._bubble_w() + 7 + QFontMetrics(self._nf).horizontalAdvance(self.name) + 4, 34)

    def paintEvent(self, _e) -> None:
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self.isDown():
            g.setOpacity(0.65)
        bw = self._bubble_w()
        g.save()
        g.translate(0, 3)
        draw_bubble(g, bw, 30, QColor(255, 255, 255))
        g.restore()
        g.setFont(self._wf)
        g.setPen(C("111111"))
        g.drawText(QRectF(0, 3, bw, 23), Qt.AlignmentFlag.AlignCenter, self.word)
        g.setFont(self._nf)
        g.drawText(QRectF(bw + 7, 0, self.width() - bw - 7, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.name)
        if self.ring():
            g.setBrush(Qt.BrushStyle.NoBrush)
            g.setPen(C("1D1D1F"))
            g.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        g.end()


class LanguageCard(Ring, QAbstractButton):
    """One language in the list: its cat's hello in a big bubble, and its name."""

    def __init__(self, word: str, name: str, on: bool, style: Style, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.word, self.name, self.on, self._style = word, name, on, style
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(name)
        self.setFixedHeight(46 + 3 + 32)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, _e) -> None:
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self.isDown():
            g.setOpacity(0.65)
        w = float(self.width())
        draw_bubble(g, w, 46, C(Look.now.accent if self.on else "FFFFFF"))
        f = QFont(self.font())
        f.setPixelSize(17)
        f.setWeight(QFont.Weight.Black)
        fm = QFontMetrics(f)
        while fm.horizontalAdvance(self.word) > w - 20 and f.pixelSize() > 9:
            f.setPixelSize(f.pixelSize() - 1)
            fm = QFontMetrics(f)
        g.setFont(f)
        g.setPen(C(Look.now.ink if self.on else "111111"))
        g.drawText(QRectF(10, 0, w - 20, 39), Qt.AlignmentFlag.AlignCenter, self.word)
        draw_face(g, 11, 49 + 12.8, 0.5, self._style)
        f = QFont(self.font())
        f.setPixelSize(12)
        f.setWeight(QFont.Weight.Bold if self.on else QFont.Weight.Medium)
        g.setFont(f)
        g.setPen(C("111111"))
        g.drawText(QRectF(27, 49, w - 27, 32), Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignVCenter, self.name)
        if self.ring():
            g.setBrush(Qt.BrushStyle.NoBrush)
            g.setPen(C("1D1D1F"))
            g.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
        g.end()


class StudioWindow(QMainWindow):
    def __init__(
        self,
        model: Model,
        backend_label: str = "Linux",
        can_hide_cursor: bool = False,
        initial_tab: int = 0,
        backend_provider: Optional[Callable[[], str]] = None,
    ) -> None:
        super().__init__()
        self.model = model
        self._backend_label = backend_label
        self._backend_provider = backend_provider
        self._can_hide_cursor = can_hide_cursor
        self.tab = CURSOR_TAB if initial_tab == 1 else 0
        self._form = ""
        self._listed: list[str] = []
        self._dressed = ("", "")
        self._updates: list[Callable[[Style], None]] = []
        self._pictures: list[Callable[[Style], None]] = []  # slower ones: tile pictures, after a short wait
        self._gallery: dict[str, Tile] = {}
        self._popup: Optional[QFrame] = None

        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.timeout.connect(self._pictures_now)

        self.setWindowTitle("Cat Cursor")
        self.resize(1010, 780)
        self.setMinimumSize(910, 700)
        self.stage = StageWidget(model)

        self._dress()
        self.model.changed.connect(self._on_changed)
        self.model.promoted.connect(self._on_promoted)
        self.model.structure_changed.connect(self._refresh)
        self.model.settings_changed.connect(self._on_settings)

    # ---- the window
    def _dress(self) -> None:
        """Builds everything. Done again when the language or the look changes, as all the words and colours do."""
        self._dressed = (Lang.now.id if Lang.now else "", Look.now.id)
        self.setStyleSheet(studio_qss(Look.now))
        f = QFont(self.font())
        f.setFamilies(Lang.font_families())
        self.setFont(f)
        old = self.centralWidget()
        if old is not None:
            self.stage.setParent(None)
            old.deleteLater()
        self._form, self._listed = "", []
        self._gallery.clear()

        root = QWidget()
        root.setObjectName("StudioRoot")
        self.setCentralWidget(root)
        all_v = QVBoxLayout(root)
        all_v.setContentsMargins(20, 14, 20, 14)
        all_v.setSpacing(6)

        # Title, look, language and the main switch
        head = QHBoxLayout()
        head.setSpacing(0)
        self._badge = QLabel()
        self._badge.setFixedSize(36, 36)
        head.addWidget(self._badge)
        head.addSpacing(10)
        title = QLabel("Cat Cursor")
        title.setStyleSheet("font-size: 17px; font-weight: 700;")
        head.addWidget(title)
        head.addStretch(1)
        pair = QFrame()
        pair.setStyleSheet("QFrame { background: rgba(0,0,0,20); border-radius: 16px; }")
        pl = QHBoxLayout(pair)
        pl.setContentsMargins(2, 2, 2, 2)
        pl.setSpacing(0)
        self._looks: list[Drawn] = []
        for k in ("yarn", "parts"):
            def face(g: QPainter, r: QRectF, on: bool, k=k) -> None:
                if on:
                    g.setPen(Qt.PenStyle.NoPen)
                    g.setBrush(QColor(255, 255, 255))
                    g.drawRoundedRect(r, 14, 14)
                c = r.center()
                if k == "yarn":
                    draw_ball(g, c.x(), c.y(), 10, "C23A54", 0)
                else:
                    g.save()
                    g.translate(c.x() - 12, c.y() - 12)
                    draw_bit(g, "ears", 24, 0.8, self.model.current)
                    g.restore()

            b = Drawn(36, 28, face, f"{L('look.title')}: {L('look.' + k)}")
            b.on = Look.now.id == k
            b.clicked.connect(lambda _c=False, k=k: self.model.update_setting("look", k))
            pl.addWidget(b)
            self._looks.append(b)
        head.addWidget(pair)
        head.addSpacing(14)
        self._globe = Hello(L("word.meow"), Lang.now.name if Lang.now else "English")
        self._globe.clicked.connect(self._languages)
        head.addWidget(self._globe)
        head.addSpacing(18)
        self._power = PlaySwitch("", lambda: self.model.current, plain=True, size=13.0)
        self._power.setAccessibleName("Cat Cursor")
        self._power.clicked.connect(lambda: self.model.toggle(self._power.isChecked()))
        head.addWidget(self._power)
        all_v.addLayout(head)

        mid = QHBoxLayout()
        mid.setSpacing(18)
        left = QVBoxLayout()
        left.setSpacing(12)
        left.addWidget(self.stage)
        corner = self.stage.layout()
        if corner is None:
            corner = QHBoxLayout(self.stage)
            corner.setContentsMargins(0, 0, 0, 0)
        while corner.count():  # words from the last language
            it = corner.takeAt(0)
            if it.widget():
                it.widget().hide()  # deleteLater waits for the event loop: until then both languages would show
                it.widget().deleteLater()
        corner.addStretch(1)
        turn = QLabel(L("stage.turn"))
        turn.setStyleSheet(f"color: #{Look.now.soft}; font-size: 11.5px;")
        corner.addWidget(turn, 0, Qt.AlignmentFlag.AlignBottom)
        corner.addSpacing(8)
        self._bones = self._pill(L("stage.bones"), self._toggle_bones)
        corner.addWidget(self._bones, 0, Qt.AlignmentFlag.AlignBottom)
        moves = QWidget()
        flow = FlowLayout(moves, gap=6)
        self._moves: dict[Act, QPushButton] = {}
        for a in ACT_LIST:
            b = self._pill(a.label, lambda a=a: self._play_act(a))
            flow.addWidget(b)
            self._moves[a] = b
        left.addWidget(moves)
        left.addStretch(1)
        mid.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(6)
        self._tabs: list[Drawn] = []
        for i, (key, part) in enumerate(TABS):
            def tab_face(g: QPainter, r: QRectF, on: bool, part=part) -> None:
                g.setPen(Qt.PenStyle.NoPen)
                g.setBrush(C(Look.now.accent if on else Look.now.card))
                g.drawRoundedRect(r, 14, 14)
                c = r.center()
                g.save()
                g.translate(c.x() - 17, c.y() - 17)
                draw_bit(g, part, 34, 0.62, self.model.current)
                g.restore()

            t = Drawn(0, 44, tab_face, L(key))
            t.clicked.connect(lambda _c=False, i=i: self.open_tab(i))
            row.addWidget(t)
            self._tabs.append(t)
        right.addLayout(row)
        card = QFrame()
        card.setObjectName("PanelCard")
        card.setFixedWidth(340)
        cv = QVBoxLayout(card)
        cv.setContentsMargins(0, 4, 2, 4)
        self._panel = QScrollArea()
        self._panel.setWidgetResizable(True)
        self._panel.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        cv.addWidget(self._panel)
        right.addWidget(card, 1)
        mid.addLayout(right)
        all_v.addLayout(mid, 1)

        # The shelf of styles
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 6, 0, 2)
        styles = QLabel(L("gallery.title"))
        styles.setStyleSheet("font-weight: 700;")
        bar.addWidget(styles)
        bar.addStretch(1)
        self._delete = self._pill(L("gallery.delete"), self._ask_delete)
        bar.addWidget(self._delete)
        bar.addSpacing(8)
        bar.addWidget(self._pill(L("gallery.copy"), self.model.duplicate))
        bar.addSpacing(8)
        bar.addWidget(self._pill(L("gallery.surprise"), lambda: self.model.add(Style.random_style())))
        all_v.addLayout(bar)
        self._shelf = HorizontalWheelScrollArea()
        self._shelf.setWidgetResizable(True)
        self._shelf.setFixedHeight(122)
        self._shelf.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        self._shelf_row = QHBoxLayout(inner)
        self._shelf_row.setContentsMargins(0, 0, 0, 10)
        self._shelf_row.setSpacing(8)
        self._shelf.setWidget(inner)
        all_v.addWidget(self._shelf)

        self._play_act(self.stage.act, sound=False)
        self._refresh()
        self._pictures_now()

    def _pill(self, text: str, then: Callable[[], None]) -> QPushButton:
        b = QPushButton(text)
        b.setProperty("class", "pill")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # its :focus ring is for keyboard users
        b.clicked.connect(lambda _c=False: then())
        return b

    def _on_changed(self) -> None:
        """Any edit: the cheap things now, pictures once the slider stops."""
        self.stage.update()
        self._fill()
        self._later.start(180)

    def _on_promoted(self) -> None:
        self._refresh()

    def _on_settings(self) -> None:
        if self._dressed != (Lang.now.id if Lang.now else "", Look.now.id):
            if self._popup is not None:
                self._popup.close()
            self._dress()
            return
        self._refresh()

    def _refresh(self) -> None:
        s = self.model.current
        on = self.model.set.enabled
        self._power.set_quietly(on)
        self._power.words.setText(L("state.on" if on else "state.off"))
        for b in self._looks:
            b.update()
        self._delete.setVisible(not s.is_builtin)
        self._bones.setEnabled(s.animal is not Animal.PICTURE)
        if s.animal is Animal.PICTURE and self.stage.bones:
            self._toggle_bones()
        self._sync_gallery()
        self._fill()
        self._later.start(180)

    def _pictures_now(self) -> None:
        s = self.model.current
        self._badge.setPixmap(self._px(Still.badge(s, 72), 36))
        self.setWindowIcon(QIcon(QPixmap.fromImage(Still.app_icon(s, 128))))
        t = self._gallery.get(s.id)
        if t is not None:
            t.picture = Thumbs.pixmap(s)
            t.label = s.title
            t.update()
        for u in self._pictures:
            u(s)
        for b in self._tabs + self._looks:
            b.update()

    def _px(self, img: QImage, side: int) -> QPixmap:
        px = QPixmap.fromImage(img)
        px.setDevicePixelRatio(img.width() / side)
        return px

    # ---- moves and bones
    def _play_act(self, a: Act, sound: bool = True) -> None:
        for act, b in self._moves.items():
            _flip(b, "on", act is a)
        self.stage.play(a)
        if sound:
            self.model.sound(a)

    def _toggle_bones(self) -> None:
        self.stage.bones = not self.stage.bones
        _flip(self._bones, "on", self.stage.bones)
        self.stage.update()

    # ---- the shelf
    def _sync_gallery(self) -> None:
        ordered = list(reversed(self.model.custom)) + list(BUILTINS)
        ids = [s.id for s in ordered]
        sel = self.model.current.id
        if ids != self._listed:
            self._listed = ids
            self._gallery.clear()
            while self._shelf_row.count():
                it = self._shelf_row.takeAt(0)
                if it.widget():
                    it.widget().deleteLater()
            for s in ordered:
                t = Tile(s.title, Thumbs.pixmap(s), side=72, lines=1)
                t.setFixedWidth(86)
                t.clicked.connect(lambda _c=False, sid=s.id: self.model.select(sid))
                self._shelf_row.addWidget(t)
                self._gallery[s.id] = t
            self._shelf_row.addStretch(1)
        for sid, t in self._gallery.items():
            if t.on != (sid == sel):
                t.on = sid == sel
                t.update()
        t = self._gallery.get(sel)
        if t is not None:
            QTimer.singleShot(0, lambda t=t: self._shelf.ensureWidgetVisible(t, 40, 0))

    def _ask_delete(self) -> None:
        s = self.model.current
        if s.is_builtin:
            return
        box = QMessageBox(QMessageBox.Icon.Warning, L("delete.title"), L("delete.ask", name=s.title) + " " + L("delete.warning"), parent=self)
        box.addButton(L("gallery.delete"), QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        window_modal(box)
        box.buttonClicked.connect(lambda b: self.model.remove(s) if box.buttonRole(b) == QMessageBox.ButtonRole.DestructiveRole else None)

    # ---- languages
    def _languages(self) -> None:
        if self._popup is not None:
            self._popup.close()
            return
        box = QFrame(self, Qt.WindowType.Popup)
        box.setObjectName("Talk")
        box.setStyleSheet(f"QFrame#Talk {{ background: #{Look.now.card}; border: 1px solid rgba(0,0,0,36); border-radius: 16px; }} QLabel {{ color: #111111; background: transparent; }}")
        box.setFixedWidth(316)
        v = QVBoxLayout(box)
        v.setContentsMargins(16, 14, 16, 10)
        v.setSpacing(0)
        head = QLabel(L("language.title"))
        head.setStyleSheet("font-size: 15px; font-weight: 700;")
        v.addWidget(head)
        v.addSpacing(10)
        grid_w = QWidget()
        grid = QGridLayout(grid_w)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        en_word = Lang.english.texts.get("word.meow", "MEOW!") if Lang.english else "MEOW!"
        chosen = self.model.set.language
        cards: list[tuple[str, object, str]] = [("", Lang.match(QLocale.system().uiLanguages()) or Lang.english, L("language.auto"))]
        cards += [(l.id, l, str(l)) for l in Lang.all]
        for i, (id, l, name) in enumerate(cards):
            on = (id == "" and all(x.id != chosen for x in Lang.all)) or (id != "" and id == chosen)
            word = l.texts.get("word.meow", en_word) if l is not None else en_word
            c = LanguageCard(word, name, on, self.model.current)
            c.clicked.connect(lambda _c=False, id=id: (box.close(), self.model.update_setting("language", id)))
            grid.addWidget(c, i // 2, i % 2)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sc.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }")
        sc.setWidget(grid_w)
        sc.setFixedHeight(min(330, grid_w.sizeHint().height() + 4))
        v.addWidget(sc)
        v.addSpacing(10)

        def act(key: str, then: Callable[[], None]) -> None:
            b = QPushButton(L(key))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet("QPushButton { background: rgba(0,0,0,15); color: #111111; border: 2px solid transparent; border-radius: 9px; padding: 0 11px; min-height: 26px; font-size: 12.5px; font-weight: 600; text-align: left; } QPushButton:hover { background: rgba(0,0,0,28); } QPushButton:focus { border-color: #1D1D1F; }")
            b.clicked.connect(lambda _c=False: (box.close(), QTimer.singleShot(0, then)))
            v.addWidget(b)
            v.addSpacing(6)

        act("language.add", self._add_language)
        act("language.create", self._create_language)
        if Lang.now is not None and Lang.now.file is not None:
            act("language.remove", self._remove_language)
        box.adjustSize()
        g = self._globe
        at = g.mapToGlobal(QPoint(g.width() - box.width(), g.height() + 6))
        box.move(at)
        self._popup = box
        box.destroyed.connect(lambda: setattr(self, "_popup", None))
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        box.show()

    def _tell(self, s: str, warn: bool = False) -> None:
        window_modal(QMessageBox(QMessageBox.Icon.Warning if warn else QMessageBox.Icon.Information, "Cat Cursor", s, QMessageBox.StandardButton.Ok, self))

    def _open_file(self, title: str, kinds: str, then: Callable[[str], None]) -> None:
        d = QFileDialog(self, title, "", kinds)
        d.setFileMode(QFileDialog.FileMode.ExistingFile)
        window_modal(d)
        d.fileSelected.connect(lambda p: p and then(p))

    def _add_language(self) -> None:
        self._open_file(L("language.pick"), "JSON (*.json)", self._add_language_file)

    def _add_language_file(self, path: str) -> None:
        try:
            l = Lang.add(path)
        except Problem as e:
            self._tell(L("language.bad", reason=L(str(e))))
            return
        except OSError as e:
            self._tell(str(e))
            return
        en = Lang.english.texts if Lang.english else {}
        done = sum(1 for k in l.texts if k in en and base(k) == k)
        total = sum(1 for k in en if base(k) == k)
        self.model.update_setting("language", l.id)
        Lang.use(l.id)  # the setting may already have named it
        self._on_settings()
        self._tell(L("language.added", name=l.name, done=str(done), total=str(total)))

    def _create_language(self) -> None:
        d = QFileDialog(self, L("language.create"), str(Path.home() / "my-language.json"), "JSON (*.json)")
        d.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        d.setDefaultSuffix("json")
        window_modal(d)
        d.fileSelected.connect(lambda p: p and self._create_language_file(p))

    def _create_language_file(self, path: str) -> None:
        try:
            Path(path).write_text(Lang.template(), encoding="utf-8")
        except OSError as e:
            self._tell(str(e))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))
        self._tell(L("language.created"))

    def _remove_language(self) -> None:
        try:
            Lang.remove(Lang.now)
        except OSError as e:
            self._tell(str(e))
            return
        self.model.update_setting("language", "")
        Lang.use("")
        self._on_settings()

    # ---- the form on the right. It is only rebuilt when different rows are needed, so typing keeps its place.
    def open_tab(self, i: int) -> None:
        self.tab = i
        self._form = ""
        if i == CURSOR_TAB and self._backend_provider is not None:
            self._backend_label = self._backend_provider()
        self._fill()
        self._panel.verticalScrollBar().setValue(0)

    def _fill(self) -> None:
        s = self.model.current
        pic = s.animal is Animal.PICTURE
        open_ = 0 if pic and 0 < self.tab < 4 else self.tab
        for i, t in enumerate(self._tabs):
            t.on = i == open_
            t.setVisible(not (pic and 0 < i < 4))
            t.update()
        need = "cursor" if open_ == CURSOR_TAB else f"{open_} {s.animal.value} {s.pattern is Pattern.SOLID} {s.pattern.value >= 6} {s.accessory is Accessory.NONE} {s.accessory is Accessory.CAP} {s.power is Power.NONE}"
        if need != self._form:
            focused = self.focusWidget()
            was = focused.accessibleName() if focused is not None and self._panel.isAncestorOf(focused) else ""
            keep = self._panel.verticalScrollBar().value() if need.split(" ")[0] == self._form.split(" ")[0] else 0
            self._form = need
            self._updates.clear()
            self._pictures.clear()
            side = QWidget()
            self._side = QVBoxLayout(side)
            self._side.setContentsMargins(14, 12, 14, 14)
            self._side.setSpacing(0)
            head = QLabel(L(TABS[open_][0]))
            head.setStyleSheet("font-size: 15px; font-weight: 700;")
            self._side.addWidget(head)
            self._side.addSpacing(10)
            if open_ == CURSOR_TAB:
                self._cursor_form()
            else:
                self._style_form(s, open_)
            self._side.addStretch(1)
            old = self._panel.takeWidget()
            if old is not None:
                old.deleteLater()  # a tile in it may be the one being clicked
            self._panel.setWidget(side)
            if keep:
                QTimer.singleShot(0, lambda: self._panel.verticalScrollBar().setValue(keep))
            if was:
                for w in side.findChildren(QWidget):
                    if w.accessibleName() == was and w.focusPolicy() != Qt.FocusPolicy.NoFocus:
                        w.setFocus()
                        break
            for u in self._pictures:
                u(s)
        for u in self._updates:
            u(s)

    def _row(self, t: str, w: QWidget) -> None:
        l = QLabel(t)
        l.setStyleSheet("font-size: 12.5px; font-weight: 600;")  # no CSS margins here: they indent a QLabel
        if not w.accessibleName():
            w.setAccessibleName(t)
        self._side.addWidget(l)
        self._side.addSpacing(4)
        self._side.addWidget(w)
        self._side.addSpacing(11)

    def _note(self, t: str) -> QLabel:
        n = QLabel(t)
        n.setWordWrap(True)
        n.setStyleSheet(f"font-size: 12px; color: #{Look.now.soft};")
        self._side.addWidget(n)
        self._side.addSpacing(10)
        return n

    def _line(self) -> None:
        f = QFrame()
        f.setFixedHeight(1)
        f.setStyleSheet("background: rgba(0,0,0,26);")
        self._side.addSpacing(4)
        self._side.addWidget(f)
        self._side.addSpacing(12)

    def _words(self, t: str, get: Callable[[Style], str], put: Callable[[Style, str], None], max_len: int = 40) -> QLineEdit:
        b = QLineEdit()
        b.setMaxLength(max_len)
        b.textEdited.connect(lambda v: self.model.edit(lambda st: put(st, v)))

        def upd(s: Style) -> None:
            if b.text() != get(s) and not (b.hasFocus() and not b.text().strip()):  # emptying the box to retype is fine
                b.setText(get(s))

        self._updates.append(upd)
        self._row(t, b)
        return b

    def _pick(self, t: str, names: list[str], get: Callable[[Style], int], put: Callable[[Style, int], None], picture: Optional[Callable[[Style, int], None]] = None) -> None:
        """Choices shown as pictures of the character itself."""
        w = QWidget()
        grid = QGridLayout(w)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        tiles: list[Tile] = []
        for i, name in enumerate(names):
            tile = Tile(name, side=50)
            tile.setAccessibleName(f"{t}: {name}")
            tile.clicked.connect(lambda _c=False, i=i: self.model.edit(lambda st: put(st, i), structural=True))
            grid.addWidget(tile, i // 4, i % 4)
            tiles.append(tile)
        for c in range(4):
            grid.setColumnStretch(c, 1)

        def on(s: Style) -> None:
            for i, tile in enumerate(tiles):
                if tile.on != (get(s) == i):
                    tile.on = get(s) == i
                    tile.update()

        def pictures(s: Style) -> None:
            for i, tile in enumerate(tiles):
                c = s.copy()
                (picture or put)(c, i)
                c.id = c.name = ""
                tile.picture = Thumbs.pixmap(c)
                tile.update()

        self._updates.append(on)
        self._pictures.append(pictures)
        self._row(t, w)

    def _slide(self, t: str, bit: str, lo: float, hi: float, get: Callable[[Style], float], put: Callable[[float], None]) -> PlaySlider:
        b = PlaySlider(lambda: self.model.current, bit, lo, hi, get(self.model.current))
        b.valueChanged.connect(put)

        def upd(s: Style) -> None:
            b.set_value(get(s))
            b.update()

        self._updates.append(upd)
        self._row(t, b)
        return b

    def _style_slide(self, t: str, bit: str, lo: float, hi: float, attr: str) -> None:
        self._slide(t, bit, lo, hi, lambda s: getattr(s, attr), lambda v: self.model.edit(lambda st: setattr(st, attr, v)))

    def _tint(self, t: str, attr: str) -> None:
        sw = Swatches(t, lambda: getattr(self.model.current, attr), lambda h: self.model.edit(lambda st: setattr(st, attr, h)), L("edit.anyColour"))
        self._updates.append(lambda s: sw.refresh())
        self._row(t, sw)

    def _check(self, t: str, get: Callable[[], bool], put: Callable[[bool], None]) -> PlaySwitch:
        b = PlaySwitch(t, lambda: self.model.current)
        b.clicked.connect(lambda: put(b.isChecked()))

        def upd(_s: Style) -> None:
            if b.isChecked() != get():
                b.set_quietly(get())
            b.knob.update()

        self._updates.append(upd)
        self._side.addWidget(b)
        self._side.addSpacing(7)
        return b

    def _style_form(self, s: Style, open_: int) -> None:
        if open_ == 0:
            def name(st: Style, v: str) -> None:
                if v.strip() and v != st.title:
                    st.name = v

            self._words(L("edit.name"), lambda x: x.title, name)
            note = self._note(L("edit.copyNote"))
            self._updates.append(lambda x: note.setVisible(x.is_builtin))

            def animal(st: Style, i: int) -> None:
                a, old = ANIMAL_LIST[i], st.animal
                if st.word == old.word:
                    st.word = a.word
                if a is Animal.FOX:
                    st.fluff = 2.4
                elif old is Animal.FOX:
                    st.fluff = 1.0
                if a is Animal.DUCK:
                    st.inner = BILL
                elif st.inner == BILL:
                    st.inner = "F6B8BE"
                st.animal = a

            def animal_picture(st: Style, i: int) -> None:
                st.animal = ANIMAL_LIST[i]
                if st.animal is Animal.DUCK:
                    st.inner = BILL
                if st.animal is Animal.PICTURE and not st.image_file and not st.emoji:
                    st.emoji = "🐸"

            self._pick(L("edit.character"), [a.label for a in ANIMAL_LIST], lambda x: ANIMAL_LIST.index(x.animal), animal, animal_picture)
            if s.animal is Animal.PICTURE:
                em = self._words(L("edit.emoji"), lambda x: x.emoji, lambda st, v: (setattr(st, "emoji", v.strip() or "🐸"), setattr(st, "image_file", None)), 8)
                em.setFixedWidth(90)
                lst = self._pill(L("edit.emojiList"), lambda: window_modal(EmojiPickerDialog(
                    lambda e: self.model.edit(lambda st: (setattr(st, "emoji", e), setattr(st, "image_file", None))), self)))
                own = self._pill(L("edit.ownPicture"), self._pick_picture)
                _flip(own, "soft", True)
                line = QHBoxLayout()
                line.setSpacing(8)
                line.addWidget(lst)
                line.addWidget(own)
                line.addStretch(1)
                self._side.addLayout(line)
                return
            self._pick(L("edit.pattern"), [p.label for p in PATTERN_LIST], lambda x: PATTERN_LIST.index(x.pattern), lambda st, i: setattr(st, "pattern", PATTERN_LIST[i]))
            self._tint(L("edit.mainColour"), "fur")
            if s.pattern is not Pattern.SOLID or s.animal is Animal.BEAR:
                self._tint(L("edit.secondColour"), "fur2")
            self._tint(L("edit.bill" if s.animal is Animal.DUCK else "edit.insideEars"), "inner")
        elif open_ == 1:
            self._style_slide(L("edit.eyeSize"), "eyeSize", 0.6, 1.4, "eye_size")
            self._style_slide(L("edit.pupilSize"), "pupilSize", 0.3, 0.95, "pupil_size")
            self._tint(L("edit.eyes"), "eye")
            self._tint(L("edit.pupils"), "pupil")
            if s.animal in (Animal.CAT, Animal.BUNNY, Animal.BEAR):
                self._check(L("edit.nose"), lambda: self.model.current.nose, lambda v: self.model.edit(lambda st: setattr(st, "nose", v)))
        elif open_ == 2:
            self._style_slide(L("edit.body"), "body", 0.8, 1.35, "chub")
            self._style_slide(L("edit.head"), "head", 0.8, 1.25, "head")
            if s.animal is not Animal.DUCK:
                self._style_slide(L("edit.ears"), "ears", 0.5, 1.5, "ears")
            self._style_slide(L("edit.tail"), "tail", 0.4, 1.3, "tail")
            if s.animal not in (Animal.BUNNY, Animal.BEAR, Animal.DUCK):
                self._style_slide(L("edit.fluff"), "fluff", 0.8, 3.0, "fluff")
        elif open_ == 3:
            self._pick(L("edit.wearing"), [a.label for a in ACCESSORY_LIST], lambda x: ACCESSORY_LIST.index(x.accessory), lambda st, i: setattr(st, "accessory", ACCESSORY_LIST[i]))
            if s.accessory is not Accessory.NONE or s.pattern.value >= 6:
                self._tint(L("edit.itsColour"), "accessory_color")
            self._powers()
            if s.power is not Power.NONE:
                self._tint(L("edit.powerColour"), "accent")
            elif s.accessory is Accessory.CAP:
                self._tint(L("edit.brim"), "accent")
        else:
            self._style_slide(L("edit.edgeWidth"), "edge", 0.0, 2.0, "outline_width")
            self._tint(L("edit.edgeColour"), "outline")

            def says(st: Style, v: str) -> None:
                if v != st.says:
                    st.word = v[:10]

            self._words(L("edit.says"), lambda x: x.says, says, 10)
            if s.power is Power.NONE:
                self._tint(L("edit.hearts"), "accent")

    def _powers(self) -> None:
        """Power tiles show a symbol in the power's colour."""
        w = QWidget()
        grid = QGridLayout(w)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        tiles: list[Tile] = []
        for i, pw in enumerate(POWER_LIST):
            tile = Tile(pw.label, side=34, draw=lambda g, r, pw=pw: draw_power(g, pw, r.center().x(), r.center().y(), 13, C(self.model.current.accent)))
            tile.setAccessibleName(f"{L('edit.power')}: {pw.label}")
            tile.clicked.connect(lambda _c=False, pw=pw: self.model.edit(lambda st: setattr(st, "power", pw), structural=True))
            grid.addWidget(tile, i // 4, i % 4)
            tiles.append(tile)
        for c in range(4):
            grid.setColumnStretch(c, 1)

        def on(s: Style) -> None:
            for pw, tile in zip(POWER_LIST, tiles):
                tile.on = s.power is pw
                tile.update()

        self._updates.append(on)
        self._row(L("edit.power"), w)

    def _pick_picture(self) -> None:
        def use(path: str) -> None:
            if QImage(path).isNull():
                self._tell(L("picture.bad"), warn=True)
            else:
                self.model.use_picture(path)

        self._open_file(L("picture.pick"), f"{L('picture.files')} (*.png *.jpg *.jpeg *.gif *.webp *.bmp)", use)

    def _cursor_form(self) -> None:
        c = self.model.set

        def level(t: str, bit: str, lo: float, hi: float, attr: str) -> PlaySlider:
            return self._slide(t, bit, lo, hi, lambda s: getattr(self.model.set, attr), lambda v: self.model.update_setting(attr, v))

        level(L("cursor.size"), "size", 36.0, 150.0, "size")
        level(L("cursor.opacity"), "opacity", 0.3, 1.0, "opacity")
        self._line()
        self._toy_tiles()
        self._line()
        hide = self._check(L("cursor.hideArrow"), lambda: self.model.set.hide_pointer, lambda v: self.model.update_setting("hide_pointer", v))
        hide.setEnabled(self._can_hide_cursor)
        dot = self._check(L("cursor.dot"), lambda: self.model.set.show_dot, lambda v: self.model.update_setting("show_dot", v))

        # Linux only: any picture in place of the dot
        prow = QHBoxLayout()
        prow.setContentsMargins(0, 0, 0, 0)
        prow.setSpacing(8)
        own = self._pill(L("pointer.own"), self._pick_pointer)
        back = self._pill(L("pointer.dot"), lambda: self.model.set_pointer_picture(""))
        prow.addWidget(own)
        prow.addWidget(back)
        prow.addStretch(1)
        self._side.addLayout(prow)
        self._side.addSpacing(8)
        tip = self._check(L("pointer.tip"), lambda: self.model.set.pointer_tip, lambda v: self.model.update_setting("pointer_tip", v))

        def able(_s: Style) -> None:
            st = self.model.set
            dot.setEnabled(self._can_hide_cursor and st.hide_pointer)
            on = self._can_hide_cursor and st.hide_pointer and st.show_dot
            own.setEnabled(on)
            back.setEnabled(on and bool(st.pointer_image))
            tip.setEnabled(on and bool(st.pointer_image))

        self._updates.append(able)
        self._check(L("cursor.typing"), lambda: self.model.set.hide_typing, lambda v: self.model.update_setting("hide_typing", v))
        self._check(L("cursor.naps"), lambda: self.model.set.naps, lambda v: self.model.update_setting("naps", v))
        self._line()

        def sounds(v: bool) -> None:
            self.model.update_setting("sounds", v)
            if v:
                self.model.sound(Act.MEOW)

        self._check(L("cursor.sounds"), lambda: self.model.set.sounds, sounds)
        vol = level(L("cursor.volume"), "volume", 0.05, 1.0, "sound_volume")
        vol.released.connect(lambda: self.model.sound(Act.MEOW))
        self._updates.append(lambda _s: vol.setEnabled(self.model.set.sounds))
        self._line()
        self._check(L("cursor.login"), lambda: self.model.at_login, lambda v: setattr(self.model, "at_login", v))
        self._line()
        self._check(L("cursor.gpu"), lambda: self.model.set.gpu, lambda v: self.model.update_setting("gpu", v))
        self._note(L("cursor.gpuNote"))
        draws = self._note("")

        def drawn(_s: Style) -> None:
            r = Renderer.shared()
            draws.setVisible(r.decided)
            draws.setText(L("cursor.drawsGpu", name=r.in_use) if r.in_use else L("cursor.drawsCpu"))

        self._updates.append(drawn)
        self._line()
        h = QLabel(L("cursor.reactsTitle"))
        h.setStyleSheet("font-size: 12.5px; font-weight: 700;")
        self._side.addWidget(h)
        self._side.addSpacing(6)
        self._note("\n".join(L("reacts." + k) for k in ("click", "drag", "scroll", "volume", "gentle", "hard", "opening", "alone")))
        self._note(L("cursor.shortcutKde", keys="Ctrl + Alt + Shift + C"))
        self._lbl_backend = self._note(L("cursor.session", name=self._backend_label))

    def _toy_tiles(self) -> None:
        w = QWidget()
        grid = QGridLayout(w)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        tiles: list[tuple[Plaything, Tile]] = []
        for i, k in enumerate(TOY_LIST):
            tile = Tile(k.label, QPixmap.fromImage(Plaything.picture(k, 92)), side=46)
            tile.setAccessibleName(f"{L('toy.title')}: {k.label}")

            def pick(_c=False, k=k) -> None:
                self.model.update_setting("toy", k.value)
                if k is not Plaything.NONE:
                    self._play_act(Act.PLAY, sound=False)  # show it at once

            tile.clicked.connect(pick)
            grid.addWidget(tile, i // 3, i % 3)
            tiles.append((k, tile))
        for c in range(3):
            grid.setColumnStretch(c, 1)

        def on(_s: Style) -> None:
            now = Plaything.read(self.model.set.toy)
            for k, tile in tiles:
                tile.on = k is now
                tile.update()

        self._updates.append(on)
        self._row(L("toy.title"), w)
        self._note(L("toy.note"))

    def _pick_pointer(self) -> None:
        def use(path: str) -> None:
            if not self.model.set_pointer_picture(path):
                self._tell(L("picture.bad"), warn=True)

        self._open_file(L("pointer.pick"), f"{L('picture.files')} (*.png *.jpg *.jpeg *.gif *.webp *.bmp)", use)

    # ---- for the tests
    def press_everything(self) -> list[str]:
        """Presses every move, tab, look and style, and every tile and switch of each tab. Returns what it did."""
        done: list[str] = []
        for a, b in list(self._moves.items()):
            b.click()
            done.append(f"move {a.value}")
        for i in range(len(TABS)):
            self.open_tab(i)
            QCoreApplication.processEvents()
            done.append(f"tab {i}")
            for n in range(len(self._panel.widget().findChildren(Tile))):
                tiles = self._panel.widget().findChildren(Tile)  # a click can change which tiles there are
                if n < len(tiles):
                    tiles[n].click()
                    QCoreApplication.processEvents()
                    done.append(f"tile {tiles[n].label}")
            for sl in self._panel.widget().findChildren(PlaySlider):
                was = sl.value
                sl.set_value(sl.hi, emit=True)
                sl.set_value(sl.lo, emit=True)
                sl.set_value(was, emit=True)
                done.append(f"slider {sl.bit}")
        for k in ("parts", "yarn"):
            self.model.update_setting("look", k)
            QCoreApplication.processEvents()
            done.append(f"look {k}")
        self.open_tab(0)
        for sid in list(self._gallery):
            self.model.select(sid)
            done.append(f"style {sid}")
        return done
