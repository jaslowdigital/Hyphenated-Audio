"""The local server behind Hyphenated Music Studio. Only this computer can reach it, and it loads nothing from the
internet. One worker makes songs and finishes takes in order, because each uses most of the machine."""

from __future__ import annotations

import atexit
import json
import os
import queue
import secrets
import shutil
import subprocess
import sys
import tempfile
import zipfile
import threading
import time
from pathlib import Path
from typing import Literal

import soundfile as sf
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from . import NAME, VERSION, create, edits, engine, login, score, stems, tags
from .library import ACTIVE, GROUPS, SHELVES, InUse, Library, peaks, safe_name

WEB = Path(__file__).with_name("web")
ASSETS = engine.ROOT / "assets"


class Edit(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=120)
    starred: bool | None = None
    disliked: bool | None = None
    trashed: bool | None = None
    notes: str | None = Field(None, max_length=8000)
    workspace: str | None = Field(None, max_length=60)


class Move(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=5000)
    to: str = Field("", max_length=60)           # a playlist's or album's id, or "" for none
    album: bool = False                          # with to="": out of its album instead of its playlist


class PlaylistName(BaseModel):
    title: str = Field(min_length=1, max_length=60)


class Tags(BaseModel):
    tags: dict[str, str] = Field({}, max_length=200)


class TagTemplate(Tags):
    title: str = Field(min_length=1, max_length=60)


class Default(BaseModel):
    on: bool


class Saved(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    text: str = Field("", max_length=8000)


class PageSettings(BaseModel):
    """What changed on the page. Only that, so two open windows don't undo each other."""
    drafts: dict = {}
    view: dict = {}
    first: bool = False                       # a page's starting values: never over something that's saved


class NewVoice(BaseModel):
    source: str = Field(max_length=40)                   # "id/take" of a recording
    start: float = Field(0, ge=0, le=3600)
    name: str = Field(min_length=1, max_length=80)
    allowed: bool = False


class Password(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class FinishRequest(BaseModel):
    split: bool = True
    midi: bool = True
    master: bool = True
    strength: int = Field(40, ge=0, le=100)


class Split(BaseModel):
    want: list[str] = Field([], max_length=20)         # empty: every instrument that can be heard
    rest: bool = False                                 # one instrument, and the song without it


class Resing(create.Singer):
    singer: str = Field(min_length=1, max_length=40)


class Opinion(BaseModel):
    like: int = Field(0, ge=-1, le=1)


class ScoreEdit(BaseModel):
    """What to do to a score. `before` is the one it's compared with."""
    text: str = Field(max_length=60000)
    before: str = Field("", max_length=60000)
    do: Literal["check", "melody", "instrumental", "tempo", "chord"] = "check"
    bpm: int = Field(0, ge=0, le=300)
    old: str = Field("", max_length=16)
    new: str = Field("", max_length=16)


SOUNDING = ("song", "audio", "sound")
VOICED = ("audio", "speech")
AUDIO_IN = {".wav", ".flac", ".mp3", ".aif", ".aiff", ".ogg", ".m4a", ".webm", ".opus", ".aac"}
IMAGE_IN = {".png", ".jpg", ".jpeg", ".webp"}
MAX_UPLOAD = 1_000_000_000
MEDIA = {".wav": "audio/wav", ".png": "image/png", ".mp4": "video/mp4"}


def ffmpeg(*args: str) -> None:
    ff = shutil.which("ffmpeg")
    if not ff:
        raise RuntimeError("This needs FFmpeg, which isn't installed.")
    r = subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", *args[:-1],
                        "-map_metadata", "-1", "-bitexact", args[-1]], capture_output=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError("FFmpeg couldn't do this: " + (r.stderr.strip().splitlines() or ["unknown error"])[-1][:200])


class Worker:
    def __init__(self, lib: Library):
        self.lib, self.jobs = lib, queue.Queue()
        self.cancel: dict[str, threading.Event] = {}
        self.now: dict | None = None
        self.assist: dict | None = None                  # the latest writing help
        self.numbering = threading.Lock()                # so two new versions can't take the same number
        threading.Thread(target=self._loop, daemon=True).start()

    def add_item(self, item: dict, request: dict) -> None:
        self.cancel[item["id"]] = threading.Event()
        self.jobs.put(("make", item["id"], None, request))

    def add_assist(self, request: dict) -> dict:
        i = "assist-" + secrets.token_hex(6)
        self.cancel[i] = threading.Event()
        self.assist = dict(id=i, task=request["task"], status="queued", message="", text=None)
        self.jobs.put(("assist", i, None, request))
        return self.assist

    def add_finish(self, song_id: str, n: int, opts: FinishRequest) -> None:
        self.jobs.put(("finish", song_id, n, opts))

    def add_split(self, song_id: str, n: int, ask: dict) -> None:
        self.cancel[f"{song_id}/{n}"] = threading.Event()
        self.jobs.put(("split", song_id, n, ask))

    def add_sing(self, song_id: str, n: int, ask: dict) -> None:
        self.cancel[f"{song_id}/{n}/voice"] = threading.Event()
        self.jobs.put(("sing", song_id, n, ask))

    def _loop(self):
        while True:
            kind, song_id, n, opts = self.jobs.get()
            self.now = dict(kind=kind, song=song_id, take=n or 1, stage="Starting", progress=0.0, started=time.time())
            try:
                if kind == "finish":
                    self._finish(song_id, n, opts)
                elif kind == "split":
                    self._split(song_id, n, opts)
                elif kind == "sing":
                    self._sing(song_id, n, opts)
                else:
                    (self._make if kind == "make" else self._help)(song_id, opts)
            except KeyError:
                pass                                     # deleted while it waited
            except Exception as e:
                print(f"{kind} failed: {e}")
            finally:
                self.now = None
                if kind != "finish":
                    self.cancel.pop(f"{song_id}/{n}" if kind == "split" else song_id, None)

    def _event(self, e: dict):
        if self.now is None:
            return
        if e.get("stage") and (e["stage"], e.get("take", 1)) != (self.now["stage"], self.now["take"]):
            self.now["started"] = time.time()
        self.now.update({k: e[k] for k in ("stage", "take", "progress", "device") if k in e})

    def path(self, ref: str, kinds: tuple) -> Path:
        """The file behind "id/take", if it's one of `kinds`."""
        i, _, n = ref.partition("/")
        item = self.lib.get(i)
        if item["kind"] not in kinds or not n.isdigit():
            raise KeyError(ref)
        return self.lib.dir(i) / self.lib.take(item, int(n))["file"]

    def _after(self, item: dict, n: int):
        """Music under a voice, or a soundtrack on a clip."""
        s = item["settings"]
        if not s.get("music") or item["kind"] not in ("speech", "video"):
            return
        self._event(dict(stage="Adding music", take=n, progress=0.95))
        d, music = self.lib.dir(item["id"]), self.path(s["music"], ("song", "audio", "sound"))
        if item["kind"] == "speech":
            src, tmp = d / f"take_{n}.wav", d / "mix.wav"
            secs = sf.info(str(src)).duration + 1.5
            level = 0.02 + 0.5 * (s["music_level"] / 100) ** 1.5
            ffmpeg("-i", str(src), "-stream_loop", "-1", "-i", str(music), "-filter_complex",
                   f"[0:a]aresample=48000,aformat=channel_layouts=stereo,apad=pad_dur=1.5[v];[1:a]aresample=48000,"
                   f"aformat=channel_layouts=stereo,volume={level:.3f},afade=t=in:d=0.6,"
                   f"afade=t=out:st={max(0, secs - 1.5):.2f}:d=1.5[m];[v][m]amix=inputs=2:duration=first:normalize=0,"
                   "alimiter=limit=0.95:level=disabled", "-t", f"{secs:.2f}", "-c:a", "pcm_s24le", str(tmp))
        else:
            src, tmp = d / f"take_{n}.mp4", d / "mix.mp4"
            ffmpeg("-i", str(src), "-ss", str(s["music_from"]), "-i", str(music), "-map", "0:v", "-map", "1:a", "-c:v",
                   "copy", "-c:a", "aac", "-b:a", "256k", "-t", str(s["seconds"]), "-movflags", "+faststart", str(tmp))
        os.replace(tmp, src)

    def _help(self, i: str, request: dict):
        mine = self.assist if self.assist and self.assist["id"] == i else {}
        got = {}

        def event(e):
            got.update(e["text"]) if "text" in e else self._event(e)
        try:
            if self.cancel[i].is_set():
                raise engine.Stopped
            mine.update(status="working")
            with tempfile.TemporaryDirectory(prefix="hyph_assist_", ignore_cleanup_errors=True) as tmp:
                engine.generate(request["engine"], request, Path(tmp), event, self.cancel[i])
            if not got:
                raise engine.EngineError("The model didn't write anything. Try again.")
            mine.update(text=got, status="done")
        except engine.Stopped:
            mine.update(status="stopped")
        except Exception as e:
            mine.update(status="failed", message=str(e))

    def _make(self, song_id: str, request: dict):
        flag = self.cancel[song_id]
        song = self.lib.get(song_id)
        if flag.is_set():
            return self._end(song_id, "stopped", "Stopped before it started.")
        self.lib.update(song_id, lambda s: s.update(status="working"))

        def event(e):
            if "done" in e:
                n = int(e["done"])
                try:
                    self._after(song, n)
                except (RuntimeError, KeyError) as err:
                    reason = "that song was deleted" if isinstance(err, KeyError) else str(err)
                    self.lib.update(song_id, lambda s: s.update(note=f"Made without the music: {reason}"))
                self.lib.add_take(song_id, n, int(e["seed"]))
            else:
                self._event(e)
        try:
            engine.generate(song.get("engine") or song["kind"], request, self.lib.dir(song_id), event, flag)
        except engine.Stopped:
            return self._end(song_id, "stopped", "You stopped this.")
        except Exception as e:
            return self._end(song_id, "failed", str(e))
        if not self.lib.get(song_id)["takes"]:
            return self._end(song_id, "failed", "The engine finished without making anything.")
        self._end(song_id, "done", "")
        made, x = [t["n"] for t in self.lib.get(song_id)["takes"]], song["settings"]
        if x.get("singer"):
            for n in made:
                self.cancel[f"{song_id}/{n}/voice"] = threading.Event()
            self.lib.update(song_id, lambda s: [t.update(voice=dict(status="queued")) for t in s["takes"] if t["n"] in made])
            made = [self._sing(song_id, n, x) for n in made]
        if x.get("finish"):
            from ..separate import available_backend
            for n in made:
                self.lib.update(song_id, lambda s: self.lib.take(s, n).update(finish=dict(status="queued")))
                self.add_finish(song_id, n, FinishRequest(split=bool(available_backend())))

    def _sing(self, song_id: str, n: int, ask: dict) -> int:
        """Adds a version with the lead voice sung by someone else. Returns its number, or n when that didn't work."""
        flag, d = self.cancel[f"{song_id}/{n}/voice"], self.lib.dir(song_id)
        self.now = dict(kind="sing", song=song_id, take=n, stage="Starting", progress=0.0, started=time.time())

        def put(**kw):
            self.lib.update(song_id, lambda s: self.lib.take(s, n).update(voice=kw))
        event = lambda e: None if "done" in e else self._event(e | dict(take=n))
        mixed = d / "voice.part"
        try:
            put(status="working")
            src = d / self.lib.take(self.lib.get(song_id), n)["file"]
            try:
                sample = self.path(ask["singer"], VOICED)
            except KeyError:
                raise engine.EngineError("The recording of this voice was deleted.")
            with tempfile.TemporaryDirectory(prefix="hyph_voice_", ignore_cleanup_errors=True) as tmp:
                tmp = Path(tmp)
                engine.release()                         # the separator needs the graphics card
                req = tmp / "split.json"
                req.write_text(json.dumps(dict(src=str(src), out=str(tmp), want=["lead"], rest=True)), encoding="utf-8")
                engine.follow([sys.executable, "-m", "stemforge.musicstudio.stems", req], event, flag)
                lead, rest, new, seed = tmp / "lead.wav", tmp / "not-lead.wav", tmp / "new", secrets.randbelow(2**31)
                if abs(stems.fit(lead, 48000, sf.info(str(lead)).frames)).max() < stems.SILENT:
                    raise engine.EngineError("No singing was found in this song.")
                new.mkdir()
                engine.generate("sing", dict(source=str(lead), sample=str(sample), sample_from=ask.get("singer_from", 0),
                                             strength=ask.get("singer_strength", 50), octave=ask.get("singer_octave", 0),
                                             plan=[dict(n=1, seed=seed)]), new, event, flag)
                self._event(dict(stage="Mixing", take=n, progress=0.98))
                stems.resing(lead, new / "take_1.wav", rest, mixed)
            with self.numbering:
                to = max(t["n"] for t in self.lib.get(song_id)["takes"]) + 1
                os.replace(mixed, d / f"take_{to}.wav")
                self.lib.add_take(song_id, to, seed, how=f"Sung by {ask.get('singer_title') or 'a custom voice'}, "
                                  f"strength {ask.get('singer_strength', 50)}%", source=n, sung=True)
            put(status="done")
            return to
        except engine.Stopped:
            put(status="stopped", message="You stopped this.")
        except KeyError:
            raise                                        # the song itself is gone
        except Exception as e:
            put(status="failed", message=str(e))
        finally:
            mixed.unlink(missing_ok=True)
            self.cancel.pop(f"{song_id}/{n}/voice", None)
        return n

    def _end(self, song_id, status, message):
        self.lib.update(song_id, lambda s: s.update(status="done" if s["takes"] else status,
                                                       message=message or s.pop("note", "")))

    def _split(self, song_id: str, n: int, ask: dict):
        flag = self.cancel[f"{song_id}/{n}"]
        song, d = self.lib.get(song_id), self.lib.dir(song_id)
        src = d / self.lib.take(song, n)["file"]

        def put(new=(), **kw):
            def change(s):
                t = self.lib.take(s, n)
                x = t.setdefault("stems", dict(parts=[]))
                for key, wav in new:
                    v = max((p["v"] for p in x["parts"] if p["key"] == key), default=0) + 1
                    to = d / "stems" / str(n) / f"{key}-{v}.wav"
                    to.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(wav, to)
                    x["parts"].append(dict(id=f"{key}-{v}", key=key, name=stems.name_of(key), v=v, peaks=peaks(to),
                                           file=to.relative_to(d).as_posix(), redrawn=key in stems.REDRAWN))
                x.update(kw)
            self.lib.update(song_id, change)
        put(status="working", message="")
        event = lambda e: self._event(e | dict(take=n))
        try:
            with tempfile.TemporaryDirectory(prefix="hyph_stems_", ignore_cleanup_errors=True) as tmp:
                tmp = Path(tmp)
                cut = [k for k in ask["want"] if k in stems.PARTS]
                if cut or not ask["want"]:
                    engine.release()                     # the separator needs the graphics card
                    req = tmp / "split.json"
                    req.write_text(json.dumps(dict(src=str(src), out=str(tmp), want=cut, rest=ask["rest"])), encoding="utf-8")
                    done = engine.follow([sys.executable, "-m", "stemforge.musicstudio.stems", req], event, flag)
                    put([(k, tmp / f"{k}.wav") for k in done.get("parts", [])])
                again = [k for k in ask["want"] if k in stems.REDRAWN]
                if again:
                    seed, x = secrets.randbelow(2**31), song["settings"]
                    engine.generate("ace", dict(
                        task="extract", model="acestep-v15-base", source=str(src), seconds=0, exclude="", instrumental=False,
                        caption=str(x.get("styles") or "")[:500], lyrics="", language=x.get("language") or "",
                        plan=[dict(n=i + 1, seed=seed, track=k) for i, k in enumerate(again)]), tmp,
                        lambda e: put([(again[int(e["done"]) - 1], tmp / f"take_{e['done']}.wav")]) if "done" in e else event(e), flag)
            put(status="done")
        except engine.Stopped:
            put(status="stopped", message="You stopped this.")
        except Exception as e:
            put(status="failed", message=str(e))

    def _finish(self, song_id: str, n: int, opts: FinishRequest):
        d = self.lib.dir(song_id)
        song = self.lib.get(song_id)

        def put(**kw):
            self.lib.update(song_id, lambda s: self.lib.take(s, n).update(finish=kw))
        put(status="working")
        try:
            from ..ingest import safe_name as stem_name
            from ..pipeline import JobOptions, run_job
            engine.release()                             # splitting needs the graphics card too
            with tempfile.TemporaryDirectory(prefix="hyph_finish_") as tmp:
                src = Path(tmp) / f"{stem_name(safe_name(song['title']))}.wav"
                shutil.copy(d / self.lib.take(song, n)["file"], src)
                job = run_job([src], d / "finished", JobOptions(
                    strength=opts.strength / 100, split_mixes=opts.split, make_midi=opts.midi, master=opts.master,
                    stem_overrides={src.stem: "full mix"}),
                    progress=lambda f, msg: self._event(dict(stage=msg, take=n, progress=round(f, 3))))
            masters = sorted((job.job_dir / "mastered").glob("*"))
            rel = lambda p: p.relative_to(d).as_posix()
            put(status="done", zip=rel(job.stems_zip), everything=rel(job.zip_path),
                master=rel(masters[0]) if masters else None,
                tracks=[r.name for r in job.stems], split=len(job.stems) > 1)
        except Exception as e:
            put(status="failed", message=str(e))


OPEN = ("/login", "/login.js", "/style.css", "/api/login")      # what someone who isn't signed in can load
OPEN_FOLDERS = ("/fonts/", "/assets/")


def create_app(lib: Library | None = None, on_quit=None, domain: str = "", door: login.Login | None = None) -> FastAPI:
    """On your own computer by default. With a domain, everyone has to sign in, also on this computer."""
    if domain and not (door and door.ready):
        raise ValueError("Set a password before putting the studio on a domain.")
    lib = lib or Library()
    worker, installer = Worker(lib), engine.Installer()
    app = FastAPI(title=NAME, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.worker, app.state.installer = worker, installer
    atexit.register(installer.close)

    @app.middleware("http")
    async def only_this_page(request: Request, call_next):
        """A website you visit must not be able to use the studio: refuse other host names and other origins."""
        host = request.headers.get("host", "")
        if domain:
            if host.lower() != domain:
                return JSONResponse({"detail": "Unknown address."}, 403)
        elif host.rsplit(":", 1)[0] not in ("127.0.0.1", "localhost"):
            return JSONResponse({"detail": "This program only answers on this computer."}, 403)
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD") and (origin or domain) and origin != (f"https://{domain}" if domain else f"http://{host}"):
            return JSONResponse({"detail": "Request from another site refused."}, 403)
        path = request.url.path
        if domain and not (path in OPEN or path.startswith(OPEN_FOLDERS) or door.signed_in(request.cookies.get(login.COOKIE))):
            if path.startswith("/api/"):
                return JSONResponse({"detail": "Sign in first."}, 401)
            return RedirectResponse("/login", 303)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'"
        response.headers["Cache-Control"] = "private, no-cache"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if domain:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.exception_handler(KeyError)
    async def missing(_, __):
        return JSONResponse({"detail": "That isn't in your library any more."}, 404)

    @app.exception_handler(InUse)
    async def in_use(_, __):
        return JSONResponse({"detail": "Another program has a file of this open. Close that program, or stop playing it, then try again."}, 409)

    @app.get("/api/state")
    def state(rev: int = 0):
        from ..separate import available_backend
        now = lib.rev                                    # read before the songs: a change in between is sent again
        return dict(name=NAME, version=VERSION, setup=installer.state(), now=worker.now, rev=now,
                    items=lib.all() if rev != now else None, shelf=lib.shelf(),
                    folder=str(lib.root), can_split=bool(available_backend()), can_sing=engine.can_sing(), ffmpeg=bool(shutil.which("ffmpeg")),
                    parts=stems.PARTS, redrawn=stems.REDRAWN, keys=create.KEYS, spoken=create.SPOKEN, hosted=bool(domain), languages=create.LANGUAGES, instruments=create.INSTRUMENTS, assist=worker.assist)

    def need(key: str):
        if not engine.installed(key):
            raise HTTPException(409, f"Install the {engine.ENGINES[key].label.lower()} engine first.")

    def problems(e: ValidationError) -> HTTPException:
        return HTTPException(422, " ".join(f"{x['loc'][0] if x['loc'] else 'Page'}: {x['msg'].removeprefix('Value error, ')}." for x in e.errors()))

    def can_sing(page) -> None:
        """Whether the song can get the voice that's asked for."""
        from ..separate import available_backend
        if not engine.can_sing():
            raise HTTPException(409, "Custom singing voices aren't part of this version yet.")
        need("sing")
        if not available_backend():
            raise HTTPException(409, "Custom singing voices need stem splitting, which is installed together with them. Install them again.")
        voice_source(page.singer, page.allowed)
        page.singer_title = page.singer_title or lib.get(page.singer.split("/")[0])["title"][:120]

    def voice_source(ref: str, allowed: bool) -> str:
        """The recording to take a voice from. Voices made from a description aren't anyone's, and saved ones were asked about."""
        path, item = worker.path(ref, VOICED), lib.get(ref.split("/")[0])
        if not (allowed or item["settings"].get("voice") or item.get("engine") == "speech"):
            raise HTTPException(422, "Confirm that this is your voice, or that you have the person's permission.")
        return str(path)

    @app.get("/api/settings")
    def get_settings():
        return lib.settings()

    @app.put("/api/settings")
    def put_settings(r: PageSettings):
        d = r.model_dump(exclude={"first"})
        if len(json.dumps(d)) > 1_000_000:
            raise HTTPException(413, "That's too much to save.")
        lib.save_settings(d, r.first)
        return {}

    @app.post("/api/voices")
    def save_voice(r: NewVoice):
        """Keeps up to 30 seconds of a recording as a voice to use again."""
        src = Path(voice_source(r.source, r.allowed))
        with sf.SoundFile(str(src)) as f:
            f.seek(min(f.frames, int(r.start * f.samplerate)))
            x, rate = f.read(30 * f.samplerate, dtype="float32", always_2d=True), f.samplerate
        if len(x) < 5 * rate:
            raise HTTPException(422, "The voice sample is too short. Use 10 to 30 seconds of clear talking.")
        item = lib.new("audio", " ".join(r.name.split()) or "My voice", "Saved voice", dict(voice=True), "", "done")
        sf.write(str(lib.dir(item["id"]) / "take_1.wav"), x, rate, subtype="PCM_24")
        return lib.add_take(item["id"], 1, None)

    @app.post("/api/create/{kind}")
    async def make(kind: str, request: Request):
        if kind not in create.KINDS:
            raise HTTPException(404, "Unknown kind.")
        try:
            page = create.KINDS[kind].model_validate(await request.json())
            key = getattr(page, "engine", kind)
            need(key)
            if getattr(page, "singer", ""):
                can_sing(page)
            if kind == "remake":
                src = worker.path(page.source, SOUNDING)
                page.source_title = lib.get(page.source.split("/")[0])["title"]
                ask = page.request(sf.info(str(src)).duration) | dict(source=str(src))
            else:
                ask = page.request()
            if key == "ace" and engine.missing(key, ask.get("model", "")):
                raise HTTPException(409, "Adding instruments needs a part of the Fast engine that isn't downloaded yet." if ask["model"].endswith("base")
                                    else "Max mode needs a part of the Fast engine that isn't downloaded yet. Turn Max mode off to make it now.")
            if getattr(page, "sample", "") and key == "voice":
                ask["sample"] = voice_source(page.sample, page.allowed)
            if getattr(page, "start", "") and kind == "video":
                ask["start"] = str(worker.path(page.start, ("image",)))
            if getattr(page, "reference", "") and key == "ace":
                ask["reference"] = str(worker.path(page.reference, SOUNDING))
            if getattr(page, "music", ""):
                worker.path(page.music, SOUNDING)
        except ValidationError as e:
            raise problems(e)
        except ValueError as e:
            raise HTTPException(422, str(e))
        settings = page.model_dump(exclude={"title", "workspace"})
        settings["seed"] = ask["plan"][0]["seed"]
        item = lib.new("song" if kind == "remake" else kind, page.name(), page.about(), settings,
                       page.workspace if lib.has_playlist(page.workspace) else "", engine=key)
        worker.add_item(item, ask)
        return item

    @app.post("/api/assist")
    async def assist(request: Request):
        try:
            page = create.Assist.model_validate(await request.json())
            need(page.engine)
            if worker.assist and worker.assist["status"] in ACTIVE:
                raise HTTPException(409, "It's still working on the last one.")
            ask = page.request() | dict(engine=page.engine)
            if page.task != "write":
                ask["source"] = str(worker.path(page.source, (*SOUNDING, "speech")))
        except ValidationError as e:
            raise problems(e)
        except ValueError as e:
            raise HTTPException(422, str(e))
        return worker.add_assist(ask)

    @app.post("/api/assist/stop")
    def stop_assist():
        flag = worker.cancel.get(worker.assist["id"]) if worker.assist else None
        if flag:
            flag.set()
        return {}

    @app.post("/api/score")
    def edit_score(r: ScoreEdit):
        try:
            t = score.check(r.text)
            if r.do == "melody":
                t = score.melody_only(t)
            elif r.do == "instrumental":
                t = score.instrumental(t)
            elif r.do == "tempo":
                if not 40 <= r.bpm <= 220:
                    raise ValueError("BPM is between 40 and 220.")
                t = score.set_tempo(t, r.bpm)
            elif r.do == "chord":
                t = score.swap_chord(t, r.old, r.new)
            return dict(text=t, **score.describe(t), changed=score.same_melody(r.before, t) if r.before.strip() else [])
        except ValueError as e:
            raise HTTPException(422, str(e))

    @app.get("/api/items/{song_id}/takes/{n}/score")
    def get_score(song_id: str, n: int):
        p = (lib.dir(song_id) / lib.take(lib.get(song_id), n)["file"]).with_suffix(".abc")
        if not p.is_file():
            raise HTTPException(404, "This version has no score.")
        return dict(text=p.read_text(encoding="utf-8"))

    @app.post("/api/import")
    async def import_(request: Request, name: str, workspace: str = ""):
        """Your own audio (upload or recording) or picture, added to the library."""
        ext = Path(name).suffix.lower()
        kind = "audio" if ext in AUDIO_IN else "image" if ext in IMAGE_IN else ""
        if not kind:
            raise HTTPException(415, "That file type isn't supported. Use WAV, FLAC, MP3, AIFF, OGG, M4A, PNG, JPG or WebP.")
        fd, tmp = tempfile.mkstemp(suffix=ext)
        try:
            size = 0
            with os.fdopen(fd, "wb") as f:
                async for block in request.stream():
                    size += len(block)
                    if size > MAX_UPLOAD:
                        raise HTTPException(413, "That file is too big (over 1 GB).")
                    f.write(block)
            return await run_in_threadpool(_import, kind, Path(name).stem[:120] or "Untitled",
                                             workspace if lib.has_playlist(workspace) else "", Path(tmp))
        finally:
            Path(tmp).unlink(missing_ok=True)

    def _import(kind, title, workspace, src: Path):
        item = lib.new(kind, title, "Your own recording" if kind == "audio" else "Your own picture", {}, workspace, "done")
        d = lib.dir(item["id"])
        try:
            if kind == "audio":
                ffmpeg("-i", str(src), "-vn", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s24le", str(d / "take_1.wav"))
            else:
                from PIL import Image, ImageOps
                ImageOps.exif_transpose(Image.open(src)).convert("RGB").save(d / "take_1.png")
                return lib.add_take(item["id"], 1, None)
            lib.update(item["id"], lambda s: s.update(tags=tags.read(src)))         # what it says about itself stays with it
            return lib.add_take(item["id"], 1, None)
        except Exception as e:
            lib.delete(item["id"])
            raise HTTPException(422, str(e) if isinstance(e, RuntimeError) else "That file couldn't be read.")

    @app.post("/api/shelf/{shelf}")
    def keep(shelf: str, r: Saved):
        if shelf not in SHELVES or shelf == "tags":        # /api/tag-templates
            raise HTTPException(404, "Unknown list.")
        if shelf in GROUPS and len(r.title) > 60:
            raise HTTPException(422, "That name is too long.")
        entry = dict(id=secrets.token_hex(6), title=" ".join(r.title.split()), text=r.text, saved=time.time())

        def add(d):
            if shelf in GROUPS and any(x["title"].lower() == entry["title"].lower() for x in d[shelf]):
                raise HTTPException(409, "There's already one with that name.")
            d[shelf].insert(0, entry)
        lib.change_shelf(add)
        return entry

    @app.delete("/api/shelf/{shelf}/{entry}")
    def drop(shelf: str, entry: str):
        if shelf not in SHELVES or shelf in GROUPS:        # /api/playlists asks where the songs go
            raise HTTPException(404, "Unknown list.")
        lib.change_shelf(lambda d: d.update({shelf: [x for x in d[shelf] if x["id"] != entry]}))
        return {}

    editing = worker.numbering

    def not_busy(s):
        if s["status"] in ACTIVE or any((t.get(x) or {}).get("status") in ACTIVE for t in s["takes"] for x in ("finish", "stems", "voice")):
            raise HTTPException(409, "This is still being worked on. Stop it or let it finish first.")

    @app.patch("/api/items/{song_id}")
    def edit(song_id: str, e: Edit):
        new = e.model_dump(exclude_none=True)
        if "title" in new and not (title := " ".join(new["title"].split())):
            raise HTTPException(422, "Give it a name.")
        elif "title" in new:
            new["title"] = title
        if new.get("workspace") and not lib.has_playlist(new["workspace"]):
            raise HTTPException(404, "That playlist isn't there anymore.")
        if new.get("trashed"):
            not_busy(lib.get(song_id))
        if new.get("starred"):
            new["disliked"] = False
        elif new.get("disliked"):
            new["starred"] = False

        def change(s):
            t = s.get("tags") or {}
            if "title" in new and t.get("Track Title") == s["title"]:              # the file's title follows the song's
                t["Track Title"] = new["title"]
            s.update(new)
        return lib.update(song_id, change)

    def checked(r: Tags) -> dict:
        try:
            return tags.clean(r.tags)
        except ValueError as e:
            raise HTTPException(422, str(e))

    @app.put("/api/items/{song_id}/tags")
    def set_tags(song_id: str, r: Tags):
        new = checked(r)
        return lib.update(song_id, lambda s: s.update(tags=new))

    @app.post("/api/tag-templates")
    def keep_template(r: TagTemplate):
        """Saving under a name that's there replaces it."""
        title, fields = " ".join(r.title.split()), {k: v for k, v in checked(r).items() if k not in tags.OWN}
        if not title or not fields:
            raise HTTPException(422, "Fill in at least one tag besides the track title and number, and give the template a name.")

        def add(d):
            old = next((x for x in d["tags"] if x["title"].lower() == title.lower()), {})
            d["tags"] = [dict(id=old.get("id") or secrets.token_hex(6), title=title, fields=fields, saved=time.time(),
                              default=bool(old.get("default")))] + [x for x in d["tags"] if x is not old]
        return lib.change_shelf(add)["tags"][0]

    @app.post("/api/tag-templates/{entry}/default")
    def default_template(entry: str, r: Default):
        def change(d):
            if not any(x["id"] == entry for x in d["tags"]):
                raise HTTPException(404, "That template isn't there anymore.")
            for x in d["tags"]:
                x["default"] = r.on and x["id"] == entry
        lib.change_shelf(change)
        return {}

    @app.post("/api/move")
    def move(r: Move):
        for i in r.ids:
            lib.get(i)                                   # all of them or none
        if r.to:
            shelf, x = lib.group(r.to)
            lib.move(r.ids, x["title"], GROUPS[shelf])
        else:
            lib.move(r.ids, "", "album" if r.album else "workspace")
        return {}

    @app.post("/api/items/{song_id}/did/{what}")
    def did(song_id: str, what: str):
        if what not in ("played", "shared"):
            raise HTTPException(404, "Unknown.")
        lib.did(song_id, what)
        return {}

    @app.patch("/api/playlists/{entry}")
    def rename_playlist(entry: str, r: PlaylistName):
        title = " ".join(r.title.split())
        if not title:
            raise HTTPException(422, "Give the playlist a name.")
        if any(x["title"].lower() == title.lower() and x["id"] != entry for x in lib.shelf()[lib.group(entry)[0]]):
            raise HTTPException(409, "There's already one with that name.")
        return lib.rename_group(entry, title)

    @app.delete("/api/playlists/{entry}")
    def delete_playlist(entry: str, to: str = ""):
        if to == entry:
            raise HTTPException(409, "Choose another playlist for the songs.")
        return dict(moved=lib.delete_group(entry, to))

    @app.post("/api/items/{song_id}/stop")
    def stop(song_id: str):
        flag = worker.cancel.get(song_id)
        if flag:
            flag.set()
        return lib.get(song_id)

    @app.delete("/api/items/{song_id}")
    def delete(song_id: str):
        not_busy(lib.get(song_id))
        lib.delete(song_id)
        return {}

    @app.post("/api/items/{song_id}/takes/{n}/finish")
    def finish(song_id: str, n: int, r: FinishRequest):
        def queue_it(s):
            t = lib.take(s, n)
            if s["kind"] not in ("song", "audio"):
                raise HTTPException(409, "Only songs and your own audio can be finished.")
            if (t.get("finish") or {}).get("status") in ACTIVE:
                raise HTTPException(409, "This take is already being finished.")
            t["finish"] = dict(status="queued")
        s = lib.update(song_id, queue_it)
        worker.add_finish(song_id, n, r)
        return s

    @app.post("/api/items/{song_id}/takes/{n}/edit")
    def edit_sound(song_id: str, n: int, c: edits.Change):
        with editing:                                    # one at a time, so two edits can't take the same number
            s = lib.get(song_id)
            t, d = lib.take(s, n), lib.dir(song_id)
            if s["status"] in ACTIVE:
                raise HTTPException(409, "This is still being made. Edit it when it's done.")
            if not t["file"].endswith(".wav"):
                raise HTTPException(409, "Only sound can be edited like this.")
            new = max(x["n"] for x in s["takes"]) + 1
            tmp = d / "edit.wav"
            try:
                edits.edit(d / t["file"], tmp, c, ffmpeg)
            except (ValueError, RuntimeError) as e:
                raise HTTPException(422, str(e))
            os.replace(tmp, d / f"take_{new}.wav")
            return dict(n=new, item=lib.add_take(song_id, new, None, how=c.about(), source=n))

    @app.post("/api/items/{song_id}/takes/{n}/stems")
    def split(song_id: str, n: int, r: Split):
        unknown = [k for k in r.want if k not in stems.PARTS and k not in stems.REDRAWN]
        if unknown or (r.rest and (len(r.want) != 1 or r.want[0] not in stems.PARTS)):
            raise HTTPException(422, "Choose an instrument from the list.")
        if any(k in stems.REDRAWN for k in r.want):
            need("ace")
            if engine.missing("ace", "acestep-v15-base"):
                raise HTTPException(409, "These instruments need a part of the Fast engine that isn't downloaded yet.")

        def queue_it(s):
            t = lib.take(s, n)
            if s["kind"] not in SOUNDING:
                raise HTTPException(409, "Only music can be taken apart.")
            if (t.get("stems") or {}).get("status") in ACTIVE:
                raise HTTPException(409, "This is already being taken apart.")
            t.setdefault("stems", dict(parts=[])).update(status="queued", message="")
        s = lib.update(song_id, queue_it)
        worker.add_split(song_id, n, dict(want=list(dict.fromkeys(r.want)), rest=r.rest))
        return s

    @app.post("/api/items/{song_id}/takes/{n}/stems/stop")
    def stop_split(song_id: str, n: int):
        flag = worker.cancel.get(f"{song_id}/{n}")
        if flag:
            flag.set()
        return {}

    @app.post("/api/items/{song_id}/takes/{n}/sing")
    def sing(song_id: str, n: int, r: Resing):
        """A new version of a finished song, sung in another voice."""
        lib.take(lib.get(song_id), n)
        can_sing(r)

        def queue_it(s):
            t = lib.take(s, n)
            if s["kind"] not in ("song", "audio"):
                raise HTTPException(409, "Only songs and your own audio can get another voice.")
            if s["status"] in ACTIVE or (t.get("voice") or {}).get("status") in ACTIVE:
                raise HTTPException(409, "This is still being worked on. Let it finish first.")
            t["voice"] = dict(status="queued")
        s = lib.update(song_id, queue_it)
        worker.add_sing(song_id, n, r.model_dump())
        return s

    @app.post("/api/items/{song_id}/takes/{n}/sing/stop")
    def stop_singing(song_id: str, n: int):
        flag = worker.cancel.get(f"{song_id}/{n}/voice")
        if flag:
            flag.set()
        return {}

    def part(song_id, n, entry):
        t = lib.take(lib.get(song_id), n)
        for p in (t.get("stems") or {}).get("parts", []):
            if p["id"] == entry:
                return t, p
        raise KeyError(entry)

    @app.patch("/api/items/{song_id}/takes/{n}/stems/{entry}")
    def like_part(song_id: str, n: int, entry: str, r: Opinion):
        part(song_id, n, entry)
        return lib.update(song_id, lambda s: [p.update(like=r.like) for p in lib.take(s, n)["stems"]["parts"] if p["id"] == entry])

    def part_midi(song_id, n, entry):
        t, p = part(song_id, n, entry)
        d = lib.dir(song_id)
        out = (d / p["file"]).with_suffix(".mid")
        with editing:
            if not out.is_file() and not stems.midi(d / p["file"], d / t["file"], p["key"], out):
                return None
        return out

    def temporary(suffix):
        fd, tmp = tempfile.mkstemp(suffix=suffix)
        os.close(fd)
        return tmp

    def plain_wav(src: Path, filename: str, with_tags: dict | None = None):
        """A WAV with the tags you chose and nothing else in it."""
        tmp = temporary(".wav")
        if tags.wav(src, Path(tmp), with_tags or {}):
            return FileResponse(tmp, filename=filename, background=BackgroundTask(os.unlink, tmp))
        os.unlink(tmp)
        return FileResponse(src, filename=filename)

    @app.get("/api/items/{song_id}/takes/{n}/stems/{entry}/{kind}")
    def part_file(song_id: str, n: int, entry: str, kind: str):
        """One part as heard (play), wav, mp3, mid, or the song without it (without)."""
        t, p = part(song_id, n, entry)
        song, src = lib.get(song_id), lib.dir(song_id) / p["file"]
        if kind == "play":
            return FileResponse(src, media_type="audio/wav")
        name = f"{safe_name(song['title'])} - {p['name']}"
        if kind == "wav":
            lib.did(song_id, "downloaded")
            return plain_wav(src, f"{name}.wav")
        if kind == "mid":
            f = part_midi(song_id, n, entry)
            if not f:
                raise HTTPException(409, f"No notes were found in {p['name']}.")
            lib.did(song_id, "downloaded")
            return FileResponse(f, filename=f"{name}.mid")
        if kind == "mp3":
            tmp = temporary(".mp3")
            try:
                tags.mp3(src, Path(tmp), {}, ffmpeg)
            except RuntimeError as e:
                os.unlink(tmp)
                raise HTTPException(409, str(e))
            lib.did(song_id, "downloaded")
            return FileResponse(tmp, filename=f"{name}.mp3", background=BackgroundTask(os.unlink, tmp))
        if kind == "without" and not p["redrawn"]:
            mix, sr = sf.read(str(lib.dir(song_id) / t["file"]), dtype="float32", always_2d=True)
            tmp = temporary(".wav")
            sf.write(tmp, stems.fit(lib.dir(song_id) / t["file"], sr, len(mix)) - stems.fit(src, sr, len(mix)), sr, subtype="PCM_24")
            lib.did(song_id, "downloaded")
            return FileResponse(tmp, filename=f"{safe_name(song['title'])} without {p['name']}.wav", background=BackgroundTask(os.unlink, tmp))
        raise HTTPException(404, "That file isn't there.")

    @app.get("/api/items/{song_id}/takes/{n}/parts/{kind}")
    def all_parts(song_id: str, n: int, kind: str, ids: str):
        """Several parts in one download: a zip of wav or mp3, or one MIDI file with a track for each."""
        song, d = lib.get(song_id), lib.dir(song_id)
        chosen = [part(song_id, n, i)[1] for i in dict.fromkeys(ids.split(","))]
        title = safe_name(song["title"])
        if kind == "mid":
            files = [f for f in (part_midi(song_id, n, p["id"]) for p in chosen if not p["key"].startswith("not-")) if f]
            if not files:
                raise HTTPException(409, "No notes were found.")
            tmp = temporary(".mid")
            stems.join_midi(files, tmp)
            lib.did(song_id, "downloaded")
            return FileResponse(tmp, filename=f"{title} - all parts.mid", background=BackgroundTask(os.unlink, tmp))
        if kind not in ("wav", "mp3"):
            raise HTTPException(404, "That file isn't there.")
        tmp = temporary(".zip")
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z, tempfile.TemporaryDirectory() as work:
                for p in chosen:
                    f = d / p["file"]
                    if kind == "mp3":
                        f = Path(work) / "part.mp3"
                        tags.mp3(d / p["file"], f, {}, ffmpeg)
                    z.write(f, f"{title} - {p['name']}{' ' + str(p['v']) if p['v'] > 1 else ''}.{kind}")
        except RuntimeError as e:
            os.unlink(tmp)
            raise HTTPException(409, str(e))
        lib.did(song_id, "downloaded")
        return FileResponse(tmp, filename=f"{title} - stems ({kind}).zip", background=BackgroundTask(os.unlink, tmp))

    @app.get("/api/items/{song_id}/takes/{n}/file")
    def file(song_id: str, n: int):
        p = lib.dir(song_id) / lib.take(lib.get(song_id), n)["file"]
        return FileResponse(p, media_type=MEDIA[p.suffix])

    @app.get("/api/items/{song_id}/takes/{n}/download/{kind}")
    def download(song_id: str, n: int, kind: str, sharing: bool = False):
        song = lib.get(song_id)
        t, d = lib.take(song, n), lib.dir(song_id)
        name = f"{safe_name(song['title'])} (take {n})"
        if not sharing:
            lib.did(song_id, "downloaded")
        mine = song.get("tags") or {}
        if kind == "wav" and t["file"].endswith(".wav"):
            return plain_wav(d / t["file"], f"{name}.wav", mine)
        if kind == Path(t["file"]).suffix[1:]:
            return FileResponse(d / t["file"], filename=f"{name}.{kind}")
        if kind == "mp3" and t["file"].endswith(".wav"):
            fd, tmp = tempfile.mkstemp(suffix=".mp3")
            os.close(fd)
            try:
                tags.mp3(d / t["file"], Path(tmp), mine, ffmpeg)
            except RuntimeError as e:
                os.unlink(tmp)
                raise HTTPException(409, str(e))
            return FileResponse(tmp, filename=f"{name}.mp3", background=BackgroundTask(os.unlink, tmp))
        sheet = (d / t["file"]).with_suffix(".abc")
        if kind == "abc" and sheet.is_file():
            return FileResponse(sheet, filename=f"{name}.abc", media_type="text/vnd.abc")
        if kind == "mid" and sheet.is_file():
            fd, tmp = tempfile.mkstemp(suffix=".mid")
            os.close(fd)
            try:
                score.to_midi(sheet.read_text(encoding="utf-8"), tmp)
            except ValueError as e:
                os.unlink(tmp)
                raise HTTPException(409, f"This score couldn't be turned into MIDI: {e}")
            return FileResponse(tmp, filename=f"{name} score.mid", background=BackgroundTask(os.unlink, tmp))
        f = t.get("finish") or {}
        if kind in ("zip", "everything", "master") and f.get(kind):
            p = d / f[kind]
            if p.suffix == ".wav":
                return plain_wav(p, f"{name} master.wav", mine)
            label = {"zip": "tracks and MIDI", "everything": "everything", "master": "master"}[kind]
            return FileResponse(p, filename=f"{name} {label}{p.suffix}")
        raise HTTPException(404, "That file isn't there.")

    @app.post("/api/engine/{key}/install")
    def install(key: str, agree: bool = False):
        if key not in engine.ENGINES:
            raise HTTPException(404, "Unknown engine.")
        if engine.ENGINES[key].terms and not agree:
            raise HTTPException(409, "Read and accept this model's terms first.")
        if engine.outdated(key) and not engine.ENGINES[key].only_extras():       # an update replaces files that are in use
            if installer.running:
                raise HTTPException(409, "Another engine is being installed. Update this one when it's done.")
            if worker.now or not worker.jobs.empty():
                raise HTTPException(409, "Something is being made. Update when it's done.")
        installer.start(key)
        return installer.state()

    @app.post("/api/engine/restart")
    def restart_install():
        installer.restart()
        return installer.state()

    @app.delete("/api/engine/{key}/install")
    def install_later(key: str):
        if not installer.drop(key):
            raise HTTPException(404, "That engine isn't waiting.")
        return installer.state()

    @app.get("/login")
    def login_page():
        return FileResponse(WEB / "login.html") if domain else RedirectResponse("/", 303)

    @app.post("/api/login")
    def sign_in(r: Password, request: Request):
        if not domain:
            raise HTTPException(404, "There's no login on your own computer.")
        # the web server in front adds the visitor's address last; anything before that can be made up
        address = request.headers.get("x-forwarded-for", "").split(",")[-1].strip() or (request.client.host if request.client else "")
        if wait := door.wait(address):
            raise HTTPException(429, f"Too many wrong passwords. Try again in {wait // 60 + 1} minutes.")
        token = door.sign_in(r.password, address)
        if not token:
            raise HTTPException(401, "That password isn't right.")
        ok = JSONResponse({})
        ok.set_cookie(login.COOKIE, token, max_age=login.DAYS * 86400, path="/", secure=True, httponly=True, samesite="lax")
        return ok

    @app.post("/api/logout")
    def sign_out(request: Request):
        if domain:
            door.sign_out(request.cookies.get(login.COOKIE))
        gone = JSONResponse({})
        gone.delete_cookie(login.COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        return gone

    @app.post("/api/quit")
    def quit_():
        if domain:
            raise HTTPException(403, "The studio can't be closed from a browser. Sign out instead.")
        for flag in list(worker.cancel.values()):
            flag.set()
        threading.Thread(target=installer.close, daemon=True).start()       # a download goes on the next time
        if on_quit:
            threading.Timer(0.8, on_quit).start()
        return {}

    @app.get("/api/licenses")
    def licenses():
        return {"text": (engine.ROOT / "THIRD-PARTY-LICENSES.md").read_text(encoding="utf-8")}

    app.mount("/assets", StaticFiles(directory=ASSETS))
    app.mount("/", StaticFiles(directory=WEB, html=True))
    return app
