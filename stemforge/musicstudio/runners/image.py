"""Images with Z-Image Turbo."""

import os
from pathlib import Path

from _common import device, run, say


def main(req):
    import torch
    from diffusers import ZImagePipeline

    name, dtype = device(torch)
    say(stage="Loading the model", progress=0)
    pipe = ZImagePipeline.from_pretrained(req["models"], torch_dtype=dtype)
    if name == "cuda":
        pipe.enable_model_cpu_offload()                 # only the part in use sits in graphics memory
    else:
        pipe.to(name)
    pipe.set_progress_bar_config(disable=True)
    for t in req["plan"]:
        def step(p, i, when, kw, n=t["n"]):
            say(stage="Drawing", take=n, progress=round((i + 1) / 9, 3))
            return kw
        say(stage="Drawing", take=t["n"], progress=0)
        img = pipe(prompt=req["prompt"], width=req["width"], height=req["height"], num_inference_steps=9,
                   guidance_scale=0.0, generator=torch.Generator("cpu").manual_seed(t["seed"]),
                   callback_on_step_end=step).images[0]
        out = Path(req["out_dir"])
        img.save(out / f"take_{t['n']}.part", format="PNG")
        os.replace(out / f"take_{t['n']}.part", out / f"take_{t['n']}.png")
        say(done=t["n"], seed=t["seed"])


if __name__ == "__main__":
    run(main)
