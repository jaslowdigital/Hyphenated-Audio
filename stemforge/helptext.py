"""Every explanation shown in the app, in one place.

The same text feeds the "ⓘ What does this do?" buttons next to each group of controls, the Help tab, and
docs/USER-GUIDE.md (regenerate it with:  python -m stemforge.helptext > docs/USER-GUIDE.md).
"""

from __future__ import annotations

SECTIONS: dict[str, tuple[str, str]] = {}


def _add(key: str, title: str, body: str) -> None:
    SECTIONS[key] = (title, body.strip())


# ---------------------------------------------------------------------------------------------------- top

_add("drop", "Dropping your music", """
The box at the top of the page takes your audio. Use whichever side suits you; both can be used together and
everything ends up in one job.

| Where | What to drop | What happens |
|---|---|---|
| **Files** | One song, several stems, or ZIP files of them | Each audio file is added. ZIPs are unpacked (folders inside a ZIP are fine). |
| **Or a whole folder** | A folder from your computer | Every audio file inside it, in sub-folders too, is added. Anything else (artwork, text, project files) is ignored. |

- **Formats:** WAV, FLAC, MP3, AIFF, OGG and M4A. Everything is converted to 44.1 kHz inside the app.
- **One song or stems?** A single file that isn't obviously a stem is treated as a **full mix** and split into
  stems (if splitting is installed). Several files are treated as stems.
- **Several songs at once** is fine, but only stems of the *same* song (same length) are used to remove bleed
  from each other.
- **The × on a file** removes it. **The × in the corner** clears that box.
- Nothing is uploaded to the internet: the browser hands the files to Hyphenated-Audio on your own computer.
""")

_add("types", "Checking each file's type", """
After you drop files, a table lists them with a **type** guessed from the file name (`Lead Vocals.wav` →
vocals, `Kick.wav` → drums, `Upright Bass.flac` → bass). Click a type to change it. The type decides how each
file is treated:

| Type | Cleanup | MIDI |
|---|---|---|
| **vocals** | De-esser on; shimmer reduction starts lower (from 1.5 kHz) | One melody line (no lyrics) |
| **drums** | Transients protected, no resonance taming | Kick / snare / hi-hat, or a full kit with drum2midi |
| **bass** | Gentler high-band processing | One note at a time, bass sound |
| **piano**, **guitar**, **synth** | Standard | Chords allowed; guitar also gets the knock filter |
| **other** | Standard | Chords allowed |
| **full mix** | Split into stems first (if installed); otherwise cleaned as one file | MIDI of the whole mix, usually messy |

Getting the type right matters more than any slider.
""")

# ---------------------------------------------------------------------------------------------------- tab 1

_add("recipe", "Recipe and cleanup strength", """
**What do you hear?** picks a *recipe*: starting settings for one problem (metallic sheen, watery vocals, glassy
shimmer, grainy highs, dull sound, bleed, Suno clicks, a garbled word, a robotic vocal, a light polish) or for the source
(Suno, Udio, Stable Audio, MusicGen, separated stems, low-bitrate MP3). Choosing one moves the sliders and
switches below; you can change any of them afterwards. The note under the menu says what to listen for.

**Cleanup strength** (0–100) is how hard every cleanup stage works. It's the most important control.

- **40–60** suits most AI tracks. **20–30** for finished masters and real recordings.
- Higher removes more, but past a point it starts removing music too and the sound gets dull or hollow.
- The test: listen to **What was removed** after processing. Fizz, hiss, shimmer = fine (you could go higher).
  Words, breaths, melody, drum attack = too high.
""")

_add("basics", "Split, clean, MIDI and download format", """
| Control | What it does |
|---|---|
| **Split full songs into stems** | A file marked *full mix* is separated into vocals / drums / bass / other before cleaning. Needs the optional splitter (asked during setup). Off: the mix is cleaned as one file. |
| **Clean up audio** | Runs the cleanup chain on every track. Off: files are only converted (and turned into MIDI if that's on). |
| **Make MIDI** | Writes a MIDI file for every track, at the song's detected tempo. Off: audio only, and faster. |
| **Download format** | **FLAC** or **WAV** for the finished files. Both are lossless 24-bit; FLAC is about half the size and every DAW opens it. |
| **Fix my tracks** | Starts the job. It takes from seconds (a few short stems) to several minutes (a full song being split). The bar at the top shows each step. |
""")

_add("cleanup", "Advanced cleanup: every stage", """
The stages run in this order on each track. Each one measures before it changes anything, so on material that
doesn't have the problem it does very little.

| Control | What it does |
|---|---|
| **Remove bleed between stems** | Another instrument leaking into a stem (drums under the vocal…). Uses the song's *other* stems to learn what leaked in, and subtracts only that. <br>*Needs at least two stems of one song: several uploaded stems of equal length, or a full mix being split.* |
| **Bleed removal strength** | How far bleed is pushed down. <br>*50 is a safe start; 70–80 for heavy bleed. Too high can thin out a part that genuinely plays with the others.* |
| **Intrect de-leak** / **de-artifact** | Paid plug-ins, used only if installed and licensed. de-leak (bleed) runs first, then de-artifact (AI and codec residue). <br>*Greyed out when not installed. Unlicensed output is detected and skipped.* |
| **Remove Suno clicks / ticks** | The sub-millisecond clicks Suno v5.5 injects, usually on consonants ("tr", "st", "k"). Found by shape (a match against confirmed Suno clicks) plus loudness jump and broadband flatness; repaired by pulling only the inflated frequency bins back to what the neighbouring audio predicts, in three passes. | On by default. If none are found, the track is left untouched. From suno-declicker (MIT). |
| **Deshimmer** | Optional add-on ([Deshimmer](https://github.com/TheApeMachine/deshimmer), MIT): high-frequency shimmer "birdies", steady resonant whines, phase swish and harmonic drift. **Auto** runs its own analysis of each track to choose the shimmer band and the rest; **Factory** uses its defaults (5.1–7.2 kHz band). | Off by default; the *Watery* and *Glassy shimmer* recipes switch it to Auto. Greyed out until installed: `pip install git+https://github.com/TheApeMachine/deshimmer` into Hyphenated-Audio's environment. Its own mastering stays off. |
| **Remove AI codec artifacts (RVQ)** | The fingerprint of AI generators' audio codecs: a buzz tied to the codec's frame rate, a frozen metallic noise floor, ghost pre-echo before hits, smeared drums, fake "air". <br>*On by default. Almost no effect on audio that wasn't AI-generated.* |
| **Codec frame rate** | Which buzz rate to cancel. <br>*Leave on **Auto-detect**; the report shows what it found. 75 Hz fits most generators (EnCodec).* |
| **De-ess** | Harsh *s*, *sh*, *t* sounds. <br>**Auto* = vocals only.* |
| **Quiet the gaps (bleed)** | Turns down the gaps between phrases, where bleed is most audible. <br>**Auto* = split vocal and bass stems only.* |
| **Tame wide fizz (stereo)** | High fizz that sits wider in stereo than the music, typical of codec residue. <br>*0 = off. Only acts where the sides stand out, so a wide mix isn't narrowed. Stereo files only.* |
| **Reduce metallic / watery shimmer** | Glassy, metallic or watery movement riding on held notes. <br>*The main tool for "watery vocals".* |
| **Tame ringing frequencies** | Narrow bands that ring across many notes (a boxy note, a whistle). <br>*Off on drums.* |
| **Reduce steady hiss** | Constant background hiss. <br>*Off by default; only if you actually hear hiss.* |
| **High-frequency air recovery** | Puts back part of the top-end level the stages above took out, so tracks don't go dull. <br>*0 = off, 50 = half the lost level, 100 = all of it (never above the original). It raises the cleaned sound's own highs; it doesn't bring the fizz back.* |
| **Your own VST3 / AU plugins** | Runs plug-ins you own after the built-in cleanup, with their default settings. <br>*One full path per line, e.g. `C:\\Program Files\\Common Files\\VST3\\Plugin.vst3`.* |
""")

_add("midi", "MIDI options", """
| Control | What it does |
|---|---|
| **Drum MIDI** | **Auto** uses drum2midi if it's installed (full kit: kick, snare, three toms, closed / pedal / open hi-hat, crash, ride, ghost notes), otherwise the built-in detector (kick, snare, hi-hat). **Built-in** is fast. **drum2midi** asks for it explicitly. |
| **Make MIDI for vocals** | Off keeps vocals as audio only. A MIDI melody can't carry words, breath or rasp, so for most songs you'll keep the real vocal anyway. |
| **Voice check on vocals** | Scores each vocal for synthetic-voice (neural vocoder) artifacts and puts the score in the report. Never changes the audio. Needs PyTorch and the model file; greyed out until then. Trained on speech, so on a song it's a hint, not proof. |
| **Guitar body knocks** | On guitar stems, finds knocks and slaps on the body. Notes a knock cut short are joined back up, false notes it caused are dropped, and the knocks are saved as their own track (`<guitar> knocks`) so you keep their sound. |

**Instrument sounds:** each MIDI file gets a General MIDI sound from its name and type (`Upright Bass` →
acoustic bass, `Nylon Guitar` → nylon guitar, `Rhodes` → electric piano…). In your DAW you'll usually load your
own instrument on it anyway.
""")

_add("results", "Results, listening and downloads", """
| Item | What it is |
|---|---|
| **Status** | Says when the job is done and where it's saved. **Log** lists what each stage did. |
| **⬇ Fixed tracks (ZIP)** | The finished tracks: one FLAC or WAV per track, plus their MIDI. This is the one to drag into your DAW. |
| **⬇ Everything (ZIP)** | Also the originals, what was removed from each track, every AI take, and the report. For checking and comparing. |
| **Listen to a track** | Picks which track the players below show. |
| **Before / After** | The original and the cleaned version, loudness-matched so you compare tone, not volume. |
| **What was removed** | Exactly what cleanup took out (before minus after). It should sound like fizz and hiss. If you hear words or drum hits, lower the strength and run again. |
| **MIDI for this track** | That track's MIDI file. |
| **Fix a section of this track with AI →** | Opens AI Studio with this track selected. |
| **Report** | Everything that was done: steps per track, codec rate found, bleed removed, voice check, AI edits. Also saved as `REPORT.md` in the job. |

Both ZIPs update every time you keep an AI take, so you always download everything together.
""")

# ---------------------------------------------------------------------------------------------------- tab 2

_add("studio_conn", "AI Studio: connecting to ACE-Step", """
AI Studio sends one track at a time to **ACE-Step 1.5**, a free AI music model that runs as its own program on
your computer (best with an NVIDIA GPU).

- **Start it:** double-click **Start ACE-Step.bat** (Windows) or run `./start_acestep.sh` (Mac / Linux). The
  first start downloads ACE-Step and its models, which takes a while. Leave that window open.
- **The status line** at the top says *ready*, *starting up* or *not connected*.
- **Connection** holds the server address (normally `http://127.0.0.1:8001`) and an API key if the server uses
  one. **Check connection** tests it and lists the models the server has.
""")

_add("studio_task", "AI Studio: what ACE-Step can do", """
1. Fix your tracks in tab 1 first. **Track to work on** lists that job's tracks; **Current version** plays it.
2. Choose a task:

| Task | What it does | Extra settings |
|---|---|---|
| **Fix a section** | Regenerates only the time range you pick, for a slurred word, a glitch or a bad bar. Everything outside the range stays exactly as it was (spliced back with short crossfades). | **Section start / end** in seconds; set them a little wider than the problem. |
| **Re-render the whole track** | Runs the whole track back through the model, keeping its melody and structure. | **How close to the original**: 1 is closest, lower changes the sound more. |
| **Add a new instrument** | Generates a new part that fits the music, e.g. drums for a guitar part. Saved as a new track. | **Instrument** |
| **Extract one instrument** | Pulls one instrument out of a mix. Needs a *base* model on the server. | **Instrument** |
| **Add a backing band** | Generates a full accompaniment around one track, e.g. a band behind a vocal. Needs a *base* model. | **Instruments for the band** |

3. **Describe the sound** in plain words (*warm female pop vocal, soft reverb*). For a section fix, put the
   correct words in **Lyrics**.
""")

_add("studio_gen", "AI Studio: generation settings", """
| Control | What it does |
|---|---|
| **Takes to generate** | How many versions to make (1–4). More takes = more choice, more waiting. |
| **Steps** | How many refinement passes the model makes. 8 for turbo models (the default), 32–64 for base / sft models. More is slower, not always better. |
| **Seed** | −1 = random each time. Any other number makes a take repeatable. |
| **Model** | Which model on the server to use. *Server default* is fine unless a task needs a base model. |
| **Generate with ACE-Step** | Sends the track. The first job after starting ACE-Step loads the model and can take minutes. |
""")

_add("studio_keep", "AI Studio: keeping a take", """
1. Listen to each **Take**. Nothing in your job changes until you keep one.
2. **Take to keep** picks one.
3. **Keep it how?**
   - **Replace this stem**: the take replaces the track. The old version is saved in the job's `history`
     folder, so nothing is lost. Default for *Fix a section* and *Re-render*.
   - **Add as a new stem**: the take becomes an extra track. Default for new instruments, extractions and
     backing bands. **Name for a new stem** is optional.
4. **Keep this take**: the track and its MIDI are updated, the report lists the edit, and both downloads in
   tab 1 are rebuilt.
""")

# ---------------------------------------------------------------------------------------------------- tab 3

_add("detector", "AI Detector: is this track AI-generated?", """
Drop files or a folder at the top, choose the detectors, and press **Check for AI**. Each detector looks at
something different and gives its own score; the card shows them side by side and combines them.

| Detector | What it looks at | Counts as |
|---|---|---|
| **ArtifactNet** (Intrect) | A trained network that isolates codec residue, scored on 7 four-second pieces of the track | trained model |
| **Fakeprint** (lofcz, Deezer's method) | Evenly spaced spectral peaks that AI vocoders' upsampling leaves between 1 and 8 kHz | trained model |
| **SpecTTTra** (SONICS, via AIGM Detector) | A transformer trained on 97,000 songs, 49,000 of them from Suno and Udio | trained model, if installed |
| **Music Forensics** (Vegoni) | Rule-based signs: a hard frequency cutoff, metronomic timing, squashed dynamics, generator names in the tags | evidence, if installed |
| **Codec fingerprint** (built in) | A narrow buzz line at a neural codec's frame rate, and a frozen metallic noise floor | evidence |
| **Suno click fingerprint** (suno-declicker) | Sub-millisecond clicks shaped like Suno v5.5's. Several = a strong sign of Suno; none = no information, so it doesn't vote | evidence |

- **The combined score** is a weighted mean: trained models count fully, evidence counts for less.
  **Likely AI** from 65 %, **likely human** at 35 % or below, **uncertain** in between.
- **Agreement** says how many trained models lean each way. When they disagree, trust the result less.
- **Detector models** download once from Hugging Face the first time they run (untick *Download detector
  models* to use only what's already there). Your audio is never uploaded. ArtifactNet's and Fakeprint's models
  are licensed for **non-commercial** use.
- **Not installed?** SpecTTTra: `pip install git+https://github.com/shoegazerstella/ai-music-detector`.
  Music Forensics: `pip install git+https://github.com/Vegoni/music-forensics`. Install them into
  Hyphenated-Audio's own environment, then restart it.
- **The reports** (Markdown and JSON) list every detector's score, what it found and its licence.

**It's an estimate, not proof.** The detectors were trained on 2023–2025 generators and can miss newer ones;
mastering, MP3 compression and stem separation change what they look for; and human music can share some traits.
Don't use a score on its own as evidence about a person or for rights decisions.
""")

# ---------------------------------------------------------------------------------------------------- tab 4

_add("lab", "A/B Lab: comparing cleanup settings and tools", """
Runs several configurations on the same tracks with fixed settings, measures how much each one **changed** the
audio, and makes loudness-matched listening copies so you can judge by ear.

**What you can compare:** two controls (*Bypass* and a fixed *−3 dB high shelf* above 5 kHz), Hyphenated-Audio's
codec stage and Suno click remover on their own, every recipe, Deshimmer (factory and auto-analysed) and Intrect's
de-leak / de-artifact when installed, and your own VST3 / AU plug-ins (one path per line).

**How to read the numbers**

| Number | Meaning |
|---|---|
| **Change (dB)** | What's left after lining the output up with the input (to the sample) and fitting one overall gain, relative to the input. Bypass reads −300. **More negative = less change, not better sound.** Compare against the −3 dB shelf control: a tool near it changed about as much as a gentle EQ. |
| **Range** | The smallest and largest change across your files. A wide range means the tool treats material very differently. |
| **Loudness change (LU)** | Integrated loudness (ITU-R BS.1770) of the output minus the input. Cleanup usually lowers it a little. |
| **Files reaching 0 dBFS** | Outputs whose true peak (4× oversampled) reached 0 dBFS or that have clipped samples. |
| **Band change (dB)** | Energy change in 20–200 Hz, 200 Hz–2 kHz, 2–5 kHz, 5–10 kHz and 10–20 kHz after the gain fit. Shows *where* a tool works: AI-artifact tools mostly act above 2 kHz. |
| **Against a clean original** | Only when you add one. **Error**: RMS difference from the original, aligned, *no* gain fit, so a level change counts against it. **LSD** (log-spectral distance): how different the spectrum is. Lower = closer. Compare each output with the input row: did the tool move toward the original or away? |

**Listening copies:** every version of an example covers the same stretch at the same loudness (−20 LUFS, or
lower for the whole example if any version would pass −1 dBTP), with no limiter. Pick an **Example** and switch
**Version**.

**What this doesn't tell you:** which version sounds best or how much of an artifact was removed. That needs
listening, ideally without knowing which version is which.

**Where the method comes from:** Intrect's October 2026 comparison of eight AI-music artifact removers on Suno
and ACE-Step tracks (published with its measurement method). Hyphenated-Audio reimplements the same measurements
independently, so your results use the same yardstick as theirs. Their published numbers for other tools aren't
reproduced here; see their study for those.
""")

# ---------------------------------------------------------------------------------------------------- reference

_add("workflow", "Step by step", """
1. **Drop** your song, stems or folder in the box at the top.
2. **Check the types** in the table.
3. **Pick a recipe** under *What do you hear?* (or leave *Not sure*).
4. **Fix my tracks.**
5. **Listen**: Before, After, and especially **What was removed**. Adjust strength and run again if needed.
6. **Broken passages?** Open **AI Studio → Fix a section** on them.
7. **Download** *Fixed tracks* and drop them into your DAW. Master last.
""")

_add("setup", "Optional add-ons", """
**The full install** (the default answer during setup) puts in everything below in one go. To add or retry a
part later: `.venv/bin/python scripts/install_extras.py --only <part>` (Windows:
`.venv\\Scripts\\python.exe scripts\\install_extras.py`), where part is torch, separation, spectttra, forensics,
deshimmer, models, drum2midi, acestep, restore, deepfilternet, apollo, voicefixer, resemble or audiosr. Once
ACE-Step is installed, starting Hyphenated-Audio starts it too.

| Add-on | What it adds | How to get it |
|---|---|---|
| **Stem splitting** | Splits full songs into stems | Full install, or `--only separation` |
| **ACE-Step** | AI Studio | Full install, or `--only acestep` (also *Start ACE-Step.bat* / `./start_acestep.sh`) |
| **drum2midi** | Full drum kit MIDI | Full install, or `--only drum2midi` (its models are non-commercial) |
| **Voice check** | Synthetic-voice score for vocals | Full install (`--only torch models`) |
| **SpecTTTra**, **Music Forensics** | Two more AI Detector checks | Full install, or `--only spectttra forensics` |
| **Intrect de-leak / de-artifact** | Paid bleed and artifact removers | Install them from Intrect; found automatically |
| **Deshimmer** | Shimmer, whine and swish repair with its own auto-analysis | Full install, or `--only deshimmer` |

**AI restoration tools** (all free and open source; pick them under *Advanced cleanup → AI restoration tools*).
The heavy ones get their own environment in `engines/` so they can't break anything else; their models download
the first time they run.

| Tool | Best for | Speed | How to get it |
|---|---|---|---|
| **Noise reduce** (noisereduce) | Steady hiss; learns the noise from the stem's quiet gaps | fast | `--only restore` |
| **RoFormer denoise / de-reverb / de-echo** (UVR models) | Noise, washy reverb, echo tails on any stem | medium | comes with `separation` |
| **DeepFilterNet** | Noise on vocals (capped at 18 dB so sung notes survive) | fast | `--only deepfilternet` |
| **Apollo** | Lossy-codec damage on music: the closest match to AI codec fizz (CC BY-SA 4.0) | slow | `--only apollo` |
| **VoiceFixer** | Badly degraded vocals | medium | `--only voicefixer` |
| **Resemble Enhance** | Vocal denoise and clarity | slow | `--only resemble` (needs Git LFS) |
| **AudioSR** | Rebuilds the highs a generator cut off; only the band above the cut-off is added | very slow, GPU advised | `--only audiosr` |

**Split quality → Best** uses the 6-stem BS-RoFormer model (vocals, drums, bass, guitar, piano, other): the same
model family as Ultimate Vocal Remover's best presets. **Mix & master** sums each song's fixed stems and masters
them with FFmpeg (rumble cut, 2:1 glue compression, -14 LUFS, -1 dB true peak). On an NVIDIA card, splitting and
the RoFormer tools run in half precision and MIDI runs on the GPU.

**Companion apps** (separate programs; open the downloaded stems in them):
[Ultimate Vocal Remover 5](https://github.com/Anjok07/ultimatevocalremovergui/releases) for trying many separation
models by hand, and [Audacity](https://www.audacityteam.org/) with Intel's
[OpenVINO AI plugins](https://github.com/intel/openvino-plugins-ai-audacity) for hands-on noise suppression,
super-resolution and EQ (cut harsh 2-5 kHz resonances in AI vocals).
""")

_add("faq", "Common questions", """
**Everything sounds dull after cleaning.** Lower **Cleanup strength**, raise **High-frequency air recovery**, or
pick the *Dull, muffled* recipe. Check you started from a WAV, not an MP3.

**I hear words or drums in *What was removed*.** Strength is too high for that track: lower it, or switch off
*Remove bleed* if the stems weren't from one song.

**A word is garbled / a note is wrong.** Cleanup can't change what was performed. Use **AI Studio → Fix a
section**, or regenerate that passage in the generator.

**The status line says "not installed".** That add-on is optional; see *Optional add-ons*.

**Where are my files?** The status after a job shows the folder (`output/job_…` next to the app). Both ZIPs are
there too.

**Is anything sent to the internet?** No. Processing is local. AI Studio talks only to the ACE-Step server you
started; voice check and drum2midi run locally once installed.
""")

GUIDE_ORDER = ["workflow", "drop", "types", "recipe", "basics", "cleanup", "midi", "results", "studio_conn",
               "studio_task", "studio_gen", "studio_keep", "detector", "lab", "setup", "faq"]


def section_md(key: str) -> str:
    title, body = SECTIONS[key]
    return f"#### {title}\n\n{body}"


def full_guide() -> str:
    parts = ["# Hyphenated-Audio user guide",
             "Everything the app does, control by control. The same text is behind the ⓘ buttons in the app."]
    for key in GUIDE_ORDER:
        title, body = SECTIONS[key]
        parts.append(f"## {title}\n\n{body}")
    parts.append("For which recipe fixes which sound, and why AI music has these artifacts at all, see "
                 "[Fixing AI music artifacts](FIXING-AI-ARTIFACTS.md).")
    return "\n\n".join(parts) + "\n"


if __name__ == "__main__":
    print(full_guide(), end="")
