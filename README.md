# Shine Up

Shine Up is a desktop presentation editor and live presentation controller built with Python and PySide6.

## Features

- Create and edit multi-slide presentations
- Add text, shapes, images, GIFs, and video
- Arrange and group slide objects with layers
- Add per-slide music and choose playback behavior
- Charts: column, bar, line, pie and donut
- Presentation themes, templates and slide layouts
- Smart alignment guides and touchpad gestures
- Export to PowerPoint and Google Slides, and import PowerPoint and PDF files
- Pens, a text highlighter, saved signatures, soft edges and shape effects
- Preview slides and export a slide as a 1920 × 1080 PNG
- Control a live presentation across one or more displays, including TVs and wireless displays
- Present with a clicker (presenter remote) and choose what each of its buttons does
- Use the interface in eight languages

## Releases

Download `ShineUp-Setup-0.2.5-beta.1-x64.exe` from the [0.2.5 Beta 1 release](https://github.com/Erdem-AI11/ShineUp/releases/tag/v0.2.5-beta.1) and run it. Shine Up's own setup window installs it, adds a Start menu shortcut and, if selected, a desktop shortcut.

0.2.5 Beta 1 brings PDF pages in at full 4K, draws slides pixel for pixel on the screen and sorts Settings into categories. 0.2.4 Beta 1 lets the phone remote control the show's music and finds its way through more networks. 0.2.3 Beta 1 installs new versions before Shine Up opens and keeps slides sharp on 4K screens. 0.2.2 Beta 1 brought a phone remote that works with or without internet, a smoother pen on big screens and smart boards, and Don't show again for one unsaved presentation. 0.2.1 Beta 1 made the arrow keys move objects in the slide editor again and keeps the show keys to Live Control. 0.2.0 Beta 1 brought tables on slides, live polls and quizzes that phones vote in by QR code, links and action buttons, a slide master, slides that move on by themselves with kiosk mode, an eyedropper in every colour window, and updates that install themselves as Shine Up opens. 0.1.7 Beta 1 brought a calmer, flatter look: a thin title bar, plain square tabs and panels, a new home screen and start-up card, and a show that sets a TV or smart board to its full resolution and sound by itself. 0.1.6 Beta 1 brought notifications with a bell at the bottom right, music in every show and a new playlist player. 0.1.5 Beta 1 brought a presenter toolbox, three erasers, turning for every object, portrait slides, a taskbar Jump List and sharp 4K shows. 0.1.4 Beta 1 makes Lock position hold for a whole selection and adds Lock all to the slide menu. 0.1.3 Beta 1 brought feedback, a Help center, the About window and size limits, and fixed installing and updating. 0.1.1 Beta 1 brought presenter remote support with key assignment, four sliding slide transitions, Shine Up's own setup window and much more faithful PowerPoint, Google Slides and PDF import. Beta 2 brought a new violet logo, PDF import as editable slides, Open with for pictures, PDF and PowerPoint files, a text highlighter, soft edges, new shapes, pens and effects, single-screen presenting and a sharper Live Control preview. Beta 1 added named presentation tabs. Alpha 4 and 5 added PowerPoint and Google Slides export and import, charts, themes, smart alignment, a more flexible Live Control and a redesigned logo menu. See [CHANGELOG.md](CHANGELOG.md) for details.

Since Alpha 3, Shine Up has **Check for updates** in the Shine Up logo menu under Help. Installed builds also check in the background at startup. Updates download after confirmation, verify the installer checksum, back up open presentation tabs, and request permission before closing the app for installation. Earlier builds need this installer once to gain the updater.

The project is in beta. GitHub also provides source-code ZIP files for each release. The installer keeps user settings and presentations in the current Windows user's local app data folder.

## Requirements

- Windows 10 or later
- Python 3.11 or later
- PySide6 and python-pptx (see `requirements.txt`)

## Run from source

1. Install Python 3.11 or later.
2. Open a terminal in the project folder.
3. Install the application dependencies:

   ```powershell
   py -m pip install -r requirements.txt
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
