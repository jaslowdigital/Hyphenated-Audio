#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/.."
echo
echo " ==== Hyphenated-Audio setup ===="

PY=""
for c in python3.11 python3.12 python3.13 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo " Python 3.10+ not found. Mac: install from https://www.python.org/downloads/ (or: brew install python@3.11)"
  exit 1
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  if command -v brew >/dev/null 2>&1; then brew install ffmpeg
  elif command -v apt-get >/dev/null 2>&1; then sudo apt-get update && sudo apt-get install -y ffmpeg libsndfile1
  else echo " Please install ffmpeg (https://ffmpeg.org/download.html), then re-run."; exit 1; fi
fi

[ -d .venv ] || "$PY" -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install --no-deps basic-pitch

echo
echo " ==== Full system ===="
echo " The full install adds everything: AI Studio (ACE-Step), full drum MIDI (drum2midi), stem splitting,"
echo " Deshimmer, SpecTTTra, Music Forensics, and the AI Detector and voice-check models."
echo " It downloads about 20 GB and takes 30-60 minutes. A GPU (NVIDIA, or Apple Silicon) makes it much faster."
echo " Some models it downloads are licensed for NON-COMMERCIAL use only (the summary at the end says which)."
read -r -p " Install everything? (Y/n): " FULL
if [[ ! "$FULL" =~ ^[Nn] ]]; then
  if ! command -v git >/dev/null 2>&1; then
    if [ "$(uname -s)" = "Darwin" ]; then xcode-select --install || true; echo " Finish the Xcode tools install, then run this again."; exit 1
    elif command -v apt-get >/dev/null 2>&1; then sudo apt-get install -y git; fi
  fi
  if [ "$(uname -s)" = "Linux" ] && command -v apt-get >/dev/null 2>&1; then
    sudo apt-get install -y build-essential python3-dev || true     # drum2midi compiles one package on Linux
  fi
  python scripts/install_extras.py
else
  read -r -p " Install stem splitting for full songs? Large download (y/n): " SEP
  if [[ "$SEP" =~ ^[Yy] ]]; then
    if command -v nvidia-smi >/dev/null 2>&1; then pip install "audio-separator[gpu]"
    else pip install -r requirements-separation.txt; fi
  fi
  echo " Add the rest any time with:  .venv/bin/python scripts/install_extras.py"
fi
chmod +x Hyphenated-Audio.command start.sh start_acestep.sh install_drum2midi.sh scripts/run_acestep.sh 2>/dev/null || true
echo
{ .venv/bin/python scripts/create_shortcut.py && touch .shortcut-made; } || true
echo " Setup finished. Double-click the Hyphenated-Audio icon on your desktop, or run:  ./start.sh"
echo " It starts AI Studio's ACE-Step too, when it's installed."
