"""What the presentation's tool windows are made of: the window itself, slides to tap, a slide whose
objects can be tapped, and a number set with − and +. All in the "Atölye" greys (app/design.py)."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from app.core import APP_DIR, localized_widget, msg, set_caption
from app.design import CORNER, NOTE, SCROLL, face, tokens
from app.slide_size import slide_size


def tool_style(c):
    arrow = (APP_DIR / "assets" / "ui" / f"chevron-down-{'light' if c['light'] else 'dark'}.svg").as_posix()
    tick = (APP_DIR / "assets" / "ui" / "check-white.svg").as_posix()
    up = arrow.replace("chevron-down", "chevron-up")
    faint = "#a9aeb5" if c["light"] else "#62676f"
    return f"""
        QDialog {{background:{c['panel']};}}
        QLabel,QCheckBox {{background:transparent;color:{c['ink']};font-size:13px;}}
        QLabel#toolTitle {{font-size:15px;font-weight:600;}}
        QLabel#toolMuted,QLabel#hint {{color:{c['muted']};}}
        QLabel#toolError {{color:#d9534f;}}
        QLabel:disabled,QCheckBox:disabled {{color:{faint};}}
        QCheckBox {{spacing:9px;min-height:26px;}}
        QCheckBox::indicator {{width:16px;height:16px;border:1px solid {c['muted']};border-radius:{CORNER}px;background:transparent;}}
        QCheckBox::indicator:checked {{background:{c['accent']};border-color:{c['accent']};image:url({tick});}}
        QCheckBox::indicator:disabled {{border-color:{faint};}}
        QListWidget,QTextEdit,QPlainTextEdit,QLineEdit,QComboBox,QAbstractSpinBox {{background:{c['field']};color:{c['ink']};border:1px solid {c['field']};
            border-radius:{CORNER}px;font-size:13px;selection-background-color:{c['accent']};selection-color:#ffffff;}}
        QListWidget,QTextEdit,QPlainTextEdit {{padding:6px;outline:0;}}
        QLineEdit,QComboBox {{padding:0 10px;min-height:32px;}}
        QSpinBox,QDoubleSpinBox {{padding:0 4px 0 10px;min-height:32px;}}
        QSpinBox QLineEdit,QDoubleSpinBox QLineEdit {{padding:0;min-height:0;border:0;background:transparent;}}
        QLineEdit:focus,QTextEdit:focus,QPlainTextEdit:focus,QAbstractSpinBox:focus,QComboBox:focus {{border-color:{c['accent']};}}
        QListWidget::item {{padding:6px;border-radius:{CORNER}px;color:{c['ink']};}}
        QListWidget::item:selected {{background:{c['field_over']};color:{c['ink']};}}
        QSpinBox::up-button,QDoubleSpinBox::up-button,QSpinBox::down-button,QDoubleSpinBox::down-button {{border:0;
            background:transparent;width:26px;}}
        QSpinBox::up-arrow,QDoubleSpinBox::up-arrow {{image:url({up});width:12px;height:12px;}}
        QSpinBox::down-arrow,QDoubleSpinBox::down-arrow {{image:url({arrow});width:12px;height:12px;}}
        QComboBox::drop-down {{border:0;width:26px;}}
        QComboBox::down-arrow {{image:url({arrow});width:12px;height:12px;}}
        QComboBox QAbstractItemView {{background:{c['page']};color:{c['ink']};border:1px solid {c['rule']};border-radius:0;outline:0;
            selection-background-color:{c['field']};selection-color:{c['ink']};}}
        QPushButton {{background:{c['field']};color:{c['ink']};border:0;border-radius:{CORNER}px;padding:0 16px;
            min-height:34px;max-height:34px;font-size:13px;font-weight:600;}}
        QPushButton:hover {{background:{c['field_over']};}}
        QPushButton#primary {{background:{c['accent']};color:#ffffff;}}
        QPushButton#primary:hover {{background:{c['accent_over']};}}
        QPushButton:disabled,QPushButton#primary:disabled {{background:{c['field']};color:{faint};}}
        QPushButton#pick {{padding:0 8px;}}
        QPushButton#pick:checked {{background:{c['ink']};color:{c['panel']};}}
        QPushButton#toolIcon {{background:transparent;padding:0;min-width:34px;max-width:34px;}}
        QPushButton#toolIcon:hover {{background:{c['field_over']};}}
        QScrollArea,QWidget#toolPlain {{background:transparent;border:0;}}
        {SCROLL}
        QScrollBar:vertical,QScrollBar:horizontal {{background:{c['panel']};}}
        QListWidget QScrollBar,QTextEdit QScrollBar,QPlainTextEdit QScrollBar {{background:{c['field']};}}
        QAbstractScrollArea::corner {{background:transparent;border:0;}}
        QScrollBar:horizontal {{border:0;height:10px;margin:0;}}
        QScrollBar::handle:horizontal {{background:rgba(134,140,150,110);border:0;border-radius:3px;min-width:36px;margin:2px 2px;}}
        QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal {{width:0;border:0;background:transparent;}}
        QScrollBar::add-page:horizontal,QScrollBar::sub-page:horizontal {{background:transparent;}}
    """


class ToolWindow(QDialog):
    """A tool's window: its name and a cross on top, square corners and a thin edge, moved by its top."""
    TOP = 48

    def __init__(self, parent, title):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(str(msg(title)))
        self._theme_is_light = bool(getattr(parent.window(), "_theme_is_light", False))
        self.colors = tokens(self)
        self.setStyleSheet(tool_style(self.colors))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 8, 20, 20)
        outer.setSpacing(8)
        head = self.head = QHBoxLayout()
        name = localized_widget(QLabel, msg(title))
        name.setObjectName("toolTitle")
        self.cross = icon_button("close", msg("Close"), self.reject)
        head.addWidget(name)
        head.addStretch()
        head.addWidget(self.cross)
        head.setContentsMargins(0, 0, -10, 0)
        outer.addLayout(head)
        self.body = QVBoxLayout()
        self.body.setSpacing(12)
        outer.addLayout(self.body, 1)

    def showEvent(self, event):
        super().showEvent(event)
        for button in self.findChildren(IconButton):
            button.draw()
        from app.message_style import round_corners
        round_corners(self)
        if self.parentWidget() is not None:
            self.resize(self.sizeHint().expandedTo(self.size()))
            frame = self.parentWidget().window().frameGeometry()
            self.move(frame.center().x() - self.width() // 2, max(frame.top(), frame.center().y() - self.height() // 2))

    def focusNextPrevChild(self, onward):
        """Tab goes as the eye does, from the top down and from left to right, also over parts put in later; the cross is last."""
        stops = [part for part in self.findChildren(QWidget)
                 if part.focusPolicy() & Qt.FocusPolicy.TabFocus and part.isVisible() and part.isEnabled()
                 and part.focusProxy() is None and part.window() is self]
        here = self.focusWidget()
        if here not in stops or len(stops) < 2:
            return super().focusNextPrevChild(onward)

        def place(part):
            middle = part.mapTo(self, part.rect().center())
            return part is self.cross, middle.y() // 12, middle.x()
        stops.sort(key=place)
        stops[(stops.index(here) + (1 if onward else -1)) % len(stops)].setFocus(
            Qt.FocusReason.TabFocusReason if onward else Qt.FocusReason.BacktabFocusReason)
        return True

    def mousePressEvent(self, event):
        if event.position().y() < self.TOP and event.button() == Qt.MouseButton.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()
        super().mousePressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setPen(QPen(QColor(self.colors["rule"]), 1))
        p.drawRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5))


class IconButton(QPushButton):
    def __init__(self, kind, tip, call):
        super().__init__()
        self.kind = kind
        self.setObjectName("toolIcon")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(self, "setToolTip", tip)
        set_caption(self, "setAccessibleName", tip)
        self.clicked.connect(lambda _=False: call())

    def draw(self):
        from app.graphics import ui_icon_pixmap
        from app.widgets.slide_menu import menu_icon
        ink = tokens(self)["ink"]
        self.setIcon(QIcon(ui_icon_pixmap("close", ink, 18, self.devicePixelRatioF())) if self.kind == "close"
                     else menu_icon(self.kind, ink))
        if self.kind != "close":
            faint = "#a9aeb5" if tokens(self)["light"] else "#62676f"
            icon = self.icon()
            icon.addPixmap(menu_icon(self.kind, faint).pixmap(QSize(18, 18), self.devicePixelRatioF()), QIcon.Mode.Disabled)
            self.setIcon(icon)
        self.setIconSize(QSize(18, 18))


def icon_button(kind, tip, call):
    button = IconButton(kind, tip, call)
    button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
    return button


class SlideTile(QAbstractButton):
    """A slide's picture with a word under it. Chosen, it has the accent round it; with `ticks` a box as well."""

    def __init__(self, page, caption, width, ticks=False, parent=None):
        super().__init__(parent)
        self.page, self.caption, self.ticks, self.picture = page, str(caption), ticks, None
        w, h = slide_size(page)
        self.shown = QSize(width, round(width * 9 / 16))         # an upright slide stands in the middle of it
        self.across = round(self.shown.height() * w / h)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAccessibleName(self.caption)
        self.setFixedSize(self.shown.width() + 6, self.shown.height() + 30)

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        room = QRectF(3, 3, self.shown.width(), self.shown.height())
        box = QRectF(room.center().x() - self.across / 2, room.top(), self.across, room.height())
        if not self.isEnabled():
            p.setOpacity(.35)
        if self.across < room.width():
            p.fillRect(room, QColor(c["field"]))
        if self.picture is None:
            p.fillRect(box, QColor(c["field"]))
        else:
            p.drawPixmap(box, self.picture, QRectF(self.picture.rect()))
        if self.isChecked() or self.hasFocus() or (self.underMouse() and self.isEnabled()):
            p.setPen(QPen(QColor(c["accent"] if self.isChecked() else c["muted"]), 2 if self.isChecked() else 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(room.adjusted(-1, -1, 1, 1))
        if self.ticks:
            mark = QRectF(room.right() - 27, room.top() + 7, 20, 20)
            p.setPen(QPen(QColor(c["accent"] if self.isChecked() else "#8b9199"), 1.4))
            p.setBrush(QColor(c["accent"] if self.isChecked() else "#ffffff"))
            p.drawRoundedRect(mark, CORNER, CORNER)
            if self.isChecked():
                p.setPen(QPen(QColor("#ffffff"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.drawPolyline([QPointF(mark.x() + 5, mark.y() + 10.3), QPointF(mark.x() + 8.6, mark.y() + 13.8),
                                QPointF(mark.x() + 15, mark.y() + 6.6)])
        p.setFont(face(NOTE, self.isChecked()))
        p.setPen(QColor(c["ink"] if self.isChecked() else c["muted"]))
        words = QFontMetricsF(p.font()).elidedText(self.caption, Qt.TextElideMode.ElideRight, self.shown.width())
        p.drawText(QRectF(3, room.bottom() + 6, self.shown.width(), 18), Qt.AlignmentFlag.AlignCenter, words)
        p.end()


class SlideTiles(QScrollArea):
    """Slides to tap, side by side (`columns` 0) or in rows. Pictures are drawn one at a time once shown."""
    picked = Signal(int)

    def __init__(self, render, columns=0, width=152, ticks=False, rows=3):
        super().__init__()
        self.render_page, self.columns, self.tile_width, self.ticks, self.rows = render, columns, width, ticks, rows
        self.tiles = []
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.holder = QWidget()
        self.holder.setObjectName("toolPlain")
        self.viewport().setAutoFillBackground(False)
        self.grid = QGridLayout(self.holder)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(8)
        self.setWidget(self.holder)
        off, auto = Qt.ScrollBarPolicy.ScrollBarAlwaysOff, Qt.ScrollBarPolicy.ScrollBarAsNeeded
        self.setHorizontalScrollBarPolicy(off if columns else auto)
        self.setVerticalScrollBarPolicy(auto if columns else off)
        self.timer = QTimer(self)
        self.timer.setInterval(0)
        self.timer.timeout.connect(self._draw_next)

    def set_slides(self, slides):
        """slides: (page, caption) in order."""
        for tile in self.tiles:
            tile.hide()
            tile.deleteLater()
        self.tiles = []
        for number, (page, caption) in enumerate(slides):
            tile = SlideTile(page, caption, self.tile_width, self.ticks, self.holder)
            tile.clicked.connect(lambda _=False, n=number: self._tapped(n))
            place = divmod(number, self.columns) if self.columns else (0, number)
            self.grid.addWidget(tile, *place, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            tile.show()
            self.tiles.append(tile)
        size = self.tiles[0].size() if self.tiles else QSize(self.tile_width, 60)
        lines = -(-len(self.tiles) // self.columns) if self.columns else 1
        for column in range(self.grid.columnCount() + 1):
            self.grid.setColumnStretch(column, 0)
        self.grid.setColumnStretch(self.columns or len(self.tiles), 1)
        self.grid.setRowStretch(max(1, lines), 1)
        shown = min(max(1, lines), self.rows)
        self.setFixedHeight(shown * size.height() + (shown - 1) * 8 + (0 if self.columns else 12))
        if self.columns:
            self.setFixedWidth(self.columns * size.width() + (self.columns - 1) * 8 + 14)
        self.timer.start()

    def _tapped(self, number):
        if not self.ticks:
            self.choose(number)
        self.picked.emit(number)

    def choose(self, number):
        for n, tile in enumerate(self.tiles):
            tile.setChecked(n == number)
        if 0 <= number < len(self.tiles):
            self.ensureWidgetVisible(self.tiles[number], 20, 0)

    def chosen(self):
        return [n for n, tile in enumerate(self.tiles) if tile.isChecked()]

    def _draw_next(self):
        tile = next((tile for tile in self.tiles if tile.picture is None), None)
        if tile is None:
            self.timer.stop()
            return
        tile.picture = slide_picture(self.render_page, tile.page, tile.across, tile.shown.height(), self.devicePixelRatioF())
        tile.update()


def slide_picture(render, page, width, height, ratio):
    picture = QPixmap.fromImage(render(page, round(width * ratio), round(height * ratio)))
    return picture


class SlideStage(QWidget):
    """One slide, large. With `tappable` its objects can be tapped; the chosen one has the accent round it."""
    tapped = Signal(int)

    def __init__(self, render, width, tappable=False, height=0):
        super().__init__()
        self.render_page, self.page, self.picture, self.chosen, self.over = render, None, None, -1, -1
        self.tappable = tappable
        self.setFixedSize(width, height or round(width * 9 / 16))
        if tappable:
            self.setMouseTracking(True)
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_page(self, page, chosen=-1):
        self.page, self.picture, self.chosen, self.over = page, None, chosen, -1
        self.update()

    def choose(self, index):
        self.chosen = index
        self.update()

    def area(self):
        w, h = slide_size(self.page)
        scale = min(self.width() / w, self.height() / h)
        return QRectF((self.width() - w * scale) / 2, (self.height() - h * scale) / 2, w * scale, h * scale), scale

    def outline(self, painter, index, colour, width):
        area, scale = self.area()
        item = self.page["items"][index]
        box = object_box(item)
        painter.save()
        painter.setClipRect(QRectF(self.rect()))
        painter.translate(area.topLeft())
        painter.scale(scale, scale)
        if item.get("rotation"):
            painter.translate(box.center())
            painter.rotate(item["rotation"])
            painter.translate(-box.center())
        pen = QPen(QColor(colour), width)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        edge = 2 / scale
        painter.drawRect(box.adjusted(-edge, -edge, edge, edge).intersected(QRectF(edge, edge, area.width() / scale - 2 * edge,
                         area.height() / scale - 2 * edge)) if not item.get("rotation") else box)
        painter.restore()

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.page is None:
            p.fillRect(self.rect(), QColor(c["field"]))
            return
        area, _scale = self.area()
        if area.width() < self.width() - 1 or area.height() < self.height() - 1:
            p.fillRect(self.rect(), QColor(c["field"]))
        if self.picture is None:
            self.picture = slide_picture(self.render_page, self.page, area.width(), area.height(), self.devicePixelRatioF())
        p.drawPixmap(area, self.picture, QRectF(self.picture.rect()))
        if self.over >= 0 and self.over != self.chosen:
            self.outline(p, self.over, "#8b9199", 1)
        if 0 <= self.chosen < len(self.page["items"]):
            self.outline(p, self.chosen, c["accent"], 2)

    def object_at(self, place):
        """The smallest object under the pointer: a word on a panel, not the panel."""
        area, scale = self.area()
        point = QPointF((place.x() - area.x()) / scale, (place.y() - area.y()) / scale)
        found = [(object_box(item).width() * object_box(item).height(), -index)
                 for index, item in enumerate(self.page["items"])
                 if not item.get("hidden") and object_box(item).adjusted(-4, -4, 4, 4).contains(turned_back(item, point))]
        return -min(found)[1] if found else -1

    def mouseMoveEvent(self, event):
        if self.tappable and self.page is not None:
            over = self.object_at(event.position())
            if over != self.over:
                self.over = over
                self.update()

    def leaveEvent(self, _event):
        self.over = -1
        self.update()

    def mousePressEvent(self, event):
        if self.tappable and self.page is not None and event.button() == Qt.MouseButton.LeftButton:
            index = self.object_at(event.position())
            if index >= 0:
                self.choose(index)
                self.tapped.emit(index)


def object_box(item):
    return QRectF(item["x"], item["y"], item["w"], item["h"]).normalized()


def turned_back(item, point):
    if not item.get("rotation"):
        return point
    from PySide6.QtGui import QTransform
    centre = object_box(item).center()
    turn = QTransform().translate(centre.x(), centre.y()).rotate(-item["rotation"]).translate(-centre.x(), -centre.y())
    return turn.map(point)


class Stepper(QWidget):
    """A number with − and + large enough for a finger."""
    changed = Signal(int)
    STEPS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 20, 25, 30, 45, 60, 90, 120, 180, 300, 600, 900, 1800, 3600)

    def __init__(self, value, unit):
        super().__init__()
        self.setObjectName("toolPlain")
        self.value, self.unit = value, unit
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self.less, self.words, self.more = QPushButton("−"), QLabel(), QPushButton("+")
        for button, way in ((self.less, -1), (self.more, 1)):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setAutoRepeat(True)
            button.setFixedWidth(38)
            button.setStyleSheet("padding:0;font-size:17px;font-weight:400;")
            button.clicked.connect(lambda _=False, w=way: self.step(w))
        self.words.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.words.setMinimumWidth(62)
        for widget in (self.less, self.words, self.more):
            row.addWidget(widget)
        self._show()

    def _show(self):
        self.words.setText(f"{self.value} {self.unit}")
        self.less.setEnabled(self.value > self.STEPS[0])
        self.more.setEnabled(self.value < self.STEPS[-1])

    def step(self, way):
        steps = [n for n in self.STEPS if (n > self.value if way > 0 else n < self.value)]
        if steps:
            self.value = steps[0] if way > 0 else steps[-1]
            self._show()
            self.changed.emit(self.value)
