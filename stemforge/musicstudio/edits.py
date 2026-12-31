"""Simple edits to a finished song. The result is always a new version; the original stays."""

from pathlib import Path
from typing import Literal

import numpy as np
import soundfile as sf
from pydantic import BaseModel, Field

JOIN = 0.01                     # seconds of crossfade where two pieces meet, so there's no click


class Change(BaseModel):
    do: Literal["crop", "remove", "reverse", "speed", "fade_in", "fade_out"]
    start: float = Field(0, ge=0, le=3600)
    end: float = Field(0, ge=0, le=3600)
    seconds: float = Field(3, ge=0.1, le=60)                # how long a fade takes
    speed: int = Field(100, ge=50, le=200)                  # percent
    keep_pitch: bool = True

    def about(self) -> str:
        at = lambda s: f"{int(s // 60)}:{int(s % 60):02d}"
        return {"crop": f"Cropped to {at(self.start)}-{at(self.end)}", "remove": f"Without {at(self.start)}-{at(self.end)}",
                "reverse": "Reversed", "speed": f"Speed {self.speed}%", "fade_in": f"Fade in, {self.seconds:g} s",
                "fade_out": f"Fade out, {self.seconds:g} s"}[self.do]


def ramp(n: int, up=True):
    r = np.sin(np.linspace(0, np.pi / 2, n, dtype="float32"))[:, None]
    return r if up else r[::-1]


def edit(src: Path, out: Path, c: Change, ffmpeg) -> None:
    if c.do == "speed":
        if c.speed == 100:
            raise ValueError("Choose a speed other than 100%.")
        sr, f = sf.info(str(src)).samplerate, c.speed / 100
        how = f"atempo={f}" if c.keep_pitch else f"asetrate={round(sr * f)},aresample={sr}"
        return ffmpeg("-i", str(src), "-af", how, "-ar", str(sr), "-c:a", "pcm_s24le", str(out))
    x, sr = sf.read(str(src), dtype="float32", always_2d=True)
    a, b, n = round(c.start * sr), min(round(c.end * sr), len(x)), min(round(c.seconds * sr), len(x))
    if c.do in ("crop", "remove") and b - a < sr // 2:
        raise ValueError("Choose at least half a second.")
    if c.do == "crop":
        x = x[a:b].copy()
        j = round(JOIN * sr)
        x[:j] *= ramp(j) if a else 1
        x[-j:] *= ramp(j, False) if b < sf.info(str(src)).frames else 1
    elif c.do == "remove":
        one, two = x[:a], x[b:]
        if len(one) + len(two) < sr // 2:
            raise ValueError("That would leave nothing of the song.")
        j = min(round(JOIN * sr), len(one), len(two))
        x = np.concatenate([one[:len(one) - j], one[len(one) - j:] * ramp(j, False) + two[:j] * ramp(j), two[j:]]) if j else np.concatenate([one, two])
        x = np.clip(x, -1, 1)
    elif c.do == "reverse":
        x = x[::-1]
    elif c.do == "fade_in":
        x[:n] *= ramp(n)
    else:
        x[len(x) - n:] *= ramp(n, False)
    sf.write(str(out), x, sr, subtype="PCM_24")
