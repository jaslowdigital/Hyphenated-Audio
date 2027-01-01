"""Songs on disk. Each song is a folder with song.json and one WAV per take, so everything stays readable without
the program. Default place: Music/Hyphenated Music Studio (change it with HYPHENATED_SONGS)."""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import threading
import time
from pathlib import Path

import numpy as np
import soundfile as sf

ID = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{6}$")
PEAKS = 480
ACTIVE = ("queued", "working")
SHELVES = ("lyrics", "styles", "voices", "characters", "workspaces", "albums", "tags")      # tags: metadata templates
GROUPS = {"workspaces": "workspace", "albums": "album"}       # playlists and albums: the list, and its field in a song


class InUse(Exception):
    """Another program has one of its files open."""


def default_root() -> Path:
    env = os.environ.get("HYPHENATED_SONGS")
    return Path(env) if env else Path.home() / "Music" / "Hyphenated Music Studio"


def peaks(path: Path, n: int = PEAKS) -> list[float]:
    """n values from 0 to 1 for drawing the waveform, read in blocks so long songs don't fill memory."""
    with sf.SoundFile(str(path)) as f:
        size = max(1, -(-f.frames // n))
        p = [float(np.max(np.abs(b))) if len(b) else 0.0 for b in f.blocks(size, dtype="float32")]
    top = max(p, default=0.0) or 1.0
    return [round(v / top, 3) for v in p]


def safe_name(title: str) -> str:
    """A title as a file name that works on Windows, Mac and Linux."""
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title).strip(" .")[:80]
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)", s):
        s += " song"
    return s or "song"


def write_json(path: Path, data, indent: int | None = 1, twice: bool = False) -> None:
    """Never leaves a half-written file, also when the power goes out. twice: with a copy, for what can't be made again."""
    text = json.dumps(data, indent=indent, ensure_ascii=False)
    for p in (path, path.with_suffix(".bak")) if twice else (path,):
        tmp = p.with_name(p.name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        for left in range(20, -1, -1):
            try:
                os.replace(tmp, p)
                break
            except PermissionError:               # Windows: a virus scanner or OneDrive has it open for a moment
                if not left:
                    raise
                time.sleep(0.05)


def read_json(path: Path) -> dict:
    """What write_json(twice=True) wrote, from the copy if the file is damaged."""
    for p in (path, path.with_suffix(".bak")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except (OSError, ValueError):
            pass
    return {}


class Library:
    def __init__(self, root: Path | None = None):
        self.root = Path(root or default_root())
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.rev = int(time.time() * 1000)       # goes up with every change, so the page only reloads what's new
        for d in self.root.glob(".deleted-*"):
            shutil.rmtree(d, ignore_errors=True)
        for s in self.all():                      # a song that was being made when the program closed
            changed = False
            if s["status"] in ACTIVE:
                s.update(status="failed" if not s["takes"] else "done", message="Stopped when the program closed.")
                changed = True
            for t in s["takes"]:
                if (t.get("finish") or {}).get("status") in ACTIVE:
                    t["finish"] = {"status": "failed", "message": "Stopped when the program closed."}
                    changed = True
                if (t.get("stems") or {}).get("status") in ACTIVE:
                    t["stems"].update(status="failed", message="Stopped when the program closed.")
                    changed = True
                if (t.get("voice") or {}).get("status") in ACTIVE:
                    t["voice"] = {"status": "failed", "message": "Stopped when the program closed."}
                    changed = True
            if changed:
                self.save(s)

    def dir(self, song_id: str) -> Path:
        if not ID.match(song_id):
            raise KeyError(song_id)
        return self.root / song_id

    def new(self, kind: str, title: str, about: str, settings: dict, workspace: str = "", status="queued",
            engine: str = "") -> dict:
        """kind: song, speech, sound, image, video, or audio (your own recording). about: the line under the title.
        settings: what was on the page, so it can be put back there."""
        song = dict(id=time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3), kind=kind, title=title, about=about,
                    settings=settings, engine=engine, workspace=workspace, created=time.time(), starred=False, status=status,
                    message="", takes=[])
        if kind in ("song", "speech", "sound"):       # the metadata template you chose for everything new, if any
            fields = next((x["fields"] for x in self.shelf()["tags"] if x.get("default")), None)
            if fields:
                song["tags"] = {"Track Title": title, **fields}
        self.dir(song["id"]).mkdir(parents=True)
        self.save(song)
        return song

    def save(self, song: dict) -> None:
        with self.lock:
            write_json(self.dir(song["id"]) / "song.json", song)
            self.rev += 1

    def get(self, song_id: str) -> dict:
        with self.lock:
            try:
                return json.loads((self.dir(song_id) / "song.json").read_text(encoding="utf-8"))
            except FileNotFoundError:
                raise KeyError(song_id) from None

    def update(self, song_id: str, change) -> dict:
        """Read, change(song), save, as one step."""
        with self.lock:
            s = self.get(song_id)
            change(s)
            self.save(s)
            return s

    def all(self) -> list[dict]:
        out = []
        for d in sorted(self.root.iterdir(), reverse=True):
            if ID.match(d.name):
                try:
                    out.append(self.get(d.name))
                except (KeyError, ValueError):
                    continue
        return out

    def take(self, song: dict, n: int) -> dict:
        for t in song["takes"]:
            if t["n"] == n:
                return t
        raise KeyError(f"take {n}")

    def add_take(self, song_id: str, n: int, seed: int | None, **more) -> dict:
        p = next(p for p in sorted(self.dir(song_id).glob(f"take_{n}.*")) if p.suffix in (".wav", ".png", ".mp4"))
        t = dict(n=n, file=p.name, seed=seed, **more)
        if p.suffix == ".wav":
            t.update(seconds=round(sf.info(str(p)).duration, 2), peaks=peaks(p))
            if p.with_suffix(".abc").is_file():
                t["score"] = True
        return self.update(song_id, lambda s: s["takes"].append(t))

    # ---- things you save to use again: lyrics, styles, voices, characters, and your playlists ("workspaces" in the files)

    def shelf(self) -> dict:
        with self.lock:
            d = read_json(self.root / "shelf.json")
            return {k: d.get(k, []) for k in SHELVES}

    def change_shelf(self, change) -> dict:
        with self.lock:
            d = self.shelf()
            change(d)
            write_json(self.root / "shelf.json", d, twice=True)
            self.rev += 1
            return d

    def group(self, entry: str) -> tuple[str, dict]:
        """The playlist or album with this id, and which of the two it is."""
        d = self.shelf()
        for shelf in GROUPS:
            for x in d[shelf]:
                if x["id"] == entry:
                    return shelf, x
        raise KeyError(entry)

    def has_playlist(self, title: str) -> bool:
        return any(x["title"] == title for x in self.shelf()["workspaces"])

    def move(self, ids: list[str], title: str, field: str = "workspace") -> None:
        with self.lock:
            for i in ids:
                self.update(i, lambda s: s.update({field: title}))

    def rename_group(self, entry: str, title: str) -> dict:
        with self.lock:
            shelf, old = self.group(entry)
            d = self.change_shelf(lambda d: [x.update(title=title) for x in d[shelf] if x["id"] == entry])
            field = GROUPS[shelf]
            self.move([s["id"] for s in self.all() if s.get(field) == old["title"]], title, field)
            return next(x for x in d[shelf] if x["id"] == entry)

    def delete_group(self, entry: str, to: str) -> int:
        """Its songs go to the playlist (or album) `to`, or to none. Nothing you made is deleted."""
        with self.lock:
            shelf, x = self.group(entry)
            kind, target = self.group(to) if to else (shelf, {"title": ""})
            if kind != shelf:
                raise KeyError(to)
            field = GROUPS[shelf]
            ids = [s["id"] for s in self.all() if s.get(field) == x["title"]]
            self.move(ids, target["title"], field)
            self.change_shelf(lambda d: d.update({shelf: [y for y in d[shelf] if y["id"] != entry]}))
            return len(ids)

    def did(self, song_id: str, what: str) -> dict:
        """played, downloaded or shared: when it last was, and how often it was played."""
        def change(s):
            s[what] = time.time()
            if what == "played":
                s["plays"] = s.get("plays", 0) + 1
        return self.update(song_id, change)

    def settings(self) -> dict:
        """What's filled in on the page, so it's there after an update and in any browser."""
        with self.lock:
            return read_json(self.root / "settings.json")

    def save_settings(self, new: dict, first: bool = False) -> None:
        with self.lock:
            old = self.settings()
            one, two = (new, old) if first else (old, new)            # the second one wins
            d = {k: {**one.get(k, {}), **two.get(k, {})} for k in ("drafts", "view")}
            write_json(self.root / "settings.json", d, None, twice=True)

    def delete(self, song_id: str) -> None:
        with self.lock:
            d = self.dir(song_id)
            if not d.is_dir():
                raise KeyError(song_id)
            gone = self.root / f".deleted-{song_id}"
            try:
                os.replace(d, gone)               # all of it or nothing: Windows refuses when a file in it is open
            except PermissionError:
                raise InUse from None
            self.rev += 1
            shutil.rmtree(gone, ignore_errors=True)
