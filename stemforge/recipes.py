"""Recipes: starting settings by what you hear, or by which generator made the track.

Each recipe sets the cleanup controls and says what to listen for. Some problems can't be cleaned out of the
audio at all (a garbled word, a hard pitch step): those recipes point to AI Studio's "Fix a section" instead.
Every recipe is a starting point: listen to "What was removed" afterwards, and if you hear the music in it,
lower the strength.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Settings a recipe may set; anything it leaves out keeps the app's default.
DEFAULTS = dict(strength=0.5, declick=True, deshimmer="off", rvq=True, residue=True, resonance=True, hiss=False, deess="auto", gate="auto",
                bleed=True, bleed_strength=0.5, air=0.5, side_hf=0.0)


@dataclass
class Recipe:
    label: str
    group: str                     # "symptom" or "generator"
    advice: str
    settings: dict = field(default_factory=dict)

    def options(self) -> dict:
        return {**DEFAULTS, **self.settings}


RECIPES: list[Recipe] = [
    Recipe("Not sure: a good start for any AI track", "symptom",
           "Balanced cleanup. Listen to *What was removed*: it should be fizz and hiss, not words or drum hits.",
           {}),
    # ---------------------------------------------------------------- by symptom
    Recipe("Metallic or tinny sheen", "symptom",
           "A bright metal edge on cymbals, hats and esses is codec residue. AI codec removal does most of the work; "
           "the wide-fizz stage takes the part that sits out at the sides. If it survives, raise strength in steps "
           "of 10.",
           dict(strength=0.6, side_hf=0.5)),
    Recipe("Watery or swirling vocals and pads", "symptom",
           "A moving, watery layer on held notes. Shimmer reduction is the stage for it, so this pushes strength "
           "rather than the high band. Check it on a long sustained note.",
           dict(strength=0.7, air=0.6, deshimmer="auto")),
    Recipe("Glassy shimmer that follows a vocal or stem", "symptom",
           "A phasey sparkle that stops when the voice stops. If it keeps going after the voice ends, it's reverb, "
           "not shimmer: lower the strength.",
           dict(strength=0.65, deess="on", side_hf=0.3, deshimmer="auto")),
    Recipe("Hiss, grain or digital noise in the highs", "symptom",
           "A grainy air band is usually the codec's bandwidth limit, not tape hiss. This adds steady-hiss reduction "
           "and wide-fizz taming, and restores less air.",
           dict(strength=0.55, hiss=True, side_hf=0.6, air=0.3)),
    Recipe("Dull, muffled or low quality", "symptom",
           "Start from the best file you have: a WAV export beats an MP3, and converting an MP3 to WAV brings "
           "nothing back. This cleans gently and restores the most high-frequency level.",
           dict(strength=0.35, air=1.0)),
    Recipe("Bleed between stems (drums in the vocal…)", "symptom",
           "Content from another stem is a different problem from residue. Upload all the stems of the song "
           "(or a full mix to split) so the other stems can be used to find the bleed. Intrect's de-leak runs "
           "first if you own it.",
           dict(strength=0.45, bleed_strength=0.8, gate="on")),
    Recipe("Clicks or ticks on consonants (Suno v5.5)", "symptom",
           "Sharp sub-millisecond clicks, usually on \"tr\", \"st\" or \"k\". The Suno click remover finds them by "
           "shape and repairs only the frequency bins they inflated, in three passes; the rest of the track isn't "
           "touched. Light cleanup otherwise.",
           dict(strength=0.4, declick=True)),
    Recipe("Smeared or garbled word, or a bad bar", "symptom",
           "Cleanup can't turn a garbled word into a clear one. Fix the tracks gently here, then open **AI Studio → "
           "Fix a section** on that stretch (or regenerate the passage in the generator itself).",
           dict(strength=0.4)),
    Recipe("Robotic or auto-tuned vocal", "symptom",
           "Two things get called robotic. A buzzy metal layer on the voice is residue: this cleans it. Hard pitch "
           "steps and a flat delivery are the performance itself: regenerate the phrase or use AI Studio.",
           dict(strength=0.6, deess="on")),
    Recipe("Light polish on a finished master or real recording", "symptom",
           "Restraint beats reach on a finished mix or on music that wasn't generated: low strength, no bleed "
           "removal. Compare at matched loudness before you keep it.",
           dict(strength=0.2, bleed=False, residue=False, air=0.5)),
    # ---------------------------------------------------------------- by generator
    Recipe("Suno", "generator",
           "Export WAV if your plan allows it: the MP3 adds a second lossy layer on top of the codec residue. "
           "Suno uses a 75 Hz-type codec rate, which auto-detection finds. For a broken passage, regenerate it "
           "with Suno's Replace Section first.",
           dict(strength=0.6, side_hf=0.4)),
    Recipe("Udio", "generator",
           "Udio's residue gathers on sustained notes as a watery wash, so this weights shimmer reduction.",
           dict(strength=0.65, air=0.6)),
    Recipe("Stable Audio", "generator",
           "Keeps more of the top end: gentler on the high band, more on sustained tones.",
           dict(strength=0.5, air=0.8)),
    Recipe("MusicGen / Riffusion", "generator",
           "A heavier codec imprint that's easy to over-clean. Start gently and raise strength only if the "
           "removed signal is pure fizz.",
           dict(strength=0.35, air=0.6)),
    Recipe("Separated stems (Demucs, htdemucs, Spleeter)", "generator",
           "Separated stems have two problems: bleed from the other stems, and separator residue. Bleed is removed "
           "first, then the residue.",
           dict(strength=0.45, bleed_strength=0.7)),
    Recipe("Low-bitrate MP3 / AAC / Opus", "generator",
           "The encoder cut everything above a hard frequency cliff; there's nothing above it to clean or bring "
           "back. Gentle settings, so the encoder's ringing isn't made worse.",
           dict(strength=0.3, rvq=False, air=0.4)),
]

BY_LABEL = {r.label: r for r in RECIPES}


def get(label: str) -> Recipe:
    return BY_LABEL.get(label) or RECIPES[0]


# short names for the command line: --recipe metallic, --recipe suno, ...
KEYS = {
    "default": "Not sure: a good start for any AI track",
    "metallic": "Metallic or tinny sheen",
    "watery": "Watery or swirling vocals and pads",
    "shimmer": "Glassy shimmer that follows a vocal or stem",
    "hiss": "Hiss, grain or digital noise in the highs",
    "dull": "Dull, muffled or low quality",
    "bleed": "Bleed between stems (drums in the vocal…)",
    "clicks": "Clicks or ticks on consonants (Suno v5.5)",
    "smeared": "Smeared or garbled word, or a bad bar",
    "robotic": "Robotic or auto-tuned vocal",
    "polish": "Light polish on a finished master or real recording",
    "suno": "Suno",
    "udio": "Udio",
    "stable-audio": "Stable Audio",
    "musicgen": "MusicGen / Riffusion",
    "separated": "Separated stems (Demucs, htdemucs, Spleeter)",
    "mp3": "Low-bitrate MP3 / AAC / Opus",
}
assert set(KEYS.values()) == set(BY_LABEL), "every recipe needs a short name"
