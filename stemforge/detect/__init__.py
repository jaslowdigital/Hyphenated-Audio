"""AI Music Detector: several independent detectors on one track, one combined verdict, and a breakdown.

Engines (see engines.py): ArtifactNet (Intrect), Fakeprint (lofcz / Deezer method), SpecTTTra (SONICS via AIGM
Detector), Music Forensics (Vegoni) and Hyphenated-Audio's own codec fingerprint. Trained models count fully in the
combined score; rule-based evidence counts for less. Engines that aren't installed are listed with how to add
them. Model files download once from Hugging Face; the audio itself never leaves the computer.

Detection is a research estimate, not proof: every engine was trained or tuned on particular generators and can
be wrong on newer ones, on heavily mastered audio, and on human music that happens to share the same traits.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..audio_io import SAMPLE_RATE, load_audio
from .base import DetectionReport, EngineResult, ModelUnavailable, Timer, combine, verdict
from .engines import BY_KEY, ENGINES

WEB_DEMO = "https://demo.intrect.io/"


def engine_status() -> list[tuple[str, bool, str]]:
    """(name, ready, note) for every engine, for the UI."""
    return [(e.name, *e.ready()) for e in ENGINES]


def detect(path: str | Path | None = None, audio: np.ndarray | None = None, sr: int = SAMPLE_RATE,
           engines: list[str] | None = None, allow_download: bool = True, log=print,
           name: str | None = None) -> DetectionReport:
    """Run the chosen engines (default: all) on a file or on float audio (channels, samples)."""
    if audio is None:
        audio = load_audio(path, SAMPLE_RATE)
        sr = SAMPLE_RATE
    mono = (audio.mean(0) if audio.ndim == 2 else audio).astype(np.float32)
    results: list[EngineResult] = []
    for e in ENGINES:
        if engines is not None and e.key not in engines:
            continue
        ok, why = e.ready()
        if not ok:
            results.append(e.result(status="unavailable", note=why))
            continue
        try:
            with Timer() as t:
                r = e.run(mono, sr, Path(path) if path else None, allow_download, log)
            r.seconds = t.seconds
        except ModelUnavailable as err:
            r = e.result(status="unavailable", note=str(err))
        except Exception as err:                       # one broken engine must not sink the report
            log(f"{e.name} failed: {err}")
            r = e.result(status="error", note=f"{err.__class__.__name__}: {err}")
        results.append(r)
    p, agreement = combine(results)
    return DetectionReport(file=name or (Path(path).name if path else "audio"), duration_s=len(mono) / sr,
                           p_ai=p, verdict=verdict(p), agreement=agreement, engines=results)


def report_md(reports: list[DetectionReport]) -> str:
    lines = ["# AI music detection report", "",
             "Several independent detectors, each with its own method. The combined score is a weighted mean: "
             "trained models count fully, rule-based evidence counts for less. **This is an estimate, not proof.**",
             ""]
    for rep in reports:
        lines += [f"## {rep.file}", "",
                  f"**{rep.verdict}**" + (f" · combined score **{rep.p_ai:.0%}**" if rep.p_ai is not None else "")
                  + f" · {rep.duration_s:.0f} s", "", rep.agreement, "",
                  "| Engine | Type | Score | Verdict | Status |", "|---|---|---|---|---|"]
        for r in rep.engines:
            score = f"{r.p_ai:.0%}" if r.p_ai is not None else ("none found" if r.status == "ok" else "—")
            kind = "trained model" if r.kind == "model" else "evidence"
            status = "ran" if r.status == "ok" else ("not available" if r.status == "unavailable" else "error")
            lines.append(f"| {r.name} | {kind} | {score} | {r.verdict} | {status} |")
        lines.append("")
        for r in rep.engines:
            e = BY_KEY.get(r.key)
            lines += [f"### {r.name}", "", e.about if e else "", ""]
            if r.status == "ok":
                lines += [f"- {d}" for d in r.details]
                lines.append(f"- Weight in the combined score: {r.weight:g} · took {r.seconds:.1f} s")
            else:
                lines.append(f"- Not used: {r.note}")
            lines += [f"- Source: {r.source}", f"- Licence: {r.licence}", ""]
    lines += ["## Second opinion", "",
              f"Intrect runs ArtifactNet online at {WEB_DEMO}. That uploads the file to their service, so "
              "Hyphenated-Audio doesn't do it for you.", "",
              "## Limits", "",
              "- The models were trained on 2023–2025 generators (Suno ≤ 5, Udio ≤ 1.5 and others) and can miss "
              "newer ones.",
              "- Mastering, MP3 / streaming compression, and stem separation change the traces they look for.",
              "- Human music can share some traits (hard frequency cutoffs, quantized beats, synthesized sounds).",
              "- Don't use a score as evidence about a person or for rights decisions on its own."]
    return "\n".join(lines) + "\n"


def report_json(reports: list[DetectionReport]) -> str:
    return json.dumps([r.to_dict() for r in reports], indent=2)
