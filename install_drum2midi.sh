#!/usr/bin/env bash
# drum2midi (https://github.com/miraer/drum2midi) turns drum stems into a full General MIDI kit.
# It gets its own folder and its own Python environment; Hyphenated-Audio finds it in ./drum2midi.
set -e
cd "$(dirname "$0")"

echo
echo " ==== drum2midi for Hyphenated-Audio ===="
echo
echo " drum2midi's code is MIT licensed, but the drum models it downloads (ADTOF and others)"
echo " are licensed for NON-COMMERCIAL use only. Read its THIRD-PARTY-NOTICES.md for details."
echo " It needs about 3 GB of disk space, and Python 3.10 to 3.13 (3.12 is best)."
echo " Linux: it compiles one package, so install build tools first (sudo apt install build-essential python3-dev)."
echo
read -r -p " Install it? (y/n): " OK
[[ "$OK" =~ ^[Yy] ]] || exit 0

command -v git >/dev/null 2>&1 || { echo " Git is needed. Mac: xcode-select --install   Linux: sudo apt-get install git"; exit 1; }

[ -f drum2midi/drum2midi.py ] || git clone --depth 1 https://github.com/miraer/drum2midi.git drum2midi
cd drum2midi

if [ ! -x .venv/bin/python ]; then
  PY=""
  for c in python3.12 python3.11 python3.13 python3.10 python3; do
    if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
  done
  [ -n "$PY" ] || { echo " Python 3.10-3.13 not found."; exit 1; }
  "$PY" -m venv .venv
fi

# --no-render: Hyphenated-Audio doesn't need drum2midi's playback tools (FluidSynth + soundfont).
.venv/bin/python setup_env.py --no-render

echo
echo " drum2midi is installed. Hyphenated-Audio will use it for drum stems (MIDI options: \"Auto\")."
echo " NVIDIA GPU? Install a CUDA build of torch into drum2midi/.venv: see \"NVIDIA\" in drum2midi's README."
