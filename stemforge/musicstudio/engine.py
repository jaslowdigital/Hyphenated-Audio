"""The engines: open models for songs, speech, sounds, images and video, every one in its own environment under
engines/studio-*. Code and weights are Apache-2.0 or MIT, except YuE2's weights (see `terms`).

An engine runs as a separate process, so its library versions can't disturb the rest of the system, stopping work is
just ending the process, and its memory is free again afterwards. Once installed they never use the internet.
The scripts in runners/ print one JSON object per line; everything else they print is kept as a log.
"""

from __future__ import annotations

import json
import os
import importlib.util
import queue
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from .progress import Progress, fetched, plan

ROOT = Path(__file__).resolve().parents[2]
ENGINES_ROOT = Path(os.environ.get("HYPHENATED_ENGINES", ROOT / "engines"))
RUNNERS = Path(__file__).with_name("runners")
WIN = os.name == "nt"
READY = "ready.json"            # written by the installer when every part is in place

HEARTLIB = "https://github.com/HeartMuLa/heartlib/archive/4406d1edaddbc0e0adcc94c1206e49c355be6f75.zip"
PARLER = "https://github.com/huggingface/parler-tts/archive/d108732cd57788ec86bc857d99a6cabd66663d68.zip"
AUDIOTOOLS = "https://github.com/descriptinc/audiotools/archive/348ebf2034ce24e2a91a553e3171cb00c0c71678.zip"
ACE = "https://github.com/ACE-Music/ACE-Step-1.5/archive/2e59c9d00d62c86ddb3d3b779203a20663f001f7.zip"
YUE = "https://github.com/multimodal-art-projection/YuE/archive/1116bea76032bee5668e5f097294d082fa0b84f0.zip"
CHATTERBOX = "https://github.com/resemble-ai/chatterbox/archive/cc812d31d4a9b05452a1b906b086f5417a4cbd4a.zip"
PERTH = "https://github.com/resemble-ai/Perth/archive/ff1c8ac55a976971245cdd53c18d6131ca00d993.zip"
MOSS = "https://github.com/OpenMOSS/MOSS-TTS/archive/6d24d68d3cb785c9ce8b627e18e1ae83c162c7f0.zip"


@dataclass
class Engine:
    key: str
    label: str                  # what it makes
    gb: int                     # disk space, environment and models together (rounded up)
    vram: int                   # graphics memory it's comfortable with
    python: str
    torch: list[str]
    packages: list[str]
    models: dict[str, tuple]    # folder under models/ -> (Hugging Face repository, exact version, files or None)
    check: str                  # module that must import when the install is done
    no_deps: list[str] = field(default_factory=list)
    terms: str = ""             # shown, and must be accepted, before installing
    extras: tuple = ()          # models it works without. They're fetched last, while you can already use it

    @property
    def dir(self) -> Path:
        return ENGINES_ROOT / f"studio-{self.key}"

    @property
    def model_dir(self) -> Path:
        return self.dir / "models"

    def wants(self) -> dict:
        """What this version of the program needs. Kept in READY, to see later which parts of an engine changed."""
        return dict(packages=[self.python, *self.torch, *self.packages, *self.no_deps],
                    models={k: [v[0], v[1], v[2]] for k, v in self.models.items()})

    def has(self) -> dict:
        """What's installed, or {}."""
        try:
            d = json.loads((self.dir / READY).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if "models" in d and "packages" in d:
            return d
        # written before 1.1, with only the models' versions. The packages haven't changed since
        return self.wants() if d == {k: v[1] for k, v in self.models.items()} else dict(packages=self.wants()["packages"], models={})


    def only_extras(self) -> bool:
        """Whether nothing but extras is missing or old, so that it can be used while they're fetched."""
        had, wants = self.has(), self.wants()
        return bool(had) and had["packages"] == wants["packages"] and all(
            had["models"].get(k) == v for k, v in wants["models"].items() if k not in self.extras)


_TORCH27 = ["torch==2.7.1", "torchaudio==2.7.1", "torchvision==0.22.1"]
_TORCH29 = ["torch==2.9.0", "torchaudio==2.9.0", "torchvision==0.24.0"]
_DIFFUSERS = ["diffusers==0.37.1", "transformers==4.57.1", "accelerate==1.12.0", "safetensors", "sentencepiece",
              "protobuf", "ftfy", "pillow", "huggingface-hub"]

YUE_TERMS = ("This model is YuE2. Its makers let individual musicians and creators use it free, and sell the songs they make "
             "with it. A company needs a commercial license from them first. It can't be used for anything illegal, "
             "harmful or deceptive. Full terms: github.com/multimodal-art-projection/YuE, file MODEL_LICENSE.")

ENGINES = {e.key: e for e in [
    # nano-vllm, gradio and the training tools it lists aren't needed here
    Engine("ace", "Fast songs and remakes", 28, 8, "3.11", _TORCH27,
           ["numpy", "scipy", "soundfile", "transformers==4.57.1", "diffusers==0.37.1", "accelerate==1.12.0", "loguru",
            "einops==0.8.1", "pyyaml", "toml", "tqdm", "diskcache", "peft==0.18.0", "vector-quantize-pytorch==1.27.15",
            "pytorch-wavelets==1.3.0", "pywavelets", "setuptools<72", "huggingface-hub"],
           {".": ("ACE-Step/Ace-Step1.5", "19671f406d603126926c1b7e2adc169acbcade22", None),
            "acestep-v15-sft": ("ACE-Step/acestep-v15-sft", "c410d249e71ea9385a7b586865e65b1473e1098d", None),
            "acestep-v15-base": ("ACE-Step/acestep-v15-base", "e432212fec32b8965a14ffa57ae653438d6abd14", None)},
           "acestep.inference", [f"ace-step @ {ACE}"], extras=("acestep-v15-sft", "acestep-v15-base")),
    Engine("yue", "Composer songs", 17, 16, "3.12", ["torch==2.10.0"],
           ["transformers==4.57.6", "huggingface-hub==0.36.2", "safetensors==0.7.0", "tiktoken==0.12.0", "numpy==2.2.6",
            "soundfile==0.13.1", "accelerate==1.13.0"],
           {"YuE2-3B": ("m-a-p/YuE2-3B", "8f24312f187763b9854adeec87e437e2b03bbff1",
                        ["*.json", "*.safetensors", "*.tiktoken", "*.py", "LICENSE", "THIRD_PARTY_NOTICES.md"]),
            "YuE2-Vae": ("m-a-p/YuE2-Vae", "9a63959a7e34304bd31ef7bf9940ba03ee978c51",
                         ["*.json", "*.safetensors", "*.py", "LICENSE", "THIRD_PARTY_NOTICES.md", "licenses/*"])},
           "yue2", [f"yue2-infer @ {YUE}"], YUE_TERMS),
    Engine("song", "Classic songs", 31, 12, "3.11", _TORCH27,
           ["numpy==2.0.2", "tqdm", "transformers==4.57.0", "tokenizers==0.22.1", "accelerate==1.12.0",
            "einops==0.8.1", "torchtune==0.4.0", "torchao==0.9.0", "vector-quantize-pytorch==1.27.15",
            "huggingface-hub"],
           {".": ("HeartMuLa/HeartMuLaGen", "1f9ce19c1b55ccbee30eb6f964ed799c299837ba", None),
            "HeartMuLa-oss-3B": ("HeartMuLa/HeartMuLa-oss-3B-happy-new-year",
                                 "0fb70412833981ee706a7254c18c538f9b2dc150", None),
            "HeartCodec-oss": ("HeartMuLa/HeartCodec-oss-20260123", "58ec14fd02a123316e4fdaa9fe49fa7a902d1a6f", None)},
           "heartlib", [f"heartlib @ {HEARTLIB}"]),
    Engine("speech", "Speech", 11, 4, "3.11", _TORCH27,
           ["transformers==4.46.1", "sentencepiece", "protobuf", "descript-audio-codec",
            f"descript-audiotools @ {AUDIOTOOLS}", "huggingface-hub"],
           {"parler": ("parler-tts/parler-tts-mini-v1.1", "fbb2dd281092c5b414ef29cf9d8895f386f1feef", None),
            "describer": ("google/flan-t5-large", "0613663d0d48ea86ba8cb3d7a44f0f65dc596a2a",
                          ["config.json", "spiece.model", "tokenizer*", "special_tokens_map.json"])},
           "parler_tts", [f"parler_tts @ {PARLER}"]),
    # its own list also has gradio, and pins an older torch that newer graphics cards can't use
    Engine("voice", "Voices", 12, 8, "3.11", _TORCH27,
           ["numpy<2", "librosa==0.11.0", "s3tokenizer==0.3.0", "transformers==5.2.0", "diffusers==0.29.0", "conformer==0.3.2",
            "safetensors==0.5.3", "pykakasi==2.3.0", "pyloudnorm", "omegaconf", "accelerate", "setuptools<72",
            f"resemble-perth @ {PERTH}", "huggingface-hub"],
           {"chatterbox": ("ResembleAI/chatterbox", "5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18",
                           ["ve.pt", "t3_mtl23ls_v2.safetensors", "s3gen.pt", "grapheme_mtl_merged_expanded_v1.json", "conds.pt",
                            "Cangjie5_TC.json"]),
            "whisper": ("openai/whisper-large-v3-turbo", "41f01f3fe87f28c78e2fbf8b568835947dd65ed9",
                        ["*.json", "*.safetensors", "merges.txt"])},
           "chatterbox", [f"chatterbox-tts @ {CHATTERBOX}"]),
    Engine("sing", "Custom singing voices", 10, 8, "3.11", _TORCH27,
           ["numpy<2", "scipy", "soundfile", "librosa==0.11.0", "transformers==4.57.1", "safetensors", "huggingface-hub"],
           {"singer": ("Soul-AILab/SoulX-Singer", "6a2191717ed90cc1e33e10a34f40b4f4952261a0", ["model-svc.pt"]),
            "pitch": ("Soul-AILab/SoulX-Singer-Preprocess", "83dc50289d22a81b1e9998f5b9e111aef7c1fdcd", ["rmvpe/*"]),
            "whisper": ("openai/whisper-base", "e37978b90ca9030d5170a5c07aadb050351a65bb",
                        ["config.json", "preprocessor_config.json", "model.safetensors"])},
           "librosa"),
    Engine("sound", "Sounds", 18, 12, "3.12", _TORCH29,
           ["numpy==1.26.4", "einops==0.8.2", "pillow", "tqdm", "safetensors==0.7.0", "transformers==4.57.1",
            "diffusers==0.37.1", "ftfy", "regex", "imageio", "typing-extensions", "descript-audiotools==0.7.2",
            "huggingface-hub"],
           {".": ("OpenMOSS-Team/MOSS-SoundEffect-v2.0", "517659da401f2702565ddafda9379efc7ccfc6ab", None)},
           "moss_soundeffect_v2", [f"moss-soundeffect-v2 @ {MOSS}#subdirectory=moss_soundeffect_v2"]),
    Engine("image", "Images", 41, 16, "3.11", _TORCH29, _DIFFUSERS,
           {".": ("Tongyi-MAI/Z-Image-Turbo", "f332072aa78be7aecdf3ee76d5c247082da564a6", None)}, "diffusers"),
    Engine("video", "Video", 43, 24, "3.11", _TORCH29, [*_DIFFUSERS, "imageio", "imageio-ffmpeg"],
           {".": ("Wan-AI/Wan2.2-TI2V-5B-Diffusers", "b8fff7315c768468a5333511427288870b2e9635", None)}, "diffusers"),
]}


class Stopped(Exception):
    pass


class EngineError(Exception):
    pass


def python(key: str) -> Path:
    return ENGINES[key].dir / ".venv" / ("Scripts/python.exe" if WIN else "bin/python")


def installed(key: str) -> bool:
    return python(key).is_file() and (ENGINES[key].dir / READY).is_file()


def can_sing() -> bool:
    """Whether this version has the part that sings in a custom voice. Without it, the page doesn't offer it."""
    return (RUNNERS / "sing.py").is_file()


def missing(key: str, model: str) -> bool:
    """Whether this extra is still to be downloaded."""
    had = ENGINES[key].has()
    return bool(had) and model in ENGINES[key].extras and model not in had["models"]


def outdated(key: str) -> bool:
    return installed(key) and ENGINES[key].has() != ENGINES[key].wants()


def _helper(cmd: list, **kw) -> subprocess.Popen:
    """A program of ours that ends when the studio does: see tied.py."""
    return _spawn(cmd, stdin=subprocess.PIPE, env={"HYPHENATED_TIED": "1"}, **kw)


def _spawn(cmd: list, **kw) -> subprocess.Popen:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", **kw.pop("env", {})}
    return subprocess.Popen([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", env=env,
                            creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0, **kw)


def stop(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def stop_all(proc: subprocess.Popen) -> None:
    """A program and everything it started."""
    if proc.stdin:
        try:
            proc.stdin.close()                       # one that had only just started isn't on the list yet: see tied.py
        except OSError:
            pass
    if proc.poll() is None:
        if WIN:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            try:
                os.killpg(proc.pid, signal.SIGTERM)          # it was started as its own group
            except (ProcessLookupError, PermissionError):
                pass
    stop(proc)


KEEP = 10 * 60                  # seconds a finished engine stays loaded, waiting for the next request


class _Running:
    """An engine's process, with the lines it prints."""

    def __init__(self, key: str, req: Path):
        self.key, self.lines = key, queue.Queue()
        self.proc = _spawn([python(key), RUNNERS / f"{key}.py", req], stdin=subprocess.PIPE)   # it exits when this pipe closes
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self):
        for line in self.proc.stdout:
            self.lines.put(line)
        self.lines.put(None)

    def ask(self, req: Path) -> bool:
        try:
            self.proc.stdin.write(f"{req}\n")
            self.proc.stdin.flush()
            return self.proc.poll() is None
        except OSError:
            return False

    def end(self):
        stop(self.proc)
        try:
            self.proc.stdin.close()
        except OSError:
            pass


_kept: list[_Running] = []       # at most one: two would compete for the graphics card
_lock = threading.Lock()
_timer: threading.Timer | None = None


def _take(key: str) -> _Running | None:
    """The engine that's still loaded, if it's this one. Any other is closed to make room."""
    global _timer
    with _lock:
        if _timer:
            _timer.cancel()
            _timer = None
        r = _kept.pop() if _kept else None
    if r and (r.key != key or r.proc.poll() is not None):
        r.end()
        r = None
    return r


def release() -> None:
    """Frees the graphics card now."""
    _take("")


def _keep(r: _Running) -> None:
    global _timer
    with _lock:
        _kept.append(r)
        _timer = threading.Timer(KEEP, release)
        _timer.daemon = True
        _timer.start()


def generate(key: str, request: dict, out_dir: Path, on_event, cancelled: threading.Event) -> None:
    """Make every take in `request`. on_event gets {"stage", "take", "progress"}, {"done": n, "seed": s} and, for
    writing help, {"text": {...}}."""
    req = out_dir / "request.json"
    req.write_text(json.dumps({**request, "out_dir": str(out_dir), "models": str(ENGINES[key].model_dir)}, ensure_ascii=False),
                   encoding="utf-8")
    running = _take(key)
    if not (running and running.ask(req)):
        if running:
            running.end()
        running = _Running(key, req)
    log: deque[str] = deque(maxlen=400)
    error, code, idle = None, 0, False
    try:
        while True:
            if cancelled.is_set():
                raise Stopped
            try:
                line = running.lines.get(timeout=0.3)
            except queue.Empty:
                continue
            if line is None:
                break
            event = None
            if line.startswith("{"):
                try:
                    event = json.loads(line)
                except ValueError:
                    pass
            if not isinstance(event, dict):
                log.append(line.rstrip())
            elif "error" in event:
                error = event["error"]
            elif event.get("idle"):
                idle = True
                break
            else:
                on_event(event)
        if not idle:
            code = running.proc.wait()
    finally:
        if idle:
            _keep(running)
        else:
            running.end()
        req.unlink(missing_ok=True)
        (out_dir / "engine.log").write_text("\n".join(log), encoding="utf-8")
    if error or code:
        raise EngineError(error or f"The engine stopped unexpectedly (code {code}). Details are in engine.log "
                                   "in this item's folder.")


def follow(cmd: list, on_event, cancelled: threading.Event) -> dict:
    """Run a helper that prints JSON lines like an engine does, until it ends. Returns its last line without a stage."""
    proc, lines, log, last = _helper(cmd, cwd=ROOT), queue.Queue(), deque(maxlen=60), {}

    def pump():
        for line in proc.stdout:
            lines.put(line)
        lines.put(None)
    threading.Thread(target=pump, daemon=True).start()
    try:
        while True:
            if cancelled.is_set():
                raise Stopped
            try:
                line = lines.get(timeout=0.3)
            except queue.Empty:
                continue
            if line is None:
                break
            try:
                e = json.loads(line) if line.startswith("{") else None
            except ValueError:
                e = None
            if not isinstance(e, dict):
                log.append(line.rstrip())
            elif "stage" in e:
                on_event(e)
            else:
                last = e
        code = proc.wait()
    finally:
        stop(proc)
    if code or "error" in last:
        print("\n".join(log))
        raise EngineError(last.get("error") or f"This stopped unexpectedly (code {code}). {log[-1] if log else ''}")
    return last


class Installer:
    """Installs the engines you picked, one after another, and knows how far it is."""

    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self.key = ""
        self.waiting: list[str] = []
        self.failed: dict[str, list[str]] = {}         # engine -> the last messages
        self.times: dict[str, list[float]] = {}        # engine -> start, end
        self.log: deque[str] = deque(maxlen=200)
        self.progress: Progress | None = None
        self.rate = 0.0
        self.again = self.closed = False
        self.lock = threading.RLock()

    @property
    def running(self) -> bool:
        return bool(self.key)

    def start(self, key: str) -> bool:
        """Now, or after the ones that were picked before it."""
        with self.lock:
            if key == self.key or key in self.waiting or (installed(key) and not outdated(key)):
                return False
            self.failed.pop(key, None)
            self.waiting.append(key)
            if not self.key:
                self._next()
            return True

    def drop(self, key: str) -> bool:
        """Takes one out of the line. The one that's installing carries on."""
        with self.lock:
            if key in self.waiting:
                self.waiting.remove(key)
                return True
            return False

    @staticmethod
    def _splitting(key: str) -> bool:
        # songs also get stem splitting, which "Finish" uses
        return key in ("ace", "yue", "song", "sing") and (not installed(key) or importlib.util.find_spec("audio_separator") is None)

    def restart(self) -> None:
        """Stops the download and goes on with it over a new connection."""
        with self.lock:
            if self.key and self.proc:
                self.again = True
                stop_all(self.proc)

    def close(self) -> None:
        with self.lock:
            self.closed = True
            self.waiting.clear()
            if self.key and self.proc:
                stop_all(self.proc)

    def _next(self) -> None:
        self.key = ""
        while self.waiting:
            key = self.waiting.pop(0)
            try:
                updating = installed(key)
                if updating and not ENGINES[key].only_extras():
                    release()                          # its files can't be replaced while they're in use
                self.log.clear()
                # what a first song needs comes first
                first = [f"studio-{key}-core", "torch", "separation", "splitmodel"] if self._splitting(key) else []
                agreed = ["--accept-terms"] if ENGINES[key].terms else []       # the server checked that you did
                self.progress = Progress(ENGINES[key], plan(ENGINES[key], self._splitting(key), self._there(key)), self.rate)
                self.proc = _helper([sys.executable, ROOT / "scripts" / "install_extras.py", *agreed, "--only", *first,
                                     f"studio-{key}"], cwd=ROOT, **({} if WIN else dict(start_new_session=True)))
            except OSError as e:
                self.failed[key] = [str(e)]
                continue
            self.key, self.times[key] = key, [self.times[key][0] if self.again and key in self.times else time.time(), 0]
            self.again = False
            threading.Thread(target=self._read, args=(self.proc, key, self.progress), daemon=True).start()
            threading.Thread(target=self._watch, args=(self.proc, self.progress), daemon=True).start()
            return

    def _watch(self, proc, progress) -> None:
        while proc.poll() is None:
            with self.lock:
                progress.look()
                self.rate = progress.rate
                stuck = progress.stuck()
            if stuck:                                  # the next connection is often a fast one again
                self.log.append("The download was very slow, so it's starting a new connection.")
                self.restart()
                return
            time.sleep(2)

    def _read(self, proc, key, progress) -> None:
        def hear():
            for line in proc.stdout:
                line = line.strip()
                if line and proc is self.proc:
                    self.log.append(line[:300])
                    with self.lock:
                        progress.line(line)
        ear = threading.Thread(target=hear, daemon=True)
        ear.start()
        proc.wait()
        ear.join(3)                                    # something it left behind could keep this open for hours
        with self.lock:
            self.times[key][1] = time.time()
            if self.closed:
                self.key = ""
                return
            if self.again:
                self.waiting.insert(0, key)
            elif not installed(key) or outdated(key):
                self.failed[key] = list(self.log)[-12:]
                self.times.pop(key)
            self._next()

    def _there(self, key: str) -> list:
        """The engines that are there before this one: their downloads are used again."""
        before = [self.key, *self.waiting]
        before = before[:before.index(key)] if key in before else before
        return [ENGINES[k] for k in ENGINES if k != key and (k in before or installed(k))]

    def _engine(self, k: str, e: Engine) -> dict:
        have, old = installed(k), outdated(k)
        d = dict(label=e.label, gb=e.gb, vram=e.vram, terms=e.terms, installed=have, outdated=old, extras=have and old and e.only_extras(),
                 status="installing" if k == self.key else "waiting" if k in self.waiting else "failed" if k in self.failed
                 else "update" if old else "installed" if have else "none", left=0, total=0, done=0.0)
        if k in self.times:
            d["start"], d["end"] = self.times[k]
        if k == self.key and self.progress:
            p = self.progress
            d.update(left=p.left, total=p.total, first=0 if have else p.first_left, done=min(0.99, 1 - p.left / p.total) if p.total else 0.0)
        elif not have or old:
            split = self._splitting(k) and not any(x in ("ace", "yue", "song", "sing") for x in [self.key, *self.waiting] if x != k)
            steps = plan(e, split, self._there(k))
            d["total"] = sum(n for _, n in steps)
            d["left"] = d["total"] - fetched(e, steps)
        return d

    def state(self) -> dict:
        with self.lock:
            return dict(installing=self.key, waiting=list(self.waiting), failed=dict(self.failed), log=list(self.log)[-12:],
                        rate=self.rate, engines={k: self._engine(k, e) for k, e in ENGINES.items()})
