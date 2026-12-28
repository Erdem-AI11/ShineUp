"""The icon library beside the slide: a search line, the subjects as small signs, and the icons under them.

Everything is painted by hand and only what is in view, so five thousand icons scroll as lightly as fifty. A click
puts an icon on the slide, dragging puts it where it is let go."""
from PySide6.QtCore import QEvent, QMimeData, QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QPainter, QPen, QPixmap, QPixmapCache
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractScrollArea, QApplication, QButtonGroup, QHBoxLayout, QLabel, QLineEdit, QToolButton,
    QToolTip, QVBoxLayout, QWidget,
)

from app import icon_library as library
from app.core import current_language, localized_widget, msg, set_caption
from app.design import CORNER, NOTE, SCROLL, SMALL, face, tokens
from app.widgets.inspector_controls import SliderField, swatch_icon

COLUMNS, ROW, HEAD, SIGN = 5, 54, 34, 27          # icons beside each other, a row's height, a heading's, an icon
RECENT = 10
# The signs over the grid: each opens the library at its first subject.
SUBJECTS = (("School", "school"), ("Science", "atom"), ("Nature", "leaf"), ("People", "mood-smile"), ("Sport", "ball-football"),
            ("Food", "apple"), ("Transport", "car"), ("Art and music", "music"), ("Business", "briefcase"),
            ("Technology", "device-laptop"), ("Signs", "star"))


def paint_icon(painter, box, name, filled, color):
    """An icon in a square of the interface, its lines a little finer than on the slide."""
    ratio = painter.device().devicePixelRatioF() or 1.0
    size = round(box.width() * ratio)
    key = f"icon/{name}/{int(filled)}/{QColor(color).rgba()}/{size}"
    picture = QPixmap()
    if not QPixmapCache.find(key, picture):
        picture = QPixmap(size, size)
        picture.fill(Qt.GlobalColor.transparent)
        lines, solid = library.drawing(name, filled)
        inner = QPainter(picture)
        inner.setRenderHint(QPainter.RenderHint.Antialiasing)
        inner.scale(size / library.GRID, size / library.GRID)
        inner.fillPath(solid, QColor(color))
        if not lines.isEmpty():
            inner.strokePath(lines, QPen(QColor(color), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        inner.end()
        QPixmapCache.insert(key, picture)
    whole = QPixmap(picture)
    whole.setDevicePixelRatio(ratio)
    # On whole screen points, so no line is smeared over two.
    painter.drawPixmap(QRectF(round(box.x() * ratio) / ratio, round(box.y() * ratio) / ratio, size / ratio, size / ratio),
                       whole, QRectF(0, 0, size, size))


class IconGrid(QAbstractScrollArea):
    touch_way = "lift"                   # see app.touch
    picked = Signal(str)
    subjectChanged = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("iconGrid")
        self.setFrameShape(QAbstractScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setMouseTracking(True)
        self.viewport().setAutoFillBackground(False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(str(msg("Icons")))
        self.filled = False
        self.parts = []              # (title or "", names)
        self.places = []             # (top, title, names) from the first row down
        self.tall = 0
        self.near = self.at = self.held = None      # under the pointer, reached with the arrow keys, pressed
        self.verticalScrollBar().valueChanged.connect(self._scrolled)

    # ----- what is shown
    def show_parts(self, parts, keep=False):
        place = self.verticalScrollBar().value() if keep else 0
        self.parts = [(title, list(names)) for title, names in parts if names]
        self.near = self.at = self.held = None
        self.arrange()
        self.verticalScrollBar().setValue(place)
        self.viewport().update()
        self._scrolled()

    def arrange(self):
        self.places, top = [], 0
        for title, names in self.parts:
            head = HEAD if title else 0
            self.places.append((top, title, names))
            top += head + -(-len(names) // COLUMNS) * ROW + (6 if title else 0)
        self.tall = top
        bar = self.verticalScrollBar()
        bar.setPageStep(self.viewport().height())
        bar.setSingleStep(ROW // 2)
        bar.setRange(0, max(0, top - self.viewport().height()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def wide(self):
        return self.viewport().width() / COLUMNS

    def tiles(self, first=None, last=None):
        """Every icon with its place in the whole list, or only those between two heights."""
        for top, title, names in self.places:
            top += HEAD if title else 0
            for number in range(len(names)):
                y = top + number // COLUMNS * ROW
                if first is not None and (y + ROW < first or y > last):
                    continue
                yield (title, number), names[number], QRectF(number % COLUMNS * self.wide(), y, self.wide(), ROW)

    def tile_at(self, point):
        y = point.y() + self.verticalScrollBar().value()
        for where, name, box in self.tiles(y, y):
            if box.contains(point.x(), y):
                return where, name, box
        return None

    def _scrolled(self, *_):
        self.near = None
        here = self.verticalScrollBar().value() + HEAD
        title = ""
        for top, name, _names in self.places:
            if top <= here:
                title = name
        self.subjectChanged.emit(title)

    def go_to(self, title):
        for top, name, _names in self.places:
            if name == title:
                self.verticalScrollBar().setValue(top)
                return

    # ----- drawing
    def paintEvent(self, _event):
        colours = tokens(self)
        painter = QPainter(self.viewport())
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        shift = self.verticalScrollBar().value()
        first, last = shift, shift + self.viewport().height()
        painter.setFont(face(NOTE, True))
        for top, title, _names in self.places:
            if title and top + HEAD >= first and top <= last:
                painter.setPen(QColor(colours["muted"]))
                painter.drawText(QRectF(8, top - shift, self.viewport().width() - 8, HEAD - 4),
                                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, str(msg(title)))
        for where, name, box in self.tiles(first, last):
            box = box.translated(0, -shift)
            lit = where == self.near or where == self.held
            if lit:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(colours["field_over" if where == self.held else "field"]))
                painter.drawRoundedRect(box.adjusted(2, 2, -2, -2), CORNER, CORNER)
            if where == self.at and self.hasFocus():
                painter.setPen(QPen(QColor(colours["mark"]), 1))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(box.adjusted(2.5, 2.5, -2.5, -2.5), CORNER, CORNER)
            middle = box.center()
            paint_icon(painter, QRectF(middle.x() - SIGN / 2, middle.y() - SIGN / 2, SIGN, SIGN), name, self.filled, colours["ink"])
        if not self.places:
            painter.setPen(QColor(colours["muted"]))
            painter.setFont(face(SMALL))
            painter.drawText(QRectF(8, 18, self.viewport().width() - 16, 80),
                             Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                             str(msg("Nothing here matches. Try another word.")))
        painter.end()

    # ----- pointer
    def mouseMoveEvent(self, event):
        point = event.position()
        if self.held and event.buttons() & Qt.MouseButton.LeftButton:
            if (point - self.pressed_at).manhattanLength() >= QApplication.startDragDistance():
                name, self.held = self.held_name, None
                self.viewport().update()
                self.drag(name)
            return
        found = self.tile_at(point)
        where = found[0] if found else None
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if found else Qt.CursorShape.ArrowCursor)
        if where != self.near:
            self.near = where
            self.viewport().update()

    def drag(self, name):
        mime = QMimeData()
        mime.setData(library.MIME, name.encode("utf-8"))
        carried = QDrag(self)
        carried.setMimeData(mime)
        ratio = self.devicePixelRatioF()
        picture = QPixmap(round(56 * ratio), round(56 * ratio))
        picture.setDevicePixelRatio(ratio)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_icon(painter, QRectF(4, 4, 48, 48), name, self.filled, self.drag_colour())
        painter.end()
        carried.setPixmap(picture)
        carried.setHotSpot(QPoint(28, 28))
        carried.exec(Qt.DropAction.CopyAction)

    def drag_colour(self):
        return tokens(self)["accent"]

    def mousePressEvent(self, event):
        found = self.tile_at(event.position()) if event.button() == Qt.MouseButton.LeftButton else None
        if found:
            self.held, self.held_name, self.pressed_at = found[0], found[1], event.position()
            self.at = found[0]
            self.viewport().update()

    def mouseReleaseEvent(self, event):
        held, self.held = self.held, None
        found = self.tile_at(event.position())
        self.viewport().update()
        if held and found and found[0] == held:
            self.picked.emit(found[1])

    def viewportEvent(self, event):
        if event.type() == QEvent.Type.Leave and self.near is not None:
            self.near = None
            self.viewport().update()
        elif event.type() == QEvent.Type.ToolTip:
            found = self.tile_at(event.pos())
            if found:
                box = found[2].translated(0, -self.verticalScrollBar().value()).toRect()
                QToolTip.showText(event.globalPos(), library.title(found[1], current_language()), self.viewport(), box)
            else:
                QToolTip.hideText()
            return True
        return super().viewportEvent(event)

    # ----- keyboard
    def keyPressEvent(self, event):
        every = list(self.tiles())
        if not every:
            return super().keyPressEvent(event)
        places = [where for where, _name, _box in every]
        now = places.index(self.at) if self.at in places else -1
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            if now >= 0:
                self.picked.emit(every[now][1])
            return
        if key == Qt.Key.Key_Right:
            goal = now + 1
        elif key == Qt.Key.Key_Left:
            goal = max(0, now - 1)
        elif key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            if now < 0:
                goal = 0
            else:
                here, goal = every[now][2], now
                down = key == Qt.Key.Key_Down
                rows = [n for n, (_w, _n, box) in enumerate(every) if (box.top() > here.top() + 1 if down else box.top() < here.top() - 1)]
                if rows:
                    level = every[rows[0] if down else rows[-1]][2].top()
                    goal = min((n for n in rows if abs(every[n][2].top() - level) < 1),
                               key=lambda n: abs(every[n][2].x() - here.x()))
        else:
            return super().keyPressEvent(event)
        goal = min(goal, len(every) - 1)
        self.at, box, bar = places[goal], every[goal][2], self.verticalScrollBar()
        if box.top() < bar.value():
            bar.setValue(round(box.top() - 4))
        elif box.bottom() > bar.value() + self.viewport().height():
            bar.setValue(round(box.bottom() - self.viewport().height() + 4))
        self.viewport().update()


class SubjectRow(QWidget):
    """The subjects as small signs in one line; the one in view stands in full ink over a short line."""
    touch_way = "pass"                   # see app.touch
    chosen = Signal(str)

    def __init__(self):
        super().__init__()
        self.setFixedHeight(34)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.current, self.near = "", -1
        self.setAccessibleName(str(msg("Subjects")))

    def number_at(self, x):
        return max(0, min(len(SUBJECTS) - 1, int(x / max(1, self.width()) * len(SUBJECTS))))

    def show_subject(self, title):
        order = [name for name, _names in library.sections()]
        firsts = [name for name, _sign in SUBJECTS]
        current = ""
        for name in order[:order.index(title) + 1] if title in order else ():
            if name in firsts:
                current = name
        if current != self.current:
            self.current = current
            self.update()

    def paintEvent(self, _event):
        colours, painter = tokens(self), QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        wide = self.width() / len(SUBJECTS)
        for number, (title, sign) in enumerate(SUBJECTS):
            on = self.current == title
            middle = (number + .5) * wide
            tone = colours["ink"] if on or number == self.near else colours["muted"]
            paint_icon(painter, QRectF(middle - 9, 6, 18, 18), sign, False, tone)
            if on:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(colours["ink"]))
                painter.drawRoundedRect(QRectF(middle - 8, 30, 16, 2), 1, 1)
        painter.end()

    def mouseMoveEvent(self, event):
        near = self.number_at(event.position().x())
        if near != self.near:
            self.near = near
            self.update()

    def leaveEvent(self, _event):
        self.near = -1
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.chosen.emit(SUBJECTS[self.number_at(event.position().x())][0])

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            QToolTip.showText(event.globalPos(), str(msg(SUBJECTS[self.number_at(event.pos().x())][0])), self)
            return True
        return super().event(event)


class LookKey(QAbstractButton):
    """One of the two looks, drawn as a star with a line or a full one."""

    def __init__(self, filled, caption):
        super().__init__()
        self.filled = filled
        self.setCheckable(True)
        self.setFixedSize(32, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        set_caption(self, "setToolTip", msg(caption))
        set_caption(self, "setAccessibleName", msg(caption))

    def paintEvent(self, _event):
        colours, painter = tokens(self), QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        if self.isChecked() or self.underMouse():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colours["field_over" if self.isChecked() else "field"]))
            painter.drawRoundedRect(QRectF(self.rect()), CORNER, CORNER)
        paint_icon(painter, QRectF(7, 5, 18, 18), "star", self.filled, colours["ink" if self.isChecked() else "muted"])
        painter.end()


class IconControls(QWidget):
    """An icon's line thickness, and another icon in its place."""
    weightChanged = Signal(int)

    def __init__(self, change_button=None):
        super().__init__()
        self.setObjectName("contextField")
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        if change_button is not None:
            column.addWidget(change_button)
        self.weight = SliderField("Thickness", *library.WEIGHTS, "%")
        self.weight.valueChanged.connect(self.weightChanged)
        column.addWidget(self.weight)

    def show_item(self, item):
        blocked = self.weight.blockSignals(True)
        self.weight.setValue(item.get("icon_weight", 100))
        self.weight.blockSignals(blocked)
        # A filled drawing has no lines to make thicker.
        self.weight.setVisible(not (item.get("icon_style") == "filled" and library.has_filled(item.get("icon", ""))))
        self.setEnabled(not item.get("locked"))


class IconPicker(QWidget):
    picked = Signal(str, bool)
    weightChanged = Signal(int)
    colourWanted = Signal()
    closeWanted = Signal()

    def __init__(self, recent=(), filled=False):
        super().__init__()
        self.setObjectName("effectSettings")
        self.recent = [name for name in recent if library.there(name)][:RECENT]
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(4)
        self.field = QLineEdit()
        self.field.setObjectName("iconSearch")
        self.field.setClearButtonEnabled(True)
        self.field.setFixedHeight(34)
        set_caption(self.field, "setPlaceholderText", msg("Search icons"))
        set_caption(self.field, "setAccessibleName", msg("Search icons"))
        self.field.textChanged.connect(lambda _text: self.refresh())
        self.field.returnPressed.connect(self.take_first)
        top.addWidget(self.field, 1)
        top.addSpacing(4)
        self.looks = QButtonGroup(self)
        for number, caption in enumerate(("Line", "Filled")):
            key = LookKey(bool(number), caption)
            self.looks.addButton(key, number)
            top.addWidget(key)
        self.looks.button(int(bool(filled))).setChecked(True)
        self.looks.idClicked.connect(self.change_look)
        column.addLayout(top)
        self.subjects = SubjectRow()
        column.addWidget(self.subjects)
        self.grid = IconGrid()
        self.grid.filled = bool(filled)
        self.grid.picked.connect(self.take)
        self.grid.subjectChanged.connect(self.subjects.show_subject)
        self.subjects.chosen.connect(self.open_subject)
        column.addWidget(self.grid, 1)
        # What the chosen icon looks like: here as well, for this panel lies over the properties.
        self.foot = QWidget()
        self.foot.setObjectName("effectRow")
        row = QHBoxLayout(self.foot)
        row.setContentsMargins(0, 4, 0, 0)
        row.setSpacing(12)
        self.colour = QToolButton()
        self.colour.setObjectName("effectSwatch")
        self.colour.setFixedSize(38, 34)
        self.colour.setIconSize(QSize(20, 20))
        self.colour.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(self.colour, "setToolTip", msg("Color"))
        set_caption(self.colour, "setAccessibleName", msg("Color"))
        self.colour.clicked.connect(self.colourWanted)
        self.controls = IconControls()
        self.controls.weightChanged.connect(self.weightChanged)
        row.addWidget(self.colour, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.controls, 1)
        column.addWidget(self.foot)
        self.foot.hide()
        self.refresh()

    @property
    def filled(self):
        return self.looks.checkedId() == 1

    def refresh(self, keep=False):
        text = self.field.text().strip()
        self.subjects.setVisible(not text)
        if text:
            self.grid.show_parts([("", library.search(text, current_language(), self.filled))], keep)
            return
        fits = lambda names: [name for name in names if not self.filled or library.has_filled(name)]
        parts = [("Recently used", fits(self.recent))] if self.recent else []
        self.grid.show_parts([*parts, *((title, fits(names)) for title, names in library.sections())], keep)

    def change_look(self, _number):
        self.grid.filled = self.filled
        self.refresh()

    def open_subject(self, title):
        self.grid.go_to(title)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if self.field.text():
                self.field.clear()
            else:
                self.closeWanted.emit()
        elif event.key() == Qt.Key.Key_Down and self.field.hasFocus():
            self.grid.setFocus(Qt.FocusReason.TabFocusReason)
            self.grid.keyPressEvent(event)
        else:
            super().keyPressEvent(event)

    def take_first(self):
        first = next(iter(self.grid.tiles()), None)
        if self.field.text().strip() and first:
            self.take(first[1])

    def take(self, name):
        self.picked.emit(name, self.filled)

    def remember(self, name):
        """Used icons come first the next time; the list under the pointer does not jump now."""
        self.recent = [name, *(other for other in self.recent if other != name)][:RECENT]

    def show_item(self, item):
        """The chosen icon's colour and thickness under the grid, or nothing when none is chosen."""
        self.foot.setVisible(item is not None)
        if item is not None:
            self.colour.setIcon(swatch_icon(item["color"]))
            self.colour.setEnabled(not item.get("locked"))
            self.controls.show_item(item)

    def restyle(self):
        colours = tokens(self)
        self.field.setStyleSheet(
            f"QLineEdit#iconSearch {{background:{colours['field']};color:{colours['ink']};border:1px solid {colours['field']};"
            f"border-radius:{CORNER}px;padding:0 8px;font-size:13px;selection-background-color:{colours['accent']};selection-color:#ffffff;}}"
            f"QLineEdit#iconSearch:focus {{border-color:{colours['accent']};}}")
        self.grid.setStyleSheet("QAbstractScrollArea#iconGrid {background:transparent;border:0;}" + SCROLL
                                + "QScrollBar:vertical, QWidget#qt_scrollarea_vcontainer {background:transparent;}")
        self.update()
