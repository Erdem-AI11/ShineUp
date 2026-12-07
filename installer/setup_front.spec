# PyInstaller spec for Shine Up's own setup window (installer/setup_front.py).
# Build from the repository root after the inner Inno Setup installer and installer/payload/
# exist:  pyinstaller --noconfirm --clean installer/setup_front.spec
# The output name follows the release: dist/ShineUp-Setup-<version>-x64.exe.
import json
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, os.pardir))
PAYLOAD = os.path.join(ROOT, "installer", "payload")
VERSION = json.load(open(os.path.join(PAYLOAD, "payload.json"), encoding="utf-8-sig"))["version"]

a = Analysis(
    [os.path.join(ROOT, "installer", "setup_front.py")],
    datas=[(PAYLOAD, "payload")],
    excludes=["PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf", "PySide6.QtOpenGL",
              "PySide6.QtSvg", "ssl", "_ssl", "sqlite3", "unittest", "pydoc"],
)

# The window needs only Qt's core, painting and widgets: leave out the software OpenGL, QML,
# PDF and network libraries plugins would otherwise pull in (about half the size).
UNNEEDED = ("opengl32sw", "qt6quick", "qt6qml", "qt6pdf", "qt6network", "qt6opengl", "qt6svg", "qt6virtualkeyboard",
            "libcrypto", "libssl", "qpdf", "qtiff", "qwebp", "qicns", "qtga", "qwbmp", "qsvg", "qdirect2d",
            "qminimal", "translations", "qt6dbus")
# A test build (SHINEUP_SETUP_TEST=1) runs without asking for admin rights and keeps Qt's
# offscreen platform, so the window can be checked without a screen.
TEST = os.environ.get("SHINEUP_SETUP_TEST") == "1"
if not TEST:
    UNNEEDED += ("qoffscreen",)


def keep(entry):
    name = entry[0].lower().replace("\\", "/")
    return not any(part in name for part in UNNEEDED)


a.binaries = [b for b in a.binaries if keep(b)]
a.datas = [d for d in a.datas if keep(d) or d[0].startswith("payload")]
pyz = PYZ(a.pure)
splash = Splash(os.path.join(ROOT, "installer", "splash.png"), binaries=a.binaries, datas=a.datas,
                text_pos=None, always_on_top=True)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, splash, splash.binaries,
    name=f"ShineUp-Setup-{VERSION}-x64",
    icon=os.path.join(ROOT, "assets", "ShineUp.ico"),
    console=False,
    uac_admin=not TEST,
    upx=False,
    version=None,
)
