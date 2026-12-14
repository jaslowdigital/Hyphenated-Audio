"""End-to-end test on synthetic audio. Run:  python -m pytest -q"""

import zipfile
from pathlib import Path

import numpy as np
import pretty_midi
import soundfile as sf

from stemforge.clean import de_ess, reduce_residue
from stemforge.ingest import collect_inputs, guess_stem_type
from stemforge.pipeline import JobOptions, run_job

SR = 44100


def _vocal(seconds=4.0, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(SR * seconds)) / SR
    notes = [220.0, 246.9, 261.6, 293.7]
    f0 = np.repeat(notes, len(t) // len(notes) + 1)[: len(t)] * (1 + 0.004 * np.sin(2 * np.pi * 5 * t))
    phase = 2 * np.pi * np.cumsum(f0) / SR
    env = (np.sin(np.pi * (t % 1.0)) ** 0.5) * (t % 1.0 < 0.85)
    voice = sum(np.sin(k * phase) / k for k in range(1, 12)) * env * 0.25
    # "shimmer": fast-fluctuating high-band noise that follows the voice
    fizz = rng.standard_normal(len(t))
    fizz = np.diff(np.diff(fizz, prepend=0), prepend=0) * 0.03 * env * (1 + np.sin(2 * np.pi * 37 * t))
    return (voice + fizz).astype(np.float32), voice.astype(np.float32)


def _drums(seconds=4.0):
    x = np.zeros(int(SR * seconds), np.float32)
    rng = np.random.default_rng(1)
    for beat in range(int(seconds * 2)):
        i = int(beat * 0.5 * SR)
        n = np.arange(int(0.15 * SR))
        if beat % 2 == 0:
            x[i:i + len(n)] += 0.8 * np.sin(2 * np.pi * 55 * n / SR) * np.exp(-n / (0.04 * SR))
        else:
            x[i:i + len(n)] += 0.5 * rng.standard_normal(len(n)) * np.exp(-n / (0.03 * SR))
        h = int(i + 0.25 * SR)
        m = np.arange(int(0.03 * SR))
        if h + len(m) < len(x):
            hat = np.diff(rng.standard_normal(len(m) + 1)) * 0.15 * np.exp(-m / (0.005 * SR))
            x[h:h + len(m)] += hat
    return x


def _bass(seconds=4.0):
    t = np.arange(int(SR * seconds)) / SR
    f = np.where(t % 2 < 1, 55.0, 73.4)
    return (0.4 * np.sin(2 * np.pi * np.cumsum(f) / SR) * (t % 1.0 < 0.9)).astype(np.float32)


def test_guess_stem_type():
    assert guess_stem_type("Lead Vocals") == "vocals"
    assert guess_stem_type("bass drum") == "drums"
    assert guess_stem_type("Bassline_final") == "bass"
    assert guess_stem_type("my song (Suno)") == "full mix"
    assert guess_stem_type("bottom_layer") == "other"


def test_residue_reduces_fizz_but_keeps_voice():
    noisy, clean_voice = _vocal()
    x = np.stack([noisy, noisy])
    y = reduce_residue(x, SR, 0.7, "vocals")[0]
    err_before = np.mean((noisy - clean_voice) ** 2)
    err_after = np.mean((y - clean_voice) ** 2)
    assert err_after < err_before * 0.8
    assert np.corrcoef(y, clean_voice)[0, 1] > 0.95


def test_deess_only_touches_sibilants():
    t = np.arange(SR) / SR
    tone = 0.3 * np.sin(2 * np.pi * 300 * t)
    from scipy.signal import butter, sosfilt
    sos = butter(4, [5000, 9000], btype="band", fs=SR, output="sos")
    hiss = sosfilt(sos, np.random.default_rng(2).standard_normal(SR)) * 0.5 * ((t > 0.4) & (t < 0.5))
    x = np.stack([(tone + hiss).astype(np.float32)])
    y = de_ess(x, SR, 0.7)[0]
    burst = (t > 0.42) & (t < 0.48)
    calm = (t > 0.1) & (t < 0.3)
    assert np.std(y[burst]) < np.std(x[0][burst]) * 0.85
    assert abs(np.std(y[calm]) - np.std(x[0][calm])) < 0.01


def test_zip_and_full_job(tmp_path: Path):
    stems = {"Lead Vocals.wav": _vocal()[0], "Drums.flac": _drums(), "Bass.wav": _bass()}
    zpath = tmp_path / "stems.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        for name, audio in stems.items():
            p = tmp_path / name
            sf.write(p, audio, SR)
            zf.write(p, f"My Song/{name}")
        zf.writestr("../../evil.wav", b"nope")          # zip-slip attempt must be ignored
        zf.writestr("__MACOSX/._junk.wav", b"junk")

    found = collect_inputs([zpath], tmp_path / "work")
    assert sorted(f.stem_type for f in found) == ["bass", "drums", "vocals"]

    res = run_job([zpath], tmp_path / "out", JobOptions(strength=0.5), log=print)
    names = {r.stem_type: r for r in res.stems}
    assert set(names) == {"vocals", "drums", "bass"}
    for r in res.stems:
        assert r.cleaned.exists() and r.removed.exists()
    drums = pretty_midi.PrettyMIDI(str(names["drums"].midi))
    pitches = {n.pitch for n in drums.instruments[0].notes}
    assert {36, 38} <= pitches
    assert res.zip_path.exists()
    assert "REPORT.md" in zipfile.ZipFile(res.zip_path).namelist()
