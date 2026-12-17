"""AudioSR (https://github.com/haoheliu/versatile_audio_super_resolution): diffusion model that rebuilds the
high frequencies a generator or codec cut off, output at 48 kHz. It works best on ~5-10 s pieces, so each channel
is done in 10.24 s chunks with short crossfades, each chunk level-matched to its input (AudioSR normalises).
Hyphenated-Audio then keeps only the rebuilt band above the cut-off."""
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as c  # noqa: E402

a = c.args({"--steps": dict(type=int, default=50), "--guidance": dict(type=float, default=3.5)})
import numpy as np  # noqa: E402
from audiosr import build_model, super_resolution  # noqa: E402

OUT_SR, CHUNK_S, FADE_S = 48000, 10.24, 0.25
x, sr = c.load(a.src)
model = build_model(model_name="basic", device="auto")
hop = int(CHUNK_S * sr)
fade = int(FADE_S * OUT_SR)
out_len = int(round(x.shape[1] * OUT_SR / sr))
result = np.zeros((x.shape[0], out_len), dtype=np.float32)
with tempfile.TemporaryDirectory() as tmp:
    for ci, ch in enumerate(x):
        for start in range(0, len(ch), hop):
            piece = ch[max(0, start - int(FADE_S * sr)):start + hop]
            if np.sqrt(np.mean(piece ** 2)) < 1e-5:
                continue                                    # silence: nothing to rebuild
            p = str(Path(tmp) / "chunk.wav")
            c.save(p, piece, sr)
            y = np.asarray(super_resolution(model, p, seed=42, guidance_scale=a.guidance, ddim_steps=a.steps),
                           dtype=np.float32).reshape(-1)
            ref = c.resample(piece, sr, OUT_SR)
            y = y[:len(ref)]
            y *= np.sqrt(np.mean(ref ** 2) / (np.mean(y ** 2) + 1e-20))
            o0 = int(round(max(0, start - int(FADE_S * sr)) * OUT_SR / sr))
            seg = result[ci, o0:o0 + len(y)]
            y = y[:len(seg)]
            if start > 0 and len(y) > fade:                  # crossfade into what's already there
                ramp = np.linspace(0, 1, fade, dtype=np.float32)
                y[:fade] = seg[:fade] * (1 - ramp) + y[:fade] * ramp
            seg[:] = y
c.save(a.dst, result, OUT_SR)
