@echo off
setlocal
cd /d "%~dp0"
title Install drum2midi for Hyphenated-Audio

REM drum2midi (https://github.com/miraer/drum2midi) turns drum stems into a full General MIDI kit.
REM It gets its own folder and its own Python environment; Hyphenated-Audio finds it in .\drum2midi.

echo.
echo  ==== drum2midi for Hyphenated-Audio ====
echo.
echo  drum2midi's code is MIT licensed, but the drum models it downloads (ADTOF and others)
echo  are licensed for NON-COMMERCIAL use only. Read its THIRD-PARTY-NOTICES.md for details.
echo  It needs about 3 GB of disk space, and Python 3.10 to 3.13 (3.12 is best).
echo.
set /p OK= Install it? (y/n):
if /i not "%OK%"=="y" exit /b 0

where git >nul 2>nul
if errorlevel 1 (
  echo  Git is needed. Install it with:  winget install Git.Git   then run this file again.
  pause
  exit /b 1
)

if not exist "drum2midi\drum2midi.py" (
  git clone --depth 1 https://github.com/miraer/drum2midi.git drum2midi
  if errorlevel 1 (
    echo Download failed. Check your internet connection and try again.
    pause
    exit /b 1
  )
)

cd drum2midi
if not exist ".venv\Scripts\python.exe" (
  set "PY="
  py -3.12 -c "import sys" >nul 2>nul && set "PY=py -3.12"
  if not defined PY py -3.11 -c "import sys" >nul 2>nul && set "PY=py -3.11"
  if not defined PY py -3.13 -c "import sys" >nul 2>nul && set "PY=py -3.13"
  if not defined PY set "PY=python"
  call %%PY%% -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo Couldn't create a Python environment. Install Python 3.12 from python.org and try again.
  pause
  exit /b 1
)

REM --no-render: Hyphenated-Audio doesn't need drum2midi's playback tools (FluidSynth + soundfont).
.venv\Scripts\python.exe setup_env.py --no-render
if errorlevel 1 (
  echo.
  echo drum2midi's setup reported a problem. See the messages above, or its README.
  pause
  exit /b 1
)

echo.
echo  drum2midi is installed. Hyphenated-Audio will use it for drum stems (MIDI options: "Auto").
echo  NVIDIA GPU? Install a CUDA build of torch into drum2midi\.venv for much faster conversion:
echo  see "NVIDIA" in drum2midi's README.
echo.
pause
