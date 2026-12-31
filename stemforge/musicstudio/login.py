"""The login, for when the studio is on a domain. On your own computer there's none: only that computer can reach it.

One account with one password. The password is kept as a salted scrypt hash, and each sign-in as the hash of a random
token, so this file doesn't give anyone access."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

COOKIE = "__Host-studio"                # browsers only take this name over HTTPS, for exactly this domain
DAYS = 30
SHORTEST = 12
TRIES, WINDOW = 8, 15 * 60              # wrong passwords from one address, and for how many seconds they count
DOMAIN = re.compile(r"(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")


def _hash(password: str, salt: bytes) -> str:
    return base64.b64encode(hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=2**26)).decode()


def _token(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def clean_domain(domain: str) -> str:
    d = domain.strip().lower().rstrip(".")
    if not DOMAIN.fullmatch(d):
        raise ValueError(f"{domain!r} isn't a domain. Write it like music.example.com, without https:// or a path.")
    return d


class Login:
    def __init__(self, path: Path):
        self.path, self.lock = Path(path), threading.Lock()
        self.wrong: dict[str, list[float]] = {}
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.data = {}

    @property
    def ready(self) -> bool:
        return bool(self.data.get("hash"))

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.unlink(missing_ok=True)
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            json.dump(self.data, f)
        os.replace(tmp, self.path)

    def set_password(self, password: str) -> None:
        """Also signs out everyone."""
        if len(password) < SHORTEST:
            raise ValueError(f"Use at least {SHORTEST} characters. Four or five random words work well.")
        salt = secrets.token_bytes(16)
        with self.lock:
            self.data = dict(salt=base64.b64encode(salt).decode(), hash=_hash(password, salt), sessions={})
            self._save()

    def matches(self, password: str) -> bool:
        return self.ready and hmac.compare_digest(_hash(password, base64.b64decode(self.data["salt"])), self.data["hash"])

    def wait(self, address: str) -> int:
        """Seconds until this address may try again, or 0."""
        with self.lock:
            now = time.time()
            self.wrong = {a: t for a, v in self.wrong.items() if (t := [x for x in v if now - x < WINDOW])}
            tries = self.wrong.get(address, [])
            return int(tries[0] + WINDOW - now) + 1 if len(tries) >= TRIES else 0

    def sign_in(self, password: str, address: str) -> str | None:
        """A new token, or None if the password is wrong."""
        with self.lock:                                  # counted before checking, so tries sent all at once count too
            self.wrong.setdefault(address, []).append(time.time())
        if not self.matches(password):
            return None
        token = secrets.token_urlsafe(32)
        with self.lock:
            self.wrong.pop(address, None)
            now = time.time()
            self.data["sessions"] = {k: v for k, v in self.data["sessions"].items() if v > now} | {_token(token): now + DAYS * 86400}
            self._save()
        return token

    def signed_in(self, token: str | None) -> bool:
        return bool(token) and self.data.get("sessions", {}).get(_token(token), 0) > time.time()

    def sign_out(self, token: str | None) -> None:
        with self.lock:
            if token and self.data.get("sessions", {}).pop(_token(token), None):
                self._save()
