"""Speech in a voice taken from a short recording, with Chatterbox, and writing down recordings, with Whisper.

Chatterbox puts an inaudible watermark in everything it says, so it can be recognised as made by a computer."""

import shutil
import subprocess
from pathlib import Path

from _common import device, run, save_wav, say
from speech import pieces


def tempo(x, rate, factor):
    """Faster or slower at the same pitch. x: mono."""
    import numpy as np
    factor = min(2.0, max(0.5, factor))
    if abs(factor - 1) < 0.02 or not len(x):
        return x
    ff = shutil.which("ffmpeg")
    if not ff:
        print("FFmpeg isn't installed, so the speed stays as it was")
        return x
    r = subprocess.run([ff, "-v", "error", "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "-", "-af", f"atempo={factor:.4f}",
                        "-f", "f32le", "-"], input=x.astype("<f4").tobytes(), capture_output=True)
    if r.returncode:
        raise RuntimeError("FFmpeg couldn't change the speed: " + r.stderr.decode(errors="replace")[-200:])
    return np.frombuffer(r.stdout, dtype="<f4").copy()


def place(parts, rate):
    """Puts timed lines at their own times. parts: [(samples, start in seconds, room in seconds or None)]. A line that's
    longer than its room is spoken up to 1.5 times faster."""
    import numpy as np
    done = []
    for x, start, room in parts:
        if room and len(x) > room * rate:
            x = tempo(x, rate, min(1.5, len(x) / (room * rate)))
        done.append((int(start * rate), x))
    whole = np.zeros(max(a + len(x) for a, x in done), dtype=np.float32)
    for a, x in done:
        whole[a:a + len(x)] += x
    return whole


def srt(chunks):
    """Whisper's timed pieces as subtitles."""
    def at(v):
        ms = round(v * 1000)
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    out = []
    for c in chunks:
        a, b = c["timestamp"]
        text = c["text"].strip()
        if text and a is not None:
            out.append(f"{len(out) + 1}\n{at(a)} --> {at(b if b is not None and b > a else a + 2)}\n{text}")
    return "\n\n".join(out)


def mono(path, start=0, seconds=None):
    import soundfile as sf
    with sf.SoundFile(path) as f:
        f.seek(min(f.frames, int(start * f.samplerate)))
        x = f.read(-1 if seconds is None else int(seconds * f.samplerate), dtype="float32", always_2d=True).mean(axis=1)
        return x, f.samplerate


def write_down(req):
    import librosa
    import torch
    from transformers import pipeline

    name, dtype = device(torch)
    say(stage="Loading the model", progress=0)
    ear = pipeline("automatic-speech-recognition", model=str(Path(req["models"]) / "whisper"), dtype=dtype, device=name)
    x, rate = mono(req["source"])
    say(stage="Listening", progress=0.2)
    how = {"task": "transcribe", **({"language": req["language"]} if req["language"] else {})}
    heard = ear({"raw": librosa.resample(x, orig_sr=rate, target_sr=16000), "sampling_rate": 16000}, return_timestamps=True,
                generate_kwargs=how)
    if not heard["text"].strip():
        raise ValueError("No words were heard in this recording.")
    say(text={"script": heard["text"].strip(), "timed": srt(heard.get("chunks") or [])})


def speak(req):
    import numpy as np
    import soundfile as sf
    import torch
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS

    name, _ = device(torch)
    say(stage="Loading the model", progress=0)
    tts = ChatterboxMultilingualTTS.from_local(Path(req["models"]) / "chatterbox", name)
    if req["sample"]:
        x, rate = mono(req["sample"], req["sample_from"], 30)
        if len(x) < 5 * rate:
            raise ValueError("The voice sample is too short. Use 10 to 30 seconds of clear talking.")
        ref = Path(req["out_dir"]) / "voice.part.wav"
        sf.write(str(ref), x, rate)
        try:
            tts.prepare_conditionals(str(ref), exaggeration=req["feeling"])
        finally:
            ref.unlink(missing_ok=True)
    # each line, cut into what the model can say in one breath: [(text, pause after it)], start, room
    lines = [(pieces(text, 280), start, room) for text, start, room in req["lines"]]
    total, rate = sum(len(p) for p, _, _ in lines), tts.sr
    for t in req["plan"]:
        torch.manual_seed(t["seed"])
        made, parts = 0, []
        for cut, start, room in lines:
            line = []
            for i, (text, pause) in enumerate(cut):
                say(stage="Speaking", take=t["n"], progress=round(made / total, 4))
                x = tts.generate(text, language_id=req["language"], exaggeration=req["feeling"], cfg_weight=req["hold"],
                                 temperature=t["temperature"])
                line.append(x.float().cpu().numpy().reshape(-1))
                if i < len(cut) - 1:
                    line.append(np.zeros(int(pause * rate), dtype=np.float32))
                made += 1
            parts.append((tempo(np.concatenate(line), rate, req["speed"]), start, room))
        save_wav(req["out_dir"], t["n"], place(parts, rate)[None], rate)
        say(done=t["n"], seed=t["seed"])


if __name__ == "__main__":
    run(lambda req: write_down(req) if req.get("task") == "transcribe" else speak(req))
