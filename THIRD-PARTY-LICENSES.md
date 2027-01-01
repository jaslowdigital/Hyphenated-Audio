# Open source licenses

Hyphenated Music Studio and Hyphenated-Audio are MIT licensed (see `LICENSE`). They use the open source work below.
Its authors keep their copyright, and their licenses require these notices to stay with the program.

## Installed or downloaded by Hyphenated Music Studio

| Part | Used for | License |
|---|---|---|
| ACE-Step 1.5 code and models (led by ACE Studio and StepFun, Copyright (c) 2026 ACEStep, https://github.com/ACE-Music/ACE-Step-1.5) | Fast songs, remakes and writing help | MIT |
| YuE2 code (the YuE2 authors, https://github.com/multimodal-art-projection/YuE) | Composer songs | Apache-2.0. Includes parts of stable-audio-tools and SnakeBeta, both MIT |
| YuE2-3B and YuE2-Vae models (M-A-P, https://huggingface.co/m-a-p/YuE2-3B) | Composer songs | CC BY-NC 4.0, plus permission for individual creators to use them free and sell what they make. Companies need a commercial license. Downloaded only after you accept this. Terms: https://github.com/multimodal-art-projection/YuE/blob/main/MODEL_LICENSE |
| Chatterbox code and models (Resemble AI, Copyright (c) 2025 Resemble AI, https://github.com/resemble-ai/chatterbox), with its Perth watermarker | Speech in your own or a designed voice | MIT |
| SoulX-Singer code and voice model, with the RMVPE pitch model (Soul-AILab, https://github.com/Soul-AILab/SoulX-Singer) | Custom singing voices | Apache-2.0. Includes parts of Amphion and Vocos, both MIT |
| Whisper base model (OpenAI, https://huggingface.co/openai/whisper-base) | Custom singing voices | Apache-2.0 |
| Whisper large-v3-turbo model (OpenAI, https://huggingface.co/openai/whisper-large-v3-turbo) | Writing down recordings | MIT |
| HeartMuLa: heartlib code, HeartMuLa-oss-3B-happy-new-year, HeartCodec-oss-20260123 and HeartMuLaGen models (HeartMuLa Team, https://github.com/HeartMuLa/heartlib) | Making songs | Apache-2.0 |
| Parler-TTS Mini v1.1 code and model (Hugging Face, https://github.com/huggingface/parler-tts), and the FLAN-T5 Large tokenizer (Google) | Speech | Apache-2.0 |
| Descript Audio Codec and AudioTools (Descript) | Speech | MIT |
| MOSS-SoundEffect v2.0 code and model (OpenMOSS, https://github.com/OpenMOSS/MOSS-TTS) | Sounds | Apache-2.0 |
| Z-Image Turbo model (Tongyi-MAI, https://huggingface.co/Tongyi-MAI/Z-Image-Turbo) | Images | Apache-2.0 |
| Wan 2.2 TI2V 5B model (Wan-AI, https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B-Diffusers) | Video | Apache-2.0 |
| PyTorch, torchaudio, torchvision, torchtune, torchao | Running the models | BSD-3-Clause (torchaudio: BSD-2-Clause) |
| Diffusers, Transformers, Tokenizers, Accelerate, huggingface_hub | Loading the models | Apache-2.0 |
| audio-separator (https://github.com/nomadkaraoke/python-audio-separator), Demucs (https://github.com/facebookresearch/demucs) | Splitting into stems | MIT |
| Basic Pitch (Spotify, https://github.com/spotify/basic-pitch) | MIDI | Apache-2.0 |
| FFmpeg | MP3 and mastering | Installed separately, under its own license |
| FastAPI, Uvicorn, NumPy, SciPy, librosa, soundfile and the other packages in `requirements.txt` | The program itself | Each package's own license, in `.venv` |
| uv (Astral) | Setting up Python | MIT or Apache-2.0 |

The Apache License 2.0 is at https://www.apache.org/licenses/LICENSE-2.0

## Included in the program

| Part | Where | License |
|---|---|---|
| Score tools from YuE's yue2-music skill, changed (the YuE2 authors, https://github.com/multimodal-art-projection/YuE) | `stemforge/musicstudio/score/` | Apache-2.0 and MIT, both in that folder |
| Archivo typeface, Copyright 2020 The Archivo Project Authors (https://github.com/Omnibus-Type/Archivo) | `stemforge/musicstudio/web/fonts/` | SIL Open Font License 1.1, in `OFL.txt` |
| RVQ Artifact Remover engine (leckminartor) | `stemforge/rvq/` | MIT, in that folder |
| Synthetic-Voice-Detection-Vocoder-Artifacts model code (Chengzhe Sun et al.) | `stemforge/voicecheck/` | MIT, in that folder |
| suno-declicker detection and repair (PotentiallyHuman) | `stemforge/declick.py` | MIT |

Optional tools that Hyphenated-Audio can add are listed in `README.md`. Some of their models are for non-commercial
use only. Hyphenated Music Studio doesn't install those.
