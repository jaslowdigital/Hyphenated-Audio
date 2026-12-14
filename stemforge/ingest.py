"""Turn whatever the user dropped in (single files, many stems, ZIP folders) into a flat list of audio files."""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .audio_io import AUDIO_EXTS

MAX_ZIP_BYTES = 8 * 1024**3  # refuse zip bombs larger than 8 GB unpacked

STEM_KEYWORDS = {
    "vocals": ["vocal", "vox", "voice", "lead", "backing", "bgv", "choir", "acapella", "acappella", "sing"],
    "drums": ["drum", "kick", "snare", "hat", "perc", "cymbal", "tom", "beat", "clap", "808"],
    "bass": ["bass", "sub", "upright", "contrabass", "doublebass", "standup"],
    "piano": ["piano", "keys", "rhodes", "organ", "epiano"],
    "guitar": ["guitar", "gtr", "acoustic"],
    "synth": ["synth", "pad", "lead_synth", "arp", "pluck", "strings", "string", "brass", "horn"],
}

STEM_TYPES = ["auto", "vocals", "drums", "bass", "piano", "guitar", "synth", "other", "full mix"]


@dataclass
class InputFile:
    path: Path
    name: str          # display name without extension
    stem_type: str     # one of STEM_TYPES (never "auto")


def guess_stem_type(name: str) -> str:
    tokens = [t for t in re.split(r"[^a-z0-9]+", name.lower()) if t]

    def hit(words: list[str]) -> bool:
        return any(t.startswith(w) for t in tokens for w in words)

    # drums first so "bass drum" / "kick sub" stay drums
    if hit(STEM_KEYWORDS["drums"]):
        return "drums"
    for stem, words in STEM_KEYWORDS.items():
        if stem != "drums" and hit(words):
            return stem
    if hit(["mix", "master", "full", "song", "track", "suno", "udio"]):
        return "full mix"
    return "other"


def safe_name(name: str) -> str:
    name = re.sub(r"[^\w\- .]", "_", name).strip(" .")
    return name or "track"


def collect_inputs(uploaded: list[str | Path], work_dir: Path) -> list[InputFile]:
    """Expand ZIPs, keep audio files, return them with a guessed stem type."""
    work_dir.mkdir(parents=True, exist_ok=True)
    found: list[Path] = []
    for p in map(Path, uploaded):
        if p.suffix.lower() == ".zip":
            found.extend(_extract_zip(p, work_dir / "unzipped" / safe_name(p.stem)))
        elif p.suffix.lower() in AUDIO_EXTS:
            found.append(p)
    files, seen = [], set()
    for p in sorted(found, key=lambda x: x.name.lower()):
        base = safe_name(p.stem)
        name, i = base, 2
        while name.lower() in seen:
            name, i = f"{base}_{i}", i + 1
        seen.add(name.lower())
        files.append(InputFile(path=p, name=name, stem_type=guess_stem_type(p.stem)))
    return files


def _extract_zip(zip_path: Path, dest: Path) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    with zipfile.ZipFile(zip_path) as zf:
        if sum(i.file_size for i in zf.infolist()) > MAX_ZIP_BYTES:
            raise ValueError(f"{zip_path.name} is too large to unpack")
        for info in zf.infolist():
            rel = Path(info.filename)
            if info.is_dir() or rel.suffix.lower() not in AUDIO_EXTS:
                continue
            if any(part.startswith("__MACOSX") or part.startswith("._") for part in rel.parts):
                continue
            target = (dest / rel).resolve()
            if not str(target).startswith(str(dest.resolve())):  # zip-slip guard
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as dst:
                dst.write(src.read())
            out.append(target)
    return out
