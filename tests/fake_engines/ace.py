import json
import runpy
import sys
from pathlib import Path

req = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
if req["task"] in ("write", "listen"):
    print(json.dumps(dict(stage="Writing", progress=0.5)), flush=True)
    if "@crash" in req["idea"]:
        print(json.dumps(dict(error="No words came.")), flush=True)
        sys.exit(1)
    if "@slow" in req["idea"]:
        import time
        time.sleep(30)
    print(json.dumps(dict(text=dict(styles="soul, warm piano", lyrics="[Verse]\nHeadlights on the river", bpm=84,
                                    key="A minor", language="en", seconds=90))), flush=True)
else:
    runpy.run_path(str(Path(__file__).with_name("fake.py")), {"kind": "song"})
