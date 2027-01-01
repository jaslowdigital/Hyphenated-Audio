"""The custom singing voice: the same singing at another rate, quieter and in mono, like the real one gives back."""
import json
import sys
import time
from math import gcd
from pathlib import Path

import soundfile as sf
from scipy.signal import resample_poly

req = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
say = lambda **e: print(json.dumps(e), flush=True)
Path(req["sample"]).with_name("heard.json").write_text(json.dumps(req))
if req["strength"] == 1:
    say(error="No voice was heard in the voice sample.")
    sys.exit(1)
for i in range(400 if req["strength"] == 2 else 2):
    say(stage="Singing in the new voice", take=1, progress=i / 400)
    time.sleep(0.05)
x, r = sf.read(req["source"], always_2d=True)
g = gcd(r, 24000)
sf.write(str(Path(req["out_dir"]) / "take_1.wav"), resample_poly(x.mean(axis=1), 24000 // g, r // g) * 0.4, 24000, subtype="PCM_24")
say(done=1, seed=req["plan"][0]["seed"])
