"""Re-balance & master: mix each song's cleaned stems back into one track and master it with FFmpeg.

FFmpeg chain (all standard FFmpeg filters): highpass 30 Hz (rumble), acompressor 2:1 from -18 dB (gentle glue),
loudnorm to the streaming level (-14 LUFS integrated, -1 dBTP true peak), alimiter as a final safety net.
Without FFmpeg the mix is only peak-normalised.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from .audio_io import SAMPLE_RATE, load_audio, save_wav

TARGET_LUFS = -14.0
CHAIN = ("highpass=f=30,"
         "acompressor=threshold=-18dB:ratio=2:attack=20:release=250:makeup=1,"
         f"loudnorm=I={TARGET_LUFS:g}:TP=-1.0:LRA=11,"
         "alimiter=limit=0.89:level=disabled,"
         f"aresample={SAMPLE_RATE}")


def mixdown(paths: list[Path]) -> np.ndarray:
    tracks = [load_audio(p) for p in paths]
    n = max(t.shape[1] for t in tracks)
    mix = np.zeros((2, n), dtype=np.float32)
    for t in tracks:
        t = t if t.shape[0] == 2 else np.repeat(t[:1], 2, axis=0)
        mix[:, :t.shape[1]] += t
    return mix


def master(paths: list[Path], out: Path, log=print) -> Path | None:
    """Mix `paths` and master the result into `out` (.wav or .flac, 24-bit)."""
    if not paths:
        return None
    mix = mixdown(paths)
    peak = float(np.max(np.abs(mix))) or 1.0
    out.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        log("Master: FFmpeg isn't installed, so the mix is only peak-normalised (install FFmpeg for the full master).")
        return save_wav(out, mix * (0.89 / peak))
    with tempfile.TemporaryDirectory(prefix="hyph_master_") as tmp:
        src = save_wav(Path(tmp) / "mix.wav", mix * (0.5 / peak))          # headroom into the chain
        codec = ["-c:a", "flac", "-sample_fmt", "s32"] if out.suffix == ".flac" else ["-c:a", "pcm_s24le"]
        r = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-af", CHAIN,
                            *codec, "-map_metadata", "-1", "-bitexact", str(out)], capture_output=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not out.exists():
        log(f"Master: FFmpeg failed ({(r.stderr or '').strip()[-200:]}); skipped.")
        return None
    return out


def songs(results, song_of: dict[str, str]) -> dict[str, list[Path]]:
    """{song name: its finished stem files}. Split stems group by the song they came from. Other uploads of the
    same length (within half a second) are stems of one song ("mix"); uploads of different lengths are separate songs (as bleed removal
    treats them)."""
    import soundfile as sf
    groups: dict[str, list[Path]] = {}
    loose = []
    for r in results:
        if not (r.final and r.final.exists()):
            continue
        if getattr(r, "source", "") == "knocks":         # a copy: they're still in the guitar
            continue
        base = r.name
        if base in song_of:
            groups.setdefault(song_of[base], []).append(r.final)
        else:
            loose.append((base, r.final, getattr(r, "stem_type", "")))
    if loose:
        parts = [x for x in loose if x[2] != "full mix"]
        try:
            lengths = [sf.info(str(p)).duration for _, p, _ in parts]
        except Exception:
            lengths = []
        if len(lengths) > 1 and max(lengths) - min(lengths) <= 0.5:
            groups.setdefault("mix", []).extend(p for _, p, _ in parts)
            loose = [x for x in loose if x[2] == "full mix"]     # the whole song isn't one of its own stems
        for base, p, _ in loose:
            groups.setdefault(base, []).append(p)
    return groups
