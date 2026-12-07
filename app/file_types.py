"""Puts Shine Up in Windows' "Open with" list for pictures (JPEG, PNG, GIF).

Only the current user's part of the registry is touched (HKEY_CURRENT_USER\\Software\\Classes), so
no administrator rights are needed and Windows' own default apps stay as they are: Shine Up is
offered as a choice, it does not take the files over."""
import os
import sys
from pathlib import Path

PROG_ID = "ShineUp.Image"
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".gif")
APP_NAME = "Shine Up"


def launch_command():
    """The command Windows runs with the chosen file in place of %1."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" "%1"'
    python = Path(sys.executable)
    windowed = python.with_name("pythonw.exe")
    if windowed.exists():
        python = windowed
    script = Path(__file__).resolve().parent.parent / "main.py"
    return f'"{python}" "{script}" "%1"'


def icon_path():
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "assets" / "ShineUp.ico"


def wanted_values():
    """Registry values (key path, value name, data) under Software\\Classes."""
    command = launch_command()
    values = [
        (PROG_ID, "", "Shine Up picture"),
        (PROG_ID + r"\DefaultIcon", "", f'"{icon_path()}",0'),
        (PROG_ID + r"\Application", "ApplicationName", APP_NAME),
        (PROG_ID + r"\shell\open", "FriendlyAppName", APP_NAME),
        (PROG_ID + r"\shell\open\command", "", command),
    ]
    for suffix in IMAGE_SUFFIXES:
        values.append((suffix + r"\OpenWithProgids", PROG_ID, ""))
    return values


def register_open_with(winreg=None, root=r"Software\Classes"):
    """Adds or refreshes the entries. Returns True when something changed."""
    if sys.platform != "win32" and winreg is None:
        return False
    if os.environ.get("SHINEUP_NO_FILE_TYPES") or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return False
    if winreg is None:
        import winreg
    changed = False
    for key_path, name, data in wanted_values():
        full = root + "\\" + key_path
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, full) as key:
                current, _ = winreg.QueryValueEx(key, name)
            if current == data:
                continue
        except OSError:
            pass
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, full) as key:
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, data)
            changed = True
        except OSError:
            return changed
    if changed and sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)  # SHCNE_ASSOCCHANGED
        except Exception:
            pass
    return changed


def opened_files(arguments):
    """Pictures named on the command line (Windows passes the chosen file as an argument)."""
    found = []
    for argument in arguments:
        path = Path(argument)
        if path.suffix.lower() in IMAGE_SUFFIXES and path.is_file():
            found.append(str(path.resolve()))
    return found
