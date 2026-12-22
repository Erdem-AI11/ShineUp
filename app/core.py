"""Paths, constants, UI language tables and small shared helpers."""
import os
import sys
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator, Qt
from PySide6.QtWidgets import QApplication, QMenu

from updater import VERSION


# The installed app reads its bundled files (assets) from the PyInstaller folder and keeps
# the user's settings and presentations in their own app-data folder, since Program Files
# is read-only. Run from source, everything stays beside main.py.
APP_DIR = (
    Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent.parent
)
USER_DATA_DIR = (
    Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ShineUp"
    if getattr(sys, "frozen", False)
    else APP_DIR
)
IMAGE_DIR = USER_DATA_DIR / "assets" / "images"
PROJECTS_DIR = USER_DATA_DIR / "projects"
MEDIA_DIR = USER_DATA_DIR / "assets" / "media"
SETTINGS_FILE = USER_DATA_DIR / "settings.json"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".jfif", ".webp", ".bmp"}


LANGUAGE_NAMES = {
    "tr": "Türkçe", "en": "English", "de": "Deutsch", "fr": "Français",
    "es": "Español", "it": "Italiano", "pt_BR": "Português (Brasil)", "nl": "Nederlands",
}
LANGUAGE_COLUMNS = ("en", "tr", "de", "fr", "es", "it", "pt_BR", "nl")
LANGUAGE_TABLE = {}
for _line in (APP_DIR / "assets" / "ui_languages.tsv").read_text(encoding="utf-8-sig").splitlines():
    if _line:
        _key, *_translations = _line.split("\t")
        LANGUAGE_TABLE[_key] = (_key, *_translations)

_language_column = 0
_qt_translator = None


def saved_language():
    """The language chosen in Settings, read before the window loads them (for the start-up card)."""
    import json
    try:
        stored = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return str(stored.get("language", "tr")) if isinstance(stored, dict) else "tr"
    except (OSError, ValueError, TypeError):
        return "tr"


def set_ui_language(code):
    global _language_column, _qt_translator
    code = code if code in LANGUAGE_NAMES else "tr"
    column = LANGUAGE_COLUMNS.index(code)
    app = QApplication.instance()
    if getattr(app, "_shine_language", None) == code:
        return
    app._shine_language = code
    _language_column = column
    QLocale.setDefault(QLocale(code))
    if _qt_translator:
        app.removeTranslator(_qt_translator)
        _qt_translator.deleteLater()
    _qt_translator = QTranslator(app)
    folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if _qt_translator.load("qtbase_" + code, folder):
        app.installTranslator(_qt_translator)


class UiMessage(str):
    def __new__(cls, key, values):
        text = cls.format_message(key, values)
        obj = super().__new__(cls, text)
        obj.key, obj.values = key, values
        return obj

    @staticmethod
    def format_message(key, values):
        row = LANGUAGE_TABLE.get(key)
        pattern = row[_language_column] if row else key
        if "|" in key and pattern == key:
            # "Animation|Split": a word that reads differently in another place; English shows "Split".
            pattern = key.split("|", 1)[1]
        if not values:
            return pattern
        return pattern.format(*(v.render() if isinstance(v, UiMessage) else v for v in values))

    def render(self):
        return self.format_message(self.key, self.values)


def msg(key, *values):
    return UiMessage(key, values)


def write_text_atomic(path, text, encoding="utf-8"):
    """Write a whole file so a crash mid-write never leaves it truncated."""
    from PySide6.QtCore import QSaveFile, QIODevice
    data = text.encode(encoding)
    output = QSaveFile(str(path))
    if not output.open(QIODevice.OpenModeFlag.WriteOnly) or output.write(data) != len(data) or not output.commit():
        raise OSError(f"{path}: {output.errorString()}")


def set_caption(widget, setter, value):
    bindings = getattr(widget, "_ui_captions", None)
    if isinstance(value, UiMessage):
        if bindings is None:
            bindings = widget._ui_captions = {}
        bindings[setter] = value
        value = value.render()
    elif bindings:
        bindings.pop(setter, None)
    getattr(widget, setter)(value)


def localized_widget(factory, value, *args):
    widget = factory(value, *args)
    if isinstance(value, UiMessage):
        set_caption(widget, "setText", value)
    return widget


def menu_caption(menu, method, value, *args):
    item = getattr(menu, method)(value, *args)
    set_caption(item, "setTitle" if method == "addMenu" else "setText", value)
    return item


def presentation_menu(parent):
    """A menu in the logo menu's look: a rounded card, a soft sky tint under the pointed item. Its corners are
    see-through and it asks for no shadow of its own (Windows draws that as a square box round a round card)."""
    menu = QMenu(parent)
    menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    menu.setWindowFlags(menu.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
    def match_surface():
        light = getattr(parent.window(), "_theme_is_light", False)
        surface, ink, edge, hover, muted, rule, face = (
            ("#ffffff","#1f2329","#d4dae2","rgba(31,155,224,28)","#8a919b","rgba(28,48,80,24)","#1f2329") if light else
            ("#1d2026","#eceef2","#3a3f48","rgba(92,194,242,34)","#858c96","rgba(255,255,255,20)","#eceef2")
        )
        menu.setStyleSheet(f"QMenu {{background:{surface};color:{ink};border:1px solid {edge};border-radius:12px;padding:6px;"
                           "font-family:'Segoe UI Variable Text','Segoe UI';font-size:13px;}"
                           "QMenu::item {padding:7px 24px 7px 14px;border-radius:7px;background:transparent;}"
                           f"QMenu::item:selected {{background:{hover};color:{face};}} QMenu::item:disabled {{color:{muted};}}"
                           f"QMenu::separator {{height:1px;background:{rule};margin:5px 10px;}}"
                           "QMenu::icon {padding-left:8px;} QMenu::right-arrow {width:10px;height:10px;margin-right:8px;}")
    menu.aboutToShow.connect(match_surface)
    return menu


def add_choice(combo, key, value):
    combo.addItem(msg(key), value)
    combo.setItemData(combo.count() - 1, key, Qt.ItemDataRole.UserRole + 1)


RELEASE = VERSION


# Every entrance and its English name (PowerPoint's, where PowerPoint has one): see app/animations.py.
from app.animations import ENTRANCE_NAMES as SHAPE_EFFECTS  # noqa: E402


SHAPES = {"rectangle":"▭", "square":"□", "ellipse":"⬭", "circle":"○",
          "triangle":"△", "right triangle":"◺", "diamond":"◇", "parallelogram":"▱",
          "trapezoid":"⏢", "pentagon":"⬠", "hexagon":"⬡", "octagon":"⯃",
          "star":"☆", "sparkle":"✦", "burst":"✺", "heart":"♡",
          "cloud":"☁", "speech bubble":"💬", "lightning":"⚡", "moon":"☾",
          "arrow":"➜", "chevron":"❯", "plus":"✚", "ring":"◎"}
# Shapes that start out as wide as they are tall.
SQUARE_SHAPES = {"circle", "square", "pentagon", "hexagon", "octagon", "sparkle", "burst", "heart", "plus", "ring"}
LINES = {"straight":"╱", "elbow":"┐", "curve":"∿", "arrow line":"↗", "double arrow":"↔"}
PENS = {"pen":"✎", "pencil":"✏", "brush":"✒", "marker":"▮", "calligraphy":"✑", "signature":"✍", "highlighter":"▰", "text highlight":"ab", "eraser":"◇"}
DASHES = {"Solid":Qt.PenStyle.SolidLine, "Dashed":Qt.PenStyle.DashLine, "Dotted":Qt.PenStyle.DotLine}


VIDEO_SUFFIXES = {".mp4",".m4v",".mov",".webm",".mkv",".avi",".wmv"}
MOTION_SUFFIXES = VIDEO_SUFFIXES | {".gif"}


LIVE_TAB = "__live_control__"
UPDATE_TAB = "__update__"
