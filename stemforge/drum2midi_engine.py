"""Optional drum engine: drum2midi (https://github.com/miraer/drum2midi, MIT code).

drum2midi turns a drum stem into a full General MIDI kit (kick, snare, three toms, closed / pedal / open hi-hat,
crash, ride, ghost notes, velocities). It needs PyTorch, ADTOF-pytorch and a ~400 MB drum separator, so it lives in
its own folder with its own Python, and Hyphenated-Audio runs it as a separate program. Without it, Hyphenated-Audio's built-in
kick / snare / hi-hat detector is used.

Licence note, from drum2midi's THIRD-PARTY-NOTICES: its code is MIT, but the models it downloads by default
(ADTOF, CC BY-NC-SA) are non-commercial, so the assembled pipeline is for non-commercial use.

Where Hyphenated-Audio looks: $STEMFORGE_DRUM2MIDI (the drum2midi folder), then ./drum2midi next to Hyphenated-Audio.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pretty_midi

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT_S = 3 * 3600          # the default separator is slow on a CPU; a long song can take a while


def find() -> tuple[Path, Path] | None:
    """(drum2midi folder, its Python) or None if it isn't installed."""
    candidates = [os.environ.get("STEMFORGE_DRUM2MIDI"), ROOT / "drum2midi"]
    for c in candidates:
        if not c:
            continue
        d = Path(c)
        if not (d / "drum2midi.py").is_file():
            continue
        for py in (d / ".venv" / "Scripts" / "python.exe", d / ".venv" / "bin" / "python"):
            if py.is_file():
                return d, py
    return None


def available() -> bool:
    return find() is not None


def transcribe(audio_path: Path, tempo: float | None = None, log=print,
               extra_args: list[str] | None = None) -> pretty_midi.Instrument | None:
    """Run drum2midi on one drum stem and return its notes as one drum instrument, or None on failure."""
    found = find()
    if not found:
        return None
    d, py = found
    with tempfile.TemporaryDirectory(prefix="stemforge_d2m_") as tmp:
        out = Path(tmp) / "drums.mid"
        cmd = [str(py), str(d / "drum2midi.py"), str(Path(audio_path).resolve()), "-o", str(out)]
        if tempo:
            cmd += ["--tempo", f"{tempo:.2f}"]
        cmd += list(extra_args or [])
        log(f"drum2midi: converting {Path(audio_path).name} (this can take a few minutes)")
        try:
            r = subprocess.run(cmd, cwd=str(d), capture_output=True, text=True, timeout=TIMEOUT_S,
                               encoding="utf-8", errors="replace")
        except (OSError, subprocess.TimeoutExpired) as e:
            log(f"drum2midi didn't finish ({e.__class__.__name__}); using the built-in drum detector instead.")
            return None
        if r.returncode != 0 or not out.exists():
            tail = (r.stderr or r.stdout or "").strip().splitlines()[-3:]
            log("drum2midi failed; using the built-in drum detector instead. " + " / ".join(tail))
            return None
        pm = pretty_midi.PrettyMIDI(str(out))
    inst = pretty_midi.Instrument(program=0, is_drum=True, name="drums")
    for i in pm.instruments:
        inst.notes.extend(i.notes)
    inst.notes.sort(key=lambda n: n.start)
    return inst


def status() -> str:
    return "drum2midi: **installed**" if available() else "drum2midi: not installed (built-in drum MIDI)"


if __name__ == "__main__":      # python -m stemforge.drum2midi_engine  -> where it was found
    print(find() or "not installed", file=sys.stdout)
