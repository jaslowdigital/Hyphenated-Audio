"""VoiceFixer (https://github.com/haoheliu/voicefixer): restores badly degraded vocals (noise, reverb, low
bandwidth, clipping). Mono model at 44.1 kHz, so each channel is restored on its own."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as c  # noqa: E402

a = c.args()
import numpy as np  # noqa: E402
import torch  # noqa: E402
from voicefixer import VoiceFixer  # noqa: E402

x, sr = c.load(a.src)
x = c.resample(x, sr, 44100)
vf = VoiceFixer()
gpu = torch.cuda.is_available()
out = [np.asarray(vf.restore_inmem(ch, cuda=gpu, mode=0), dtype=np.float32).reshape(-1) for ch in x]
n = min(len(o) for o in out)
c.save(a.dst, np.stack([o[:n] for o in out]), 44100)
