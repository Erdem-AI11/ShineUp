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

Download the latest version from [GitHub Releases](https://github.com/Erdem-AI11/ShineUp/releases/latest). GitHub provides a ZIP archive of the source for each release. The source version requires Python and PySide6 as described below.

The project is in alpha. Releases are source-code snapshots and do not include a Windows installer yet.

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
