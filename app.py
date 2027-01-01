"""Hyphenated-Audio web interface. Run:  python app.py   then open http://127.0.0.1:7860

Two tabs:
  1 · Fix tracks   upload a song, stems or a ZIP (WAV/FLAC/...), clean them, get MIDI, download everything together
  2 · AI Studio    send one stem to ACE-Step 1.5 to fix a section, re-render it, or add / extract instruments;
                   kept takes go straight back into the same job and its downloads
"""

from __future__ import annotations

import argparse
import os
import tempfile
import traceback
from pathlib import Path

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")  # keep everything local

import gradio as gr

from stemforge import torch_guard

torch_guard.preload()       # before any worker thread or package can half-import a broken PyTorch

from stemforge import __version__
from stemforge.acestep import (REPLACES_STEM, TASK_HELP, TASKS, TRACK_NAMES, AceStepClient, AceStepError,
                               AceStepRequest, status_text)
from stemforge import deshimmer_engine, drum2midi_engine, intrect, recipes, restore, voicecheck
from stemforge.helptext import full_guide, section_md
from stemforge import ui_theme
from stemforge.ingest import STEM_TYPES, collect_inputs
from stemforge.pipeline import JobOptions, load_job, run_job
from stemforge.separate import available_backend
from stemforge.studio import generate, keep_take
from stemforge.transcribe import basic_pitch_available

ROOT = Path(__file__).resolve().parent
OUT_ROOT = Path(os.environ.get("STEMFORGE_OUTPUT", ROOT / "output"))
MAX_TAKES = 4

CODEC_RATES = {
    "Auto-detect": None,
    "75 Hz (EnCodec, most generators)": 75.0,
    "50 Hz (SoundStream)": 50.0,
    "86.1 Hz (DAC 44 kHz)": 86.1,
    "25 Hz": 25.0,
    "12.5 Hz": 12.5,
}

CSS = ui_theme.CSS


# ---------------------------------------------------------------- helpers

def neon_status(md: str) -> str:
    """Colour the bold states in a status line: green when it's ready, amber when something's missing."""
    import re

    def tag(m):
        word = m.group(1)
        missing = any(w in word.lower() for w in ("not ", "no model", "starting"))
        return f"<span class='{'st-off' if missing else 'st-ok'}'>{word}</span>"
    return re.sub(r"\*\*(.+?)\*\*", tag, md)


def status_chips() -> str:
    sep = available_backend()
    return neon_status(" · ".join([
        f"Stem splitting: **{sep}**" if sep else "Stem splitting: **not installed**",
        "MIDI (Basic Pitch): **ready**" if basic_pitch_available() else "MIDI for melodic parts: **not installed**",
        "Drum MIDI: **drum2midi**" if drum2midi_engine.available() else "Drum MIDI: built-in",
        *([intrect.status()] if intrect.status() else []),
        *([deshimmer_engine.status()] if deshimmer_engine.status() else []),
        *([restore.status()] if restore.status() else []),
        *([voicecheck.status()] if voicecheck.status() else []),
        *([torch_guard.status()] if torch_guard.status() else []),
        status_text(),
    ]))


def _paths(files) -> list[str]:
    return [f if isinstance(f, str) else f.name for f in (files or [])]


def _s(v) -> str | None:
    return str(v) if v else None


def _job(job_dir):
    return load_job(job_dir) if job_dir else None


def _stem_views(job, name):
    """Before / after / removed / MIDI for one stem."""
    if not job or not name:
        return None, None, None, None
    try:
        r = job.stem(name)
    except KeyError:
        return None, None, None, None
    return _s(r.original), _s(r.final), _s(r.removed), _s(r.midi)


def _downloads(job):
    return (_s(job.stems_zip), _s(job.zip_path)) if job else (None, None)


# ---------------------------------------------------------------- tab 1: fix tracks

def preview_files(files, folder=None):
    paths = _paths(files) + _paths(folder)
    if not paths:
        return gr.update(value=[], visible=False), "Drop files or a folder at the top to begin."
    try:
        with tempfile.TemporaryDirectory(prefix="stemforge_preview_", ignore_cleanup_errors=True) as tmp:
            found = collect_inputs(paths, Path(tmp))
    except Exception as e:
        return gr.update(value=[], visible=False), f"Couldn't read the upload: {e}"
    if not found:
        return gr.update(value=[], visible=False), "No audio files found in that upload."
    if len(found) == 1 and found[0].stem_type == "other":
        found[0].stem_type = "full mix"
    rows = [[f.name, f.stem_type] for f in found]
    msg = f"Found **{len(found)}** audio file{'s' if len(found) != 1 else ''}. Check the type column, then press **Fix my tracks**."
    return gr.update(value=rows, visible=True), msg


RESTORE_KEYS = {e.label: e.key for e in restore.ENGINES.values()}
SPLIT_QUALITY = ["Standard (4 stems, faster)", "Best (6 stems, BS-RoFormer)"]
DESHIMMER_LABELS = {"off": "Off", "auto": "Auto (analyse each track)", "factory": "Factory settings"}
DRUM_ENGINES = {"Auto (drum2midi if installed)": "auto", "Built-in (fast)": "builtin", "drum2midi": "drum2midi"}


def recipe_changed(label):
    r = recipes.get(label)
    o = r.options()
    return (f"<span class='step-note'>{r.advice}</span>", int(o["strength"] * 100), o["rvq"], o["residue"],
            o["resonance"], o["hiss"], o["deess"].capitalize(), o["gate"].capitalize(), o["bleed"],
            int(o["bleed_strength"] * 100), int(o["air"] * 100), int(o["side_hf"] * 100), o["declick"],
            DESHIMMER_LABELS[o["deshimmer"]])


def process(files, folder, table, strength, split, do_clean, do_midi, out_fmt, deess, gate, rvq, rvq_rate, residue,
            resonance, hiss, vst_text, drums, vocal_midi, knocks, recipe, bleed, bleed_strength, air, side_hf,
            de_leak, de_artifact, voice_check, declick, deshimmer, split_quality="Standard", restore_tools=None,
            restore_mix=70, do_master=False, progress=gr.Progress()):
    # leave every other output alone until there's a result: changing the track list here would queue a
    # "track changed" event that runs after the job and clears the players again
    blank = tuple(gr.update() for _ in range(10))
    paths = _paths(files) + _paths(folder)
    if not paths:
        yield ("Drop some files or a folder at the top first.",) + blank
        return
    overrides, unknown = {}, []
    rows = table.values.tolist() if hasattr(table, "values") else (table or [])
    for row in rows:
        if len(row) >= 2 and row[0]:
            kind = str(row[1] or "").strip().lower()
            overrides[str(row[0])] = kind if kind in STEM_TYPES else "auto"
            if kind not in STEM_TYPES:
                unknown.append(f"\"{row[1]}\" isn't a type I know, so {row[0]} got the type its name suggests.")

    opts = JobOptions(
        strength=strength / 100, split_mixes=split, clean_audio=do_clean, make_midi=do_midi,
        deess=deess.lower(), gate=gate.lower(), rvq=rvq, rvq_rate=CODEC_RATES.get(rvq_rate), residue=residue,
        resonance=resonance, hiss=hiss, output_format=out_fmt.lower(),
        drum_engine=DRUM_ENGINES.get(drums, "auto"), midi_vocals=vocal_midi, guitar_knocks=knocks,
        recipe=recipe, bleed=bleed, bleed_strength=bleed_strength / 100, air=air / 100, side_hf=side_hf / 100,
        de_leak=de_leak, de_artifact=de_artifact, voice_check=voice_check, declick=declick,
        deshimmer={v: k for k, v in DESHIMMER_LABELS.items()}.get(deshimmer, "off"),
        split_quality="best" if str(split_quality).lower().startswith("best") else "standard",
        restore=[RESTORE_KEYS[t] for t in (restore_tools or []) if t in RESTORE_KEYS], restore_mix=restore_mix / 100,
        master=bool(do_master),
        vst_paths=[l.strip() for l in (vst_text or "").splitlines() if l.strip()],
        stem_overrides=overrides,
    )
    log_lines: list[str] = unknown
    yield ("⏳ Working… this can take a few minutes per song.",) + blank
    try:
        job = run_job(paths, OUT_ROOT, opts, log=lambda m: log_lines.append(f"- {m}"),
                      progress=lambda frac, msg: progress(frac, desc=msg))
    except Exception as e:
        traceback.print_exc()
        yield (f"**Something went wrong:** {e}\n\n" + "\n".join(log_lines),) + blank
        return

    names = [r.name for r in job.stems]
    first = names[0]
    status = (f"✅ **Done.** {len(names)} track{'s' if len(names) != 1 else ''} fixed. Download them below, "
              f"or open **AI Studio** to fix a section with ACE-Step.\n\nSaved to `{job.job_dir}`")
    if log_lines:
        status += "\n\n<details><summary>Log</summary>\n\n" + "\n".join(log_lines) + "\n</details>"
    yield (status, *_downloads(job), gr.update(choices=names, value=first), *_stem_views(job, first),
           job.report_md, str(job.job_dir), gr.update(choices=names, value=first))


def pick_stem(name, job_dir):
    if not job_dir or not name:
        return gr.update(), gr.update(), gr.update(), gr.update()
    return _stem_views(_job(job_dir), name)


# ---------------------------------------------------------------- tab 2: AI studio

def check_connection(url, key):
    client = AceStepClient(url or None, key or None)
    models = client.models()
    text = neon_status(status_text(client))
    return text, gr.update(choices=["Server default"] + models, value="Server default")


def task_changed(task_label):
    task = TASKS[task_label]
    return (
        f"<span class='step-note'>{TASK_HELP[task]}</span>",
        gr.update(visible=task == "repaint"),                  # time range row
        gr.update(visible=task == "cover"),                    # cover strength
        gr.update(visible=task in ("lego", "extract")),        # instrument
        gr.update(visible=task == "complete"),                 # band instruments
        gr.update(value="Replace this stem" if task in REPLACES_STEM else "Add as a new stem"),
    )


def studio_stem_changed(name, job_dir):
    job = _job(job_dir)
    if not job or not name:
        return gr.update(), gr.update()
    r = job.stem(name)
    secs = _duration(r.final)
    return _s(r.final), f"**{r.name}** · {r.stem_type} · {secs:.1f} s" if secs else f"**{r.name}**"


def _duration(path) -> float:
    try:
        import soundfile as sf
        return sf.info(str(path)).duration
    except Exception:
        return 0.0


def _request(task_label, start, end, strength, instrument, band, prompt, lyrics, takes, steps, seed, model):
    task = TASKS[task_label]
    return AceStepRequest(
        task=task, prompt=prompt or "", lyrics=lyrics or "",
        start=float(start or 0), end=None if end in (None, "") or float(end) <= 0 else float(end),
        track_name=(instrument or "") if task in ("lego", "extract") else "",
        instruments=list(band or []) if task == "complete" else [], cover_strength=float(strength),
        takes=int(takes), steps=int(steps), seed=None if seed is None or int(seed) < 0 else int(seed),
        model="" if model in (None, "", "Server default") else model,
    )


def run_studio(job_dir, stem, url, key, task_label, start, end, strength, instrument, band, prompt, lyrics,
               takes, steps, seed, model, progress=gr.Progress()):
    hidden = [gr.update(value=None, visible=False)] * MAX_TAKES
    job = _job(job_dir)
    if not job or not stem:
        return ("Fix some tracks in tab 1 first, then pick one here.", *hidden,
                gr.update(choices=[], value=None, visible=False), [], None)
    try:
        req = _request(task_label, start, end, strength, instrument, band, prompt, lyrics, takes, steps, seed, model)
        if req.task == "repaint" and req.end is not None and req.end <= req.start:
            raise ValueError("The section's end must be after its start.")
        n = [0]

        def tick(msg):
            n[0] += 1
            progress(min(0.95, 0.05 + 0.03 * n[0]), desc=msg)

        paths = generate(job, stem, req, AceStepClient(url or None, key or None), progress=tick)
    except (AceStepError, ValueError) as e:
        return (f"**{e}**", *hidden, gr.update(choices=[], value=None, visible=False), [], None)
    except Exception as e:
        traceback.print_exc()
        return (f"**Something went wrong:** {e}", *hidden, gr.update(choices=[], value=None, visible=False), [], None)

    players = [gr.update(value=str(p), visible=True, label=f"Take {i + 1}") for i, p in enumerate(paths[:MAX_TAKES])]
    players += [gr.update(value=None, visible=False)] * (MAX_TAKES - len(players))
    labels = [f"Take {i + 1}" for i in range(min(len(paths), MAX_TAKES))]
    msg = (f"🎧 **{len(paths)} take{'s' if len(paths) != 1 else ''} ready.** Listen, pick one and press "
           "**Keep this take**. Nothing changes in your job until you do.")
    return (msg, *players, gr.update(choices=labels, value=labels[0], visible=True), [str(p) for p in paths],
            {**req.__dict__, "_job": str(job_dir), "_stem": stem})


def keep_selected(job_dir, stem, take_label, take_paths, req_dict, mode, new_name):
    job = _job(job_dir)
    nothing = (gr.update(), gr.update(), gr.update(), gr.update(), gr.update(), gr.update())
    if not job or not take_paths or not take_label or not req_dict:
        return ("Generate some takes first.",) + nothing
    take = take_paths[int(take_label.split()[-1]) - 1]
    made = {k: v for k, v in req_dict.items() if not k.startswith("_")}
    if str(job_dir) != req_dict.get("_job", str(job_dir)):
        return ("These takes belong to an earlier job. Generate new ones for this one.",) + nothing
    stem = req_dict.get("_stem", stem)                 # what they were made from, also if you've picked another track since
    req = AceStepRequest(**made)
    lines = []
    try:
        target = keep_take(job, stem, take, req, mode="replace" if mode.startswith("Replace") else "add",
                           new_name=new_name or "", log=lines.append)
    except Exception as e:
        traceback.print_exc()
        return (f"**Couldn't keep that take:** {e}",) + nothing
    names = [r.name for r in job.stems]
    msg = f"✅ {lines[-1] if lines else 'Kept.'} Both downloads in tab 1 now include it."
    return (msg, *_downloads(job), gr.update(choices=names, value=target.name),
            gr.update(choices=names, value=target.name), job.report_md, _s(target.final))


# ---------------------------------------------------------------- layout

# ---------------------------------------------------------------- tab 3: AI detector

def detector_status_md() -> str:
    from stemforge import detect as det
    rows = ["| Engine | Type | Status |", "|---|---|---|"]
    for e in det.ENGINES:
        ok, why = e.ready()
        kind = "trained model" if e.kind == "model" else "evidence"
        state = "<span class='st-ok'>ready</span>" if ok else f"<span class='st-off'>not installed</span> ({why})"
        rows.append(f"| {e.name} | {kind} | {state} |")
    return "\n".join(rows)


def _bar(p: float | None, big: bool = False) -> str:
    if p is None:
        return "<div class='det-bar off'><span>not used</span></div>"
    w = max(p, 0.01)
    return (f"<div class='det-bar{' big' if big else ''}'><div class='det-fill' style='width:{p * 100:.0f}%;"
            f"background-size:{100 / w:.0f}% 100%'></div>"
            f"<div class='det-mark' style='left:{p * 100:.0f}%'></div><span>{p:.0%}</span></div>")


def detector_cards(reports) -> str:
    import html
    out = []
    for rep in reports:
        tone = ("ai" if rep.p_ai is not None and rep.p_ai >= 0.65 else
                "human" if rep.p_ai is not None and rep.p_ai <= 0.35 else "unsure")
        rows = "".join(
            f"<div class='det-row'><div class='det-name'>{html.escape(r.name)}"
            f"<small>{'trained model' if r.kind == 'model' else 'evidence'}"
            f"{'' if r.status == 'ok' else (' · not installed' if r.status == 'unavailable' and 'install' in r.note else ' · ' + html.escape(r.note[:70]))}"
            f"</small></div>{_bar(r.p_ai)}</div>"
            for r in rep.engines)
        out.append(f"<div class='det-card {tone}'><div class='det-head'><div class='det-file'>{html.escape(rep.file)}</div>"
                   f"<div class='det-verdict'>{html.escape(rep.verdict)}</div></div>{_bar(rep.p_ai, big=True)}"
                   f"<div class='det-agree'>{html.escape(rep.agreement)}</div>{rows}</div>")
    return "".join(out)


def run_detector(files, folder, engines, allow_download, progress=gr.Progress()):
    paths = _paths(files) + _paths(folder)
    if not paths:
        return "Drop some files or a folder at the top first.", "", "", None, None
    with tempfile.TemporaryDirectory(prefix="hyphenated_detect_", ignore_cleanup_errors=True) as tmp:
        return _detector(collect_inputs(paths, Path(tmp)), engines, allow_download, progress)


def _detector(found, engines, allow_download, progress):
    import time
    from stemforge import detect as det
    if not found:
        return "No audio found in that upload.", "", "", None, None
    keys = [e.key for e in det.ENGINES if e.name in (engines or [])] or None
    reports, log = [], []
    for i, f in enumerate(found):
        progress(i / len(found), desc=f"Checking {f.path.name}")
        try:
            reports.append(det.detect(f.path, engines=keys, allow_download=allow_download, log=log.append,
                                      name=f.path.name))
        except Exception as e:
            log.append(f"Skipped: {e}")
    if not reports:
        return "None of these files can be read as audio. They may be damaged.", "", "", None, None
    out = OUT_ROOT / "detections"
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    md, js = out / f"ai_detection_{stamp}.md", out / f"ai_detection_{stamp}.json"
    md.write_text(det.report_md(reports), encoding="utf-8")
    js.write_text(det.report_json(reports), encoding="utf-8")
    status = f"Checked **{len(reports)}** file{'s' if len(reports) != 1 else ''}." + (
        "\n\n" + "\n".join(f"- {m}" for m in log) if log else "")
    return status, detector_cards(reports), det.report_md(reports), str(md), str(js)


# ---------------------------------------------------------------- tab 4: A/B lab

def lab_configs(vst_text=""):
    from stemforge.lab import available_configs
    return available_configs([l.strip() for l in (vst_text or "").splitlines() if l.strip()])


def run_ab_lab(files, folder, refs, config_labels, seconds, vst_text, progress=gr.Progress()):
    paths = _paths(files) + _paths(folder)
    if not paths:
        return "Drop some files or a folder at the top first.", "", gr.update(choices=[], value=None), \
            gr.update(choices=[], value=None), None, None, {}
    with tempfile.TemporaryDirectory(prefix="hyphenated_lab_", ignore_cleanup_errors=True) as tmp:
        return _ab_lab(collect_inputs(paths, Path(tmp)), refs, config_labels, seconds, vst_text, progress)


def _ab_lab(found, refs, config_labels, seconds, vst_text, progress):
    import shutil
    from stemforge.lab import run_lab
    if not found:
        return "No audio found in that upload.", "", gr.update(), gr.update(), None, None, {}
    cfgs = lab_configs(vst_text)
    keys = [c.key for c in cfgs if c.label in (config_labels or [])] or ["bypass", "shelf"]
    keys += [c.key for c in cfgs if c.kind == "plugin" and c.key not in keys]        # the ones you typed in the box
    inputs = [f.path for f in found]
    from stemforge.lab import match_references
    references = match_references(inputs, _paths(refs))
    log = []
    res = run_lab(inputs, keys, OUT_ROOT, references=references, vst_paths=[l for l in (vst_text or "").splitlines()],
                  max_seconds=float(seconds), log=log.append, progress=lambda f, m: progress(f, desc=m))
    zip_path = shutil.make_archive(str(res.out_dir), "zip", res.out_dir)
    listen = {}
    for r in res.rows:
        if r.listen:
            listen.setdefault(r.file, {})[r.label] = str(r.listen)
    for name in res.files:
        orig = res.out_dir / "listen" / name / "original.flac"
        if orig.exists():
            listen.setdefault(name, {})
            listen[name] = {"Original": str(orig), **listen[name]}
    status = (f"Compared **{len(keys)}** configurations on **{len(inputs)}** file{'s' if len(inputs) != 1 else ''}"
              + (f", {len(references)} with a clean original" if references else "") + ". Listen below; numbers in "
              "the report.")
    problems = [m for m in log if not m.startswith("RVQ (")]
    if problems:
        status += "\n\n" + "\n".join(f"- {m}" for m in problems[-8:])
    first = res.files[0]
    versions = list(listen.get(first, {}))
    from stemforge.lab import report_md
    return (status, report_md(res), gr.update(choices=res.files, value=first),
            gr.update(choices=versions, value=versions[0] if versions else None),
            listen.get(first, {}).get(versions[0]) if versions else None, zip_path, listen)


def lab_pick_example(name, listen):
    versions = list((listen or {}).get(name, {}))
    return gr.update(choices=versions, value=versions[0] if versions else None)


def lab_pick_version(name, version, listen):
    return (listen or {}).get(name, {}).get(version)


def info(key: str):
    """An ⓘ button: a closed panel with the full explanation of the controls around it."""
    with gr.Accordion("ⓘ What does this do?", open=False, elem_classes="info-btn"):
        gr.Markdown(section_md(key))


def build_ui() -> gr.Blocks:
    with gr.Blocks(title="Hyphenated-Audio", analytics_enabled=False, delete_cache=(3600, 86400)) as demo:
        job_state = gr.State(None)       # job folder of the current job
        takes_state = gr.State([])       # downloaded ACE-Step takes
        req_state = gr.State(None)       # the request that made them

        gr.Markdown(f"# Hyphenated-Audio\nFix AI-generated songs and stems, turn them into MIDI, and repair sections with "
                    f"ACE-Step, all on your own computer. <span class='small-note'>v{__version__}</span>",
                    elem_id="title")
        chips = gr.Markdown(status_chips(), elem_classes="small-note", elem_id="chips")

        # ------------------------------------------------ drop zone, above everything
        with gr.Column(elem_id="dropzone"):
            gr.Markdown("### ⬇ Drop your music here", elem_id="drop-title")
            with gr.Row(equal_height=True):
                files = gr.File(label="Files: songs, stems or ZIPs (WAV, FLAC, MP3, AIFF, OGG, M4A)",
                                file_count="multiple",
                                file_types=[".wav", ".flac", ".mp3", ".aif", ".aiff", ".ogg", ".m4a", ".zip"],
                                height=150, scale=3)
                folder = gr.File(label="Or a whole folder (every audio file inside, sub-folders too)",
                                 file_count="directory", height=150, scale=2)
            info("drop")

        with gr.Tabs() as tabs:
            # ======================================================= 1 · fix tracks
            with gr.Tab("1 · Fix tracks", id="fix"):
                with gr.Row(equal_height=False):
                    with gr.Column(scale=5):
                        found_msg = gr.Markdown("Drop files or a folder at the top to begin.")
                        table = gr.Dataframe(headers=["File", "Type"], datatype=["str", "str"], visible=False,
                                             interactive=True, column_count=(2, "fixed"),
                                             label=f"Check each file's type ({', '.join(STEM_TYPES[1:])})")
                        info("types")
                        recipe = gr.Dropdown([r.label for r in recipes.RECIPES], value=recipes.RECIPES[0].label,
                                             label="What do you hear?",
                                             info="Sets the cleanup controls below for that problem, or for the "
                                                  "generator that made the track. Everything stays adjustable.")
                        recipe_note = gr.Markdown(f"<span class='step-note'>{recipes.RECIPES[0].advice}</span>")
                        strength = gr.Slider(0, 100, value=50, step=5, label="Cleanup strength",
                                             info="Start around 40–60. Higher removes more but can dull the sound.")
                        info("recipe")
                        with gr.Row():
                            split = gr.Checkbox(True, label="Split full songs into stems",
                                                info="Separates a full mix into vocals, drums, bass and other.")
                            do_clean = gr.Checkbox(True, label="Clean up audio",
                                                   info="Runs the cleanup chain. Off = convert only.")
                            do_midi = gr.Checkbox(True, label="Make MIDI",
                                                  info="A MIDI file per track, at the song's tempo.")
                        do_master = gr.Checkbox(False, label="Mix & master the cleaned stems",
                                                info="Mixes each song's fixed stems back into one track and masters "
                                                     "it with FFmpeg: gentle compression, -14 LUFS, -1 dB peak.")
                        split_quality = gr.Radio(SPLIT_QUALITY, value=SPLIT_QUALITY[0], label="Split quality",
                                                 info="Best: guitar and piano get their own stems and there's less "
                                                      "bleed. Slower; an NVIDIA card helps a lot.")
                        out_fmt = gr.Radio(["FLAC", "WAV"], value="FLAC", label="Download format",
                                           info="Both are lossless 24-bit. FLAC files are about half the size.")
                        info("basics")
                        with gr.Accordion("Advanced cleanup", open=False):
                            info("cleanup")
                            with gr.Row():
                                rvq = gr.Checkbox(True, label="Remove AI codec artifacts (RVQ)",
                                                  info="Buzz, frozen metallic noise, pre-echo and fake air left by "
                                                       "the codecs in Suno, Udio and similar tools. Runs first.")
                                rvq_rate = gr.Dropdown(list(CODEC_RATES), value="Auto-detect", label="Codec frame rate",
                                                       info="Leave on Auto-detect unless you know the generator's codec.")
                            with gr.Row():
                                deess = gr.Radio(["Auto", "On", "Off"], value="Auto", label="De-ess (harsh s / sh / t)",
                                                 info="Auto = vocals only")
                                gate = gr.Radio(["Auto", "On", "Off"], value="Auto", label="Quiet the gaps (bleed)",
                                                info="Auto = split vocal and bass stems")
                            with gr.Row():
                                declick = gr.Checkbox(True, label="Remove Suno clicks / ticks",
                                                      info="Sub-millisecond clicks on consonants (Suno v5.5). "
                                                           "Only touches the clicks it finds.")
                                deshimmer = gr.Radio(list(DESHIMMER_LABELS.values()), value="Off",
                                                     label="Deshimmer" + ("" if deshimmer_engine.available()
                                                                          else " (not installed)"),
                                                     interactive=deshimmer_engine.available(),
                                                     info="Optional add-on for shimmer, whines and swish. Auto = "
                                                          "settings from its own analysis of each track.")
                            _have = restore.installed()
                            with gr.Row():
                                restore_tools = gr.CheckboxGroup(
                                    [e.label for e in restore.ENGINES.values() if e.key in _have],
                                    label="AI restoration tools" + ("" if _have else " (none installed)"),
                                    info="Free open-source tools, run in this order: noise, reverb, codec repair, "
                                         "rebuilt highs. Vocal-only tools skip other stems. Add more with "
                                         "scripts/install_extras.py (see Help).")
                                restore_mix = gr.Slider(0, 100, value=70, step=5, label="Restoration mix",
                                                        info="How much of the restored sound replaces the original.")
                            with gr.Row():
                                bleed = gr.Checkbox(True, label="Remove bleed between stems",
                                                    info="Uses the song's other stems to find what leaked in.")
                                bleed_strength = gr.Slider(0, 100, value=50, step=5, label="Bleed removal strength")
                            with gr.Row():
                                air = gr.Slider(0, 100, value=50, step=5, label="High-frequency air recovery",
                                                info="Puts back part of the top end cleanup took out.")
                                side_hf = gr.Slider(0, 100, value=0, step=5, label="Tame wide fizz (stereo)",
                                                    info="Codec fizz often sits wider than the music.")
                            with gr.Row():
                                residue = gr.Checkbox(True, label="Reduce metallic / watery shimmer",
                                                      info="Glassy or watery movement on held notes.")
                                resonance = gr.Checkbox(True, label="Tame ringing frequencies",
                                                        info="Narrow bands that ring on many notes.")
                                hiss = gr.Checkbox(False, label="Reduce steady hiss",
                                                   info="Only if you hear constant hiss.")
                            found = intrect.available()
                            with gr.Row():
                                de_leak = gr.Checkbox(True, label="Intrect de-leak" + (" (installed)" if found["de-leak"]
                                                      else " (not installed)"), interactive=bool(found["de-leak"]),
                                                      info="Paid plug-in. Runs first when installed and licensed.")
                                de_artifact = gr.Checkbox(True, label="Intrect de-artifact" + (
                                    " (installed)" if found["de-artifact"] else " (not installed)"),
                                    interactive=bool(found["de-artifact"]),
                                    info="Paid plug-in. Runs after de-leak when installed and licensed.")
                            vst = gr.Textbox(label="Your own VST3 / AU plugins (optional, one path per line)", lines=2,
                                             placeholder=r"C:\Program Files\Common Files\VST3\SomePlugin.vst3",
                                             info="Runs after the built-in cleanup with each plugin's default settings.")
                        with gr.Accordion("MIDI", open=False):
                            info("midi")
                            drums = gr.Radio(list(DRUM_ENGINES), value="Auto (drum2midi if installed)",
                                             label="Drum MIDI",
                                             info="drum2midi writes the full kit (toms, open/pedal hats, ride, crash, "
                                                  "ghost notes) but is slower and an optional install; see Help.")
                            with gr.Row():
                                vocal_midi = gr.Checkbox(True, label="Make MIDI for vocals",
                                                         info="Off = keep vocals as audio only: the words and rasp "
                                                              "don't survive MIDI anyway.")
                                voice_check = gr.Checkbox(
                                    True, label="Voice check on vocals" + ("" if voicecheck.available()
                                                                          else " (not set up)"),
                                    interactive=voicecheck.available(),
                                    info="Scores vocal stems for synthetic-voice artifacts, in the report. "
                                         "Never changes the audio.")
                                knocks = gr.Checkbox(True, label="Guitar body knocks: keep out of MIDI, save as audio",
                                                     info="Stops knocks and slaps turning into false notes, and "
                                                          "gives you the knocks as their own track.")
                        go = gr.Button("Fix my tracks", variant="primary", elem_classes="big-btn")

                    with gr.Column(scale=6):
                        status = gr.Markdown("Results will appear here.")
                        with gr.Row():
                            dl_stems = gr.File(label="⬇ Fixed tracks (ZIP): one file per track + MIDI")
                            dl_all = gr.File(label="⬇ Everything (ZIP): before / after / removed / report")
                        pick = gr.Dropdown(label="Listen to a track", choices=[], interactive=True)
                        with gr.Row():
                            a_orig = gr.Audio(label="Before", type="filepath", interactive=False)
                            a_clean = gr.Audio(label="After", type="filepath", interactive=False)
                        a_removed = gr.Audio(label="What was removed (should sound like fizz, not music)",
                                             type="filepath", interactive=False)
                        midi_out = gr.File(label="MIDI for this track")
                        to_studio = gr.Button("Fix a section of this track with AI →", variant="secondary")
                        with gr.Accordion("Report", open=False):
                            report = gr.Markdown()
                        info("results")

            # ======================================================= 2 · AI studio
            with gr.Tab("2 · AI Studio (ACE-Step)", id="studio"):
                with gr.Row():
                    conn = gr.Markdown(neon_status(status_text()), elem_id="conn")
                with gr.Accordion("Connection", open=False):
                    with gr.Row():
                        ace_url = gr.Textbox(value=AceStepClient().url, label="ACE-Step server",
                                             info="Its REST API server. Start it with “Start ACE-Step” (see Help).")
                        ace_key = gr.Textbox(value="", type="password", label="API key (if the server has one)")
                        check = gr.Button("Check connection", scale=0)
                info("studio_conn")
                with gr.Row(equal_height=False):
                    with gr.Column(scale=5):
                        s_stem = gr.Dropdown(label="Track to work on", choices=[], interactive=True,
                                             info="Tracks from the job you just ran in tab 1.")
                        s_info = gr.Markdown("Fix some tracks in tab 1 first, then pick one here.")
                        s_current = gr.Audio(label="Current version", type="filepath", interactive=False)
                        task = gr.Radio(list(TASKS), value="Fix a section", label="What should ACE-Step do?")
                        task_help = gr.Markdown(f"<span class='step-note'>{TASK_HELP['repaint']}</span>")
                        with gr.Row(visible=True) as range_row:
                            start = gr.Number(value=0, label="Section start (seconds)", minimum=0)
                            end = gr.Number(value=10, label="Section end (seconds, 0 = to the end)", minimum=0)
                        strength_c = gr.Slider(0, 1, value=0.6, step=0.05, visible=False,
                                               label="How close to the original", info="1 = closest")
                        instrument = gr.Dropdown(TRACK_NAMES, value="drums", visible=False, label="Instrument")
                        band = gr.CheckboxGroup(TRACK_NAMES, value=["drums", "bass", "guitar", "keyboard"],
                                                visible=False, label="Instruments for the band")
                        prompt = gr.Textbox(label="Describe the sound", lines=2,
                                            placeholder="e.g. warm female pop vocal, clear diction, soft reverb")
                        lyrics = gr.Textbox(label="Lyrics (optional)", lines=4,
                                            placeholder="[Verse]\nthe words that should be sung here…")
                        info("studio_task")
                        with gr.Accordion("Generation settings", open=False):
                            info("studio_gen")
                            with gr.Row():
                                takes = gr.Slider(1, MAX_TAKES, value=2, step=1, label="Takes to generate")
                                steps = gr.Slider(1, 64, value=8, step=1, label="Steps",
                                                  info="8 for turbo models, 32–64 for base / sft")
                            with gr.Row():
                                seed = gr.Number(value=-1, label="Seed (-1 = random)", precision=0)
                                model = gr.Dropdown(["Server default"], value="Server default", label="Model",
                                                    allow_custom_value=True)
                        s_go = gr.Button("Generate with ACE-Step", variant="primary", elem_classes="big-btn")

                    with gr.Column(scale=6):
                        s_status = gr.Markdown("Takes will appear here.")
                        players = [gr.Audio(label=f"Take {i + 1}", type="filepath", interactive=False, visible=False)
                                   for i in range(MAX_TAKES)]
                        take_pick = gr.Radio([], label="Take to keep", visible=False)
                        mode = gr.Radio(["Replace this stem", "Add as a new stem"], value="Replace this stem",
                                        label="Keep it how?",
                                        info="Replace keeps the old version in the job's history folder.")
                        new_name = gr.Textbox(label="Name for a new stem (optional)")
                        keep = gr.Button("Keep this take", variant="primary")
                        keep_status = gr.Markdown()
                        info("studio_keep")

            # ======================================================= 3 · AI detector
            with gr.Tab("3 · AI Detector", id="detector"):
                from stemforge import detect as det
                gr.Markdown("### Is it AI-generated?\nDrop files or a folder at the top, then press **Check for AI**. "
                            "Several independent detectors each give their own score; the card combines them and the "
                            "breakdown explains each one.")
                with gr.Row(equal_height=False):
                    with gr.Column(scale=4):
                        d_engines = gr.CheckboxGroup([e.name for e in det.ENGINES],
                                                     value=[e.name for e in det.ENGINES], label="Detectors to run",
                                                     info="Ones that aren't installed are skipped and listed with how "
                                                          "to add them.")
                        d_allow = gr.Checkbox(True, label="Download detector models when needed",
                                              info="Only the model files come from Hugging Face, once. Your audio "
                                                   "never leaves this computer.")
                        d_go = gr.Button("Check for AI", variant="primary", elem_classes="big-btn")
                        with gr.Accordion("Detector status", open=False):
                            gr.Markdown(detector_status_md())
                        info("detector")
                        gr.Markdown(f"<span class='step-note'>Second opinion online: Intrect's "
                                    f"[ArtifactNet demo]({det.WEB_DEMO}) (uploads the file to their service).</span>")
                    with gr.Column(scale=6):
                        d_status = gr.Markdown("Results will appear here.")
                        d_cards = gr.HTML()
                        with gr.Row():
                            d_md = gr.File(label="⬇ Report (Markdown)")
                            d_json = gr.File(label="⬇ Report (JSON)")
                        with gr.Accordion("Full breakdown", open=False):
                            d_report = gr.Markdown()

            # ======================================================= 4 · A/B lab
            with gr.Tab("4 · A/B Lab", id="lab"):
                gr.Markdown("### Compare cleanup settings and tools on the same tracks\nDrop tracks at the top, tick "
                            "the configurations, and press **Run the comparison**. Every version is loudness-matched "
                            "so you compare tone, not level; the report measures how much each one changed the audio.")
                with gr.Row(equal_height=False):
                    with gr.Column(scale=4):
                        cfg_all = lab_configs()
                        l_cfgs = gr.CheckboxGroup([c.label for c in cfg_all],
                                                  value=[c.label for c in cfg_all if c.key in
                                                         ("bypass", "shelf", "rvq", "recipe:default", "recipe:metallic")],
                                                  label="Configurations to compare",
                                                  info="Bypass and the −3 dB shelf are controls to read the others "
                                                       "against. Intrect plug-ins appear when installed.")
                        l_refs = gr.File(label="Clean originals (optional)", file_count="multiple",
                                         file_types=[".wav", ".flac", ".aif", ".aiff"], height=110)
                        gr.Markdown("<span class='step-note'>For damaged copies of something you have in lossless "
                                    "form: name the original like the input (e.g. <code>piano.wav</code> and "
                                    "<code>piano_original.wav</code>) to measure which tool gets closer to it."
                                    "</span>")
                        l_secs = gr.Slider(10, 300, value=60, step=10, label="Seconds of each track to use",
                                           info="The study used 30 s. Longer takes longer.")
                        l_vst = gr.Textbox(label="Also compare these plug-ins (one path per line, optional)", lines=2)
                        l_go = gr.Button("Run the comparison", variant="primary", elem_classes="big-btn")
                        info("lab")
                    with gr.Column(scale=6):
                        l_status = gr.Markdown("Results will appear here.")
                        with gr.Row():
                            l_example = gr.Dropdown(label="Example", choices=[], interactive=True)
                            l_version = gr.Radio([], label="Version", interactive=True)
                        l_audio = gr.Audio(label="Listen (loudness-matched)", type="filepath", interactive=False)
                        l_zip = gr.File(label="⬇ Everything: outputs, listening copies, REPORT.md, results.csv / .json")
                        with gr.Accordion("Report", open=True):
                            l_report = gr.Markdown()
                l_state = gr.State({})

            # ======================================================= help
            with gr.Tab("Help", id="help"):
                gr.Markdown(full_guide().replace("](FIXING-AI-ARTIFACTS.md)", "](https://github.com/"
                                                 "jaslowdigital/Hyphenated-Audio/blob/main/docs/FIXING-AI-ARTIFACTS.md)"))
                with gr.Accordion("More tips: acoustic MIDI, drum2midi, ACE-Step setup", open=False):
                    gr.Markdown(HELP)

        # ---------------------------------------------------- wiring
        files.change(preview_files, [files, folder], [table, found_msg])
        folder.change(preview_files, [files, folder], [table, found_msg])
        recipe.change(recipe_changed, recipe, [recipe_note, strength, rvq, residue, resonance, hiss, deess, gate,
                                               bleed, bleed_strength, air, side_hf, declick, deshimmer])
        go.click(process,
                 [files, folder, table, strength, split, do_clean, do_midi, out_fmt, deess, gate, rvq, rvq_rate, residue,
                  resonance, hiss, vst, drums, vocal_midi, knocks, recipe, bleed, bleed_strength, air, side_hf,
                  de_leak, de_artifact, voice_check, declick, deshimmer, split_quality, restore_tools, restore_mix,
                  do_master],
                 [status, dl_stems, dl_all, pick, a_orig, a_clean, a_removed, midi_out, report, job_state, s_stem])
        pick.change(pick_stem, [pick, job_state], [a_orig, a_clean, a_removed, midi_out])
        to_studio.click(lambda name: (gr.Tabs(selected="studio"), gr.update(value=name)), pick, [tabs, s_stem])

        check.click(check_connection, [ace_url, ace_key], [conn, model])
        task.change(task_changed, task, [task_help, range_row, strength_c, instrument, band, mode])
        s_stem.change(studio_stem_changed, [s_stem, job_state], [s_current, s_info])
        s_go.click(run_studio,
                   [job_state, s_stem, ace_url, ace_key, task, start, end, strength_c, instrument, band, prompt,
                    lyrics, takes, steps, seed, model],
                   [s_status, *players, take_pick, takes_state, req_state])
        keep.click(keep_selected, [job_state, s_stem, take_pick, takes_state, req_state, mode, new_name],
                   [keep_status, dl_stems, dl_all, pick, s_stem, report, s_current])
        l_go.click(run_ab_lab, [files, folder, l_refs, l_cfgs, l_secs, l_vst],
                   [l_status, l_report, l_example, l_version, l_audio, l_zip, l_state])
        l_example.change(lab_pick_example, [l_example, l_state], l_version)
        l_version.change(lab_pick_version, [l_example, l_version, l_state], l_audio)
        d_go.click(run_detector, [files, folder, d_engines, d_allow], [d_status, d_cards, d_report, d_md, d_json])
        demo.load(lambda: status_chips(), None, chips)
    return demo


HELP = """
## How it works

1. **Fix tracks.** Drop a full song, a set of stems, or a ZIP of them. WAV, FLAC, MP3, AIFF, OGG and M4A all work.
   Hyphenated-Audio splits full songs, removes AI codec artifacts, bleed, shimmer, harsh esses and ringing, and makes MIDI.
2. **Listen.** *Before* and *After* are loudness-matched. *What was removed* should sound like fizz, not music.
3. **Repair with AI (optional).** In **AI Studio**, pick a track and let ACE-Step regenerate a bad section (a slurred
   word, a glitch), re-render the track, add a new instrument, or pull one out. Generate a few takes, keep the best.
4. **Download.** *Fixed tracks* is one file per track (FLAC or WAV) plus MIDI, ready for your DAW.
   *Everything* also has the originals, what was removed, every AI take and the report. Both update whenever you
   keep an AI take.

## Fix by what you hear

Pick a recipe under **What do you hear?**: metallic sheen, watery vocals, glassy shimmer, grainy highs, dull
sound, bleed between stems, or the generator that made the track. It sets the cleanup controls; everything stays
adjustable. Then listen to **What was removed**: fizz and hiss are good; words, melody or drum attack mean it's
too strong. A garbled word or a bad bar can't be cleaned out: use **AI Studio → Fix a section**. The full guide is
`docs/FIXING-AI-ARTIFACTS.md` in the Hyphenated-Audio folder.

- **Bleed between stems** is removed when you upload several stems of one song (or a full mix to split): the
  other stems show what leaked in.
- **Intrect de-leak / de-artifact**: if you own these plug-ins, they run first on every stem (de-leak, then
  de-artifact). Unlicensed output is detected and skipped.
- **Voice check** scores vocal stems for synthetic-voice artifacts, in the report. It needs PyTorch and the
  detector's model file (see the README). It was trained on speech, so on songs it's a hint, not proof.

## MIDI for acoustic tracks

- Convert each instrument from its own stem: guitar and upright bass separately. Name the files
  (`Upright Bass.wav`, `Acoustic Guitar.wav`, `Nylon Guitar.flac`…) and each MIDI file gets a matching
  General MIDI sound; in your DAW, load your own sampled instruments on them.
- Keep the original vocal: switch off **Make MIDI for vocals** under *MIDI*. A melody line can't carry the
  words or the rasp.
- If the guitar stem has body knocks or slaps, leave **Guitar body knocks** on. Knocks that cut a ringing note
  are joined back up, stray false notes are dropped, and the knocks come out as their own audio track
  (`<guitar> knocks`) so you keep their sound. Listen around those hits anyway.

## Drum MIDI with drum2midi (optional)

[drum2midi](https://github.com/miraer/drum2midi) writes a full General MIDI kit from a drum stem: kick, snare,
three toms, closed / pedal / open hi-hat, crash, ride and ghost notes, with velocities. Install it with
**`Install drum2midi.bat`** (Windows) or **`./install_drum2midi.sh`** (Mac / Linux); Hyphenated-Audio then uses it for
every drum stem. It's much slower than the built-in detector, especially without a GPU.
Its code is MIT, but **the models it downloads are for non-commercial use only** (see its licence notes).

## Setting up ACE-Step

ACE-Step 1.5 is a separate, free music model ([ACE-Music/ACE-Step-1.5](https://github.com/ACE-Music/ACE-Step-1.5), MIT).
It runs best on an NVIDIA GPU (4 GB of video memory is enough for the turbo model) and downloads its models on
first use.

- **Windows:** double-click **`Start ACE-Step.bat`** in the Hyphenated-Audio folder.
- **Mac / Linux:** run **`./start_acestep.sh`**.

The first run downloads ACE-Step into an `ace-step` folder next to Hyphenated-Audio, then starts its API server at
`http://127.0.0.1:8001`. Leave that window open, come back here and press **Check connection**.
Already running ACE-Step somewhere else? Put its address in **Connection**, or set `STEMFORGE_ACESTEP_URL`.

**Fix a section** and **Re-render** work with the default turbo model. **Extract one instrument** and
**Add a backing band** need a base model on the server (`acestep-v15-base` or `acestep-v15-xl-base`).

## Tips

- For a section fix, set the start and end a little wider than the problem, and put the corrected words in
  *Lyrics*. Only that section changes: Hyphenated-Audio splices it back in with short crossfades.
- Generate 2–4 takes and keep the best one. Nothing changes in your job until you press **Keep this take**.
- Replaced versions are kept in the job's `history/` folder, so you can always go back.
"""


def main():
    ap = argparse.ArgumentParser(description="Hyphenated-Audio web interface")
    ap.add_argument("--host", default=os.environ.get("STEMFORGE_HOST", "127.0.0.1"),
                    help="127.0.0.1 = only this computer; 0.0.0.0 = your network / server")
    ap.add_argument("--port", type=int, default=int(os.environ.get("STEMFORGE_PORT", 7860)))
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    pw = os.environ.get("STEMFORGE_PASSWORD")
    auth = (os.environ.get("STEMFORGE_USER", "hyphenated-audio"), pw) if pw else None
    if args.host != "127.0.0.1" and not auth:
        print("WARNING: Hyphenated-Audio is reachable from other machines with no password. Set STEMFORGE_PASSWORD.")

    build_ui().queue(default_concurrency_limit=1).launch(
        server_name=args.host, server_port=args.port, inbrowser=not args.no_browser, auth=auth,
        allowed_paths=[str(OUT_ROOT)], theme=ui_theme.theme(), css=CSS,
        max_file_size="2gb", favicon_path=str(ui_theme.FAVICON),
    )


if __name__ == "__main__":
    main()
