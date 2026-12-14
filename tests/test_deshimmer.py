"""Deshimmer stage (optional add-on). Runs the real package when it's installed; otherwise checks the stage is
skipped cleanly."""

import importlib.util

import numpy as np
import pytest

from stemforge import deshimmer_engine
from stemforge.clean import CleanSettings, clean

SR = 44100
installed = importlib.util.find_spec("deshimmer") is not None


def _audio(seconds=6.0):
    from test_rvq import _damaged
    return np.stack([_damaged(seconds)] * 2).astype(np.float32)


def test_off_and_not_installed_leave_audio_alone(monkeypatch):
    x = _audio(3.0)
    assert deshimmer_engine.run(x, SR, "off", log=lambda *a: None) is x
    monkeypatch.setattr(deshimmer_engine, "available", lambda: False)
    logs = []
    assert deshimmer_engine.run(x, SR, "auto", log=logs.append) is x
    assert "isn't installed" in logs[0]


@pytest.mark.skipif(not installed, reason="Deshimmer not installed")
@pytest.mark.parametrize("mode", ["auto", "factory"])
def test_real_deshimmer(mode):
    from stemforge.lab.measure import measure
    x = _audio()
    info = {}
    y = deshimmer_engine.run(x, SR, mode, log=lambda *a: None, info=info)
    assert y is not x and y.shape == x.shape and y.dtype == np.float32
    assert info["deshimmer"].startswith(mode)
    m = measure(x, y, SR)
    assert -60 < m["change_db"] < -5 and abs(m["loudness_change_lu"]) < 3      # changed, but no mastering jump
    if mode == "auto":
        assert "shimmer band" in info["deshimmer"]


@pytest.mark.skipif(not installed, reason="Deshimmer not installed")
def test_deshimmer_in_the_chain_and_lab():
    from stemforge.lab import available_configs
    info = {}
    clean(_audio(4.0), SR, "full mix", CleanSettings(rvq=False, residue=False, resonance=False, air=0,
                                                       deshimmer="factory"), lambda *a: None, info)
    assert info["deshimmer"] == "factory"
    assert {"deshimmer:auto", "deshimmer:factory"} <= {c.key for c in available_configs()}
