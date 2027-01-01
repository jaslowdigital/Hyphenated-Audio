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
echo  ==== Full system ====
echo  The full install adds everything: AI Studio (ACE-Step), full drum MIDI (drum2midi), stem splitting,
echo  Deshimmer, SpecTTTra, Music Forensics, and the AI Detector and voice-check models.
echo  It downloads about 20 GB and takes 30-60 minutes. An NVIDIA graphics card makes it much faster to use.
echo  Some models it downloads are licensed for NON-COMMERCIAL use only (the summary at the end says which).
echo.
set "FULL=y"
set /p FULL=" Install everything? (Y/n): "
if /i "!FULL!"=="n" goto basic

where git >nul 2>nul
if errorlevel 1 (
  echo  Installing Git, which the full install needs ...
  winget install --id Git.Git -e --accept-source-agreements --accept-package-agreements
  set "PATH=!PATH!;!ProgramFiles!\Git\cmd"
)
python scripts\install_extras.py
goto done

:basic
set /p SEP=" Install stem splitting for full songs? Large download (y/n): "
if /i "%SEP%"=="y" (
  set /p GPU=" Do you have an NVIDIA graphics card? (y/n): "
  if /i "!GPU!"=="y" ( python scripts\install_extras.py --only torch separation ) else ( pip install -r requirements-separation.txt )
)
echo  Add the rest any time with:  .venv\Scripts\python.exe scripts\install_extras.py

:done
echo.
.venv\Scripts\python.exe scripts\create_shortcut.py && type nul > .shortcut-made
echo  Setup finished. Double-click the Hyphenated-Audio icon on your desktop (or "Hyphenated-Audio.bat") to start. It starts AI Studio's ACE-Step too,
echo  when it's installed.
pause
