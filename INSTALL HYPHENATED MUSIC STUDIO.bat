@echo off
REM Double-click this after downloading and unzipping the repository. It copies the program to its own folder, puts an
REM icon on the desktop and opens it. Running it again updates the program, or only opens it when nothing is new.
REM Songs and engines are kept.
setlocal
title Install Hyphenated Music Studio
set "FROM=%~dp0"
set "APP=%LOCALAPPDATA%\Programs\Hyphenated Music Studio"
if not exist "%FROM%scripts\setup_studio.bat" goto zipped

REM the same version is already there: nothing to install
if not exist "%APP%\.studio-ready" goto new
for %%D in (assets stemforge) do call :same "%%D" || goto new
for %%F in (requirements.txt music_studio.py scripts\install_extras.py scripts\setup_studio.bat "Hyphenated Music Studio.bat" "Hyphenated Music Studio Online.bat") do (
  fc /b "%FROM%%%~F" "%APP%\%%~F" >nul 2>nul || goto new
)
echo.
echo  Hyphenated Music Studio is already installed. Opening it now.
echo  You don't need this file: use the Hyphenated Music Studio icon on your desktop.
echo.
call :icons
start "Hyphenated Music Studio" /min "%APP%\Hyphenated Music Studio.bat"
exit /b 0

:new
curl.exe -s -m 3 http://127.0.0.1:7870/api/state 2>nul | findstr /c:"Hyphenated Music Studio" >nul && goto open

echo.
echo  Installing Hyphenated Music Studio. Keep this window open.
echo.
if not exist "%APP%" mkdir "%APP%" || goto failed
for %%D in (assets stemforge) do (
  robocopy "%FROM%%%D" "%APP%\%%D" /MIR /XD __pycache__ /NFL /NDL /NJH /NJS /NP >nul
  if errorlevel 8 goto failed
)
robocopy "%FROM%scripts" "%APP%\scripts" install_extras.py setup_studio.bat /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto failed
robocopy "%FROM%hosting" "%APP%\hosting" OWN-PC.md /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto failed
for %%F in ("LICENSE" "THIRD-PARTY-LICENSES.md" "requirements.txt" "music_studio.py" "Hyphenated Music Studio.bat" "Hyphenated Music Studio Online.bat") do (
  copy /y "%FROM%%%~F" "%APP%\" >nul || goto failed
)
del "%APP%\.studio-ready" 2>nul

call "%APP%\scripts\setup_studio.bat" || exit /b 1

call :icons

echo.
echo  Installed. Hyphenated Music Studio is opening now.
echo  From now on, use the Hyphenated Music Studio icon on your desktop.
echo  You can delete the folder you downloaded.
echo.
start "Hyphenated Music Studio" /min "%APP%\Hyphenated Music Studio.bat"
pause
exit /b 0

:same
robocopy "%FROM%%~1" "%APP%\%~1" /E /L /XD __pycache__ /NFL /NDL /NJH /NJS /NP >nul
REM 2 only means the installed folder has something more
set /a "CHANGED=%errorlevel% & 29"
if %CHANGED%==0 exit /b 0
exit /b 1

:icons
powershell -NoProfile -ExecutionPolicy Bypass -Command "$a=$env:APP; $w=New-Object -ComObject WScript.Shell; $p=[Environment]::GetFolderPath('Programs'); foreach ($x in @(@([Environment]::GetFolderPath('Desktop'),'Hyphenated Music Studio',7),@($p,'Hyphenated Music Studio',7),@($p,'Hyphenated Music Studio Online',1))) { $s=$w.CreateShortcut($x[0]+'\'+$x[1]+'.lnk'); $s.TargetPath=$a+'\'+$x[1]+'.bat'; $s.WorkingDirectory=$a; $s.IconLocation=$a+'\assets\hyphenated-audio.ico,0'; $s.WindowStyle=$x[2]; $s.Save() }"
if errorlevel 1 echo  The desktop icon couldn't be made. Open the program from "%APP%" instead.
exit /b 0

:zipped
echo.
echo  Unzip the download first: right-click the ZIP file, choose "Extract All",
echo  then open this file again from the new folder.
echo.
pause
exit /b 1

:open
echo.
echo  Hyphenated Music Studio is open. Close it with Quit in its menu, then open this file again.
echo.
pause
exit /b 1

:failed
echo.
echo  The program files couldn't be copied. If Hyphenated Music Studio is open, close it with Quit
echo  in its menu, then open this file again.
echo.
pause
exit /b 1
