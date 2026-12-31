import json
import runpy
import sys
from pathlib import Path

if json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")).get("task") == "transcribe":
    print(json.dumps(dict(text=dict(script="Hi. Bye.", timed="1\n00:00:00,000 --> 00:00:01,500\nHi."))), flush=True)
else:
    runpy.run_path(str(Path(__file__).with_name("fake.py")), {"kind": "speech"})
