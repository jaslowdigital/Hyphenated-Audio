"""How much did a tool change the audio? Measurements for the A/B lab.

The method follows the one Intrect published with its October 2026 artifact-remover comparison (align each
output to its input, fit one overall gain, report what's left); this is an independent implementation, not their
code. These numbers describe *how much* a tool changed a recording. They don't say whether the change removed an
artifact or sounds better: that takes listening.

- change_db: residual after sample alignment and one gain fit, relative to the input. More negative = less
  change (bypass is about -300 dB). Not a quality score.
- loudness / LU change: integrated loudness (ITU-R BS.1770, K-weighted, gated), output minus input.
- true peak: 4x oversampled peak in dBTP; clipped = samples at or above 0 dBFS.
- band change: energy change in five bands after the gain fit (20-200 Hz … 10-20 kHz).
- with a clean original (reference): error_db (RMS error, aligned, no gain fit) and log-spectral distance (LSD,
  dB): lower = closer to the original, for input and output, so you see whether the tool moved toward it.
"""

from __future__ import annotations

import numpy as np
from scipy import signal

BANDS = [(20, 200), (200, 2000), (2000, 5000), (5000, 10000), (10000, 20000)]
BAND_NAMES = ["20–200 Hz", "200 Hz–2 kHz", "2–5 kHz", "5–10 kHz", "10–20 kHz"]


def db(v: float) -> float:
    return float(20 * np.log10(max(float(v), 1e-15)))


def _frames(a: np.ndarray) -> np.ndarray:
    """(samples, channels) float64."""
    a = np.asarray(a, dtype=np.float64)
    return a[:, None] if a.ndim == 1 else (a.T if a.shape[0] <= 8 and a.shape[0] < a.shape[1] else a)


def align(x: np.ndarray, y: np.ndarray, sr: int, max_delay_s: float = 2.0):
    """Integer lag that best lines y up with x (correlation summed over channels, so opposite-polarity channels
    don't cancel), then the one gain that best maps y onto x."""
    n = min(len(x), len(y))
    ch = min(x.shape[1], y.shape[1])
    corr = sum(signal.correlate(y[:n, c], x[:n, c], method="fft") for c in range(ch))
    lags = signal.correlation_lags(n, n)
    ok = np.abs(lags) <= int(sr * max_delay_s)
    lag = int(lags[np.flatnonzero(ok)[np.argmax(corr[ok])]])
    if lag >= 0:
        xa, ya = x[: len(y) - lag], y[lag:]
    else:
        xa, ya = x[-lag:], y[: len(x) + lag]
    n = min(len(xa), len(ya))
    xa, ya = xa[:n, :ch], ya[:n, :ch]
    gain = float(np.sum(xa * ya) / max(np.sum(ya * ya), 1e-30))
    return xa, ya, lag, gain


# ---------------------------------------------------------------- loudness (ITU-R BS.1770-4)

def _k_weight(a: np.ndarray, sr: int) -> np.ndarray:
    # high shelf (+4 dB above ~1.5 kHz) then high-pass (~38 Hz); coefficients via the bilinear transform
    f0, g, q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    k = np.tan(np.pi * f0 / sr)
    vh = 10 ** (g / 20)
    vb = vh ** 0.4996667741545416
    a0 = 1 + k / q + k * k
    b1 = [(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0]
    a1 = [1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]
    f0, q = 38.13547087602444, 0.5003270373238773
    k = np.tan(np.pi * f0 / sr)
    a0 = 1 + k / q + k * k
    b2 = [1, -2, 1]
    a2 = [1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]
    return signal.lfilter(b2, a2, signal.lfilter(b1, a1, a, axis=0), axis=0)


def loudness_lufs(a: np.ndarray, sr: int) -> float | None:
    """Integrated loudness, gated (-70 LUFS absolute, -10 LU relative). None if below the absolute gate."""
    a = _frames(a)
    if len(a) < int(0.4 * sr):
        return None
    y = _k_weight(a, sr)
    step, win = int(0.1 * sr), int(0.4 * sr)
    starts = range(0, len(y) - win + 1, step)
    ms = np.array([np.mean(y[s:s + win] ** 2, axis=0).sum() for s in starts])   # channel weights 1.0 (L, R)
    lk = -0.691 + 10 * np.log10(np.maximum(ms, 1e-20))
    keep = lk > -70
    if not keep.any():
        return None
    rel = -0.691 + 10 * np.log10(np.mean(ms[keep])) - 10
    keep &= lk > rel
    return float(-0.691 + 10 * np.log10(np.mean(ms[keep]))) if keep.any() else None


def true_peak_dbtp(a: np.ndarray) -> float:
    a = _frames(a)
    return db(np.abs(signal.resample_poly(a, 4, 1, axis=0)).max() if len(a) else 0.0)


# ---------------------------------------------------------------- band energy, spectral distance

def band_db(a: np.ndarray, sr: int) -> list[float]:
    f, psd = signal.welch(a, fs=sr, nperseg=min(8192, len(a)), axis=0)
    out = []
    for lo, hi in BANDS:
        sel = (f >= lo) & (f < min(hi, sr / 2))
        out.append(db(np.sqrt(np.sum(psd[sel]) * (f[1] - f[0]) / a.shape[1])) if sel.any() else float("nan"))
    return out


def log_spectral_distance(ref: np.ndarray, cand: np.ndarray, sr: int) -> float:
    spec = lambda a: np.abs(signal.stft(a, fs=sr, nperseg=2048, noverlap=1536, axis=0, boundary=None,
                                        padded=False)[2])
    A, B = spec(ref), spec(cand)
    return float(np.sqrt(np.mean((20 * np.log10(np.maximum(A, 1e-7)) - 20 * np.log10(np.maximum(B, 1e-7))) ** 2)))


# ---------------------------------------------------------------- one comparison

def measure(inp: np.ndarray, out: np.ndarray, sr: int, reference: np.ndarray | None = None) -> dict:
    """inp / out / reference: float audio, (channels, samples) or (samples, channels), same sample rate."""
    x, y = _frames(inp), _frames(out)
    xa, ya, lag, gain = align(x, y, sr)
    residual = ya * gain - xa
    in_rms = max(np.sqrt(np.mean(xa ** 2)), 1e-15)
    change = db(np.sqrt(np.mean(residual ** 2)) / in_rms)
    li, lo = loudness_lufs(x, sr), loudness_lufs(y, sr)
    bi, bo = band_db(xa, sr), band_db(ya * gain, sr)
    row = {
        "change_db": max(change, -300.0),
        "lag_samples": lag,
        "gain_fit_db": db(abs(gain)) if gain else -300.0,
        "loudness_in_lufs": li, "loudness_out_lufs": lo,
        "loudness_change_lu": (lo - li) if li is not None and lo is not None else None,
        "true_peak_dbtp": true_peak_dbtp(y),
        "clipped_samples": int(np.sum(np.abs(y) >= 1.0)),
        "band_change_db": [o - i for i, o in zip(bi, bo)],
        "change_per_second_db": [db(np.sqrt(np.mean(residual[i:i + sr] ** 2)) /
                                    max(np.sqrt(np.mean(xa[i:i + sr] ** 2)), 1e-15))
                                 for i in range(0, len(xa), sr)],
    }
    if reference is not None:
        r = _frames(reference)
        ra, ca, _, _ = align(r, y, sr)
        ri, ci, _, _ = align(r, x, sr)
        err = lambda ref, c: db(np.sqrt(np.mean((c - ref) ** 2)) / max(np.sqrt(np.mean(ref ** 2)), 1e-15))
        row["reference"] = {"input_error_db": err(ri, ci), "output_error_db": err(ra, ca),
                            "input_lsd_db": log_spectral_distance(ri, ci, sr),
                            "output_lsd_db": log_spectral_distance(ra, ca, sr)}
    return row
