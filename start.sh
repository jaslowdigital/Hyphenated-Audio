#!/usr/bin/env bash
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || bash scripts/setup_mac_linux.sh
echo "Starting Hyphenated-Audio - your browser will open. Press Ctrl+C to stop."
exec .venv/bin/python app.py "$@"
