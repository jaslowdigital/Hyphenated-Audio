# Fixing AI music artifacts with Hyphenated-Audio

Suno, Udio, Stable Audio, MusicGen and similar tools leave a recognisable residue on what they make: a metallic
sheen, a watery swirl on held notes, a grainy top end, ringing around hits. This guide explains where that comes
from, how to fix each kind with Hyphenated-Audio, and which problems no cleanup can fix.

## Where the artifacts come from

Music generators don't write audio directly. A language model writes a sequence of tokens, and a **neural audio
codec** (EnCodec, DAC, SoundStream, X-Codec…) turns those tokens back into sound. The codec compresses with
**residual vector quantization (RVQ)**, and the leftover quantization error survives into the audio as
*structured* damage, not random noise:

| What you hear | What it is |
|---|---|
| Metallic, tinny or "digital" sheen | High-frequency quantization residue |
| A buzz tied to the codec's frame rate (often 75 Hz) | The codec's frames modulating the high band |
| Watery, swirling sustains and pads | Phase errors where the codec stitches frames together |
| Grainy, harsh air above 8–12 kHz | The codec's bandwidth limit and its guessed-at top end |
| Ghost "pre-echo" before drum hits, soft transients | Codec frames smearing sharp attacks |

Because the damage moves with the music and spreads across the spectrum, **EQ and compression can only hide
it**. Removing it means estimating, moment by moment and band by band, what is residue and what is music, and
subtracting only the residue.

A second, different problem shows up on **separated stems** (Demucs, htdemucs, Spleeter, or a generator's own
stem export): **bleed**, where part of one instrument is left in another stem. That isn't residue, and it needs a
different tool. Fix bleed first, then residue.

## The workflow

1. **Start from the best file you have.** A WAV export beats an MP3: an MP3 adds a second lossy layer on top of
   the codec damage, and converting it to WAV afterwards brings nothing back.
2. **Upload** the song, or better, all its stems (or a ZIP of them). With several stems of one song,
   Hyphenated-Audio can use them to find and remove bleed.
3. **Pick a recipe** under *What do you hear?* (command line: `--recipe`). It sets the cleanup controls for that
   problem or generator. Everything stays adjustable.
4. **Fix my tracks**, then listen to **What was removed** for each track, louder than normal if you need to.
   - Fizz, hiss, shimmer, a little ringing: good. You may even have room to push the strength up.
   - Words, breaths, melody, drum attack, bass notes: too strong. Lower the strength, or try a gentler recipe.
5. **Compare Before and After.** They are loudness-matched, so you're comparing tone, not volume.
6. **Broken passages** (a garbled word, a smeared fill, a wrong note): cleanup can't fix those. Use
   **AI Studio → Fix a section** with ACE-Step, or regenerate that passage in the generator (Suno's *Replace
   Section*, for example).
7. **Master last.** Clean first, then do loudness and limiting, so the mastering chain doesn't push the residue
   up before it's removed.

## Fix by symptom

| You hear | Recipe (`--recipe`) | What does the work | Notes |
|---|---|---|---|
| Metallic or tinny sheen on cymbals, hats, esses | Metallic (`metallic`) | AI codec (RVQ) removal, wide-fizz taming | Raise strength in steps of 10 if it survives |
| Watery, swirling held notes and pads | Watery (`watery`) | Shimmer reduction at higher strength | Judge it on a long sustained note |
| Glassy sparkle that follows a vocal or stem | Shimmer (`shimmer`) | Shimmer reduction, de-esser | If it carries on after the voice stops, it's reverb: lower strength |
| Grainy highs, hiss, digital noise | Hiss (`hiss`) | Steady-hiss reduction, wide-fizz taming | A grainy air band is usually the codec's bandwidth limit, not tape hiss |
| Dull, muffled, low quality | Dull (`dull`) | Gentle cleanup, full high-frequency air recovery | Check the source file first (WAV, not MP3) |
| Drums or synth under the vocal | Bleed (`bleed`) | Bleed removal using the other stems | Upload every stem of the song, or the full mix to split |
| A garbled word, a bad bar | Smeared (`smeared`) | Light cleanup only | Then AI Studio → *Fix a section* |
| Robotic vocal | Robotic (`robotic`) | Cleans a buzzy metal layer | Hard pitch steps are the performance: regenerate |
| A finished master, or real recordings | Polish (`polish`) | Low strength, no bleed removal | Restraint beats reach |

## Starting points by source

| Source | Recipe | Why |
|---|---|---|
| Suno | `suno` | Codec rate is auto-detected; adds wide-fizz taming |
| Udio | `udio` | Its residue gathers on sustained notes, so shimmer reduction is weighted |
| Stable Audio | `stable-audio` | Gentler on the high band, keeps more top end |
| MusicGen / Riffusion | `musicgen` | A heavier imprint that's easy to over-clean, so it starts gently |
| Demucs / htdemucs / Spleeter stems | `separated` | Bleed first, then separator residue |
| Low-bitrate MP3 / AAC / Opus | `mp3` | Gentle, and codec removal off: there's nothing above the encoder's cutoff to clean |

## The tools, and what each one does

| Stage | Fixes | Control |
|---|---|---|
| Bleed removal | Content from other stems of the same song. It learns how much of each other stem leaks in, then subtracts only that | *Remove bleed between stems*, *Bleed removal strength* (`--no-bleed`, `--bleed-strength`) |
| AI codec (RVQ) removal | Frame-rate buzz, frozen metallic noise floor, pre-echo, smeared transients, fake air | *Remove AI codec artifacts*, *Codec frame rate* |
| Wide-fizz taming | High-frequency residue that sits wider in stereo than the music | *Tame wide fizz* (`--wide-fizz`) |
| Shimmer reduction | Metallic, glassy, watery fluctuation riding on notes | *Reduce metallic / watery shimmer* |
| De-esser, resonance taming | Harsh esses; narrow bands that ring across many notes | *De-ess*, *Tame ringing frequencies* |
| Air recovery | Restores part of the high-frequency level that cleanup removed, so tracks don't go dull. It raises the cleaned signal's own highs; it doesn't put the fizz back | *High-frequency air recovery* (`--air`) |
| Voice check | Scores vocal stems for synthetic-voice (neural vocoder) artifacts, as a hint in the report | *Voice check on vocals* (`--no-voice-check`) |
| AI Studio (ACE-Step) | Regenerates a broken section, re-renders a track, adds or extracts instruments | AI Studio tab |

## Paid plug-ins Hyphenated-Audio can use

If you own them, Hyphenated-Audio runs these automatically on each stem, before its own cleanup:

- **de-leak** (Intrect): a learned bleed remover for separated stems. Runs first.
- **de-artifact** (Intrect): a learned codec and generation residue remover. Runs second.

That order (bleed first, then residue) is the one Intrect recommends. Both are macOS and Windows plug-ins that need
a licence. Hyphenated-Audio finds them where their installers put them, turns on de-artifact's offline-render
mode, and leaves their other settings at the plug-in's defaults. If a plug-in isn't licensed, its output (which has
short silent gaps) is detected and discarded, so it never ends up in your stems. Switch either one off under
*Advanced cleanup*.

Their own manuals explain every setting: [de-artifact](https://intrect.io/manual/de-artifact/),
[de-leak](https://intrect.io/manual/de-leak-rt/). Intrect's
[guide to fixing AI music artifacts](https://intrect.io/) covers the same ground from a DAW user's side.

## Without a dedicated tool

In any DAW you can *reduce* residue (not remove it):

- **Dynamic EQ on 6–14 kHz**: 2–4 dB of reduction when that band jumps up smooths a metallic sheen without
  dulling the whole top end.
- **Mid/side**: codec residue is often wider than the music. Rolling off the side channel above about 12 kHz
  narrows the fizz. Hyphenated-Audio's *Tame wide fizz* does this only where the sides stand out, so a naturally
  wide mix isn't narrowed.
- **A resonance suppressor** for a single note that rings at one pitch: that's a resonance, not codec residue.

These change the tone of the track, so compare carefully.

## What no cleanup can do

- **Turn a garbled word, a wrong note or a flat delivery into a different take.** Regenerate that passage
  (AI Studio → *Fix a section*, or in the generator itself).
- **Bring back what was never there.** A low-bitrate file has nothing above its cutoff. Generated "air" (ACE-Step,
  or a bandwidth-extension plug-in) is a new estimate, not the original restored.
- **Remove AI watermarks, content credentials or AI-origin tags.** Hyphenated-Audio doesn't do that on purpose.
  Describe what you made accurately when you release it.
