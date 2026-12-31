"""Speech with Parler-TTS. It reads about 30 seconds at a time, so longer scripts are read in pieces by the same named
speaker and joined with short pauses."""

import re

from _common import device, run, save_wav, say


def pieces(script, limit=220):
    """(text, pause after it in seconds). Splits at paragraphs and sentences, and inside very long sentences."""
    out = []
    for para in re.split(r"\n\s*\n", script.strip()):
        line = ""
        for s in re.split(r"(?<=[.!?…])\s+", " ".join(para.split())):
            while len(s) > limit:
                cut = max(s.rfind(c, 0, limit) for c in ",;: ")
                cut = cut + 1 if cut > 0 else limit
                if line:
                    out.append((line, 0.25))
                    line = ""
                out.append((s[:cut].strip(), 0.08))
                s = s[cut:].strip()
            if line and len(line) + len(s) > limit:
                out.append((line, 0.25))
                line = ""
            line = f"{line} {s}".strip()
        if line:
            out.append((line, 0.6))
    return out


def main(req):
    import numpy as np
    import torch
    from pathlib import Path
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer

    name, _ = device(torch)
    say(stage="Loading the model", progress=0)
    models = Path(req["models"])
    model = ParlerTTSForConditionalGeneration.from_pretrained(models / "parler").to(name)
    words = AutoTokenizer.from_pretrained(models / "parler")
    about = AutoTokenizer.from_pretrained(models / "describer")
    parts, rate = pieces(req["script"]), model.config.sampling_rate
    d = about(req["description"], return_tensors="pt").to(name)
    with torch.no_grad():
        for t in req["plan"]:
            audio = []
            for i, (text, pause) in enumerate(parts):
                say(stage="Speaking", take=t["n"], progress=round(i / len(parts), 4))
                torch.manual_seed(t["seed"])
                p = words(text, return_tensors="pt").to(name)
                x = model.generate(input_ids=d.input_ids, attention_mask=d.attention_mask,
                                   prompt_input_ids=p.input_ids, prompt_attention_mask=p.attention_mask,
                                   do_sample=True, temperature=float(t["temperature"]))
                audio += [x.float().cpu().numpy().reshape(-1), np.zeros(int(pause * rate), dtype=np.float32)]
            save_wav(req["out_dir"], t["n"], np.concatenate(audio)[None], rate)
            say(done=t["n"], seed=t["seed"])


if __name__ == "__main__":
    run(main)
