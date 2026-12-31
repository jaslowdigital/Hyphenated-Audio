import io
import json
import os
import subprocess
import sys
import textwrap
import time
import zipfile
from pathlib import Path

import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from stemforge.musicstudio import create, engine, server
from stemforge.musicstudio.library import Library, peaks, safe_name

SONG = dict(title="Porch Light", styles="Soul, Piano, soul", lyrics="[Verse]\nHello there", seconds=10, versions=2, seed=7)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "RUNNERS", Path(__file__).with_name("fake_engines"))
    monkeypatch.setattr(engine, "python", lambda key: Path(sys.executable))
    monkeypatch.setattr(engine, "installed", lambda key: True)
    app = server.create_app(Library(tmp_path / "songs"))
    return TestClient(app, base_url="http://127.0.0.1:7870")


def wait(client, song_id, done, seconds=90):
    end = time.time() + seconds
    while time.time() < end:
        s = next(s for s in client.get("/api/state").json()["items"] if s["id"] == song_id)
        if done(s):
            return s
        time.sleep(0.1)
    raise AssertionError(f"timed out: {s}")


def test_make_listen_download_delete(client):
    r = client.post("/api/create/song", json=SONG)
    assert r.status_code == 200, r.text
    s = wait(client, r.json()["id"], lambda s: s["status"] == "done")
    assert s["about"] == "soul, piano" and s["kind"] == "song"
    assert [(t["n"], t["seed"]) for t in s["takes"]] == [(1, 7), (2, 8)]
    assert s["takes"][0]["seconds"] == 10 and max(s["takes"][0]["peaks"]) == 1
    base = f"/api/items/{s['id']}"
    part = client.get(f"{base}/takes/1/file", headers={"Range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100          # seeking works
    assert "Porch%20Light" in client.get(f"{base}/takes/2/download/wav").headers["content-disposition"]
    assert client.get(f"{base}/takes/1/download/master").status_code == 404
    assert client.get(f"{base}/takes/9/file").status_code == 404
    assert client.patch(base, json={"title": "New", "starred": True}).json()["starred"]
    rev = client.get("/api/state").json()["rev"]
    assert client.get(f"/api/state?rev={rev}").json()["items"] is None   # nothing new, nothing sent
    assert client.delete(base).status_code == 200
    assert client.get("/api/state").json()["items"] == []


def test_stop_and_queue(client):
    a = client.post("/api/create/song", json={**SONG, "lyrics": "@slow"}).json()["id"]
    b = client.post("/api/create/song", json={**SONG, "lyrics": "@slow"}).json()["id"]
    wait(client, a, lambda s: s["status"] == "working")
    assert client.delete(f"/api/items/{a}").status_code == 409
    client.post(f"/api/items/{b}/stop")
    client.post(f"/api/items/{a}/stop")
    assert wait(client, a, lambda s: s["status"] == "stopped", 15)["takes"] == []
    wait(client, b, lambda s: s["status"] == "stopped", 15)


def test_engine_error_reaches_the_page(client):
    i = client.post("/api/create/song", json={**SONG, "lyrics": "@crash"}).json()["id"]
    s = wait(client, i, lambda s: s["status"] == "failed")
    assert "ran out of memory" in s["message"]


def test_finish_makes_the_downloads(client):
    i = client.post("/api/create/song", json={**SONG, "versions": 1, "title": "Don't drum: \"it\"?"}).json()["id"]
    wait(client, i, lambda s: s["status"] == "done")
    url = f"/api/items/{i}/takes/1"
    client.post(f"{url}/finish", json=dict(split=False, midi=False, master=True))
    f = wait(client, i, lambda s: s["takes"][0]["finish"]["status"] in ("done", "failed"), 240)["takes"][0]["finish"]
    assert f["status"] == "done", f
    assert client.get(f"{url}/download/master").status_code == 200
    z = client.get(f"{url}/download/zip")
    assert any(n.startswith("MASTER/") for n in zipfile.ZipFile(io.BytesIO(z.content)).namelist())


@pytest.mark.parametrize("bad", [dict(styles=" , "), dict(gender="x"), dict(seconds=999), dict(versions=9), dict(exclude="soul, piano")])
def test_bad_requests(client, bad):
    assert client.post("/api/create/song", json={**SONG, **bad}).status_code == 422


def test_other_sites_are_refused(client):
    assert client.post("/api/quit", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/state", headers={"Host": "evil.example"}).status_code == 403
    assert client.get("/api/items/..%2F..%2Fx/takes/1/file").status_code == 404
    assert client.get("/api/state", headers={"Origin": "http://127.0.0.1:7870"}).status_code == 200


def test_needs_the_engine(client, monkeypatch):
    monkeypatch.setattr(engine, "installed", lambda key: False)
    assert client.post("/api/create/song", json=SONG).status_code == 409
    assert client.post("/api/create/poem", json=SONG).status_code == 404
    assert client.post("/api/engine/poem/install").status_code == 404


def test_page_loads_nothing_from_the_internet(client):
    for f in ("/", "/app.js", "/style.css", "/fonts/archivo.woff2", "/assets/logo.png"):
        assert client.get(f).status_code == 200, f
    page = client.get("/").text + client.get("/style.css").text.replace("http://www.w3.org/2000/svg", "")
    assert "http://" not in page and "https://" not in page


def test_interrupted_song_is_not_stuck(tmp_path):
    lib = Library(tmp_path)
    s = lib.new("song", "A", "pop", {})
    assert Library(tmp_path).get(s["id"])["status"] == "failed"


def test_safe_name():
    assert safe_name('a/b: "c"?') == "ab c"
    assert safe_name("CON") == "CON song"
    assert safe_name("...") == "song"


def test_real_runner_protocol(tmp_path):
    """runner.py against a minimal stand-in for torch and heartlib: checks its flow, not the model."""
    lib = tmp_path / "lib"
    (lib / "heartlib" / "pipelines").mkdir(parents=True)
    (lib / "torch.py").write_text(textwrap.dedent("""
        import contextlib
        bfloat16 = float16 = float32 = "f"
        class cuda:
            is_available = staticmethod(lambda: False)
        class backends: pass
        device = lambda n: n
        no_grad = contextlib.nullcontext
        manual_seed = lambda s: None
    """))
    (lib / "heartlib" / "__init__.py").write_text("from .pipelines.music_generation import HeartMuLaGenPipeline\n")
    (lib / "heartlib" / "pipelines" / "__init__.py").write_text("")
    (lib / "heartlib" / "pipelines" / "music_generation.py").write_text(textwrap.dedent("""
        import numpy as np
        tqdm = None
        class T(np.ndarray):
            cpu = float = lambda self: self
            to = lambda self, d: self
            numpy = lambda self: np.asarray(self)
        class Codec:
            def detokenize(self, frames, num_steps, disable_progress=False):
                assert num_steps == 10
                return np.zeros((2, 4800)).view(T)
        class HeartMuLaGenPipeline:
            codec = Codec()
            @classmethod
            def from_pretrained(cls, path, **k): return cls()
            def preprocess(self, inputs, cfg_scale):
                assert inputs["tags"] == "soul,piano"
                return {}
            def _forward(self, inputs, max_audio_length_ms, temperature, topk, cfg_scale):
                for _ in tqdm(range(max_audio_length_ms // 80)): pass
                return {"frames": np.zeros((8, 10)).view(T)}
    """))
    req = tmp_path / "request.json"
    req.write_text(json.dumps(dict(tags=["soul", "piano"], lyrics="x", seconds=10, guidance=1.5, decode_steps=10,
                                   plan=[dict(n=1, seed=5, temperature=1, topk=50), dict(n=2, seed=6, temperature=1, topk=50)], models="m", out_dir=str(tmp_path))))
    p = subprocess.Popen([sys.executable, engine.RUNNERS / "song.py", req], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                         env={**os.environ, "PYTHONPATH": str(lib)})
    events = [json.loads(line) for line in p.stdout if line.startswith("{")]
    assert p.wait(30) == 0, events
    assert [e for e in events if "done" in e] == [dict(done=1, seed=5), dict(done=2, seed=6)]
    assert any(e.get("stage") == "Composing" and e["take"] == 2 for e in events)
    assert sf.info(str(tmp_path / "take_2.wav")).samplerate == 48000


def test_peaks_length(tmp_path):
    import numpy as np
    sf.write(tmp_path / "a.wav", np.zeros(1000), 48000)
    assert peaks(tmp_path / "a.wav") == [0.0] * len(peaks(tmp_path / "a.wav"))


def runner(name):
    sys.path.insert(0, str(Path(engine.__file__).with_name("runners")))
    try:
        return __import__(name)
    finally:
        sys.path.pop(0)


def seen(client, item):
    return json.loads((client.app.state.worker.lib.dir(item["id"]) / "seen.json").read_text())


def test_song_options_reach_the_model():
    ask = lambda **k: create.Song(**{"styles": "soul, female vocal, trap drums", "lyrics": "hey", **k}).request()
    a = ask()
    assert (a["seconds"], a["guidance"], a["decode_steps"], a["plan"][0]["temperature"]) == (240, 1.5, 10, 1.0)
    assert ask(gender="male")["tags"] == ["soul", "trap drums", "male vocal"]
    assert ask(gender="female")["tags"].count("female vocal") == 1
    assert ask(exclude="Trap", taste="trap, piano", voice="raspy alto")["tags"] == ["soul", "female vocal", "raspy alto", "piano"]
    assert ask(max_mode=True)["decode_steps"] == 30
    assert ask(weirdness=0)["plan"][0]["temperature"] < 1 < ask(weirdness=100)["plan"][0]["temperature"]
    assert ask(influence=100)["guidance"] == 3.0
    v = ask(variety="high", versions=3)["plan"]
    assert v[0]["temperature"] < v[1]["temperature"] < v[2]["temperature"] and v[0]["topk"] < v[2]["topk"]
    b = ask(lyrics="[Verse]\n\n[Chorus]", voice="raspy alto", gender="male")
    assert "instrumental" in b["tags"] and "raspy alto" not in b["tags"]


def test_sound_options():
    s = create.Sound(sound="A deep kick.", type="loop", bpm=120, key="A minor", seconds=7)
    assert s.request()["prompt"] == "A deep kick, steady seamless loop, 120 BPM, in A minor."
    assert s.length() == 8.0                                      # four whole bars
    assert create.Sound(sound="x", type="loop", bpm=40, seconds=29).length() <= 29
    with pytest.raises(ValueError):
        create.Sound(sound="x", bpm=12)


def test_loop_and_one_shot():
    import numpy as np
    r = runner("sound")
    x = np.sin(np.arange(48000 * 3) / 50)[None]
    y = r.loop(x, 48000, 2.0)
    assert y.shape == (1, 96000)
    assert abs(y[0, 0] - y[0, -1]) < 0.05                         # no click where it repeats
    x = np.zeros((1, 48000))
    x[0, 20000:24000] = 0.5
    y = r.one_shot(x, 48000)
    assert 4000 < y.shape[1] < 7000 and y[0, -1] == 0


def test_long_scripts_are_split_without_losing_words():
    text = "One two three. " * 40 + "\n\n" + "word " * 120 + "end."
    parts = runner("speech").pieces(text)
    assert max(len(p) for p, _ in parts) <= 220
    assert " ".join(p for p, _ in parts).split() == text.split()


def test_video_parts():
    f = runner("video").parts
    for s in range(2, 16):
        n = f(s)
        assert all(x % 4 == 1 and x <= 121 for x in n) and sum(n) - (len(n) - 1) >= s * 24, (s, n)
    assert f(5) == [121] and len(f(15)) == 3


def test_import_speech_with_music_and_video_with_soundtrack(client, tmp_path):
    import numpy as np
    from PIL import Image
    sf.write(tmp_path / "a.flac", np.sin(np.arange(44100 * 2) / 20) * 0.5, 44100)
    song = client.post("/api/import?name=My song.flac", content=(tmp_path / "a.flac").read_bytes()).json()
    assert (song["kind"], song["title"], song["takes"][0]["seconds"]) == ("audio", "My song", 2.0)
    s = client.post("/api/create/speech", json=dict(script="Hello.", music=f"{song['id']}/1", versions=1)).json()
    s = wait(client, s["id"], lambda s: s["status"] == "done")
    assert not s["message"]
    p = client.app.state.worker.lib.dir(s["id"]) / "take_1.wav"
    assert sf.info(str(p)).channels == 2 and s["takes"][0]["seconds"] == 7.5       # 6 s of voice, then a fade

    Image.new("RGB", (300, 200), "red").save(tmp_path / "p.jpg")
    pic = client.post("/api/import?name=p.jpg", content=(tmp_path / "p.jpg").read_bytes()).json()
    v = client.post("/api/create/video", json=dict(prompt="a stage", start=f"{pic['id']}/1", music=f"{song['id']}/1", seconds=2)).json()
    wait(client, v["id"], lambda s: s["status"] == "done")
    assert seen(client, v)["start"].endswith("take_1.png")
    r = client.get(f"/api/items/{v['id']}/takes/1/file")
    assert r.headers["content-type"] == "video/mp4" and b"mp4a" in r.content       # it has a soundtrack
    assert client.post("/api/create/video", json=dict(prompt="x", start="nope/1")).status_code == 404
    assert client.post("/api/create/video", json=dict(prompt="x", start=f"{song['id']}/1")).status_code == 404


def test_bad_uploads_leave_nothing_behind(client):
    assert client.post("/api/import?name=x.exe", content=b"x").status_code == 415
    assert client.post("/api/import?name=x.wav", content=b"not audio").status_code == 422
    assert client.post("/api/import?name=x.png", content=b"not a picture").status_code == 422
    assert client.get("/api/state").json()["items"] == []


def test_shelf_and_workspaces(client):
    e = client.post("/api/shelf/styles", json=dict(title="Soft", text="soul, soft")).json()
    assert client.get("/api/state").json()["shelf"]["styles"][0]["text"] == "soul, soft"
    client.delete(f"/api/shelf/styles/{e['id']}")
    assert client.get("/api/state").json()["shelf"]["styles"] == []
    assert client.post("/api/shelf/workspaces", json=dict(title="Album")).status_code == 200
    assert client.post("/api/shelf/workspaces", json=dict(title="album")).status_code == 409
    assert client.post("/api/shelf/passwords", json=dict(title="x")).status_code == 404
