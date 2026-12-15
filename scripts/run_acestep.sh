#!/usr/bin/env bash
# Starts ACE-Step 1.5's API server (AI Studio) from the ace-step folder that scripts/install_extras.py set up.
cd "$(dirname "$0")/../ace-step" || exit 1
UV="$(cd .. && pwd)/.venv/bin/uv"
[ -x "$UV" ] || UV="uv"
unset VIRTUAL_ENV
exec "$UV" run acestep-api --host 127.0.0.1 --port 8001
