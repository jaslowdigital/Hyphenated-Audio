"""Problems a review of the audio tools found: odd names, damaged files and mixed up files don't stop or spoil a job."""

import sys
import types
import zipfile

import numpy as np
import pretty_midi
import pytest
import soundfile as sf

from stemforge import separate as split
from stemforge.audio_io import SAMPLE_RATE as SR, load_audio, match_loudness, save_wav
from stemforge.ingest import collect_inputs, guess_stem_type
from stemforge.pipeline import JobOptions, run_job
from stemforge.transcribe import gm_program, write_midi

QUICK = dict(make_midi=False, voice_check=False, bleed=False, rvq=False, declick=False, deshimmer="off")


def tone(path, f=220.0, seconds=1.0, amp=0.3):
    t = np.arange(int(SR * seconds)) / SR
    return save_wav(path, np.tile(amp * np.sin(2 * np.pi * f * t), (2, 1)).astype(np.float32))


def test_a_midi_file_with_any_name(tmp_path):
    inst = pretty_midi.Instrument(program=0, name="夜の歌 – Miłość")
    inst.notes.append(pretty_midi.Note(80, 60, 0, 1))
    back = pretty_midi.PrettyMIDI(str(write_midi([inst], 100, tmp_path / "x.mid")))
    assert len(back.instruments[0].notes) == 1


def test_a_damaged_file_doesnt_stop_the_others(tmp_path):
    good, bad, mac = tone(tmp_path / "bass.wav"), tmp_path / "broken.wav", tmp_path / "._bass.wav"
    bad.write_bytes(b"not audio")
    mac.write_bytes(b"x")
    said = []
    job = run_job([good, bad, mac], tmp_path / "out", JobOptions(**QUICK), log=said.append)
    assert [s.name for s in job.stems] == ["bass"] and any("broken.wav" in m for m in said) and not any("._" in m for m in said)
    assert not (job.job_dir / "_work").exists()
    with pytest.raises(ValueError, match="damaged"):
        run_job([bad], tmp_path / "none", JobOptions(**QUICK), log=said.append)


def test_a_part_never_replaces_an_upload_with_its_name(tmp_path, monkeypatch):
    song, vocals = tone(tmp_path / "song.wav"), tone(tmp_path / "Song_Vocals.wav", 330, 2)
    monkeypatch.setattr("stemforge.pipeline.separate", lambda *a, **k: {"vocals": tone(tmp_path / "p" / "v.wav", 440), "bass": tone(tmp_path / "p" / "b.wav", 80)})
    job = run_job([song, vocals], tmp_path / "out", JobOptions(**QUICK, stem_overrides={"song": "full mix"}), log=lambda m: None)
    names = [s.name for s in job.stems]
    assert len({n.lower() for n in names}) == len(names) == 3


def test_parts_are_told_by_their_label_not_the_title(tmp_path):
    for title in ("Ambassador", "Best Vocals Ever", "Drum (Bass) Song"):
        files = [tmp_path / f"{title}_({x})_htdemucs_ft.wav" for x in ("Vocals", "Drums", "Bass", "Other")]
        assert split._label(files) == dict(zip(("vocals", "drums", "bass", "other"), files))
    assert split._label([tmp_path / "vocals.wav"]) == {"vocals": tmp_path / "vocals.wav"}


def test_no_splitting_with_a_broken_pytorch(monkeypatch):
    monkeypatch.setitem(sys.modules, "torch", None)
    assert split.available_backend() is None


def test_zips_with_the_same_name_and_odd_names(tmp_path):
    zips = []
    for n in (1, 2):
        wav = tone(tmp_path / f"w{n}.wav", 200 * n)
        (tmp_path / str(n)).mkdir()
        zips.append(tmp_path / str(n) / "stems.zip")
        with zipfile.ZipFile(zips[-1], "w") as z:
            z.write(wav, "vocals.wav")
            z.write(wav, "what?/is: this?.wav")
            z.write(wav, "../../out.wav")
    found = collect_inputs(zips, tmp_path / "work")
    assert len(found) == 4 and len({f.path.read_bytes() for f in found}) == 2
    assert all(f.path.is_relative_to(tmp_path / "work") and not set('?:') & set(str(f.path.relative_to(tmp_path))) for f in found)


def test_types_and_instruments_come_from_whole_words():
    for title in ("Tomorrow", "The Beatles - Help", "Hate Me", "Leader of the Pack", "Subway", "Organic"):
        assert guess_stem_type(title) == "other", title
    for name, kind in (("KickDrum", "drums"), ("Toms", "drums"), ("808s", "drums"), ("Basslines", "bass"), ("GTR2", "guitar"), ("Backing Vocals", "vocals")):
        assert guess_stem_type(name) == kind, name
    assert gm_program("Acoustic Piano", "piano") == gm_program("Piano", "piano") == gm_program("Classical Piano", "piano")
    assert gm_program("Distance_vocals", "vocals") == gm_program("x", "vocals")
    assert gm_program("Distorted Guitar", "guitar") == gm_program("dist gtr", "guitar") == 30


def test_matching_loudness_doesnt_clip():
    quiet = np.zeros((2, 1000), np.float32)
    quiet[:, ::100] = 0.9
    assert np.abs(match_loudness(quiet, np.full((2, 1000), 0.5, np.float32))).max() <= 1


def test_very_short_sounds_and_failing_plugins(monkeypatch):
    from stemforge.clean import clean, default_settings, run_vst_chain
    x = np.random.default_rng(0).normal(0, 0.1, (2, 900)).astype(np.float32)
    assert clean(x, SR, "drums", default_settings("drums", 0.5, False)).shape == x.shape

    class Board:
        def __init__(self, plugins):
            pass

        def __call__(self, audio, sr):
            if audio.shape[0] != 2 or Board.broken:
                raise ValueError("stereo only")
            return audio * 0.5
    monkeypatch.setitem(sys.modules, "pedalboard", types.SimpleNamespace(Pedalboard=Board, load_plugin=lambda p: p))
    Board.broken, said = False, []
    assert np.allclose(run_vst_chain(x[:1], SR, ["a"], said.append), x[:1] * 0.5) and not said
    Board.broken = True
    assert run_vst_chain(x, SR, ["a"], said.append) is x and said


def test_a_long_file_goes_in_pieces_and_stays_whole(monkeypatch):
    from stemforge import rvq
    sizes = []

    def same(y, sr, **kw):
        sizes.append(y.shape[-1])
        return y.copy(), {"before": {"a": 1.0}, "after": {"a": 0.5}}
    monkeypatch.setattr(rvq.engine, "process", same)
    monkeypatch.setattr(rvq, "PIECE_S", 10)
    monkeypatch.setattr(rvq, "JOIN_S", 1)
    y = np.random.default_rng(1).normal(0, 0.1, (2, 1000 * 47))
    out, rep = rvq._pieces(y, 1000)
    assert np.allclose(out, y, atol=1e-6) and max(sizes) <= 10_001 and len(sizes) > 4 and rep["after"]["a"] == 0.5


def test_the_lab_keeps_files_with_one_name_apart(tmp_path):
    from stemforge.lab import run_lab
    (tmp_path / "b").mkdir()
    files = [tone(tmp_path / "song.wav", 200), tone(tmp_path / "b" / "song.wav", 400), tmp_path / "bad.wav"]
    files[2].write_bytes(b"x")
    res = run_lab(files, ["bypass"], tmp_path / "out", log=lambda m: None)
    assert res.files == ["song", "song_2"] and len({r.output.read_bytes() if hasattr(r, "output") else str(r) for r in res.rows}) == 2


def test_a_take_goes_to_the_track_it_was_made_from(monkeypatch):
    app = pytest.importorskip("app")
    went = []
    job = types.SimpleNamespace(stems=[types.SimpleNamespace(name="vocals")], stems_zip=None, zip_path=None, report_md="")
    monkeypatch.setattr(app, "_job", lambda d: job)
    monkeypatch.setattr(app, "keep_take", lambda job, stem, *a, **k: went.append(stem) or types.SimpleNamespace(name=stem, final=None))
    req = {**app._request(list(app.TASKS)[0], 0, 1, 0.5, "", [], "", "", 1, 8, None, "").__dict__, "_job": "J", "_stem": "vocals"}
    app.keep_selected("J", "bass", "Take 1", ["t.wav"], req, "Replace", "")
    assert went == ["vocals"]
    assert "earlier job" in app.keep_selected("K", "bass", "Take 1", ["t.wav"], req, "Replace", "")[0] and went == ["vocals"]
