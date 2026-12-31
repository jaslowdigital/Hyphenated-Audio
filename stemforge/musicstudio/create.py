"""What's on the page -> what each model is asked for. Every option on the page is either used here or by the page
itself; if a model can't do something, the page says so instead of offering it."""

from __future__ import annotations

import json
import random
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from . import score as abc

SEED_MAX = 2**31 - 100
VARIETY = {"off": 0.0, "low": 0.04, "normal": 0.08, "high": 0.14}      # added to the temperature with each version
RES = {"480p": {"16:9": (832, 480), "9:16": (480, 832), "1:1": (640, 640)},
       "720p": {"16:9": (1280, 704), "9:16": (704, 1280), "1:1": (960, 960)}}
IMAGE_RES = {"16:9": (1344, 768), "9:16": (768, 1344), "1:1": (1024, 1024), "4:5": (896, 1120)}
SPEAKERS = {"male": "Jon", "female": "Laura"}
KEYS = [f"{n}{q}" for n in ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B") for q in (" major", " minor")]
LANGUAGES = {"en": "English", "es": "Spanish", "fr": "French", "de": "German", "it": "Italian", "pt": "Portuguese",
             "nl": "Dutch", "pl": "Polish", "ru": "Russian", "tr": "Turkish", "ar": "Arabic", "hi": "Hindi", "ja": "Japanese",
             "ko": "Korean", "zh": "Chinese", "yue": "Cantonese", "sw": "Swahili", "ht": "Haitian Creole"}
INSTRUMENTS = {"drums": "Drums", "percussion": "Percussion", "bass": "Bass", "guitar": "Guitar", "keyboard": "Keyboard",
               "synth": "Synth", "strings": "Strings", "brass": "Brass", "woodwinds": "Woodwinds", "vocals": "Lead vocal",
               "backing_vocals": "Backing vocals", "fx": "Effects"}
MODELS = {"ace": "Fast", "yue": "Composer", "song": "Classic", "online": "Online"}
CAPTION, WORDS = 500, 4096                              # the most characters the Fast engine reads
EMPTY = "[Intro]\n\n[Verse]\n\n[Chorus]\n\n[Verse]\n\n[Chorus]\n\n[Outro]"


PROMPT, SUNG, SPOKEN = 1500, 5000, 5000                  # the most characters the Online engine takes
VOICES = {"0e4ab6ec": "Maya, calm", "5a68d66b": "Serena, calm", "883b6b7c": "Alex, cheerful", "a845c7de": "Silas, calm",
          "95814add": "Narrator, calm"}                  # Online's ready-made English voices
VOICE_ID = r"^[0-9A-Za-z_-]{1,80}$"
FEELINGS = ("joy", "tenderness", "sadness", "excitement")
CUE = re.compile(r"(\d+):(\d\d):(\d\d)[,.](\d{1,3})\s*-->\s*(\d+):(\d\d):(\d\d)[,.](\d{1,3})[^\n]*\n(.*?)(?=\n\s*\n|\Z)", re.S)


def subtitles(text: str) -> list[list]:
    """[words, start, length] for each line of an SRT file, or nothing if it isn't one."""
    out = []
    for m in CUE.finditer(text.replace("\r\n", "\n")):
        h, mi, s, ms, h2, mi2, s2, ms2, said = m.groups()
        a = int(h) * 3600 + int(mi) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000
        b = int(h2) * 3600 + int(mi2) * 60 + int(s2) + int(ms2.ljust(3, "0")) / 1000
        said = " ".join(re.sub(r"<[^>]*>", "", said).split())
        if said:
            if b <= a or b > 3600:
                raise ValueError(f"The time of this subtitle doesn't work: {said[:60]}")
            out.append([said, a, round(b - a, 3) if b - a <= 36 else None])
    return out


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


class Sung(Base):
    """What a new song and a remake have in common."""
    lyrics: str = Field("", max_length=8000)
    styles: str = Field("", max_length=1000)
    exclude: str = Field("", max_length=300)
    gender: Literal["", "male", "female"] = ""
    language: str = ""                                      # "" = work it out from the words
    max_mode: bool = False
    finish: bool = False                                    # clean, split, MIDI and master every version afterwards

    @field_validator("language")
    @classmethod
    def known_language(cls, v):
        if v and v not in LANGUAGES:
            raise ValueError("Unknown language.")
        return v

    @property
    def instrumental(self) -> bool:
        return not re.sub(r"\[[^\]\n]*\]", "", self.lyrics).strip()

    def tags(self, *more: str) -> list[str]:
        t = words(", ".join([self.styles, *more]))
        if self.instrumental:
            t.append("instrumental")
        elif self.gender:
            other = {"male": r"\bfemale\b", "female": r"\bmale\b"}[self.gender]
            t = [x for x in t if not re.search(other, x)]
            t.append(f"{self.gender} vocal")
        return list(dict.fromkeys(without(t, self.exclude)))

    def words(self) -> str:
        return self.lyrics.replace("\r\n", "\n").strip()

    def _fast(self, **kw) -> dict:
        """What every request to the Fast engine has."""
        caption, lyrics = ", ".join(self.tags()), "[Instrumental]" if self.instrumental else self.words()
        if len(caption) > CAPTION:
            raise ValueError(f"Styles are too long for the Fast engine ({len(caption)} characters of {CAPTION}). Take a few out.")
        if len(lyrics) > WORDS:
            raise ValueError(f"The lyrics are too long for the Fast engine ({len(lyrics)} characters of {WORDS}). "
                             "Shorten them, or use the Composer.")
        return dict(caption=caption, lyrics=lyrics, instrumental=self.instrumental, language=self.language,
                    exclude=self.exclude, model="acestep-v15-sft" if self.max_mode else "acestep-v15-turbo") | kw


    def _online(self, kind: str, prompt: str, field: str = "prompt", **form) -> dict:
        """What the Online engine is sent. It always makes two versions."""
        if len(prompt) > PROMPT:
            raise ValueError(f"Styles are too long for the Online engine ({len(prompt)} characters of {PROMPT}).")
        if len(self.words()) > SUNG:
            raise ValueError(f"The lyrics are too long for the Online engine ({len(self.words())} characters of {SUNG}).")
        self.versions = 2
        form |= {field: prompt} | dict(lyrics=self.words(), title=self.name()[:80], vocal_gender=self.gender.capitalize())
        return dict(kind=kind, form={k: v for k, v in form.items() if v}, plan=self.plan())


class Song(Sung):
    model: Literal["ace", "yue", "song", "online"] = "ace"
    idea: str = Field("", max_length=1000)                  # Online: writes the words if there are none
    voice: str = Field("", max_length=300)                  # a saved voice description
    taste: str = Field("", max_length=300)                  # Personalize: styles from your favorites
    seconds: int = Field(0, ge=0, le=480)                   # 0 = the model decides
    weirdness: int = Field(50, ge=0, le=100)
    influence: int = Field(50, ge=0, le=100)
    variety: Literal["off", "low", "normal", "high"] = "off"
    bpm: int = Field(0, ge=0, le=220)                       # Fast and Composer
    key: str = ""
    reference: str = Field("", max_length=40)               # Fast: "id/take" of audio whose sound to borrow
    composing: Literal["full", "melody", "off"] = "full"    # Composer: score with chords, melody only, or no score
    turbo: bool = True                                      # Composer: perform all versions at once
    score: str = Field("", max_length=60000)                # Composer: play this score instead of writing one

    @field_validator("bpm")
    @classmethod
    def real_tempo(cls, v):
        if v and v < 40:
            raise ValueError("BPM is between 40 and 220.")
        return v

    @field_validator("key")
    @classmethod
    def known_key(cls, v):
        if v and v not in KEYS:
            raise ValueError("Unknown key.")
        return v

    @property
    def engine(self) -> str:
        return self.model

    @property
    def instrumental(self) -> bool:
        return self.model != "online" and super().instrumental

    def tags(self) -> list[str]:
        return super().tags("" if self.instrumental else self.voice, self.taste)

    def name(self) -> str:
        line = next((x.strip() for x in self.lyrics.splitlines() if x.strip() and not x.strip().startswith("[")), "")
        return self.title or line[:60] or self.about()[:60].capitalize()

    def about(self) -> str:
        return ", ".join(self.tags())

    def _heat(self, low, mid, high, top):
        """Weirdness sets how freely the model picks, and Variety adds a little more for each version."""
        t, step = blend(self.weirdness, low, mid, high), VARIETY[self.variety]
        return lambda i: round(min(top, t + step * i), 3)

    def request(self) -> dict:
        if not words(self.styles) and not words(self.voice):
            raise ValueError("Add a style first, such as a genre, a mood or an instrument.")
        if not self.tags():
            raise ValueError("Everything in Styles is also in Exclude styles.")
        return {"ace": self._new_fast, "yue": self._composer, "song": self._classic, "online": self._by_noiz}[self.model]()

    def _new_fast(self) -> dict:
        return self._fast(task="text2music", seconds=max(10, self.seconds) if self.seconds else 0, bpm=self.bpm, key=self.key,
                          guidance=blend(self.influence, 3.0, 7.0, 12.0), lm_guidance=blend(self.influence, 1.2, 2.0, 3.5),
                          plan=self.plan(temperature=self._heat(0.6, 0.85, 1.15, 1.4)))

    def _sheet(self) -> str:
        """The score to play, if there is one."""
        if not self.score.strip():
            return ""
        if self.composing == "off":
            raise ValueError("Set Composing to Melody and chords, or Melody only, to use this score.")
        sheet = abc.check(self.score)
        if self.instrumental:
            sheet = abc.instrumental(sheet)
        if self.composing == "melody":
            sheet = abc.melody_only(sheet)
        return abc.set_tempo(sheet, self.bpm) if self.bpm else sheet

    def _extra(self) -> list[str]:
        """What to ask for in words, when it isn't in the score."""
        extra = [f"{self.bpm} BPM" if self.bpm and not self.score else "", f"in {self.key}" if self.key and not self.score else "",
                 f"sung in {LANGUAGES[self.language]}" if self.language and not self.instrumental else "",
                 "no vocals, no singing, no choir" if self.instrumental else ""]
        return [x for x in extra if x]

    def _by_noiz(self) -> dict:
        if not re.sub(r"\[[^\]\n]*\]", "", self.lyrics).strip():
            self.lyrics = ""
            if not self.idea.strip():
                raise ValueError("The Online engine can't make instrumentals. Write lyrics, or describe an idea for them.")
        return self._online("song", ", ".join([*self.tags(), *self._extra()]), abc=self._sheet(), cot=self.composing,
                            negative_tags=self.exclude, lyrics_prompt="" if self.lyrics else self.idea.strip())

    def _composer(self) -> dict:
        return dict(style=", ".join([*self.tags(), *self._extra()]), lyrics=self.words() or EMPTY,
                    turbo=self.turbo and self.versions > 1, plan_mode=self.composing, score=self._sheet(), instrumental=self.instrumental,
                    guidance=blend(self.influence, 1.0, 1.01 if self.composing == "off" else 1.0, 1.4),
                    plan=self.plan(temperature=self._heat(0.8, 1.0, 1.2, 1.4)))

    def _classic(self) -> dict:
        heat, step = self._heat(0.75, 1.0, 1.25, 1.4), VARIETY[self.variety]
        return dict(lyrics=self.words() or EMPTY, tags=self.tags(), seconds=min(240, self.seconds or 240),
                    guidance=blend(self.influence, 1.1, 1.5, 3.0), decode_steps=30 if self.max_mode else 10,
                    plan=self.plan(temperature=heat, topk=lambda i: 50 + int(500 * step) * i))


class Remake(Sung):
    """Something new from audio that's already in the library."""
    mode: Literal["cover", "section", "extend", "add", "band"] = "cover"
    source: str = Field(max_length=40)                      # "id/take"
    source_title: str = Field("", max_length=120)
    closeness: int = Field(60, ge=0, le=100)                # cover: how much of the original to keep
    start: float = Field(0, ge=0, le=600)                   # section
    end: float = Field(0, ge=0, le=600)
    change: int = Field(50, ge=0, le=100)
    where: Literal["end", "start"] = "end"                  # extend
    longer: int = Field(30, ge=5, le=120)
    instrument: str = "drums"                               # add
    band: list[str] = Field(["drums", "bass", "guitar"], max_length=12)
    mix: bool = True                                        # add and band: together with the original, or on its own

    model: Literal["ace", "online"] = "ace"
    keep: Literal["high", "main_melody"] = "high"           # Online cover: the whole arrangement, or only the tune

    @property
    def engine(self) -> str:
        return self.model

    @field_validator("instrument", "band")
    @classmethod
    def known_instrument(cls, v):
        if any(x not in INSTRUMENTS for x in ([v] if isinstance(v, str) else v)):
            raise ValueError("Unknown instrument.")
        return v

    def name(self) -> str:
        what = {"cover": "remake", "section": "new section", "extend": "extended", "band": "with a band",
                "add": f"with {INSTRUMENTS[self.instrument].lower()}"}[self.mode]
        return self.title or f"{self.source_title or 'Song'} ({what})"[:120]

    def about(self) -> str:
        what = {"cover": "Remake", "section": f"New section, {self.start:g} to {self.end:g} s",
                "extend": f"{self.longer} s longer", "add": f"Added {INSTRUMENTS[self.instrument].lower()}",
                "band": "Added " + ", ".join(INSTRUMENTS[x].lower() for x in self.band)}[self.mode]
        return ", ".join([what, *self.tags()])

    def request(self, length: float) -> dict:
        if length > 600:
            raise ValueError("Remakes work on songs up to 10 minutes long.")
        if self.mode in ("cover", "section", "extend") and not words(self.styles):
            raise ValueError("Add a style first, so the new part has a sound to aim for.")
        if words(self.styles) and not self.tags():
            raise ValueError("Everything in Styles is also in Exclude styles.")
        if self.model == "online":
            if self.mode != "cover":
                raise ValueError("The Online engine only does New style.")
            if self.instrumental:
                raise ValueError("The Online engine needs the words to sing. Add lyrics, or let it write them down.")
            tone = [f"sung in {LANGUAGES[self.language]}"] if self.language else []
            return self._online("cover", ", ".join([*self.tags(), *tone]), "music_description", melody_adherence=self.keep)
        ask = dict(seconds=0, plan=self.plan())
        if self.mode == "cover":
            ask |= dict(task="cover", closeness=self.closeness / 100)
        elif self.mode == "section":
            end = min(self.end or length, length)
            if end - self.start < 1:
                raise ValueError("Choose a section at least 1 second long.")
            ask |= dict(task="repaint", start=self.start, end=round(end, 3), keep=round(1 - self.change / 100, 2))
        elif self.mode == "extend":
            if length + self.longer > 600:
                raise ValueError("The longer song would be over 10 minutes. Add less.")
            # half a second of the original is made again too, so the join is smooth
            a, b = (length - 0.5, length + self.longer) if self.where == "end" else (-self.longer, 0.5)
            ask |= dict(task="repaint", start=round(a, 3), end=round(b, 3), keep=0.5)
        else:
            if self.mode == "band" and not self.band:
                raise ValueError("Choose at least one instrument.")
            ask |= dict(task="lego" if self.mode == "add" else "complete", mix=self.mix,
                        instruments=[self.instrument] if self.mode == "add" else self.band, model="acestep-v15-base")
        return self._fast(**ask)


class Assist(BaseModel):
    """Writing help: words and a sound for an idea, or the words and sound of audio you have."""
    task: Literal["write", "listen"]
    model: Literal["ace", "online"] = "ace"
    idea: str = Field("", max_length=1000)
    lyrics: str = Field("", max_length=WORDS)
    instrumental: bool = False
    language: str = ""
    source: str = Field("", max_length=40)

    @field_validator("language")
    @classmethod
    def known(cls, v):
        if v and v not in LANGUAGES:
            raise ValueError("Unknown language.")
        return v

    def request(self) -> dict:
        if self.task == "write" and not self.idea.strip():
            raise ValueError("Describe your idea first.")
        if self.task == "listen" and not self.source:
            raise ValueError("Choose a song first.")
        if self.model == "online":
            if self.task != "listen":
                raise ValueError("The Online engine writes lyrics when it makes the song.")
            return dict(kind="listen", task="listen")
        return dict(task=self.task, idea=self.idea.strip(), lyrics=self.lyrics.strip(), instrumental=self.instrumental,
                    language=self.language, plan=[])


class Speech(Base):
    model: Literal["speech", "online"] = "speech"
    versions: int = Field(1, ge=1, le=4)
    script: str = Field(max_length=60000)
    tone: str = Field("", max_length=600)
    gender: Literal["", "male", "female"] = ""
    music: str = Field("", max_length=40)                   # "id/take" of one of your songs, played underneath
    music_level: int = Field(35, ge=0, le=100)
    variety: Literal["low", "normal", "high"] = "normal"
    # Online only, from here
    voice: str = Field(next(iter(VOICES)), pattern=VOICE_ID)      # ready-made, saved or designed
    voice_name: str = Field("", max_length=120)
    sample: str = Field("", max_length=40)                  # "id/take" of a recording whose voice to use
    sample_from: float = Field(0, ge=0, le=3600)
    allowed: bool = False                                   # you said it's your voice, or that you have permission
    joy: int = Field(0, ge=0, le=100)
    tenderness: int = Field(0, ge=0, le=100)
    sadness: int = Field(0, ge=0, le=100)
    excitement: int = Field(0, ge=0, le=100)
    speed: int = Field(100, ge=50, le=150)
    enhance: bool = False                                   # let the service add feeling to the words

    @property
    def engine(self) -> str:
        return self.model

    def name(self):
        return self.title or " ".join(self.script.split())[:60]

    def about(self):
        if self.model == "online":
            felt = [f for f in FEELINGS if getattr(self, f)]
            return ", ".join(["Your voice sample" if self.sample else self.voice_name or VOICES.get(self.voice, "Another voice"), *felt])
        return self.tone or "Clear and natural"

    def request(self) -> dict:
        if not self.script.strip():
            raise ValueError("Write a script first.")
        if self.model == "online":
            return self._by_noiz()
        if len(self.script) > 6000:
            raise ValueError("The Offline engine takes up to 6000 characters at a time.")
        who = SPEAKERS.get(self.gender) or random.choice(list(SPEAKERS.values()))
        tone = self.tone.strip().rstrip(".") or "natural and clear, at a moderate speed"
        return dict(script=self.script, description=f"{who}'s voice is {tone}. The recording is of very high quality, "
                    "with very clear audio and the voice very close up.",
                    plan=self.plan(temperature=lambda i: {"low": 0.7, "normal": 1.0, "high": 1.2}[self.variety]))


    def _by_noiz(self) -> dict:
        if self.sample and not self.allowed:
            raise ValueError("Confirm that this is your voice, or that you have the person's permission.")
        lines = subtitles(self.script) or [[self.script.strip(), None, None]]
        if any(len(x[0]) > SPOKEN for x in lines):
            raise ValueError(f"The Online engine takes up to {SPOKEN} characters at a time.")
        felt = {f.capitalize(): getattr(self, f) / 100 for f in FEELINGS if getattr(self, f)}
        form = dict(output_format="wav", speed=str(self.speed / 100))
        if felt:
            form["emo"] = json.dumps(felt)
        if self.sample:
            form["similarity_enh"] = "true"
        else:
            form["voice_id"] = self.voice
        return dict(kind="speech", lines=lines, form=form, enhance=self.enhance, sample="", sample_from=self.sample_from,
                    plan=self.plan())


class Voice(Base):
    """Online: new voices made from a description. They aren't copies of anyone."""
    engine: Literal["online"] = "online"
    versions: Literal[3] = 3
    description: str = Field(max_length=1000)

    def name(self):
        return self.title or "Voice: " + " ".join(self.description.split())[:60]

    def about(self):
        return "Designed voices, choose one to use"

    def request(self) -> dict:
        if len(self.description.strip()) < 20:
            raise ValueError("Describe the voice in at least 20 characters: age, tone, accent, pace.")
        return dict(kind="voice", plan=self.plan(),
                    form=dict(voice_description=self.description.strip(), guidance_scale="5", loudness="0.5"))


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


KINDS: dict[str, type[Base]] = {"song": Song, "remake": Remake, "speech": Speech, "voice": Voice, "sound": Sound, "image": Image, "video": Video}
