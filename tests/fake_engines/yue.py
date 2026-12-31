import json
import runpy
import sys
from pathlib import Path

req = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
if req["plan_mode"] != "off":
    for t in req["plan"]:
        text = req["score"] or Path(__file__).with_name("score.abc").read_text(encoding="utf-8")
        (Path(req["out_dir"]) / f"take_{t['n']}.abc").write_text(text, encoding="utf-8")
runpy.run_path(str(Path(__file__).with_name("fake.py")), {"kind": "song"})
