"""Command-line version, for batch jobs:
    python cli.py song.wav
    python cli.py stems.zip --strength 40 --no-midi
    python cli.py suno_track.wav --codec-rate 75
    python cli.py guitar.wav bass.wav vocals.wav --midi-only        # just MIDI, into ./midi
    python cli.py song.wav --recipe metallic                        # settings for what you hear
    python cli.py --recipes                                         # list the recipes
    python cli.py song.mp3 --detect                                 # is it AI? breakdown per detector
    python cli.py a.wav b.wav --compare                             # A/B lab: how much each setting changes them
"""

import argparse
import shutil
from pathlib import Path

from stemforge import recipes, restore, torch_guard
from stemforge.pipeline import JobOptions, run_job


def main():
    torch_guard.preload()
    ap = argparse.ArgumentParser(description="Clean up stems and convert them to MIDI")
    ap.add_argument("inputs", nargs="*", help="audio files and/or ZIP folders")
    ap.add_argument("--recipe", choices=sorted(recipes.KEYS), default="default",
                    help="starting settings for what you hear or which generator made it (see --recipes)")
    ap.add_argument("--recipes", action="store_true", help="list the recipes and what each one is for")
    ap.add_argument("--out", default="output")
    ap.add_argument("--strength", type=int, default=None, help="0-100 (default: the recipe's, 50 for default)")
    ap.add_argument("--no-split", action="store_true", help="don't split full mixes into stems")
    ap.add_argument("--no-clean", action="store_true")
    ap.add_argument("--no-midi", action="store_true")
    ap.add_argument("--format", choices=["wav", "flac"], default="wav", help="output files (both 24-bit)")
    ap.add_argument("--no-rvq", action="store_true", help="skip AI codec (RVQ) artifact removal")
    ap.add_argument("--codec-rate", type=float, default=None,
                    help="codec frame rate in Hz, e.g. 75 for EnCodec (default: detect)")
    ap.add_argument("--vst", action="append", default=[], help="path to a VST3/AU plugin (repeatable)")
    c = ap.add_argument_group("cleanup stages")
    c.add_argument("--deshimmer", choices=["off", "auto", "factory"], default=None,
                   help="run Deshimmer (if installed): auto = settings from its own analysis (default: the recipe's)")
    c.add_argument("--no-declick", action="store_true", help="don't look for Suno's clicks / ticks")
    c.add_argument("--no-bleed", action="store_true", help="don't remove bleed between stems of one song")
    c.add_argument("--bleed-strength", type=int, default=None, help="0-100")
    c.add_argument("--air", type=int, default=None, help="0-100: high-frequency level restored after cleanup")
    c.add_argument("--wide-fizz", type=int, default=None, help="0-100: tame fizz that sits wide in stereo")
    c.add_argument("--no-de-leak", action="store_true", help="don't run Intrect de-leak even if it's installed")
    c.add_argument("--no-de-artifact", action="store_true",
                   help="don't run Intrect de-artifact even if it's installed")
    c.add_argument("--no-voice-check", action="store_true",
                   help="don't score vocal stems with the synthetic-voice detector")
    rs = ap.add_argument_group("AI restoration (optional tools, see scripts/install_extras.py)")
    rs.add_argument("--restore", default="",
                    help="comma-separated restoration tools, run in chain order: " + ",".join(restore.ENGINES))
    rs.add_argument("--restore-mix", type=int, default=70, help="0-100: how much restored audio replaces the original")
    rs.add_argument("--master", action="store_true",
                    help="mix each song's cleaned stems back together and master it with FFmpeg (-14 LUFS)")
    rs.add_argument("--split-quality", choices=["standard", "best"], default="standard",
                    help="best = 6-stem BS-RoFormer split (slower, cleaner)")
    d = ap.add_argument_group("AI music detector")
    d.add_argument("--detect", action="store_true",
                   help="don't clean anything: check each file for AI generation and print a breakdown per detector")
    d.add_argument("--engines", default="", help="comma-separated detector engines (default: all), e.g. artifactnet,codec")
    d.add_argument("--no-model-download", action="store_true",
                   help="only use detector models that are already downloaded")
    lab = ap.add_argument_group("A/B lab")
    lab.add_argument("--compare", action="store_true",
                     help="don't clean: run several configurations on the inputs, measure the change, write a report "
                          "and loudness-matched listening copies")
    lab.add_argument("--configs", default="bypass,shelf,rvq,recipe:default,recipe:metallic",
                     help="comma-separated: bypass, shelf, rvq, recipe:<name>, intrect:de-artifact, plugin paths "
                          "via --vst (default: %(default)s)")
    lab.add_argument("--reference", action="append", default=[],
                     help="a clean original for one input (name it like the input, e.g. piano_original.wav); "
                          "repeatable")
    lab.add_argument("--seconds", type=float, default=60.0, help="seconds of each input to use (default 60)")
    m = ap.add_argument_group("MIDI")
    m.add_argument("--midi-only", action="store_true",
                   help="no splitting or cleanup: convert each file to MIDI as it is, and copy the .mid files "
                        "into --midi-dir")
    m.add_argument("--midi-dir", default="midi", help="where --midi-only puts the .mid files (default ./midi)")
    m.add_argument("--drums", choices=["auto", "builtin", "drum2midi"], default="auto",
                   help="drum MIDI engine (auto = drum2midi if installed)")
    m.add_argument("--no-vocal-midi", action="store_true", help="keep vocals as audio only")
    m.add_argument("--no-knocks", action="store_true",
                   help="don't look for guitar body knocks (they're kept out of the MIDI and saved as audio)")
    a = ap.parse_args()
    if a.recipes:
        for key, label in recipes.KEYS.items():
            r = recipes.get(label)
            print(f"{key:13s} {label}\n              {r.advice}\n")
        return
    if not a.inputs:
        ap.error("give at least one audio file or ZIP")
    if a.detect:
        return _detect(a)
    if a.compare:
        return _compare(a)
    if a.midi_only:
        a.no_split, a.no_clean, a.no_midi = True, True, False

    recipe = recipes.get(recipes.KEYS[a.recipe])
    r = recipe.options()
    pct = lambda v, default: default if v is None else v / 100
    opts = JobOptions(strength=pct(a.strength, r["strength"]), split_mixes=not a.no_split,
                      clean_audio=not a.no_clean, make_midi=not a.no_midi, vst_paths=a.vst,
                      rvq=r["rvq"] and not a.no_rvq, rvq_rate=a.codec_rate, output_format=a.format,
                      declick=r["declick"] and not a.no_declick, deshimmer=a.deshimmer or r["deshimmer"],
                      residue=r["residue"], resonance=r["resonance"], hiss=r["hiss"], deess=r["deess"],
                      gate=r["gate"], bleed=r["bleed"] and not a.no_bleed,
                      bleed_strength=pct(a.bleed_strength, r["bleed_strength"]), air=pct(a.air, r["air"]),
                      side_hf=pct(a.wide_fizz, r["side_hf"]), de_leak=not a.no_de_leak,
                      de_artifact=not a.no_de_artifact, recipe=recipe.label, voice_check=not a.no_voice_check,
                      drum_engine=a.drums, midi_vocals=not a.no_vocal_midi, guitar_knocks=not a.no_knocks,
                      split_quality=a.split_quality, restore_mix=a.restore_mix / 100, master=a.master,
                      restore=[k.strip() for k in a.restore.split(",") if k.strip()])
    unknown = [k for k in opts.restore if k not in restore.ENGINES]
    if unknown:
        ap.error(f"unknown --restore tool(s): {', '.join(unknown)}. Choose from: {', '.join(restore.ENGINES)}")
    if a.recipe != "default":
        print(f"Recipe: {recipe.label}. {recipe.advice}\n")
    res = run_job(a.inputs, Path(a.out), opts, log=print,
                  progress=lambda f, m: print(f"[{int(f * 100):3d}%] {m}"))
    if a.midi_only:
        dest = Path(a.midi_dir)
        dest.mkdir(parents=True, exist_ok=True)
        for p in sorted((res.job_dir / "midi").glob("*.mid")):
            shutil.copy2(p, dest / p.name)
        print(f"\nMIDI files in {dest.resolve()}")
        for r in res.stems:
            if r.midi:
                print(f"  {r.midi.name:40s} {r.notes:5d} notes  ({r.stem_type})")
            elif r.source == "knocks":
                print(f"  {r.final.name:40s} body knocks, kept as audio")
        return
    print(f"\nFixed tracks: {res.stems_zip}\nEverything:   {res.zip_path}")



def _detect(a):
    import tempfile
    import time
    from stemforge.detect import detect, report_json, report_md
    from stemforge.ingest import collect_inputs
    tmp = tempfile.TemporaryDirectory(prefix="hyphenated_detect_", ignore_cleanup_errors=True)
    files = collect_inputs(a.inputs, Path(tmp.name))
    if not files:
        raise SystemExit("No audio found.")
    engines = [e.strip() for e in a.engines.split(",") if e.strip()] or None
    reports = []
    for f in files:
        print(f"\n{f.path.name}")
        try:
            rep = detect(f.path, engines=engines, allow_download=not a.no_model_download, log=print, name=f.path.name)
        except Exception as e:
            print(f"  Skipped: {e}")
            continue
        reports.append(rep)
        score = f"{rep.p_ai:.0%}" if rep.p_ai is not None else "-"
        print(f"  {rep.verdict} ({score}). {rep.agreement}")
        for r in rep.engines:
            s = f"{r.p_ai:6.0%}" if r.p_ai is not None else "     -"
            print(f"  {s}  {r.name}" + ("" if r.status == "ok" else f"  [not used: {r.note}]"))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    (out / f"ai_detection_{stamp}.md").write_text(report_md(reports), encoding="utf-8")
    (out / f"ai_detection_{stamp}.json").write_text(report_json(reports), encoding="utf-8")
    print(f"\nFull breakdown: {(out / f'ai_detection_{stamp}.md').resolve()}")



def _compare(a):
    import tempfile
    from stemforge.ingest import collect_inputs
    from stemforge.lab import available_configs, match_references, run_lab
    tmp = tempfile.TemporaryDirectory(prefix="hyphenated_lab_", ignore_cleanup_errors=True)
    files = collect_inputs(a.inputs, Path(tmp.name))
    if not files:
        raise SystemExit("No audio found.")
    known = {c.key for c in available_configs(a.vst)}
    keys = [k.strip() for k in a.configs.split(",") if k.strip()]
    keys += [c.key for c in available_configs(a.vst) if c.kind == "plugin"]
    bad = [k for k in keys if k not in known]
    if bad:
        raise SystemExit(f"Unknown configuration(s): {', '.join(bad)}. Known: {', '.join(sorted(known))}")
    inputs = [f.path for f in files]
    refs = match_references(inputs, a.reference)
    res = run_lab(inputs, keys, Path(a.out), references=refs, vst_paths=a.vst, max_seconds=a.seconds, log=print,
                  progress=lambda f, m: print(f"[{int(f * 100):3d}%] {m}"))
    print()
    for s in res.summary():
        lu = f"{s['median_loudness_change_lu']:+.2f} LU" if s["median_loudness_change_lu"] is not None else ""
        print(f"  {s['median_change_db']:8.2f} dB  {lu:>10}  {s['config']}")
    print(f"\nReport and listening copies: {res.out_dir.resolve()}")


if __name__ == "__main__":
    main()
