# 🎛️ StemForge

Clean up music stems and turn them into MIDI, privately on your own computer.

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
4. Lets you **compare Before / After / Removed** in the browser and download everything as one ZIP

![StemForge screenshot](docs/screenshot.png)

Everything runs locally. Nothing is uploaded anywhere, and usage analytics are turned off.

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

### Command line (batch jobs)
```bash
.venv/bin/python cli.py "My Song.wav" --strength 40
.venv/bin/python cli.py stems.zip --no-midi --vst "/Library/Audio/Plug-Ins/VST3/Some.vst3"
.venv/bin/python cli.py "My Song.wav" --codec-rate 75     # force the EnCodec frame rate
.venv/bin/python cli.py "My Song.wav" --no-rvq            # skip AI codec artifact removal
```

---

## Host it as a website

```bash
docker compose up --build        # then open http://localhost:7860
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
- **AI codec artifact removal** is on by default and runs first. It measures before it changes anything, so it does little to audio that isn't AI-generated. Leave the codec frame rate on **Auto-detect**: the report shows which rate it found and how much buzz and frozen noise were removed from each stem. Turn it off under **Advanced** if a stem starts sounding dull at the top.

### What it can't do
- **Fix performances.** Slurred or wrong words, pitch wobble, timing drift and songs that lose their structure need to be regenerated or re-recorded.
- **Make perfect MIDI.** Expect to fix some notes. Vocals become a melody line without lyrics, and MIDI is notes only, so you choose the instruments in your DAW.
- **Restore lost detail.** It reduces artifacts, it doesn't invent the missing original.
- **Remove AI watermarks, content credentials (C2PA) or AI-origin tags.** That's a deliberate choice: those labels tell platforms and listeners how a track was made, and StemForge doesn't remove them. Most distributors, including Spotify and Deezer, ask you to disclose AI-generated material. A track you rebuild from the MIDI with your own instruments and vocals is your own performance, so describe what you made accurately when you release it.

---

## Output folder

```
job_YYYYMMDD_HHMMSS/
  cleaned/          processed stems (24-bit WAV, loudness-matched)
  removed/          exactly what cleanup took out, for checking
  original/         your input as 44.1 kHz WAV, for A/B
  midi/             one .mid per stem + _all_stems.mid (multitrack)
  REPORT.md         what was done to each stem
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
  pipeline.py           runs a job, writes the report and ZIP
tests/                  end-to-end test on synthetic audio (python -m pytest)
```

## Troubleshooting

| Problem | Fix |
|---|---|
| "Stem splitting: not installed" | Re-run `scripts/setup_windows.bat` or `scripts/setup_mac_linux.sh` and answer **y** |
| ffmpeg not found | Windows: `winget install Gyan.FFmpeg` · Mac: `brew install ffmpeg` |
| A VST plugin won't load | Use the full path to the `.vst3` file. The plugin must match your computer (64-bit, Apple Silicon or Intel), and some plugins need to be activated in a DAW first |
| Very slow | Splitting full songs is the slow step. Upload stems, or use an NVIDIA GPU |
| Port 7860 busy | `python app.py --port 7870` |

## Credits

[RVQ Artifact Remover](https://github.com/leckminartor/rvq-artifact-remover) (leckminartor, MIT; its engine is included in `stemforge/rvq/` with its licence) · [Basic Pitch](https://github.com/spotify/basic-pitch) (Spotify, Apache-2.0) · [audio-separator](https://github.com/nomadkaraoke/python-audio-separator) · [Demucs](https://github.com/facebookresearch/demucs) · [Pedalboard](https://github.com/spotify/pedalboard) · [Gradio](https://gradio.app) · [librosa](https://librosa.org)

MIT licensed. See [LICENSE](LICENSE).
