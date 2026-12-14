# 🎛️ StemForge

Fix AI-generated songs and stems, turn them into MIDI, and repair bad sections with AI, privately on your own computer.

Drop in a song, a set of stems, or a ZIP folder (WAV, FLAC, MP3, AIFF, OGG, M4A). StemForge:

1. **Splits full songs** into vocals / drums / bass / other (optional install)
2. **Cleans each stem** in the right order:
   - removes **AI codec (RVQ) artifacts**: the frame-rate buzz, frozen metallic noise floor, pre-echo, smeared drum hits and fake "air" that the codecs inside Suno, Udio, MusicGen and similar tools leave behind (engine from [RVQ Artifact Remover](https://github.com/leckminartor/rvq-artifact-remover))
   - quiets bleed in the gaps between phrases
   - reduces metallic / glassy / watery **shimmer**
   - **de-esses** harsh s / sh / t on vocals
   - dips **ringing** frequencies
   - optionally runs **your own VST3 / AU plugins** (for example a commercial de-artifact plugin)
3. **Makes MIDI** for every stem: melody, chords and bass with Spotify's Basic Pitch, drums with a built-in kick / snare / hi-hat detector, all at the song's detected tempo so it snaps to your DAW grid
4. Lets you **compare Before / After / Removed** in the browser
5. **AI Studio** (optional, powered by [ACE-Step 1.5](https://github.com/ACE-Music/ACE-Step-1.5)): pick a track and let the model
   - **fix a section**: regenerate a slurred word, a glitch or a bad bar, and keep the rest of the track exactly as it was
   - **re-render** the whole track, keeping its melody and structure
   - **add a new instrument** that fits the music, **extract one instrument**, or **add a backing band** to a single track
6. **Downloads it all together**: *Fixed tracks* (one FLAC or WAV per track, plus MIDI) and *Everything* (originals, what was removed, every AI take, the report). Both update every time you keep an AI take.

![StemForge: Fix tracks](docs/screenshot.png)

![StemForge: AI Studio](docs/ai-studio.png)

Everything runs locally. Nothing is uploaded anywhere, and usage analytics are turned off. AI Studio talks only to the ACE-Step server you start yourself.

---

## Install and start

### Windows
1. Install **Python 3.11** from [python.org](https://www.python.org/downloads/). On the first screen, tick **"Add python.exe to PATH"**.
2. Download this repo (green **Code** button → **Download ZIP**, then unzip it), or `git clone` it.
3. Double-click **`StemForge.bat`**. The first run installs everything (5–15 minutes). After that, it opens in your browser in a few seconds.

### Mac
1. Install Python 3.11 from [python.org](https://www.python.org/downloads/), or run `brew install python@3.11 ffmpeg`.
2. Download or clone this repo.
3. Double-click **`StemForge.command`**. If macOS blocks it, right-click → Open. You can also run `./start.sh` in Terminal.

### Linux
```bash
./start.sh
```

During setup you'll be asked whether to install **stem splitting**. Say yes if you'll upload full songs. It's a large download, and it runs much faster with an NVIDIA GPU.

### AI Studio (optional): ACE-Step 1.5

ACE-Step is a separate music model. It runs best on an NVIDIA GPU (4 GB of video memory is enough for the turbo model) and downloads several GB of models on first use. It also runs on Apple Silicon and on CPU, slowly.

- **Windows:** double-click **`Start ACE-Step.bat`**
- **Mac / Linux:** run **`./start_acestep.sh`**

The first run downloads ACE-Step into an `ace-step` folder next to StemForge and starts its API server at `http://127.0.0.1:8001`. Keep that window open, start StemForge as usual, and open the **AI Studio** tab. Already running ACE-Step elsewhere? Enter its address under **Connection**, or set `STEMFORGE_ACESTEP_URL` (and `STEMFORGE_ACESTEP_KEY` if it has an API key).

*Fix a section* and *Re-render* work with the default turbo model. *Extract one instrument* and *Add a backing band* need a base model on the server (`acestep-v15-base` or `acestep-v15-xl-base`, see ACE-Step's docs).

### Command line (batch jobs)
```bash
.venv/bin/python cli.py "My Song.wav" --strength 40
.venv/bin/python cli.py stems.zip --no-midi --vst "/Library/Audio/Plug-Ins/VST3/Some.vst3"
.venv/bin/python cli.py "My Song.wav" --codec-rate 75     # force the EnCodec frame rate
.venv/bin/python cli.py "My Song.wav" --no-rvq            # skip AI codec artifact removal
.venv/bin/python cli.py stems.zip --format flac             # FLAC instead of WAV
```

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
- **Fixing a section with AI:** set the start and end a little wider than the problem, describe the sound, and put the corrected words in *Lyrics*. Generate 2–4 takes and keep the best. Only that section changes: StemForge splices it in with short crossfades and keeps the replaced version in `history/`.
- **AI codec artifact removal** is on by default and runs first. It measures before it changes anything, so it does little to audio that isn't AI-generated. Leave the codec frame rate on **Auto-detect**: the report shows which rate it found and how much buzz and frozen noise were removed from each stem. Turn it off under **Advanced** if a stem starts sounding dull at the top.

### What it can't do
- **Fix performances with cleanup alone.** Slurred or wrong words, pitch wobble and timing drift need to be regenerated (AI Studio's *Fix a section* is made for that) or re-recorded. Songs that lose their structure usually need a new generation.
- **Make perfect MIDI.** Expect to fix some notes. Vocals become a melody line without lyrics, and MIDI is notes only, so you choose the instruments in your DAW.
- **Restore lost detail.** It reduces artifacts, it doesn't invent the missing original.
- **Remove AI watermarks, content credentials (C2PA) or AI-origin tags.** That's a deliberate choice: those labels tell platforms and listeners how a track was made, and StemForge doesn't remove them. Most distributors, including Spotify and Deezer, ask you to disclose AI-generated material. A track you rebuild from the MIDI with your own instruments and vocals is your own performance, so describe what you made accurately when you release it.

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
  transcribe.py         Basic Pitch + drum transcription, tempo
  pipeline.py           runs a job, writes the report and both ZIPs, reopens jobs
  acestep.py            client for the ACE-Step 1.5 REST API (AI Studio)
  studio.py             AI Studio: generate takes, keep one (replace / add a stem, splice a section, redo MIDI)
Start ACE-Step.bat      downloads and starts ACE-Step (Windows); start_acestep.sh for Mac / Linux
tests/                  synthetic-audio tests, plus a fake ACE-Step server (python -m pytest)
```

## Troubleshooting

| Problem | Fix |
|---|---|
| "Stem splitting: not installed" | Re-run `scripts/setup_windows.bat` or `scripts/setup_mac_linux.sh` and answer **y** |
| ffmpeg not found | Windows: `winget install Gyan.FFmpeg` · Mac: `brew install ffmpeg` |
| A VST plugin won't load | Use the full path to the `.vst3` file. The plugin must match your computer (64-bit, Apple Silicon or Intel), and some plugins need to be activated in a DAW first |
| Very slow | Splitting full songs is the slow step. Upload stems, or use an NVIDIA GPU |
| Port 7860 busy | `python app.py --port 7870` |
| AI Studio says "not connected" | Start ACE-Step (`Start ACE-Step.bat` / `./start_acestep.sh`), wait until it says the API is running, then press **Check connection** |
| ACE-Step job failed | The first job loads the models and can take minutes. *Extract* and *Add a backing band* need a base model on the server. See ACE-Step's [GPU troubleshooting](https://github.com/ACE-Music/ACE-Step-1.5/blob/main/docs/en/GPU_TROUBLESHOOTING.md) |

## Credits

[ACE-Step 1.5](https://github.com/ACE-Music/ACE-Step-1.5) (ACE-Step team, MIT; runs as its own server, not bundled) · [RVQ Artifact Remover](https://github.com/leckminartor/rvq-artifact-remover) (leckminartor, MIT; its engine is included in `stemforge/rvq/` with its licence) · [Basic Pitch](https://github.com/spotify/basic-pitch) (Spotify, Apache-2.0) · [audio-separator](https://github.com/nomadkaraoke/python-audio-separator) · [Demucs](https://github.com/facebookresearch/demucs) · [Pedalboard](https://github.com/spotify/pedalboard) · [Gradio](https://gradio.app) · [librosa](https://librosa.org)

MIT licensed. See [LICENSE](LICENSE).
