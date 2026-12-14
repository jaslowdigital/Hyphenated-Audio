"""Neural-codec (RVQ) artifact removal for Hyphenated-Audio.

AI music generators (Suno, Udio, MusicGen, Stable Audio, YuE, ...) compress their output with
Residual Vector Quantization codecs (EnCodec, SoundStream, DAC, X-Codec). Those codecs leave
structured artifacts behind: a frame-rate "buzz" on the high band, a frozen metallic noise floor,
ghost pre-echo before hits, smeared transients and artificial air.

`engine.py` is vendored unchanged from RVQ Artifact Remover by leckminartor
(https://github.com/leckminartor/rvq-artifact-remover, v0.3.13, commit eed2467, MIT licence, see
LICENSE in this folder). This module adapts it to Hyphenated-Audio's stems: it picks per-stem settings the
same way that project's neural stage does after Demucs separation, and detects the codec frame rate.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import engine

UPSTREAM = "https://github.com/leckminartor/rvq-artifact-remover"
UPSTREAM_VERSION = "0.3.13"

DEFAULT_RATE = 75.0      # EnCodec, used by most generators
HF_START = 4000.0        # lower edge of the treated band
MIN_COMB_DEPTH = 0.03    # below this the engine skips the comb stage anyway

# Per-stem choices, following the upstream neural stage (rvq_remover/neural.py STEM_CFG):
# bass has little real HF content, so start higher and leave its envelope alone; transient
# restoration is for percussive material only.
_STEM_CFG = {
    "drums":  dict(hf_scale=1.0, comb=True,  transient=True),
    "vocals": dict(hf_scale=1.0, comb=True,  transient=False),
    "bass":   dict(hf_scale=1.5, comb=False, transient=False),
}
_DEFAULT_CFG = dict(hf_scale=1.0, comb=True, transient=True)


@dataclass
class RvqResult:
    audio: np.ndarray          # float32 (channels, samples)
    rate: float                # codec frame rate used, Hz
    detected: bool             # True if the rate came from this file, False if it's the default
    before: dict | None        # engine metrics before / after (comb_score, frozen_band_pct, ...)
    after: dict | None


def detect_rate(audio: np.ndarray, sr: int) -> tuple[float, bool]:
    """Best codec frame rate for this audio, or the EnCodec default when nothing stands out."""
    y = np.asarray(audio, dtype=np.float64)
    if y.ndim == 1:
        y = y[None, :]
    try:
        ranked = engine.detect_comb_freq(y, sr, hf_start=HF_START)
    except Exception:
        ranked = []
    if ranked and ranked[0][1] > MIN_COMB_DEPTH:
        return float(ranked[0][0]), True
    return DEFAULT_RATE, False


def remove_rvq_artifacts(audio: np.ndarray, sr: int, stem_type: str, strength: float,
                         rate: float | None = None, log=print) -> RvqResult:
    """Run the RVQ engine's six DSP stages on one stem. `rate=None` detects the codec frame rate."""
    y = np.asarray(audio, dtype=np.float64)
    mono_in = y.ndim == 1
    if mono_in:
        y = y[None, :]
    if y.shape[-1] < sr // 2:              # too short to measure anything
        return RvqResult(np.asarray(audio, np.float32), rate or DEFAULT_RATE, False, None, None)

    detected = False
    if rate is None:
        rate, detected = detect_rate(y, sr)
    cfg = _STEM_CFG.get(stem_type, _DEFAULT_CFG)
    out, rep = engine.process(
        y, sr,
        strength=float(np.clip(strength, 0.0, 1.0)),
        hf_start=HF_START * cfg["hf_scale"],
        comb_freq=float(rate),
        use_comb=cfg["comb"],
        use_transient=cfg["transient"],
    )
    out = out.astype(np.float32)
    if mono_in:
        out = out[0]
    if rep:
        b, a = rep["before"], rep["after"]
        log(f"RVQ ({stem_type}): codec rate {rate:g} Hz{' (detected)' if detected else ''}, "
            f"comb depth {b['comb_score']:.3f} -> {a['comb_score']:.3f}, "
            f"frozen noise {b['frozen_band_pct']:.3f} -> {a['frozen_band_pct']:.3f}")
    return RvqResult(out, float(rate), detected, rep and rep["before"], rep and rep["after"])
