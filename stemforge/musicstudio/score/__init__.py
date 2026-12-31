"""Scores in the two-voice ABC notation the Composer reads and writes: check, show, edit, and turn into MIDI.
No other library is needed for anything but to_midi, so the engine scripts can use this too."""

from __future__ import annotations

import re

from .abc_tools import CHORD, AbcError, compare, parse_abc, strip_chords
from .instrumentalize import convert_score

__all__ = ["AbcError", "check", "describe", "melody_only", "instrumental", "set_tempo", "swap_chord", "same_melody", "to_midi"]
CHORD_NOTES = {"": (0, 4, 7), "m": (0, 3, 7), "dim": (0, 3, 6), "aug": (0, 4, 8), "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11),
               "m7": (0, 3, 7, 10), "dim7": (0, 3, 6, 9), "m7b5": (0, 3, 6, 10), "sus4": (0, 5, 7), "sus2": (0, 2, 7),
               "6": (0, 4, 7, 9), "m6": (0, 3, 7, 9), "7sus4": (0, 5, 7, 10), "m(maj7)": (0, 3, 7, 11)}


def tidy(text: str) -> str:
    return text.replace("\r\n", "\n").strip() + "\n"


def check(text: str) -> str:
    """The score, ready to use. Raises AbcError (a ValueError) that says what's wrong and where."""
    text = tidy(text)
    parse_abc(text)
    return text


def melody_only(text: str) -> str:
    """Without chord names, so the backing is free to change."""
    return strip_chords(check(text))


def instrumental(text: str) -> str:
    """The sung melody moved to an instrument."""
    text = check(text)
    return text if not parse_abc(text).voices["Vocal"].notes else convert_score(text)[0]


def set_tempo(text: str, bpm: int) -> str:
    return re.sub(r"^Q:1/4=\d+$", f"Q:1/4={int(bpm)}", check(text), count=1, flags=re.M)


def swap_chord(text: str, old: str, new: str) -> str:
    """Play another chord wherever `old` is. The melody isn't touched."""
    if not CHORD.fullmatch(new):
        raise AbcError(f"{new or 'That'} isn't a chord this engine knows. Try one like Am7, Cmaj7, G7 or D/F#.")
    text = check(text)
    lines = text.split("\n")
    for i in parse_abc(text).music_lines:
        lines[i] = lines[i].replace(f'"{old}"', f'"{new}"')
    return check("\n".join(lines))


def same_melody(before: str, after: str) -> list[str]:
    """What an edit changed about the notes. Empty if every note is still the same."""
    return compare(parse_abc(tidy(before)), parse_abc(tidy(after)), allow_tempo_change=True)["differences"]


def describe(text: str) -> dict:
    """For drawing: times in quarter notes."""
    s = parse_abc(tidy(text))
    v = s.voices["Vocal"]
    return dict(bpm=s.bpm, key=v.keys[0][1], beats=float(v.time), seconds=round(float(v.time * 60 / s.bpm), 1),
                notes=[[float(t), p, float(d), name] for name, x in s.voices.items() for t, p, d in x.notes],
                chords=[[float(t), c] for t, c in v.chords], bars=[float(b[0]) for b in v.bars])


def to_midi(text: str, path) -> None:
    """Three tracks: voice, instrument and chords."""
    import pretty_midi
    s = parse_abc(tidy(text))
    beat = 60 / s.bpm
    pm = pretty_midi.PrettyMIDI(initial_tempo=s.bpm)
    n, d = s.voices["Vocal"].bars[0][2]
    pm.time_signature_changes.append(pretty_midi.TimeSignature(n, d, 0))
    for name, program in (("Vocal", 53), ("Ins", 0)):
        track = pretty_midi.Instrument(program, name={"Vocal": "Voice melody", "Ins": "Instrument melody"}[name])
        track.notes = [pretty_midi.Note(95, p, float(t) * beat, float(t + x) * beat) for t, p, x in s.voices[name].notes]
        pm.instruments.append(track)
    chords, end = s.voices["Vocal"].chords, s.voices["Vocal"].time
    track = pretty_midi.Instrument(0, name="Chords")
    for i, (t, symbol) in enumerate(chords):
        root, rest = re.match(r"([A-G](?:bb|##|b|#)?)([^/]*)", symbol).groups()
        pitch = 48 + (dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)[root[0]] + root.count("#") - root[1:].count("b")) % 12
        stop = chords[i + 1][0] if i + 1 < len(chords) else end
        track.notes += [pretty_midi.Note(70, pitch + x, float(t) * beat, float(stop) * beat) for x in CHORD_NOTES[rest]]
    pm.instruments.append(track)
    pm.write(str(path))
