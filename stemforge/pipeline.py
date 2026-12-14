"""One job: inputs -> (optional split) -> cleanup -> MIDI -> output folder + ZIP + report."""

from __future__ import annotations

import json
import shutil
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__
from .audio_io import SAMPLE_RATE, load_audio, match_loudness, probe, save_wav
from .clean import CleanSettings, clean, default_settings
from .ingest import InputFile, collect_inputs
from .separate import separate
from .transcribe import estimate_tempo, transcribe, write_midi


@dataclass
class JobOptions:
    strength: float = 0.5               # 0..1
    split_mixes: bool = True
    clean_audio: bool = True
    make_midi: bool = True
    deess: str = "auto"                 # auto / on / off
    gate: str = "auto"
    rvq: bool = True                    # remove AI codec (RVQ) artifacts
    rvq_rate: float | None = None       # codec frame rate in Hz; None = detect
    residue: bool = True
    resonance: bool = True
    hiss: bool = False
    vst_paths: list[str] = field(default_factory=list)
    stem_overrides: dict[str, str] = field(default_factory=dict)   # file name -> stem type


@dataclass
class StemResult:
    name: str
    stem_type: str
    original: Path
    cleaned: Path | None = None
    removed: Path | None = None
    midi: Path | None = None
    notes: int = 0
    steps: list[str] = field(default_factory=list)
    rvq: dict = field(default_factory=dict)   # codec rate and before/after metrics, if that stage ran


@dataclass
class JobResult:
    job_dir: Path
    zip_path: Path
    report_md: str
    stems: list[StemResult]
    tempo: float


def run_job(uploaded: list[str | Path], out_root: Path, opts: JobOptions, log=print,
            progress=lambda frac, msg: None) -> JobResult:
    job_dir = out_root / time.strftime("job_%Y%m%d_%H%M%S")
    work = job_dir / "_work"
    inputs = collect_inputs(uploaded, work)
    if not inputs:
        raise ValueError("No audio found. Supported: WAV, FLAC, MP3, AIFF, OGG, M4A, and ZIP folders of those.")
    for f in inputs:
        if f.name in opts.stem_overrides and opts.stem_overrides[f.name] != "auto":
            f.stem_type = opts.stem_overrides[f.name]

    # A single upload that isn't clearly a stem is treated as a full mix.
    if len(inputs) == 1 and inputs[0].stem_type == "other":
        inputs[0].stem_type = "full mix"

    source_info = {f.name: _safe_probe(f.path) for f in inputs}

    # ---- split full mixes
    stems: list[tuple[InputFile, bool]] = []   # (file, came from separation)
    for f in inputs:
        if f.stem_type == "full mix" and opts.split_mixes:
            progress(0.05, f"Splitting {f.name} into stems")
            parts = separate(f.path, work / "split" / f.name, log)
            if parts:
                for stem_type, p in parts.items():
                    stems.append((InputFile(path=p, name=f"{f.name}_{stem_type}", stem_type=stem_type), True))
                continue
        stems.append((f, False))

    # ---- tempo from the fullest signal we have
    progress(0.2, "Finding the tempo")
    ref = next((f for f, _ in stems if f.stem_type == "drums"), stems[0][0])
    tempo = estimate_tempo(load_audio(ref.path), SAMPLE_RATE)
    log(f"Tempo estimate: {tempo:.1f} BPM")

    results: list[StemResult] = []
    midi_parts = []
    for i, (f, separated) in enumerate(stems):
        base = 0.25 + 0.7 * i / len(stems)
        progress(base, f"Working on {f.name} ({f.stem_type})")
        audio = load_audio(f.path)
        r = StemResult(name=f.name, stem_type=f.stem_type,
                       original=save_wav(job_dir / "original" / f"{f.name}.wav", audio))

        if opts.clean_audio:
            s = _settings_for(f.stem_type, separated, opts)
            info: dict = {}
            cleaned = match_loudness(clean(audio, SAMPLE_RATE, f.stem_type, s, log, info), audio)
            r.rvq = info
            r.cleaned = save_wav(job_dir / "cleaned" / f"{f.name}.wav", cleaned)
            r.removed = save_wav(job_dir / "removed" / f"{f.name}_removed.wav", audio - cleaned)
            rvq_label = f"codec artifacts ({info['rvq_rate']:g} Hz)" if "rvq_rate" in info else "codec artifacts"
            r.steps = [k for k, on in [(rvq_label, s.rvq), ("bleed gate", s.gate), ("hiss", s.hiss), ("shimmer", s.residue),
                                       ("de-ess", s.deess), ("resonance", s.resonance),
                                       ("plugins", bool(s.vst_paths))] if on]
            audio_for_midi, path_for_midi = cleaned, r.cleaned
        else:
            audio_for_midi, path_for_midi = audio, r.original

        if opts.make_midi:
            progress(base + 0.35 / len(stems), f"Writing MIDI for {f.name}")
            inst = transcribe(path_for_midi, audio_for_midi, SAMPLE_RATE, f.stem_type, tempo, log)
            if inst is not None and inst.notes:
                inst.name = f.name
                r.midi = write_midi([inst], tempo, job_dir / "midi" / f"{f.name}.mid")
                r.notes = len(inst.notes)
                midi_parts.append(inst)
        results.append(r)

    if len(midi_parts) > 1:
        write_midi(midi_parts, tempo, job_dir / "midi" / "_all_stems.mid")

    (job_dir / "source_info.json").write_text(json.dumps(source_info, indent=2, default=str))
    report = _report(results, tempo, opts)
    (job_dir / "REPORT.md").write_text(report, encoding="utf-8")

    progress(0.97, "Packing the ZIP")
    shutil.rmtree(work, ignore_errors=True)
    zip_path = job_dir.with_suffix(".zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(job_dir.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(job_dir))
    progress(1.0, "Done")
    return JobResult(job_dir=job_dir, zip_path=zip_path, report_md=report, stems=results, tempo=tempo)


def _settings_for(stem_type: str, separated: bool, opts: JobOptions) -> CleanSettings:
    s = default_settings(stem_type, opts.strength, separated)
    if opts.deess != "auto":
        s.deess = opts.deess == "on"
    if opts.gate != "auto":
        s.gate = opts.gate == "on"
    s.residue, s.resonance, s.hiss = opts.residue, opts.resonance and s.resonance, opts.hiss
    s.rvq, s.rvq_rate = opts.rvq, opts.rvq_rate
    s.vst_paths = list(opts.vst_paths)
    return s


def _safe_probe(path: Path) -> dict:
    try:
        return probe(path)
    except Exception as e:
        return {"error": str(e)}


def _report(results: list[StemResult], tempo: float, opts: JobOptions) -> str:
    lines = [
        f"# StemForge report",
        "",
        f"StemForge {__version__} · tempo estimate **{tempo:.1f} BPM** · cleanup strength **{int(opts.strength * 100)}%**",
        "",
        "| Stem | Type | Cleanup | MIDI notes |",
        "|---|---|---|---|",
    ]
    for r in results:
        lines.append(f"| {r.name} | {r.stem_type} | {', '.join(r.steps) or '—'} | {r.notes or '—'} |")
    measured = [r for r in results if r.rvq.get("rvq_before")]
    if measured:
        lines += [
            "",
            "## AI codec artifacts (RVQ)",
            "Lower is better. *Comb depth* is the codec frame-rate buzz; *frozen noise* is the static metallic floor.",
            "",
            "| Stem | Codec rate | Comb depth before → after | Frozen noise before → after |",
            "|---|---|---|---|",
        ]
        for r in measured:
            b, a = r.rvq["rvq_before"], r.rvq["rvq_after"]
            how = "set by you" if opts.rvq_rate else "detected" if r.rvq.get("rvq_detected") else "default"
            rate = f"{r.rvq['rvq_rate']:g} Hz ({how})"
            lines.append(f"| {r.name} | {rate} | {b['comb_score']:.3f} → {a['comb_score']:.3f} "
                         f"| {b['frozen_band_pct']:.3f} → {a['frozen_band_pct']:.3f} |")
    lines += [
        "",
        "## Folders",
        "- `cleaned/` – processed stems, loudness-matched to the originals",
        "- `removed/` – exactly what cleanup took out. Listen to it: you want fizz and hiss, not words or drum attack.",
        "- `original/` – the input converted to 44.1 kHz WAV, for A/B comparison",
        "- `midi/` – one MIDI file per stem, and `_all_stems.mid` with every part on its own track",
        "- `source_info.json` – technical details and tags read from your input files",
        "",
        "## What this can't fix",
        "- Slurred or wrong words, pitch wobble, timing drift, or songs that lose their structure: regenerate or re-record those sections.",
        "- MIDI is notes only. Expect to correct some notes and pick your own instruments. Vocals become a melody line without lyrics.",
        "- Detail the generator or MP3 encoder never kept can't be brought back.",
    ]
    return "\n".join(lines) + "\n"
