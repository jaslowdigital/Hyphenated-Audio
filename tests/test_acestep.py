"""ACE-Step AI Studio, against a fake ACE-Step server (tests/fake_acestep.py)."""

import zipfile

import numpy as np
import pytest
import soundfile as sf

from fake_acestep import FakeAceStep
from stemforge.acestep import AceStepClient, AceStepError, AceStepRequest, status_text
from stemforge.audio_io import SAMPLE_RATE, load_audio
from stemforge.pipeline import JobOptions, load_job, run_job
from stemforge.studio import generate, keep_take

SR = 44100
QUIET = lambda *a, **k: None


def _job(tmp_path, fmt="flac"):
    t = np.arange(12 * SR) / SR
    vocal = (0.3 * np.sin(2 * np.pi * 220 * t) * (t % 1.0 < 0.8)).astype(np.float32)
    guitar = (0.2 * np.sin(2 * np.pi * 330 * t)).astype(np.float32)
    sf.write(tmp_path / "Lead Vocals.flac", vocal, SR, subtype="PCM_24")
    sf.write(tmp_path / "Guitar.wav", guitar, SR)
    opts = JobOptions(strength=0.4, make_midi=False, rvq=False, output_format=fmt)
    return run_job([tmp_path / "Lead Vocals.flac", tmp_path / "Guitar.wav"], tmp_path / "out", opts, log=QUIET)


def test_request_form_per_task():
    f = AceStepRequest("repaint", prompt="soft vocal", start=4, end=6.5, takes=9).form()
    assert f["task_type"] == "repaint" and f["chunk_mask_mode"] == "explicit"
    assert f["repainting_start"] == "4.000" and f["repainting_end"] == "6.500"
    assert f["batch_size"] == "4" and f["thinking"] == "false" and f["audio_format"] == "flac"
    assert AceStepRequest("repaint").form()["repainting_end"] == "-1"
    assert AceStepRequest("cover", cover_strength=0.3).form()["audio_cover_strength"] == "0.30"
    assert AceStepRequest("lego", track_name="drums").form()["track_name"] == "drums"
    assert '"bass"' in AceStepRequest("complete", instruments=["drums", "bass"]).form()["param_obj"]
    with pytest.raises(ValueError):
        AceStepRequest("lego").form()


def test_flac_output_and_fixed_tracks_zip(tmp_path):
    job = _job(tmp_path, "flac")
    assert all(r.cleaned.suffix == ".flac" for r in job.stems)
    assert sf.info(str(job.stems[0].cleaned)).format == "FLAC"
    names = zipfile.ZipFile(job.stems_zip).namelist()
    assert sorted(names) == ["Guitar.flac", "Lead Vocals.flac"]
    assert "job.json" in zipfile.ZipFile(job.zip_path).namelist()
    again = load_job(job.job_dir)
    assert [r.name for r in again.stems] == [r.name for r in job.stems]
    assert again.opts.output_format == "flac"


def test_status_text_when_server_is_down():
    assert "not connected" in status_text(AceStepClient("http://127.0.0.1:9"))


def test_repaint_keeps_everything_outside_the_section(tmp_path):
    job = _job(tmp_path)
    before = load_audio(job.stem("Lead Vocals").final)
    with FakeAceStep() as ace:
        client = AceStepClient(ace.url)
        assert client.health()["status"] == "ok"
        req = AceStepRequest("repaint", prompt="clear vocal", lyrics="fixed words", start=4.0, end=6.0, takes=2)
        takes = generate(job, "Lead Vocals", req, client)
        assert len(takes) == 2 and all(p.exists() for p in takes)
        sent = ace.requests[-1]
        assert sent["task_type"] == "repaint" and sent["lyrics"] == "fixed words"

    keep_take(job, "Lead Vocals", takes[1], req, log=QUIET)
    after = load_audio(job.stem("Lead Vocals").final)
    assert after.shape == before.shape
    outside = np.r_[0:int(3.8 * SAMPLE_RATE), int(6.2 * SAMPLE_RATE):before.shape[1]]
    assert np.allclose(after[:, outside], before[:, outside], atol=1e-4)
    inside = slice(int(4.3 * SAMPLE_RATE), int(5.7 * SAMPLE_RATE))
    assert not np.allclose(after[:, inside], before[:, inside], atol=1e-3)

    # previous version kept, edit reported, ZIPs rebuilt, job reloadable
    assert list((job.job_dir / "history").glob("Lead Vocals_v1.flac"))
    assert "AI edits (ACE-Step)" in job.report_md and "4s – 6s" in job.report_md
    assert "history/Lead Vocals_v1.flac" in zipfile.ZipFile(job.zip_path).namelist()
    assert len(load_job(job.job_dir).edits) == 1


def test_new_instrument_is_added_as_a_stem(tmp_path):
    job = _job(tmp_path)
    with FakeAceStep(api_key="secret") as ace:
        client = AceStepClient(ace.url, api_key="secret")
        req = AceStepRequest("lego", track_name="drums", prompt="tight funk drums", takes=1)
        takes = generate(job, "Guitar", req, client)
    added = keep_take(job, "Guitar", takes[0], req, log=QUIET)
    assert added.name == "Guitar + AI drums" and added.stem_type == "drums" and added.source == "ai"
    assert "Guitar + AI drums.flac" in zipfile.ZipFile(job.stems_zip).namelist()
    assert len(job.stems) == 3


def test_errors_are_readable(tmp_path):
    job = _job(tmp_path)
    with FakeAceStep(api_key="secret") as ace:
        with pytest.raises(AceStepError, match="API key"):
            generate(job, "Guitar", AceStepRequest("cover"), AceStepClient(ace.url))
    with FakeAceStep(fail=True) as ace:
        with pytest.raises(AceStepError, match="model not loaded"):
            generate(job, "Guitar", AceStepRequest("cover"), AceStepClient(ace.url))
    with pytest.raises(AceStepError, match="Can't reach"):
        generate(job, "Guitar", AceStepRequest("cover"), AceStepClient("http://127.0.0.1:9"))
