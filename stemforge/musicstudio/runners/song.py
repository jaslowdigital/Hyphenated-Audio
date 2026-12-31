"""Songs with HeartMuLa. All takes are composed first, then the composing model is dropped before the audio model
loads, so only one of the two is ever in graphics memory."""

import gc

from _common import device, run, save_wav, say, steps


def main(req):
    import torch
    from heartlib import HeartMuLaGenPipeline
    from heartlib.pipelines import music_generation

    name, dtype = device(torch)
    dev = torch.device(name)
    now = {"take": 1}
    music_generation.tqdm = steps("Composing", lambda: now["take"])

    class Pipeline(HeartMuLaGenPipeline):
        def _apply_compile(self, model):
            pass

        def _unload(self):                              # called after every song: keep the model for the next take
            pass

        def drop(self):
            self._mula = None
            gc.collect()
            if name == "cuda":
                torch.cuda.empty_cache()

    say(stage="Loading the model", progress=0)
    pipe = Pipeline.from_pretrained(req["models"], device=dev, dtype={"mula": dtype, "codec": torch.float32},
                                    version="3B", lazy_load=True)
    cfg = float(req["guidance"])
    songs = []
    with torch.no_grad():
        inputs = pipe.preprocess({"lyrics": req["lyrics"], "tags": ",".join(req["tags"])}, cfg_scale=cfg)
        for t in req["plan"]:
            now["take"] = t["n"]
            torch.manual_seed(t["seed"])
            frames = pipe._forward(inputs, max_audio_length_ms=int(req["seconds"] * 1000), cfg_scale=cfg,
                                   temperature=float(t["temperature"]), topk=int(t["topk"]))["frames"]
            songs.append((t, frames.cpu()))
        pipe.drop()
        for i, (t, frames) in enumerate(songs):
            say(stage="Recording", take=t["n"], progress=round(i / len(songs), 4))
            wav = pipe.codec.detokenize(frames.to(dev), num_steps=int(req["decode_steps"]), disable_progress=True)
            save_wav(req["out_dir"], t["n"], wav.float().cpu().numpy(), 48000)
            say(done=t["n"], seed=t["seed"])


if __name__ == "__main__":
    run(main)
