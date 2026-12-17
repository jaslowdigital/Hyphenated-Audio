"""Resemble Enhance (https://github.com/resemble-ai/resemble-enhance): speech denoise plus a generative
enhancer that restores clarity and bandwidth. Mono, so each channel is enhanced on its own.
Resemble Enhance imports DeepSpeed for training only; where DeepSpeed isn't installed (it doesn't build on
Windows) a stand-in from _stubs is used, which inference never touches."""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _common as c  # noqa: E402

a = c.args({"--nfe": dict(type=int, default=32), "--denoise": dict(type=float, default=0.9)})
try:
    import deepspeed  # noqa: F401
except Exception:
    sys.path.insert(0, str(HERE / "_stubs"))
import numpy as np  # noqa: E402
import torch  # noqa: E402
from resemble_enhance.enhancer.inference import enhance  # noqa: E402

x, sr = c.load(a.src)
dev = "cuda" if torch.cuda.is_available() else "cpu"
out, osr = [], sr
for ch in x:
    y, osr = enhance(torch.from_numpy(ch.copy()), sr, dev, nfe=a.nfe, solver="midpoint", lambd=a.denoise, tau=0.5)
    out.append(y.cpu().numpy().astype(np.float32))
n = min(len(o) for o in out)
c.save(a.dst, np.stack([o[:n] for o in out]), osr)
