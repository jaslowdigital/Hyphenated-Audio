"""A/B lab: run several cleanup configurations on the same tracks, measure how much each one changed the audio,
and make loudness-matched listening copies so you can compare them by ear.

Configurations include two controls (bypass, and a fixed -3 dB high shelf) so the numbers have something to be
read against, Hyphenated-Audio's recipes, its codec stage alone, Intrect's plug-ins when installed, and any of
your own VST3 / AU plug-ins. Settings are fixed before the run; nothing is tuned on the results.

Every version of an example is cut to the same aligned interval and brought to the same loudness (-20 LUFS, or
lower for the whole example if any version would pass -1 dBTP), with no limiter, so you compare tone, not level.
Measurements are made on the full-resolution outputs. See measure.py for what each number means.
"""

from __future__ import annotations

import csv
import io
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy import signal

from ..audio_io import SAMPLE_RATE, load_audio, save_wav
from ..clean import CleanSettings, clean
from ..ingest import guess_stem_type
from .measure import BAND_NAMES, loudness_lufs, measure, true_peak_dbtp

TARGET_LUFS = -20.0
PEAK_CEILING_DBTP = -1.0


@dataclass
class Config:
    key: str
    label: str
    kind: str                       # control / recipe / stage / plugin
    note: str = ""

    def process(self, audio: np.ndarray, sr: int, stem_type: str, log) -> np.ndarray:
        return _PROCESS[self.kind](self, audio, sr, stem_type, log)


def _bypass(cfg, x, sr, stem_type, log):
    return x.copy()


def _high_shelf(cfg, x, sr, stem_type, log, gain_db=-3.0, f0=5000.0):
    a = 10 ** (gain_db / 40)                    # RBJ cookbook high shelf, S = 1
    w0 = 2 * np.pi * f0 / sr
    alpha = np.sin(w0) / 2 * np.sqrt(2)
    c = np.cos(w0)
    b = [a * ((a + 1) + (a - 1) * c + 2 * np.sqrt(a) * alpha), -2 * a * ((a - 1) + (a + 1) * c),
         a * ((a + 1) + (a - 1) * c - 2 * np.sqrt(a) * alpha)]
    den = [(a + 1) - (a - 1) * c + 2 * np.sqrt(a) * alpha, 2 * ((a - 1) - (a + 1) * c),
           (a + 1) - (a - 1) * c - 2 * np.sqrt(a) * alpha]
    return signal.lfilter(np.array(b) / den[0], np.array(den) / den[0], x, axis=-1).astype(np.float32)


def _recipe(cfg, x, sr, stem_type, log):
    from .. import recipes
    o = recipes.get(cfg.note).options()
    s = CleanSettings(strength=o["strength"], declick=o["declick"], deshimmer=o["deshimmer"], rvq=o["rvq"], residue=o["residue"], resonance=o["resonance"],
                      hiss=o["hiss"], air=o["air"], side_hf=o["side_hf"],
                      deess=(o["deess"] == "on") or (o["deess"] == "auto" and stem_type == "vocals"),
                      gate=o["gate"] == "on")
    return clean(x, sr, stem_type, s, log)


def _rvq_only(cfg, x, sr, stem_type, log):
    if cfg.key == "declick":
        from ..declick import declick
        return declick(x, sr, log=log)
    if cfg.key.startswith("deshimmer:"):
        from ..deshimmer_engine import run
        mode = cfg.key.split(":", 1)[1]
        y = run(x, sr, mode, log)
        if y is x:
            raise RuntimeError("Deshimmer didn't run (see the log)")
        return y
    return clean(x, sr, stem_type, CleanSettings(strength=0.5, declick=False, rvq=True, residue=False,
                                                 resonance=False, air=0), log)


def _intrect(cfg, x, sr, stem_type, log):
    from .. import intrect
    r = intrect.run(cfg.note, x, sr, log)
    if not r.ran:
        raise RuntimeError(r.note)
    return r.audio


def _plugin(cfg, x, sr, stem_type, log):
    from ..clean import run_vst_chain
    return run_vst_chain(x, sr, [cfg.note], log)


_PROCESS = {"control": None, "recipe": _recipe, "stage": _rvq_only, "intrect": _intrect, "plugin": _plugin}


def available_configs(vst_paths: list[str] | None = None) -> list[Config]:
    from .. import intrect, recipes
    out = [Config("bypass", "Bypass (control)", "control", "No processing: every measure should read as no change."),
           Config("shelf", "−3 dB high shelf (control)", "control",
                  "A plain tone change (−3 dB above 5 kHz), to show what a simple EQ scores."),
           Config("rvq", "Hyphenated-Audio: codec removal only", "stage", "Just the AI codec (RVQ) stage."),
           Config("declick", "Suno click remover only", "stage",
                  "Just the Suno v5.5 click / tick repair (suno-declicker).")]
    from ..deshimmer_engine import available as deshimmer_available
    if deshimmer_available():
        out += [Config("deshimmer:factory", "Deshimmer (factory settings)", "stage",
                       "Deshimmer with its default settings, mastering off."),
                Config("deshimmer:auto", "Deshimmer (auto-analysed)", "stage",
                       "Deshimmer with settings from its own scene analysis, mastering off.")]
    for key, label in recipes.KEYS.items():
        out.append(Config(f"recipe:{key}", f"Hyphenated-Audio: {label}", "recipe", label))
    for name, path in intrect.available().items():
        if path:
            out.append(Config(f"intrect:{name}", f"Intrect {name}", "intrect", name))
    for p in vst_paths or []:
        if p.strip():
            out.append(Config(f"plugin:{Path(p).stem}", f"Plug-in: {Path(p).stem}", "plugin", p.strip()))
    return out


DEFAULT_KEYS = ["bypass", "shelf", "rvq", "recipe:default", "recipe:metallic"]


@dataclass
class LabRow:
    file: str
    config: str
    label: str
    output: Path | None
    listen: Path | None
    m: dict = field(default_factory=dict)
    error: str = ""


@dataclass
class LabResult:
    out_dir: Path
    rows: list[LabRow]
    configs: list[Config]
    files: list[str]
    listen_targets: dict[str, float]

    def summary(self) -> list[dict]:
        out = []
        for c in self.configs:
            rs = [r for r in self.rows if r.config == c.key and not r.error]
            if not rs:
                continue
            ch = [r.m["change_db"] for r in rs]
            lu = [r.m["loudness_change_lu"] for r in rs if r.m["loudness_change_lu"] is not None]
            bands = np.array([r.m["band_change_db"] for r in rs])
            out.append({"config": c.label, "inputs": len(rs), "median_change_db": float(np.median(ch)),
                        "min_change_db": float(np.min(ch)), "max_change_db": float(np.max(ch)),
                        "median_loudness_change_lu": float(np.median(lu)) if lu else None,
                        "files_reaching_0dbfs": sum(r.m["true_peak_dbtp"] >= 0 or r.m["clipped_samples"] > 0
                                                    for r in rs),
                        "median_band_change_db": [float(np.nanmedian(bands[:, i])) for i in range(bands.shape[1])]})
        return out


def run_lab(paths: list[Path], config_keys: list[str], out_root: Path, references: dict[str, Path] | None = None,
            vst_paths: list[str] | None = None, max_seconds: float = 60.0, log=print,
            progress=lambda frac, msg: None) -> LabResult:
    """paths: input files. references: input file stem -> clean original (for codec-damage examples)."""
    configs_all = {c.key: c for c in available_configs(vst_paths)}
    configs = [configs_all[k] for k in config_keys if k in configs_all]
    out_dir = out_root / time.strftime("ab_lab_%Y%m%d_%H%M%S")
    rows: list[LabRow] = []
    targets: dict[str, float] = {}
    n = max(len(paths) * len(configs), 1)
    step = 0
    files: list[str] = []
    for path in paths:
        path = Path(path)
        name, i = path.stem, 2
        while name.lower() in {f.lower() for f in files}:        # song.wav and song.mp3
            name, i = f"{path.stem}_{i}", i + 1
        try:
            x = load_audio(path)[:, : int(max_seconds * SAMPLE_RATE)]
        except Exception as e:
            log(f"Skipped: {e}")
            continue
        files.append(name)
        ref = None
        if references and path.stem in references:
            ref = load_audio(references[path.stem])[:, : x.shape[1] + SAMPLE_RATE * 2]
        stem_type = guess_stem_type(name)
        if stem_type == "other":
            stem_type = "full mix"
        outs: dict[str, np.ndarray] = {}
        for c in configs:
            progress(step / n, f"{name}: {c.label}")
            step += 1
            try:
                y = x.copy() if c.kind == "control" and c.key == "bypass" else (
                    _high_shelf(c, x, SAMPLE_RATE, stem_type, log) if c.key == "shelf" else
                    c.process(x, SAMPLE_RATE, stem_type, log))
                y = np.asarray(y, dtype=np.float32)
                m = measure(x, y, SAMPLE_RATE, reference=ref)
                p = save_wav(out_dir / "outputs" / name / f"{_safe(c.key)}.flac", y)
                outs[c.key] = y
                rows.append(LabRow(name, c.key, c.label, p, None, m))
            except Exception as e:
                log(f"{c.label} on {name}: {e}")
                rows.append(LabRow(name, c.key, c.label, None, None, {}, str(e)))
        targets[name] = _listening_copies(name, x, outs, out_dir, rows)
    if not files:
        raise ValueError("None of these files can be read as audio. They may be damaged.")
    result = LabResult(out_dir, rows, configs, files, targets)
    write_reports(result)
    progress(1.0, "Done")
    return result


def match_references(inputs: list[Path], refs: list[str | Path]) -> dict[str, Path]:
    """A clean original belongs to an input when their names match, ignoring case and words like original / clean /
    lossless / reference / mp3 / damaged (so piano_mp3.wav pairs with piano_original.wav)."""
    import re
    norm = lambda n: re.sub(r"[\s_\-]*(original|clean|lossless|reference|ref|mp3|damaged)[\s_\-]*", "",
                            n.lower()).strip(" _-")
    by = {norm(Path(r).stem): Path(r) for r in refs}
    return {Path(p).stem: by[norm(Path(p).stem)] for p in inputs if norm(Path(p).stem) in by}


def _listening_copies(name: str, x: np.ndarray, outs: dict[str, np.ndarray], out_dir: Path, rows) -> float:
    """Same interval and loudness for every version; one lower target for the whole example if any version
    would pass the peak ceiling. No limiter."""
    versions = {"original": x, **outs}
    loud = {k: loudness_lufs(v, SAMPLE_RATE) for k, v in versions.items()}
    target = TARGET_LUFS
    for k, v in versions.items():
        if loud[k] is None:
            continue
        peak_after = true_peak_dbtp(v) + (target - loud[k])
        if peak_after > PEAK_CEILING_DBTP:
            target -= peak_after - PEAK_CEILING_DBTP
    for k, v in versions.items():
        g = 10 ** ((target - loud[k]) / 20) if loud[k] is not None else 1.0
        p = save_wav(out_dir / "listen" / name / f"{_safe(k)}.flac", v * g)
        for r in rows:
            if r.file == name and r.config == k:
                r.listen = p
    return float(target)


def _safe(s: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in s)


# ---------------------------------------------------------------- reports

def report_md(res: LabResult) -> str:
    L = ["# A/B lab results", "",
         "How much each configuration **changed** the audio, measured on the same inputs with fixed settings. "
         "More-negative change means *less* change, not better sound. Judge quality by ear with the "
         "loudness-matched listening copies.", "",
         f"{len(res.files)} input{'s' if len(res.files) != 1 else ''}: " + ", ".join(res.files), "",
         "## Change per configuration", "",
         "| Configuration | Inputs | Median change (dB) | Range (dB) | Median loudness change (LU) | Files reaching 0 dBFS |",
         "|---|---|---|---|---|---|"]
    summ = res.summary()
    for s in summ:
        lu = f"{s['median_loudness_change_lu']:+.2f}" if s["median_loudness_change_lu"] is not None else "—"
        L.append(f"| {s['config']} | {s['inputs']} | {s['median_change_db']:.2f} | {s['min_change_db']:.2f} to "
                 f"{s['max_change_db']:.2f} | {lu} | {s['files_reaching_0dbfs']} |")
    L += ["", "## Median energy change by band (dB, after the gain fit)", "",
          "| Configuration | " + " | ".join(BAND_NAMES) + " |", "|---|" + "---|" * len(BAND_NAMES)]
    for s in summ:
        L.append(f"| {s['config']} | " + " | ".join(f"{v:+.2f}" for v in s["median_band_change_db"]) + " |")
    refs = [r for r in res.rows if not r.error and "reference" in r.m]
    if refs:
        L += ["", "## Against a clean original", "",
              "Error: RMS difference from the original, aligned, no gain fit. LSD: log-spectral distance. "
              "Lower = closer to the original. Compare output with input to see whether the tool moved toward it.",
              "", "| File | Configuration | Input error (dB) | Output error (dB) | Input LSD (dB) | Output LSD (dB) |",
              "|---|---|---|---|---|---|"]
        for r in refs:
            q = r.m["reference"]
            L.append(f"| {r.file} | {r.label} | {q['input_error_db']:.2f} | {q['output_error_db']:.2f} | "
                     f"{q['input_lsd_db']:.2f} | {q['output_lsd_db']:.2f} |")
    errs = [r for r in res.rows if r.error]
    if errs:
        L += ["", "## Didn't run", ""] + [f"- {r.label} on {r.file}: {r.error}" for r in errs]
    L += ["", "## Listening copies", "",
          "Each example's versions share one interval and one loudness target: "
          + ", ".join(f"{k} {v:.1f} LUFS" for k, v in res.listen_targets.items())
          + ". No limiter was used; a target lower than −20 LUFS means a version would otherwise have passed "
          "−1 dBTP.", "",
          "## Method", "",
          "Each output is aligned to its input (integer lag, correlation summed over channels), one overall gain is "
          "fitted, and the residual is reported relative to the input. Loudness is ITU-R BS.1770 integrated "
          "loudness; true peak is 4× oversampled. This follows the method Intrect published with its October 2026 "
          "comparison of AI-music artifact removers, reimplemented independently.", "",
          "**What this doesn't tell you:** which version sounds best, or how much of an artifact was removed. "
          "That needs listening."]
    return "\n".join(L) + "\n"


def write_reports(res: LabResult) -> None:
    res.out_dir.mkdir(parents=True, exist_ok=True)
    (res.out_dir / "REPORT.md").write_text(report_md(res), encoding="utf-8")
    data = {"files": res.files, "listen_targets_lufs": res.listen_targets, "summary": res.summary(),
            "rows": [{"file": r.file, "config": r.config, "label": r.label, "error": r.error,
                      "output": str(r.output) if r.output else None, **r.m} for r in res.rows]}
    (res.out_dir / "results.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["file", "config", "change_db", "loudness_change_lu", "true_peak_dbtp", "clipped_samples",
                *[f"band {b} (dB)" for b in BAND_NAMES], "ref_input_error_db", "ref_output_error_db",
                "ref_input_lsd_db", "ref_output_lsd_db", "error"])
    for r in res.rows:
        m, q = r.m, r.m.get("reference", {})
        w.writerow([r.file, r.label, m.get("change_db"), m.get("loudness_change_lu"), m.get("true_peak_dbtp"),
                    m.get("clipped_samples"), *(m.get("band_change_db") or [None] * 5),
                    q.get("input_error_db"), q.get("output_error_db"), q.get("input_lsd_db"),
                    q.get("output_lsd_db"), r.error])
    (res.out_dir / "results.csv").write_text(buf.getvalue(), encoding="utf-8")
