@echo off
cd /d "%~dp0"
title Hyphenated Music Studio
set "PATH=%~dp0tools;%PATH%"
if not exist .studio-ready (
  call scripts\setup_studio.bat || exit /b 1
)
.venv\Scripts\python.exe music_studio.py %*
if errorlevel 1 pause
