"""Shared types for the AI music detector: one result per engine, and the combined verdict."""

from __future__ import annotations

import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

HUMAN_BELOW = 0.35      # combined score under this: likely human
AI_ABOVE = 0.65         # over this: likely AI; in between: uncertain


@dataclass
class EngineResult:
    key: str
    name: str
    kind: str                       # "model" (trained classifier) or "evidence" (measured signs, uncalibrated)
    status: str                     # ok / unavailable / error
    p_ai: float | None = None       # 0..1, None when it didn't run
    weight: float = 1.0             # share in the combined score
    details: list[str] = field(default_factory=list)   # plain-English breakdown lines
    note: str = ""                  # why it didn't run, or a caveat
    source: str = ""                # project URL
    licence: str = ""
    seconds: float = 0.0

    @property
    def verdict(self) -> str:
        return verdict(self.p_ai) if self.p_ai is not None else "—"


@dataclass
class DetectionReport:
    file: str
    duration_s: float
    p_ai: float | None
    verdict: str
    agreement: str
    engines: list[EngineResult]

    def to_dict(self) -> dict:
        d = asdict(self)
        for e, src in zip(d["engines"], self.engines):
            e["verdict"] = src.verdict
        return d


def verdict(p: float | None) -> str:
    if p is None:
        return "No verdict"
    if p >= AI_ABOVE:
        return "Likely AI-generated"
    if p <= HUMAN_BELOW:
        return "Likely human-made"
    return "Uncertain"


def combine(results: list[EngineResult]) -> tuple[float | None, str]:
    """Weighted mean of the engines that ran, and a line on how far they agree."""
    ran = [r for r in results if r.status == "ok" and r.p_ai is not None and r.weight > 0]
    if not ran:
        return None, "No detector gave a score for this file."
    w = np.array([r.weight for r in ran])
    p = float(np.sum(w * np.array([r.p_ai for r in ran])) / np.sum(w))
    models = [r for r in ran if r.kind == "model"]
    votes = models or ran
    ai = sum(r.p_ai > 0.55 for r in votes)
    human = sum(r.p_ai < 0.45 for r in votes)
    what = "trained models" if models else "checks"
    if ai == len(votes):
        agree = f"All {len(votes)} {what} lean AI."
    elif human == len(votes):
        agree = f"All {len(votes)} {what} lean human."
    elif ai and human:
        agree = f"{ai} of {len(votes)} {what} lean AI and {human} lean human: they disagree, so trust the result less."
    else:
        agree = f"{ai} of {len(votes)} {what} lean AI; the rest are on the fence."
    return p, agree


class Timer:
    def __enter__(self):
        self.t = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.seconds = time.perf_counter() - self.t


# ---------------------------------------------------------------- model files

CACHE = Path(os.environ.get("STEMFORGE_MODEL_CACHE", Path.home() / ".cache" / "hyphenated-audio" / "models"))


class ModelUnavailable(RuntimeError):
    pass


def model_file(env_var: str, repo: str, filename: str, revision: str, allow_download: bool,
               extra: tuple[str, ...] = ()) -> Path:
    """A model file: from $env_var if set, else the local cache, else Hugging Face (pinned revision).
    Only the model is downloaded; your audio never leaves the computer."""
    override = os.environ.get(env_var)
    if override:
        p = Path(override)
        if not p.is_file():
            raise ModelUnavailable(f"{env_var} points to {p}, which doesn't exist.")
        return p
    target = CACHE / repo.replace("/", "--") / revision
    path = target / filename
    if path.is_file():
        return path
    if not allow_download:
        raise ModelUnavailable(f"Model not downloaded yet ({repo}). Allow model downloads, or set {env_var}.")
    try:
        from huggingface_hub import hf_hub_download
    except ImportError as e:
        raise ModelUnavailable("Needs the huggingface_hub package to download its model.") from e
    target.mkdir(parents=True, exist_ok=True)
    try:
        path = Path(hf_hub_download(repo_id=repo, filename=filename, revision=revision, local_dir=target))
        for name in extra:                          # e.g. ONNX external weights
            try:
                hf_hub_download(repo_id=repo, filename=name, revision=revision, local_dir=target)
            except Exception as e:
                if e.__class__.__name__ not in {"EntryNotFoundError", "RemoteEntryNotFoundError"}:
                    raise
    except ModelUnavailable:
        raise
    except Exception as e:
        raise ModelUnavailable(f"Couldn't download {repo}/{filename}: {e.__class__.__name__}. "
                               "Check the internet connection, or download it yourself and set "
                               f"{env_var}.") from e
    return path


def onnx_session(path: Path):
    try:
        import onnxruntime as ort
    except ImportError as e:
        raise ModelUnavailable("Needs onnxruntime (pip install onnxruntime).") from e
    return ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
