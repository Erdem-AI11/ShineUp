"""The window of a ready-made diagram: the kinds as pictures, the list on the left, the diagram itself on the right."""
from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QTextCursor
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QToolButton, QVBoxLayout, QWidget

from app import diagrams
from app.core import localized_widget, msg, set_caption
from app.graphics import vector_path
from app.widgets.tool_parts import ToolWindow

PICTURE = QSize(60, 36)
SAMPLE = {"radial": 6, "tree": 0, "venn": 3, "matrix": 4, "grid": 6, "cycle": 4, "process": 3, "steps": 3}


def kind_picture(kind, colours, ratio=1.0):
    """The diagram drawn small, without words."""
    picture = QPixmap(PICTURE * ratio)
    picture.setDevicePixelRatio(ratio)
    picture.fill(Qt.GlobalColor.transparent)
    lines = [(0, "a"), (1, "b"), (1, "c"), (1, "d")] if kind == "tree" else [(0, "a")] * SAMPLE.get(kind, 4)
    theme = diagrams_theme()
    accent, ink = QColor(colours["accent"]), QColor(colours["ink"])
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    for item in diagrams.build(kind, lines, theme, (2, 2, PICTURE.width() - 4, PICTURE.height() - 4)):
        colour = QColor(accent if item.get("role") == "accent" else ink)
        if item["type"] == "text":           # words: two short lines
            for n in range(2):
                wide = item["w"] * (.8 if n == 0 else .55)
                left = item["x"] if item["alignment"] == "left" else item["x"] + (item["w"] - wide) / 2
                if kind != "venn":
                    top = item["y"] + (item["h"] / 2 - 2 if kind == "pyramid" else 1)
                    painter.fillRect(QRectF(left, top + n * 4, wide, 1.5), QColor(ink.red(), ink.green(), ink.blue(), 130))
            continue
        colour.setAlphaF(item["opacity"] / 100 if item.get("role") == "accent" else .4)
        painter.fillPath(vector_path(item), colour)
    painter.end()
    return picture


def diagrams_theme():
    from app.themes import theme
    return theme("minimal")


class ListField(QPlainTextEdit):
    """One item on each line; Tab puts it under the one above, Shift+Tab takes it back."""

    def __init__(self, text):
        super().__init__(text)
        self.setTabStopDistance(24)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self.shift(event.key() == Qt.Key.Key_Tab)
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers():
            line = self.textCursor().block().text()
            self.textCursor().insertText("\n" + "\t" * (len(line) - len(line.lstrip("\t"))))
            self.ensureCursorVisible()
            return
        super().keyPressEvent(event)

    def shift(self, deeper):
        cursor = self.textCursor()
        document = self.document()
        first, last = document.findBlock(cursor.selectionStart()), document.findBlock(cursor.selectionEnd())
        cursor.beginEditBlock()
        for number in range(first.blockNumber(), last.blockNumber() + 1):
            at = QTextCursor(document.findBlockByNumber(number))
            if deeper:
                at.insertText("\t")
            elif at.block().text()[:1] in ("\t", " "):
                at.deleteChar()
        cursor.endEditBlock()


class Preview(QWidget):
    def __init__(self, shape):
        super().__init__()
        self.picture, self.shape = None, shape
        self.setMinimumSize(480, 280)

    def paintEvent(self, _event):
        if self.picture is None:
            return
        size = QSize(*self.shape).scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        box = QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2, size.width(), size.height())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(box, self.picture)
        painter.end()


class DiagramWindow(ToolWindow):
    def __init__(self, parent, kind, lines, box, before):
        super().__init__(parent, "Diagram")
        self.setObjectName("diagramWindow")
        self.kind, self.box, self.before, self.items = kind, box, before, []
        self.draw, self.renderer = parent.video_canvas()
        page = parent.slide_canvas
        self.page = {"background": page.background, "background_image": page.background_image,
                     "background_style": getattr(page, "background_style", None), "size": parent.design_pages[parent.design_index].get("size")}
        self.page = {**{k: v for k, v in parent.design_pages[parent.design_index].items() if k not in ("items",)}, **self.page}
        self.theme = parent.diagram_theme()
        self.slide = page.slide_w, page.slide_h
        self.grid = QGridLayout()
        self.grid.setSpacing(4)
        self.tiles = {}
        for n, one in enumerate(diagrams.KINDS):
            tile = self.tiles[one] = QToolButton(self)
            tile.setObjectName("diagramTile")
            tile.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            tile.setIconSize(PICTURE)
            tile.setFixedHeight(72)
            tile.setMinimumWidth(128)
            tile.setCheckable(True)
            tile.setAutoExclusive(True)
            tile.setCursor(Qt.CursorShape.PointingHandCursor)
            tile.setIcon(QIcon(kind_picture(one, self.colors, self.devicePixelRatioF())))
            for how in ("setText", "setToolTip", "setAccessibleName"):
                set_caption(tile, how, msg(diagrams.NAMES[one]))
            tile.setText(tile.fontMetrics().elidedText(str(msg(diagrams.NAMES[one])), Qt.TextElideMode.ElideRight, 116))
            tile.setChecked(one == kind)
            tile.clicked.connect(lambda _=False, name=one: self.choose(name))
            self.grid.addWidget(tile, n // 6, n % 6)
        self.body.addLayout(self.grid)
        pair = QHBoxLayout()
        pair.setSpacing(20)
        left = QVBoxLayout()
        left.setSpacing(8)
        self.field = ListField(diagrams.write_lines(lines))
        self.field.setObjectName("diagramLines")
        self.field.setFixedWidth(270)
        set_caption(self.field, "setPlaceholderText", msg("One item on each line. Tab puts it under the one above."))
        set_caption(self.field, "setAccessibleName", msg("One item on each line. Tab puts it under the one above."))
        left.addWidget(self.field, 1)
        self.note = QLabel()
        self.note.setObjectName("toolMuted")
        self.note.setWordWrap(True)
        self.note.setFixedWidth(270)
        left.addWidget(self.note)
        pair.addLayout(left)
        self.view = Preview((round(self.slide[0]), round(self.slide[1])))
        pair.addWidget(self.view, 1)
        self.body.addLayout(pair, 1)
        foot = QHBoxLayout()
        foot.addStretch()
        self.finish = localized_widget(QPushButton, msg("Apply" if before else "Add to slide"))
        self.finish.setObjectName("primary")
        self.finish.clicked.connect(self.take)
        cancel = localized_widget(QPushButton, msg("Cancel"))
        cancel.clicked.connect(self.reject)
        for button in (self.finish, cancel):
            button.setAutoDefault(False)
            foot.addWidget(button)
        self.body.addLayout(foot)
        c = self.colors
        self.setStyleSheet(self.styleSheet() + f"""
            QToolButton#diagramTile {{background:transparent;color:{c['ink']};border:1px solid transparent;border-radius:3px;
                                      font-size:12px;padding:6px 2px 4px 2px;}}
            QToolButton#diagramTile:hover, QToolButton#diagramTile:focus {{background:{c['hover']};}}
            QToolButton#diagramTile:checked {{border-color:{c['accent']};color:{c['accent']};}}
        """)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(120)
        self.wait.timeout.connect(self.changed)
        self.field.textChanged.connect(self.wait.start)
        self.changed()
        self.field.setFocus()
        self.field.moveCursor(QTextCursor.MoveOperation.End)

    def choose(self, kind):
        self.kind = kind
        self.changed()

    def changed(self):
        self.wait.stop()
        lines = diagrams.read_lines(self.field.toPlainText())
        # Before anything is written the diagram stands there with numbers in it.
        shown = lines or [(0 if self.kind != "tree" or n == 1 else 1, str(n)) for n in range(1, 5)]
        self.renderer.set_slide_size(self.page)
        self.items = diagrams.build(self.kind, shown, self.theme, self.box, self.renderer, self.before)
        most = diagrams.MOST[self.kind]
        self.note.setText(str(msg("At most {0}.", most)) if diagrams.count(self.kind, lines) > most else "")
        self.finish.setEnabled(bool(lines))
        ratio = self.devicePixelRatioF()
        width = max(480, self.view.width()) * ratio
        self.view.picture = self.draw({**self.page, "items": self.items}, {}, None, (round(width), round(width)))
        self.view.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.wait.start()

    def take(self):
        self.changed()
        if self.finish.isEnabled():
            self.accept()
