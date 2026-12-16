"""Paths, constants, UI language tables and small shared helpers."""
import os
import sys
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QLocale, QRect, QTranslator, Qt
from PySide6.QtGui import QBitmap, QColor, QImage, QLinearGradient, QPainter, QPixmap, QRegion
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
    menu = QMenu(parent)
    def match_surface():
        light = getattr(parent.window(), "_theme_is_light", False)
        surface, ink, edge, hover, muted = (
            ("#fafafa","#30343a","#d3d6da","#e9ebee","#777c83") if light else
            ("#202124","#e2e8ee","#3b3e43","#303236","#959aa1")
        )
        menu.setStyleSheet(f"QMenu {{background:{surface};color:{ink};border:1px solid {edge};padding:4px;}}"
                           "QMenu::item {padding:6px 20px;border-radius:4px;}"
                           f"QMenu::item:selected {{background:{hover};}} QMenu::item:disabled {{color:{muted};}}")
    menu.aboutToShow.connect(match_surface)
    return menu


def add_choice(combo, key, value):
    combo.addItem(msg(key), value)
    combo.setItemData(combo.count() - 1, key, Qt.ItemDataRole.UserRole + 1)


RELEASE = VERSION
BRAND_DIR = APP_DIR / "assets" / "brand"


def transparent_brand_region(region):
    source = QImage(str(BRAND_DIR / "shineup-new.jpg")).copy(region)
    source = source.convertToFormat(QImage.Format.Format_ARGB32)
    # The supplied JPEG has a near-black matte with a faint violet glow around the mark (brightness up
    # to about 55). The edge itself runs from about 70 to 245 over a few pixels: that ramp becomes the
    # alpha, so edges stay smooth, and the glow is dropped so it does not thicken the mark at small sizes.
    low, high = 58, 242
    for y in range(source.height()):
        for x in range(source.width()):
            color = source.pixelColor(x, y)
            brightness = max(color.red(), color.green(), color.blue())
            if brightness > low:
                # Un-mix the black matte so soft edges keep the logo's colour instead of going dark.
                lift = 255 / max(brightness, 1)
                color.setRgb(min(255, round(color.red() * lift)), min(255, round(color.green() * lift)),
                             min(255, round(color.blue() * lift)))
            color.setAlpha(max(0, min(255, round((brightness - low) * 255 / (high - low)))))
            source.setPixelColor(x, y, color)
    return QPixmap.fromImage(source)


def brand_scaled(pixmap, width, height, ratio=1.0):
    """The brand pixmap shrunk ahead of time with area averaging, for the screen's pixel ratio.
    Drawing the large source straight into a small rectangle samples only a few pixels per dot and
    leaves jagged, grainy edges."""
    ratio = max(1.0, float(ratio or 1.0))
    image = pixmap.toImage().scaled(max(1, round(width * ratio)), max(1, round(height * ratio)),
                                    Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    scaled = QPixmap.fromImage(image)
    scaled.setDevicePixelRatio(ratio)
    return scaled



def brand_logo():
    app = QApplication.instance()
    if not hasattr(app, "_brand_logo"):
        app._brand_logo = transparent_brand_region(QRect(160, 285, 320, 300))
    return app._brand_logo

def gold_logo(height, ratio=1.0):
    """The logo in gold, cut to its edges: the mark of what belongs to Shine Up Pro."""
    app = QApplication.instance()
    kept = app.__dict__.setdefault("_gold_logos", {})
    key = (height, round(ratio, 3))
    if key not in kept:
        image = brand_logo().toImage()
        image = image.copy(QRegion(QBitmap.fromImage(image.createAlphaMask())).boundingRect())
        painter = QPainter(image)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        gold = QLinearGradient(0, 0, image.width() * .5, image.height())
        for place, colour in ((0, "#ffe49a"), (.5, "#f6bd45"), (1, "#d9922a")):
            gold.setColorAt(place, QColor(colour))
        painter.fillRect(image.rect(), gold)
        painter.end()
        kept[key] = brand_scaled(QPixmap.fromImage(image), height * 4, height, ratio)
    return kept[key]


def brand_wordmark():
    app = QApplication.instance()
    if not hasattr(app, "_brand_wordmark"):
        app._brand_wordmark = transparent_brand_region(QRect(690, 285, 1030, 300))
    return app._brand_wordmark


SHAPE_EFFECTS = {"fade": "Fade", "rise": "Rise", "grow": "Grow", "slide": "Slide in", "typewriter": "Typewriter"}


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
