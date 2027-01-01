"""Split a full mix into stems. Uses audio-separator (UVR models) if installed, else Demucs, else skips."""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

# audio-separator models. "standard": Demucs v4 fine-tuned, 4 stems (vocals, drums, bass, other).
# "best": BS-RoFormer SW by jarredou (from ZFTurbo's Music-Source-Separation-Training family), 6 stems
# (vocals, drums, bass, guitar, piano, other), cleaner edges and less bleed; heavier, so a GPU helps.
DEFAULT_MODEL = "htdemucs_ft.yaml"
SPLIT_MODELS = {"standard": DEFAULT_MODEL, "best": "BS-Roformer-SW.ckpt"}


# Models the installer fetched ahead of time, so splitting works offline (audio-separator reads this variable).
MODEL_DIR = Path(os.environ.get("HYPHENATED_SEPARATION", Path(__file__).resolve().parents[1] / "models" / "separation"))
if MODEL_DIR.is_dir():
    os.environ.setdefault("AUDIO_SEPARATOR_MODEL_DIR", str(MODEL_DIR))


def available_backend() -> str | None:
    if sys.modules.get("torch", 0) is None:          # PyTorch is broken here: see torch_guard.py
        return None
    if importlib.util.find_spec("audio_separator") is not None:
        return "audio-separator"
    if importlib.util.find_spec("demucs") is not None:
        return "demucs"
    return None


def separate(mix_path: Path, out_dir: Path, log=print, quality: str = "standard") -> dict[str, Path]:
    """Return {stem_type: wav_path}. Empty dict if no separator is installed."""
    out_dir.mkdir(parents=True, exist_ok=True)
    backend = available_backend()
    if backend is None:
        log("No stem separator installed (run the 'separation' install step). Treating the mix as one stem.")
        return {}
    log(f"Splitting {mix_path.name} with {backend}. This is the slow step, especially without a GPU.")
    if backend == "audio-separator":
        model = SPLIT_MODELS.get(quality, DEFAULT_MODEL)
        if model != DEFAULT_MODEL:
            try:
                parts = _audio_separator(mix_path, out_dir, model)
                if parts:
                    return parts
                log(f"{model} gave no usable stems; using the standard model.")
            except Exception as e:
                log(f"Best-quality split failed ({e}); using the standard model.")
        return _audio_separator(mix_path, out_dir, DEFAULT_MODEL)
    return _demucs(mix_path, out_dir)


def _audio_separator(mix_path: Path, out_dir: Path, model: str = DEFAULT_MODEL) -> dict[str, Path]:
    from audio_separator.separator import Separator

    from .restore import cuda
    # half precision on an NVIDIA card: about twice as fast, same result for listening
    sep = Separator(output_dir=str(out_dir), output_format="WAV", use_autocast=cuda())
    sep.load_model(model_filename=model)
    files = sep.separate(str(mix_path))
    return _label(out_dir / Path(f).name if not Path(f).is_absolute() else Path(f) for f in files)


def _demucs(mix_path: Path, out_dir: Path) -> dict[str, Path]:
    cmd = [sys.executable, "-m", "demucs", "-n", "htdemucs", "-o", str(out_dir), str(mix_path)]
    subprocess.run(cmd, check=True)
    return _label((out_dir / "htdemucs" / mix_path.stem).glob("*.wav"))


def _label(paths) -> dict[str, Path]:
    result = {}
    for p in paths:
        n = p.name.lower()
        # audio-separator writes "Song_(Vocals)_model.wav", Demucs "vocals.wav". The song's own title can have such a word too.
        if found := re.findall(r"_\((vocals|drums|bass|piano|guitar|other)\)", n):
            result[found[-1]] = p
            continue
        for stem in ("vocals", "drums", "bass", "piano", "guitar", "other"):
            if stem in n:
                result[stem] = p
                break
    return result
