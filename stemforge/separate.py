"""Split a full mix into stems. Uses audio-separator (UVR models) if installed, else Demucs, else skips."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

# audio-separator model -> 4 stems (vocals, drums, bass, other)
DEFAULT_MODEL = "htdemucs_ft.yaml"


def available_backend() -> str | None:
    if importlib.util.find_spec("audio_separator") is not None:
        return "audio-separator"
    if importlib.util.find_spec("demucs") is not None:
        return "demucs"
    return None


def separate(mix_path: Path, out_dir: Path, log=print) -> dict[str, Path]:
    """Return {stem_type: wav_path}. Empty dict if no separator is installed."""
    out_dir.mkdir(parents=True, exist_ok=True)
    backend = available_backend()
    if backend is None:
        log("No stem separator installed (run the 'separation' install step). Treating the mix as one stem.")
        return {}
    log(f"Splitting {mix_path.name} with {backend}. This is the slow step, especially without a GPU.")
    if backend == "audio-separator":
        return _audio_separator(mix_path, out_dir)
    return _demucs(mix_path, out_dir)


def _audio_separator(mix_path: Path, out_dir: Path) -> dict[str, Path]:
    from audio_separator.separator import Separator

    sep = Separator(output_dir=str(out_dir), output_format="WAV")
    sep.load_model(model_filename=DEFAULT_MODEL)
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
        for stem in ("vocals", "drums", "bass", "piano", "guitar", "other"):
            if stem in n:
                result[stem] = p
                break
    return result
