"""Songs with YuE2. It writes a score first (melody and chords, in ABC notation), then performs it. The score is saved
next to each version, so the same melody can be edited or played again in another style."""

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


def main(req):
    import torch
    from yue2 import YuE2Pipeline

    name, _ = device(torch)
    gib = torch.cuda.get_device_properties(0).total_memory / 2**30 if name == "cuda" else 24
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
