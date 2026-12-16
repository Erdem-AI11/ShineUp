"""The countdown's own controls: the sheet it is added from, its settings in the panel on the right,
and the strip that runs it in Live Control."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QSizePolicy, QVBoxLayout, QWidget,
)

from app.core import localized_widget, msg, set_caption
from app.countdown import ENDS, GAPS, LOOKS, MESSAGE_LIMIT, apply_settings, clock_text, new_countdown, over, paint_countdown
from app.import_dialogs import colors_for
from app.widgets.common import ToggleSwitch
from app.widgets.inspector_controls import SliderField

MINUTES = (1, 3, 5, 10, 15, 30)


def face(size, strong=False, display=False):
    """Windows 11's faces drawn for their size; Windows 10 falls back to the older ones."""
    cut = "Display" if display else "Text"
    family = f"Segoe UI Variable {cut}" + (" Semibold" if strong else "")
    if not QFontDatabase.hasFamily(family):
        family = "Segoe UI Semibold" if strong else "Segoe UI"
    font = QFont(family)
    font.setPixelSize(size)
    font.setFeature(QFont.Tag("tnum"), 1)
    return font


def draw_glyph(p, kind, box, color):
    """pause, play, again (an open circle with an arrow head), clock, plus, minus."""
    p.save()
    p.translate(box.center())
    unit = min(box.width(), box.height()) / 16
    p.scale(unit, unit)
    pen = QPen(QColor(color), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if kind == "pause":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        for left in (-5, 1.6):
            p.drawRoundedRect(QRectF(left, -6, 3.4, 12), 1, 1)
    elif kind == "play":
        shape = QPainterPath(QPointF(-3.6, -5.6))
        shape.lineTo(5.6, 0)
        shape.lineTo(-3.6, 5.6)
        shape.closeSubpath()
        p.setBrush(QColor(color))
        p.drawPath(shape)
    elif kind == "again":
        p.drawArc(QRectF(-5.6, -5.6, 11.2, 11.2), 60 * 16, 290 * 16)
        p.drawPolyline([QPointF(-.6, -7.6), QPointF(2.9, -4.9), QPointF(.2, -1.6)])
    elif kind == "clock":
        p.drawEllipse(QRectF(-6, -6, 12, 12))
        p.drawPolyline([QPointF(0, -3.4), QPointF(0, 0), QPointF(2.6, 1.6)])
    elif kind in ("plus", "minus"):
        p.drawLine(QPointF(-4.4, 0), QPointF(4.4, 0))
        if kind == "plus":
            p.drawLine(QPointF(0, -4.4), QPointF(0, 4.4))
    p.restore()


class _Painted(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(.45)
        self.draw(p, colors_for(self))
        p.end()

    def ground(self, p, c, radius=4):
        """A light field under the pointer, and the edge of what the keyboard is on."""
        if self.underMouse() and self.isEnabled() or self.isDown():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c["pick"]))
            p.drawRoundedRect(QRectF(self.rect()), radius, radius)
        if self.hasFocus():
            p.setPen(QPen(QColor(c["accent_hi"]), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), radius, radius)


class MinutesKey(_Painted):
    """A number of minutes: a large figure with its unit beside it."""

    def __init__(self, minutes, size=22):
        super().__init__()
        self.minutes, self.size = minutes, size
        self.setFixedHeight(size * 2 + 4)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        set_caption(self, "setAccessibleName", msg("{0} min", minutes))

    def draw(self, p, c):
        self.ground(p, c, 6)
        number, unit = str(self.minutes), str(msg("{0} min", "")).strip()
        big, small = face(self.size, True, True), face(12)
        wide, after = QFontMetricsF(big).horizontalAdvance(number), QFontMetricsF(small).horizontalAdvance(unit)
        left = (self.width() - wide - 4 - after) / 2
        base = self.height() / 2 + QFontMetricsF(big).capHeight() / 2
        p.setFont(big)
        p.setPen(QColor(c["ink"]))
        p.drawText(QPointF(left, base), number)
        p.setFont(small)
        p.setPen(QColor(c["muted"]))
        p.drawText(QPointF(left + wide + 4, base), unit)


class LineButton(_Painted):
    """One line of the sheet: a small sign and what it does."""

    def __init__(self, glyph, text):
        super().__init__()
        self.glyph, self.words = glyph, text
        set_caption(self, "setAccessibleName", text)
        self.setFixedHeight(36)

    def draw(self, p, c):
        self.ground(p, c, 6)
        draw_glyph(p, self.glyph, QRectF(10, self.height() / 2 - 8, 16, 16), c["muted"])
        p.setFont(face(13))
        p.setPen(QColor(c["ink"]))
        p.drawText(QRectF(36, 0, self.width() - 44, self.height()), Qt.AlignmentFlag.AlignVCenter, str(self.words))


class CountdownSheet(QWidget):
    """What opens from the Countdown button: the usual lengths, or a time of day to count to."""
    chosen = Signal(int)
    clock = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedWidth(264)
        column = QVBoxLayout(self)
        column.setContentsMargins(8, 10, 8, 4)
        column.setSpacing(6)
        self.title = localized_widget(QLabel, msg("How long?"))
        self.title.setFont(face(13, True))
        self.title.setContentsMargins(8, 0, 0, 0)
        column.addWidget(self.title)
        grid = QGridLayout()
        grid.setSpacing(2)
        self.keys = []
        for number, minutes in enumerate(MINUTES):
            key = MinutesKey(minutes)
            key.clicked.connect(lambda _=False, m=minutes: self.chosen.emit(m * 60))
            grid.addWidget(key, number // 3, number % 3)
            self.keys.append(key)
        column.addLayout(grid)
        self.line = QFrame()
        self.line.setFixedHeight(1)
        column.addWidget(self.line)
        self.to_clock = LineButton("clock", msg("Count to a time of day"))
        self.to_clock.clicked.connect(self.clock)
        column.addWidget(self.to_clock)

    def restyle(self):
        c = colors_for(self)
        self.setStyleSheet("background:transparent;")
        self.title.setStyleSheet(f"color:{c['ink']};background:transparent;")
        self.line.setStyleSheet(f"background:{c['line']};border:0;")


class TimeField(QWidget):
    """The time in large figures. Click minutes or seconds and type, turn the wheel, or use − and +."""
    changed = Signal(int, int)

    def __init__(self):
        super().__init__()
        self.values, self.part, self.clock, self.fresh = [5, 0], 0, False, True
        self.setFixedHeight(64)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMouseTracking(True)
        set_caption(self, "setAccessibleName", msg("Countdown length"))

    def put(self, first, second, clock=False):
        if [first, second] != self.values or clock != self.clock:
            self.values, self.clock = [first, second], clock
            self.update()

    def limits(self):
        return (23, 59) if self.clock else (599, 59)

    def figures(self):
        first, second = self.values
        return f"{first:02d}" if self.clock else str(first), f"{second:02d}"

    def spots(self):
        """Where the two figures, the sign between them and the two keys are."""
        metrics = QFontMetricsF(face(36, True, True))
        wide = [metrics.horizontalAdvance(text) for text in self.figures()]
        colon, tall = metrics.horizontalAdvance(":") + 14, 40.0
        left = (self.width() - sum(wide) - colon) / 2
        one = QRectF(left, 3, wide[0], tall)
        two = QRectF(one.right() + colon, 3, wide[1], tall)
        key = 32
        return one, two, QRectF(0, 7, key, key), QRectF(self.width() - key, 7, key, key)

    def step(self, way):
        most = self.limits()[self.part]
        size = 5 if self.part == 1 and not self.clock else 1
        value = self.values[self.part]
        self.set_part((value // size + way) * size if way > 0 else -(-value // size) * size - size, most, around=self.clock or self.part == 1)

    def set_part(self, value, most, around=False):
        value = value % (most + 1) if around else max(0, min(most, value))
        self.values[self.part] = value
        if not self.clock and not any(self.values):
            self.values[1] = 5         # a countdown has something to count
        self.update()
        self.changed.emit(*self.values)

    def choose(self, part):
        self.part, self.fresh = part, True
        self.update()

    def mousePressEvent(self, event):
        one, two, less, more = self.spots()
        at = event.position()
        if less.contains(at) or more.contains(at):
            self.step(1 if more.contains(at) else -1)
        else:
            self.choose(0 if at.x() < (one.right() + two.left()) / 2 else 1)

    def mouseMoveEvent(self, event):
        spots = self.spots()
        self.setCursor(Qt.CursorShape.PointingHandCursor if any(s.contains(event.position()) for s in spots[2:])
                       else Qt.CursorShape.IBeamCursor)
        self.update()

    def wheelEvent(self, event):
        if self.hasFocus() and event.angleDelta().y():
            self.step(1 if event.angleDelta().y() > 0 else -1)
            event.accept()
        else:
            event.ignore()             # the panel scrolls

    def event(self, event):
        if event.type() == event.Type.ShortcutOverride and (
                event.text().isdigit() or event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down,
                                                          Qt.Key.Key_Backspace, Qt.Key.Key_Delete)):
            event.accept()             # not the slide's
            return True
        return super().event(event)

    def focusNextPrevChild(self, forward):
        if forward and self.part == 0 or not forward and self.part == 1:
            self.choose(1 if forward else 0)
            return True
        return super().focusNextPrevChild(forward)

    def keyPressEvent(self, event):
        key, text, most = event.key(), event.text(), self.limits()[self.part]
        if text.isdigit() and text.isascii():
            value = int(text) if self.fresh else self.values[self.part] * 10 + int(text)
            self.fresh = False
            self.set_part(value if value <= most else int(text), most)
            if self.part == 0 and self.clock and self.values[0] * 10 > most:
                self.choose(1)         # no further figure fits the hour
        elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.step(1 if key == Qt.Key.Key_Up else -1)
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.choose(0 if key == Qt.Key.Key_Left else 1)
        elif text in (":", "."):
            self.choose(1)
        elif key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            self.fresh = False
            self.set_part(self.values[self.part] // 10 if key == Qt.Key.Key_Backspace else 0, most)
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.fresh = True
        self.update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.update()

    def paintEvent(self, _event):
        c, p = colors_for(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(.45)
        one, two, less, more = self.spots()
        at = self.mapFromGlobal(self.cursor().pos()) if self.underMouse() else None
        for box, kind in ((less, "minus"), (more, "plus")):
            p.setPen(QPen(QColor(c["line"]), 1))
            p.setBrush(QColor(c["pick"]) if at is not None and box.contains(QPointF(at)) else Qt.BrushStyle.NoBrush)
            p.drawEllipse(box.adjusted(.5, .5, -.5, -.5))
            draw_glyph(p, kind, QRectF(box.center().x() - 7, box.center().y() - 7, 14, 14), c["ink"])
        p.setFont(face(36, True, True))
        ink, quiet = QColor(c["ink"]), QColor(c["muted"])
        names = (msg("hour"), msg("minute")) if self.clock else (msg("minute"), msg("second"))
        centre = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextDontClip
        for number, (box, text) in enumerate(zip((one, two), self.figures())):
            p.setFont(face(36, True, True))
            p.setPen(ink)
            p.drawText(box, centre, text)
            mine = self.hasFocus() and number == self.part
            p.setFont(face(11))
            p.setPen(QColor(c["accent_hi"]) if mine else quiet)
            p.drawText(QRectF(box.center().x() - 40, 48, 80, 15), centre, str(names[number]))
            if mine:
                p.fillRect(QRectF(box.left(), 44, box.width(), 2), QColor(c["accent_hi"]))
        p.setFont(face(36, True, True))
        p.setPen(quiet)
        p.drawText(QRectF(one.right(), one.top() - 3, two.left() - one.right(), one.height()), centre, ":")
        p.end()


class TwoWay(_Painted):
    """One of two words side by side; the chosen one sits on a raised field."""

    def __init__(self, text):
        super().__init__()
        self.words = text
        self.setCheckable(True)
        self.setFixedHeight(28)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        set_caption(self, "setAccessibleName", text)

    def draw(self, p, c):
        if self.isChecked():
            p.setPen(QPen(QColor(c["line"]), 1) if c["light"] else Qt.PenStyle.NoPen)
            p.setBrush(QColor("#ffffff" if c["light"] else "#383b41"))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 4, 4)
        p.setFont(face(12, self.isChecked()))
        p.setPen(QColor(c["ink"] if self.isChecked() or self.underMouse() else c["muted"]))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, str(self.words))


class LookTile(_Painted):
    """One design, drawn by the very code that draws it on the slide, with part of the time gone."""
    NAMES = {"plain": "Figures", "ring": "Ring", "bar": "Line", "dial": "Dial", "pie": "Pie timer", "blocks": "Blocks",
             "flip": "Flip clock", "digital": "Digital", "filled": "Filled"}

    def __init__(self, look):
        super().__init__()
        self.look = look
        self.setCheckable(True)
        self.setFixedHeight(62)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        for setter in ("setToolTip", "setAccessibleName"):
            set_caption(self, setter, msg(self.NAMES[look]))

    def draw(self, p, c):
        from app.widgets.canvas import SlideCanvas
        chosen = self.isChecked()
        edge = 1.5 if chosen else 1
        p.setPen(QPen(QColor(c["accent_hi"] if chosen else c["muted"] if self.underMouse() or self.hasFocus() else c["line"]), edge))
        p.setBrush(QColor(c["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.75, .75, -.75, -.75), 5, 5)

        class Letters:                     # all the drawing needs of a canvas
            @staticmethod
            def text_layout(item):
                return SlideCanvas.text_layout(None, item)
        item = {"type": "text", "font": 100, "color": QColor(c["ink"]), "opacity": 100, "x": 0, "y": 0, "w": 0, "h": 0,
                "countdown": new_countdown(300)}
        apply_settings(Letters, item, look=self.look)
        scale = min((self.width() - 16) / item["w"], (self.height() - 14) / item["h"], .24)
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(scale, scale)
        paint_countdown(p, Letters, item, QRectF(-item["w"] / 2, -item["h"] / 2, item["w"], item["h"]), {"share": .7})


class ColorDots(QWidget):
    """Colours that suit a countdown, and at the end any other one."""
    chosen = Signal(QColor)
    more = Signal()
    COLORS = ("#000000", "#ffffff", "#6f4f88", "#2f6fde", "#2b8a57", "#e8a33d")

    def __init__(self):
        super().__init__()
        self.color, self.over = QColor("#ffffff"), -1
        self.setFixedHeight(30)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(self, "setAccessibleName", msg("Color"))
        self.at = 0

    def put(self, color):
        self.color = QColor(color)
        self.update()

    def spot(self, number):
        step = (self.width() - 26) / len(self.COLORS)
        return QRectF(2 + number * step, 4, 22, 22)

    def number_at(self, point):
        return next((n for n in range(len(self.COLORS) + 1) if self.spot(n).adjusted(-5, -4, 5, 4).contains(point)), -1)

    def pick(self, number):
        if number == len(self.COLORS):
            self.more.emit()
        elif number >= 0:
            self.chosen.emit(QColor(self.COLORS[number]))

    def mouseMoveEvent(self, event):
        self.over = self.number_at(event.position())
        self.setToolTip(str(msg("Another color")) if self.over == len(self.COLORS) else "")
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.over = -1
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pick(self.number_at(event.position()))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.at = (self.at + (1 if event.key() == Qt.Key.Key_Right else -1)) % (len(self.COLORS) + 1)
            self.update()
        elif event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.pick(self.at)
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.update()

    def paintEvent(self, _event):
        c, p = colors_for(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        known = [QColor(one).rgb() for one in self.COLORS]
        mine = known.index(self.color.rgb()) if self.color.rgb() in known else len(known)
        for number in range(len(known) + 1):
            spot = self.spot(number)
            own = number == len(known)
            fill = self.color if own and mine == number else None if own else QColor(self.COLORS[number])
            faint = fill is not None and abs(fill.lightnessF() - QColor(c["back"]).lightnessF()) < .15
            p.setPen(QPen(QColor(c["muted"] if faint or number == self.over else c["line"]), 1))
            p.setBrush(fill if fill is not None else QColor(c["card"]))
            p.drawEllipse(spot.adjusted(.5, .5, -.5, -.5))
            if own:
                draw_glyph(p, "plus", QRectF(spot.center().x() - 6, spot.center().y() - 6, 12, 12),
                           over(fill) if fill is not None else c["ink"])
            if number == mine or self.hasFocus() and number == self.at:
                p.setPen(QPen(QColor(c["accent_hi"] if number == mine else c["muted"]), 1.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(spot.adjusted(-2, -2, 2, 2))
        p.end()


class OptionRow(_Painted):
    """One of several answers under each other: a small round mark and the words."""

    def __init__(self, text):
        super().__init__()
        self.words = text
        self.setCheckable(True)
        self.setFixedHeight(28)
        set_caption(self, "setAccessibleName", text)

    def draw(self, p, c):
        self.ground(p, c)
        mark = QRectF(6, self.height() / 2 - 7, 14, 14)
        if self.isChecked():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c["accent_hi"]))
            p.drawEllipse(mark)
            p.setBrush(QColor("#ffffff"))
            p.drawEllipse(mark.center(), 2.6, 2.6)
        else:
            p.setPen(QPen(QColor(c["muted"]), 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(mark.adjusted(.6, .6, -.6, -.6))
        p.setFont(face(12))
        p.setPen(QColor(c["ink"]))
        p.drawText(QRectF(28, 0, self.width() - 30, self.height()), Qt.AlignmentFlag.AlignVCenter, str(self.words))


class _Track(QWidget):
    """The recessed field behind two words."""

    def paintEvent(self, _event):
        c, p = colors_for(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c["track"]))
        p.drawRoundedRect(QRectF(self.rect()), 6, 6)
        p.end()


class CountdownPanel(QWidget):
    """A countdown's settings. `changed` carries only what was changed."""
    changed = Signal(dict)
    styled = Signal(dict)          # its colour and size, kept as for any object
    more_colors = Signal()
    ENDINGS = {"stay": "Stay at 0:00", "message": "Show a text", "next": "Go to the next slide"}

    def __init__(self):
        super().__init__()
        self.filling = False
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 6, 0, 6)
        column.setSpacing(0)
        track = _Track()
        pair = QHBoxLayout(track)
        pair.setContentsMargins(2, 2, 2, 2)
        pair.setSpacing(2)
        self.kinds = self._group()
        for number, name in enumerate(("Length", "Time of day")):
            word = TwoWay(msg(name))
            self.kinds.addButton(word, number)
            pair.addWidget(word)
        column.addWidget(track)
        column.addSpacing(16)
        self.field = TimeField()
        column.addWidget(self.field)
        column.addSpacing(20)

        self._heading(column, "Design")
        tiles = QGridLayout()
        tiles.setSpacing(6)
        self.looks = self._group()
        for number, look in enumerate(LOOKS):
            tile = LookTile(look)
            self.looks.addButton(tile, number)
            tiles.addWidget(tile, number // 3, number % 3)
        column.addLayout(tiles)
        column.addSpacing(16)
        self._heading(column, "Color")
        self.colors = ColorDots()
        self.colors.chosen.connect(lambda color: self.styled.emit({"color": color}))
        self.colors.more.connect(self.more_colors)
        column.addWidget(self.colors)
        column.addSpacing(14)
        self.size = SliderField("Size", 24, 400, " px")
        self.gap = SliderField("Number spacing", *GAPS, "%")
        self.size.valueChanged.connect(lambda value: None if self.filling else self.styled.emit({"font": value}))
        self.gap.valueChanged.connect(lambda value: self._tell(gap=value))
        column.addWidget(self.size)
        column.addSpacing(8)
        column.addWidget(self.gap)
        column.addSpacing(18)

        self._heading(column, "When the time is up")
        self.ends = self._group()
        for number, end in enumerate(ENDS):
            row = OptionRow(msg(self.ENDINGS[end]))
            self.ends.addButton(row, number)
            column.addWidget(row)
            if end == "message":
                self.message = QLineEdit()
                self.message.setObjectName("countdownMessage")
                self.message.setMaxLength(MESSAGE_LIMIT)
                self.message.setFixedHeight(32)
                set_caption(self.message, "setPlaceholderText", msg("Time is up"))
                set_caption(self.message, "setAccessibleName", msg("Show a text"))
                self.message_row = QWidget()
                self.message_row.setObjectName("countdownRow")
                inset = QHBoxLayout(self.message_row)
                inset.setContentsMargins(28, 2, 0, 6)
                inset.addWidget(self.message)
                column.addWidget(self.message_row)
        column.addSpacing(14)
        self.switches = {}
        for key, words in (("auto", msg("Start automatically")), ("warn", msg("Last 10 seconds in red")), ("sound", msg("Ring at the end"))):
            line = QHBoxLayout()
            line.setContentsMargins(0, 4, 0, 4)
            label = localized_widget(QLabel, words)
            label.setObjectName("countdownLabel")
            label.setWordWrap(True)
            switch = self.switches[key] = ToggleSwitch(words)
            line.addWidget(label, 1)
            line.addWidget(switch)
            column.addLayout(line)
            switch.toggled.connect(lambda on, name=key: self._tell(**{name: bool(on)}))
        self.kinds.idClicked.connect(self._kind)
        self.looks.idClicked.connect(lambda number: self._tell(look=LOOKS[number]))
        self.ends.idClicked.connect(self._ending)
        self.field.changed.connect(self._time)
        self.message.textEdited.connect(lambda text: self._tell(message=text))

    def _heading(self, column, text):
        heading = localized_widget(QLabel, msg(text))
        heading.setObjectName("sectionTitle")
        column.addWidget(heading)
        column.addSpacing(5)

    def _group(self):
        group = QButtonGroup(self)
        group.setExclusive(True)
        return group

    def _tell(self, **changes):
        if not self.filling:
            self.changed.emit(changes)

    def _kind(self, number):
        if number == 0:
            self._tell(kind="time")
            return
        from datetime import datetime, timedelta
        if self.values["at"]:
            self._tell(kind="clock")
        else:
            soon = datetime.now() + timedelta(minutes=15)      # a round time soon
            soon -= timedelta(minutes=soon.minute % 5)
            self._tell(kind="clock", at=f"{soon:%H:%M}")

    def _time(self, first, second):
        if self.field.clock:
            self._tell(at=f"{first:02d}:{second:02d}")
        else:
            self._tell(seconds=first * 60 + second)

    def _ending(self, number):
        changes = {"end": ENDS[number]}
        if ENDS[number] == "message" and not self.values["message"]:
            changes["message"] = str(msg("Time is up"))
        self._tell(**changes)
        if ENDS[number] == "message":
            self.message.setFocus()
            self.message.selectAll()

    def show_settings(self, values, item):
        self.filling, self.values = True, values
        self.colors.put(item.get("color", QColor("#ffffff")))
        if self.size.value() != item.get("font", 36):
            self.size.setMaximum(max(400, item.get("font", 36)))
            self.size.setValue(item.get("font", 36))
        if self.gap.value() != values["gap"]:
            self.gap.setValue(values["gap"])
        self.kinds.button(int(values["kind"] == "clock")).setChecked(True)
        if values["kind"] == "clock":
            hour, minute = values["at"].split(":")
            self.field.put(int(hour), int(minute), clock=True)
        else:
            self.field.put(values["seconds"] // 60, values["seconds"] % 60)
        self.looks.button(LOOKS.index(values["look"])).setChecked(True)
        self.ends.button(ENDS.index(values["end"])).setChecked(True)
        self.message_row.setVisible(values["end"] == "message")
        if self.message.text() != values["message"]:
            self.message.setText(values["message"])
        for key, switch in self.switches.items():
            if switch.isChecked() != values[key]:
                switch.setChecked(values[key])
        self.filling = False

    def restyle(self):
        c = colors_for(self)
        self.setStyleSheet(
            f"QWidget#countdownRow {{background:transparent;}}QLabel#countdownLabel {{color:{c['ink']};font-size:12px;}}"
            f"QLineEdit#countdownMessage {{background:{c['card']};color:{c['ink']};border:1px solid {c['line']};border-radius:4px;"
            f"padding:0 8px;font-size:12px;selection-background-color:{c['accent']};selection-color:#ffffff;}}"
            f"QLineEdit#countdownMessage:focus {{border-color:{c['accent_hi']};}}")
        self.update()


class StripKey(_Painted):
    """A key of the Live Control strip: a sign, or words."""

    def __init__(self, text, glyph=None):
        super().__init__()
        self.glyph, self.words = glyph, text
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)        # the arrow keys stay with the slides
        self.setFixedHeight(34)
        for setter in ("setToolTip", "setAccessibleName"):
            set_caption(self, setter, text)

    def sizeHint(self):
        return QSize(40 if self.glyph else round(QFontMetricsF(face(13, True)).horizontalAdvance(str(self.words))) + 28, 34)

    def draw(self, p, c):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c["line"] if self.underMouse() else c["pick"]))
        p.drawRoundedRect(QRectF(self.rect()), 5, 5)
        if self.glyph:
            draw_glyph(p, self.glyph, QRectF(self.width() / 2 - 8, self.height() / 2 - 8, 16, 16), c["ink"])
        else:
            p.setFont(face(13, True))
            p.setPen(QColor(c["ink"]))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, str(self.words))


class CountdownStrip(QFrame):
    """Under the slide in Live Control while a countdown is on it."""

    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        self.setObjectName("countdownStrip")
        self.setFixedHeight(52)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 0, 12, 0)
        row.setSpacing(6)
        self.name = localized_widget(QLabel, msg("Countdown"))
        self.name.setFont(face(13))
        self.time = QLabel()
        self.time.setFont(face(24, True, True))
        self.again = StripKey(msg("Start again"), "again")
        self.play = StripKey(msg("Pause"), "pause")
        self.more = StripKey(msg("+{0} min", 1))
        row.addWidget(self.time)
        row.addSpacing(8)
        row.addWidget(self.name)
        row.addStretch(1)
        for key, call in ((self.again, hub.restart), (self.play, hub.toggle), (self.more, lambda: hub.add(60))):
            key.clicked.connect(lambda _=False, fn=call: fn())
            row.addWidget(key)
        self.hide()

    def refresh(self):
        here = self.hub.here
        self.setVisible(bool(here))
        if not here:
            return
        c = colors_for(self)
        state = next(iter(here.values()))
        view = self.hub.view(state)
        self.time.setText(clock_text(0 if state["over"] else -(-self.hub.left(state) // 1)))
        self.setStyleSheet(f"QFrame#countdownStrip {{background:{c['card']};border:0;border-top:1px solid {c['line']};}}"
                           f"QLabel {{background:transparent;color:{c['muted']};}}")
        self.time.setStyleSheet(f"color:{'#e5484d' if view['warn'] else c['ink']};background:transparent;")
        running = self.hub.running()
        self.play.glyph = "pause" if running else "play"
        caption = msg("Pause") if running else msg("Start") if state["left"] >= state["total"] or state["over"] else msg("Resume")
        for setter in ("setToolTip", "setAccessibleName"):
            set_caption(self.play, setter, caption)
        self.play.update()
