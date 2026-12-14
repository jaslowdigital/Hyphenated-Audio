"""Voice check: is this vocal synthetic? A neural-vocoder artifact detector, run on vocal stems.

`model.py` is vendored unchanged from "AI-Synthesized Voice Detection Using Neural Vocoder Artifacts"
(Chengzhe Sun et al., CVPR Workshops 2023; https://github.com/csun22/Synthetic-Voice-Detection-Vocoder-Artifacts,
commit 74b8527, MIT licence, see LICENSE in this folder). It's a RawNet2 that reads raw 24 kHz audio and answers
two questions: real or synthetic, and which neural vocoder family it sounds like.

What it is good for, and what it isn't:
- It was trained on read *speech* (LibriTTS, re-synthesised through six vocoders). Sung vocals and AI music
  generators were not part of its training, so on a Suno or Udio vocal its score is a hint, not a verdict.
- It only reports. It never changes your audio.

It needs PyTorch and the authors' pretrained weights (a .pth file from the link in their README). Put the file at
models/voice_detector.pth, or point STEMFORGE_VOICE_MODEL at it. Without both, the check is skipped.
"""

from __future__ import annotations

import copy
import importlib.util
import os
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parents[2]
WEIGHTS_URL = "https://drive.google.com/file/d/15qOi26czvZddIbKP_SOR8SLQFZK8cf8E/view?usp=sharing"
WEIGHTS_ID = "15qOi26czvZddIbKP_SOR8SLQFZK8cf8E"
MODEL_SR = 24000
SEG = 96000                      # 4 s at 24 kHz, as in the authors' eval.py
CONFIG = dict(nb_samp=64600, first_conv=1024, in_channels=1, filts=[20, [20, 20], [20, 128], [128, 128]],
              blocks=[2, 4], nb_fc_node=1024, gru_node=1024, nb_gru_layer=3)   # model_config_RawNet.yaml
VOCODERS = ["real", "WaveGrad", "DiffWave", "Parallel WaveGAN", "WaveRNN", "WaveNet", "MelGAN"]

_model = None


def weights_path() -> Path | None:
    for c in (os.environ.get("STEMFORGE_VOICE_MODEL"), ROOT / "models" / "voice_detector.pth"):
        if c and Path(c).is_file():
            return Path(c)
    return None


def torch_available() -> bool:
    return importlib.util.find_spec("torch") is not None


def available() -> bool:
    return torch_available() and weights_path() is not None


def status() -> str:
    if available():
        return "Voice check: **ready**"
    if not torch_available():
        return ""                              # most installs: say nothing rather than nag
    return "Voice check: **no model file** (see README)"


def _load(path: Path | None = None):
    global _model
    if _model is not None and path is None:
        return _model
    import torch
    from .model import RawNet
    m = RawNet(copy.deepcopy(CONFIG), "cpu")    # RawNet edits the config it's given
    if path is not None or weights_path() is not None:
        state = torch.load(str(path or weights_path()), map_location="cpu", weights_only=True)
        m.load_state_dict(state)
    m.eval()
    if path is None:
        _model = m
    return m


def _segments(mono24: np.ndarray) -> tuple[list[np.ndarray], list[float]]:
    """4-second pieces (the last one too if it's at least a second), short ones padded by repeating them like
    eval.py does; near-silent pieces skipped. Returns pieces and their loudness weights."""
    pieces, weights = [], []
    n = len(mono24)
    starts = range(0, max(n, 1), SEG)
    peak = float(np.sqrt(np.mean(mono24 ** 2))) + 1e-12
    for s in starts:
        seg = mono24[s:s + SEG]
        if len(seg) < MODEL_SR and n >= MODEL_SR:
            continue
        r = float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0
        if r < 0.05 * peak:
            continue
        if len(seg) < SEG:
            seg = np.tile(seg, SEG // max(len(seg), 1) + 1)[:SEG]
        pieces.append(seg.astype(np.float32))
        weights.append(r)
    return pieces, weights


def check(audio: np.ndarray, sr: int, model=None, max_pieces: int = 45) -> dict | None:
    """Score a vocal. Returns {'synthetic': 0..1, 'vocoder': best family, 'families': {...}, 'pieces': n},
    or None if the check isn't available or the audio is silent."""
    if model is None:
        if not available():
            return None
        model = _load()
    import torch
    mono = audio.mean(0) if audio.ndim == 2 else audio
    g = np.gcd(int(sr), MODEL_SR)
    mono24 = resample_poly(mono, MODEL_SR // g, int(sr) // g).astype(np.float32) if sr != MODEL_SR else mono
    pieces, weights = _segments(mono24)
    if not pieces:
        return None
    if len(pieces) > max_pieces:                # long songs: spread the pieces evenly
        idx = np.linspace(0, len(pieces) - 1, max_pieces).round().astype(int)
        pieces, weights = [pieces[i] for i in idx], [weights[i] for i in idx]
    with torch.no_grad():
        x = torch.from_numpy(np.stack(pieces))
        binary, multi = [], []
        for b in range(0, len(x), 8):
            lb, lm = model(x[b:b + 8])
            binary.append(torch.softmax(lb, -1).numpy())
            multi.append(torch.softmax(lm, -1).numpy())
    w = np.asarray(weights) / np.sum(weights)
    pb = (np.concatenate(binary) * w[:, None]).sum(0)       # [fake, real], as in eval.py
    pm = (np.concatenate(multi) * w[:, None]).sum(0)
    families = {VOCODERS[i]: float(pm[i]) for i in range(len(VOCODERS))}
    vocoder = max(VOCODERS[1:], key=lambda k: families[k])
    return {"synthetic": float(pb[0]), "vocoder": vocoder, "families": families, "pieces": len(pieces)}


def download(dest: Path | None = None) -> Path:
    """Fetch the authors' pretrained weights from Google Drive (needs `pip install gdown`)."""
    dest = dest or ROOT / "models" / "voice_detector.pth"
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        import gdown
    except ImportError:
        raise SystemExit("Install gdown first (pip install gdown), or download the file yourself from\n"
                         f"  {WEIGHTS_URL}\nand save it as {dest}")
    gdown.download(id=WEIGHTS_ID, output=str(dest), quiet=False)
    return dest


if __name__ == "__main__":      # python -m stemforge.voicecheck [--download] [file.wav ...]
    import sys
    args = sys.argv[1:]
    if "--download" in args:
        print("Saved", download())
        args.remove("--download")
    for f in args:
        import soundfile as sf
        y, rate = sf.read(f, dtype="float32", always_2d=True)
        r = check(y.T, rate)
        print(f, "->", "check unavailable (needs torch and the model file)" if r is None else
              f"synthetic {r['synthetic']:.0%}, closest vocoder family: {r['vocoder']}")
