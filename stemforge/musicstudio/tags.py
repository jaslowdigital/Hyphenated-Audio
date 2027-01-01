"""The information inside a song file: artist, album and so on. Nothing is written that isn't in the song's own list,
not even a title or the name of the program. MP3 files get ID3v2.3 (what Windows, phones and Audacity read), WAV files
the same plus the older INFO list."""

from __future__ import annotations

import re
import shutil
import struct
import subprocess
from pathlib import Path

# what it's called on the page: ID3 frame, WAV INFO name, FFmpeg's name
FIELDS = {
    "Track Title": ("TIT2", b"INAM", "title"), "Artist Name": ("TPE1", b"IART", "artist"), "Album Title": ("TALB", b"IPRD", "album"),
    "Track Number": ("TRCK", b"ITRK", "track"), "Year": ("TYER", b"ICRD", "date"), "Genre": ("TCON", b"IGNR", "genre"),
    "Production Studio": ("TPUB", None, "publisher"), "Made With": ("TSSE", b"ISFT", "encoder"),
    "Comments": ("COMM", b"ICMT", "comment"), "Album Artist": ("TPE2", None, "album_artist"),
    "Songwriter": ("TCOM", b"IMUS", "composer"), "Copyright": ("TCOP", b"ICOP", "copyright"), "ISRC": ("TSRC", None, "tsrc"),
}
OWN = ("Track Title", "Track Number")            # each song has its own, so templates don't hold them


def clean(tags: dict) -> dict:
    """Checked, in order, without the empty ones. ValueError: what's wrong."""
    out = {}
    for name, value in tags.items():
        name, value = " ".join(str(name).replace("\0", "").split()), str(value).replace("\0", "").strip()
        name = next((f for f in FIELDS if f.lower() == name.lower()), name)
        if not name or not value:
            continue
        if len(name) > 60 or len(value) > 5000:
            raise ValueError(f"{name[:60]} is too long.")
        if any(n.lower() == name.lower() for n in out):
            raise ValueError(f"{name} is in the list twice.")
        out[name] = value
    if len(out) > 60:
        raise ValueError("That's too many tags. 60 is the most.")
    return out


def _text(*parts: str) -> bytes:
    """ID3 text: plain when it can be, otherwise UTF-16."""
    try:
        return b"\0" + b"\0".join(p.encode("latin-1") for p in parts)
    except UnicodeEncodeError:
        return b"\1" + b"\0\0".join(p.encode("utf-16") for p in parts)


def id3(tags: dict) -> bytes:
    frames = b""
    for name, value in tags.items():
        frame = FIELDS[name][0] if name in FIELDS else "TXXX"
        body = _text(value) if frame not in ("COMM", "TXXX") else _text("" if frame == "COMM" else name, value)
        if frame == "COMM":
            body = body[:1] + b"eng" + body[1:]
        frames += frame.encode() + struct.pack(">IH", len(body), 0) + body
    if not frames:
        return b""
    n = len(frames)
    return b"ID3\3\0\0" + bytes((n >> s) & 127 for s in (21, 14, 7, 0)) + frames


def _chunk(name: bytes, body: bytes) -> bytes:
    return name + struct.pack("<I", len(body)) + body + b"\0" * (len(body) % 2)


def wav(src: Path, out: Path, tags: dict) -> bool:
    """The same sound with only these tags. False, and nothing written, when src already is exactly that."""
    with open(src, "rb") as f:
        head = f.read(12)
        if head[:4] != b"RIFF" or head[8:] != b"WAVE":
            return False
        keep, extra, end = [], False, src.stat().st_size
        while len(h := f.read(8)) == 8:
            size, at = struct.unpack("<I", h[4:])[0], f.tell()
            size = min(size, end - at)
            if h[:4] in (b"fmt ", b"fact", b"data"):
                keep.append((h[:4], at, size))
            else:
                extra = True
            f.seek(at + size + size % 2)
        if not tags and not extra:
            return False
        info = b"".join(_chunk(FIELDS[k][1], v.encode() + b"\0") for k, v in tags.items() if k in FIELDS and FIELDS[k][1])
        more = (_chunk(b"LIST", b"INFO" + info) if info else b"") + (_chunk(b"id3 ", id3(tags)) if tags else b"")
        total = 4 + sum(8 + n + n % 2 for _, _, n in keep) + len(more)
        if total > 0xFFFFFFFF:
            return False
        with open(out, "wb") as o:
            o.write(b"RIFF" + struct.pack("<I", total) + b"WAVE")
            for name, at, size in keep:
                o.write(name + struct.pack("<I", size))
                f.seek(at)
                left = size
                while left and (block := f.read(min(left, 1 << 20))):
                    o.write(block)
                    left -= len(block)
                o.write(b"\0" * (size % 2))
            o.write(more)
    return True


def unsigned(data: bytes) -> bytes:
    """MP3 without the encoder's name, which LAME writes in the unused bits between the sound, at any bit position."""
    data = bytearray(data)
    for name in (b"LAME3.", b"LAME4."):
        whole, bits = int.from_bytes(name, "big"), 8 * len(name)
        for shift in range(8):
            n = len(name) + (shift > 0)
            room = 8 * n - bits - shift
            want, mask = whole << room, ((1 << bits) - 1) << room
            inner = want.to_bytes(n, "big")[1:-1] if shift else name
            at = data.find(inner)
            while at >= 0:
                a = at - (shift > 0)
                if a >= 0 and int.from_bytes(data[a:a + n], "big") & mask == want:
                    data[a:a + n] = (int.from_bytes(data[a:a + n], "big") & ~mask).to_bytes(n, "big")
                at = data.find(inner, at + 1)
    return bytes(data)


def mp3(src: Path, out: Path, tags: dict, ffmpeg) -> None:
    tmp = Path(str(out) + ".sound")
    try:
        ffmpeg("-i", str(src), "-c:a", "libmp3lame", "-b:a", "320k", "-id3v2_version", "0", "-write_xing", "0", "-f", "mp3", str(tmp))
        out.write_bytes(id3(tags) + unsigned(tmp.read_bytes()))
    finally:
        tmp.unlink(missing_ok=True)


def read(src: Path) -> dict:
    """What a recording you add already says about itself."""
    ff = shutil.which("ffmpeg")
    if not ff:
        return {}
    r = subprocess.run([ff, "-v", "error", "-i", str(src), "-bitexact", "-f", "ffmetadata", "-"], capture_output=True)
    known, out, text = {f[2]: k for k, f in FIELDS.items()}, {}, r.stdout.decode("utf-8", "replace").replace("\\\n", "\x01")
    for line in text.splitlines()[1:]:
        if line.startswith("["):                                     # chapters and streams
            break
        cut = next((i for i, c in enumerate(line) if c == "=" and line[i - 1:i] != "\\"), 0)
        if cut:
            plain = [_plain(x).replace("\x01", "\n") for x in (line[:cut], line[cut + 1:])]
            if re.fullmatch(r"(?i)comment-[a-z]{3}", plain[0]):      # newer FFmpeg adds the language
                plain[0] = "comment"
            out.setdefault(known.get(plain[0].lower(), plain[0][:60]), plain[1][:5000])
    try:
        return clean(out)
    except ValueError:
        return {}


def _plain(x: str) -> str:
    out, i = "", 0
    while i < len(x):
        i += x[i] == "\\" and i + 1 < len(x)
        out += x[i]
        i += 1
    return out
