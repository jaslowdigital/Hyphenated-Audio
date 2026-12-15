"""Install every optional part of Hyphenated-Audio, so the whole system works:

  torch          PyTorch (CUDA build when an NVIDIA card is found), for SpecTTTra and the voice check
  spectttra      AIGM Detector (SONICS SpecTTTra) for the AI Detector
  forensics      Music Forensics for the AI Detector
  deshimmer      Deshimmer cleanup stage
  separation     stem splitting (audio-separator)
  drum2midi      full drum-kit MIDI, in its own folder and environment
  acestep        ACE-Step 1.5 for AI Studio, in its own folder and environment
  models         the AI Detector's model files (ArtifactNet, Fakeprint) and the voice-check model

Run it with Hyphenated-Audio's own Python (the setup scripts do this for you):

  .venv/bin/python scripts/install_extras.py               # everything
  .venv/bin/python scripts/install_extras.py --only deshimmer forensics
  .venv/bin/python scripts/install_extras.py --skip acestep

Each step reports OK or what went wrong; one failed step doesn't stop the others, and running it again only
redoes what's missing. Some of what this installs is licensed for non-commercial use only (the ArtifactNet and
Fakeprint models, drum2midi's models); the summary says which.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
WIN = os.name == "nt"

REPOS = {
    "spectttra": "git+https://github.com/shoegazerstella/ai-music-detector",
    "forensics": "git+https://github.com/Vegoni/music-forensics",
    "deshimmer": "git+https://github.com/TheApeMachine/deshimmer",
    "drum2midi": "https://github.com/miraer/drum2midi.git",
    "acestep": "https://github.com/ACE-Music/ACE-Step-1.5.git",
}
NON_COMMERCIAL = {
    "models": "ArtifactNet (CC BY-NC 4.0) and Fakeprint (CC BY-NC 4.0) detector models",
    "drum2midi": "drum2midi's ADTOF drum models (CC BY-NC-SA 4.0)",
}
STEPS = ["torch", "separation", "spectttra", "forensics", "deshimmer", "models", "drum2midi", "acestep"]


def say(msg: str) -> None:
    print(f"\n==> {msg}", flush=True)


def run(cmd: list[str], cwd: Path | None = None, env: dict | None = None) -> None:
    print("    $ " + " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], cwd=cwd, check=True, env={**os.environ, **(env or {})})


def pip(*args: str) -> None:
    run([PY, "-m", "pip", "install", "--disable-pip-version-check", *args])


def has(module: str) -> bool:
    return importlib.util.find_spec(module) is not None


def nvidia() -> bool:
    return shutil.which("nvidia-smi") is not None


def need_git() -> None:
    if not shutil.which("git"):
        raise RuntimeError("Git is needed: Windows `winget install Git.Git`, Mac `xcode-select --install`, "
                           "Linux `sudo apt-get install git`. Then run this again.")


# ---------------------------------------------------------------- steps

def step_torch(args) -> str:
    if has("torch") and has("torchaudio"):
        return "already installed"
    if nvidia() and platform.system() != "Darwin" and not args.cpu:
        pip("torch", "torchaudio", "--index-url", "https://download.pytorch.org/whl/cu128")
        return "CUDA build (NVIDIA card found)"
    pip("torch", "torchaudio")
    return "standard build" + (" (Apple Silicon GPU via MPS)" if platform.system() == "Darwin" else " (CPU)")


def step_separation(args) -> str:
    if has("audio_separator"):
        return "already installed"
    pip("audio-separator[gpu]" if nvidia() and not args.cpu else "audio-separator[cpu]")
    return "installed"


def step_spectttra(args) -> str:
    if has("aigm_detector"):
        return "already installed"
    # AIGM Detector pins numpy<2, which Hyphenated-Audio doesn't need: install it without its pins and add what it
    # imports by hand.
    pip("--no-deps", REPOS["spectttra"])
    pip("transformers>=4.40", "safetensors>=0.4", "huggingface-hub>=0.20", "pydub>=0.25", "yt-dlp", "rich>=13",
        "typer>=0.9", "tqdm")
    return "installed (its model downloads on first use)"


def step_forensics(args) -> str:
    if has("music_forensics"):
        return "already installed"
    pip(REPOS["forensics"])
    return "installed"


def step_deshimmer(args) -> str:
    if has("deshimmer"):
        return "already installed"
    pip(REPOS["deshimmer"])
    return "installed"


def step_models(args) -> str:
    sys.path.insert(0, str(ROOT))
    from stemforge.detect.base import model_file
    from stemforge.detect.engines import ArtifactNet, Fakeprint
    got = []
    model_file("STEMFORGE_ARTIFACTNET_ONNX", ArtifactNet.REPO, ArtifactNet.FILE, ArtifactNet.REV, True,
               extra=(ArtifactNet.FILE + ".data",))
    got.append("ArtifactNet")
    model_file("STEMFORGE_FAKEPRINT_ONNX", Fakeprint.REPO, Fakeprint.FILE, Fakeprint.REV, True)
    got.append("Fakeprint")
    from stemforge import voicecheck
    if voicecheck.weights_path() is None:
        try:
            if not has("gdown"):
                pip("gdown")
            run([PY, "-m", "stemforge.voicecheck", "--download"], cwd=ROOT)
            got.append("voice check")
        except Exception as e:
            return f"{', '.join(got)} downloaded; voice-check model failed ({e}): see README"
    else:
        got.append("voice check (already there)")
    return ", ".join(got) + " downloaded"


def step_drum2midi(args) -> str:
    need_git()
    d = ROOT / "drum2midi"
    if not (d / "drum2midi.py").is_file():
        run(["git", "clone", "--depth", "1", REPOS["drum2midi"], str(d)])
    vpy = d / ".venv" / ("Scripts/python.exe" if WIN else "bin/python")
    if not vpy.is_file():
        base = _python_for("3.12", "3.11", "3.13", "3.10")
        run([*base, "-m", "venv", str(d / ".venv")])
    if nvidia() and platform.system() != "Darwin" and not args.cpu:
        run([vpy, "-m", "pip", "install", "torch", "--index-url", "https://download.pytorch.org/whl/cu128"])
    run([vpy, "setup_env.py", "--no-render"], cwd=d)
    return "installed in ./drum2midi"


def step_acestep(args) -> str:
    need_git()
    d = ROOT / "ace-step"
    if not (d / "pyproject.toml").is_file():
        run(["git", "clone", "--depth", "1", REPOS["acestep"], str(d)])
    uv = shutil.which("uv") or _venv_tool("uv")
    if not uv:
        pip("uv")
        uv = _venv_tool("uv")
    if not uv:
        raise RuntimeError("couldn't install uv, which ACE-Step uses to set itself up")
    run([uv, "sync"], cwd=d)                       # ACE-Step's own environment in ace-step/.venv
    note = "installed in ./ace-step; its models download the first time it starts"
    if not nvidia() and platform.system() != "Darwin":
        note += " (no NVIDIA card found: it will be slow)"
    return note


def _venv_tool(name: str) -> str | None:
    p = Path(PY).parent / (name + (".exe" if WIN else ""))
    return str(p) if p.is_file() else None


def _python_for(*versions: str) -> list[str]:
    """An interpreter for a separate environment, preferring the given versions."""
    if WIN and shutil.which("py"):
        for v in versions:
            if subprocess.run(["py", f"-{v}", "-c", "pass"], capture_output=True).returncode == 0:
                return ["py", f"-{v}"]
    for v in versions:
        exe = shutil.which(f"python{v}")
        if exe:
            return [exe]
    base = getattr(sys, "_base_executable", None) or PY
    return [base]


# ---------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", choices=STEPS, help="run only these steps")
    ap.add_argument("--skip", nargs="+", choices=STEPS, default=[], help="skip these steps")
    ap.add_argument("--cpu", action="store_true", help="don't install GPU (CUDA) builds even if a card is found")
    args = ap.parse_args()
    steps = [s for s in (args.only or STEPS) if s not in args.skip]

    print("Hyphenated-Audio: installing the full system. This downloads several GB and can take 30-60 minutes;")
    print("re-running it later only fills in what's missing.")
    print(f"NVIDIA card: {'yes' if nvidia() else 'no'} · {platform.system()} {platform.machine()} · Python "
          f"{platform.python_version()}")
    results = []
    for s in steps:
        say(s)
        t = time.time()
        try:
            msg = globals()[f"step_{s}"](args)
            results.append((s, "OK", msg))
        except subprocess.CalledProcessError as e:
            results.append((s, "FAILED", f"a command failed (exit {e.returncode}); see the messages above"))
        except Exception as e:
            results.append((s, "FAILED", str(e)))
        print(f"    ({time.time() - t:.0f} s)", flush=True)

    print("\n" + "=" * 72 + "\nSummary\n" + "=" * 72)
    for s, status, msg in results:
        print(f"  {status:6s}  {s:11s} {msg}")
    nc = [NON_COMMERCIAL[s] for s, status, _ in results if status == "OK" and s in NON_COMMERCIAL]
    if nc:
        print("\nLicensed for NON-COMMERCIAL use only: " + "; ".join(nc) + ".")
    failed = [s for s, status, _ in results if status != "OK"]
    if failed:
        print(f"\nTo retry what failed:  python scripts/install_extras.py --only {' '.join(failed)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
