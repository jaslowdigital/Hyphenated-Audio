import io
import json
import os
import subprocess
import sys
import textwrap
import threading
import time
import zipfile
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from stemforge.musicstudio import create, engine, login, server, stems
from stemforge.musicstudio.library import Library, peaks, safe_name

SONG = dict(model="song", title="Porch Light", styles="Soul, Piano, soul", lyrics="[Verse]\nHello there", seconds=10, versions=2, seed=7)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "RUNNERS", Path(__file__).with_name("fake_engines"))
    monkeypatch.setattr(engine, "python", lambda key: Path(sys.executable))
    monkeypatch.setattr(engine, "installed", lambda key: True)
    lib = Library(tmp_path / "songs")
    c = TestClient(server.create_app(lib), base_url="http://127.0.0.1:7870")
    c.lib = lib
    return c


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
    out = ""
    for line in p.stdout:
        if line.startswith('{"idle"'):                   # finished, and waiting for more
            p.kill()
            p.wait()
            break
        out += line
    else:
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


@pytest.mark.parametrize("gb, small, tight", [(8, True, True), (12, True, True), (16, True, False), (24, False, False)])
def test_fast_engine_shares_a_small_card(tmp_path, gb, small, tight):
    card = f"""
        bfloat16 = "f"
        class cuda:
            is_available = is_bf16_supported = staticmethod(lambda: True)
            empty_cache = staticmethod(lambda: None)
            get_device_properties = staticmethod(lambda i: type("P", (), dict(total_memory={gb} * 1024**3)))
    """
    lib = ACE | {"torch.py": card}
    lib["acestep/handler.py"] = lib["acestep/handler.py"].replace(
        "**k): return", f"**k): assert (k['offload_to_cpu'], k['offload_dit_to_cpu']) == ({small}, {tight}); return")
    lib["acestep/llm_inference.py"] = lib["acestep/llm_inference.py"].replace(
        "**k): return", f"**k): assert k['offload_to_cpu'] == {small}; return")
    play_runner(tmp_path, "ace", create.Song(**{**SONG, "model": "ace", "versions": 1}).request(), lib)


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


# ---- voices

def recording(client, tmp_path, seconds=12, **settings):
    import numpy as np
    lib = client.app.state.worker.lib
    i = lib.new("audio", "Me", "", settings, "", "done")["id"]
    sf.write(lib.dir(i) / "take_1.wav", np.sin(np.arange(16000 * seconds) / 9) * 0.4, 16000)
    lib.add_take(i, 1, None)
    return f"{i}/1"


def test_copying_a_voice_needs_permission(client, tmp_path):
    src = recording(client, tmp_path)
    ask = dict(model="voice", script="Hello there.", sample=src, sample_title="Me")
    r = client.post("/api/create/speech", json=ask)
    assert r.status_code == 422 and "permission" in r.text
    s = wait(client, client.post("/api/create/speech", json={**ask, "allowed": True}).json()["id"], lambda s: s["status"] == "done")
    assert s["about"] == "In the voice of Me" and seen(client, s)["sample"].endswith("take_1.wav")
    new = dict(source=src, start=1, name="My voice")
    assert client.post("/api/voices", json=new).status_code == 422
    v = client.post("/api/voices", json={**new, "allowed": True}).json()
    assert v["takes"][0]["seconds"] == 11
    assert client.post("/api/create/speech", json={**ask, "sample": f"{v['id']}/1"}).status_code == 200    # asked when it was saved
    assert client.post("/api/voices", json=dict(source=recording(client, tmp_path, 3), name="x", allowed=True)).status_code == 422
    made = client.post("/api/create/speech", json=dict(script="Hi", tone="old and slow")).json()
    wait(client, made["id"], lambda s: s["status"] == "done")
    assert client.post("/api/create/speech", json={**ask, "sample": f"{made['id']}/1"}).status_code == 200    # nobody's voice
    copied = f"{s['id']}/1"                                                                # but a copy of a copy is still someone's
    assert client.post("/api/create/speech", json={**ask, "sample": copied}).status_code == 422


def test_subtitles():
    lines = create.subtitles("1\r\n00:00:01,000 --> 00:00:03,500\r\nHi <i>there</i>\r\nyou\r\n\r\n2\n00:01:04.5 --> 00:01:05,000\nBye")
    assert lines == [["Hi there you", 1.0, 2.5], ["Bye", 64.5, 0.5]]
    assert create.subtitles("Meet me at 10:30 --> or not") == []
    with pytest.raises(ValueError):
        create.subtitles("1\n00:00:05,000 --> 00:00:01,000\nBackwards")
    with pytest.raises(ValueError):
        create.Speech(model="voice", script="hi", language="xx")


def test_voice_runner(tmp_path):
    srt = "1\n00:00:01,000 --> 00:00:02,000\nOne\n\n2\n00:00:05,000 --> 00:00:06,000\nTwo\n"
    req = create.Speech(model="voice", script=srt, speed=100, feeling=100, seed=3).request()
    lib = {"torch.py": TORCH + "    manual_seed = lambda s: None\n", "chatterbox/__init__.py": "", "chatterbox/mtl_tts.py": """
        import numpy as np
        class ChatterboxMultilingualTTS:
            sr = 24000
            @classmethod
            def from_local(cls, folder, device): return cls()
            def generate(self, text, *, language_id, exaggeration, cfg_weight, temperature):
                assert (language_id, exaggeration, cfg_weight, temperature) == ("en", 1.2, 0.5, 0.8)
                x = np.full((1, 24000 if text == "One" else 30000), 0.3, dtype=np.float32)
                return type("T", (), {"float": lambda s: s, "cpu": lambda s: s, "numpy": lambda s: x})()
    """}
    play_runner(tmp_path, "voice", req, lib)
    x, rate = sf.read(tmp_path / "take_1.wav")
    assert abs(x[: rate - 10]).max() < 1e-3 and x[int(1.5 * rate)] > 0.2 and abs(x[int(3 * rate)]) < 1e-3   # at its own time
    assert abs(len(x) / rate - 6) < 0.1                                                 # the long one was fitted in


def test_writing_down_a_recording(tmp_path):
    import numpy as np
    path = str(tmp_path / "me.wav")
    sf.write(path, np.zeros(16000), 16000)
    whisper = {"torch.py": TORCH, "librosa.py": "def resample(x, **k): return x", "transformers.py": """
        def pipeline(task, *, model, dtype, device):
            return lambda x, **k: {"text": " Hi. Bye.", "chunks": [{"timestamp": (0.0, 1.5), "text": " Hi."}, {"timestamp": (2.0, None), "text": " Bye."}]}
    """}
    events = play_runner(tmp_path, "voice", dict(task="transcribe", language="", source=path, plan=[]), whisper)
    text = next(e["text"] for e in events if "text" in e)
    assert text["script"] == "Hi. Bye." and create.subtitles(text["timed"]) == [["Hi.", 0.0, 1.5], ["Bye.", 2.0, 2.0]]


# ---- on a domain, with a login

@pytest.fixture
def hosted(tmp_path, monkeypatch):
    monkeypatch.setattr(login, "SHORTEST", 4)
    door = login.Login(tmp_path / "login.json")
    door.set_password("right one")
    app = server.create_app(Library(tmp_path / "songs"), domain="music.example.com", door=door)
    with TestClient(app, base_url="https://music.example.com", headers={"Origin": "https://music.example.com"}) as c:
        yield c


def test_nothing_without_signing_in(hosted, tmp_path):
    assert hosted.get("/", follow_redirects=False).headers["location"] == "/login"
    for method, path in [("GET", "/api/state"), ("GET", "/api/licenses"), ("GET", "/openapi.json"), ("GET", "/docs"),
                         ("GET", "/app.js"), ("POST", "/api/create/song"), ("POST", "/api/voices"), ("GET", "/style.css/../api/state"),
                         ("GET", "/assets/%2e%2e/api/state"), ("GET", "//api/state")]:
        r = hosted.request(method, path, follow_redirects=False)
        assert r.status_code in (303, 401, 404), (path, r.status_code)
        assert str(tmp_path) not in r.text
    assert "Password" in hosted.get("/login").text and hosted.get("/login.js").status_code == 200
    assert hosted.post("/api/login", json=dict(password="wrong")).status_code == 401
    r = hosted.post("/api/login", json=dict(password="right one"))
    cookie = r.headers["set-cookie"].lower()
    assert r.status_code == 200 and all(x in cookie for x in ("__host-studio=", "httponly", "secure", "samesite=lax", "path=/"))
    state = hosted.get("/api/state").json()
    assert state["hosted"] and hosted.get("/").status_code == 200
    assert hosted.post("/api/quit").status_code == 403
    kept = (tmp_path / "login.json").read_text()
    token = hosted.cookies["__Host-studio"]
    assert "right one" not in kept and token not in kept
    assert (tmp_path / "login.json").stat().st_mode & 0o77 == 0 or os.name == "nt"
    assert login.Login(tmp_path / "login.json").signed_in(token)                   # still signed in after a restart
    hosted.post("/api/logout")
    assert hosted.get("/api/state", headers={"Cookie": f"__Host-studio={token}"}).status_code == 401


def test_other_sites_and_guessing(hosted):
    assert hosted.post("/api/login", json=dict(password="right one"), headers={"Origin": "https://evil.example"}).status_code == 403
    assert hosted.get("/login", headers={"Host": "evil.example"}).status_code == 403
    for i in range(login.TRIES):                      # made-up addresses in front of the real one don't help
        r = hosted.post("/api/login", json=dict(password="guess"), headers={"X-Forwarded-For": f"1.1.1.{i}, 9.9.9.9"})
        assert r.status_code == 401
    r = hosted.post("/api/login", json=dict(password="right one"), headers={"X-Forwarded-For": "9.9.9.9"})
    assert r.status_code == 429
    assert hosted.post("/api/login", json=dict(password="right one"), headers={"X-Forwarded-For": "8.8.8.8"}).status_code == 200


def test_a_domain_needs_a_password(tmp_path, client):
    with pytest.raises(ValueError):
        server.create_app(Library(tmp_path / "x"), domain="music.example.com", door=login.Login(tmp_path / "none.json"))
    with pytest.raises(ValueError):
        login.Login(tmp_path / "l.json").set_password("short")
    for bad in ("localhost", "https://music.example.com", "music.example.com/x", "a b.com", ""):
        with pytest.raises(ValueError):
            login.clean_domain(bad)
    assert login.clean_domain(" Music.Example.com. ") == "music.example.com"
    assert client.get("/login", follow_redirects=False).headers["location"] == "/"         # on your own computer: no login
    assert client.post("/api/login", json=dict(password="x")).status_code == 404


# ---- updates, and staying loaded

def test_settings_are_kept_with_the_songs(client, tmp_path):
    assert client.get("/api/settings").json() == {}
    page = dict(drafts=dict(song=dict(title="Kept")), view=dict(tab="Speech"))
    assert client.put("/api/settings", json=page).status_code == 200
    again = TestClient(server.create_app(Library(tmp_path / "songs")), base_url="http://127.0.0.1:7870")
    assert again.get("/api/settings").json() == page
    client.put("/api/settings", json=dict(drafts=dict(song=dict(title="Starting"), sound=dict(bpm=9)), first=True))
    client.put("/api/settings", json=dict(drafts=dict(speech=dict(script="hi"))))                    # another window
    d = client.get("/api/settings").json()
    assert d["drafts"] == dict(song=dict(title="Kept"), sound=dict(bpm=9), speech=dict(script="hi")) and d["view"] == page["view"]
    assert client.put("/api/settings", json=dict(drafts=dict(song=dict(lyrics="x" * 1_100_000)))).status_code == 413
    assert client.put("/api/settings", json=page, headers={"Origin": "https://evil.example"}).status_code == 403


@pytest.fixture
def installs(tmp_path, monkeypatch):
    """The real installer, writing down what it would run."""
    sys.path.insert(0, str(engine.ROOT / "scripts"))
    import install_extras as x
    monkeypatch.setattr(engine, "ENGINES_ROOT", tmp_path)
    did = []

    def env(d, *a, **k):
        did.append("packages")
        exe = d / ".venv" / ("Scripts/python.exe" if engine.WIN else "bin/python")
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.touch()
        return exe
    monkeypatch.setattr(x, "_engine_env", env)
    monkeypatch.setattr(x, "_check", lambda *a: None)
    monkeypatch.setattr(x, "get_model", lambda repo, *a: did.append(repo))
    monkeypatch.setattr(x.shutil, "disk_usage", lambda d: type("U", (), dict(free=1e12)))
    args = type("A", (), dict(accept_terms=True, cpu=True))

    def go(key):
        did.clear()
        x.studio_engine(key, args)
        return list(did)
    go.x = x
    return go


def test_an_update_downloads_only_what_changed(installs, monkeypatch):
    from dataclasses import replace
    e = engine.ENGINES["ace"]
    repos = [v[0] for v in e.models.values()]
    assert installs("ace") == ["packages", *repos]
    assert installs("ace") == []                                                              # nothing changed
    exe = engine.python("ace")
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.touch()
    assert engine.installed("ace") and not engine.outdated("ace")

    newer = replace(e, models={**e.models, "acestep-v15-sft": (repos[1], "f" * 40, None)})
    monkeypatch.setitem(engine.ENGINES, "ace", newer)
    assert engine.installed("ace") and engine.outdated("ace")                                 # still works until you update
    assert installs("ace") == [repos[1]] and not engine.outdated("ace")

    monkeypatch.setitem(engine.ENGINES, "ace", replace(newer, packages=[*e.packages, "new-thing"]))
    monkeypatch.setattr(installs.x, "_check", lambda *a: 1 / 0)                               # cut off halfway
    with pytest.raises(ZeroDivisionError):
        installs("ace")
    assert not engine.installed("ace")
    monkeypatch.setattr(installs.x, "_check", lambda *a: None)
    assert installs("ace") == ["packages"] and engine.installed("ace")                        # goes on without the models


def test_engines_from_version_1_0_are_kept(installs):
    e = engine.ENGINES["ace"]
    e.dir.mkdir()
    (e.dir / engine.READY).write_text(json.dumps({k: v[1] for k, v in e.models.items()}))
    exe = e.dir / ".venv" / ("Scripts/python.exe" if engine.WIN else "bin/python")
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.touch()
    assert installs("ace") == []


def test_the_song_engine_stays_loaded(tmp_path, monkeypatch):
    """The real runner, started once for several requests."""
    lib = tmp_path / "lib"
    files = ACE | {"acestep/handler.py": ACE["acestep/handler.py"].replace("**k): return", "**k): print('LOADED', k['config_path']); return")}
    for f, text in files.items():
        (lib / f).parent.mkdir(parents=True, exist_ok=True)
        (lib / f).write_text(textwrap.dedent(text))
    monkeypatch.setenv("PYTHONPATH", str(lib))
    monkeypatch.setattr(engine, "python", lambda key: Path(sys.executable))
    flag, pids = threading.Event(), []

    def make(name, **k):
        out, events = tmp_path / name, []
        out.mkdir()
        engine.generate("ace", create.Song(styles="soul", versions=1, **k).request(), out, events.append, flag)
        assert (out / "take_1.wav").is_file() and [e for e in events if "done" in e]
        pids.append(engine._kept[0].proc.pid)
        return (out / "engine.log").read_text()
    try:
        assert "LOADED acestep-v15-turbo" in make("a é")
        assert "LOADED" not in make("b")
        assert "LOADED acestep-v15-sft" in make("c", max_mode=True)
        assert len(set(pids)) == 1
        proc = engine._kept[0].proc
        proc.kill()
        proc.wait()
        assert "LOADED" in make("d") and pids[-1] != pids[0]                                  # it crashed while it waited
        flag.set()
        with pytest.raises(engine.Stopped):
            make("e")
        assert not engine._kept
    finally:
        engine.release()


def test_playlists(client):
    make = lambda t: client.post("/api/shelf/workspaces", json=dict(title=t)).json()["id"]
    add = lambda t, w="": client.post("/api/create/song", json={**SONG, "versions": 1, "title": t, "workspace": w}).json()["id"]
    where = lambda i: next(s for s in client.get("/api/state").json()["items"] if s["id"] == i)["workspace"]
    a, b = make("Album"), make("Road trip")
    x, y, z = add("X", "Album"), add("Y"), add("Z", "never made")
    assert (where(x), where(y), where(z)) == ("Album", "", "")
    assert client.post("/api/move", json=dict(ids=[y, z], to=a)).status_code == 200
    assert client.post("/api/move", json=dict(ids=[x, "20200101-000000-abcdef"], to=b)).status_code == 404
    assert client.post("/api/move", json=dict(ids=[x], to="nope")).status_code == 404 and where(x) == "Album"

    assert client.patch(f"/api/playlists/{a}", json=dict(title="road TRIP")).status_code == 409
    assert client.patch(f"/api/playlists/{a}", json=dict(title="   ")).status_code == 422
    assert client.patch(f"/api/playlists/{a}", json=dict(title="First album")).json()["title"] == "First album"
    assert [where(i) for i in (x, y, z)] == ["First album"] * 3                        # its songs came along

    assert client.delete(f"/api/shelf/workspaces/{a}").status_code == 404              # this way wouldn't ask where they go
    assert client.delete(f"/api/playlists/{a}?to={a}").status_code == 409
    assert client.delete(f"/api/playlists/{a}?to=nope").status_code == 404 and where(x) == "First album"
    assert client.delete(f"/api/playlists/{a}?to={b}").json() == dict(moved=3)
    assert [where(i) for i in (x, y, z)] == ["Road trip"] * 3
    client.delete(f"/api/playlists/{b}")
    s = client.get("/api/state").json()
    assert s["shelf"]["workspaces"] == [] and len(s["items"]) == 3 and where(x) == ""


def test_like_or_dislike(client):
    i = client.post("/api/create/song", json={**SONG, "versions": 1}).json()["id"]
    put = lambda **k: client.patch(f"/api/items/{i}", json=k).json()
    assert put(starred=True)["starred"]
    s = put(disliked=True)
    assert s["disliked"] and not s["starred"]
    s = put(starred=True)
    assert s["starred"] and not s["disliked"]


def test_trash_and_notes(client):
    i = client.post("/api/create/song", json={**SONG, "versions": 1, "lyrics": "@slow"}).json()["id"]
    wait(client, i, lambda s: s["status"] == "working")
    assert client.patch(f"/api/items/{i}", json=dict(trashed=True)).status_code == 409           # not while it's being made
    client.post(f"/api/items/{i}/stop")
    wait(client, i, lambda s: s["status"] not in ("queued", "working"))
    s = client.patch(f"/api/items/{i}", json=dict(trashed=True, notes="louder drums")).json()
    assert s["trashed"] and s["notes"] == "louder drums"
    assert not client.patch(f"/api/items/{i}", json=dict(trashed=False)).json()["trashed"]


def test_albums_and_what_you_did(client):
    make = lambda shelf, t: client.post(f"/api/shelf/{shelf}", json=dict(title=t)).json()["id"]
    get = lambda i: next(s for s in client.get("/api/state").json()["items"] if s["id"] == i)
    i = client.post("/api/create/song", json={**SONG, "versions": 1}).json()["id"]
    wait(client, i, lambda s: s["status"] == "done")
    p, a, b = make("workspaces", "Mix"), make("albums", "Mix"), make("albums", "Second")       # the same name is fine
    client.post("/api/move", json=dict(ids=[i], to=p))
    client.post("/api/move", json=dict(ids=[i], to=a))
    client.patch(f"/api/playlists/{a}", json=dict(title="Debut"))
    assert (get(i)["workspace"], get(i)["album"]) == ("Mix", "Debut")
    assert client.delete(f"/api/playlists/{a}?to={p}").status_code == 404                      # an album's songs go to an album
    client.delete(f"/api/playlists/{a}?to={b}")
    assert (get(i)["workspace"], get(i)["album"]) == ("Mix", "Second")
    client.post("/api/move", json=dict(ids=[i], album=True))
    assert (get(i)["workspace"], get(i)["album"]) == ("Mix", "")

    client.post(f"/api/items/{i}/did/played")
    client.post(f"/api/items/{i}/did/played")
    assert client.post(f"/api/items/{i}/did/nothing").status_code == 404
    client.get(f"/api/items/{i}/takes/1/download/wav?sharing=true")
    assert get(i)["plays"] == 2 and get(i)["played"] and "downloaded" not in get(i)
    client.get(f"/api/items/{i}/takes/1/download/wav")
    assert get(i)["downloaded"]


# ---- edits, stems, MIDI

def test_edits(tmp_path):
    import numpy as np
    from stemforge.musicstudio import edits
    x = np.full((48000 * 4, 2), 0.5)
    x[48000:96000] = 0.25
    sf.write(tmp_path / "a.wav", x, 48000, subtype="PCM_24")

    def go(**k):
        edits.edit(tmp_path / "a.wav", tmp_path / "b.wav", edits.Change(**k), server.ffmpeg)
        return sf.read(tmp_path / "b.wav")[0]
    y = go(do="crop", start=1, end=2)
    assert len(y) == 48000 and abs(y[24000, 0] - 0.25) < 1e-3 and abs(y[0, 0]) < 1e-3
    y = go(do="remove", start=1, end=2)
    assert abs(len(y) - 48000 * 3) < 1000 and abs(y).min() > 0.45
    assert abs(go(do="reverse")[48000 * 2 + 100, 0] - 0.25) < 1e-3
    assert abs(go(do="fade_in", seconds=1)[0, 0]) < 1e-3 and abs(go(do="fade_out", seconds=1)[-1, 0]) < 1e-3
    for keep in (True, False):
        assert abs(len(go(do="speed", speed=200, keep_pitch=keep)) - 96000) < 3000
    for bad in (dict(do="crop", start=2, end=2.1), dict(do="remove", start=0, end=4), dict(do="speed")):
        with pytest.raises(ValueError):
            go(**bad)


def test_an_edit_is_a_new_version(client):
    i = client.post("/api/create/song", json={**SONG, "versions": 1}).json()["id"]
    wait(client, i, lambda s: s["status"] == "done")
    r = client.post(f"/api/items/{i}/takes/1/edit", json=dict(do="crop", start=1, end=3)).json()
    assert r["n"] == 2 and [t["n"] for t in r["item"]["takes"]] == [1, 2]
    assert r["item"]["takes"][1]["seconds"] == 2 and r["item"]["takes"][1]["how"] == "Cropped to 0:01-0:03"
    assert client.post(f"/api/items/{i}/takes/1/edit", json=dict(do="crop", start=1, end=1)).status_code == 422
    assert client.post(f"/api/items/{i}/takes/9/edit", json=dict(do="reverse")).status_code == 404


def test_split_keeps_the_song_whole(tmp_path, monkeypatch):
    """The parts are fitted to the song, silent ones are left out, and a part plus the rest is the song again."""
    import numpy as np
    from stemforge import separate
    from stemforge.musicstudio import stems
    t = np.arange(48000 * 2) / 48000
    voice, bass = 0.3 * np.sin(2 * np.pi * 440 * t), 0.3 * np.sin(2 * np.pi * 55 * t)
    sf.write(tmp_path / "s.wav", np.stack([voice + bass] * 2, 1), 48000, subtype="PCM_24")

    def fake(mix, out, log=print, quality=""):
        out.mkdir()
        t = np.arange(44100 * 2) / 44100                       # the real one answers at 44.1 kHz
        for k, x in dict(vocals=0.3 * np.sin(2 * np.pi * 440 * t), bass=0.3 * np.sin(2 * np.pi * 55 * t), drums=0 * t).items():
            sf.write(out / f"{k}.wav", np.stack([x, x], 1), 44100)
        return {k: out / f"{k}.wav" for k in ("vocals", "bass", "drums")}
    monkeypatch.setattr(separate, "separate", fake)
    monkeypatch.setattr(stems, "voices", lambda vocals, out: dict(lead=vocals))
    assert stems.split(tmp_path / "s.wav", tmp_path, [], False) == ["lead", "bass"]
    assert stems.split(tmp_path / "s.wav", tmp_path, ["bass"], True) == ["bass", "not-bass"]
    mix, a, b = (sf.read(tmp_path / f"{n}.wav")[0] for n in ("s", "bass", "not-bass"))
    assert len(a) == len(mix) and abs(a + b - mix).max() < 1e-4
    assert abs(b[2000:-2000, 0] - voice[2000:-2000]).max() < 0.02
    with pytest.raises(RuntimeError, match="Piano"):
        stems.split(tmp_path / "s.wav", tmp_path, ["piano"], False)
    monkeypatch.setattr(separate, "separate", lambda *a, **k: {})
    with pytest.raises(RuntimeError, match="isn't installed"):
        stems.split(tmp_path / "s.wav", tmp_path, [], False)


@pytest.fixture
def splitter(monkeypatch, tmp_path):
    """Stands in for the separator's process."""
    f = tmp_path / "splitter.py"
    f.write_text(textwrap.dedent("""
        import json, sys, time
        import numpy as np, soundfile as sf
        req = json.load(open(sys.argv[1]))
        print("a log line")
        print(json.dumps(dict(stage="Separating the instruments", progress=0.1)), flush=True)
        if req["want"] == ["other"]:
            time.sleep(30)
        if req["want"] == ["piano"]:
            print(json.dumps(dict(error="Piano couldn't be separated.")))
            sys.exit(1)
        x, sr = sf.read(req["src"])
        t = np.arange(len(x)) / sr
        names = req["want"] or ["lead", "drums", "bass"]
        for i, k in enumerate(names):
            y = 0.3 * np.sin(2 * np.pi * 110 * (i + 1) * t) * (t % 0.5 < 0.35)
            sf.write(req["out"] + f"/{k}.wav", np.stack([y, y], 1), sr, subtype="PCM_24")
            if req["rest"]:
                sf.write(req["out"] + f"/not-{k}.wav", x, sr, subtype="PCM_24")
                names = names + ["not-" + k]
        print(json.dumps(dict(parts=names)))
    """))
    real = engine.follow
    monkeypatch.setattr(engine, "follow", lambda cmd, *a: real([sys.executable, f, cmd[-1]], *a))
    monkeypatch.setattr("stemforge.separate.available_backend", lambda: "audio-separator")


def test_stems_and_midi(client, splitter):
    i = client.post("/api/create/song", json={**SONG, "versions": 1, "title": "Song"}).json()["id"]
    wait(client, i, lambda s: s["status"] == "done")
    url = f"/api/items/{i}/takes/1"
    stems = lambda s: s["takes"][0].get("stems") or {}

    def split(**k):
        r = client.post(f"{url}/stems", json=k)
        assert r.status_code == 200, r.text
        return stems(wait(client, i, lambda s: stems(s)["status"] not in ("queued", "working")))
    x = split()
    assert x["status"] == "done" and [p["id"] for p in x["parts"]] == ["lead-1", "drums-1", "bass-1"] and x["parts"][0]["name"] == "Lead Vocal"
    x = split(want=["bass"], rest=True)
    assert [p["id"] for p in x["parts"][3:]] == ["bass-2", "not-bass-1"] and x["parts"][4]["name"] == "Everything but Bass"
    x = split(want=["strings", "brass", "bass"])                                   # the separator, then the Fast engine
    assert [(p["id"], p["redrawn"]) for p in x["parts"][5:]] == [("bass-3", False), ("strings-1", True), ("brass-1", True)]
    x = split(want=["piano"])
    assert x["status"] == "failed" and "Piano" in x["message"] and len(x["parts"]) == 8
    for bad in (dict(want=["kazoo"]), dict(want=["bass", "drums"], rest=True), dict(want=["strings"], rest=True)):
        assert client.post(f"{url}/stems", json=bad).status_code == 422

    client.post(f"{url}/stems", json=dict(want=["other"]))
    wait(client, i, lambda s: stems(s)["status"] == "working")
    assert client.post(f"{url}/stems", json={}).status_code == 409 and client.delete(f"/api/items/{i}").status_code == 409
    client.post(f"{url}/stems/stop")
    assert stems(wait(client, i, lambda s: stems(s)["status"] != "working"))["status"] == "stopped"

    for kind, start in dict(play=b"RIFF", wav=b"RIFF", mp3=(b"ID3", b"\xff"), without=b"RIFF", mid=b"MThd").items():
        r = client.get(f"{url}/stems/bass-1/{kind}")
        assert r.status_code == 200 and r.content.startswith(start), kind
    assert client.get(f"{url}/stems/strings-1/without").status_code == 404
    assert client.get(f"{url}/stems/nope-1/wav").status_code == 404
    z = zipfile.ZipFile(io.BytesIO(client.get(f"{url}/parts/wav?ids=lead-1,bass-2").content))
    assert z.namelist() == ["Song - Lead Vocal.wav", "Song - Bass 2.wav"]
    import pretty_midi
    m = pretty_midi.PrettyMIDI(io.BytesIO(client.get(f"{url}/parts/mid?ids=lead-1,bass-1,not-bass-1").content))
    assert [x.name for x in m.instruments] == ["Lead Vocal", "Bass"]
    client.patch(f"{url}/stems/bass-1", json=dict(like=1))
    s = next(s for s in client.get("/api/state").json()["items"] if s["id"] == i)
    assert next(p for p in stems(s)["parts"] if p["id"] == "bass-1")["like"] == 1


def test_fast_engine_plays_a_part_again():
    p = runner("ace").params_for(dict(task="extract", model="acestep-v15-base", caption="", lyrics="", instrumental=False, source="a.wav"),
                                 dict(seed=1, track="strings"))
    assert p["instruction"] == "Extract the STRINGS track from the audio:" and p["src_audio"] == "a.wav" and not p["thinking"]


# ---- how long an install still takes

def test_every_model_has_a_known_size():
    from stemforge.musicstudio.progress import MODEL_BYTES
    assert {v[1] for e in engine.ENGINES.values() for v in e.models.values()} == set(MODEL_BYTES)


def test_progress_measures_the_files(tmp_path, monkeypatch):
    from stemforge.musicstudio import progress
    monkeypatch.setattr(engine, "ENGINES_ROOT", tmp_path / "engines")
    monkeypatch.setenv("UV_CACHE_DIR", str(tmp_path / "uv"))
    now = [1000.0]
    monkeypatch.setattr(progress, "time", type("T", (), dict(time=staticmethod(lambda: now[0]))))
    monkeypatch.setattr(progress, "size", lambda p, since=0, skip=(), real=progress.size: real(p, 0, skip))
    e = engine.ENGINES["ace"]
    p = progress.Progress(e, [["software", 100_000_000], *[[v[0], 50_000_000] for v in e.models.values()]])
    p.look()
    assert p.left == 250_000_000 and not p.rate
    p.line("==> studio-ace")
    p.line("Downloading torch (200.0MB)")                                          # bigger than expected
    assert p.total == 350_000_000

    def write(f, n):
        f.parent.mkdir(parents=True, exist_ok=True)
        with open(f, "wb") as h:
            h.truncate(n)
        now[0] += 10
        p.look()
    write(tmp_path / "uv/.tmpA/torch.so", 0)
    write(tmp_path / "uv/.tmpA/torch.so", 100_000_000)                             # unpacked, so 60 MB of download
    assert round(p.total - p.left) == 60_000_000 and 2e6 < p.rate < 6e6
    rate = p.rate
    p.line(f"==> downloading {e.models['.'][0]}")
    assert round(p.total - p.left) == 200_000_000
    write(e.model_dir / "acestep-v15-sft/old.bin", 40_000_000)                     # another model's, from an earlier try
    assert round(p.total - p.left) == 200_000_000
    write(e.model_dir / "a.safetensors.123.part", 30_000_000)
    assert round(p.total - p.left) == 230_000_000 and p.rate > 0
    p.line(f"==> downloading {e.models['acestep-v15-sft'][0]}")
    p.look()
    assert round(p.total - p.left) == 290_000_000 and p.rate < 10 * rate           # what was there wasn't fetched just now


def test_engines_install_one_after_another(client, tmp_path, monkeypatch):
    here, ran = {"voice"}, []
    monkeypatch.setattr(engine, "installed", lambda k: k in here)
    monkeypatch.setattr(engine, "outdated", lambda k: False)
    go = tmp_path / "go"
    real = engine._spawn

    def spawn(cmd, **kw):
        key = str(cmd[-1])[7:]
        ran.append(key)
        proc = real([sys.executable, "-c", f"import os,time\nprint('==> studio-{key}')\nwhile not os.path.exists({str(go / key)!r}): time.sleep(.02)"])
        return proc
    monkeypatch.setattr(engine, "_spawn", spawn)
    go.mkdir()
    setup = lambda: client.get("/api/state").json()["setup"]

    def until(ok):
        end = time.time() + 10
        while not ok(setup()):
            assert time.time() < end, setup()
            time.sleep(0.03)
        return setup()
    alone = setup()["engines"]["song"]["left"]
    for k in ("ace", "song", "sound", "image"):
        assert client.post(f"/api/engine/{k}/install").status_code == 200
    s = setup()
    assert s["installing"] == "ace" and s["waiting"] == ["song", "sound", "image"] and ran == ["ace"]
    assert s["engines"]["ace"]["status"] == "installing" and s["engines"]["ace"]["total"] > 19e9
    assert s["engines"]["song"]["left"] < alone                                    # shares what Fast already brings
    assert client.delete("/api/engine/image/install").status_code == 200 and client.delete("/api/engine/ace/install").status_code == 404
    here.add("ace")
    (go / "ace").touch()
    s = until(lambda s: s["installing"] == "song")
    assert s["engines"]["ace"]["status"] == "installed" and s["engines"]["ace"]["end"] and not s["failed"]
    (go / "song").touch()                                                          # this one ends without being installed
    s = until(lambda s: s["installing"] == "sound")
    assert list(s["failed"]) == ["song"] and s["engines"]["song"]["status"] == "failed"
    client.post("/api/engine/song/install")
    assert setup()["waiting"] == ["song"] and not setup()["failed"]
    here.update(("sound", "song"))
    (go / "sound").touch()
    assert until(lambda s: not s["installing"])["engines"]["song"]["status"] == "installed" and ran == ["ace", "song", "sound", "song"]


# ---- metadata

def about_file(data, tmp_path, name="x"):
    """What FFmpeg reads in it."""
    f = tmp_path / name
    f.write_bytes(data)
    r = subprocess.run(["ffprobe", "-v", "error", "-of", "json", "-show_format", "-show_streams", str(f)], capture_output=True, encoding="utf-8")
    d = json.loads(r.stdout)
    assert not r.stderr
    found = {**d["format"].get("tags", {}), **d["streams"][0].get("tags", {})}
    return {"comment" if k == "comment-eng" else k: v for k, v in found.items()}       # newer FFmpeg adds the language


def test_downloads_say_nothing_by_themselves(client, tmp_path):
    i = client.post("/api/create/song", json={**SONG, "versions": 1, "title": "Private name"}).json()["id"]
    wait(client, i, lambda s: s["status"] == "done")
    client.post(f"/api/items/{i}/takes/1/edit", json=dict(do="reverse"))
    client.post(f"/api/items/{i}/takes/1/edit", json=dict(do="speed", speed=150))
    for n in (1, 2, 3):
        for kind in ("wav", "mp3"):
            data = client.get(f"/api/items/{i}/takes/{n}/download/{kind}").content
            assert about_file(data, tmp_path) == {}, (n, kind)
            for word in (b"Private", b"Hyphenated", b"Lavf", b"Lavc", b"ID3", b"LIST", b"LAME", b"Xing"):
                assert word not in data, (n, kind, word)


def test_metadata_is_what_you_wrote(client, tmp_path):
    i = client.post("/api/create/song", json={**SONG, "versions": 1, "title": "Let it snow"}).json()["id"]
    wait(client, i, lambda s: s["status"] == "done")
    plain = client.get(f"/api/items/{i}/takes/1/download/wav").content
    mine = {"Track Title": "Let it snow", "artist name": "Noël 雪", "Album Title": "Winter", "Track Number": "1/9", "Year": "2002", "Genre": "Acoustic",
            "Production Studio": "Hyphenated Studios", "Made With": "My hands", "Comments": "two\nlines", "Mood": "calm", "Empty": " "}
    s = client.put(f"/api/items/{i}/tags", json=dict(tags=mine)).json()
    assert "Empty" not in s["tags"] and s["tags"]["Artist Name"] == "Noël 雪"
    got = about_file(client.get(f"/api/items/{i}/takes/1/download/mp3").content, tmp_path)
    assert {k.lower(): v for k, v in got.items()} == dict(title="Let it snow", artist="Noël 雪", album="Winter", track="1/9", date="2002", genre="Acoustic",
                                                          publisher="Hyphenated Studios", encoder="My hands", comment="two\nlines", mood="calm")
    data = client.get(f"/api/items/{i}/takes/1/download/wav").content
    got = {k.lower(): v for k, v in about_file(data, tmp_path).items()}
    assert got["artist"] == "Noël 雪" and got["title"] == "Let it snow" and got["encoder"] == "My hands"
    assert data[12:len(plain)] == plain[12:]                                       # the sound is untouched
    client.patch(f"/api/items/{i}", json=dict(title="New name"))
    assert client.get("/api/state").json()["items"][0]["tags"]["Track Title"] == "New name"
    assert client.put(f"/api/items/{i}/tags", json=dict(tags={"Mood": "a", "mood": "b"})).status_code == 422
    assert client.put(f"/api/items/{i}/tags", json=dict(tags={"Mood": "a" * 6000})).status_code == 422
    client.put(f"/api/items/{i}/tags", json=dict(tags={}))
    assert client.get(f"/api/items/{i}/takes/1/download/wav").content == plain


def test_metadata_templates(client):
    t = {"Track Title": "Not kept", "Track Number": "4", "Artist Name": "Noah", "Label code": "X1"}
    a = client.post("/api/tag-templates", json=dict(title="Mine", tags=t)).json()
    assert a["fields"] == {"Artist Name": "Noah", "Label code": "X1"} and not a["default"]
    assert client.post("/api/tag-templates", json=dict(title="Bad", tags={"Track Title": "x"})).status_code == 422
    assert client.post("/api/shelf/tags", json=dict(title="x")).status_code == 404
    new = lambda: client.post("/api/create/song", json={**SONG, "versions": 1, "title": "Song"}).json()
    assert "tags" not in new()
    client.post(f"/api/tag-templates/{a['id']}/default", json=dict(on=True))
    b = client.post("/api/tag-templates", json=dict(title="mine", tags={"Artist Name": "Jaslow"})).json()          # replaced, still the default
    assert b["id"] == a["id"] and b["default"] and len(client.get("/api/state").json()["shelf"]["tags"]) == 1
    assert new()["tags"] == {"Track Title": "Song", "Artist Name": "Jaslow"}
    client.post(f"/api/tag-templates/{a['id']}/default", json=dict(on=False))
    assert "tags" not in new()
    client.delete(f"/api/shelf/tags/{a['id']}")
    assert client.post(f"/api/tag-templates/{a['id']}/default", json=dict(on=True)).status_code == 404


def test_newer_ffmpeg_names_the_language_of_a_comment(monkeypatch):
    from stemforge.musicstudio import tags
    monkeypatch.setattr(tags.shutil, "which", lambda n: n)
    monkeypatch.setattr(tags.subprocess, "run", lambda *a, **k: type("R", (), dict(stdout=b";FFMETADATA1\ncomment-eng=hi\nartist=A\n")))
    assert tags.read("x") == {"Comments": "hi", "Artist Name": "A"}


def test_a_recording_keeps_its_own_metadata(client, tmp_path):
    f = tmp_path / "in.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=d=1", "-metadata", "artist=A = B; C", "-metadata", "comment=made with AI",
                    "-metadata", "Mood=calm", str(f)], check=True)
    s = client.post("/api/import?name=in.mp3", content=f.read_bytes()).json()
    assert s["tags"]["Artist Name"] == "A = B; C" and s["tags"]["Comments"] == "made with AI" and s["tags"]["Mood"] == "calm"
    got = about_file(client.get(f"/api/items/{s['id']}/takes/1/download/wav").content, tmp_path)
    assert got["comment"] == "made with AI"


def test_the_encoder_doesnt_sign_the_mp3(tmp_path):
    """And taking its name out leaves the sound exactly as it was."""
    from stemforge.musicstudio import tags
    raw = tmp_path / "raw.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=f=300:d=4", "-f", "lavfi", "-i", "anoisesrc=d=4:a=0.05", "-filter_complex",
                    "amix=2,volume='if(lt(t,2),0.001,1)':eval=frame", "-c:a", "libmp3lame", "-b:a", "320k", "-write_xing", "0", "-id3v2_version", "0", "-bitexact", str(raw)], check=True)
    a = raw.read_bytes()
    b = tags.unsigned(a)
    (tmp_path / "new.mp3").write_bytes(b)
    bits = lambda x: bin(int.from_bytes(b"\1" + x, "big"))[3:]
    names = bits(b"LAME3."), bits(b"LAME4.")
    assert any(n in bits(a) for n in names) and not any(n in bits(b) for n in names) and len(a) == len(b)
    pcm = lambda f: subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-f", "s16le", "-"], capture_output=True, check=True).stdout
    assert len(pcm(raw)) > 300_000 and pcm(raw) == pcm(tmp_path / "new.mp3")


def test_fast_is_usable_before_its_extras(installs, client, monkeypatch):
    e = engine.ENGINES["ace"]
    x, args = installs.x, type("A", (), dict(accept_terms=True, cpu=True))
    monkeypatch.setattr(engine, "installed", lambda k: (engine.ENGINES[k].dir / engine.READY).is_file())
    installs("ace") and (e.dir / engine.READY).unlink()                            # from nothing
    (e.dir / "before.json").unlink(missing_ok=True)
    did = []
    monkeypatch.setattr(x, "get_model", lambda repo, *a: did.append(repo))
    x.studio_engine("ace", args, core=True)
    assert did == ["ACE-Step/Ace-Step1.5"] and engine.installed("ace") and engine.outdated("ace") and e.only_extras()
    assert engine.missing("ace", "acestep-v15-sft") and not engine.missing("ace", "acestep-v15-turbo")
    s = client.get("/api/state").json()["setup"]["engines"]["ace"]
    assert s["extras"] and 9e9 < s["left"] < 16e9
    assert client.post("/api/create/song", json={**SONG, "model": "ace", "max_mode": True}).status_code == 409
    assert client.post("/api/create/song", json={**SONG, "model": "ace"}).status_code == 200
    monkeypatch.setattr(x, "get_model", lambda repo, *a: did.append(repo) if "sft" in repo else 1 / 0)          # cut off in the last one
    with pytest.raises(ZeroDivisionError):
        x.studio_engine("ace", args)
    assert engine.installed("ace") and not engine.missing("ace", "acestep-v15-sft") and engine.missing("ace", "acestep-v15-base")
    monkeypatch.setattr(x, "get_model", lambda repo, *a: did.append(repo))
    x.studio_engine("ace", args)
    assert did[1:] == ["ACE-Step/acestep-v15-sft", "ACE-Step/acestep-v15-base"] and not engine.outdated("ace")


def test_a_broken_download_goes_on(tmp_path, monkeypatch):
    """A server that breaks off, sends a damaged file once, and then behaves."""
    import hashlib
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from stemforge.musicstudio import get_model as g
    big, small, asked = os.urandom(900_000), b"hello", []
    bad = [True]

    class Hub(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            start = int((self.headers.get("Range") or "bytes=0-")[6:-1])
            if "/api/" in self.path:
                body = json.dumps(dict(siblings=[
                    dict(rfilename="sub/big.bin", size=len(big), blobId="x", lfs=dict(sha256=hashlib.sha256(big).hexdigest())),
                    dict(rfilename="a.txt", size=5, blobId=hashlib.sha1(b"blob 5\0hello").hexdigest()), dict(rfilename="no.bin", size=9, blobId="y")])).encode()
            elif "big" in self.path:
                asked.append(start)
                body = big[start:]
                if bad[0] and start == 600_000:
                    bad[0], body = False, body[:-1] + bytes([body[-1] ^ 1])
            else:
                body = small
            self.send_response(206 if start else 200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body[:300_000] if "big" in self.path else body)           # never more than this at once
            self.close_connection = True
    server = ThreadingHTTPServer(("127.0.0.1", 0), Hub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(g, "HUB", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setattr(g.time, "sleep", lambda s: None)
    old = tmp_path / ".cache/huggingface/download/a.incomplete"
    old.parent.mkdir(parents=True)
    old.touch()
    g.get_model("who/what", "main", tmp_path, ["*big*", "*.txt"])
    assert (tmp_path / "sub/big.bin").read_bytes() == big and (tmp_path / "a.txt").read_bytes() == small
    assert asked == [0, 300_000, 600_000] * 2                                     # resumed, found damaged, and once more
    assert not old.exists() and not list(tmp_path.rglob("*.part")) and not (tmp_path / "no.bin").exists()
    g.get_model("who/what", "main", tmp_path, ["*big*", "*.txt"])
    assert len(asked) == 6                                                        # nothing to do
    (tmp_path / ".files.json").unlink()
    (tmp_path / "sub/big.bin").write_bytes(big[:-1] + b"?")                       # the right size, but not the right file
    g.get_model("who/what", "main", tmp_path, ["*big*"])
    assert (tmp_path / "sub/big.bin").read_bytes() == big
    server.shutdown()


def test_a_stuck_download_starts_a_new_connection(client, tmp_path, monkeypatch):
    from stemforge.musicstudio import progress
    monkeypatch.setattr(engine, "installed", lambda k: False)
    ran, real, order = [], engine._spawn, []

    def spawn(cmd, **kw):
        ran.append(cmd)
        return real([sys.executable, "-c", "import subprocess,sys,time;print('==> studio-ace-core');print('==> downloading ACE-Step/Ace-Step1.5',flush=True);"
                                            "subprocess.run([sys.executable,'-c','import time;time.sleep(60)'])"], **kw)
    monkeypatch.setattr(engine, "_spawn", spawn)
    client.post("/api/engine/ace/install")
    setup = lambda: client.get("/api/state").json()["setup"]
    assert [str(c).split("-")[-1] for c in ran[0][3:]][:5] == ["core", "torch", "separation", "splitmodel", "ace"]
    end = time.time() + 15
    client.post("/api/engine/restart")
    while len(ran) < 2 and time.time() < end:
        time.sleep(0.05)
    s = setup()
    assert len(ran) == 2 and s["installing"] == "ace" and not s["failed"]
    assert 0 < s["engines"]["ace"]["first"] < s["engines"]["ace"]["left"] - 9e9
    client.app.state.installer.close()
    assert client.app.state.installer.proc.poll() is not None
    time.sleep(0.3)
    assert len(ran) == 2 and not setup()["installing"]

    now = [1000.0]
    monkeypatch.setattr(progress, "time", type("T", (), dict(time=staticmethod(lambda: now[0]))))
    p = progress.Progress(engine.ENGINES["ace"], [["ACE-Step/Ace-Step1.5", 10 ** 10]])
    monkeypatch.setattr(p, "_measure", lambda step: p.fetched)
    p.fetched = 0
    p.line("==> downloading ACE-Step/Ace-Step1.5")

    def minutes(m, speed):
        out = False
        for _ in range(int(m * 30)):
            now[0] += 2
            p.fetched += 2 * speed
            p.look()
            out = out or p.stuck()
        return out
    assert not minutes(5, 5_000_000) and not minutes(5, 100_000) and minutes(5, 100_000)


def test_a_damaged_list_comes_back_from_its_copy(client):
    client.post("/api/shelf/styles", json=dict(title="My style", text="soul"))
    client.put("/api/settings", json=dict(drafts={"song": {"title": "Kept"}}))
    for name in ("shelf.json", "settings.json"):
        (client.lib.root / name).write_text('{"styles": [')                        # cut off, as by a power failure
    client.post("/api/shelf/lyrics", json=dict(title="Words", text="la"))
    assert client.lib.shelf()["styles"][0]["title"] == "My style"
    assert client.get("/api/settings").json()["drafts"]["song"]["title"] == "Kept"


def test_a_file_thats_open_for_a_moment_is_still_saved(tmp_path, monkeypatch):
    from stemforge.musicstudio import library
    real, tries = os.replace, []

    def busy(a, b):
        tries.append(1)
        if len(tries) < 4:
            raise PermissionError
        real(a, b)
    monkeypatch.setattr(library.os, "replace", busy)
    library.write_json(tmp_path / "x.json", {"a": "é"})
    assert library.read_json(tmp_path / "x.json") == {"a": "é"} and [p.name for p in tmp_path.iterdir()] == ["x.json"]


def test_a_song_thats_open_elsewhere_isnt_half_deleted(client, monkeypatch):
    from stemforge.musicstudio import library
    i = client.lib.new("audio", "T", "", {}, "", "done")["id"]

    def refuse(a, b):
        raise PermissionError
    with monkeypatch.context() as m:
        m.setattr(library.os, "replace", refuse)
        r = client.delete(f"/api/items/{i}")
    assert r.status_code == 409 and "open" in r.json()["detail"] and client.lib.get(i)["title"] == "T"
    assert client.delete(f"/api/items/{i}").status_code == 200 and not list(client.lib.root.glob(f"*{i}"))


def test_finishing_that_cant_start_says_so(client, monkeypatch):
    import numpy as np
    item = client.lib.new("audio", "T", "", {}, "", "done")
    sf.write(str(client.lib.dir(item["id"]) / "take_1.wav"), np.zeros((4800, 2)), 48000)
    client.lib.add_take(item["id"], 1, None)
    monkeypatch.setitem(sys.modules, "stemforge.pipeline", None)
    client.post(f"/api/items/{item['id']}/takes/1/finish", json={})
    end = time.time() + 10
    while client.lib.get(item["id"])["takes"][0]["finish"]["status"] in ("queued", "working") and time.time() < end:
        time.sleep(0.05)
    assert client.lib.get(item["id"])["takes"][0]["finish"]["status"] == "failed"
    assert client.delete(f"/api/items/{item['id']}").status_code == 200


def test_odd_requests_get_an_answer(client):
    i = client.lib.new("audio", "T", "", {}, "", "done")["id"]
    assert client.post("/api/create/song", json=[]).status_code == 422
    assert client.patch(f"/api/items/{i}", json=dict(title="  ")).status_code == 422
    assert client.patch(f"/api/items/{i}", json=dict(title=" a  b ")).json()["title"] == "a b"


def test_a_download_ends_with_the_studio(tmp_path):
    child = "import time; from stemforge.musicstudio.tied import tie; tie(); print('on', flush=True); time.sleep(30)"
    for tied, ends in ((True, True), (False, False)):
        env = {k: v for k, v in os.environ.items() if k != "HYPHENATED_TIED"} | ({"HYPHENATED_TIED": "1"} if tied else {})
        p = subprocess.Popen([sys.executable, "-c", child], cwd=engine.ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
        assert p.stdout.readline().strip() == b"on"
        time.sleep(0.7)
        assert p.poll() is None                                                    # not before
        p.stdin.close()
        try:
            p.wait(5 if ends else 1)
            assert ends
        except subprocess.TimeoutExpired:
            assert not ends
        p.kill()
        p.wait()


def test_an_engine_whose_programs_are_gone_is_installed_again(installs, monkeypatch):
    x, e, did = installs.x, engine.ENGINES["ace"], []
    args = type("A", (), dict(accept_terms=True, cpu=True))
    installs("ace")
    for p in e.dir.glob(".venv/**/python*"):
        p.unlink()
    monkeypatch.setattr(x, "_engine_env", lambda *a, **k: did.append("programs") or "python")
    monkeypatch.setattr(x, "_check", lambda *a: None)
    monkeypatch.setattr(x, "get_model", lambda repo, *a: did.append(repo))
    x.studio_engine("ace", args)
    assert did[0] == "programs" and len(did) == 4


def test_the_meter_sees_what_really_comes_in(tmp_path, monkeypatch):
    from stemforge.musicstudio import progress
    monkeypatch.setattr(engine, "ENGINES_ROOT", tmp_path)
    e, now = engine.ENGINES["ace"], [1e9]
    monkeypatch.setattr(progress, "time", type("T", (), dict(time=staticmethod(lambda: now[0]))))
    old = e.model_dir / ".cache/huggingface/download/x.incomplete"                 # from the older downloader
    old.parent.mkdir(parents=True)
    old.write_bytes(b"x" * 99_000_000)
    p = progress.Progress(e, [["ACE-Step/Ace-Step1.5", 100_000_000]])
    p.line("==> downloading ACE-Step/Ace-Step1.5")
    part = e.model_dir / "model.part"

    def run(seconds, at):
        stuck = False
        for _ in range(seconds // 2):
            now[0] += 2
            with open(part, "ab") as f:
                f.truncate(min(100_000_000, int(at(now[0] - 1e9))))
            p.look()
            stuck = stuck or p.stuck()
        return stuck
    run(40, lambda s: s * 1e6)
    assert 0.35 < 1 - p.left / p.total < 0.45 and 0.9e6 < p.rate < 1.1e6
    assert not run(1200, lambda s: s * 1e6)                                        # checking a big file isn't a slow download
    assert p.left < 200_000 and 0.9e6 < p.rate < 1.1e6


def test_whats_there_already_isnt_shown_as_to_download(tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "ENGINES_ROOT", tmp_path)
    left = lambda: engine.Installer().state()["engines"]["ace"]["left"]
    e, before = engine.ENGINES["ace"], left()
    for name, n in (("a.safetensors", 4_000_000_000), ("b.safetensors.12.part", 1_000_000_000), (".cache/x.incomplete", 2_000_000_000),
                    ("acestep-v15-sft/model.safetensors", 9_000_000_000)):                # more than there is counts as all of it
        f = e.model_dir / name
        f.parent.mkdir(parents=True, exist_ok=True)
        with open(f, "wb") as h:
            h.truncate(n)
    assert before - left() == 5_000_000_000 + 4_791_792_772


def test_a_restart_goes_on_when_something_survives_it(client, monkeypatch):
    """A program that was only just starting when its parent was stopped keeps the parent's output open."""
    monkeypatch.setattr(engine, "installed", lambda k: False)
    ran, real = [], engine._spawn
    child = "import time;time.sleep(20)"

    def spawn(cmd, **kw):
        ran.append(cmd)
        return real([sys.executable, "-c", "import subprocess,sys,time;subprocess.Popen([sys.executable,'-c','%s'],start_new_session=True,"
                                            "creationflags=%d);print('==> studio-ace-core',flush=True);time.sleep(60)" % (child, 0)], **kw)
    monkeypatch.setattr(engine, "_spawn", spawn)
    if engine.WIN:                                                                  # only the one that was seen
        monkeypatch.setattr(engine, "stop_all", lambda p: p.kill())
    client.post("/api/engine/ace/install")
    x = client.app.state.installer
    end = time.time() + 10
    while not x.log and time.time() < end:
        time.sleep(0.05)
    client.post("/api/engine/restart")
    end = time.time() + 10
    while len(ran) < 2 and time.time() < end:
        time.sleep(0.05)
    assert len(ran) == 2
    x.close()


def test_a_custom_voice_sings_every_kind_of_song(client, splitter, tmp_path):
    lib = client.lib
    voice = lib.new("audio", "Me", "Saved voice", dict(voice=True), "", "done")
    sf.write(str(lib.dir(voice["id"]) / "take_1.wav"), np.sin(np.arange(48000 * 6) / 30) * 0.3, 48000)
    lib.add_take(voice["id"], 1, None)
    mine = dict(singer=f"{voice['id']}/1", singer_strength=80, singer_octave=-1)
    sung = lambda s: s["status"] == "done" and all((t.get("voice") or {}).get("status") not in ("queued", "working") for t in s["takes"])

    made = []
    for model in ("ace", "yue", "song"):
        r = client.post("/api/create/song", json={**SONG, **mine, "model": model, "versions": 2})
        assert r.status_code == 200, r.text
        s = wait(client, r.json()["id"], lambda s: len(s["takes"]) == 4 and sung(s))
        assert [t["n"] for t in s["takes"]] == [1, 2, 3, 4] and [t.get("source") for t in s["takes"]] == [None, None, 1, 2]
        assert s["takes"][2]["how"] == "Sung by Me, strength 80%" and s["takes"][2]["sung"] and s["settings"]["singer_title"] == "Me"
        made.append(s["id"])
    heard = json.loads((lib.dir(voice["id"]) / "heard.json").read_text())
    assert (heard["strength"], heard["octave"], heard["sample_from"]) == (80, -1, 0) and heard["source"].endswith("lead.wav")

    for mode in ("cover", "section", "extend", "add", "band"):
        r = client.post("/api/create/remake", json=dict(source=f"{made[0]}/1", mode=mode, styles="soul", lyrics="[Verse]\nhey", end=3,
                                                        versions=1, **mine))
        assert r.status_code == 200, r.text
        assert wait(client, r.json()["id"], lambda s: len(s["takes"]) == 2 and sung(s))["takes"][1]["sung"]

    url = f"/api/items/{made[0]}/takes/1/sing"                                       # a song that's there already
    assert client.post(url, json=dict(mine, singer_strength=30)).status_code == 200
    s = wait(client, made[0], lambda s: len(s["takes"]) == 5 and sung(s))
    assert s["takes"][4]["how"] == "Sung by Me, strength 30%" and not list(lib.dir(made[0]).glob("*.part"))

    client.post(url, json=dict(mine, singer_strength=1))                             # what goes wrong leaves the song alone
    s = wait(client, made[0], sung)
    assert s["takes"][0]["voice"]["status"] == "failed" and "No voice" in s["takes"][0]["voice"]["message"] and len(s["takes"]) == 5
    client.post(url, json=dict(mine, singer_strength=2))
    wait(client, made[0], lambda s: s["takes"][0]["voice"]["status"] == "working")
    assert client.post(url, json=mine).status_code == 409 and client.delete(f"/api/items/{made[0]}").status_code == 409
    client.post(url + "/stop")
    assert wait(client, made[0], sung)["takes"][0]["voice"]["status"] == "stopped"


def test_a_custom_voice_needs_permission_and_singing(client, splitter):
    lib = client.lib
    i = lib.new("audio", "Someone", "Upload", {}, "", "done")["id"]
    sf.write(str(lib.dir(i) / "take_1.wav"), np.sin(np.arange(48000 * 6) / 30) * 0.3, 48000)
    lib.add_take(i, 1, None)
    ask = lambda **k: client.post("/api/create/song", json={**SONG, "versions": 1, "singer": f"{i}/1", **k})
    assert "permission" in ask().json()["detail"] and ask(allowed=True).status_code == 200
    assert "nobody sings" in ask(allowed=True, lyrics="[Intro]").json()["detail"]
    assert client.post(f"/api/items/{i}/takes/1/sing", json=dict(singer=f"{i}/1")).status_code == 422
    for bad in (dict(singer_strength=101), dict(singer_octave=2), dict(singer="nothing/1")):
        assert ask(allowed=True, **bad).status_code in (404, 422)
    remake = create.Remake(mode="add", source="a/1", instrument="drums", mix=False, singer="b/1")
    with pytest.raises(ValueError, match="no singing"):
        remake.request(30)


def test_the_new_voice_goes_where_the_old_one_was(tmp_path):
    sr, t = 48000, np.arange(48000 * 3) / 48000
    lead = np.stack([np.sin(2 * np.pi * 300 * t) * 0.3, np.sin(2 * np.pi * 300 * t) * 0.1], 1)
    rest = np.stack([np.sin(2 * np.pi * 90 * t) * 0.2] * 2, 1)
    for name, x, rate in (("lead", lead, sr), ("rest", rest, sr), ("new", np.sin(2 * np.pi * 300 * np.arange(24000 * 3) / 24000) * 0.05, 24000)):
        sf.write(str(tmp_path / f"{name}.wav"), x, rate, subtype="FLOAT")
    stems.resing(tmp_path / "lead.wav", tmp_path / "new.wav", tmp_path / "rest.wav", tmp_path / "out.wav")
    y, r = sf.read(str(tmp_path / "out.wav"))
    assert r == sr and y.shape == lead.shape and abs(y - lead - rest)[2000:-2000].max() < 0.01


def test_custom_voices_are_only_offered_when_they_can_sing(client, tmp_path, monkeypatch):
    assert client.get("/api/state").json()["can_sing"]
    monkeypatch.setattr(engine, "RUNNERS", tmp_path)
    assert not client.get("/api/state").json()["can_sing"]
    r = client.post("/api/create/song", json={**SONG, "singer": "a/1"})
    assert r.status_code == 409 and "aren't part" in r.json()["detail"]
