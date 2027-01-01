"""Cleanup stages, run in this order (structural first, tonal after):

-2. declick         – Suno v5.5 click / tick removal (vendored from suno-declicker, see stemforge/declick.py)
-1. de-leak, de-artifact  – Intrect's plug-ins, when installed and licensed (see stemforge/intrect.py)
0. rvq              – remove neural-codec (RVQ) artifacts left by AI generators: frame-rate buzz,
                      frozen metallic noise floor, pre-echo, smeared transients, fake air
                      (engine from RVQ Artifact Remover, see stemforge/rvq)
1. gap_gate         – pull down bleed between phrases (simple expander; a dedicated bleed remover does better)
2. reduce_residue   – soften metallic / glassy / watery shimmer that rides on sustained notes
3. de_ess           – tame splashy s / sh / t
4. tame_resonances  – dip narrow bands that ring across many notes
5. optional VST3 plugins you own (for example a commercial de-artifact plugin), hosted with Pedalboard
6. air_recovery     – put back part of the high-frequency level the stages above took out, so cleaning
                      doesn't leave the top end dull (it raises the cleaned signal's own highs; it doesn't
                      bring the removed fizz back)

Each stage works on float32 (channels, samples). Masks are computed on the channel average and applied
to every channel, so the stereo image does not wobble. These are gentle, transparent DSP tools: they
reduce problems, they do not fix wrong notes, slurred words or broken song structure.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d
from scipy.signal import istft, stft

N_FFT = 2048
HOP = 512


@dataclass
class CleanSettings:
    strength: float = 0.5          # 0..1 overall amount
    declick: bool = True           # remove Suno's sub-millisecond clicks / ticks
    deshimmer: str = "off"         # off / auto / factory: Deshimmer stage, if installed (stemforge/deshimmer_engine.py)
    rvq: bool = True
    rvq_rate: float | None = None  # codec frame rate in Hz; None = detect per stem
    gate: bool = False
    residue: bool = True
    deess: bool = False
    resonance: bool = True
    hiss: bool = False
    air: float = 0.5               # 0..1: how much of the lost high-frequency level to restore
    side_hf: float = 0.0           # 0..1: tame high-frequency fizz that sits wide in the stereo field
    intrect: list[str] = field(default_factory=list)   # Intrect plug-ins to run first, if installed
    vst_paths: list[str] = field(default_factory=list)
    restore: list[str] = field(default_factory=list)   # AI restoration engines (stemforge/restore), if installed
    restore_mix: float = 0.7


def default_settings(stem_type: str, strength: float = 0.5, separated: bool = False) -> CleanSettings:
    s = CleanSettings(strength=strength)
    s.deess = stem_type == "vocals"
    s.gate = separated and stem_type in ("vocals", "bass")
    s.resonance = stem_type != "drums"
    return s


# ---------------------------------------------------------------- STFT helpers

def _stft(audio: np.ndarray, sr: int):
    _, _, Z = stft(audio, fs=sr, window="hann", nperseg=N_FFT, noverlap=N_FFT - HOP, boundary="even")
    return Z  # (channels, freqs, frames)


def _istft(Z: np.ndarray, sr: int, length: int) -> np.ndarray:
    _, x = istft(Z, fs=sr, window="hann", nperseg=N_FFT, noverlap=N_FFT - HOP, boundary=True)
    x = x[..., :length]
    if x.shape[-1] < length:
        x = np.pad(x, [(0, 0)] * (x.ndim - 1) + [(0, length - x.shape[-1])])
    return x.astype(np.float32)


def _freqs(sr: int) -> np.ndarray:
    return np.fft.rfftfreq(N_FFT, 1.0 / sr)


def _ramp(f: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """0 below lo, 1 above hi, smooth raised-cosine in between."""
    t = np.clip((f - lo) / max(hi - lo, 1.0), 0, 1)
    return 0.5 - 0.5 * np.cos(np.pi * t)


def _onset_strength(M: np.ndarray) -> np.ndarray:
    """Per-frame 0..1 transient strength from positive spectral flux."""
    logm = np.log1p(M * 100)
    flux = np.maximum(np.diff(logm, axis=1, prepend=logm[:, :1]), 0).sum(0)
    ref = np.percentile(flux, 95) + 1e-9
    return np.clip(flux / ref, 0, 1)


# ---------------------------------------------------------------- stages

def reduce_residue(audio: np.ndarray, sr: int, strength: float, stem_type: str = "other") -> np.ndarray:
    """Shimmer reduction. Stable partials survive a ~100 ms time-median; fast-fluctuating fizz on top
    of them does not. A Wiener-style mask removes that fluctuating part above a cutoff."""
    if strength <= 0:
        return audio
    Z = _stft(audio, sr)
    M = np.abs(Z).mean(0)
    # (a) fluctuation: energy that a ~100 ms time-median doesn't explain
    stable = median_filter(M, size=(1, 9), mode="nearest")
    resid = np.maximum(M - stable, 0)
    a = 0.5 + 3.0 * strength
    G = stable**2 / (stable**2 + a * resid**2 + 1e-12)
    # (b) on tonal stems, the haze between harmonics: a frequency-median tracks the floor under the partials
    if stem_type in ("vocals", "bass", "piano", "guitar", "synth"):
        floor_est = uniform_filter1d(median_filter(M, size=(17, 1), mode="nearest"), size=5, axis=1)
        b = 0.4 + 0.9 * strength
        G_floor = 1 - b * (floor_est / (M + 1e-12)) ** 2
        G = np.minimum(G, G_floor)
    floor = 10 ** (-(3 + 9 * strength) / 20)           # never cut more than 3..12 dB
    G = np.maximum(G, floor)
    G = median_filter(G, size=(3, 3), mode="nearest")  # avoid "musical noise" speckle

    cutoff = {"vocals": 1500, "bass": 2500, "drums": 4000}.get(stem_type, 2500)
    w = _ramp(_freqs(sr), cutoff, cutoff * 1.8)[:, None]
    protect = _onset_strength(M)[None, :] if stem_type in ("drums", "full mix", "other", "guitar", "piano") else 0
    G = 1 - w * (1 - G) * (1 - 0.8 * protect)
    return _istft(Z * G[None], sr, audio.shape[-1])


def de_ess(audio: np.ndarray, sr: int, amount: float) -> np.ndarray:
    """Reduce the 4.5–10 kHz band only in frames where it dominates the spectrum (sibilants)."""
    if amount <= 0:
        return audio
    Z = _stft(audio, sr)
    P = (np.abs(Z) ** 2).mean(0)
    f = _freqs(sr)
    band = _ramp(f, 4000, 5000) * (1 - _ramp(f, 10000, 12000))
    e_band = (P * band[:, None]).sum(0)
    e_all = P[(f > 80) & (f < 16000)].sum(0) + 1e-12
    ratio = e_band / e_all
    active = e_all > np.percentile(e_all, 40)
    typical = np.median(ratio[active]) if active.any() else np.median(ratio)
    # a frame is sibilant when its s-band share is well above this vocal's usual share
    thresh = float(np.clip(typical * (4.0 - 2.0 * amount), 0.08, 0.5))
    gain = np.where(ratio > thresh, (thresh / np.maximum(ratio, 1e-9)) ** (0.5 + amount), 1.0)
    gain = np.maximum(gain, 10 ** (-(4 + 8 * amount) / 20))
    gain = _smooth_gain(gain, attack=1, release=4)
    G = 1 - band[:, None] * (1 - gain[None, :])
    return _istft(Z * G[None], sr, audio.shape[-1])


def tame_resonances(audio: np.ndarray, sr: int, amount: float) -> np.ndarray:
    """Find narrow bands that stick out of the long-term spectrum and dip them only while they ring."""
    if amount <= 0:
        return audio
    Z = _stft(audio, sr)
    M = np.abs(Z).mean(0)
    f = _freqs(sr)
    active = M.sum(0) > np.percentile(M.sum(0), 30)
    if active.sum() < 10:
        return audio
    ltas = 20 * np.log10(M[:, active].mean(1) + 1e-9)
    smooth = median_filter(ltas, size=31, mode="nearest")
    excess = ltas - smooth
    zone = (f > 200) & (f < 12000)
    cut_db = np.where(zone, np.clip(excess - 4.0, 0, 8) * amount, 0)
    if cut_db.max() <= 0.05:
        return audio
    med = np.median(M[:, active], axis=1, keepdims=True) + 1e-9
    activity = np.clip((M / med - 1.0), 0, 1)           # only cut when the band is actually ringing
    G = 10 ** (-(cut_db[:, None] * activity) / 20)
    return _istft(Z * G[None], sr, audio.shape[-1])


def gap_gate(audio: np.ndarray, sr: int, amount: float) -> np.ndarray:
    """Downward expander: lowers quiet gaps between phrases where bleed is most audible."""
    if amount <= 0:
        return audio
    frame = int(0.01 * sr)
    mono = audio.mean(0)
    n = len(mono) // frame
    if n < 20:
        return audio
    env = np.sqrt(np.mean(mono[: n * frame].reshape(n, frame) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(env)
    loud = np.percentile(db, 90)
    thresh = max(loud - 32, np.percentile(db, 10) + 6)
    open_ = db > thresh
    hold = 15                                            # 150 ms
    open_ = uniform_filter1d(open_.astype(float), size=2 * hold + 1) > 0
    depth = 10 ** (-(6 + 12 * amount) / 20)
    g = np.where(open_, 1.0, depth)
    g = _smooth_gain(g, attack=1, release=12)
    g_full = np.interp(np.arange(len(mono)), (np.arange(n) + 0.5) * frame, g)
    return (audio * g_full[None, :]).astype(np.float32)


def reduce_hiss(audio: np.ndarray, sr: int, amount: float) -> np.ndarray:
    try:
        import noisereduce as nr
    except ImportError:
        return audio
    return nr.reduce_noise(y=audio, sr=sr, stationary=True, prop_decrease=0.3 + 0.4 * amount).astype(np.float32)


def run_vst_chain(audio: np.ndarray, sr: int, paths: list[str], log=print) -> np.ndarray:
    """Run VST3 / AU plugins you own with their default settings. Needs `pip install pedalboard`."""
    paths = [p for p in paths if p and p.strip()]
    if not paths:
        return audio
    try:
        from pedalboard import Pedalboard, load_plugin
    except ImportError:
        log("Pedalboard not installed; skipping plugins.")
        return audio
    plugins = []
    for p in paths:
        try:
            plugins.append(load_plugin(p.strip()))
        except Exception as e:  # bad path, wrong architecture, plugin needs a licence dialog...
            log(f"Could not load plugin {p}: {e}")
    if not plugins:
        return audio
    x = audio if audio.shape[0] == 2 else np.repeat(audio[:1], 2, axis=0)        # many plugins are stereo only
    try:
        y = np.asarray(Pedalboard(plugins)(x, sr), dtype=np.float32)
    except Exception as e:
        log(f"The plugins failed, so they were skipped: {e}")
        return audio
    if y.shape != x.shape or not np.all(np.isfinite(y)):
        log("The plugins returned unexpected audio, so they were skipped.")
        return audio
    return y if audio.shape[0] == 2 else y.mean(0, keepdims=True)


def tame_side_hf(audio: np.ndarray, sr: int, amount: float, split_hz: float = 7000.0) -> np.ndarray:
    """Codec residue is usually wider than the music under it. On stereo stems, turn down the side channel's
    highs in the moments where they're unusually strong next to the mid channel's highs (relative to this
    track's own typical balance), so a naturally wide mix isn't narrowed."""
    if amount <= 0 or audio.shape[0] != 2:
        return audio
    mid, side = (audio[0] + audio[1]) / 2, (audio[0] - audio[1]) / 2
    Zm, Zs = _stft(mid, sr), _stft(side, sr)
    f = _freqs(sr)
    hi = _ramp(f, split_hz * 0.8, split_hz)[:, None]
    em = (np.abs(Zm) ** 2 * hi).sum(0) + 1e-12
    es = (np.abs(Zs) ** 2 * hi).sum(0) + 1e-12
    active = em > np.percentile(em, 30)
    if active.sum() < 10:
        return audio
    ratio = es / em
    typical = np.median(ratio[active])
    excess = np.maximum(ratio / (typical + 1e-12), 1.0)                  # >1 where the side is unusually wide
    g = np.clip(excess ** (-0.5 * amount), 10 ** (-(3 + 6 * amount) / 20), 1.0)
    g = uniform_filter1d(g, max(1, int(0.05 * sr / HOP)))
    side2 = _istft(Zs * (1 - hi * (1 - g[None, :])), sr, audio.shape[-1])
    return np.stack([mid + side2, mid - side2]).astype(np.float32)


def air_recovery(dry: np.ndarray, wet: np.ndarray, sr: int, amount: float, split_hz: float = 5000.0,
                 max_db: float = 6.0) -> np.ndarray:
    """Restore part of the high-band level that cleanup removed, as a smooth gain on the wet signal's own highs.

    Measured frame by frame (dry vs wet energy above `split_hz`, ~50 ms smoothing), so it follows the music:
    where cleanup took nothing out, nothing changes. The boost never exceeds `max_db` and never lifts a band
    above its level in the dry signal."""
    if amount <= 0:
        return wet
    Zd, Zw = _stft(dry, sr), _stft(wet, sr)
    f = _freqs(sr)
    hi = _ramp(f, split_hz * 0.8, split_hz)[:, None]
    ed = ((np.abs(Zd) ** 2).mean(0) * hi).sum(0)
    ew = ((np.abs(Zw) ** 2).mean(0) * hi).sum(0)
    k = max(1, int(round(0.05 * sr / HOP)))
    ed, ew = uniform_filter1d(ed, k), uniform_filter1d(ew, k)
    lost = np.clip(ed / (ew + 1e-12), 1.0, 10 ** (max_db / 10))          # power ratio, >= 1
    g = lost ** (0.5 * amount)                                           # amplitude gain, partial restore
    G = 1 + hi * (g[None, :] - 1)
    cap = np.abs(Zd).mean(0) / (np.abs(Zw).mean(0) + 1e-12)             # never above the dry level per bin
    G = np.minimum(G, np.maximum(cap, 1.0))
    return _istft(Zw * G[None], sr, wet.shape[-1])


def _smooth_gain(g: np.ndarray, attack: int, release: int) -> np.ndarray:
    """One-pole smoothing: fast when gain drops, slow when it recovers."""
    out = np.empty_like(g, dtype=np.float64)
    a_att, a_rel = 1 / max(attack, 1), 1 / max(release, 1)
    cur = g[0]
    for i, v in enumerate(g):
        cur += (v - cur) * (a_att if v < cur else a_rel)
        out[i] = cur
    return out


# ---------------------------------------------------------------- chain

def clean(audio: np.ndarray, sr: int, stem_type: str, settings: CleanSettings, log=print,
          info: dict | None = None) -> np.ndarray:
    """Run the enabled stages. If `info` is given it receives details such as the codec rate used."""
    s = settings.strength
    x = audio
    if x.shape[-1] < 2048:                     # a few hundredths of a second: nothing to measure
        return x
    if settings.declick:
        from .declick import declick
        d: dict = {}
        x = declick(x, sr, log=log, info=d)
        if info is not None and d.get("clicks_per_pass") and d["clicks_per_pass"][0]:
            info["clicks"] = d["clicks_per_pass"][0]
    if settings.intrect:                       # de-leak, then de-artifact: the order Intrect recommends
        from . import intrect
        for name in intrect.PLUGINS:
            if name in settings.intrect and intrect.find(name):
                r = intrect.run(name, x, sr, log)
                x = r.audio
                if r.ran and info is not None:
                    info.setdefault("intrect", []).append(name)
    if settings.rvq:
        from .rvq import remove_rvq_artifacts
        r = remove_rvq_artifacts(x, sr, stem_type, s, settings.rvq_rate, log)
        x = r.audio
        if info is not None:
            info.update(rvq_rate=r.rate, rvq_detected=r.detected, rvq_before=r.before, rvq_after=r.after)
    if settings.deshimmer in ("auto", "factory"):
        from .deshimmer_engine import run as deshimmer
        x = deshimmer(x, sr, settings.deshimmer, log, info)
    if settings.restore:                       # AI restoration: noise, reverb, codec damage, lost highs
        from .restore import run_chain
        x = run_chain(x, sr, settings.restore, stem_type, settings.restore_mix, log, info)
    if settings.gate:
        x = gap_gate(x, sr, s)
    if settings.hiss:
        x = reduce_hiss(x, sr, s)
    if settings.residue:
        x = reduce_residue(x, sr, s, stem_type)
    if settings.side_hf > 0:
        x = tame_side_hf(x, sr, settings.side_hf)
    if settings.deess:
        x = de_ess(x, sr, s)
    if settings.resonance:
        x = tame_resonances(x, sr, s)
    x = run_vst_chain(x, sr, settings.vst_paths, log)
    if settings.air > 0:
        x = air_recovery(audio, x, sr, settings.air)
    return x
