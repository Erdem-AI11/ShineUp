# Shine Up

Shine Up is a desktop presentation editor and live presentation controller built with Python and PySide6.

## Features

- Create and edit multi-slide presentations
- Add text, shapes, images, GIFs, and video
- Arrange and group slide objects with layers
- Add per-slide music and choose playback behavior
- Preview slides and export a slide as a 1920 × 1080 PNG
- Control a live presentation across one or more displays
- Use the interface in eight languages

## Releases

Download `ShineUp-Setup-0.1.0-alpha.3-x64.exe` from the [Alpha 3 release](https://github.com/Erdem-AI11/ShineUp/releases/tag/v0.1.0-alpha.3) and follow the setup steps. The installer can add a Start menu shortcut and, if selected, a desktop shortcut.

Alpha 3 adds **Check for updates** to the Shine Up logo menu under Help. Installed builds also check in the background at startup. Updates download after confirmation, verify the installer checksum, back up open presentation tabs, and request permission before closing the app for installation. Earlier builds need this installer once to gain the updater.

The project is in alpha. GitHub also provides source-code ZIP files for each release. The installer keeps user settings and presentations in the current Windows user's local app data folder.

## Requirements

- Windows 10 or later
- Python 3.11 or later
- PySide6

## Run from source

1. Install Python 3.11 or later.
2. Open a terminal in the project folder.
3. Install the application dependency:

   ```powershell
   py -m pip install PySide6
   ```

4. Start Shine Up:

   ```powershell
   py main.py
   ```

The app creates its writable folders beside `main.py` when it starts. Keep the project folder in a location where your Windows account can write files.

## Project data

User settings, created presentations, imported media, and exports are stored beside the app and are excluded from Git. Back up your presentation files separately when needed.

## License

No license has been selected yet. Until a license is added, normal copyright applies and reuse is not automatically granted.
