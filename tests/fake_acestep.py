"""A tiny stand-in for the ACE-Step 1.5 REST API, so the AI Studio can be tested without a GPU.

It speaks the same protocol (POST /release_task multipart, POST /query_result, GET /v1/audio, GET /health) and
"generates" predictable audio: repaint/cover return the source with a 1 kHz tone mixed in, every other task
returns a 1 kHz tone. Output is 48 kHz FLAC, like the real server's flac setting.
"""

from __future__ import annotations

import io
import json
import tempfile
import threading
import uuid
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

import numpy as np
import soundfile as sf

OUT_SR = 48000
TONE_HZ = 1000.0


class FakeAceStep:
    def __init__(self, api_key: str = "", fail: bool = False):
        self.api_key = api_key
        self.fail = fail
        self.dir = Path(tempfile.mkdtemp(prefix="fake_acestep_"))
        self.tasks: dict[str, dict] = {}
        self.requests: list[dict] = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()

    # ------------------------------------------------------------------ "generation"

    def _generate(self, form: dict, audio_bytes: bytes | None) -> list[str]:
        if audio_bytes:
            src, sr = sf.read(io.BytesIO(audio_bytes), dtype="float32", always_2d=True)
        else:
            sr, src = OUT_SR, np.zeros((OUT_SR * 10, 2), np.float32)
        n = int(len(src) * OUT_SR / sr)
        t = np.arange(n) / OUT_SR
        tone = (0.2 * np.sin(2 * np.pi * TONE_HZ * t)).astype(np.float32)[:, None]
        if form.get("task_type") in ("repaint", "cover"):
            base = np.stack([np.interp(t, np.arange(len(src)) / sr, src[:, c]) for c in range(src.shape[1])], 1)
            out = 0.5 * base + tone
        else:
            out = np.repeat(tone, 2, axis=1)
        files = []
        for i in range(int(form.get("batch_size", "2"))):
            p = self.dir / f"{uuid.uuid4().hex}_{i}.flac"
            sf.write(p, out.astype(np.float32), OUT_SR, subtype="PCM_24")
            files.append(f"/v1/audio?path={quote(str(p))}")
        return files

    # ------------------------------------------------------------------ HTTP

    def _handler(self):
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, data, code=200, error=None):
                body = json.dumps({"data": data, "code": code, "error": error, "timestamp": 0, "extra": None})
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body.encode())

            def _authed(self):
                if fake.api_key and self.headers.get("Authorization") != f"Bearer {fake.api_key}":
                    self.send_response(401)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(b'{"detail": "Invalid API key"}')
                    return False
                return True

            def do_GET(self):
                u = urlparse(self.path)
                if u.path == "/health":
                    return self._json({"status": "ok", "models_initialized": True,
                                       "loaded_model": "acestep-v15-turbo"})
                if not self._authed():
                    return
                if u.path == "/v1/models":
                    return self._json({"models": [{"name": "acestep-v15-turbo", "is_default": True}]})
                if u.path == "/v1/audio":
                    p = Path(parse_qs(u.query)["path"][0])
                    if fake.dir not in p.parents or not p.is_file():
                        self.send_response(403)
                        self.end_headers()
                        return
                    data = p.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "audio/flac")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                self.send_response(404)
                self.end_headers()

            def do_POST(self):
                if not self._authed():
                    return
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                path = urlparse(self.path).path
                if path == "/release_task":
                    form, audio = {}, None
                    msg = BytesParser(policy=HTTP).parsebytes(
                        f"Content-Type: {self.headers['Content-Type']}\r\n\r\n".encode() + body)
                    for part in msg.iter_parts():
                        name = part.get_param("name", header="content-disposition")
                        payload = part.get_payload(decode=True) or b""
                        if name == "src_audio":
                            audio = payload
                        else:
                            form[name] = payload.decode()
                    fake.requests.append(form)
                    tid = uuid.uuid4().hex
                    fake.tasks[tid] = {"polls": 0, "form": form, "audio": audio}
                    return self._json({"task_id": tid, "status": "queued", "queue_position": 1})
                if path == "/query_result":
                    ids = json.loads(body or b"{}").get("task_id_list", [])
                    out = []
                    for tid in ids:
                        t = fake.tasks.get(tid)
                        if t is None:
                            continue
                        t["polls"] += 1
                        if t["polls"] < 2:
                            out.append({"task_id": tid, "status": 0, "progress_text": "Generating…"})
                        elif fake.fail:
                            out.append({"task_id": tid, "status": 2, "error": "model not loaded"})
                        else:
                            files = t.get("files") or fake._generate(t["form"], t["audio"])
                            t["files"] = files
                            out.append({"task_id": tid, "status": 1,
                                        "result": json.dumps([{"file": f, "status": 1} for f in files])})
                    return self._json(out)
                self.send_response(404)
                self.end_headers()

        return H
