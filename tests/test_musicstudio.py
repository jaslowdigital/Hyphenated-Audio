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

SONG = dict(model="song", title="Porch Light", styles="Soul, Piano, soul", lyrics="[Verse]\nHello there", seconds=10, versions=2, seed=7)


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
    ask = lambda **k: create.Song(**{"model": "song", "styles": "soul, female vocal, trap drums", "lyrics": "hey", **k}).request()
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


SHEET = (Path(__file__).with_name("fake_engines") / "score.abc").read_text(encoding="utf-8")


def test_each_model_gets_its_own_request():
    ask = lambda **k: create.Song(**{"styles": "soul, trap", "lyrics": "hey", "exclude": "trap", "seed": 1, **k}).request()
    a = ask(bpm=90, key="A minor", language="es", seconds=300)
    assert (a["task"], a["caption"], a["bpm"], a["key"], a["language"], a["seconds"]) == ("text2music", "soul", 90, "A minor", "es", 300)
    assert a["exclude"] == "trap" and a["model"].endswith("turbo") and ask(max_mode=True)["model"].endswith("sft")
    assert ask(lyrics="")["lyrics"] == "[Instrumental]" and ask(influence=100)["guidance"] == 12
    for bad in (dict(styles="x" * 600), dict(lyrics="x" * 5000)):
        with pytest.raises(ValueError, match="too long"):
            ask(**bad)
    y = ask(model="yue", bpm=90, key="A minor", language="es")
    assert y["style"] == "soul, 90 BPM, in A minor, sung in Spanish" and y["plan_mode"] == "full" and y["score"] == ""
    assert ask(model="yue", score=SHEET, bpm=99)["score"].splitlines()[4] == "Q:1/4=99"
    assert '"G"' not in ask(model="yue", score=SHEET, composing="melody")["score"]
    with pytest.raises(ValueError):
        ask(model="yue", score="not a score")
    with pytest.raises(ValueError, match="Composing"):
        ask(model="yue", score=SHEET, composing="off")


def test_remake_requests():
    ask = lambda length=60, **k: create.Remake(**{"source": "a/1", "styles": "soul", "lyrics": "hey", **k}).request(length)
    assert (ask()["task"], ask(closeness=80)["closeness"]) == ("cover", 0.8)
    a = ask(mode="section", start=5, end=99, change=30)
    assert (a["task"], a["start"], a["end"], a["keep"]) == ("repaint", 5, 60, 0.7)
    a = ask(mode="extend", longer=20)
    assert (a["start"], a["end"]) == (59.5, 80)
    assert ask(mode="extend", longer=20, where="start")["start"] == -20
    a = ask(mode="add", instrument="bass", max_mode=True)
    assert (a["task"], a["instruments"], a["model"]) == ("lego", ["bass"], "acestep-v15-base")
    assert ask(mode="band", styles="")["task"] == "complete"
    for bad in (dict(mode="section", start=5, end=5.2), dict(mode="band", band=[]), dict(styles=""), dict(length=700),
                dict(mode="extend", length=590), dict(mode="add", instrument="kazoo")):
        with pytest.raises(ValueError):
            ask(**bad)


def test_fast_engine_parameters():
    p = runner("ace").params_for
    ask = lambda **k: create.Remake(**{"source": "a/1", "styles": "soul", "lyrics": "hey", "seed": 3, **k}).request(60) | {"source": "a.wav"}
    f = lambda r: p(r, r["plan"][0])
    a = f(create.Song(styles="soul", lyrics="hey", bpm=90, seed=3).request())
    assert a["thinking"] and a["inference_steps"] == 8 and a["bpm"] == 90 and a["duration"] == -1 and "src_audio" not in a
    a = f(ask())
    assert not a["thinking"] and a["src_audio"] == "a.wav" and a["audio_cover_strength"] == 0.6
    a = f(ask(mode="section", start=5, end=9))
    assert (a["repainting_start"], a["repainting_end"], a["repaint_strength"]) == (5, 9, 0.5)
    a = f(ask(mode="add", instrument="bass"))
    assert "BASS" in a["instruction"] and a["inference_steps"] == 50
    assert "DRUMS | BASS" in f(ask(mode="band", band=["drums", "bass"]))["instruction"]


def test_blend_keeps_the_longer_and_never_clips():
    import numpy as np
    y = runner("ace").blend(np.full((2, 10), 0.8), np.full((2, 15), 0.8))
    assert y.shape == (2, 15) and y.max() <= 0.97


def test_compose_edit_remake(client):
    """The whole path: a scored song, its score edited and played again, then a remake of that, finished by itself."""
    a = client.post("/api/create/song", json=dict(model="yue", styles="soul", lyrics="hey", versions=1)).json()
    a = wait(client, a["id"], lambda s: s["status"] == "done")
    assert a["engine"] == "yue" and a["takes"][0]["score"]
    text = client.get(f"/api/items/{a['id']}/takes/1/score").json()["text"]
    assert client.get(f"/api/items/{a['id']}/takes/1/download/mid").content[:4] == b"MThd"
    x = client.post("/api/score", json=dict(text=text, before=text, do="chord", old="G", new="G7")).json()
    assert "G7" in [c[1] for c in x["chords"]] and x["changed"] == []
    b = client.post("/api/create/song", json=dict(model="yue", styles="jazz", lyrics="hey", score=x["text"], versions=1)).json()
    wait(client, b["id"], lambda s: s["status"] == "done")
    assert '"G7"' in seen(client, b)["score"]
    r = client.post("/api/create/remake", json=dict(source=f"{b['id']}/1", mode="extend", styles="jazz", versions=1, finish=True))
    assert r.status_code == 200, r.text
    c = wait(client, r.json()["id"], lambda s: s["takes"] and (s["takes"][0].get("finish") or {}).get("status") in ("done", "failed"), 240)
    assert c["kind"] == "song" and c["engine"] == "ace" and c["title"].endswith("(extended)") and c["takes"][0]["finish"]["status"] == "done", c
    assert seen(client, c)["source"].endswith("take_1.wav") and seen(client, c)["end"] == 36
    assert client.post("/api/create/remake", json=dict(source="nope/1", styles="x")).status_code == 404
    assert client.get(f"/api/items/{c['id']}/takes/1/score").status_code == 404


def test_score_tools(client):
    ask = lambda **k: client.post("/api/score", json={"text": SHEET, "before": SHEET, **k})
    assert ask().json()["bpm"] == 88 and ask().json()["changed"] == []
    assert ask(do="melody").json()["chords"] == []
    x = ask(do="instrumental").json()
    assert {n[3] for n in x["notes"]} == {"Ins"} and len(x["notes"]) == len(ask().json()["notes"])
    assert ask(do="tempo", bpm=120).json()["bpm"] == 120
    assert ask(text=SHEET.replace("E2", "F2", 1)).json()["changed"]
    for bad in (dict(do="tempo", bpm=5), dict(do="chord", old="G", new="H9"), dict(text="hello")):
        assert ask(**bad).status_code == 422, bad


def test_writing_help(client):
    def result():
        end = time.time() + 20
        while time.time() < end:
            a = client.get("/api/state").json()["assist"]
            if a["status"] not in ("queued", "working"):
                return a
            time.sleep(0.05)
    assert client.post("/api/assist", json=dict(task="write")).status_code == 422
    assert client.post("/api/assist", json=dict(task="write", idea="night drive")).status_code == 200
    assert result()["text"]["bpm"] == 84
    client.post("/api/assist", json=dict(task="write", idea="@crash"))
    assert result()["message"] == "No words came."
    client.post("/api/assist", json=dict(task="write", idea="@slow"))
    assert client.post("/api/assist", json=dict(task="write", idea="x")).status_code == 409
    client.post("/api/assist/stop")
    assert result()["status"] == "stopped"


def test_terms_must_be_accepted(client, monkeypatch):
    started = []
    monkeypatch.setattr(engine.Installer, "start", lambda self, key: started.append(key))
    assert "company" in client.get("/api/state").json()["setup"]["engines"]["yue"]["terms"]
    assert client.post("/api/engine/yue/install").status_code == 409
    assert client.post("/api/engine/yue/install?agree=true").status_code == 200
    assert client.post("/api/engine/ace/install").status_code == 200 and started == ["yue", "ace"]


def play_runner(tmp_path, name, req, files, models="m"):
    """A real runner script against minimal stand-ins for its libraries: checks its flow, not the model."""
    lib = tmp_path / "lib"
    for f, text in files.items():
        (lib / f).parent.mkdir(parents=True, exist_ok=True)
        (lib / f).write_text(textwrap.dedent(text))
    path = tmp_path / "request.json"
    path.write_text(json.dumps({**req, "models": models, "out_dir": str(tmp_path)}))
    p = subprocess.Popen([sys.executable, engine.RUNNERS / f"{name}.py", path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         text=True, env={**os.environ, "PYTHONPATH": str(lib)})
    out = p.stdout.read()
    assert p.wait(30) == 0, out
    return [json.loads(x) for x in out.splitlines() if x.startswith("{")]


TORCH = """
    bfloat16 = float16 = "f"
    class cuda:
        is_available = staticmethod(lambda: False)
    class backends: pass
"""


def test_composer_runner(tmp_path):
    req = create.Song(model="yue", styles="soul", versions=1, seed=5).request()
    events = play_runner(tmp_path, "yue", req, {"torch.py": TORCH, "yue2.py": f"""
        import numpy as np
        SHEET = {SHEET!r}
        class Plan:
            truncated = False
            def __init__(self, abc): self.abc = abc
        class YuE2Pipeline:
            @classmethod
            def from_pretrained(cls, model, **k): return cls()
            __enter__ = lambda self: self
            __exit__ = lambda self, *a: None
            def plan(self, *, style, lyrics, cot, abc, seed, cfg_scale, on_token):
                assert "no vocals" in style and seed == 5
                on_token("abc", 1)
                return Plan(abc or SHEET)
            def generate_semantic(self, plan, *, sampling, on_token): return plan
            def synthesize(self, song, *, on_progress): on_progress(1, 2); return song
            def decode(self, latent, *, on_progress): return np.zeros((4800, 2))
    """})
    assert events[-1] == dict(done=1, seed=5)
    kept = (tmp_path / "take_1.abc").read_text()
    from stemforge.musicstudio import score
    assert {n[3] for n in score.describe(kept)["notes"]} == {"Ins"}        # no sung notes were performed
    assert sf.info(str(tmp_path / "take_1.wav")).channels == 2


@pytest.mark.parametrize("room", [True, False])
def test_composer_turbo(tmp_path, room):
    """All versions at once when there's room, and one by one with the other package when there isn't."""
    for folder in ("models", "turbo/yue2"):
        (tmp_path / "e" / folder).mkdir(parents=True)
    (tmp_path / "e" / "turbo" / "yue2" / "__init__.py").write_text(textwrap.dedent(f"""
        from types import SimpleNamespace as N
        import numpy as np
        class YuE2Pipeline:
            @classmethod
            def from_pretrained(cls, model, *, resident_models, **k): return cls()
            def close(self): print("turbo closed")
            def generate_batch(self, songs, *, semantic_sampling, on_token, on_stage):
                if not {room}: raise ValueError("no room")
                on_token(1, "semantic", 5); on_stage("semantic"); on_stage("decode:1")
                return [N(abc="a", audio=np.zeros((4800, 2))) for _ in songs]
    """))
    req = create.Song(model="yue", styles="soul", lyrics="hey", versions=2, seed=5).request()
    lib = {"torch.py": TORCH.replace("staticmethod(lambda: False)", """staticmethod(lambda: True)
        is_bf16_supported = staticmethod(lambda: True)
        get_device_properties = staticmethod(lambda i: type("P", (), {"total_memory": 24 * 2**30}))
        empty_cache = staticmethod(lambda: None)
        OutOfMemoryError = MemoryError"""), "yue2.py": """
        import numpy as np
        class YuE2Pipeline:
            @classmethod
            def from_pretrained(cls, model, **k): return cls()
            __enter__ = lambda self: self
            __exit__ = lambda self, *a: None
            def plan(self, **k): return type("P", (), dict(abc="b", truncated=False))
            def generate_semantic(self, plan, **k): return plan
            def synthesize(self, song, **k): return song
            def decode(self, latent, **k): return np.zeros((4800, 2))
    """}
    events = play_runner(tmp_path, "yue", req, lib, models=str(tmp_path / "e" / "models"))
    assert [e["done"] for e in events if "done" in e] == [1, 2]
    assert (tmp_path / "take_2.abc").read_text() == ("a" if room else "b")


ACE = {"torch.py": TORCH, "acestep/__init__.py": "", "acestep/handler.py": """
    class AceStepHandler:
        def initialize_service(self, **k): return "", True
        def convert_src_audio_to_codes(self, path): return "<|audio_code_1|>"
""", "acestep/llm_inference.py": """
    class LLMHandler:
        def initialize(self, **k): return "", True
""", "acestep/inference.py": """
    from types import SimpleNamespace as N
    import numpy as np
    class T(np.ndarray):
        float = cpu = lambda self: self
        numpy = lambda self: np.asarray(self)
    GenerationParams = GenerationConfig = lambda **k: N(**k)
    say = lambda **k: N(success=True, error="", caption="soul", lyrics="[Instrumental]", bpm=90, keyscale="A minor", language="en", duration=30.0, **k)
    create_sample = format_sample = understand_music = lambda *a, **k: say()
    def generate_music(dit, llm, params, config, save_dir=None, progress=None):
        assert (llm is None) == (params.task_type != "text2music") and config.seeds == [params.seed]
        progress(0.5, desc="x")
        return N(success=True, error="", audios=[dict(tensor=np.full((2, 4800), 0.5).view(T), sample_rate=48000)])
"""}


def test_fast_runner(tmp_path):
    import numpy as np
    sf.write(tmp_path / "src.wav", np.full((9600, 2), 0.8), 48000)
    src = dict(source=str(tmp_path / "src.wav"))
    e = play_runner(tmp_path, "ace", create.Remake(source="a/1", mode="add", versions=2, seed=5).request(60) | src, ACE)
    assert [x for x in e if "done" in x] == [dict(done=1, seed=5), dict(done=2, seed=6)]
    y, _ = sf.read(tmp_path / "take_1.wav")
    assert len(y) == 9600 and 0.9 < y.max() < 1                            # the new part and the original, together
    play_runner(tmp_path, "ace", create.Song(styles="soul", versions=1).request(), ACE)
    e = play_runner(tmp_path, "ace", create.Assist(task="listen", source="a/1").request() | src, ACE)
    assert e[-1]["text"] == dict(styles="soul", lyrics="", bpm=90, key="A minor", language="en", seconds=30)


# ---- the Online engine, against a stand-in for Noiz

@pytest.fixture
def noiz(client, tmp_path, monkeypatch):
    """A pretend Noiz. It keeps what it was sent, and `noiz.next` can hold answers to give first."""
    import base64
    import httpx
    import numpy as np
    b = io.BytesIO()
    sf.write(b, np.full(24000, 0.3), 24000, format="WAV")
    wav, seen = b.getvalue(), []

    def answer(r: httpx.Request) -> httpx.Response:
        r.read()
        path = r.url.path.removeprefix("/v1")
        seen.append((r.method, path, r))
        if r.url.host != "noiz.ai":
            assert "authorization" not in r.headers              # the key only goes to Noiz
            return httpx.Response(200, content=wav)
        if noiz.next:
            return noiz.next.pop(0)
        done = dict(status="succeeded", audio_url="https://files.example/a.wav", credit_cost=1050)
        voice = dict(voice_id="v1", display_name="Ann", labels="calm", url="https://files.example/v.wav")
        data = {("POST", "/text-to-music"): dict(results=[dict(gen_product_id="a_1"), dict(gen_product_id="a_2")]),
                ("POST", "/text-to-music/cover"): dict(task_id="t1"),
                ("GET", "/text-to-music/cover/t1"): dict(results=[done, dict(status="failed")]),
                ("POST", "/text-to-music/cover/recognize-lyrics"): dict(has_vocals=True, lyrics="[Verse]\nla"),
                ("POST", "/emotion-enhance"): dict(emotion_enhance="[warm] Hi"),
                ("POST", "/voice-design"): dict(previews=[dict(voice_id="new1", audio=base64.b64encode(wav).decode())]),
                ("GET", "/voices"): dict(total_count=1, voices=[voice]), ("GET", "/voices/v1"): voice,
                ("POST", "/voices"): dict(voice_id="mine1", voice_display_name="Me"), ("DELETE", "/voices/v1"): {},
                }.get((r.method, path), done)
        return httpx.Response(200, content=wav) if path == "/text-to-speech" else httpx.Response(200, json=dict(code=0, data=data))

    from types import SimpleNamespace
    from stemforge.musicstudio import online
    noiz = SimpleNamespace(seen=seen, next=[], sent=lambda path: [r for m, p, r in seen if p == path and m == "POST"])
    way = httpx.MockTransport(answer)
    real = online.client
    def fake(key):
        c = real(key)
        c._transport, c._mounts = way, {}
        return c
    monkeypatch.setattr(online, "client", fake)
    monkeypatch.setattr(online.httpx, "stream", lambda *a, **k: httpx.Client(transport=way).stream(a[0], a[1]))
    monkeypatch.setattr(online, "key_file", lambda: tmp_path / "keys" / "k.txt")
    monkeypatch.setattr(online, "EVERY", 0.01)
    assert client.post("/api/online", json=dict(key="my-key!")).status_code == 200
    return noiz


def recording(client, tmp_path, seconds=12):
    import numpy as np
    sf.write(tmp_path / "me.wav", np.sin(np.arange(16000 * seconds) / 9) * 0.4, 16000)
    i = client.app.state.worker.lib.new("audio", "Me", "", {}, "", "done")["id"]
    (tmp_path / "me.wav").rename(client.app.state.worker.lib.dir(i) / "take_1.wav")
    client.app.state.worker.lib.add_take(i, 1, None)
    return f"{i}/1"


def test_online_key(client, noiz, tmp_path):
    from stemforge.musicstudio import online
    import httpx
    assert online.load_key() == "bXkta2V5IQ=="                                      # sent the way Noiz wants it
    text = client.get("/api/state").text
    assert "bXkta2V5" not in text and client.get("/api/state").json()["setup"]["engines"]["online"]["installed"]
    if os.name != "nt":
        assert (tmp_path / "keys" / "k.txt").stat().st_mode & 0o77 == 0            # only you can read it
    client.delete("/api/online")
    assert client.post("/api/create/song", json=dict(model="online", styles="soul", lyrics="hey")).status_code == 409
    noiz.next.append(httpx.Response(401, json={}))
    assert client.post("/api/online", json=dict(key="wrong")).status_code == 422 and not online.load_key()


def test_online_song(client, noiz):
    i = client.post("/api/create/song", json=dict(model="online", styles="soul", lyrics="[Verse]\nhey", gender="female")).json()["id"]
    s = wait(client, i, lambda s: s["status"] in ("done", "failed"))
    assert s["status"] == "done" and len(s["takes"]) == 2 and s["cost"] == 1050, s
    sent = noiz.sent("/text-to-music")
    assert len(sent) == 1 and sent[0].headers["content-type"].startswith("multipart/form-data") and b"Female" in sent[0].content
    assert client.post("/api/create/song", json=dict(model="online", styles="soul")).status_code == 422
    assert client.post("/api/create/song", json=dict(model="online", styles="soul", idea="a train")).status_code == 200


def test_online_remake_and_lyrics(client, noiz, tmp_path):
    src = recording(client, tmp_path)
    i = client.post("/api/create/remake", json=dict(model="online", source=src, styles="jazz", lyrics="la", keep="main_melody")).json()["id"]
    assert len(wait(client, i, lambda s: s["status"] == "done")["takes"]) == 1        # the other version failed
    body = noiz.sent("/text-to-music/cover")[0].content
    assert b"main_melody" in body and b"fLaC" in body
    assert client.post("/api/create/remake", json=dict(model="online", mode="band", source=src, lyrics="la")).status_code == 422
    client.post("/api/assist", json=dict(task="listen", model="online", source=src))
    for _ in range(100):
        a = client.get("/api/state").json()["assist"]
        if a["status"] not in ("queued", "working"):
            break
        time.sleep(0.05)
    assert a["text"]["lyrics"] == "[Verse]\nla", a


def test_online_speech(client, noiz, tmp_path):
    src = recording(client, tmp_path)
    copy = dict(model="online", script="Hi", sample=src, joy=60, enhance=True)
    r = client.post("/api/create/speech", json=copy)
    assert r.status_code == 422 and "permission" in r.text and not noiz.sent("/text-to-speech")
    i = client.post("/api/create/speech", json={**copy, "allowed": True}).json()["id"]
    wait(client, i, lambda s: s["status"] == "done")
    body = noiz.sent("/text-to-speech")[0].content
    assert b'{"Joy": 0.6}' in body and b"[warm] Hi" in body and b"RIFF" in body and b"voice_id" not in body
    srt = "1\n00:00:01,000 --> 00:00:02,000\nOne\n\n2\n00:00:05,000 --> 00:00:06,000\nTwo\n"
    i = client.post("/api/create/speech", json=dict(model="online", script=srt)).json()["id"]
    assert wait(client, i, lambda s: s["status"] == "done")["takes"][0]["seconds"] == 6    # each at its own time
    assert client.post("/api/create/speech", json=dict(script="x" * 6001)).status_code == 422


def test_online_voices(client, noiz, tmp_path):
    src = recording(client, tmp_path)
    assert client.get("/api/online/voices?find=calm").json()["voices"][0]["title"] == "Ann"
    assert client.get("/api/online/voices/v1/sample").content[:4] == b"RIFF"
    new = dict(source=src, name="Me", denoise=True)
    assert client.post("/api/online/voices", json=new).status_code == 422
    assert client.post("/api/online/voices", json={**new, "allowed": True}).json() == dict(id="mine1", title="Me")
    assert client.delete("/api/online/voices/v1").status_code == 200
    assert client.delete("/api/online/voices/a%2Fb").status_code in (404, 405, 422)
    i = client.post("/api/create/voice", json=dict(description="An old sailor with a rough, slow voice")).json()["id"]
    s = wait(client, i, lambda s: s["status"] == "done")
    assert s["kind"] == "speech" and s["takes"][0]["voice"] == "new1"


def test_online_never_pays_twice(client, noiz, monkeypatch):
    import httpx
    from stemforge.musicstudio import online
    ask = dict(model="online", styles="soul", lyrics="hey")
    noiz.next += [httpx.Response(402, json=dict(code=402, message="no"))]
    i = client.post("/api/create/song", json=ask).json()["id"]
    assert "credits" in wait(client, i, lambda s: s["status"] == "failed")["message"]
    assert len(noiz.sent("/text-to-music")) == 1
    noiz.next += [httpx.Response(500, text="oops")]
    wait(client, client.post("/api/create/song", json=ask).json()["id"], lambda s: s["status"] == "failed")
    assert len(noiz.sent("/text-to-music")) == 2                                     # a server problem isn't tried again
