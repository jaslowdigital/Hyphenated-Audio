"""Suno click remover (vendored from suno-declicker): finds clicks shaped like Suno v5.5's, repairs them, leaves
clean audio alone, and reports them in jobs and in the AI Detector."""

import numpy as np
import soundfile as sf

from stemforge import declick as d
from stemforge.detect import detect
from stemforge.pipeline import JobOptions, run_job

SR = 44100
TIMES = [1.13, 2.71, 3.37, 4.9, 7.44]


def _click():
    pulse = np.roll(np.fft.irfft(d.SUNO_CLICK_FINGERPRINT, n=256), 128)
    w = np.zeros(256)
    w[123:134] = np.hanning(11)
    c = (pulse * w)[123:134]
    return c / np.abs(c).max()


def _music(seconds=10.0):
    from test_midi import _guitar
    t = np.arange(int(seconds * SR)) / SR
    m = _guitar(knocks=False, seconds=seconds)[0] * 0.5 + 0.1 * np.sin(2 * np.pi * 220 * t) * (t % 1 < 0.7)
    return np.stack([m, m]).astype(np.float32)


def _with_clicks(x):
    y = x.copy()
    for t in TIMES:
        i = int(t * SR)
        y[:, i:i + 11] += 0.6 * _click()
    return y


def test_finds_and_repairs_clicks():
    x = _music()
    y = _with_clicks(x)
    found = [c[0] / SR for c in d.detect_clicks(y.T, SR)]
    assert len(found) >= 4 and all(min(abs(f - t) for t in TIMES) < 0.01 for f in found)
    info = {}
    out = d.declick(y, SR, info=info, log=lambda *a: None)
    assert info["clicks_per_pass"][0] == len(found)
    rms = lambda a: np.sqrt(np.mean(a ** 2))
    assert rms(out - x) < 0.5 * rms(y - x)
    assert out.shape == y.shape and out.dtype == np.float32


def test_clean_audio_is_untouched():
    x = _music()
    assert d.declick(x, SR, log=lambda *a: None) is x


def test_job_reports_clicks_and_detector_votes(tmp_path):
    y = _with_clicks(_music())
    sf.write(tmp_path / "Song.wav", y.T, SR)
    job = run_job([tmp_path / "Song.wav"], tmp_path / "out",
                  JobOptions(split_mixes=False, make_midi=False, rvq=False, residue=False, resonance=False,
                             air=0, bleed=False), log=lambda *a: None)
    assert any(s.startswith("Suno clicks (") for s in job.stems[0].steps)
    e = detect(audio=y, sr=SR, engines=["clicks"], log=lambda *a: None).engines[0]
    assert e.status == "ok" and e.p_ai >= 0.8 and e.weight > 0
    none = detect(audio=_music(), sr=SR, engines=["clicks"], log=lambda *a: None).engines[0]
    assert none.p_ai is None and none.weight == 0
