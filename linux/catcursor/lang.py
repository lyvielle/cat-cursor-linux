"""Languages: one JSON file each (shared with the Mac and Windows versions), plus ones people add themselves."""

from __future__ import annotations

import json
import re
import shutil
import unicodedata
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QLocale

_SLOT = re.compile(r"\{[a-z]+\}")
_SUFFIXES = (".mac", ".windows", ".linux")


def _shipped_dir() -> Optional[Path]:
    here = Path(__file__).resolve().parent
    for c in (here.parent.parent / "Languages", here.parent / "Languages", Path("/usr/share/cat-cursor/Languages")):
        if (c / "en.json").is_file():
            return c
    return None


class Problem(Exception):
    """The key of the text that explains what is wrong with a file."""


def base(k: str) -> str:
    for s in _SUFFIXES:
        if k.endswith(s):
            return k[: -len(s)]
    return k


def slots(s: str) -> set[str]:
    return set(_SLOT.findall(s))


class Language:
    """Anyone can write one of these files, so nothing in it is trusted: wrong kinds, huge texts and lost {words} are left out."""

    def __init__(self, data: bytes, id: str, file: Optional[Path] = None, english: Optional[dict[str, str]] = None) -> None:
        if len(data) >= 1_000_000:
            raise Problem("language.badJson")
        try:
            j = json.loads(data.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError):
            raise Problem("language.badJson") from None
        if not isinstance(j, dict):
            raise Problem("language.badJson")

        def line(k: str) -> str:
            v = j.get(k)
            s = "".join(c for c in (v if isinstance(v, str) else "") if unicodedata.category(c) != "Cc").strip()
            return s[:40]

        self.id, self.file = id, file
        self.name, self.code, self.author = line("language"), line("code"), line("author")
        raw = j.get("texts")
        self.texts: dict[str, str] = {}
        for k, v in (raw if isinstance(raw, dict) else {}).items():
            if not isinstance(k, str) or not isinstance(v, str):
                continue
            if english is not None:
                o = english.get(k, english.get(base(k)))
                if o is None or not v.strip() or len(v) > 600 or not slots(o) <= slots(v):
                    continue
            self.texts[k] = v
        if not self.name or not self.texts:
            raise Problem("language.badEmpty")

    def __str__(self) -> str:
        return self.name if self.file is None or not self.author else f"{self.name} ({self.author})"


class Lang:
    english: Optional[Language] = None
    all: list[Language] = []
    now: Optional[Language] = None

    @staticmethod
    def folder() -> Path:
        from .still import Store  # still imports style, which needs L() from here

        return Store.folder() / "Languages"

    @classmethod
    def load(cls) -> None:
        d = _shipped_dir()
        try:
            cls.english = Language((d / "en.json").read_bytes(), "en") if d else None
        except (OSError, Problem):
            cls.english = None
        if cls.english is None:
            cls.all, cls.now = [], None
            return
        en = cls.english.texts
        ours: list[Language] = []
        for f in sorted(d.glob("*.json")):
            if f.name == "en.json":
                continue
            try:
                ours.append(Language(f.read_bytes(), f.stem, english=en))
            except (OSError, Problem):
                pass
        added = cls.folder()
        if added.is_dir():
            for f in sorted(added.glob("*.json")):
                try:
                    ours.append(Language(f.read_bytes(), "added/" + f.name, file=f, english=en))
                except (OSError, Problem):
                    pass
        cls.all = [cls.english] + sorted(ours, key=lambda l: l.name.casefold())
        if cls.now is not None:
            cls.now = next((l for l in cls.all if l.id == cls.now.id), cls.english)
        else:
            cls.now = cls.english

    @classmethod
    def use(cls, id: str) -> None:
        """"" follows the computer."""
        if cls.english is None:
            cls.load()
        cls.now = next((l for l in cls.all if l.id == id), None) or cls.match(QLocale.system().uiLanguages()) or cls.english

    @classmethod
    def match(cls, wanted: list[str]) -> Optional[Language]:
        """The first of the computer's languages that we have. Simplified and Traditional Chinese are never mixed up."""

        def plain(s: str) -> str:
            s = s.replace("_", "-").lower()
            if s != "zh" and not s.startswith("zh-"):
                return s
            return "zh-hant" if "hant" in s or ("hans" not in s and s.endswith(("-tw", "-hk", "-mo"))) else "zh-hans"

        def root(s: str) -> str:
            return s if s.startswith("zh") else s.split("-")[0]

        for w in (plain(x) for x in wanted):
            if not w:
                continue
            hit = next((l for l in cls.all if plain(l.code) == w), None) or next(
                (l for l in cls.all if l.code and root(plain(l.code)) == root(w)), None
            )
            if hit is not None:
                return hit
        return None

    @classmethod
    def add(cls, path: str) -> Language:
        """Checks a file, keeps a copy and returns it. Adding a newer file by the same author replaces the old one."""
        p = Path(path)
        if p.stat().st_size >= 1_000_000:
            raise Problem("language.badJson")
        data = p.read_bytes()
        l = Language(data, "", english=cls.english.texts if cls.english else {})
        parts = ["".join(c for c in s if c.isalnum() or c == "-") for s in (l.code or l.name, l.author)]
        name = "-".join(x for x in parts if x) or "language"
        cls.folder().mkdir(parents=True, exist_ok=True)
        (cls.folder() / (name + ".json")).write_bytes(data)
        cls.load()
        return next((x for x in cls.all if x.id == f"added/{name}.json"), l)

    @classmethod
    def remove(cls, l: Language) -> None:
        """Kept next to the others under another ending, so a mistake can be undone."""
        if l.file is None:
            return
        shutil.copyfile(l.file, str(l.file) + ".removed")
        l.file.unlink()
        cls.load()

    @classmethod
    def template(cls) -> str:
        """The English file, ready to be translated."""
        d = _shipped_dir()
        s = (d / "en.json").read_text(encoding="utf-8") if d else ""
        return (
            s.replace('"language": "English"', '"language": "My language"')
            .replace('"code": "en"', '"code": ""')
            .replace('"author": "brocketdesign"', '"author": ""')
        )

    @classmethod
    def font_families(cls) -> list[str]:
        """Fonts that draw this language the way its readers expect. Chinese and Japanese share characters but not shapes."""
        code = cls.now.code if cls.now else ""
        extra = (
            ["Noto Sans CJK JP"] if code.startswith("ja")
            else ["Noto Sans CJK TC"] if code.startswith("zh-Hant")
            else ["Noto Sans CJK SC"] if code.startswith("zh")
            else ["Noto Sans CJK KR"] if code.startswith("ko")
            else []
        )
        return ["Noto Sans", "DejaVu Sans"] + extra


# Only the Linux version has these, so no language file translates them yet.
_LINUX = {
    "pointer.own": "Use my own pointer…",
    "pointer.dot": "Use the dot",
    "pointer.tip": "It clicks with its top-left corner",
    "pointer.pick": "Pick a pointer picture. A PNG with a transparent background looks best.",
    "cursor.session": "Linux session: {name}",
    "cursor.gpu": "Draw with the graphics card",
    "cursor.gpuNote": "Uses much less processor time. Changes apply after restarting Cat Cursor.",
    "cursor.drawsGpu": "Drawing with: {name}",
    "cursor.drawsCpu": "Drawing with: the processor",
    "animal.duck": "Duck",
    "style.duck": "Duck",
    "word.quack": "QUACK!",
    "wear.cap": "Baseball cap",
    "edit.bill": "Bill and feet",
    "edit.brim": "Its brim",
    "cursor.shortcutKde": "{keys} turns the cat on or off from anywhere (KDE Plasma).",
}


def L(key: str, **fill: str) -> str:
    """The text for a key in the chosen language, or in English. "key.linux" wins over "key"."""
    if Lang.english is None:
        Lang.load()
    n = Lang.now.texts if Lang.now else {}
    e = Lang.english.texts if Lang.english else {}
    s = n.get(key + ".linux") or n.get(key) or e.get(key + ".linux") or e.get(key) or _LINUX.get(key) or key
    if not fill:
        return s
    return _SLOT.sub(lambda m: fill.get(m.group(0)[1:-1], m.group(0)), s)
