"""Optional stage: Deshimmer (https://github.com/TheApeMachine/deshimmer, MIT, by TheApeMachine).

Deshimmer is a deterministic DSP toolkit for AI-audio artifacts: high-frequency shimmer ("birdies"), stationary
resonant whines, phase swish and harmonic drift, with a scene analyzer that picks its settings from the audio. It
depends on Numba and Optuna, so it isn't bundled: install it into Hyphenated-Audio's environment
(pip install git+https://github.com/TheApeMachine/deshimmer) and this stage switches on.

Modes:
- "auto": Deshimmer's own scene analysis ("Set from audio") picks the shimmer band, de-resonator, denoise and the
  rest from this track, then processes it.
- "factory": its default settings (shimmer band 5.1-7.2 kHz).
Deshimmer's delivery mastering (loudness normalisation, limiter) is always off here; Hyphenated-Audio matches
loudness itself.
"""

from __future__ import annotations

import importlib.util

import numpy as np

MODES = ("off", "auto", "factory")
INSTALL = "pip install git+https://github.com/TheApeMachine/deshimmer"


def available() -> bool:
    return importlib.util.find_spec("deshimmer") is not None


def status() -> str:
    return "Deshimmer: **installed**" if available() else ""


def run(audio: np.ndarray, sr: int, mode: str = "auto", log=print, info: dict | None = None) -> np.ndarray:
    """audio: (channels, samples) float32. Returns the processed audio, or the input unchanged on any problem."""
    if mode not in ("auto", "factory"):
        return audio
    if not available():
        log(f"Deshimmer isn't installed ({INSTALL}); skipped.")
        return audio
    try:
        from deshimmer.api import process_audio
        from deshimmer.core import MasterParams
    except Exception as e:                          # broken install, missing Numba build…
        log(f"Deshimmer couldn't load: {e}")
        return audio
    x = np.asarray(audio, dtype=np.float32)
    mono = x.ndim == 1
    frames = (x if mono else x.T).copy()            # Deshimmer wants (samples,) or (samples, channels)
    params, notes = None, []
    try:
        if mode == "auto":
            from deshimmer.autotune.analyzer import analyze
            params, _, report = analyze(frames, sr)
            lo, hi = report.detected_band
            notes.append(f"shimmer band {lo / 1000:.1f}–{hi / 1000:.1f} kHz")
            if report.detected_whines:
                notes.append("whines at " + ", ".join(f"{f:.0f} Hz" for f in report.detected_whines[:4]))
        y, _ = process_audio(frames, sr, params=params, master_params=MasterParams(enabled=False))
    except Exception as e:
        log(f"Deshimmer failed: {e}")
        return audio
    y = np.asarray(y, dtype=np.float32)
    out = y if mono else y.T
    if out.shape != x.shape or not np.all(np.isfinite(out)):
        log("Deshimmer returned unexpected audio; skipped.")
        return audio
    if info is not None:
        info["deshimmer"] = f"{mode}" + (f": {'; '.join(notes)}" if notes else "")
    log(f"Deshimmer ({mode})" + (f": {'; '.join(notes)}" if notes else ""))
    return out
