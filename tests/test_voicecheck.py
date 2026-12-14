"""Voice check (synthetic-voice detector). The real weights aren't in the repository, so these tests run the
vendored model with random weights: they check the plumbing (resampling, 4 s pieces, averaging, the report),
not the detector's accuracy."""

import importlib.util

import numpy as np
import pytest
import soundfile as sf

from stemforge import voicecheck
from stemforge.pipeline import JobOptions, run_job

SR = 44100
needs_torch = pytest.mark.skipif(importlib.util.find_spec("torch") is None, reason="PyTorch not installed")


def _voice(seconds):
    t = np.arange(int(seconds * SR)) / SR
    return (0.3 * np.sin(2 * np.pi * 220 * t) * (1 + 0.3 * np.sin(2 * np.pi * 3 * t))).astype(np.float32)


def test_pieces_follow_eval_py():
    pieces, w = voicecheck._segments(np.ones(24000 * 9, np.float32) * 0.1)      # 9 s -> 4 + 4 + 1
    assert [len(p) for p in pieces] == [96000, 96000, 96000] and len(w) == 3
    pieces, _ = voicecheck._segments(np.ones(24000 * 2, np.float32) * 0.1)      # short: repeated to 4 s
    assert len(pieces) == 1 and len(pieces[0]) == 96000
    quiet = np.concatenate([np.ones(96000) * 0.2, np.zeros(96000)]).astype(np.float32)
    assert len(voicecheck._segments(quiet)[0]) == 1                             # silence skipped


def test_unavailable_without_weights(monkeypatch, tmp_path):
    monkeypatch.setenv("STEMFORGE_VOICE_MODEL", str(tmp_path / "missing.pth"))
    monkeypatch.setattr(voicecheck, "ROOT", tmp_path)
    assert voicecheck.weights_path() is None and not voicecheck.available()
    assert voicecheck.check(_voice(2)[None], SR) is None


@needs_torch
def test_check_runs_the_model():
    import torch
    torch.manual_seed(0)
    model = voicecheck._load(path=None) if voicecheck.available() else _random_model()
    r = voicecheck.check(np.stack([_voice(9)] * 2), SR, model=model)
    assert 0.0 <= r["synthetic"] <= 1.0 and r["pieces"] == 3
    assert abs(sum(r["families"].values()) - 1.0) < 1e-4
    assert r["vocoder"] in voicecheck.VOCODERS[1:]


def _random_model():
    from stemforge.voicecheck.model import RawNet
    import copy
    return RawNet(copy.deepcopy(voicecheck.CONFIG), "cpu").eval()


@needs_torch
def test_job_reports_voice_check(tmp_path, monkeypatch):
    import torch
    weights = tmp_path / "voice.pth"
    torch.save(_random_model().state_dict(), weights)
    monkeypatch.setenv("STEMFORGE_VOICE_MODEL", str(weights))
    monkeypatch.setattr(voicecheck, "_model", None)
    sf.write(tmp_path / "Lead Vocals.wav", _voice(5), SR)
    job = run_job([tmp_path / "Lead Vocals.wav"], tmp_path / "out",
                  JobOptions(make_midi=False, rvq=False), log=lambda *a: None)
    assert job.stems[0].voice["pieces"] == 2
    assert "Voice check (synthetic-voice detector)" in job.report_md
    monkeypatch.setattr(voicecheck, "_model", None)
