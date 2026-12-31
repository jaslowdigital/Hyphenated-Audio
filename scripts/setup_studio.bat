@echo off
REM First start of Hyphenated Music Studio: its own Python and libraries. Nothing is installed system-wide except
REM FFmpeg. The song engine is a separate download, started from the program's window.
setlocal
cd /d "%~dp0\.."
set "PATH=%CD%\tools;%PATH%"
echo.
echo  Setting up Hyphenated Music Studio. This takes a few minutes and only happens once.
echo.
where uv >nul 2>nul
if errorlevel 1 (
  winget install --id astral-sh.uv -e --accept-source-agreements --accept-package-agreements
  set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%PATH%"
)
where uv >nul 2>nul
if errorlevel 1 goto nouv
if not exist .venv\Scripts\python.exe uv venv --seed --python 3.11 .venv || goto failed
uv pip install --python .venv\Scripts\python.exe -r requirements.txt || goto failed
uv pip install --python .venv\Scripts\python.exe --no-deps basic-pitch || goto failed
set "PATH=%PATH%;%LOCALAPPDATA%\Microsoft\WinGet\Links"
where ffmpeg >nul 2>nul
if errorlevel 1 winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
type nul > .studio-ready
exit /b 0

:nouv
echo  Couldn't find uv, which sets up Python. Install it from https://docs.astral.sh/uv/ and start again.
pause
exit /b 1

:failed
echo.
echo  Setup didn't finish. Check your internet connection, then start Hyphenated Music Studio again.
pause
exit /b 1
