# Shine Up 0.1.3-beta.1

Download **ShineUp-Setup-0.1.3-beta.1-x64.exe** from the assets below. If you already run Shine Up, it offers this update the next time it starts, or open **Help → Check for updates** in the Shine Up logo menu. Your settings and presentations stay where they are.

This release fixes installing and updating. If the update to 0.1.1 beta 1 did not install for you, or your browser or antivirus reported the downloaded file, this version solves it.

## Installing and updating

- The installer is a standard Windows (Inno Setup) installer again. Browsers and antivirus programs recognise it instead of taking it for a threat; Shine Up's violet setup window still opens from inside it.
- Every installer is now installed automatically on a clean Windows machine (silently, as an update and by double-click) before it is published.
- The program files carry their maker, product name and version, shown under Properties → Details.
- Updates from inside Shine Up retry a dropped download up to three times and clear old downloads.
- Answering **No** in the Windows permission prompt no longer reports a failed update.
- If Windows Security or an antivirus program stops the downloaded update, Shine Up says so and offers the download page on GitHub instead of a general error.

## New: feedback

- Rate us and help us improve with a comment: open **Help → Send feedback** in the Shine Up logo menu, pick a face from 😞 to 😍 and write a few words. The same form is on the website.

## Also new

- **About Shine Up**: a new window under **Help** in the logo menu shows the version, your system and who makes Shine Up, with a button that copies these details for a problem report.
- **Help center**: open **Help** in the logo menu (Ctrl+H) for step-by-step guides, every shortcut and answers to common problems, with search.
- **Importing** PowerPoint, Google Slides and PDF files shows a clear choice for PDF pages and a new loading window with progress and Cancel.
- **Size limits** keep very large files from freezing Shine Up: a presentation holds up to 200 slides (a longer PowerPoint or PDF can come in with its first 200), files to import can be up to 200 MB, and pictures up to 50 MB and 50 megapixels.
- **Fonts**: the font list now offers 21 well-chosen fonts instead of every font on the computer.
- Sharper logo in the title bar and the menu, and sharper text in the setup window on 125 % and 150 % screens.
- An empty strip that could stay at the bottom of the window is gone.
- A new installation follows the Windows light or dark setting, and no light strip stays beside the left bar after switching to the dark theme.

## Also since 0.1.1

Presenter remote support with key assignment, four sliding slide transitions, Shine Up's own setup window and much more faithful PowerPoint, Google Slides and PDF import. See [CHANGELOG.md](https://github.com/Erdem-AI11/ShineUp/blob/main/CHANGELOG.md).
