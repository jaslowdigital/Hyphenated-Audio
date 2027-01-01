"""Reading, converting and writing audio. Everything inside Hyphenated-Audio is float32, shape (channels, samples)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

SAMPLE_RATE = 44100
AUDIO_EXTS = {".wav", ".flac", ".mp3", ".aif", ".aiff", ".ogg", ".m4a", ".aac", ".opus", ".wma"}


def has_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


def load_audio(path: str | Path, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Load any supported file as float32 (channels, samples) at `sr`. Mono stays mono, >2 channels fold to stereo."""
    path = Path(path)
    if has_ffmpeg():
        data = _load_ffmpeg(path, sr)
    else:
        raw, file_sr = sf.read(str(path), dtype="float32", always_2d=True)
        data = raw.T
        if file_sr != sr:
            g = np.gcd(file_sr, sr)
            data = resample_poly(data, sr // g, file_sr // g, axis=1).astype(np.float32)
    if data.shape[0] > 2:
        data = np.stack([data[0::2].mean(0), data[1::2].mean(0)])
    return np.ascontiguousarray(data, dtype=np.float32)


def _load_ffmpeg(path: Path, sr: int) -> np.ndarray:
    channels = _probe_channels(path)
    ch = 1 if channels == 1 else 2
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", str(ch), "-ar", str(sr), "-"]
    r = subprocess.run(cmd, capture_output=True)
    out = r.stdout
    if r.returncode or not out:
        why = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ValueError(f"{path.name} can't be read as audio" + (f" ({why[-1][-200:]})" if why else ""))
    return np.frombuffer(out, dtype=np.float32).reshape(-1, ch).T.copy()


def _probe_channels(path: Path) -> int:
    try:
        info = probe(path)
        for s in info.get("streams", []):
            if s.get("codec_type") == "audio":
                return int(s.get("channels", 2))
    except Exception:
        pass
    return 2


def probe(path: str | Path) -> dict:
    """ffprobe info (format, streams, tags). Kept in the job's source_info.json as a record of where each file came from."""
    if shutil.which("ffprobe") is None:
        info = sf.info(str(path))
        return {"format": {"format_name": info.format, "duration": info.duration},
                "streams": [{"codec_type": "audio", "channels": info.channels, "sample_rate": info.samplerate}]}
    cmd = ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)]
    return json.loads(subprocess.run(cmd, capture_output=True, check=True, encoding="utf-8", errors="replace").stdout)


OUTPUT_FORMATS = ("wav", "flac")


def save_wav(path: str | Path, audio: np.ndarray, sr: int = SAMPLE_RATE) -> Path:
    """Write 24-bit audio. The file type follows the extension: .wav or .flac (lossless, about half the size)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fmt = "FLAC" if path.suffix.lower() == ".flac" else "WAV"
    sf.write(str(path), np.clip(audio, -1.0, 1.0).T, sr, format=fmt, subtype="PCM_24")
    return path


def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x), dtype=np.float64)) + 1e-12)


def match_loudness(processed: np.ndarray, reference: np.ndarray) -> np.ndarray:
    """Match RMS so before/after comparisons are fair (the louder version always sounds 'better')."""
    gain = rms(reference) / rms(processed)
    return processed * min(gain, 4.0, 0.999 / max(float(np.max(np.abs(processed))), 1e-9))      # louder would clip
