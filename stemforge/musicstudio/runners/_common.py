"""Shared by the scripts in this folder. They run inside an engine's own environment, so they import nothing from the
rest of the program. request.json in, take_N files out, progress as JSON lines."""

import json
import os
import queue
import sys
import threading
import time
from pathlib import Path

os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")   # never go online
os.environ.setdefault("TORCHDYNAMO_DISABLE", "1")      # torch.compile needs a C++ compiler, which most PCs lack


def say(**event):
    print(json.dumps(event), flush=True)


def device(torch):
    if torch.cuda.is_available():
        name, dtype = "cuda", torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        name, dtype = "mps", torch.bfloat16
    else:
        name, dtype = "cpu", torch.bfloat16
    say(device=name)
    return name, dtype


def steps(stage, take):
    """Stands in for tqdm, to report progress."""
    def bar(it, *a, **k):
        it = list(it)
        last = 0.0
        for i, x in enumerate(it):
            if time.time() - last > 0.5:
                last = time.time()
                say(stage=stage, take=take(), progress=round(i / len(it), 4))
            yield x
    return bar


def save_wav(out, n, x, rate):
    """x is (channels, samples)."""
    import soundfile as sf
    tmp = Path(out) / f"take_{n}.part"
    sf.write(str(tmp), x.T.clip(-1, 1), int(rate), subtype="PCM_24", format="WAV")
    os.replace(tmp, Path(out) / f"take_{n}.wav")


def _listen():
    """More requests arrive on stdin, as the path of a request.json per line. If the studio is closed or crashes, its end
    closes: don't keep the graphics card busy after that."""
    asked = queue.Queue()

    def take(data, rest=[b""]):
        *lines, rest[0] = (rest[0] + data).split(b"\n")
        for x in lines:
            asked.put(x.decode("utf-8").strip())

    def wait():
        if os.name == "nt":
            # A blocked read would freeze Windows: loading a library or exiting then waits for that read. So only look.
            import ctypes
            import msvcrt
            pipe, ready = ctypes.c_void_p(msvcrt.get_osfhandle(0)), ctypes.c_ulong(0)
            while ctypes.windll.kernel32.PeekNamedPipe(pipe, None, 0, None, ctypes.byref(ready), None):
                if ready.value:
                    take(os.read(0, ready.value))
                else:
                    time.sleep(0.2)
        else:
            while data := os.read(0, 4096):  # not sys.stdin: its lock would crash Python on a normal exit
                take(data)
        os._exit(1)
    threading.Thread(target=wait, daemon=True).start()
    return asked


def run(main, stay=False):
    """stay: keep what's loaded and wait for the next request, so that one starts sooner."""
    asked, path = _listen(), sys.argv[1]
    try:
        say(stage="Starting the engine", progress=0)
        main(json.loads(Path(path).read_text(encoding="utf-8")))
        while stay:
            say(idle=True)
            path = asked.get()
            main(json.loads(Path(path).read_text(encoding="utf-8")))
    except Exception as e:
        import traceback
        traceback.print_exc()
        text = f"{type(e).__name__}: {e}"
        if "out of memory" in text.lower():
            text = "Your graphics card ran out of memory. Close other programs that use it, or make something shorter or smaller."
        say(error=text)
        sys.exit(1)
