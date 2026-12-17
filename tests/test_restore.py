"""AI restoration chain: order, stem filtering, mixing, the rebuilt-highs blend, and the separate-process runner
protocol (with a stand-in runner, since the real tools download large models)."""

import sys
import textwrap

import numpy as np
import pytest

from stemforge import restore
from stemforge.clean import CleanSettings, clean

SR = 44100


def tone(seconds=2.0, f=440.0, ch=2):
    t = np.arange(int(SR * seconds)) / SR
    return np.tile(0.3 * np.sin(2 * np.pi * f * t), (ch, 1)).astype(np.float32)


@pytest.fixture
def fake_engines(tmp_path, monkeypatch):
    """Every own-environment engine 'installed', running a stand-in runner that halves the audio."""
    runners = tmp_path / "runners"
    runners.mkdir()
    body = textwrap.dedent("""
        import sys, soundfile as sf
        x, sr = sf.read(sys.argv[1], dtype="float32", always_2d=True)
        sf.write(sys.argv[2], x * 0.5, sr, subtype="FLOAT")
    """)
    for k in restore.ENGINES:
        (runners / f"{k}.py").write_text(body)
    (tmp_path / "engines" / "apollo" / "repo").mkdir(parents=True)
    monkeypatch.setattr(restore, "RUNNERS", runners)
    monkeypatch.setattr(restore, "engines_dir", lambda: tmp_path / "engines")
    monkeypatch.setattr(restore, "env_python", lambda key: sys.executable)
    return runners


def test_registry_is_consistent():
    orders = [e.order for e in restore.ENGINES.values()]
    assert len(set(orders)) == len(orders)
    for e in restore.ENGINES.values():
        assert e.install, e.key
        assert bool(e.model) == bool(e.keep)
        if e.own_env:
            assert (restore.RUNNERS / f"{e.key}.py").is_file(), e.key


def test_external_runner_and_mix(fake_engines):
    x = tone()
    y = restore.run("apollo", x, SR, mix=1.0, log=lambda m: None)
    assert np.allclose(y, x * 0.5, atol=1e-5)
    y = restore.run("apollo", x, SR, mix=0.5, log=lambda m: None)
    assert np.allclose(y, x * 0.75, atol=1e-5)
    assert restore.run("apollo", x, SR, mix=0.0) is x


def test_chain_skips_vocal_tools_on_other_stems(fake_engines):
    x = tone()
    info, logs = {}, []
    y = restore.run_chain(x, SR, ["voicefixer", "apollo"], "drums", 1.0, logs.append, info)
    assert info["restore"] == ["Apollo codec repair (music)"]
    assert np.allclose(y, x * 0.5, atol=1e-5)
    info = {}
    restore.run_chain(x, SR, ["apollo", "voicefixer"], "vocals", 1.0, logs.append, info)
    assert info["restore"] == ["VoiceFixer vocal restore", "Apollo codec repair (music)"][::-1] or \
        info["restore"] == ["Apollo codec repair (music)", "VoiceFixer vocal restore"]
    assert info["restore"][0].startswith("Apollo")      # chain order: codec repair (30) before vocal restore (31)


def test_failing_runner_leaves_audio_alone(fake_engines):
    (fake_engines / "apollo.py").write_text("import sys; print('boom', file=sys.stderr); sys.exit(3)")
    logs = []
    x = tone()
    assert restore.run("apollo", x, SR, 1.0, logs.append) is x
    assert any("boom" in m for m in logs)


def test_not_installed_is_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(restore, "engines_dir", lambda: tmp_path / "none")
    logs = []
    x = tone()
    assert restore.run_chain(x, SR, ["audiosr"], "vocals", 1.0, logs.append) is x
    assert "install_extras.py --only audiosr" in logs[0]


def test_add_highs_keeps_lows_and_fills_the_top():
    from scipy.signal import butter, sosfiltfilt
    rng = np.random.default_rng(0)
    full = rng.standard_normal((2, SR * 2)).astype(np.float32) * 0.1
    dull = sosfiltfilt(butter(10, 12000, fs=SR, output="sos"), full, axis=-1).astype(np.float32)
    assert 10000 < restore.cutoff_hz(dull, SR) < 15000
    out = restore.add_highs(dull, full, SR, 1.0)
    lows = butter(8, 8000, fs=SR, output="sos")
    assert np.allclose(sosfiltfilt(lows, out, axis=-1), sosfiltfilt(lows, dull, axis=-1), atol=2e-3)
    top = butter(8, 16000, btype="high", fs=SR, output="sos")
    assert np.std(sosfiltfilt(top, out, axis=-1)) > 5 * np.std(sosfiltfilt(top, dull, axis=-1))
    assert restore.add_highs(full, full, SR, 1.0) is full            # nothing missing: unchanged


def test_clean_runs_restoration(fake_engines):
    s = CleanSettings(declick=False, rvq=False, residue=False, resonance=False, air=0, restore=["apollo"],
                      restore_mix=1.0)
    info = {}
    y = clean(tone(), SR, "other", s, lambda m: None, info)
    assert info["restore"] == ["Apollo codec repair (music)"]
    assert np.sqrt(np.mean(y ** 2)) < 0.6 * np.sqrt(np.mean(tone() ** 2))


@pytest.mark.skipif(not restore.available("noisereduce"), reason="noisereduce not installed")
def test_noisereduce_learns_from_gaps():
    rng = np.random.default_rng(1)
    clean_part = tone(4)
    clean_part[:, : SR] = 0                       # a second of silence at the start: the gap to learn from
    clean_part[:, 3 * SR:] = 0
    x = (clean_part + 0.03 * rng.standard_normal((2, SR * 4))).astype(np.float32)
    y = restore.run("noisereduce", x, SR, 1.0, print)
    gap, mid = slice(0, SR), slice(int(1.5 * SR), int(2.5 * SR))
    assert np.std(y[:, gap]) < 0.4 * np.std(x[:, gap])                  # noise in the gaps: down > 8 dB
    assert np.corrcoef(y[0, mid], clean_part[0, mid])[0, 1] > 0.99      # the note keeps its shape
    assert np.std(y[:, mid]) > 0.7 * np.std(clean_part[:, mid])         # and most of its level


@pytest.mark.skipif(not restore.available("noisereduce"), reason="noisereduce not installed")
def test_noisereduce_skips_without_gaps():
    logs = []
    x = tone(3)
    assert restore.run("noisereduce", x, SR, 1.0, logs.append) is x
    assert "no quiet gaps" in logs[0]
