"""Command-line version, for batch jobs:
    python cli.py song.wav
    python cli.py stems.zip --strength 40 --no-midi
    python cli.py suno_track.wav --codec-rate 75
"""

import argparse
from pathlib import Path

from stemforge.pipeline import JobOptions, run_job


def main():
    ap = argparse.ArgumentParser(description="Clean up stems and convert them to MIDI")
    ap.add_argument("inputs", nargs="+", help="audio files and/or ZIP folders")
    ap.add_argument("--out", default="output")
    ap.add_argument("--strength", type=int, default=50, help="0-100 (default 50)")
    ap.add_argument("--no-split", action="store_true", help="don't split full mixes into stems")
    ap.add_argument("--no-clean", action="store_true")
    ap.add_argument("--no-midi", action="store_true")
    ap.add_argument("--format", choices=["wav", "flac"], default="wav", help="output files (both 24-bit)")
    ap.add_argument("--no-rvq", action="store_true", help="skip AI codec (RVQ) artifact removal")
    ap.add_argument("--codec-rate", type=float, default=None,
                    help="codec frame rate in Hz, e.g. 75 for EnCodec (default: detect)")
    ap.add_argument("--vst", action="append", default=[], help="path to a VST3/AU plugin (repeatable)")
    a = ap.parse_args()

    opts = JobOptions(strength=a.strength / 100, split_mixes=not a.no_split, clean_audio=not a.no_clean,
                      make_midi=not a.no_midi, vst_paths=a.vst, rvq=not a.no_rvq, rvq_rate=a.codec_rate,
                      output_format=a.format)
    res = run_job(a.inputs, Path(a.out), opts, log=print,
                  progress=lambda f, m: print(f"[{int(f * 100):3d}%] {m}"))
    print(f"\nFixed tracks: {res.stems_zip}\nEverything:   {res.zip_path}")


if __name__ == "__main__":
    main()
