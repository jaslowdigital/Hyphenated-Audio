@echo off
cd /d "%~dp0"
title Hyphenated-Audio
if not exist .venv\Scripts\python.exe (
  echo First time? Running setup...
  call scripts\setup_windows.bat
)
if exist "ace-step\.venv" if not defined HYPHENATED_NO_ACESTEP (
  echo Starting ACE-Step for AI Studio in its own minimised window ...
  start "ACE-Step (AI Studio)" /min cmd /c scripts\run_acestep.bat
)
echo Starting Hyphenated-Audio - your browser will open. Close this window to stop it.
.venv\Scripts\python.exe app.py %*
pause
