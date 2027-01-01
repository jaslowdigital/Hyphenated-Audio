"""Downloads a model from Hugging Face, no account needed. A file that was cut off goes on where it stopped, however often
that happens, and every file is checked against the fingerprint its makers published."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HUB = "https://huggingface.co"
AT_ONCE = 4
TRIES = 8                       # in a row without getting anything


def _open(url: str, start: int = 0):
    r = urllib.request.Request(url, headers={"User-Agent": "model-downloader", **({"Range": f"bytes={start}-"} if start else {})})
    return urllib.request.urlopen(r, timeout=30)


def _print_of(path: Path, sha256: str | None) -> str:
    """Large files have a SHA-256, small ones Git's own fingerprint."""
    h = hashlib.sha256() if sha256 else hashlib.sha1(b"blob %d\0" % path.stat().st_size)
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def _again(what, stop: threading.Event):
    """Runs what() until it works. It returns how far it got by raising OSError with .got set when something came in."""
    left = TRIES
    while True:
        try:
            return what()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404) or left <= 1:
                raise RuntimeError(f"Hugging Face answered {e.code} {e.reason}") from None
            left -= 1
        except OSError as e:                                  # no connection, or it broke
            if getattr(e, "errno", None) == 28:
                raise RuntimeError("the disk is full") from None
            left = TRIES if getattr(e, "got", 0) else left - 1
            if not left:
                raise RuntimeError(f"the connection to Hugging Face keeps breaking ({e})") from None
        if stop.is_set():
            raise RuntimeError("stopped")
        print("    The connection broke. Trying again, from where it stopped.", flush=True)
        time.sleep(min(60, 3 * 2 ** (TRIES - left)))


def _file(url: str, target: Path, size: int, want: str, sha256: str | None, stop: threading.Event) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(f"{target.name}.{want[:10]}.part")      # a newer version never continues an older one

    def more():
        have = part.stat().st_size if part.exists() else 0
        if have > size:
            part.unlink()
            have = 0
        if have == size and part.exists():
            return
        got = 0
        try:
            with _open(url, have) as r:
                if have and r.status != 206:                        # it sends the whole file again
                    have = 0
                with open(part, "ab" if have else "wb") as f:
                    while block := r.read(1 << 18):
                        f.write(block)
                        got += len(block)
                        if stop.is_set():
                            return
            if part.stat().st_size < size:
                raise OSError("it ended early")
        except urllib.error.HTTPError:
            raise
        except Exception as e:                                      # http.client has errors of its own
            new = OSError(str(e))
            new.errno, new.got = getattr(e, "errno", None), got
            raise new from None
    for last in (False, True):
        _again(more, stop)
        if stop.is_set():
            raise RuntimeError("stopped")
        if _print_of(part, sha256) == want:
            os.replace(part, target)
            return
        part.unlink()
        if last:
            raise RuntimeError(f"{target.name} arrived damaged twice. Try again later")
        print(f"    {target.name} arrived damaged, so it's downloaded again.", flush=True)


def get_model(repo: str, revision: str, dest: Path, files: list[str] | None = None) -> None:
    stop = threading.Event()

    def listing():
        with _open(f"{HUB}/api/models/{repo}/revision/{revision}?blobs=true") as r:
            return json.load(r)["siblings"]
    todo = [f for f in _again(listing, stop) if files is None or any(fnmatch.fnmatch(f["rfilename"], p) for p in files)]
    dest.mkdir(parents=True, exist_ok=True)
    for p in (dest / ".cache" / "huggingface").rglob("*.incomplete"):   # left by the older way, which can't be continued
        try:
            p.unlink()
        except OSError:
            pass
    log, lock = dest / ".files.json", threading.Lock()
    try:
        known = json.loads(log.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        known = {}

    def one(f):
        if stop.is_set():
            return
        name, size = f["rfilename"], f["size"]
        sha256 = (f.get("lfs") or {}).get("sha256")
        want, target = sha256 or f["blobId"], dest / name
        if not target.resolve().is_relative_to(dest.resolve()):
            raise RuntimeError("the list of files isn't right")
        try:
            there = target.is_file() and target.stat().st_size == size
            if not (there and (known.get(name) == want or _print_of(target, sha256) == want)):
                print(f"    {name} ({size / 1e6:.0f} MB)", flush=True)
                _file(f"{HUB}/{repo}/resolve/{revision}/{urllib.parse.quote(name)}", target, size, want, sha256, stop)
        except BaseException:
            stop.set()
            raise
        with lock:
            known[name] = want
            log.write_text(json.dumps(known), encoding="utf-8")
    with ThreadPoolExecutor(AT_ONCE) as pool:
        jobs = [pool.submit(one, f) for f in sorted(todo, key=lambda f: f["size"])]
    errors = [e for j in jobs if (e := j.exception())]
    if errors:
        raise next((e for e in errors if str(e) != "stopped"), errors[0])
