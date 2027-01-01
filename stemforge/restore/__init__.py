"""Optional AI restoration stages: free, open-source tools that each fix one kind of damage.

Every engine is optional. The ones with light dependencies run inside Hyphenated-Audio; the ones that pin old
library versions (AudioSR wants numpy 1.23, Resemble Enhance torch 2.1) get their own environment under
./engines/<name>/ and run as a separate process, like drum2midi, so they can't break the rest of the system.
Install them with  python scripts/install_extras.py --only restore apollo audiosr resemble voicefixer deepfilternet

Each engine returns processed audio, which is mixed with the input by `mix` (0..1). AudioSR only adds back the
high frequencies above the stem's cut-off; everything below stays the original audio. Any failure logs a line
and leaves the audio unchanged.

| key            | project (license)                                             | what it fixes                     |
|----------------|---------------------------------------------------------------|-----------------------------------|
| noisereduce    | timsainb/noisereduce (MIT)                                    | steady hiss and noise, fast       |
| uvr_denoise    | Mel-RoFormer Denoise by aufr33, via audio-separator (MIT)     | noise, AI hiss                    |
| uvr_dereverb   | Mel-RoFormer De-Reverb by anvuew, via audio-separator         | smeared, washy reverb             |
| uvr_deecho     | Mel-RoFormer De-Reverb-Echo v2 by Sucial, via audio-separator | echoes and reverb tails           |
| deepfilternet  | Rikorose/DeepFilterNet (MIT / Apache-2.0)                     | noise on vocals, very fast        |
| apollo         | JusperLee/Apollo (CC BY-SA 4.0)                               | lossy-codec damage on music       |
| voicefixer     | haoheliu/voicefixer (MIT)                                     | badly degraded vocals             |
| resemble       | resemble-ai/resemble-enhance (MIT)                            | vocal denoise + clarity           |
| audiosr        | haoheliu/versatile_audio_super_resolution (MIT)               | rebuilds cut-off high frequencies |
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RUNNERS = Path(__file__).resolve().parent / "runners"
TIMEOUT_S = 4 * 3600


@dataclass(frozen=True)
class Engine:
    key: str
    label: str
    order: int                      # chain position: noise, then reverb, then repair, then bandwidth
    stems: tuple[str, ...] | None   # stem types it's meant for; None = every type
    own_env: bool                   # runs in ./engines/<key>/.venv as a separate process
    blend: str = "mix"              # "mix": wet/dry by mix; "highs": add only the rebuilt highs
    slow: bool = False
    model: str = ""                 # audio-separator model file and the stem to keep
    keep: str = ""
    install: str = ""


VOCALS = ("vocals",)
ENGINES: dict[str, Engine] = {e.key: e for e in [
    Engine("noisereduce", "Noise reduce (fast)", 10, None, False, install="restore"),
    Engine("deepfilternet", "DeepFilterNet vocal denoise (fast)", 11, VOCALS, True, install="deepfilternet"),
    Engine("uvr_denoise", "RoFormer denoise", 12, None, False, model="denoise_mel_band_roformer_aufr33_sdr_27.9959.ckpt",
           keep="dry", install="separation"),
    Engine("uvr_dereverb", "RoFormer de-reverb", 20, None, False,
           model="dereverb_mel_band_roformer_anvuew_sdr_19.1729.ckpt", keep="noreverb", install="separation"),
    Engine("uvr_deecho", "RoFormer de-echo", 21, None, False,
           model="dereverb-echo_mel_band_roformer_sdr_13.4843_v2.ckpt", keep="dry", install="separation"),
    Engine("apollo", "Apollo codec repair (music)", 30, None, True, slow=True, install="apollo"),
    Engine("voicefixer", "VoiceFixer vocal restore", 31, VOCALS, True, install="voicefixer"),
    Engine("resemble", "Resemble Enhance vocals", 32, VOCALS, True, slow=True, install="resemble"),
    Engine("audiosr", "AudioSR rebuild highs (very slow)", 40, None, True, blend="highs", slow=True,
           install="audiosr"),
]}


# ---------------------------------------------------------------- where things are

def engines_dir() -> Path:
    return Path(os.environ.get("STEMFORGE_ENGINES", ROOT / "engines"))


def env_python(key: str) -> Path | None:
    d = engines_dir() / key / ".venv"
    for py in (d / "Scripts" / "python.exe", d / "bin" / "python"):
        if py.is_file():
            return py
    return None


def available(key: str) -> bool:
    e = ENGINES.get(key)
    if e is None:
        return False
    if e.own_env:
        return env_python(key) is not None and (key != "apollo" or (engines_dir() / "apollo" / "repo").is_dir())
    if key == "noisereduce":
        return _has("noisereduce")
    return _has("audio_separator")


def installed() -> list[str]:
    return [k for k in ENGINES if available(k)]


def status() -> str:
    got = installed()
    return f"Restoration: **{len(got)} tool{'s' if len(got) != 1 else ''}**" if got else ""


def _has(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def cuda() -> bool:
    """True when this process's PyTorch sees an NVIDIA GPU (without importing a broken torch)."""
    if sys.modules.get("torch", 0) is None or not _has("torch"):
        return False
    try:
        import torch
        return bool(torch.cuda.is_available())
    except Exception:
        return False


# ---------------------------------------------------------------- running

def run_chain(audio: np.ndarray, sr: int, keys: list[str], stem_type: str, mix: float, log=print,
              info: dict | None = None) -> np.ndarray:
    """Run the chosen engines in chain order. Engines meant for other stem types, or not installed, are skipped."""
    x = audio
    for e in sorted((ENGINES[k] for k in keys if k in ENGINES), key=lambda e: e.order):
        if e.stems and stem_type not in e.stems:
            continue
        if not available(e.key):
            log(f"{e.label}: not installed, skipped (python scripts/install_extras.py --only {e.install}).")
            continue
        t = time.time()
        y = run(e.key, x, sr, mix, log)
        if y is not x:
            x = y
            if info is not None:
                info.setdefault("restore", []).append(e.label)
            log(f"{e.label}: done in {time.time() - t:.0f} s")
    return x


def run(key: str, audio: np.ndarray, sr: int, mix: float = 1.0, log=print) -> np.ndarray:
    """One engine. audio: (channels, samples) float32. Returns the input object itself when nothing changed."""
    e = ENGINES[key]
    mix = float(np.clip(mix, 0.0, 1.0))
    if mix <= 0:
        return audio
    x = np.asarray(audio, dtype=np.float32)
    try:
        if key == "noisereduce":
            wet = _noisereduce(x, sr, log)
        elif e.model:
            wet = _uvr(e, x, sr)
        else:
            wet = _external(e, x, sr, log)
    except Exception as ex:                         # noqa: BLE001: a stage must never take the job down
        log(f"{e.label} failed, skipped: {ex}")
        return audio
    if wet is None:
        return audio
    wet = _fit(wet, x)
    if not np.all(np.isfinite(wet)):
        log(f"{e.label} returned unusable audio; skipped.")
        return audio
    if e.blend == "highs":
        return add_highs(x, wet, sr, mix)
    return ((1 - mix) * x + mix * wet).astype(np.float32)


def _fit(wet: np.ndarray, like: np.ndarray) -> np.ndarray:
    """Same channel count and length as the input."""
    wet = np.asarray(wet, dtype=np.float32)
    if wet.ndim == 1:
        wet = wet[None]
    if wet.shape[0] != like.shape[0]:
        wet = np.repeat(wet.mean(0, keepdims=True), like.shape[0], axis=0)
    n = like.shape[-1]
    if wet.shape[-1] < n:
        wet = np.pad(wet, ((0, 0), (0, n - wet.shape[-1])))
    return wet[:, :n]


def resample(x: np.ndarray, sr_from: int, sr_to: int) -> np.ndarray:
    if sr_from == sr_to:
        return x
    from scipy.signal import resample_poly
    g = np.gcd(int(sr_from), int(sr_to))
    return resample_poly(x, sr_to // g, sr_from // g, axis=-1).astype(np.float32)


def cutoff_hz(x: np.ndarray, sr: int) -> float:
    """Where the stem's spectrum falls off a cliff: AI generators and lossy codecs low-pass around 12-17 kHz."""
    from scipy.signal import welch
    f, p = welch(x.mean(0) if x.ndim == 2 else x, fs=sr, nperseg=4096)
    p = p / (p.max() + 1e-20)
    db = 10 * np.log10(p + 1e-20)
    above = np.nonzero(db > -75)[0]
    edge = f[above[-1]] if len(above) else sr / 2
    return float(np.clip(edge, 4000, sr / 2 * 0.95))


def add_highs(dry: np.ndarray, wet: np.ndarray, sr: int, mix: float) -> np.ndarray:
    """Keep the original below the cut-off; add the rebuilt band above it, level-matched just under the cut-off."""
    from scipy.signal import butter, sosfiltfilt
    fc = cutoff_hz(dry, sr)
    if fc >= sr / 2 * 0.9:
        return dry                                   # nothing missing up top
    band = butter(4, [fc * 0.6, fc * 0.95], btype="band", fs=sr, output="sos")
    ref, got = sosfiltfilt(band, dry, axis=-1), sosfiltfilt(band, wet, axis=-1)
    gain = float(np.clip(np.sqrt(np.mean(ref ** 2) / (np.mean(got ** 2) + 1e-20)), 0.05, 20))
    highs = sosfiltfilt(butter(8, fc, btype="high", fs=sr, output="sos"), wet, axis=-1) * gain
    return (dry + mix * highs).astype(np.float32)


# ---------------------------------------------------------------- engines that run in this process

def _noisereduce(x: np.ndarray, sr: int, log=print) -> np.ndarray | None:
    """Learn the noise from the stem's quiet gaps (the quietest 10% of 50 ms frames) and remove that profile.
    Without real gaps there's nothing safe to learn from (held notes would be taken for noise), so it skips."""
    import noisereduce as nr
    hop = int(0.05 * sr)
    mono = x.mean(0)
    n = len(mono) // hop
    if n < 20:
        return None
    frames = mono[:n * hop].reshape(n, hop)
    level = np.sqrt(np.mean(frames ** 2, axis=1)) + 1e-12
    quiet = np.argsort(level)[:max(10, n // 10)]
    if np.median(level[quiet]) > 0.25 * np.median(level):
        log("Noise reduce: no quiet gaps to learn the noise from in this stem; skipped.")
        return None
    noise = np.concatenate([x[:, i * hop:(i + 1) * hop] for i in sorted(quiet)], axis=1)
    return np.asarray(nr.reduce_noise(y=x, sr=sr, y_noise=noise, stationary=True, prop_decrease=0.9, n_jobs=1),
                      dtype=np.float32)


_separators: dict[str, object] = {}
_sep_out = Path(tempfile.gettempdir()) / "hyphenated_restore"


def release() -> None:
    """Gives the graphics memory of the loaded models back."""
    if _separators:
        _separators.clear()
        import gc
        gc.collect()
        try:
            import torch
            torch.cuda.empty_cache()
        except Exception:
            pass


def _uvr(e: Engine, x: np.ndarray, sr: int) -> np.ndarray | None:
    import soundfile as sf
    from audio_separator.separator import Separator

    sep = _separators.get(e.model)
    if sep is None:                                  # keep each loaded model for the next stem: much faster
        _sep_out.mkdir(parents=True, exist_ok=True)
        sep = Separator(output_dir=str(_sep_out), output_format="WAV", use_autocast=cuda())
        sep.load_model(model_filename=e.model)
        _separators[e.model] = sep
    with tempfile.TemporaryDirectory(prefix="hyph_uvr_") as tmp:
        src = Path(tmp) / "in.wav"
        sf.write(src, x.T, sr, subtype="FLOAT")
        files = [Path(f) if Path(f).is_absolute() else _sep_out / f for f in sep.separate(str(src))]
        try:
            pick = [f for f in files if f"_({e.keep})".lower() in f.name.lower()]
            if not pick:
                raise RuntimeError(f"no '{e.keep}' output among {[f.name for f in files]}")
            y, ysr = sf.read(pick[0], dtype="float32", always_2d=True)
        finally:
            for f in files:
                f.unlink(missing_ok=True)
    return resample(y.T, ysr, sr)


# ---------------------------------------------------------------- engines in their own environment

def _external(e: Engine, x: np.ndarray, sr: int, log) -> np.ndarray | None:
    import soundfile as sf
    py = env_python(e.key)
    if py is None:
        return None
    with tempfile.TemporaryDirectory(prefix=f"hyph_{e.key}_") as tmp:
        src, dst = Path(tmp) / "in.wav", Path(tmp) / "out.wav"
        sf.write(src, x.T, sr, subtype="FLOAT")
        cmd = [str(py), "-I", "-X", "utf8", str(RUNNERS / f"{e.key}.py"), str(src), str(dst),
               "--engine-dir", str(engines_dir() / e.key)]
        log(f"{e.label}: running" + (" (this one is slow, especially without a GPU)" if e.slow else ""))
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "HF_HUB_DISABLE_TELEMETRY": "1"}
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S, env=env,
                               encoding="utf-8", errors="replace")
        except (OSError, subprocess.TimeoutExpired) as ex:
            log(f"{e.label} didn't finish ({ex.__class__.__name__}); skipped.")
            return None
        if r.returncode != 0 or not dst.exists():
            tail = (r.stderr or r.stdout or "").strip().splitlines()[-3:]
            log(f"{e.label} failed, skipped: " + " / ".join(tail))
            return None
        y, ysr = sf.read(dst, dtype="float32", always_2d=True)
    return resample(y.T, ysr, sr)
