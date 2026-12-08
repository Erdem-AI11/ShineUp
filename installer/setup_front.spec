# PyInstaller spec for Shine Up's own setup window (installer/setup_front.py).
#
# Built as a small folder (onedir), not a single self-extracting exe: the release installer is
# a plain Inno Setup exe that carries this folder, unpacks it into its temporary folder and runs
# it. Single-file PyInstaller programs are often mistaken for malware by antivirus programs.
#
# Build from the repository root once installer/payload/payload.json exists:
#   pyinstaller --noconfirm --clean installer/setup_front.spec
# Output: dist/ShineUpSetup/ShineUpSetup.exe and its _internal folder.
import json
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, os.pardir))
PAYLOAD = os.path.join(ROOT, "installer", "payload")
VERSION = json.load(open(os.path.join(PAYLOAD, "payload.json"), encoding="utf-8-sig"))["version"]
VERSION_FILE = os.path.join(PAYLOAD, "version_info.txt")

a = Analysis(
    [os.path.join(ROOT, "installer", "setup_front.py")],
    datas=[(PAYLOAD, "payload")],
    excludes=["PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf", "PySide6.QtOpenGL",
              "PySide6.QtSvg", "ssl", "_ssl", "sqlite3", "unittest", "pydoc", "tkinter"],
)

# The window needs only Qt's core, painting and widgets: leave out the software OpenGL, QML,
# PDF and network libraries plugins would otherwise pull in (about half the size).
UNNEEDED = ("opengl32sw", "qt6quick", "qt6qml", "qt6pdf", "qt6network", "qt6opengl", "qt6svg", "qt6virtualkeyboard",
            "libcrypto", "libssl", "qpdf", "qtiff", "qwebp", "qicns", "qtga", "qwbmp", "qsvg", "qdirect2d",
            "qminimal", "translations", "qt6dbus", "tcl", "tk86", "_tkinter")
# A test build (SHINEUP_SETUP_TEST=1) keeps Qt's offscreen platform, so the window can be
# checked without a screen.
if os.environ.get("SHINEUP_SETUP_TEST") != "1":
    UNNEEDED += ("qoffscreen",)


def keep(entry):
    name = entry[0].lower().replace("\\", "/")
    return not any(part in name for part in UNNEEDED)


a.binaries = [b for b in a.binaries if keep(b)]
a.datas = [d for d in a.datas if keep(d) or d[0].startswith("payload")]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="ShineUpSetup",
    icon=os.path.join(ROOT, "assets", "ShineUp.ico"),
    console=False,
    upx=False,
    version=VERSION_FILE if os.path.exists(VERSION_FILE) else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="ShineUpSetup", upx=False)
