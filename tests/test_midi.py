"""MIDI features: guitar body knocks, instrument patches from stem names, vocals as audio only, the drum2midi
engine (with a stand-in drum2midi so no PyTorch is needed), and the --midi-only command."""

import os
import subprocess
import sys
import textwrap
import zipfile
from pathlib import Path

import numpy as np
import pretty_midi
import pytest
import soundfile as sf

from stemforge import drum2midi_engine
from stemforge.knocks import detect_knocks, fix_knock_notes, knock_audio
from stemforge.pipeline import JobOptions, run_job
from stemforge.transcribe import basic_pitch_available, gm_program

SR = 44100
ROOT = Path(__file__).resolve().parent.parent
QUIET = lambda *a, **k: None
KNOCKS = [1.0, 2.0, 3.0, 4.25, 5.5, 6.5]
NOTES = [(196, 0.5), (247, 1.5), (294, 2.5), (392, 3.5), (330, 5.0), (262, 6.0)]


def _guitar(knocks=True, strums=False, seconds=8.0, seed=3):
    """Plucked notes that ring over each other, optional body knocks between them, optional strums."""
    rng = np.random.default_rng(seed)
    n = int(SR * seconds)
    y = np.zeros(n)

    def pluck(f, t0, length=2.6, amp=0.35):
        i = int(t0 * SR)
        m = min(int(length * SR), n - i)
        t = np.arange(m) / SR
        s = sum(np.sin(2 * np.pi * f * k * t) * np.exp(-t * (2.5 + 1.5 * k)) / k for k in range(1, 9))
        y[i:i + m] += amp * s * np.minimum(1, t / 0.004)

    for f, t0 in NOTES:
        pluck(f, t0)
    if knocks:
        for t0 in KNOCKS:
            i, m = int(t0 * SR), int(0.12 * SR)
            t = np.arange(m) / SR
            body = np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.018) + 0.6 * np.sin(2 * np.pi * 310 * t + 1) * np.exp(-t / 0.012)
            y[i:i + m] += rng.uniform(0.15, 0.45) * (body + 0.5 * rng.standard_normal(m) * np.exp(-t / 0.006))
    if strums:
        for t0 in (1.0, 2.0, 6.5):
            for j, f in enumerate((82, 110, 147, 196, 247, 330)):
                pluck(f, t0 + j * 0.008, 1.5, 0.15)
            i, m = int(t0 * SR), int(0.02 * SR)
            y[i:i + m] += rng.standard_normal(m) * 0.05 * np.exp(-np.arange(m) / (0.003 * SR))
    y /= np.abs(y).max() * 1.1
    return np.stack([y, y]).astype(np.float32)


# ---------------------------------------------------------------- knocks

def test_finds_knocks_between_ringing_notes():
    found = detect_knocks(_guitar(), SR)
    assert len(found) == len(KNOCKS)
    assert all(np.min(np.abs(found - t)) < 0.04 for t in KNOCKS)


def test_strums_and_steady_tones_are_not_knocks():
    assert len(detect_knocks(_guitar(knocks=False, strums=True), SR)) == 0
    t = np.arange(4 * SR) / SR
    assert len(detect_knocks((0.2 * np.sin(2 * np.pi * 330 * t))[None].astype(np.float32), SR)) == 0


def test_knock_notes_are_rejoined_or_dropped():
    N = pretty_midi.Note
    notes = [N(90, 55, 0.50, 1.00), N(88, 55, 1.00, 1.40),    # ringing note cut by the knock at 1.0
             N(35, 54, 2.00, 2.08),                            # stray quiet blip at a knock
             N(95, 62, 2.50, 3.20),                            # real note
             N(100, 67, 4.25, 5.00)]                           # long, loud note that lands on a knock: keep
    out, joined, dropped = fix_knock_notes(notes, np.array([1.0, 2.0, 4.25]))
    assert (joined, dropped) == (1, 1)
    assert [(n.pitch, n.start, n.end) for n in out] == [(55, 0.5, 1.4), (62, 2.5, 3.2), (67, 4.25, 5.0)]


def test_knock_audio_is_only_around_the_knocks():
    x = _guitar()
    k = knock_audio(x, SR, np.array(KNOCKS))
    assert k.shape == x.shape
    quiet = slice(int(3.3 * SR), int(4.1 * SR))       # between knocks
    hit = slice(int(4.25 * SR), int(4.35 * SR))
    assert np.abs(k[:, hit]).max() > 10 * (np.abs(k[:, quiet]).max() + 1e-6)


@pytest.mark.skipif(not basic_pitch_available(), reason="Basic Pitch not installed")
def test_guitar_job_keeps_knocks_out_of_midi(tmp_path):
    sf.write(tmp_path / "Acoustic Guitar.wav", _guitar().T, SR)
    job = run_job([tmp_path / "Acoustic Guitar.wav"], tmp_path / "out",
                  JobOptions(clean_audio=False, split_mixes=False, output_format="flac"), log=QUIET)
    names = [r.name for r in job.stems]
    assert names == ["Acoustic Guitar", "Acoustic Guitar knocks"]
    midi = pretty_midi.PrettyMIDI(str(job.stems[0].midi)).instruments[0]
    assert midi.program == 25                                     # steel-string acoustic, from the name
    starts = np.array([n.start for n in midi.notes])
    assert all(np.min(np.abs(starts - t)) > 0.06 for t in KNOCKS), "a knock became a note"
    long_starts = [n.start for n in midi.notes if n.end - n.start > 0.3]
    assert all(any(abs(s - t) < 0.06 for s in long_starts) for _, t in NOTES), "a real note went missing"
    assert "Acoustic Guitar knocks.flac" in zipfile.ZipFile(job.stems_zip).namelist()


# ---------------------------------------------------------------- patches, vocals

def test_patch_from_stem_name():
    assert gm_program("Upright Bass", "bass") == 32
    assert gm_program("double_bass_take2", "bass") == 32
    assert gm_program("Bass", "bass") == 33
    assert gm_program("Nylon Guitar", "guitar") == 24
    assert gm_program("Acoustic Gtr", "guitar") == 25
    assert gm_program("Guitar", "guitar") == 25


def test_vocals_can_stay_audio_only(tmp_path):
    t = np.arange(3 * SR) / SR
    sf.write(tmp_path / "Lead Vocals.wav", (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), SR)
    job = run_job([tmp_path / "Lead Vocals.wav"], tmp_path / "out",
                  JobOptions(clean_audio=False, midi_vocals=False), log=QUIET)
    assert job.stems[0].midi is None and job.stems[0].final.exists()


# ---------------------------------------------------------------- drum2midi

def _drums(seconds=4.0):
    x = np.zeros(int(SR * seconds), np.float32)
    for beat in range(int(seconds * 2)):
        i, m = int(beat * 0.5 * SR), int(0.1 * SR)
        x[i:i + m] += 0.8 * np.sin(2 * np.pi * 55 * np.arange(m) / SR) * np.exp(-np.arange(m) / (0.03 * SR))
    return x


@pytest.fixture
def fake_drum2midi(tmp_path, monkeypatch):
    """A drum2midi folder whose script writes one ride hit and records its arguments."""
    if sys.platform == "win32":
        pytest.skip("the stand-in uses a shell wrapper")
    d = tmp_path / "drum2midi"
    (d / ".venv" / "bin").mkdir(parents=True)
    py = d / ".venv" / "bin" / "python"           # a wrapper, so the test interpreter's packages are used
    py.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    py.chmod(0o755)
    (d / "drum2midi.py").write_text(textwrap.dedent("""
        import sys, pretty_midi
        args = sys.argv[1:]
        open("args.txt", "w").write(" ".join(args))
        pm = pretty_midi.PrettyMIDI()
        inst = pretty_midi.Instrument(0, is_drum=True)
        inst.notes.append(pretty_midi.Note(100, 51, 0.5, 0.56))
        pm.instruments.append(inst)
        pm.write(args[args.index("-o") + 1])
    """))
    monkeypatch.setenv("STEMFORGE_DRUM2MIDI", str(d))
    return d


def test_drum2midi_is_used_when_installed(tmp_path, fake_drum2midi):
    assert drum2midi_engine.available()
    sf.write(tmp_path / "Drums.wav", _drums(), SR)
    job = run_job([tmp_path / "Drums.wav"], tmp_path / "out", JobOptions(clean_audio=False), log=QUIET)
    pitches = {n.pitch for n in pretty_midi.PrettyMIDI(str(job.stems[0].midi)).instruments[0].notes}
    assert pitches == {51}
    assert "--tempo" in (fake_drum2midi / "args.txt").read_text()


def test_builtin_drums_when_asked_or_missing(tmp_path, monkeypatch, fake_drum2midi):
    sf.write(tmp_path / "Drums.wav", _drums(), SR)
    job = run_job([tmp_path / "Drums.wav"], tmp_path / "a", JobOptions(clean_audio=False, drum_engine="builtin"),
                  log=QUIET)
    assert 36 in {n.pitch for n in pretty_midi.PrettyMIDI(str(job.stems[0].midi)).instruments[0].notes}
    monkeypatch.setenv("STEMFORGE_DRUM2MIDI", str(tmp_path / "nowhere"))
    monkeypatch.setattr(drum2midi_engine, "ROOT", tmp_path / "elsewhere")
    assert not drum2midi_engine.available()
    job = run_job([tmp_path / "Drums.wav"], tmp_path / "b", JobOptions(clean_audio=False), log=QUIET)
    assert job.stems[0].midi is not None


def test_cli_midi_only(tmp_path):
    sf.write(tmp_path / "Drums.wav", _drums(), SR)
    env = dict(os.environ, STEMFORGE_DRUM2MIDI=str(tmp_path / "none"))
    r = subprocess.run([sys.executable, str(ROOT / "cli.py"), "Drums.wav", "--midi-only", "--drums", "builtin",
                        "--out", "work"], cwd=tmp_path, capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "midi" / "Drums.mid").exists()
