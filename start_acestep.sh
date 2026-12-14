#!/usr/bin/env bash
# ACE-Step 1.5 (https://github.com/ACE-Music/ACE-Step-1.5, MIT) powers Hyphenated-Audio's AI Studio.
# First run: downloads it into ./ace-step. Every run: starts its API server on port 8001.
# Its own start script installs what it needs (uv, Python packages) and downloads models on first use.
set -e
cd "$(dirname "$0")"

if [ ! -f ace-step/start_api_server.sh ]; then
  if ! command -v git >/dev/null 2>&1; then
    echo " Git is needed to download ACE-Step. Mac: xcode-select --install   Linux: sudo apt-get install git"
    exit 1
  fi
  echo "Downloading ACE-Step 1.5 into $(pwd)/ace-step ..."
  git clone --depth 1 https://github.com/ACE-Music/ACE-Step-1.5.git ace-step
fi

echo
echo "Starting ACE-Step. Leave this window open while you use AI Studio in Hyphenated-Audio."
echo "The first start installs packages and downloads models: this can take a while."
echo
cd ace-step
if [ "$(uname -s)" = "Darwin" ] && [ -f start_api_server_macos.sh ]; then
  exec bash start_api_server_macos.sh "$@"
fi
exec bash start_api_server.sh "$@"
