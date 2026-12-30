"""Sound effects player using QtMultimedia (QSoundEffect) with paplay fallback."""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QUrl

from .pose import Act
from .style import Animal


def find_sounds_dir() -> Optional[Path]:
    here = Path(__file__).resolve().parent
    candidates = [
        here.parent.parent / "Sounds",
        here.parent / "Sounds",
        Path("/usr/share/cat-cursor/Sounds"),
    ]
    for c in candidates:
        if c.is_dir():
            return c
    return None


class Sounds:
    _instance: Optional[Sounds] = None

    def __init__(self) -> None:
        self._dir = find_sounds_dir()
        self._effects: dict[str, object] = {}
        self._last_play: dict[str, float] = {}
        self._paplay = shutil.which("paplay")
        self._use_qt = False
        try:
            from PySide6.QtMultimedia import QSoundEffect
            self._qsound_cls = QSoundEffect
            self._use_qt = True
        except Exception:
            self._qsound_cls = None

    @classmethod
    def shared(cls) -> Sounds:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _name_for(self, act: Act, animal: Animal) -> Optional[str]:
        if act is Act.MEOW or (act is Act.PURR and animal is Animal.DUCK):  # ducks don't purr, they quack
            return f"voice-{animal.value}"
        name = {Act.LEFT_PAW: "tap", Act.RIGHT_PAW: "tap2", Act.BOTH_PAWS: "tap2",
                Act.ROLL: "roll", Act.PURR: "purr", Act.FALL: "fall"}.get(act)
        own = f"{name}-{animal.value}"  # an animal's own sound wins over the shared one
        return own if name and (self._dir / f"{own}.wav").is_file() else name

    def play(self, act: Act, animal: Animal, volume: float = 0.5) -> None:
        if self._dir is None:
            return
        name = self._name_for(act, animal)
        if name is None:
            return
        now = time.monotonic()
        min_gap = 0.06 if name.startswith("tap") else 0.25
        if now - self._last_play.get(name, 0.0) < min_gap:
            return
        self._last_play[name] = now

        wav = self._dir / f"{name}.wav"
        if not wav.is_file():
            return
        vol = max(0.05, min(1.0, float(volume)))

        if self._use_qt and self._qsound_cls is not None:
            try:
                eff = self._effects.get(name)
                if eff is None:
                    eff = self._qsound_cls()
                    eff.setSource(QUrl.fromLocalFile(str(wav)))
                    self._effects[name] = eff
                eff.setVolume(vol)
                eff.play()
                return
            except Exception:
                self._use_qt = False

        if self._paplay:
            try:
                pa_vol = int(round(vol * 65536))
                subprocess.Popen(
                    [self._paplay, f"--volume={pa_vol}", str(wav)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except OSError:
                pass
