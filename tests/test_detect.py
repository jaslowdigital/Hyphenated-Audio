"""AI music detector. The real model files come from Hugging Face, which tests can't rely on, so the ONNX engines
run against tiny stand-in models with the same inputs and outputs (built with the `onnx` package when it's
installed). That checks the plumbing and the report, not the detectors' accuracy."""

import importlib.util
import json
import subprocess
import sys
import types
from pathlib import Path

import numpy as np
import pytest
from scipy.signal import butter, sosfilt

from stemforge import detect as det
from stemforge.detect.base import EngineResult, combine, verdict
from stemforge.detect.engines import CodecFingerprint, Fakeprint

SR = 44100
ROOT = Path(__file__).resolve().parent.parent
QUIET = lambda *a, **k: None


def _codec_damaged(seconds=12.0):
    from test_rvq import _damaged
    return _damaged(seconds)


def _clean_with_hats(seconds=12.0, seed=5):
    from test_midi import _guitar
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * SR)) / SR
    g = _guitar(knocks=False, seconds=seconds)[0]
    hats = np.zeros_like(t)
    for b in np.arange(0, seconds, 0.5):
        i, m = int(b * SR), int(0.1 * SR)
        hats[i:i + m] += sosfilt(butter(4, 6000, "high", fs=SR, output="sos"), rng.standard_normal(m)) \
            * np.exp(-np.arange(m) / (0.02 * SR)) * 0.2
    air = sosfilt(butter(2, 3000, "high", fs=SR, output="sos"), rng.standard_normal(len(t))) * 0.01
    return (g + hats + air).astype(np.float32)


# ---------------------------------------------------------------- combining

def test_verdicts_and_agreement():
    assert verdict(0.9) == "Likely AI-generated" and verdict(0.1) == "Likely human-made"
    assert verdict(0.5) == "Uncertain" and verdict(None) == "No verdict"
    r = lambda p, kind="model", w=1.0, status="ok": EngineResult("k", "n", kind, status, p, w)
    p, agree = combine([r(0.9), r(0.8), r(0.2, "evidence", 0.3), r(None, status="unavailable")])
    assert abs(p - (0.9 + 0.8 + 0.06) / 2.3) < 1e-9 and agree == "All 2 trained models lean AI."
    assert "disagree" in combine([r(0.9), r(0.1)])[1]
    assert combine([r(None, status="error")]) == (None, "No detector gave a score for this file.")


# ---------------------------------------------------------------- built-in codec fingerprint

def test_codec_fingerprint_separates_codec_buzz_from_rhythm():
    ai = det.detect(audio=np.stack([_codec_damaged()] * 2), engines=["codec"], log=QUIET).engines[0]
    human = det.detect(audio=np.stack([_clean_with_hats()] * 2), engines=["codec"], log=QUIET).engines[0]
    assert ai.status == human.status == "ok"
    assert ai.p_ai > 0.7 and human.p_ai < 0.35
    assert "75 Hz" in ai.details[0]


def test_codec_fingerprint_skips_audio_without_highs():
    t = np.arange(4 * SR) / SR
    r = det.detect(audio=(0.3 * np.sin(2 * np.pi * 110 * t))[None].astype(np.float32), engines=["codec"],
                   log=QUIET).engines[0]
    assert r.status == "unavailable" and "4 kHz" in r.note


# ---------------------------------------------------------------- fakeprint features

def test_fakeprint_has_the_models_3585_bins():
    x = (np.random.default_rng(0).standard_normal(SR * 6) * 0.1).astype(np.float32)
    fp, freqs = Fakeprint.fakeprint(x, SR)
    assert fp.shape == (3585,) and 0 <= fp.min() and fp.max() <= 1.0
    assert freqs[0] >= 1000 and freqs[-1] <= 8000


@pytest.mark.skipif(importlib.util.find_spec("torch") is None, reason="PyTorch not installed")
def test_fakeprint_matches_the_pytorch_reference():
    import torch
    from scipy.ndimage import minimum_filter1d
    x = (np.random.default_rng(1).standard_normal(16000 * 15) * 0.1).astype(np.float32)
    ours, _ = Fakeprint.fakeprint(x, 16000)
    spec = torch.stft(torch.from_numpy(x), 8192, hop_length=4096, window=torch.hann_window(8192), center=True,
                      pad_mode="reflect", return_complex=True).abs().pow(2)
    mean = (10 * torch.log10(spec.clamp(1e-10, 1e6))).mean(dim=1).numpy()
    f = np.linspace(0, 8000, 4097)
    sp = mean[(f >= 1000) & (f <= 8000)]
    res = np.clip(sp - np.clip(minimum_filter1d(sp, 10, mode="nearest"), -45, None), 0, 5)
    assert np.abs(ours - res / (res.max() + 1e-6)).max() < 1e-3


# ---------------------------------------------------------------- ONNX engines with stand-in models

def _standin(path, n_in, scale):
    onnx = pytest.importorskip("onnx")
    from onnx import TensorProto, helper, numpy_helper
    nodes = [helper.make_node("Abs", ["input"], ["a"]),
             helper.make_node("ReduceMean", ["a"], ["m"], axes=[1], keepdims=1),
             helper.make_node("Mul", ["m", "k"], ["z"]),
             helper.make_node("Sigmoid", ["z"], ["prob"])]
    g = helper.make_graph(nodes, "standin", [helper.make_tensor_value_info("input", TensorProto.FLOAT, [1, n_in])],
                          [helper.make_tensor_value_info("prob", TensorProto.FLOAT, [1, 1])],
                          [numpy_helper.from_array(np.array([scale], np.float32), "k")])
    m = helper.make_model(g, opset_imports=[helper.make_opsetid("", 13)])
    m.ir_version = 8
    onnx.save(m, str(path))
    return path


@pytest.fixture
def standin_models(tmp_path, monkeypatch):
    monkeypatch.setenv("STEMFORGE_ARTIFACTNET_ONNX", str(_standin(tmp_path / "an.onnx", 176400, 8.0)))
    monkeypatch.setenv("STEMFORGE_FAKEPRINT_ONNX", str(_standin(tmp_path / "fp.onnx", 3585, 3.0)))
    from stemforge.detect import engines
    monkeypatch.setattr(engines.ArtifactNet, "_sess", None)
    monkeypatch.setattr(engines.Fakeprint, "_sess", None)
    yield
    engines.ArtifactNet._sess = engines.Fakeprint._sess = None


def test_full_report_with_all_engines(standin_models):
    rep = det.detect(audio=np.stack([_codec_damaged()] * 2), name="song.wav", log=QUIET)
    keys = {r.key: r for r in rep.engines}
    assert keys["artifactnet"].status == keys["fakeprint"].status == keys["codec"].status == "ok"
    assert "Median of 7 four-second pieces" in keys["artifactnet"].details[0]
    assert rep.p_ai is not None and rep.verdict in ("Likely AI-generated", "Uncertain", "Likely human-made")
    md = det.report_md([rep])
    for word in ("ArtifactNet", "Fakeprint", "SpecTTTra", "Music Forensics", "Codec fingerprint", "Licence",
                 "not proof", det.WEB_DEMO):
        assert word in md
    data = json.loads(det.report_json([rep]))
    assert data[0]["file"] == "song.wav" and len(data[0]["engines"]) == len(det.ENGINES)


def test_model_not_downloaded_is_reported_not_fatal(tmp_path, monkeypatch):
    monkeypatch.delenv("STEMFORGE_ARTIFACTNET_ONNX", raising=False)
    from stemforge.detect import base, engines
    monkeypatch.setattr(base, "CACHE", tmp_path / "empty-cache")
    monkeypatch.setattr(engines.ArtifactNet, "_sess", None)
    rep = det.detect(audio=np.stack([_codec_damaged(6.0)] * 2), engines=["artifactnet", "codec"],
                     allow_download=False, log=QUIET)
    an = rep.engines[0]
    assert an.status == "unavailable" and "not downloaded" in an.note
    assert rep.p_ai is not None                                    # the codec engine still gives a verdict


# ---------------------------------------------------------------- optional packages, faked

def test_spectttra_and_forensics_adapters(monkeypatch, tmp_path):
    class Res:
        score, confidence = 0.91, 0.82

    class Det:
        def predict(self, audio):
            assert audio == "loaded"
            return Res()

    aigm = types.ModuleType("aigm_detector")
    models = types.ModuleType("aigm_detector.models")
    models.get_model = lambda name: Det
    pre = types.ModuleType("aigm_detector.preprocess")
    pre.AudioInput = types.SimpleNamespace(from_file=lambda p: "loaded")

    class Finding:
        def __init__(self, label, score, evidence, counts=True):
            self.label, self.score, self.evidence, self.counts_toward_verdict = label, score, evidence, counts

    mf = types.ModuleType("music_forensics")
    an = types.ModuleType("music_forensics.analyzers")
    an.metadata = types.SimpleNamespace(__name__="m.metadata", analyze=lambda p: [Finding("Tags", 0.8, ["suno"])])
    an.spectral = types.SimpleNamespace(__name__="m.spectral", analyze=lambda p: [Finding("Cutoff", 0.6, ["16 kHz"])])
    an.waveform = types.SimpleNamespace(__name__="m.waveform",
                                        analyze=lambda p: [Finding("Failed", 0.0, [], counts=False)])
    for name, mod in {"aigm_detector": aigm, "aigm_detector.models": models, "aigm_detector.preprocess": pre,
                      "music_forensics": mf, "music_forensics.analyzers": an}.items():
        monkeypatch.setitem(sys.modules, name, mod)
    from stemforge.detect import engines
    monkeypatch.setattr(engines.SpecTTTra, "ready", lambda self: (True, ""))
    monkeypatch.setattr(engines.MusicForensics, "ready", lambda self: (True, ""))
    monkeypatch.setattr(engines.SpecTTTra, "_det", None)
    rep = det.detect(audio=np.stack([_codec_damaged(5.0)] * 2), engines=["spectttra", "forensics"], log=QUIET)
    s, f = rep.engines
    assert s.status == "ok" and s.p_ai == pytest.approx(0.91)
    assert f.status == "ok" and f.p_ai == pytest.approx(0.7) and len(f.details) == 2
    engines.SpecTTTra._det = None


def test_cli_detect(tmp_path):
    import soundfile as sf
    sf.write(tmp_path / "track.wav", np.stack([_codec_damaged(8.0)] * 2).T, SR)
    r = subprocess.run([sys.executable, str(ROOT / "cli.py"), "track.wav", "--detect", "--engines", "codec",
                        "--out", "reports"], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "Codec fingerprint" in r.stdout and list((tmp_path / "reports").glob("ai_detection_*.md"))
