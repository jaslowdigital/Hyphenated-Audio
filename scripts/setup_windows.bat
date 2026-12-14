@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0\.."
title Hyphenated-Audio setup

echo.
echo  ==== Hyphenated-Audio setup ====
echo.

where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo  Python was not found. Install Python 3.11 from https://www.python.org/downloads/
  echo  and tick "Add python.exe to PATH" during install. Then run this file again.
  pause & exit /b 1
)

where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo  ffmpeg not found - installing it with winget. If this fails, install it from https://www.gyan.dev/ffmpeg/builds/
  winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
)

if not exist .venv (
  echo  Creating a private Python environment in .venv ...
  %PY% -m venv .venv || (echo  Could not create .venv & pause & exit /b 1)
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt || (echo  Install failed. & pause & exit /b 1)
pip install --no-deps basic-pitch

echo.
set /p SEP=" Install stem splitting for full songs? Large download (y/n): "
if /i "%SEP%"=="y" (
  set /p GPU=" Do you have an NVIDIA graphics card? (y/n): "
  if /i "!GPU!"=="y" ( pip install "audio-separator[gpu]" ) else ( pip install -r requirements-separation.txt )
)

echo.
echo  Setup finished. Double-click "Hyphenated-Audio.bat" to start.
echo  Optional: for AI Studio, double-click "Start ACE-Step.bat" (needs an NVIDIA GPU, large download).
pause
