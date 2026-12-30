"""Character styles, enums, all 19 built-ins (13 standard + 6 superheroes), and JSON codecs."""

from __future__ import annotations

import copy
import random
import re
import uuid
from dataclasses import dataclass, asdict
from enum import Enum
from typing import Any, Optional

from .lang import L
from .maths import hsv_to_hex


class Animal(str, Enum):
    CAT = "cat"
    FOX = "fox"
    BUNNY = "bunny"
    BEAR = "bear"
    DOG = "dog"
    DUCK = "duck"
    PICTURE = "picture"

    @property
    def label(self) -> str:
        return L(f"animal.{self.value}")

    @property
    def word(self) -> str:
        return {
            Animal.CAT: "MEOW!",
            Animal.FOX: "YIP!",
            Animal.BUNNY: "SQUEAK!",
            Animal.BEAR: "ROAR!",
            Animal.DOG: "WOOF!",
            Animal.DUCK: "QUACK!",
            Animal.PICTURE: "HEY!",
        }[self]

    @property
    def index(self) -> int:
        return ANIMAL_LIST.index(self)


ANIMAL_LIST = list(Animal)


class Pattern(int, Enum):
    SOLID = 0
    TABBY = 1
    TUXEDO = 2
    PATCHES = 3
    POINTS = 4
    SPOTS = 5
    SUIT = 6
    HOOD = 7

    @property
    def label(self) -> str:
        return L(f"pattern.{self.name.lower()}")


PATTERN_LIST = list(Pattern)


class Accessory(str, Enum):
    NONE = "none"
    COLLAR = "collar"
    BOW = "bow"
    SANTA = "santa"
    CAPE = "cape"
    CAP = "cap"

    @property
    def label(self) -> str:
        return L(f"wear.{self.value}")


ACCESSORY_LIST = list(Accessory)
BILL = "FFC629"  # a duck's bill and feet, which take the colour that is the inside of the ears for the others


class Power(str, Enum):
    NONE = "none"
    LIGHTNING = "lightning"
    FIRE = "fire"
    ICE = "ice"
    QUAKE = "quake"
    SHADOW = "shadow"
    STARS = "stars"

    @property
    def label(self) -> str:
        return L(f"power.{self.value}")


POWER_LIST = list(Power)


@dataclass
class Style:
    id: str = ""
    name: str = "Midnight"
    animal: Animal = Animal.CAT
    pattern: Pattern = Pattern.SOLID
    fur: str = "050505"
    fur2: str = "2A2A2A"
    eye: str = "E5B437"
    pupil: str = "050505"
    pupil_size: float = 0.68
    eye_size: float = 1.0
    outline: str = "FAFAF7"
    outline_width: float = 1.0
    inner: str = "161616"
    nose: bool = False
    accent: str = "E5B437"
    accessory: Accessory = Accessory.NONE
    accessory_color: str = "D8392F"
    chub: float = 1.0
    head: float = 1.0
    ears: float = 1.0
    tail: float = 1.0
    fluff: float = 1.0
    word: str = "MEOW!"
    emoji: str = "🐸"
    image_file: Optional[str] = None
    hero: Optional[Power] = None

    def __post_init__(self) -> None:
        if not self.id:
            self.id = str(uuid.uuid4()).upper()
        if isinstance(self.animal, str):
            self.animal = Animal(self.animal)
        if isinstance(self.pattern, int):
            self.pattern = Pattern(self.pattern)
        if isinstance(self.accessory, str):
            self.accessory = Accessory(self.accessory)
        if isinstance(self.hero, str):
            self.hero = Power(self.hero) if self.hero != "none" else None

    @property
    def power(self) -> Power:
        return self.hero if self.hero is not None else Power.NONE

    @power.setter
    def power(self, val: Power) -> None:
        self.hero = None if val is Power.NONE else val

    @property
    def is_builtin(self) -> bool:
        return self.id in BUILTIN_IDS

    @property
    def title(self) -> str:
        """What people read. A style is saved with its English words, and words somebody typed are never translated."""
        b = next((x for x in BUILTINS if x.id == self.id), None)
        return L(f"style.{self.id}") if b is not None and b.name == self.name else self.name

    @property
    def says(self) -> str:
        k = _WORDS.get(self.word)
        return L(f"word.{k}") if k else self.word

    def copy(self) -> Style:
        return copy.deepcopy(self)

    @property
    def cache_key(self) -> str:
        return repr(self.to_json())

    def to_json(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "animal": self.animal.value,
            "pattern": self.pattern.value,
            "fur": self.fur,
            "fur2": self.fur2,
            "eye": self.eye,
            "pupil": self.pupil,
            "pupilSize": self.pupil_size,
            "eyeSize": self.eye_size,
            "outline": self.outline,
            "outlineWidth": self.outline_width,
            "inner": self.inner,
            "nose": self.nose,
            "accent": self.accent,
            "accessory": self.accessory.value,
            "accessoryColor": self.accessory_color,
            "chub": self.chub,
            "head": self.head,
            "ears": self.ears,
            "tail": self.tail,
            "fluff": self.fluff,
            "word": self.word,
            "emoji": self.emoji,
        }
        if self.image_file is not None:
            d["imageFile"] = self.image_file
        if self.hero is not None:
            d["hero"] = self.hero.value
        return d

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> Style:
        def get_enum(enum_cls: type[Enum], val: Any, default: Any) -> Any:
            try:
                return enum_cls(val)
            except Exception:
                return default

        hero_raw = d.get("hero")
        hero = get_enum(Power, hero_raw, None) if hero_raw else None
        if hero is Power.NONE:
            hero = None
        return cls(
            id=str(d.get("id") or str(uuid.uuid4()).upper()),
            name=str(d.get("name", "Midnight")),
            animal=get_enum(Animal, d.get("animal", "cat"), Animal.CAT),
            pattern=get_enum(Pattern, int(d.get("pattern", 0)), Pattern.SOLID),
            fur=str(d.get("fur", "050505")),
            fur2=str(d.get("fur2", "2A2A2A")),
            eye=str(d.get("eye", "E5B437")),
            pupil=str(d.get("pupil", "050505")),
            pupil_size=float(d.get("pupilSize", 0.68)),
            eye_size=float(d.get("eyeSize", 1.0)),
            outline=str(d.get("outline", "FAFAF7")),
            outline_width=float(d.get("outlineWidth", 1.0)),
            inner=str(d.get("inner", "161616")),
            nose=bool(d.get("nose", False)),
            accent=str(d.get("accent", "E5B437")),
            accessory=get_enum(Accessory, d.get("accessory", "none"), Accessory.NONE),
            accessory_color=str(d.get("accessoryColor", "D8392F")),
            chub=float(d.get("chub", 1.0)),
            head=float(d.get("head", 1.0)),
            ears=float(d.get("ears", 1.0)),
            tail=float(d.get("tail", 1.0)),
            fluff=float(d.get("fluff", 1.0)),
            word=str(d.get("word", "MEOW!")),
            emoji=str(d.get("emoji", "🐸")),
            image_file=d.get("imageFile"),
            hero=hero,
        )

    @classmethod
    def random_style(cls) -> Style:
        names = [n.strip() for n in re.split("[,，、]", L("surprise.names")) if n.strip()] or ["Biscuit"]
        animals = [
            Animal.CAT, Animal.CAT, Animal.CAT,
            Animal.FOX, Animal.BUNNY, Animal.BEAR, Animal.DOG, Animal.DUCK,
        ]
        animal = random.choice(animals)
        h = random.uniform(0.0, 1.0)
        dark = random.choice([True, False])
        fur = hsv_to_hex(h, random.uniform(0.15, 0.7), random.uniform(0.1, 0.35) if dark else random.uniform(0.75, 1.0))
        fur2 = hsv_to_hex(
            h + random.uniform(-0.08, 0.08),
            random.uniform(0.2, 0.7),
            random.uniform(0.6, 1.0) if dark else random.uniform(0.3, 0.6),
        )
        eye = hsv_to_hex(h + 0.5, 0.65, 0.95)
        inner = BILL if animal is Animal.DUCK else hsv_to_hex(0.98, 0.3, 0.92)
        acc_col = hsv_to_hex(h + 0.35, 0.75, 0.85)
        return cls(
            id=str(uuid.uuid4()).upper(),
            name=random.choice(names),
            animal=animal,
            word=animal.word,
            pattern=random.choice([p for p in PATTERN_LIST if p.value < 6]),
            fur=fur,
            fur2=fur2,
            eye=eye,
            pupil="101010",
            pupil_size=random.uniform(0.6, 0.85),
            inner=inner,
            nose=random.choice([True, False]),
            accent=eye,
            accessory=random.choice(ACCESSORY_LIST),
            accessory_color=acc_col,
            chub=random.uniform(0.88, 1.22),
            head=random.uniform(0.9, 1.15),
            ears=random.uniform(0.8, 1.25),
            tail=random.uniform(0.7, 1.2),
            fluff=2.4 if animal is Animal.FOX else random.uniform(0.9, 1.9),
        )


BUILTINS: list[Style] = [
    Style(id="midnight"),
    Style(id="marmalade", name="Marmalade", pattern=Pattern.TABBY, fur="F08C2E", fur2="B9531A", eye="FFFFFF", pupil="1A1210", pupil_size=0.84, inner="F6B07A", nose=False),
    Style(id="tuxedo", name="Tuxedo", pattern=Pattern.TUXEDO, fur="17181C", fur2="FBFAF6", eye="8CCB5E", pupil="0B0B0B", pupil_size=0.7, outline="D9DCE3", inner="E9A7A7", nose=True, accessory=Accessory.BOW),
    Style(id="calico", name="Calico", pattern=Pattern.PATCHES, fur="FBF5EA", fur2="E58A3A", eye="5B9E6B", pupil="171310", pupil_size=0.74, outline="C9BBA6", inner="F2B6AC", nose=True),
    Style(id="siamese", name="Siamese", pattern=Pattern.POINTS, fur="EFE2CC", fur2="4A382F", eye="6FB6E8", pupil="14202B", pupil_size=0.62, inner="6B5145", nose=False),
    Style(id="smoke", name="Smoke", pattern=Pattern.TABBY, fur="8E97A3", fur2="59626F", eye="F2D24B", pupil="15181C", pupil_size=0.66, inner="C8A3A6", nose=True, accessory=Accessory.COLLAR, chub=1.1),
    Style(id="fox", name="Fox", animal=Animal.FOX, pattern=Pattern.TUXEDO, fur="E2642B", fur2="FFF6EA", eye="2A1712", pupil="1A0E0A", pupil_size=0.9, eye_size=0.85, inner="3A2019", nose=True, ears=1.05, tail=1.05, fluff=2.6, word="YIP!"),
    Style(id="bunny", name="Bunny", animal=Animal.BUNNY, pattern=Pattern.SOLID, fur="FFF9F3", fur2="F3DCD3", eye="3A2B2B", pupil="241919", pupil_size=0.9, outline="D9C6BF", inner="F6B8BE", nose=True, accent="F08CA0", word="SQUEAK!"),
    Style(id="bear", name="Bear", animal=Animal.BEAR, pattern=Pattern.SOLID, fur="8A5A3A", fur2="D9B48C", eye="20130C", pupil="160C07", pupil_size=0.9, eye_size=0.8, inner="D9B48C", nose=True, chub=1.18, word="ROAR!"),
    Style(id="puppy", name="Puppy", animal=Animal.DOG, pattern=Pattern.PATCHES, fur="FFF4E2", fur2="A86A3D", eye="2A1B12", pupil="1B110B", pupil_size=0.9, outline="CDB79C", inner="A86A3D", nose=True, accessory=Accessory.COLLAR, accessory_color="3E8EDE", word="WOOF!"),
    Style(id="duck", name="Duck", animal=Animal.DUCK, fur="FFFBF5", fur2="E9DFD0", eye="2A211C", pupil="1B1512", pupil_size=0.9, eye_size=0.66, outline="CFC3B4", inner=BILL, accent="4FD0E0", accessory=Accessory.CAP, accessory_color="E8481C", word="QUACK!"),
    Style(id="santa", name="Santa Paws", fur="050505", accessory=Accessory.SANTA),
    Style(id="frog", name="Emoji", animal=Animal.PICTURE, word="RIBBIT!", emoji="🐸"),
    # 6 Superheroes
    Style(id="voltpaw", name="Voltpaw", animal=Animal.CAT, pattern=Pattern.HOOD, fur="FFD9A0", fur2="4B2A9B", eye="FFFFFF", pupil="1B1036", pupil_size=0.72, inner="FFC83D", nose=True, accent="27C4F5", accessory=Accessory.CAPE, accessory_color="FFC21F", word="ZAP!", hero=Power.LIGHTNING),
    Style(id="emberfox", name="Emberfox", animal=Animal.FOX, pattern=Pattern.SUIT, fur="E2642B", fur2="2C2A33", eye="FFFFFF", pupil="1A0E0A", pupil_size=0.75, eye_size=0.95, inner="3A2019", nose=True, accent="FF7A1A", accessory=Accessory.CAPE, accessory_color="E8352B", ears=1.05, tail=1.05, fluff=2.6, word="FWOOSH!", hero=Power.FIRE),
    Style(id="frostbun", name="Frostbun", animal=Animal.BUNNY, pattern=Pattern.SUIT, fur="FFFFFF", fur2="3D8FD1", eye="FFFFFF", pupil="123A5E", pupil_size=0.78, outline="D3E6F2", inner="A9DCF5", nose=True, accent="5BC4F0", accessory=Accessory.CAPE, accessory_color="BFEAFB", word="BRRR!", hero=Power.ICE),
    Style(id="bouldor", name="Bouldor", animal=Animal.BEAR, pattern=Pattern.SUIT, fur="A8704A", fur2="1F8A63", eye="FFFFFF", pupil="160C07", pupil_size=0.75, eye_size=0.9, inner="D9B48C", nose=True, accent="E0A03A", accessory=Accessory.CAPE, accessory_color="E8702A", chub=1.24, word="BOOM!", hero=Power.QUAKE),
    Style(id="duskclaw", name="Duskclaw", animal=Animal.CAT, pattern=Pattern.HOOD, fur="8D8797", fur2="1E1B2B", eye="7CF0B4", pupil="10131A", pupil_size=0.5, inner="4A3F6B", accent="7A4FE0", accessory=Accessory.CAPE, accessory_color="5038B0", word="POOF!", hero=Power.SHADOW),
    Style(id="novahound", name="Novahound", animal=Animal.DOG, pattern=Pattern.SUIT, fur="FFF4E2", fur2="0F8B8D", eye="FFFFFF", pupil="1B110B", pupil_size=0.78, outline="CDB79C", inner="A86A3D", nose=True, accent="FFC933", accessory=Accessory.CAPE, accessory_color="F0569A", word="TA-DA!", hero=Power.STARS),
]
BUILTIN_IDS = {s.id for s in BUILTINS}
_WORDS = {
    "MEOW!": "meow", "YIP!": "yip", "SQUEAK!": "squeak", "ROAR!": "roar", "WOOF!": "woof", "QUACK!": "quack", "HEY!": "hey", "RIBBIT!": "ribbit",
    "ZAP!": "zap", "FWOOSH!": "fwoosh", "BRRR!": "brrr", "BOOM!": "boom", "POOF!": "poof", "TA-DA!": "tada",
}
