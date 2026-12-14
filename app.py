"""StemForge web interface. Run:  python app.py   then open http://127.0.0.1:7860"""

from __future__ import annotations

import argparse
import os
import tempfile
import traceback
from pathlib import Path

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")  # keep everything local

import gradio as gr

from stemforge import __version__
from stemforge.ingest import STEM_TYPES, collect_inputs
from stemforge.pipeline import JobOptions, run_job
from stemforge.separate import available_backend
from stemforge.transcribe import basic_pitch_available

ROOT = Path(__file__).resolve().parent

CODEC_RATES = {
    "Auto-detect": None,
    "75 Hz (EnCodec, most generators)": 75.0,
    "50 Hz (SoundStream)": 50.0,
    "86.1 Hz (DAC 44 kHz)": 86.1,
    "25 Hz": 25.0,
    "12.5 Hz": 12.5,
}
OUT_ROOT = Path(os.environ.get("STEMFORGE_OUTPUT", ROOT / "output"))

CSS = """
#title h1 {margin-bottom: 0}
#go {font-size: 1.15rem; min-height: 56px}
.small-note {opacity: .75; font-size: .9rem}
"""


def status_line() -> str:
    sep = available_backend()
    bits = [
        f"Stem splitting: **{sep}**" if sep else "Stem splitting: **not installed** (full mixes are cleaned as one file)",
        "MIDI for melodic parts: **ready**" if basic_pitch_available() else "MIDI for melodic parts: **not installed**",
    ]
    return " · ".join(bits)


def preview_files(files):
    if not files:
        return gr.update(value=[], visible=False), "Drop files above to begin."
    try:
        found = collect_inputs([f if isinstance(f, str) else f.name for f in files],
                               Path(tempfile.mkdtemp(prefix="stemforge_preview_")))
    except Exception as e:
        return gr.update(value=[], visible=False), f"Couldn't read the upload: {e}"
    if not found:
        return gr.update(value=[], visible=False), "No audio files found in that upload."
    if len(found) == 1 and found[0].stem_type == "other":
        found[0].stem_type = "full mix"
    rows = [[f.name, f.stem_type] for f in found]
    msg = f"Found **{len(found)}** audio file{'s' if len(found) != 1 else ''}. Check the type column, then press **Process**."
    return gr.update(value=rows, visible=True), msg


def process(files, table, strength, split, do_clean, do_midi, deess, gate, rvq, rvq_rate, residue, resonance,
            hiss, vst_text, progress=gr.Progress()):
    empty = (None, gr.update(choices=[], value=None), None, None, None, None, "", {})
    if not files:
        yield ("Please add at least one file.",) + empty
        return
    overrides = {}
    rows = table.values.tolist() if hasattr(table, "values") else (table or [])
    for row in rows:
        if len(row) >= 2 and row[0]:
            overrides[str(row[0])] = row[1] if row[1] in STEM_TYPES else "auto"

    opts = JobOptions(
        strength=strength / 100, split_mixes=split, clean_audio=do_clean, make_midi=do_midi,
        deess=deess.lower(), gate=gate.lower(), rvq=rvq, rvq_rate=CODEC_RATES.get(rvq_rate), residue=residue, resonance=resonance, hiss=hiss,
        vst_paths=[l.strip() for l in (vst_text or "").splitlines() if l.strip()],
        stem_overrides=overrides,
    )
    log_lines: list[str] = []

    def log(msg):
        log_lines.append(f"- {msg}")

    yield ("Working… this can take a few minutes per song.",) + empty
    try:
        result = run_job([f if isinstance(f, str) else f.name for f in files], OUT_ROOT, opts, log=log,
                         progress=lambda frac, msg: progress(frac, desc=msg))
    except Exception as e:
        traceback.print_exc()
        yield (f"**Something went wrong:** {e}\n\n" + "\n".join(log_lines),) + empty
        return

    stems = {r.name: r for r in result.stems}
    first = result.stems[0]
    status = f"✅ Done. Saved to `{result.job_dir}`" + ("\n\n" + "\n".join(log_lines) if log_lines else "")
    yield (
        status,
        str(result.zip_path),
        gr.update(choices=list(stems), value=first.name),
        *_stem_outputs(first),
        result.report_md,
        {k: _as_dict(v) for k, v in stems.items()},
    )


def _as_dict(r):
    return {k: (str(v) if isinstance(v, Path) else v) for k, v in r.__dict__.items()}


def _stem_outputs(r):
    get = (lambda k: r.get(k)) if isinstance(r, dict) else (lambda k: getattr(r, k))
    s = lambda v: str(v) if v else None
    return s(get("original")), s(get("cleaned")), s(get("removed")), s(get("midi"))


def pick_stem(name, stems):
    if not name or name not in (stems or {}):
        return None, None, None, None
    return _stem_outputs(stems[name])


def build_ui() -> gr.Blocks:
    with gr.Blocks(title="StemForge", analytics_enabled=False) as demo:
        stems_state = gr.State({})
        gr.Markdown(f"# 🎛️ StemForge\nClean up stems and turn them into MIDI, privately on your own computer. "
                    f"<span class='small-note'>v{__version__}</span>", elem_id="title")
        gr.Markdown(status_line(), elem_classes="small-note")

        with gr.Row(equal_height=False):
            with gr.Column(scale=5):
                files = gr.File(label="1 · Drop a song, stems, or a ZIP folder", file_count="multiple",
                                file_types=[".wav", ".flac", ".mp3", ".aif", ".aiff", ".ogg", ".m4a", ".zip"],
                                height=170)
                found_msg = gr.Markdown("Drop files above to begin.")
                table = gr.Dataframe(headers=["File", "Type"], datatype=["str", "str"], visible=False,
                                     interactive=True, column_count=(2, "fixed"),
                                     label=f"2 · Check each file's type ({', '.join(STEM_TYPES[1:])})")
                strength = gr.Slider(0, 100, value=50, step=5, label="3 · Cleanup strength",
                                     info="Start around 40–60. Higher removes more but can dull the sound.")
                with gr.Row():
                    split = gr.Checkbox(True, label="Split full songs into stems")
                    do_clean = gr.Checkbox(True, label="Clean up audio")
                    do_midi = gr.Checkbox(True, label="Make MIDI")
                with gr.Accordion("Advanced", open=False):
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
                go = gr.Button("Process", variant="primary", elem_id="go")

            with gr.Column(scale=6):
                status = gr.Markdown("Results will appear here.")
                zip_out = gr.File(label="Download everything (ZIP)")
                pick = gr.Dropdown(label="Listen to a stem", choices=[], interactive=True)
                with gr.Row():
                    a_orig = gr.Audio(label="Before", type="filepath", interactive=False)
                    a_clean = gr.Audio(label="After", type="filepath", interactive=False)
                a_removed = gr.Audio(label="What was removed (should sound like fizz, not music)",
                                     type="filepath", interactive=False)
                midi_out = gr.File(label="MIDI for this stem")
                with gr.Accordion("Report", open=False):
                    report = gr.Markdown()

        files.change(preview_files, files, [table, found_msg])
        go.click(process,
                 [files, table, strength, split, do_clean, do_midi, deess, gate, rvq, rvq_rate, residue, resonance,
                  hiss, vst],
                 [status, zip_out, pick, a_orig, a_clean, a_removed, midi_out, report, stems_state])
        pick.change(pick_stem, [pick, stems_state], [a_orig, a_clean, a_removed, midi_out])
    return demo


def main():
    ap = argparse.ArgumentParser(description="StemForge web interface")
    ap.add_argument("--host", default=os.environ.get("STEMFORGE_HOST", "127.0.0.1"),
                    help="127.0.0.1 = only this computer; 0.0.0.0 = your network / server")
    ap.add_argument("--port", type=int, default=int(os.environ.get("STEMFORGE_PORT", 7860)))
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    pw = os.environ.get("STEMFORGE_PASSWORD")
    auth = (os.environ.get("STEMFORGE_USER", "stemforge"), pw) if pw else None
    if args.host != "127.0.0.1" and not auth:
        print("WARNING: StemForge is reachable from other machines with no password. Set STEMFORGE_PASSWORD.")

    build_ui().queue(default_concurrency_limit=1).launch(
        server_name=args.host, server_port=args.port, inbrowser=not args.no_browser, auth=auth,
        allowed_paths=[str(OUT_ROOT)], theme=gr.themes.Soft(primary_hue="violet"), css=CSS,
        max_file_size="2gb",
    )


if __name__ == "__main__":
    main()
