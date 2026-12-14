"""AI codec (RVQ) artifact removal, on a synthetic damage model adapted from RVQ Artifact Remover's
own test: frozen quantization noise in 4-8 kHz plus 75 Hz frame-rate modulation of 10-16 kHz noise."""

import librosa
import numpy as np
import soundfile as sf
from scipy import signal as sps

from stemforge.clean import CleanSettings, clean
from stemforge.pipeline import JobOptions, run_job
from stemforge.rvq import detect_rate, remove_rvq_artifacts

SR = 44100


def _damaged(seconds=10.0, seed=7):
    rng = np.random.default_rng(seed)
    t = np.arange(int(SR * seconds)) / SR
    y = sum(a * np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28))
            for f, a in [(110, 0.3), (220, 0.25), (277, 0.2), (330, 0.2), (440, 0.15)])
    for hit in np.arange(0.5, seconds - 0.5, 1.0):
        i, n = int(hit * SR), int(0.15 * SR)
        y[i:i + n] += 0.4 * rng.standard_normal(n) * np.exp(-np.arange(n) / (0.02 * SR))

    n_fft, hop = 4096, 1024
    freqs = librosa.fft_frequencies(sr=SR, n_fft=n_fft)
    raw = librosa.stft(rng.standard_normal(len(y)), n_fft=n_fft, hop_length=hop)
    S = np.median(np.abs(raw), axis=1, keepdims=True) * np.exp(1j * np.angle(raw))
    S[~((freqs >= 4000) & (freqs <= 8000))] = 0
    frozen = librosa.istft(S, hop_length=hop, length=len(y))
    frozen *= 0.10 / np.max(np.abs(frozen))

    hf = sps.sosfilt(sps.butter(4, [10000, 16000], btype="bandpass", fs=SR, output="sos"),
                     rng.standard_normal(len(y)))
    comb = hf * (1 + 0.6 * np.sin(2 * np.pi * 75.0 * t))
    comb *= 0.10 / np.max(np.abs(comb))

    out = y + frozen + comb
    return (0.9 * out / np.max(np.abs(out))).astype(np.float32)


def test_detects_encodec_rate():
    rate, detected = detect_rate(_damaged(seed=9), SR)
    assert detected and abs(rate - 75.0) <= 2.6


def test_falls_back_to_default_rate_on_clean_audio():
    t = np.arange(4 * SR) / SR
    rate, detected = detect_rate((0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), SR)
    assert (rate, detected) == (75.0, False)


def test_removes_buzz_and_frozen_noise():
    x = np.stack([_damaged()] * 2)
    r = remove_rvq_artifacts(x, SR, "full mix", 0.8, log=lambda m: None)
    assert r.audio.shape == x.shape and r.audio.dtype == np.float32
    assert np.all(np.isfinite(r.audio)) and np.max(np.abs(r.audio)) <= 1.0
    assert r.after["comb_score"] < r.before["comb_score"]
    assert r.after["frozen_band_pct"] < r.before["frozen_band_pct"]
    ratio = np.sqrt(np.mean(r.audio ** 2) / np.mean(x ** 2))
    assert 0.5 < ratio < 2.0


def test_clean_chain_runs_rvq_first_and_reports_it():
    x = np.stack([_damaged(seconds=4.0)])
    info = {}
    y = clean(x, SR, "vocals", CleanSettings(strength=0.5, rvq=True), log=lambda m: None, info=info)
    assert y.shape == x.shape
    assert info["rvq_rate"] > 0 and "rvq_before" in info

    info_off = {}
    clean(x, SR, "vocals", CleanSettings(strength=0.5, rvq=False), log=lambda m: None, info=info_off)
    assert info_off == {}


def test_job_report_has_rvq_table(tmp_path):
    p = tmp_path / "Lead Vocals.wav"
    sf.write(p, _damaged(seconds=4.0), SR)
    res = run_job([p], tmp_path / "out", JobOptions(strength=0.5, make_midi=False), log=lambda m: None)
    assert "AI codec artifacts (RVQ)" in res.report_md
    assert any(s.startswith("codec artifacts") for s in res.stems[0].steps)
