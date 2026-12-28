"""Puts Shine Up in Windows' "Open with" list for pictures (JPEG, PNG, GIF), PDF and PowerPoint files,
and opens its own files (.shineup) with a double click.

Only the current user's part of the registry is touched (HKEY_CURRENT_USER\\Software\\Classes), so
no administrator rights are needed and Windows' own default apps stay as they are: Shine Up is
offered as a choice, it does not take the files over. Each kind has its own file icon (a page with
the Shine Up mark); Windows shows it once Shine Up is chosen as the app that always opens that kind."""
import os
import sys
from pathlib import Path

APP_NAME = "Shine Up"
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".gif")
DOCUMENT_SUFFIXES = (".pdf", ".pptx")
OWN_SUFFIX = ".shineup"
OPEN_SUFFIXES = IMAGE_SUFFIXES + DOCUMENT_SUFFIXES + (OWN_SUFFIX,)
# ProgID: (description, icon file, suffixes)
KINDS = {
    "ShineUp.Image": ("Shine Up picture", "ShineUp-file.ico", IMAGE_SUFFIXES),
    "ShineUp.PDF": ("PDF document", "ShineUp-pdf.ico", (".pdf",)),
    "ShineUp.Presentation": ("PowerPoint presentation", "ShineUp-pptx.ico", (".pptx",)),
    "ShineUp.Deck": ("Shine Up presentation", "ShineUp-file.ico", (OWN_SUFFIX,)),
}
PROG_ID = "ShineUp.Image"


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


def asset_dir():
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "assets"


def icon_path():
    return asset_dir() / "ShineUp.ico"


def wanted_values():
    """Registry values (key path, value name, data) under Software\\Classes."""
    command = launch_command()
    values = []
    for prog_id, (description, icon, suffixes) in KINDS.items():
        values += [
            (prog_id, "", description),
            (prog_id + r"\DefaultIcon", "", f'"{asset_dir() / icon}",0'),
            (prog_id + r"\Application", "ApplicationName", APP_NAME),
            (prog_id + r"\Application", "ApplicationIcon", f'"{icon_path()}",0'),
            (prog_id + r"\shell\open", "FriendlyAppName", APP_NAME),
            (prog_id + r"\shell\open\command", "", command),
        ]
        for suffix in suffixes:
            values.append((suffix + r"\OpenWithProgids", prog_id, ""))
            if suffix == OWN_SUFFIX:
                values.append((suffix, "", prog_id))        # nobody else's kind: a double click opens it here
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
    """Files Shine Up can open named on the command line (Windows passes the chosen file)."""
    found = []
    for argument in arguments:
        path = Path(argument)
        if path.suffix.lower() in OPEN_SUFFIXES and path.is_file():
            found.append(str(path.resolve()))
    return found
