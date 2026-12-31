"""The optional Online engine: Noiz makes the song or speech on its own computers, for a fee, with your own key.

This is the only part of the program that sends anything out, and only when Online is chosen. It uses Noiz's public API
(https://developers.noiz.ai). Requests that cost money are never sent twice: only a "too many requests" answer, which
means nothing was started, is tried again."""

from __future__ import annotations

import base64
import binascii
import io
import os
import threading
import time
from pathlib import Path

import httpx
import numpy as np
import soundfile as sf

from .engine import EngineError, Stopped

BASE = "https://noiz.ai/v1"
MAX_SOURCE, MAX_RESULT = 100_000_000, 300_000_000
SAMPLE = 30                     # seconds of a voice to send
LONGEST = 45 * 60               # give up on a song after this
EVERY = 5                       # seconds between questions about progress
ENDED = ("succeeded", "failed")
SAYS = {401: "Noiz didn't accept your key. Remove it and add it again.",
        402: "Your Noiz account needs more credits or a payment method.",
        429: "Noiz is limiting how often you can ask. Wait a minute and try again.",
        503: "Noiz is unavailable right now. Try again later."}


def key_file() -> Path:
    home = Path(os.environ["APPDATA"]) if os.environ.get("APPDATA") else Path.home() / ".config"
    return home / "Hyphenated Music Studio" / "noiz-key.txt"


def load_key() -> str:
    try:
        return key_file().read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def forget_key() -> None:
    key_file().unlink(missing_ok=True)


def save_key(text: str) -> None:
    """Checks the key with Noiz, then keeps it for this user of the computer only."""
    text = text.strip()
    if not text or len(text) > 500 or not text.isascii() or any(c.isspace() for c in text):
        raise ValueError("That doesn't look like a key. Copy it again from your Noiz account.")
    try:                                                 # the service wants it in base64
        ready = base64.b64encode(base64.b64decode(text + "=" * (-len(text) % 4), validate=True)).decode().rstrip("=") == text.rstrip("=")
    except binascii.Error:
        ready = False
    key = text if ready else base64.b64encode(text.encode()).decode()
    with client(key) as c:
        try:
            status = c.get("/voices", params=dict(voice_type="built-in", skip=0, limit=1)).status_code
        except httpx.HTTPError:
            raise ValueError("Noiz couldn't be reached. Check your internet connection.") from None
    if status in (401, 403):
        raise ValueError("Noiz didn't accept this key. Copy it again from your Noiz account.")
    p = key_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.unlink(missing_ok=True)
    with os.fdopen(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(key)


def client(key: str) -> httpx.Client:
    return httpx.Client(base_url=BASE, headers={"Authorization": key}, timeout=httpx.Timeout(300, connect=20))


def _problem(r: httpx.Response) -> EngineError | None:
    """What went wrong, in plain words. The service can answer 200 with a problem inside."""
    code, text = r.status_code, ""
    if "json" in r.headers.get("content-type", ""):
        try:
            body = r.json()
            text = str(body.get("message") or body.get("detail") or "")[:300]
            code = body.get("code") or code
        except (ValueError, AttributeError):
            pass
    if code in (0, 200):
        return None
    e = EngineError(SAYS.get(code) or f"Noiz couldn't do this ({code}). {text}".strip())
    e.code = code
    return e


def _post(c: httpx.Client, path: str, cancelled: threading.Event, form: dict | None = None, files: dict | None = None,
          body: dict | None = None) -> httpx.Response:
    for wait in (15, 30, 60, None):
        if cancelled.is_set():
            raise Stopped
        try:
            r = c.post(path, data=form, files=files, json=body)
        except httpx.HTTPError as e:
            raise EngineError("The connection to Noiz failed. If it had already started, it may still charge for this: "
                              f"check your Noiz account before you try again. ({type(e).__name__})") from None
        bad = _problem(r)
        if not bad:
            return r
        if bad.code != 429 or wait is None:
            raise bad
        if cancelled.wait(wait):
            raise Stopped


def _data(r: httpx.Response) -> dict:
    try:
        return r.json().get("data") or {}
    except (ValueError, AttributeError):
        raise EngineError("Noiz sent an answer this program doesn't understand.") from None


def _audio(data: bytes) -> tuple[np.ndarray, int]:
    try:
        return sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
    except (sf.LibsndfileError, RuntimeError):
        raise EngineError("Noiz sent a file that isn't audio.") from None


def _keep(out: Path, n: int, x: np.ndarray, rate: int) -> None:
    tmp = out / f"take_{n}.part"
    sf.write(str(tmp), x.clip(-1, 1), rate, subtype="PCM_24", format="WAV")
    os.replace(tmp, out / f"take_{n}.wav")


def _source(path: str, limit: int = MAX_SOURCE) -> dict:
    """Your audio as FLAC, which is smaller to send."""
    x, rate = sf.read(path, dtype="float32", always_2d=True)
    b = io.BytesIO()
    sf.write(b, x, rate, format="FLAC", subtype="PCM_16")
    if b.tell() > limit:
        raise EngineError("That audio is too long to send. Use a shorter one.")
    return {"source_audio_file": ("source.flac", b.getvalue(), "audio/flac")}


def _sample(path: str, start: float) -> dict:
    """Up to 30 seconds of a voice, to copy."""
    with sf.SoundFile(path) as f:
        f.seek(min(f.frames, int(start * f.samplerate)))
        x, rate = f.read(SAMPLE * f.samplerate, dtype="float32", always_2d=True).mean(axis=1), f.samplerate
    if len(x) < 5 * rate:
        raise EngineError("The voice sample is too short. Use 10 to 30 seconds of clear talking.")
    b = io.BytesIO()
    sf.write(b, x, rate, format="WAV", subtype="PCM_16")
    return {"file": ("voice.wav", b.getvalue(), "audio/wav")}


def _fetch(address: str, limit: int, sorry: str) -> bytes:
    """A file Noiz made. It's on another host, which must not get the key."""
    if not str(address).startswith("https://"):
        raise EngineError(sorry)
    data = bytearray()
    try:
        with httpx.stream("GET", address, follow_redirects=True, timeout=120) as r:
            r.raise_for_status()
            for block in r.iter_bytes():
                data += block
                if len(data) > limit:
                    raise EngineError("The file Noiz sent is too big.")
    except httpx.HTTPError:
        raise EngineError(sorry) from None
    return bytes(data)


# ---- voices kept in your Noiz account, and the ones Noiz offers

def _ask(method: str, path: str, **kw) -> dict:
    key = load_key()
    if not key:
        raise EngineError("Add your Noiz key first.")
    try:
        with client(key) as c:
            r = c.request(method, path, **kw)
    except httpx.HTTPError:
        raise EngineError("Noiz couldn't be reached. Check your internet connection.") from None
    if bad := _problem(r):
        raise bad
    return _data(r)


def voices(mine: bool, find: str, page: int) -> dict:
    d = _ask("GET", "/voices", params=dict(voice_type="custom" if mine else "built-in", keyword=find, skip=page, limit=20))
    return dict(total=d.get("total_count") or 0, voices=[
        dict(id=str(v["voice_id"]), title=str(v.get("display_name") or "Unnamed"), text=str(v.get("labels") or ""),
             plays=str(v.get("url") or "").startswith("https://")) for v in d.get("voices") or [] if v.get("voice_id")])


def hear(voice: str) -> bytes:
    """The voice's own sample, as WAV."""
    sorry = "This voice has no sample to play."
    x, rate = _audio(_fetch(_ask("GET", f"/voices/{voice}").get("url") or "", 50_000_000, sorry))
    b = io.BytesIO()
    sf.write(b, x, rate, format="WAV", subtype="PCM_16")
    return b.getvalue()


def add_voice(path: str, start: float, name: str, denoise: bool) -> dict:
    d = _ask("POST", "/voices", files=_sample(path, start), data=dict(display_name=name, denoise=str(denoise).lower()))
    if not d.get("voice_id"):
        raise EngineError("Noiz didn't save the voice. Try again.")
    return dict(id=str(d["voice_id"]), title=str(d.get("voice_display_name") or name))


def drop_voice(voice: str) -> None:
    _ask("DELETE", f"/voices/{voice}")


def _wait(ask, on_event, cancelled) -> list[dict]:
    """Asks how the versions are doing until both have ended."""
    end, misses = time.time() + LONGEST, 0
    while time.time() < end:
        if cancelled.wait(EVERY):
            raise Stopped
        try:
            r = ask()
        except httpx.HTTPError:
            r = None
        bad = _problem(r) if r is not None else None
        if r is None or (bad and (bad.code == 429 or bad.code >= 500)):
            misses += 1                                  # it carries on at their end, so a lost connection isn't the end
            if misses > 60:
                raise EngineError("The connection to Noiz was lost. The song may still be in your Noiz account.")
            continue
        if bad:
            raise bad
        misses, found = 0, _data(r)
        found = found.get("results") if "results" in found else [found]
        if found and all(x.get("status") in ENDED for x in found):
            return found
        yet = [int(p) for x in found or [] if (p := str(x.get("progress") or "").rstrip("%")).isdigit()]
        on_event(dict(stage="Being made online", take=1, progress=min(yet, default=0) / 100))
    raise EngineError("This took too long. The song may still be in your Noiz account.")


def _song(c, req, out, on_event, cancelled) -> None:
    on_event(dict(stage="Sending it to Noiz", progress=0))
    if req["kind"] == "cover":
        job = _data(_post(c, "/text-to-music/cover", cancelled, req["form"], _source(req["source"]))).get("task_id")
        ids = [job] if job else []
        path = "/text-to-music/cover/"
    else:
        # every field as a form part, as the service expects
        r = _post(c, "/text-to-music", cancelled, files={k: (None, v) for k, v in req["form"].items()})
        ids = [x["gen_product_id"] for x in _data(r).get("results") or [] if x.get("gen_product_id")]
        path = "/text-to-music/"
    if not ids or not all(str(i).replace("-", "").replace("_", "").isalnum() for i in ids):
        raise EngineError("Noiz didn't start the song. Try again.")
    if len(ids) == 1:
        found = _wait(lambda: c.get(path + ids[0]), on_event, cancelled)
    else:
        found = []
        for i in ids:
            found += _wait(lambda: c.get(path + i), on_event, cancelled)
    good = [x for x in found if x.get("status") == "succeeded" and str(x.get("audio_url", "")).startswith("https://")]
    if not good:
        raise EngineError("Noiz couldn't make this song. It doesn't charge when a version fails.")
    cost = max((x.get("credit_cost") or 0 for x in good), default=0)
    if cost:
        on_event(dict(cost=int(cost)))
    for n, x in enumerate(good, 1):
        on_event(dict(stage="Downloading", take=n, progress=0.95))
        sorry = "The song was made, but downloading it failed. It should be in your Noiz account."
        _keep(out, n, *_audio(_fetch(x["audio_url"], MAX_RESULT, sorry)))
        on_event(dict(done=n, seed=0))


def _speech(c, req, out, on_event, cancelled) -> None:
    files = _sample(req["sample"], req["sample_from"]) if req["sample"] else None
    lines = req["lines"]                                 # [text, start, length], and start is None if it isn't timed
    if req["enhance"]:
        on_event(dict(stage="Adding feeling", progress=0))
        lines = [[_data(_post(c, "/emotion-enhance", cancelled, body={"text": t})).get("emotion_enhance") or t, a, b]
                 for t, a, b in lines]
    for t in req["plan"]:
        parts = []
        for i, (text, start, length) in enumerate(lines):
            on_event(dict(stage="Speaking", take=t["n"], progress=round(i / len(lines), 3)))
            form = {**req["form"], "text": text, **({"duration": f"{length:.2f}"} if length else {})}
            x, rate = _audio(_post(c, "/text-to-speech", cancelled, form, files).content)
            parts.append((start, x.mean(axis=1), rate))
        rate = parts[0][2]
        if any(r != rate for _, _, r in parts):
            raise EngineError("Noiz sent parts that don't fit together. Try again.")
        at = [int((s or 0) * rate) for s, _, _ in parts]
        whole = np.zeros(max(a + len(x) for a, (_, x, _) in zip(at, parts)), dtype=np.float32)
        for a, (_, x, _) in zip(at, parts):
            whole[a:a + len(x)] += x
        _keep(out, t["n"], whole, rate)
        on_event(dict(done=t["n"], seed=0))


def _voices(c, req, out, on_event, cancelled) -> None:
    on_event(dict(stage="Designing voices", progress=0))
    made = _data(_post(c, "/voice-design", cancelled, req["form"])).get("previews") or []
    made = [(str(x["voice_id"]), x["audio"]) for x in made if x.get("voice_id") and x.get("audio")]
    if not made:
        raise EngineError("Noiz didn't come up with a voice. Describe it another way.")
    for n, (voice, audio) in enumerate(made, 1):
        try:
            data = base64.b64decode(audio)
        except (binascii.Error, TypeError):
            raise EngineError("Noiz sent a file that isn't audio.") from None
        _keep(out, n, *_audio(data))
        on_event(dict(done=n, seed=0, voice=voice))


def generate(request: dict, out_dir: Path, on_event, cancelled: threading.Event) -> None:
    """The same shape as engine.generate, for requests with a "kind"."""
    key = load_key()
    if not key:
        raise EngineError("Add your Noiz key first.")
    with client(key) as c:
        if request["kind"] == "listen":
            on_event(dict(stage="Listening online", progress=0))
            d = _data(_post(c, "/text-to-music/cover/recognize-lyrics", cancelled, files=_source(request["source"])))
            if not d.get("has_vocals") or not d.get("lyrics"):
                raise EngineError("Noiz didn't hear any singing in this, and didn't charge for it.")
            on_event(dict(text=dict(lyrics=str(d["lyrics"]), styles="", language="")))
        else:
            {"speech": _speech, "voice": _voices}.get(request["kind"], _song)(c, request, out_dir, on_event, cancelled)
