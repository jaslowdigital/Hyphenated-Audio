"""Remove bleed between stems of the same song, using the other stems as the reference.

A separated (or AI-generated) vocal stem still carries a shadow of the snare and the pad. A level gate can't
remove it, because the bleed plays while the singer sings. But when we have the other stems of the same song,
we know what the bleed sounds like: it's a quiet copy of them.

For each stem and each frequency, we estimate how much of the other stems leaks in: look at the moments where
the others are loud, and take the *lowest* level this stem reaches there relative to them (when this stem's
own instrument is silent, what's left is pure bleed). That leak ratio times the other stems' spectrum is the
bleed estimate, which is then subtracted with a Wiener-style gain, a depth floor, and smoothing so it doesn't
chatter. Where this stem is much louder than its estimated bleed, nothing changes.
"""

from __future__ import annotations

import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import istft, stft

N_FFT = 2048
HOP = 512
LOUD_PCT = 80        # "others are loud" = their frame energy in this band is above this percentile
LEAK_PCT = 10        # the low percentile of own/others in those frames = the leak ratio
LEAK_MAX = 0.1       # bleed is at least 10 dB under its source
MIN_CORR = 0.3       # a band only counts as bleed if its level follows the other stems' this closely


def _stft(x: np.ndarray, sr: int) -> np.ndarray:
    _, _, Z = stft(x, fs=sr, window="hann", nperseg=N_FFT, noverlap=N_FFT - HOP, boundary="even")
    return Z


def _istft(Z: np.ndarray, sr: int, n: int) -> np.ndarray:
    _, y = istft(Z, fs=sr, window="hann", nperseg=N_FFT, noverlap=N_FFT - HOP, boundary=True)
    y = y[..., :n]
    if y.shape[-1] < n:
        y = np.pad(y, [(0, 0)] * (y.ndim - 1) + [(0, n - y.shape[-1])])
    return y.astype(np.float32)


def remove_bleed(stems: dict[str, np.ndarray], sr: int, strength: float = 0.5,
                 floor_db: float = -18.0) -> tuple[dict[str, np.ndarray], dict[str, float]]:
    """stems: name -> float32 (channels, samples), all from one song. Returns cleaned stems and, per stem, the
    level of what was removed relative to the stem, in dB (-20 = the bleed sat 20 dB under the stem;
    -120 = nothing removed)."""
    names = list(stems)
    if len(names) < 2 or strength <= 0:
        return dict(stems), {n: -120.0 for n in names}
    n = max(s.shape[-1] for s in stems.values())
    padded = {k: np.pad(v, ((0, 0), (0, n - v.shape[-1]))) for k, v in stems.items()}
    Z = {k: _stft(v, sr) for k, v in padded.items()}                   # (channels, freqs, frames)
    P = {k: (np.abs(z) ** 2).mean(0) for k, z in Z.items()}             # mono power (freqs, frames)
    total = sum(P.values())
    floor = 10 ** (floor_db / 20)
    over = 1.0 + 2.0 * strength                                         # over-subtraction factor
    out, report = {}, {}
    for k in names:
        own = P[k] + 1e-12
        others = total - P[k] + 1e-12
        # leak ratio per frequency, from frames where the others are loud
        thresh = np.percentile(others, LOUD_PCT, axis=1, keepdims=True)
        ratio = np.where(others >= thresh, own / others, np.nan)
        with np.errstate(all="ignore"):
            leak = np.nanpercentile(ratio, LEAK_PCT, axis=1, keepdims=True)
        # Bleed is always much quieter than what it leaks from. A higher "ratio" means this stem is the louder
        # source and the others carry *its* bleed (seen from the drum stem, the drums in the vocal stem look like
        # a source): cap it, so the louder stem is never cut.
        leak = np.minimum(np.nan_to_num(leak, nan=0.0), LEAK_MAX)
        # Real bleed rises and falls with the other stems. Where this stem's level doesn't follow theirs, the
        # low ratio is a coincidence of two unrelated parts, not a leak: don't subtract anything there.
        lo, lt = np.log(own), np.log(others)
        lo = lo - lo.mean(1, keepdims=True)
        lt = lt - lt.mean(1, keepdims=True)
        corr = (lo * lt).sum(1, keepdims=True) / (np.sqrt((lo ** 2).sum(1, keepdims=True) * (lt ** 2).sum(1, keepdims=True)) + 1e-12)
        leak = leak * np.clip((corr - MIN_CORR) / (1 - MIN_CORR), 0.0, 1.0)
        leak = uniform_filter1d(leak, size=9, axis=0)                   # smooth across frequency
        bleed = over * leak * others
        g = np.sqrt(np.clip(1.0 - bleed / own, 0.0, 1.0))
        g = np.clip(g, floor, 1.0)
        g = uniform_filter1d(uniform_filter1d(g, 3, axis=0), 3, axis=1)  # no "musical noise" speckle
        y = _istft(Z[k] * g[None], sr, n)[:, : stems[k].shape[-1]]
        out[k] = y
        removed = np.sum(own * (1 - g ** 2)) / np.sum(own)
        report[k] = float(10 * np.log10(removed + 1e-12))   # level of what was removed, relative to the stem
    return out, report


def same_song(stems: dict[str, np.ndarray], sr: int, tolerance_s: float = 0.5) -> bool:
    """Uploaded stems count as one song when they're all the same length (as exported from one project)."""
    lengths = [s.shape[-1] for s in stems.values()]
    return len(lengths) >= 2 and (max(lengths) - min(lengths)) <= tolerance_s * sr
