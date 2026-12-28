"""Paths, constants, UI language tables and small shared helpers."""
import os
import sys
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator, Qt
from PySide6.QtWidgets import QApplication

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
    "az": "Azərbaycanca", "ru": "Русский", "pl": "Polski", "id": "Bahasa Indonesia",
}
LANGUAGE_COLUMNS = ("en", "tr", "de", "fr", "es", "it", "pt_BR", "nl", "az", "ru", "pl", "id")
LANGUAGE_TABLE = {}
for _line in (APP_DIR / "assets" / "ui_languages.tsv").read_text(encoding="utf-8-sig").splitlines():
    if _line:
        _key, *_translations = _line.split("\t")
        LANGUAGE_TABLE[_key] = (_key, *_translations)

_language_column = 0
_qt_translator = _key_names = None


# Faces without the letter ə, and the one that lends it. Windows would pick one of another kind.
SCHWA_FACES = {"Georgia": "Cambria", "Constantia": "Cambria", "Book Antiqua": "Palatino Linotype", "Impact": "Segoe UI Black"}


# Qt's own buttons and text menus, for the languages Qt has no translation of.
_QT_KEYS = ("OK", "Save", "Save All", "Open", "&Yes", "Yes to &All", "&No", "N&o to All", "Abort", "Retry", "Ignore",
            "Close", "Cancel", "Discard", "Help", "Apply", "Reset", "Restore Defaults",
            "&Undo", "&Redo", "Cu&t", "&Copy", "&Paste", "Delete", "Select All", "Copy &Link Location")
QT_WORDS = {code: dict(zip(_QT_KEYS, words, strict=True)) for code, words in {
    "az": ("OK", "Yadda saxla", "Hamısını yadda saxla", "Aç", "&Bəli", "&Hamısına bəli", "&Xeyr", "Hamısına x&eyr", "Dayandır",
           "Yenidən cəhd et", "Məhəl qoyma", "Bağla", "Ləğv et", "Saxlama", "Kömək", "Tətbiq et", "Sıfırla", "İlkin vəziyyətə qaytar",
           "&Geri al", "&Təkrarla", "Kə&s", "&Kopyala", "&Yapışdır", "Sil", "Hamısını seç", "K&eçidi kopyala"),
    "id": ("OK", "Simpan", "Simpan Semua", "Buka", "&Ya", "Ya untuk &Semua", "&Tidak", "T&idak untuk Semua", "Hentikan",
           "Coba lagi", "Abaikan", "Tutup", "Batal", "Jangan simpan", "Bantuan", "Terapkan", "Atur ulang", "Kembalikan bawaan",
           "&Urungkan", "&Ulangi", "Po&tong", "&Salin", "&Tempel", "Hapus", "Pilih semua", "Salin &tautan"),
}.items()}


class _QtWords(QTranslator):
    def __init__(self, words, parent):
        super().__init__(parent)
        self.words = words

    def isEmpty(self):
        return False

    def translate(self, _context, text, _disambiguation=None, _n=-1):
        return self.words.get(text)


# What is printed on a Turkish keyboard; Qt's own Turkish says "Kontrol" for Ctrl and "Seçenek" for Alt.
KEY_NAMES = {name: name for name in ("Ctrl", "Shift", "Alt", "Esc", "Del", "Tab", "PgUp", "PgDown", "Home", "End", "Backspace")}
KEY_NAMES.update({"Return": "Enter", "Ins": "Insert", "Meta": "Windows"})


class _KeyNames(QTranslator):
    def isEmpty(self):
        return False

    def translate(self, context, text, _disambiguation=None, _n=-1):
        if text == "Discard":
            return "Kaydetme"                    # Qt says "At"
        return KEY_NAMES.get(text) if context == "QShortcut" else None


def saved_language():
    """The language chosen in Settings, read before the window loads them (for the start-up card)."""
    import json
    try:
        stored = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return str(stored.get("language", "tr")) if isinstance(stored, dict) else "tr"
    except (OSError, ValueError, TypeError):
        return "tr"


def set_ui_language(code):
    global _language_column, _qt_translator, _key_names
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
    from PySide6.QtGui import QFont
    for face, lender in SCHWA_FACES.items():
        QFont.removeSubstitutions(face)
        if code == "az":
            QFont.insertSubstitution(face, lender)
    folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if _qt_translator.load("qtbase_" + code, folder):
        app.installTranslator(_qt_translator)
    elif code in QT_WORDS:
        _qt_translator.deleteLater()
        _qt_translator = _QtWords(QT_WORDS[code], app)
        app.installTranslator(_qt_translator)
    if _key_names:
        app.removeTranslator(_key_names)
        _key_names = None
    if code == "tr":
        _key_names = _KeyNames(app)
        app.installTranslator(_key_names)         # asked before Qt's own, as the last one put in


def current_language():
    return LANGUAGE_COLUMNS[_language_column]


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
    """A menu in the app's own look (see app/widgets/slide_menu.py)."""
    from app.widgets.slide_menu import styled_menu
    return styled_menu(parent)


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
          "arrow":"➜", "chevron":"❯", "plus":"✚", "ring":"◎",
          "pie":"◕", "left arrow":"⬅", "up arrow":"⬆", "down arrow":"⬇", "two-way arrow":"⬌", "bent arrow":"↱", "u-turn arrow":"↷",
          "minus":"−", "multiply":"×", "divide":"÷", "equals":"=", "not equal":"≠", "brace":"{", "bracket":"[",
          "cube":"◫", "cylinder":"⌭", "cone":"▲", "pyramid":"◭", "twelve-pointed star":"✹", "thought bubble":"💭", "sun":"☀",
          "smiley":"☺", "water drop":"💧", "gear":"⚙", "ribbon":"🎗", "wave":"≈", "no symbol":"🚫", "note":"🗎", "check mark":"✔",
          "question mark":"?", "light bulb":"💡", "book":"📖", "school pencil":"✏", "leaf":"🍃", "map pin":"📍", "trophy":"🏆"}
from app.shape_forms import MORE, MORE_GROUPS  # noqa: E402
SHAPES.update(dict.fromkeys(MORE, "◆"))
# The same shapes as the menus show them.
SHAPE_GROUPS = (
    ("Basic shapes", ("rectangle", "square", "ellipse", "circle", "triangle", "right triangle", "diamond", "parallelogram",
                      "trapezoid", "pentagon", "hexagon", "octagon", "ring", "pie")),
    ("Arrows", ("arrow", "left arrow", "up arrow", "down arrow", "two-way arrow", "bent arrow", "u-turn arrow", "chevron")),
    ("Math", ("plus", "minus", "multiply", "divide", "equals", "not equal", "bracket", "brace")),
    ("Solids", ("cube", "cylinder", "cone", "pyramid")),
    ("Flowchart", ()),
    ("Stars and banners", ("star", "sparkle", "burst", "twelve-pointed star", "ribbon", "wave")),
    ("Symbols", ("heart", "cloud", "speech bubble", "thought bubble",
                 "sun", "moon", "lightning", "water drop", "leaf", "smiley", "check mark", "question mark", "no symbol",
                 "gear", "light bulb", "book", "school pencil", "note", "map pin", "trophy")))
SHAPE_GROUPS = tuple((title, kinds + dict(MORE_GROUPS).get(title, ())) for title, kinds in SHAPE_GROUPS)
# Shapes that start out as wide as they are tall.
SQUARE_SHAPES = {"circle", "square", "pentagon", "hexagon", "octagon", "sparkle", "burst", "heart", "plus", "ring"}
LINES = {"straight":"╱", "elbow":"┐", "curve":"∿", "arrow line":"↗", "double arrow":"↔"}
PENS = {"pen":"✎", "pencil":"✏", "brush":"✒", "marker":"▮", "calligraphy":"✑", "signature":"✍", "highlighter":"▰", "text highlight":"ab", "eraser":"◇"}
DASHES = {"Solid":Qt.PenStyle.SolidLine, "Dashed":Qt.PenStyle.DashLine, "Dotted":Qt.PenStyle.DotLine}


VIDEO_SUFFIXES = {".mp4",".m4v",".mov",".webm",".mkv",".avi",".wmv"}
MOTION_SUFFIXES = VIDEO_SUFFIXES | {".gif"}


LIVE_TAB = "__live_control__"
UPDATE_TAB = "__update__"
