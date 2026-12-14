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

read -r -p " Install stem splitting for full songs? Large download (y/n): " SEP
if [[ "$SEP" =~ ^[Yy] ]]; then
  if command -v nvidia-smi >/dev/null 2>&1; then pip install "audio-separator[gpu]"
  else pip install -r requirements-separation.txt; fi
fi
chmod +x Hyphenated-Audio.command start.sh start_acestep.sh install_drum2midi.sh 2>/dev/null || true
echo
echo " Setup finished. Start with:  ./start.sh   (Mac: or double-click Hyphenated-Audio.command)"
echo " Optional: for AI Studio, run ./start_acestep.sh in another window (GPU recommended, large download)."
