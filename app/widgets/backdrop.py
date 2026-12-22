"""The faint pattern behind pages that have nothing to show yet, and what those pages say.

The tile is assets/pattern.png, white lines on nothing (installer/make_pattern.py); it takes its colour here."""
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap, QRadialGradient, QLinearGradient
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from app import design
from app.brand import paint_mark
from app.core import APP_DIR

STEP = 504                       # the tile's side on screen
_tiles = {}


def pattern_tile(colour, ratio):
    """The tile in one colour, for a screen of this pixel ratio."""
    side = round(STEP * ratio)
    key = (QColor(colour).rgba(), side)
    if key not in _tiles:
        tile = QPixmap(str(APP_DIR / "assets" / "pattern.png"))
        if tile.isNull():
            return tile
        tile = tile.scaled(side, side, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        p = QPainter(tile)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        p.fillRect(tile.rect(), QColor(colour))
        p.end()
        tile.setDevicePixelRatio(side / STEP)
        _tiles[key] = tile
    return _tiles[key]


def pattern_layer(size, ratio, light, middle, radius=300, fade_top=0):
    """The pattern over `size`, gone around `middle` so that the words there stand on the plain page."""
    layer = QPixmap(QSize(max(1, round(size.width() * ratio)), max(1, round(size.height() * ratio))))
    layer.setDevicePixelRatio(ratio)
    layer.fill(Qt.GlobalColor.transparent)
    tile = pattern_tile(design.PATTERN_LIGHT if light else design.PATTERN_DARK, ratio)
    if tile.isNull():
        return layer
    area = QRectF(0, 0, size.width(), size.height())
    p = QPainter(layer)
    p.drawTiledPixmap(area, tile)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
    clear, whole = QColor(0, 0, 0, 0), QColor(0, 0, 0, 255)
    hole = QRadialGradient(QPointF(middle), radius)
    for place, colour in ((0, whole), (.45, whole), (1, clear)):
        hole.setColorAt(place, colour)
    p.fillRect(area, hole)
    if fade_top:
        top = QLinearGradient(0, 0, 0, fade_top)
        top.setColorAt(0, whole)
        top.setColorAt(1, clear)
        p.fillRect(QRectF(0, 0, size.width(), fade_top), top)
    p.end()
    return layer


class Backdrop(QWidget):
    """The pattern on the whole of `host`, behind everything on it. Shown and hidden with `around`, the widget
    whose words it leaves room for."""

    def __init__(self, host, around, corner=0, fade_top=0):
        super().__init__(host)
        self.around, self.corner, self.fade_top = around, corner, fade_top
        self.layer = self.key = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        host.installEventFilter(self)
        around.installEventFilter(self)
        self.setVisible(not around.isHidden())
        self.fit()

    def fit(self):
        self.setGeometry(self.parentWidget().rect())
        self.lower()

    def eventFilter(self, watched, event):
        kind = event.type()
        if watched is self.parentWidget() and kind == QEvent.Type.Resize:
            self.fit()
        elif watched is self.around:
            if kind in (QEvent.Type.ShowToParent, QEvent.Type.HideToParent):
                self.setVisible(not self.around.isHidden())
            elif kind in (QEvent.Type.Move, QEvent.Type.Resize):
                self.update()
        return False

    def paintEvent(self, _event):
        middle = self.around.mapTo(self.parentWidget(), self.around.rect().center())
        ratio, light = self.devicePixelRatioF(), design.tokens(self)["light"]
        key = (self.width(), self.height(), ratio, light, middle.x(), middle.y())
        if key != self.key:
            self.key, self.layer = key, pattern_layer(self.size(), ratio, light, middle, fade_top=self.fade_top)
        p = QPainter(self)
        if self.corner:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            shape = QPainterPath()
            shape.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), self.corner, self.corner)
            p.setClipPath(shape)
        p.drawPixmap(0, 0, self.layer)
        p.end()


class _Line(QLabel):
    """Words in the middle, in the rule's faces."""

    def __init__(self, size, strong, tone):
        super().__init__()
        self.face, self.tone = design.face(size, strong, strong), tone
        self.setMinimumHeight(size + 10)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setFont(self.face)             # style sheets of the page would put their own in its place
        p.setPen(QColor(design.tokens(self)[self.tone]))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.text())
        p.end()


class _Mark(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(64, 50)

    def paintEvent(self, _event):
        p = QPainter(self)
        paint_mark(p, self.rect())
        p.end()


class EmptyState(QWidget):
    """What a page says before anything is on it: the mark, a line, an explanation, and what to do."""

    def __init__(self, button=None):
        super().__init__()
        self.mark, self.title, self.note, self.button = _Mark(), _Line(22, True, "ink"), _Line(design.TEXT, False, "muted"), button
        box = QVBoxLayout(self)
        box.setContentsMargins(design.EDGE, design.EDGE, design.EDGE, 48)
        box.setSpacing(6)
        box.addStretch(1)
        box.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignHCenter)
        box.addSpacing(14)
        box.addWidget(self.title)
        box.addWidget(self.note)
        if button is not None:
            box.addSpacing(14)
            box.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
        box.addStretch(1)
