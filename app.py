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

from stemforge import __version__
from stemforge.acestep import (REPLACES_STEM, TASK_HELP, TASKS, TRACK_NAMES, AceStepClient, AceStepError,
                               AceStepRequest, status_text)
from stemforge import drum2midi_engine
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

CSS = """
#title h1 {margin-bottom: 0}
#title p {margin-top: .25rem}
.big-btn {font-size: 1.1rem !important; min-height: 52px}
.small-note {opacity: .75; font-size: .9rem}
.step-note {opacity: .8; font-size: .92rem; margin: -.25rem 0 .5rem}
"""


# ---------------------------------------------------------------- helpers

def status_chips() -> str:
    sep = available_backend()
    return " · ".join([
        f"Stem splitting: **{sep}**" if sep else "Stem splitting: **not installed**",
        "MIDI (Basic Pitch): **ready**" if basic_pitch_available() else "MIDI for melodic parts: **not installed**",
        "Drum MIDI: **drum2midi**" if drum2midi_engine.available() else "Drum MIDI: built-in",
        status_text(),
    ])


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

def preview_files(files):
    if not files:
        return gr.update(value=[], visible=False), "Drop files above to begin."
    try:
        found = collect_inputs(_paths(files), Path(tempfile.mkdtemp(prefix="stemforge_preview_")))
    except Exception as e:
        return gr.update(value=[], visible=False), f"Couldn't read the upload: {e}"
    if not found:
        return gr.update(value=[], visible=False), "No audio files found in that upload."
    if len(found) == 1 and found[0].stem_type == "other":
        found[0].stem_type = "full mix"
    rows = [[f.name, f.stem_type] for f in found]
    msg = f"Found **{len(found)}** audio file{'s' if len(found) != 1 else ''}. Check the type column, then press **Fix my tracks**."
    return gr.update(value=rows, visible=True), msg


DRUM_ENGINES = {"Auto (drum2midi if installed)": "auto", "Built-in (fast)": "builtin", "drum2midi": "drum2midi"}


def process(files, table, strength, split, do_clean, do_midi, out_fmt, deess, gate, rvq, rvq_rate, residue,
            resonance, hiss, vst_text, drums, vocal_midi, knocks, progress=gr.Progress()):
    # leave every other output alone until there's a result: changing the track list here would queue a
    # "track changed" event that runs after the job and clears the players again
    blank = tuple(gr.update() for _ in range(10))
    if not files:
        yield ("Please add at least one file.",) + blank
        return
    overrides = {}
    rows = table.values.tolist() if hasattr(table, "values") else (table or [])
    for row in rows:
        if len(row) >= 2 and row[0]:
            overrides[str(row[0])] = row[1] if row[1] in STEM_TYPES else "auto"

    opts = JobOptions(
        strength=strength / 100, split_mixes=split, clean_audio=do_clean, make_midi=do_midi,
        deess=deess.lower(), gate=gate.lower(), rvq=rvq, rvq_rate=CODEC_RATES.get(rvq_rate), residue=residue,
        resonance=resonance, hiss=hiss, output_format=out_fmt.lower(),
        drum_engine=DRUM_ENGINES.get(drums, "auto"), midi_vocals=vocal_midi, guitar_knocks=knocks,
        vst_paths=[l.strip() for l in (vst_text or "").splitlines() if l.strip()],
        stem_overrides=overrides,
    )
    log_lines: list[str] = []
    yield ("⏳ Working… this can take a few minutes per song.",) + blank
    try:
        job = run_job(_paths(files), OUT_ROOT, opts, log=lambda m: log_lines.append(f"- {m}"),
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
    text = status_text(client)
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
            req.__dict__)


def keep_selected(job_dir, stem, take_label, take_paths, req_dict, mode, new_name):
    job = _job(job_dir)
    nothing = (gr.update(), gr.update(), gr.update(), gr.update(), gr.update(), gr.update())
    if not job or not take_paths or not take_label or not req_dict:
        return ("Generate some takes first.",) + nothing
    take = take_paths[int(take_label.split()[-1]) - 1]
    req = AceStepRequest(**req_dict)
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

def build_ui() -> gr.Blocks:
    with gr.Blocks(title="Hyphenated-Audio", analytics_enabled=False) as demo:
        job_state = gr.State(None)       # job folder of the current job
        takes_state = gr.State([])       # downloaded ACE-Step takes
        req_state = gr.State(None)       # the request that made them

        gr.Markdown(f"# 🎛️ Hyphenated-Audio\nFix AI-generated songs and stems, turn them into MIDI, and repair sections with "
                    f"ACE-Step, all on your own computer. <span class='small-note'>v{__version__}</span>",
                    elem_id="title")
        chips = gr.Markdown(status_chips(), elem_classes="small-note")

        with gr.Tabs() as tabs:
            # ======================================================= 1 · fix tracks
            with gr.Tab("1 · Fix tracks", id="fix"):
                with gr.Row(equal_height=False):
                    with gr.Column(scale=5):
                        files = gr.File(label="Drop a song, stems, or a ZIP folder (WAV, FLAC, MP3, AIFF…)",
                                        file_count="multiple",
                                        file_types=[".wav", ".flac", ".mp3", ".aif", ".aiff", ".ogg", ".m4a", ".zip"],
                                        height=170)
                        found_msg = gr.Markdown("Drop files above to begin.")
                        table = gr.Dataframe(headers=["File", "Type"], datatype=["str", "str"], visible=False,
                                             interactive=True, column_count=(2, "fixed"),
                                             label=f"Check each file's type ({', '.join(STEM_TYPES[1:])})")
                        strength = gr.Slider(0, 100, value=50, step=5, label="Cleanup strength",
                                             info="Start around 40–60. Higher removes more but can dull the sound.")
                        with gr.Row():
                            split = gr.Checkbox(True, label="Split full songs into stems")
                            do_clean = gr.Checkbox(True, label="Clean up audio")
                            do_midi = gr.Checkbox(True, label="Make MIDI")
                        out_fmt = gr.Radio(["FLAC", "WAV"], value="FLAC", label="Download format",
                                           info="Both are lossless 24-bit. FLAC files are about half the size.")
                        with gr.Accordion("Advanced cleanup", open=False):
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
                                residue = gr.Checkbox(True, label="Reduce metallic / watery shimmer")
                                resonance = gr.Checkbox(True, label="Tame ringing frequencies")
                                hiss = gr.Checkbox(False, label="Reduce steady hiss")
                            vst = gr.Textbox(label="Your own VST3 / AU plugins (optional, one path per line)", lines=2,
                                             placeholder=r"C:\Program Files\Common Files\VST3\SomePlugin.vst3",
                                             info="Runs after the built-in cleanup with each plugin's default settings.")
                        with gr.Accordion("MIDI", open=False):
                            drums = gr.Radio(list(DRUM_ENGINES), value="Auto (drum2midi if installed)",
                                             label="Drum MIDI",
                                             info="drum2midi writes the full kit (toms, open/pedal hats, ride, crash, "
                                                  "ghost notes) but is slower and an optional install; see Help.")
                            with gr.Row():
                                vocal_midi = gr.Checkbox(True, label="Make MIDI for vocals",
                                                         info="Off = keep vocals as audio only: the words and rasp "
                                                              "don't survive MIDI anyway.")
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

            # ======================================================= 2 · AI studio
            with gr.Tab("2 · AI Studio (ACE-Step)", id="studio"):
                with gr.Row():
                    conn = gr.Markdown(status_text())
                with gr.Accordion("Connection", open=False):
                    with gr.Row():
                        ace_url = gr.Textbox(value=AceStepClient().url, label="ACE-Step server",
                                             info="Its REST API server. Start it with “Start ACE-Step” (see Help).")
                        ace_key = gr.Textbox(value="", type="password", label="API key (if the server has one)")
                        check = gr.Button("Check connection", scale=0)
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
                        with gr.Accordion("Generation settings", open=False):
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

            # ======================================================= help
            with gr.Tab("Help", id="help"):
                gr.Markdown(HELP)

        # ---------------------------------------------------- wiring
        files.change(preview_files, files, [table, found_msg])
        go.click(process,
                 [files, table, strength, split, do_clean, do_midi, out_fmt, deess, gate, rvq, rvq_rate, residue,
                  resonance, hiss, vst, drums, vocal_midi, knocks],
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
        allowed_paths=[str(OUT_ROOT)], theme=gr.themes.Soft(primary_hue="violet"), css=CSS,
        max_file_size="2gb",
    )


if __name__ == "__main__":
    main()
