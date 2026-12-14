@echo off
setlocal
cd /d "%~dp0"
title ACE-Step for Hyphenated-Audio

REM ACE-Step 1.5 (https://github.com/ACE-Music/ACE-Step-1.5, MIT) powers Hyphenated-Audio's AI Studio.
REM First run: downloads it into the "ace-step" folder. Every run: starts its API server on port 8001.
REM Its own start script installs what it needs (uv, Python packages) and downloads models on first use.

if not exist "ace-step\start_api_server.bat" (
  where git >nul 2>nul
  if errorlevel 1 (
    echo.
    echo  Git is needed to download ACE-Step. Install it with:  winget install Git.Git
    echo  then run this file again.
    echo  Or download ACE-Step's Windows package from its GitHub page and unzip it into a folder
    echo  called "ace-step" next to this file.
    echo.
    pause
    exit /b 1
  )
  echo Downloading ACE-Step 1.5 into "%~dp0ace-step" ...
  git clone --depth 1 https://github.com/ACE-Music/ACE-Step-1.5.git ace-step
  if errorlevel 1 (
    echo Download failed. Check your internet connection and try again.
    pause
    exit /b 1
  )
)

echo.
echo Starting ACE-Step. Leave this window open while you use AI Studio in Hyphenated-Audio.
echo The first start installs packages and downloads models: this can take a while.
echo.
cd ace-step
call start_api_server.bat
pause
