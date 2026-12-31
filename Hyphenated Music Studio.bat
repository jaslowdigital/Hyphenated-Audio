@echo off
cd /d "%~dp0"
title Hyphenated Music Studio
REM WinGet\Links is where FFmpeg lands. Windows only adds it to programs started after a sign-in.
set "PATH=%~dp0tools;%PATH%;%LOCALAPPDATA%\Microsoft\WinGet\Links"
if not exist .studio-ready (
  call scripts\setup_studio.bat || exit /b 1
)
.venv\Scripts\python.exe music_studio.py %*
if errorlevel 1 pause
