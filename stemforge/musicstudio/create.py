"""What's on the page -> what each model is asked for. Every option on the page is either used here or by the page
itself; if a model can't do something, the page says so instead of offering it."""

from __future__ import annotations

import random
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

SEED_MAX = 2**31 - 100
VARIETY = {"off": 0.0, "low": 0.04, "normal": 0.08, "high": 0.14}      # added to the temperature with each version
RES = {"480p": {"16:9": (832, 480), "9:16": (480, 832), "1:1": (640, 640)},
       "720p": {"16:9": (1280, 704), "9:16": (704, 1280), "1:1": (960, 960)}}
IMAGE_RES = {"16:9": (1344, 768), "9:16": (768, 1344), "1:1": (1024, 1024), "4:5": (896, 1120)}
SPEAKERS = {"male": "Jon", "female": "Laura"}


def words(text: str) -> list[str]:
    out = []
    for t in re.split(r"[,;\n]+", text.lower()):
        t = " ".join(t.split()).strip(" .")
        if t and t not in out:
            out.append(t)
    return out


def without(tags: list[str], exclude: str) -> list[str]:
    bad = words(exclude)
    return [t for t in tags if not any(re.search(rf"\b{re.escape(b)}\b", t) for b in bad)]


def blend(value: int, low: float, mid: float, high: float) -> float:
    """A 0-100 slider where 50 is the model's own default."""
    return round(low + (mid - low) * value / 50 if value <= 50 else mid + (high - mid) * (value - 50) / 50, 3)


class Base(BaseModel):
    title: str = Field("", max_length=120)
    workspace: str = Field("", max_length=60)
    versions: int = Field(2, ge=1, le=4)
    seed: int | None = Field(None, ge=0, le=SEED_MAX)

    @field_validator("title", "workspace")
    @classmethod
    def trim(cls, v):
        return " ".join(v.split())

    def plan(self, **each) -> list[dict]:
        first = self.seed if self.seed is not None else random.randrange(SEED_MAX)
        return [dict(n=i + 1, seed=first + i, **{k: f(i) for k, f in each.items()}) for i in range(self.versions)]

    def name(self) -> str:
        return self.title or "Untitled"


class Song(Base):
    lyrics: str = Field("", max_length=8000)
    styles: str = Field("", max_length=1000)
    exclude: str = Field("", max_length=300)
    voice: str = Field("", max_length=300)                  # a saved voice description
    gender: Literal["", "male", "female"] = ""
    taste: str = Field("", max_length=300)                  # Personalize: styles from your favorites
    seconds: int = Field(0, ge=0, le=240)                   # 0 = the model decides, up to 4 minutes
    max_mode: bool = False
    weirdness: int = Field(50, ge=0, le=100)
    influence: int = Field(50, ge=0, le=100)
    variety: Literal["off", "low", "normal", "high"] = "off"

    @property
    def instrumental(self) -> bool:
        return not re.sub(r"\[[^\]\n]*\]", "", self.lyrics).strip()

    def tags(self) -> list[str]:
        t = words(", ".join([self.styles, "" if self.instrumental else self.voice, self.taste]))
        if self.instrumental:
            t.append("instrumental")
        elif self.gender:
            other = {"male": r"\bfemale\b", "female": r"\bmale\b"}[self.gender]
            t = [x for x in t if not re.search(other, x)]
            t.append(f"{self.gender} vocal")
        return list(dict.fromkeys(without(t, self.exclude)))

    def name(self) -> str:
        line = next((x.strip() for x in self.lyrics.splitlines() if x.strip() and not x.strip().startswith("[")), "")
        return self.title or line[:60] or self.about()[:60].capitalize()

    def about(self) -> str:
        return ", ".join(self.tags())

    def request(self) -> dict:
        if not words(self.styles) and not words(self.voice):
            raise ValueError("Add a style first, such as a genre, a mood or an instrument.")
        if not self.tags():
            raise ValueError("Everything in Styles is also in Exclude styles.")
        lyrics = self.lyrics.replace("\r\n", "\n").strip()
        if self.instrumental:
            lyrics = lyrics or "[Intro]\n\n[Verse]\n\n[Chorus]\n\n[Verse]\n\n[Chorus]\n\n[Outro]"
        t, step = blend(self.weirdness, 0.75, 1.0, 1.25), VARIETY[self.variety]
        return dict(lyrics=lyrics, tags=self.tags(), seconds=self.seconds or 240,
                    guidance=blend(self.influence, 1.1, 1.5, 3.0), decode_steps=30 if self.max_mode else 10,
                    plan=self.plan(temperature=lambda i: round(min(1.4, t + step * i), 3),
                                   topk=lambda i: 50 + int(500 * step) * i))


class Speech(Base):
    versions: int = Field(1, ge=1, le=4)
    script: str = Field(max_length=6000)
    tone: str = Field("", max_length=600)
    gender: Literal["", "male", "female"] = ""
    music: str = Field("", max_length=40)                   # "id/take" of one of your songs, played underneath
    music_level: int = Field(35, ge=0, le=100)
    variety: Literal["low", "normal", "high"] = "normal"

    def name(self):
        return self.title or " ".join(self.script.split())[:60]

    def about(self):
        return self.tone or "Clear and natural"

    def request(self) -> dict:
        if not self.script.strip():
            raise ValueError("Write a script first.")
        who = SPEAKERS.get(self.gender) or random.choice(list(SPEAKERS.values()))
        tone = self.tone.strip().rstrip(".") or "natural and clear, at a moderate speed"
        return dict(script=self.script, description=f"{who}'s voice is {tone}. The recording is of very high quality, "
                    "with very clear audio and the voice very close up.",
                    plan=self.plan(temperature=lambda i: {"low": 0.7, "normal": 1.0, "high": 1.2}[self.variety]))


KEYS = [f"{n}{q}" for n in ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B") for q in (" major", " minor")]


class Sound(Base):
    sound: str = Field(max_length=800)
    type: Literal["one-shot", "loop"] = "one-shot"
    bpm: int = Field(0, ge=0, le=220)                       # 0 = auto
    key: str = ""
    exclude: str = Field("", max_length=300)
    seconds: int = Field(0, ge=0, le=29)                    # 0 = auto
    influence: int = Field(50, ge=0, le=100)

    @field_validator("bpm")
    @classmethod
    def real_tempo(cls, v):
        if v and v < 40:
            raise ValueError("BPM is between 40 and 220.")
        return v

    @field_validator("key")
    @classmethod
    def known(cls, v):
        if v and v not in KEYS:
            raise ValueError("Unknown key.")
        return v

    def length(self) -> float:
        want = self.seconds or (8 if self.type == "loop" else 3)
        if self.type == "loop" and self.bpm:                # whole bars, so it stays in time when it repeats
            bar = 240 / self.bpm
            return round(max(1, min(int(29 // bar), round(want / bar))) * bar, 4)
        return float(want)

    def name(self):
        return self.title or self.sound.strip()[:60]

    def about(self):
        return ", ".join(x for x in ("Loop" if self.type == "loop" else "One-shot", f"{self.bpm} BPM" if self.bpm else "",
                                     self.key) if x)

    def request(self) -> dict:
        if not self.sound.strip():
            raise ValueError("Describe the sound first.")
        extra = ["steady seamless loop" if self.type == "loop" else "a single isolated sound",
                 f"{self.bpm} BPM" if self.bpm else "", f"in {self.key}" if self.key else ""]
        return dict(prompt=f"{self.sound.strip().rstrip('.')}, " + ", ".join(x for x in extra if x) + ".",
                    exclude=self.exclude, type=self.type, seconds=self.length(), steps=100,
                    guidance=blend(self.influence, 1.5, 4.0, 8.0), plan=self.plan())


class Visual(Base):
    versions: int = Field(1, ge=1, le=4)
    prompt: str = Field(max_length=2000)
    look: str = Field("", max_length=300)
    character: str = Field("", max_length=600)

    def name(self):
        return self.title or self.prompt.strip()[:60]

    def about(self):
        return self.prompt.strip()[:200]

    def text(self) -> str:
        if not self.prompt.strip():
            raise ValueError("Describe the picture first.")
        return ". ".join(x.strip().rstrip(".") for x in (self.prompt, self.character, self.look) if x.strip()) + "."


class Image(Visual):
    aspect: Literal["16:9", "9:16", "1:1", "4:5"] = "1:1"

    def request(self) -> dict:
        w, h = IMAGE_RES[self.aspect]
        return dict(prompt=self.text(), width=w, height=h, plan=self.plan())


class Video(Visual):
    aspect: Literal["16:9", "9:16", "1:1"] = "9:16"
    resolution: Literal["480p", "720p"] = "480p"
    seconds: int = Field(5, ge=2, le=15)
    start: str = Field("", max_length=40)                   # "id/take" of an image
    music: str = Field("", max_length=40)                   # "id/take" of a song for the soundtrack
    music_from: int = Field(0, ge=0, le=600)
    exclude: str = Field("", max_length=300)

    def request(self) -> dict:
        w, h = RES[self.resolution][self.aspect]
        return dict(prompt=self.text(), exclude=self.exclude or "blurry, distorted, low quality, text, watermark",
                    width=w, height=h, seconds=self.seconds, steps=40, plan=self.plan())


KINDS: dict[str, type[Base]] = {"song": Song, "speech": Speech, "sound": Sound, "image": Image, "video": Video}
