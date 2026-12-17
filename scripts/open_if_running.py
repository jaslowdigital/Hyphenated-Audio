"""Quick connect: if Hyphenated-Audio is already running, open it in the browser and exit 0; otherwise exit 1.
The launchers (Hyphenated-Audio.bat, start.sh) run this first, so the desktop shortcut never starts a second
copy: a second double-click just brings the page back up."""

import os
import sys
import urllib.request
import webbrowser

port = int(os.environ.get("STEMFORGE_PORT", 7860))
url = f"http://127.0.0.1:{port}/"
try:
    with urllib.request.urlopen(url, timeout=2) as r:
        page = r.read(200_000).decode("utf-8", "ignore")
except Exception:
    sys.exit(1)
if "gradio" not in page.lower():         # something else owns the port: let app.py report it
    sys.exit(1)
print(f"Hyphenated-Audio is already running: opening {url}")
webbrowser.open(url)
sys.exit(0)
