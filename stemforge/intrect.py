"""Run Intrect's de-leak and de-artifact plug-ins on each stem, when you own them.

de-leak (bleed remover) and de-artifact (codec / generation residue remover) are paid, closed-source plug-ins
by Intrect (https://intrect.io), for macOS and Windows. Hyphenated-Audio doesn't include them: if they are
installed and licensed on this computer, it finds them where their installers put them and runs them through
Pedalboard, de-leak first and de-artifact second, the order Intrect's manuals recommend for stems that have both
problems. Pedalboard renders offline and compensates the plug-ins' reported delay (about a quarter of a second).

Plug-in settings are left at each plug-in's defaults (de-leak: Medium preset, Gate engine; de-artifact: Default
preset, Strength 60 %), except that de-artifact's "Render offline" switch is turned on, as its manual asks for
bounces. To use other settings, save them as the plug-in's default in a DAW, or add the plug-in under "Your own
VST3 / AU plugins" instead.

Without a licence the plug-ins pass audio through with short silent gaps; that output is detected and thrown away
rather than written into your stems.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

PLUGINS = ("de-leak", "de-artifact")
MANUALS = {"de-leak": "https://intrect.io/manual/de-leak-rt/", "de-artifact": "https://intrect.io/manual/de-artifact/"}

# Parameters to set when the plug-in has them, matched on their names with spaces/case ignored.
SETTINGS = {
    "de-artifact": {"offline render mode": True, "render offline": True, "low latency": False},
    "de-leak": {},
}


@dataclass
class IntrectResult:
    audio: np.ndarray
    ran: bool
    note: str


def _candidates(name: str) -> list[Path]:
    env = os.environ.get(f"STEMFORGE_{name.upper().replace('-', '_')}")   # e.g. STEMFORGE_DE_ARTIFACT
    out = [Path(env)] if env else []
    if sys.platform == "darwin":
        for root in (Path("/Library/Audio/Plug-Ins"), Path.home() / "Library/Audio/Plug-Ins"):
            out += [root / "VST3" / f"{name}.vst3", root / "Components" / f"{name}.component"]
    elif sys.platform == "win32":
        common = Path(os.environ.get("COMMONPROGRAMFILES", r"C:\Program Files\Common Files"))
        out.append(common / "VST3" / f"{name}.vst3")
    return out


def find(name: str) -> Path | None:
    """Where the plug-in is installed, or None."""
    return next((p for p in _candidates(name) if p.exists()), None)


def available() -> dict[str, Path | None]:
    return {n: find(n) for n in PLUGINS}


def status() -> str:
    found = [n for n, p in available().items() if p]
    return "Intrect plug-ins: **" + ", ".join(found) + "**" if found else ""


def _apply_settings(plugin, name: str, log) -> None:
    params = getattr(plugin, "parameters", {}) or {}
    norm = {k.replace("_", " ").lower(): k for k in params}
    for label, value in SETTINGS.get(name, {}).items():
        key = norm.get(label)
        if key is None:
            continue
        try:
            setattr(plugin, key, value)
        except Exception as e:                      # read-only or out-of-range on this build
            log(f"{name}: couldn't set {key} ({e})")


def _gapped(dry: np.ndarray, wet: np.ndarray, sr: int) -> bool:
    """True if the output has the unlicensed plug-in's tell: stretches of digital silence where the input plays."""
    win = int(0.02 * sr)
    n = min(dry.shape[-1], wet.shape[-1]) // win
    if n < 10:
        return False
    d = np.abs(dry[..., : n * win]).reshape(-1, n, win).max(axis=(0, 2))
    w = np.abs(wet[..., : n * win]).reshape(-1, n, win).max(axis=(0, 2))
    loud = d > 0.01 * (d.max() + 1e-12)
    return bool(np.any(loud & (w == 0.0)))


def run(name: str, audio: np.ndarray, sr: int, log=print, loader=None) -> IntrectResult:
    """Process float32 (channels, samples) with one Intrect plug-in. Returns the input unchanged on any problem."""
    path = find(name)
    if path is None:
        return IntrectResult(audio, False, f"{name} isn't installed")
    try:
        if loader is None:
            from pedalboard import load_plugin as loader
        plugin = loader(str(path))
    except Exception as e:
        log(f"Couldn't load {name} from {path}: {e}")
        return IntrectResult(audio, False, f"couldn't load {name}")
    _apply_settings(plugin, name, log)
    x = audio if audio.shape[0] == 2 else np.repeat(audio[:1], 2, axis=0)   # both plug-ins are stereo
    try:
        y = np.asarray(plugin(x.astype(np.float32), sr), dtype=np.float32)
    except Exception as e:
        log(f"{name} failed: {e}")
        return IntrectResult(audio, False, f"{name} failed")
    if y.shape != x.shape or not np.all(np.isfinite(y)):
        log(f"{name} returned unexpected audio; skipped.")
        return IntrectResult(audio, False, f"{name} returned unexpected audio")
    if _gapped(x, y, sr):
        log(f"{name} isn't licensed on this computer (its output has silent gaps), so it was skipped. "
            "Open it once in a DAW to start the trial or activate your licence.")
        return IntrectResult(audio, False, f"{name} not licensed")
    if np.allclose(y, x, atol=1e-6):
        log(f"{name} passed the audio through unchanged (its model may still be downloading: open it once in a DAW).")
        return IntrectResult(audio, False, f"{name} changed nothing")
    if audio.shape[0] == 1:
        y = y.mean(0, keepdims=True)
    return IntrectResult(y, True, f"{name} ran")
