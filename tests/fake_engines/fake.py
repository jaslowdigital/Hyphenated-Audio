"""Stands in for stemforge/musicstudio/runners/*.py: same requests, events and files, with plain tones and colors."""
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

req = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
out = Path(req["out_dir"])
(out / "seen.json").write_text(json.dumps(req))
say = lambda **e: print(json.dumps(e), flush=True)
print("a log line from a library")
words = json.dumps(req)
if "@crash" in words:
    say(error="Your graphics card ran out of memory.")
    sys.exit(1)
for t in req["plan"]:
    for i in range(400 if "@slow" in words else 4):
        say(stage="Composing", take=t["n"], progress=i / 400)
        time.sleep(0.05)
    f = out / f"take_{t['n']}"
    rng = np.random.default_rng(t["seed"])
    if kind == "image":  # `kind` is set by the script that runs this
        from PIL import Image
        Image.effect_mandelbrot((req["width"] // 4, req["height"] // 4), (-2, -1.5, 1, 1.5), 60).save(f"{f}.png")
    elif kind == "video":
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                        f"testsrc=size=320x240:rate=24:duration={req['seconds']}", "-pix_fmt", "yuv420p", f"{f}.mp4"], check=True)
    else:
        sr, secs = 48000, int(min(req.get("seconds") or 6, 12))
        x = np.arange(sr * secs) / sr
        y = sum(np.sin(2 * np.pi * h * x) * np.repeat(rng.uniform(0.02, 0.2, secs * 4), sr // 4) for h in (110, 220, 330))
        sf.write(f"{f}.wav", y if kind == "speech" else np.stack([y, y], 1), sr, subtype="PCM_24")
    say(done=t["n"], seed=t["seed"])
