"""What a new presentation can start from, in a window over the app: an empty one, code, a file, or a template.

The home page's own tiles, in lines that share their edges; the empty presentation is the one large block."""
from PySide6.QtCore import QEvent, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from app import design
from app.core import msg, set_caption
from app.widgets.home_list import StartTile, Words
from app.widgets.presentations_page import Title
from app.widgets.tool_parts import icon_button, tool_style


class TemplateTile(StartTile):
    def __init__(self, template_id, name):
        super().__init__(name, "template")
        self.template_id = template_id

    @property
    def preview(self):
        return self.picture

    @preview.setter
    def preview(self, picture):
        self.picture = picture


class TileLines(QWidget):
    """Tiles in lines that fill the width: four, three or two beside each other."""
    SPACE = 14

    def __init__(self, tiles, led=False):
        super().__init__()
        self.tiles, self.led, self.places = tiles, led, []
        for number, tile in enumerate(tiles):
            tile.setParent(self)
            tile.moved.connect(lambda across, down, n=number: self.step(n, across, down))

    @staticmethod
    def across(width):
        return 4 if width >= 700 else 3 if width >= 520 else 2

    def block(self, count):
        """How many places the first tile takes: what the others leave of a line, or a line of its own."""
        if not self.led:
            return 1
        spare = count - (len(self.tiles) - 1) % count
        return spare

    def arrange(self):
        count, space, m = self.across(self.width()), self.SPACE, StartTile.MARGIN
        wide = (self.width() - 2 - (count - 1) * space) // count          # a pixel at both ends for the line round a tile
        tall = round(wide * 9 / 16)
        line, column, self.places = 0, 0, []
        for number, tile in enumerate(self.tiles):
            broad = self.block(count) if not number else 1
            if self.led and not number:
                tile.size_to(broad * wide + (broad - 1) * space, tall + StartTile.FOOT - 4)
            else:
                tile.size_to(wide, tall)
            if column + broad > count:
                line, column = line + 1, 0
            tile.move(1 + column * (wide + space) - m, line * (tall + StartTile.FOOT + space))
            self.places.append((line, column))
            column += broad
        self.setFixedHeight(self.height_for(self.width()))

    def height_for(self, width):
        """How tall the lines stand in a width."""
        count = self.across(width)
        tall = round((width - 2 - (count - 1) * self.SPACE) // count * 9 / 16)
        lines = -(-(self.block(count) + len(self.tiles) - 1) // count)
        return StartTile.MARGIN + lines * (tall + StartTile.FOOT + self.SPACE) - self.SPACE

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.arrange()

    def step(self, number, across, down):
        if across:
            goal = number + across
        else:
            line, column = self.places[number]
            near = [n for n, (l, _c) in enumerate(self.places) if l == line + down]
            goal = min(near, key=lambda n: abs(self.places[n][1] - column)) if near else -1
        if 0 <= goal < len(self.tiles):
            self.tiles[goal].setFocus(Qt.FocusReason.TabFocusReason)


class CreateWindow(QDialog):
    """Stands in the middle of the app's window, which is dimmed behind it. A click beside it or Esc closes it."""
    WIDE, EDGE, AROUND = 980, 28, 24

    def __init__(self, parent, ways, templates):
        """`ways`: (caption, kind, keys, call), without a call one that is still to come; `templates`: (id, name, call)."""
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(str(msg("What would you like to create?")))
        self.host, self.settings = parent.window(), getattr(parent.window(), "settings", {})
        self._theme_is_light = bool(getattr(self.host, "_theme_is_light", False))
        self.panel = QWidget(self)
        self.panel.setObjectName("toolPlain")
        self.title, self.section = Title(), Words(17)
        set_caption(self.title, "setText", msg("What would you like to create?"))
        set_caption(self.section, "setText", msg("Start from a template"))
        self.choices, self.template_tiles = [], []
        for caption, kind, keys, call in ways:
            tile = StartTile(caption, kind, keys)
            if call is None:
                tile.set_soon()
                self.choices.append(tile)
                continue
            tile.opened.connect(lambda call=call: self.take(call))
            if keys:
                QShortcut(QKeySequence(keys), self).activated.connect(lambda call=call: self.take(call))
            self.choices.append(tile)
        for template_id, name, call in templates:
            tile = TemplateTile(template_id, name)
            tile.opened.connect(lambda call=call: self.take(call))
            self.template_tiles.append(tile)
        self.panel.setStyleSheet(tool_style(design.tokens(self)))
        self.cross = icon_button("close", msg("Close"), self.reject)
        head = QHBoxLayout()
        head.setContentsMargins(self.EDGE, 0, 14, 0)
        head.addWidget(self.title, 1)
        head.addWidget(self.cross)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.verticalScrollBar().setStyleSheet(design.SCROLL)
        self.scroll.setStyleSheet("QScrollArea {background:transparent;}")
        content = QWidget()
        content.setObjectName("toolPlain")
        self.lines = [TileLines(self.choices, led=True), TileLines(self.template_tiles)]
        self.rows = QVBoxLayout(content)
        self.rows.setSpacing(0)
        self.rows.addWidget(self.lines[0])
        self.rows.addSpacing(12)
        self.rows.addWidget(self.section)
        self.rows.addWidget(self.lines[1])
        self.rows.addStretch(1)
        self.scroll.setWidget(content)
        self.scroll.viewport().setAutoFillBackground(False)
        content.setAutoFillBackground(False)
        whole = QVBoxLayout(self.panel)
        whole.setContentsMargins(1, 16, 1, 1)
        whole.setSpacing(4)
        whole.addLayout(head)
        whole.addWidget(self.scroll, 1)
        self.host.installEventFilter(self)

    def take(self, call):
        """What was chosen opens once this window is gone."""
        self.accept()
        QTimer.singleShot(0, self.host, call)

    def place(self):
        self.setGeometry(self.host.geometry())
        wide = min(self.WIDE, self.width() - 2 * self.AROUND)
        edge = self.EDGE if wide >= 560 else 14
        inside = wide - 2 - 2 * edge
        need = 16 + self.title.height() + 5 + sum(line.height_for(inside) for line in self.lines) + 12 + self.section.height() + 18 + 1
        tall = min(need, self.height() - 2 * self.AROUND)
        self.panel.setGeometry((self.width() - wide) // 2, (self.height() - tall) // 2, wide, tall)
        # Known beforehand, not left to the layout: the scroll bar lies in the right margin and the tiles keep their size.
        bar = self.scroll.verticalScrollBar().sizeHint().width() if need > tall else 0
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn if bar else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rows.setContentsMargins(edge, 0, max(0, edge - bar), 18)

    def eventFilter(self, watched, event):
        if watched is self.host and event.type() in (QEvent.Type.Resize, QEvent.Type.Move) and self.isVisible():
            self.place()
        return False

    def showEvent(self, event):
        if not event.spontaneous():
            self.place()
            self.cross.draw()
            from app.message_style import round_corners
            round_corners(self)
            self.choices[0].setFocus(Qt.FocusReason.OtherFocusReason)
        super().showEvent(event)

    def mousePressEvent(self, event):
        if not self.panel.geometry().contains(event.position().toPoint()):
            self.reject()

    def paintEvent(self, _event):
        p, c = QPainter(self), design.tokens(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 110 if c["light"] else 150))
        p.fillRect(self.panel.geometry(), QColor(c["page"]))
        p.setPen(QPen(QColor(c["rule"]), 1))
        p.drawRect(QRectF(self.panel.geometry()).adjusted(.5, .5, -.5, -.5))
        p.end()
