"""Songs, remakes, and writing help with ACE-Step 1.5. Its "turbo" model does most of the work, "sft" does Max mode,
and "base" is the only one that can add instruments to existing music."""

import os
from pathlib import Path

from _common import device, run, save_wav, say

TURBO, SFT, BASE = "acestep-v15-turbo", "acestep-v15-sft", "acestep-v15-base"
LM = "acestep-5Hz-lm-1.7B"


def params_for(req, take):
    """request.json -> ACE-Step's own parameters, for one version."""
    task, best = req["task"], req["model"] != TURBO
    p = dict(task_type=task, caption=req["caption"], lyrics=req["lyrics"], instrumental=req["instrumental"],
             vocal_language=req.get("language") or "unknown", bpm=req.get("bpm") or None, keyscale=req.get("key") or "",
             duration=float(req.get("seconds") or -1), inference_steps=50 if best else 8, shift=1.0 if best else 3.0,
             guidance_scale=float(req.get("guidance", 7.0)), seed=take["seed"], thinking=task == "text2music",
             use_cot_caption=False, lm_temperature=float(take.get("temperature", 0.85)),
             lm_cfg_scale=float(req.get("lm_guidance", 2.0)), lm_negative_prompt=req.get("exclude") or "NO USER INPUT")
    if req.get("reference"):
        p["reference_audio"] = req["reference"]
    if task != "text2music":
        p["src_audio"] = req["source"]
    if task == "cover":
        p["audio_cover_strength"] = float(req["closeness"])
    if task == "repaint":
        p.update(repainting_start=float(req["start"]), repainting_end=float(req["end"]), chunk_mask_mode="explicit",
                 repaint_mode="balanced", repaint_strength=float(req["keep"]))
    if task == "lego":
        p.update(repainting_start=0.0, repainting_end=-1,
                 instruction=f"Generate the {req['instruments'][0].upper()} track based on the audio context:")
    if task == "extract":
        p["instruction"] = f"Extract the {take['track'].upper()} track from the audio:"
    if task == "complete":
        p["instruction"] = f"Complete the input track with {' | '.join(x.upper() for x in req['instruments'])}:"
    return p


def blend(new, old):
    """The new part on top of the original, turned down only if the sum would clip. Both (channels, samples)."""
    import numpy as np
    n = max(new.shape[1], old.shape[1])
    y = sum(np.pad(x, ((0, 0), (0, n - x.shape[1]))) for x in (new, old))
    return y * min(1.0, 0.97 / max(float(np.abs(y).max()), 1e-9))


kept = {}          # the loaded models, for the next song


def main(req):
    os.environ["ACESTEP_CHECKPOINTS_DIR"] = req["models"]
    import torch
    from acestep.inference import (GenerationConfig, GenerationParams, create_sample, format_sample, generate_music,
                                   understand_music)

    name, _ = device(torch)
    room = torch.cuda.get_device_properties(0).total_memory if name == "cuda" else float("inf")
    # the song model takes about 4.5 GB and the planner 3.5 GB: under 13 GB, only the one that's working is on the card
    small, tight = room < 20e9, room < 13e9
    task = req["task"]

    def forget(*names):
        for n in names:
            kept.pop(n, None)
        if name == "cuda":
            import gc
            gc.collect()
            torch.cuda.empty_cache()

    def dit():
        from acestep.handler import AceStepHandler
        wanted = req.get("model", TURBO)
        if kept.get("dit", ("",))[0] == wanted:
            return kept["dit"][1]
        forget("dit")
        h = AceStepHandler()
        status, ok = h.initialize_service(project_root=str(Path(req["out_dir"])), config_path=wanted,
                                          device=name, offload_to_cpu=small, offload_dit_to_cpu=tight)
        if not ok:
            raise RuntimeError(status)
        kept["dit"] = (wanted, h)
        return h

    def lm():
        from acestep.llm_inference import LLMHandler
        if "lm" in kept:
            return kept["lm"]
        h = LLMHandler()
        status, ok = h.initialize(checkpoint_dir=req["models"], lm_model_path=LM, backend="pt", device=name,
                                  offload_to_cpu=small)
        if not ok:
            raise RuntimeError(status)
        kept["lm"] = h
        return h

    say(stage="Loading the model" if not kept else "Starting", progress=0)
    if task in ("write", "listen"):
        if task == "write":
            writer = lm()
            say(stage="Writing", progress=0.3)
            if req.get("lyrics"):                       # words are there already: work out a fitting sound
                r = format_sample(writer, req["idea"], req["lyrics"])
            else:
                r = create_sample(writer, req["idea"], instrumental=req["instrumental"],
                                  vocal_language=req.get("language") or None)
        else:
            ears = dit()
            say(stage="Listening", progress=0.2)
            codes = ears.convert_src_audio_to_codes(req["source"])
            if not codes.startswith("<|audio_code_"):
                raise RuntimeError("The song couldn't be read. " + codes.splitlines()[0].lstrip("❌ "))
            del ears
            if not tight:                               # when it's tight, it has left the card by itself
                forget("dit")
            say(stage="Writing down the words", progress=0.5)
            r = understand_music(lm(), codes)
        if not r.success:
            raise RuntimeError(r.error or r.status_message)
        words = "" if r.lyrics.strip().lower() in ("[instrumental]", "[inst]") else r.lyrics.strip()
        return say(text=dict(styles=r.caption.strip(), lyrics=words, bpm=int(r.bpm or 0), key=r.keyscale or "",
                             language=r.language or "", seconds=int(r.duration or 0)))

    model = dit()
    writer = lm() if task == "text2music" else None
    old = None
    if req.get("mix"):
        import soundfile as sf
        old = sf.read(req["source"], dtype="float32", always_2d=True)[0].T
    for t in req["plan"]:
        def progress(value=0.0, desc=None, *a, **k):
            if isinstance(value, (int, float)):
                say(stage="Recording" if value >= 0.8 else "Composing", take=t["n"], progress=round(min(1.0, value), 3))
        progress(0.0)
        r = generate_music(model, writer, GenerationParams(**params_for(req, t)),
                           GenerationConfig(batch_size=1, use_random_seed=False, seeds=[t["seed"]]), None, progress)
        if not r.success or not r.audios:
            raise RuntimeError(r.error or r.status_message or "The model made nothing.")
        x = r.audios[0]["tensor"].float().cpu().numpy()
        save_wav(req["out_dir"], t["n"], blend(x, old) if old is not None else x, r.audios[0]["sample_rate"])
        say(done=t["n"], seed=t["seed"])


if __name__ == "__main__":
    run(main, stay=True)
