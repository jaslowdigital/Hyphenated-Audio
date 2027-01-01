"""Puts a Hyphenated-Audio icon on the desktop (Windows, Mac, Linux). Double-clicking it starts the program, or,
if it's already running, just opens it in your browser. The setup scripts run this; run it again any time:

  Windows:      .venv\\Scripts\\python.exe scripts\\create_shortcut.py
  Mac / Linux:  .venv/bin/python scripts/create_shortcut.py
"""

from __future__ import annotations

import platform
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "Hyphenated-Audio"
ICON_ICO = ROOT / "assets" / "hyphenated-audio.ico"
ICON_PNG = ROOT / "assets" / "hyphenated-audio.png"


def desktop() -> Path:
    if platform.system() == "Windows":           # follows OneDrive / moved Desktop folders
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "[Console]::OutputEncoding=[Text.Encoding]::UTF8; [Environment]::GetFolderPath('Desktop')"],
                                 capture_output=True, encoding="utf-8", errors="replace", timeout=30).stdout.strip()
            if out and Path(out).is_dir():
                return Path(out)
        except Exception:
            pass
    else:
        try:
            out = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True,
                                 timeout=10).stdout.strip()
            if out and Path(out).is_dir():
                return Path(out)
        except Exception:
            pass
    return Path.home() / "Desktop"


def _ps_quote(s: str) -> str:
    return "'" + str(s).replace("'", "''") + "'"


def windows(dest: Path) -> Path:
    lnk = dest / f"{NAME}.lnk"
    script = "; ".join([
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut(" + _ps_quote(lnk) + ")",
        "$s.TargetPath = " + _ps_quote(ROOT / "Hyphenated-Audio.bat"),
        "$s.WorkingDirectory = " + _ps_quote(ROOT),
        "$s.IconLocation = " + _ps_quote(f"{ICON_ICO},0"),
        "$s.Description = 'Start Hyphenated-Audio, or open it if it is already running'",
        "$s.WindowStyle = 7",                         # start the console window minimised
        "$s.Save()",
    ])
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                   check=True, timeout=60)
    return lnk


def mac(dest: Path) -> Path:
    cmd = dest / f"{NAME}.command"
    cmd.write_text(f'#!/usr/bin/env bash\ncd "{ROOT}"\nexec bash ./start.sh\n')
    cmd.chmod(cmd.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    try:                                          # give it the icon; plain file still works without it
        from AppKit import NSImage, NSWorkspace  # type: ignore
        NSWorkspace.sharedWorkspace().setIcon_forFile_options_(
            NSImage.alloc().initWithContentsOfFile_(str(ICON_PNG)), str(cmd), 0)
    except Exception:
        subprocess.run(["osascript", "-e",
                        f'use framework "AppKit"\n'
                        f'set img to current application\'s NSImage\'s alloc()\'s initWithContentsOfFile:"{ICON_PNG}"\n'
                        f'current application\'s NSWorkspace\'s sharedWorkspace()\'s setIcon:img '
                        f'forFile:"{cmd}" options:0'], capture_output=True, timeout=30)
    return cmd


def linux(dest: Path) -> Path:
    entry = (f"[Desktop Entry]\nType=Application\nName={NAME}\n"
             f"Comment=Start Hyphenated-Audio, or open it if it is already running\n"
             f'Exec=bash -c \'cd "{ROOT}" && ./start.sh\'\nPath={ROOT}\nIcon={ICON_PNG}\n'
             f"Terminal=true\nCategories=AudioVideo;Audio;\n")
    out = dest / f"{NAME}.desktop"
    out.write_text(entry)
    out.chmod(0o755)
    apps = Path.home() / ".local" / "share" / "applications"       # also in the app menu
    try:
        apps.mkdir(parents=True, exist_ok=True)
        (apps / f"{NAME}.desktop").write_text(entry)
    except OSError:
        pass
    subprocess.run(["gio", "set", str(out), "metadata::trusted", "true"], capture_output=True)  # GNOME
    return out


def main() -> int:
    dest = desktop()
    if not dest.is_dir():
        print(f"No desktop folder found at {dest}; shortcut not created.")
        return 1
    system = platform.system()
    try:
        made = windows(dest) if system == "Windows" else mac(dest) if system == "Darwin" else linux(dest)
    except Exception as e:
        print(f"Couldn't create the desktop shortcut: {e}")
        return 1
    print(f"Desktop shortcut created: {made}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
