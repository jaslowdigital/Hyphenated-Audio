"""How far an install is, and how long it still takes. The installer's programs don't report that in a way that can be
read, so this looks at the files they are writing: pip's and uv's temporary folders and the engine's model folder."""

from __future__ import annotations

import importlib.util
import os
import re
import tempfile
import time
from collections import deque
from pathlib import Path

# download size of each model, by its exact version
MODEL_BYTES = {
    "19671f406d603126926c1b7e2adc169acbcade22": 10_092_102_593, "c410d249e71ea9385a7b586865e65b1473e1098d": 4_791_792_772,
    "e432212fec32b8965a14ffa57ae653438d6abd14": 4_791_792_407, "8f24312f187763b9854adeec87e437e2b03bbff1": 7_264_064_917,
    "9a63959a7e34304bd31ef7bf9940ba03ee978c51": 530_563_022, "1f9ce19c1b55ccbee30eb6f964ed799c299837ba": 9_089_919,
    "0fb70412833981ee706a7254c18c538f9b2dc150": 15_752_513_637, "58ec14fd02a123316e4fdaa9fe49fa7a902d1a6f": 6_638_472_623,
    "fbb2dd281092c5b414ef29cf9d8895f386f1feef": 3_763_407_747, "0613663d0d48ea86ba8cb3d7a44f0f65dc596a2a": 3_221_122,
    "5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18": 3_208_951_748, "41f01f3fe87f28c78e2fbf8b568835947dd65ed9": 1_622_443_339,
    "517659da401f2702565ddafda9379efc7ccfc6ab": 11_230_170_555, "f332072aa78be7aecdf3ee76d5c247082da564a6": 32_899_667_397,
    "b8fff7315c768468a5333511427288870b2e9635": 34_203_021_834, "6a2191717ed90cc1e33e10a34f40b4f4952261a0": 2_793_965_154,
    "83dc50289d22a81b1e9998f5b9e111aef7c1fdcd": 181_184_272, "e37978b90ca9030d5170a5c07aadb050351a65bb": 290_590_909,
}
# about; corrected by the sizes the installer prints
TORCH, OTHER = 3_200_000_000, 500_000_000
FIRST = {"torch": 2_900_000_000, "separation": 500_000_000, "splitmodel": 1_900_000_000}
UNPACKED = 0.6                  # uv unpacks while it downloads: what it writes is this much bigger than what it fetches
UNITS = {"k": 1e3, "ki": 1024, "m": 1e6, "mi": 1024 ** 2, "g": 1e9, "gi": 1024 ** 3}
SIZE = re.compile(r"^\s*Downloading \S+ \(([\d.]+) ?([kmg]i?)b\)", re.I)


def size(p: Path, since: float = 0, skip: tuple = ()) -> int:
    """Bytes in a file or folder, of everything changed after `since`."""
    n, todo = 0, [str(p)]
    while todo:
        q = todo.pop()
        try:
            if os.path.isdir(q):
                todo += [e.path for e in os.scandir(q) if Path(e.path) not in skip]
            elif not q.endswith(".incomplete"):           # left by the older downloader, and never used again
                s = os.stat(q)
                n += s.st_size if s.st_mtime >= since else 0
        except OSError:
            pass                                          # it was moved or finished just now
    return n


def uv_cache() -> Path:
    if os.environ.get("UV_CACHE_DIR"):
        return Path(os.environ["UV_CACHE_DIR"])
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "uv" / "cache"
    return Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "uv"


def _entries(kind: str) -> set[Path]:
    """Where the packages being fetched are written."""
    try:
        if kind == "pip":
            return set(Path(tempfile.gettempdir()).glob("pip-unpack-*"))
        c = uv_cache()
        return {*c.glob(".tmp*"), *c.glob("archive-v*/*")}
    except OSError:
        return set()


def plan(e, with_splitting: bool, others=()) -> list[list]:
    """[step, bytes] for what an engine still has to fetch. `others` are the engines that are there before it."""
    from ..separate import MODEL_DIR
    had, wants, out, split = e.has(), e.wants(), [], []
    if with_splitting:
        for k, n in FIRST.items():
            there = any(MODEL_DIR.glob("*.ckpt")) if k == "splitmodel" else \
                importlib.util.find_spec("torch" if k == "torch" else "audio_separator") is not None
            split.append([k, 0 if there else n])
    if had.get("packages") != wants["packages"]:
        out.append(["software", OTHER + (0 if any(o.torch == e.torch for o in others) else TORCH)])
    models = {k: [v[0], MODEL_BYTES.get(v[1], 0)] for k, v in e.models.items() if had.get("models", {}).get(k) != wants["models"][k]}
    return [*out, *(m for k, m in models.items() if k not in e.extras), *split, *(m for k, m in models.items() if k in e.extras)]


def fetched(e, steps: list[list]) -> float:
    """What an install that was cut off already has of the models in `steps`."""
    if e.has():
        return 0                                          # an update: the old version's files say nothing
    p, want = Progress(e, []), dict(map(tuple, steps))
    return sum(min(want.get(v[0], 0), p._measure(v[0])) for v in e.models.values())


class Progress:
    """One install. `line` hears what the installer prints, `look` is called every few seconds."""

    def __init__(self, e, steps: list[list], rate: float = 0):
        self.e, self.steps, self.rate = e, steps, rate
        self.done = [0.0] * len(steps)
        self.at, self.started, self.update = -1, time.time(), bool(e.has())
        self.got, self.samples = 0.0, deque()
        self.before: set[Path] = set()
        self.first = True
        self.announced = 0.0
        self.full = False                   # this step is nearly done, and what comes in isn't counted anymore
        self.slow = 0.0                     # since when it's been too slow to be right
        need = {"software", *(v[0] for k, v in e.models.items() if k not in e.extras)}
        self.needed = [i for i, (k, _) in enumerate(steps) if k in need]

    def line(self, text: str) -> None:
        if m := SIZE.match(text):
            if self.at >= 0 and self.steps[self.at][0] in ("torch", "separation", "software"):
                self.announced += float(m[1]) * UNITS[m[2].lower()]
                self.steps[self.at][1] = max(self.steps[self.at][1], self.announced)
            return
        if not text.startswith("==> "):
            return
        name = text[4:].strip()
        if name.startswith("studio-") and self.at >= 0:      # its second part, the extras
            return
        name = "software" if name.startswith("studio-") else name.removeprefix("downloading ")
        for i, (step, _) in enumerate(self.steps):
            if step == name and i > self.at:
                self.look()
                self.done[:i] = [n for _, n in self.steps[:i]]
                self.at, self.first, self.announced = i, True, 0.0
                self.before = _entries("uv" if step == "software" else "pip")
                return

    def _measure(self, step: str) -> float:
        if step in ("torch", "separation"):
            return sum(size(p) for p in _entries("pip") - self.before)
        if step == "software":
            return sum(size(p) for p in _entries("uv") - self.before) * UNPACKED
        if step == "splitmodel":
            from ..separate import MODEL_DIR
            return size(MODEL_DIR, self.started)
        for folder, v in self.e.models.items():
            if v[0] == step:
                here = self.e.model_dir / folder
                rest = tuple(self.e.model_dir / f for f in self.e.models if f not in (".", folder))
                return size(here, self.started if self.update else 0, rest)
        return 0

    def look(self) -> None:
        now = time.time()
        if self.at >= 0:
            step, total = self.steps[self.at]
            # never all of it before the next step starts, and never back when a temporary file is cleaned up
            most = total * (0.999 if "/" in step else 0.98)        # the size of a model is known exactly
            n = max(self.done[self.at], min(self._measure(step), most))
            self.full = n >= most
            if not self.first:                            # what was there from an earlier try wasn't fetched just now
                self.got += n - self.done[self.at]
            self.done[self.at], self.first = n, False
        self.samples.append((now, self.got))
        while len(self.samples) > 2 and now - self.samples[1][0] > 90:
            self.samples.popleft()
        t, g = self.samples[0]
        if now - t >= 6 and self.got - g > 2e6 and not self.full:           # unpacking isn't downloading, so it keeps the last speed
            self.rate = (self.got - g) / (now - t)

    def stuck(self, minutes: float = 6, speed: float = 300_000) -> bool:
        """A model that's been coming in at a trickle for a while."""
        now = time.time()
        model = self.at >= 0 and "/" in self.steps[self.at][0]
        t, g = self.samples[0] if self.samples else (now, 0)
        if not model or self.full or now - t < 60 or (self.got - g) / (now - t) > speed:
            self.slow = 0.0
        elif not self.slow:
            self.slow = now
        return bool(self.slow) and now - self.slow > minutes * 60

    @property
    def first_left(self) -> float:
        """What's still to come before it can be used."""
        return sum(max(0.0, self.steps[i][1] - self.done[i]) for i in self.needed)

    @property
    def total(self) -> float:
        return sum(n for _, n in self.steps)

    @property
    def left(self) -> float:
        return max(0.0, self.total - sum(self.done))
