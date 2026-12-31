; Windows installer for Hyphenated Music Studio. Built by .github/workflows/studio-installer.yml, which puts the
; program files and uv.exe in dist\app first.
#ifndef Version
  #define Version "1.1.0"
#endif
#define Name "Hyphenated Music Studio"

[Setup]
AppId={{6E0B7B0C-5C0E-4C39-9C0B-0D5B5D0A7E61}
AppName={#Name}
AppVersion={#Version}
AppPublisher=Hyphenated Studios
DefaultDirName={localappdata}\Programs\{#Name}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=Hyphenated-Music-Studio-Setup
SetupIconFile=..\assets\hyphenated-audio.ico
UninstallDisplayIcon={app}\assets\hyphenated-audio.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "..\dist\app\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[InstallDelete]
; an update may bring new libraries: set up again on the next start
Type: files; Name: "{app}\.studio-ready"

[Icons]
Name: "{autodesktop}\{#Name}"; Filename: "{app}\{#Name}.bat"; WorkingDir: "{app}"; IconFilename: "{app}\assets\hyphenated-audio.ico"; Flags: runminimized
Name: "{autoprograms}\{#Name} Online"; Filename: "{app}\{#Name} Online.bat"; WorkingDir: "{app}"; IconFilename: "{app}\assets\hyphenated-audio.ico"
Name: "{autoprograms}\{#Name}"; Filename: "{app}\{#Name}.bat"; WorkingDir: "{app}"; IconFilename: "{app}\assets\hyphenated-audio.ico"; Flags: runminimized

[Run]
Filename: "{app}\{#Name}.bat"; WorkingDir: "{app}"; Description: "Set up and open {#Name}"; Flags: postinstall nowait skipifsilent shellexec

[UninstallDelete]
; Songs, voices, styles and settings are in the Music folder and are never touched. Engines: see [Code].
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\stemforge"
Type: files; Name: "{app}\.studio-ready"

[Code]
{ The engines are tens of gigabytes: keep them unless you say otherwise, so installing again doesn't download them again. }
procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if (Step = usPostUninstall) and DirExists(ExpandConstant('{app}\engines')) then
    if SuppressibleMsgBox('Also delete the downloaded engines? Choose No if you will install Hyphenated Music Studio again: then they don''t have to be downloaded again.',
                          mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
    begin
      DelTree(ExpandConstant('{app}\engines'), True, True, True);
      DelTree(ExpandConstant('{app}\models'), True, True, True);
      RemoveDir(ExpandConstant('{app}'));
    end;
end;
