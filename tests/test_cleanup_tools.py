"""Bleed removal between stems, high-frequency air recovery, wide-fizz taming, recipes, and running Intrect's
plug-ins (with a stand-in plug-in object, since the real ones are macOS / Windows only)."""

import zipfile

import numpy as np
import pytest
import soundfile as sf
from scipy.signal import butter, sosfilt

from stemforge import intrect, recipes
from stemforge.bleed import remove_bleed, same_song
from stemforge.clean import CleanSettings, air_recovery, clean, tame_side_hf
from stemforge.pipeline import JobOptions, run_job

SR = 44100
QUIET = lambda *a, **k: None


def _song(seconds=6.0, leak_db=-20.0, seed=1):
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * SR)) / SR
    f0 = np.repeat([220, 247, 262, 294], len(t) // 4 + 1)[: len(t)]
    voice = 0.3 * sum(np.sin(k * 2 * np.pi * np.cumsum(f0) / SR) / k for k in range(1, 10)) * (t % 1.0 < 0.7)
    drums = np.zeros_like(t)
    for b in np.arange(0, seconds, 0.25):
        i, m = int(b * SR), int(0.08 * SR)
        drums[i:i + m] += 0.6 * rng.standard_normal(m) * np.exp(-np.arange(m) / (0.015 * SR))
    bass = 0.3 * np.sin(2 * np.pi * np.where(t % 2 < 1, 55, 73.4) * t)
    g = 10 ** (leak_db / 20)
    return voice, drums, bass, g


def _decompose(y, parts):
    A = np.stack(parts, 1)
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    return coef


# ---------------------------------------------------------------- bleed

def test_bleed_is_removed_and_voice_kept():
    voice, drums, bass, g = _song()
    stems = {"vocals": (voice + g * drums + g * bass)[None].astype(np.float32),
             "drums": drums[None].astype(np.float32), "bass": bass[None].astype(np.float32)}
    out, report = remove_bleed(stems, SR, strength=0.5)
    c = _decompose(out["vocals"][0], [voice, drums, bass])
    assert 20 * np.log10(abs(c[1]) / g) < -6          # drum bleed down by more than 6 dB
    assert 20 * np.log10(abs(c[2]) / g) < -6          # bass bleed too
    assert c[0] > 0.75                                # the voice stays (level is matched later)
    assert report["vocals"] > -30                      # more than leftovers was removed


def test_bleed_needs_two_stems_of_one_song():
    voice, drums, *_ = _song()
    one = {"vocals": voice[None].astype(np.float32)}
    out, report = remove_bleed(one, SR)
    assert out["vocals"] is one["vocals"] and report == {"vocals": -120.0}
    assert same_song({"a": np.zeros((1, SR)), "b": np.zeros((1, SR + 100))}, SR)
    assert not same_song({"a": np.zeros((1, SR)), "b": np.zeros((1, 3 * SR))}, SR)


def test_job_removes_bleed_from_uploaded_stems(tmp_path):
    voice, drums, bass, g = _song()
    sf.write(tmp_path / "Lead Vocals.wav", (voice + g * drums).astype(np.float32), SR)
    sf.write(tmp_path / "Drums.wav", drums.astype(np.float32), SR)
    job = run_job([tmp_path / "Lead Vocals.wav", tmp_path / "Drums.wav"], tmp_path / "out",
                  JobOptions(make_midi=False, rvq=False, residue=False, resonance=False, deess="off", air=0),
                  log=QUIET)
    vocal = job.stem("Lead Vocals")
    assert any(s.startswith("bleed") for s in vocal.steps)
    y = sf.read(str(vocal.final), always_2d=True)[0][:, 0]
    c = _decompose(y[: len(voice)], [voice, drums])
    assert abs(c[1]) < 0.5 * g


# ---------------------------------------------------------------- air, wide fizz

def test_air_recovery_restores_lost_highs_but_not_beyond_dry():
    rng = np.random.default_rng(2)
    dry = (0.2 * rng.standard_normal(3 * SR))[None].astype(np.float32)
    wet = (0.5 * dry + 0.5 * sosfilt(butter(4, 4000, fs=SR, output="sos"), dry)).astype(np.float32)  # dull
    hp = lambda x: sosfilt(butter(4, 7000, "high", fs=SR, output="sos"), x[0])
    e = lambda x: float(np.mean(hp(x) ** 2))
    out = air_recovery(dry, wet, SR, 1.0)
    assert e(wet) < e(out) <= e(dry) * 1.05
    assert np.array_equal(air_recovery(dry, wet, SR, 0.0), wet)


def test_wide_fizz_is_tamed_but_centre_kept():
    rng = np.random.default_rng(3)
    t = np.arange(4 * SR) / SR
    centre = 0.3 * np.sin(2 * np.pi * 440 * t) + 0.05 * sosfilt(butter(4, 8000, "high", fs=SR, output="sos"),
                                                                 rng.standard_normal(len(t)))
    fizz = sosfilt(butter(4, 9000, "high", fs=SR, output="sos"), rng.standard_normal(len(t)))
    fizz *= 0.15 * (np.sin(2 * np.pi * 0.5 * t) > 0.6)                  # bursts of wide fizz
    x = np.stack([centre + fizz, centre - fizz]).astype(np.float32)
    y = tame_side_hf(x, SR, 1.0)
    side_in, side_out = (x[0] - x[1]) / 2, (y[0] - y[1]) / 2
    assert np.mean(side_out ** 2) < 0.6 * np.mean(side_in ** 2)
    mid_in, mid_out = (x[0] + x[1]) / 2, (y[0] + y[1]) / 2
    assert np.allclose(mid_in, mid_out, atol=1e-4)
    assert tame_side_hf(x[:1], SR, 1.0) is not None                    # mono passes through


# ---------------------------------------------------------------- recipes

def test_every_recipe_runs_and_has_a_short_name(tmp_path):
    voice, drums, *_ = _song(seconds=3.0)
    assert set(recipes.KEYS.values()) == {r.label for r in recipes.RECIPES}
    known = set(recipes.DEFAULTS)
    for r in recipes.RECIPES:
        assert set(r.settings) <= known, r.label
        assert r.advice
    o = recipes.get(recipes.KEYS["dull"]).options()
    assert o["air"] == 1.0 and o["strength"] < 0.5
    x = np.stack([voice, voice]).astype(np.float32)
    s = CleanSettings(strength=o["strength"], air=o["air"], side_hf=o["side_hf"], hiss=False)
    assert clean(x, SR, "vocals", s, log=QUIET).shape == x.shape


# ---------------------------------------------------------------- Intrect plug-ins

class FakePlugin:
    """Behaves like a Pedalboard plug-in: has parameters, processes (channels, samples)."""

    def __init__(self, mode="clean"):
        self.mode = mode
        self.offline_render_mode = False
        self.parameters = {"offline_render_mode": None, "strength": None}

    def __call__(self, x, sr):
        if self.mode == "gaps":                         # unlicensed: 50 ms of silence every 10 s
            y = x.copy()
            y[:, int(0.5 * sr):int(0.55 * sr)] = 0
            return y
        if self.mode == "same":
            return x.copy()
        return (x * 0.9).astype(np.float32)


@pytest.fixture
def installed(tmp_path, monkeypatch):
    for name in intrect.PLUGINS:
        p = tmp_path / f"{name}.vst3"
        p.mkdir()
        monkeypatch.setenv(f"STEMFORGE_{name.upper().replace('-', '_')}", str(p))
    return tmp_path


def test_intrect_runs_and_turns_on_offline_render(installed):
    x = (0.3 * np.random.default_rng(4).standard_normal((2, 2 * SR))).astype(np.float32)
    made = []
    r = intrect.run("de-artifact", x, SR, QUIET, loader=lambda p: made.append(FakePlugin()) or made[-1])
    assert r.ran and np.allclose(r.audio, x * 0.9)
    assert made[0].offline_render_mode is True
    mono = intrect.run("de-leak", x[:1], SR, QUIET, loader=lambda p: FakePlugin())
    assert mono.ran and mono.audio.shape == (1, 2 * SR)


def test_intrect_output_is_refused_when_unlicensed_or_unchanged(installed):
    x = (0.3 * np.random.default_rng(5).standard_normal((2, 2 * SR))).astype(np.float32)
    for mode, word in (("gaps", "not licensed"), ("same", "changed nothing")):
        r = intrect.run("de-artifact", x, SR, QUIET, loader=lambda p, m=mode: FakePlugin(m))
        assert not r.ran and r.audio is x and word in r.note


def test_intrect_skipped_when_not_installed(monkeypatch, tmp_path):
    for name in intrect.PLUGINS:
        monkeypatch.setenv(f"STEMFORGE_{name.upper().replace('-', '_')}", str(tmp_path / "missing"))
    monkeypatch.setattr(intrect.sys, "platform", "linux")
    assert intrect.available() == {"de-leak": None, "de-artifact": None}
    assert intrect.status() == ""


def test_intrect_order_in_the_chain(installed, monkeypatch):
    order = []

    def fake_run(name, audio, sr, log=print, loader=None):
        order.append(name)
        return intrect.IntrectResult(audio * 0.9, True, "ran")

    monkeypatch.setattr(intrect, "run", fake_run)
    x = np.zeros((2, SR), np.float32) + 0.01
    info = {}
    clean(x, SR, "vocals", CleanSettings(intrect=["de-artifact", "de-leak"], rvq=False, air=0), QUIET, info)
    assert order == ["de-leak", "de-artifact"] and info["intrect"] == ["de-leak", "de-artifact"]


def test_unrelated_stems_are_left_alone():
    t = np.arange(6 * SR) / SR
    flute = (0.3 * np.sin(2 * np.pi * 880 * t) * (np.sin(2 * np.pi * 0.37 * t) > 0)).astype(np.float32)
    bass = (0.3 * np.sin(2 * np.pi * 55 * t) * (np.sin(2 * np.pi * 0.21 * t + 1) > 0)).astype(np.float32)
    out, report = remove_bleed({"flute": flute[None], "bass": bass[None]}, SR, strength=0.5)
    assert np.corrcoef(out["bass"][0], bass)[0, 1] > 0.999
    assert np.corrcoef(out["flute"][0], flute)[0, 1] > 0.999
    assert all(v < -30 for v in report.values())
