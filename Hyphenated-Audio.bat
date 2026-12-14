@echo off
cd /d "%~dp0"
title Hyphenated-Audio
if not exist .venv\Scripts\python.exe (
  echo First time? Running setup...
  call scripts\setup_windows.bat
)
echo Starting Hyphenated-Audio - your browser will open. Close this window to stop it.
.venv\Scripts\python.exe app.py %*
pause
