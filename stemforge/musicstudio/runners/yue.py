"""Songs with YuE2. It writes a score first (melody and chords, in ABC notation), then performs it. The score is saved
next to each version, so the same melody can be edited or played again in another style.

Turbo is YuE2-Turbo's way of performing several versions in one go. It's the same model, in a package with the same
name, so it's kept in its own folder and only one of the two is loaded."""

import sys
import time
from pathlib import Path

from _common import device, run, save_wav, say

sys.path.append(str(Path(__file__).resolve().parents[1]))
import score                                            # noqa: E402  (needs only Python itself)


def play_instrument(abc):
    """The score with any sung notes given to an instrument, or as it was if it can't be read."""
    try:
        return score.instrumental(abc)
    except score.AbcError as e:
        print("score left as it was:", e)
        return abc


def keep(req, t, abc, audio):
    if abc:
        (Path(req["out_dir"]) / f"take_{t['n']}.abc").write_text(abc, encoding="utf-8")
    save_wav(req["out_dir"], t["n"], audio.T, 48000)
    say(done=t["n"], seed=t["seed"])


def can_turbo(req, gib):
    return (req["turbo"] and len(req["plan"]) > 1 and gib >= 22 and req["guidance"] == 1 and req["plan_mode"] != "off"
            and len({t["temperature"] for t in req["plan"]}) == 1 and (Path(req["models"]).parent / "turbo" / "yue2").is_dir())


def turbo(req, name, gib):
    """Every version at once. True if it worked; False if there wasn't room, so they're made one by one instead."""
    import torch
    root, folder = Path(req["models"]), str(Path(req["models"]).parent / "turbo")
    sys.path.insert(0, folder)
    pipe = None
    try:
        from yue2 import YuE2Pipeline
        say(stage="Loading the model", progress=0)
        pipe = YuE2Pipeline.from_pretrained(str(root / "YuE2-3B"), vae=str(root / "YuE2-Vae"), device=name,
                                            local_files_only=True, progress=False, memory_budget_gib=gib,
                                            resident_models=True, verify_hashes=False)
        song = dict(style=req["style"], lyrics=req["lyrics"], cot=req["plan_mode"], cfg_scale=req["guidance"])
        songs = [dict(song, seed=t["seed"], abc=req["score"] or None) for t in req["plan"]]
        now = dict(phase="", count=0, at=0.0)

        def token(_, phase, __):
            if phase != now["phase"]:
                now.update(phase=phase, count=0)
            now["count"] += 1
            if time.time() - now["at"] > 0.5:
                now["at"] = time.time()
                say(stage="Writing the scores" if phase == "abc" else "Composing all versions together", take=1,
                    progress=round(min(0.95, now["count"] / len(songs) / (1500 if phase == "abc" else 5000)), 3))

        def stage(what):
            part, _, row = what.partition(":")
            if row:
                say(stage="Recording", take=int(row) + 1, progress=0.8 if part == "decode" else 0.0)
        if req["instrumental"] and not req["score"]:
            for s in songs:
                plan = pipe.plan(**{**s, "abc": None}, on_token=lambda phase, x: token(0, phase, x))
                if plan.truncated:
                    return False
                s["abc"] = play_instrument(plan.abc)
        for t, made in zip(req["plan"], pipe.generate_batch(songs, semantic_sampling={"temperature": req["plan"][0]["temperature"]},
                                                            on_token=token, on_stage=stage)):
            keep(req, t, made.abc, made.audio)
        return True
    except (ValueError, MemoryError, torch.cuda.OutOfMemoryError) as e:     # its own check for room raises ValueError
        print("Turbo wasn't possible, making one at a time:", e)
        return False
    finally:
        if pipe is not None:
            pipe.close()
        sys.path.remove(folder)
        for m in [m for m in sys.modules if m.split(".")[0] == "yue2"]:
            del sys.modules[m]


def main(req):
    import gc

    import torch

    name, _ = device(torch)
    gib = torch.cuda.get_device_properties(0).total_memory / 2**30 if name == "cuda" else 24
    if name == "cuda" and can_turbo(req, gib):
        if turbo(req, name, gib):
            return
        gc.collect()
        torch.cuda.empty_cache()
    from yue2 import YuE2Pipeline
    now = dict(take=1, count=0, at=0.0)

    def token(phase, _):
        now["count"] += 1
        if time.time() - now["at"] > 0.5:               # how long a song gets isn't known in advance: this is a guess
            now["at"] = time.time()
            likely = 1500 if phase == "abc" else 5000
            say(stage="Writing the score" if phase == "abc" else "Composing", take=now["take"],
                progress=round(min(0.95, now["count"] / likely), 3))

    say(stage="Loading the model", progress=0)
    root = Path(req["models"])
    pipe = YuE2Pipeline.from_pretrained(str(root / "YuE2-3B"), vae=str(root / "YuE2-Vae"), device=name,
                                        local_files_only=True, progress=False, memory_budget_gib=gib,
                                        low_vram=gib < 22, verify_hashes=False)
    with pipe:
        for t in req["plan"]:
            now.update(take=t["n"], count=0)
            plan = pipe.plan(style=req["style"], lyrics=req["lyrics"], cot=req["plan_mode"], abc=req["score"] or None,
                             seed=t["seed"], cfg_scale=req["guidance"], on_token=token)
            if req["instrumental"] and plan.abc and not plan.truncated:
                sheet = play_instrument(plan.abc)
                if sheet != plan.abc:
                    plan = pipe.plan(style=req["style"], lyrics=req["lyrics"], cot=req["plan_mode"], abc=sheet,
                                     seed=t["seed"], cfg_scale=req["guidance"], on_token=token)
            now["count"] = 0
            song = pipe.generate_semantic(plan, sampling={"temperature": t["temperature"]}, on_token=token)
            part = lambda a, b: lambda done, total: say(stage="Recording", take=t["n"],
                                                        progress=round(a + (b - a) * done / max(1, total), 3))
            audio = pipe.decode(pipe.synthesize(song, on_progress=part(0, 0.8)), on_progress=part(0.8, 1))
            keep(req, t, plan.abc, audio)


if __name__ == "__main__":
    run(main)
