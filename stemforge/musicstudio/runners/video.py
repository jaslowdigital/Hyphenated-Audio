"""Video clips with Wan 2.2 TI2V 5B. The model makes up to 5 seconds at a time; longer clips continue from the last
frame of the part before."""

import os
from pathlib import Path

from _common import device, run, say

FPS = 24
PART = 121                                              # frames: 5 seconds


def parts(seconds):
    """Frame counts of each part. They must be 4k+1; every part after the first repeats one frame."""
    left, out = int(round(seconds * FPS)) + 1, []
    while left > 1:
        n = min(PART, left)
        n = max(17, (n - 1 + 3) // 4 * 4 + 1)
        out.append(n)
        left -= n - 1
    return out


def main(req):
    import imageio
    import numpy as np
    import torch
    from diffusers import AutoencoderKLWan, WanImageToVideoPipeline, WanPipeline
    from PIL import Image, ImageOps

    name, dtype = device(torch)
    say(stage="Loading the model", progress=0)
    vae = AutoencoderKLWan.from_pretrained(req["models"], subfolder="vae", torch_dtype=torch.float32)
    text = WanPipeline.from_pretrained(req["models"], vae=vae, torch_dtype=dtype)
    still = WanImageToVideoPipeline(**text.components, expand_timesteps=True)
    size = (req["width"], req["height"])
    plan, count = parts(req["seconds"]), int(req["steps"])

    def render(pipe, **kw):
        if name == "cuda":
            pipe.enable_model_cpu_offload()             # only the part in use sits in graphics memory
        else:
            pipe.to(name)
        pipe.set_progress_bar_config(disable=True)
        return pipe(prompt=req["prompt"], negative_prompt=req["exclude"], width=size[0], height=size[1],
                    num_inference_steps=count, guidance_scale=5.0, output_type="np", **kw).frames[0]

    for t in req["plan"]:
        frames = []
        start = ImageOps.fit(Image.open(req["start"]).convert("RGB"), size) if req.get("start") else None
        gen = torch.Generator("cpu").manual_seed(t["seed"])
        for i, n in enumerate(plan):
            def step(p, k, when, kw, i=i, take=t["n"]):
                say(stage="Filming", take=take, progress=round((i + (k + 1) / count) / len(plan), 4))
                return kw
            say(stage="Filming", take=t["n"], progress=round(i / len(plan), 4))
            kw = dict(num_frames=n, generator=gen, callback_on_step_end=step)
            clip = render(still, image=start, **kw) if start is not None else render(text, **kw)
            clip = (np.clip(clip, 0, 1) * 255).round().astype(np.uint8)
            frames.extend(clip if i == 0 else clip[1:])
            start = Image.fromarray(clip[-1])
        out = Path(req["out_dir"])
        tmp = out / f"part_{t['n']}.mp4"
        with imageio.get_writer(str(tmp), fps=FPS, codec="libx264", quality=8, macro_block_size=None) as w:
            for f in frames[:int(round(req["seconds"] * FPS))]:
                w.append_data(f)
        os.replace(tmp, out / f"take_{t['n']}.mp4")
        say(done=t["n"], seed=t["seed"])


if __name__ == "__main__":
    run(main)
