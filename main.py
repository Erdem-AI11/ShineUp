from PySide6.QtGui import QPainterPathStroker, QPen,  QFontMetricsF
from PySide6.QtWidgets import QInputDialog
import json
from datetime import datetime
import time
from functools import lru_cache
from zipfile import BadZipFile, ZipFile
import hashlib
import uuid
from copy import deepcopy
from PySide6.QtWidgets import QDialog
import math
import re
import sys
import shutil
from pathlib import Path
from updater import UpdateController, VERSION

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel,
    QPushButton, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame,
    QListWidget, QListWidgetItem, QFileDialog,
    QMessageBox, QAbstractItemView, QMenu, QStackedWidget,
    QProgressBar, QGraphicsOpacityEffect, QGraphicsDropShadowEffect, QColorDialog, QLineEdit, QTextEdit, QSizePolicy,
    QStyledItemDelegate, QComboBox, QCheckBox, QSpinBox, QFontComboBox, QDoubleSpinBox, QSlider, QButtonGroup,
    QTabWidget, QScrollArea, QTabBar, QToolButton, QWidgetAction
)
from PySide6.QtCore import QObject, QTranslator, QLocale, QLibraryInfo, QEvent, QPoint, QRect, Qt, Signal, QSize, QTimer, QPropertyAnimation, QParallelAnimationGroup, QEasingCurve, QRectF, QPointF
from PySide6.QtGui import (
    QPixmap, QShortcut, QKeySequence, QIcon, QCursor,
    QColor, QImage, QPainter, QRadialGradient, QPainterPath, QTransform, QFont, QTextLayout, QTextOption
)


# Keep writable project data alongside the application so a copied folder
# remains portable between computers and drive letters.
APP_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
IMAGE_DIR = APP_DIR / "assets" / "images"
PROJECTS_DIR = APP_DIR / "projects"
MEDIA_DIR = APP_DIR / "assets" / "media"
SETTINGS_FILE = APP_DIR / "settings.json"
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
    # The supplied JPEG has a near-black matte. Remove it when drawing
    # the brand over application surfaces, including antialiased edges.
    for y in range(source.height()):
        for x in range(source.width()):
            color = source.pixelColor(x, y)
            brightness = max(color.red(), color.green(), color.blue())
            color.setAlpha(max(0, min(255, round((brightness - 28) * 255 / 42))))
            source.setPixelColor(x, y, color)
    return QPixmap.fromImage(source)


def brand_logo():
    app = QApplication.instance()
    if not hasattr(app, "_brand_logo"):
        app._brand_logo = transparent_brand_region(QRect(160, 285, 320, 300))
    return app._brand_logo

def brand_wordmark():
    app = QApplication.instance()
    if not hasattr(app, "_brand_wordmark"):
        app._brand_wordmark = transparent_brand_region(QRect(690, 285, 1030, 300))
    return app._brand_wordmark


class StartupSplash(QWidget):
    def __init__(self, screen):
        flags = (Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint
                 | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.WindowTransparentForInput)
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.cover = QPixmap(str(BRAND_DIR / "cover.jpg"))
        self.wordmark = brand_wordmark()
        self.step = 0
        area = screen.availableGeometry()
        scale = min(1, area.width() / 520, area.height() / 300)
        self.setFixedSize(round(520 * scale), round(300 * scale))
        self.move(area.center() - self.rect().center())

    def closeEvent(self, event):
        event.ignore()

    def advance(self, step):
        self.step = step
        self.repaint()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.scale(self.width() / 520, self.height() / 300)
        painter.drawPixmap(QRect(0, 0, 520, 300), self.cover)
        painter.drawPixmap(QRect(29, 97, 170, 55), self.wordmark)
        font = QFont("Segoe UI")
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(QColor("#d1c3e8"))
        painter.drawText(QPoint(104, 164), RELEASE)
        painter.setPen(QColor("#f7f2ff"))
        painter.drawText(QPoint(25, 269), str(msg("Preparing your workspace")))
        painter.fillRect(QRect(25, 278, 470, 2), QColor("#554762"))
        painter.fillRect(QRect(25, 278, round(470 * self.step / 4), 2), QColor("#c3a0ff"))
        painter.end()


def paint_flat_logo(painter, pixmap, rect):
    if pixmap.isNull():
        return
    shadow_rect = QRectF(
        rect.left() + rect.width() * 0.16,
        rect.bottom() + rect.height() * 0.035,
        rect.width() * 0.68,
        rect.height() * 0.14,
    )
    shadow = QRadialGradient(shadow_rect.center(), shadow_rect.width() * 0.5)
    shadow.setColorAt(0.0, QColor(0, 0, 0, 48))
    shadow.setColorAt(0.65, QColor(0, 0, 0, 18))
    shadow.setColorAt(1.0, QColor(0, 0, 0, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(shadow)
    painter.drawEllipse(shadow_rect)
    painter.drawPixmap(rect, pixmap, QRectF(pixmap.rect()))

class SphereLogo(QLabel):
    def __init__(self, diameter=36, parent=None):
        super().__init__(parent)
        self.logo = brand_logo()
        self.diameter = diameter
        self.setFixedSize(diameter + 10, diameter + 14)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(5, 1, self.diameter, self.diameter)
        paint_flat_logo(painter, self.logo, rect)


class LoadingScene(QWidget):
    def __init__(self,parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.mark = brand_logo()
        self.caption = "Preparing your workspace"
        self.started = time.monotonic()
        self.motion = QTimer(self)
        self.motion.setInterval(32)
        self.motion.timeout.connect(self.update)
        self.animated = True

    def present(self,caption,animated):
        self.caption = caption
        self.setAccessibleName(str(msg(caption)))
        self.animated = animated
        self.started = time.monotonic()
        self.show()
        self.raise_()
        if animated:
            self.motion.start()
        else:
            self.motion.stop()
        self.update()

    def hideEvent(self,event):
        self.motion.stop()
        super().hideEvent(event)

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w,h = self.width(),self.height()
        light = getattr(self.window(),"_theme_is_light",False)
        p.fillRect(self.rect(), QColor("#f6f7f8" if light else "#191a1d"))
        center = QPointF(w / 2, h / 2)
        p.drawPixmap(QRectF(center.x()-16, center.y()-63, 32, 32), self.mark, QRectF(self.mark.rect()))
        p.setPen(QPen(QColor("#77638d" if light else "#b7a7c7"), 2.5, Qt.SolidLine, Qt.RoundCap))
        angle = int((time.monotonic()-self.started)*240) if self.animated else 0
        p.drawArc(QRectF(center.x()-9, center.y()-9, 18, 18), -16*angle, 16*230)
        p.setPen(QColor("#444850" if light else "#d1d4db"))
        p.drawText(QRectF(0, center.y()+18, w, 30), Qt.AlignCenter, str(msg(self.caption)))


class LiveSlideDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if index.data(Qt.UserRole + 1):
            rect = option.rect.adjusted(3, 0, -3, -2)
            painter.save()
            painter.setPen(QPen(QColor("#a688c4"), 2))
            painter.drawLine(rect.bottomLeft(), rect.bottomRight())
            painter.restore()


class SlideListWidget(QListWidget):
    orderChanged = Signal()

    def __init__(self):
        super().__init__()
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)

    def dropEvent(self, event):
        super().dropEvent(event)
        self.orderChanged.emit()


class ImageView(QLabel):
    def __init__(self, message):
        super().__init__()
        self.original = QPixmap()
        self.message = message
        self.is_black = False
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(220)
        self.setStyleSheet("""
            QLabel {
                background: #080D15;
                color: #718096;
                border: 1px solid #263449;
                border-radius: 8px;
            }
        """)
        set_caption(self, 'setText', message)

    def set_image(self, path):
        self.original = QPixmap(str(path)) if path else QPixmap()
        self.is_black = False
        self.refresh()

    def set_blackout(self, enabled):
        self.is_black = enabled
        if enabled:
            self.setPixmap(QPixmap())
            set_caption(self, 'setText', "")
            self.setStyleSheet("background: #000000; border: 0;")
        else:
            self.setStyleSheet("""
                QLabel {
                    background: #080D15;
                    color: #718096;
                    border: 1px solid #263449;
                    border-radius: 8px;
                }
            """)
            self.refresh()

    def refresh(self):
        if self.is_black:
            return
        if self.original.isNull():
            self.setPixmap(QPixmap())
            set_caption(self, 'setText', self.message)
            return
        set_caption(self, 'setText', "")
        self.setPixmap(self.original.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        ))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh()


class ProjectorWindow(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
        )
        set_caption(self, 'setWindowTitle', msg("Shine Up · {0}", msg("Projector")))
        self.setWindowIcon(QIcon(brand_logo()))
        self.pixmap = QPixmap()
        self.is_black = False
        self.loading = False

        self.label = QLabel()
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setStyleSheet("background: #000000;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label)
        self.setStyleSheet("background: #000000;")

        self.loading_scene = LoadingScene(self)
        self.loading_scene.hide()

    def set_image(self, path):
        self.loading_scene.hide()
        self.loading = False
        self.pixmap = QPixmap(str(path)) if path else QPixmap()
        self.is_black = False
        set_caption(self.label, 'setText', "")
        self.label.setStyleSheet("background: #000000;")
        self.refresh()

    def set_blackout(self, enabled):
        self.is_black = enabled
        self.refresh()

    def refresh(self):
        if self.loading:
            return

        if self.is_black or self.pixmap.isNull():
            self.label.setPixmap(QPixmap())
            set_caption(self.label, 'setText', "")
            self.label.setStyleSheet("background: #000000;")
            return

        set_caption(self.label, 'setText', "")
        self.label.setStyleSheet("background: #000000;")
        self.label.setPixmap(self.pixmap.scaled(
            self.label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        ))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.loading_scene.setGeometry(self.rect())
        self.refresh()



class FormattingScrollArea(QScrollArea):
    def wheelEvent(self, event):
        bar = self.horizontalScrollBar()
        delta = event.pixelDelta().y() or event.angleDelta().y()
        if delta and bar.maximum() > 0:
            bar.setValue(bar.value() - delta)
            event.accept()
        else:
            super().wheelEvent(event)


class GlassCommands(QFrame):
    def resizeEvent(self,event):
        from PySide6.QtGui import QRegion
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()),13,13)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))
        super().resizeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(bounds, 13, 13)
        painter.setClipPath(clip)
        from PySide6.QtGui import QLinearGradient
        tint = QLinearGradient(bounds.topLeft(), bounds.bottomRight())
        light = getattr(self.window(),"_theme_is_light",False)
        tint.setColorAt(0,QColor("#fafafa" if light else "#27292d"))
        tint.setColorAt(1,QColor("#ebecee" if light else "#1b1c20"))
        painter.fillPath(clip, tint)
        painter.setPen(QColor(210, 218, 231, 110))
        painter.drawPath(clip)


class LogoButton(QToolButton):
    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAutoFillBackground(False)
        self.progress = 0.0
        symbol = brand_wordmark().copy(0, 0, 310, 300)
        self.marks = {}
        for light, ink in ((True, "#363b42"), (False, "#dce1e7")):
            self.marks[light] = symbol
        self.setFixedSize(42, 48)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.translate(self.width() / 2, self.height() / 2)
        painter.rotate(360 * self.progress)
        light = getattr(self.window(), "_theme_is_light", False)
        painter.drawPixmap(QRect(-16, -16, 32, 32), self.marks[light])


class StudioBackdrop(QWidget):
    def paint_field(self, painter, origin):
        light = getattr(self.window(), "_theme_is_light", False)
        painter.fillRect(QRect(-origin.x(), -origin.y(), self.width(), self.height()),
                         QColor("#e9ebee" if light else "#121315"))

    def paintEvent(self, event):
        painter = QPainter(self)
        self.paint_field(painter, QPoint())


class FrostedSidebar(QFrame):
    def __init__(self, studio):
        super().__init__(studio)

    def paintEvent(self, event):
        painter = QPainter(self)
        light = getattr(self.window(), "_theme_is_light", False)
        painter.fillRect(self.rect(), QColor("#f7f8f9" if light else "#1b1d20"))
        painter.setPen(QColor("#daddE2" if light else "#2d3035"))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))


def studio_tool(parent, key, caption, callback):
    button = QToolButton(parent)
    set_caption(button, "setToolTip", msg(caption))
    set_caption(button, "setAccessibleName", msg(caption))
    icon = QPixmap(24, 24)
    icon.fill(Qt.GlobalColor.transparent)
    painter = QPainter(icon)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(135, 142, 154) if key == "home" else QColor(244, 244, 253), 1.8))
    if key == "pencil":
        painter.drawLine(5, 18, 17, 6)
        painter.drawLine(8, 20, 20, 8)
        painter.drawLine(17, 6, 20, 8)
        painter.drawLine(5, 18, 4, 21)
        painter.drawLine(4, 21, 8, 20)
    elif key == "rectangle":
        painter.drawRoundedRect(QRectF(3, 5, 18, 14), 2, 2)
    elif key == "ellipse":
        painter.drawEllipse(QRectF(3, 4, 18, 16))
    elif key == "home":
        for x, y, u, v in ((3,11,12,3),(12,3,21,11),(5,10,5,20),(5,20,19,20),(19,20,19,10)):
            painter.drawLine(x,y,u,v)
    else:
        painter.drawEllipse(QRectF(3, 3, 18, 18))
        painter.setBrush(QColor(235, 229, 249))
        painter.drawPie(QRectF(5, 5, 14, 14), 90*16, 180*16)
    painter.end()
    button.setIcon(QIcon(icon))
    button.setFixedSize(40, 32)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setStyleSheet("QToolButton {background:rgb(48,51,63);border:1px solid rgb(91,94,111);border-radius:15px;}"
                         "QToolButton:hover {background:rgb(84,74,105);border-color:rgb(190,166,232);}")
    button.clicked.connect(callback)
    return button


class CanvasSurface(QFrame):
    zoom = 1.
    focus_point = None

    def wheelEvent(self,event):
        if not event.modifiers() & Qt.ControlModifier:
            return super().wheelEvent(event)
        delta = event.angleDelta().y() or event.pixelDelta().y()
        if delta:
            anchor = self.mapFromGlobal(event.globalPosition().toPoint())
            box = self.canvas.geometry()
            self.focus_point = (anchor,(anchor.x()-box.x())/max(1,box.width()),(anchor.y()-box.y())/max(1,box.height()))
            self.zoom = max(.75,min(1.5,round(self.zoom+.05*max(-3,min(3,delta/120)),3)))
            self.fit_slide()
        event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_slide()

    def showEvent(self, event):
        super().showEvent(event)
        self.fit_slide()

    def fit_slide(self):
        if not hasattr(self, "canvas"):
            return
        center = self.rect().center()
        w = max(1, self.width() - 48)
        h = max(1, self.height() - 48)
        size = QSize(960, 540).scaled(w, h, Qt.AspectRatioMode.KeepAspectRatio)
        box = QRect(QPoint(), size*self.zoom)
        box.moveCenter(center)
        if self.focus_point and self.zoom>1:
            anchor,fx,fy = self.focus_point
            if box.width()>self.width():
                box.moveLeft(max(self.width()-box.width(),min(0,round(anchor.x()-fx*box.width()))))
            if box.height()>self.height():
                box.moveTop(max(self.height()-box.height(),min(0,round(anchor.y()-fy*box.height()))))
        self.canvas.setGeometry(box)
        self.place_music_badge()
        self.update()

    def moveEvent(self,event):
        super().moveEvent(event)
        self.place_music_badge()

    def place_music_badge(self):
        badge = getattr(self,"music_badge",None)
        if not badge or badge.isHidden() or not hasattr(self,"canvas"):
            return
        visible = self.canvas.geometry().intersected(self.rect())
        pos = self.mapTo(badge.parentWidget(),visible.bottomLeft())
        badge.setGeometry(pos.x(),pos.y()+5,visible.width(),badge.height())
        badge.raise_()

    def paintEvent(self, event):
        if not hasattr(self, "canvas"):
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        rect = QRectF(self.canvas.geometry()).translated(0, 4)
        for spread in range(17, 0, -1):
            light = getattr(self.window(), "_theme_is_light", False)
            alpha = (1 if spread > 7 else 3) if light else (3 if spread > 7 else 9)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(rect.adjusted(-spread, -spread, spread, spread), spread, spread)


SHAPE_EFFECTS = {"fade": "Fade", "rise": "Rise", "grow": "Grow", "slide": "Slide in", "typewriter": "Typewriter"}


def animated_shape(item):
    return item.get("entry_effect") in SHAPE_EFFECTS


SHAPES = {"rectangle":"▭", "square":"□", "ellipse":"⬭", "circle":"○", "triangle":"△", "arrow":"➜", "star":"☆"}
LINES = {"straight":"╱", "elbow":"┐", "curve":"∿", "arrow line":"↗", "double arrow":"↔"}
PENS = {"pen":"✎", "brush":"✒", "highlighter":"▰", "eraser":"◇"}
DASHES = {"Solid":Qt.PenStyle.SolidLine, "Dashed":Qt.PenStyle.DashLine, "Dotted":Qt.PenStyle.DotLine}

def line_nodes(item):
    kind = item["shape"]
    nodes = item.get("nodes")
    if nodes is None:
        if kind == "curve":
            original = QPainterPath(QPointF(0,1))
            original.cubicTo(.25,-.2,.75,1.2,1,0)
            nodes = [original.pointAtPercent(t).toTuple() for t in (0,.25,.5,.75,1)]
        elif kind == "elbow":
            nodes = [(0,1),(.5,1),(.5,0),(1,0)]
        else:
            nodes = [(0,1),(1,0)]
    return [QPointF(item["x"]+x*item["w"],item["y"]+y*item["h"]) for x,y in nodes]


def store_line_nodes(item, points):
    xs,ys = zip(*(p.toTuple() for p in points))
    x,y = min(xs),min(ys)
    w,h = max(1,max(xs)-x),max(1,max(ys)-y)
    item.update(x=x,y=y,w=w,h=h,nodes=[((px-x)/w,(py-y)/h) for px,py in zip(xs,ys)])


def curve_tangents(points):
    tangents = []
    for i in range(5):
        if i==0:
            tangent = (-11*points[0]+18*points[1]-9*points[2]+2*points[3])/6
        elif i==4:
            tangent = (11*points[4]-18*points[3]+9*points[2]-2*points[1])/6
        else:
            tangent = (points[i+1]-points[i-1])/2
            tangent -= (points[3]-3*points[2]+3*points[1]-points[0])/6 if i<3 else (points[4]-3*points[3]+3*points[2]-points[1])/6
        tangents.append(tangent)
    return tangents


def line_path(item):
    points = line_nodes(item)
    kind = item["shape"]
    path = QPainterPath(points[0])
    if kind == "curve":
        if len(points)==5:
            saved = item.get("tangents")
            tangents = ([QPointF(x*item["w"],y*item["h"]) for x,y in saved]
                        if saved else curve_tangents(points))
            for i,(a,b) in enumerate(zip(points,points[1:])):
                path.cubicTo(a+tangents[i]/3,b-tangents[i+1]/3,b)
    else:
        for point in points[1:]:
            path.lineTo(point)
    if kind in ("arrow line","double arrow"):
        tips = [(points[-1],points[-2])]
        if kind=="double arrow":
            tips.append((points[0],points[1]))
        for tip,base in tips:
            angle = math.atan2(base.y()-tip.y(),base.x()-tip.x())
            for offset in (-.5,.5):
                path.moveTo(tip)
                path.lineTo(tip+QPointF(14*math.cos(angle+offset),14*math.sin(angle+offset)))
    return path


def append_ink_segment(path, previous, current):
    path.quadTo(previous,(previous+current)/2)


def ink_path(points):
    previous = QPointF(*points[0])
    path = QPainterPath(previous)
    for point in points[1:]:
        current = QPointF(*point)
        append_ink_segment(path,previous,current)
        previous = current
    path.lineTo(previous)
    return path


def vector_path(item):
    if item.get("type")=="line":
        return line_path(item)

    kind = item.get("shape", "rectangle")
    path = QPainterPath()
    if item.get("type") == "stroke":
        points = item["points"]
        if item.get("smooth"):
            path = ink_path(points)
            points = []
    elif kind in ("circle", "ellipse"):
        path.addEllipse(QRectF(0, 0, 1, 1))
        points = []
    elif kind in ("rectangle", "square"):
        path.addRect(QRectF(0, 0, 1, 1))
        points = []
    elif kind == "curve":
        path.moveTo(0, 1)
        path.cubicTo(.25, -.2, .75, 1.2, 1, 0)
        points = []
    elif kind == "star":
        points = [(.5 + (.5 if i%2==0 else .22)*math.sin(i*math.pi/5),
                   .5 - (.5 if i%2==0 else .22)*math.cos(i*math.pi/5)) for i in range(10)]
    else:
        points = {"triangle":[(.5,0),(1,1),(0,1)],
                  "arrow":[(0,.3),(.6,.3),(.6,0),(1,.5),(.6,1),(.6,.7),(0,.7)],
                  "elbow":[(0,1),(.5,1),(.5,0),(1,0)]}.get(kind, [(0,1),(1,0)])
    if points:
        path.moveTo(*points[0])
        for point in points[1:]:
            path.lineTo(*point)
        if item.get("type") == "shape":
            path.closeSubpath()
    transform = QTransform()
    transform.translate(item["x"], item["y"])
    transform.scale(item["w"], item["h"])
    path = transform.map(path)
    return path

@lru_cache(maxsize=6)
def recolored_pixmap(pixmap,changes,source_key):
    from array import array
    img = pixmap.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    lookup = {int(src[1:],16):int(dst[1:],16) for src,dst in changes}
    pixels = memoryview(img.bits()).cast("I")
    pixels[:] = memoryview(array("I",((v & 0xff000000) | lookup.get(v & 0xffffff,v & 0xffffff) for v in pixels)))
    return QPixmap.fromImage(img)


@lru_cache(maxsize=20)
def artwork_palette(pixmap,source_key):
    from collections import Counter
    img = pixmap.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    colors = Counter()
    for v in memoryview(img.constBits()).cast("I"):
        if v>>24:
            colors[v & 0xffffff] += 1
            if len(colors)>512:
                sample = img.scaled(160,160,Qt.KeepAspectRatio,Qt.FastTransformation)
                colors = Counter(v & 0xffffff for v in memoryview(sample.constBits()).cast("I") if v>>24)
                break
    return tuple(f"#{rgb:06x}" for rgb,_ in colors.most_common(512))


def studio_action_icon(kind, color):
    """Thin line icons for the editor's Save / Export buttons."""
    from PySide6.QtGui import QPolygonF
    ratio = 2
    pixmap = QPixmap(16 * ratio, 16 * ratio)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(color), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    if kind == "save":
        painter.drawRoundedRect(QRectF(2.5, 2.5, 11, 11), 2, 2)
        painter.drawRect(QRectF(5, 2.5, 6, 3.5))
        painter.drawRoundedRect(QRectF(5, 9, 6, 4.5), 1, 1)
    elif kind == "check":
        painter.drawPolyline(QPolygonF([QPointF(3, 8.5), QPointF(6.5, 12), QPointF(13, 4.5)]))
    else:
        painter.drawLine(QPointF(8, 10), QPointF(8, 2.5))
        painter.drawPolyline(QPolygonF([QPointF(5, 5.5), QPointF(8, 2.5), QPointF(11, 5.5)]))
        painter.drawPolyline(QPolygonF([QPointF(2.5, 9.5), QPointF(2.5, 13.5), QPointF(13.5, 13.5), QPointF(13.5, 9.5)]))
    painter.end()
    return QIcon(pixmap)


def page_tool_icon(index, color="#f6efff"):
    pix = QPixmap(48,48)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(2,2)
    p.setPen(QPen(QColor(color),1.65,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    if index==0:
        p.drawRoundedRect(QRectF(3,4,18,16),2,2)
        p.drawLine(3,9,21,9)
        p.drawLine(10,9,10,20)
    elif index==1:
        for x in (2,13): p.drawRoundedRect(QRectF(x,5,9,14),1.5,1.5)
    elif index==2:
        p.drawArc(QRectF(4,4,16,16),98*16,-315*16)
        p.drawLine(3,4,3,9)
        p.drawLine(3,9,8,8)
        p.drawLine(12,7,12,12)
        p.drawLine(12,12,15,14)
    elif index==3:
        p.drawEllipse(QRectF(3,3,11,11))
        p.drawLine(13,13,20,20)
        p.drawLine(3,19,10,19)
        p.drawLine(8,17,10,19)
    elif index==6:
        p.drawRoundedRect(QRectF(2.5,4,19,16),2,2)
        p.drawLine(7,8,17,8)
        p.drawLine(12,8,12,16)
        p.drawLine(9,16,15,16)
    elif index==5:
        p.drawLine(9,17,9,6)
        p.drawLine(9,6,19,4)
        p.drawLine(19,4,19,15)
        p.setBrush(p.pen().color())
        p.drawEllipse(QRectF(4,15,5,4))
        p.drawEllipse(QRectF(14,13,5,4))
    else:
        p.drawRoundedRect(QRectF(4,3,16,18),2,2)
        p.drawLine(7,12,11,16)
        p.drawLine(11,16,17,8)
    p.end()
    return QIcon(pix)


def music_action_icon(kind,color="#dce0e6"):
    pix = QPixmap(48,48)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(2,2)
    painter.setPen(QPen(QColor(color),1.7,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    if kind=="playlist":
        for y in (5,10,15):
            painter.drawLine(3,y,12,y)
        painter.drawLine(18,7,18,18)
        painter.drawLine(18,7,22,6)
        painter.setBrush(QColor(color))
        painter.drawEllipse(QRectF(14,17,4,3))
    else:
        painter.drawRoundedRect(QRectF(2,3,20,17),2,2)
        painter.drawLine(14,7,14,15)
        painter.drawLine(14,7,18,6)
        painter.setBrush(QColor(color))
        painter.drawEllipse(QRectF(10,14,4,3))
    painter.end()
    return QIcon(pix)


def workshop_icon(kind, color="#f6f5fc"):
    pix = QPixmap(64,64)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(2,2)
    outline = QColor(color)
    painter.setPen(QPen(outline,1.6,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
    if kind in PENS:
        profiles = {
            "pen": [(5,26),(7,19),(21,5),(27,11),(13,25),(5,26)],
            "brush":[(7,23),(12,16),(24,4),(27,6),(18,20),(13,24),(7,23)],
            "highlighter":[(4,25),(9,19),(10,16),(20,5),(27,12),(17,23),(14,23),(10,27)],
            "eraser":[(5,19),(17,6),(21,6),(28,13),(16,26),(12,26),(5,20)]}
        points = profiles[kind]
        path = QPainterPath(QPointF(*points[0]))
        for point in points[1:]:
            path.lineTo(*point)
        path.closeSubpath()
        painter.setBrush(QColor({"pen":"#80afdf","brush":"#b798e2","highlighter":"#f2d75d","eraser":"#ec9cb2"}[kind]))
        painter.drawPath(path)
        if kind=="eraser":
            painter.drawLine(12,13,21,21)
            painter.drawLine(18,27,28,27)
        elif kind=="brush":
            tip = QPainterPath(QPointF(13,21))
            tip.cubicTo(14,29,6,29,3,28)
            tip.cubicTo(8,27,5,20,13,21)
            painter.fillPath(tip,outline)
        elif kind=="pen":
            painter.drawLine(8,19,13,24)
        else:
            painter.setPen(QPen(QColor("#ffe050"),2.5))
            painter.drawLine(3,29,19,29)
    else:
        item = {"type":"line" if kind in LINES else "shape","shape":kind,
                "x":5,"y":6,"w":22,"h":22 if kind in ("circle","square","star") else 19}
        painter.drawPath(vector_path(item))
    painter.end()
    return QIcon(pix)


def vector_hit(item, x, y, tolerance=8):
    path = vector_path(item)
    if item["type"] == "shape":
        return path.contains(QPointF(x,y))
    stroker = QPainterPathStroker()
    stroker.setWidth(item.get("thickness", 3) + tolerance)
    return stroker.createStroke(path).contains(QPointF(x,y))


class InlineTextEdit(QTextEdit):
    def wheelEvent(self,event):
        if event.modifiers() & Qt.ControlModifier:
            self.parentWidget().wheelEvent(event)
        else:
            super().wheelEvent(event)

    def event(self, event):
        if event.type() == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.parentWidget().release_selection()
            return
        super().keyPressEvent(event)
        event.accept()  # Keep unhandled editing keys from reaching canvas actions.

    def contextMenuEvent(self, event):
        canvas = self.parentWidget()
        point = self.mapTo(canvas, event.pos())
        canvas.finish_inline_edit()
        canvas.open_item_menu(*canvas.scene_position(point), event.globalPos(), canvas.selected)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if (event.reason() != Qt.FocusReason.PopupFocusReason
                and getattr(self.parentWidget(), 'inline_editor', None) is self):
            self.parentWidget().finish_inline_edit()


VIDEO_SUFFIXES = {".mp4",".m4v",".mov",".webm",".mkv",".avi",".wmv"}
MOTION_SUFFIXES = VIDEO_SUFFIXES | {".gif"}


def motion_item(item):
    return item.get("type")=="image" and Path(item.get("path","")).suffix.lower() in MOTION_SUFFIXES


class MotionClip(QObject):
    frameChanged = Signal()
    def __init__(self,path,parent,autoplay):
        super().__init__(parent)
        self._frame = QPixmap()
        self.pending_frame = None
        self.player = self.movie = None
        if Path(path).suffix.lower()==".gif":
            from PySide6.QtGui import QMovie
            self.movie = QMovie(path,parent=self)
            self.movie.frameChanged.connect(self.gif_frame)
            self.movie.start()
        else:
            from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput,QVideoSink
            from PySide6.QtCore import QUrl
            self.player = QMediaPlayer(self)
            self.audio = QAudioOutput(self)
            self.sink = QVideoSink(self)
            self.player.setAudioOutput(self.audio)
            self.player.setVideoSink(self.sink)
            self.sink.videoFrameChanged.connect(self.video_frame)
            self.player.errorOccurred.connect(lambda _,message:parent.failed.emit(message))
            self.player.setSource(QUrl.fromLocalFile(path))
            if autoplay:
                self.player.play()

    def gif_frame(self,*_):
        self._frame = self.movie.currentPixmap()
        self.frameChanged.emit()

    def video_frame(self,frame):
        if frame.isValid():
            self.pending_frame = frame
            self.frameChanged.emit()

    @property
    def frame(self):
        if self.pending_frame is not None:
            image = self.pending_frame.toImage()
            self.pending_frame = None
            if not image.isNull():
                self._frame = QPixmap.fromImage(image)
        return self._frame

    def dispose(self):
        if self.player:
            self.player.stop()
            self.player.setVideoSink(None)
        if self.movie:
            self.movie.stop()
        self.deleteLater()


class SlideMotion(QObject):
    changed = Signal()
    tracksChanged = Signal()
    failed = Signal(str)
    def __init__(self,parent):
        super().__init__(parent)
        self.clips = {}
        self.redraw = QTimer(self)
        self.redraw.setSingleShot(True)
        self.redraw.setInterval(33)
        self.redraw.timeout.connect(self.changed)

    def request_frame(self):
        if not self.redraw.isActive():
            self.redraw.start()

    def sync(self,items):
        paths = {i["path"]:i for i in items if motion_item(i) and not i.get("hidden")}
        if paths.keys()==self.clips.keys():
            return
        for path in list(self.clips):
            if path not in paths:
                self.clips.pop(path).dispose()
        for path in paths:
            if path not in self.clips:
                clip = self.clips[path] = MotionClip(path,self,paths[path].get("video_autoplay",True))
                clip.name = paths[path].get("media_name") or Path(path).stem
                clip.frameChanged.connect(self.request_frame)
        self.tracksChanged.emit()
        self.request_frame()


def playback_mode():
    combo = QComboBox()
    for key in ("Start automatically","Start manually"):
        combo.addItem(msg(key))
        combo.setItemData(combo.count()-1,key,Qt.UserRole+1)
    set_caption(combo,"setAccessibleName",msg("Playback start"))
    set_caption(combo,"setToolTip",msg("Playback start"))
    return combo


class VideoTransport(QFrame):
    def __init__(self,motion,canvas=None):
        super().__init__()
        self.motion = motion
        row = QHBoxLayout(self)
        row.setContentsMargins(8,3,8,3)
        self.tracks = QComboBox()
        self.tracks.setMaximumWidth(200)
        self.play = LiveIconButton("playback",msg("Play / pause video"),self.toggle)
        self.canvas = canvas
        self.mode = playback_mode() if canvas else None
        self.slider = QSlider(Qt.Horizontal)
        self.clock = QLabel()
        for control in (self.tracks,self.play,self.slider,self.clock):
            row.addWidget(control,1 if control is self.slider else 0)
        if self.mode:
            row.addWidget(self.mode)
            self.mode.activated.connect(self.set_start_mode)
            self.tracks.currentIndexChanged.connect(self.sync_start_mode)
        self.slider.valueChanged.connect(self.seek)
        self.tracks.currentIndexChanged.connect(self.refresh)
        motion.tracksChanged.connect(self.populate)
        self.poll = QTimer(self)
        self.poll.setInterval(150)
        self.poll.timeout.connect(self.refresh)
        set_caption(self.slider,"setAccessibleName",msg("Video position"))
        set_caption(self.play,"setAccessibleName",msg("Play / pause video"))
        set_caption(self.play,"setToolTip",msg("Play / pause video"))
        self.hide()

    def populate(self):
        last = self.tracks.currentData()
        self.tracks.blockSignals(True)
        self.tracks.clear()
        for path,clip in self.motion.clips.items():
            if clip.player:
                self.tracks.addItem(clip.name,path)
        self.tracks.setCurrentIndex(max(0,self.tracks.findData(last)))
        self.tracks.blockSignals(False)
        self.setVisible(bool(self.tracks.count()))
        if self.tracks.count():
            self.poll.start()
        else:
            self.poll.stop()
        self.refresh()
        self.sync_start_mode()

    def sync_start_mode(self,*_):
        if self.mode:
            item = next((i for i in self.canvas.items if i.get("path")==self.tracks.currentData()),{})
            self.mode.setCurrentIndex(0 if item.get("video_autoplay",True) else 1)

    def set_start_mode(self,index):
        self.canvas.push_history()
        for item in self.canvas.items:
            if item.get("path")==self.tracks.currentData():
                item["video_autoplay"] = index==0

    def player(self):
        clip = self.motion.clips.get(self.tracks.currentData())
        return clip.player if clip else None

    def toggle(self):
        player = self.player()
        if player:
            if player.isPlaying():
                player.pause()
            else:
                if player.duration() and player.position()>=player.duration():
                    player.setPosition(0)
                player.play()
            self.refresh()

    def seek(self,position):
        player = self.player()
        if player and player.isSeekable():
            player.setPosition(position)

    def refresh(self,*_):
        player = self.player()
        if not player:
            return
        duration,position = player.duration(),player.position()
        self.slider.blockSignals(True)
        self.slider.setRange(0,duration)
        if not self.slider.isSliderDown():
            self.slider.setValue(position)
        self.slider.blockSignals(False)
        self.slider.setEnabled(player.isSeekable())
        self.play.setChecked(player.isPlaying())
        def timestamp(ms):
            seconds = ms//1000
            return f"{seconds//60}:{seconds%60:02d}"
        self.clock.setText(f"{timestamp(position)} / {timestamp(duration)}")


def text_weight(item):
    base = int(item.get("font_weight",400))
    return QFont.Weight(max(1,min(1000,base+(300 if item.get("bold") else 0))))


def glyph_outline(item,scale=1.0,alpha=1.0):
    width = item.get("outline_width",0)*scale
    if width<=0:
        return QPen(Qt.NoPen)
    color = QColor(item.get("outline_color","#59356c"))
    color.setAlphaF(alpha)
    return QPen(color,width,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin)


def resolved_text_alignment(item):
    alignment = item.get("alignment", "center")
    if alignment == "auto":
        return "center"
    return alignment


class SlideCanvas(QWidget):
    def wheelEvent(self,event):
        surface = self.parentWidget()
        if isinstance(surface,CanvasSurface) and event.modifiers() & Qt.ControlModifier:
            surface.wheelEvent(event)
        else:
            super().wheelEvent(event)

    layerLocked = Signal(int)
    inner_frame = QRectF(48,27,864,486)
    selectionChanged = Signal(int)
    previewChanged = Signal()
    imageRequested = Signal()
    backgroundRequested = Signal()
    backgroundImageRequested = Signal()
    deleteRequested = Signal()

    def __init__(self):
        super().__init__()
        self.shape_target = None
        self.shape_animation = QVariantAnimation(self)
        self.shape_animation.setStartValue(0.0)
        self.shape_animation.setEndValue(1.0)
        self.shape_animation.setDuration(500)
        self.shape_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.shape_animation.valueChanged.connect(self.update_entry_frame)
        self.entry_reveal = QVariantAnimation(self)
        self.entry_reveal.setDuration(160)
        self.entry_reveal.setStartValue(0.0)
        self.entry_reveal.setEndValue(1.0)
        self.entry_reveal.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.entry_reveal.valueChanged.connect(self.update_entry_frame)
        self.inline_editor = None
        self.edited_item = None
        self.layer_target = None
        self.drag_origin = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.background = QColor("#172B43")
        self.background_image = ""
        self._background_source = None
        self._background_pixmap = QPixmap()
        self.items = []
        self.selected = -1
        self.dragging = False
        self.resizing = False
        self.resize_start = None
        self.active_handle = None
        self.handle_hover = False
        self.drag_offset = (0, 0)
        self.guides = []
        self.snap_distance = 8
        self.hovered = -1
        self.empty_timers = {}
        self.selectionChanged.connect(self.sync_empty_timers)
        self.drag_frame = QTimer(self)
        self.drag_frame.setTimerType(Qt.PreciseTimer)
        self.drag_frame.setSingleShot(True)
        self.drag_frame.timeout.connect(self.paint_drag_frame)
        self.last_drag_frame = 0.
        self.transfer = None
        self.transfer_row = -1
        self.hover_slide = QTimer(self)
        self.hover_slide.setSingleShot(True)
        self.hover_slide.setInterval(350)
        self.hover_slide.timeout.connect(self.visit_drag_slide)
        self.pending_text_edit = None
        self.placing_text = False
        self.draw_tool = None
        self.pen_settings = {key: {"color": QColor(color), "thickness": size, "opacity": opacity}
                             for key,color,size,opacity in (("pen","#334155",3,100),("brush","#4338ca",8,100),
                                                           ("highlighter","#ffe028",20,40),("eraser","#ffffff",14,100))}
        self.stroke_points = []
        self.erasing = False
        self.eraser_recorded = False
        self.clipboard_item = None
        self.motion = None
        self.image_cache = {}
        self.undo_stack = []
        self.redo_stack = []

    @property
    def selected(self):
        return self._selected

    @selected.setter
    def selected(self,index):
        self._selected = index
        self.selection_group = []
        self.marquee_start = None
        self.marquee_rect = QRectF()
        self.group_drag = None
        self.group_resize = None
        self.gap_guides = []

    def layer_units(self):
        units = {}
        for i,item in enumerate(self.items):
            units.setdefault(item.get("group") or i,[]).append(i)
        return sorted(units.values(),key=lambda unit:unit[-1])

    def layer_members(self,index):
        group = self.items[index].get("group")
        return [i for i,item in enumerate(self.items) if item.get("group")==group] if group else [index]

    def members(self,index):
        if not 0<=index<len(self.items) or self.items[index].get("hidden"):
            return []
        group = self.items[index].get("group")
        return [i for i,item in enumerate(self.items) if item.get("group")==group and not item.get("hidden")] if group else [index]

    def set_selection(self,indices):
        indices = sorted(set(indices))
        self.selected = indices[-1] if indices else -1
        if len(indices)>1:
            self.selection_group = indices
        self.selectionChanged.emit(self.selected)
        self.update()

    def toggle_selection(self,index):
        self.finish_inline_edit()
        current = set(self.selection_group or ([self.selected] if self.selected>=0 else []))
        members = set(self.members(index))
        self.set_selection(current-members if members<=current else current|members)

    def group_selection(self,ungroup=False):
        indices = self.selection_group or self.members(self.selected)
        if not indices or (not ungroup and len(indices)<2):
            return
        self.push_history()
        groups = {self.items[i].get("group") for i in indices} - {None}
        indices = sorted(set(indices) | {i for i,item in enumerate(self.items) if item.get("group") in groups})
        new_id = uuid.uuid4().hex
        for i,item in enumerate(self.items):
            if i in indices or item.get("group") in groups:
                if ungroup:
                    item.pop("group",None)
                else:
                    item["group"] = new_id
        if ungroup and groups:
            front = [i for i in range(len(self.items)) if i in indices or self.items[i].get("group") in groups]
            front_items = [self.items[i] for i in front]
            self.items = [obj for i,obj in enumerate(self.items) if i not in front] + front_items
            indices = range(len(self.items)-len(front),len(self.items))
        self.set_selection(indices)

        if not ungroup:
            box = self.selection_bounds()
            scale = QTransform.fromScale(self.width()/960, self.height()/540)
            StudioCue.play(self, "group", scale.mapRect(box).toAlignedRect())

    def cue_center_guides(self):
        centered = set(self.guides) & {("v",480), ("h",270)}
        for axis, _ in centered - getattr(self, "_centered_guides", set()):
            StudioCue.play(self, axis, self.rect())
        self._centered_guides = centered

    def toggle_item_lock(self, index):
        self.push_history()
        item = self.items[index]
        members = self.layer_members(index)
        locked = not any(self.items[i].get("locked") for i in members)
        for i in members:
            self.items[i]["locked"] = locked
        if locked:
            self.release_selection()
        else:
            self.selectionChanged.emit(self.selected)
        self.update()
        if locked:
            self.layerLocked.emit(index)

    def layer_locked(self,index):
        item = self.items[index]
        if not item.get("group"):
            return bool(item.get("locked"))
        return any(self.items[i].get("locked") for i in self.layer_members(index))

    def selection_bounds(self):
        box = QRectF()
        for i in self.selection_group:
            obj = self.items[i]
            box = box.united(QRectF(obj["x"],obj["y"],obj["w"],obj["h"]))
        return box

    def arrange(self,action):
        if len(self.selection_group)<2:
            return
        indices = self.selection_group
        if any(self.items[i].get("locked") for i in indices):
            return
        # Treat a persistent group as one unit when aligning it with another object.
        units = {}
        for i in indices:
            obj = self.items[i]
            units.setdefault(obj.get("group") or i,[]).append(obj)
        if action.startswith("space") and len(units)<3:
            return
        axis,size = ("x","w") if action in ("left","center x","right","space x") else ("y","h")
        spans = sorted(((min(o[axis] for o in unit),max(o[axis]+o[size] for o in unit),unit)
                        for unit in units.values()),key=lambda v:v[0])
        lo,hi = spans[0][0],max(v[1] for v in spans)
        if len(spans)==1:
            frame = self.inner_frame
            lo,hi = (frame.left(),frame.right()) if axis=="x" else (frame.top(),frame.bottom())
        gap = (hi-lo-sum(b-a for a,b,_ in spans))/max(1,len(spans)-1)
        cursor = lo
        self.push_history()
        for a,b,unit in spans:
            if action.startswith("space"):
                offset = cursor-a
                cursor += b-a+gap
            elif action in ("left","top"):
                offset = lo-a
            elif action in ("right","bottom"):
                offset = hi-b
            else:
                offset = (lo+hi-a-b)/2
            for obj in unit:
                obj[axis] += offset
                obj["_auto_base_x"] = obj["x"]
        self.update()

    def update_marquee(self,x,y):
        self.marquee_rect = QRectF(self.marquee_start,QPointF(x,y)).normalized()
        self.selection_group = []
        for index,item in enumerate(self.items):
            if item.get("hidden") or self.layer_locked(index):
                continue
            if item.get("type") in ("line","stroke","shape"):
                path = vector_path(item)
                if item["type"]!="shape":
                    stroker = QPainterPathStroker()
                    stroker.setWidth(item.get("thickness",3))
                    path = stroker.createStroke(path)
                hit = path.intersects(self.marquee_rect)
            else:
                hit = self.marquee_rect.intersects(QRectF(item["x"],item["y"],item["w"],item["h"]))
            if hit:
                self.selection_group.append(index)
        self.update()

    def update(self,*args):
        if getattr(self,"drag_frame",None) and (self.dragging or self.resizing or self.group_drag is not None or self.transfer):
            if not self.drag_frame.isActive():
                delay = max(0,round(1000*(1/120-(time.perf_counter()-self.last_drag_frame))))
                self.drag_frame.start(delay)
            return
        super().update(*args)
        self.previewChanged.emit()

    def paint_drag_frame(self):
        self.last_drag_frame = time.perf_counter()
        super().update()

    def shape_caption(self,shape):
        # Each box fits inside the filled area of the corresponding silhouette.
        left,top,width,height = {
            "ellipse":(.15,.15,.70,.70),"circle":(.15,.15,.70,.70),
            "triangle":(.27,.56,.46,.36),"star":(.33,.39,.34,.23),
            "arrow":(.08,.34,.65,.32)
        }.get(shape["shape"],(.05,.07,.90,.86))
        box = {**shape,"x":shape["x"]+left*shape["w"],"y":shape["y"]+top*shape["h"],
               "w":max(1,width*shape["w"]),"h":max(1,height*shape["h"]),
               "color":self._auto_text_color(shape["color"]),"alignment":"center"}
        low,high = 1,max(1,min(128,round(box["h"]*.58),round(shape.get("font",36))))
        while low<high:
            middle = (low+high+1)//2
            box["font"] = middle
            if self.text_layout(box).boundingRect().height()<=box["h"]:
                low = middle
            else:
                high = middle-1
        box["font"] = low
        layout = self.text_layout(box)
        offset = max(0,(box["h"]-layout.boundingRect().height())/2)
        box["y"] += offset
        box["h"] -= offset
        return box,layout

    def start_inline_edit(self, item, point):
        self.finish_inline_edit()
        editor = InlineTextEdit(self)
        self.inline_editor, self.edited_item = editor, item
        editor.setAcceptRichText(False)
        editor.setFrameShape(QFrame.Shape.NoFrame)
        editor.document().setDocumentMargin(0)
        ink = self._auto_text_color(item["color"]) if item.get("type")=="shape" else item["color"]
        editor.setStyleSheet("QTextEdit { background: transparent; border: none; padding: 0; color: "
                             + ink.name() + "; }")
        editor.ensurePolished()
        editor.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        editor.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        editor.setPlainText(item.get("text",""))
        self.position_inline_editor()
        editor.setTextCursor(editor.cursorForPosition(editor.mapFrom(self, point)))
        recorded = False
        def update_text():
            nonlocal recorded
            if self.edited_item is not item:
                return
            if not recorded:
                self.push_history()
                recorded = True
            item["text"] = editor.toPlainText()
            if item.get("type")=="shape":
                self.position_inline_editor()
                self.update()
                return
            self.sync_empty_timers()
            required = max(self.required_text_height(item), editor.document().size().height() * 540 / max(1, self.height()))
            if max(50, math.ceil(required)) != item["h"]:
                item["h"] = max(50, math.ceil(required))
                editor.resize(editor.width(), math.ceil(item["h"] * self.height() / 540))
            editor.verticalScrollBar().setValue(0)
            self.update()
        editor.textChanged.connect(update_text)
        editor.show()
        editor.setFocus()
        self.update()

    def position_inline_editor(self):
        editor, item = self.inline_editor, self.edited_item
        if editor is None:
            return
        if item.get("type")=="shape":
            item,_ = self.shape_caption(item)
        scale_x, scale = self.width() / 960, self.height() / 540
        editor.setGeometry(round(item["x"] * scale_x), round(item["y"] * scale),
                           max(1, round(item["w"] * scale_x)), max(1, round(item["h"] * scale)))
        font = QFont(item.get("font_family", "Segoe UI"))
        font.setPixelSize(max(1, round(item["font"] * scale)))
        font.setStretch(max(1, round(100 * scale_x / scale)))
        font.setWeight(text_weight(item))
        font.setItalic(item.get("italic", False))
        font.setUnderline(item.get("underline", False))
        font.setStrikeOut(item.get("strikeout", False))
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, item.get("letter_spacing", 0) * scale_x)
        from PySide6.QtGui import QTextCursor, QTextCharFormat, QTextBlockFormat
        blocked = editor.blockSignals(True)
        cursor = editor.textCursor()
        editor.document().setDefaultFont(font)
        fmt = QTextCharFormat()
        fmt.setFont(font)
        ink = QColor(item["color"])
        ink.setAlphaF(item.get("opacity", 100) / 100.0)
        fmt.setForeground(ink)
        fmt.setTextOutline(glyph_outline(item,scale,ink.alphaF()))
        all_text = QTextCursor(editor.document())
        all_text.select(QTextCursor.SelectionType.Document)
        all_text.mergeCharFormat(fmt)
        block = QTextBlockFormat()
        block.setAlignment({"left": Qt.AlignmentFlag.AlignLeft, "right": Qt.AlignmentFlag.AlignRight}
                           .get(resolved_text_alignment(item), Qt.AlignmentFlag.AlignHCenter))
        line_height = QFontMetricsF(font).height()
        block.setLineHeight(max(line_height * 0.55, line_height + item.get("line_spacing", 0) * scale),
                            QTextBlockFormat.LineHeightTypes.FixedHeight.value)
        all_text.mergeBlockFormat(block)
        editor.setTextCursor(cursor)
        if not editor.toPlainText():
            editor.setCurrentCharFormat(fmt)
        editor.blockSignals(blocked)

    def sync_empty_timers(self,*_):
        selected = set(self.selection_group)
        selected.add(self.selected)
        waiting = {id(item):item for index,item in enumerate(self.items)
                   if index not in selected and item.get("type","text")=="text"
                   and not item.get("text","").strip()}
        for key in self.empty_timers.keys()-waiting.keys():
            timer = self.empty_timers.pop(key)
            timer.stop()
            timer.deleteLater()
        for key in waiting.keys()-self.empty_timers.keys():
            item = waiting[key]
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setTimerType(Qt.TimerType.PreciseTimer)
            timer.timeout.connect(lambda obj=item,clock=timer:self.remove_empty_text(obj,clock))
            self.empty_timers[key] = timer
            timer.start(3000)

    def saved_items(self):
        # A pending blank editor has no content to restore in a different tab or project.
        return [item for item in self.items if id(item) not in self.empty_timers]

    def saved_selection(self):
        if not 0 <= self.selected < len(self.items):
            return -1
        selected = self.items[self.selected]
        return next((i for i,item in enumerate(self.saved_items()) if item is selected), -1)

    def remove_empty_text(self, item, marker):
        if self.empty_timers.get(id(item)) is not marker:
            return
        self.empty_timers.pop(id(item), None)
        marker.deleteLater()
        index = next((i for i, obj in enumerate(self.items) if obj is item), -1)
        if index < 0 or index==self.selected or index in self.selection_group or item["text"].strip():
            return
        self.push_history()
        if self.edited_item is item:
            self.finish_inline_edit()
        self.selection_group = []
        self.group_drag = None
        self.items.pop(index)
        if self.selected == index:
            self.selected = -1
        elif self.selected > index:
            self.selected -= 1
        self.hovered = -1
        self.update()
        self.selectionChanged.emit(self.selected)

    def release_selection(self):
        self.pending_text_edit = None
        self.placing_text = False
        self.draw_tool = None
        self.stroke_points.clear()
        self.erasing = False
        was_editing = self.inline_editor is not None
        self.selected = self.hovered = -1
        self.layer_target = self.active_handle = self.resize_start = self.drag_origin = None
        self.dragging = self.resizing = self.handle_hover = False
        self.guides.clear()
        self.unsetCursor()
        self.finish_inline_edit()
        if not was_editing:
            self.selectionChanged.emit(-1)
        self.setFocus()
        self.update()

    def finish_inline_edit(self):
        editor = self.inline_editor
        if editor is None:
            return
        self.inline_editor = self.edited_item = None
        editor.hide()
        editor.deleteLater()
        self.update()
        self.selectionChanged.emit(self.selected)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.position_inline_editor()

    def _snapshot(self):
        return {
            "items": [{**item, "color": QColor(item.get("color", QColor("#FFFFFF")))} for item in self.items],
            "selected": self.selected,
            "background": QColor(self.background),
            "background_image": self.background_image,
        }

    def push_history(self):
        self.undo_stack.append(self._snapshot())
        if len(self.undo_stack) > 100:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def _restore_history_snapshot(self, snapshot):
        self.items = [{**item, "color": QColor(item.get("color", QColor("#FFFFFF")))} for item in snapshot["items"]]
        self.selected = snapshot["selected"] if 0 <= snapshot["selected"] < len(self.items) else -1
        if self.selected>=0 and self.items[self.selected].get("group"):
            self.selection_group = self.members(self.selected)
        self.background = QColor(snapshot["background"])
        self.background_image = snapshot.get("background_image","")
        self.guides = []
        self.update()
        self.selectionChanged.emit(self.selected)

    def undo(self):
        if not self.undo_stack:
            return
        self.redo_stack.append(self._snapshot())
        self._restore_history_snapshot(self.undo_stack.pop())

    def redo(self):
        if not self.redo_stack:
            return
        self.undo_stack.append(self._snapshot())
        self._restore_history_snapshot(self.redo_stack.pop())

    def _auto_text_color(self, background=None):
        """Choose black or white for the strongest contrast with the slide background."""
        color = QColor(self.background if background is None else background)
        channels = [color.redF(), color.greenF(), color.blueF()]
        linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in channels]
        luminance = 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
        white_contrast = 1.05 / (luminance + 0.05)
        black_contrast = (luminance + 0.05) / 0.05
        return QColor("#000000" if black_contrast >= white_contrast else "#FFFFFF")
    def text_item(self, text, x, y, width, height, font_size, alignment="center"):
        return {
            "type": "text",
            "text": text,
            "x": x,
            "y": y,
            "w": max(100, int(width)),
            "h": max(50, int(height)),
            "font": font_size,
            "color": self._auto_text_color(),
            "font_family": "Segoe UI",
            "bold": False,
            "italic": False,
            "alignment": alignment,
            "underline": False,
            "strikeout": False,
            "opacity": 100,
            "letter_spacing": 0.0,
            "line_spacing": 0.0
        }

    def add_text(self, text, x, y, width, height, font_size):
        if not text.strip():
            return
        self.push_history()
        item = self.text_item(text, x, y, width, height, font_size)
        self.items.append(item)

        # Keep the requested width and grow only when wrapped text needs it.
        item["h"] = max(
            item["h"],
            self.required_text_height(item)
        )

        self.selected = len(self.items) - 1
        self.guides = []
        self.update()
        self.selectionChanged.emit(self.selected)

    def add_shape(self, shape_name, x=320, y=180, width=320, height=180):
        if shape_name not in SHAPES and shape_name not in LINES:
            return
        self.push_history()
        if shape_name in ("circle","square"):
            width = height
        if shape_name in LINES:
            height = 100
        item = {
            "type": "line" if shape_name in LINES else "shape",
            "thickness": 4, "dash": "Solid",
            "shape": shape_name,
            "x": int(x), "y": int(y),
            "w": int(width), "h": int(height), "font": 36,
            "color": QColor("#438DE0"),
            "opacity": 100,
        }
        self.items.append(item)
        self.selected = len(self.items) - 1
        self.guides = []
        self.update()
        self.selectionChanged.emit(self.selected)

    def add_image(self, image_path):
        video = Path(image_path).suffix.lower() in VIDEO_SUFFIXES
        pixmap = QPixmap(480,270) if video else QPixmap(str(image_path))
        if video:
            pixmap.fill(QColor("#24202b"))
        if pixmap.isNull():
            return False
        self.push_history()
        scale = min(500 / pixmap.width(), 340 / pixmap.height(), 1.0)
        width = max(40, int(round(pixmap.width() * scale)))
        height = max(40, int(round(pixmap.height() * scale)))
        item = {
            "type": "image",
            "path": str(Path(image_path)),
            "x": int((960 - width) / 2),
            "y": int((540 - height) / 2),
            "w": width, "h": height, "font": 36,
            "color": QColor("#FFFFFF"),
            "opacity": 100,
        }
        if video:
            item["fit_video"] = True
        self.image_cache[str(Path(image_path))] = pixmap
        self.items.append(item)
        self.selected = len(self.items) - 1
        self.guides = []
        self.update()
        self.selectionChanged.emit(self.selected)
        return True

    def move_layer(self, index, step):
        if not 0 <= index < len(self.items):
            return index
        units = self.layer_units()
        source = next(i for i,unit in enumerate(units) if index in unit)
        target = max(0,min(len(units)-1,source+step))
        if target == source:
            return index
        self.push_history()
        moved = units.pop(source)
        units.insert(target,moved)
        order = [i for unit in units for i in unit]
        self.items = [self.items[i] for i in order]
        self.set_selection([order.index(i) for i in moved])
        return self.selected

    def delete_selected(self, record_history=True):
        if 0 <= self.selected < len(self.items):
            if record_history:
                self.push_history()
            for index in sorted(self.selection_group or [self.selected],reverse=True):
                self.items.pop(index)
            self.selected = -1
            self.guides = []
            self.update()
            self.selectionChanged.emit(-1)

    def copy_selected(self):
        if 0 <= self.selected < len(self.items):
            indices = self.selection_group or self.layer_members(self.selected)
            self.clipboard_item = deepcopy([self.items[i] for i in indices])

    def paste_items(self,source,x,y):
        if not source:
            return
        self.push_history()
        copies = deepcopy(source)
        groups = {}
        left = min(item["x"] for item in copies)
        top = min(item["y"] for item in copies)
        start = len(self.items)
        for item in copies:
            item["x"] += x-left
            item["y"] += y-top
            item.pop("_auto_base_x",None)
            item.pop("layout_slot",None)
            if item.get("group"):
                item["group"] = groups.setdefault(item["group"],uuid.uuid4().hex)
        self.items.extend(copies)
        self.set_selection(range(start,len(self.items)))

    def paste_clipboard(self):
        self.paste_items(self.clipboard_item,320,200)

    def duplicate_selected(self):
        if self.selected >= 0:
            source = [self.items[i] for i in self.selection_group or self.layer_members(self.selected)]
            self.paste_items(source,min(o["x"] for o in source)+18,min(o["y"] for o in source)+18)

    def scene_position(self, position):
        return (
            position.x() * 960 / self.width(),
            position.y() * 540 / self.height()
        )

    def snap_axis(self, position, size, other_positions):
        anchors = [
            (0, "start"),
            (size / 2, "center"),
            (size, "end")
        ]

        best_distance = self.snap_distance + 1
        best_position = position
        best_guide = None

        for target in other_positions:
            for offset, anchor_name in anchors:
                candidate = target - offset
                distance = abs(candidate - position)

                if distance <= self.snap_distance and distance < best_distance:
                    best_distance = distance
                    best_position = candidate
                    best_guide = target

        return best_position, best_guide

    def near_inner_guide(self):
        if not (self.dragging or self.resizing or self.group_drag is not None or self.group_resize is not None):
            return False
        indices = self.selection_group or [self.selected]
        rect = QRectF()
        for index in indices:
            if 0<=index<len(self.items):
                item = self.items[index]
                rect = rect.united(QRectF(item["x"],item["y"],item["w"],item["h"]).normalized())
        guide = self.inner_frame
        if rect.isEmpty() or rect.contains(QRectF(0,0,960,540)):
            return False
        limit = self.snap_distance
        for x in (guide.left(),guide.right()):
            if rect.bottom()>=guide.top()-limit and rect.top()<=guide.bottom()+limit and min(abs(x-rect.left()),abs(x-rect.right()))<=limit:
                return True
        for y in (guide.top(),guide.bottom()):
            if rect.right()>=guide.left()-limit and rect.left()<=guide.right()+limit and min(abs(y-rect.top()),abs(y-rect.bottom()))<=limit:
                return True
        return False

    def get_snap_targets(self, index):
        frame = self.inner_frame
        x_targets = [0,480,960,frame.left(),frame.right()]
        y_targets = [0,270,540,frame.top(),frame.bottom()]
        excluded = set(self.selection_group) | {index}

        for other_index, other in enumerate(self.items):
            if other_index in excluded or other.get("hidden"):
                continue

            x_targets.extend([
                other["x"],
                other["x"] + other["w"] / 2,
                other["x"] + other["w"]
            ])

            y_targets.extend([
                other["y"],
                other["y"] + other["h"] / 2,
                other["y"] + other["h"]
            ])

        return x_targets, y_targets


    def get_resize_handles(self, item):
        if item.get("locked"):
            return {}
        if item.get("type")=="line":
            return {f"node{i}":p.toTuple() for i,p in enumerate(line_nodes(item))}
        x, y, w, h = item["x"], item["y"], item["w"], item["h"]
        return {
            "nw": (x, y),
            "n": (x + w / 2, y),
            "ne": (x + w, y),
            "e": (x + w, y + h / 2),
            "se": (x + w, y + h),
            "s": (x + w / 2, y + h),
            "sw": (x, y + h),
            "w": (x, y + h / 2)
        }

    def hit_resize_handle(self, item, x, y):
        for name, (hx, hy) in self.get_resize_handles(item).items():
            half_w, half_h = (5, 9) if name in ("e", "w") else (9, 5) if name in ("n", "s") else (7, 7)
            if abs(x - hx) <= half_w and abs(y - hy) <= half_h:
                return name
        return None

    def resize_cursor(self, handle):
        if handle.startswith("node"):
            return Qt.CursorShape.CrossCursor
        cursors = {
            "nw": Qt.CursorShape.SizeFDiagCursor,
            "se": Qt.CursorShape.SizeFDiagCursor,
            "ne": Qt.CursorShape.SizeBDiagCursor,
            "sw": Qt.CursorShape.SizeBDiagCursor,
            "n": Qt.CursorShape.SizeVerCursor,
            "s": Qt.CursorShape.SizeVerCursor,
            "e": Qt.CursorShape.SizeHorCursor,
            "w": Qt.CursorShape.SizeHorCursor
        }
        return cursors.get(handle, Qt.CursorShape.ArrowCursor)

    def calculate_resized_geometry(
        self, start, handle, x, y, mouse_start
    ):
        sx, sy, sw, sh, sf = start
        mx, my = mouse_start

        # Fare hareketini ilk tiklanan noktaya gore hesapla.
        sensitivity = 1.0
        dx = (x - mx) * sensitivity
        dy = (y - my) * sensitivity

        if handle in ("e", "w"):
            new_w = sw + dx * (1 if handle == "e" else -1)

            min_width = 50
            if 0 <= self.selected < len(self.items):
                selected_item = self.items[self.selected]
                if selected_item.get("type", "text") == "text":
                    min_width = self.required_min_text_width(selected_item)

            is_image = (
                0 <= self.selected < len(self.items)
                and self.items[self.selected].get("type") == "image"
            )
            if is_image:
                min_scale = max(50 / sw, 50 / sh)
                max_scale = min(10.0, 9600 / sw, 9600 / sh)
                scale = max(min_scale, min(max_scale, new_w / sw))
                new_w, new_h = sw * scale, sh * scale
                new_y = sy + (sh - new_h) / 2
            else:
                new_w = max(min_width, min(9600, new_w))
                new_h = sh
                new_y = sy

            new_x = sx if handle == "e" else sx + sw - new_w
            return new_x, new_y, new_w, new_h, sf

        elif handle in ("n", "s"):
            new_h = sh + dy * (-1 if handle == "n" else 1)
            new_h = max(50, min(9600, new_h))
            is_image = (
                0 <= self.selected < len(self.items)
                and self.items[self.selected].get("type") == "image"
            )
            if is_image:
                min_scale = max(50 / sw, 50 / sh)
                max_scale = min(10.0, 9600 / sw, 9600 / sh)
                scale = max(min_scale, min(max_scale, new_h / sh))
                new_w, new_h = sw * scale, sh * scale
                new_x = sx + (sw - new_w) / 2
            else:
                new_w = sw
                new_x = sx
            new_y = sy + sh - new_h if handle == "n" else sy
            return new_x, new_y, new_w, new_h, sf

        else:
            scale_x = (
                sw + dx * (1 if handle in ("ne", "se") else -1)
            ) / sw

            scale_y = (
                sh + dy * (1 if handle in ("se", "sw") else -1)
            ) / sh

            scale = (scale_x + scale_y) / 2

        min_scale = max(100 / sw, 50 / sh, 8 / max(1, sf))
        scale = max(min_scale, min(10.0, scale))

        def geometry_for(value):
            nw, nh = sw * value, sh * value

            if handle in ("nw", "w", "sw"):
                nx = sx + sw - nw
            else:
                nx = sx

            if handle in ("nw", "n", "ne"):
                ny = sy + sh - nh
            else:
                ny = sy

            if handle in ("e", "w"):
                ny = sy + (sh - nh) / 2
            elif handle in ("n", "s"):
                nx = sx + (sw - nw) / 2

            return nx, ny, nw, nh

        nx, ny, nw, nh = geometry_for(scale)

        return (
            nx, ny, nw, nh,
            max(8, min(1000, int(round(sf * scale))))
        )

    def _resize_axis_candidates(self, current_pos, current_size, start_pos,
                                start_size, side, targets, min_size):
        reverse = side in ("w", "n")
        fixed_edge = start_pos + start_size if reverse else start_pos
        active_now = current_pos if reverse else current_pos + current_size
        center_now = current_pos + current_size / 2
        candidates = []
        for target in targets:
            for anchor, current_anchor in (("edge", active_now), ("center", center_now)):
                distance = abs(current_anchor - target)
                if distance > self.snap_distance:
                    continue
                if reverse:
                    size = fixed_edge - target if anchor == "edge" else 2 * (fixed_edge - target)
                    position = target if anchor == "edge" else fixed_edge - size
                else:
                    size = target - fixed_edge if anchor == "edge" else 2 * (target - fixed_edge)
                    position = fixed_edge
                if min_size <= size <= 9600:
                    candidates.append({
                        "distance": distance, "size": size, "position": position,
                        "target": target, "scale": size / max(1, start_size),
                        "orientation": "v" if side in ("e", "w") else "h",
                    })
        return candidates

    def snap_resized_geometry(self, start, handle, geometry):
        sx, sy, sw, sh, sf = start
        nx, ny, nw, nh, nf = geometry
        x_targets, y_targets = self.get_snap_targets(self.selected)
        guides = []

        if handle in ("e", "w"):
            item = self.items[self.selected]
            min_width = 50
            if item.get("type", "text") == "text":
                min_width = self.required_min_text_width(item)
            elif item.get("type") == "image":
                min_width = max(50, 50 * sw / max(1, sh))
            choices = self._resize_axis_candidates(
                nx, nw, sx, sw, handle, x_targets, min_width
            )
            if choices:
                chosen = min(choices, key=lambda value: value["distance"])
                if item.get("type") == "image":
                    scale = max(50 / sw, 50 / sh, chosen["scale"])
                    scale = min(10.0, 9600 / sw, 9600 / sh, scale)
                    nw, nh = sw * scale, sh * scale
                    nx = chosen["position"]
                    ny = sy + (sh - nh) / 2
                else:
                    nx, nw = chosen["position"], chosen["size"]
                guides.append(("v", chosen["target"]))
            center_y = ny + nh / 2
            close_y = min(y_targets, key=lambda target: abs(target-center_y))
            if abs(close_y-center_y) <= self.snap_distance:
                guides.append(("h", close_y))
            return nx, ny, nw, nh, nf, guides

        if handle in ("n", "s"):
            item = self.items[self.selected]
            min_height = 50
            if item.get("type") == "image":
                min_height = max(50, 50 * sh / max(1, sw))
            choices = self._resize_axis_candidates(
                ny, nh, sy, sh, handle, y_targets, min_height
            )
            if choices:
                chosen = min(choices, key=lambda value: value["distance"])
                if item.get("type") == "image":
                    scale = max(50 / sw, 50 / sh, chosen["scale"])
                    scale = min(10.0, 9600 / sw, 9600 / sh, scale)
                    nw, nh = sw * scale, sh * scale
                    nx = sx + (sw - nw) / 2
                    ny = chosen["position"]
                else:
                    ny, nh = chosen["position"], chosen["size"]
                guides.append(("h", chosen["target"]))
            center_x = nx + nw / 2
            close_x = min(x_targets, key=lambda target: abs(target-center_x))
            if abs(close_x-center_x) <= self.snap_distance:
                guides.append(("v", close_x))
            return nx, ny, nw, nh, nf, guides

        horizontal_side = "w" if handle in ("nw", "sw") else "e"
        vertical_side = "n" if handle in ("nw", "ne") else "s"
        min_scale = max(100 / sw, 50 / sh, 8 / max(1, sf))
        choices = self._resize_axis_candidates(
            nx, nw, sx, sw, horizontal_side, x_targets, sw * min_scale
        )
        choices += self._resize_axis_candidates(
            ny, nh, sy, sh, vertical_side, y_targets, sh * min_scale
        )
        if not choices:
            return nx, ny, nw, nh, nf, guides

        chosen = min(choices, key=lambda value: value["distance"])
        scale = max(min_scale, min(10.0, chosen["scale"]))
        nw, nh = sw * scale, sh * scale
        nx = sx + sw - nw if horizontal_side == "w" else sx
        ny = sy + sh - nh if vertical_side == "n" else sy
        nf = max(8, min(1000, int(round(sf * scale))))
        guides.append((chosen["orientation"], chosen["target"]))

        for candidate in choices:
            if candidate is chosen or abs(candidate["scale"] - scale) > 0.01:
                continue
            guide = (candidate["orientation"], candidate["target"])
            if guide not in guides:
                guides.append(guide)
        return nx, ny, nw, nh, nf, guides

    def required_text_width(self, item):
        font = QFont(item.get("font_family", "Segoe UI"))
        font.setPixelSize(item["font"])
        font.setWeight(text_weight(item))
        font.setItalic(item.get("italic", False))
        font.setUnderline(item.get("underline", False))
        font.setStrikeOut(item.get("strikeout", False))
        font.setLetterSpacing(
            QFont.SpacingType.AbsoluteSpacing,
            float(item.get("letter_spacing", 0.0))
        )

        metrics = QFontMetricsF(font)
        lines = item["text"].splitlines() or [item["text"]]
        natural_width = max(
            (metrics.horizontalAdvance(line) for line in lines),
            default=0.0
        )

        return max(100, min(9600, int(natural_width + 19)))

    def required_min_text_width(self, item):
        font = QFont(item.get("font_family", "Segoe UI"))
        font.setPixelSize(item["font"])
        font.setWeight(text_weight(item))
        font.setItalic(item.get("italic", False))
        font.setUnderline(item.get("underline", False))
        font.setStrikeOut(item.get("strikeout", False))
        font.setLetterSpacing(
            QFont.SpacingType.AbsoluteSpacing,
            float(item.get("letter_spacing", 0.0))
        )

        metrics = QFontMetricsF(font)
        words = item["text"].split() or [item["text"]]
        longest_word = max(
            (metrics.horizontalAdvance(word) for word in words),
            default=0.0
        )

        return max(100, min(9600, int(longest_word + 19)))

    def required_text_height(self, item, width=None):
        text_width = max(
            1.0, float(item["w"] if width is None else width)
        )

        font = QFont(item.get("font_family", "Segoe UI"))
        font.setPixelSize(item["font"])
        font.setWeight(text_weight(item))
        font.setItalic(item.get("italic", False))
        font.setUnderline(item.get("underline", False))
        font.setStrikeOut(item.get("strikeout", False))
        font.setLetterSpacing(
            QFont.SpacingType.AbsoluteSpacing,
            float(item.get("letter_spacing", 0.0))
        )

        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)

        layout = QTextLayout(item["text"].replace("\n", "\u2028"), font)
        layout.setTextOption(option)

        spacing = float(item.get("line_spacing", 0.0))
        layout.beginLayout()
        line_heights = []

        while True:
            line = layout.createLine()
            if not line.isValid():
                break

            line.setLineWidth(text_width)
            line_heights.append(line.height())

        layout.endLayout()

        if not line_heights:
            return 50.0

        total = sum(line_heights)

        for height in line_heights[:-1]:
            advance = max(
                height * 0.55,
                height + spacing
            )
            total += advance - height

        return max(50.0, total + 18.0)
    def text_layout(self, item):
        font = QFont(item.get("font_family", "Segoe UI"))
        font.setPixelSize(item.get("font", 36))
        font.setWeight(text_weight(item))
        font.setItalic(item.get("italic", False))
        font.setUnderline(item.get("underline", False))
        font.setStrikeOut(item.get("strikeout", False))
        font.setLetterSpacing(
            QFont.SpacingType.AbsoluteSpacing,
            float(item.get("letter_spacing", 0.0))
        )

        alignment_name = resolved_text_alignment(item)
        if alignment_name == "center":
            text_alignment = Qt.AlignmentFlag.AlignHCenter
        elif alignment_name == "right":
            text_alignment = Qt.AlignmentFlag.AlignRight
        else:
            text_alignment = Qt.AlignmentFlag.AlignLeft

        option = QTextOption()
        option.setAlignment(text_alignment)
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layout = QTextLayout(item.get("text", "").replace("\n", "\u2028"), font)
        layout.setTextOption(option)
        if item.get("outline_width",0)>0:
            from PySide6.QtGui import QTextCharFormat
            run = QTextLayout.FormatRange()
            run.start = 0
            run.length = len(layout.text().encode("utf-16-le"))//2
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(item["color"]))
            fmt.setTextOutline(glyph_outline(item))
            run.format = fmt
            layout.setFormats([run])

        line_spacing = float(item.get("line_spacing", 0.0))
        layout.beginLayout()
        y_offset = 0.0
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(max(1.0, item["w"]))
            line.setPosition(QPointF(0.0, y_offset))
            y_offset += max(
                line.height() * 0.55,
                line.height() + line_spacing
            )
        layout.endLayout()
        return layout

    def item_at_point(self, x, y):
        fallback = -1
        for index in range(len(self.items) - 1, -1, -1):
            item = self.items[index]
            if item.get("hidden") or self.layer_locked(index):
                continue
            rect = QRectF(item["x"], item["y"], item["w"], item["h"])
            if item.get("type") in ("shape","line","stroke"):
                if vector_hit(item,x,y):
                    return index
                continue
            if not rect.contains(x, y):
                continue
            if item.get("type") == "text":
                layout = self.text_layout(item)
                local = QPointF(x - rect.x(), y - rect.y())
                if any(layout.lineAt(i).naturalTextRect().contains(local) for i in range(layout.lineCount())):
                    return index
                if fallback < 0:
                    fallback = index
                continue
            return index
        return fallback

    def draw_scene(self, painter, show_selection=False):
        painter.save()
        painter.setClipRect(QRectF(0, 0, 960, 540))
        paper = QRectF(0,0,960,540)
        painter.fillRect(paper,self.background)
        if self._background_source != self.background_image:
            from PySide6.QtCore import QByteArray
            self._background_pixmap = QPixmap()
            if self.background_image:
                self._background_pixmap.loadFromData(QByteArray.fromBase64(self.background_image.encode("ascii")))
            self._background_sample = self._background_pixmap.scaled(48,27).toImage() if not self._background_pixmap.isNull() else QImage()
            self._background_source = self.background_image
        if not self._background_pixmap.isNull():
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(paper,self._background_pixmap,QRectF(self._background_pixmap.rect()))
            painter.restore()

        for index, item in enumerate(self.items):
            rect = QRectF(item["x"], item["y"], item["w"], item["h"])
            if show_selection and item.get("hidden"):
                continue
            item_type = item.get("type", "text")
            painter.save()
            painter.setOpacity(
                max(0, min(80 if item.get("tool")=="highlighter" else 100, int(item.get("opacity", 100)))) / 100.0
            )

            if (animated_shape(item) and self.shape_animation.state() == QVariantAnimation.State.Running
                    and (self.shape_target is None or (show_selection and item is self.shape_target))):
                progress = self.shape_animation.currentValue()
                painter.setOpacity(painter.opacity() * progress)
                if item["entry_effect"] == "rise":
                    painter.translate(0, 28 * (1 - progress))
                elif item["entry_effect"] == "grow":
                    center = rect.center()
                    scale = 0.76 + 0.24 * progress
                    painter.translate(center)
                    painter.scale(scale, scale)
                    painter.translate(-center)
                elif item["entry_effect"] == "slide":
                    painter.translate(-64 * (1 - progress), 0)
                elif item["entry_effect"] == "typewriter" and item_type == "text":
                    content = item.get("text", "")
                    # Keep the full text layout so centered lines stay in place.
                    layout = self.text_layout(item)
                    visible = round(len(content) * progress)
                    units = len(content[:visible].encode("utf-16-le")) // 2
                    region = QPainterPath()
                    for row in range(layout.lineCount()):
                        line = layout.lineAt(row)
                        count = min(line.textLength(), units - line.textStart())
                        if count <= 0:
                            break
                        x1 = line.cursorToX(line.textStart())[0]
                        x2 = line.cursorToX(line.textStart() + count)[0]
                        region.addRect(QRectF(rect.x() + min(x1,x2), rect.y() + line.y(),
                                              abs(x2-x1)+1, line.height()))
                    painter.setClipPath(region, Qt.IntersectClip)

            if item_type == "image":
                image_path = item.get("path", "")
                clip = self.motion.clips.get(image_path) if self.motion else None
                pixmap = clip.frame if clip and not clip.frame.isNull() else self.image_cache.get(image_path)
                if pixmap is None:
                    pixmap = QPixmap()
                    if item.get("poster"):
                        from PySide6.QtCore import QByteArray
                        pixmap.loadFromData(QByteArray.fromBase64(item["poster"].encode("ascii")))
                    else:
                        pixmap.load(image_path)
                    self.image_cache[image_path] = pixmap
                if not pixmap.isNull() and item.get("image_colors"):
                    pixmap = recolored_pixmap(pixmap,tuple(sorted(item["image_colors"].items())),pixmap.cacheKey())
                if not pixmap.isNull():
                    painter.setRenderHint(
                        QPainter.RenderHint.SmoothPixmapTransform, True
                    )
                    if show_selection and self.dragging and self.motion and image_path not in self.motion.clips and index!=self.selected:
                        from PySide6.QtGui import QPixmapCache
                        size = painter.deviceTransform().mapRect(rect).size().toSize()
                        if 0<size.width()<=4096 and 0<size.height()<=4096:
                            key = f"slide-drag-{pixmap.cacheKey()}-{size.width()}-{size.height()}"
                            scaled = QPixmapCache.find(key)
                            if scaled is None:
                                scaled = pixmap.scaled(size,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
                                QPixmapCache.insert(key,scaled)
                            pixmap = scaled
                    painter.drawPixmap(rect, pixmap, QRectF(pixmap.rect()))

            elif item_type in ("shape","line","stroke"):
                path = vector_path(item)
                if item_type == "shape":
                    painter.fillPath(path,item["color"])
                    if item.get("text") and not (show_selection and self.edited_item is item):
                        caption,layout = self.shape_caption(item)
                        painter.setClipPath(path,Qt.ClipOperation.IntersectClip)
                        painter.setPen(caption["color"])
                        layout.draw(painter,QPointF(caption["x"],caption["y"]))
                else:
                    pen = QPen(item["color"],item.get("thickness",3),Qt.PenStyle.SolidLine,
                               Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin)
                    pattern = {"Dotted":[.05,2.8],"Dashed":[4,2.8]}.get(item.get("dash"))
                    if pattern:
                        pen.setDashPattern(pattern)
                    painter.strokePath(path,pen)

            elif not (show_selection and self.edited_item is item):
                layout = self.text_layout(item)
                painter.setPen(item.get("color", QColor("#FFFFFF")))
                layout.draw(painter, QPointF(rect.left(), rect.top()))

            painter.restore()

        if show_selection and self.stroke_points and self.draw_tool in PENS:
            settings = self.pen_settings[self.draw_tool]
            painter.save()
            painter.setOpacity(settings["opacity"]/100)
            path = QPainterPath(self.ink_preview)
            path.lineTo(*self.stroke_points[-1])
            painter.strokePath(path,QPen(settings["color"],settings["thickness"],Qt.PenStyle.SolidLine,
                                        Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
            painter.restore()

        if show_selection and self.selection_group:
            painter.setPen(QPen(QColor("#48A5FF"),1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for index in self.selection_group:
                item = self.items[index]
                painter.drawRect(QRectF(item["x"],item["y"],item["w"],item["h"]))
            if not any(self.items[i].get("locked") for i in self.selection_group):
                box = self.selection_bounds()
                painter.drawRect(box)
                painter.setBrush(QColor("white"))
                for corner in (box.topLeft(),box.topRight(),box.bottomLeft(),box.bottomRight()):
                    painter.drawEllipse(corner,5,5)
        if show_selection and self.marquee_start is not None:
            light = getattr(self.window(),"_theme_is_light",True)
            painter.setPen(QPen(QColor("#754495" if light else "#d7a6f1"),1.5))
            painter.setBrush(QColor(144,79,178,48 if light else 64))
            painter.drawRect(self.marquee_rect)
        if show_selection and not self.selection_group and 0 <= self.selected < len(self.items):
            item = self.items[self.selected]
            rect = QRectF(item["x"], item["y"], item["w"], item["h"])
            painter.setPen(QPen(QColor("#48A5FF"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if item.get("type")!="line":
                painter.drawRect(rect)
            for handle_name, (hx, hy) in self.get_resize_handles(item).items():
                painter.setPen(QPen(QColor("#286BC5"), 1.2))
                painter.setBrush(QColor("#FFFFFF"))
                if handle_name in ("e", "w"):
                    handle_rect = QRectF(hx - 4, hy - 8, 8, 16)
                    painter.drawRoundedRect(handle_rect, 4, 4)
                elif handle_name in ("n", "s"):
                    handle_rect = QRectF(hx - 8, hy - 4, 16, 8)
                    painter.drawRoundedRect(handle_rect, 4, 4)
                else:
                    handle_rect = QRectF(hx - 6, hy - 6, 12, 12)
                    painter.drawEllipse(handle_rect)

        if show_selection:
            if self.near_inner_guide():
                painter.save()
                painter.setPen(QPen(QColor("#9985b9"),1,Qt.PenStyle.DashLine))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(self.inner_frame)
                painter.restore()
            painter.setPen(QPen(QColor("#dd55d4"),2))
            for axis,lo,hi,center in self.gap_guides if self.dragging or self.group_drag is not None else ():
                def point(v,tick=0):
                    return QPointF(v,center+tick) if axis=="x" else QPointF(center+tick,v)
                painter.drawLine(point(lo),point(hi))
                for v in (lo,hi):
                    painter.drawLine(point(v,-4),point(v,4))
            painter.setPen(QColor("#E879F9"))
            for orientation, coordinate in self.guides:
                if orientation == "v":
                    painter.drawLine(int(coordinate), 0, int(coordinate), 540)
                else:
                    painter.drawLine(0, int(coordinate), 960, int(coordinate))
        painter.restore()

    def editor_media_frame(self):
        for item in self.items:
            if not item.get("fit_video"):
                continue
            clip = self.motion.clips.get(item["path"])
            if clip and not clip.frame.isNull():
                from PySide6.QtCore import QBuffer,QIODevice
                item.pop("fit_video")
                frame = clip.frame
                if (item["w"],item["h"])==(480,270):
                    size = frame.size().scaled(480,340,Qt.KeepAspectRatio)
                    item["w"],item["h"] = size.width(),size.height()
                buffer = QBuffer()
                buffer.open(QIODevice.WriteOnly)
                poster = frame.scaled(640,480,Qt.KeepAspectRatio,Qt.SmoothTransformation)
                poster.save(buffer,"JPEG",82)
                item["poster"] = bytes(buffer.data().toBase64()).decode("ascii")
                self.image_cache[item["path"]] = poster
        self.update()

    def play_shape_entrance(self, target=None):
        self.shape_animation.stop()
        self.shape_target = target
        if any(animated_shape(item) for item in ([target] if target is not None else self.items)):
            self.shape_animation.start()

    def update_entry_frame(self, progress):
        QWidget.update(self)

    def stop_entry_reveal(self):
        if self.entry_reveal.state() == QVariantAnimation.State.Running:
            self.entry_reveal.stop()
            self.update()

    def paintEvent(self, event):
        if self.motion and not getattr(self,"media_suspended",False):
            self.motion.sync(self.items)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        painter.scale(
            self.width() / 960,
            self.height() / 540
        )

        revealing = self.entry_reveal.state() == QVariantAnimation.State.Running
        if revealing:
            remaining = 1.0 - self.entry_reveal.currentValue()
            scale = 1.0 - 0.01 * remaining
            painter.translate(480 * (1.0 - scale), 270 * (1.0 - scale))
            painter.scale(scale, scale)
        self.draw_scene(painter, True)
        if revealing:
            veil = QColor("#e4e5e8" if getattr(self.window(), "_theme_is_light", False) else "#18191c")
            veil.setAlphaF(0.16 * remaining)
            painter.fillRect(QRectF(0, 0, 960, 540), veil)
        if self.transfer and self.transfer["point"]:
            item = self.transfer["item"]
            painter.setOpacity(.78)
            painter.setPen(item["color"])
            self.text_layout(item).draw(painter,QPointF(*self.transfer["point"]))
            painter.setOpacity(1.)
        if self.resizing and 0 <= self.selected < len(self.items):
            painter.resetTransform()
            self.draw_resize_indicator(painter,self.items[self.selected])
        painter.end()

    def resize_measure(self,item):
        if item.get("type")=="line":
            return line_path(item).length()
        if self.active_handle in ("n","s"):
            return item["h"]
        if self.active_handle in ("w","e"):
            return item["w"]
        return math.hypot(item["w"],item["h"])

    def draw_resize_indicator(self,painter,item):
        percent = round(100*self.resize_measure(item)/max(.001,self.resize_reference))
        label = f"{percent}%"
        font = painter.font()
        font.setPixelSize(15)
        font.setBold(True)
        painter.setFont(font)
        width = painter.fontMetrics().horizontalAdvance(label)+20
        badge = QRectF(self.width()-width-8,8,width,28)
        backdrop = self.background
        if self.background_image and not self._background_sample.isNull():
            sample = self._background_sample
            px = min(sample.width()-1,max(0,int(badge.center().x()*sample.width()/self.width())))
            py = min(sample.height()-1,max(0,int(badge.center().y()*sample.height()/self.height())))
            pixel = sample.pixelColor(px,py)
            alpha = pixel.alphaF()
            backdrop = QColor.fromRgbF(*(alpha*a+(1-alpha)*b for a,b in zip(pixel.getRgbF()[:3],backdrop.getRgbF()[:3])))
        ink = self._auto_text_color(backdrop)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(27,29,35,235) if ink.red() else QColor(249,249,251,235))
        painter.drawRoundedRect(badge,7,7)
        painter.setPen(ink)
        painter.drawText(badge,Qt.AlignmentFlag.AlignCenter,label)


    def equal_gaps(self,item,x,y):
        excluded = set(self.selection_group)
        self.gap_guides = []
        result = []
        for axis,size,cross,depth,pos,perp in (("x","w","y","h",x,y),("y","h","x","w",y,x)):
            spans = [(o[axis],o[axis]+o[size],False) for i,o in enumerate(self.items)
                     if i not in excluded and o is not item and not o.get("hidden")
                     and o[cross]<perp+item[depth] and o[cross]+o[depth]>perp]
            spans.append((pos,pos+item[size],True))
            spans.sort()
            best = None
            for a,b,c in zip(spans,spans[1:],spans[2:]):
                if not (a[2] or b[2] or c[2]):
                    continue
                left,right = b[0]-a[1],c[0]-b[1]
                if min(left,right)<0:
                    continue
                delta = left-right if a[2] or c[2] else (right-left)/2
                if abs(delta)<=4 and (best is None or abs(delta)<abs(best[0])):
                    best = delta,(a,b,c)
            if best:
                delta,(a,b,c) = best
                pos += delta
                center = perp+item[depth]/2
                for first,second in ((a,b),(b,c)):
                    lo = first[1]+(delta if first[2] else 0)
                    hi = second[0]+(delta if second[2] else 0)
                    if hi>lo:
                        self.gap_guides.append((axis,lo,hi,center))
            result.append(pos)
        return result

    def add_layer_actions(self,menu,index):
        units = self.layer_units()
        index = next(i for i,unit in enumerate(units) if index in unit)
        last = len(units)-1
        for name,step in (("Bring to front",last-index),("Forward",1),("Backward",-1),("Send to back",-index)):
            if not step or not 0<=index+step<=last or (abs(step)==1 and name in ("Bring to front","Send to back")):
                continue
            action = menu.addAction(msg(name))
            action.triggered.connect(lambda checked=False,delta=step:self.move_layer(self.selected,delta))

    def open_item_menu(self,x,y,global_pos,index):
        menu = presentation_menu(self)
        menu.aboutToHide.connect(menu.deleteLater)
        if index < 0:
            paste_here = menu.addAction(msg("Paste")) if self.clipboard_item is not None else None
            create = menu.addAction(msg("Create text"))
            background = menu.addAction(msg("Background color"))
            picture = menu.addAction(msg("Change background image" if self.background_image else "Background image"))
            remove_bg = menu.addAction(msg("Remove background image")) if self.background_image else None
            choice = menu.exec(global_pos)
            if paste_here is not None and choice==paste_here:
                self.paste_items(self.clipboard_item,x,y)
                self.setFocus()
                return
            if remove_bg is not None and choice==remove_bg:
                self.push_history()
                self.background_image = ""
                self.update()
            if choice == picture:
                self.backgroundImageRequested.emit()
            if choice == background:
                self.backgroundRequested.emit()
            if choice == create:
                self.place_text(x,y)
            return
        item = self.items[index]
        self.draw_tool = None
        if index not in self.selection_group:
            self.set_selection(self.members(index))
        if item.get("type") in ("text","shape","line","image","stroke"):
            locked = self.layer_locked(index)
            lock = menu.addAction(("🔓 " if locked else "🔒 ") +
                                  str(msg("Unlock position" if locked else "Lock position")))
            lock.triggered.connect(lambda: self.toggle_item_lock(index))
        if not self.selection_group and item.get("type") in ("shape","line"):
            submenu = menu.addMenu(msg("Change shape"))
            for kind in (SHAPES if item["type"]=="shape" else LINES):
                action = submenu.addAction(msg(kind.title()))
                def change(checked=False, name=kind):
                    self.push_history()
                    if item["type"]=="line":
                        nodes = line_nodes(item)
                        first,last = nodes[0],nodes[-1]
                        item.pop("nodes",None)
                        item.pop("tangents",None)
                        item.update(shape=name,x=first.x(),y=last.y(),w=last.x()-first.x(),h=first.y()-last.y())
                        store_line_nodes(item,line_nodes(item))
                    item["shape"] = name
                    if name in ("circle","square"):
                        item["w"] = item["h"] = min(item["w"],item["h"])
                action.triggered.connect(change)
        if item.get("group"):
            menu.addAction(msg("Ungroup"),lambda:self.group_selection(True))
        if not self.selection_group and item.get("type")=="image":
            def replace_image():
                path,_ = QFileDialog.getOpenFileName(self,msg("Replace image"),str(Path.home()),
                                                     msg("{0} (*.png *.jpg *.jpeg *.webp *.bmp)",msg("Images")))
                if path:
                    pix = QPixmap(path)
                    if pix.isNull():
                        QMessageBox.warning(self,msg("Replace image"),msg("This image could not be opened."))
                        return
                    self.push_history()
                    self.image_cache[path] = pix
                    item["path"] = path
                    item.pop("image_colors",None)
            menu.addAction(msg("Replace image"),replace_image)
        if not self.selection_group and item.get("type","text")=="text":
            keys = ("font","font_family","color","bold","italic","underline","strikeout","alignment",
                    "opacity","letter_spacing","line_spacing")
            def copy_style():
                self.copied_style = {k:item[k] for k in keys if k in item}
                self.copied_style.update(font_weight=item.get("font_weight",400),outline_width=item.get("outline_width",0),outline_color=item.get("outline_color","#59356c"))
            def paste_style():
                self.push_history()
                item.update(self.copied_style)
                item["h"] = max(item["h"],self.required_text_height(item))
            menu.addAction(msg("Copy formatting"),copy_style)
            if getattr(self,"copied_style",None):
                menu.addAction(msg("Paste formatting"),paste_style)
        if len(self.items)>1:
            self.add_layer_actions(menu.addMenu(msg("Layers")),index)
        menu.addAction(msg("Copy"),self.copy_selected)
        paste = menu.addAction(msg("Paste"),lambda: self.paste_items(self.clipboard_item,x+18,y+18))
        paste.setEnabled(self.clipboard_item is not None)
        menu.addAction(msg("Duplicate"),self.duplicate_selected)
        menu.addAction(msg("Delete"),lambda: self.delete_selected())
        menu.exec(global_pos)
        self.selectionChanged.emit(self.selected)
        self.update()

    def erase_at(self,x,y):
        radius = self.pen_settings["eraser"]["thickness"]
        for index in range(len(self.items)-1,-1,-1):
            item = self.items[index]
            if not item.get("hidden") and item.get("type")=="stroke" and vector_hit(item,x,y,radius):
                if not self.eraser_recorded:
                    self.push_history()
                    self.eraser_recorded = True
                self.items.pop(index)
                self.selectionChanged.emit(-1)
                self.update()
                return

    def place_text(self,x,y):
        self.placing_text = False
        self.unsetCursor()
        x,y = max(0,min(740,x)),max(0,min(480,y))
        point = QPoint(round(x*self.width()/960),round(y*self.height()/540))
        sample = self.grab(QRect(point,QSize(1,1))).toImage()
        self.add_text(str(msg("New text")),x,y,220,60,36)
        item = self.items[self.selected]
        if not sample.isNull():
            item["color"] = self._auto_text_color(sample.pixelColor(0,0))
        self.start_inline_edit(item,point)
        self.inline_editor.selectAll()

    def mousePressEvent(self, event):
        self.stop_entry_reveal()
        self.pending_text_edit = None
        self.finish_inline_edit()
        if 0<=self.selected<len(self.items) and self.layer_locked(self.selected):
            self.release_selection()
        self.drag_origin = None
        x, y = self.scene_position(event.position())
        if self.placing_text and event.button()==Qt.LeftButton:
            self.place_text(x,y)
            return
        if event.button() == Qt.MouseButton.RightButton:
            self.placing_text = False
            self.open_item_menu(x,y,event.globalPosition().toPoint(),self.item_at_point(x,y))
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self.draw_tool:
            if self.draw_tool == "eraser":
                self.erasing = True
                self.eraser_recorded = False
                self.erase_at(x,y)
            else:
                self.stroke_points = [(x,y)]
                self.ink_preview = QPainterPath(QPointF(x,y))
            return

        hit = self.item_at_point(x,y)
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.toggle_selection(hit)
            return
        if self.selection_group and not any(self.items[i].get("locked") for i in self.selection_group):
            box = self.selection_bounds()
            for corner,anchor in ((box.topLeft(),box.bottomRight()),(box.bottomLeft(),box.topRight()),
                                  (box.topRight(),box.bottomLeft()),(box.bottomRight(),box.topLeft())):
                if (corner-QPointF(x,y)).manhattanLength()<12:
                    self.push_history()
                    self.group_resize = anchor,corner-anchor,[(self.items[i],dict(self.items[i])) for i in self.selection_group]
                    return
        if hit>=0 and self.items[hit].get("group") and hit not in self.selection_group:
            self.set_selection(self.members(hit))
        if len(self.selection_group)>1 and hit in self.selection_group:
            if any(self.items[i].get("locked") for i in self.selection_group):
                return
            self.group_bounds_start = self.selection_bounds()
            self.group_drag = (QPointF(x,y),[(self.items[i],self.items[i]["x"],self.items[i]["y"])
                                              for i in self.selection_group if not self.items[i].get("locked")])
            self.group_history = False
            return
        if not self.selection_group and 0 <= self.selected < len(self.items):
            item = self.items[self.selected]
            handle = self.hit_resize_handle(item, x, y)

            if handle:
                self.push_history()
                self.resizing = True
                self.active_handle = handle
                self.resize_reference = self.resize_measure(item)
                self.update()
                if item.get("type")=="line":
                    self.drag_nodes = line_nodes(item)
                    if item["shape"]=="curve":
                        saved = item.get("tangents")
                        self.drag_tangents = ([QPointF(x*item["w"],y*item["h"]) for x,y in saved]
                                              if saved else curve_tangents(self.drag_nodes))
                self.resize_start = (
                    item["x"], item["y"], item["w"],
                    item["h"], item["font"]
                )
                self.resize_mouse_start = (x, y)
                self.setCursor(self.resize_cursor(handle))
                return

        target = self.items[self.selected] if 0 <= self.selected < len(self.items) else None
        if (target is None or target is not self.layer_target or
                not QRectF(target["x"], target["y"], target["w"], target["h"]).contains(x, y)):
            self.layer_target = None
            self.selected = self.item_at_point(x, y)
        self.guides = []
        if self.selected < 0:
            self.marquee_start = QPointF(x,y)
            self.marquee_rect = QRectF(self.marquee_start,self.marquee_start)
            self.setFocus()
        if self.selected >= 0:
            item = self.items[self.selected]
            self.drag_origin = event.position().toPoint()
            self.dragging = True
            self.drag_offset = (x - item["x"], y - item["y"])
            self.drag_source_pos = (item["x"],item["y"])

        self.update()
        self.selectionChanged.emit(self.selected)

    def track_slide_hover(self,event):
        host = self.window()
        if not hasattr(host,"slide_strip"):
            return False
        strip = host.slide_strip
        point = strip.viewport().mapFromGlobal(event.globalPosition().toPoint())
        row = strip.indexAt(point).row() if strip.viewport().rect().contains(point) else -1
        if row!=self.transfer_row:
            self.hover_slide.stop()
            self.transfer_row = row
            if row>=0 and row!=host.design_index:
                self.hover_slide.start()
        if self.transfer:
            x,y = self.scene_position(event.position())
            self.transfer["point"] = (x-self.drag_offset[0],y-self.drag_offset[1])
            self.update()
        return row>=0 or bool(self.transfer)

    def visit_drag_slide(self):
        host = self.window()
        row = self.transfer_row
        if row<0 or row==host.design_index or not (self.dragging or self.transfer):
            return
        if not self.transfer:
            item = self.items[self.selected]
            item["x"],item["y"] = self.drag_source_pos
            index = next(i for i,obj in enumerate(self.saved_items()) if obj is item)
            self.transfer = {"source":host.design_index,"index":index,"item":dict(item),"point":None}
        self.transfer["point"] = None
        host.slide_strip.setCurrentRow(row)
        StudioCue.play(host.slide_strip.viewport(),"slide",host.slide_strip.visualItemRect(host.slide_strip.item(row)))

    def finish_slide_drag(self,point=None):
        transfer,self.transfer = self.transfer,None
        self.hover_slide.stop()
        self.transfer_row = -1
        host = self.window()
        source,index = transfer["source"],transfer["index"]
        if point is None or not self.rect().contains(point):
            host.slide_strip.setCurrentRow(source)
            self.update()
            return
        x,y = self.scene_position(QPointF(point))
        if source==host.design_index:
            self.push_history()
            item = self.items[index]
        else:
            original = host.design_pages[source]
            host.record_page_edit(original)
            item = original["items"].pop(index)
            original["selection"] = -1
            self.push_history()
            self.items.append(item)
            index = len(self.items)-1
            thumb = host.render_design_page(original,128,72)
            host.slide_strip.item(source).setIcon(QIcon(QPixmap.fromImage(thumb)))
        item["x"],item["y"] = x-self.drag_offset[0],y-self.drag_offset[1]
        item["_auto_base_x"] = item["x"]
        self.set_selection([index])
        host.capture_design_page()
        host.update_current_thumbnail()
        area = QRect(round(item["x"]*self.width()/960),round(item["y"]*self.height()/540),
                     round(item["w"]*self.width()/960),round(item["h"]*self.height()/540))
        StudioCue.play(self,"save",area.intersected(self.rect()))

    def mouseMoveEvent(self, event):
        if (self.transfer or (self.dragging and self.selected>=0 and not self.items[self.selected].get("group")
                              and self.items[self.selected].get("type")=="text")) and self.track_slide_hover(event):
            return
        if self.pending_text_edit:
            _,_,origin,_ = self.pending_text_edit
            if (event.position().toPoint()-origin).manhattanLength()>=QApplication.startDragDistance():
                self.pending_text_edit = None
        x, y = self.scene_position(event.position())

        if self.marquee_start is not None:
            self.update_marquee(x,y)
            return
        if self.group_resize is not None:
            anchor,vector,objects = self.group_resize
            ratio = max(.03,QPointF.dotProduct(QPointF(x,y)-anchor,vector)/max(1,QPointF.dotProduct(vector,vector)))
            for obj,base in objects:
                obj.update(x=anchor.x()+(base["x"]-anchor.x())*ratio,y=anchor.y()+(base["y"]-anchor.y())*ratio,
                           w=base["w"]*ratio,h=base["h"]*ratio,font=max(1,round(base.get("font",36)*ratio)))
                if "thickness" in base:
                    obj["thickness"] = base["thickness"]*ratio
                obj["_auto_base_x"],obj["_auto_base_w"] = obj["x"],obj["w"]
            self.update()
            return
        if self.group_drag is not None:
            origin, members = self.group_drag
            delta = QPointF(x,y)-origin
            if not self.group_history:
                if delta.manhattanLength()<3 or not members:
                    return
                self.push_history()
                self.group_history = True
            box = self.group_bounds_start
            xs,ys = self.get_snap_targets(self.selected)
            sx,gx = self.snap_axis(box.left()+delta.x(),box.width(),xs)
            sy,gy = self.snap_axis(box.top()+delta.y(),box.height(),ys)
            sx,sy = self.equal_gaps({"w":box.width(),"h":box.height()},sx,sy)
            delta = QPointF(sx-box.left(),sy-box.top())
            self.guides = [(axis,value) for axis,value in (("v",gx),("h",gy)) if value is not None]
            self.cue_center_guides()
            for item,px,py in members:
                item["x"],item["y"] = px+delta.x(),py+delta.y()
                item["_auto_base_x"] = item["x"]
            self.update()
            return
        if self.stroke_points:
            append_ink_segment(self.ink_preview,QPointF(*self.stroke_points[-1]),QPointF(x,y))
            self.stroke_points.append((x,y))
            self.update()
            return
        if self.erasing:
            self.erase_at(x,y)
            return
        if self.placing_text:
            self.setCursor(Qt.IBeamCursor)
            return
        if self.draw_tool:
            self.setCursor(Qt.CursorShape.CrossCursor)
            return
        if self.dragging and 0 <= self.selected < len(self.items):
            item = self.items[self.selected]

            if item.get("locked"):
                return
            if self.drag_origin is not None:
                if (event.position().toPoint() - self.drag_origin).manhattanLength() < QApplication.startDragDistance():
                    return
                self.push_history()
                self.drag_origin = None
            proposed_x = x - self.drag_offset[0]
            proposed_y = y - self.drag_offset[1]

            x_targets, y_targets = self.get_snap_targets(self.selected)
            snapped_x, vertical_guide = self.snap_axis(
                proposed_x, item["w"], x_targets
            )
            snapped_y, horizontal_guide = self.snap_axis(
                proposed_y, item["h"], y_targets
            )

            item["x"],item["y"] = self.equal_gaps(item,snapped_x,snapped_y)

            self.guides = []
            if vertical_guide is not None:
                self.guides.append(("v", vertical_guide))
            if horizontal_guide is not None:
                self.guides.append(("h", horizontal_guide))
            self.cue_center_guides()
            self.update()

        elif (
            self.resizing
            and self.resize_start is not None
            and 0 <= self.selected < len(self.items)
        ):
            item = self.items[self.selected]

            if item.get("type")=="line":
                points = self.drag_nodes.copy()
                i = int(self.active_handle[4:])
                dx,dy = x-self.resize_mouse_start[0],y-self.resize_mouse_start[1]
                points[i] = points[i] + QPointF(dx,dy)
                if item["shape"]=="elbow":
                    # Keep the end segments horizontal and the middle segment vertical.
                    if i in (0,3):
                        points[1 if i==0 else 2] = QPointF(points[1 if i==0 else 2].x(),points[i].y())
                    else:
                        points[3-i] = QPointF(points[i].x(),points[3-i].y())
                        end = 0 if i==1 else 3
                        points[end] = QPointF(points[end].x(),points[i].y())
                store_line_nodes(item,points)
                if item["shape"]=="curve":
                    item["tangents"] = [(t.x()/item["w"],t.y()/item["h"]) for t in self.drag_tangents]
                self.update()
                self.selectionChanged.emit(self.selected)
                return
            geometry = self.calculate_resized_geometry(
                self.resize_start,
                self.active_handle,
                x, y,
                self.resize_mouse_start
            )
            nx, ny, nw, nh, nf, resize_guides = self.snap_resized_geometry(
                self.resize_start, self.active_handle, geometry
            )

            if item.get("shape") in ("square","circle"):
                side = nh if self.active_handle in ("n","s") else nw
                if "n" in self.active_handle:
                    ny = self.resize_start[1] + self.resize_start[3] - side
                if "w" in self.active_handle:
                    nx = self.resize_start[0] + self.resize_start[2] - side
                nw = nh = side
            item["x"] = nx
            item["y"] = ny
            item["w"] = nw
            item["h"] = nh
            item["font"] = nf

            if item.get("type", "text") == "text" and self.active_handle in ("e", "w"):
                needed_height = self.required_text_height(item, nw)
                if needed_height > item["h"]:
                    item["h"] = needed_height

            self.guides = resize_guides
            self.cue_center_guides()
            self.update()

        else:
            handle = None

            if 0 <= self.selected < len(self.items):
                handle = self.hit_resize_handle(
                    self.items[self.selected], x, y
                )

            if handle:
                self.setCursor(self.resize_cursor(handle))
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)


    def mouseReleaseEvent(self, event):
        if event.button()==Qt.LeftButton:
            if self.transfer:
                self.finish_slide_drag(event.position().toPoint())
                return
            if self.transfer_row>=0 and self.dragging and self.selected>=0:
                self.items[self.selected]["x"],self.items[self.selected]["y"] = self.drag_source_pos
            self.hover_slide.stop()
            self.transfer_row = -1
        if event.button()==Qt.LeftButton and self.pending_text_edit:
            index,item,origin,started = self.pending_text_edit
            self.pending_text_edit = None
            if (0<=index<len(self.items) and self.items[index] is item
                    and (event.position().toPoint()-origin).manhattanLength()<QApplication.startDragDistance()
                    and (time.monotonic()-started)*1000<=QApplication.doubleClickInterval()):
                self.dragging = False
                self.drag_origin = None
                self.group_drag = None
                self.set_selection([index])
                self.start_inline_edit(item,origin)
                if item.get("type","text")=="text":
                    from PySide6.QtGui import QTextCursor
                    self.inline_editor.moveCursor(QTextCursor.End)
                event.accept()
                return
        self._centered_guides = set()
        if event.button()==Qt.MouseButton.LeftButton and self.marquee_start is not None:
            self.update_marquee(*self.scene_position(event.position()))
            group = {j for i in self.selection_group for j in self.members(i)}
            self.set_selection(group)
            self.selectionChanged.emit(self.selected)
            self.update()
            return
        if self.group_resize is not None:
            self.mouseMoveEvent(event)
            self.group_resize = None
            self.update()
            return
        if self.group_drag is not None:
            self.mouseMoveEvent(event)
            self.group_drag = None
            self.guides.clear()
            self.selectionChanged.emit(self.selected)
            return
        if event.button()==Qt.MouseButton.LeftButton and self.erasing:
            self.erasing = False
            return
        if event.button()==Qt.MouseButton.LeftButton and self.stroke_points:
            points, self.stroke_points = self.stroke_points, []
            points.append(self.scene_position(event.position()))
            if all(p==points[0] for p in points):
                points.append((points[0][0]+.01,points[0][1]+.01))
            xs,ys = zip(*points)
            x,y = min(xs),min(ys)
            w,h = max(1,max(xs)-x),max(1,max(ys)-y)
            self.push_history()
            self.items.append({"type":"stroke","tool":self.draw_tool,"font":36,"smooth":True,
                               "x":x,"y":y,"w":w,"h":h,
                               "points":[((px-x)/w,(py-y)/h) for px,py in points],
                               **self.pen_settings[self.draw_tool]})
            self.selectionChanged.emit(-1)
            self.update()
            return
        if (self.resizing and self.active_handle and self.active_handle.startswith("node")
                and 0 <= self.selected < len(self.items)):
            # The release may carry a newer pointer position than the last move.
            self.mouseMoveEvent(event)
        self.drag_origin = None
        was_interacting = self.dragging or self.resizing

        self.dragging = False
        self.resizing = False
        self.resize_start = None
        self.resize_mouse_start = None
        self.active_handle = None
        self.guides = []

        if was_interacting and 0 <= self.selected < len(self.items):
            item = self.items[self.selected]
            item["_auto_base_w"] = item["w"]
            item["_auto_base_x"] = item["x"]

            slide_rect = QRectF(0, 0, 960, 540)
            object_rect = QRectF(
                item["x"], item["y"], item["w"], item["h"]
            )

            if not slide_rect.intersects(object_rect):
                self.delete_selected(record_history=False)
                return

            self.selectionChanged.emit(self.selected)

        self.update()

    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.LeftButton and not event.modifiers() and not self.draw_tool:
            index = self.item_at_point(*self.scene_position(event.position()))
            if index>=0 and self.items[index].get("type","text") in ("text","shape"):
                self.mousePressEvent(event)
                if (self.selected==index and self.dragging) or index in self.selection_group:
                    self.pending_text_edit = (index,self.items[index],event.position().toPoint(),time.monotonic())
                return
        super().mouseDoubleClickEvent(event)

    def leaveEvent(self, event):
        if self.hovered != -1:
            self.hovered = -1
            self.update()

        self.setCursor(Qt.CursorShape.ArrowCursor)
        super().leaveEvent(event)

    def keyPressEvent(self, event):
        if (event.key()==Qt.Key.Key_G and event.modifiers() & Qt.KeyboardModifier.ControlModifier
                and getattr(self.window(),"settings",{}).get("shortcuts_enabled",True)):
            self.group_selection(bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            return
        if event.key() in (
            Qt.Key.Key_Delete,
            Qt.Key.Key_Backspace
        ):
            self.delete_selected()
        else:
            super().keyPressEvent(event)

class LiveIconButton(QPushButton):
    def __init__(self,kind,caption,action):
        super().__init__()
        from PySide6.QtCore import QVariantAnimation
        self.kind = kind
        self.navigation = kind in ("previous","next")
        diameter = 44 if self.navigation or kind=="playback" else 34
        self.setFixedSize(diameter,diameter)
        self.setCheckable(not self.navigation)
        self.setCursor(Qt.PointingHandCursor)
        set_caption(self,"setToolTip",caption)
        set_caption(self,"setAccessibleName",caption)
        self.pulse = QVariantAnimation(self)
        self.pulse.setDuration(240)
        self.pulse.setStartValue(0.0)
        self.pulse.setKeyValueAt(0.32,1.0)
        self.pulse.setEndValue(0.0)
        self.pulse.valueChanged.connect(lambda _:self.update())
        self.clicked.connect(self.animate_press)
        self.clicked.connect(action)

    def animate_press(self):
        if self.window().settings.get("animations_enabled",True):
            self.pulse.stop()
            self.pulse.start()

    def paintEvent(self,event):
        light = getattr(self.window(),"_theme_is_light",True)
        fill,ink,edge = ("#e9eaed","#33363d","#cdd0d6") if light else ("#2b2d32","#dce0e6","#45484f")
        if self.isChecked() or self.kind=="next":
            fill,ink,edge = "#685276","#f4f1f6","#685276"
        if not self.isEnabled():
            fill,ink,edge = ("#f0f1f2","#989ca5","#e2e3e6") if light else ("#25272a","#7d828b","#34363b")
        elif self.underMouse():
            fill = QColor(fill).lighter(108).name()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.translate(self.width()/2,self.height()/2)
        pulse = self.pulse.currentValue() or 0
        scale = 0.93 if self.isDown() else 1-0.09*pulse
        painter.scale(scale,scale)
        radius = self.width()/2-2
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(fill))
        painter.drawEllipse(QPointF(0,0),radius,radius)
        painter.setPen(QPen(QColor(ink),2.2,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        painter.setBrush(Qt.NoBrush)
        if self.navigation:
            direction = 1 if self.kind=="next" else -1
            painter.translate(direction*pulse*2,0)
            painter.drawLine(-8*direction,0,8*direction,0)
            path = QPainterPath(QPointF(2*direction,-6))
            path.lineTo(8*direction,0)
            path.lineTo(2*direction,6)
            painter.drawPath(path)
        elif self.kind=="playback" and not self.isChecked():
            triangle = QPainterPath(QPointF(-4.5,-7))
            triangle.lineTo(7,0)
            triangle.lineTo(-4.5,7)
            triangle.closeSubpath()
            painter.fillPath(triangle,QColor(ink))
        elif self.kind in ("hold","playback"):
            painter.drawLine(-3,-6,-3,6)
            painter.drawLine(3,-6,3,6)
        else:
            painter.drawRoundedRect(QRectF(-8,-6,16,11),2,2)
            painter.drawLine(-3,8,3,8)
            painter.drawLine(-7,6,7,-7)
        painter.end()


class RailButton(QPushButton):
    def __init__(self):
        super().__init__()
        self.setIconSize(QSize(25,25))
        self.motion = QPropertyAnimation(self,b"iconSize",self)
        self.motion.setDuration(165)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)

    def animate_icon(self,size):
        self.motion.stop()
        if self.window().settings.get("animations_enabled",True):
            self.motion.setStartValue(self.iconSize())
            self.motion.setEndValue(QSize(size,size))
            self.motion.start()
        else:
            self.setIconSize(QSize(size,size))

    def enterEvent(self,event):
        super().enterEvent(event)
        self.animate_icon(30)

    def leaveEvent(self,event):
        super().leaveEvent(event)
        self.animate_icon(25)


class DashboardTile(QWidget):
    """Keep the pointer target steady while its card rises inside the grid cell."""
    def __init__(self, card, height):
        super().__init__()
        self.card = card
        card.setParent(self)
        self.setFixedHeight(height + 14)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.lift = 0
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(165)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.motion.valueChanged.connect(self.position_card)
        self.shadow = QGraphicsDropShadowEffect(card)
        self.shadow.setColor(QColor(9, 7, 15, 75))
        self.shadow.setBlurRadius(7)
        self.shadow.setOffset(0, 2)
        card.setGraphicsEffect(self.shadow)

    def position_card(self, lift):
        self.lift = int(lift)
        self.card.setGeometry(5, 6 - self.lift, self.width() - 10, self.height() - 14)
        self.shadow.setOffset(0, 2 + self.lift)

    def resizeEvent(self, event):
        self.position_card(self.lift)

    def animate(self, target):
        self.motion.stop()
        if self.window().settings.get("animations_enabled", True):
            self.motion.setStartValue(self.lift)
            self.motion.setEndValue(target)
            self.motion.start()
        else:
            self.position_card(0)

    def enterEvent(self, event):
        self.animate(3)

    def leaveEvent(self, event):
        self.animate(0)


class DashboardGrid(QWidget):
    def __init__(self, column_width, limit):
        super().__init__()
        self.column_width = column_width
        self.limit = limit
        self.columns = 0
        self.tiles = []
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(8)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Maximum)

    def resizeEvent(self, event):
        self.arrange()

    def arrange(self):
        columns = min(self.limit, max(1, (self.width() + 8) // (self.column_width + 8)))
        if columns == self.columns:
            return
        self.columns = columns
        for index, tile in enumerate(self.tiles):
            self.grid.addWidget(tile, index // columns, index % columns)
        for index in range(self.limit):
            self.grid.setColumnStretch(index, int(index < columns))

    def add_card(self, card, height):
        self.arrange()
        tile = DashboardTile(card, height)
        index = len(self.tiles)
        self.tiles.append(tile)
        self.grid.addWidget(tile, index // self.columns, index % self.columns)

    def clear(self):
        for tile in self.tiles:
            self.grid.removeWidget(tile)
            tile.hide()
            tile.deleteLater()
        self.tiles.clear()


class SidebarToggle(QToolButton):
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        light = getattr(self.window(), "_theme_is_light", False)
        if self.underMouse() or self.hasFocus():
            painter.fillRect(self.rect(), QColor("#e5e7eb" if light else "#2e3035"))
        painter.translate(self.rect().center())
        ink = QColor("#50565d" if light else "#c5cbd1")
        painter.setPen(QPen(ink, 1.4))
        painter.drawRoundedRect(QRectF(-9,-6.5,18,13),2,2)
        painter.drawLine(QPointF(-3,-6),QPointF(-3,6))
        if self.isChecked():
            painter.fillRect(QRectF(-7,-4.5,2.5,9),ink)


class PresentationSearch(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(30)
        self.setMaximumWidth(660)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.field = QLineEdit(self)
        self.field.setObjectName("presentationSearchInput")
        self.field.setFrame(False)
        self.field.setClearButtonEnabled(True)
        set_caption(self.field,"setPlaceholderText",msg("Search presentations"))
        set_caption(self.field,"setAccessibleName",msg("Search presentations"))
        self.setFocusProxy(self.field)
        self.setCursor(Qt.IBeamCursor)
        self.field.installEventFilter(self)

    def resizeEvent(self,event):
        self.field.setGeometry(self.rect().adjusted(30,2,-8,-2))

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.field.setFocus(Qt.MouseFocusReason)

    def eventFilter(self,obj,event):
        if obj is self.field and event.type() in (QEvent.FocusIn,QEvent.FocusOut):
            self.update()
        return super().eventFilter(obj,event)

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(1,1,-1,-1)
        light = getattr(self.window(), "_theme_is_light", False)
        painter.setBrush(QColor("#ffffff" if light else "#202023"))
        outline = QColor("#c9c6ce" if light else "#414146")
        if self.field.hasFocus():
            outline = QColor("#80838b")
        painter.setPen(QPen(outline, 1))
        painter.drawRoundedRect(box, 6, 6)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor("#645d70" if light else "#bcb8c5"), 1.6))
        painter.drawEllipse(QPointF(14,13),4,4)
        painter.drawLine(17,16,21,20)
        painter.end()


class HomeSlideCover(QLabel):
    def paintEvent(self, event):
        pixmap = self.pixmap()
        if pixmap.isNull():
            return super().paintEvent(event)
        target = QRect(QPoint(), pixmap.size().scaled(self.size(), Qt.KeepAspectRatio))
        target.moveCenter(self.rect().center())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawPixmap(target, pixmap)
        painter.end()


class RecentSlidePreview(QFrame):
    def __init__(self, project_name, open_callback, parent=None):
        super().__init__(parent)
        self.project_name = project_name
        self.open_callback = open_callback
        self.current_index = 0
        self.setObjectName("recentActivityPreview")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        column = QVBoxLayout(self)
        column.setContentsMargins(12, 12, 12, 11)
        column.setSpacing(6)
        self.heading_row = QHBoxLayout()
        self.title = localized_widget(QLabel, project_name)
        self.title.setObjectName("recentName")
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.heading_row.addWidget(self.title, 1)
        column.addLayout(self.heading_row)
        self.metadata = QHBoxLayout()
        self.slide_name = QLabel()
        self.slide_name.setObjectName("recentTime")
        self.page_count = QLabel()
        self.page_count.setObjectName("recentCount")
        self.metadata.addWidget(self.slide_name)
        self.metadata.addStretch(1)
        self.metadata.addWidget(self.page_count)
        column.addLayout(self.metadata)
        for label in (self.title, self.slide_name, self.page_count):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedHeight(108)

    def enterEvent(self, event):
        if hasattr(self,"pin_button"):
            self.pin_button.show()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if hasattr(self,"pin_button"):
            self.pin_button.setVisible(self.pin_button.isChecked())
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.open_callback()
        super().mousePressEvent(event)


from PySide6.QtCore import QVariantAnimation
from PySide6.QtWidgets import QStyle, QStyleOptionTab, QStylePainter


class StudioCue(QWidget):
    @classmethod
    def play(cls, parent, kind, area):
        if not parent.isVisible() or not getattr(parent.window(),"settings",{}).get("animations_enabled",True):
            return
        if area.isEmpty():
            return
        for old in parent.findChildren(cls, options=Qt.FindChildOption.FindDirectChildrenOnly):
            if old.kind == kind:
                old.hide()
                old.deleteLater()
        cls(parent, kind, area)

    def __init__(self, parent, kind, area):
        super().__init__(parent)
        self.kind = kind
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setGeometry(area)
        self.snapshot = parent.grab(area) if kind in ("slide","remove") else None
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(650 if kind == "save" else 490)
        self.motion.setStartValue(0.0)
        self.motion.setEndValue(1.0)
        self.motion.valueChanged.connect(lambda _: self.update())
        self.motion.finished.connect(self.hide)
        self.motion.finished.connect(self.deleteLater)
        self.show()
        self.raise_()
        self.motion.start()

    def paintEvent(self, event):
        t = self.motion.currentValue()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1,1,-1,-1)
        p.setPen(QPen(QColor(161,93,221,round(215*(1-t))),2.6))
        if self.kind == "remove":
            center = r.center()
            p.fillRect(r,QColor(46,32,55,round(65*math.sin(math.pi*t))))
            p.setOpacity((1-t)**.8)
            scale = 1-.45*t*t
            target = QRectF(0,0,r.width()*scale,r.height()*scale)
            target.moveCenter(center)
            p.drawPixmap(target,self.snapshot,QRectF(self.snapshot.rect()))
            p.setOpacity(1)
            glow = QRadialGradient(center,18+55*t)
            glow.setColorAt(0,QColor(234,193,255,round(100*math.sin(math.pi*t))))
            glow.setColorAt(.58,QColor(168,94,218,round(67*(1-t))))
            glow.setColorAt(1,QColor(168,94,218,0))
            p.fillRect(r,glow)
            p.setPen(QPen(QColor(209,151,248,round(150*(1-t))),1.6))
            p.drawEllipse(center,12+55*t,7+18*t)
            for i in range(28):
                angle = i*2.39996
                radius = (12+i%7*6)*math.sin(t*math.pi*.65)
                point = center+QPointF(math.cos(angle)*radius*2.6,math.sin(angle)*radius*.55)
                p.setPen(QPen(QColor(194,123+i%4*15,241,round(215*(1-t))),1.8))
                p.drawLine(point,point+QPointF(3*math.cos(angle),2*math.sin(angle)))
        elif self.kind == "slide":
            inset = 3*(1-t)**2
            card = r.adjusted(inset,inset,-inset,-inset)
            p.fillRect(self.rect(),self.parentWidget().palette().base())
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawPixmap(card,self.snapshot,QRectF(self.snapshot.rect()))
            p.drawRoundedRect(card,5,5)
        elif self.kind == "group":
            inset = min(4,r.width()/6,r.height()/6)*(1-t)
            length = min(13,r.width()/3,r.height()/3)
            for x,dx in ((r.left(),1),(r.right(),-1)):
                for y,dy in ((r.top(),1),(r.bottom(),-1)):
                    corner = QPointF(x+dx*inset,y+dy*inset)
                    p.drawLine(corner,corner+QPointF(dx*length,0))
                    p.drawLine(corner,corner+QPointF(0,dy*length))
        elif self.kind in ("v","h"):
            vertical = self.kind == "v"
            length = r.height() if vertical else r.width()
            start = (length+38)*t-38
            point = lambda d: QPointF(self.width()/2,d) if vertical else QPointF(d,self.height()/2)
            p.drawLine(point(start),point(start+38))
        elif self.kind == "lock":
            x,y = r.right()-16,r.center().y()
            p.drawEllipse(QPointF(x,y),6+7*t,6+7*t)
            p.drawArc(QRectF(x-3,y-6-2*(1-t),6,8),0,180*16)
            p.drawRoundedRect(QRectF(x-5,y-1,10,7),2,2)
        elif self.kind == "save":
            p.fillRect(r,QColor(150,99,190,round(47*(1-t))))
        p.end()


class PinBurst(QWidget):
    def __init__(self, card):
        super().__init__(card)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setGeometry(card.rect())
        card.installEventFilter(self)
        self.motion = QVariantAnimation(self)
        self.motion.setStartValue(0.0)
        self.motion.setEndValue(1.0)
        self.motion.setDuration(650)
        self.motion.valueChanged.connect(self.update_frame)
        self.motion.finished.connect(self.hide)
        self.motion.finished.connect(self.deleteLater)
        self.show()
        self.raise_()
        self.motion.start()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize:
            self.setGeometry(obj.rect())
        return False

    def update_frame(self, value):
        self.update()

    def paintEvent(self, event):
        card = self.parentWidget()
        pin = card.pin_button
        origin = QPointF(pin.mapTo(card, pin.rect().center()))
        t = self.motion.currentValue()
        travel = 1 - (1-t)**2
        radius = 6 + travel * min(self.width()*.85, self.height()*1.8)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QPainterPath()
        bounds.addRoundedRect(QRectF(self.rect()), 14, 14)
        painter.setClipPath(bounds)
        glow = QRadialGradient(origin, radius)
        glow.setColorAt(0, QColor(211, 155, 255, int(115*(1-t))))
        glow.setColorAt(.74, QColor(151, 65, 255, int(69*(1-t))))
        glow.setColorAt(1, QColor(151, 65, 255, 0))
        painter.fillPath(bounds, glow)
        painter.setPen(QPen(QColor(193, 108, 255, int(188*(1-t)**1.3)), 1.6))
        painter.drawEllipse(origin, radius*.8, radius*.8)
        for i in range(22):
            angle = i*2.39996
            direction = QPointF(math.cos(angle), math.sin(angle))
            distance = radius*(.4 + (i*7 % 13)/20)
            painter.setPen(QPen(QColor(223, 170+i%4*12, 255, int(230*(1-t))), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            tip = origin + direction*distance
            painter.drawLine(tip, tip-direction*(2+6*(1-t)))


class FontPicker(QComboBox):
    aboutToOpen = Signal()

    def __init__(self):
        super().__init__()
        from PySide6.QtGui import QFontDatabase
        from PySide6.QtWidgets import QListView
        view = QListView()
        view.installEventFilter(self)
        view.setUniformItemSizes(True)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        view.setMinimumWidth(295)
        self.setView(view)
        view.setItemDelegate(FontPreviewDelegate(view))
        self.setMaxVisibleItems(10)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.addItems(QFontDatabase.families())

    def eventFilter(self,watched,event):
        if event.type()==QEvent.ShortcutOverride and event.key()==Qt.Key_Escape:
            event.accept()
            return True
        return super().eventFilter(watched,event)

    def event(self,event):
        if event.type() in (QEvent.ShortcutOverride,QEvent.KeyPress) and event.key()==Qt.Key_Escape and self.view().isVisible():
            if event.type()==QEvent.KeyPress:
                self.hidePopup()
            event.accept()
            return True
        return super().event(event)

    def paintEvent(self,event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(self.palette().buttonText().color(),1.7))
        x,y = self.width()-12,self.height()//2
        painter.drawLine(x-4,y-2,x,y+2)
        painter.drawLine(x,y+2,x+4,y-2)
        painter.end()

    def showPopup(self):
        self.aboutToOpen.emit()
        super().showPopup()


class TypographySizeBox(QSpinBox):
    def paintEvent(self,event):
        from PySide6.QtWidgets import QStyleOptionSpinBox,QStyle
        super().paintEvent(event)
        opt = QStyleOptionSpinBox()
        self.initStyleOption(opt)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(self.palette().buttonText().color(),1.5))
        for control,direction in ((QStyle.SC_SpinBoxUp,-1),(QStyle.SC_SpinBoxDown,1)):
            center = self.style().subControlRect(QStyle.CC_SpinBox,opt,control,self).center()
            x,y = center.x(),center.y()
            painter.drawLine(x-3,y-direction,x,y+direction)
            painter.drawLine(x,y+direction,x+3,y-direction)
        painter.end()


class FontPreviewDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(272,32)

    def paint(self,painter,option,index):
        from PySide6.QtWidgets import QStyleOptionViewItem, QStyle
        from PySide6.QtGui import QPalette
        styled = QStyleOptionViewItem(option)
        self.initStyleOption(styled,index)
        family = styled.text
        styled.text = ""
        view = option.widget
        view.style().drawControl(QStyle.CE_ItemViewItem,styled,painter,view)
        selected = bool(option.state & QStyle.State_Selected)
        painter.save()
        painter.setPen(option.palette.color(QPalette.HighlightedText if selected else QPalette.Text))
        bounds = option.rect.adjusted(10,0,-10,0)
        name = bounds.adjusted(0,0,-58,0)
        painter.setFont(view.font())
        painter.drawText(name,Qt.AlignVCenter|Qt.AlignLeft,
                         painter.fontMetrics().elidedText(family,Qt.ElideRight,name.width()))
        painter.setFont(QFont(family,13))
        painter.drawText(bounds.adjusted(name.width()+6,0,0,0),Qt.AlignVCenter|Qt.AlignRight,"Aa")
        painter.restore()


def music_path(track,folder):
    source = Path(track["path"])
    if source.is_absolute():
        return source
    if folder is None or len(source.parts)!=2 or source.parts[0]!="audio":
        raise ValueError("Invalid audio path")
    return folder/source


class SlideMusic(QObject):
    def __init__(self,parent):
        super().__init__(parent)
        self.player = None
        self.key = None

    def clear(self):
        from PySide6.QtCore import QUrl
        if self.player:
            self.player.stop()
            self.player.setSource(QUrl())
        self.key = None

    def enter(self,key,track,folder):
        if key==self.key:
            return
        self.clear()
        self.key = key
        if not track or not track.get("path"):
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtMultimedia import QAudioOutput,QMediaPlayer
        if self.player is None:
            self.player = QMediaPlayer(self)
            self.player.playingChanged.connect(self.playingChanged)
            self.output = QAudioOutput(self)
            self.player.setAudioOutput(self.output)
            self.player.errorOccurred.connect(lambda error,message: self.failed.emit(message))
        self.output.setVolume(max(0,min(100,track.get("volume",70)))/100)
        self.player.setLoops(-1 if track.get("loop") else 1)
        self.player.setSource(QUrl.fromLocalFile(str(music_path(track,folder))))
        if track.get("autoplay",True):
            self.player.play()

    failed = Signal(str)
    playingChanged = Signal(bool)

    def toggle(self):
        if self.player and not self.player.source().isEmpty():
            if self.player.isPlaying():
                self.player.pause()
            else:
                self.player.play()


class SlidePlaylist(QDialog):
    extensions = {".mp3",".wav",".m4a",".aac",".ogg",".flac",".opus",".wma",".aif",".aiff",".mp4",".webm"}

    def __init__(self, owner, tracks, editable=False, single_track=False):
        super().__init__(owner, Qt.Window)
        self.setWindowTitle(msg("Slide music" if single_track else "Presentation music"))
        self.single_track = single_track
        self.resize(348,268)
        self.tracks = deepcopy(tracks)
        self.owner = owner
        self.editable = editable
        layout = QVBoxLayout(self)
        self.rows = QListWidget()
        self.rows.addItems([t.get("name",Path(t["path"]).name) for t in self.tracks])
        layout.addWidget(self.rows)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        def button(label, callback):
            b = QPushButton(label)
            b.clicked.connect(callback)
            controls.addWidget(b)
            return b
        if editable:
            button("+",self.browse).setToolTip(msg("Choose music"))
            button("−",self.remove).setToolTip(msg("Remove"))
            button(str(msg("Apply")),self.accept)
            self.setAcceptDrops(True)
            self.rows.viewport().setAcceptDrops(False)
        self.rows.setSelectionMode(QListWidget.SingleSelection)
        if not editable:
            self.audio = SlideMusic(self)
            self.slider = QSlider(Qt.Horizontal)
            self.slider.setAccessibleName(msg("Seek"))
            self.slider.setEnabled(False)
            layout.insertWidget(1,self.slider)
            self.slider.sliderMoved.connect(self.seek)
            self.slider.sliderReleased.connect(lambda:self.seek(self.slider.value()))
            self.play = button("▶",self.toggle)
            self.play.setAccessibleName(msg("Play / pause"))
            button("−10 s",lambda:self.seek(max(0,self.slider.value()-10000)))
            self.time = QLabel("0:00 / 0:00")
            controls.addWidget(self.time)
            controls.addStretch()
            self.rows.itemClicked.connect(lambda item:self.start(self.rows.row(item)))
            self.rows.itemActivated.connect(lambda item:self.start(self.rows.row(item)))
            self.audio.failed.connect(lambda error:QMessageBox.warning(self,msg("Slide playlist"),error))
            self.audio.playingChanged.connect(lambda playing:self.play.setText("Ⅱ" if playing else "▶"))
            self.finished.connect(lambda _:self.audio.clear())
        light = owner._theme_is_light
        bg,card,ink,edge = ("#f6f7f8","#ffffff","#252830","#d9dce1") if light else ("#191b1f","#23262b","#e2e5eb","#373b42")
        self.setStyleSheet(owner.borderless_buttons(f"QDialog {{background:{bg};}} QListWidget,QPushButton {{background:{card};color:{ink};border:1px solid {edge};border-radius:6px;padding:4px;}} QListWidget::item {{padding:5px;}} QLabel {{color:{ink};}}"))

    def closeEvent(self,event):
        if not self.editable:
            self.audio.clear()
        super().closeEvent(event)

    def seek(self,position):
        if self.audio.player and self.audio.player.isSeekable():
            self.audio.player.setPosition(position)

    def refresh_time(self,*_):
        player = self.audio.player
        position,duration = player.position(),max(0,player.duration())
        self.slider.setRange(0,duration)
        self.slider.setEnabled(player.isSeekable() and duration>0)
        if not self.slider.isSliderDown():
            self.slider.setValue(position)
        def stamp(ms):
            minutes,seconds = divmod(ms//1000,60)
            return f"{minutes}:{seconds:02d}"
        self.time.setText(f"{stamp(position)} / {stamp(duration)}")

    def start(self,index):
        if not 0 <= index < len(self.tracks):
            return
        track = self.tracks[index]
        key = track["path"]
        first = self.audio.player is None
        self.audio.enter(key,{**track,"autoplay":True,"loop":False},self.owner.active_project_path)
        if first:
            self.audio.player.positionChanged.connect(self.refresh_time)
            self.audio.player.durationChanged.connect(self.refresh_time)
            self.audio.player.seekableChanged.connect(self.refresh_time)
        self.audio.player.play()
        self.refresh_time()

    def toggle(self):
        if self.audio.key is None and self.tracks:
            index = max(0,self.rows.currentRow())
            self.rows.setCurrentRow(index)
            self.start(index)
        else:
            self.audio.toggle()

    def append_paths(self,paths):
        eligible = [p for p in map(Path,paths) if p.is_file() and p.suffix.lower() in self.extensions]
        if self.single_track and eligible:
            self.tracks.clear()
            self.rows.clear()
            eligible = eligible[:1]
        for path in eligible:
            self.tracks.append({"name":path.name,"path":str(path)})
            self.rows.addItem(path.name)

    def browse(self):
        pattern = " ".join("*"+s for s in sorted(self.extensions))
        filters = f"{msg('Audio files')} ({pattern});;{msg('All files')} (*)"
        if self.single_track:
            path,_ = QFileDialog.getOpenFileName(self,msg("Choose music"),str(Path.home()/"Downloads"),filters)
            self.append_paths([path] if path else [])
        else:
            paths,_ = QFileDialog.getOpenFileNames(self,msg("Choose music"),str(Path.home()/"Downloads"),filters)
            self.append_paths(paths)

    def dragEnterEvent(self,event):
        if self.editable and event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self,event):
        if self.editable:
            self.append_paths(url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile())
            event.acceptProposedAction()

    def remove(self):
        index = self.rows.currentRow()
        if index >= 0:
            del self.tracks[index]
            self.rows.takeItem(index)


class OperatorNote(QTextEdit):
    def event(self,event):
        if event.type()==QEvent.ShortcutOverride and (event.text() or event.key() in (Qt.Key_Left,Qt.Key_Right,Qt.Key_PageUp,Qt.Key_PageDown)):
            event.accept()
            return True
        return super().event(event)


class StageAudio(QFrame):
    def __init__(self,window):
        super().__init__()
        self.setObjectName("controlDeck")
        self.audio = SlideMusic(self)
        self.audio.failed.connect(lambda error:window.statusBar().showMessage(error,8000))
        self.fade = QVariantAnimation(self)
        self.fade.valueChanged.connect(lambda value:self.audio.output.setVolume(float(value)))
        self.fade.finished.connect(self.finish_fade)
        self.stop_after_fade = False
        row = QHBoxLayout(self)
        row.setContentsMargins(12,5,12,5)
        row.addWidget(localized_widget(QLabel,msg("Stage music")))
        choose = localized_widget(QPushButton,msg("Choose music"))
        choose.clicked.connect(self.choose)
        row.addWidget(choose)
        self.name = QLabel()
        self.name.setTextFormat(Qt.PlainText)
        self.name.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        row.addWidget(self.name,1)
        self.play = QToolButton()
        self.play.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        set_caption(self.play,"setToolTip",msg("Play / pause music"))
        set_caption(self.play,"setAccessibleName",msg("Play / pause music"))
        self.play.clicked.connect(self.toggle)
        self.audio.playingChanged.connect(self.reflect_playback,Qt.QueuedConnection)
        row.addWidget(self.play)
        self.volume = QSlider(Qt.Horizontal)
        self.volume.setRange(0,100)
        self.volume.setValue(70)
        self.volume.setMaximumWidth(130)
        set_caption(self.volume,"setAccessibleName",msg("Volume"))
        self.volume.valueChanged.connect(self.adjust)
        row.addWidget(self.volume)
        self.duck = localized_widget(QPushButton,msg("Lower music"))
        self.duck.setCheckable(True)
        self.duck.toggled.connect(lambda _:self.ramp(self.level(),650))
        row.addWidget(self.duck)
        self.end = localized_widget(QPushButton,msg("Fade out"))
        self.end.clicked.connect(lambda:self.ramp(0,1500,True))
        row.addWidget(self.end)
        self.clear()

    def reflect_playback(self,playing):
        self.play.setIcon(self.style().standardIcon(QStyle.SP_MediaPause if playing else QStyle.SP_MediaPlay))

    def choose(self):
        from PySide6.QtCore import QStandardPaths
        name,_ = QFileDialog.getOpenFileName(self,msg("Choose music"),QStandardPaths.writableLocation(QStandardPaths.DownloadLocation),
                                              f"{msg('Audio files')} (*.mp3 *.wav *.m4a *.aac *.ogg *.flac *.opus *.wma);;{msg('All files')} (*)")
        if name:
            self.load_track(name)

    def load_track(self,path):
        self.clear()
        self.audio.enter(path,{"path":str(path),"autoplay":False,"volume":self.volume.value()},None)
        self.name.setText(Path(path).stem)
        for control in (self.play,self.volume,self.duck,self.end):
            control.setEnabled(True)

    def level(self):
        return self.volume.value()/100 * (0.25 if self.duck.isChecked() else 1)

    def adjust(self,*_):
        self.fade.stop()
        if self.audio.player:
            self.audio.output.setVolume(self.level())

    def toggle(self):
        self.adjust()
        self.audio.toggle()

    def ramp(self,target,duration,stop=False):
        if not self.audio.key:
            return
        self.fade.stop()
        self.stop_after_fade = stop
        self.fade.setDuration(duration)
        self.fade.setStartValue(self.audio.output.volume())
        self.fade.setEndValue(float(target))
        self.fade.start()

    def finish_fade(self):
        if self.stop_after_fade:
            self.audio.player.pause()
            self.audio.player.setPosition(0)

    def clear(self):
        self.fade.stop()
        self.audio.clear()
        self.duck.setChecked(False)
        self.name.clear()
        for control in (self.play,self.volume,self.duck,self.end):
            control.setEnabled(False)


def transition_overlay(widget, style):
    previous = getattr(widget,"_transition_layer",None)
    if previous:
        previous.hide()
        previous.deleteLater()
        widget._transition_layer = None
    if style not in ("fade","slide") or not widget.isVisible():
        return
    old = widget.grab()
    layer = QLabel(widget)
    layer.setAttribute(Qt.WA_TransparentForMouseEvents)
    layer.setPixmap(old)
    layer.setGeometry(widget.rect())
    widget._transition_layer = layer
    layer.show()
    if style == "fade":
        effect = QGraphicsOpacityEffect(layer)
        layer.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect,b"opacity",layer)
        animation.setStartValue(1.0)
        animation.setEndValue(0.0)
    else:
        animation = QPropertyAnimation(layer,b"pos",layer)
        animation.setStartValue(QPoint())
        animation.setEndValue(QPoint(-widget.width(),0))
    animation.setDuration(320)
    animation.setEasingCurve(QEasingCurve.OutCubic)
    def finish():
        if widget._transition_layer is layer:
            widget._transition_layer = None
        layer.deleteLater()
    animation.finished.connect(finish)
    animation.start()


class DesignPreview(QDialog):
    def __init__(self,editor,pages,start):
        super().__init__(editor)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.editor,self.pages,self.index = editor,pages,start
        self.renderer = SlideCanvas()
        self.renderer.setParent(self)
        self.renderer.hide()
        self.renderer.motion = SlideMotion(self.renderer)
        self.renderer.motion.changed.connect(self.render_frame)
        self.renderer.shape_animation.valueChanged.connect(lambda _: self.render_frame())
        self.finished.connect(lambda _: self.renderer.shape_animation.stop())
        self.finished.connect(lambda _:self.renderer.motion.sync([]))
        self.pixmap = QPixmap()
        self.show_page()

    def show_page(self):
        if self.editor.settings.get("animations_enabled",True):
            transition_overlay(self,self.pages[self.index].get("transition"))
        page = self.pages[self.index]
        self.renderer.motion.sync([])
        self.renderer.items = page["items"]
        self.renderer.background = page["background"]
        self.renderer.background_image = page.get("background_image","")
        self.renderer.motion.sync(self.renderer.items)
        if self.editor.settings.get("animations_enabled", True):
            self.renderer.play_shape_entrance()
        self.render_frame()

    def render_frame(self):
        image = self.editor.create_slide_image(1280,720,self.renderer)
        self.pixmap = QPixmap.fromImage(image)
        self.update()

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.fillRect(self.rect(),Qt.GlobalColor.black)
        size = self.pixmap.size().scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatio)
        target = QRect(QPoint(0,0),size)
        target.moveCenter(self.rect().center())
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(target,self.pixmap)
        painter.end()

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_V:
            for clip in self.renderer.motion.clips.values():
                if clip.player:
                    if clip.player.isPlaying():
                        clip.player.pause()
                    else:
                        clip.player.play()
            return
        if event.key() in (Qt.Key.Key_Right,Qt.Key.Key_Space,Qt.Key.Key_PageDown):
            self.index = min(len(self.pages)-1,self.index+1)
        elif event.key() in (Qt.Key.Key_Left,Qt.Key.Key_PageUp):
            self.index = max(0,self.index-1)
        else:
            super().keyPressEvent(event)
            return
        self.show_page()


class SlideStrip(QListWidget):
    moved = Signal(int,int)

    def dropEvent(self,event):
        if event.source() is not self:
            event.ignore()
            return
        source = self.currentRow()
        point = event.position().toPoint()
        row = self.indexAt(point).row()
        target = self.count() if row < 0 else row + (point.y() > self.visualItemRect(self.item(row)).center().y())
        target -= target > source
        event.ignore()
        if 0 <= source < self.count() and source != target:
            self.moved.emit(source,target)


class TransientRowDelegate(QStyledItemDelegate):
    def paint(self,painter,option,index):
        if not index.data(Qt.UserRole+10):
            super().paint(painter,option,index)


class LayerList(QListWidget):
    def __init__(self):
        super().__init__()
        self.setItemDelegate(TransientRowDelegate(self))

    def startDrag(self,actions):
        from PySide6.QtGui import QDrag
        from PySide6.QtCore import QPersistentModelIndex
        index = self.currentIndex()
        if not index.isValid(): return
        tracked = QPersistentModelIndex(index)
        rect = self.visualRect(index)
        drag = QDrag(self)
        drag.setMimeData(self.model().mimeData([index]))
        drag.setPixmap(self.viewport().grab(rect))
        drag.setHotSpot(self.viewport().mapFromGlobal(QCursor.pos())-rect.topLeft())
        self.model().setData(index,True,Qt.UserRole+10)
        try:
            drag.exec(actions,Qt.MoveAction)
        finally:
            if tracked.isValid():
                self.item(tracked.row()).setData(Qt.UserRole+10,None)
            drag.deleteLater()

    groupingRequested = Signal(bool)
    toggleRequested = Signal(int)
    visibilityRequested = Signal(int)

    def mousePressEvent(self,event):
        row = self.itemAt(event.position().toPoint())
        if row and event.button()==Qt.MouseButton.LeftButton:
            idx = row.data(Qt.ItemDataRole.UserRole)
            if event.position().x() < self.visualItemRect(row).left()+30:
                self.visibilityRequested.emit(idx)
                return
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.toggleRequested.emit(idx)
                return
        super().mousePressEvent(event)

    reorderRequested = Signal(int, int)
    deleteRequested = Signal()

    def keyPressEvent(self,event):
        if (event.key()==Qt.Key.Key_G and event.modifiers() & Qt.KeyboardModifier.ControlModifier
                and getattr(self.window(),"settings",{}).get("shortcuts_enabled",True)):
            self.groupingRequested.emit(bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            return
        if event.key()==Qt.Key.Key_Delete and self.currentItem():
            self.deleteRequested.emit()
            return
        super().keyPressEvent(event)

    def dropEvent(self, event):
        if event.source() is not self or self.currentRow() < 0:
            event.ignore()
            return
        source = self.currentRow()
        target = self.indexAt(event.position().toPoint()).row()
        if target < 0:
            target = self.count()
        elif self.dropIndicatorPosition() == QAbstractItemView.DropIndicatorPosition.BelowItem:
            target += 1
        if target > source:
            target -= 1
        # The canvas stores its frontmost object last.
        event.ignore()
        if target != source:
            self.reorderRequested.emit(self.item(source).data(Qt.ItemDataRole.UserRole), source - target)


class ProjectRows(QListWidget):
    removeRequested = Signal()
    menuRequested = Signal(QPoint)

    def __init__(self):
        super().__init__()
        self.setItemDelegate(TransientRowDelegate(self))
        self.setContextMenuPolicy(Qt.PreventContextMenu)

    def animate_removal(self,row):
        from PySide6.QtCore import QPersistentModelIndex
        area = self.visualItemRect(row)
        if not self.viewport().rect().intersects(area): return False
        cue = StudioCue(self.viewport(),"remove",area)
        tracked = QPersistentModelIndex(self.indexFromItem(row))
        row.setData(Qt.UserRole+10,True)
        row.setFlags(Qt.NoItemFlags)
        collapse = QVariantAnimation(self)
        collapse.setDuration(360)
        collapse.setStartValue(row.sizeHint().height())
        collapse.setEndValue(1)
        collapse.setEasingCurve(QEasingCurve.Type.InOutCubic)
        def shrink(height):
            if tracked.isValid():
                self.item(tracked.row()).setSizeHint(QSize(0,height))
                self.doItemsLayout()
        def finish():
            if tracked.isValid(): self.takeItem(tracked.row())
            collapse.deleteLater()
        collapse.valueChanged.connect(shrink)
        collapse.finished.connect(finish)
        cue.motion.finished.connect(collapse.start)
        return True

    def mouseReleaseEvent(self,event):
        super().mouseReleaseEvent(event)
        if event.button()==Qt.RightButton:
            self.menuRequested.emit(event.position().toPoint())

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Delete:
            if not event.isAutoRepeat():
                self.removeRequested.emit()
            event.accept()
        elif event.key()==Qt.Key_Menu and self.currentItem():
            self.menuRequested.emit(self.visualItemRect(self.currentItem()).center())
        else:
            super().keyPressEvent(event)


class WorkspacePages(QStackedWidget):
    def minimumSizeHint(self):
        page = self.currentWidget()
        return page.minimumSizeHint().expandedTo(page.minimumSize()) if page else QSize()

    def sizeHint(self):
        page = self.currentWidget()
        return page.sizeHint() if page else QSize()


class LibraryGrip(QWidget):
    resized = Signal(int)

    def __init__(self, rail):
        super().__init__(rail)
        self.rail = rail
        self.start = None
        self.setFixedWidth(10)
        self.setCursor(Qt.SplitHCursor)
        self.setToolTip(str(msg("Resize sidebar")))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#90949c" if self.underMouse() else "#757982"))
        for offset in (-5, 0, 5):
            painter.drawEllipse(QPointF(self.width()/2, self.height()/2 + offset), 1.3, 1.3)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start = event.globalPosition().x(), self.rail.width()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.start is not None:
            origin, width = self.start
            self.resized.emit(round(width + event.globalPosition().x() - origin))

    def mouseReleaseEvent(self, event):
        self.start = None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start = None
            self.resized.emit(210 if self.rail.width() < 140 else 58)


class LibraryViewport(QScrollArea):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh_corners()

    def refresh_corners(self):
        from PySide6.QtGui import QRegion
        if self.property("libraryCorners"):
            outline = QPainterPath()
            outline.addRoundedRect(QRectF(self.rect()), 12, 12)
            self.setMask(QRegion(outline.toFillPolygon().toPolygon()))
        else:
            self.clearMask()


class WorkspaceTabBar(QTabBar):
    detachRequested = Signal(int)

    def mousePressEvent(self, event):
        index = self.tabAt(event.position().toPoint())
        self._drag_key = self.tabData(index) if index > 0 and event.button() == Qt.LeftButton else None
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        key = getattr(self, "_drag_key", None)
        self._drag_key = None
        outside = not self.rect().adjusted(-20, -20, 20, 20).contains(event.position().toPoint())
        super().mouseReleaseEvent(event)
        if key and outside and event.button() == Qt.LeftButton:
            index = next((i for i in range(1, self.count()) if self.tabData(i) == key), -1)
            if index > 0:
                self.detachRequested.emit(index)

    def contextMenuEvent(self, event):
        index = self.tabAt(event.pos())
        if index > 0:
            menu = presentation_menu(self)
            action = menu.addAction(str(msg("Move to new window")))
            if menu.exec(event.globalPos()) is action:
                self.detachRequested.emit(index)
            menu.deleteLater()

    def addTab(self, title):
        index = super().addTab(title)
        if index:
            button = QToolButton(self)
            button.setText("×")
            button.setFixedSize(22, 22)
            set_caption(button, "setAccessibleName", msg("Close tab"))
            set_caption(button, "setToolTip", msg("Close tab"))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setObjectName("workspaceTabClose")
            side = QTabBar.ButtonPosition.RightSide
            self.setTabButton(index, side, button)
            def close():
                current = next((i for i in range(self.count()) if self.tabButton(i, side) is button), -1)
                if current > 0:
                    self.tabCloseRequested.emit(current)
            button.clicked.connect(close)
        return index

    def tabSizeHint(self, index):
        size = super().tabSizeHint(index)
        size.setWidth(66 if self.tabData(index) == "__home__" or index == 0 else max(112, min(216, size.width())))
        return size


LIVE_TAB = "__live_control__"


class StageOne(QMainWindow):
    secondary_windows = set()

    def __init__(self, startup_progress=None, *, secondary=False, live_window=False):
        super().__init__()
        self.live_window = live_window
        if secondary:
            self.setAttribute(Qt.WA_DeleteOnClose)

        if sys.platform == "win32":
            self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        set_caption(self, 'setWindowTitle', "SHINE UP")
        self.setWindowIcon(QIcon(brand_logo()))
        self.resize(1450, 850)
        self.setMinimumSize(330, 270)

        IMAGE_DIR.mkdir(parents=True, exist_ok=True)

        PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        self.projects_dir = PROJECTS_DIR
        self.home_recent_file = self.projects_dir / "recent_presentations.json"
        try:
            recent = json.loads(self.home_recent_file.read_text(encoding="utf-8"))
            recent = {"recent":recent} if isinstance(recent,list) else recent
            self.home_recent = recent.get("recent",[])
            self.pinned_projects = recent.get("pinned",[])
            self.last_pages = recent.get("pages",{})
        except (OSError,ValueError,AttributeError):
            self.home_recent,self.pinned_projects,self.last_pages = [],[],{}
        self.home_names = {}
        self.settings_file = SETTINGS_FILE
        self.settings = self.load_settings()
        set_ui_language(self.settings.get("language", "tr"))
        self.settings_default_color = QColor("#FFFFFF")
        self.active_project_path = None
        self.project_playlist = []

        excluded_assets = {
            "shineuplogo.png", "s.png", "sparkle.jpeg", "s-before-sphere.png",
            "s-before-edge-clean.png", "s-white-background.png",
        }
        self.slides = sorted(
            [
                p for p in IMAGE_DIR.iterdir()
                if p.is_file()
                and p.suffix.lower() in IMAGE_EXTENSIONS
                and p.name.lower() not in excluded_assets
            ],
            key=lambda p: p.name.lower()
        )

        last_project_file = PROJECTS_DIR / "last_active.json"
        if self.settings.get("reopen_last_project", True) and last_project_file.is_file():
            try:
                last_data = json.loads(
                    last_project_file.read_text(encoding="utf-8")
                )
                folder_name = Path(last_data.get("folder", "")).name
                project_path = PROJECTS_DIR / folder_name
                manifest_path = project_path / "project.json"
                if (folder_name and project_path.is_dir()
                        and manifest_path.is_file()):
                    manifest = json.loads(
                        manifest_path.read_text(encoding="utf-8")
                    )
                    slide_dir = project_path / "slides"
                    entries = manifest.get("slides", [])
                    loaded = [
                        slide_dir / Path(entry).name
                        for entry in entries
                        if isinstance(entry, str)
                        and Path(entry).name == entry
                        and (slide_dir / entry).is_file()
                    ]
                    self.active_project_path = project_path
                    self.slides = loaded
            except (OSError, ValueError, TypeError):
                self.active_project_path = None

        self.recent_activity_file = PROJECTS_DIR / "recent_activity.json"
        self.recent_slides = []
        try:
            recent_data = json.loads(
                self.recent_activity_file.read_text(encoding="utf-8")
            )
            for entry in recent_data.get("items", []):
                if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
                    continue
                slide_path = Path(entry["path"])
                if slide_path.is_file() and slide_path.suffix.lower() in IMAGE_EXTENSIONS:
                    self.recent_slides.append({
                        "path": str(slide_path),
                        "name": slide_path.name,
                        "project": str(entry.get("project", "Workspace")),
                    })
        except (OSError, ValueError, TypeError):
            self.recent_slides = []

        self.selected_index = 0
        self.output_index = -1
        self.output_path = None
        self.held = False
        self.is_black = False

        if startup_progress:
            startup_progress(1)
        from PySide6.QtCore import QStandardPaths
        self.recovery_dir = Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)) / "ShineUp" / "Recovery"
        self.recovery_paths = {}
        self.recovery_last = {}
        self.build_interface(startup_progress)
        self.recovery_timer = QTimer(self)
        self.recovery_timer.timeout.connect(self.save_recovery_copy)
        self.recovery_timer.start(15000)
        if not secondary and not live_window:
            QTimer.singleShot(500,self.recover_drafts)
        self.apply_theme()
        self.pages.currentChanged.connect(
            self.handle_page_changed
        )
        style_hints = QApplication.instance().styleHints()
        if hasattr(style_hints, "colorSchemeChanged"):
            style_hints.colorSchemeChanged.connect(
                lambda _scheme: self.apply_theme()
                if self.settings.get("theme_mode") == "system" else None
            )
        self.setup_loading_overlay()


        self.shortcuts = []
        app_shortcuts = [
            ("Right", self.next_slide), ("Left", self.previous_slide),
            ("PageDown", self.next_slide), ("PageUp", self.previous_slide),
            ("B", self.toggle_blackout), ("H", self.toggle_hold), ("Escape", self.restore_output),
            ("Ctrl+N", self.open_create_hub), ("Ctrl+Shift+N", self.start_blank_slide),
            ("Ctrl+O", self.open_projects), ("Ctrl+S", self.save_project_from_page),
            ("Ctrl+Shift+S", self.save_created_slide),
            ("Ctrl+1", lambda: self.workspace_tabs.setCurrentIndex(0)),
            ("Ctrl+2", self.open_projects), ("Ctrl+3", self.open_live_control),
            ("Ctrl+4", self.open_media_studio), ("Ctrl+,", self.open_settings),
            ("Ctrl+H", self.open_help), ("Ctrl+Tab", self.next_workspace_tab),
            ("Ctrl+Shift+Tab", self.previous_workspace_tab),
            ("Ctrl+PgDown", self.next_workspace_tab), ("Ctrl+PgUp", self.previous_workspace_tab),
            ("Ctrl+Shift+T", self.reopen_last_workspace_tab),
            ("Ctrl+W", lambda: self.close_workspace_tab(self.workspace_tabs.currentIndex())),
            ("Ctrl+Shift+W", self.close_other_workspace_tabs),
            ("F5", self.open_live_control), ("F11", self.toggle_window_fullscreen),
        ]
        canvas_shortcuts = [
            ("Ctrl+G", self.slide_canvas.group_selection), ("Ctrl+Shift+G",lambda:self.slide_canvas.group_selection(True)),
            ("Ctrl+Z", self.slide_canvas.undo), ("Ctrl+Y", self.slide_canvas.redo),
            ("Ctrl+Shift+Z", self.slide_canvas.redo), ("Ctrl+C", self.slide_canvas.copy_selected),
            ("Ctrl+V", self.slide_canvas.paste_clipboard), ("Ctrl+D", self.slide_canvas.duplicate_selected),
            ("Delete", self.slide_canvas.delete_selected),
        ]
        for sequence, callback in app_shortcuts:
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)
        for sequence, callback in canvas_shortcuts:
            shortcut = QShortcut(QKeySequence(sequence), self.slide_canvas)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)
        self.video_shortcuts = []
        for key in ("Space","P"):
            shortcut = QShortcut(QKeySequence(key),self)
            shortcut.setContext(Qt.WindowShortcut)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(self.live_transport.toggle)
            self.video_shortcuts.append(shortcut)
        self.live_renderer.motion.tracksChanged.connect(self.update_video_shortcuts)
        self.apply_shortcut_preference()

        self.projector = ProjectorWindow(self)
        self.has_projector = False

        self.projector_timer = QTimer(self)
        self.projector_timer.setSingleShot(True)
        self.projector_timer.timeout.connect(
            self.finish_projector_loading
        )

        self.refresh_slide_list()
        self.update_interface()
        self.apply_language()
        self.apply_shortcut_preference()
        self.updater = UpdateController(self, lambda key: str(msg(key)), self.prepare_update_install,
            lambda: any(isinstance(w, StageOne) and w.isVisible() and w.pages.currentWidget() is w.live_page
                        for w in QApplication.topLevelWidgets()))
        if not secondary:
            QTimer.singleShot(0, self.open_startup_page)
            if getattr(sys, "frozen", False):
                QTimer.singleShot(8000, lambda: self.updater.check(manual=False))

    def prepare_update_install(self):
        from PySide6.QtCore import QSaveFile, QIODevice
        for window in QApplication.topLevelWidgets():
            if not isinstance(window, StageOne):
                continue
            window._save_active_project_tab_state()
            for index in range(1, window.workspace_tabs.count()):
                key = window.workspace_tabs.tabData(index)
                state = window._scratch_tab_states.get(key) or window._project_tab_states.get(key)
                if not state or not state.get("design_pages") or not window._tab_is_dirty(key):
                    continue
                path = window.recovery_paths.setdefault(str(key), window.recovery_dir / (uuid.uuid4().hex + ".json"))
                window.recovery_dir.mkdir(parents=True, exist_ok=True)
                data = json.dumps({"title": window.workspace_tabs.tabText(index),
                    "index": state.get("design_index", 0),
                    "pages": [window.page_metadata(p) | window.snapshot_page(p) for p in state["design_pages"]],
                    "presentation_playlist": state.get("project_playlist", []),
                    "folder": "" if str(key).startswith("__scratch__:") else str(key)}, ensure_ascii=False).encode("utf-8")
                output = QSaveFile(str(path))
                if not output.open(QIODevice.WriteOnly) or output.write(data) != len(data) or not output.commit():
                    raise OSError("Could not back up presentation")

    def build_command_panel(self):
        panel = GlassCommands()
        panel.hide()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(6, 6, 6, 6)
        scroll = QScrollArea(panel)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        scroll.setWidget(body)
        scroll.viewport().setAutoFillBackground(False)
        body.setAutoFillBackground(False)
        layout.addWidget(scroll)
        column = QVBoxLayout(body)
        column.setContentsMargins(7, 6, 8, 8)
        column.setSpacing(2)
        panel.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background:transparent; }"
                            "QLabel,QCheckBox,QPushButton {background:transparent;color:white;}"
                            "QPushButton {text-align:left;border:0;padding:5px 8px;border-radius:5px;}"
                            "QPushButton:hover,QPushButton:focus {background:rgba(255,255,255,37);}")
        symbols = {"New presentation":"▤", "New slide":"⊞", "Save":"▣", "Home":"⌂",
                   "All slides":"▦", "Launch Slide":"▷", "Previous tab":"◁", "Next tab":"▹",
                   "Close tab":"×", "Close other tabs":"⊠", "Reopen closed tab":"↶",
                   "Center window":"⊙", "Default size":"▭", "Toggle full screen":"⛶",
                   "Help":"?", "Quit Shine Up":"⏻"}
        def group(title, commands):
            heading = localized_widget(QLabel, msg(title))
            heading.setObjectName("commandHeading")
            column.addWidget(heading)
            row = QVBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(0)
            column.addLayout(row)
            for caption, callback in commands:
                button = localized_widget(QPushButton, msg("{0}    {1}", symbols[caption], msg(caption)))
                button.clicked.connect(lambda checked=False, fn=callback: self.run_panel_command(fn))
                row.addWidget(button)
            return row

        group("File", [("New presentation", lambda: self.create_project(copy_current_slides=False)),
                       ("New slide", self.start_blank_slide), ("Save", self.save_project_from_page)])
        edit = group("Edit", [])
        self.confirm_tab_close_action = localized_widget(QCheckBox, msg("☑    {0}", msg("Confirm before closing a tab")))
        self.confirm_tab_close_action.setChecked(self.settings.get("confirm_close_tab", True))
        self.confirm_tab_close_action.toggled.connect(self.set_confirm_tab_close)
        edit.insertWidget(0, self.confirm_tab_close_action)
        group("View", [("Home", self.go_home), ("All slides", self.open_projects),
                       ("Launch Slide", self.open_live_control)])
        group("Tab", [("Previous tab", self.previous_workspace_tab), ("Next tab", self.next_workspace_tab),
                      ("Close tab", lambda: self.close_workspace_tab(self.workspace_tabs.currentIndex())),
                      ("Close other tabs", self.close_other_workspace_tabs),
                      ("Reopen closed tab", self.reopen_last_workspace_tab)])
        group("Window", [("Center window", self.center_window), ("Default size", self.restore_window_size),
                         ("Toggle full screen", self.toggle_window_fullscreen)])
        interface = group("Interface", [])
        scale_panel = QWidget()
        scale_layout = QVBoxLayout(scale_panel)
        scale_layout.setContentsMargins(14, 10, 14, 10)
        scale_layout.setSpacing(6)
        scale_heading = localized_widget(QLabel, msg("↔    {0}", msg("Interface scale")))
        scale_layout.addWidget(scale_heading)
        scale_row = QHBoxLayout()
        self.menu_scale_slider = QSlider(Qt.Orientation.Horizontal)
        self.menu_scale_slider.setRange(50, 100)
        self.menu_scale_slider.setSingleStep(1)
        self.menu_scale_slider.setPageStep(5)
        self.menu_scale_slider.setMinimumWidth(180)
        self.menu_scale_slider.setValue(int(self.settings.get("ui_scale", 100)))
        self.menu_scale_value = localized_widget(QLabel, f"{self.menu_scale_slider.value()}%")
        scale_row.addWidget(self.menu_scale_slider, 1)
        scale_row.addWidget(self.menu_scale_value)
        scale_layout.addLayout(scale_row)
        interface.insertWidget(0, scale_panel)
        self.menu_scale_slider.valueChanged.connect(self.on_interface_scale_changed)
        symbols["Check for updates"] = "↻"
        group("Help", [("Help", self.open_help), ("Check for updates", lambda: self.updater.check())])
        group("Shine Up", [("Quit Shine Up", QApplication.quit)])
        column.addSpacing(8)
        column.addWidget(QLabel("Credits · Berkay Erdem"))
        column.addWidget(QLabel(RELEASE))
        return panel

    def run_panel_command(self, command):
        self.menu_button.setChecked(False)
        command()

    def toggle_command_panel(self, opened):
        self.command_animation.stop()
        if opened:
            self.place_command_panel()
        self.command_panel.show()
        self.command_panel.raise_()
        target = 1.0 if opened else 0.0
        if not self.settings.get("animations_enabled", True):
            self.set_command_progress(target)
            self.command_panel.setVisible(opened)
            return
        self.command_animation.setStartValue(self.menu_button.progress)
        self.command_animation.setEndValue(target)
        self.command_animation.start()

    def set_command_progress(self, value):
        self.menu_button.progress = float(value)
        self.menu_button.update()
        self.place_command_panel()

    def place_command_panel(self):
        host = self.centralWidget()
        if host is None:
            return
        point = self.menu_button.mapTo(host, self.menu_button.rect().bottomLeft())
        width = min(310, host.width())
        x = min(point.x(), host.width() - width)
        y = point.y() + 1
        height = max(1, min(730, host.height() - y - 6))
        self.command_panel.setGeometry(x, y, width, round(height * self.menu_button.progress))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "chrome_options") and hasattr(self, "rail_stack"):
            self.sync_navigation_rail()
        if getattr(self, "command_panel", None) and self.command_panel.isVisible():
            QTimer.singleShot(0, lambda: self.place_command_panel())


    def build_help_page(self):
        page = QWidget()
        page.setObjectName("helpPage")
        page.setStyleSheet("""
            QWidget#helpPage { background: #121316; color: #e2e8f0; }
            QLabel#helpTitle { font-size: 24px; font-weight: 600; }
            QToolButton#helpTopic { background: transparent; color: #e2e8f0; border: none; padding: 8px; text-align: left; }
            QToolButton#helpTopic:hover, QToolButton#helpTopic:focus { background: #292b30; }
            QLabel#helpBody { color: #c6cbd3; padding: 2px 12px 10px 22px; }
        """)
        layout = QVBoxLayout(page)
        heading = QHBoxLayout()
        title = localized_widget(QLabel, msg("Help"))
        title.setObjectName("helpTitle")
        heading.addWidget(title)
        heading.addStretch()
        back = localized_widget(QPushButton, msg("Back"))
        back.clicked.connect(lambda: self.pages.setCurrentWidget(self.help_origin))
        heading.addWidget(back)
        layout.addLayout(heading)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        content = QWidget()
        guide = QVBoxLayout(content)
        guide.setSpacing(2)
        topics = (
            ("New slide", "Start a blank slide with Ctrl+Shift+N. Use the slide strip to add another page or switch pages. Press Ctrl+S and name the project the first time you save."),
            ("Text", "Click once to select an object. Double-click text or a shape to type inside it. Enter starts a new line. Esc ends editing and releases the selection."),
            ("Layers", "Ctrl-click objects to select several. Ctrl+G groups them and Ctrl+Shift+G ungroups them. Use the layer menu to change stacking order or unlock an object you cannot select on the slide."),
            ("Import media", "Import an image, GIF or video into the current slide. A background image must be 16:9, for example 1920 × 1080. For other proportions, import the picture as an object and resize it on the slide."),
            ("Slide music", "Add or remove tracks in the slide playlist. Play, pause or seek in Live Control."),
            ("Preview", "Preview starts at the first slide included in the presentation. Use the slide card menu to skip a draft. Export saves the current slide as a 1920 × 1080 PNG. Save the project to keep editing later."),
            ("Launch Slide", "Open Live Control and choose a saved presentation. Choose your monitor for the controls and the audience display for the slides. With one screen, choose the preview in Live Control. Use ← and → to change slides, H to freeze the output and B to switch blackout on or off."),
            ("Timers", "Open the timer tools to add another stopwatch. Pause keeps the elapsed time. Lap records the current reading while the clock runs. Reset clears the time and laps for that stopwatch."),
            ("Recycle bin", "Double-click a project in All presentations to open it. To remove it, select it, press Delete and confirm. Restore it from the recycle bin if needed. Emptying the bin permanently deletes its contents."),
            ("Settings", "Open Settings with Ctrl+, to change language, theme or shortcuts. On the canvas, Ctrl+Z undoes an edit and Ctrl+D duplicates the selection. While typing, Ctrl+Z undoes typing. Ctrl+H opens this guide when shortcuts are enabled."),
        )
        for index, (subject, instructions) in enumerate(topics):
            button = QToolButton()
            set_caption(button, "setText", msg(subject))
            button.setObjectName("helpTopic")
            button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            button.setCheckable(True)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            body = localized_widget(QLabel, msg(instructions))
            body.setObjectName("helpBody")
            body.setWordWrap(True)
            body.setTextInteractionFlags(Qt.TextSelectableByMouse)
            body.setMaximumWidth(850)
            guide.addWidget(button)
            guide.addWidget(body)
            button.toggled.connect(body.setVisible)
            button.toggled.connect(lambda opened, b=button: b.setArrowType(Qt.DownArrow if opened else Qt.RightArrow))
            button.setArrowType(Qt.RightArrow)
            body.hide()
            button.setChecked(index == 0)
        guide.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll)
        return page

    def open_help(self):
        if self.pages.currentWidget() is not self.help_page:
            self.help_origin = self.pages.currentWidget()
            self.pages.setCurrentWidget(self.help_page)

    def open_workspace_home(self):
        # Run after the tab-strip click has completed so the hidden Home
        # document tab cannot consume the click without changing the page.
        def show_home():
            self._tab_switching = True
            try:
                self._active_workspace_tab_data = "__home__"
                self.workspace_tabs.setCurrentIndex(0)
                self.pages.setCurrentWidget(self.home_page)
            finally:
                self._tab_switching = False
        QTimer.singleShot(0, show_home)

    def keep_home_tab_first(self, _from_index, _to_index):
        if self.workspace_tabs.count() and self.workspace_tabs.tabData(0) != "__home__":
            home_index = next(
                (index for index in range(self.workspace_tabs.count())
                 if self.workspace_tabs.tabData(index) == "__home__"), None
            )
            if home_index is not None:
                self.workspace_tabs.blockSignals(True)
                self.workspace_tabs.moveTab(home_index, 0)
                self.workspace_tabs.blockSignals(False)
        self.home_tab_index = 0

    def _project_tab_index(self, folder):
        if folder is None:
            return -1
        target = str(Path(folder).resolve())
        for index in range(1, self.workspace_tabs.count()):
            value = self.workspace_tabs.tabData(index)
            if value == target:
                return index
        return -1

    def create_scratch_tab(self, state, select=True, title=None):
        title = title or msg("New slide")
        if select:
            self._save_active_project_tab_state()
        self._scratch_tab_counter += 1
        key = f"__scratch__:{self._scratch_tab_counter}"
        self._scratch_tab_states[key] = state
        index = self.workspace_tabs.addTab(title)
        self.workspace_tabs.setTabData(index, key)
        if select:
            self._tab_switching = True
            try:
                self.workspace_tabs.setCurrentIndex(index)
                self._active_workspace_tab_data = key
            finally:
                self._tab_switching = False
            self._restore_editor_state(state)
            if "_saved_signature" in state:
                self.saved_signatures[key] = state.pop("_saved_signature")
            else:
                self._record_saved_signature(key)
            self.animate_page_entry(self.create_page)
        return key

    def _capture_editor_state(self):
        return {
            "project_path": str(self.active_project_path) if self.active_project_path else None,
            "project_playlist": deepcopy(self.project_playlist),
            "slides": list(self.slides),
            "selected_index": self.selected_index,
            "design_pages": self.capture_design_page(),
            "strip_icons": self.capture_strip_icons(),
            "design_index": self.design_index,
            "canvas_items": [dict(item) for item in self.slide_canvas.saved_items()],
            "canvas_selected": self.slide_canvas.saved_selection(),
            "canvas_background": QColor(self.slide_canvas.background),
            "canvas_background_image": self.slide_canvas.background_image,
            "canvas_undo": [
                {"items": [dict(item) for item in snap["items"]],
                 "selected": snap["selected"], "background": QColor(snap["background"]),
                 "background_image":snap.get("background_image","")}
                for snap in self.slide_canvas.undo_stack
            ],
            "canvas_redo": [
                {"items": [dict(item) for item in snap["items"]],
                 "selected": snap["selected"], "background": QColor(snap["background"]),
                 "background_image":snap.get("background_image","")}
                for snap in self.slide_canvas.redo_stack
            ],
            "output_index": self.output_index,
            "output_path": self.output_path,
            "held": self.held,
            "is_black": self.is_black,
        }

    def _restore_editor_state(self, state):
        project_path = state.get("project_path")
        self.active_project_path = Path(project_path) if project_path and Path(project_path).is_dir() else None
        self.project_playlist = deepcopy(state.get("project_playlist", []))
        self.slides = [Path(path) for path in state.get("slides", []) if Path(path).is_file()]
        self.selected_index = max(0, min(int(state.get("selected_index", 0)), max(0, len(self.slides) - 1)))
        self.slide_canvas.items = [dict(item) for item in state.get("canvas_items", [])]
        self.slide_canvas.selected = int(state.get("canvas_selected", -1))
        self.slide_canvas.background = QColor(state.get("canvas_background", self.settings_default_color))
        self.slide_canvas.background_image = state.get("canvas_background_image","")
        self.slide_canvas.undo_stack = state.get("canvas_undo", [])
        self.slide_canvas.redo_stack = state.get("canvas_redo", [])
        self.restore_design_strip(state)
        self.output_index = int(state.get("output_index", -1))
        output_path = state.get("output_path")
        self.output_path = Path(output_path) if output_path and Path(output_path).is_file() else None
        self.held = bool(state.get("held", False))
        self.is_black = bool(state.get("is_black", False))
        self._active_project_view = "create"
        self.refresh_slide_list()
        self.refresh_layer_list()
        self.update_interface()
        self.slide_canvas.update()
        self.slide_canvas.selectionChanged.emit(self.slide_canvas.selected)

    def _save_active_project_tab_state(self):
        self.slide_canvas.stop_entry_reveal()
        self.slide_canvas.finish_inline_edit()
        tab_data = getattr(self, "_active_workspace_tab_data", None)
        if isinstance(tab_data, str) and tab_data.startswith("__scratch__:"):
            self._scratch_tab_states[tab_data] = self._capture_editor_state()
            return
        if tab_data == LIVE_TAB:
            if self.pages.currentWidget() is self.live_page:
                self._live_tab_state = self._capture_editor_state()
            return
        if tab_data in (None, "__home__"):
            return
        folder = Path(tab_data) if tab_data else self.active_project_path
        index = self._project_tab_index(folder)
        if index < 0:
            return
        key = str(Path(folder).resolve())
        state = self._project_tab_states.setdefault(key, {})
        state.update({
            "page": self._active_project_view,
            "project_playlist": deepcopy(self.project_playlist),
            "slides": list(self.slides),
            "selected_index": self.selected_index,
            "design_pages": self.capture_design_page(),
            "strip_icons": self.capture_strip_icons(),
            "design_index": self.design_index,
            "canvas_items": [dict(item) for item in self.slide_canvas.saved_items()],
            "canvas_selected": self.slide_canvas.saved_selection(),
            "canvas_background": QColor(self.slide_canvas.background),
            "canvas_background_image": self.slide_canvas.background_image,
            "canvas_undo": [
                {"items": [dict(item) for item in snap["items"]],
                 "selected": snap["selected"], "background": QColor(snap["background"]),
                 "background_image":snap.get("background_image","")}
                for snap in self.slide_canvas.undo_stack
            ],
            "canvas_redo": [
                {"items": [dict(item) for item in snap["items"]],
                 "selected": snap["selected"], "background": QColor(snap["background"]),
                 "background_image":snap.get("background_image","")}
                for snap in self.slide_canvas.redo_stack
            ],
            "output_index": self.output_index,
            "output_path": self.output_path,
            "held": self.held,
            "is_black": self.is_black,
        })

    def ensure_project_tab(self, folder, select=True):
        folder = Path(folder).resolve()
        index = self._project_tab_index(folder)
        if index < 0:
            manifest = self._project_manifest(folder)
            title = manifest.get("name", folder.name)
            index = self.workspace_tabs.addTab(title)
            self.workspace_tabs.setTabData(index, str(folder))
            self._project_tab_states[str(folder)] = {"page": "create"}
        if select:
            self._tab_switching = True
            self.workspace_tabs.setCurrentIndex(index)
            self._active_workspace_tab_data = str(folder)
            self._tab_switching = False
        return index

    def _apply_project_tab_state(self, folder):
        key = str(Path(folder).resolve())
        state = self._project_tab_states.get(key)
        if not state or "slides" not in state:
            self.slide_canvas.items.clear()
            self.slide_canvas.selected = -1
            self.slide_canvas.background = QColor(self.settings_default_color)
            self.slide_canvas.undo_stack = []
            self.slide_canvas.redo_stack = []
            manifest = self._project_manifest(folder)
            designs = manifest.get("design_pages") or [manifest.get("design",{})]
            self.project_playlist = self.presentation_tracks(manifest)
            self.design_pages = []
            for number,design in enumerate(designs):
                files = manifest.get("design_files",[])
                if number<len(files):
                    design.setdefault("cue_id",files[number])
                self.load_motion_paths(design,folder)
                items = []
                for saved in design.get("items",[]):
                    item = {**saved,"color":QColor(saved.get("color","#ffffff"))}
                    if item.get("tool")=="highlighter":
                        item["opacity"] = min(80,item.get("opacity",80))
                    items.append(item)
                self.design_pages.append({"background":QColor(design.get("background",self.settings_default_color)),
                                          **self.page_metadata(design),
                                          "items":items,"skipped":design.get("skipped",False),"background_image":design.get("background_image","")})
            if not any(key in manifest for key in ("design","design_pages")) and self.slides:
                imported = []
                for path in self.slides:
                    pix = QPixmap(str(path))
                    if pix.isNull():
                        continue
                    scale = min(960/pix.width(),540/pix.height())
                    width,height = pix.width()*scale,pix.height()*scale
                    imported.append({"background":QColor(self.settings_default_color),"items":[{
                        "type":"image","path":str(path),"x":(960-width)/2,"y":(540-height)/2,
                        "w":width,"h":height,"color":QColor("white"),"opacity":100,"font":36}]})
                if imported:
                    self.design_pages = imported
            self.show_design_page(min(self.last_pages.get(Path(folder).name,0),len(self.design_pages)-1))
            self.rebuild_slide_strip()
            # Freshly loaded from disk, so this is the saved state.
            self._record_saved_signature(str(Path(folder).resolve()), force=True)
            return
        self.slides = [Path(path) for path in state["slides"] if Path(path).is_file()]
        self.project_playlist = deepcopy(state.get("project_playlist", []))
        self.selected_index = max(0, min(int(state.get("selected_index", 0)), max(0, len(self.slides)-1)))
        self.slide_canvas.items = [dict(item) for item in state.get("canvas_items", [])]
        self.slide_canvas.selected = int(state.get("canvas_selected", -1))
        self.slide_canvas.background = QColor(state.get("canvas_background", self.settings_default_color))
        self.slide_canvas.background_image = state.get("canvas_background_image","")
        self.slide_canvas.undo_stack = state.get("canvas_undo", [])
        self.slide_canvas.redo_stack = state.get("canvas_redo", [])
        self.restore_design_strip(state)
        self.output_index = int(state.get("output_index", -1))
        output_path = state.get("output_path")
        self.output_path = Path(output_path) if output_path and Path(output_path).is_file() else None
        self.held = bool(state.get("held", False))
        self.is_black = bool(state.get("is_black", False))
        self.refresh_layer_list()
        self.slide_canvas.selectionChanged.emit(self.slide_canvas.selected)
        self._active_project_view = state.get("page", "create")
        self.refresh_slide_list()
        self.update_interface()
        self.slide_canvas.update()
        if self.output_path:
            self.current_view.set_image(self.output_path)
            self.projector.set_image(self.output_path)
        else:
            self.current_view.set_image(None)
            self.projector.set_image(None)

    def on_workspace_tab_changed(self, index):
        if index<0 and not self._tab_switching and self.workspace_tabs.count()==1:
            self.open_workspace_home()
            return
        if self._tab_switching or index < 0:
            return
        self._save_active_project_tab_state()
        if index == 0:
            self._active_workspace_tab_data = "__home__"
            self.pages.setCurrentWidget(self.home_page)
            return
        folder = self.workspace_tabs.tabData(index)
        if not folder:
            return
        self._active_workspace_tab_data = folder
        if folder == LIVE_TAB:
            state = self._live_tab_state
            if state and (not state["project_path"] or Path(state["project_path"]).is_dir()):
                self._restore_editor_state(state)
                self.enter_live_control(self._live_screens, restart=False)
            else:
                self._live_tab_state = None
                self.refresh_live_project_list()
                self.pages.setCurrentWidget(self.live_project_picker_page)
            return
        if isinstance(folder, str) and folder.startswith("__scratch__:"):
            state = self._scratch_tab_states.get(folder)
            if state is None:
                return
            self._tab_switching = True
            try:
                self._restore_editor_state(state)
                if self.pages.currentWidget() is not self.create_page:
                    self.pages.setCurrentWidget(self.create_page)
            finally:
                self._tab_switching = False
            return
        self._tab_switching = True
        try:
            if "slides" in self._project_tab_states.get(folder, {}) and Path(folder).is_dir():
                self.active_project_path = Path(folder)
                self._apply_project_tab_state(folder)
            else:
                self.open_project(Path(folder), destination="create", _from_tab=True, _animate=False)
            self.pages.setCurrentWidget(self.create_page)
        finally:
            self._tab_switching = False

    def create_from_command_strip(self):
        menu = presentation_menu(self.chrome_create)
        if self.pages.currentWidget() is self.create_page:
            menu_caption(menu, "addAction", msg("New slide")).triggered.connect(self.insert_design_page)
        menu_caption(menu, "addAction", msg("New presentation")).triggered.connect(self.start_blank_slide)
        menu.exec(self.chrome_create.mapToGlobal(self.chrome_create.rect().bottomLeft()))
        menu.deleteLater()

    def sync_navigation_rail(self, _checked=None):
        rail = getattr(self.pages.currentWidget(), "navigation_rail", None)
        if rail is not None:
            self.rail_stack.setCurrentWidget(rail)
        self.rail_toggle.setVisible(rail is not None)
        current = self.pages.currentWidget()
        self.header_search.setVisible(current is self.home_page and not self.live_window)
        for action in self.editor_menu_actions:
            action.setEnabled(current is self.create_page)
        narrow = self.width() < 940
        self.compact_menu.setVisible(narrow)
        for button in [self.window_name, self.chrome_create, *self.presentation_menus]:
            button.setVisible(not narrow)
        for button in self.chrome_options:
            button.setVisible(rail is not None and current is not self.create_page and not narrow)
        for button in (self.export_button, self.project_save_button):
            button.setVisible(current is self.create_page and not narrow)
        self.rail_stack.setVisible(rail is not None and self.rail_toggle.isChecked())
        rounded = bool(rail is not None and current is not self.create_page and not self.live_window)
        self.library_footer.setVisible(rounded)
        if self.library_viewport.property("libraryCorners") != rounded:
            self.library_frame.setProperty("libraryCorners", rounded)
            self.library_frame.style().unpolish(self.library_frame)
            self.library_frame.style().polish(self.library_frame)
            inset = int(rounded)
            self.library_inset.setContentsMargins(inset, inset, inset, inset)
            self.library_frame.parentWidget().layout().setHorizontalSpacing(5 if rounded else 0)
            self.library_viewport.setProperty("libraryCorners", rounded)
            self.library_viewport.refresh_corners()
        self.tab_strip.setVisible(True)
        if self.live_window:
            for button in [self.chrome_create, self.compact_menu, self.rail_toggle,
                           *self.presentation_menus, *self.chrome_options]:
                button.hide()
            self.rail_stack.hide()
            self.window_name.show()

    def handle_page_changed(self, _index=None):
        self.sync_navigation_rail()
        page = self.pages.currentWidget()
        if page is not self.create_page:
            self.slide_canvas.motion.sync([])
        else:
            self.refresh_music_badge()
        if page is not self.live_page:
            self.end_live_session()
            self.live_motion_key = None
            self.live_renderer.shape_animation.stop()
            self.live_renderer.motion.sync([])
            self.projector_timer.stop()
            self.projector.hide()
            self.has_projector = False
            self.live_music.clear()
        elif self.active_project_path and self.slides:
            self.sync_live_music(self.output_path if self.held or self.is_black else self.slides[min(self.selected_index,len(self.slides)-1)])
        if page is self.home_page:
            self.refresh_recent_activity()
        if page is self.live_page:
            if self.session_started is None:
                self.start_live_session()
            self._active_project_view = "live"
            self._save_active_project_tab_state()
        elif page is self.create_page:
            self._active_project_view = "create"
            self._save_active_project_tab_state()
        elif page is not self.live_project_picker_page and not self._tab_switching and self.workspace_tabs.currentIndex() != 0:
            self._save_active_project_tab_state()
            self._tab_switching = True
            self.workspace_tabs.setCurrentIndex(0)
            self._active_workspace_tab_data = "__home__"
            self._tab_switching = False
        self.apply_theme()

    def close_workspace_tab(self, index):
        if index <= 0 or index >= self.workspace_tabs.count():
            return
        folder_text = self.workspace_tabs.tabData(index)
        if not folder_text:
            return
        if self._active_workspace_tab_data == folder_text:
            self._save_active_project_tab_state()
        if folder_text != LIVE_TAB and self._tab_is_dirty(folder_text):
            choice = self.ask_save_changes([folder_text])
            if choice is None:
                return
            if choice:
                if not self.save_workspace_tabs([folder_text]):
                    return
                # Saving a new presentation turns its draft tab into a project tab.
                index = self.workspace_tabs.currentIndex()
                folder_text = self.workspace_tabs.tabData(index)
        elif self.settings.get("confirm_close_tab", True):
            tabs = self.workspace_tabs
            menu = presentation_menu(tabs)
            menu_caption(menu, 'addAction', msg('Close this tab?')).setEnabled(False)
            close_action = menu_caption(menu, 'addAction', msg('Close'))
            cancel = menu_caption(menu, 'addAction', msg('Cancel'))
            menu.setActiveAction(cancel)
            button = tabs.tabButton(index, QTabBar.ButtonPosition.RightSide)
            if button is None:
                button = tabs.tabButton(index, QTabBar.ButtonPosition.LeftSide)
            anchor = (button.mapToGlobal(button.rect().bottomLeft()) if button
                      else tabs.mapToGlobal(tabs.tabRect(index).bottomRight()))
            answer = menu.exec(anchor)
            menu.deleteLater()
            if answer != close_action:
                return
            index = next((i for i in range(1, tabs.count())
                          if tabs.tabData(i) == folder_text), -1)
            if index < 0:
                return
        if folder_text == LIVE_TAB and self.live_window:
            self.close()
            return
        if folder_text == LIVE_TAB:
            self._closed_project_tabs.append((LIVE_TAB, {}))
            self.workspace_tabs.removeTab(index)
            self._live_tab_state = self._live_screens = None
            if self.workspace_tabs.currentIndex() < 0:
                self.open_workspace_home()
            return
        if isinstance(folder_text, str) and folder_text.startswith("__scratch__:"):
            self._save_active_project_tab_state()
            state = self._scratch_tab_states.get(folder_text, {})
            self._closed_project_tabs.append((folder_text, state))
            self.workspace_tabs.removeTab(index)
            self._scratch_tab_states.pop(folder_text, None)
            self._forget_closed_tab(folder_text, state)
            return
        folder = Path(folder_text)
        if self.workspace_tabs.currentIndex() == index:
            self._save_active_project_tab_state()
        state = self._project_tab_states.get(str(folder.resolve()), {"page":"create"})
        self._closed_project_tabs.append((str(folder), state))
        self.workspace_tabs.removeTab(index)
        self.discard_recovery_copy(folder_text)
        if self.workspace_tabs.currentIndex() < 0:
            self.workspace_tabs.setCurrentIndex(0)

    def _forget_closed_tab(self, key, state):
        # Keep the saved baseline with the closed draft so reopening it stays accurate.
        if key in self.saved_signatures:
            state["_saved_signature"] = self.saved_signatures.pop(key)
        self.discard_recovery_copy(key)

    def close_other_workspace_tabs(self):
        current = self.workspace_tabs.currentIndex()
        if current <= 0:
            return
        keep = self.workspace_tabs.tabData(current)
        others = [i for i in range(1, self.workspace_tabs.count()) if i != current]
        if not others:
            return
        self._save_active_project_tab_state()
        dirty = [self.workspace_tabs.tabData(i) for i in others
                 if self.workspace_tabs.tabData(i) != LIVE_TAB and self._tab_is_dirty(self.workspace_tabs.tabData(i))]
        if dirty:
            choice = self.ask_save_changes(dirty)
            if choice is None:
                return
            if choice:
                saved = self.save_workspace_tabs(dirty)
                keep_index = next((i for i in range(1, self.workspace_tabs.count())
                                   if self.workspace_tabs.tabData(i) == keep), -1)
                if keep_index >= 0:
                    self.workspace_tabs.setCurrentIndex(keep_index)
                if not saved:
                    return
                others = [i for i in range(1, self.workspace_tabs.count()) if i != keep_index]
        elif self.settings.get("confirm_close_tab", True):
            answer = QMessageBox.question(
                self, msg('Close other tabs'), msg('Close other tabs?'),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self._save_active_project_tab_state()
        for index in reversed(others):
            path = self.workspace_tabs.tabData(index)
            if path == LIVE_TAB:
                self._closed_project_tabs.append((LIVE_TAB, {}))
                self.workspace_tabs.removeTab(index)
                self._live_tab_state = self._live_screens = None
                continue
            if isinstance(path, str) and path.startswith("__scratch__:"):
                state = self._scratch_tab_states.pop(path, {})
                self._closed_project_tabs.append((path, state))
                self.workspace_tabs.removeTab(index)
                self._forget_closed_tab(path, state)
                continue
            state = self._project_tab_states.get(str(Path(path).resolve()), {"page":"create"})
            self._closed_project_tabs.append((path, state))
            self.workspace_tabs.removeTab(index)
            self.discard_recovery_copy(path)
        keep_index = self._project_tab_index(keep)
        if keep_index < 0:
            keep_index = next(
                (i for i in range(self.workspace_tabs.count())
                 if self.workspace_tabs.tabData(i) == keep), -1
            )
        if keep_index >= 0:
            self.workspace_tabs.setCurrentIndex(keep_index)

    def reopen_last_workspace_tab(self):
        while self._closed_project_tabs:
            path_text, state = self._closed_project_tabs.pop()
            if path_text == LIVE_TAB:
                self.open_live_control()
                return
            if str(path_text).startswith("__scratch__:"):
                self.create_scratch_tab(state, select=True)
                return
            path = Path(path_text)
            if not path.is_dir() or not (path / "project.json").is_file():
                continue
            self._project_tab_states[str(path.resolve())] = state
            index = self.ensure_project_tab(path, select=True)
            if index == self.workspace_tabs.currentIndex():
                self.on_workspace_tab_changed(index)
            return

    def next_workspace_tab(self):
        count = self.workspace_tabs.count()
        if count > 1:
            self.workspace_tabs.setCurrentIndex(1+self.workspace_tabs.currentIndex()%(count-1))

    def previous_workspace_tab(self):
        count = self.workspace_tabs.count()
        if count > 1:
            self.workspace_tabs.setCurrentIndex(count-1 if self.workspace_tabs.currentIndex()<=1 else self.workspace_tabs.currentIndex()-1)

    def set_confirm_tab_close(self, enabled):
        self.settings["confirm_close_tab"] = bool(enabled)
        self.save_settings()

    def on_interface_scale_changed(self, value):
        value = max(50, min(100, int(value)))
        self.settings["ui_scale"] = value
        set_caption(self.menu_scale_value, 'setText', f"{value}%")
        for slider in (getattr(self, "scale_slider", None), self.menu_scale_slider):
            if slider is not None and slider.value() != value:
                slider.blockSignals(True)
                slider.setValue(value)
                slider.blockSignals(False)
        self.save_settings()
        self.apply_theme()

    def showEvent(self, event):
        super().showEvent(event)
        if sys.platform == "win32" and not self.isFullScreen():
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            hwnd = wintypes.HWND(int(self.winId()))
            style = user32.GetWindowLongW(hwnd, -16)
            resize_flags = 0x00040000 | 0x00010000  # WS_THICKFRAME | WS_MAXIMIZEBOX
            if style & resize_flags != resize_flags:
                user32.SetWindowLongW(hwnd, -16, style | resize_flags)
                user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0037)
        if not getattr(self, "_initial_placement_done", False):
            self._initial_placement_done = True
            QTimer.singleShot(0, self.center_window)

    def center_window(self):
        if self.isMaximized() or self.isFullScreen():
            return
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        frame_extra = self.frameGeometry().size() - self.size()
        usable = area.size() - frame_extra
        if self.minimumSizeHint().width() > usable.width() or self.minimumSizeHint().height() > usable.height():
            self.showMaximized()
            return
        self.resize(self.size().boundedTo(usable))
        frame = self.frameGeometry()
        frame.moveCenter(area.center())
        self.move(frame.topLeft())

    def restore_window_size(self):
        self.showNormal()
        self.resize(1450, 850)
        self.center_window()

    def toggle_maximized(self):
        if self.isFullScreen():
            self.toggle_window_fullscreen()
        elif self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange and getattr(self, "window_controls", []):
            restore = self.isMaximized() or self.isFullScreen()
            button = self.window_controls[1]
            button.setText(chr(0xe923 if restore else 0xe922))
            label = msg("Restore window" if restore else "Maximize")
            set_caption(button, "setToolTip", label)
            set_caption(button, "setAccessibleName", label)

    def is_title_background(self, point):
        if not self.title_strip.rect().contains(self.title_strip.mapFrom(self, point)):
            return False
        target = self.childAt(point)
        return (target is self.title_strip or
                (target is self.workspace_tabs and self.workspace_tabs.tabAt(
                    self.workspace_tabs.mapFrom(self, point)) < 0))

    def nativeEvent(self, event_type, message):
        if sys.platform == "win32" and hasattr(self, "title_strip"):
            import ctypes
            from ctypes import wintypes
            packet = wintypes.MSG.from_address(int(message))
            if packet.message == 0x0084:  # WM_NCHITTEST, physical screen coordinates.
                x = ctypes.c_short(packet.lParam & 0xffff).value
                y = ctypes.c_short((packet.lParam >> 16) & 0xffff).value
                pt = wintypes.POINT(x, y)
                if ctypes.windll.user32.ScreenToClient(wintypes.HWND(packet.hWnd), ctypes.byref(pt)):
                    scale = self.devicePixelRatioF()
                    point = QPoint(round(pt.x / scale), round(pt.y / scale))
                    if self.rect().contains(point):
                        # These are Qt-painted buttons inside a custom title
                        # bar, not native Windows caption buttons. Returning
                        # HTMAXBUTTON here intercepts their mouse clicks.
                        if not self.isMaximized() and not self.isFullScreen():
                            col = -1 if point.x() < 5 else int(point.x() >= self.width()-5)
                            row = -1 if point.y() < 5 else int(point.y() >= self.height()-5)
                            hits = {(-1,-1):13,(0,-1):12,(1,-1):14,(-1,0):10,
                                    (1,0):11,(-1,1):16,(0,1):15,(1,1):17}
                            if (col,row) in hits:
                                return True, hits[col,row]
                        if not self.isFullScreen() and self.is_title_background(point):
                            # Maximized drags restore explicitly before handing the move to Windows.
                            return True, 2  # HTCAPTION
        return super().nativeEvent(event_type, message)

    def closeEvent(self, event):
        # During an update install, the backups written by prepare_update_install must survive.
        if not QApplication.instance().property("shineup_installing"):
            self._save_active_project_tab_state()
            tabs = self.workspace_tabs
            dirty = [tabs.tabData(i) for i in range(1, tabs.count())
                     if tabs.tabData(i) != LIVE_TAB and self._tab_is_dirty(tabs.tabData(i))]
            if dirty:
                choice = self.ask_save_changes(dirty)
                if choice is None or (choice and not self.save_workspace_tabs(dirty)):
                    event.ignore()
                    return
            self.recovery_timer.stop()
            for key in list(self.recovery_paths):
                self.discard_recovery_copy(key)
        self.projector_timer.stop()
        self.projector.close()
        self.end_live_session()
        self.live_music.clear()
        super().closeEvent(event)

    def toggle_window_fullscreen(self):
        if self.isFullScreen():
            if getattr(self, "_maximized_before_fullscreen", False):
                self.showMaximized()
            else:
                self.showNormal()
        else:
            self._maximized_before_fullscreen = self.isMaximized()
            self.showFullScreen()

    def build_interface(self, startup_progress=None):
        self._tab_switching = False
        self._project_tab_states = {}
        self._scratch_tab_states = {}
        self._scratch_tab_counter = 0
        self._named_drafts = set()
        # Tab key -> content signature at the last save/open; None means never saved.
        self.saved_signatures = {}
        self._closed_project_tabs = []
        self._live_tab_state = None
        self._live_screens = None
        self._active_project_view = "create"
        self.workspace_tabs = WorkspaceTabBar()
        self.workspace_tabs.setObjectName("workspaceTabs")
        self.workspace_tabs.setDocumentMode(True)
        self.workspace_tabs.setMovable(True)
        self.workspace_tabs.setDrawBase(False)
        self.workspace_tabs.setTabsClosable(True)
        self.workspace_tabs.setAutoHide(True)
        self.workspace_tabs.setExpanding(False)
        self.workspace_tabs.setElideMode(Qt.TextElideMode.ElideRight)
        self.home_tab_index = self.workspace_tabs.addTab(msg('Home'))
        self.workspace_tabs.setTabData(self.home_tab_index, "__home__")
        self._active_workspace_tab_data = "__home__"
        self.workspace_tabs.setTabButton(
            self.home_tab_index, QTabBar.ButtonPosition.RightSide, None
        )
        self.workspace_tabs.setTabVisible(0,False)
        self.workspace_tabs.tabCloseRequested.connect(self.close_workspace_tab)
        self.workspace_tabs.detachRequested.connect(self.detach_workspace_tab)
        self.workspace_tabs.tabMoved.connect(self.keep_home_tab_first)

        self.menu_button = LogoButton()
        set_caption(self.menu_button, 'setAccessibleName', msg('Shine Up menu'))
        set_caption(self.menu_button, 'setToolTip', msg('Shine Up menu'))
        self.command_panel = self.build_command_panel()
        self.command_animation = QVariantAnimation(self)
        self.command_animation.setDuration(350)
        self.command_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.command_animation.valueChanged.connect(self.set_command_progress)
        self.command_animation.finished.connect(
            lambda: self.command_panel.setVisible(self.menu_button.isChecked()))
        self.menu_button.toggled.connect(self.toggle_command_panel)

        chrome = self.title_strip = QWidget()
        chrome.setObjectName("workspaceChrome")
        chrome.setStyleSheet("""
            QToolButton#presentationMenu {background:transparent;color:#dce0e6;border:0;padding:5px 7px;border-radius:4px;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QToolButton#presentationMenu {color:#353940;}
            QToolButton#presentationMenu::menu-indicator {image:none;width:0;}
            QToolButton#presentationMenu:hover,QToolButton#presentationMenu:focus {border:1px solid #777b82;}
            QPushButton#captionName {background:transparent;color:#d9dce1;font-size:11px;font-weight:650;padding-right:8px;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QPushButton#captionName {color:#353940;}
            QToolButton#windowControl,QToolButton#windowClose {border:0;border-radius:0;background:transparent;color:#d9dce1;font-family:"Segoe MDL2 Assets";font-size:11px;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QToolButton#windowControl,QWidget#workspaceChrome[sparkleLightTheme="true"] QToolButton#windowClose {color:#353940;}
            QToolButton#windowControl:hover {background:rgba(128,128,128,55);}
            QToolButton#windowClose:hover {background:#bb3441;color:white;}
            QToolButton#dashboardIcon {background:transparent;color:#c6cbd2;border:0;border-radius:6px;font-size:15px;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QToolButton#dashboardIcon {color:#363b42;}
            QToolButton#dashboardIcon:hover {border:1px solid #777b82;}
            QToolButton#dashboardIcon::menu-indicator {width:0px;image:none;}
            QPushButton#chromeCreate,QToolButton#railToggle {background:transparent;color:#dce0e6;border:1px solid transparent;border-radius:5px;padding:3px 8px;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QPushButton#chromeCreate,QWidget#workspaceChrome[sparkleLightTheme="true"] QToolButton#railToggle {color:#353940;}
            QPushButton#chromeCreate:hover,QToolButton#railToggle:hover {border-color:#83868d;}
            QWidget#workspaceChrome {background:#191a1d;border:0;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] {background:#f7f8f9;}
            QTabBar#workspaceTabs {background:transparent;border:0;}
            QTabBar#workspaceTabs::tab {color:#aeb5bf;background:transparent;border:1px solid transparent;border-radius:7px;margin:4px 3px;padding:6px 13px;}
            QTabBar#workspaceTabs::tab:hover:!selected {color:#e2e8f0;background:#202328;border-color:#30353d;}
            QTabBar#workspaceTabs::tab:selected {color:#f1f3f6;background:#24282e;border:1px solid #39404a;border-bottom:2px solid #9b87b5;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QTabBar#workspaceTabs::tab {color:#5c626c;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QTabBar#workspaceTabs::tab:hover:!selected {color:#272b32;background:#f0f1f3;border-color:#e2e4e8;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QTabBar#workspaceTabs::tab:selected {color:#22262d;background:#ffffff;border-color:#d9dce2;border-bottom:2px solid #857397;}
        """)
        chrome_row = QHBoxLayout(chrome)
        chrome_row.setContentsMargins(6, 2, 8, 2)
        chrome_row.setSpacing(5)
        self.window_name = QPushButton()
        self.window_name.setIcon(QIcon(brand_wordmark().copy(345, 85, 685, 140)))
        self.window_name.setIconSize(QSize(90, 24))
        self.window_name.setFixedWidth(94)
        self.window_name.setFlat(True)
        self.window_name.setCursor(Qt.PointingHandCursor)
        set_caption(self.window_name, "setToolTip", msg("Home"))
        self.window_name.clicked.connect(self.open_workspace_home)
        self.window_name.setObjectName("captionName")
        self.menu_button.setFixedSize(34,32)
        chrome_row.addWidget(self.menu_button)
        chrome_row.addWidget(self.window_name)
        self.chrome_create = self.make_button(msg("Create slide"), "chromeCreate", self.create_from_command_strip)
        self.chrome_create.setFocusPolicy(Qt.StrongFocus)
        self.chrome_create.setMinimumHeight(30)
        chrome_row.addWidget(self.chrome_create)
        self.presentation_menus = []
        self.editor_menu_actions = []
        def add_menu(title, entries):
            button = QToolButton()
            button.setObjectName("presentationMenu")
            set_caption(button, "setText", msg(title))
            menu = presentation_menu(button)
            for label, callback, editor_only in entries:
                action = menu_caption(menu, "addAction", msg(label))
                action.triggered.connect(lambda checked=False, fn=callback: fn())
                if editor_only:
                    self.editor_menu_actions.append(action)
            button.setMenu(menu)
            button.setPopupMode(QToolButton.InstantPopup)
            button.setFocusPolicy(Qt.StrongFocus)
            chrome_row.addWidget(button)
            self.presentation_menus.append(button)

        add_menu("File", [
            ("Import presentation", self.import_presentation, False),
            ("Recover draft", self.recover_drafts, False),
            ("New presentation", lambda: self.create_project(copy_current_slides=False), False),
            ("Open presentation", self.open_projects, False),
            ("Presentation music", self.edit_playlist, True),
            ("Save project", self.save_design_project, True),
            ("Export to PowerPoint", lambda: self.export_presentation(False), True),
            ("Export to Google Slides", lambda: self.export_presentation(True), True),
            ("This slide as image (PNG)", self.export_slide, True),
        ])
        add_menu("Slide", [
            ("Add answer choices", self.add_answer_choices, True),
            ("Add question", self.add_question, True),
            ("Slide music", self.edit_slide_music, True),
            ("Slide settings", self.slide_options, True),
            ("Presentation palette", self.choose_deck_palette, True),
            ("New slide", self.insert_design_page, True),
            ("Duplicate", lambda: self.duplicate_design_page(self.design_index), True),
            ("Preview", self.preview_design, True),
        ])
        add_menu("View", [
            ("Home", self.open_workspace_home, False),
            ("All presentations", self.open_projects, False),
            ("Toggle full screen", self.toggle_window_fullscreen, False),
        ])
        add_menu("Help", [("Help", self.open_help, False)])
        self.compact_menu = QToolButton(chrome)
        self.compact_menu.setText("☰")
        self.compact_menu.setAccessibleName(str(msg("Shine Up menu")))
        compact = presentation_menu(self.compact_menu)
        compact.addAction(str(msg("Create slide")), self.create_from_command_strip)
        for button in self.presentation_menus:
            button.menu().setTitle(button.text())
            compact.addMenu(button.menu())
        compact.addAction(str(msg("Save project")), self.save_project_from_page)
        compact.addAction(str(msg("Export to PowerPoint")), lambda: self.export_presentation(False))
        compact.addAction(str(msg("Export to Google Slides")), lambda: self.export_presentation(True))
        self.compact_menu.setMenu(compact)
        self.compact_menu.setPopupMode(QToolButton.InstantPopup)
        chrome_row.addWidget(self.compact_menu)
        self.search_slot = QWidget()
        self.search_slot.setStyleSheet("background:transparent;")
        search_row = QHBoxLayout(self.search_slot)
        search_row.setContentsMargins(4,0,4,0)
        search_row.addStretch(1)
        self.header_search = PresentationSearch()
        self.header_search.setMaximumWidth(480)
        self.header_search.field.setStyleSheet('QLineEdit {background:transparent;border:0;padding:0;font-size:13px;color:#dce0e5;} QLineEdit[sparkleLightTheme="true"] {color:#30343a;}')
        search_row.addWidget(self.header_search,5)
        search_row.addStretch(1)
        chrome_row.addWidget(self.search_slot,1)
        self.rail_toggle = SidebarToggle()
        self.rail_toggle.setObjectName("railToggle")
        set_caption(self.rail_toggle, "setToolTip", msg("Toggle sidebar"))
        set_caption(self.rail_toggle, "setAccessibleName", msg("Toggle sidebar"))
        self.rail_toggle.setCheckable(True)
        self.rail_toggle.setChecked(True)
        self.rail_toggle.setFixedSize(34,32)
        self.rail_toggle.toggled.connect(self.sync_navigation_rail)
        chrome_row.addWidget(self.rail_toggle)
        self.export_button = self.make_button(msg("Export"), "studioExport", lambda: self.show_export_menu())
        self.project_save_button = self.make_button(msg("Save project"), "studioSave", self.save_design_project)
        for button in (self.project_save_button, self.export_button):
            button.setFixedHeight(30)
            button.setMinimumHeight(30)
            button.setIconSize(QSize(16, 16))
        self.save_feedback_timer = QTimer(self)
        self.save_feedback_timer.setSingleShot(True)
        self.save_feedback_timer.timeout.connect(lambda: self.style_header_actions())
        self.style_header_actions(False)
        self.project_save_button.hide()
        chrome_row.addWidget(self.project_save_button)
        self.export_button.hide()
        chrome_row.addWidget(self.export_button)

        self.window_controls = []
        if sys.platform == "win32":
            for caption, glyph, callback in (
                ("Minimize", 0xe921, self.showMinimized),
                ("Maximize", 0xe922, self.toggle_maximized),
                ("Close", 0xe8bb, self.close),
            ):
                button = QToolButton(chrome)
                button.setObjectName("windowClose" if caption == "Close" else "windowControl")
                button.setFixedSize(40,32)
                button.setText(chr(glyph))
                set_caption(button, "setToolTip", msg(caption))
                set_caption(button, "setAccessibleName", msg(caption))
                button.clicked.connect(callback)
                self.window_controls.append(button)
                chrome_row.addWidget(button)

        for drag_surface in (chrome, self.workspace_tabs):
            drag_surface.installEventFilter(self)
        shell = QWidget()
        shell.setObjectName("workspaceShell")
        shell.setStyleSheet('QWidget#workspaceShell {background:rgb(25,26,29);} QWidget#workspaceShell[sparkleLightTheme="true"] {background:rgb(246,247,248);}')
        shell_layout = QGridLayout(shell)
        self.rail_stack = QStackedWidget()
        self.rail_stack.setStyleSheet("QStackedWidget {background:transparent;border:none;}")
        self.rail_stack.setFixedWidth(58)
        shell_layout.addWidget(self.rail_stack, 2, 0)
        shell_layout.setColumnStretch(1, 1)
        shell_layout.setRowStretch(2, 1)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)
        shell_layout.addWidget(chrome, 0, 0, 1, 2)
        self.tab_strip = QWidget(shell)
        self.tab_strip.setObjectName("documentTabStrip")
        self.tab_strip.setStyleSheet("""
            QWidget#documentTabStrip {background:#191a1d;border:0;}
            QWidget#documentTabStrip[sparkleLightTheme="true"] {background:#f7f8f9;}
            QTabBar#workspaceTabs {background:transparent;border:0;}
            QTabBar#workspaceTabs::tab {background:transparent;color:#acafb7;border:0;border-radius:11px;margin:3px 3px;padding:3px 9px;height:25px;}
            QTabBar#workspaceTabs::tab:hover {background:#25272d;color:#e2e4e9;}
            QTabBar#workspaceTabs::tab:selected {background:#34363e;color:#f0f0f3;font-weight:600;}
            QWidget#documentTabStrip[sparkleLightTheme="true"] QTabBar::tab {color:#565964;}
            QWidget#documentTabStrip[sparkleLightTheme="true"] QTabBar::tab:hover {background:#ededf0;color:#31333a;}
            QWidget#documentTabStrip[sparkleLightTheme="true"] QTabBar::tab:selected {background:#dedfe5;color:#22252c;}
            QToolButton#workspaceTabClose {background:transparent;color:#aaadb5;border:0;border-radius:4px;padding:0;font-size:15px;}
            QToolButton#workspaceTabClose:hover {background:transparent;color:white;}
            QWidget#documentTabStrip[sparkleLightTheme="true"] QToolButton#workspaceTabClose {color:#555a64;}
            QWidget#documentTabStrip[sparkleLightTheme="true"] QToolButton#workspaceTabClose:hover {background:transparent;color:#202228;}
        """)
        tab_row = QHBoxLayout(self.tab_strip)
        tab_row.setContentsMargins(8, 0, 8, 0)
        tab_row.addWidget(self.workspace_tabs, 1)
        self.workspace_tabs.setUsesScrollButtons(True)
        shell_layout.addWidget(self.tab_strip, 1, 0, 1, 2)
        self.command_panel.setParent(shell)
        self.pages = WorkspacePages()
        self.pages.currentChanged.connect(lambda _: self.pages.updateGeometry())
        page_scroll = self.library_viewport = LibraryViewport()
        page_scroll.setFrameShape(QFrame.NoFrame)
        page_scroll.setWidgetResizable(True)
        page_scroll.setWidget(self.pages)
        self.library_frame = QFrame(shell)
        self.library_frame.setObjectName("libraryOutline")
        self.library_frame.setStyleSheet("""
            QFrame#libraryOutline[libraryCorners="true"] {border:1px solid #303236;border-radius:11px;}
            QFrame#libraryOutline[libraryCorners="true"][sparkleLightTheme="true"] {border-color:#d9dce0;}
        """)
        self.library_inset = QVBoxLayout(self.library_frame)
        self.library_inset.addWidget(page_scroll)
        shell_layout.addWidget(self.library_frame, 2, 1)
        self.library_footer = QWidget(shell)
        self.library_footer.setFixedHeight(18)
        shell_layout.addWidget(self.library_footer, 3, 0, 1, 2)
        self.setCentralWidget(shell)

        self.home_page = self.build_home_page()
        self.pages.addWidget(self.home_page)
        if startup_progress:
            startup_progress(2)
        self.projects_page = self.build_projects_page()
        self.pages.addWidget(self.projects_page)
        self.bin_page = self.build_bin_page()
        self.pages.addWidget(self.bin_page)
        self.live_project_picker_page = self.build_live_project_picker_page()
        self.pages.addWidget(self.live_project_picker_page)
        self.media_page = self.build_media_page()
        self.pages.addWidget(self.media_page)
        self.settings_page = self.build_settings_page()
        self.pages.addWidget(self.settings_page)
        self.help_page = self.build_help_page()
        self.pages.addWidget(self.help_page)
        self.create_hub_page = self.build_create_hub_page()
        self.pages.addWidget(self.create_hub_page)

        # The slide editor has no navigation rail; it belongs to the library screens only.
        self.create_page = self.build_create_slide_page()
        self.pages.addWidget(self.create_page)
        if startup_progress:
            startup_progress(3)
        for widget in [self.create_page, *self.create_page.findChildren(QWidget)]:
            widget.installEventFilter(self)

        central = QWidget()
        central.setObjectName("liveDesk")
        self.live_page = central
        self.pages.addWidget(central)
        self.pages.setCurrentWidget(self.home_page)
        self.sync_navigation_rail()
        self.workspace_tabs.currentChanged.connect(self.on_workspace_tab_changed)

        root = QVBoxLayout(central)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(14)

        # TOP BAR
        header = QFrame()
        header.setObjectName("header")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 2, 0, 6)

        self.hold_button = LiveIconButton("hold",msg("Hold: off"),self.toggle_hold)
        self.black_button = LiveIconButton("blackout",msg("Blackout: off"),self.toggle_blackout)

        self.clock_summary = QPushButton()
        self.clock_summary.setObjectName("clockSummary")
        self.clock_summary.setFixedSize(148,34)
        set_caption(self.clock_summary,"setToolTip",msg("Timers"))
        header_layout.addWidget(self.clock_summary)
        self.clock_switch = QToolButton()
        self.clock_switch.setFixedSize(34,34)
        self.clock_switch.clicked.connect(lambda: self.toggle_live_stopwatch(self.stopwatches[0]))
        header_layout.addWidget(self.clock_switch)
        header_layout.addStretch()
        self.blackout_status = localized_widget(QLabel, msg("Blackout: active"))
        self.blackout_status.hide()
        header_layout.addWidget(self.blackout_status)
        header_layout.addWidget(self.hold_button)
        header_layout.addWidget(self.black_button)
        self.playlist_launcher = QToolButton()
        self.playlist_launcher.setObjectName("playlistLauncher")
        self.playlist_launcher.setText("♫")
        self.playlist_launcher.setFixedSize(34,34)
        set_caption(self.playlist_launcher,"setToolTip",msg("Presentation music"))
        self.playlist_launcher.clicked.connect(self.show_live_playlist)
        self.playlist_launcher.hide()
        header_layout.addWidget(self.playlist_launcher)
        root.addWidget(header)

        # MAIN WORKSPACE
        workspace = QHBoxLayout()
        workspace.setSpacing(14)

        # LEFT: SLIDE LIBRARY
        sidebar = QFrame()
        sidebar.setObjectName("slideShelf")
        deck_column = QVBoxLayout()
        deck_column.setSpacing(8)

        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(14, 16, 14, 14)
        side_layout.setSpacing(10)

        library_title = localized_widget(QLabel, msg('All slides'))
        library_title.setObjectName("sectionTitle")

        queue_heading = QHBoxLayout()
        queue_heading.addWidget(library_title)
        queue_heading.addStretch()

        self.slide_count_label = localized_widget(QLabel, msg("Slides: {0}", 0))
        self.slide_count_label.setObjectName("smallTag")
        queue_heading.addWidget(self.slide_count_label)
        side_layout.addLayout(queue_heading)

        self.slide_list = SlideListWidget()
        self.slide_list.setItemDelegate(LiveSlideDelegate(self.slide_list))
        self.slide_list.setViewMode(QListWidget.IconMode)
        self.slide_list.setMovement(QListWidget.Snap)
        self.slide_list.setResizeMode(QListWidget.Adjust)
        self.slide_list.setWrapping(False)
        self.slide_list.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.slide_list.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.slide_list.setGridSize(QSize(150, 106))
        self.slide_list.setIconSize(QSize(134, 76))
        self.slide_list.setMinimumHeight(112)
        self.slide_list.setSpacing(5)
        self.slide_list.setObjectName("liveQueue")

        self.slide_list.currentRowChanged.connect(self.select_slide)
        self.slide_list.itemClicked.connect(lambda item: self.navigate_live(self.slide_list.row(item)))
        self.slide_list.orderChanged.connect(self.reorder_slides)
        self.slide_list.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self.slide_list.customContextMenuRequested.connect(
            self.show_slide_context_menu
        )

        side_layout.addWidget(self.slide_list, 1)

        self.add_button = self.make_button(
            msg('Add slides'), "primary", self.add_slides
        )
        queue_heading.addWidget(self.add_button)

        # CENTER: PROGRAM OUTPUT
        program_panel = QFrame()
        program_panel.setObjectName("panel")

        program_layout = QVBoxLayout(program_panel)
        program_layout.setContentsMargins(16, 16, 16, 16)
        program_layout.setSpacing(12)

        program_header = QHBoxLayout()

        program_title_box = QVBoxLayout()
        program_title_box.setSpacing(2)

        program_title = localized_widget(QLabel, msg('Live output'))
        program_title.setObjectName("sectionTitle")

        program_title_box.addWidget(program_title)
        program_header.addLayout(program_title_box)
        program_header.addStretch()

        program_layout.addLayout(program_header)

        self.current_view = ImageView(msg('No slide selected'))
        self.current_view.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        program_layout.addWidget(self.current_view, 1)

        navigation = QHBoxLayout()
        navigation.setSpacing(10)
        navigation.addStretch()
        self.previous_button = LiveIconButton("previous",msg("Previous"),self.previous_slide)
        self.next_button = LiveIconButton("next",msg("Next >"),self.next_slide)
        navigation.addWidget(self.previous_button)
        navigation.addWidget(self.next_button)
        navigation.addStretch()
        program_layout.addLayout(navigation)



        self.counter = localized_widget(QLabel, msg("Slide {0} / {1}", 0, 0))
        self.counter.setObjectName("counterLabel")

        self.output_file_label = localized_widget(QLabel, msg('No active output'))
        self.output_file_label.setObjectName("mutedText")
        self.output_file_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        navigation.insertWidget(2, self.counter)


        self.output_file_label.hide()


        deck_column.addWidget(program_panel, 1)
        sidebar.setFixedHeight(188)
        deck_column.addWidget(sidebar)
        workspace.addLayout(deck_column, 1)

        # RIGHT: NEXT SLIDE
        next_panel = QFrame()
        next_panel.setObjectName("panel")
        next_panel.setFixedWidth(282)

        next_layout = QVBoxLayout(next_panel)
        next_layout.setContentsMargins(14, 16, 14, 14)
        next_layout.setSpacing(12)

        next_title = localized_widget(QLabel, msg('Next up'))
        next_title.setObjectName("sectionTitle")

        next_layout.addWidget(next_title)

        self.next_view = ImageView(msg('End of presentation'))
        self.next_view.setFixedHeight(112)
        self.next_view.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        next_layout.addWidget(self.next_view)

        self.next_slide_label = localized_widget(QLabel, msg('No upcoming slide'))
        self.next_slide_label.setObjectName("nextSlideName")
        self.next_slide_label.setWordWrap(True)
        next_layout.addWidget(self.next_slide_label)
        self.prepared_path = self.previous_output = None
        self.take_button = self.make_button(msg("Take to air"),"primary",self.take_prepared)
        next_layout.addWidget(self.take_button)
        self.return_button = self.make_button(msg("Last shown slide"),"secondary",self.return_to_output)
        next_layout.addWidget(self.return_button)
        utilities = QTabWidget()
        utilities.setDocumentMode(True)
        timers_page = QWidget()
        notes_page = QWidget()
        timers_layout = QVBoxLayout(timers_page)
        notes_layout = QVBoxLayout(notes_page)
        for column in (timers_layout, notes_layout):
            column.setContentsMargins(0, 8, 0, 0)
        utilities.addTab(timers_page, msg("Timers"))
        utilities.addTab(notes_page, msg("Operator note"))
        self.clock_summary.clicked.connect(lambda: utilities.setCurrentWidget(timers_page))
        utilities.setFixedHeight(230)
        next_layout.addWidget(utilities)
        next_layout.addStretch()
        self.operator_note = OperatorNote()
        self.operator_note.setAcceptRichText(False)
        self.operator_note.setMinimumHeight(48)
        self.operator_note.setMaximumHeight(105)
        self.note_store = self.note_key = None
        self.operator_note.textChanged.connect(self.store_operator_note)
        self.operator_note.setMaximumHeight(16777215)
        self.speaker_display = QTextEdit()
        self.speaker_display.setReadOnly(True)
        self.speaker_display.setAccessibleName(msg("Speaker notes"))
        notes_layout.addWidget(self.speaker_display)
        notes_layout.addWidget(self.operator_note)
        timer_heading = QHBoxLayout()
        timer_heading.addStretch()
        add_timer_button = QToolButton()
        add_timer_button.setText("+  " + str(msg("Add timer")))
        add_timer_button.setMinimumHeight(28)
        set_caption(add_timer_button, "setToolTip", msg("Add timer"))
        add_timer_button.clicked.connect(self.add_live_stopwatch)
        timer_heading.addWidget(add_timer_button)
        timers_layout.addLayout(timer_heading)
        timer_scroll = QScrollArea()
        timer_scroll.setWidgetResizable(True)
        timer_scroll.setFrameShape(QFrame.NoFrame)
        timer_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        timer_body = QWidget()
        self.stopwatch_list = QVBoxLayout(timer_body)
        self.stopwatch_list.setAlignment(Qt.AlignTop)
        timer_scroll.setWidget(timer_body)
        timers_layout.addWidget(timer_scroll)
        self.stopwatch_list.setContentsMargins(0, 0, 0, 0)
        self.stopwatch_list.setSpacing(6)
        self.stopwatches = []
        self.add_live_stopwatch()
        self.clock_timer = QTimer(self)
        self.clock_timer.setInterval(100)
        self.clock_timer.timeout.connect(self.tick_session)
        self.session_started = None
        self.take_shortcuts = []
        for key in ("Return","Enter"):
            shortcut = QShortcut(QKeySequence(key),central)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(self.take_prepared)
            self.take_shortcuts.append(shortcut)

        workspace.addWidget(next_panel)

        root.addLayout(workspace, 1)

        self.live_renderer = SlideCanvas()
        self.live_renderer.setParent(central)
        self.live_renderer.hide()
        self.live_renderer.motion = SlideMotion(self.live_renderer)
        self.live_renderer.motion.changed.connect(self.draw_live_motion)
        self.live_renderer.shape_animation.valueChanged.connect(lambda _: self.draw_live_motion())
        self.live_renderer.motion.failed.connect(lambda message:self.statusBar().showMessage(message,8000))
        self.live_motion_key = None
        self.live_transport = VideoTransport(self.live_renderer.motion)
        root.addWidget(self.live_transport)
        self.live_music = SlideMusic(self)
        self.live_music.failed.connect(lambda error:self.statusBar().showMessage(error,8000))
        self.music_button = self.make_button(msg("Play / pause music"),"secondary",self.live_music.toggle)
        self.live_music_bar = QFrame()
        self.live_music_bar.setObjectName("controlDeck")
        music_row = QHBoxLayout(self.live_music_bar)
        music_row.addWidget(self.music_button)
        music_row.addWidget(localized_widget(QLabel,msg("Volume")))
        self.live_volume = QSlider(Qt.Horizontal)
        self.live_volume.setRange(0,100)
        self.live_volume.setMinimumWidth(150)
        set_caption(self.live_volume,"setAccessibleName",msg("Volume"))
        self.live_volume_value = QLabel()
        music_row.addWidget(self.live_volume,1)
        music_row.addWidget(self.live_volume_value)
        self.live_volume.valueChanged.connect(self.set_live_volume)
        self.live_music_bar.hide()
        root.addWidget(self.live_music_bar)
        self.stage_audio = StageAudio(self)
        music_tools = QWidget()
        music_layout = QVBoxLayout(music_tools)
        self.stage_audio.layout().setDirection(QHBoxLayout.TopToBottom)
        music_layout.addWidget(self.stage_audio)
        music_layout.addStretch()
        utilities.addTab(music_tools, msg("Stage music"))
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background: #121214;
                color: #E2E8F0;
                font-family: "Segoe UI";
            }

            QLabel {
                background: transparent;
            }

            QFrame#header {
                background: #1b1d20;
                border: 1px solid #36393e;
                border-radius: 10px;
            }

            QFrame#panel {
                background: #1b1d20;
                border: 1px solid #36393e;
                border-radius: 10px;
            }

            QFrame#controlDeck {
                background: #1b1d20;
                border: 1px solid #36393e;
                border-radius: 10px;
            }

            QLabel#brandTitle {
                color: #F4F7FC;
                font-size: 23px;
                font-weight: 600;
                letter-spacing: 3px;
                background: transparent;
            }

            QLabel#brandSubtitle {
                color: #8495AB;
                font-size: 12px;
                font-weight: bold;
                letter-spacing: 2px;
                background: transparent;
            }

            QLabel#sectionTitle {
                color: #EAF0F8;
                font-size: 14px;
                font-weight: 600;
                letter-spacing: 1px;
                background: transparent;
            }

            QLabel#mutedText {
                color: #8494A9;
                font-size: 12px;
                background: transparent;
            }

            QLabel#smallTag {
                color: #8DA4C0;
                font-size: 12px;
                font-weight: bold;
                letter-spacing: 1px;
                background: transparent;
                padding-top: 4px;
                padding-bottom: 4px;
            }

            QLabel#screenStatus {
                color: #A9C5E8;
                background: #1A2B40;
                border: 1px solid #304B6A;
                border-radius: 6px;
                padding: 8px 12px;
                font-size: 12px;
                font-weight: bold;
            }

            QLabel#systemStatus {
                color: #83DDB0;
                background: #173126;
                border: 1px solid #285940;
                border-radius: 6px;
                padding: 8px 12px;
                font-size: 12px;
                font-weight: bold;
            }

            QLabel#liveTag {
                color: #FFB8B8;
                background: #40232A;
                border: 1px solid #713B46;
                border-radius: 5px;
                padding: 6px 10px;
                font-size: 12px;
                font-weight: bold;
                letter-spacing: 1px;
            }

            QLabel#counterLabel {
                color: #C5D3E5;
                font-size: 14px;
                font-weight: bold;
                background: transparent;
            }

            QLabel#nextSlideName {
                color: #DCE6F3;
                font-size: 14px;
                font-weight: bold;
                background: transparent;
            }

            QLabel#infoText {
                color: #AAB9CC;
                font-size: 12px;
                background: transparent;
                padding: 4px 0;
            }

            QFrame#line {
                background: #29394E;
                border: none;
            }

            QToolButton {
                border: 0;
                outline: 0;
            }

            QPushButton {
                border-radius: 7px;
                font-size: 14px;
                font-weight: bold;
                padding: 10px 14px;
                min-height: 34px;
                border: 1px solid transparent;
            }

            QPushButton#primary {
                background: #286BC5;
                color: #FFFFFF;
            }

            QPushButton#primary:hover {
                background: #347EDC;
            }

            QPushButton#primary:pressed {
                background: #1E559B;
            }

            QPushButton#secondary {
                background: #202D3E;
                color: #E4ECF7;
                border: 1px solid #3A4C64;
            }

            QPushButton#secondary:hover {
                background: #2C3D53;
                border: 1px solid #58718F;
            }

            QPushButton#danger {
                background: #48272E;
                color: #FFC5C9;
                border: 1px solid #78434B;
            }

            QPushButton#danger:hover {
                background: #62333C;
            }

            QPushButton:disabled {
                color: #657387;
                background: #18212D;
                border: 1px solid #293648;
            }

            QMenu {
                background: #172231;
                color: #E2E8F0;
                border: 1px solid #34465D;
                padding: 5px;
            }

            QMenu::item {
                padding: 7px 22px;
                border-radius: 4px;
            }

            QMenu::item:selected {
                background: #284B72;
            }
        """)




    def build_create_slide_page(self):
        page = StudioBackdrop()
        page.setObjectName("createSlidePage")
        self.designer_page = page

        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QHBoxLayout()

        self.slide_background = QColor("#172B43")

        header.setContentsMargins(0, 0, 0, 0)
        header.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignTop)
        header_host = self.studio_header = QWidget()
        header_host.setObjectName("studioHeader")
        header_host.setFixedHeight(150)
        header_grid = QGridLayout(header_host)
        header_grid.setContentsMargins(0, 0, 0, 0)
        header_grid.setHorizontalSpacing(10)
        header_grid.setVerticalSpacing(0)
        header_grid.setColumnStretch(0, 1)
        header_grid.setColumnStretch(1, 0)
        header_grid.setColumnStretch(2, 1)
        header_grid.setColumnStretch(3, 0)
        self.workshop_clip = QWidget(header_host)
        self.workshop_clip.setObjectName("workshopClip")
        self.workshop_clip.setStyleSheet("QWidget#workshopClip {background:transparent;border:0;}")
        self.workshop_clip.setFixedSize(568,150)
        self.workshop_clip.hide()
        header_grid.addWidget(self.workshop_clip,0,1,Qt.AlignHCenter|Qt.AlignTop)
        self.workshop_motion = QVariantAnimation(self)
        self.workshop_motion.setDuration(610)
        self.workshop_motion.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.workshop_motion.valueChanged.connect(self.shape_workshop)
        self.workshop_width = 258
        self.right_header_panel = QWidget(header_host)
        self.right_header_panel.setObjectName("studioHeaderTools")
        self.right_header_panel.setFixedWidth(340)
        right_header_layout = QVBoxLayout(self.right_header_panel)
        right_header_layout.setContentsMargins(0,0,0,0)
        right_header_layout.setSpacing(6)
        self.context_bar = QFrame(self.right_header_panel)
        self.context_bar.setObjectName("floatingTypographyBar")
        self.context_bar.setFixedSize(258,44)
        context_layout = QVBoxLayout(self.context_bar)
        context_layout.setContentsMargins(6,4,6,4)
        context_layout.setSpacing(0)
        context_layout.setAlignment(Qt.AlignTop|Qt.AlignLeft)
        self.context_title = QLabel()
        header.addWidget(self.context_title,0,Qt.AlignTop)
        context_layout.addLayout(header)
        self.artwork_swatches = QWidget()
        self.artwork_row = QHBoxLayout(self.artwork_swatches)
        self.artwork_row.setContentsMargins(0,0,0,0)
        self.artwork_row.setSpacing(4)
        header.insertWidget(0,self.artwork_swatches,0,Qt.AlignTop)
        self.artwork_swatches.hide()
        self.page_tools = QWidget()
        self.page_tools.setObjectName("pageToolIcons")
        self.page_tools.setStyleSheet("QWidget#pageToolIcons {background:transparent;border:0;}")
        tools_grid = QGridLayout(self.page_tools)
        tools_grid.setContentsMargins(0,0,0,0)
        for i,(title,action) in enumerate((("Master layout",self.edit_master_layout),
                ("Compare slides",self.compare_slides),("Slide versions",self.slide_versions),
                ("Find and replace",self.deck_replace),("Inspect presentation",self.inspect_deck),("Slide music",self.edit_slide_music),
                ("Create text",self.arm_text_box))):
            if title=="Slide music":
                continue
            button = QToolButton()
            button.setProperty("pageToolIcon",i)
            button.setFixedSize(32,32)
            button.setIcon(page_tool_icon(i))
            button.setIconSize(QSize(20,20))
            button.setCursor(Qt.PointingHandCursor)
            set_caption(button,"setToolTip",msg(title))
            set_caption(button,"setAccessibleName",msg(title))
            button.setStyleSheet("QToolButton {background:rgb(83,60,105);border:0;border-radius:7px;} QToolButton:hover {background:rgb(117,75,148);}")
            button.clicked.connect(action)
            tools_grid.addWidget(button,0,i if i<5 else i-1,Qt.AlignLeft)
        import_button = QToolButton()
        import_button.setIcon(self.style().standardIcon(QStyle.SP_DialogOpenButton))
        import_button.setFixedSize(32,32)
        set_caption(import_button,"setToolTip",msg("Import presentation"))
        set_caption(import_button,"setAccessibleName",msg("Import presentation"))
        import_button.clicked.connect(self.import_presentation)
        tools_grid.addWidget(import_button,0,6)
        tools_grid.setVerticalSpacing(4)
        tools_grid.setHorizontalSpacing(4)
        context_layout.addWidget(self.page_tools)
        self.swap_button = self.make_button(msg("Swap images"),"secondary",self.swap_images)
        header.addWidget(self.swap_button)
        self.swap_button.hide()
        self.context_color = self.make_button(msg("Color"),"secondary",self.pick_tool_color)
        header.addWidget(self.context_color)
        self.shape_effect_button = self.make_button(msg("Animation"), "secondary", self.choose_shape_animation)
        self.shape_effect_button.setObjectName("shapeAnimationButton")
        self.shape_effect_button.setFixedHeight(34)
        self.shape_effect_button.setFocusPolicy(Qt.StrongFocus)
        self.shape_effect_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self.shape_effect_button.setIconSize(QSize(16,16))
        context_layout.insertWidget(0, self.shape_effect_button)
        self.shape_effect_button.hide()
        self.context_controls = {}
        for field,caption in (("opacity","Opacity"),("thickness","Thickness"),("dash","Line style")):
            group = QWidget()
            layout = QVBoxLayout(group)
            layout.setContentsMargins(0,0,0,0)
            layout.addWidget(localized_widget(QLabel,msg(caption)))
            control = QComboBox() if field=="dash" else QSpinBox()
            if field=="dash":
                for style in DASHES:
                    control.addItem(msg(style),style)
                    control.setItemData(control.count()-1,style,Qt.ItemDataRole.UserRole+1)
                control.currentIndexChanged.connect(lambda _: self.change_tool_property("dash",self.context_controls["dash"][1].currentData()))
            else:
                control.setRange(0 if field=="opacity" else 1,100)
                control.setSuffix("%" if field=="opacity" else " px")
                control.valueChanged.connect(lambda value,key=field: self.change_tool_property(key,value))
            layout.addWidget(control)
            self.context_controls[field] = group, control
            header.addWidget(group)
            group.hide()
        self.arrange_button = self.make_button(msg("Align"),"secondary",self.open_arrange_menu)
        header.addWidget(self.arrange_button)
        self.group_button = self.make_button(msg("Group"),"secondary",self.toggle_active_group)
        header.addWidget(self.group_button)
        self.arrange_button.hide()
        self.group_button.hide()
        self.context_color.hide()
        self.context_title.hide()
        self.import_image_button = self.make_button(msg("Import media"),"secondary",self.add_canvas_image)
        self.import_image_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogOpenButton))
        self.import_image_button.setFixedSize(120,32)
        self.preview_button = self.make_button(msg("Preview"),"secondary",self.preview_design)
        self.preview_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self.preview_button.setFixedSize(self.import_image_button.size())
        self.presentation_music_button = QToolButton()
        self.slide_music_button = QToolButton()
        for button,caption,kind,callback in (
            (self.presentation_music_button,"Presentation music","playlist",self.edit_playlist),
            (self.slide_music_button,"Slide music","slide",self.edit_slide_music),
        ):
            button.setFixedSize(34,32)
            button.setIcon(music_action_icon(kind))
            button.setIconSize(QSize(22,22))
            set_caption(button,"setToolTip",msg(caption))
            set_caption(button,"setAccessibleName",msg(caption))
            button.clicked.connect(callback)
        actions = QHBoxLayout()
        actions.setContentsMargins(0,0,0,0)
        actions.setSpacing(6)
        actions.addStretch()
        actions.addWidget(self.preview_button)
        actions.addWidget(self.import_image_button)
        actions.addWidget(self.presentation_music_button)
        actions.addWidget(self.slide_music_button)
        right_header_layout.addLayout(actions)
        right_header_layout.addWidget(self.context_bar,0,Qt.AlignRight|Qt.AlignTop)
        header_grid.addWidget(self.right_header_panel,0,3,Qt.AlignRight|Qt.AlignTop)
        # The fixed property slot belongs to the canvas column.

        workspace = QHBoxLayout()
        workspace.setSpacing(0)

        tools_panel = FrostedSidebar(page)
        tools_panel.setObjectName("studioGlass")
        tools_panel.setFixedWidth(200)
        tools_layout = QVBoxLayout(tools_panel)
        tools_layout.setContentsMargins(10, 12, 10, 12)
        tools_layout.setSpacing(8)

        self.bottom_dock = QFrame(page)
        self.bottom_dock.setObjectName("designerToolDock")
        dock_layout = QHBoxLayout(self.bottom_dock)
        dock_layout.setContentsMargins(4, 4, 6, 4)
        dock_layout.setAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        self.bottom_dock.setFixedHeight(52)
        workshop = QWidget()
        workshop.setObjectName("workshopGroup")
        choices_layout = QHBoxLayout(workshop)
        choices_layout.setContentsMargins(0,0,0,0)
        self.dock_tools = []
        def toggle_dock(checked):
            self.fit_dock_tools()
            workshop.setVisible(checked)
        opener = studio_tool(self.bottom_dock,"pencil","Workshop",toggle_dock)
        opener.setCheckable(True)
        dock_layout.addWidget(opener)
        dock_layout.addWidget(workshop)
        category = self.workshop_category = QComboBox()
        category.setFixedHeight(32)
        category.setFixedWidth(94)
        workshop.setFixedHeight(48)
        choices_layout.setAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        choices_layout.addWidget(category)
        tools = QStackedWidget()
        choices_layout.addWidget(tools)
        self.pen_buttons = {}
        for title, options in (("Shapes",SHAPES),("Drawing",PENS),("Lines",LINES)):
            category.addItem(msg(title))
            category.setItemData(category.count()-1,title,Qt.ItemDataRole.UserRole+1)
            strip = QWidget()
            row = QHBoxLayout(strip)
            row.setContentsMargins(0,0,0,0)
            row.setSpacing(3)
            for kind,symbol in options.items():
                button = QToolButton()
                button.setText(symbol)
                set_caption(button,"setToolTip",msg(kind.title()))
                set_caption(button,"setAccessibleName",msg(kind.title()))
                button.setFixedSize(46,44)
                self.dock_tools.append(button)
                button.setIcon(workshop_icon(kind))
                button.setIconSize(QSize(29,29))
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                if options is PENS:
                    button.setCheckable(True)
                    self.pen_buttons[kind] = button
                    button.clicked.connect(lambda checked,name=kind:self.select_drawing_tool(name if checked else None))
                else:
                    button.clicked.connect(lambda _,name=kind:self.add_canvas_shape(name))
                row.addWidget(button)
            row.addStretch()
            tools.addWidget(strip)
        category.currentIndexChanged.connect(tools.setCurrentIndex)
        category.currentIndexChanged.connect(lambda _:self.select_drawing_tool(None))
        workshop.hide()
        self.bottom_dock.setStyleSheet("QFrame#designerToolDock {background:rgba(30,33,43,238);"
                                      "border:1px solid rgba(210,212,235,72);border-radius:20px;}"
                                      "QToolButton {background:#363739;border:1px solid #5a5b5d;border-radius:9px;}"
                                      "QToolButton:hover {background:#47484a;} QToolButton:checked {background:#505153;border-color:#c5c6c8;}")
        dock_policy = self.bottom_dock.sizePolicy()
        dock_policy.setRetainSizeWhenHidden(True)
        self.bottom_dock.setSizePolicy(dock_policy)
        self.bottom_dock.show()

        layer_toggle = QToolButton(tools_panel)
        set_caption(layer_toggle, 'setText', msg('Layers'))
        layer_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        layer_toggle.setObjectName("layersHeading")
        layer_toggle.setFixedHeight(32)
        tools_layout.addWidget(layer_toggle)
        layer_panel = QWidget(tools_panel)
        layer_panel.setObjectName("studioLayersBody")
        layer_layout = QVBoxLayout(layer_panel)
        layer_layout.setContentsMargins(0, 0, 0, 0)
        tools_layout.addWidget(layer_panel, 1)
        layer_toggle.clicked.connect(self.show_canvas_layers)
        self.layer_list = LayerList()
        self.layer_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.layer_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.layer_list.customContextMenuRequested.connect(self.open_layer_menu)
        self.layer_list.deleteRequested.connect(lambda: self.slide_canvas.delete_selected())
        self.layer_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        set_caption(self.layer_list, 'setToolTip', msg('Drag to reorder layers'))
        self.layer_list.groupingRequested.connect(lambda ungroup:self.slide_canvas.group_selection(ungroup))
        self.layer_list.toggleRequested.connect(lambda idx:self.slide_canvas.toggle_selection(idx))
        self.layer_list.visibilityRequested.connect(self.toggle_layer_visibility)
        self.layer_list.reorderRequested.connect(self.reorder_canvas_layer)
        self.layer_list.setMinimumHeight(120)
        self.layer_list.setStyleSheet(
            "QListWidget { background: #161719; color: #f0f1f3;"
            " border: 1px solid #3f4042; border-radius: 9px; }"
            "QListWidget::item { padding: 6px; }"
            "QListWidget::item:selected { background: white; color: #232426; }"
        )
        self.layer_list.currentRowChanged.connect(self.select_canvas_layer)
        self.layer_list.itemClicked.connect(lambda layer: self.select_canvas_layer(self.layer_list.row(layer))
                                            if self.slide_canvas.selection_group else None)

        layer_actions = QHBoxLayout()
        layer_actions.addWidget(self.make_button(
            msg('Duplicate'), "secondary", self.duplicate_canvas_object
        ))
        layer_actions.addWidget(self.make_button(
            msg('Delete'), "secondary", self.delete_canvas_object
        ))
        layer_layout.addWidget(self.layer_list, 1)
        layer_layout.addLayout(layer_actions)

        workspace.addWidget(tools_panel)

        preview_panel = CanvasSurface()
        self.preview_panel = preview_panel
        preview_panel.setObjectName("paperStage")

        self.slide_canvas = SlideCanvas()
        self.slide_canvas.layerLocked.connect(self.show_locked_layer)
        self.slide_canvas.setParent(preview_panel)
        preview_panel.canvas = self.slide_canvas
        self.slide_canvas.motion = SlideMotion(self.slide_canvas)
        self.slide_canvas.motion.changed.connect(self.slide_canvas.editor_media_frame)
        self.slide_canvas.motion.failed.connect(lambda message:self.statusBar().showMessage(message,8000))
        self.editor_transport = VideoTransport(self.slide_canvas.motion,self.slide_canvas)
        self.slide_canvas.selectionChanged.connect(self.select_editor_video)
        self.slide_canvas.motion.tracksChanged.connect(lambda:self.select_editor_video(self.slide_canvas.selected))
        bar = preview_panel.music_badge = QFrame(page)
        bar.setObjectName("editorMusicBar")
        bar.setFixedHeight(32)
        bar.setStyleSheet("""
            QFrame#editorMusicBar {background:rgb(78,57,91);border-radius:10px;}
            QFrame#editorMusicBar QToolButton {background:transparent;color:white;border:0;padding:0;}
            QFrame#editorMusicBar QToolButton:hover {background:rgb(119,83,141);border-radius:6px;}
            QFrame#editorMusicBar QLabel {background:transparent;color:white;font-size:11px;}
            QFrame#editorMusicBar QSlider {background:transparent;}
            QFrame#editorMusicBar QSlider::groove:horizontal {height:4px;background:rgb(151,130,164);border-radius:2px;}
            QFrame#editorMusicBar QSlider::sub-page:horizontal {background:rgb(223,191,245);}
            QFrame#editorMusicBar QSlider::handle:horizontal {width:10px;background:white;margin:-3px 0;border-radius:5px;}
        """)
        audio_row = QHBoxLayout(bar)
        audio_row.setContentsMargins(5,1,5,1)
        audio_row.setSpacing(4)
        note = QToolButton()
        note.setIcon(page_tool_icon(5))
        note.setIconSize(QSize(17,17))
        note.setFixedSize(22,21)
        set_caption(note,"setToolTip",msg("Slide music"))
        set_caption(note,"setAccessibleName",msg("Slide music"))
        note.clicked.connect(self.edit_slide_music)
        audio_row.addWidget(note)
        self.editor_track_label = QLabel()
        self.editor_track_label.setTextFormat(Qt.PlainText)
        self.editor_track_label.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        audio_row.addWidget(self.editor_track_label,1)
        bar.hide()
        self.slide_canvas.imageRequested.connect(self.add_canvas_image)
        self.slide_canvas.backgroundRequested.connect(self.choose_slide_background)
        self.slide_canvas.backgroundImageRequested.connect(self.choose_background_image)
        self.slide_canvas.deleteRequested.connect(self.delete_canvas_object)
        self.slide_canvas.background = QColor(self.settings_default_color)
        self.slide_background = QColor(self.settings_default_color)
        self.slide_preview = self.slide_canvas

        center_column = QVBoxLayout()
        center_column.setContentsMargins(12, 10, 12, 8)
        center_column.setSpacing(8)
        center_column.addWidget(header_host)
        center_column.addWidget(preview_panel, 1)
        self.music_clearance = QWidget()
        self.music_clearance.setFixedHeight(bar.height()+5)
        self.music_clearance.hide()
        center_column.addWidget(self.music_clearance)
        self.design_pages = [self.blank_design_page()]
        self.design_index = 0
        self.page_renderer = SlideCanvas()
        self.page_renderer.setParent(page)
        self.page_renderer.hide()
        self.page_renderer.image_cache = self.slide_canvas.image_cache
        footer = QHBoxLayout()
        footer.setContentsMargins(0,0,0,0)
        footer.addWidget(self.bottom_dock)
        self.slide_strip = SlideStrip()
        self.slide_strip.setFlow(QListWidget.Flow.TopToBottom)
        self.slide_strip.setWrapping(False)
        self.slide_strip.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.slide_strip.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.slide_strip.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.slide_strip.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.slide_strip.setIconSize(QSize(96,54))
        self.slide_strip.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.slide_strip.setMinimumWidth(82)
        self.slide_strip.setStyleSheet("QListWidget{background:transparent;border:0;} QListWidget::item{padding:3px;border:2px solid transparent;border-radius:6px;} QListWidget::item:selected{background:#3d3e40;color:white;border-color:#97989a;}")
        self.slide_strip.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.slide_strip.customContextMenuRequested.connect(self.open_slide_menu)
        self.slide_strip.currentRowChanged.connect(self.switch_design_page)
        self.slide_strip.moved.connect(self.move_design_page)
        footer.setContentsMargins(5,0,0,0)
        footer.setAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        footer.addStretch()
        add_page = QToolButton()
        add_page.setText("+")
        set_caption(add_page,"setToolTip",msg("New slide"))
        set_caption(add_page,"setAccessibleName",msg("New slide"))
        add_page.setFixedSize(36,36)
        add_page.clicked.connect(self.insert_design_page)

        center_column.addLayout(footer)
        self.thumb_timer = QTimer(self)
        self.thumb_timer.setSingleShot(True)
        self.thumb_timer.setInterval(120)
        self.thumb_timer.timeout.connect(self.update_current_thumbnail)
        self.slide_canvas.previewChanged.connect(self.queue_thumbnail)
        self.rebuild_slide_strip()
        workspace.addLayout(center_column, 1)

        # RIGHT: OBJECT PROPERTIES PANEL
        geometry_panel = FrostedSidebar(page)
        geometry_panel.setObjectName("studioGlass")
        geometry_panel.setFixedWidth(184)

        geometry_layout = QVBoxLayout(geometry_panel)
        geometry_layout.setContentsMargins(10, 12, 10, 12)
        geometry_layout.setSpacing(12)

        slides_heading = QHBoxLayout()
        slides_title = localized_widget(QLabel, msg("Slides"))
        slides_title.setObjectName("panelHeading")
        slides_heading.addWidget(slides_title, 1)
        slides_heading.addWidget(add_page)
        geometry_layout.addLayout(slides_heading)
        geometry_layout.addWidget(self.slide_strip,1)

        workspace.addWidget(geometry_panel)

        # TOP: TEXT FORMATTING TOOLBAR
        # TYPOGRAPHY PANEL
        self.designer_page = page
        self.preview_panel = preview_panel

        toolbar = QFrame(preview_panel)
        toolbar.setObjectName("floatingTypographyBar")
        toolbar.setFixedHeight(68)
        toolbar.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        toolbar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        # A fixed slot keeps the slide in place when the text controls appear.
        toolbar_slot = toolbar
        toolbar.setParent(self.workshop_clip)
        toolbar.setFixedSize(568,150)
        toolbar_layout = QVBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(8, 2, 8, 2)
        toolbar_layout.setSpacing(3)
        toolbar_top = QHBoxLayout()
        toolbar_top.setSpacing(6)
        toolbar_bottom = QHBoxLayout()
        toolbar_bottom.setSpacing(6)

        toolbar_layout.addLayout(toolbar_top)
        toolbar_layout.addLayout(toolbar_bottom)
        presets = QToolButton(toolbar)
        presets.setText("Aa")
        presets.setFixedSize(47,34)
        set_caption(presets,"setToolTip",msg("Text styles"))
        set_caption(presets,"setAccessibleName",msg("Text styles"))
        presets.setPopupMode(QToolButton.InstantPopup)
        preset_menu = presentation_menu(presets)
        for caption,size,bold,italic in (
            ("Presentation title",76,True,False),("Subtitle",44,False,False),
            *((msg("Heading {0}",n),px,True,False) for n,px in enumerate((60,50,42,36,30,26),1)),
            ("Body text",30,False,False),("Caption",21,False,False),
            ("Quotation",34,False,True),("Footnote",16,False,False)):
            action = preset_menu.addAction(caption if isinstance(caption,UiMessage) else msg(caption))
            set_caption(action,"setText",caption if isinstance(caption,UiMessage) else msg(caption))
            action.triggered.connect(lambda checked=False,s=size,b=bold,i=italic:self.apply_type_preset(s,b,i))
        presets.setMenu(preset_menu)
        toolbar_top.addWidget(presets,0,Qt.AlignBottom)

        font_group = QVBoxLayout()
        font_group.setSpacing(4)
        font_label = localized_widget(QLabel, msg('Font family'))
        font_label.setObjectName("sectionTitle")
        font_group.addWidget(font_label)

        self.property_font = FontPicker()
        self.property_font.aboutToOpen.connect(self.finish_workshop_motion)
        self.property_font.setEditable(False)
        self.property_font.setMinimumHeight(34)
        self.property_font.setFixedWidth(148)
        self.property_font.setCursor(Qt.CursorShape.PointingHandCursor)
        font_group.addWidget(self.property_font)
        toolbar_top.addLayout(font_group)

        size_group = QVBoxLayout()
        size_group.setSpacing(4)
        size_label = localized_widget(QLabel, msg('Font size'))
        size_label.setObjectName("sectionTitle")
        size_group.addWidget(size_label)

        self.property_size = TypographySizeBox()
        self.property_size.setRange(8, 1000)
        self.property_size.setValue(36)
        self.property_size.setSuffix(" px")
        self.property_size.setMinimumHeight(34)
        self.property_size.setFixedWidth(82)
        size_group.addWidget(self.property_size)
        toolbar_top.addLayout(size_group)

        self.property_color_button = self.make_button(
            msg('Text color'), "secondary", self.choose_text_color
        )
        set_caption(self.property_color_button, 'setText', "A")
        self.property_color_button.setFixedSize(54,34)
        color_group = QVBoxLayout()
        color_group.setSpacing(4)
        color_label = localized_widget(QLabel,msg("Text color"))
        color_label.setObjectName("sectionTitle")
        color_label.setMinimumWidth(78)
        color_group.addWidget(color_label)
        color_group.addWidget(self.property_color_button)
        toolbar_top.addLayout(color_group)

        style_group = QVBoxLayout()
        style_group.setSpacing(4)
        style_label = localized_widget(QLabel, msg('Style'))
        style_label.setObjectName("sectionTitle")
        style_group.addWidget(style_label)

        style_controls = QHBoxLayout()
        style_controls.setSpacing(8)
        self.property_bold = localized_widget(QPushButton, msg('Bold'))
        self.property_italic = localized_widget(QPushButton, msg('Italic'))
        self.property_bold.setCheckable(True)
        self.property_italic.setCheckable(True)
        self.property_bold.setObjectName("textEmphasisToggle")
        self.property_italic.setObjectName("textEmphasisToggle")
        for button, symbol in ((self.property_bold, "B"), (self.property_italic, "I")):
            set_caption(button, "setToolTip", button._ui_captions["setText"])
            set_caption(button, "setText", symbol)
            button.setFixedSize(34, 34)
        self.property_bold.setStyleSheet("font-weight:bold;")
        self.property_italic.setStyleSheet("font-style:italic;")
        style_controls.addWidget(self.property_bold)
        style_controls.addWidget(self.property_italic)
        style_group.addLayout(style_controls)
        toolbar_top.addLayout(style_group)
        toolbar_top.addSpacing(0)

        alignment_group = QVBoxLayout()
        alignment_group.setSpacing(4)
        alignment_label = localized_widget(QLabel, msg('Alignment'))
        alignment_label.setObjectName("sectionTitle")
        alignment_label.setMinimumWidth(78)
        alignment_group.addWidget(alignment_label)

        alignment_buttons_row = QHBoxLayout()
        alignment_buttons_row.setSpacing(5)

        self.property_alignment = "left"
        self.property_alignment_button = QPushButton()
        self.property_alignment_button.setObjectName("alignmentButton")
        self.property_alignment_button.setFixedSize(42, 36)
        self.property_alignment_button.setIconSize(QSize(26, 26))
        set_caption(self.property_alignment_button, 'setToolTip', msg("{0}: {1}", msg("Alignment"), msg("Left")))
        self.property_alignment_button.setIcon(
            self.make_alignment_icon("left")
        )
        self.property_alignment_button.clicked.connect(
            self.cycle_text_alignment
        )
        alignment_buttons_row.addWidget(self.property_alignment_button)

        alignment_group.addLayout(alignment_buttons_row)
        toolbar_top.addLayout(alignment_group)
        toolbar_top.addStretch()

        # SECOND ROW: DECORATION, OPACITY AND SPACING
        self.property_underline = localized_widget(QPushButton, msg('Underline'))
        self.property_strikeout = localized_widget(QPushButton, msg('Strikethrough'))
        self.property_underline.setCheckable(True)
        self.property_underline.setObjectName("textEmphasisToggle")
        self.property_strikeout.setCheckable(True)
        self.property_strikeout.setObjectName("textEmphasisToggle")
        self.property_underline.setFixedHeight(34)
        self.property_strikeout.setFixedHeight(34)
        decoration_group = QHBoxLayout()
        decoration_group.setSpacing(8)
        for button, symbol in ((self.property_underline, "U"), (self.property_strikeout, "S")):
            set_caption(button, "setToolTip", button._ui_captions["setText"])
            set_caption(button, "setText", symbol)
            button.setFixedWidth(34)
        self.property_underline.setStyleSheet("text-decoration:underline;")
        self.property_strikeout.setStyleSheet("text-decoration:line-through;")
        decoration_group.addWidget(self.property_underline)
        decoration_group.addWidget(self.property_strikeout)
        toolbar_bottom.addLayout(decoration_group)

        opacity_group = QVBoxLayout()
        opacity_group.setSpacing(3)
        opacity_label = localized_widget(QLabel, msg('Opacity'))
        opacity_label.setObjectName("sectionTitle")
        opacity_group.addWidget(opacity_label)

        opacity_row = QHBoxLayout()
        opacity_row.setSpacing(7)

        self.property_opacity = QSlider(Qt.Orientation.Horizontal)
        self.property_opacity.setRange(0, 100)
        self.property_opacity.setValue(100)
        self.property_opacity.setFixedWidth(72)
        self.property_opacity.setMinimumHeight(22)

        self.property_opacity_value = localized_widget(QLabel, "100%")
        self.property_opacity_value.setFixedWidth(38)
        self.property_opacity_value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.property_opacity_value.setObjectName("toolbarValuePill")
        self.property_opacity_value.setMinimumHeight(27)

        opacity_row.addWidget(self.property_opacity)
        opacity_row.addWidget(self.property_opacity_value)
        opacity_group.addLayout(opacity_row)
        toolbar_bottom.addLayout(opacity_group)

        def make_spacing_control(label_text, minimum, maximum):
            group = QVBoxLayout()
            group.setSpacing(3)

            label = localized_widget(QLabel, label_text)
            label.setObjectName("sectionTitle")
            group.addWidget(label)

            row = QHBoxLayout()
            row.setSpacing(7)

            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(minimum, maximum)
            slider.setValue(0)
            slider.setFixedWidth(72)
            slider.setMinimumHeight(19)
            slider.setObjectName("spacingSlider")

            value_label = localized_widget(QLabel, "0.0 px")
            value_label.setObjectName("toolbarValuePill")
            value_label.setFixedWidth(48)
            value_label.setMinimumHeight(24)
            value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

            row.addWidget(slider)
            row.addWidget(value_label)
            group.addLayout(row)

            return slider, value_label, group

        (
            self.property_letter_spacing,
            self.property_letter_spacing_value,
            letter_spacing_group
        ) = make_spacing_control(msg('Letter spacing'), -100, 500)

        (
            self.property_line_spacing,
            self.property_line_spacing_value,
            line_spacing_group
        ) = make_spacing_control(msg('Line spacing'), -150, 600)

        toolbar_bottom.addLayout(letter_spacing_group)
        toolbar_bottom.addLayout(line_spacing_group)

        toolbar_bottom.addStretch()
        effects = QHBoxLayout()
        effects.setContentsMargins(7,0,7,0)
        effects.setSpacing(6)
        toolbar_layout.addLayout(effects)
        self.outline_button = QToolButton()
        self.outline_button.setFixedSize(30,26)
        self.outline_button.clicked.connect(self.choose_outline_color)
        effects.addWidget(localized_widget(QLabel,msg("Outline color")))
        effects.addWidget(self.outline_button)
        self.outline_width = QSlider(Qt.Horizontal)
        self.outline_width.setRange(0,20)
        self.outline_value = QLabel()
        self.weight_slider = QSlider(Qt.Horizontal)
        self.weight_slider.setRange(1,9)
        self.weight_value = QLabel()
        for key,slider,label in (("Outline width",self.outline_width,self.outline_value),
                                 ("Font weight",self.weight_slider,self.weight_value)):
            effects.addWidget(localized_widget(QLabel,msg(key)))
            set_caption(slider,"setAccessibleName",msg(key))
            slider.setMinimumWidth(48)
            effects.addWidget(slider,1)
            effects.addWidget(label)
            slider.valueChanged.connect(lambda _:self.apply_text_properties())

        self.property_widgets = [
            self.property_font,
            self.property_size,
            self.property_color_button,
            self.property_bold,
            self.property_italic,
            self.property_underline,
            self.property_strikeout,
            self.property_opacity,
            self.property_opacity_value,
            self.property_letter_spacing,
            self.property_letter_spacing_value,
            self.property_line_spacing,
            self.property_line_spacing_value,
            self.property_alignment_button
        ]

        for widget in self.property_widgets:
            widget.setEnabled(False)

        # Font boyutu tek spinbox uzerinden kontrol edilir.
        self.property_size.valueChanged.connect(
            lambda value: self.apply_text_properties()
        )
        self.property_font.textActivated.connect(
            lambda family: self.apply_text_properties(font_family=family)
        )
        self.property_bold.toggled.connect(
            lambda checked: self.apply_text_properties()
        )
        self.property_italic.toggled.connect(
            lambda checked: self.apply_text_properties()
        )
        self.property_underline.toggled.connect(
            lambda checked: self.apply_text_properties()
        )
        self.property_strikeout.toggled.connect(
            lambda checked: self.apply_text_properties()
        )
        self.property_opacity.valueChanged.connect(
            lambda value: set_caption(self.property_opacity_value, 'setText', f"{value}%")
        )
        self.property_opacity.valueChanged.connect(
            lambda value: self.apply_text_properties()
        )
        self.property_letter_spacing.valueChanged.connect(
            lambda value: set_caption(self.property_letter_spacing_value, 'setText', 
                f"{value / 10:.1f} px"
            )
        )
        self.property_letter_spacing.valueChanged.connect(
            lambda value: self.apply_text_properties()
        )

        self.property_line_spacing.valueChanged.connect(
            lambda value: set_caption(self.property_line_spacing_value, 'setText', 
                f"{value / 10:.1f} px"
            )
        )
        self.property_line_spacing.valueChanged.connect(
            lambda value: self.apply_text_properties()
        )

        self.slide_canvas.selectionChanged.connect(
            self.refresh_text_properties
        )
        self.slide_canvas.selectionChanged.connect(
            self.sync_layer_selection
        )
        self.refresh_layer_list()

        for label in toolbar.findChildren(QLabel,"sectionTitle"):
            label.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            label.setToolTip(label.text())
        self.toolbar_slot = toolbar_slot
        self.typography_toolbar = toolbar
        toolbar.hide()
        toolbar_slot.hide()

        root.addLayout(workspace, 1)
        root.addWidget(self.editor_transport)



        # SHINE UP - COMPLETE SLIDE DESIGNER THEME
        page.setStyleSheet("""
            QWidget#createSlidePage {
                background-color: #111214;
                color: #f0f1f3;
                font-family: "Segoe UI";
                font-size: 11px;
            }

            QWidget#createSlidePage QFrame#panel {
                background-color: #1d1e20;
                border: 1px solid #383b40;
                border-radius: 18px;
            }

            QWidget#createSlidePage QLabel {
                color: #e5e6e8;
                background: transparent;
            }

            QWidget#createSlidePage QLabel#sectionTitle {
                color: #b3b4b6;
                font-size: 10px;
                font-weight: 800;
                letter-spacing: 1.2px;
                padding-bottom: 3px;
            }

            QWidget#createSlidePage QLineEdit,
            QWidget#createSlidePage QTextEdit {
                background-color: #161719;
                color: #f0f1f3;
                border: 1px solid #3f4042;
                border-radius: 11px;
                padding: 10px 12px;
                selection-background-color: #746285;
                font-size: 12px;
            }

            QWidget#createSlidePage QLineEdit:hover,
            QWidget#createSlidePage QTextEdit:hover {
                border: 1px solid #666769;
                background-color: #1d1e20;
            }

            QWidget#createSlidePage QLineEdit:focus,
            QWidget#createSlidePage QTextEdit:focus {
                border: 1px solid #746285;
                background-color: #212224;
            }

            QWidget#createSlidePage QLineEdit::placeholder,
            QWidget#createSlidePage QTextEdit {
                selection-background-color: #746285;
            }

            QWidget#createSlidePage QSpinBox,
            QWidget#createSlidePage QComboBox,
            QWidget#createSlidePage QFontComboBox {
                background-color: #1c1d1f;
                color: #f0f1f3;
                border: 1px solid #454648;
                border-radius: 10px;
                padding: 6px 10px;
                min-height: 22px;
                font-size: 11px;
                font-weight: 650;
            }

            QWidget#createSlidePage QSpinBox:hover,
            QWidget#createSlidePage QComboBox:hover,
            QWidget#createSlidePage QFontComboBox:hover {
                border: 1px solid #727375;
                background-color: #27282a;
            }

            QWidget#createSlidePage QSpinBox:focus,
            QWidget#createSlidePage QComboBox:focus,
            QWidget#createSlidePage QFontComboBox:focus {
                border: 1px solid #746285;
            }

            QWidget#createSlidePage QComboBox::drop-down,
            QWidget#createSlidePage QFontComboBox::drop-down {
                border: none;
                width: 25px;
            }

            QWidget#createSlidePage QComboBox QAbstractItemView,
            QWidget#createSlidePage QFontComboBox QAbstractItemView {
                background-color: #222325;
                color: #f0f1f3;
                border: 1px solid #525355;
                selection-background-color: #746285;
                selection-color: white;
                outline: none;
                padding: 5px;
            }

            QWidget#createSlidePage QSpinBox::up-button,
            QWidget#createSlidePage QSpinBox::down-button {
                background-color: #363739;
                border: none;
                width: 20px;
                margin: 3px;
                border-radius: 5px;
            }

            QWidget#createSlidePage QSpinBox::up-button:hover,
            QWidget#createSlidePage QSpinBox::down-button:hover {
                background-color: #746285;
            }

            QWidget#createSlidePage QPushButton {
                border-radius: 10px;
                padding: 9px 14px;
                font-size: 10px;
                font-weight: 800;
                letter-spacing: 0.5px;
                min-height: 22px;
            }

            QWidget#createSlidePage QPushButton:hover {
                border: 1px solid #746285;
            }

            QWidget#createSlidePage QPushButton:pressed {
                padding-top: 11px;
                padding-bottom: 7px;
            }

            QWidget#createSlidePage QPushButton:disabled {
                color: #737476;
                background-color: #262729;
                border: 1px solid #353638;
            }

            QWidget#createSlidePage QCheckBox {
                color: #e6e7e9;
                spacing: 7px;
                font-size: 11px;
                font-weight: 650;
                padding: 4px;
            }

            QWidget#createSlidePage QCheckBox::indicator {
                width: 17px;
                height: 17px;
                border-radius: 5px;
                background-color: #17181a;
                border: 1px solid #565759;
            }

            QWidget#createSlidePage QCheckBox::indicator:hover {
                border: 1px solid #746285;
            }

            QWidget#createSlidePage QCheckBox::indicator:checked {
                background-color: #746285;
                border: 1px solid #9fa0a2;
            }

            QWidget#createSlidePage QFrame#propertyFieldCard {
                background-color: #222325;
                border: 1px solid #3f4042;
                border-radius: 12px;
            }

            QWidget#createSlidePage QFrame#propertyFieldCard:hover {
                background-color: #2a2b2d;
                border: 1px solid #666769;
            }

            QWidget#createSlidePage QFrame#propertyFieldCard QLabel {
                color: #cdced0;
                font-size: 10px;
                font-weight: 800;
                letter-spacing: 0.8px;
            }

            QWidget#createSlidePage QLabel#designerHint {
                color: #939496;
                font-size: 9px;
                letter-spacing: 1px;
            }

            QFrame#floatingTypographyBar {
                background-color: #1d1e20;
                border: 1px solid #606163;
                border-radius: 15px;
            }

            QFrame#floatingTypographyBar QLabel {
                background: transparent;
                border: none;
                color: #c1c2c4;
            }

            QFrame#floatingTypographyBar QCheckBox {
                spacing: 4px;
                padding: 2px;
            }

            QFrame#floatingTypographyBar QPushButton {
                border-radius: 8px;
                padding: 4px;
                min-height: 20px;
            }

            QFrame#floatingTypographyBar QPushButton#textEmphasisToggle,
            QFrame#floatingTypographyBar QCheckBox#textStyleToggle {
                color: #e6e7e9;
                background-color: #27282a;
                border: 1px solid #454648;
                border-radius: 9px;
                padding: 5px 10px;
                spacing: 0px;
                font-size: 11px;
                font-weight: 750;
            }

            QFrame#floatingTypographyBar QPushButton#textEmphasisToggle:hover,
            QFrame#floatingTypographyBar QCheckBox#textStyleToggle:hover {
                background-color: #37383a;
                border: 1px solid #746285;
            }

            QFrame#floatingTypographyBar QPushButton#textEmphasisToggle:checked,
            QFrame#floatingTypographyBar QCheckBox#textStyleToggle:checked {
                color: white;
                background-color: #746285;
                border: 1px solid #9fa0a2;
            }

            QFrame#floatingTypographyBar QCheckBox#textEmphasisToggle::indicator,
            QFrame#floatingTypographyBar QCheckBox#textStyleToggle::indicator {
                width: 0px;
                height: 0px;
                image: none;
                border: none;
                background: transparent;
            }

            QFrame#floatingTypographyBar QLabel#toolbarValuePill {
                color: #f0f1f3;
                background: transparent;
                border: none;
                border-radius: 8px;
                padding: 3px 5px;
                font-size: 10px;
                font-weight: 850;
            }

            QFrame#floatingTypographyBar QComboBox {
                padding-right: 27px;
            }

            QFrame#floatingTypographyBar QComboBox::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 25px;
                border-left: 1px solid #515254;
                border-top-right-radius: 8px;
                border-bottom-right-radius: 8px;
                background: #343537;
            }

            QFrame#floatingTypographyBar QComboBox::down-arrow {
                image: none;
                width: 0px;
                height: 0px;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 6px solid #dadbdd;
            }

            QFrame#floatingTypographyBar QSlider::groove:horizontal {
                height: 6px;
                background: #3a3b3d;
                border: 1px solid #515254;
                border-radius: 3px;
            }

            QFrame#floatingTypographyBar QSlider::sub-page:horizontal {
                background: #746285;
                border-radius: 3px;
            }

            QFrame#floatingTypographyBar QSlider::add-page:horizontal {
                background: #3a3b3d;
                border: 1px solid #515254;
                border-radius: 3px;
            }

            QFrame#floatingTypographyBar QSlider::handle:horizontal {
                width: 14px;
                height: 14px;
                margin: -5px 0px;
                background: #f0f1f3;
                border: 2px solid #746285;
                border-radius: 7px;
            }

            QFrame#floatingTypographyBar QSlider::handle:horizontal:hover {
                background: white;
                border: 2px solid #acadaf;
            }
        """)

        # Keep the paper surround optically continuous through layout containers.
        page.setStyleSheet(page.styleSheet() + """
            QFrame#floatingTypographyBar > .QWidget, QFrame#floatingTypographyBar QLabel,
            QFrame#floatingTypographyBar QSpinBox QLineEdit, QFrame#designerToolDock QWidget#workshopGroup,
            QFrame#designerToolDock QStackedWidget, QFrame#designerToolDock QStackedWidget > QWidget,
            QWidget#studioHeader, QFrame#paperStage, QFrame#studioGlass, QWidget#studioLayersBody {
                background: transparent; border: none;
            }
            QWidget#createSlidePage QFrame#propertyFieldCard {
                background: rgba(36,38,47,170); border: 1px solid rgb(73,75,87); border-radius: 10px;
            }
            QWidget#createSlidePage QLabel#sectionTitle { color: rgb(218,216,228); }
            QFrame#floatingTypographyBar { background: rgb(40,41,50); border:0; }
        """)
        for sidebar in (tools_panel, geometry_panel):
            sidebar.setStyleSheet("""
                QLabel { color: rgb(230,234,245); background:transparent; }
                QPushButton,QToolButton { color:white;background:rgba(98,108,132,80);border:1px solid rgba(203,211,237,56);border-radius:9px;padding:4px; }
                QPushButton:hover,QToolButton:hover { background:rgba(144,120,178,112);border-color:rgb(186,169,221); }
                QFrame#propertyFieldCard { background:rgba(36,42,56,156);border:1px solid rgba(180,194,220,50);border-radius:11px; }
            """)
        self.layer_list.setStyleSheet("QListWidget {background:rgba(19,23,32,142);color:white;border:1px solid rgba(204,210,235,55);border-radius:10px;} QListWidget::item {padding:6px;} QListWidget::item:selected {background:white;color:rgb(27,30,38);}")
        for button in tools_panel.findChildren(QPushButton):
            button.setStyleSheet("QPushButton { color:rgb(230,227,237); background:rgb(49,50,61);"
                                 " border:1px solid rgb(80,79,94); border-radius:8px; padding:4px; }"
                                 "QPushButton:hover {background:rgb(73,62,86);border-color:rgb(163,138,182);}")
        self.layer_list.setStyleSheet("QListWidget {background:rgb(31,32,40);color:rgb(234,230,242);"
                                     "border:1px solid rgb(67,66,79);border-radius:10px;}"
                                     "QListWidget::item {padding:7px;}"
                                     "QListWidget::item:selected {background:white;color:rgb(32,31,41);}")
        return page



    def position_typography_toolbar(self, index):
        toolbar = getattr(self, "typography_toolbar", None)
        if toolbar is None:
            return
        if not (0 <= index < len(self.slide_canvas.items)):
            toolbar.hide()
            return
        toolbar.show()

    def fit_dock_tools(self):
        size = max(18,min(46,(self.preview_panel.width()-194)//len(SHAPES)))
        for button in self.dock_tools:
            button.setFixedWidth(size)
            icon = min(size-4,29)
            button.setIconSize(QSize(icon,icon))

    def finish_workshop_motion(self):
        if self.workshop_motion.state() == self.workshop_motion.State.Running:
            self.workshop_motion.stop()
            self.shape_workshop(self.workshop_width)

    def shape_workshop(self,width):
        from PySide6.QtGui import QRegion
        width = round(width)
        self.workshop_clip.setFixedWidth(width)
        height = self.toolbar_slot.height() if not self.toolbar_slot.isHidden() else self.context_bar.height()
        outline = QPainterPath()
        radius = 8
        outline.addRoundedRect(QRectF(0,0,width,height),radius,radius)
        self.workshop_clip.setMask(QRegion(outline.toFillPolygon().toPolygon()))

    def refresh_text_properties(self, index):
        valid = not self.slide_canvas.selection_group and 0 <= index < len(self.slide_canvas.items)
        item = self.slide_canvas.items[index] if valid else None
        is_text = valid and item.get("type", "text") == "text"
        self.toolbar_slot.setVisible(is_text)
        self.workshop_clip.setVisible(is_text)
        self.context_bar.setVisible(True)
        self.refresh_tool_context(item)
        compact = not valid and not self.slide_canvas.selection_group and not self.slide_canvas.draw_tool
        width = 568 if is_text else 258 if compact else 366 if item and item.get("type")=="image" else 505
        is_shape = bool(item and item.get("type") == "shape")
        context_width = 340 if is_shape else 258 if is_text else width
        self.context_bar.setFixedSize(context_width, 94 if is_shape else 82 if is_text else 44 if compact else 112 if item else 77)
        if item:
            self.shape_effect_button.setFixedWidth(context_width - 12)
        self.right_header_panel.setFixedWidth(max(340,context_width))
        if is_text:
            self.shape_workshop(width)

        for widget in self.property_widgets:
            widget.setEnabled(is_text)
        if not valid:
            self.typography_toolbar.hide()
            return

        if not is_text:
            self.typography_toolbar.hide()
            return


        controls = [
            self.property_font,
            self.property_size,
            self.property_bold,
            self.property_italic,
            self.property_underline,
            self.property_strikeout,
            self.property_opacity,
            self.property_letter_spacing,
            self.property_line_spacing,
            self.property_alignment_button
        ]

        for control in controls:
            control.blockSignals(True)

        family = item.get("font_family", "Segoe UI")
        self.property_font.setCurrentIndex(self.property_font.findText(family))
        self.property_font.setPlaceholderText(family)
        for slider,value in ((self.weight_slider,item.get("font_weight",400)//100),
                             (self.outline_width,round(item.get("outline_width",0)*2))):
            slider.blockSignals(True)
            slider.setValue(value)
            slider.blockSignals(False)
        self.refresh_glyph_controls(item)
        self.property_size.setValue(item.get("font", 36))

        self.property_bold.setChecked(item.get("bold", False))
        self.property_italic.setChecked(item.get("italic", False))
        self.property_underline.setChecked(item.get("underline", False))
        self.property_strikeout.setChecked(item.get("strikeout", False))

        opacity = max(0, min(100, int(item.get("opacity", 100))))
        self.property_opacity.setValue(opacity)
        set_caption(self.property_opacity_value, 'setText', f"{opacity}%")

        self.property_letter_spacing.setValue(
            round(float(item.get("letter_spacing", 0.0)) * 10)
        )
        self.property_line_spacing.setValue(
            round(float(item.get("line_spacing", 0.0)) * 10)
        )

        set_caption(self.property_letter_spacing_value, 'setText', 
            f"{self.property_letter_spacing.value() / 10:.1f} px"
        )
        set_caption(self.property_line_spacing_value, 'setText', 
            f"{self.property_line_spacing.value() / 10:.1f} px"
        )

        alignment = resolved_text_alignment(item)
        if alignment not in ("left", "center", "right"):
            alignment = "left"
        self.property_alignment = alignment
        self.property_alignment_button.setIcon(
            self.make_alignment_icon(alignment)
        )
        set_caption(self.property_alignment_button, 'setToolTip', 
            msg("{0}: {1}", msg("Alignment"), msg(alignment.title()))
        )

        for control in controls:
            control.blockSignals(False)

        color = item.get("color", QColor("#FFFFFF"))
        self.update_text_color_swatch(color)
        self.position_typography_toolbar(index)

    def make_alignment_icon(self, alignment_name):
        pixmap = QPixmap(30, 30)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor("#49355c" if getattr(self,"_theme_is_light",False) else "#e2e8f0"), 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)

        for row_index, length in enumerate([19, 13, 17]):
            if alignment_name == "left":
                x1 = 5
            elif alignment_name == "center":
                x1 = (30 - length) / 2
            else:
                x1 = 25 - length

            y = 7 + row_index * 8
            painter.drawLine(
                int(x1), y, int(x1 + length), y
            )

        painter.end()
        return QIcon(pixmap)

    def cycle_text_alignment(self):
        index = self.slide_canvas.selected
        if not 0 <= index < len(self.slide_canvas.items):
            return

        order = ("left", "center", "right")
        current = resolved_text_alignment(self.slide_canvas.items[index])
        if current not in order:
            current = "left"

        next_index = (order.index(current) + 1) % len(order)
        self.property_alignment = order[next_index]

        self.property_alignment_button.setIcon(
            self.make_alignment_icon(self.property_alignment)
        )
        set_caption(self.property_alignment_button, 'setToolTip', 
            msg("{0}: {1}", msg("Alignment"), msg(self.property_alignment.title()))
        )
        self.apply_text_properties()

    def apply_type_preset(self,size,bold,italic):
        for widget,setter,value in ((self.property_size,"setValue",size),(self.property_bold,"setChecked",bold),
                                    (self.property_italic,"setChecked",italic)):
            before = widget.blockSignals(True)
            getattr(widget,setter)(value)
            widget.blockSignals(before)
        self.apply_text_properties()

    def apply_text_properties(self, font_family=None):
        index = self.slide_canvas.selected
        if not 0 <= index < len(self.slide_canvas.items):
            return

        item = self.slide_canvas.items[index]
        canvas = self.slide_canvas
        canvas.push_history()

        old_width_signature = (
            item.get("font_family", "Segoe UI"),
            item.get("font", 64),
            item.get("font_weight",400),
            item.get("bold", False),
            item.get("italic", False),
            item.get("underline", False),
            item.get("strikeout", False),
            float(item.get("letter_spacing", 0.0))
        )

        old_height_signature = (
            old_width_signature,
            float(item.get("line_spacing", 0.0))
        )

        old_required_width = canvas.required_text_width(dict(item))
        old_required_height = canvas.required_text_height(dict(item))

        item["font_family"] = font_family or item.get("font_family", "Segoe UI")
        item["font"] = self.property_size.value()
        item["font_weight"] = self.weight_slider.value()*100
        item["outline_width"] = self.outline_width.value()/2
        self.refresh_glyph_controls(item)
        item["bold"] = self.property_bold.isChecked()
        item["italic"] = self.property_italic.isChecked()
        item["underline"] = self.property_underline.isChecked()
        item["strikeout"] = self.property_strikeout.isChecked()
        item["opacity"] = self.property_opacity.value()
        item["letter_spacing"] = (
            self.property_letter_spacing.value() / 10.0
        )
        item["line_spacing"] = (
            self.property_line_spacing.value() / 10.0
        )
        if self.sender() is self.property_alignment_button or item.get("alignment") != "auto":
            item["alignment"] = self.property_alignment

        new_width_signature = (
            item["font_family"],
            item["font"],
            item["font_weight"],
            item["bold"],
            item["italic"],
            item["underline"],
            item["strikeout"],
            item["letter_spacing"]
        )

        new_height_signature = (
            new_width_signature,
            item["line_spacing"]
        )

        if new_width_signature != old_width_signature:
            item.setdefault("_auto_base_w", item["w"])
            item.setdefault("_auto_base_x", item["x"])

            base_width = item["_auto_base_w"]
            base_center = item["_auto_base_x"] + base_width / 2

            new_required_width = canvas.required_text_width(item)
            new_width = max(base_width, new_required_width)

            item["w"] = new_width
            if not item.get("locked"):
                item["x"] = base_center - new_width / 2

        if new_height_signature != old_height_signature:
            new_required_height = canvas.required_text_height(item)
            item["h"] = max(
                50,
                item["h"] + new_required_height - old_required_height
            )

        canvas.position_inline_editor()
        canvas.update()

    def refresh_glyph_controls(self,item):
        self.weight_value.setText(str(item.get("font_weight",400)))
        self.outline_value.setText(f"{item.get('outline_width',0):g} px")
        color = QColor(item.get("outline_color","#59356c"))
        swatch = QPixmap(16,16)
        swatch.fill(color)
        self.outline_button.setIcon(QIcon(swatch))
        set_caption(self.outline_button,"setToolTip",msg("{0}: {1}",msg("Outline color"),color.name()))

    def choose_outline_color(self):
        canvas = self.slide_canvas
        if not 0<=canvas.selected<len(canvas.items):
            return
        item = canvas.items[canvas.selected]
        color = QColorDialog.getColor(QColor(item.get("outline_color","#59356c")),self,msg("Outline color"))
        if color.isValid():
            canvas.push_history()
            item["outline_color"] = color.name()
            if not item.get("outline_width"):
                item["outline_width"] = 1
            self.refresh_text_properties(canvas.selected)
            canvas.position_inline_editor()
            canvas.update()

    def update_text_color_swatch(self,color):
        swatch = QPixmap(14,14)
        swatch.fill(color)
        self.property_color_button.setIcon(QIcon(swatch))
        set_caption(self.property_color_button,"setToolTip",msg("{0}: {1}",msg("Text color"),color.name().upper()))

    def choose_text_color(self):
        index = self.slide_canvas.selected
        if not 0 <= index < len(self.slide_canvas.items):
            return

        current_color = self.slide_canvas.items[index].get(
            "color", QColor("#FFFFFF")
        )

        color = QColorDialog.getColor(
            current_color, self, msg('Text color')
        )

        if color.isValid():
            self.slide_canvas.push_history()
            self.slide_canvas.items[index]["color"] = color
            self.update_text_color_swatch(color)
            self.slide_canvas.position_inline_editor()
            self.slide_canvas.update()

    def animate_page_entry(self, page):
        previous = getattr(self, "_page_entry_animation", None)
        if previous is not None:
            previous.stop()
            self._entry_page.setGeometry(self.pages.contentsRect())
            previous.deleteLater()
            self._page_entry_animation = None
        self.pages.setCurrentWidget(page)
        final_rect = self.pages.contentsRect()
        if page is self.create_page:
            page.setGeometry(final_rect)
            self.slide_canvas.stop_entry_reveal()
            if self.settings.get("animations_enabled", True):
                self.slide_canvas.entry_reveal.start()
            return
        if not self.settings.get("animations_enabled", True):
            page.setGeometry(final_rect)
            return
        start_rect = QRect(final_rect)
        start_rect.translate(0, 16)
        page.setGeometry(start_rect)
        animation = QPropertyAnimation(page, b"geometry", self)
        animation.setDuration(260)
        animation.setStartValue(start_rect)
        animation.setEndValue(final_rect)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.finished.connect(lambda: page.setGeometry(self.pages.contentsRect()))
        self._entry_page = page
        self._page_entry_animation = animation
        animation.start()

    @staticmethod
    def page_metadata(page):
        return {k:page[k] for k in ("master_id","follows","reference","versions","music","playlist","slide_audio","cue_id","speaker_notes","transition") if k in page}

    @staticmethod
    def snapshot_page(page):
        return {"slide_audio":deepcopy(page.get("slide_audio")),"playlist":deepcopy(page.get("playlist",[])),"music":deepcopy(page.get("music")),"items":[{**deepcopy(o),"color":QColor(o["color"]).name(QColor.NameFormat.HexArgb)} for o in page["items"]],
                "background":page["background"].name(QColor.NameFormat.HexArgb),
                "background_image":page.get("background_image",""),"skipped":page.get("skipped",False)}

    @staticmethod
    def unpack_page(data):
        return {**data,"background":QColor(data["background"]),
                "items":[{**deepcopy(o),"color":QColor(o["color"])} for o in data["items"]]}

    @staticmethod
    def presentation_tracks(manifest):
        if "presentation_playlist" in manifest:
            return deepcopy(manifest["presentation_playlist"])
        tracks = []
        seen = set()
        for page in manifest.get("design_pages") or [manifest.get("design", {})]:
            for track in [page.get("music"), *(page.get("playlist") or [])]:
                if track and track.get("path") and track["path"] not in seen:
                    tracks.append(deepcopy(track))
                    seen.add(track["path"])
        return tracks

    def edit_playlist(self,checked=False,row=None):
        dialog = SlidePlaylist(self,self.project_playlist,editable=True)
        if dialog.exec() == QDialog.Accepted:
            self.project_playlist = dialog.tracks
        self.refresh_music_badge()
        dialog.deleteLater()
        self.save_recovery_copy()

    def edit_slide_music(self,checked=False,row=None):
        index = self.design_index if row is None else row
        track = self.design_pages[index].get("slide_audio")
        dialog = SlidePlaylist(self,[track] if track else [],editable=True,single_track=True)
        if dialog.exec() == QDialog.Accepted:
            self.design_pages[index]["slide_audio"] = dialog.tracks[0] if dialog.tracks else None
        dialog.deleteLater()
        self.refresh_music_badge()
        self.save_recovery_copy()

    def show_live_playlist(self):
        panel = getattr(self,"playlist_window",None)
        if panel is None and self.project_playlist:
            panel = self.playlist_window = SlidePlaylist(self,self.project_playlist)
        if panel:
            panel.showNormal()
            panel.raise_()
            panel.activateWindow()

    def close_live_playlist(self):
        self.playlist_launcher.hide()
        panel = getattr(self,"playlist_window",None)
        if panel:
            panel.close()
            panel.deleteLater()
            self.playlist_window = None

    def refresh_music_badge(self):
        self.music_clearance.hide()
        self.preview_panel.music_badge.hide()
        track = self.design_pages[self.design_index].get("slide_audio")
        self.slide_music_button.setProperty("hasMusic",bool(track))
        self.slide_music_button.setToolTip(str(msg("Slide music")) + (f" · {track['name']}" if track and track.get("name") else ""))

    @staticmethod
    def load_motion_paths(design,folder):
        for page in [design,*[v["page"] for v in design.get("versions",[])]]:
            if page.get("slide_audio"):
                page["slide_audio"]["path"] = str(music_path(page["slide_audio"],folder))
            for item in page.get("items",[]):
                if motion_item(item):
                    path = Path(item["path"])
                    if len(path.parts)==2 and path.parts[0]=="media":
                        item["path"] = str(folder/path)

    @staticmethod
    def store_motion_paths(design,folder,stored):
        import tempfile
        for page in [design,*[v["page"] for v in design.get("versions",[])]]:
            for item in page.get("items",[]):
                if not motion_item(item):
                    continue
                source = Path(item["path"])
                media = folder/"media"
                if source.parent==media and source.is_file():
                    item["path"] = "media/"+source.name
                    continue
                key = ("media",source)
                if key not in stored:
                    media.mkdir(exist_ok=True)
                    with tempfile.NamedTemporaryFile(dir=media,delete=False) as output:
                        temp = Path(output.name)
                        try:
                            digest = hashlib.sha256()
                            with source.open("rb") as stream:
                                while chunk:=stream.read(1024*1024):
                                    digest.update(chunk)
                                    output.write(chunk)
                            output.close()
                            target = media/(digest.hexdigest()+source.suffix.lower())
                            if not target.exists():
                                temp.replace(target)
                            stored[key] = "media/"+target.name
                        finally:
                            output.close()
                            temp.unlink(missing_ok=True)
                item["media_name"] = item.get("media_name",source.stem)
                item["path"] = stored[key]

    def store_page_music(self,design,folder,stored):
        import tempfile
        for state in [design,*[v["page"] for v in design.get("versions",[])]]:
            if state.get("slide_audio"):
                wrapper = {"music":state["slide_audio"]}
                self.store_page_music(wrapper,folder,stored)
                state["slide_audio"] = wrapper["music"]
            if state.get("playlist"):
                for entry in state["playlist"]:
                    wrapper = {"music":entry}
                    self.store_page_music(wrapper,folder,stored)
                    entry["path"] = wrapper["music"]["path"]
            track = state.get("music")
            if not track:
                continue
            source = music_path(track,self.active_project_path or folder)
            if source.parent==folder/"audio" and source.is_file():
                relative = "audio/"+source.name
            elif source in stored:
                relative = stored[source]
            else:
                audio = folder/"audio"
                audio.mkdir(exist_ok=True)
                with source.open("rb") as stream, tempfile.NamedTemporaryFile(dir=audio,delete=False) as temp:
                    tmp = Path(temp.name)
                    try:
                        digest = hashlib.sha256()
                        while chunk:=stream.read(1024*1024):
                            digest.update(chunk)
                            temp.write(chunk)
                        temp.close()
                        dest = audio/(digest.hexdigest()+source.suffix.lower())
                        if not dest.exists():
                            tmp.replace(dest)
                        relative = "audio/"+dest.name
                    finally:
                        temp.close()
                        tmp.unlink(missing_ok=True)
                stored[source] = relative
            state["music"] = {**track,"path":relative}

    def tool_dialog(self,title):
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        dialog = QDialog(self)
        dialog.setWindowTitle(msg(title))
        dialog.setMinimumWidth(475)
        light = self._theme_is_light
        bg,card,ink,edge,hover = (("#f6f7f8","#ffffff","#2b3036","#d7dade","#ebecee") if light else
                                  ("#191a1d","#24262a","#e2e8f0","#414449","#303236"))
        dialog.setStyleSheet(self._scaled_stylesheet(f"""
            QDialog {{background:{bg};color:{ink};}}
            QLabel,QCheckBox {{background:transparent;color:{ink};}}
            QListWidget,QComboBox,QLineEdit,QComboBox QAbstractItemView {{background:{card};color:{ink};border:1px solid {edge};border-radius:8px;padding:6px;selection-background-color:#5c5d5f;selection-color:white;}}
            QListWidget::item {{padding:5px;}}
            QPushButton {{background:{card};color:{ink};border:1px solid {edge};border-radius:9px;padding:5px 12px;}}
            QPushButton:hover {{background:{hover};border-color:#8e8f91;}}
            QPushButton#primary {{background:#555658;color:white;border-color:#696a6c;}}
            QPushButton:disabled {{background:{bg};color:{edge};}}
            QSlider::groove:horizontal {{background:{edge};height:4px;border-radius:2px;}}
            QSlider::sub-page:horizontal {{background:#83878e;}}
            QSlider::handle:horizontal {{background:#8c9199;border-radius:7px;width:14px;margin:-5px 0;}}
        """))
        dialog.finished.connect(dialog.deleteLater)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20,18,20,18)
        layout.setSpacing(10)
        return dialog,layout

    def page_preview(self,label,page):
        label.setPixmap(QPixmap.fromImage(self.render_design_page(page,320,180)))

    def page_tool_done(self):
        self.show_design_page(self.design_index)
        self.rebuild_slide_strip()

    @staticmethod
    def record_page_edit(page):
        history = list(page.get("undo",[]))
        history.append({"items":deepcopy(page["items"]),"background":QColor(page["background"]),
                        "background_image":page.get("background_image",""),"selected":-1})
        page.update(undo=history[-100:],redo=[])

    def swap_images(self):
        canvas = self.slide_canvas
        if len(canvas.selection_group)!=2:
            return
        a,b = (canvas.items[i] for i in canvas.selection_group)
        if a.get("type")==b.get("type")=="image":
            canvas.push_history()
            a["path"],b["path"] = b["path"],a["path"]
            a["image_colors"],b["image_colors"] = b.get("image_colors",{}),a.get("image_colors",{})
            canvas.update()

    def sync_master_layout(self,source,previous=None):
        master = source.get("master_id")
        if not master:
            return
        slots = {o["layout_slot"]:o for o in source["items"] if "layout_slot" in o}
        for page in self.design_pages:
            if page.get("follows")!=master:
                continue
            changes = []
            for item in page["items"]:
                slot = item.get("layout_slot")
                if slot not in slots or item.get("locked"):
                    continue
                geometry = {k:slots[slot][k] for k in ("x","y","w","h")
                            if (previous is None or previous.get(slot,{}).get(k)!=slots[slot][k]) and item[k]!=slots[slot][k]}
                if geometry:
                    changes.append((item,geometry))
            if changes:
                self.record_page_edit(page)
                for item,geometry in changes:
                    item.update(geometry)
                    item.pop("_auto_base_x",None)
                    item.pop("_auto_base_w",None)

    def edit_master_layout(self):
        dialog,layout = self.tool_dialog("Master layout")
        source = self.design_pages[self.design_index]
        layout.addWidget(QLabel(msg("Link slides to this layout. Matching object types follow their position and size.")))
        rows = QListWidget()
        layout.addWidget(rows)
        for i,page in enumerate(self.design_pages):
            if page is source:
                continue
            row = QListWidgetItem(f"{msg('Slide')} {i+1}",rows)
            row.setData(Qt.UserRole,i)
            row.setCheckState(Qt.Checked if source.get("master_id") and page.get("follows")==source["master_id"] else Qt.Unchecked)
            if page.get("master_id"):
                row.setFlags(row.flags() & ~Qt.ItemFlag.ItemIsEnabled)
        layout.addWidget(self.make_button(msg("Apply"),"primary",dialog.accept))
        if not dialog.exec():
            return
        master = source.setdefault("master_id",uuid.uuid4().hex)
        source.pop("follows",None)
        slots = {}
        for item in source["items"]:
            slots.setdefault(item.get("type","text"),[]).append(item.setdefault("layout_slot",uuid.uuid4().hex))
        for j in range(rows.count()):
            row = rows.item(j)
            page = self.design_pages[row.data(Qt.UserRole)]
            if row.checkState()==Qt.Checked:
                if page.get("master_id"):
                    continue
                if page.get("follows")!=master:
                    used = {}
                    for item in page["items"]:
                        kind = item.get("type","text")
                        idx = used.get(kind,0)
                        used[kind] = idx+1
                        if idx<len(slots.get(kind,[])):
                            item["layout_slot"] = slots[kind][idx]
                        else:
                            item.pop("layout_slot",None)
                page["follows"] = master
            elif page.get("follows")==master:
                page.pop("follows",None)
        self.sync_master_layout(source)
        self.page_tool_done()

    def slide_versions(self):
        dialog,layout = self.tool_dialog("Slide versions")
        page = self.design_pages[self.design_index]
        versions = page.setdefault("versions",[])
        rows = QListWidget()
        layout.addWidget(rows)
        pair = QHBoxLayout()
        layout.addLayout(pair)
        current,saved = QLabel(),QLabel()
        pair.addWidget(current)
        pair.addWidget(saved)
        self.page_preview(current,page)
        for version in versions:
            rows.addItem(version["name"])
        restore = self.make_button(msg("Restore version"),"secondary",dialog.accept)
        def selected(index):
            restore.setEnabled(index>=0)
            if index>=0:
                self.page_preview(saved,self.unpack_page(versions[index]["page"]))
        rows.currentRowChanged.connect(selected)
        def create():
            name,ok = QInputDialog.getText(dialog,msg("Slide versions"),msg("Name"),text=datetime.now().strftime("%d.%m.%Y %H:%M:%S"))
            if ok and name.strip():
                versions.append({"name":name.strip(),"page":self.snapshot_page(page)})
                rows.addItem(name.strip())
                rows.setCurrentRow(len(versions)-1)
        layout.addWidget(self.make_button(msg("Create version"),"primary",create))
        layout.addWidget(restore)
        rows.setCurrentRow(len(versions)-1)
        selected(rows.currentRow())
        if dialog.exec() and rows.currentRow()>=0:
            self.record_page_edit(page)
            page.update(self.unpack_page(versions[rows.currentRow()]["page"]),selection=-1)
            self.sync_master_layout(page)
            self.page_tool_done()

    def object_label(self,item,index):
        return f"{index+1} · "+str(item.get("text") or (Path(item["path"]).name if item.get("path") else msg((item.get("shape") or item.get("type","text")).title())))[:55]

    def compare_slides(self):
        dialog,layout = self.tool_dialog("Compare slides")
        source = self.design_pages[self.design_index]
        pages = QComboBox()
        for i,page in enumerate(self.design_pages):
            if page is not source:
                pages.addItem(f"{msg('Slide')} {i+1}",i)
                if page.get("reference"):
                    pages.setCurrentIndex(pages.count()-1)
        layout.addWidget(pages)
        grid = QGridLayout()
        layout.addLayout(grid)
        left,right = QLabel(),QLabel()
        dest,ref = QComboBox(),QComboBox()
        for col,(label,combo) in enumerate(((left,dest),(right,ref))):
            grid.addWidget(QLabel(msg("Current slide" if col==0 else "Reference slide")),0,col)
            grid.addWidget(label,1,col)
            grid.addWidget(combo,2,col)
        for i,o in enumerate(source["items"]):
            dest.addItem(self.object_label(o,i),i)
        def update_reference():
            ref.clear()
            if pages.currentIndex()>=0:
                page = self.design_pages[pages.currentData()]
                self.page_preview(right,page)
                for i,o in enumerate(page["items"]):
                    ref.addItem(self.object_label(o,i),i)
            else:
                right.setText(msg("Add another slide to compare."))
        pages.currentIndexChanged.connect(update_reference)
        update_reference()
        self.page_preview(left,source)
        def match(keys):
            if dest.currentIndex()<0 or ref.currentIndex()<0:
                return
            item = source["items"][dest.currentData()]
            if item.get("locked"):
                QMessageBox.information(dialog,msg("Compare slides"),msg("Unlock position"))
                return
            other = self.design_pages[pages.currentData()]["items"][ref.currentData()]
            self.record_page_edit(source)
            item.update({k:other[k] for k in keys})
            for k in ("_auto_base_x","_auto_base_w"):
                item.pop(k,None)
            self.sync_master_layout(source)
            self.page_preview(left,source)
            self.page_tool_done()
        for caption,keys in (("Match horizontal position",("x",)),("Match vertical position",("y",)),("Match size",("w","h"))):
            button = self.make_button(msg(caption),"secondary",lambda checked=False,k=keys:match(k))
            button.setEnabled(bool(dest.count() and pages.count()))
            layout.addWidget(button)
        dialog.exec()

    def deck_replace(self):
        dialog,layout = self.tool_dialog("Find and replace")
        mode = QComboBox()
        mode.addItems([msg("Text"),msg("Font")])
        layout.addWidget(mode)
        find,replacement = QLineEdit(),QLineEdit()
        for field,caption in ((find,"Find"),(replacement,"Replace with")):
            field.setPlaceholderText(msg(caption))
            layout.addWidget(field)
        rows = QListWidget()
        layout.addWidget(rows)
        def hits():
            rows.clear()
            term = find.text()
            if not term:
                return
            for i,page in enumerate(self.design_pages):
                for j,item in enumerate(page["items"]):
                    if item.get("type","text") not in ("text","shape"):
                        continue
                    value = item.get("font_family","Segoe UI") if mode.currentIndex() else item.get("text","")
                    if (value.casefold()==term.casefold() if mode.currentIndex() else term in value):
                        row = QListWidgetItem(f"{msg('Slide')} {i+1} · {self.object_label(item,j)}",rows)
                        row.setData(Qt.UserRole,(i,j))
                        row.setCheckState(Qt.Checked)
        find.textChanged.connect(hits)
        mode.currentIndexChanged.connect(hits)
        layout.addWidget(self.make_button(msg("Apply"),"primary",dialog.accept))
        if not dialog.exec() or (mode.currentIndex() and not replacement.text().strip()):
            return
        edited = set()
        for k in range(rows.count()):
            row = rows.item(k)
            if row.checkState()!=Qt.Checked:
                continue
            i,j = row.data(Qt.UserRole)
            page = self.design_pages[i]
            if i not in edited:
                self.record_page_edit(page)
                edited.add(i)
            item = page["items"][j]
            if mode.currentIndex():
                item["font_family"] = replacement.text().strip()
            else:
                item["text"] = item["text"].replace(find.text(),replacement.text())
        self.page_tool_done()

    def inspect_deck(self):
        dialog,layout = self.tool_dialog("Inspect presentation")
        rows = QListWidget()
        layout.addWidget(rows)
        def luminance(color):
            rgb = [v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in color.getRgbF()[:3]]
            return sum(v*w for v,w in zip(rgb,(.2126,.7152,.0722)))
        for i,page in enumerate(self.design_pages):
            for j,item in enumerate(page["items"]):
                if item.get("hidden"):
                    continue
                issues = []
                box = QRectF(item["x"],item["y"],item["w"],item["h"]).normalized()
                if not QRectF(0,0,960,540).contains(box):
                    issues.append("Outside slide")
                if item.get("type")=="image" and (not Path(item.get("path","")).is_file() or (not motion_item(item) and QImage(str(item.get("path",""))).isNull())):
                    issues.append("Missing image")
                if item.get("type","text")=="text" and item.get("text","").strip():
                    if self.slide_canvas.text_layout(item).boundingRect().height()>box.height()+1:
                        issues.append("Text overflow")
                    behind = self.render_design_page({**page,"items":page["items"][:j]},240,135)
                    center = box.center()
                    bg = behind.pixelColor(max(0,min(239,int(center.x()/4))),max(0,min(134,int(center.y()/4))))
                    fg = QColor(item["color"])
                    alpha = fg.alphaF()*item.get("opacity",100)/100
                    ink = QColor.fromRgbF(*(alpha*a+(1-alpha)*b for a,b in zip(fg.getRgbF()[:3],bg.getRgbF()[:3])))
                    hi,lo = sorted((luminance(ink),luminance(bg)),reverse=True)
                    if (hi+.05)/(lo+.05)<(3 if item.get("font",36)>=24 else 4.5):
                        issues.append("Low contrast")
                for issue in issues:
                    row = QListWidgetItem(f"{msg('Slide')} {i+1} · {msg(issue)} · {self.object_label(item,j)}",rows)
                    row.setData(Qt.UserRole,(i,j))
        if not rows.count():
            layout.addWidget(QLabel(msg("No issues found.")))
        rows.itemClicked.connect(lambda _:dialog.accept())
        if dialog.exec() and rows.currentItem():
            i,j = rows.currentItem().data(Qt.UserRole)
            self.switch_design_page(i)
            self.slide_strip.setCurrentRow(i)
            self.slide_canvas.set_selection(self.slide_canvas.members(j))

    def blank_design_page(self):
        return {"background":QColor(self.settings_default_color),"items":[]}

    def capture_design_page(self):
        c = self.slide_canvas
        previous = {o["layout_slot"]:o for o in self.design_pages[self.design_index]["items"] if "layout_slot" in o}
        self.design_pages[self.design_index] = {
            **self.design_pages[self.design_index],
            "items":[dict(item) for item in c.saved_items()], "background":QColor(c.background),
            "background_image":c.background_image,
            "skipped":self.design_pages[self.design_index].get("skipped",False),
            "undo":list(c.undo_stack),"redo":list(c.redo_stack),"selection":c.saved_selection()
        }
        self.sync_master_layout(self.design_pages[self.design_index],previous)
        return list(self.design_pages)

    def show_design_page(self,index):
        self.slide_canvas.stop_entry_reveal()
        c = self.slide_canvas
        c.release_selection()
        c.motion.sync([])
        self.design_index = index
        state = self.design_pages[index]
        self.refresh_music_badge()
        c.items = [dict(item) for item in state["items"]]
        c.background = QColor(state["background"])
        c.background_image = state.get("background_image","")
        c.undo_stack = list(state.get("undo",[]))
        c.redo_stack = list(state.get("redo",[]))
        c.selected = -1
        c.selectionChanged.emit(c.selected)
        c.update()
        self.remember_design_page()

    def remember_design_page(self):
        if self.active_project_path:
            name = self.active_project_path.name
            if self.last_pages.get(name)!=self.design_index:
                self.last_pages[name] = self.design_index
                self.save_home_preferences()

    def switch_design_page(self,index):
        if index < 0 or index==self.design_index:
            return
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        self.update_current_thumbnail()
        self.show_design_page(index)

    def open_slide_menu(self,point):
        row = self.slide_strip.indexAt(point).row()
        if row<0:
            return
        menu = presentation_menu(self.slide_strip)
        duplicate = menu.addAction(msg("Duplicate slide"))
        music = menu.addAction(msg("Slide music"))
        reference = menu.addAction(msg("Pin as reference"))
        skip = menu.addAction(msg("Skip in presentation"))
        skip.setCheckable(True)
        skip.setChecked(self.design_pages[row].get("skipped",False))
        chosen = menu.exec(self.slide_strip.viewport().mapToGlobal(point))
        if chosen==music:
            self.edit_playlist(row=row)
        elif chosen==duplicate:
            self.duplicate_design_page(row)
        elif chosen==reference:
            for i,page in enumerate(self.design_pages):
                page["reference"] = i==row
        elif chosen==skip:
            self.capture_design_page()
            self.design_pages[row] = {**self.design_pages[row],"skipped":skip.isChecked()}
            self.rebuild_slide_strip()
        menu.deleteLater()

    def duplicate_design_page(self,row):
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        clone = deepcopy(self.design_pages[row])
        clone.pop("cue_id",None)
        clone.update(undo=[],redo=[],selection=-1)
        for key in ("master_id","reference","versions"):
            clone.pop(key,None)
        self.design_pages.insert(row+1,clone)
        self.show_design_page(row+1)
        self.rebuild_slide_strip()
        self.cue_new_slide()

    @staticmethod
    def _json_value(value):
        return value.name(QColor.NameFormat.HexArgb) if isinstance(value, QColor) else str(value)

    def _pages_signature(self, pages, playlist):
        # Content only: navigation, selection and undo history do not make a document unsaved.
        return json.dumps({"pages": [self.page_metadata(p) | self.snapshot_page(p) for p in pages],
                           "playlist": playlist}, sort_keys=True, ensure_ascii=False, default=self._json_value)

    def _record_saved_signature(self, key, force=False):
        key = str(key)
        if force or key not in self.saved_signatures:
            self.saved_signatures[key] = self._pages_signature(self.capture_design_page(), self.project_playlist)

    def _tab_is_dirty(self, key):
        key = str(key)
        if key not in self.saved_signatures:
            return False
        state = self._scratch_tab_states.get(key) or self._project_tab_states.get(key) or {}
        pages = state.get("design_pages")
        if not pages:
            return False
        return self._pages_signature(pages, state.get("project_playlist", [])) != self.saved_signatures[key]

    def discard_recovery_copy(self, key):
        key = str(key)
        self.recovery_last.pop(key, None)
        path = self.recovery_paths.pop(key, None)
        if path:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

    def ask_save_changes(self, keys):
        """Return True to save, False to discard, None to cancel."""
        tabs = self.workspace_tabs
        names = [tabs.tabText(i) for i in range(1, tabs.count()) if tabs.tabData(i) in keys]
        if len(names) == 1:
            text = msg("Save changes to “{0}” before closing?", names[0])
        else:
            text = msg("{0} presentations have unsaved changes. Save them before closing?", len(names))
        box = QMessageBox(QMessageBox.Icon.Warning, msg("Unsaved changes"), text,
                          QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                          | QMessageBox.StandardButton.Cancel, self)
        box.setDefaultButton(QMessageBox.StandardButton.Save)
        if len(names) > 1:
            box.setInformativeText("\n".join(names))
        box.exec()
        clicked = box.clickedButton()
        result = (True if clicked is box.button(QMessageBox.StandardButton.Save)
                  else False if clicked is box.button(QMessageBox.StandardButton.Discard) else None)
        box.deleteLater()
        return result

    def save_workspace_tabs(self, keys):
        """Save each tab in turn; False if any save was cancelled or failed."""
        tabs = self.workspace_tabs
        for key in keys:
            index = next((i for i in range(1, tabs.count()) if tabs.tabData(i) == key), -1)
            if index < 0:
                continue
            if tabs.currentIndex() != index:
                tabs.setCurrentIndex(index)
            elif self._active_workspace_tab_data != key:
                self.on_workspace_tab_changed(index)
            self.pages.setCurrentWidget(self.create_page)
            if not self.save_design_project():
                return False
        return True

    def save_recovery_copy(self):
        if QApplication.activeModalWidget() or self.pages.currentWidget() is not self.create_page or not self.design_pages:
            return
        key = str(self._active_workspace_tab_data)
        pages = self.capture_design_page()
        if key in self.saved_signatures and self._pages_signature(pages, self.project_playlist) == self.saved_signatures[key]:
            self.discard_recovery_copy(key)
            return
        path = self.recovery_paths.setdefault(key, self.recovery_dir / (uuid.uuid4().hex + ".json"))
        pages = [self.page_metadata(p) | self.snapshot_page(p) for p in pages]
        data = json.dumps({"title":self.workspace_tabs.tabText(self.workspace_tabs.currentIndex()),
                           "index":self.design_index, "pages":pages,
                           "presentation_playlist":self.project_playlist,
                           "folder":str(self.active_project_path or "")}, ensure_ascii=False,
                          default=lambda value: value.name(QColor.HexArgb) if isinstance(value,QColor) else str(value)).encode()
        if self.recovery_last.get(key) == data:
            return
        from PySide6.QtCore import QSaveFile, QIODevice
        try:
            self.recovery_dir.mkdir(parents=True, exist_ok=True)
            out = QSaveFile(str(path))
            if not out.open(QIODevice.WriteOnly) or out.write(data)!=len(data) or not out.commit():
                raise OSError(out.errorString())
            self.recovery_last[key] = data
        except OSError as error:
            self.statusBar().showMessage(str(error), 5000)

    @staticmethod
    def _draft_is_empty(draft):
        return not draft.get("presentation_playlist") and all(
            not (p.get("items") or p.get("background_image") or p.get("music")
                 or p.get("playlist") or p.get("slide_audio"))
            and str(p.get("background", "")).lower() in ("#ffffffff", "#ffffff")
            for p in draft["pages"])

    def recover_drafts(self):
        candidates = {}
        copies = {}
        for path in self.recovery_dir.glob("*.json"):
            if path in self.recovery_paths.values():
                continue
            try:
                draft = json.loads(path.read_text(encoding="utf8"))
                if self._draft_is_empty(draft):
                    path.unlink(missing_ok=True)
                    continue
                pages = [self.unpack_page(p) for p in draft["pages"]]
                index = int(draft["index"])
                page = pages[index]
                title = str(draft["title"])
                modified = path.stat().st_mtime
                signature = json.dumps(draft, sort_keys=True)
            except (ValueError, KeyError, IndexError, TypeError, AttributeError, OSError):
                continue
            copies.setdefault(signature, []).append(path)
            if signature not in candidates or modified > candidates[signature][0]:
                candidates[signature] = (modified, path, draft, pages, index, page, title)
        if not candidates:
            return
        choices = sorted(candidates.values(), key=lambda entry: entry[0], reverse=True)
        selected = 0
        if len(choices) == 1:
            if QMessageBox.question(self, msg("Recover draft"), choices[0][-1] + " — " + str(msg("Recover draft")) + "?") != QMessageBox.Yes:
                return
        else:
            labels = [f"{n}. {entry[-1]}  ·  {time.strftime('%d.%m.%Y %H:%M', time.localtime(entry[0]))}" for n, entry in enumerate(choices, 1)]
            label, accepted = QInputDialog.getItem(self, msg("Recover draft"), msg("Recover draft"), labels, 0, False)
            if not accepted:
                return
            selected = labels.index(label)
        _, path, draft, pages, index, page, _ = choices[selected]
        folder = draft.get("folder")
        self.create_scratch_tab({"design_pages":pages,"design_index":index,"canvas_items":page["items"],
            "canvas_background":page["background"],"canvas_background_image":page.get("background_image",""),
            "project_playlist":draft.get("presentation_playlist",self.presentation_tracks({"design_pages":pages})),
            "project_path":None},title=draft["title"])
        if folder and Path(folder).is_dir():
            for p in pages:
                self.load_motion_paths(p,Path(folder))
                for entry in p.get("playlist",[]):
                    entry["path"] = str(music_path(entry,Path(folder)))
                track = p.get("music")
                if track and track.get("path"):
                    track["path"] = str(music_path(track,Path(folder)))
            for entry in self.project_playlist:
                entry["path"] = str(music_path(entry,Path(folder)))
            self.show_design_page(index)
        key = str(self._active_workspace_tab_data)
        self.saved_signatures[key] = None
        self.recovery_paths[key] = path
        # Identical older copies of the recovered draft are redundant.
        for copy in copies.get(next(s for s, entry in candidates.items() if entry[1] == path), []):
            if copy != path:
                try:
                    copy.unlink(missing_ok=True)
                except OSError:
                    pass

    def slide_options(self):
        dialog, layout = self.tool_dialog("Slide settings")
        page = self.design_pages[self.design_index]
        layout.addWidget(localized_widget(QLabel,msg("Speaker notes")))
        notes = QTextEdit()
        notes.setAcceptRichText(False)
        notes.setPlainText(page.get("speaker_notes",""))
        notes.setMinimumHeight(110)
        layout.addWidget(notes)
        layout.addWidget(localized_widget(QLabel,msg("Transition")))
        transition = QComboBox()
        for label,value in (("None","none"),("Fade","fade"),("Slide left","slide")):
            add_choice(transition,label,value)
        transition.setCurrentIndex(max(0,transition.findData(page.get("transition","none"))))
        layout.addWidget(transition)
        save = self.make_button(msg("Apply"),"primary",dialog.accept)
        layout.addWidget(save,0,Qt.AlignRight)
        if dialog.exec():
            self.design_pages[self.design_index].update(speaker_notes=notes.toPlainText(),transition=transition.currentData())
            self.save_recovery_copy()

    def choose_deck_palette(self):
        dialog, layout = self.tool_dialog("Presentation palette")
        palettes = (("Graphite","#191d24","#f4f5f7","#9aaee2"),("Paper","#faf7f1","#262923","#ae503d"),
                    ("Ocean","#0d3040","#f1f8f6","#61c9bb"),("Lavender","#f4effa","#30233e","#8158a1"))
        for title,bg,ink,accent in palettes:
            icon = QPixmap(78,22)
            painter = QPainter(icon)
            for i,color in enumerate((bg,ink,accent)):
                painter.fillRect(i*26,0,26,22,QColor(color))
            painter.end()
            button = self.make_button(msg(title),"secondary",lambda checked=False, palette=(bg,ink,accent): (dialog.setProperty("paletteChoice",list(palette)),dialog.accept()))
            button.setIcon(QIcon(icon))
            button.setIconSize(icon.size())
            layout.addWidget(button)
        if dialog.exec():
            bg,ink,accent = dialog.property("paletteChoice")
            for page in self.design_pages:
                page["background"] = QColor(bg)
                for item in page["items"]:
                    kind = item.get("type","text")
                    if kind in ("text","shape","line"):
                        item["color"] = QColor(ink if kind=="text" else accent)
            self.show_design_page(self.design_index)
            self.rebuild_slide_strip()
            self.save_recovery_copy()

    def preview_design(self):
        self.slide_canvas.finish_inline_edit()
        pages = self.capture_design_page()
        visible = [i for i,page in enumerate(pages) if not page.get("skipped")]
        if not visible:
            QMessageBox.information(self,msg("Preview"),msg("All slides are skipped."))
            return
        self.slide_canvas.motion.sync([])
        self.slide_canvas.media_suspended = True
        preview = DesignPreview(self,[pages[i] for i in visible],0)
        preview.setScreen(self.screen())
        preview.setGeometry(self.screen().geometry())
        enabled = [shortcut for shortcut in self.shortcuts if shortcut.isEnabled()]
        try:
            for shortcut in enabled:
                shortcut.setEnabled(False)
            preview.setWindowState(Qt.WindowState.WindowFullScreen)
            preview.exec()
        finally:
            for shortcut in enabled:
                shortcut.setEnabled(True)
            preview.deleteLater()
            self.slide_canvas.media_suspended = False
            self.slide_canvas.update()
            self.slide_canvas.setFocus()

    def insert_design_page(self):
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        index = self.design_index+1
        self.design_pages.insert(index,self.blank_design_page())
        self.show_design_page(index)
        self.rebuild_slide_strip()
        self.cue_new_slide()

    def cue_new_slide(self):
        strip = self.slide_strip
        strip.doItemsLayout()
        strip.scrollToItem(strip.currentItem())
        StudioCue.play(strip.viewport(),"slide",strip.visualItemRect(strip.currentItem()))

    def move_design_page(self,source,target):
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        active = self.design_pages[self.design_index]
        self.design_pages.insert(target,self.design_pages.pop(source))
        self.design_index = next(i for i,page in enumerate(self.design_pages) if page is active)
        self.remember_design_page()
        self.rebuild_slide_strip()

    def queue_thumbnail(self):
        if not self.thumb_timer.isActive():
            self.thumb_timer.start()

    def update_current_thumbnail(self):
        row = self.slide_strip.item(self.design_index)
        if row is not None:
            image = self.create_slide_image(128,72)
            row.setIcon(QIcon(QPixmap.fromImage(image)))

    def render_design_page(self,page,width,height):
        self.page_renderer.items = page["items"]
        self.page_renderer.background = page["background"]
        self.page_renderer.background_image = page.get("background_image","")
        return self.create_slide_image(width,height,self.page_renderer)

    def capture_strip_icons(self):
        if self.slide_strip.count() != len(self.design_pages):
            return []
        master = self.design_pages[self.design_index].get("master_id")
        return [
            None if (i == self.design_index and self.thumb_timer.isActive())
            or (master and page.get("follows") == master) else self.slide_strip.item(i).icon()
            for i, page in enumerate(self.design_pages)
        ]

    def rebuild_slide_strip(self, icons=()):
        strip = self.slide_strip
        blocked = strip.blockSignals(True)
        strip.clear()
        for i,page in enumerate(self.design_pages):
            icon = icons[i] if i < len(icons) else None
            if icon is None or icon.isNull():
                image = self.render_design_page(page,128,72)
                icon = QIcon(QPixmap.fromImage(image))
            row = QListWidgetItem(icon,f"{msg('Slide')} {i+1}")
            if page.get("skipped"):
                font = row.font()
                font.setStrikeOut(True)
                row.setFont(font)
                set_caption(row,"setToolTip",msg("Skip in presentation"))
            row.setFlags(row.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
            strip.addItem(row)
        strip.setCurrentRow(self.design_index)
        strip.scrollToItem(strip.currentItem())
        strip.blockSignals(blocked)

    def restore_design_strip(self,state):
        self.design_pages = list(state.get("design_pages") or [self.blank_design_page()])
        self.design_index = state.get("design_index",0)
        self.refresh_music_badge()
        self.capture_design_page()
        self.rebuild_slide_strip(state.get("strip_icons", ()))

    def start_blank_slide(self):
        state = {"project_path": None, "slides": []}
        self.create_scratch_tab(state, select=True)

    def open_create_slide(self):
        self._active_project_view = "create"
        self.projector_timer.stop()
        self.projector.hide()
        self.animate_page_entry(self.create_page)
        self.slide_canvas.update()

    def add_answer_choices(self):
        dialog, layout = self.tool_dialog("Add answer choices")
        fields = []
        for letter in "ABCDE":
            row = QHBoxLayout()
            row.addWidget(QLabel(letter + ")"))
            field = QLineEdit()
            field.setAccessibleName(letter + ")")
            row.addWidget(field)
            layout.addLayout(row)
            fields.append(field)
        add = self.make_button(msg("Add answer choices"), "primary", dialog.accept)
        layout.addWidget(add, 0, Qt.AlignRight)
        add.setEnabled(False)
        for field in fields:
            field.textChanged.connect(lambda _: add.setEnabled(any(f.text().strip() for f in fields)))
        fields[0].setFocus()
        if not dialog.exec():
            return
        values = [field.text().strip() for field in fields if field.text().strip()]
        canvas = self.slide_canvas
        choices = [canvas.text_item(f"{chr(65+i)}) {value}", 180, 0, 600, 50, 32, "left")
                   for i,value in enumerate(values)]
        if not choices:
            return
        for item in choices:
            item["h"] = canvas.required_text_height(item)
        height = sum(item["h"] for item in choices) + 8*(len(choices)-1)
        if height > 540:
            QMessageBox.information(self, msg("Add answer choices"), msg("Choices exceed slide height"))
            return
        y = (540-height)/2
        canvas.push_history()
        canvas.release_selection()
        for item in choices:
            item["y"] = y
            y += item["h"] + 8
            canvas.items.append(item)
        canvas.set_selection([len(canvas.items)-len(choices)])
        canvas.update()
        self.refresh_layer_list()
        self.queue_thumbnail()

    def add_question(self):
        dialog, layout = self.tool_dialog("Add question")
        layout.addWidget(localized_widget(QLabel, msg("Question")))
        prompt = QLineEdit()
        prompt.setAccessibleName(msg("Question"))
        layout.addWidget(prompt)
        fields = []
        for letter in "ABCDE":
            row = QHBoxLayout()
            row.addWidget(QLabel(letter + ")"))
            field = QLineEdit()
            field.setAccessibleName(letter + ")")
            row.addWidget(field)
            layout.addLayout(row)
            fields.append(field)
        hint = localized_widget(QLabel, msg("Enter a question and at least two answers"))
        layout.addWidget(hint)
        canvas = self.slide_canvas

        def insert():
            answers = [f.text().strip() for f in fields if f.text().strip()]
            title = canvas.text_item(prompt.text().strip(), 96, 0, 768, 50, 38, "left")
            title["bold"] = True
            items = [title]
            for i, answer in enumerate(answers):
                items.append(canvas.text_item(f"{chr(65+i)}) {answer}",96,0,768,50,30,"left"))
            y = 0
            for idx,item in enumerate(items):
                item["h"] = canvas.required_text_height(item)
                item["y"] = y
                y += item["h"] + (20 if idx == 0 else 6)
            height = y - 6
            if height > 508:
                hint.setText(msg("Shorten the question or answers"))
                return
            canvas.push_history()
            canvas.release_selection()
            first = len(canvas.items)
            for item in items:
                item["y"] += (540-height)/2
            canvas.items.extend(items)
            canvas.set_selection([first])
            canvas.update()
            self.refresh_layer_list()
            self.queue_thumbnail()
            dialog.accept()

        add = self.make_button(msg("Add question"), "primary", insert)
        layout.addWidget(add,0,Qt.AlignRight)
        def validate():
            add.setEnabled(bool(prompt.text().strip()) and sum(bool(f.text().strip()) for f in fields)>=2)
        for field in [prompt,*fields]:
            field.textChanged.connect(validate)
        validate()
        prompt.setFocus()
        dialog.exec()

    def arm_text_box(self):
        self.slide_canvas.release_selection()
        self.slide_canvas.placing_text = True
        self.slide_canvas.setCursor(Qt.IBeamCursor)

    def select_editor_video(self,index):
        if 0 <= index < len(self.slide_canvas.items):
            path = self.slide_canvas.items[index].get("path")
            row = self.editor_transport.tracks.findData(path) if path else -1
            if row>=0:
                self.editor_transport.tracks.setCurrentIndex(row)

    def add_canvas_image(self):
        from PySide6.QtCore import QStandardPaths
        downloads = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
        start = downloads if downloads and Path(downloads).is_dir() else str(Path.home())
        formats = " ".join("*"+ext for ext in sorted(IMAGE_EXTENSIONS | MOTION_SUFFIXES))
        filename, _ = QFileDialog.getOpenFileName(
            self,msg("Import media"),start,
            f"{msg('Import media')} ({formats});;{msg('All files')} (*)"
        )
        if filename and not self.slide_canvas.add_image(filename):
            QMessageBox.warning(self, msg('Add image'), msg('This image could not be opened.'))
        self.refresh_layer_list()

    def import_presentation(self):
        filenames, _ = QFileDialog.getOpenFileNames(self, msg("Import presentation"), "",
                                                     "PowerPoint / Google Slides (*.pptx);;MP4 (*.mp4);;"
                                                     "PowerPoint / Google Slides / MP4 (*.pptx *.mp4)")
        if not filenames:
            return
        paths = [Path(name) for name in filenames]
        warnings = []
        try:
            if len(paths) == 1 and paths[0].suffix.lower() == ".pptx":
                from shine_import import read_presentation
                pages, warnings = read_presentation(str(paths[0]))
            elif all(p.suffix.lower() == ".mp4" for p in paths):
                def page_order(path):
                    return [int(v) if v.isdigit() else v.casefold() for v in re.split(r"(\d+)", path.name)]
                paths.sort(key=page_order)
                pages = [dict(background=QColor("black"), items=[dict(type="image", path=str(p),
                         fit_video=True,video_autoplay=True,x=0,y=0,w=960,h=540,
                         opacity=100,font=36,color=QColor("white"))]) for p in paths]
            else:
                raise ValueError(msg("Choose one PPTX or one or more MP4 files."))
            if not pages:
                raise ValueError(msg("No slides"))
            key = self.create_scratch_tab(dict(design_pages=pages, canvas_items=pages[0]["items"],
                        canvas_background=pages[0]["background"], slides=[]), title=paths[0].stem)
            self._named_drafts.add(key)
            self.saved_signatures[key] = None
            if warnings:
                QMessageBox.information(self,msg("Import presentation"),
                                        msg("Check objects and animation timing on slides") + " " + ", ".join(warnings))
        except Exception as error:
            QMessageBox.warning(self,msg("Import presentation"),str(error))

    def select_drawing_tool(self,name):
        canvas = self.slide_canvas
        canvas.release_selection()
        canvas.draw_tool = name
        self.refresh_text_properties(-1)
        canvas.setCursor(Qt.CursorShape.CrossCursor if name else Qt.CursorShape.ArrowCursor)

    def tool_target(self):
        canvas = self.slide_canvas
        if canvas.selection_group:
            return None
        if canvas.draw_tool:
            return canvas.pen_settings[canvas.draw_tool]
        if 0 <= canvas.selected < len(canvas.items):
            return canvas.items[canvas.selected]
        return None

    def change_tool_property(self,key,value):
        target = self.tool_target()
        if key=="opacity" and target and (self.slide_canvas.draw_tool=="highlighter" or target.get("tool")=="highlighter"):
            value = min(80,value)
        if target is None or target.get(key)==value:
            return
        if not self.slide_canvas.draw_tool:
            self.slide_canvas.push_history()
        target[key] = value
        self.slide_canvas.update()

    def choose_shape_animation(self):
        canvas = self.slide_canvas
        item = self.tool_target()
        if not item or canvas.draw_tool or item.get("locked"):
            return
        menu = presentation_menu(self.shape_effect_button)
        for key, label in {"": "None", **SHAPE_EFFECTS}.items():
            if key == "typewriter" and item.get("type", "text") != "text":
                continue
            action = menu.addAction(msg(label))
            action.setCheckable(True)
            action.setChecked(key == item.get("entry_effect", ""))
            action.setData(key)
        action = menu.exec(self.shape_effect_button.mapToGlobal(self.shape_effect_button.rect().bottomLeft()))
        if action is not None and item is self.tool_target():
            key = action.data()
            if key != item.get("entry_effect", ""):
                canvas.push_history()
                if key:
                    item["entry_effect"] = key
                else:
                    item.pop("entry_effect", None)
            self.shape_effect_button.setToolTip(str(msg(SHAPE_EFFECTS.get(key, "None"))))
            if self.settings.get("animations_enabled", True):
                canvas.play_shape_entrance(item)
            canvas.update()
        menu.deleteLater()

    def pick_tool_color(self):
        target = self.tool_target()
        if target is not None:
            color = QColorDialog.getColor(target["color"],self,msg("Color"))
            if color.isValid():
                self.change_tool_property("color",color)
                self.refresh_text_properties(self.slide_canvas.selected)

    def toggle_active_group(self):
        c = self.slide_canvas
        ids = {c.items[i].get("group") for i in c.selection_group}
        c.group_selection(len(ids)==1 and None not in ids)
        c.setFocus()

    def open_arrange_menu(self):
        c = self.slide_canvas
        menu = presentation_menu(self.arrange_button)
        units = {c.items[i].get("group") or i for i in c.selection_group}
        for key,title in (("left","Left"),("center x","Center horizontally"),("right","Right"),
                          ("top","Top"),("center y","Center vertically"),("bottom","Bottom"),
                          ("space x","Distribute horizontally"),("space y","Distribute vertically")):
            action = menu.addAction(msg(title))
            action.setEnabled(len(units)>=(3 if key.startswith("space") else 1))
            action.triggered.connect(lambda _,command=key:c.arrange(command))
        menu.exec(self.arrange_button.mapToGlobal(QPoint(0,self.arrange_button.height())))
        menu.deleteLater()

    def update_artwork_swatches(self,item):
        is_image = item is not None and item.get("type")=="image" and not motion_item(item)
        self.artwork_swatches.setVisible(is_image)
        if not is_image:
            return
        path = item.get("path","")
        pix = self.slide_canvas.image_cache.get(path)
        if pix is None:
            pix = QPixmap(path)
            self.slide_canvas.image_cache[path] = pix
        changes = item.get("image_colors",{})
        signature = (id(item),pix.cacheKey(),tuple(changes.items()))
        if signature==getattr(self,"swatch_signature",None):
            return
        self.swatch_signature = signature
        while self.artwork_row.count():
            widget = self.artwork_row.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()
        self.artwork_swatches.setFixedWidth(207)
        colors = artwork_palette(pix,pix.cacheKey()) if not pix.isNull() else ()
        def change(source):
            chosen = QColorDialog.getColor(QColor(changes.get(source,source)),self,msg("Color"))
            if chosen.isValid():
                self.slide_canvas.push_history()
                updated = dict(item.get("image_colors",{}))
                updated[source] = chosen.name()
                if chosen.name()==source: updated.pop(source)
                item["image_colors"] = updated
                self.slide_canvas.update()
                self.update_artwork_swatches(item)
        def swatch(source):
            button = QToolButton()
            color = changes.get(source,source)
            button.setFixedSize(23,23)
            chip = QPixmap(18,18)
            chip.fill(QColor(color))
            button.setIcon(QIcon(chip))
            button.setIconSize(QSize(18,18))
            button.setStyleSheet("QToolButton {padding:0;border:1px solid rgb(145,133,156);border-radius:4px;}")
            button.setToolTip(color.upper())
            button.setAccessibleName(f"{msg('Color')} {color}")
            return button
        for source in colors[:6]:
            button = swatch(source)
            button.clicked.connect(lambda checked=False,s=source:change(s))
            self.artwork_row.addWidget(button)
        if colors:
            more = QToolButton()
            more.setText("…")
            more.setToolTip(msg("Image colors"))
            more.setFixedSize(25,23)
            def pick():
                dialog = QDialog(self)
                dialog.setWindowTitle(msg("Image colors"))
                box = QVBoxLayout(dialog)
                image = QLabel()
                preview = pix.scaled(450,230,Qt.KeepAspectRatio,Qt.SmoothTransformation)
                image.setPixmap(preview)
                image.setFixedSize(preview.size())
                image.setCursor(Qt.CrossCursor)
                image.setToolTip(msg("Pick a color from the image"))
                choice = []
                def select(color):
                    choice.append(color)
                    dialog.accept()
                def sample(event):
                    x = int(event.position().x()*pix.width()/image.width())
                    y = int(event.position().y()*pix.height()/image.height())
                    color = pix.toImage().pixelColor(x,y)
                    if color.alpha(): select(color.name())
                image.mousePressEvent = sample
                box.addWidget(image)
                grid = QListWidget()
                grid.setViewMode(QListWidget.IconMode)
                grid.setGridSize(QSize(72,42))
                for s in colors:
                    tile = QPixmap(22,18)
                    tile.fill(QColor(changes.get(s,s)))
                    entry = QListWidgetItem(QIcon(tile),changes.get(s,s),grid)
                    entry.setData(Qt.UserRole,s)
                grid.itemClicked.connect(lambda row:select(row.data(Qt.UserRole)))
                box.addWidget(grid)
                if dialog.exec() and choice: change(choice[0])
                dialog.deleteLater()
            more.clicked.connect(pick)
            self.artwork_row.addWidget(more)
        self.artwork_row.addStretch()

    def refresh_tool_context(self,item):
        canvas = self.slide_canvas
        if item is not None:
            canvas.draw_tool = None
        groups = {canvas.items[i].get("group") for i in canvas.selection_group}
        self.group_button.setVisible(bool(groups))
        set_caption(self.group_button,"setText",msg("Ungroup" if len(groups)==1 and None not in groups else "Group"))
        self.arrange_button.setVisible(bool(groups))
        self.arrange_button.setEnabled(not any(canvas.items[i].get("locked") for i in canvas.selection_group))
        pen = canvas.draw_tool
        self.page_tools.setVisible(not groups and not pen and (item is None or item.get("type", "text") == "text"))
        self.swap_button.setVisible(len(canvas.selection_group)==2 and all(canvas.items[i].get("type")=="image" for i in canvas.selection_group))
        for name,button in self.pen_buttons.items():
            button.setChecked(name==pen)
        kind = item.get("type") if item else None
        target = self.tool_target()
        name = pen or (item.get("shape") or item.get("tool") or kind if item else "slide")
        set_caption(self.context_title,"setText",msg(name.title()))
        self.context_title.hide()
        self.update_artwork_swatches(item)
        ink = pen!="eraser" and (pen or kind in ("shape","stroke","line"))
        is_shape = kind == "shape"
        self.shape_effect_button.setVisible(bool(item) and not pen)
        if is_shape:
            self.shape_effect_button.setToolTip(str(msg(SHAPE_EFFECTS.get(item.get("entry_effect"), "None"))))
        self.context_color.setFixedHeight(32 if is_shape else 44)
        opacity_layout = self.context_controls["opacity"][0].layout()
        opacity_layout.setDirection(QHBoxLayout.Direction.LeftToRight if is_shape else QVBoxLayout.Direction.TopToBottom)
        opacity_layout.setSpacing(6 if is_shape else 0)
        self.shape_effect_button.setEnabled(bool(item and not item.get("locked")))
        self.context_color.setVisible(bool(ink))
        if ink:
            swatch = QPixmap(26,20)
            swatch.fill(Qt.GlobalColor.transparent)
            painter = QPainter(swatch)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor("#808494"),1))
            painter.setBrush(target["color"])
            painter.drawRoundedRect(QRectF(1,1,24,18),4,4)
            painter.end()
            self.context_color.setIcon(QIcon(swatch))
            self.context_color.setIconSize(QSize(26,20))
            set_caption(self.context_color,"setText",msg("Color"))
            self.context_color.setToolTip(target["color"].name().upper())
        for field,(group,control) in self.context_controls.items():
            show = {"opacity":bool(ink or kind=="image"), "thickness":bool(pen or kind in ("line","stroke")),
                    "dash":kind=="line"}[field]
            group.setVisible(show)
            if show:
                blocked = control.blockSignals(True)
                if field=="dash":
                    control.setCurrentIndex(control.findData(target.get(field,"Solid")))
                else:
                    if field=="opacity":
                        control.setMaximum(80 if pen=="highlighter" or target.get("tool")=="highlighter" else 100)
                    control.setValue(target.get(field,100 if field=="opacity" else 4))
                control.blockSignals(blocked)

    def add_canvas_shape(self, shape_name):
        self.slide_canvas.draw_tool = None
        self.slide_canvas.add_shape(shape_name)
        self.refresh_layer_list()

    def show_canvas_layers(self):
        self.slide_canvas.finish_inline_edit()
        self.refresh_layer_list()
        self.layer_list.setFocus()
        if self.layer_list.currentItem():
            self.layer_list.scrollToItem(self.layer_list.currentItem())

    def eye_icon(self,hidden):
        pix = QPixmap(22,20)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#9796ae"),1.7))
        path = QPainterPath(QPointF(1,10))
        path.cubicTo(6,1,16,1,21,10)
        path.cubicTo(16,19,6,19,1,10)
        painter.drawPath(path)
        painter.drawEllipse(QPointF(11,10),2.7,2.7)
        if hidden:
            painter.drawLine(2,2,20,18)
        painter.end()
        return QIcon(pix)

    def toggle_layer_visibility(self,index):
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        canvas.push_history()
        obj = canvas.items[index]
        hidden = not obj.get("hidden",False)
        for i in canvas.layer_members(index):
            canvas.items[i]["hidden"] = hidden
        canvas.release_selection()
        self.refresh_layer_list()

    def refresh_layer_list(self):
        if not hasattr(self, "layer_list") or not hasattr(self, "slide_canvas"):
            return
        layers = self.layer_list
        layers.blockSignals(True)
        layers.clear()
        for index,kind,label in self.layer_rows():
            lock = "🔒 " if self.slide_canvas.layer_locked(index) else ""
            row = QListWidgetItem(f"{lock}{kind}   {label}")
            set_caption(row, 'setToolTip', label)
            hidden = self.slide_canvas.items[index].get("hidden",False)
            row.setIcon(self.eye_icon(hidden))
            row.setData(Qt.ItemDataRole.UserRole+1,hidden)
            row.setData(Qt.ItemDataRole.UserRole, index)
            row.setFlags(row.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
            layers.addItem(row)
            if index == self.slide_canvas.selected:
                layers.setCurrentItem(row)
        layers.blockSignals(False)

    def show_locked_layer(self,index):
        self.refresh_layer_list()
        layers = self.layer_list
        row = next((layers.item(i) for i in range(layers.count()) if index in self.slide_canvas.layer_members(layers.item(i).data(Qt.ItemDataRole.UserRole))),None)
        if row:
            layers.scrollToItem(row)
            StudioCue.play(layers.viewport(),"lock",layers.visualItemRect(row))

    def layer_rows(self):
        labels = list(self._layer_labels())
        for unit in reversed(self.slide_canvas.layer_units()):
            index = unit[-1]
            if len(unit)>1:
                yield index,"▧",f"{msg('Group')} · {len(unit)}"
            else:
                yield index,*labels[index]

    def _layer_labels(self):
        for item in self.slide_canvas.items:
            kind = item.get("type", "text")
            if kind == "text":
                yield "T", item.get("text", "").replace("\n", " ")
            elif kind == "image":
                yield "▧", Path(item.get("path", "Image")).name
            else:
                name = item.get("shape") or item.get("tool","pen")
                yield (SHAPES | PENS | LINES).get(name,"◇"), msg(name.title())


    def reorder_canvas_layer(self, index, step):
        self.slide_canvas.move_layer(index, step)
        self.refresh_layer_list()

    def sync_layer_selection(self, index):
        if not hasattr(self, "layer_list"):
            return
        expected = [(idx,("🔒 " if self.slide_canvas.layer_locked(idx) else "")+f"{kind}   {label}") for idx,kind,label in self.layer_rows()]
        if [(self.layer_list.item(i).data(Qt.ItemDataRole.UserRole),self.layer_list.item(i).text()) for i in range(self.layer_list.count())]!=expected:
            self.refresh_layer_list()
        self.layer_list.blockSignals(True)
        found_row = -1
        for row in range(self.layer_list.count()):
            item = self.layer_list.item(row)
            layer_index = item.data(Qt.ItemDataRole.UserRole)
            hidden = self.slide_canvas.items[layer_index].get("hidden",False)
            if item.data(Qt.ItemDataRole.UserRole+1)!=hidden:
                item.setIcon(self.eye_icon(hidden))
                item.setData(Qt.ItemDataRole.UserRole+1,hidden)
            if layer_index == index:
                found_row = row
        self.layer_list.setCurrentRow(found_row)
        if self.slide_canvas.selection_group:
            for row in range(self.layer_list.count()):
                layer = self.layer_list.item(row)
                layer.setSelected(layer.data(Qt.ItemDataRole.UserRole) in self.slide_canvas.selection_group)
        self.layer_list.blockSignals(False)

    def select_canvas_layer(self, row):
        if row < 0:
            return
        layer = self.layer_list.item(row)
        if layer is None:
            return
        index = layer.data(Qt.ItemDataRole.UserRole)
        if not 0 <= index < len(self.slide_canvas.items):
            return
        if index != self.slide_canvas.selected:
            self.slide_canvas.finish_inline_edit()
        if self.slide_canvas.items[index].get("hidden") or self.slide_canvas.layer_locked(index):
            self.slide_canvas.release_selection()
            return
        self.slide_canvas.layer_target = self.slide_canvas.items[index]
        self.slide_canvas.set_selection(self.slide_canvas.members(index))

    def open_layer_menu(self,point):
        layer = self.layer_list.itemAt(point)
        if layer is None:
            return
        idx = layer.data(Qt.ItemDataRole.UserRole)
        if self.slide_canvas.layer_locked(idx):
            menu = presentation_menu(self.layer_list)
            menu.addAction("🔓 "+str(msg("Unlock position")),lambda:self.slide_canvas.toggle_item_lock(idx))
            menu.exec(self.layer_list.viewport().mapToGlobal(point))
            menu.deleteLater()
            return
        self.layer_list.setCurrentItem(layer)
        self.slide_canvas.set_selection(self.slide_canvas.layer_members(idx))
        menu = presentation_menu(self.layer_list)
        menu.addAction(msg("Copy"),self.slide_canvas.copy_selected)
        if self.slide_canvas.items[idx].get("group"):
            menu.addAction(msg("Ungroup"),lambda:self.slide_canvas.group_selection(True))
        locked = self.slide_canvas.layer_locked(idx)
        menu.addAction(("🔓 " if locked else "🔒 ")+str(msg("Unlock position" if locked else "Lock position")),
                       lambda: self.slide_canvas.toggle_item_lock(idx))
        if len(self.slide_canvas.items)>1:
            self.slide_canvas.add_layer_actions(menu,idx)
            menu.addSeparator()
        menu.addAction(str(msg("Delete"))+"\tDel",lambda:self.slide_canvas.delete_selected())
        menu.exec(self.layer_list.viewport().mapToGlobal(point))
        if 0<=self.slide_canvas.selected<len(self.slide_canvas.items) and self.slide_canvas.items[self.slide_canvas.selected].get("hidden"):
            self.slide_canvas.release_selection()
        menu.deleteLater()

    def duplicate_canvas_object(self):
        index = self.slide_canvas.selected
        if not 0 <= index < len(self.slide_canvas.items):
            return
        self.slide_canvas.duplicate_selected()
        self.refresh_layer_list()


    def delete_canvas_object(self):
        index=self.slide_canvas.selected
        if not 0 <= index < len(self.slide_canvas.items): return
        if self.settings.get("confirm_before_delete",True):
            answer=QMessageBox.question(self,msg('Delete element'),msg('Delete selected element?'),QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            if answer!=QMessageBox.StandardButton.Yes:
                self.slide_canvas.setFocus(); return
        self.slide_canvas.delete_selected()
        self.refresh_layer_list()
        self.slide_canvas.setFocus()

    def choose_background_image(self):
        from PySide6.QtGui import QImageReader
        from PySide6.QtCore import QBuffer,QIODevice
        path,_ = QFileDialog.getOpenFileName(self,msg("Background image"),str(Path.home()),
                                             msg("{0} (*.png *.jpg *.jpeg *.webp *.bmp)",msg("Images")))
        if not path:
            return
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            QMessageBox.warning(self,msg("Background image"),msg("This image could not be opened."))
            return
        if image.width()*9 != image.height()*16:
            QMessageBox.warning(self,msg("Background image"),
                                msg("Choose a 16:9 image. This image is {0} × {1}.",image.width(),image.height()))
            return
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not image.save(buffer,"PNG"):
            QMessageBox.warning(self,msg("Background image"),msg("This image could not be opened."))
            return
        self.slide_canvas.push_history()
        self.slide_canvas.background_image = bytes(buffer.data().toBase64()).decode("ascii")
        self.slide_canvas.update()

    def choose_slide_background(self):
        color = QColorDialog.getColor(
            self.slide_canvas.background,
            self,
            msg('Background color')
        )

        if color.isValid():
            self.slide_canvas.push_history()
            self.slide_canvas.background_image = ""
            self.slide_canvas.background = color
            self.slide_canvas.update()

    def create_slide_image(self, width, height, canvas=None):
        canvas = self.slide_canvas if canvas is None else canvas
        image = QImage(
            width, height, QImage.Format.Format_RGB32
        )
        image.fill(canvas.background)

        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.scale(width / 960, height / 540)

        canvas.draw_scene(painter, False)

        painter.end()
        return image

    def export_slide(self):
        self.slide_canvas.finish_inline_edit()
        name, _ = QFileDialog.getSaveFileName(self, msg("Export"), str(Path.home() / "slide.png"),
                                                msg("{0} (*.png)", msg("PNG image")))
        if name:
            from PySide6.QtCore import QSaveFile, QIODevice
            path = Path(name)
            output = QSaveFile(str(path if path.suffix.lower() == ".png" else path.with_suffix(".png")))
            if (not output.open(QIODevice.OpenModeFlag.WriteOnly)
                    or not self.create_slide_image(1920, 1080).save(output, "PNG")
                    or not output.commit()):
                QMessageBox.warning(self, msg("Save error"), output.errorString())

    def export_item_png(self, item, scale=2.0):
        """Draw one slide item alone on a transparent image for PowerPoint."""
        pad = float(item.get("thickness", 3)) + float(item.get("outline_width", 0) or 0) + 4
        if item.get("type") == "text":
            pad = max(pad, 8)
        rect = QRectF(item["x"], item["y"], item["w"], item["h"]).adjusted(-pad, -pad, pad, pad)
        rect = rect.intersected(QRectF(0, 0, 960, 540))
        if rect.isEmpty():
            return None, 0, 0, 0, 0
        image = QImage(max(1, round(rect.width() * scale)), max(1, round(rect.height() * scale)),
                       QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        renderer = self.page_renderer
        saved = renderer.items, renderer.background, renderer.background_image
        try:
            renderer.items, renderer.background, renderer.background_image = [item], QColor(0, 0, 0, 0), ""
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            painter.scale(scale, scale)
            painter.translate(-rect.x(), -rect.y())
            renderer.draw_scene(painter, False)
            painter.end()
        finally:
            renderer.items, renderer.background, renderer.background_image = saved
        from PySide6.QtCore import QBuffer, QIODevice
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, "PNG")
        return bytes(buffer.data()), rect.x(), rect.y(), rect.width(), rect.height()

    def export_shape_caption(self, item):
        caption, _layout = self.page_renderer.shape_caption(item)
        return caption["font"], caption["color"]

    def export_presentation(self, google=False):
        import os
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        self.slide_canvas.finish_inline_edit()
        title = self.workspace_tabs.tabText(self.workspace_tabs.currentIndex()) or "Shine Up"
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", title).strip(". ") or "Shine Up"
        caption = msg("Export to Google Slides") if google else msg("Export to PowerPoint")
        name, _ = QFileDialog.getSaveFileName(self, caption, str(Path.home() / "Documents" / f"{safe}.pptx"),
                                              "PowerPoint (*.pptx)")
        if not name:
            return
        path = Path(name) if name.lower().endswith(".pptx") else Path(name + ".pptx")
        self.show_menu_loading("Exporting presentation")
        try:
            from shine_export import write_presentation
            pages = self.capture_design_page()
            temporary = path.with_name(path.name + ".part")
            write_presentation(temporary, pages, self.export_item_png, self.export_shape_caption)
            os.replace(temporary, path)
        except Exception as error:
            self.hide_menu_loading()
            QMessageBox.warning(self, msg("Save error"), str(error))
            return
        self.hide_menu_loading()
        box = QMessageBox(QMessageBox.Icon.Information, caption, msg("Presentation exported."), QMessageBox.StandardButton.Ok, self)
        box.setInformativeText(str(path))
        reveal = box.addButton(msg("Show in folder"), QMessageBox.ButtonRole.ActionRole)
        google_button = None
        if google:
            box.setInformativeText(str(path) + "\n\n" + str(msg(
                "In Google Slides, choose File > Import slides, or upload the file to Google Drive and open it with Google Slides.")))
            google_button = box.addButton(msg("Open Google Slides"), QMessageBox.ButtonRole.ActionRole)
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        if clicked is reveal:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        elif google_button is not None and clicked is google_button:
            QDesktopServices.openUrl(QUrl("https://docs.google.com/presentation/"))

    def style_header_actions(self, light=None):
        """Theme the editor's Save and Export buttons to match the window chrome."""
        if light is None:
            light = getattr(self, "_theme_is_light", False)
        ink = "#2b2e34" if light else "#e4e6eb"
        chip, chip_hover, chip_down = (("#eceef1", "#e1e4e8", "#d5d8dd") if light
                                       else ("#26282e", "#30323a", "#393b44"))
        self.project_save_button.setStyleSheet(f"""
            QPushButton {{background:{chip};color:{ink};border:0;border-radius:8px;padding:0 13px;
                          font:600 13px "Segoe UI";}}
            QPushButton:hover {{background:{chip_hover};}}
            QPushButton:pressed {{background:{chip_down};}}
        """)
        self.export_button.setStyleSheet("""
            QPushButton {background:rgb(100,76,136);color:#f4f1f8;border:0;border-radius:8px;padding:0 13px;
                         font:600 13px "Segoe UI";}
            QPushButton:hover {background:rgb(113,85,151);}
            QPushButton:pressed {background:rgb(86,65,117);}
        """)
        for button in (self.project_save_button, self.export_button):
            button.setProperty("_sparkleAppliedStyleSheet", button.styleSheet())
            button.setProperty("_sparkleBaseStyleSheet", button.styleSheet())
        if not self.save_feedback_timer.isActive():
            self.project_save_button.setIcon(studio_action_icon("save", ink))
        self.export_button.setIcon(studio_action_icon("export", "#f4f1f8"))

    def show_export_menu(self, anchor=None):
        menu = presentation_menu(self)
        menu_caption(menu, "addAction", msg("Export to PowerPoint")).triggered.connect(lambda: self.export_presentation(False))
        menu_caption(menu, "addAction", msg("Export to Google Slides")).triggered.connect(lambda: self.export_presentation(True))
        menu_caption(menu, "addAction", msg("This slide as image (PNG)")).triggered.connect(self.export_slide)
        menu.addSeparator()
        menu_caption(menu, "addAction", msg("Import PowerPoint or Google Slides")).triggered.connect(self.import_presentation)
        anchor = anchor or self.export_button
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()) if anchor.isVisible() else QCursor.pos())
        menu.deleteLater()

    def save_created_slide(self):
        storage_dir = self._project_slide_dir()
        filename, _ = QFileDialog.getSaveFileName(
            self,
            msg('Save presentation slide'),
            str(storage_dir / "new_slide.png"),
            msg("{0} (*.png)", msg("PNG image"))
        )
        if not filename:
            return
        destination = Path(filename)
        if destination.suffix.lower() != ".png":
            destination = destination.with_suffix(".png")
        try:
            image = self.create_slide_image(1920, 1080)
            if not image.save(str(destination), "PNG"):
                raise RuntimeError("PNG file could not be created.")
            if destination.parent.resolve() != storage_dir.resolve():
                target = storage_dir / destination.name
                number = 2
                while target.exists():
                    target = storage_dir / f"{destination.stem}_{number}.png"
                    number += 1
                shutil.copy2(destination, target)
                destination = target
            self.slides.append(destination)
            self.selected_index = len(self.slides) - 1
            self.save_active_project()
            tab_index = self.workspace_tabs.currentIndex()
            tab_data = self.workspace_tabs.tabData(tab_index) if tab_index >= 0 else None
            if isinstance(tab_data, str) and tab_data.startswith("__scratch__:"):
                self._named_drafts.add(tab_data)
                self.workspace_tabs.setTabText(tab_index, destination.stem)
                if self.active_project_path:
                    project_state = self._project_tab_states.setdefault(
                        str(self.active_project_path.resolve()), {}
                    )
                    project_state["slides"] = list(self.slides)
                    project_state["selected_index"] = self.selected_index
            self.refresh_slide_list()
            self.update_interface()
            QMessageBox.information(
                self, msg('Slide saved'),
                msg('Your slide was saved and added to the active project.')
            )
        except Exception as error:
            QMessageBox.critical(self, msg('Save error'), str(error))

    def _project_slide_dir(self):
        if self.active_project_path:
            folder = self.active_project_path / "slides"
        else:
            folder = IMAGE_DIR
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def _project_manifest(self, folder):
        path = folder / "project.json"
        if path.is_file():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        return {"name": folder.name, "slides": []}

    def save_active_project(self):
        if not self.active_project_path:
            return
        try:
            slide_dir = self._project_slide_dir()
            names = [
                path.name for path in self.slides
                if path.is_file() and path.parent.resolve() == slide_dir.resolve()
            ]
            manifest = self._project_manifest(self.active_project_path)
            if not (self.active_project_path/"project.json").is_file() or manifest.get("slides")!=names:
                manifest.update(slides=names,edited_at=time.time())
                write_text_atomic(self.active_project_path/"project.json",
                    json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
            write_text_atomic(self.projects_dir / "last_active.json",
                json.dumps({"folder": self.active_project_path.name}, indent=2),
                encoding="utf-8",
            )
        except OSError as error:
            QMessageBox.warning(self, msg('Save error'), str(error))

    def build_live_project_picker_page(self):
        page,root = self.library_page("Launch Slide", with_rail=True)
        title = localized_widget(QLabel,msg("Choose a presentation"))
        title.setObjectName("homeSection")
        root.addWidget(title)
        self.live_project_status = localized_widget(QLabel, "")
        self.live_project_status.setObjectName("screenStatus")
        root.addWidget(self.live_project_status)

        self.live_project_list = QListWidget()
        self.live_project_list.setObjectName("libraryRows")
        self.live_project_list.setMinimumHeight(240)
        self.live_project_list.setSpacing(4)
        self.live_project_list.itemClicked.connect(self.open_live_project_item)
        root.addWidget(self.live_project_list, 1)

        actions = QHBoxLayout()
        actions.addWidget(self.make_button(
            msg('Open selected presentation'), "primary",
            self.open_selected_project_in_live_control,
        ))
        actions.addWidget(self.make_button(
            msg('Manage all slides'), "secondary", self.open_projects
        ))
        root.addLayout(actions)
        return page

    def refresh_live_project_list(self):
        self.live_project_list.clear()
        folders = sorted(
            (p for p in self.projects_dir.iterdir()
             if p.is_dir() and (p / "project.json").is_file()),
            key=lambda p: p.name.lower(),
        )
        active_path = (
            self.active_project_path.resolve()
            if self.active_project_path else None
        )
        for folder in folders:
            self.loading_checkpoint()
            manifest = self._project_manifest(folder)
            count = len(manifest.get("slides", []))
            item = QListWidgetItem(
                f"{manifest.get('name', folder.name)}    ·    {msg('Slides: {0}', count)}"
            )
            item.setData(Qt.ItemDataRole.UserRole, str(folder))
            item.setSizeHint(QSize(0,52))
            self.live_project_list.addItem(item)
            if active_path == folder.resolve():
                self.live_project_list.setCurrentItem(item)
        set_caption(self.live_project_status, 'setText', 
            msg("Presentations: {0}", len(folders))
            if folders else msg('No presentations yet. Create one from All Slides.')
        )

    def open_live_project_item(self,item):
        if item is None:
            return
        folder = Path(item.data(Qt.UserRole))
        name = self._project_manifest(folder).get("name",folder.name)
        dialog = QDialog(self)
        dialog.setWindowTitle(msg("Presentation screens"))
        dialog.setMinimumWidth(450)
        light = self._theme_is_light
        bg,card,ink,edge,accent = (("#f7f8f9","#ffffff","#2a2d31","#dbdde0","#704b85") if light else
                                    ("#191a1d","#24262a","#e2e8f0","#414449","#78558d"))
        dialog.setStyleSheet(f"QDialog {{background:{bg};}} QLabel {{color:{ink};background:transparent;}} QComboBox {{background:{card};color:{ink};border:1px solid {edge};border-radius:8px;padding:7px;}} QPushButton#primary {{background:{accent};color:white;border:0;border-radius:8px;padding:8px 16px;}}")
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24,20,24,20)
        layout.setSpacing(10)
        heading = QLabel(name)
        heading.setTextFormat(Qt.PlainText)
        heading.setWordWrap(True)
        heading.setStyleSheet("font-size:19px;font-weight:700;")
        layout.addWidget(heading)
        control,output = QComboBox(),QComboBox()
        for caption,combo in (("Control screen",control),("Presentation screen",output)):
            label = QLabel(msg(caption))
            label.setBuddy(combo)
            combo.setAccessibleName(msg(caption))
            layout.addWidget(label)
            layout.addWidget(combo)
        screens = []
        def display_name(i,screen):
            size = screen.geometry().size()
            return f"{msg('Screen {0}',i+1)} · {screen.name() or msg('Display')} · {size.width()} × {size.height()}"
        def refresh_output(*_):
            previous = output.currentData()
            output.clear()
            for i,screen in enumerate(screens):
                if i!=control.currentData():
                    output.addItem(display_name(i,screen),i)
            output.addItem(msg("Preview in Live Control"),-1)
            match = output.findData(previous) if previous is not None else -1
            output.setCurrentIndex(max(0,match))
        def refresh_screens(*_):
            screens[:] = QApplication.screens()
            control.blockSignals(True)
            control.clear()
            for i,screen in enumerate(screens):
                control.addItem(display_name(i,screen),i)
            control.setCurrentIndex(screens.index(self.screen()) if self.screen() in screens else 0)
            control.blockSignals(False)
            refresh_output()
        control.currentIndexChanged.connect(refresh_output)
        refresh_screens()
        app = QApplication.instance()
        app.screenAdded.connect(refresh_screens)
        app.screenRemoved.connect(refresh_screens)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.make_button(msg("Cancel"),"secondary",dialog.reject))
        start = self.make_button(msg("Start live control"),"primary",dialog.accept)
        actions.addWidget(start)
        layout.addLayout(actions)
        try:
            if dialog.exec() and control.currentIndex()>=0:
                operator = screens[control.currentData()]
                audience = screens[output.currentData()] if output.currentData()>=0 else None
                self.open_project(folder,destination="live",screens=(operator,audience))
        finally:
            app.screenAdded.disconnect(refresh_screens)
            app.screenRemoved.disconnect(refresh_screens)
            dialog.deleteLater()

    def open_selected_project_in_live_control(self):
        item = self.live_project_list.currentItem()
        if item is None:
            QMessageBox.information(
                self, msg('Launch Slide'), msg('Select a presentation first.')
            )
            return
        self.open_live_project_item(item)

    def open_selected_project_from_all_slides_in_live_control(self):
        item = self.project_list.currentItem()
        if item is None:
            QMessageBox.information(
                self, msg('Launch Slide'), msg('Select a presentation first.')
            )
            return
        self.open_live_project_item(item)

    def load_settings(self):
        defaults = {
            "reopen_last_project": True, "theme_mode": "light", "language": "tr",
            "ui_scale": 100, "startup_page": "home", "animations_enabled": True,
            "shortcuts_enabled": True, "confirm_before_delete": True, "confirm_close_tab": True,
        }
        try:
            stored = json.loads(self.settings_file.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                defaults.update(stored)
                defaults.pop("default_slide_background", None)
        except (OSError, ValueError, TypeError):
            pass
        return defaults

    @staticmethod
    def _light_theme_color(value, role, accent_background=False):
        color = QColor(value)
        if not color.isValid():
            return value
        hue, saturation, lightness, _alpha = color.getHslF()
        hue = 0.0 if hue < 0 else hue

        if role == "background":
            if lightness >= 0.84:
                return value
            # Keep clear blue accents, while lifting dark surfaces to light ones.
            if (saturation >= 0.50 and 0.38 <= lightness <= 0.78
                    and 190 <= hue * 360 <= 265):
                return value
            if saturation < 0.10:
                return "#F4F6F9" if lightness < 0.20 else "#E8EDF4"
            color.setHslF(hue, min(saturation * 0.24, 0.18),
                          0.945 if lightness < 0.34 else 0.90)
            return color.name().upper()

        if role == "border":
            if lightness >= 0.55:
                return value
            if saturation < 0.10:
                return "#DCE3EB" if lightness < 0.40 else "#E5EAF0"
            color.setHslF(hue, min(saturation * 0.30, 0.22), 0.82)
            return color.name().upper()

        if accent_background and lightness >= 0.72:
            return value
        if lightness >= 0.72:
            if saturation >= 0.45:
                color.setHslF(hue, min(saturation, 0.78), 0.38)
                return color.name().upper()
            return "#1C293A"
        if lightness >= 0.54:
            if saturation >= 0.38:
                color.setHslF(hue, saturation * 0.62, 0.40)
                return color.name().upper()
            return "#53647A"
        if lightness < 0.20:
            return "#2C3D53"
        return value

    @classmethod
    def _light_theme_stylesheet(cls, stylesheet):
        if not stylesheet:
            return stylesheet

        rule_pattern = re.compile(r"([^{}]+)\{([^{}]*)\}", re.DOTALL)
        color_pattern = re.compile(r"#[0-9A-Fa-f]{6}")

        def convert_rule(match):
            body = match.group(2)
            declarations = [part for part in body.split(";")]
            accent_background = False
            for declaration in declarations:
                prop, separator, value = declaration.partition(":")
                if not separator or prop.strip().lower() not in (
                    "background", "background-color", "selection-background-color"
                ):
                    continue
                for color_value in color_pattern.findall(value):
                    color = QColor(color_value)
                    if not color.isValid():
                        continue
                    hue, saturation, lightness, _alpha = color.getHslF()
                    hue = 0 if hue < 0 else hue
                    if (saturation >= 0.50 and lightness >= 0.38
                            and 190 <= hue * 360 <= 265):
                        accent_background = True

            converted = []
            for declaration in declarations:
                prop, separator, value = declaration.partition(":")
                if not separator:
                    converted.append(declaration)
                    continue
                normalized = prop.strip().lower()
                if normalized in ("background", "background-color",
                                   "selection-background-color"):
                    role = "background"
                elif normalized == "color":
                    role = "text"
                elif normalized.startswith("border") or normalized.startswith("outline"):
                    role = "border"
                else:
                    converted.append(declaration)
                    continue
                value = color_pattern.sub(
                    lambda color_match: cls._light_theme_color(
                        color_match.group(0), role, accent_background
                    ),
                    value,
                )
                converted.append(prop + separator + value)
            return match.group(1) + "{" + ";".join(converted) + "}"

        return rule_pattern.sub(convert_rule, stylesheet)

    @staticmethod
    def borderless_buttons(stylesheet):
        if "Button" not in stylesheet:
            return stylesheet
        def restyle(match):
            selectors,body = match.groups()
            buttons,others = [],[]
            for selector in selectors.split(","):
                (buttons if re.search(r"Q(?:Push|Tool|Abstract)Button",selector) else others).append(selector)
            if not buttons:
                return match.group(0)
            clean = re.sub(r"(?i)(?<![\w-])(?:border(?:-(?:top|right|bottom|left))?(?:-(?:width|style|color))?|outline)\s*:[^;{}]*;?", "", body)
            clean = ";".join(part.strip() for part in clean.split(";") if part.strip())
            result = ",".join(others)+"{"+body+"}" if others else ""
            return result + ",".join(buttons)+"{"+clean+";border:0;outline:0;}"
        return re.sub(r"([^{}]+)\{([^{}]*)\}",restyle,stylesheet)

    def _scaled_stylesheet(self, stylesheet):
        stylesheet = self.borderless_buttons(stylesheet)
        factor = max(50, min(100, int(self.settings.get("ui_scale", 100)))) / 100.0
        return re.sub(r"font-size\s*:\s*(\d+(?:\.\d+)?)(px|pt)", lambda m: f"font-size: {max(7, float(m.group(1))*factor):.1f}{m.group(2)}", stylesheet, flags=re.I)

    def style_studio_actions(self,light):
        fill,ink,edge,hover = (("#f3f4f5","#363a40","#c9cdd2","#e5e8ea") if light else
                               ("#282a2d","#e2e8f0","#494c52","#323438"))
        for button in (self.presentation_music_button,self.slide_music_button):
            button.setStyleSheet(f"QToolButton {{background:{fill};color:{ink};border:0;border-radius:6px;padding:0;}} QToolButton:hover {{background:{hover};}}")
        self.presentation_music_button.setIcon(music_action_icon("playlist",ink))
        self.slide_music_button.setIcon(music_action_icon("slide",ink))
        for button,kind in ((self.preview_button,"preview"),(self.import_image_button,"import"),(self.project_save_button,"save")):
            primary = kind=="save"
            button.setStyleSheet(f"QPushButton {{background:{'#744986' if primary else fill};color:{'white' if primary else ink};border:1px solid {edge};border-radius:6px;padding:3px 10px;font-weight:600;}} QPushButton:hover {{background:{'#845598' if primary else hover};border-color:{edge};}} QPushButton:pressed {{background:{hover};color:{ink};}}")
            pix = QPixmap(48,48)
            pix.fill(Qt.transparent)
            painter = QPainter(pix)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.scale(2,2)
            color = QColor("white" if primary else ink)
            painter.setPen(QPen(color,1.8,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
            if kind=="preview":
                path = QPainterPath(QPointF(7,4))
                path.lineTo(20,12)
                path.lineTo(7,20)
                path.closeSubpath()
                painter.fillPath(path,color)
            elif kind=="import":
                painter.drawLine(12,3,12,15)
                painter.drawLine(7,10,12,15)
                painter.drawLine(12,15,17,10)
                painter.drawRoundedRect(QRectF(3,17,18,4),1.5,1.5)
            else:
                painter.drawRoundedRect(QRectF(3,3,18,18),3,3)
                painter.drawRect(QRectF(7,3,9,6))
                painter.drawRoundedRect(QRectF(7,13,10,8),1,1)
            painter.end()
            icon = QIcon(pix)
            if primary:
                self.save_icon = icon
            button.setIcon(icon)
            if not hasattr(button,"press_motion"):
                button.setIconSize(QSize(19,19))
                motion = button.press_motion = QPropertyAnimation(button,b"iconSize",button)
                motion.setDuration(220)
                motion.setStartValue(QSize(19,19))
                motion.setKeyValueAt(0.35,QSize(15,15))
                motion.setEndValue(QSize(19,19))
                button.pressed.connect(lambda m=motion:self.pulse_studio_action(m))

    def pulse_studio_action(self,motion):
        if self.settings.get("animations_enabled",True):
            motion.stop()
            motion.start()

    def style_editor_workspace(self, light):
        surface, field, ink, muted, edge, hover = (
            ("#f7f8f9", "#ffffff", "#30343b", "#626973", "#daddE2", "#e7e9ed") if light else
            ("#1b1d20", "#23262a", "#e2e6ec", "#a2a9b3", "#34383e", "#2e3238")
        )
        buttons = f"""
            QAbstractButton {{background:{field};color:{ink};border:1px solid {edge};border-radius:5px;padding:4px 8px;}}
            QAbstractButton:hover {{background:{hover};border-color:{muted};}}
            QAbstractButton:pressed {{background:{edge};}}
            QAbstractButton:checked {{background:{hover};border-color:#9683af;}}
        """
        for sidebar in self.create_page.findChildren(FrostedSidebar):
            for button in sidebar.findChildren(QPushButton) + sidebar.findChildren(QToolButton):
                button.setStyleSheet(buttons)
            heading = sidebar.findChild(QToolButton, "layersHeading")
            if heading:
                heading.setStyleSheet(f"QToolButton {{color:{ink};background:transparent;border:0;text-align:left;font-weight:600;padding:0;}}")
            for label in sidebar.findChildren(QLabel, "panelHeading"):
                label.setStyleSheet(f"color:{ink};background:transparent;font-weight:600;font-size:12px;")
            sidebar.update()
        self.layer_list.setStyleSheet(f"""
            QListWidget {{background:transparent;color:{ink};border:0;outline:0;}}
            QListWidget::item {{padding:8px 6px;border:1px solid transparent;border-radius:4px;}}
            QListWidget::item:hover {{background:{hover};}}
            QListWidget::item:selected {{background:{hover};color:{ink};border-color:{edge};}}
        """)
        self.slide_strip.setStyleSheet(f"""
            QListWidget {{background:transparent;color:{muted};border:0;outline:0;}}
            QListWidget::item {{padding:7px 4px;margin-bottom:7px;border:1px solid transparent;border-radius:5px;}}
            QListWidget::item:hover {{background:{hover};}}
            QListWidget::item:selected {{background:{hover};color:{ink};border-color:#9785aa;}}
        """)
        for index, button in enumerate(self.page_tools.findChildren(QToolButton)):
            button.setStyleSheet(buttons)
            button.setIcon(page_tool_icon(button.property("pageToolIcon"), ink))
        for button, kind in zip(self.dock_tools, [*SHAPES, *PENS, *LINES]):
            button.setIcon(workshop_icon(kind, ink))
        self.bottom_dock.setStyleSheet(f"""
            QFrame#designerToolDock {{background:{surface};border:1px solid {edge};border-radius:7px;}}
            QWidget#workshopGroup,QStackedWidget,QStackedWidget > QWidget {{background:transparent;border:0;}}
            QToolButton {{color:{ink};background:transparent;border:1px solid transparent;border-radius:5px;padding:0;}}
            QToolButton:hover {{background:{hover};}}
            QToolButton:checked {{background:{hover};border-color:#9785aa;}}
            QComboBox {{color:{ink};background:{field};border:1px solid {edge};border-radius:5px;padding:3px;}}
        """)
        for button in self.bottom_dock.findChildren(QToolButton):
            button.setStyleSheet("")
        opener = self.bottom_dock.findChildren(QToolButton)[0]
        mark = QPixmap(24, 24)
        mark.fill(Qt.transparent)
        painter = QPainter(mark)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(ink), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawLine(5, 17, 16, 6)
        painter.drawLine(8, 20, 19, 9)
        painter.drawLine(16, 6, 19, 9)
        painter.drawLine(5, 17, 4, 21)
        painter.drawLine(4, 21, 8, 20)
        painter.end()
        opener.setIcon(QIcon(mark))
        self.context_bar.setStyleSheet(f"""
            QFrame#floatingTypographyBar {{background:{surface};border:0;border-radius:8px;}}
            QWidget,QLabel {{background:transparent;color:{ink};border:0;}}
            QPushButton,QSpinBox,QComboBox {{background:{field};color:{ink};border:1px solid {edge};border-radius:5px;padding:3px;}}
            QPushButton:hover {{background:{hover};}}
            QPushButton#shapeAnimationButton {{background:{hover};color:{ink};border:0;border-radius:6px;padding:0 10px;text-align:left;font-weight:600;}}
            QPushButton#shapeAnimationButton:hover,QPushButton#shapeAnimationButton:focus {{background:{edge};}}
        """)
        self.typography_toolbar.setStyleSheet(self.typography_toolbar.styleSheet().replace("border-radius:18px", "border-radius:8px").replace("padding:0;}", "padding:0;letter-spacing:0px;}"))
        self.preview_panel.music_badge.setStyleSheet(f"""
            QFrame#editorMusicBar {{background:{surface};border:1px solid {edge};border-radius:5px;}}
            QToolButton,QLabel {{background:transparent;color:{ink};border:0;}}
            QToolButton:hover {{background:{hover};}}
            QSlider {{background:transparent;}}
            QSlider::groove:horizontal {{height:4px;background:{edge};border-radius:2px;}}
            QSlider::sub-page:horizontal {{background:{muted};}}
            QSlider::handle:horizontal {{width:10px;background:{ink};margin:-3px 0;border-radius:5px;}}
        """)

    def apply_theme(self):
        mode=self.settings.get("theme_mode","light")
        light=mode=="light"
        if mode=="system":
            app=QApplication.instance()
            light=bool(app and app.styleHints().colorScheme()==Qt.ColorScheme.Light)
        self._theme_is_light=light
        studio = getattr(self, "create_page", None)
        for widget in [self,*self.findChildren(QWidget)]:
            widget.setProperty("sparkleLightTheme",light)
            if isinstance(widget,(ImageView,ProjectorWindow,SlideCanvas,InlineTextEdit)): continue
            base=widget.property("_sparkleBaseStyleSheet")
            applied=widget.property("_sparkleAppliedStyleSheet")
            current=widget.styleSheet()
            if base is None or current!=applied:
                base=current
                widget.setProperty("_sparkleBaseStyleSheet",base)
            use_light = light
            theme_key = (use_light, self.settings.get("ui_scale", 100))
            if current == applied and getattr(widget, "_applied_theme_key", None) == theme_key:
                continue
            widget._applied_theme_key = theme_key
            themed=self._light_theme_stylesheet(base) if use_light else base
            if widget.objectName() in ("workspaceChrome", "homeRail"):
                themed = base
            themed=self._scaled_stylesheet(themed)
            if current != themed or widget.objectName() in ("workspaceChrome", "homeRail"):
                widget.setStyleSheet(themed)
            widget.setProperty("_sparkleAppliedStyleSheet",themed)
        if studio is not None:
            ink = "#282c32" if light else "#e2e8f0"
            hover = "#e7e9ec" if light else "#303236"
            self.command_panel.setStyleSheet(f"""
                QWidget {{background:transparent;color:{ink};border:0;}}
                QLabel#commandHeading {{font-weight:700;padding:5px 3px;}}
                QPushButton {{text-align:left;padding:5px 8px;border-radius:7px;}}
                QPushButton:hover,QPushButton:focus {{background:{hover};}}
                QSlider::groove:horizontal {{height:4px;background:#646870;}}
                QSlider::handle:horizontal {{width:12px;margin:-4px 0;background:#999da6;border-radius:6px;}}
            """)
            self.style_studio_actions(light)
            dark = not light
            ink, surface, edge, hover = (("#e2e8f0","#232528","#404348","#313438") if dark else
                                         ("#2a2d31","#faf9fc","#c8c4d2","#e8eaed"))
            for side in studio.findChildren(FrostedSidebar):
                for label in side.findChildren(QLabel):
                    label.setStyleSheet(f"color:{ink};background:transparent;")
                for button in side.findChildren(QPushButton)+side.findChildren(QToolButton):
                    button.setStyleSheet(f"QAbstractButton {{ color:{ink};background:{surface};border:1px solid {edge};border-radius:8px;padding:4px; }} QAbstractButton:hover {{ background:{hover}; }}")
                side.update()
            self.layer_list.setStyleSheet(f"QListWidget {{color:{ink};background:{surface};border:1px solid {edge};border-radius:9px;}} QListWidget::item {{padding:6px;}} QListWidget::item:selected {{background:#705589;color:white;}}")
            control = "#ffffff" if light else "#2a2c30"
            accent = "#696f77" if light else "#8f959d"
            self.property_alignment_button.setIcon(self.make_alignment_icon(self.property_alignment))
            self.property_font.view().setStyleSheet(f"QListView {{background:{surface};color:{ink};selection-background-color:#704e83;selection-color:white;border:1px solid {edge};outline:0;}}")
            self.typography_toolbar.setStyleSheet(f"""
                QFrame#floatingTypographyBar {{background:{surface};border:0;border-radius:18px;}}
                QLabel,QSlider,QLabel#toolbarValuePill {{background:transparent;color:{ink};border:0;}}
                QLabel#sectionTitle {{color:{ink};font-size:11px;font-weight:650;padding:0;}}
                QPushButton,QToolButton,QComboBox,QSpinBox {{color:{ink};background:{control};border:1px solid {edge};border-radius:7px;padding:2px 4px;}}
                QPushButton:hover,QToolButton:hover,QComboBox:hover,QSpinBox:hover {{background:{hover};border-color:{accent};}}
                QPushButton:checked {{background:#704e83;color:white;border-color:#a181b0;}}
                QComboBox::drop-down {{background:{hover};border:0;width:20px;}}
                QComboBox::down-arrow,QSpinBox::up-arrow,QSpinBox::down-arrow {{image:none;border:0;width:0;height:0;}}
                QSlider::groove:horizontal,QSlider::add-page:horizontal {{height:4px;background:{edge};border:0;border-radius:2px;}}
                QSlider::sub-page:horizontal {{background:#81858e;border-radius:2px;}}
                QSlider::handle:horizontal {{width:12px;margin:-4px 0;background:#aeb3ba;border:1px solid #737780;border-radius:6px;}}
            """)
            self.style_editor_workspace(light)
            studio.update()
        if hasattr(self,"live_page"):
            background = "#f5f6f7" if light else "#121214"
            muted = "#60666e" if light else "#b3b7bf"
            live_style = f"""
                QWidget#liveDesk {{background:{background};color:{ink};}}
                QFrame#header,QFrame#controlDeck,QFrame#panel {{background:transparent;border:0;}}
                QFrame#header,QFrame#slideShelf {{border:0;}}
                QFrame#slideShelf {{border-bottom:0;border-top:1px solid {edge};}}
                QLabel {{color:{ink};background:transparent;}}
                QLabel#brandTitle,QLabel#sectionTitle,QLabel#counterLabel {{color:{ink};font-weight:700;}}
                QLabel#mutedText,QLabel#brandSubtitle,QLabel#infoText,QLabel#nextSlideName {{color:{muted};}}
                QLabel#screenStatus,QLabel#systemStatus,QLabel#smallTag {{background:{hover};color:{ink};border:0;border-radius:6px;padding:4px 8px;}}
                QListWidget#liveQueue {{background:{background};border:0;border-radius:8px;padding:3px;outline:0;}}
                QListWidget#liveQueue::item {{color:{ink};background:{surface};border:1px solid {edge};border-radius:7px;padding:5px;}}
                QListWidget#liveQueue::item:hover {{background:{hover};}}
                QListWidget#liveQueue::item:selected {{background:{hover};color:{ink};border-color:{edge};}}
                QFrame#stopwatchCard {{background:{surface};border:0;border-radius:8px;}}
                QFrame#stopwatchCard QLabel {{color:{ink};background:transparent;}}
                QTabWidget::pane {{border:0;background:transparent;}}
                QTabBar::tab {{background:transparent;color:{muted};padding:7px 10px;border:0;border-radius:6px;}}
                QTabBar::tab:selected {{background:{hover};color:{ink};}}
                QLabel#clockDigits {{font:600 20px "Consolas";color:{ink};}}
                QPushButton#clockSummary {{font:500 18px "Consolas";background:transparent;color:{ink};border:0;padding:0;min-height:0;}}
                QPushButton#clockControl {{background:{hover};color:{ink};border:0;border-radius:6px;padding:3px;font-size:12px;font-weight:500;}}
                QPushButton#clockControl:hover {{background:{edge};}}
                QPushButton#clockControl:disabled {{color:{muted};background:{background};}}
                QFrame#stopwatchCard QListWidget {{background:{surface};color:{ink};border:0;border-radius:5px;}}
                QPushButton,QToolButton#playlistLauncher {{background:{surface};color:{ink};border:0;border-radius:7px;padding:5px 12px;font-size:12px;}}
                QToolButton {{background:{surface};color:{ink};border:0;border-radius:7px;padding:5px;font-size:12px;}}
                QToolButton:hover {{background:{hover};}}
                QPushButton:hover {{background:{hover};}}
                QToolButton#playlistLauncher:hover {{background:{hover};}}
                QToolButton#playlistLauncher {{padding:0;font-size:18px;}}
                QPushButton#primary,QPushButton:checked {{background:#685276;color:white;border:0;}}
                QPushButton#danger:checked {{background:#8d3751;color:white;}}
                QPushButton:disabled {{background:{background};color:{muted};border:0;}}
            """
            self.live_page.setStyleSheet(self._scaled_stylesheet(live_style))
        for widget in [self,*self.findChildren(QWidget)]:
            current = widget.styleSheet()
            cleaned = self.borderless_buttons(current)
            if cleaned != current:
                widget.setStyleSheet(cleaned)
                if widget.property("_sparkleAppliedStyleSheet") == current:
                    widget.setProperty("_sparkleAppliedStyleSheet",cleaned)
                base = widget.property("_sparkleBaseStyleSheet")
                if base:
                    widget.setProperty("_sparkleBaseStyleSheet",self.borderless_buttons(base))
        if hasattr(self,"settings_status"):
            set_caption(self.settings_status, 'setText', msg('Settings saved'))
        if hasattr(self, "project_save_button"):
            self.style_header_actions(light)

    def apply_language(self):
        code = self.settings.get("language", "tr")
        if getattr(self, "_display_language", None) == code:
            return
        set_ui_language(code)
        self._display_language = code

        for obj in [self, *self.findChildren(QObject)]:
            for setter, value in getattr(obj, "_ui_captions", {}).items():
                getattr(obj, setter)(value.render())
        for combo in (self.editor_transport.mode,self.theme_selector, self.startup_selector, self.workshop_category, self.context_controls["dash"][1]):
            for index in range(combo.count()):
                key = combo.itemData(index, Qt.ItemDataRole.UserRole + 1)
                if key:
                    combo.setItemText(index, msg(key))
        for i in range(self.slide_strip.count()):
            self.slide_strip.item(i).setText(f"{msg('Slide')} {i+1}")
        for index in range(self.workspace_tabs.count()):
            key = self.workspace_tabs.tabData(index)
            if key == LIVE_TAB:
                title = self._project_manifest(self.active_project_path).get("name",self.active_project_path.name) if self.live_window and self.active_project_path else None
                self.workspace_tabs.setTabText(index,f"{msg('Launch Slide')} · {title}" if title else msg("Launch Slide"))
            elif key == "__home__":
                self.workspace_tabs.setTabText(index, msg("Home"))
            elif key in self._scratch_tab_states and key not in self._named_drafts:
                self.workspace_tabs.setTabText(index, msg("New slide"))
        self.refresh_layer_list()
        self.refresh_project_list()
        self.refresh_live_project_list()
        self.refresh_recent_activity()

    def update_video_shortcuts(self):
        enabled = self.pages.currentWidget() is self.live_page and bool(self.live_transport.player()) and self.settings.get("shortcuts_enabled",True)
        for shortcut in self.video_shortcuts:
            shortcut.setEnabled(enabled)

    def apply_shortcut_preference(self):
        enabled=bool(self.settings.get("shortcuts_enabled",True))
        for shortcut in [*getattr(self,"shortcuts",[]),*getattr(self,"take_shortcuts",[])]: shortcut.setEnabled(enabled)
        if hasattr(self,"video_shortcuts"):
            self.update_video_shortcuts()

    def eventFilter(self, watched, event):
        if event.type()==QEvent.Type.Resize and watched is getattr(self,"preview_panel",None):
            self.fit_dock_tools()
        if watched is getattr(self,"pages",None) and event.type()==QEvent.Type.Resize and hasattr(self,"loading_overlay"):
            self.loading_overlay.setGeometry(watched.rect())
        if (event.type() == QEvent.Type.MouseButtonPress
                and event.button() == Qt.MouseButton.LeftButton
                and hasattr(self, "create_page")
                and self.pages.currentWidget() is self.create_page
                and isinstance(watched, QWidget)
                and watched is not self.slide_canvas):
            # Mouse events can propagate from disabled spin arrows or combo popups.
            # Only a press directly on the unused workspace releases the selection.
            pos = event.globalPosition().toPoint()
            surface = self.create_page.childAt(self.create_page.mapFromGlobal(pos))
            if (watched in (self.preview_panel,self.create_page,self.studio_header)
                    and surface in (None,self.preview_panel,self.create_page,self.studio_header)
                    and QApplication.activePopupWidget() is None
                    and (self.slide_canvas.selected != -1 or self.slide_canvas.selection_group)):
                self.slide_canvas.release_selection()
        return super().eventFilter(watched, event)

    def open_startup_page(self):
        page=self.settings.get("startup_page","home")
        target={"home":self.home_page,"all_slides":self.projects_page,"live_control":self.live_project_picker_page}.get(page,self.home_page)
        if target is self.live_project_picker_page:
            self.open_live_control()
            return
        self.pages.setCurrentWidget(target)

    def save_settings(self):
        if hasattr(self,"theme_selector"):
            self.settings.update({
                "theme_mode":self.theme_selector.currentData(),
                "language":self.language_selector.currentData(),
                "ui_scale":int(self.scale_slider.value()),
                "startup_page":self.startup_selector.currentData(),
                "reopen_last_project":self.reopen_last_project_check.isChecked(),
                "animations_enabled":self.animations_check.isChecked(),
                "shortcuts_enabled":self.shortcuts_check.isChecked(),
                "confirm_before_delete":self.confirm_delete_check.isChecked(),
                "confirm_close_tab":bool(self.confirm_tab_close_action.isChecked()) if hasattr(self,"confirm_tab_close_action") else bool(self.settings.get("confirm_close_tab",True)),
            })
        self.settings.pop("default_slide_background",None)
        try:
            write_text_atomic(self.settings_file, json.dumps(self.settings,ensure_ascii=False,indent=2),encoding="utf-8")
            if hasattr(self,"settings_status"): set_caption(self.settings_status, 'setText', msg('Settings saved'))
        except OSError as error:
            set_caption(self.settings_status, 'setText', msg("{0}: {1}", msg("Could not save settings"), error))

    def on_theme_changed(self,_index):
        self.settings["theme_mode"]=self.theme_selector.currentData()
        self.apply_theme()
        self.save_settings()

    def on_language_changed(self,_index):
        if hasattr(self,"language_selector"): self.settings["language"]=self.language_selector.currentData()
        self.apply_language(); self.save_settings()

    def on_shortcuts_changed(self,enabled):
        self.settings["shortcuts_enabled"]=bool(enabled)
        self.apply_shortcut_preference(); self.save_settings()

    def on_animation_changed(self,_enabled):
        if not self.animations_check.isChecked():
            self.hide_menu_loading()
        self.save_settings()

    def build_settings_page(self):
        page,root = self.library_page("Settings")
        page.setStyleSheet(page.styleSheet()+"""
            QFrame#settingsCard {background:#222427;border:1px solid #393c40;border-radius:14px;}
            QWidget#presentationHome[sparkleLightTheme="true"] QFrame#settingsCard {background:white;border-color:#dbdcde;}
            QFrame#settingsCard QCheckBox,QFrame#settingsCard QLabel,QFrame#settingsCard QSlider {background:transparent;}
        """)
        def card(title_text):
            frame=QFrame(); frame.setObjectName("settingsCard"); layout=QVBoxLayout(frame); layout.setContentsMargins(20,14,20,14); layout.setSpacing(9)
            head=localized_widget(QLabel, title_text); head.setStyleSheet("font-size:14px; font-weight:700;"); layout.addWidget(head); return frame,layout
        def row(layout,label,combo):
            line=QHBoxLayout(); name=localized_widget(QLabel, label); name.setMinimumWidth(185); line.addWidget(name); line.addStretch(); combo.setMinimumWidth(215); combo.setMinimumHeight(34); line.addWidget(combo); layout.addLayout(line)
        c,l=card(msg('Appearance'))
        self.theme_selector=QComboBox()
        for label,value in [("Dark","dark"),("Light","light"),("Use device setting","system")]: add_choice(self.theme_selector, label, value)
        self.theme_selector.setCurrentIndex(max(0,self.theme_selector.findData(self.settings.get("theme_mode","light")))); row(l,msg('App theme'),self.theme_selector)
        self.language_selector = QComboBox()
        for code, name in LANGUAGE_NAMES.items():
            self.language_selector.addItem(name, code)
        self.language_selector.setCurrentIndex(max(0,self.language_selector.findData(self.settings.get("language","tr")))); row(l,msg('Language'),self.language_selector)
        scale_line=QHBoxLayout()
        scale_name=localized_widget(QLabel, msg('Interface size'))
        scale_name.setMinimumWidth(185)
        scale_line.addWidget(scale_name)
        self.scale_slider=QSlider(Qt.Orientation.Horizontal)
        self.scale_slider.setRange(50,100)
        self.scale_slider.setSingleStep(1)
        self.scale_slider.setPageStep(5)
        self.scale_slider.setValue(max(50,min(100,int(self.settings.get("ui_scale",100)))))
        self.scale_value_label=localized_widget(QLabel, f"{self.scale_slider.value()}%")
        scale_line.addWidget(self.scale_slider,1)
        scale_line.addWidget(self.scale_value_label)
        l.addLayout(scale_line)
        root.addWidget(c)
        c,l=card(msg('Startup')); self.startup_selector=QComboBox()
        for label,value in [("Home","home"),("All slides","all_slides"),("Launch Slide","live_control")]: add_choice(self.startup_selector, label, value)
        self.startup_selector.setCurrentIndex(max(0,self.startup_selector.findData(self.settings.get("startup_page","home")))); row(l,msg('Startup page'),self.startup_selector)
        self.reopen_last_project_check=localized_widget(QCheckBox, msg('Open last presentation at startup')); self.reopen_last_project_check.setChecked(bool(self.settings.get("reopen_last_project",True))); l.addWidget(self.reopen_last_project_check)
        hint=localized_widget(QLabel, msg('Reopen the most recently used presentation when Shine Up starts.')); hint.setStyleSheet("font-size:10px; color:#7e7f81;"); l.addWidget(hint); root.addWidget(c)
        c,l=card(msg('Behavior'))
        self.animations_check=localized_widget(QCheckBox, msg('Use animations')); self.animations_check.setChecked(bool(self.settings.get("animations_enabled",True)))
        self.shortcuts_check=localized_widget(QCheckBox, msg('Enable keyboard shortcuts')); self.shortcuts_check.setChecked(bool(self.settings.get("shortcuts_enabled",True)))
        self.confirm_delete_check=localized_widget(QCheckBox, msg('Confirm before deleting')); self.confirm_delete_check.setChecked(bool(self.settings.get("confirm_before_delete",True)))
        for check in (self.animations_check,self.shortcuts_check,self.confirm_delete_check): l.addWidget(check)
        root.addWidget(c); self.settings_status=localized_widget(QLabel, msg('Changes save automatically.')); self.settings_status.setStyleSheet("color:#7e7f81; font-size:10px;"); root.addWidget(self.settings_status); root.addStretch()
        self.theme_selector.currentIndexChanged.connect(self.on_theme_changed)
        self.language_selector.currentIndexChanged.connect(self.on_language_changed); self.scale_slider.valueChanged.connect(self.on_interface_scale_changed)
        self.startup_selector.currentIndexChanged.connect(self.save_settings); self.reopen_last_project_check.toggled.connect(self.save_settings)
        self.animations_check.toggled.connect(self.on_animation_changed); self.shortcuts_check.toggled.connect(self.on_shortcuts_changed); self.confirm_delete_check.toggled.connect(self.save_settings)
        return page

    def open_settings(self):
        self.pages.setCurrentWidget(self.settings_page)

    def build_media_page(self):
        page = QWidget()
        page.setObjectName("mediaPage")
        page.setStyleSheet("QWidget#mediaPage { background: #111214; color: #f0f1f3; }")
        root = QVBoxLayout(page)
        root.setContentsMargins(34, 28, 34, 28)
        root.setSpacing(15)
        header = QHBoxLayout()
        title = localized_widget(QLabel, msg('Media studio'))
        title.setStyleSheet("font-size: 15px; font-weight: 800; letter-spacing: 1px;")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.make_button(
            msg('Back to overview'), "secondary",
            lambda: self.pages.setCurrentWidget(self.home_page),
        ))
        root.addLayout(header)
        root.addWidget(localized_widget(QLabel, msg('Import and organize images. Add a selected image as a full-slide visual to an open presentation.')))

        self.media_list = QListWidget()
        self.media_list.setIconSize(QSize(100, 70))
        self.media_list.setStyleSheet(
            "QListWidget { background: #1d1e20; color: #f0f1f3; border: 1px solid #383b40; border-radius: 10px; }"
            "QListWidget::item { padding: 7px; }"
            "QListWidget::item:selected { background: #464749; }"
        )
        root.addWidget(self.media_list, 1)
        actions = QHBoxLayout()
        actions.addWidget(self.make_button(
            msg('Import media'), "secondary", self.import_media_files
        ))
        actions.addWidget(self.make_button(
            msg('Add as slide'), "primary", self.add_media_as_slide
        ))
        root.addLayout(actions)
        return page

    def open_media_studio(self):
        self.refresh_media_list()
        self.pages.setCurrentWidget(self.media_page)

    def refresh_media_list(self):
        self.media_list.clear()
        for path in sorted(MEDIA_DIR.iterdir(), key=lambda p: p.name.lower()):
            if not path.is_file() or path.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            pixmap = QPixmap(str(path))
            icon = QIcon(pixmap.scaled(
                100, 70, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )) if not pixmap.isNull() else QIcon()
            item = QListWidgetItem(icon, path.name)
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.media_list.addItem(item)

    def import_media_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, msg('Import media'), str(Path.home()),
            msg("{0} (*.png *.jpg *.jpeg *.jfif *.webp *.bmp)", msg("Images")),
        )
        added = 0
        for filename in files:
            source_path = Path(filename)
            try:
                destination = self.copy_unique_file(source_path, MEDIA_DIR)
                added += int(destination is not None)
            except OSError as error:
                QMessageBox.warning(self, msg('Import media'), f"{source_path.name}\n{error}")
        self.refresh_media_list()
        if added:
            QMessageBox.information(self, msg('Media studio'), msg("Images imported: {0}", added))

    def add_media_as_slide(self):
        item = self.media_list.currentItem()
        if item is None:
            QMessageBox.information(self, msg('Media studio'), msg('Select an image first.'))
            return
        if not self.active_project_path:
            QMessageBox.information(
                self, msg('Media studio'), msg('Open a presentation from All Slides first.')
            )
            return
        source_path = Path(item.data(Qt.ItemDataRole.UserRole))
        destination = self.copy_unique_file(source_path, self._project_slide_dir())
        if destination is not None:
            self.slides.append(destination)
            self.selected_index = len(self.slides) - 1
            self.save_active_project()
            self.refresh_slide_list()
            self.update_interface()
            QMessageBox.information(self, msg('Media studio'), msg('Image added as a slide.'))

    def copy_unique_file(self, source_path, directory):
        directory.mkdir(parents=True, exist_ok=True)
        destination = directory / source_path.name
        index = 2
        while destination.exists():
            destination = directory / f"{source_path.stem}_{index}{source_path.suffix}"
            index += 1
        shutil.copy2(source_path, destination)
        return destination

    def open_create_hub(self):
        self.animate_page_entry(self.create_hub_page)

    def build_create_hub_page(self):
        page = QWidget()
        page.setObjectName("createHubPage")
        root = QVBoxLayout(page)
        root.setContentsMargins(44, 34, 44, 36)
        root.setSpacing(20)

        header = QHBoxLayout()
        back = self.make_button(msg('Back'), "secondary", lambda: self.pages.setCurrentWidget(self.home_page))
        header.addWidget(back)
        header.addStretch()
        root.addLayout(header)

        title = localized_widget(QLabel, msg('What would you like to create?'))
        title.setObjectName("sectionTitle")
        title.setStyleSheet("font-size: 27px; font-weight: 800;")
        root.addWidget(title)
        description = localized_widget(QLabel, msg('Choose a starting point.'))
        description.setObjectName("mutedText")
        root.addWidget(description)
        root.addSpacing(10)

        choices = QHBoxLayout()
        choices.setSpacing(18)
        for title_text, body_text, action_text, callback, symbol in (
            (msg('New presentation'), msg('Start with an empty project for a new presentation.'), msg('Create presentation'), lambda: self.create_project(copy_current_slides=False), "▤"),
            (msg('New slide'), msg('Start with a blank slide and add your content.'), msg('Design slide'), self.start_blank_slide, "+"),
        ):
            card = QFrame()
            card.setObjectName("panel")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(26, 24, 26, 24)
            card_layout.setSpacing(15)
            icon = localized_widget(QLabel, symbol)
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon.setFixedSize(54, 54)
            icon.setStyleSheet("background:#35383e; color:#FFFFFF; border-radius:16px; font-size:25px; font-weight:800;")
            card_layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignLeft)
            name = localized_widget(QLabel, title_text)
            name.setStyleSheet("font-size:20px; font-weight:800;")
            card_layout.addWidget(name)
            description = localized_widget(QLabel, body_text)
            description.setWordWrap(True)
            description.setObjectName("mutedText")
            card_layout.addWidget(description)
            card_layout.addStretch(1)
            action = self.make_button(action_text, "primary", callback)
            action.setMinimumHeight(48)
            card_layout.addWidget(action)
            choices.addWidget(card, 1)
        root.addLayout(choices)
        root.addStretch(1)
        return page

    def library_page(self,title,with_rail=True):
        page = QWidget()
        page.setObjectName("presentationHome")
        page.setStyleSheet(self.home_page.styleSheet()+"""
            QListWidget#libraryRows {background:transparent;border:0;outline:0;}
            QListWidget#libraryRows::item {background:#202225;color:#e7e8ea;border:1px solid #393b40;border-radius:10px;padding:6px 16px;}
            QListWidget#libraryRows::item:selected {background:#414244;border-color:#929395;color:white;}
            QWidget#presentationHome[sparkleLightTheme="true"] QListWidget#libraryRows::item {background:white;color:#292a2c;border-color:#d7d8da;}
            QWidget#presentationHome[sparkleLightTheme="true"] QListWidget#libraryRows::item:selected {background:#e2e3e5;color:#2c2d2f;border-color:#8e8f91;}
        """)
        outer = QHBoxLayout(page)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        if with_rail:
            page.navigation_rail = self.library_rail(title)
            self.rail_stack.addWidget(page.navigation_rail)
        content = QWidget()
        content.setObjectName("homeContent")
        outer.addWidget(content,1)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32,24,32,28)
        layout.setSpacing(14)
        heading = localized_widget(QLabel,msg(title))
        heading.setObjectName("homeHeading")
        layout.addWidget(heading)
        return page,layout

    def build_bin_page(self):
        page,layout = self.library_page("Recycle bin")
        self.bin_list = ProjectRows()
        self.bin_list.setObjectName("libraryRows")
        self.bin_list.setSpacing(4)
        layout.addWidget(self.bin_list,1)
        self.bin_list.menuRequested.connect(self.bin_context_menu)
        self.bin_list.removeRequested.connect(self.delete_bin_selection)
        actions = QHBoxLayout()
        for title,fn in (("Restore project",self.restore_bin_selection),("Delete permanently",self.delete_bin_selection),
                         ("Empty recycle bin",self.empty_bin)):
            actions.addWidget(self.make_button(msg(title),"secondary",fn))
        layout.addLayout(actions)
        return page

    def trash_root(self):
        root = self.projects_dir.resolve()/".shineup-trash"
        if root.resolve()!=root:
            raise OSError(str(root))
        return root

    def bin_entries(self):
        root = self.trash_root()
        if not root.is_dir():
            return []
        return [entry for entry in sorted(root.iterdir(),reverse=True)
                if re.fullmatch(r"\d{20}-[0-9a-f]{32}",entry.name) and entry.resolve()==entry and entry.is_dir()]

    def bin_project(self,entry):
        if entry.parent!=self.trash_root() or entry.resolve()!=entry or not re.fullmatch(r"\d{20}-[0-9a-f]{32}",entry.name):
            raise OSError(str(entry))
        children = list(entry.iterdir())
        if len(children)!=1 or children[0].resolve()!=children[0] or not children[0].is_dir():
            raise OSError(str(entry))
        return children[0]

    def refresh_bin(self):
        self.bin_list.clear()
        for entry in self.bin_entries():
            try:
                folder = self.bin_project(entry)
            except OSError:
                continue
            title = self._project_manifest(folder).get("name",folder.name)
            stamp = datetime.strptime(entry.name[:20],"%Y%m%d%H%M%S%f")
            row = QListWidgetItem(f"{title}     ·     {stamp:%d.%m.%Y %H:%M}",self.bin_list)
            row.setSizeHint(QSize(0,52))
            row.setData(Qt.UserRole,str(entry))

    def open_bin(self):
        self.refresh_bin()
        self.pages.setCurrentWidget(self.bin_page)

    def bin_context_menu(self,point):
        item = self.bin_list.itemAt(point)
        if not item:
            return
        self.bin_list.setCurrentItem(item)
        menu = presentation_menu(self.bin_list)
        menu.addAction(msg("Restore project"),lambda:QTimer.singleShot(0,self.restore_bin_selection))
        menu.addAction(msg("Delete permanently"),lambda:QTimer.singleShot(0,self.delete_bin_selection))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(self.bin_list.viewport().mapToGlobal(point))

    def confirm_library_action(self,question,action):
        dialog = QMessageBox(QMessageBox.Question,msg("Shine Up"),question,QMessageBox.Yes|QMessageBox.Cancel,self)
        dialog.setDefaultButton(QMessageBox.Cancel)
        def finished(result):
            if result==QMessageBox.Yes:
                try:
                    action()
                except OSError as error:
                    QMessageBox.warning(self,msg("Shine Up"),str(error))
            dialog.deleteLater()
        dialog.finished.connect(finished)
        dialog.open()

    def restore_bin_selection(self):
        row = self.bin_list.currentItem()
        if not row: return
        entry = Path(row.data(Qt.UserRole))
        try:
            folder = self.bin_project(entry)
            target = self.projects_dir.resolve()/folder.name
            if target.exists():
                raise OSError(msg("A project with this name already exists."))
            folder.rename(target)
            entry.rmdir()
        except OSError as error:
            QMessageBox.warning(self,msg("Restore project"),str(error))
        self.refresh_bin()
        self.refresh_project_list()
        self.refresh_recent_activity()
        self.refresh_live_project_list()

    def purge_entries(self,entries):
        try:
            for entry in entries:
                self.bin_project(entry)
                shutil.rmtree(entry)
        finally:
            self.refresh_bin()

    def delete_bin_selection(self):
        row = self.bin_list.currentItem()
        if row:
            entry = Path(row.data(Qt.UserRole))
            self.confirm_library_action(msg("Permanently delete “{0}”?",self.bin_project(entry).name),
                                        lambda:self.purge_entries([entry]))

    def empty_bin(self):
        entries = [Path(self.bin_list.item(i).data(Qt.UserRole)) for i in range(self.bin_list.count())]
        if entries:
            self.confirm_library_action(msg("Permanently delete all {0} projects?",len(entries)),lambda:self.purge_entries(entries))

    def build_projects_page(self):
        page,root = self.library_page("All presentations")
        heading = root.takeAt(0).widget()
        bar = QHBoxLayout()
        bar.addWidget(heading)
        bar.addStretch()
        more = QToolButton()
        more.setObjectName("projectOptions")
        more.setText("•••")
        more.setFixedSize(38,30)
        set_caption(more, "setAccessibleName", msg("Workspace options"))
        set_caption(more, "setToolTip", msg("Workspace options"))
        more.setPopupMode(QToolButton.InstantPopup)
        bar.addWidget(more)
        root.addLayout(bar)
        self.project_active_label = localized_widget(QLabel, msg("No project open"))
        self.project_active_label.setObjectName("recentTime")
        root.addWidget(self.project_active_label)
        page.setStyleSheet(page.styleSheet() + """
            QToolButton#projectOptions {background:transparent;color:#c6cad2;border:1px solid #43464d;border-radius:6px;}
            QToolButton#projectOptions:hover {border-color:#858992;}
            QToolButton#projectOptions::menu-indicator {image:none;width:0;}
            QWidget#presentationHome[sparkleLightTheme="true"] QToolButton#projectOptions {color:#343941;border-color:#c8cbd1;}
            QLabel#homeHeading {font-size:21px;font-weight:650;}
        """)

        self.project_list = ProjectRows()
        self.project_list.setObjectName("libraryRows")
        self.project_list.setSpacing(4)
        self.project_list.setMinimumHeight(240)
        self.project_list.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.project_list.itemDoubleClicked.connect(self.open_project_item)
        self.project_list.menuRequested.connect(self.project_context_menu)
        self.project_list.removeRequested.connect(self.confirm_project_removal)
        root.addWidget(self.project_list, 1)

        menu = presentation_menu(more)
        more.setMenu(menu)
        menu_caption(menu,"addAction",msg("New project")).triggered.connect(lambda: self.create_project(copy_current_slides=False))
        menu_caption(menu,"addAction",msg("Save current")).triggered.connect(self.save_project_from_page)
        menu.addSeparator()
        self.add_project_actions(menu)
        return page

    def add_project_actions(self, menu):
        entries = (("Open selected presentation",self.open_selected_project),
                   ("Open in live control",self.open_selected_project_from_all_slides_in_live_control),
                   ("Delete",self.confirm_project_removal))
        actions = []
        for title, callback in entries:
            action = menu_caption(menu,"addAction",msg(title))
            action.triggered.connect(lambda checked=False, fn=callback: QTimer.singleShot(0,fn))
            actions.append(action)
        def update_selection():
            for action in actions:
                action.setEnabled(self.project_list.currentItem() is not None)
        menu.aboutToShow.connect(update_selection)

    def project_context_menu(self,point):
        item = self.project_list.itemAt(point)
        if not item:
            return
        self.project_list.setCurrentItem(item)
        menu = presentation_menu(self.project_list)
        self.add_project_actions(menu)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(self.project_list.viewport().mapToGlobal(point))

    def confirm_project_removal(self):
        item = self.project_list.currentItem()
        if not item:
            return
        folder = Path(item.data(Qt.UserRole))
        title = self._project_manifest(folder).get("name",folder.name)
        self.confirm_library_action(msg("Move “{0}” to the Shine Up recycle bin?",title),lambda:self.trash_project(folder))

    def trash_project(self,folder):
        base = self.projects_dir.resolve()
        if folder.absolute()!=folder.resolve():
            raise OSError(str(folder))
        folder = folder.resolve()
        if folder.parent!=base or not (folder/"project.json").is_file():
            raise OSError(msg("Select a project to open."))
        trash = self.trash_root()
        trash.mkdir(exist_ok=True)
        entry = trash/(datetime.now().strftime("%Y%m%d%H%M%S%f")+"-"+uuid.uuid4().hex)
        entry.mkdir()
        try:
            folder.rename(entry/folder.name)
        except OSError:
            entry.rmdir()
            raise
        row = self.project_list.currentItem()
        animating = (row and Path(row.data(Qt.UserRole)).resolve()==folder and self.project_list.isVisible()
                     and self.settings.get("animations_enabled",True) and self.project_list.animate_removal(row))
        key = str(folder.resolve())
        index = self._project_tab_index(folder)
        if index>=0:
            self.workspace_tabs.removeTab(index)
        self._project_tab_states.pop(key,None)
        self._closed_project_tabs[:] = [entry for entry in self._closed_project_tabs if entry[0]!=key]
        if self.active_project_path and self.active_project_path.resolve()==folder.resolve():
            self.active_project_path = None
            self.slides = []
            self.output_index = -1
            self.output_path = None
            self.projector_timer.stop()
            self.projector.hide()
            self.refresh_slide_list()
            self.update_interface()
        self.home_recent = [n for n in self.home_recent if n!=folder.name]
        self.pinned_projects = [n for n in self.pinned_projects if n!=folder.name]
        self.last_pages.pop(folder.name,None)
        self.home_names.pop(folder,None)
        self.save_home_preferences()
        if not animating:
            self.refresh_project_list()
        else:
            name = self.active_project_path.name if self.active_project_path else None
            set_caption(self.project_active_label,"setText",msg("Active project: {0}",name) if name else msg("No project open"))
        self.refresh_live_project_list()
        self.refresh_recent_activity()

    def open_projects(self):
        self.refresh_project_list()
        self.pages.setCurrentWidget(self.projects_page)

    def refresh_project_list(self):
        self.project_list.clear()
        folders = sorted(
            (p for p in self.projects_dir.iterdir()
             if p.is_dir() and (p / "project.json").is_file()),
            key=lambda p: p.name.lower(),
        )
        active_name = self.active_project_path.name if self.active_project_path else None
        for folder in folders:
            manifest = self._project_manifest(folder)
            count = len(manifest.get("slides", []))
            prefix = "●  " if folder.name == active_name else "    "
            item = QListWidgetItem(
                f"{prefix}{manifest.get('name', folder.name)}    ·    {msg('Slides: {0}', count)}"
            )
            item.setData(Qt.ItemDataRole.UserRole, str(folder))
            item.setSizeHint(QSize(0,52))
            self.project_list.addItem(item)
            if folder.name == active_name:
                self.project_list.setCurrentItem(item)
        set_caption(self.project_active_label, 'setText', 
            msg("Active project: {0}", active_name) if active_name else msg('No project open')
        )

    def create_project(self, copy_current_slides=True):
        name, accepted = QInputDialog.getText(
            self, msg('New project'), msg('Project name')
        )
        if not accepted:
            return
        name = re.sub(r'[<>:"/\|?*]+', "-", name.strip()).strip(" .-")
        if not name:
            QMessageBox.warning(self, msg('Project name'), msg('Enter a project name.'))
            return

        folder = self.projects_dir / name
        suffix = 2
        while folder.exists():
            folder = self.projects_dir / f"{name}_{suffix}"
            suffix += 1
        slide_dir = folder / "slides"
        slide_dir.mkdir(parents=True)

        copied = []
        excluded = {
            "shineuplogo.png", "s.png", "sparkle.jpeg", "s-before-sphere.png",
            "s-before-edge-clean.png", "s-white-background.png",
        }
        try:
            for source in (self.slides if copy_current_slides else []):
                if not source.is_file() or source.name.lower() in excluded:
                    continue
                target = slide_dir / source.name
                number = 2
                while target.exists():
                    target = slide_dir / f"{source.stem}_{number}{source.suffix}"
                    number += 1
                shutil.copy2(source, target)
                copied.append(target)
            self.active_project_path = folder
            self.slides = copied
            self.selected_index = 0
            self.output_index = -1
            self.output_path = None
            self.held = False
            self.is_black = False
            write_text_atomic(folder / "project.json",
                json.dumps({"name": name, "slides": [p.name for p in copied]},
                           ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.save_active_project()
            self.refresh_project_list()
            self.refresh_slide_list()
            self.update_interface()
            self.slide_canvas.items.clear()
            self.slide_canvas.selected = -1
            self.slide_canvas.background = QColor(self.settings_default_color)
            self.slide_canvas.update()
            self.ensure_project_tab(folder, select=True)
            self._apply_project_tab_state(folder)
            self.animate_page_entry(self.create_page)
        except OSError as error:
            QMessageBox.critical(self, msg('Project creation error'), str(error))

    def open_project_item(self, item):
        if item is not None:
            self.open_project(Path(item.data(Qt.ItemDataRole.UserRole)))

    def open_selected_project(self):
        item = self.project_list.currentItem()
        if item is None:
            QMessageBox.information(self, msg('Open project'), msg('Select a project first.'))
            return
        self.open_project(Path(item.data(Qt.ItemDataRole.UserRole)))

    def open_project(self, folder, destination="create", _from_tab=False, _animate=True, screens=None):
        try:
            folder = Path(folder).resolve()
            if destination == "live" and not _from_tab and self.live_window:
                self.select_live_tab()
            if destination == "live" and not self.live_window:
                return self.launch_live_presentation(folder, screens)
            if destination != "live" and not _from_tab:
                for window in QApplication.topLevelWidgets():
                    if isinstance(window, StageOne) and window is not self and window.isVisible():
                        owner_index = window._project_tab_index(folder)
                        if owner_index >= 0:
                            window.workspace_tabs.setCurrentIndex(owner_index)
                            if window.isMinimized():
                                window.showNormal()
                            window.raise_()
                            window.activateWindow()
                            return
                existing_tab = self._project_tab_index(folder)
                if existing_tab >= 0:
                    self.workspace_tabs.setCurrentIndex(existing_tab)
                    return
            if not _from_tab:
                self._save_active_project_tab_state()
            if folder.parent != self.projects_dir.resolve():
                raise ValueError(msg("Select a folder inside Projects."))
            if _animate:
                self.show_menu_loading("Opening presentation")
                self.loading_checkpoint()
            manifest = self._project_manifest(folder)
            slide_dir = folder / "slides"
            slide_dir.mkdir(parents=True, exist_ok=True)
            entries = manifest.get("slides", [])
            if entries or "design_pages" in manifest:
                slides = [
                    slide_dir / Path(entry).name for entry in entries
                    if isinstance(entry, str) and Path(entry).name == entry
                    and (slide_dir / entry).is_file()
                ]
            else:
                slides = sorted(
                    (p for p in slide_dir.iterdir()
                     if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS),
                    key=lambda p: p.name.lower(),
                )
            self.active_project_path = folder
            self.slides = slides
            self.selected_index = 0
            self.output_index = -1
            self.output_path = None
            self.held = False
            self.is_black = False
            self.projector.hide()
            self.projector.set_image(None)
            self.current_view.set_image(None)
            self.next_view.set_image(None)
            self.save_active_project()
            self.refresh_project_list()
            self.refresh_slide_list()
            self.update_interface()
            if not _from_tab and destination != "live":
                self.ensure_project_tab(folder, select=True)
            self.loading_checkpoint()
            self._apply_project_tab_state(folder)
            self.loading_checkpoint()
            self.remember_home_project(folder)
            if _animate:
                if destination == "live":
                    if _from_tab:
                        self.animate_page_entry(self.live_page)
                    else:
                        self.enter_live_control(screens)
                else:
                    self.animate_page_entry(self.create_page)
        except (OSError, ValueError) as error:
            self.hide_menu_loading()
            QMessageBox.critical(self, msg('Project open error'), str(error))
        finally:
            if _animate:
                self.hide_menu_loading()

    def save_design_project(self):
        recovery_key = str(self._active_workspace_tab_data)
        self.slide_canvas.finish_inline_edit()
        folder = self.active_project_path
        new = folder is None
        if new:
            name, ok = QInputDialog.getText(self, msg("Save project"), msg("Project name"))
            if not ok or not name.strip():
                return False
            safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", name.strip()).strip(". ") or "Project"
            folder = self.projects_dir / safe
            count = 2
            while folder.exists():
                folder = self.projects_dir / f"{safe}_{count}"
                count += 1
        try:
            (folder / "slides").mkdir(parents=True, exist_ok=True)
            manifest = self._project_manifest(folder)
            from PySide6.QtCore import QSaveFile, QIODevice, QBuffer
            pages = self.capture_design_page()
            designs, filenames, stored = [], [], {}
            stored_playlist = deepcopy(self.project_playlist)
            for entry in stored_playlist:
                wrapper = {"music":entry}
                self.store_page_music(wrapper,folder,stored)
                entry["path"] = wrapper["music"]["path"]
            for number,page in enumerate(pages,1):
                page.setdefault("cue_id",uuid.uuid4().hex)
                designs.append({"skipped":page.get("skipped",False),**deepcopy(self.page_metadata(page)),"background":page["background"].name(),"background_image":page.get("background_image",""),"items":[
                    {key:(v.name(QColor.NameFormat.HexArgb) if isinstance(v,QColor) else v)
                     for key,v in item.items()} for item in page["items"]]})
                designs[-1].pop("music",None)
                designs[-1].pop("playlist",None)
                self.store_page_music(designs[-1],folder,stored)
                self.store_motion_paths(designs[-1],folder,stored)
                buffer = QBuffer()
                buffer.open(QIODevice.OpenModeFlag.WriteOnly)
                if not self.render_design_page(page,1920,1080).save(buffer,"PNG"):
                    raise OSError("PNG")
                data = bytes(buffer.data())
                filename = f"slide-{number}-{hashlib.sha256(data).hexdigest()[:20]}.png"
                target = folder / "slides" / filename
                if not target.exists():
                    output = QSaveFile(str(target))
                    if not output.open(QIODevice.OpenModeFlag.WriteOnly) or output.write(data)!=len(data) or not output.commit():
                        raise OSError(output.errorString())
                filenames.append(filename)
            old = manifest.get("design_files",[])
            extra = [name for name in manifest.get("slides",[]) if name not in old] if "design" in manifest else []
            playback = [name for name,page in zip(filenames,pages) if not page.get("skipped")]
            manifest["edited_at"] = time.time()
            manifest.update(design=designs[0],design_pages=designs,design_files=filenames,
                            slides=playback+extra,presentation_playlist=stored_playlist)
            manifest.setdefault("name", folder.name)
            from PySide6.QtCore import QSaveFile, QIODevice
            out = QSaveFile(str(folder / "project.json"))
            data = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
            if not out.open(QIODevice.OpenModeFlag.WriteOnly) or out.write(data)!=len(data) or not out.commit():
                raise OSError(out.errorString())
            self.project_playlist = stored_playlist
            for page,design in zip(pages,designs):
                page.pop("music",None)
                page.pop("playlist",None)
                for field in ("music","playlist","slide_audio","versions"):
                    if field in design: page[field] = design[field]
            if new:
                old_key = self._active_workspace_tab_data
                index = self.workspace_tabs.currentIndex()
                self.active_project_path = folder
                self.workspace_tabs.setTabText(index, folder.name)
                self.workspace_tabs.setTabData(index, str(folder.resolve()))
                self._active_workspace_tab_data = str(folder.resolve())
                self._scratch_tab_states.pop(old_key, None)
            self.remember_design_page()
            self.remember_home_project(folder)
            self.slides = [folder/"slides"/name for name in manifest["slides"]]
            self.remove_stale_slide_images(folder, set(manifest["slides"]) | set(filenames))
            self.selected_index = min(sum(not p.get("skipped") for p in pages[:self.design_index]),max(0,len(self.slides)-1))
            self.refresh_slide_list()
            self.update_interface()
            self._save_active_project_tab_state()
            self.refresh_project_list()
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, msg("Save error"), str(error))
            return False
        self.project_save_button.setIcon(studio_action_icon("check", "#b9e6c9"))
        saved_key = str(self._active_workspace_tab_data)
        if recovery_key != saved_key:
            self.saved_signatures.pop(recovery_key, None)
        self._record_saved_signature(saved_key, force=True)
        self.discard_recovery_copy(recovery_key)
        self.discard_recovery_copy(saved_key)
        self.save_feedback_timer.start(1000)
        StudioCue.play(self.project_save_button,"save",self.project_save_button.rect())
        return True

    def remove_stale_slide_images(self, folder, keep):
        """Delete generated slide PNGs that the saved manifest no longer lists."""
        in_use = set()
        for window in QApplication.topLevelWidgets():
            if not isinstance(window, StageOne):
                continue
            states = [state for key, state in window._project_tab_states.items()
                      if window is not self or key != str(folder.resolve())]
            states.append(window._live_tab_state or {})
            if window is not self:
                states.append({"slides": window.slides})
            for state in states:
                in_use.update(str(Path(p).resolve()) for p in state.get("slides", []))
        for path in (folder / "slides").glob("slide-*.png"):
            if (path.name in keep or not re.fullmatch(r"slide-\d+-[0-9a-f]{20}\.png", path.name)
                    or str(path.resolve()) in in_use):
                continue
            try:
                path.unlink()
            except OSError:
                pass

    def save_project_from_page(self):
        if self.pages.currentWidget() is self.create_page:
            self.save_design_project()
            return
        if not self.active_project_path:
            QMessageBox.information(
                self, msg('Save project'), msg('Create or open a project first.')
            )
            return
        self.save_active_project()
        self.refresh_project_list()
        QMessageBox.information(self, msg('Save project'), msg('Project saved.'))

    def toggle_rail_files(self, view):
        if not view.isHidden():
            view.hide()
            return
        self.resize_library_rail(max(214, self.rail_stack.width()))
        view.clear()
        for folder in sorted(self.projects_dir.iterdir(), key=lambda path: path.name.casefold()):
            if (folder / "project.json").is_file():
                title = self._project_manifest(folder).get("name") or folder.name
                row = QListWidgetItem(self.style().standardIcon(QStyle.SP_FileIcon), title)
                row.setToolTip(title)
                row.setData(Qt.UserRole, str(folder))
                view.addItem(row)
        if not view.count():
            row = QListWidgetItem(str(msg("No saved presentations")))
            row.setFlags(Qt.NoItemFlags)
            view.addItem(row)
        # Fit the list to its rows so a short list leaves no empty block below it.
        view.ensurePolished()
        rows = sum(view.sizeHintForRow(i) for i in range(view.count()))
        view.setFixedHeight(min(190, rows + 2 * view.frameWidth() + 2))
        view.setVisible(True)

    def resize_library_rail(self, width):
        width = max(58, min(width, 300, max(58, self.width() // 3)))
        self.rail_stack.setFixedWidth(width)
        if width < 140:
            for view in self.rail_stack.findChildren(QListWidget,"railFiles"):
                view.hide()
        for caption in self.rail_stack.findChildren(QLabel, "railCaption"):
            caption.setVisible(width >= 140)

    def library_rail(self,active):
        rail = QFrame()
        rail.setObjectName("homeRail")
        shell = QHBoxLayout(rail)
        shell.setContentsMargins(0,0,0,0)
        shell.setSpacing(0)
        side = QVBoxLayout()
        shell.addLayout(side, 1)
        grip = LibraryGrip(rail)
        grip.setStyleSheet("background:transparent;border:none;")
        grip.resized.connect(self.resize_library_rail)
        shell.addWidget(grip)
        side.setContentsMargins(5,12,1,12)
        side.setSpacing(6)
        links = [
            ("Home",0xe80f,self.open_workspace_home),
            ("All presentations",0xe8fd,self.open_projects),
            ("Launch Slide",0xe768,self.open_live_control),
            ("Files",0xe8b7,None),
            ("Recycle bin",0xe74d,self.open_bin),
            ("Settings",0xe713,self.open_settings),
        ]
        for label, symbol, action in links:
            if label == "Recycle bin":
                side.addStretch()
            button = QPushButton()
            row = QHBoxLayout(button)
            row.setContentsMargins(0,0,0,0)
            row.setSpacing(3)
            glyph = QLabel(chr(symbol))
            glyph.setStyleSheet('font:19px "Segoe MDL2 Assets";')
            glyph.setAlignment(Qt.AlignCenter)
            glyph.setFixedWidth(40)
            row.addWidget(glyph)
            caption = localized_widget(QLabel, msg(label))
            caption.setObjectName("railCaption")
            caption.setStyleSheet('font:13px "Segoe UI";')
            row.addWidget(caption,1)
            caption.hide()
            for child in (glyph, caption):
                child.setAttribute(Qt.WA_TransparentForMouseEvents)
            button.setObjectName("homeActive" if active==label else "homeNav")
            set_caption(button, "setToolTip", msg(label))
            set_caption(button, "setAccessibleName", msg(label))
            button.setFixedHeight(40)
            button.setCursor(Qt.PointingHandCursor)
            side.addWidget(button)
            if label == "Files":
                files = QListWidget()
                files.setObjectName("railFiles")
                files.setFrameShape(QFrame.NoFrame)
                files.setMaximumHeight(190)
                files.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
                files.setTextElideMode(Qt.ElideRight)
                files.setIconSize(QSize(16,16))
                set_caption(files,"setAccessibleName",msg("Files"))
                files.setStyleSheet("""
                    QListWidget {background:transparent;border:0;outline:0;font:12px "Segoe UI";margin-left:10px;}
                    QListWidget::item {padding:5px 6px;border-radius:5px;}
                    QListWidget::item:hover,QListWidget::item:selected {background:rgba(128,128,140,48);}
                """)
                side.addWidget(files)
                files.hide()
                def open_file(item):
                    path = item.data(Qt.UserRole)
                    if path:
                        self.open_project(Path(path))
                files.itemActivated.connect(open_file)
                button.clicked.connect(lambda checked=False, view=files: self.toggle_rail_files(view))
            else:
                button.clicked.connect(action)
        for light, base, edge, text, hover in (
            (False, "#191a1d", "#303236", "#e2e8ee", "#292b30"),
            (True, "#f7f8f9", "#d9dce0", "#272b30", "#e6e8eb"),
        ):
            scope = 'QFrame#homeRail[sparkleLightTheme="%s"]' % str(light).lower()
            rail.setStyleSheet(rail.styleSheet() + f"""
                {scope} {{background:{base};border:1px solid {edge};border-radius:10px;}}
                {scope} QLabel {{background:transparent;color:{text};}}
                {scope} QLabel#homeBrand {{font-size:21px;font-weight:650;}}
                {scope} QPushButton {{text-align:center;font-family:"Segoe MDL2 Assets";font-size:19px;padding:0;border:1px solid transparent;border-radius:8px;background:transparent;color:{text};}}
                {scope} QPushButton:hover {{background:{hover};}}
                {scope} QPushButton#homeActive {{background:transparent;border:1px solid transparent;}}
                {scope} QPushButton#homePrimary {{background:rgb(100,76,136);color:rgb(242,242,246);text-align:center;font-weight:650;}}
                {scope} QPushButton#homePrimary:hover {{background:rgb(113,85,151);}}
                {scope} QPushButton:focus {{border:1px solid transparent;}}
                {scope} QPushButton#homeActive:hover {{background:{hover};}}
                {scope} QPushButton:pressed, {scope} QPushButton#homeActive:pressed {{background:{edge};border:1px solid transparent;}}
            """)
        return rail

    def build_home_page(self):
        page = QWidget()
        page.setObjectName("presentationHome")
        outer = QHBoxLayout(page)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        page.setProperty("homeLanding", True)
        rail = self.library_rail("Home")
        page.navigation_rail = rail
        self.rail_stack.addWidget(rail)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("homeContent")
        main = QVBoxLayout(content)
        main.setContentsMargins(36,20,36,32)
        main.setSpacing(14)
        body = QVBoxLayout()
        body.setContentsMargins(0,0,0,0)
        body.setSpacing(0)
        self.home_search = self.header_search.field
        commands = [("Create presentation", self.start_blank_slide), ("All presentations", self.open_projects),
                    ("Launch Slide", self.open_live_control), ("Settings", self.open_settings)]
        self.chrome_options = []
        chrome_layout = self.menu_button.parentWidget().layout()
        for key, glyph in (("Workspace options", "⋯"), ("Local profile", "♙")):
            button = QToolButton()
            button.setObjectName("dashboardIcon")
            button.setFixedSize(38,38)
            button.setText(glyph)
            if key == "Local profile":
                from PySide6.QtCore import QDir
                local_name = Path(QDir.homePath()).name
                button.setText(local_name[:1].upper() or "○")
            set_caption(button, "setToolTip", msg(key))
            set_caption(button, "setAccessibleName", msg(key))
            menu = presentation_menu(button)
            if key == "Local profile":
                menu.addSection(local_name)
                entries = [("Settings", self.open_settings)]
            else:
                entries = commands
            for label, callback in entries:
                menu_caption(menu, "addAction", msg(label)).triggered.connect(callback)
            button.setMenu(menu)
            button.setPopupMode(QToolButton.InstantPopup)
            chrome_layout.insertWidget(chrome_layout.indexOf(self.project_save_button), button)
            self.chrome_options.append(button)
        suggestions = QFrame()
        choices = QHBoxLayout(suggestions)
        choices.setContentsMargins(36,5,16,5)
        buttons = []
        def run_command(callback):
            self.home_search.clear()
            callback()
        for label, callback in commands:
            item = localized_widget(QPushButton, msg(label))
            item.clicked.connect(lambda checked=False, action=callback: run_command(action))
            choices.addWidget(item)
            buttons.append(item)
        choices.addStretch()

        suggestions.hide()
        def update_search(value):
            command = value.startswith("/")
            suggestions.setVisible(command)
            for item in buttons:
                item.setVisible(command and value[1:].strip().casefold() in item.text().casefold())
            self.refresh_recent_activity()
        def submit_search():
            if self.home_search.text().startswith("/"):
                for item in buttons:
                    if not item.isHidden():
                        item.click()
                        break
            else:
                self.open_first_search_result()
        self.home_search.textChanged.connect(update_search)
        self.home_search.returnPressed.connect(submit_search)
        shortcut = QShortcut(QKeySequence("Ctrl+K"), page)
        shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        shortcut.activated.connect(self.home_search.setFocus)
        group = QWidget()
        group.setObjectName("homeRecentGrid")
        group.setMaximumWidth(690)
        centered = QHBoxLayout()
        centered.addStretch()
        centered.addWidget(group, 8)
        centered.addStretch()
        main.addStretch()
        main.addLayout(centered)
        main.addStretch()
        main = QVBoxLayout(group)
        main.setContentsMargins(0,0,0,0)
        main.setSpacing(10)
        recent_header = QWidget()
        self.home_recent_header = recent_header
        section = QHBoxLayout(recent_header)
        section.setContentsMargins(0, 0, 0, 0)
        recent_title = localized_widget(QLabel,msg("Recent presentations"))
        self.home_list_title = recent_title
        recent_title.setObjectName("homeSection")
        section.addWidget(recent_title)
        section.addStretch()
        open_button = self.make_button(msg("Open presentation"), "homeBrowse", self.open_projects)
        open_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        section.addWidget(open_button)
        main.addSpacing(12)
        main.addWidget(recent_header)
        self.recent_empty_title = localized_widget(QLabel,msg("Saved presentations appear here."))
        self.recent_empty_title.setMinimumHeight(100)
        self.recent_empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main.addWidget(self.recent_empty_title)

        # Branded first-run state with shortcuts to common presentation actions.
        self.home_empty_state = QFrame()
        self.home_empty_state.setObjectName("homeEmptyState")
        empty_column = QVBoxLayout(self.home_empty_state)
        empty_column.setContentsMargins(24, 25, 24, 24)
        empty_column.setSpacing(8)
        empty_column.addStretch(1)
        mark = QLabel()
        mark.setObjectName("homeEmptyMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo = brand_logo()
        if not logo.isNull():
            mark.setPixmap(logo.scaled(68, 68, Qt.AspectRatioMode.KeepAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation))
        empty_column.addWidget(mark)
        welcome = localized_widget(QLabel, msg("Create presentation"))
        welcome.setObjectName("homeEmptyTitle")
        welcome.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_column.addWidget(welcome)
        welcome_note = localized_widget(QLabel, msg("Start with a blank slide and add your content."))
        welcome_note.setObjectName("homeEmptyNote")
        welcome_note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        welcome_note.setWordWrap(True)
        empty_column.addWidget(welcome_note)
        empty_column.addSpacing(14)
        quick_actions = QVBoxLayout()
        quick_actions.setContentsMargins(0, 0, 0, 0)
        quick_actions.setSpacing(4)
        for label, glyph, shortcut_text, callback in (
            ("Create presentation", "✦", "Ctrl + N", self.open_create_hub),
            ("Open presentation", "▱", "Ctrl + O", self.open_projects),
            ("Search presentations", "⌕", "Ctrl + K", self.home_search.setFocus),
        ):
            action = QPushButton()
            action.setObjectName("homeQuickAction")
            action.setCursor(Qt.CursorShape.PointingHandCursor)
            action.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            action_row = QHBoxLayout(action)
            action_row.setContentsMargins(12, 5, 10, 5)
            action_row.setSpacing(10)
            symbol = QLabel(glyph)
            symbol.setObjectName("homeQuickSymbol")
            symbol.setFixedWidth(22)
            caption = localized_widget(QLabel, msg(label))
            caption.setObjectName("homeQuickCaption")
            action_row.addWidget(symbol)
            action_row.addWidget(caption, 1)
            key = QLabel(shortcut_text)
            key.setObjectName("homeQuickKey")
            action_row.addWidget(key)
            action.clicked.connect(lambda checked=False, fn=callback: fn())
            quick_actions.addWidget(action)
        empty_column.addLayout(quick_actions)
        empty_column.addStretch(1)
        main.addWidget(self.home_empty_state)
        self.recent_rows_container = DashboardGrid(305,3)
        self.recent_rows_container.setObjectName("homeRecentGrid")
        main.addWidget(self.recent_rows_container)
        scroll.setWidget(content)
        body.addWidget(suggestions)
        body.addWidget(scroll,1)
        outer.addLayout(body,1)
        page.setStyleSheet("""
            QFrame#shineAskBox {background:rgb(48,39,55);border:1px solid rgb(124,91,140);border-radius:20px;}
            QLabel#shineAskMark {color:rgb(211,164,235);background:transparent;font-size:20px;}
            QLineEdit#shineAskInput {background:transparent;color:rgb(246,235,250);border:0;padding:0;font-size:14px;}
            QToolButton#shineAskSend {background:rgb(123,76,147);color:white;border:0;border-radius:15px;font-size:17px;}
            QToolButton#shineAskSend:hover {background:rgb(148,91,172);}
            QToolButton#shineAskSend:disabled {background:rgb(86,68,95);color:rgb(200,181,208);}
            QWidget#presentationHome[sparkleLightTheme="true"] QFrame#shineAskBox {background:rgb(249,244,252);border-color:rgb(200,176,212);}
            QWidget#presentationHome[sparkleLightTheme="true"] QLineEdit#shineAskInput {color:rgb(67,44,77);}
            QWidget#presentationHome[sparkleLightTheme="true"] QLabel#shineAskMark {color:rgb(133,76,154);}
            QLineEdit#presentationSearchInput {background:transparent;border:0;padding:0;color:#f7edf9;font-size:15px;selection-background-color:#795191;}
            QWidget#presentationHome[sparkleLightTheme="true"] QLineEdit#presentationSearchInput {color:rgb(61,38,71);}
            QWidget#homeContent { background:#121214; }
            QFrame#homeRail { background:#1c1c27; border-right:1px solid #343440; }
            QWidget#homeRecentGrid, QWidget#presentationHome QLabel { background:transparent; }
            QLabel#homeBrand {font-size:22px;font-weight:700;}
            QLabel#homeHeading {font-size:30px;font-weight:750;}
            QLabel#homeSection {font-size:19px;font-weight:650;}
            QPushButton#homeNav,QPushButton#homeActive {text-align:left;padding:5px 8px;border:1px solid #504259;border-radius:10px;background:#302936;color:#f0e9f4;font-weight:600;}
            QPushButton#homeActive,QPushButton#homeNav:hover,QPushButton#homeNav:focus {background:#493751;border-color:#ae82be;color:white;}
            QWidget#presentationHome[sparkleLightTheme="true"] QPushButton#homeNav {background:#f6f1f8;border-color:#d9cce0;color:#37283f;}
            QWidget#presentationHome[sparkleLightTheme="true"] QPushButton#homeNav:hover,
            QWidget#presentationHome[sparkleLightTheme="true"] QPushButton#homeActive {background:#e9dcef;border-color:#9873aa;color:#34233e;}
            QPushButton#homePrimary {background:rgb(130,52,85);color:white;font-weight:650;border:0;border-radius:8px;padding:0 16px;}
            QPushButton#homePrimary:hover {background:rgb(156,66,105);}
            QFrame#recentActivityPreview {background:#242530;border:1px solid #454451;border-radius:10px;}
            QFrame#recentActivityPreview:hover {border:1px solid #bc88a6;}
            QLabel#recentName {font-size:16px;font-weight:700;color:#f4f1f5;}
            QLabel#recentTime,QLabel#recentCount {font-size:11px;color:#b8b4c4;}
            QFrame#homeEmptyState {background:transparent;border:0;}
            QLabel#homeEmptyTitle {font-size:22px;font-weight:650;color:#e2e5eb;}
            QLabel#homeEmptyNote {font-size:13px;color:#969ba5;}
            QPushButton#homeQuickAction {background:transparent;color:#d8dbe1;border:1px solid transparent;border-radius:7px;text-align:left;}
            QPushButton#homeQuickAction:hover,QPushButton#homeQuickAction:focus {background:#202226;border-color:#383b41;}
            QLabel#homeQuickSymbol {color:#a7abb4;font-size:17px;}
            QLabel#homeQuickCaption {color:#d8dbe1;font-size:13px;}
            QLabel#homeQuickKey {background:#1b1d20;color:#aeb3bc;border:1px solid #36393f;border-radius:4px;padding:3px 7px;font-size:11px;}
            QWidget#presentationHome[sparkleLightTheme="true"] QFrame#recentActivityPreview,
            QWidget#presentationHome[sparkleLightTheme="true"] QToolButton#templateCard {background:white;color:#382940;}
            QWidget#presentationHome[sparkleLightTheme="true"] QLabel#recentName {color:rgb(45,37,52);}
            QWidget#presentationHome[sparkleLightTheme="true"] QLabel#recentTime,
            QWidget#presentationHome[sparkleLightTheme="true"] QLabel#recentCount {color:rgb(92,82,99);}
            QWidget#presentationHome[sparkleLightTheme="true"] QWidget#homeContent {background:rgb(246,247,248);}
            QWidget#presentationHome[sparkleLightTheme="true"] QFrame#homeRail {background:white;}

            QToolButton#templateCard {background:#242530;color:#f4f1f5;border:1px solid #454451;border-radius:9px;padding:5px;font-size:13px;font-weight:600;}
            QToolButton#templateCard:hover {border:1px solid #bc88a6;background:#322c3b;}
        """)
        # Library screens reuse the base stylesheet. Scope the landing palette to this page.
        for light, palette in (
            (False, ("#121214", "#1a1b1e", "#353539", "#e2e8f0", "#b3b7bf", "#2a2c30")),
            (True, ("#f6f7f8", "#ffffff", "#dedbe5", "#282c32", "#585e66", "#e9ebee")),
        ):
            background, surface, edge, ink, muted, active = palette
            scope = 'QWidget#presentationHome[homeLanding="true"][sparkleLightTheme="%s"] ' % str(light).lower()
            rules = {
                "QWidget#homeContent": f"background:{background};",
                "QFrame#homeRail": f"background:{surface};border-right:1px solid {edge};",
                "QLabel#homeBrand": f"color:{ink};font-size:20px;font-weight:600;",
                "QLabel#homeSection": f"color:{ink};font-size:22px;font-weight:650;",
                "QPushButton#homeNav": f"background:transparent;border:1px solid transparent;color:{ink};",
                "QPushButton#homeNav:hover": f"background:{active};",
                "QPushButton#homePrimary": "background:rgb(104,66,170);color:white;padding:0 10px;border:2px solid transparent;border-radius:10px;font-weight:650;",
                "QPushButton#homePrimary:hover": "background:rgb(121,77,193);",
                "QPushButton#homeBrowse": f"background:{surface};color:{ink};border:1px solid {edge};border-radius:8px;padding:0 14px;",
                "QPushButton#homeBrowse:hover": f"background:{active};",
                "QFrame#recentActivityPreview": f"background:{surface};border:1px solid {edge};border-radius:12px;",
                "QFrame#recentActivityPreview:hover": "border:1px solid rgb(112,117,126);",
                "QLabel#recentName": f"color:{ink};font-size:16px;font-weight:650;",
                "QLabel#recentTime": f"color:{muted};font-size:12px;",
                "QLabel#recentCount": f"color:{muted};font-size:12px;",
                "QToolButton#homePin": f"background:{active};color:{ink};border:0;border-radius:8px;",
                "QLabel#homeEmptyTitle": f"color:{ink};font-size:22px;font-weight:650;",
                "QLabel#homeEmptyNote": f"color:{muted};font-size:13px;",
                "QPushButton#homeQuickAction": f"background:transparent;color:{ink};border:1px solid transparent;border-radius:7px;text-align:left;",
                "QPushButton#homeQuickAction:hover": f"background:{active};border-color:{edge};",
                "QLabel#homeQuickSymbol": f"color:{muted};font-size:17px;",
                "QLabel#homeQuickCaption": f"color:{ink};font-size:13px;",
                "QLabel#homeQuickKey": f"background:{background};color:{muted};border:1px solid {edge};border-radius:4px;padding:3px 7px;font-size:11px;",
                "QToolButton#templateCard": f"background:{surface};color:{ink};border:1px solid {edge};border-radius:10px;",
                "QToolButton#templateCard:hover": f"background:{active};border-color:rgb(112,117,126);",
            }
            glass = "rgba(255,255,255,230)" if light else "rgba(34,36,39,230)"
            rules.update({
                "QFrame#shineAskBox": f"background:{surface};border:1px solid {edge};border-radius:20px;",
                "QLabel#shineAskMark": f"background:transparent;color:{muted};",
                "QLineEdit#shineAskInput": f"background:transparent;color:{ink};border:0;",
                "QToolButton#shineAskSend": f"background:{active};color:{ink};border:0;border-radius:15px;",
                "QToolButton#shineAskSend:hover": f"background:{edge};",
                "QToolButton#shineAskSend:disabled": f"background:{active};color:{muted};",
                "QLineEdit#presentationSearchInput": f"background:transparent;color:{ink};border:0;",
                "QFrame#dashboardHeader": f"background:{surface};border-bottom:1px solid {edge};",
                "QToolButton#dashboardIcon": f"background:{active};color:{ink};border:1px solid {edge};border-radius:14px;font-size:16px;font-weight:650;",
                "QToolButton#dashboardIcon::menu-indicator": "image:none;width:0px;",
                "QToolButton#dashboardIcon:hover": f"border-color:{muted};",
                "QPushButton#homeActive": f"text-align:left;background:{active};color:{ink};padding:5px 8px;border:0;border-left:3px solid rgb(159,128,207);border-radius:8px;",
                "QPushButton#homePrimary": "background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #634297,stop:1 #944579);color:white;border:1px solid #9e71a9;border-radius:10px;font-weight:650;",
                "QFrame#recentActivityPreview": f"background:{glass};border:1px solid {edge};border-radius:12px;",
                "QToolButton#templateCard": f"background:{glass};color:{ink};border:1px solid {edge};border-radius:10px;",
            })
            for name in ("QPushButton#homePrimary", "QPushButton#homeBrowse", "QPushButton#homeNav", "QToolButton#templateCard"):
                rules[name + ":focus"] = "border:2px solid rgb(163,129,217);"
            page.setStyleSheet(page.styleSheet() + "".join(scope + item + "{" + style + "}" for item, style in rules.items()))
        self.refresh_recent_activity()
        return page

    def setup_loading_overlay(self):
        self.loading_overlay = LoadingScene(self.pages)
        self.loading_overlay.hide()
        self.loading_timeout = QTimer(self)
        self.loading_timeout.setSingleShot(True)
        self.loading_timeout.timeout.connect(self.present_pending_loading)
        self.loading_since = None
        self.pages.installEventFilter(self)

    def show_menu_loading(self, caption="Preparing your workspace"):
        self.loading_since = time.monotonic()
        self.loading_caption = caption
        self.loading_timeout.start(350)

    def present_pending_loading(self):
        if self.loading_since is not None and self.isVisible():
            self.loading_overlay.setGeometry(self.pages.rect())
            self.loading_overlay.present(self.loading_caption, self.settings.get("animations_enabled", True))

    def loading_checkpoint(self):
        if getattr(self, "loading_since", None) is None or time.monotonic()-self.loading_since < .35:
            return
        if self.loading_overlay.isHidden():
            self.present_pending_loading()
        from PySide6.QtCore import QEventLoop
        QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)

    def hide_menu_loading(self):
        self.loading_since = None
        self.loading_timeout.stop()
        self.loading_overlay.hide()

    def select_live_tab(self):
        tabs = self.workspace_tabs
        index = next((i for i in range(tabs.count()) if tabs.tabData(i) == LIVE_TAB), -1)
        if index >= 0 and self._active_workspace_tab_data == LIVE_TAB:
            return
        self._save_active_project_tab_state()
        blocked = tabs.blockSignals(True)
        try:
            if index < 0:
                index = tabs.addTab(msg("Launch Slide"))
                tabs.setTabData(index, LIVE_TAB)
            tabs.setCurrentIndex(index)
            self._active_workspace_tab_data = LIVE_TAB
        finally:
            tabs.blockSignals(blocked)

    def new_workspace_window(self, *, live=False):
        window = StageOne(secondary=True, live_window=live)
        self.secondary_windows.add(window)
        window.destroyed.connect(lambda: StageOne.secondary_windows.discard(window))
        window.setScreen(self.screen())
        window.resize(self.size().boundedTo(self.screen().availableGeometry().size()))
        return window

    def detach_workspace_tab(self, index):
        tabs = self.workspace_tabs
        if not 0 < index < tabs.count():
            return
        key = tabs.tabData(index)
        if key == LIVE_TAB:
            self.raise_()
            self.activateWindow()
            return
        tabs.setCurrentIndex(index)
        self.slide_canvas.finish_inline_edit()
        state = self._capture_editor_state()
        if key in self.saved_signatures:
            state["_saved_signature"] = self.saved_signatures.pop(key)
        window = self.new_workspace_window()
        if key in self._scratch_tab_states:
            new_key = window.create_scratch_tab(state, title=tabs.tabText(index))
            if key in self._named_drafts:
                window._named_drafts.add(new_key)
        else:
            new_key = key
            window.ensure_project_tab(Path(key))
            window._restore_editor_state(state)
            if "_saved_signature" in state:
                window.saved_signatures[str(key)] = state.pop("_saved_signature")
            window.pages.setCurrentWidget(window.create_page)
        self.recovery_last.pop(str(key), None)
        recovery = self.recovery_paths.pop(str(key), None)
        if recovery:
            window.recovery_paths[str(new_key)] = recovery
        window.setWindowTitle(tabs.tabText(index) + " — Shine Up")
        window.show()
        self.open_workspace_home()
        tabs.removeTab(index)
        self._scratch_tab_states.pop(key, None)
        self._project_tab_states.pop(key, None)
        self._named_drafts.discard(key)
        window.raise_()
        window.activateWindow()

    def open_live_control(self):
        self._save_active_project_tab_state()
        blocked = self.workspace_tabs.blockSignals(True)
        self.workspace_tabs.setCurrentIndex(0)
        for index in range(self.workspace_tabs.count()-1,0,-1):
            if self.workspace_tabs.tabData(index) == LIVE_TAB:
                self.workspace_tabs.removeTab(index)
        self.workspace_tabs.blockSignals(blocked)
        self._active_workspace_tab_data = "__home__"
        self._live_tab_state = None
        self.show_menu_loading("Preparing live control")
        try:
            self.refresh_live_project_list()
            self.pages.setCurrentWidget(self.live_project_picker_page)
        finally:
            self.hide_menu_loading()

    def launch_live_presentation(self, folder, screens=None):
        self.show_menu_loading("Preparing live control")
        try:
            return self._launch_live_presentation(folder, screens)
        finally:
            self.hide_menu_loading()

    def _launch_live_presentation(self, folder, screens=None):
        window = self.new_workspace_window(live=True)
        self.loading_checkpoint()
        operator = screens[0] if screens else self.screen()
        if operator not in QApplication.screens():
            operator = self.screen()
        window.setScreen(operator)
        area = operator.availableGeometry()
        window._initial_placement_done = True
        if self.isMaximized() or self.isFullScreen():
            size = QSize(round(area.width() * .82), round(area.height() * .82))
            window.resize(size)
            position = area.center() - QPoint(size.width() // 2, size.height() // 2)
        else:
            size = self.size().boundedTo(area.size())
            window.resize(size)
            position = self.pos() + QPoint(28, 42)
        position.setX(max(area.left(), min(position.x(), area.right() - window.width() + 1)))
        position.setY(max(area.top(), min(position.y(), area.bottom() - window.height() + 1)))
        window.move(position)
        window.open_project(folder, destination="live", screens=screens)
        self.loading_checkpoint()
        if window.pages.currentWidget() is not window.live_page:
            window.close()
            return None
        title = window._project_manifest(folder).get("name", Path(folder).name)
        window.setWindowTitle(str(title) + " — " + str(msg("Launch Slide")) + " — Shine Up")
        window.window_name.setIcon(QIcon(brand_wordmark().copy(345, 85, 685, 140)))
        window.workspace_tabs.setTabText(window.workspace_tabs.currentIndex(),
                                         f"{msg('Launch Slide')} · {title}")
        window.showNormal()
        window.raise_()
        window.activateWindow()
        return window

    def add_live_stopwatch(self):
        number = len(self.stopwatches) + 1
        card = QFrame()
        card.setObjectName("stopwatchCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(4)
        heading = QHBoxLayout()
        name = localized_widget(QLabel, msg("Timer {0}", number))
        display = QLabel("00:00.0")
        display.setObjectName("clockDigits")
        display.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        heading.addWidget(name, 1)
        heading.addWidget(display)
        layout.addLayout(heading)
        controls = QHBoxLayout()
        controls.setSpacing(4)
        toggle = localized_widget(QPushButton, msg("Start"))
        lap_button = localized_widget(QPushButton, msg("Lap"))
        reset_button = localized_widget(QPushButton, msg("Reset"))
        for button in (toggle, lap_button, reset_button):
            button.setObjectName("clockControl")
            button.setMinimumHeight(30)
            controls.addWidget(button, 1)
        layout.addLayout(controls)
        laps = QListWidget()
        laps.setMaximumHeight(58)
        laps.setVisible(False)
        layout.addWidget(laps)
        state = {"elapsed": 0.0, "started": None, "laps": [], "display": display,
                 "toggle": toggle, "lap_button": lap_button, "reset_button": reset_button,
                 "lap_list": laps, "card": card, "name": name}
        toggle.clicked.connect(lambda _checked=False, data=state: self.toggle_live_stopwatch(data))
        lap_button.clicked.connect(lambda _checked=False, data=state: self.record_live_lap(data))
        reset_button.clicked.connect(lambda _checked=False, data=state: self.reset_live_stopwatch(data))
        lap_button.setEnabled(False)
        self.stopwatches.append(state)
        self.stopwatch_list.addWidget(card)
        return state

    def stopwatch_elapsed(self, state):
        elapsed = state["elapsed"]
        if state["started"] is not None:
            elapsed += time.monotonic() - state["started"]
        return elapsed

    def format_stopwatch(self, seconds, tenths=True):
        total_tenths = int(seconds * 10)
        minutes, remainder = divmod(total_tenths, 600)
        whole_seconds, tenth = divmod(remainder, 10)
        return f"{minutes:02}:{whole_seconds:02}.{tenth}" if tenths else f"{minutes:02}:{whole_seconds:02}"

    def toggle_live_stopwatch(self, state):
        if state["started"] is None:
            state["started"] = time.monotonic()
            set_caption(state["toggle"], "setText", msg("Pause"))
            if not self.clock_timer.isActive():
                self.clock_timer.start()
        else:
            state["elapsed"] = self.stopwatch_elapsed(state)
            state["started"] = None
            set_caption(state["toggle"], "setText", msg("Resume"))
        self.tick_session()

    def record_live_lap(self, state):
        if state["started"] is None:
            return
        stamp = self.stopwatch_elapsed(state)
        state["laps"].append(stamp)
        row = QListWidgetItem(f"{msg('Lap')} {len(state['laps'])}     {self.format_stopwatch(stamp)}")
        state["lap_list"].insertItem(0, row)
        state["lap_list"].setVisible(True)

    def reset_live_stopwatch(self, state):
        state["elapsed"] = 0.0
        state["started"] = time.monotonic() if state["started"] is not None else None
        state["laps"].clear()
        state["lap_list"].clear()
        state["lap_list"].hide()
        state["display"].setText("00:00.0")
        if not any(timer["started"] is not None for timer in self.stopwatches):
            self.clock_timer.stop()

    def start_live_session(self):
        from PySide6.QtCore import QSettings
        self.end_live_session()
        self.session_started = time.monotonic()
        first = self.stopwatches[0]
        first["elapsed"] = 0.0
        first["started"] = time.monotonic()
        first["laps"].clear()
        first["lap_list"].clear()
        first["lap_list"].hide()
        set_caption(first["toggle"], "setText", msg("Pause"))
        for timer in self.stopwatches[1:]:
            timer["elapsed"] = 0.0
            timer["started"] = None
            timer["laps"].clear()
            timer["lap_list"].clear()
            timer["lap_list"].hide()
            set_caption(timer["toggle"], "setText", msg("Start"))
        self.tick_session()
        self.clock_timer.start()
        self.note_ids = {}
        if self.active_project_path:
            folder = self.active_project_path
            self.note_store = QSettings(str(folder/"operator-notes.ini"),QSettings.IniFormat)
            manifest = self._project_manifest(folder)
            self.live_page_meta = dict(zip(manifest.get("design_files",[]),manifest.get("design_pages",[])))
            self.note_ids = {name:p.get("cue_id",name) for name,p in zip(manifest.get("design_files",[]),manifest.get("design_pages",[]))}

    def end_live_session(self):
        self.close_live_playlist()
        if self.note_store:
            self.note_store.sync()
        self.note_store = self.note_key = None
        self.session_output = self.previous_output = self.prepared_path = None
        self.clock_timer.stop()
        self.session_started = None
        for timer in getattr(self, "stopwatches", []):
            if timer["started"] is not None:
                timer["elapsed"] = self.stopwatch_elapsed(timer)
                timer["started"] = None
                set_caption(timer["toggle"], "setText", msg("Resume"))
        self.stage_audio.clear()

    def tick_session(self):
        first = self.stopwatches[0]
        self.clock_summary.setText("◷   " + self.format_stopwatch(self.stopwatch_elapsed(first), False))
        active = first["started"] is not None
        self.clock_switch.setText("Ⅱ" if active else "▶")
        self.clock_switch.setToolTip(str(msg("Pause" if active else "Resume")))
        for timer in self.stopwatches:
            timer["display"].setText(self.format_stopwatch(self.stopwatch_elapsed(timer)))
            running = timer["started"] is not None
            timer["lap_button"].setEnabled(running)
        if not any(timer["started"] is not None for timer in self.stopwatches):
            self.clock_timer.stop()

    def store_operator_note(self):
        if self.note_key and self.note_store:
            self.note_store.setValue(self.note_key,self.operator_note.toPlainText())
            self.note_store.sync()

    def update_operator_note(self):
        path = self.output_path
        notes = getattr(self,"live_page_meta",{}).get(path.name,{}).get("speaker_notes","") if path else ""
        if self.speaker_display.toPlainText()!=notes:
            self.speaker_display.setPlainText(notes)
        self.speaker_display.setVisible(bool(notes))
        key = self.note_ids.get(path.name,path.name) if path and self.note_store else None
        if key!=self.note_key or not key:
            self.note_key = key
            self.operator_note.blockSignals(True)
            self.operator_note.setPlainText(self.note_store.value(key,"",type=str) if key else "")
            self.operator_note.blockSignals(False)
        self.operator_note.setEnabled(key is not None)

    def update_prepared_view(self):
        if self.prepared_path not in self.slides:
            self.prepared_path = None
        if self.prepared_path:
            index = self.slides.index(self.prepared_path)
        else:
            index = self.selected_index+1
        available = 0<=index<len(self.slides)
        self.next_view.set_image(self.slides[index] if available else None)
        set_caption(self.next_slide_label,"setText",self.live_slide_name(index) if available else msg("End of presentation"))
        ready = not self.held and not self.is_black
        self.take_button.setEnabled(available and ready and self.slides[index]!=self.output_path)
        self.return_button.setEnabled(ready and self.previous_output in self.slides and self.previous_output!=self.output_path)
        self.update_operator_note()

    def take_prepared(self):
        if self.take_button.isEnabled():
            index = self.slides.index(self.prepared_path) if self.prepared_path in self.slides else self.selected_index+1
            self.navigate_live(index)

    def return_to_output(self):
        if self.return_button.isEnabled() and self.previous_output in self.slides:
            self.navigate_live(self.slides.index(self.previous_output))

    def navigate_live(self,index):
        if 0<=index<len(self.slides):
            self.prepared_path = None
            self.selected_index = index
            blocked = self.slide_list.blockSignals(True)
            self.slide_list.setCurrentRow(index)
            self.slide_list.blockSignals(blocked)
            self.update_interface()

    def enter_live_control(self,screens=None,restart=True):
        self.select_live_tab()
        operator,audience_screen = screens or (self.screen(),None)
        if operator not in QApplication.screens():
            operator = self.screen()
        self._live_screens = (operator,audience_screen)
        if operator in QApplication.screens() and operator!=self.screen():
            state = self.windowState()
            self.showNormal()
            self.setScreen(operator)
            area = operator.availableGeometry()
            self.move(area.topLeft())
            self.center_window()
            self.setWindowState(state)
        self.projector_timer.stop()
        self.projector.hide()
        if restart:
            self.held = self.is_black = False
            self.selected_index = 0
            self.slide_list.setCurrentRow(0)

        self._active_project_view = "live"
        self.pages.setCurrentWidget(self.live_page)
        if restart or self.session_started is None:
            self.start_live_session()


        self.update_interface()
        self.has_projector = audience_screen in QApplication.screens() and audience_screen!=operator
        if self.has_projector:
            self.projector.setScreen(audience_screen)
            self.projector.setGeometry(audience_screen.geometry())
            self.projector.set_image(None)
            self.projector.showFullScreen()
            self.finish_projector_loading()

    def finish_projector_loading(self):
        if self.pages.currentWidget() != self.live_page:
            return

        if not self.has_projector or not self.projector.isVisible():
            return

        if self.is_black:
            self.projector.loading_scene.hide()
            self.projector.loading = False
            self.projector.set_blackout(True)
        elif self.output_path:
            self.projector.set_image(self.output_path)
            self.draw_live_motion()
        else:
            self.projector.set_image(None)

    def go_home(self):
        self.projector_timer.stop()
        self.projector.hide()
        self.pages.setCurrentWidget(self.home_page)


    def make_button(self, text, style, callback):
        button = localized_widget(QPushButton, text)
        button.setObjectName(style)
        button.setMinimumHeight(44)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(callback)
        return button

    def live_slide_name(self,index):
        path = self.slides[index]
        if re.fullmatch(r"slide-\d+-[0-9a-f]{20}\.png",path.name):
            return f"{msg('Slide')} {index+1}"
        return path.stem

    def mark_live_slide(self, index):
        previous = getattr(self, "_marked_live_row", -1)
        if previous != index and 0 <= previous < self.slide_list.count():
            self.slide_list.item(previous).setText(f"{msg('Slide')} {previous+1}")
            self.slide_list.item(previous).setData(Qt.UserRole + 1, False)
            self.slide_list.item(previous).setForeground(self.slide_list.palette().text())
        item = self.slide_list.item(index)
        if item:
            item.setData(Qt.UserRole + 1, True)
            item.setText(f"{index+1} · {msg('On air')}")
            item.setForeground(QColor("#a688c4"))
            self.slide_list.scrollToItem(item)
        self._marked_live_row = index

    def refresh_slide_list(self):
        self._marked_live_row = -1
        self.slide_list.blockSignals(True)
        self.slide_list.clear()

        for index, path in enumerate(self.slides):
            self.loading_checkpoint()
            pixmap = QPixmap(str(path))
            if not pixmap.isNull():
                thumbnail = pixmap.scaled(
                    134, 76,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
                icon = QIcon(thumbnail)
            else:
                icon = QIcon()

            item = QListWidgetItem(
                icon, f"{msg('Slide')} {index+1}"
            )
            item.setToolTip(self.live_slide_name(index))
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.slide_list.addItem(item)

        if self.slides:
            self.slide_list.setCurrentRow(
                max(0, min(self.selected_index, len(self.slides) - 1))
            )

        self.slide_list.blockSignals(False)
        set_caption(self.slide_count_label, 'setText', msg("Slides: {0}", len(self.slides)))

    def add_slides(self):
        storage_dir = self._project_slide_dir()
        files, _ = QFileDialog.getOpenFileNames(
            self, msg('Add slides'), str(Path.home()),
            msg("{0} (*.png *.jpg *.jpeg *.jfif *.webp *.bmp)", msg("Images"))
        )
        if not files:
            return
        added = 0
        for source_text in files:
            source = Path(source_text)
            if any(existing.resolve() == source.resolve() for existing in self.slides):
                continue
            destination = storage_dir / source.name
            if destination.exists():
                number = 2
                while True:
                    candidate = storage_dir / f"{source.stem}_{number}{source.suffix}"
                    if not candidate.exists():
                        destination = candidate
                        break
                    number += 1
            try:
                if source.resolve() != destination.resolve():
                    shutil.copy2(source, destination)
                self.slides.append(destination)
                added += 1
            except Exception as error:
                QMessageBox.warning(
                    self, msg('Import error'),
                    f"{source.name}\n{error}"
                )
        if added:
            if self.pages.currentWidget() is self.live_page and self.output_path in self.slides:
                self.prepared_path = self.slides[-added]
            else:
                self.selected_index = len(self.slides) - added
            self.save_active_project()
            self.refresh_slide_list()
            self.update_interface()

    def show_slide_context_menu(self, position):
        item = self.slide_list.itemAt(position)
        if item is None:
            return

        self.slide_list.setCurrentItem(item)
        menu = QMenu(self.slide_list)
        delete_action = menu_caption(menu, 'addAction', msg('Delete slide'))

        selected_action = menu.exec(
            self.slide_list.mapToGlobal(position)
        )

        if selected_action == delete_action:
            self.remove_slide()

    def remove_slide(self):
        row = self.slide_list.currentRow()
        if row < 0 or row >= len(self.slides):
            return

        path = self.slides[row]

        if self.settings.get("confirm_before_delete",True):
            answer=QMessageBox.question(self,msg('Delete slide'),msg("Remove {0} from this presentation? The image file will be kept.", path.name),QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            if answer!=QMessageBox.StandardButton.Yes: return

        was_output = self.output_path == path
        self.slides.pop(row)
        self.save_active_project()

        if not self.slides:
            self.selected_index = 0
            self.output_index = -1
            self.output_path = None
            self.held = False
            self.is_black = False
            self.current_view.set_image(None)
            self.projector.set_image(None)
            self.current_view.set_blackout(False)
            self.projector.set_blackout(False)
        else:
            self.selected_index = self.slides.index(self.output_path) if self.output_path in self.slides else min(row,len(self.slides)-1)
            if was_output and not self.held and not self.is_black:
                self.output_path = None

        self.refresh_slide_list()
        self.update_interface()

    def select_slide(self, row):
        if row < 0 or row >= len(self.slides):
            return
        if self.pages.currentWidget() is self.live_page:
            self.prepared_path = self.slides[row]
            self.update_prepared_view()
        else:
            self.selected_index = row
            self.update_interface()

    def reorder_slides(self):
        selected_path = None
        output_path = self.output_path

        current_row = self.slide_list.currentRow()
        if 0 <= current_row < self.slide_list.count():
            selected_path = self.slide_list.item(current_row).data(
                Qt.ItemDataRole.UserRole
            )

        reordered = []
        for index in range(self.slide_list.count()):
            item = self.slide_list.item(index)
            reordered.append(Path(item.data(Qt.ItemDataRole.UserRole)))

        self.slides = reordered
        self.save_active_project()

        if selected_path:
            self.selected_index = next(
                (i for i, path in enumerate(self.slides)
                 if str(path) == selected_path),
                0
            )

        if output_path:
            self.output_index = next(
                (i for i, path in enumerate(self.slides)
                 if path == output_path),
                -1
            )

        if output_path in self.slides and self.pages.currentWidget() is self.live_page:
            self.selected_index = self.slides.index(output_path)
        self.refresh_slide_list()
        self.update_interface()

    def update_interface(self):
        total = len(self.slides)
        self.hold_button.setChecked(bool(total and self.held))
        self.black_button.setChecked(bool(total and self.is_black))
        self.blackout_status.setVisible(bool(total and self.is_black))
        for button,caption in ((self.hold_button,msg("Hold: active") if self.hold_button.isChecked() else msg("Hold: off")),
                               (self.black_button,msg("Blackout: active") if self.black_button.isChecked() else msg("Blackout: off"))):
            set_caption(button,"setToolTip",caption)
            set_caption(button,"setAccessibleName",caption)


        if total == 0:
            self.sync_live_music(None)
            self.sync_live_motion(None)
            self.current_view.set_image(None)
            self.next_view.set_image(None)
            set_caption(self.counter, 'setText', msg("Slide {0} / {1}", 0, 0))
            set_caption(self.output_file_label, 'setText', msg('No active output'))
            self.update_prepared_view()
            set_caption(self.slide_count_label, 'setText', msg("Slides: {0}", 0))

            self.previous_button.setEnabled(False)
            self.next_button.setEnabled(False)
            self.hold_button.setEnabled(False)
            self.black_button.setEnabled(False)

            return

        self.selected_index = max(0, min(self.selected_index, total - 1))
        set_caption(self.counter, 'setText', 
            msg("Slide {0} / {1}", (self.output_index if self.held or self.is_black else self.selected_index) + 1, total)
        )

        set_caption(self.output_file_label, 'setText', 
            self.live_slide_name(self.output_index) if self.output_path and 0<=self.output_index<total else msg('No active output')
        )

        self.previous_button.setEnabled(self.selected_index > 0)
        self.next_button.setEnabled(self.selected_index < total - 1)
        self.hold_button.setEnabled(True)
        self.black_button.setEnabled(True)

        if not self.held and not self.is_black:
            self.send_to_output(self.selected_index)
        self.update_prepared_view()

    def record_recent_slide(self, slide_path):
        slide_path = Path(slide_path)
        if not slide_path.is_file():
            return
        resolved = str(slide_path.resolve())
        project_name = (
            self.active_project_path.name if self.active_project_path
            else "Workspace"
        )
        if self.recent_slides and self.recent_slides[0]["path"] == resolved:
            return
        self.recent_slides = [
            item for item in self.recent_slides
            if str(Path(item["path"]).resolve()) != resolved
        ]
        self.recent_slides.insert(0, {
            "path": resolved, "name": slide_path.name, "project": project_name
        })
        self.recent_slides = self.recent_slides[:8]
        try:
            write_text_atomic(self.recent_activity_file,
                json.dumps({"items": self.recent_slides},
                           ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass
        if self.pages.currentWidget() is self.home_page:
            self.refresh_recent_activity()

    def remember_home_project(self,folder):
        name = Path(folder).name
        self.home_recent = [name]+[n for n in self.home_recent if n!=name][:31]
        self.save_home_preferences()

    def save_home_preferences(self):
        try:
            from PySide6.QtCore import QSaveFile,QIODevice
            data = json.dumps({"recent":self.home_recent,"pinned":self.pinned_projects,"pages":self.last_pages},ensure_ascii=False).encode("utf-8")
            out = QSaveFile(str(self.home_recent_file))
            if out.open(QIODevice.OpenModeFlag.WriteOnly) and out.write(data)==len(data):
                if out.commit():
                    for window in QApplication.topLevelWidgets():
                        if isinstance(window, StageOne) and window is not self:
                            window.home_recent = self.home_recent.copy()
                            window.pinned_projects = self.pinned_projects.copy()
                            window.last_pages = self.last_pages.copy()
        except OSError:
            pass

    def open_first_search_result(self):
        if self.recent_cards:
            self.open_home_project(self.recent_cards[0].project_folder)

    def toggle_pin(self,folder):
        name = folder.name
        if name in self.pinned_projects:
            self.pinned_projects.remove(name)
        else:
            self.pinned_projects.insert(0,name)
        self.save_home_preferences()
        self.refresh_recent_activity()
        if name in self.pinned_projects and self.settings.get("animations_enabled", True):
            for card in self.recent_cards:
                if card.project_folder == folder:
                    PinBurst(card)
                    break

    def open_home_project(self,folder):
        self.open_project(folder,destination="create")
        if self.active_project_path==folder and self.pages.currentWidget() is not self.create_page:
            self.open_create_slide()

    def refresh_recent_activity(self):
        if not hasattr(self,"recent_rows_container"):
            return
        self.recent_cards = []
        self.recent_rows_container.clear()
        folders = sorted((p for p in self.projects_dir.iterdir() if (p/"project.json").is_file()),
                         key=lambda p:(p/"project.json").stat().st_mtime,reverse=True)
        rank = {name:i for i,name in enumerate(self.home_recent)}
        pinned = {name:i for i,name in enumerate(self.pinned_projects)}
        folders.sort(key=lambda p:(p.name not in pinned,pinned.get(p.name,rank.get(p.name,len(rank)))))
        query = self.home_search.text().strip().casefold().replace("̇","")
        if query.startswith("/"):
            query = ""
        if query:
            hits = []
            for folder in folders:
                stamp = (folder/"project.json").stat().st_mtime_ns
                if self.home_names.get(folder,(None,))[0]!=stamp:
                    self.home_names[folder] = stamp,self._project_manifest(folder).get("name",folder.name)
                if query in self.home_names[folder][1].casefold().replace("̇",""):
                    hits.append(folder)
            folders = hits
        else:
            folders = folders[:max(4,len([f for f in folders if f.name in pinned]))]
        set_caption(self.home_list_title,"setText",msg("Search results" if query else "Recent presentations"))
        set_caption(self.recent_empty_title,"setText",msg("No matching presentations" if query else "Saved presentations appear here."))
        is_first_run = not folders and not query
        self.home_empty_state.setVisible(is_first_run)
        self.recent_empty_title.setVisible(not folders and not is_first_run)
        self.home_recent_header.setVisible(bool(folders) or bool(query))
        self.recent_rows_container.setVisible(bool(folders))
        for i,folder in enumerate(folders):
            manifest = self._project_manifest(folder)
            names = manifest.get("design_files") or manifest.get("slides",[])
            card = RecentSlidePreview(manifest.get("name",folder.name),
                                      lambda f=folder:self.open_home_project(f),self.recent_rows_container)
            card.project_folder = folder
            pin = QToolButton(card)
            pin.setText("📌")
            pin.setCheckable(True)
            pin.setChecked(folder.name in pinned)
            pin.setFixedSize(32,32)
            set_caption(pin,"setToolTip",msg("Unpin" if pin.isChecked() else "Pin"))
            pin.clicked.connect(lambda checked,f=folder:self.toggle_pin(f))
            pin.setObjectName("homePin")
            pin_policy = pin.sizePolicy()
            pin_policy.setRetainSizeWhenHidden(True)
            pin.setSizePolicy(pin_policy)
            card.heading_row.addWidget(pin)
            card.pin_button = pin
            pin.setVisible(pin.isChecked())
            modified = manifest.get("edited_at",(folder/"project.json").stat().st_mtime)
            stamp = datetime.fromtimestamp(modified).strftime("%d.%m.%Y %H:%M")
            page_count = max(1,len(manifest.get("design_pages",[])),len(names))
            last = min(self.last_pages.get(folder.name,0),page_count-1)+1
            card.modified_caption = msg("Last worked on: slide {0}",last)
            set_caption(card.title,"setToolTip",msg("Edited {0}",stamp))
            edited = localized_widget(QLabel,msg("Edited {0}",stamp))
            edited.setObjectName("recentTime")
            card.layout().addWidget(edited)
            set_caption(card.slide_name,"setText",card.modified_caption)
            set_caption(card.page_count,"setText",msg("Page {0} / {1}",last,page_count))
            self.recent_rows_container.add_card(card,108)
            self.recent_cards.append(card)


    def open_recent_slide(self, slide_path):
        if not self.live_window:
            window = self.launch_live_presentation(Path(slide_path).resolve().parent.parent)
            if window:
                window.open_recent_slide(slide_path)
            return
        slide_path = Path(slide_path).resolve()
        project_folder = slide_path.parent.parent
        is_project_slide = (
            slide_path.parent.name == "slides"
            and (project_folder / "project.json").is_file()
            and project_folder.parent.resolve() == self.projects_dir.resolve()
        )
        self.select_live_tab()
        if is_project_slide:
            self.open_project(project_folder, destination="live", _from_tab=True, _animate=False)
        try:
            index = next(i for i, path in enumerate(self.slides)
                         if path.resolve() == slide_path)
        except StopIteration:
            return
        self.selected_index = index
        self.slide_list.setCurrentRow(index)
        self.update_interface()
        self.enter_live_control(restart=False)

    def set_live_volume(self,value):
        self.live_volume_value.setText(f"{value}%")
        if self.live_music.player:
            self.live_music.output.setVolume(value/100)

    def sync_live_music(self,path):
        if self.pages.currentWidget() is not self.live_page:
            return
        if not path or not self.active_project_path:
            self.close_live_playlist()
            self.live_music.clear()
            self.live_music_bar.hide()
            return
        self.playlist_launcher.setVisible(bool(self.project_playlist))
        if self.live_music.key != path:
            manifest = self._project_manifest(self.active_project_path)
            page = next((p for filename,p in zip(manifest.get("design_files",[]),manifest.get("design_pages",[]))
                         if filename==path.name),{})
            track = page.get("slide_audio")
            self.live_music.enter(path,{**track,"autoplay":False} if track else None,self.active_project_path)
            self.live_music_bar.setVisible(bool(track))
            if track:
                self.live_volume.setValue(max(0,min(100,track.get("volume",70))))
        if self.project_playlist and getattr(self,"playlist_window",None) is None:
            self.show_live_playlist()

    def sync_live_motion(self,path):
        if self.pages.currentWidget() is not self.live_page or self.live_motion_key==path:
            return
        self.live_motion_key = path
        renderer = self.live_renderer
        renderer.shape_animation.stop()
        renderer.motion.sync([])
        renderer.items = []
        if not path or not self.active_project_path:
            return
        manifest = self._project_manifest(self.active_project_path)
        page = next((p for name,p in zip(manifest.get("design_files",[]),manifest.get("design_pages",[]))
                     if name==path.name),None)
        animate = self.settings.get("animations_enabled", True)
        if page and any(motion_item(i) or (animate and animated_shape(i)) for i in page["items"]):
            self.load_motion_paths(page,self.active_project_path)
            renderer.items = self.unpack_page(page)["items"]
            renderer.background = QColor(page["background"])
            renderer.background_image = page.get("background_image","")
            renderer.motion.sync(renderer.items)
            if animate:
                renderer.play_shape_entrance()

    def draw_live_motion(self):
        renderer = self.live_renderer
        if not renderer.items or self.is_black or self.held or self.pages.currentWidget() is not self.live_page:
            return
        frame = QPixmap.fromImage(self.create_slide_image(1280,720,renderer))
        self.current_view.original = frame
        self.current_view.refresh()
        if self.has_projector and not self.projector.loading:
            self.projector.pixmap = frame
            self.projector.refresh()

    def send_to_output(self, index):
        if index < 0 or index >= len(self.slides):
            return

        if self.pages.currentWidget() is self.live_page:
            previous = getattr(self,"session_output",None)
            if previous in self.slides and previous!=self.slides[index]:
                self.previous_output = previous
            self.session_output = self.slides[index]
        self.output_index = index
        self.output_path = self.slides[index]
        self.mark_live_slide(index)
        self.sync_live_music(self.output_path)
        self.sync_live_motion(self.output_path)
        if self.settings.get("animations_enabled",True):
            style = getattr(self,"live_page_meta",{}).get(self.output_path.name,{}).get("transition")
            transition_overlay(self.current_view,style)
            transition_overlay(self.projector.label,style)
        self.current_view.set_image(self.output_path)
        self.projector.set_image(self.output_path)
        self.draw_live_motion()
        set_caption(self.output_file_label, 'setText', self.live_slide_name(index))
        self.record_recent_slide(self.output_path)

    def next_slide(self):
        self.navigate_live(self.selected_index+1)

    def previous_slide(self):
        self.navigate_live(self.selected_index-1)

    def toggle_hold(self):
        if not self.slides:
            return

        self.held = not self.held

        if not self.held and not self.is_black:
            self.send_to_output(self.selected_index)

        self.update_interface()

    def toggle_blackout(self):
        if not self.slides:
            return

        self.is_black = not self.is_black
        self.current_view.set_blackout(self.is_black)
        self.projector.set_blackout(self.is_black)

        if not self.is_black:
            if self.held and self.output_path:
                self.current_view.set_image(self.output_path)
                self.projector.set_image(self.output_path)
            else:
                self.send_to_output(self.selected_index)

        self.update_interface()

    def restore_output(self):
        if self.pages.currentWidget() is self.create_page:
            if self.slide_canvas.transfer:
                self.slide_canvas.finish_slide_drag()
            self.slide_canvas.release_selection()
        elif self.is_black:
            self.toggle_blackout()

    def keyPressEvent(self, event):
        if event.isAutoRepeat():
            return
        # Same keys as the window shortcuts, so the Shortcuts setting governs both.
        if not self.settings.get("shortcuts_enabled", True):
            super().keyPressEvent(event)
            return

        key = event.key()

        if key == Qt.Key.Key_Right:
            self.next_slide()
        elif key == Qt.Key.Key_Left:
            self.previous_slide()
        elif key == Qt.Key.Key_B:
            self.toggle_blackout()
        elif key == Qt.Key.Key_H:
            self.toggle_hold()
        elif key == Qt.Key.Key_Escape:
            self.restore_output()
        else:
            super().keyPressEvent(event)


if __name__ == "__main__":
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ShineUp.Desktop")
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_CompressHighFrequencyEvents, False)
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(brand_logo()))
    screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
    splash = StartupSplash(screen)
    splash.show()
    app.processEvents()
    window = StageOne(splash.advance)
    window.setScreen(screen)
    splash.advance(4)
    window.showMaximized()
    splash.hide()
    splash.deleteLater()
    sys.exit(app.exec())


















