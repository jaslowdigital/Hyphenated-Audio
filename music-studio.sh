#!/usr/bin/env bash
# Starts Hyphenated Music Studio on Mac or Linux. The first run sets it up.
set -e
cd "$(dirname "$0")"
if [ ! -f .studio-ready ]; then
  command -v uv >/dev/null || python3 -m pip install --user uv
  UV=$(command -v uv || echo "python3 -m uv")
  [ -x .venv/bin/python ] || $UV venv --seed --python 3.11 .venv
  $UV pip install --python .venv/bin/python -r requirements.txt
  $UV pip install --python .venv/bin/python --no-deps basic-pitch
  touch .studio-ready
fi
exec .venv/bin/python music_studio.py "$@"
