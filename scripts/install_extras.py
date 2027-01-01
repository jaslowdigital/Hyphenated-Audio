"""Install every optional part of Hyphenated-Audio, so the whole system works:

  torch          PyTorch (CUDA build when an NVIDIA card is found), for SpecTTTra and the voice check
  spectttra      AIGM Detector (SONICS SpecTTTra) for the AI Detector
  forensics      Music Forensics for the AI Detector
  deshimmer      Deshimmer cleanup stage
  separation     stem splitting (audio-separator)
  drum2midi      full drum-kit MIDI, in its own folder and environment
  acestep        ACE-Step 1.5 for AI Studio, in its own folder and environment
  models         the AI Detector's model files (ArtifactNet, Fakeprint) and the voice-check model
  restore        noisereduce (fast noise removal) in Hyphenated-Audio's own environment
  deepfilternet  DeepFilterNet vocal denoise, in ./engines/deepfilternet
  apollo         Apollo codec-damage repair for music, in ./engines/apollo
  voicefixer     VoiceFixer vocal restoration, in ./engines/voicefixer
  resemble       Resemble Enhance vocal enhancement, in ./engines/resemble
  audiosr        AudioSR high-frequency rebuild (large, slow), in ./engines/audiosr
  (The RoFormer denoise / de-reverb / de-echo tools come with the separation step.)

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
import json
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
    "apollo": "https://github.com/JusperLee/Apollo.git",
}
NON_COMMERCIAL = {
    "models": "ArtifactNet (CC BY-NC 4.0) and Fakeprint (CC BY-NC 4.0) detector models",
    "drum2midi": "drum2midi's ADTOF drum models (CC BY-NC-SA 4.0)",
}
RESTORE_STEPS = ["restore", "deepfilternet", "apollo", "voicefixer", "resemble", "audiosr"]
STEPS = ["torch", "separation", "spectttra", "forensics", "deshimmer", "models", "drum2midi", "acestep",
         *RESTORE_STEPS]
sys.path.insert(0, str(ROOT))
from stemforge.musicstudio.engine import ENGINES as STUDIO  # noqa: E402
from stemforge.musicstudio.get_model import get_model  # noqa: E402
from stemforge.musicstudio.tied import tie  # noqa: E402

# Hyphenated Music Studio installs these from its own window
ON_REQUEST = ["splitmodel", *(f"studio-{k}" for k in STUDIO), *(f"studio-{k}-core" for k in STUDIO)]


def say(msg: str) -> None:
    print(f"\n==> {msg}", flush=True)


def run(cmd: list[str], cwd: Path | None = None, env: dict | None = None) -> None:
    print("    $ " + " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], cwd=cwd, check=True, stdin=subprocess.DEVNULL, env={**os.environ, **(env or {})})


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


def studio_engine(key: str, args, core: bool = False) -> str:
    """One engine for Hyphenated Music Studio, with its models, so it never needs the internet again. For an engine that's
    there already, only what this version of the program changed: its packages, a model, or nothing.
    core: only what it can't work without; the rest is fetched by running this again."""
    e = STUDIO[key]
    if e.terms and not args.accept_terms:
        raise RuntimeError(f"{e.terms} If you accept that, run this again with --accept-terms.")
    e.dir.mkdir(parents=True, exist_ok=True)
    from stemforge.musicstudio.engine import READY
    ready, before = e.dir / READY, e.dir / "before.json"
    vpy = e.dir / ".venv" / ("Scripts/python.exe" if WIN else "bin/python")
    if not vpy.is_file():                # its programs are gone; the models are checked, not downloaded again
        ready.unlink(missing_ok=True)
        before.unlink(missing_ok=True)
    had, wants = e.has(), e.wants()
    if had == wants:
        return "already up to date"
    if e.only_extras():                  # it stays usable meanwhile
        if core:
            return "already there"
    else:
        ready.unlink(missing_ok=True)
        if had:                          # so that an update that's cut off continues with only this
            before.write_text(json.dumps(had), encoding="utf-8")
        elif before.is_file():
            had = json.loads(before.read_text(encoding="utf-8"))
    there = {k: v for k, v in wants["models"].items() if had.get("models", {}).get(k) == v}
    have = sum(p.stat().st_size for p in e.dir.rglob("*") if p.is_file())
    need, free = max(3e9, (e.gb + 3) * 1e9 - have), shutil.disk_usage(e.dir).free
    if free < need:
        raise RuntimeError(f"not enough disk space: about {need / 1e9:.0f} GB is needed, {free / 1e9:.0f} GB is free")
    if had.get("packages") != wants["packages"]:
        vpy = _engine_env(e.dir, e.python, e.packages, args, e.torch, "cu128", no_deps=e.no_deps)
    if not e.only_extras():
        _check(vpy, e.check)

    def usable() -> None:
        if all(k in there for k in e.models if k not in e.extras):
            ready.write_text(json.dumps(dict(packages=wants["packages"], models=there)), encoding="utf-8")
            before.unlink(missing_ok=True)
    usable()
    for folder in sorted(e.models, key=lambda k: k in e.extras):
        if folder not in there and not (core and folder in e.extras):
            repo, revision, files = e.models[folder]
            say(f"downloading {repo}")
            get_model(repo, revision, e.model_dir / folder, files)
            there[folder] = wants["models"][folder]
            usable()
    return f"installed in {e.dir}"


def step_splitmodel(args) -> str:
    """Fetch the stem-splitting model now instead of on first use."""
    if not has("audio_separator"):
        raise RuntimeError("stem splitting isn't installed")
    d = Path(os.environ.get("HYPHENATED_SEPARATION", ROOT / "models" / "separation"))
    d.mkdir(parents=True, exist_ok=True)
    from stemforge.musicstudio.stems import KARAOKE
    from stemforge.separate import SPLIT_MODELS
    failed = []
    for model in [SPLIT_MODELS["standard"], SPLIT_MODELS["best"], KARAOKE]:            # the ones that are there are kept
        try:
            run([PY, "-c", "import sys; from audio_separator.separator import Separator as S; "
                 "S(model_file_dir=sys.argv[1]).load_model(model_filename=sys.argv[2])", d, model])
        except Exception as e:
            if model == SPLIT_MODELS["standard"]:
                raise
            failed.append(f"{model} ({e})")
    return "stem-splitting models downloaded" + (f", except {', '.join(failed)}: fetched when first used" if failed else "")


# ---------------------------------------------------------------- AI restoration tools

ENGINES = Path(os.environ.get("HYPHENATED_ENGINES", ROOT / "engines"))
RUNNER_BASICS = ["numpy", "scipy", "soundfile"]


def _uv() -> str:
    uv = shutil.which("uv") or _venv_tool("uv")
    if not uv:
        pip("uv")
        uv = _venv_tool("uv")
    if not uv:
        raise RuntimeError("couldn't install uv, which sets up the restoration tools' environments")
    return uv


def _engine_env(key: str | Path, python: str, packages: list[str], args, torch_pkgs: list[str] | None = None,
                cuda_index: str = "", no_deps: list[str] | None = None) -> Path:
    """./engines/<key>/.venv with its own Python (uv downloads it if needed), torch first (CUDA build when an NVIDIA
    card is found), then the tool. Re-running reuses what's there."""
    uv = _uv()
    d = ENGINES / key                  # a full path is used as it is
    d.mkdir(parents=True, exist_ok=True)
    venv = d / ".venv"
    vpy = venv / ("Scripts/python.exe" if WIN else "bin/python")
    if not vpy.is_file():
        run([uv, "venv", "--python", python, str(venv)])
    inst = [uv, "pip", "install", "--python", str(vpy)]
    if torch_pkgs:
        gpu = cuda_index and nvidia() and platform.system() != "Darwin" and not args.cpu
        run([*inst, *torch_pkgs, *(["--index-url", f"https://download.pytorch.org/whl/{cuda_index}"] if gpu else [])])
    if no_deps:
        run([*inst, "--no-deps", *no_deps])
    run([*inst, *RUNNER_BASICS, *packages])
    return vpy


def _check(vpy: Path, module: str) -> None:
    run([vpy, "-c", f"import {module}"])


def step_restore(args) -> str:
    if has("noisereduce"):
        return "already installed"
    pip("noisereduce")
    return "noisereduce installed (RoFormer denoise / de-reverb / de-echo come with 'separation')"


def step_deepfilternet(args) -> str:
    # DeepFilterNet 0.5.6 reads torchaudio.backend, which went away in torchaudio 2.1
    vpy = _engine_env("deepfilternet", "3.10", ["deepfilternet==0.5.6", "numpy<2"], args,
                      ["torch==2.0.1", "torchaudio==2.0.2"], "cu118")
    _check(vpy, "df.enhance")
    return "installed in ./engines/deepfilternet (its model downloads from GitHub on first use)"


def step_apollo(args) -> str:
    need_git()
    repo = ENGINES / "apollo" / "repo"
    if not (repo / "inference.py").is_file():
        repo.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "--depth", "1", REPOS["apollo"], str(repo)])
    vpy = _engine_env("apollo", "3.11", ["numpy<2", "huggingface-hub", "omegaconf"], args,
                      ["torch", "torchaudio"], "cu128")
    _check(vpy, "huggingface_hub, torch")
    return "installed in ./engines/apollo (CC BY-SA 4.0; its model downloads from Hugging Face on first use)"


def step_voicefixer(args) -> str:
    # voicefixer pulls in Streamlit for its demo page; skip it and add what it imports, with librosa 0.9 / numpy
    # 1.23, which its code was written for
    vpy = _engine_env("voicefixer", "3.10",
                      ["librosa==0.9.2", "numpy==1.23.5", "torchlibrosa", "matplotlib", "progressbar", "pyyaml"],
                      args, ["torch==2.0.1", "torchaudio==2.0.2"], "cu118", no_deps=["voicefixer==0.1.3"])
    _check(vpy, "voicefixer")
    return "installed in ./engines/voicefixer (its models download from Zenodo on first use)"


def step_resemble(args) -> str:
    # Resemble Enhance pins DeepSpeed (training only, won't build on Windows) and Gradio (demo): skip both;
    # the runner supplies a DeepSpeed stand-in that inference never calls
    need_git()
    vpy = _engine_env("resemble", "3.10",
                      ["librosa==0.10.1", "numpy==1.26.2", "scipy==1.11.4", "omegaconf==2.3.0", "resampy==0.4.2",
                       "rich", "tqdm", "tabulate", "pandas", "matplotlib", "celluloid==0.2.0", "ptflops"],
                      args, ["torch==2.1.1", "torchaudio==2.1.1"], "cu121", no_deps=["resemble-enhance==0.0.1"])
    try:
        run(["git", "lfs", "install"])
    except Exception:
        return ("installed in ./engines/resemble, but Git LFS is missing: its model can't download until it's "
                "installed (Git for Windows includes it; Mac: brew install git-lfs)")
    return "installed in ./engines/resemble (its model downloads from Hugging Face on first use, via Git LFS)"


def step_audiosr(args) -> str:
    # AudioSR pins numpy<=1.23.5, librosa 0.9.2 and transformers 4.30.2, and lists Gradio for its demo
    vpy = _engine_env("audiosr", "3.10",
                      ["numpy==1.23.5", "librosa==0.9.2", "transformers==4.30.2", "huggingface-hub<0.26",
                       "einops", "chardet", "pandas", "unidecode", "phonemizer", "torchlibrosa>=0.0.9",
                       "progressbar", "ftfy", "timm", "pyyaml", "tqdm", "matplotlib"],
                      args, ["torch==2.0.1", "torchaudio==2.0.2", "torchvision==0.15.2"], "cu118",
                      no_deps=["audiosr==0.0.7"])
    _check(vpy, "audiosr")
    return "installed in ./engines/audiosr (about 6 GB of models download on first use; a GPU is strongly advised)"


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
    ap.add_argument("--only", nargs="+", choices=STEPS + ON_REQUEST, help="run only these steps")
    ap.add_argument("--skip", nargs="+", choices=STEPS, default=[], help="skip these steps")
    ap.add_argument("--cpu", action="store_true", help="don't install GPU (CUDA) builds even if a card is found")
    ap.add_argument("--accept-terms", action="store_true", help="accept the terms of a model that has its own")
    args = ap.parse_args()
    tie()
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
            msg = studio_engine(s[7:].removesuffix("-core"), args, s.endswith("-core")) if s.startswith("studio-") else globals()[f"step_{s}"](args)
            results.append((s, "OK", msg))
        except subprocess.CalledProcessError as e:
            results.append((s, "FAILED", f"a command failed (exit {e.returncode}); see the messages above"))
        except Exception as e:
            results.append((s, "FAILED", str(e)))
        print(f"    ({time.time() - t:.0f} s)", flush=True)

    print("\n" + "=" * 72 + "\nSummary\n" + "=" * 72)
    for s, status, msg in results:
        print(f"  {status:6s}  {s:13s} {msg}")
    nc = [NON_COMMERCIAL[s] for s, status, _ in results if status == "OK" and s in NON_COMMERCIAL]
    if nc:
        print("\nLicensed for NON-COMMERCIAL use only: " + "; ".join(nc) + ".")
    failed = [s for s, status, _ in results if status != "OK"]
    if failed:
        print(f"\nTo retry what failed:  python scripts/install_extras.py --only {' '.join(failed)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
