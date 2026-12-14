"""A/B lab: the measurements must read correctly on cases with a known answer, and a lab run must produce the
tables, listening copies and files."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from scipy import signal

from stemforge.lab import available_configs, match_references, run_lab
from stemforge.lab.measure import loudness_lufs, measure, true_peak_dbtp

SR = 44100
ROOT = Path(__file__).resolve().parent.parent
QUIET = lambda *a, **k: None


@pytest.fixture(scope="module")
def noise():
    return np.random.default_rng(20261009).normal(0, 0.12, (2, SR * 3))


def test_known_cases(noise):
    x = noise
    assert measure(x, x, SR)["change_db"] == -300.0                                       # bypass
    g = measure(x, x * 0.5, SR)
    assert g["change_db"] == -300.0 and abs(g["gain_fit_db"] - 6.0206) < 1e-3              # a gain is not a change
    assert abs(g["loudness_change_lu"] + 6.0206) < 0.01
    d = measure(x, np.pad(x, ((0, 0), (137, 0)))[:, : x.shape[1]], SR)
    assert d["lag_samples"] == 137 and d["change_db"] < -200                               # a delay is not a change
    eq = measure(x, signal.sosfilt(signal.butter(2, 5000, fs=SR, output="sos"), x, axis=-1), SR)
    # the one gain fit lifts everything a little, so judge the EQ by the gap between bands
    assert eq["band_change_db"][0] - eq["band_change_db"][4] > 15 and abs(eq["band_change_db"][0] - eq["gain_fit_db"]) < 0.5
    clip = measure(x, np.clip(x * 20, -1, 1), SR)
    assert clip["clipped_samples"] > 0 and clip["true_peak_dbtp"] >= 0


def test_loudness_matches_ffmpeg_style_meter():
    t = np.arange(SR * 5) / SR
    sine = np.stack([0.2 * np.sin(2 * np.pi * 1000 * t)] * 2)
    # BS.1770: a 1 kHz sine at amplitude A in both channels reads 20*log10(A) - 0.691 + 3.01 + (K-weighting ≈ +0.69)
    assert abs(loudness_lufs(sine, SR) - (-13.97)) < 0.05
    assert loudness_lufs(np.zeros((2, SR * 2)), SR) is None
    assert abs(true_peak_dbtp(sine) - 20 * np.log10(0.2)) < 0.1


def test_reference_error_and_lsd(noise):
    ref = noise
    damaged = ref + 0.05 * np.random.default_rng(1).standard_normal(ref.shape)
    better = ref + 0.01 * np.random.default_rng(2).standard_normal(ref.shape)
    q = measure(damaged, better, SR, reference=ref)["reference"]
    assert q["output_error_db"] < q["input_error_db"] and q["output_lsd_db"] < q["input_lsd_db"]


def test_reference_matching_by_name():
    m = match_references([Path("in/piano_mp3.wav"), Path("in/Song.flac")], ["r/Piano Original.wav", "r/x.wav"])
    assert m == {"piano_mp3": Path("r/Piano Original.wav")}


def test_lab_run(tmp_path):
    from test_rvq import _damaged
    t = np.arange(SR * 8) / SR
    clean = (0.3 * np.sin(2 * np.pi * 330 * t) + 0.02 * np.random.default_rng(3).standard_normal(len(t)))
    sf.write(tmp_path / "suno_like.wav", np.stack([_damaged(8.0)] * 2).T, SR)
    sf.write(tmp_path / "tone_original.wav", np.stack([clean] * 2).T, SR, subtype="PCM_24")
    sf.write(tmp_path / "tone_mp3.wav", np.stack([clean + 0.01 * np.sin(2 * np.pi * 7000 * t)] * 2).T, SR)
    keys = ["bypass", "shelf", "rvq", "recipe:default"]
    res = run_lab([tmp_path / "suno_like.wav", tmp_path / "tone_mp3.wav"], keys, tmp_path / "out",
                  references={"tone_mp3": tmp_path / "tone_original.wav"}, max_seconds=8, log=QUIET)
    summ = {s["config"]: s for s in res.summary()}
    assert summ["Bypass (control)"]["median_change_db"] == -300.0
    assert -45 < summ["−3 dB high shelf (control)"]["median_change_db"] < -15
    assert all(s["inputs"] == 2 for s in summ.values())
    report = (res.out_dir / "REPORT.md").read_text()
    for part in ("Change per configuration", "Median energy change by band", "Against a clean original",
                 "Listening copies", "doesn't tell you"):
        assert part in report
    data = json.loads((res.out_dir / "results.json").read_text())
    assert len(data["rows"]) == 8 and (res.out_dir / "results.csv").exists()
    # listening copies: one per version incl. the original, all at the same loudness
    copies = sorted((res.out_dir / "listen" / "suno_like").glob("*.flac"))
    assert len(copies) == 5
    levels = [loudness_lufs(sf.read(str(c), always_2d=True)[0], SR) for c in copies]
    assert max(levels) - min(levels) < 0.1


def test_configs_include_controls_and_recipes():
    keys = {c.key for c in available_configs(["/some/Plug.vst3"])}
    assert {"bypass", "shelf", "rvq", "recipe:default", "recipe:mp3", "plugin:Plug"} <= keys


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_loudness_agrees_with_ffmpeg(tmp_path, noise):
    import re
    sf.write(tmp_path / "n.wav", noise.T, SR, subtype="FLOAT")
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(tmp_path / "n.wav"), "-af",
                        "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    summary = p.stderr.rsplit("Summary:", 1)[-1]
    assert abs(float(re.search(r"I:\s*([-\d.]+)", summary)[1]) - loudness_lufs(noise, SR)) < 0.1


def test_cli_compare(tmp_path):
    from test_rvq import _damaged
    sf.write(tmp_path / "x.wav", np.stack([_damaged(6.0)] * 2).T, SR)
    r = subprocess.run([sys.executable, str(ROOT / "cli.py"), "x.wav", "--compare", "--configs", "bypass,shelf",
                        "--out", "lab"], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "Bypass (control)" in r.stdout and list((tmp_path / "lab").glob("ab_lab_*/REPORT.md"))
