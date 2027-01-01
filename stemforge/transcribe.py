"""Audio -> MIDI. Pitched stems use Spotify's Basic Pitch (https://github.com/spotify/basic-pitch, Apache-2.0).
Drums use drum2midi when it's installed (full kit, see drum2midi_engine.py), otherwise a built-in onset detector
(kick / snare / hi-hat). Output MIDI carries the detected tempo so it lines up with a DAW grid."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import numpy as np
import pretty_midi

# General MIDI program per stem, plus Basic Pitch note-range settings
STEM_MIDI = {
    "vocals": dict(program=53, min_hz=80, max_hz=1100, onset=0.55, frame=0.35, min_ms=90),   # Voice Oohs
    "bass":   dict(program=33, min_hz=30, max_hz=400,  onset=0.5,  frame=0.3,  min_ms=80),   # Finger bass
    "piano":  dict(program=0,  min_hz=27, max_hz=4200, onset=0.5,  frame=0.3,  min_ms=58),
    "guitar": dict(program=25, min_hz=80, max_hz=1400, onset=0.5,  frame=0.3,  min_ms=58),
    "synth":  dict(program=81, min_hz=40, max_hz=3000, onset=0.5,  frame=0.3,  min_ms=70),
    "other":  dict(program=48, min_hz=40, max_hz=3000, onset=0.5,  frame=0.3,  min_ms=70),   # Strings
    "full mix": dict(program=0, min_hz=40, max_hz=3000, onset=0.6, frame=0.35, min_ms=90),
}

KICK, SNARE, HAT = 36, 38, 42

# A stem's name can say more than its type: an upright bass wants an acoustic-bass patch, not a finger bass.
# First match wins. General MIDI program numbers (0-based).
NAME_PROGRAMS = [
    (("upright", "double bass", "doublebass", "contrabass", "acoustic bass", "standup"), 32),   # Acoustic Bass
    (("fretless",), 35),
    (("808", "sub bass", "synth bass"), 38),                                                    # Synth Bass 1
    (("nylon", "classical"), 24),                                                               # Nylon guitar
    (("acoustic", "steel string", "12 string", "12-string"), 25),                               # Steel guitar
    (("electric guitar", "clean guitar", "jazz guitar"), 26),
    (("dist", "overdrive", "crunch"), 30),
    (("rhodes", "epiano", "e-piano", "wurli"), 4),
    (("organ",), 16),
    (("violin", "fiddle"), 40),
    (("cello",), 42),
    (("mandolin", "banjo"), 105),                                                               # Banjo
]


GUITARS = (24, 25, 26, 30)


def gm_program(name: str, stem_type: str) -> int:
    """General MIDI program for a stem, from its name when that's specific, else from its type."""
    low = re.sub(r"[_\-.]+", " ", name.lower())
    for words, program in NAME_PROGRAMS:
        if program in GUITARS and stem_type != "guitar":         # "Acoustic Piano", or a song called "Distance"
            continue
        if any(re.search(r"\b" + re.escape(w.replace("-", " ")) + (r"(ort\w*)?" if w == "dist" else "") + r"s?\d*\b", low) for w in words):
            return program
    return STEM_MIDI.get(stem_type, STEM_MIDI["other"])["program"]


def basic_pitch_available() -> bool:
    return importlib.util.find_spec("basic_pitch") is not None


def estimate_tempo(audio: np.ndarray, sr: int) -> float:
    try:
        import librosa

        tempo, _ = librosa.beat.beat_track(y=audio.mean(0), sr=sr)
        bpm = float(np.atleast_1d(tempo)[0])
        if not 30 <= bpm <= 300:
            return 120.0
        while bpm < 75:      # beat trackers often lock to half or double time; most songs sit in 75-170
            bpm *= 2
        while bpm > 170:
            bpm /= 2
        return round(bpm, 1)
    except Exception:
        return 120.0


DRUM_ENGINES = ("auto", "builtin", "drum2midi")


def transcribe(wav_path: Path, audio: np.ndarray, sr: int, stem_type: str, tempo: float,
               log=print, drum_engine: str = "auto", knocks: np.ndarray | None = None,
               name: str = "") -> pretty_midi.Instrument | None:
    """MIDI for one stem. `knocks` (guitar body hits from knocks.detect_knocks) are kept out of the notes."""
    if stem_type == "drums":
        if drum_engine in ("auto", "drum2midi"):
            from . import drum2midi_engine
            if drum2midi_engine.available():
                inst = drum2midi_engine.transcribe(wav_path, tempo, log)
                if inst is not None:
                    return inst
            elif drum_engine == "drum2midi":
                log("drum2midi isn't installed; using the built-in drum detector. See README: drum2midi.")
        return transcribe_drums(audio, sr)
    if not basic_pitch_available():
        log("Basic Pitch is not installed, so pitched stems can't become MIDI. Re-run the setup script.")
        return None
    inst = _basic_pitch(wav_path, stem_type, log)
    if inst is None:
        return None
    if name:
        inst.program = gm_program(name, stem_type)
    if knocks is not None and len(knocks):
        from .knocks import fix_knock_notes
        inst.notes, joined, dropped = fix_knock_notes(inst.notes, knocks)
        if joined or dropped:
            log(f"{name or stem_type}: {len(knocks)} body knocks found; re-joined {joined} notes they cut "
                f"and dropped {dropped} false notes")
    return inst


def _basic_pitch(wav_path: Path, stem_type: str, log) -> pretty_midi.Instrument | None:
    try:
        from basic_pitch import ICASSP_2022_MODEL_PATH
        from basic_pitch.inference import predict
    except Exception as e:                      # a broken optional backend (TensorFlow, PyTorch…) it probes
        log(f"MIDI skipped for {wav_path.name}: Basic Pitch couldn't load ({e}). The audio is still fixed.")
        return None

    cfg = STEM_MIDI.get(stem_type, STEM_MIDI["other"])
    try:
        _, midi, _ = predict(
            str(wav_path), _basic_pitch_model(ICASSP_2022_MODEL_PATH, log),
            onset_threshold=cfg["onset"], frame_threshold=cfg["frame"],
            minimum_note_length=cfg["min_ms"],
            minimum_frequency=cfg["min_hz"], maximum_frequency=cfg["max_hz"],
            melodia_trick=True,
        )
    except Exception as e:
        log(f"MIDI transcription failed for {wav_path.name}: {e}")
        return None
    inst = pretty_midi.Instrument(program=cfg["program"], name=stem_type)
    for i in midi.instruments:
        inst.notes.extend(i.notes)
        inst.pitch_bends.extend(i.pitch_bends)
    if stem_type in ("vocals", "bass"):
        inst.notes = _monophonic(inst.notes)
    inst.notes.sort(key=lambda n: n.start)
    return inst


_bp_model = None


def _basic_pitch_model(path, log):
    """Load Basic Pitch once and reuse it for every stem (it was reloaded per stem). With ONNX and an NVIDIA GPU
    runtime (onnxruntime-gpu, which audio-separator's GPU install brings), run it on the GPU; Basic Pitch itself
    always picks the CPU."""
    global _bp_model
    if _bp_model is not None:
        return _bp_model
    try:
        from basic_pitch.inference import Model
        m = Model(path)
        if getattr(m, "model_type", None) == Model.MODEL_TYPES.ONNX:
            import onnxruntime as ort
            if "CUDAExecutionProvider" in ort.get_available_providers():
                m.model = ort.InferenceSession(str(path), providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
                log("Basic Pitch: running on the GPU")
        _bp_model = m
    except Exception:                       # older Basic Pitch without Model: let predict() load it per call
        return path
    return _bp_model


def _monophonic(notes: list[pretty_midi.Note]) -> list[pretty_midi.Note]:
    """Vocals and bass play one note at a time: keep the loudest of overlapping notes and trim overlaps."""
    notes = sorted(notes, key=lambda n: (n.start, -n.velocity))
    out: list[pretty_midi.Note] = []
    for n in notes:
        if out and n.start < out[-1].end:
            prev = out[-1]
            if n.velocity > prev.velocity * 1.2 and n.start - prev.start > 0.05:
                prev.end = n.start
            else:
                continue
        out.append(n)
    return [n for n in out if n.end - n.start > 0.03]


def transcribe_drums(audio: np.ndarray, sr: int) -> pretty_midi.Instrument:
    """Band-split spectral-flux onset detection: <150 Hz kick, 150 Hz–5 kHz snare body, >6 kHz hats."""
    from scipy.signal import find_peaks, stft

    hop = 256
    _, _, Z = stft(audio.mean(0), fs=sr, nperseg=1024, noverlap=1024 - hop)
    M = np.log1p(np.abs(Z) * 50)
    f = np.fft.rfftfreq(1024, 1 / sr)
    bands = {KICK: (30, 150), SNARE: (180, 5000), HAT: (6000, 16000)}
    inst = pretty_midi.Instrument(program=0, is_drum=True, name="drums")
    min_gap = int(0.07 * sr / hop)
    fluxes = {}
    for pitch, (lo, hi) in bands.items():
        sel = (f >= lo) & (f < hi)
        flux = np.maximum(np.diff(M[sel], axis=1, prepend=M[sel][:, :1]), 0).sum(0)
        fluxes[pitch] = flux / flux.max() if flux.max() > 0 else flux
    for pitch, flux in fluxes.items():
        if flux.max() <= 0:
            continue
        thresh = max(0.18, np.percentile(flux, 92) * 0.8)
        peaks, props = find_peaks(flux, height=thresh, distance=min_gap)
        for p, h in zip(peaks, props["peak_heights"]):
            # broadband snare noise also leaks under 150 Hz: only call it a kick if the low band leads
            if pitch == KICK and fluxes[SNARE][max(p - 1, 0):p + 2].max() > 1.3 * h:
                continue
            t = p * hop / sr
            vel = int(np.clip(40 + 87 * h, 1, 127))
            inst.notes.append(pretty_midi.Note(velocity=vel, pitch=pitch, start=t, end=t + 0.08))
    # a snare hit usually also lights the hat band: drop hats within 20 ms of a strong snare
    snares = np.array([n.start for n in inst.notes if n.pitch == SNARE and n.velocity > 90])
    if snares.size:
        inst.notes = [n for n in inst.notes
                      if n.pitch != HAT or np.min(np.abs(snares - n.start)) > 0.02]
    inst.notes.sort(key=lambda n: n.start)
    return inst


def write_midi(instruments: list[pretty_midi.Instrument], tempo: float, path: Path) -> Path:
    pm = pretty_midi.PrettyMIDI(initial_tempo=tempo)
    for inst in instruments:
        inst.name = inst.name.encode("latin-1", "replace").decode("latin-1")      # all that a MIDI file can hold
        pm.instruments.append(inst)
    path.parent.mkdir(parents=True, exist_ok=True)
    pm.write(str(path))
    return path
