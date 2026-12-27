"""How the settings look: red yarn (what everybody starts with) or golden cat parts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True)
class Look:
    id: str
    accent: str      # buttons that are on, the yarn ball
    page: str        # behind the cards
    card: str
    tile: str        # on a card
    soft: str        # quiet text on the page
    badge: str       # behind the head in the window's title
    icon: tuple[str, str]  # app icon, top and bottom
    ink: str         # text on top of the accent
    dark: str        # the yarn ball's strands

    now: ClassVar["Look"]  # for drawings that don't know the model

    @staticmethod
    def get(id: str) -> "Look":
        return PARTS if id == "parts" else YARN


YARN = Look("yarn", "C23A54", "EDC5C3", "FBF1E6", "FFFFFF", "7B4349", "D9566D", ("DE5F76", "A92C46"), "FFFFFF", "8E2239")
PARTS = Look("parts", "E5B437", "F1E0B2", "FFFAEC", "F7EBC8", "6E5A2B", "F3CB57", ("F3CB57", "DDA526"), "111111", "B98A1E")
LOOKS = (YARN, PARTS)
Look.now = YARN
