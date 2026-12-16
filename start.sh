#!/usr/bin/env bash
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || bash scripts/setup_mac_linux.sh

[ -f .shortcut-made ] || { .venv/bin/python scripts/create_shortcut.py && touch .shortcut-made; }

# Quick connect: already running (desktop icon clicked again)? Just open it in the browser.
.venv/bin/python scripts/open_if_running.py && exit 0

# AI Studio: start ACE-Step in the background when it's installed (set HYPHENATED_NO_ACESTEP=1 to skip).
ACE_PID=""
if [ -d ace-step/.venv ] && [ -z "$HYPHENATED_NO_ACESTEP" ]; then
  echo "Starting ACE-Step for AI Studio in the background (log: ace-step.log) ..."
  bash scripts/run_acestep.sh > ace-step.log 2>&1 &
  ACE_PID=$!
  trap '[ -n "$ACE_PID" ] && kill "$ACE_PID" 2>/dev/null' EXIT INT TERM
fi

echo "Starting Hyphenated-Audio - your browser will open. Press Ctrl+C to stop."
.venv/bin/python app.py "$@"
