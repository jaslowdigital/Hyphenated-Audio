@echo off
cd /d "%~dp0"
title StemForge
if not exist .venv\Scripts\python.exe (
  echo First time? Running setup...
  call scripts\setup_windows.bat
)
echo Starting StemForge - your browser will open. Close this window to stop it.
.venv\Scripts\python.exe app.py %*
pause
