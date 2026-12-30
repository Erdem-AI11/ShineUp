"""The slide transitions as small moving pictures: the slide panel, the right-click menu and the slide settings show this grid."""
import time

from PySide6.QtCore import QEasingCurve, QEvent, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QGridLayout, QToolButton, QWidget, QWidgetAction

from app.core import msg, set_caption
from app.graphics import TRANSITIONS, paint_transition, transition_timing
from app.widgets.slide_menu import menu_colours

ACROSS = 6
PICTURE = QSize(64, 36)


def _mix(one, other, share):
    return QColor(*(round(a * share + b * (1 - share)) for a, b in zip(QColor(one).getRgb()[:3], QColor(other).getRgb()[:3])))


def sample_slides(colours, ratio=1.0):
    """Two small slides, a grey one that leaves and an orange one that comes."""
    made = []
    for ground, line in ((_mix(colours["ink"], colours["tile"], .3), _mix(colours["ink"], colours["tile"], .75)),
                         (QColor(colours["accent"]), QColor("#ffffff"))):
        picture = QPixmap(PICTURE * ratio)
        picture.setDevicePixelRatio(ratio)
        picture.fill(ground)
        painter = QPainter(picture)
        painter.fillRect(QRectF(10, 10, 30, 5), line)
        painter.fillRect(QRectF(10, 20, 44, 3), line)
        painter.fillRect(QRectF(10, 26, 36, 3), line)
        painter.end()
        made.append(picture)
    return made


def transition_picture(style, colours, ratio=1.0, t=.45, slides=None):
    old, new = slides or sample_slides(colours, ratio)
    picture = QPixmap(PICTURE * ratio)
    picture.setDevicePixelRatio(ratio)
    picture.fill(Qt.GlobalColor.transparent)
    whole = QRectF(0, 0, PICTURE.width(), PICTURE.height())
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    ink, accent = _mix(colours["ink"], colours["tile"], .45), QColor(colours["accent"])
    if style == "none":
        painter.setPen(QPen(ink, 1.4))
        painter.drawRect(whole.adjusted(1, 1, -1, -1))
    elif style == "morph":                 # a square on its way to a circle
        painter.fillRect(whole, _mix(colours["ink"], colours["tile"], .12))
        painter.setPen(Qt.PenStyle.NoPen)
        side = 14 + 6 * t
        painter.setBrush(_mix(accent, ink, t))
        spot = QRectF(8 + 30 * t, 11 - 3 * t, side, side)
        painter.drawRoundedRect(spot, side / 2 * t, side / 2 * t)
    elif style == "map":
        painter.fillRect(whole, _mix(colours["ink"], colours["tile"], .12))
        for n, (x, y) in enumerate(((5, 5), (25, 14), (45, 5))):
            painter.fillRect(QRectF(x, y + (4 * t if n == 1 else 0), 15, 10), accent if n == round(t * 2) else ink)
        painter.setPen(QPen(ink, 1.2, Qt.PenStyle.DotLine))
        painter.drawLine(12, 30, 52, 30)
    else:
        painter.drawPixmap(whole, new, QRectF(new.rect()))
        paint_transition(painter, style, t, old, new, whole)
    painter.end()
    return picture


class TransitionGrid(QWidget):
    def __init__(self, parent, pick, current=None, menu=None):
        super().__init__(parent)
        self.setObjectName("transitionGrid")
        self.menu, self.current, self.tiles = menu, current, {}
        self.moving, self.began = None, 0.0
        self.clock = QTimer(self)
        self.clock.setInterval(30)
        self.clock.timeout.connect(self.play)
        grid = QGridLayout(self)
        edge = 8 if menu else 0
        grid.setContentsMargins(edge, edge, edge, edge)
        grid.setSpacing(4)
        from app import pro
        for n, (style, name) in enumerate(TRANSITIONS.items()):
            tile = QToolButton(self)
            tile.setObjectName("transitionTile")
            tile.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            tile.setIconSize(PICTURE)
            tile.setFixedSize(88, 68)
            tile.setCheckable(True)
            tile.setCursor(Qt.CursorShape.PointingHandCursor)
            for how in ("setToolTip", "setAccessibleName"):
                set_caption(tile, how, msg(name))
            if menu:
                tile.clicked.connect(menu.close)
            tile.clicked.connect(lambda _=False, chosen=style: (pick(chosen), self.mark()))
            tile.installEventFilter(self)
            self.tiles[style] = tile
            grid.addWidget(tile, n // ACROSS, n % ACROSS)
        self.dress()
        if menu:
            menu.aboutToShow.connect(self.dress)

    def mark(self):
        now = self.current() if self.current else None
        for style, tile in self.tiles.items():
            tile.setChecked(style == now)

    def dress(self):
        from app import pro
        colours = self.colours = menu_colours(self.menu.parentWidget() if self.menu and self.menu.parentWidget() else self)
        self.slides = sample_slides(colours, self.devicePixelRatioF())
        for style, tile in self.tiles.items():
            tile.setIcon(QIcon(self.picture(style)))
            words = str(msg(TRANSITIONS[style])) + (" · " + pro.MARK if style in pro.TRANSITIONS else "")
            if style in pro.TRANSITIONS:
                tile.setToolTip(f"{msg(TRANSITIONS[style])}  ·  {pro.mark()}")
            tile.setText(tile.fontMetrics().elidedText(words, Qt.TextElideMode.ElideRight, tile.width() - 6))
        self.mark()
        self.setStyleSheet(f"""
            QWidget#transitionGrid {{background:transparent;}}
            QToolButton#transitionTile {{background:transparent;color:{colours['ink']};border:1px solid transparent;border-radius:3px;
                                         font-size:11px;padding:6px 2px 4px 2px;}}
            QToolButton#transitionTile:hover, QToolButton#transitionTile:focus {{background:{colours['hover']};}}
            QToolButton#transitionTile:checked {{border-color:{colours['accent']};color:{colours['accent']};}}
        """)

    def picture(self, style, t=.45):
        return transition_picture(style, self.colours, self.devicePixelRatioF(), t, self.slides)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Enter, QEvent.Type.FocusIn):
            self.stop()
            self.moving = next((style for style, tile in self.tiles.items() if tile is watched), None)
            if self.moving not in (None, "none"):
                self.began = time.monotonic()
                self.clock.start()
        elif event.type() in (QEvent.Type.Leave, QEvent.Type.FocusOut, QEvent.Type.Hide):
            self.stop()
        return super().eventFilter(watched, event)

    def play(self):
        """The change itself, once a moment, while the pointer is on it."""
        length, curve = transition_timing(self.moving)
        length *= 1.2
        spent = (time.monotonic() - self.began) * 1000 % (length + 900)
        t = QEasingCurve(curve).valueForProgress(min(1.0, spent / length))
        self.tiles[self.moving].setIcon(QIcon(self.picture(self.moving, t)))

    def stop(self):
        self.clock.stop()
        if self.moving is not None:
            self.tiles[self.moving].setIcon(QIcon(self.picture(self.moving)))
            self.moving = None


def add_transition_grid(menu, pick, current=None):
    holder = QWidgetAction(menu)
    grid = TransitionGrid(menu, pick, current, menu)
    holder.setDefaultWidget(grid)
    menu.addAction(holder)
    return grid
