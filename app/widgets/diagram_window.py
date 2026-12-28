"""The window of a ready-made diagram: the kinds as pictures, the list on the left, the diagram itself on the right."""
import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QIcon, QPainter, QPen, QPixmap, QPolygonF, QTextCursor
from PySide6.QtWidgets import (
    QButtonGroup, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QSizePolicy, QStackedWidget, QToolButton,
    QVBoxLayout, QWidget,
)

from app import diagrams
from app.core import localized_widget, msg, presentation_menu, set_caption
from app.graphics import paint_shape, vector_path
from app.widgets.tool_parts import ToolWindow

PICTURE = QSize(60, 36)
SAMPLE = {"radial": 6, "venn": 3, "grid": 6, "process": 3, "steps": 3, "snake": 6, "honeycomb": 7, "gears": 3, "versus": 2, "fishbone": 7,
          "centred": 5, "piccards": 3, "piclist": 3, "picround": 3, "picturns": 3, "target": 3, "ring": 6, "bigarrow": 3, "slices": 5}
TOLD = {"cards", "arrows", "versus"}          # their pictures show a heading's own lines as well
CHIP = QSize(26, 18)


def kind_picture(kind, colours, ratio=1.0):
    """The diagram drawn small, without words."""
    picture = QPixmap(PICTURE * ratio)
    picture.setDevicePixelRatio(ratio)
    picture.fill(Qt.GlobalColor.transparent)
    lines = [(0, "a")] * SAMPLE.get(kind, 4)
    if kind == "tree":
        lines = [(0, "a"), (1, "b"), (1, "c"), (1, "d")]
    elif kind in diagrams.WHOLE:
        lines = [(0, "a"), (1, "b"), (2, "c"), (2, "d"), (1, "e"), (2, "f"), (2, "g")]
    elif kind == "balance":
        lines = [(0, "a"), (1, "b"), (0, "c"), (1, "d"), (1, "e")]
    elif kind in TOLD:
        lines = [one for head in lines for one in (head, (1, "x"))]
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
                    where = item["diagram"].get("way")
                    top = item["y"] + (item["h"] / 2 - 2 if where == "middle" else item["h"] - 6 if where == "bottom" else 1)
                    if item["alignment"] == "right":
                        left = item["x"] + item["w"] - wide
                    painter.fillRect(QRectF(left, top + n * 4, wide, 1.5), QColor(ink.red(), ink.green(), ink.blue(), 130))
            continue
        if item.get("role") == "paper":      # cut out of what is under it
            colour = QColor(colours["panel"])
        else:
            colour.setAlphaF(item["opacity"] / 100 if item.get("role") == "accent" else .22 if item.get("role") == "soft" else .5)
        if item.get("rotation"):
            painter.setPen(QPen(colour, max(1, item["h"])))
            middle, turn = QRectF(item["x"], item["y"], item["w"], item["h"]).center(), math.radians(item["rotation"])
            reach = QPointF(math.cos(turn), math.sin(turn)) * item["w"] / 2
            if item["shape"] == "rectangle":
                painter.drawLine(middle - reach, middle + reach)
                continue
        painter.fillPath(vector_path(item), colour)
        if diagrams.empty_place(item):       # hills and a sun
            x, y, w, h = (item[key] for key in "xywh")
            h *= item["diagram"].get("seen", 1)
            size = min(w, h)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(ink)
            middle, low = x + w / 2, y + h / 2 + size * .24
            painter.drawPolygon(QPolygonF([QPointF(middle - size * .3, low), QPointF(middle - size * .04, low - size * .36),
                                           QPointF(middle + size * .1, low - size * .16), QPointF(middle + size * .18, low - size * .26),
                                           QPointF(middle + size * .32, low)]))
            painter.drawEllipse(QPointF(middle + size * .2, low - size * .44), size * .07, size * .07)
    painter.end()
    return picture


def style_picture(style, theme, ratio=1.0):
    """Three parts in the style's colours, on the slide's own."""
    picture = QPixmap(CHIP * ratio)
    picture.setDevicePixelRatio(ratio)
    picture.fill(QColor(theme["background"]))
    sheet = diagrams._Sheet(theme, "steps")
    for n in range(3):
        sheet.shape("rectangle", 3.5 + n * 7, 4.5, 5, 9, of=n)
    diagrams.paint(sheet.items, style, theme)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    for item in sheet.items:
        if item.get("outline_width"):
            item["outline_width"] = 1
        paint_shape(painter, item, None, False)
    painter.end()
    return picture


def ask_pictures(parent):
    """Picture files the person picks; one that is too large is told about and left out."""
    from app.limits import image_problem
    paths, _ = QFileDialog.getOpenFileNames(parent, str(msg("Add image")), str(Path.home() / "Pictures"),
                                            str(msg("{0} (*.png *.jpg *.jpeg *.webp *.bmp)", msg("Images"))))
    good = []
    for path in paths:
        problem = image_problem(path)
        if problem:
            QMessageBox.warning(parent, str(msg("Add image")), str(problem))
        else:
            good.append(path)
    return good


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
    placeTapped = Signal(int)

    def __init__(self, shape):
        super().__init__()
        self.picture, self.shape, self.places = None, shape, []         # places: the diagram's picture places, as items
        self.setMinimumSize(480, 280)
        self.setMouseTracking(True)

    def place_at(self, spot):
        box = self.page_box()
        scale = box.width() / self.shape[0]
        x, y = (spot.x() - box.x()) / scale, (spot.y() - box.y()) / scale
        return next((item["diagram"]["picture"] for item in self.places
                     if QRectF(item["x"], item["y"], item["w"], item["h"]).contains(x, y)), None)

    def mouseMoveEvent(self, event):
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.place_at(event.position()) is not None else Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        place = self.place_at(event.position())
        if place is not None and event.button() == Qt.MouseButton.LeftButton:
            self.placeTapped.emit(place)

    def page_box(self):
        size = QSize(*self.shape).scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2, size.width(), size.height())

    def paintEvent(self, _event):
        if self.picture is None:
            return
        box = self.page_box()
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.Antialiasing)
        painter.drawImage(box, self.picture)
        painter.translate(box.topLeft())
        painter.scale(box.width() / self.shape[0], box.width() / self.shape[0])
        for item in self.places:
            if diagrams.empty_place(item):
                diagrams.paint_place(painter, item)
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
        self.style_name = before[0]["diagram"].get("style", "theme") if before else "theme"
        self.pictures = {item["diagram"]["picture"]: item for item in before if item["type"] == "image" and "picture" in item["diagram"]}
        self.heads = [words for words, _ in diagrams.heads(lines)]
        tabs = QHBoxLayout()
        tabs.setSpacing(18)
        self.tabs, self.stack = {}, QStackedWidget()
        self.stack.setObjectName("toolPlain")
        self.stack.setFixedHeight(148)
        for name, kinds in diagrams.GROUPS:
            tab = self.tabs[name] = localized_widget(QPushButton, msg(name))
            tab.setObjectName("diagramGroup")
            tab.setCheckable(True)
            tab.setAutoExclusive(True)
            tab.setAutoDefault(False)
            tab.setCursor(Qt.CursorShape.PointingHandCursor)
            tab.setChecked(kind in kinds)
            tab.clicked.connect(lambda _=False, n=len(self.tabs) - 1: self.stack.setCurrentIndex(n))
            tabs.addWidget(tab)
            holder = QWidget()
            holder.setObjectName("toolPlain")
            grid = QGridLayout(holder)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setSpacing(4)
            grid.setAlignment(Qt.AlignmentFlag.AlignTop)
            for column in range(5):
                grid.setColumnStretch(column, 1)
            self.stack.addWidget(holder)
        tabs.addStretch()
        self.body.addLayout(tabs)
        self.body.addWidget(self.stack)
        self.tiles, only = {}, QButtonGroup(self)
        for n, one in [(n, one) for _, kinds in diagrams.GROUPS for n, one in enumerate(kinds)]:
            grid = self.stack.widget(next(g for g, (_, kinds) in enumerate(diagrams.GROUPS) if one in kinds)).layout()
            tile = self.tiles[one] = QToolButton(self)
            only.addButton(tile)
            tile.setObjectName("diagramTile")
            tile.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            tile.setIconSize(PICTURE)
            tile.setFixedHeight(72)
            tile.setMinimumWidth(148)
            tile.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            tile.setCheckable(True)
            tile.setCursor(Qt.CursorShape.PointingHandCursor)
            tile.setIcon(QIcon(kind_picture(one, self.colors, self.devicePixelRatioF())))
            for how in ("setText", "setToolTip", "setAccessibleName"):
                set_caption(tile, how, msg(diagrams.NAMES[one]))
            tile.setText(tile.fontMetrics().elidedText(str(msg(diagrams.NAMES[one])), Qt.TextElideMode.ElideRight, 138))
            tile.setChecked(one == kind)
            tile.clicked.connect(lambda _=False, name=one: self.choose(name))
            grid.addWidget(tile, n // 5, n % 5)
        self.stack.setCurrentIndex(next(n for n, (_, kinds) in enumerate(diagrams.GROUPS) if kind in kinds))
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
        chips, only = QHBoxLayout(), QButtonGroup(self)
        chips.setSpacing(3)
        self.chips = {}
        for one, name in diagrams.STYLES.items():
            chip = self.chips[one] = QToolButton(self)
            only.addButton(chip)
            chip.setObjectName("diagramStyle")
            chip.setIconSize(CHIP)
            chip.setFixedSize(36, 28)
            chip.setCheckable(True)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setIcon(QIcon(style_picture(one, self.theme, self.devicePixelRatioF())))
            for how in ("setToolTip", "setAccessibleName"):
                set_caption(chip, how, msg(name))
            chip.setChecked(one == self.style_name)
            chip.clicked.connect(lambda _=False, name=one: self.choose_style(name))
            chips.addWidget(chip)
        left.addLayout(chips)
        pair.addLayout(left)
        self.view = Preview((round(self.slide[0]), round(self.slide[1])))
        self.view.placeTapped.connect(self.tap_place)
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
            QToolButton#diagramStyle {{background:transparent;border:1px solid {c['rule']};border-radius:3px;padding:0;}}
            QToolButton#diagramStyle:hover, QToolButton#diagramStyle:focus {{border-color:{c['muted']};}}
            QToolButton#diagramStyle:checked {{border:2px solid {c['accent']};}}
            QPushButton#diagramGroup {{background:transparent;color:{c['muted']};border:0;border-bottom:2px solid transparent;border-radius:0;
                                       padding:0 1px;min-height:26px;max-height:26px;}}
            QPushButton#diagramGroup:hover, QPushButton#diagramGroup:focus {{color:{c['ink']};}}
            QPushButton#diagramGroup:checked {{color:{c['ink']};border-bottom-color:{c['accent']};}}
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

    def choose_style(self, name):
        self.style_name = name
        self.changed()

    def tap_place(self, place):
        """An empty place asks for a picture, a filled one for what to do with it."""
        if place not in self.pictures:
            self.fill_place(place)
            return
        menu = presentation_menu(self.view)
        menu.addAction(str(msg("Replace image"))).triggered.connect(lambda: self.fill_place(place))
        menu.addAction(str(msg("Remove image"))).triggered.connect(lambda: self.empty(place))
        menu.popup(QCursor.pos())

    def fill_place(self, place):
        paths = ask_pictures(self)
        places = sorted(item["diagram"]["picture"] for item in self.view.places)
        free = [place, *(n for n in places if n > place and n not in self.pictures)]
        self.pictures.update(zip(free, paths))
        if paths:
            self.changed()

    def empty(self, place):
        self.pictures.pop(place, None)
        self.changed()

    def changed(self):
        self.wait.stop()
        lines = diagrams.read_lines(self.field.toPlainText())
        heads = [words for words, _ in diagrams.heads(lines)]
        if heads:                      # an emptied field keeps them until something is written again
            if self.heads and self.kind != "picbig":
                self.pictures = diagrams.follow(self.pictures, self.heads, heads)
            self.heads = heads
        # Before anything is written the diagram stands there with numbers in it.
        most = diagrams.MOST[self.kind]
        shown = lines or [(0 if self.kind not in diagrams.WHOLE or n == 1 else 1, str(n)) for n in range(1, min(most, 4) + 1)]
        self.renderer.set_slide_size(self.page)
        self.items = diagrams.build(self.kind, shown, self.theme, self.box, self.renderer, self.before, self.style_name,
                                    self.pictures if self.kind in diagrams.PICTURED else None)
        self.view.places = [item for item in self.items if "picture" in item["diagram"]]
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
