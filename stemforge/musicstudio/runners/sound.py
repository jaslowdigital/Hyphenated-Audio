"""Sound effects, one-shots and loops with MOSS-SoundEffect."""

import numpy as np

from _common import device, run, save_wav, say, steps


def one_shot(x, rate):
    """Trim the silence around a hit and fade its tail, so it triggers on time in a sampler. x: (channels, samples)."""
    level = np.max(np.abs(x), axis=0)
    loud = np.flatnonzero(level > max(1e-4, float(level.max()) * 0.01))
    if not len(loud):
        return x
    x = x[:, max(0, loud[0] - int(0.002 * rate)):loud[-1] + int(0.05 * rate)].copy()
    n = min(x.shape[1], int(0.03 * rate))
    x[:, -n:] *= np.linspace(1, 0, n)
    return x


def loop(x, rate, seconds):
    """Exactly `seconds` long, with what follows the end faded into the start, so it repeats without a click."""
    n = min(int(round(seconds * rate)), x.shape[1])
    extra = min(x.shape[1] - n, n // 2, int(0.25 * rate))
    y = x[:, :n].copy()
    if extra > 0:
        up = np.linspace(0, 1, extra)
        y[:, :extra] = y[:, :extra] * np.sqrt(up) + x[:, n:n + extra] * np.sqrt(1 - up)
    return y


def main(req):
    import torch
    from moss_soundeffect_v2 import MossSoundEffectPipeline

    name, dtype = device(torch)
    say(stage="Loading the model", progress=0)
    pipe = MossSoundEffectPipeline.from_pretrained(req["models"], torch_dtype=dtype, device=name)
    seconds, looped = float(req["seconds"]), req["type"] == "loop"
    now = {"take": 1}
    for t in req["plan"]:
        now["take"] = t["n"]
        x = pipe(prompt=req["prompt"], negative_prompt=req["exclude"], seed=t["seed"], cfg_scale=float(req["guidance"]),
                 seconds=min(30.0, seconds + 0.5) if looped else seconds,
                 num_inference_steps=int(req["steps"]), progress_bar_cmd=steps("Making the sound", lambda: now["take"]))
        rate = pipe.sample_rate if hasattr(pipe, "sample_rate") else 48000
        x = x[0].float().cpu().numpy()
        x = loop(x, rate, seconds) if looped else one_shot(x, rate)
        save_wav(req["out_dir"], t["n"], x, rate)
        say(done=t["n"], seed=t["seed"])


if __name__ == "__main__":
    run(main)
