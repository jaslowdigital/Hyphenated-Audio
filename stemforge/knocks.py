"""Guitar body knocks: find them, keep them out of the MIDI, and save them as audio.

Acoustic players tap and slap the guitar body. Basic Pitch hears each knock as a note onset, which gives two
kinds of false note: the string that is still ringing gets cut and re-struck at the knock, and a knock in a gap
turns into a short, quiet stray note. Neither is something you want your sampled guitar to play.

A knock is percussive: almost all of the energy that arrives with it is broadband, and the pitched part of the
sound doesn't grow. A pluck or strum is the opposite: new harmonic energy appears. Harmonic/percussive
separation (median filtering of the spectrogram) measures exactly that, per onset.
"""

from __future__ import annotations

import numpy as np
import pretty_midi
from scipy.ndimage import median_filter, uniform_filter1d
from scipy.signal import find_peaks, istft, stft

N_FFT = 2048
HOP = 256
MATCH_S = 0.06          # a note this close to a knock is attributed to it
SHORT_S = 0.15          # stray notes shorter than this at a knock are dropped
QUIET_VEL = 60          # ... or quieter than this
LATE = (25, 60)         # frames after an onset (~150-350 ms) where a real note is still sounding


def _hpss(mag: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray]:
    """Median-filter harmonic/percussive split of a magnitude spectrogram (freq, frames)."""
    t_len = max(3, int(round(0.2 * sr / HOP)) | 1)       # ~200 ms along time keeps sustained partials
    f_len = max(3, int(round(400 / (sr / N_FFT))) | 1)    # ~400 Hz across frequency keeps broadband hits
    H = median_filter(mag, size=(1, t_len), mode="nearest")
    P = median_filter(mag, size=(f_len, 1), mode="nearest")
    return H, P


def _spec(audio: np.ndarray, sr: int):
    mono = audio.mean(0) if audio.ndim == 2 else audio
    _, _, Z = stft(mono, fs=sr, window="hann", nperseg=N_FFT, noverlap=N_FFT - HOP, boundary="even")
    return Z


def detect_knocks(audio: np.ndarray, sr: int, sensitivity: float = 0.5) -> np.ndarray:
    """Times (seconds) of percussive hits that carry no new pitched sound."""
    Z = _spec(audio, sr)
    M = np.abs(Z)
    if M.shape[1] < 16 or M.max() <= 0:
        return np.zeros(0)
    H, P = _hpss(M, sr)

    def flux(X):
        L = np.log1p(X / (M.max() + 1e-12) * 2000)
        return np.maximum(np.diff(L, axis=1, prepend=L[:, :1]), 0).sum(0)

    fp, fh = flux(P), flux(H)
    eh = (H ** 2).sum(0) + 1e-12
    ref = np.percentile(fp, 99.5)
    if ref <= 0:
        return np.zeros(0)
    peaks, _ = find_peaks(fp, height=ref * (0.45 - 0.3 * sensitivity), distance=max(1, int(0.05 * sr / HOP)))
    # a knock is a real event: it stands well out of the onset curve, and it's loud next to the track
    ep = (P ** 2).sum(0)
    loud = np.percentile((M ** 2).sum(0), 95)
    floor = np.median(fp) + 1e-9
    out = []
    for p in peaks:
        if fp[p] < 6 * floor or ep[max(p - 1, 0):p + 3].max() < 0.02 * loud:
            continue
        lo, hi = max(p - 2, 0), p + 4
        pitched_share = fh[lo:hi].sum() / (fp[lo:hi].sum() + 1e-12)
        # A strum's attack can be mostly pick noise too, but its strings keep sounding: 150-350 ms later the
        # pitched energy has grown. After a knock it hasn't (the strings that were ringing just decay).
        before = eh[max(p - 12, 0):max(p - 2, 1)].mean()
        late = eh[p + LATE[0]:p + LATE[1]]
        growth_db = 10 * np.log10(late.mean() / before) if late.size else 0.0
        if pitched_share < 0.2 and growth_db < 3.0:
            out.append(p * HOP / sr)
    return np.asarray(out)


def fix_knock_notes(notes: list[pretty_midi.Note], knocks: np.ndarray) -> tuple[list[pretty_midi.Note], int, int]:
    """Undo what knocks did to the transcription. Returns (notes, re-joined, dropped)."""
    if not len(knocks) or not notes:
        return notes, 0, 0
    notes = sorted(notes, key=lambda n: n.start)
    kept: list[pretty_midi.Note] = []
    joined = dropped = 0
    for n in notes:
        if np.min(np.abs(knocks - n.start)) > MATCH_S:
            kept.append(n)
            continue
        # the ringing string got cut at the knock and re-struck: join it back up
        prev = next((k for k in reversed(kept) if k.pitch == n.pitch and abs(k.end - n.start) <= MATCH_S), None)
        if prev is not None:
            prev.end = max(prev.end, n.end)
            joined += 1
        elif n.end - n.start < SHORT_S or n.velocity < QUIET_VEL:
            dropped += 1
        else:
            kept.append(n)          # long and loud: a real note that happens to land on a knock
    return kept, joined, dropped


def knock_audio(audio: np.ndarray, sr: int, knocks: np.ndarray, tail_s: float = 0.15) -> np.ndarray:
    """Just the knocks, as audio: the percussive part of the sound, gated around each knock."""
    x = audio if audio.ndim == 2 else audio[None]
    out = np.zeros_like(x, dtype=np.float32)
    if not len(knocks):
        return out
    Z = np.stack([_spec(c, sr) for c in x])
    M = np.abs(Z).mean(0)
    H, P = _hpss(M, sr)
    mask = P ** 2 / (H ** 2 + P ** 2 + 1e-12)
    frames = M.shape[1]
    gate = np.zeros(frames)
    for t in knocks:
        a = max(0, int((t - 0.01) * sr / HOP))
        b = min(frames, int((t + tail_s) * sr / HOP))
        gate[a:b] = 1.0
    gate = uniform_filter1d(gate, size=3)
    G = mask * gate[None, :]
    n = x.shape[-1]
    for c in range(x.shape[0]):
        _, y = istft(Z[c] * G, fs=sr, window="hann", nperseg=N_FFT, noverlap=N_FFT - HOP, boundary=True)
        y = y[:n]
        out[c, :len(y)] = y
    return out
