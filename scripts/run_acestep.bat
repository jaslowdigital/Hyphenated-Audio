@echo off
REM Starts ACE-Step 1.5's API server (AI Studio) from the ace-step folder that scripts\install_extras.py set up.
REM Hyphenated-Audio.bat runs this in its own minimised window; closing that window stops ACE-Step.
title ACE-Step (AI Studio) - close to stop
cd /d "%~dp0\..\ace-step" || exit /b 1
set "UV=%~dp0..\.venv\Scripts\uv.exe"
if not exist "%UV%" set "UV=uv"
set "VIRTUAL_ENV="
echo Starting ACE-Step on http://127.0.0.1:8001 - the first start downloads its models.
"%UV%" run acestep-api --host 127.0.0.1 --port 8001
