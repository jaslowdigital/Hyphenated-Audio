"""Takes a song apart into instruments. The separator runs as its own process (this file), so stopping works at once
and the graphics card is free again afterwards.

BS-RoFormer SW gives vocals, drums, bass, guitar, piano and the rest; a second model tells the lead voice from the
backing voices. Those parts are cut out of the recording itself, so together they add up to the song. Instruments
neither model knows (strings, brass and so on) are played again by the Fast engine, listening to the song."""

import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

PARTS = {"lead": "Lead Vocal", "backing": "Backing Vocals", "drums": "Drums", "bass": "Bass", "guitar": "Guitar",
         "piano": "Piano", "other": "Everything Else"}
REDRAWN = {"percussion": "Percussion", "strings": "Strings", "synth": "Synth", "brass": "Brass",
           "woodwinds": "Woodwinds", "fx": "Effects"}
KARAOKE = "mel_band_roformer_karaoke_aufr33_viperx_sdr_10.1956.ckpt"
FEEL = {"lead": "vocals", "backing": "vocals", "percussion": "drums"}      # what the MIDI writer should listen for
SILENT = 0.004


def name_of(key: str) -> str:
    return f"Everything but {name_of(key[4:])}" if key.startswith("not-") else (PARTS | REDRAWN)[key]


def fit(path: Path, sr: int, frames: int):
    """A part as the song has it: same rate, same length, stereo."""
    import numpy as np
    import soundfile as sf
    from scipy.signal import resample_poly
    x, r = sf.read(str(path), dtype="float32", always_2d=True)
    if r != sr:
        x = resample_poly(x, sr, r, axis=0).astype("float32")
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    return np.pad(x[:frames, :2], ((0, max(0, frames - len(x))), (0, 0)))


def voices(vocals: Path, out: Path) -> dict[str, Path]:
    """The lead voice and the voices behind it."""
    from audio_separator.separator import Separator

    from ..restore import cuda
    out.mkdir()
    src = out / "singing.wav"                             # a name that can't be mistaken for a part's
    shutil.copy(vocals, src)
    sep = Separator(output_dir=str(out), output_format="WAV", use_autocast=cuda())
    sep.load_model(model_filename=KARAOKE)
    got = {}
    for f in sep.separate(str(src)):
        kind = re.search(r"\((vocals|instrumental)\)", Path(f).name, re.I)
        if kind:
            got["lead" if kind[1].lower() == "vocals" else "backing"] = out / Path(f).name
    return got


def split(src: Path, out: Path, want: list[str], rest: bool, say=lambda **k: None) -> list[str]:
    """Writes <part>.wav for each part in `want`, or for every part that can be heard when it's empty.
    rest: also the song without the one part."""
    import soundfile as sf

    from .. import separate as splitter
    with tempfile.TemporaryDirectory(prefix="hyph_split_", ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        info = sf.info(str(src))
        song = tmp / "song.wav"
        shutil.copy(src, song)
        say(stage="Separating the instruments", progress=0.1)
        got = splitter.separate(song, tmp / "parts", log=print, quality="best")
        if not got:
            raise RuntimeError("Stem splitting isn't installed. It comes with the first song engine you install.")
        need = set(want or PARTS)
        if need & {"lead", "backing"} and "vocals" in got:
            say(stage="Separating the voices", progress=0.6)
            got.update(voices(got["vocals"], tmp / "voices"))
        say(stage="Saving the parts", progress=0.9)
        mix, wrote = fit(song, info.samplerate, info.frames), []
        for key in PARTS:
            if key not in need or key not in got:
                continue
            x = fit(got[key], info.samplerate, info.frames)
            if not want and abs(x).max() < SILENT:
                continue
            sf.write(str(out / f"{key}.wav"), x, info.samplerate, subtype="PCM_24")
            wrote.append(key)
            if rest:
                sf.write(str(out / f"not-{key}.wav"), mix - x, info.samplerate, subtype="PCM_24")
                wrote.append(f"not-{key}")
        missing = [name_of(k) for k in want if k not in wrote]
        if missing:
            raise RuntimeError(f"{' and '.join(missing)} couldn't be separated. The better model has to be downloaded "
                               "first: connect to the internet and try again.")
        if not wrote:
            raise RuntimeError("No instruments were found in this song.")
        return wrote


def resing(lead: Path, sung: Path, rest: Path, out: Path) -> None:
    """The song with its lead voice sung by someone else: as loud as the first singer, and in the same place."""
    import numpy as np
    import soundfile as sf
    from scipy.signal import butter, sosfiltfilt
    i = sf.info(str(rest))
    old, new, music = (fit(p, i.samplerate, i.frames) for p in (lead, sung, rest))
    hear = lambda x: float(np.sqrt(np.mean(np.square(x, dtype="float64"))))
    size = hear(new[:, 0])
    if size < 1e-5:
        raise RuntimeError("The new voice came out silent. Try another part of its recording.")
    y = new * np.clip([hear(old[:, c]) / size for c in (0, 1)], 0, 8).astype("float32")
    if i.samplerate >= 32000:                             # the voice model stops at 12 kHz. The air above it is the first singer's
        y += sosfiltfilt(butter(6, 11500, "highpass", fs=i.samplerate, output="sos"), old, axis=0).astype("float32")
    y += music
    top = float(abs(y).max())
    sf.write(str(out), y if top <= 0.99 else y * (0.99 / top), i.samplerate, subtype="PCM_24", format="WAV")


def midi(part: Path, song: Path, key: str, out: Path) -> Path | None:
    """The part's notes, or None when there are none."""
    from ..audio_io import SAMPLE_RATE, load_audio
    from ..transcribe import estimate_tempo, transcribe, write_midi
    tempo = estimate_tempo(load_audio(song), SAMPLE_RATE)
    inst = transcribe(part, load_audio(part), SAMPLE_RATE, FEEL.get(key, key), tempo, name=name_of(key))
    if inst is None or not inst.notes:
        return None
    inst.name = name_of(key)
    return write_midi([inst], tempo, out)


def join_midi(files: list[Path], out: Path) -> Path:
    import pretty_midi
    songs = [pretty_midi.PrettyMIDI(str(f)) for f in files]
    all_ = pretty_midi.PrettyMIDI(initial_tempo=float(songs[0].get_tempo_changes()[1][0]))
    for s in songs:
        all_.instruments.extend(s.instruments)
    all_.write(str(out))
    return out


def main():
    from .tied import tie
    tie()
    req = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))

    def say(**k):
        print(json.dumps(k), flush=True)
    try:
        say(parts=split(Path(req["src"]), Path(req["out"]), req["want"], req["rest"], say))
    except Exception as e:
        text = str(e) or type(e).__name__
        say(error="Your graphics card ran out of memory. Close other programs and try again."
            if "out of memory" in text.lower() else text)
        sys.stdout.flush()
        os._exit(1)


if __name__ == "__main__":
    main()
