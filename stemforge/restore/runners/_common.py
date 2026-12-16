"""Shared by the runner scripts. They run inside each tool's own environment (./engines/<name>/.venv), so they
import nothing from Hyphenated-Audio: just numpy, soundfile and the tool itself."""

import argparse
import sys
from pathlib import Path

import numpy as np
import soundfile as sf


def args(extra=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--engine-dir", default="")
    for a, kw in (extra or {}).items():
        ap.add_argument(a, **kw)
    return ap.parse_args()


def load(path):
    """(channels, samples) float32, sample rate."""
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    return np.ascontiguousarray(x.T), sr


def save(path, x, sr):
    x = np.asarray(x, dtype=np.float32)
    if x.ndim == 1:
        x = x[None]
    sf.write(path, x.T, int(sr), subtype="FLOAT")


def resample(x, sr_from, sr_to):
    if sr_from == sr_to:
        return np.asarray(x, dtype=np.float32)
    from math import gcd
    from scipy.signal import resample_poly
    g = gcd(int(sr_from), int(sr_to))
    return resample_poly(x, sr_to // g, sr_from // g, axis=-1).astype(np.float32)


def device():
    import torch
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def fail(msg):
    print(msg, file=sys.stderr)
    sys.exit(1)


HERE = Path(__file__).resolve().parent
