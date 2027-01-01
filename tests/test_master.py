"""Mix & master: stems of one song are summed and mastered to about -14 LUFS with a -1 dB peak ceiling."""

import shutil

import numpy as np
import pytest
import soundfile as sf

from stemforge.audio_io import SAMPLE_RATE as SR, save_wav
from stemforge.master import master, songs
from stemforge.pipeline import JobOptions, run_job


def _stem(tmp_path, name, f, seconds=6.0, amp=0.05):
    t = np.arange(int(SR * seconds)) / SR
    x = amp * np.sin(2 * np.pi * f * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.5 * t))
    return save_wav(tmp_path / f"{name}.wav", np.tile(x, (2, 1)).astype(np.float32))


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs FFmpeg")
def test_master_level_and_peak(tmp_path):
    out = master([_stem(tmp_path, "a", 220), _stem(tmp_path, "b", 330)], tmp_path / "m.wav", print)
    y, sr = sf.read(out, always_2d=True)
    assert sr == SR and y.shape[1] == 2
    assert np.max(np.abs(y)) <= 0.95                      # limiter ceiling
    rms_db = 20 * np.log10(np.sqrt(np.mean(y ** 2)))
    assert -20 < rms_db < -9                              # near streaming loudness, far above the quiet input


def test_grouping(tmp_path):
    class R:
        def __init__(self, name, final, source="", stem_type="other"):
            self.name, self.final, self.source, self.stem_type = name, final, source, stem_type
    a, b = _stem(tmp_path, "a", 220), _stem(tmp_path, "b", 330)
    c = _stem(tmp_path, "c", 440, seconds=3)
    assert songs([R("a", a), R("b", b)], {}) == {"mix": [a, b]}                       # same length: one song
    assert set(songs([R("a", a), R("c", c)], {})) == {"a", "c"}                      # different: two songs
    g = songs([R("s_vocals", a), R("s_drums", b), R("s_vocals knocks", c, "knocks")], {"s_vocals": "s", "s_drums": "s"})
    assert g == {"s": [a, b]}                                                         # the knocks are in the guitar already
    near = _stem(tmp_path, "near", 440, seconds=6.01)
    assert songs([R("a", a), R("n", near)], {}) == {"mix": [a, near]}                 # as bleed removal sees it
    assert songs([R("a", a), R("b", b), R("all", near, stem_type="full mix")], {}) == {"mix": [a, b], "all": [near]}


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs FFmpeg")
def test_job_writes_master_into_zip(tmp_path):
    import zipfile
    files = [_stem(tmp_path, "vocals", 220), _stem(tmp_path, "bass", 110)]
    job = run_job(files, tmp_path / "out", JobOptions(make_midi=False, master=True, voice_check=False),
                  log=lambda m: None)
    masters = list((job.job_dir / "mastered").glob("*"))
    assert [m.name for m in masters] == ["mix_master.wav"]
    assert "MASTER/mix_master.wav" in zipfile.ZipFile(job.stems_zip).namelist()
