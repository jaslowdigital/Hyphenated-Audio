"""Talk to an ACE-Step 1.5 server (https://github.com/ACE-Music/ACE-Step-1.5, MIT) to fix tracks with AI.

ACE-Step is a music generation model. It needs a GPU and several GB of model files, so it runs as its own
program (its REST API server, port 8001 by default) and Hyphenated-Audio connects to it over HTTP, on this computer or
on your network. Nothing goes to the internet unless you point Hyphenated-Audio at a server there.

What Hyphenated-Audio uses it for, on one stem or song at a time:

- repaint   regenerate a section (a slurred word, a glitch, a bad bar) and keep the rest of the track
- cover     re-render the whole track through the model, keeping its melody and structure
- lego      generate a new instrument track that fits the music (for example drums for a guitar part)
- extract   pull one instrument out of a mix
- complete  generate a full accompaniment for a single track (for example a band behind a vocal)

Server API: POST /release_task (multipart, the audio goes in `src_audio`), POST /query_result, GET /v1/audio.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin

import httpx

DEFAULT_URL = "http://127.0.0.1:8001"

# What each task is called in Hyphenated-Audio, and what ACE-Step calls it.
TASKS = {
    "Fix a section": "repaint",
    "Re-render the whole track": "cover",
    "Add a new instrument": "lego",
    "Extract one instrument": "extract",
    "Add a backing band": "complete",
}
TASK_HELP = {
    "repaint": "Regenerates only the time range you pick and keeps the rest. Use it for a slurred word, a glitch "
               "or a bar that went wrong. Describe the section in the prompt, and put the corrected lyrics in "
               "the lyrics box.",
    "cover": "Runs the whole track back through ACE-Step. It keeps the melody and structure. Lower strength "
             "changes the sound more.",
    "lego": "Generates a new instrument track that fits the music, for example drums for a guitar part. It's "
            "saved as a new stem.",
    "extract": "Pulls one instrument out of a mix. Needs a base model on the ACE-Step server "
               "(acestep-v15-base or acestep-v15-xl-base).",
    "complete": "Generates a whole backing band around a single track, for example behind a vocal. Needs a base "
                "model on the server.",
}
# Tasks that give back a version of the same track (replace the stem) rather than a new one (add a stem).
REPLACES_STEM = {"repaint", "cover"}
# Instruments ACE-Step knows (acestep/constants.py TRACK_NAMES).
TRACK_NAMES = ["vocals", "backing_vocals", "drums", "percussion", "bass", "guitar", "keyboard", "synth",
               "strings", "brass", "woodwinds", "fx"]

MIN_SECONDS, MAX_SECONDS = 10.0, 600.0     # ACE-Step's supported audio length


class AceStepError(RuntimeError):
    """The server could not be reached, refused the request, or the job failed."""


@dataclass
class AceStepRequest:
    task: str                               # repaint / cover / lego / extract / complete
    prompt: str = ""                        # style description, e.g. "warm female vocal, soft pop"
    lyrics: str = ""
    start: float = 0.0                      # repaint range, seconds
    end: float | None = None                # None = to the end
    track_name: str = ""                    # lego / extract
    instruments: list[str] = field(default_factory=list)   # complete
    cover_strength: float = 0.6             # cover: 1 keeps the most of the original
    takes: int = 2                          # how many versions to generate (1-4)
    steps: int = 8                          # diffusion steps; 8 suits turbo models
    seed: int | None = None                 # None = random
    model: str = ""                         # DiT model name; "" = the server's default

    def form(self) -> dict[str, str]:
        if self.task not in TASKS.values():
            raise ValueError(f"Unknown ACE-Step task: {self.task}")
        f = {
            "task_type": self.task,
            "prompt": self.prompt.strip(),
            "lyrics": self.lyrics.strip(),
            "thinking": "false",
            "batch_size": str(max(1, min(4, int(self.takes)))),
            "inference_steps": str(max(1, min(200, int(self.steps)))),
            "audio_format": "flac",
        }
        if self.seed is not None and self.seed >= 0:
            f.update(use_random_seed="false", seed=str(int(self.seed)))
        if self.model:
            f["model"] = self.model
        if self.task == "repaint":
            f.update(repainting_start=f"{max(0.0, self.start):.3f}",
                     repainting_end="-1" if self.end is None else f"{self.end:.3f}",
                     chunk_mask_mode="explicit")
        elif self.task == "cover":
            f["audio_cover_strength"] = f"{max(0.0, min(1.0, self.cover_strength)):.2f}"
        elif self.task in ("lego", "extract"):
            if not self.track_name:
                raise ValueError("Pick which instrument to add or extract.")
            f["track_name"] = self.track_name
        elif self.task == "complete" and self.instruments:
            f["param_obj"] = json.dumps({"track_classes": list(self.instruments)})
        return f


class AceStepClient:
    def __init__(self, url: str | None = None, api_key: str | None = None, timeout: float = 30.0):
        self.url = (url or os.environ.get("STEMFORGE_ACESTEP_URL") or DEFAULT_URL).rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get("STEMFORGE_ACESTEP_KEY", "")
        self.timeout = timeout

    # ------------------------------------------------------------------ low level

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}

    def _call(self, method: str, path: str, **kw) -> dict | list:
        try:
            r = httpx.request(method, self.url + path, headers=self._headers(), timeout=self.timeout, **kw)
        except httpx.HTTPError as e:
            raise AceStepError(f"Can't reach ACE-Step at {self.url} ({e.__class__.__name__}). "
                               "Is its API server running?") from e
        if r.status_code in (401, 403):
            raise AceStepError("ACE-Step refused the request: check the API key.")
        try:
            body = r.json()
        except ValueError:
            raise AceStepError(f"ACE-Step answered with HTTP {r.status_code} and no JSON.") from None
        if r.status_code >= 400 or (isinstance(body, dict) and body.get("error")):
            msg = body.get("error") or body.get("detail") if isinstance(body, dict) else body
            raise AceStepError(f"ACE-Step error: {msg or f'HTTP {r.status_code}'}")
        return body.get("data", body) if isinstance(body, dict) else body

    # ------------------------------------------------------------------ API

    def health(self) -> dict:
        """Server status: {'status': 'ok', 'models_initialized': bool, 'loaded_model': ...}."""
        return self._call("GET", "/health")

    def models(self) -> list[str]:
        try:
            data = self._call("GET", "/v1/models")
        except AceStepError:
            return []
        return [m.get("name", "") for m in data.get("models", []) if m.get("name")]

    def submit(self, src: str | Path, req: AceStepRequest) -> str:
        src = Path(src)
        with src.open("rb") as fh:
            data = self._call("POST", "/release_task", data=req.form(),
                              files={"src_audio": (src.name, fh, "application/octet-stream")})
        task_id = data.get("task_id") if isinstance(data, dict) else None
        if not task_id:
            raise AceStepError(f"ACE-Step didn't return a task id: {data}")
        return task_id

    def wait(self, task_id: str, progress=lambda msg: None, poll: float = 2.0,
             timeout: float = 3600.0) -> list[dict]:
        """Poll until the task finishes. Returns one dict per generated take (each has a 'file' URL)."""
        start = time.monotonic()
        while True:
            items = self._call("POST", "/query_result", json={"task_id_list": [task_id]})
            item = next((i for i in items if i.get("task_id") == task_id), items[0] if items else {})
            status = int(item.get("status", 0) or 0)
            if status == 1:
                results = item.get("result") or []
                if isinstance(results, str):
                    results = json.loads(results or "[]")
                results = [r for r in results if r.get("file")]
                if not results:
                    raise AceStepError("ACE-Step finished but returned no audio.")
                return results
            if status == 2:
                raise AceStepError(f"ACE-Step job failed: {item.get('error') or item.get('progress_text') or 'no reason given'}")
            if time.monotonic() - start > timeout:
                raise AceStepError("ACE-Step took too long; the job may still finish on the server.")
            progress(item.get("progress_text") or "Waiting for ACE-Step…")
            time.sleep(poll)

    def download(self, file_url: str, dest: str | Path) -> Path:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            with httpx.stream("GET", urljoin(self.url + "/", file_url), headers=self._headers(),
                              timeout=self.timeout) as r:
                if r.status_code != 200:
                    raise AceStepError(f"Couldn't download the result (HTTP {r.status_code}).")
                with dest.open("wb") as fh:
                    for chunk in r.iter_bytes():
                        fh.write(chunk)
        except httpx.HTTPError as e:
            raise AceStepError(f"Download from ACE-Step failed: {e}") from e
        return dest

    def run(self, src: str | Path, req: AceStepRequest, out_dir: str | Path, stem: str = "take",
            progress=lambda msg: None) -> list[Path]:
        """Submit, wait and download every take. Returns the downloaded files."""
        progress("Sending the track to ACE-Step")
        task_id = self.submit(src, req)
        results = self.wait(task_id, progress)
        paths = []
        for i, r in enumerate(results, 1):
            ext = Path(r["file"].split("?")[0]).suffix or ".flac"
            if "path=" in r["file"]:
                ext = Path(r["file"].split("path=", 1)[1]).suffix or ext
            paths.append(self.download(r["file"], Path(out_dir) / f"{stem}_take{i}{ext}"))
        return paths


def status_text(client: AceStepClient | None = None) -> str:
    """One line for the UI."""
    c = client or AceStepClient()
    try:
        h = c.health()
    except AceStepError:
        return f"ACE-Step: **not connected** ({c.url}). Start its API server to use AI Studio."
    model = h.get("loaded_model") or "no model loaded yet"
    ready = "ready" if h.get("models_initialized") else "starting up (models load on first use)"
    return f"ACE-Step: **{ready}** · {model} · {c.url}"
