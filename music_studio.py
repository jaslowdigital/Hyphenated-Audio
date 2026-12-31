"""Hyphenated Music Studio. Run:  python music_studio.py   and it opens in its own window."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

# Its own compile cache: two programs filling the same one at the same time can corrupt it and crash.
os.environ.setdefault("NUMBA_CACHE_DIR", str(Path(__file__).resolve().parent / ".cache" / "numba"))


def running(url: str) -> bool:
    try:
        with urllib.request.urlopen(url + "api/state", timeout=2) as r:
            return json.load(r).get("name") == "Hyphenated Music Studio"
    except Exception:
        return False


def open_window(url: str) -> None:
    """Its own window without browser bars when Edge or Chrome is there, otherwise a normal browser tab."""
    places = [shutil.which(n) for n in ("msedge", "google-chrome", "chromium", "chrome")]
    for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(var)
        if base:
            places += [str(Path(base) / p) for p in ("Microsoft/Edge/Application/msedge.exe",
                                                     "Google/Chrome/Application/chrome.exe")]
    places += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
               "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    for p in places:
        if p and Path(p).is_file():
            try:
                subprocess.Popen([p, f"--app={url}", "--window-size=1380,900"], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
                return
            except OSError:
                continue
    webbrowser.open(url)


def main() -> None:
    ap = argparse.ArgumentParser(description="Hyphenated Music Studio")
    ap.add_argument("--port", type=int, default=int(os.environ.get("HYPHENATED_STUDIO_PORT", 7870)))
    ap.add_argument("--no-window", action="store_true", help="start the program without opening its window")
    args = ap.parse_args()
    url = f"http://127.0.0.1:{args.port}/"
    if running(url):                       # the icon was clicked again: just show the window
        print("Already running.")
        if not args.no_window:
            open_window(url)
        return
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", args.port)) == 0:
            raise SystemExit(f"Port {args.port} is used by another program. Start with --port and another number.")

    from stemforge import torch_guard
    torch_guard.preload()
    import uvicorn
    from stemforge.musicstudio.server import create_app

    box: dict = {}

    def stop():
        box["server"].should_exit = True
    box["server"] = uvicorn.Server(uvicorn.Config(create_app(on_quit=stop), host="127.0.0.1", port=args.port,
                                                  log_level="warning", timeout_graceful_shutdown=3))
    if not args.no_window:
        def show():
            for _ in range(120):
                if running(url):
                    return open_window(url)
                time.sleep(0.25)
        threading.Thread(target=show, daemon=True).start()
    print(f"Hyphenated Music Studio is running at {url}\nClose it with Quit in the program, or Ctrl+C here.")
    box["server"].run()


if __name__ == "__main__":
    main()
