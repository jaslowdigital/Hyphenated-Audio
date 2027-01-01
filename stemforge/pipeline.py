"""One job: inputs -> (optional split) -> cleanup -> MIDI -> output folder + ZIP + report."""

from __future__ import annotations

import json
import shutil
import time
import zipfile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

import numpy as np

from . import __version__
from .audio_io import SAMPLE_RATE, load_audio, match_loudness, probe, save_wav
from .clean import CleanSettings, clean, default_settings
from .ingest import InputFile, collect_inputs
from . import voicecheck
from .bleed import remove_bleed, same_song
from .knocks import detect_knocks, knock_audio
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
    declick: bool = True                # remove Suno's sub-millisecond clicks / ticks
    deshimmer: str = "off"              # off / auto / factory: Deshimmer stage (if installed)
    rvq: bool = True                    # remove AI codec (RVQ) artifacts
    rvq_rate: float | None = None       # codec frame rate in Hz; None = detect
    residue: bool = True
    resonance: bool = True
    hiss: bool = False
    vst_paths: list[str] = field(default_factory=list)
    output_format: str = "wav"          # wav / flac (both 24-bit)
    drum_engine: str = "auto"           # auto (drum2midi if installed) / builtin / drum2midi
    midi_vocals: bool = True            # False: keep vocals as audio only (words and rasp don't survive MIDI)
    guitar_knocks: bool = True          # find body knocks on guitar stems: keep them out of the MIDI, save as audio
    bleed: bool = True                  # remove bleed between stems of one song, using the other stems as reference
    bleed_strength: float = 0.5         # 0..1
    air: float = 0.5                    # 0..1: high-frequency level restored after cleanup
    side_hf: float = 0.0                # 0..1: tame high-frequency fizz that sits wide in the stereo field
    recipe: str = ""                    # the recipe these settings came from, for the report
    voice_check: bool = True            # score vocal stems for synthetic-voice (vocoder) artifacts, if available
    de_leak: bool = True                # run Intrect de-leak if it's installed (and licensed)
    de_artifact: bool = True            # run Intrect de-artifact if it's installed (and licensed)
    stem_overrides: dict[str, str] = field(default_factory=dict)   # file name -> stem type
    split_quality: str = "standard"     # standard (Demucs, 4 stems) / best (BS-RoFormer SW, 6 stems)
    restore: list[str] = field(default_factory=list)   # AI restoration engines (stemforge/restore), if installed
    restore_mix: float = 0.7            # 0..1: how much of the restored audio replaces the original
    master: bool = False                # mix each song's cleaned stems back together and master it (FFmpeg)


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
    source: str = "upload"                    # upload / ai (ACE-Step generated) / knocks (split from a guitar)
    voice: dict = field(default_factory=dict)  # voice check result on the original audio, for vocal stems

    @property
    def final(self) -> Path:
        """The version that goes in the fixed-tracks download."""
        return self.cleaned or self.original


@dataclass
class JobResult:
    job_dir: Path
    zip_path: Path
    report_md: str
    stems: list[StemResult]
    tempo: float
    stems_zip: Path | None = None             # just the fixed tracks
    opts: JobOptions = field(default_factory=JobOptions)
    edits: list[dict] = field(default_factory=list)   # AI edits made after the job ran

    def stem(self, name: str) -> StemResult:
        for r in self.stems:
            if r.name == name:
                return r
        raise KeyError(name)


def run_job(uploaded: list[str | Path], out_root: Path, opts: JobOptions, log=print,
            progress=lambda frac, msg: None) -> JobResult:
    made: list[Path] = []
    try:
        return _run_job(uploaded, out_root, opts, log, progress, made)
    finally:
        for d in made:
            shutil.rmtree(d / "_work", ignore_errors=True)
        from .restore import release
        release()


def _run_job(uploaded: list[str | Path], out_root: Path, opts: JobOptions, log=print,
            progress=lambda frac, msg: None, made: list | None = None) -> JobResult:
    job_dir = out_root / time.strftime("job_%Y%m%d_%H%M%S")
    n = 2
    while job_dir.exists():
        job_dir = out_root / (time.strftime("job_%Y%m%d_%H%M%S") + f"_{n}")
        n += 1
    ext = "." + (opts.output_format if opts.output_format in ("wav", "flac") else "wav")
    work = job_dir / "_work"
    if made is not None:
        made.append(job_dir)
    inputs = collect_inputs(uploaded, work)
    if not inputs:
        raise ValueError("No audio found. Supported: WAV, FLAC, MP3, AIFF, OGG, M4A, and ZIP folders of those.")
    for f in inputs:
        if f.name in opts.stem_overrides and opts.stem_overrides[f.name] != "auto":
            f.stem_type = opts.stem_overrides[f.name]

    # A single upload that isn't clearly a stem is treated as a full mix.
    if len(inputs) == 1 and inputs[0].stem_type == "other":
        inputs[0].stem_type = "full mix"

    good = []
    for f in inputs:
        try:
            if not load_audio(f.path).size:
                raise ValueError(f"{f.path.name} has no sound in it")
            good.append(f)
        except Exception as e:
            log(f"Skipped: {e}")
    if not good:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise ValueError("None of these files can be read as audio. They may be damaged.")
    inputs = good

    source_info = {f.name: _safe_probe(f.path) for f in inputs}

    # ---- split full mixes
    stems: list[tuple[InputFile, bool]] = []   # (file, came from separation)
    taken = {f.name.lower() for f in inputs}
    song_of: dict[str, str] = {}                # stem name -> the song it was split from
    for f in inputs:
        if f.stem_type == "full mix" and opts.split_mixes:
            progress(0.05, f"Splitting {f.name} into stems")
            parts = separate(f.path, work / "split" / f.name, log, quality=opts.split_quality)
            if parts:
                for stem_type, p in parts.items():
                    name, n = f"{f.name}_{stem_type}", 2
                    while name.lower() in taken:             # an upload has that name already
                        name, n = f"{f.name}_{stem_type} {n}", n + 1
                    taken.add(name.lower())
                    stems.append((InputFile(path=p, name=name, stem_type=stem_type), True))
                    song_of[stems[-1][0].name] = f.name
                continue
        stems.append((f, False))

    # ---- bleed between stems of the same song
    debled: dict[str, np.ndarray] = {}
    bleed_db: dict[str, float] = {}
    if opts.clean_audio and opts.bleed:
        debled, bleed_db = _remove_bleed(stems, song_of, opts, log, progress)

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
                       original=save_wav(job_dir / "original" / f"{f.name}{ext}", audio))
        if opts.voice_check and f.stem_type == "vocals" and voicecheck.available():
            progress(base, f"Voice check on {f.name}")
            try:
                r.voice = voicecheck.check(audio, SAMPLE_RATE) or {}
            except Exception as e:
                log(f"Voice check failed on {f.name}: {e}")

        if opts.clean_audio:
            s = _settings_for(f.stem_type, separated, opts)
            info: dict = {}
            start = debled.get(f.name, audio)
            cleaned = match_loudness(clean(start, SAMPLE_RATE, f.stem_type, s, log, info), audio)
            r.rvq = info
            r.cleaned = save_wav(job_dir / "cleaned" / f"{f.name}{ext}", cleaned)
            r.removed = save_wav(job_dir / "removed" / f"{f.name}_removed{ext}", audio - cleaned)
            rvq_label = f"codec artifacts ({info['rvq_rate']:g} Hz)" if "rvq_rate" in info else "codec artifacts"
            r.steps = [k for k, on in [(f"bleed removed ({bleed_db.get(f.name, -120):.0f} dB)", bleed_db.get(f.name, -120) > -30)]
                       + [(f"Suno clicks ({info.get('clicks', 0)})", "clicks" in info)]
                       + [(n, True) for n in info.get("intrect", [])]
                       + [(f"Deshimmer {info.get('deshimmer', '')}", "deshimmer" in info)]
                       + [(n, True) for n in info.get("restore", [])]
                       + [(rvq_label, s.rvq), ("bleed gate", s.gate), ("hiss", s.hiss), ("shimmer", s.residue),
                          ("de-ess", s.deess), ("resonance", s.resonance),
                          ("wide fizz", s.side_hf > 0), ("plugins", bool(s.vst_paths)), ("air", s.air > 0)] if on]
            audio_for_midi, path_for_midi = cleaned, r.cleaned
        else:
            audio_for_midi, path_for_midi = audio, r.original

        knocks = None
        knock_stem = None
        if opts.guitar_knocks and f.stem_type == "guitar":
            knocks = detect_knocks(audio_for_midi, SAMPLE_RATE)
            if len(knocks):
                knock_stem = StemResult(
                    name=f"{f.name} knocks", stem_type="other", source="knocks",
                    original=save_wav(job_dir / "cleaned" / f"{f.name} knocks{ext}",
                                      knock_audio(audio_for_midi, SAMPLE_RATE, knocks)),
                    steps=[f"{len(knocks)} body knocks split from {f.name}"])
                r.steps.append(f"{len(knocks)} knocks kept out of MIDI")

        if opts.make_midi and (opts.midi_vocals or f.stem_type != "vocals"):
            progress(base + 0.35 / len(stems), f"Writing MIDI for {f.name}")
            inst = transcribe(path_for_midi, audio_for_midi, SAMPLE_RATE, f.stem_type, tempo, log,
                              drum_engine=opts.drum_engine, knocks=knocks, name=f.name)
            if inst is not None and inst.notes:
                inst.name = f.name
                r.midi = write_midi([inst], tempo, job_dir / "midi" / f"{f.name}.mid")
                r.notes = len(inst.notes)
                midi_parts.append(inst)
        results.append(r)
        if knock_stem:
            results.append(knock_stem)

    if len(midi_parts) > 1:
        write_midi(midi_parts, tempo, job_dir / "midi" / "_all_stems.mid")

    if opts.master and opts.clean_audio:
        from .master import master, songs
        progress(0.94, "Mixing and mastering")
        for song, files in songs(results, song_of).items():
            if master(files, job_dir / "mastered" / f"{song}_master{ext}", log):
                log(f"Mastered {song}: {len(files)} track{'s' if len(files) != 1 else ''} mixed, "
                    f"{-14} LUFS, -1 dB true peak")

    (job_dir / "source_info.json").write_text(json.dumps(source_info, indent=2, default=str))
    shutil.rmtree(work, ignore_errors=True)
    progress(0.97, "Packing the ZIPs")
    job = JobResult(job_dir=job_dir, zip_path=job_dir.with_suffix(".zip"), report_md="", stems=results,
                    tempo=tempo, opts=opts)
    finish_job(job)
    progress(1.0, "Done")
    return job


# ---------------------------------------------------------------- saving, reloading, packing

MANIFEST = "job.json"


def finish_job(job: JobResult) -> JobResult:
    """Write REPORT.md and job.json, then (re)build both ZIPs. Called after the job and after every AI edit."""
    job.report_md = _report(job.stems, job.tempo, job.opts, job.edits)
    (job.job_dir / "REPORT.md").write_text(job.report_md, encoding="utf-8")
    _save_manifest(job)
    job.zip_path = job.job_dir.with_suffix(".zip")
    with zipfile.ZipFile(job.zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(job.job_dir.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(job.job_dir))
    # The download most people want: one file per track, ready to drop into a DAW.
    job.stems_zip = job.job_dir.parent / f"{job.job_dir.name}_fixed_tracks.zip"
    with zipfile.ZipFile(job.stems_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for r in job.stems:
            if r.final and r.final.exists():
                zf.write(r.final, f"{r.name}{r.final.suffix}")
        for m in sorted((job.job_dir / "mastered").glob("*")):
            zf.write(m, f"MASTER/{m.name}")
        midi_all = job.job_dir / "midi" / "_all_stems.mid"
        if midi_all.exists():
            zf.write(midi_all, "MIDI/_all_stems.mid")
        for r in job.stems:
            if r.midi and r.midi.exists():
                zf.write(r.midi, f"MIDI/{r.midi.name}")
    return job


def _save_manifest(job: JobResult) -> None:
    rel = lambda p: str(p.relative_to(job.job_dir)) if p else None
    stems = []
    for r in job.stems:
        d = asdict(r)
        for k in ("original", "cleaned", "removed", "midi"):
            d[k] = rel(getattr(r, k))
        stems.append(d)
    data = {"stemforge": __version__, "tempo": job.tempo, "options": asdict(job.opts), "stems": stems,
            "edits": job.edits}
    (job.job_dir / MANIFEST).write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")


def load_job(job_dir: str | Path) -> JobResult:
    """Reopen a finished job (from its job.json), for example to make AI edits later."""
    job_dir = Path(job_dir)
    data = json.loads((job_dir / MANIFEST).read_text(encoding="utf-8"))
    known = {f.name for f in fields(JobOptions)}
    opts = JobOptions(**{k: v for k, v in data.get("options", {}).items() if k in known})
    stems = []
    for d in data["stems"]:
        for k in ("original", "cleaned", "removed", "midi"):
            d[k] = job_dir / d[k] if d.get(k) else None
        stems.append(StemResult(**{k: v for k, v in d.items() if k in {f.name for f in fields(StemResult)}}))
    job = JobResult(job_dir=job_dir, zip_path=job_dir.with_suffix(".zip"), report_md="", stems=stems,
                    tempo=float(data["tempo"]), opts=opts, edits=data.get("edits", []))
    stems_zip = job_dir.parent / f"{job_dir.name}_fixed_tracks.zip"
    job.stems_zip = stems_zip if stems_zip.exists() else None
    report = job_dir / "REPORT.md"
    job.report_md = report.read_text(encoding="utf-8") if report.exists() else ""
    return job


def _settings_for(stem_type: str, separated: bool, opts: JobOptions) -> CleanSettings:
    s = default_settings(stem_type, opts.strength, separated)
    if opts.deess != "auto":
        s.deess = opts.deess == "on"
    if opts.gate != "auto":
        s.gate = opts.gate == "on"
    s.residue, s.resonance, s.hiss = opts.residue, opts.resonance and s.resonance, opts.hiss
    s.rvq, s.rvq_rate, s.declick, s.deshimmer = opts.rvq, opts.rvq_rate, opts.declick, opts.deshimmer
    s.air, s.side_hf = opts.air, opts.side_hf
    s.intrect = [n for n, on in (("de-leak", opts.de_leak), ("de-artifact", opts.de_artifact)) if on]
    s.vst_paths = list(opts.vst_paths)
    s.restore, s.restore_mix = list(opts.restore), opts.restore_mix
    return s


def _remove_bleed(stems, song_of, opts: JobOptions, log, progress) -> tuple[dict, dict]:
    """Group stems by song (split from one mix, or uploaded together at equal length) and remove the bleed."""
    groups: dict[str, list[str]] = {}
    for f, _ in stems:
        groups.setdefault(song_of.get(f.name, "__uploads__"), []).append(f.name)
    paths = {f.name: f.path for f, _ in stems}
    types = {f.name: f.stem_type for f, _ in stems}
    out, report = {}, {}
    for song, names in groups.items():
        names = [n for n in names if types[n] != "full mix"]
        if len(names) < 2:
            continue
        audio = {n: load_audio(paths[n]) for n in names}
        if song == "__uploads__" and not same_song(audio, SAMPLE_RATE):
            log("Uploaded stems have different lengths, so they're treated as separate songs: no bleed removal.")
            continue
        progress(0.22, "Removing bleed between stems")
        cleaned, db = remove_bleed(audio, SAMPLE_RATE, opts.bleed_strength)
        out.update(cleaned)
        report.update(db)
        log("Bleed removed (level of what was taken out, relative to each stem): "
            + ", ".join(f"{n} {d:.0f} dB" for n, d in db.items()))
    return out, report


def _safe_probe(path: Path) -> dict:
    try:
        return probe(path)
    except Exception as e:
        return {"error": str(e)}


def _report(results: list[StemResult], tempo: float, opts: JobOptions, edits: list[dict] | None = None) -> str:
    lines = [
        "# Hyphenated-Audio report",
        "",
        f"Hyphenated-Audio {__version__} · tempo estimate **{tempo:.1f} BPM** · cleanup strength **{int(opts.strength * 100)}%**",
        *( ["", f"Recipe: **{opts.recipe}**"] if opts.recipe else [] ),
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
    checked = [r for r in results if r.voice]
    if checked:
        lines += [
            "",
            "## Voice check (synthetic-voice detector)",
            "How strongly each vocal shows neural-vocoder artifacts, from a model trained on read speech "
            "(Sun et al., CVPRW 2023). Sung and AI-music vocals weren't in its training: treat the score as a hint, "
            "not proof either way.",
            "",
            "| Vocal | Synthetic score | Closest vocoder family | Pieces checked |",
            "|---|---|---|---|",
        ]
        for r in checked:
            v = r.voice
            lines.append(f"| {r.name} | {v['synthetic']:.0%} | {v['vocoder']} | {v['pieces']} × 4 s |")
    if edits:
        lines += [
            "",
            "## AI edits (ACE-Step)",
            "",
            "| Stem | What | Details | Result |",
            "|---|---|---|---|",
        ]
        for e in edits:
            lines.append(f"| {e.get('stem', '')} | {e.get('label', e.get('task', ''))} | {e.get('details', '') or '—'} "
                         f"| {e.get('result', '')} |")
    lines += [
        "",
        "## Downloads",
        "- `*_fixed_tracks.zip` – just the finished tracks, one file per stem, plus their MIDI",
        "- `job_*.zip` – everything below, for checking and comparing",
        "",
        "## Folders",
        "- `cleaned/` – processed stems, loudness-matched to the originals",
        "- `removed/` – exactly what cleanup took out. Listen to it: you want fizz and hiss, not words or drum attack.",
        "- `original/` – the input converted to 44.1 kHz, 24-bit (WAV or FLAC), for A/B comparison",
        "- `midi/` – one MIDI file per stem, and `_all_stems.mid` with every part on its own track",
        "- `ai/` – every take ACE-Step generated, kept or not; `history/` – versions an AI edit replaced",
        "- `source_info.json` – technical details and tags read from your input files",
        "",
        "## What this can't fix",
        "- Slurred or wrong words, pitch wobble, timing drift, or songs that lose their structure: regenerate or re-record those sections.",
        "- MIDI is notes only. Expect to correct some notes and pick your own instruments. Vocals become a melody line without lyrics.",
        "- Detail the generator or MP3 encoder never kept can't be brought back.",
    ]
    return "\n".join(lines) + "\n"
