# 🎛️ Hyphenated-Audio

Fix AI-generated songs and stems, turn them into MIDI, and repair bad sections with AI, privately on your own computer.

Drop in a song, a set of stems, or a ZIP folder (WAV, FLAC, MP3, AIFF, OGG, M4A). Hyphenated-Audio:

1. **Splits full songs** into vocals / drums / bass / other (optional install)
2. **Cleans each stem** in the right order, starting from a **recipe** for what you hear (metallic sheen, watery vocals, grainy highs, bleed…) or the generator that made it (Suno, Udio, Stable Audio, MusicGen, separated stems, low-bitrate MP3):
   - removes **Suno's clicks / ticks**: the sub-millisecond clicks Suno v5.5 puts on consonants (detection and repair from [suno-declicker](https://github.com/PotentiallyHuman/suno-declicker))
   - removes **bleed between stems** of the same song, using the other stems to work out what leaked in
   - removes **AI codec (RVQ) artifacts**: the frame-rate buzz, frozen metallic noise floor, pre-echo, smeared drum hits and fake "air" that the codecs inside Suno, Udio, MusicGen and similar tools leave behind (engine from [RVQ Artifact Remover](https://github.com/leckminartor/rvq-artifact-remover))
   - quiets bleed in the gaps between phrases
   - reduces metallic / glassy / watery **shimmer**
   - **de-esses** harsh s / sh / t on vocals
   - dips **ringing** frequencies
   - tames **wide fizz**: codec residue that sits wider in stereo than the music
   - optionally runs **[Deshimmer](https://github.com/TheApeMachine/deshimmer)** (shimmer "birdies", whines, phase swish) with its own per-track analysis, when installed
   - puts back part of the **high-frequency air** that cleanup removed, so tracks don't go dull
   - runs Intrect's **de-leak** and **de-artifact** plug-ins first when you own them, and optionally **your own VST3 / AU plugins**
3. **Makes MIDI** for every stem, at the song's detected tempo so it snaps to your DAW grid:
   - melody, chords and bass with Spotify's [Basic Pitch](https://github.com/spotify/basic-pitch), with a matching instrument sound picked from the stem's name (`Upright Bass` → acoustic bass, `Nylon Guitar` → nylon guitar…)
   - drums as a full General MIDI kit with [drum2midi](https://github.com/miraer/drum2midi) (optional install), or a built-in kick / snare / hi-hat detector
   - **guitar body knocks** kept out of the MIDI (no false notes around the hits) and saved as their own audio track
   - vocals can stay audio only, so you keep the words and the rasp
4. Lets you **compare Before / After / Removed** in the browser
5. **AI Studio** (optional, powered by [ACE-Step 1.5](https://github.com/ACE-Music/ACE-Step-1.5)): pick a track and let the model
   - **fix a section**: regenerate a slurred word, a glitch or a bad bar, and keep the rest of the track exactly as it was
   - **re-render** the whole track, keeping its melody and structure
   - **add a new instrument** that fits the music, **extract one instrument**, or **add a backing band** to a single track
6. **AI Detector**: is a track AI-generated? Runs several independent detectors (Intrect's ArtifactNet, the fakeprint model from lofcz / Deezer, SONICS SpecTTTra via AIGM Detector, Music Forensics, and a built-in codec fingerprint), combines them, and gives a breakdown for each
7. **Voice check** (optional): scores vocal stems for synthetic-voice artifacts with a published detector, as a hint in the report
8. **Downloads it all together**: *Fixed tracks* (one FLAC or WAV per track, plus MIDI) and *Everything* (originals, what was removed, every AI take, the report). Both update every time you keep an AI take.

![Hyphenated-Audio: Fix tracks](docs/screenshot.png)

![Hyphenated-Audio: AI Studio](docs/ai-studio.png)

Everything runs locally. Nothing is uploaded anywhere, and usage analytics are turned off. AI Studio talks only to the ACE-Step server you start yourself.

**How to use it:** drop your files or a whole folder into the box at the top of the page, pick what you hear, and press *Fix my tracks*. Every group of controls has an **ⓘ What does this do?** button, and the **Help** tab has the full **[user guide](docs/USER-GUIDE.md)**.

**New to cleaning AI music?** Read **[Fixing AI music artifacts](docs/FIXING-AI-ARTIFACTS.md)**: where the artifacts come from, how to fix each one by symptom, and what no cleanup can fix.

---

## Hyphenated Music Studio

A separate program that makes and remakes songs, and makes speech, sounds, pictures and short clips, on your own computer. After each engine is installed once, it works offline.

- **Three song engines:** *Fast* aims for a tempo and key, borrows the sound of your audio and makes up to 8 minutes. *Composer* writes a score first, which you can edit, keep as MIDI, or play again in another style. *Classic* follows lyrics and style tags.
- **Start from an idea:** describe a song and the Fast engine writes lyrics and styles for it.
- **Remake:** play a song in a new style, redo one part, make it longer, add an instrument, or build a band around a single part. It can also write down the words of a recording.
- **Score editor:** swap chords, change the tempo, give the sung tune to an instrument, and see whether the tune is still the same.
- **Metadata editor:** in every track's menu. Write the title, artist, album, track number, production studio, "made with" and any tag of your own into the WAV and MP3 you download, and save templates. Nothing is written by itself. Song engines add no watermark that we know of; the Voices engine puts an inaudible AI mark in the speech it makes, and that stays in.
- **Speech in your own voice:** record 10 to 30 seconds and it speaks your script in that voice, in 21 languages. Or describe a voice and use that. Moods, speed, and subtitles spoken at their own times. Only copy a voice that's yours, or that you have permission to use.
- **Write down a recording:** turns speech into a script or timed subtitles.
- **Finish:** clean up, split into stems, make MIDI and master, by hand or for every new song.

![Hyphenated Music Studio](docs/music-studio.png)

**Windows:** choose **Code > Download ZIP** at the top of this page, unzip it, and double-click **`INSTALL HYPHENATED MUSIC STUDIO`**. It puts an icon on your desktop and opens the program. There's also a setup program, `Hyphenated-Music-Studio-Setup.exe`, built by the *Studio installer* workflow in the Actions tab. **Linux:** run `./music-studio.sh`.

**Updating:** download the ZIP again and open the install file again. Your songs, voices, saved styles and settings are in `Music/Hyphenated Music Studio`, and the engines stay where they are, so neither is touched. If a new version needs a newer engine, its tab shows an **Update** button that downloads only the parts that changed.

**Library:** playlists and albums you make, plus Liked Songs, Recently Played, Recently Made, Downloaded, Shared and Uploaded, which fill themselves. Drag songs onto a playlist or select several and move them. Deleting a playlist asks where its songs go; songs go to a trash first. Like or dislike to sort and filter. The player has a queue, shuffle, repeat, notes and a menu with everything a song can do.

**No credits, tokens or accounts:** the engines run on your own computer, so making a song costs nothing and there's no limit. The Fast engine stays loaded for 10 minutes after a song, so the next one starts sooner.

Each tab asks to install its engine the first time. These sizes and graphics card figures are estimates:

| Tab | Disk space | NVIDIA graphics card memory |
|---|---|---|
| Songs, Fast, and Remake | 28 GB | 8 GB (quicker with 16 GB or more) |
| Songs, Composer | 17 GB | 16 GB |
| Songs, Classic | 31 GB | 12 GB |
| Voices: your own voice, and writing down recordings | 12 GB | 8 GB |
| Speech (English) | 11 GB | 4 GB |
| Sounds | 18 GB | 12 GB |
| Visuals, image | 41 GB | 16 GB |
| Visuals, video | 43 GB | 24 GB |

**On your own domain:** the same program can run behind a login, so you can use it from any device: [from your own Windows PC](hosting/OWN-PC.md) or [on a rented server](hosting/README.md) with an NVIDIA card.

**The Composer has its own terms.** Its model, YuE2, is free for individual musicians and creators, who may sell the songs they make with it. A company needs a commercial license from its makers. The program shows this and asks you to accept it before installing.

What the models can't do: sing in a real person's voice (Songs), or use lip sync, an end frame or reference pictures (Video). "Exclude styles" removes words from your request; a song model can still add a sound by itself. Leaving the lyrics empty asks for an instrumental, but it may still sing. Only remake music that's yours, or that you have permission to change.

The Composer's score tools come from YuE's `yue2-music` skill, which is also in `.claude/skills/` for use with Claude Code. That skill can use SheetSage2 and MERT2 models; those are for non-commercial use only, and this program doesn't install them.

Songs are saved in `Music/Hyphenated Music Studio`. Licenses for the included open source parts are in [THIRD-PARTY-LICENSES.md](THIRD-PARTY-LICENSES.md).

## Install and start

This part is for Hyphenated-Audio, the program that fixes tracks. To install Hyphenated Music Studio, see above.

### Windows
1. Install **Python 3.11** from [python.org](https://www.python.org/downloads/). On the first screen, tick **"Add python.exe to PATH"**.
2. Download this repo (green **Code** button → **Download ZIP**, then unzip it), or `git clone` it.
3. Double-click **`Hyphenated-Audio.bat`**. The first run sets everything up (see *Full install* below). After that, it opens in your browser in a few seconds.

### Mac
1. Install Python 3.11 from [python.org](https://www.python.org/downloads/), or run `brew install python@3.11 ffmpeg`.
2. Download or clone this repo.
3. Double-click **`Hyphenated-Audio.command`**. If macOS blocks it, right-click → Open. You can also run `./start.sh` in Terminal.

### Linux
```bash
./start.sh
```

### AI restoration tools
Free, open-source restorers you can add: noisereduce, DeepFilterNet, Apollo, VoiceFixer, Resemble Enhance,
AudioSR, plus UVR's RoFormer denoise / de-reverb / de-echo models. The full install includes them; to add them to
an existing install:
```bash
.venv/bin/python scripts/install_extras.py --only restore deepfilternet apollo voicefixer resemble audiosr
```
(Windows: `.venv\Scripts\python.exe scripts\install_extras.py ...`). Each heavy tool lives in its own
environment under `engines/`. Then pick them under *Advanced cleanup → AI restoration tools*. The Help tab says
what each one is for. *Split quality → Best* uses the 6-stem BS-RoFormer model, and *Mix & master* gives you a
mastered mixdown of the fixed stems.

### Desktop icon
The first start puts a **Hyphenated-Audio** icon on your desktop. Double-click it to start the program; if it's
already running, the icon just opens it in your browser again (no second copy). Deleted it? Recreate it with
`.venv\Scripts\python.exe scripts\create_shortcut.py` (Mac / Linux: `.venv/bin/python scripts/create_shortcut.py`).

### Full install (the default)

Setup asks one question: **Install everything? (Y/n)**. Press Enter and it installs the whole system:

| Part | What it adds |
|---|---|
| Stem splitting | Splits full songs into stems |
| PyTorch | The GPU (CUDA) build when an NVIDIA card is found |
| AI Studio (ACE-Step 1.5) | Fix a section, re-render, add instruments; in its own `ace-step` folder |
| drum2midi | Full drum-kit MIDI; in its own `drum2midi` folder |
| Deshimmer | Shimmer, whine and swish repair |
| SpecTTTra (AIGM Detector), Music Forensics | Two more AI Detector checks |
| Detector and voice-check models | ArtifactNet, Fakeprint and the voice-check model, downloaded up front |

It downloads about **20 GB** and takes **30–60 minutes**. It needs Git (installed for you on Windows; Mac: `xcode-select --install`). Each part reports **OK** or what went wrong in a summary at the end, and one failed part doesn't stop the others. Some downloaded models are licensed for **non-commercial use only** (ArtifactNet, Fakeprint, drum2midi's drum models); the summary says which.

After that, double-clicking **Hyphenated-Audio** also starts ACE-Step for AI Studio, in a minimised window (Windows) or in the background (Mac / Linux, log in `ace-step.log`), and stops it when you quit. Set `HYPHENATED_NO_ACESTEP=1` to skip that.

Answer **n** for a basic install (cleanup and MIDI, with an optional question about stem splitting). Add any part later, or retry one that failed:

```bash
.venv/bin/python scripts/install_extras.py                          # everything that's missing
.venv/bin/python scripts/install_extras.py --only acestep drum2midi  # just these
```

(Windows: `.venv\Scripts\python.exe scripts\install_extras.py`.) The separate `Start ACE-Step.bat` / `Install drum2midi.bat` launchers still work if you'd rather add those two by hand.

### AI Studio (optional): ACE-Step 1.5

ACE-Step is a separate music model. It runs best on an NVIDIA GPU (4 GB of video memory is enough for the turbo model) and downloads several GB of models on first use. It also runs on Apple Silicon and on CPU, slowly.

- **Windows:** double-click **`Start ACE-Step.bat`**
- **Mac / Linux:** run **`./start_acestep.sh`**

The first run downloads ACE-Step into an `ace-step` folder next to Hyphenated-Audio and starts its API server at `http://127.0.0.1:8001`. Keep that window open, start Hyphenated-Audio as usual, and open the **AI Studio** tab. Already running ACE-Step elsewhere? Enter its address under **Connection**, or set `STEMFORGE_ACESTEP_URL` (and `STEMFORGE_ACESTEP_KEY` if it has an API key).

*Fix a section* and *Re-render* work with the default turbo model. *Extract one instrument* and *Add a backing band* need a base model on the server (`acestep-v15-base` or `acestep-v15-xl-base`, see ACE-Step's docs).

### Drum MIDI with drum2midi (optional)

[drum2midi](https://github.com/miraer/drum2midi) turns a drum stem into a full kit: kick, snare, three toms, closed / pedal / open hi-hat, crash, ride and ghost notes, with velocities. Hyphenated-Audio uses it for every drum stem once it's installed, and falls back to its built-in detector if it isn't (or if a conversion fails).

- **Windows:** double-click **`Install drum2midi.bat`**
- **Mac / Linux:** run **`./install_drum2midi.sh`** (Linux needs `build-essential` and `python3-dev` first)

It installs into a `drum2midi` folder with its own Python (about 3 GB with PyTorch and its models) and is much slower than the built-in detector, especially without a GPU. Already have it somewhere else? Set `STEMFORGE_DRUM2MIDI` to its folder.

> **Licence:** drum2midi's code is MIT, but the models it downloads by default (ADTOF and others) are **non-commercial only**, so the assembled drum pipeline is for non-commercial use. See its [THIRD-PARTY-NOTICES](https://github.com/miraer/drum2midi/blob/main/THIRD-PARTY-NOTICES.md).

### AI Detector

The **3 · AI Detector** tab (or `cli.py song.mp3 --detect`) checks whether tracks are AI-generated. Each detector gives its own score and explanation, and the card combines them:

| Detector | Method | Included? | Licence of what it runs |
|---|---|---|---|
| [ArtifactNet](https://huggingface.co/intrect/artifactnet) (Intrect) | Trained network on codec residue, 7 × 4 s pieces (runner logic from [ArtifactBench](https://github.com/Intrect-io/artifactbench), MIT) | Model downloads on first use | **CC BY-NC 4.0, non-commercial**, patent pending |
| [Fakeprint](https://github.com/lofcz/ai-music-detector) (lofcz, Deezer ISMIR 2025 method) | Evenly spaced vocoder peaks in the 1–8 kHz spectrum | 15 KB model downloads on first use | Code MIT; method **CC BY-NC 4.0** |
| [SpecTTTra](https://github.com/shoegazerstella/ai-music-detector) (SONICS, via AIGM Detector) | Spectro-temporal transformer trained on Suno / Udio | Install AIGM Detector yourself | MIT |
| [Music Forensics](https://github.com/Vegoni/music-forensics) (Vegoni) | Rule-based signs: cutoff, timing, dynamics, metadata | Install it yourself (it publishes no licence) | — |
| Codec fingerprint (built in) | Narrow codec frame-rate buzz line, frozen noise floor | Yes | MIT |
| Suno click fingerprint ([suno-declicker](https://github.com/PotentiallyHuman/suno-declicker)) | Sub-millisecond clicks shaped like Suno v5.5's; only votes when it finds some | Yes | MIT |

Only the model files are downloaded (from Hugging Face, pinned versions); **your audio never leaves the computer**. Intrect also runs ArtifactNet online at [demo.intrect.io](https://demo.intrect.io/), which uploads the file, so Hyphenated-Audio only links to it. Detection is an estimate, not proof: the models were trained on 2023–2025 generators and can be wrong on newer ones, on heavily processed audio, and on human music that shares the same traits.

```bash
.venv/bin/python cli.py song.mp3 --detect                     # all detectors, breakdown + report in ./output
.venv/bin/python cli.py ./my-folder --detect --engines artifactnet,codec
.venv/bin/python -m pip install git+https://github.com/shoegazerstella/ai-music-detector   # adds SpecTTTra
.venv/bin/python -m pip install git+https://github.com/Vegoni/music-forensics             # adds Music Forensics
```

### A/B Lab

The **4 · A/B Lab** tab (or `cli.py a.wav b.wav --compare`) runs several configurations on the same tracks: two controls (bypass and a fixed −3 dB high shelf), Hyphenated-Audio's recipes and codec stage, Intrect's plug-ins when installed, and your own VST3 / AU plug-ins. It measures how much each one **changed** the audio (sample-aligned residual after one gain fit, loudness change in LU, true peak, energy change in five bands) and, when you add a clean original of a damaged file, whether each tool moved closer to it (RMS error and log-spectral distance). Every version gets a loudness-matched listening copy (−20 LUFS, no limiter) so you can compare by ear. The measurements follow the method Intrect published with its October 2026 comparison of AI-music artifact removers, reimplemented independently; they say how much a tool changed the sound, not which one sounds best.

```bash
.venv/bin/python cli.py song1.wav song2.wav --compare --configs bypass,shelf,rvq,recipe:default,recipe:metallic
.venv/bin/python cli.py piano_mp3.wav --compare --reference piano_original.wav --configs bypass,shelf,recipe:mp3
```

### Intrect de-leak and de-artifact (optional, paid)

If you own Intrect's [de-leak](https://intrect.io/manual/de-leak-rt/) (bleed remover) and [de-artifact](https://intrect.io/manual/de-artifact/) (AI and codec residue remover) plug-ins, Hyphenated-Audio finds them where their installers put them and runs them on every stem before its own cleanup: de-leak first, then de-artifact, the order Intrect recommends. They're macOS and Windows plug-ins and need a licence. Settings stay at each plug-in's defaults, except that de-artifact's *Render offline* is switched on for the bounce. If a plug-in isn't licensed, its gapped output is detected and thrown away. Switch either off under *Advanced cleanup*, or with `--no-de-leak` / `--no-de-artifact`. A copy installed somewhere else can be pointed to with `STEMFORGE_DE_LEAK` / `STEMFORGE_DE_ARTIFACT`.

### Deshimmer (optional)

[Deshimmer](https://github.com/TheApeMachine/deshimmer) (MIT) repairs high-frequency shimmer, steady resonant whines, phase swish and harmonic drift with deterministic DSP, and can analyse each track to choose its own settings. It needs Numba, so it's an add-on:

```bash
.venv/bin/python -m pip install git+https://github.com/TheApeMachine/deshimmer
```

Then pick **Deshimmer: Auto** or **Factory settings** under *Advanced cleanup* (the *Watery* and *Glassy shimmer* recipes switch it to Auto), use `--deshimmer auto` on the command line, or compare both modes in the A/B Lab. Hyphenated-Audio keeps Deshimmer's own mastering off and matches loudness itself.

### Voice check (optional)

Scores each vocal stem for the artifacts neural vocoders leave in synthetic voices, using the detector from *AI-Synthesized Voice Detection Using Neural Vocoder Artifacts* (Sun et al., CVPR Workshops 2023; [code](https://github.com/csun22/Synthetic-Voice-Detection-Vocoder-Artifacts), MIT). The score goes in the report; the audio is never changed.

1. Install PyTorch into Hyphenated-Audio's environment: `.venv/bin/python -m pip install torch` (Windows: `.venv\Scripts\python.exe -m pip install torch`). Stem splitting may have installed it already.
2. Get the authors' pretrained weights: `.venv/bin/python -m pip install gdown` then `.venv/bin/python -m stemforge.voicecheck --download`, or download the file from [their link](https://drive.google.com/file/d/15qOi26czvZddIbKP_SOR8SLQFZK8cf8E/view?usp=sharing) and save it as `models/voice_detector.pth`.

> The detector was trained on read **speech**. Sung vocals and AI music generators weren't part of its training, so on a song its score is a hint, not proof either way. The authors also run an online version, [Deepfake-O-Meter](https://zinc.cse.buffalo.edu/ubmdfl/deep-o-meter/landing_page), if you want a second opinion.

### Command line (batch jobs)
```bash
.venv/bin/python cli.py "My Song.wav" --strength 40
.venv/bin/python cli.py stems.zip --no-midi --vst "/Library/Audio/Plug-Ins/VST3/Some.vst3"
.venv/bin/python cli.py "My Song.wav" --codec-rate 75     # force the EnCodec frame rate
.venv/bin/python cli.py "My Song.wav" --no-rvq            # skip AI codec artifact removal
.venv/bin/python cli.py stems.zip --format flac             # FLAC instead of WAV
.venv/bin/python cli.py "My Song.wav" --recipe metallic     # settings for what you hear
.venv/bin/python cli.py --recipes                           # list every recipe and what it's for
```

**Just MIDI for a few stems** (no splitting or cleanup), into a `midi` folder:

```bash
.venv/bin/python cli.py guitar.wav "upright bass.wav" vocals.wav --midi-only --no-vocal-midi
```

`--drums builtin|drum2midi` picks the drum engine and `--no-knocks` turns off the guitar knock filter. Basic Pitch's own command also works in Hyphenated-Audio's environment, if you want its raw output: `.venv/bin/basic-pitch midi guitar.wav bass.wav` (make the `midi` folder first).

---

## Host it as a website

```bash
docker compose up --build        # then open http://localhost:7860
```

With AI Studio, on a machine with an NVIDIA GPU and the NVIDIA Container Toolkit:

```bash
docker compose --profile ai up --build
```

Set `STEMFORGE_PASSWORD` in `docker-compose.yml` before putting it on a server: the app asks for a login whenever a password is set. Without Docker:

```bash
STEMFORGE_PASSWORD=your-password python app.py --host 0.0.0.0 --port 7860
```

Processing is CPU/GPU heavy, so for a public site use a machine with a GPU and keep the login on.

---

## Using it well

- **Start from the best file you have.** A WAV download beats an MP3. Converting an MP3 to WAV doesn't bring back what the MP3 threw away.
- **Upload stems instead of a full mix when you can.** Cleanup and MIDI are both much more accurate on single parts.
- **Check each file's type** in the table before you press Process. The guess comes from the file name (`Lead Vocals.wav` → vocals).
- **Cleanup strength around 40–60** is a good start. Then listen to **"What was removed"**: it should sound like fizz and hiss. If you hear words, breaths or drum hits in it, lower the strength.
- Before/After are **loudness-matched**, so you're comparing tone, not volume.
- **Fixing a section with AI:** set the start and end a little wider than the problem, describe the sound, and put the corrected words in *Lyrics*. Generate 2–4 takes and keep the best. Only that section changes: Hyphenated-Audio splices it in with short crossfades and keeps the replaced version in `history/`.
- **AI codec artifact removal** is on by default and runs first. It measures before it changes anything, so it does little to audio that isn't AI-generated. Leave the codec frame rate on **Auto-detect**: the report shows which rate it found and how much buzz and frozen noise were removed from each stem. Turn it off under **Advanced** if a stem starts sounding dull at the top.

### MIDI for acoustic tracks

- **Convert each instrument from its own stem**: the guitar and the upright bass separately. Name the files after the instrument (`Upright Bass.wav`, `Acoustic Guitar.flac`) and each MIDI file gets a matching General MIDI sound, ready for your own sampled instruments.
- **Keep the original vocal** for the words and the rasp: switch off *Make MIDI for vocals* (or use `--no-vocal-midi`). The vocal still comes back cleaned in the download.
- **Guitar body knocks**: with the knock filter on (the default), a knock that cuts a ringing note gets the note joined back up, and stray false notes at knocks are dropped. The knocks themselves come out as `<guitar> knocks`, so you keep their sound as audio. It's tuned to keep real notes, so listen around the hits anyway.
- **Prefer a desktop app?** [Skynr MIDI](https://github.com/skynrlabs/SkynrMidi) (paid, closed source; Windows, Mac and Linux) also uses Basic Pitch and takes drag-and-drop stems. Hyphenated-Audio's *Fixed tracks* download drops straight into it.

### What it can't do
- **Fix performances with cleanup alone.** Slurred or wrong words, pitch wobble and timing drift need to be regenerated (AI Studio's *Fix a section* is made for that) or re-recorded. Songs that lose their structure usually need a new generation.
- **Make perfect MIDI.** Expect to fix some notes. Vocals become a melody line without lyrics, and MIDI is notes only, so you choose the instruments in your DAW.
- **Restore lost detail.** It reduces artifacts, it doesn't invent the missing original.
- **Remove AI watermarks, content credentials (C2PA) or AI-origin tags.** That's a deliberate choice: those labels tell platforms and listeners how a track was made, and Hyphenated-Audio doesn't remove them. Most distributors, including Spotify and Deezer, ask you to disclose AI-generated material. A track you rebuild from the MIDI with your own instruments and vocals is your own performance, so describe what you made accurately when you release it.

---

## Output folder

```
job_YYYYMMDD_HHMMSS_fixed_tracks.zip   the finished tracks, one file per track, plus MIDI
job_YYYYMMDD_HHMMSS.zip                everything in the folder below
job_YYYYMMDD_HHMMSS/
  cleaned/          finished stems (24-bit FLAC or WAV, loudness-matched), including AI edits you kept
  removed/          exactly what cleanup took out, for checking
  original/         your input at 44.1 kHz, for A/B
  midi/             one .mid per stem + _all_stems.mid (multitrack)
  ai/               every take ACE-Step generated, kept or not
  history/          versions an AI edit replaced
  REPORT.md         what was done to each stem, and every AI edit
  job.json          the job's record, so AI edits can update it
  source_info.json  technical details and tags read from your input files
```

## Project layout

```
app.py                  browser interface (Gradio)
cli.py                  command-line interface
stemforge/
  ingest.py             files, ZIP extraction, stem-type guessing
  separate.py           stem splitting (audio-separator / Demucs)
  clean.py              cleanup chain: AI codec artifacts, gap gate, shimmer, de-esser, resonance, VST hosting
  rvq/                  AI codec (RVQ) artifact removal, engine from RVQ Artifact Remover (MIT)
  transcribe.py         Basic Pitch + drum transcription, instrument patches from stem names, tempo
  knocks.py             guitar body knocks: detect, keep out of MIDI, save as audio
  declick.py            Suno v5.5 click / tick removal (from suno-declicker)
  deshimmer_engine.py   runs Deshimmer (optional) as a cleanup stage
  bleed.py              bleed removal between stems of one song
  recipes.py            starting settings by symptom and by generator
  intrect.py            runs Intrect de-leak / de-artifact when installed
  voicecheck/           synthetic-voice detector (model from Sun et al., MIT)
  detect/               AI Detector: engines, combined verdict, reports
  lab/                  A/B Lab: configurations, measurements, listening copies, reports
  ui_theme.py           the black-and-neon look
  drum2midi_engine.py   runs drum2midi (optional) for drum MIDI
  pipeline.py           runs a job, writes the report and both ZIPs, reopens jobs
  acestep.py            client for the ACE-Step 1.5 REST API (AI Studio)
  studio.py             AI Studio: generate takes, keep one (replace / add a stem, splice a section, redo MIDI)
Start ACE-Step.bat      downloads and starts ACE-Step (Windows); start_acestep.sh for Mac / Linux
Install drum2midi.bat   downloads and installs drum2midi (Windows); install_drum2midi.sh for Mac / Linux
tests/                  synthetic-audio tests, plus a fake ACE-Step server (python -m pytest)
```

## Troubleshooting

| Problem | Fix |
|---|---|
| "Stem splitting: not installed" | Re-run `scripts/setup_windows.bat` or `scripts/setup_mac_linux.sh` and answer **y** |
| ffmpeg not found | Windows: `winget install Gyan.FFmpeg` · Mac: `brew install ffmpeg` |
| A VST plugin won't load | Use the full path to the `.vst3` file. The plugin must match your computer (64-bit, Apple Silicon or Intel), and some plugins need to be activated in a DAW first |
| Very slow | Splitting full songs is the slow step. Upload stems, or use an NVIDIA GPU |
| "partially initialized module 'torch'…" or "PyTorch: not loading" | Your PyTorch install is broken. Jobs still finish (MIDI uses ONNX, the voice check is skipped). Fix it with `.venv\Scripts\python.exe scripts\install_extras.py --only torch` (Mac / Linux: `.venv/bin/python …`) |
| Port 7860 busy | `python app.py --port 7870` |
| Drum MIDI only has kick, snare and hi-hat | That's the built-in detector. Install drum2midi for the full kit |
| drum2midi failed | Hyphenated-Audio falls back to the built-in detector and logs drum2midi's last lines. Check its setup with `drum2midi/.venv/bin/python drum2midi/setup_env.py --check` (Windows: `drum2midi\.venv\Scripts\python.exe`) |
| False notes around guitar knocks | Make sure the stem's type is **guitar** and *Guitar body knocks* is on |
| AI Studio says "not connected" | Start ACE-Step (`Start ACE-Step.bat` / `./start_acestep.sh`), wait until it says the API is running, then press **Check connection** |
| ACE-Step job failed | The first job loads the models and can take minutes. *Extract* and *Add a backing band* need a base model on the server. See ACE-Step's [GPU troubleshooting](https://github.com/ACE-Music/ACE-Step-1.5/blob/main/docs/en/GPU_TROUBLESHOOTING.md) |

## Credits

[ACE-Step 1.5](https://github.com/ACE-Music/ACE-Step-1.5) (ACE-Step team, MIT; runs as its own server, not bundled) · [Synthetic-Voice-Detection-Vocoder-Artifacts](https://github.com/csun22/Synthetic-Voice-Detection-Vocoder-Artifacts) (Chengzhe Sun et al., MIT; model code included in `stemforge/voicecheck/`, weights not bundled) · Intrect [de-leak](https://intrect.io/manual/de-leak-rt/) and [de-artifact](https://intrect.io/manual/de-artifact/) (paid plug-ins, used when installed; not bundled) · [RVQ Artifact Remover](https://github.com/leckminartor/rvq-artifact-remover) (leckminartor, MIT; its engine is included in `stemforge/rvq/` with its licence) · [suno-declicker](https://github.com/PotentiallyHuman/suno-declicker) (PotentiallyHuman, MIT per its README; detection and repair included in `stemforge/declick.py`) · [Deshimmer](https://github.com/TheApeMachine/deshimmer) (TheApeMachine, MIT; optional add-on, not bundled) · [Basic Pitch](https://github.com/spotify/basic-pitch) (Spotify, Apache-2.0) · [drum2midi](https://github.com/miraer/drum2midi) (MIT code, non-commercial models; optional, not bundled) · [audio-separator](https://github.com/nomadkaraoke/python-audio-separator) · [Demucs](https://github.com/facebookresearch/demucs) · [Pedalboard](https://github.com/spotify/pedalboard) · [Gradio](https://gradio.app) · [librosa](https://librosa.org)

MIT licensed. See [LICENSE](LICENSE).
