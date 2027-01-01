"""AI Studio: run ACE-Step on a stem from a finished job, then keep the take you like.

Keeping a take updates the job in place: the stem's file in `cleaned/` is replaced (the old version moves to
`history/`) or a new stem is added, its MIDI is rewritten, REPORT.md lists the edit, and both ZIPs are rebuilt.
So you still download everything together at the end.
"""

from __future__ import annotations

import re
import shutil
import time
from pathlib import Path

import numpy as np
import pretty_midi

from .acestep import REPLACES_STEM, TASKS, AceStepClient, AceStepRequest
from .audio_io import SAMPLE_RATE, load_audio, match_loudness, rms, save_wav
from .pipeline import JobResult, StemResult, finish_job
from .transcribe import transcribe, write_midi

TASK_LABEL = {v: k for k, v in TASKS.items()}
FADE_S = 0.15            # crossfade at each edge of a repainted section


def generate(job: JobResult, stem_name: str, req: AceStepRequest, client: AceStepClient | None = None,
             progress=lambda msg: None) -> list[Path]:
    """Send one stem to ACE-Step. Returns the downloaded takes (saved under the job's `ai/` folder)."""
    stem = job.stem(stem_name)
    client = client or AceStepClient()
    out = job.job_dir / "ai"
    tag = f"{_safe(stem_name)}_{req.task}_{time.strftime('%H%M%S')}"
    return client.run(stem.final, req, out, stem=tag, progress=progress)


def keep_take(job: JobResult, stem_name: str, take: str | Path, req: AceStepRequest, mode: str = "auto",
              new_name: str = "", log=print) -> StemResult:
    """Put an ACE-Step take into the job.

    mode: "replace" swaps it in for the stem, "add" adds it as a new stem, "auto" picks by task
    (fix a section / re-render replace; new instrument / extract / backing band add).
    """
    stem = job.stem(stem_name)
    if mode == "auto":
        mode = "replace" if req.task in REPLACES_STEM else "add"
    ext = (stem.final.suffix or ".wav") if stem.final else ".wav"
    current = load_audio(stem.final)
    ai = _fit(load_audio(take), current.shape)

    if mode == "replace":
        if req.task == "repaint":
            # level-match the new section to the old one, then splice: the rest stays untouched
            a = int(max(0.0, req.start) * SAMPLE_RATE)
            b = current.shape[1] if req.end is None or req.end < 0 else int(req.end * SAMPLE_RATE)
            if b > a:
                ai = ai * min(rms(current[:, a:b]) / rms(ai[:, a:b]), 4.0)
            ai = _splice(current, ai, req.start, req.end, SAMPLE_RATE)
        else:
            ai = match_loudness(ai, current)
        hist = job.job_dir / "history" / f"{stem.name}_v{_next_version(job, stem.name)}{ext}"
        hist.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(stem.final, hist)
        stem.cleaned = save_wav(job.job_dir / "cleaned" / f"{stem.name}{ext}", ai)
        if stem.removed and stem.removed.exists():   # no longer describes the current version
            stem.removed.unlink()
        stem.removed = None
        target = stem
        result = f"replaced (previous version in history/{hist.name})"
    elif mode == "add":
        name = _unique_name(job, new_name.strip() or _default_name(stem.name, req))
        stem_type = _stem_type_for(req) or stem.stem_type
        path = save_wav(job.job_dir / "cleaned" / f"{name}{ext}", ai)
        target = StemResult(name=name, stem_type=stem_type, original=path, cleaned=None, source="ai",
                            steps=[f"ACE-Step: {TASK_LABEL.get(req.task, req.task).lower()}"])
        job.stems.append(target)
        result = f"added as new stem “{name}”"
    else:
        raise ValueError(f"mode must be replace, add or auto, not {mode!r}")

    if job.opts.make_midi:
        _remake_midi(job, target, log)
    job.edits.append({"stem": stem.name, "task": req.task, "label": TASK_LABEL.get(req.task, req.task),
                      "details": _details(req), "result": result, "take": Path(take).name,
                      "time": time.strftime("%Y-%m-%d %H:%M:%S")})
    finish_job(job)
    log(f"{TASK_LABEL.get(req.task, req.task)} on {stem.name}: {result}")
    return target


# ---------------------------------------------------------------- helpers

def _fit(x: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """Match channel count and length to the stem it belongs to."""
    ch, n = shape
    if x.shape[0] != ch:
        x = np.repeat(x, ch, axis=0) if x.shape[0] == 1 else x.mean(0, keepdims=True) if ch == 1 else x[:ch]
    if x.shape[1] < n:
        x = np.pad(x, ((0, 0), (0, n - x.shape[1])))
    return np.ascontiguousarray(x[:, :n], dtype=np.float32)


def _splice(current: np.ndarray, ai: np.ndarray, start: float, end: float | None, sr: int) -> np.ndarray:
    """Use the AI audio only inside [start, end] with short crossfades, so the rest stays bit-for-bit yours."""
    n = current.shape[1]
    a = int(max(0.0, start) * sr)
    b = n if end is None or end < 0 else min(n, int(end * sr))
    if b <= a:
        return current
    f = min(int(FADE_S * sr), (b - a) // 2)
    w = np.zeros(n, np.float32)
    w[a:b] = 1.0
    if f > 0:
        ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, f, dtype=np.float32))
        w[a:a + f] = ramp
        if b < n:
            w[b - f:b] = ramp[::-1]
    return (current * (1 - w) + ai * w).astype(np.float32)


def _remake_midi(job: JobResult, stem: StemResult, log) -> None:
    if stem.source == "knocks" or (stem.stem_type == "vocals" and not job.opts.midi_vocals):
        return
    audio = load_audio(stem.final)
    knocks = None
    if job.opts.guitar_knocks and stem.stem_type == "guitar":
        from .knocks import detect_knocks
        knocks = detect_knocks(audio, SAMPLE_RATE)
    inst = transcribe(stem.final, audio, SAMPLE_RATE, stem.stem_type, job.tempo, log,
                      drum_engine=job.opts.drum_engine, knocks=knocks, name=stem.name)
    if inst is not None and inst.notes:
        inst.name = stem.name
        stem.midi = write_midi([inst], job.tempo, job.job_dir / "midi" / f"{stem.name}.mid")
        stem.notes = len(inst.notes)
    else:
        if stem.midi and stem.midi.exists():
            stem.midi.unlink()
        stem.midi, stem.notes = None, 0
    parts = []
    for r in job.stems:
        if r.midi and r.midi.exists():
            parts.extend(pretty_midi.PrettyMIDI(str(r.midi)).instruments)
    all_path = job.job_dir / "midi" / "_all_stems.mid"
    if len(parts) > 1:
        write_midi(parts, job.tempo, all_path)
    elif all_path.exists():
        all_path.unlink()


def _details(req: AceStepRequest) -> str:
    bits = []
    if req.task == "repaint":
        bits.append(f"{req.start:g}s – {'end' if req.end is None else f'{req.end:g}s'}")
    if req.task == "cover":
        bits.append(f"strength {req.cover_strength:.2f}")
    if req.track_name and req.task in ("lego", "extract"):
        bits.append(req.track_name.replace("_", " "))
    if req.instruments and req.task == "complete":
        bits.append(", ".join(req.instruments))
    if req.prompt:
        bits.append(f"“{req.prompt[:60]}”")
    return " · ".join(bits)


_ACE_TO_STEM = {"vocals": "vocals", "backing_vocals": "vocals", "drums": "drums", "percussion": "drums",
                "bass": "bass", "guitar": "guitar", "keyboard": "piano", "synth": "synth", "strings": "synth",
                "brass": "synth", "woodwinds": "synth", "fx": "other"}


def _stem_type_for(req: AceStepRequest) -> str | None:
    if req.task in ("lego", "extract") and req.track_name:
        return _ACE_TO_STEM.get(req.track_name, "other")
    if req.task == "complete":
        return "full mix"
    return None


def _default_name(base: str, req: AceStepRequest) -> str:
    if req.task == "lego":
        return f"{base} + AI {req.track_name.replace('_', ' ')}"
    if req.task == "extract":
        return f"{base} - {req.track_name.replace('_', ' ')}"
    if req.task == "complete":
        return f"{base} + AI band"
    return f"{base} (AI)"


def _unique_name(job: JobResult, name: str) -> str:
    name = _safe(name, keep_spaces=True)
    existing = {r.name.lower() for r in job.stems}          # Windows files don't know upper from lower case
    out, n = name, 2
    while out.lower() in existing:
        out, n = f"{name} {n}", n + 1
    return out


def _next_version(job: JobResult, name: str) -> int:
    hist = job.job_dir / "history"
    return 1 + sum(1 for _ in hist.glob(f"{name}_v*")) if hist.exists() else 1


def _safe(name: str, keep_spaces: bool = False) -> str:
    pat = r"[^\w\-+ ().–]" if keep_spaces else r"[^\w\-]+"
    out = re.sub(pat, "_", name).strip(" ._") or "stem"
    return out[:80]
