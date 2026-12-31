"""The presenter's toolbox: a round Shine Up button at the top right of a showing slide.

Right-click the slide (or press and hold) and choose "Open toolbox". The round logo appears at the
top right; tap it and the tools fold out below it:

pen, highlighter, eraser, undo, laser pointer, spotlight, magnifier, clear ink, stopwatch, close.

What the tools draw is kept in slide coordinates (0..1) in one ToolState, so the same ink, laser
dot and spotlight can be shown on a second screen too (Live Control's audience screen): every
ToolLayer paints the shared state over its own picture of the slide.
"""
import math
import time

from PySide6.QtCore import QEvent, QObject, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QToolButton, QWidget

from app.brand import brand_icon
from app.core import msg, set_caption

TOOLS = (("pen", "Pen"), ("highlighter", "Highlighter"), ("eraser", "Eraser"), ("undo", "Undo"), ("laser", "Laser pointer"),
         ("spotlight", "Spotlight"), ("magnifier", "Magnifier"), ("clear", "Clear drawings"),
         ("timer", "Stopwatch"), ("close", "Close toolbox"))
DRAWING = ("pen", "highlighter", "eraser", "laser", "spotlight", "magnifier")
INK = {"pen": (QColor("#ff3b4f"), .006), "highlighter": (QColor(255, 222, 40, 120), .028)}
RUB = .02       # how far from its middle the eraser reaches, of the slide's height
STEPS = 100     # so many steps can be taken back
PIECE = 16      # the line being drawn is kept in pieces of so many points, to find the ones near the tip


class ToolState(QObject):
    """What the tools show, in slide coordinates, shared by every screen showing the slide."""

    changed = Signal()
    inked = Signal(int)            # so many new points at the end of the line being drawn
    ticked = Signal()              # the laser's trail or the stopwatch moved on

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tool = None
        self.strokes = []          # [(kind, [QPointF, ...])]
        self.drawing = False       # the last stroke is still being drawn
        self.cleared = 0           # how many times the slide was wiped clean
        self.pieces = []           # its [left, top, right, bottom] for every PIECE points
        self.past = []             # the strokes as they were before each step
        self.rubbed = False        # this rub of the eraser has taken something away
        self.pointer = None        # QPointF in 0..1, for eraser, laser, spotlight and magnifier
        self.trail = []            # recent laser points with their time
        self.timer_on = False
        self.timer_start = 0.0
        self.fade = QTimer(self)
        self.fade.setInterval(33)
        self.fade.timeout.connect(self.tick)

    def tick(self):
        now = time.monotonic()
        self.trail = [(p, t) for p, t in self.trail if now - t < .35]
        if not self.trail and not self.timer_on and self.tool != "laser":
            self.fade.stop()
        self.ticked.emit()

    def set_tool(self, tool):
        self.tool = tool
        self.pointer = None
        self.trail = []
        if tool == "laser":
            self.fade.start()
        self.changed.emit()

    def point(self, spot):
        self.pointer = spot
        if self.tool == "laser" and spot is not None:
            self.trail.append((spot, time.monotonic()))
            self.trail = self.trail[-24:]
            if not self.fade.isActive():
                self.fade.start()
        self.ticked.emit() if self.tool in ("laser", "eraser") else self.changed.emit()

    def remember(self):
        self.past = [*self.past[1 - STEPS:], list(self.strokes)]

    def undo(self):
        """The last line drawn goes, or what was erased or cleared last comes back."""
        if self.past and not self.drawing:
            self.strokes = self.past.pop()
            self.cleared += 1
            self.changed.emit()

    def rub(self, start, end, shape):
        """Every line the eraser touches between two places goes. `shape`: width of the slide against its height."""
        if self.drawing:
            return
        kept = [stroke for stroke in self.strokes if not touched(*stroke, start, end, shape)]
        if len(kept) < len(self.strokes):
            if not self.rubbed:
                self.remember()
            self.rubbed = True
            self.strokes = kept
            self.cleared += 1
            self.changed.emit()

    def begin_ink(self, spot):
        self.remember()
        self.strokes.append((self.tool, [spot]))
        self.drawing = True
        self.pieces = [[spot.x(), spot.y(), spot.x(), spot.y()]]
        self.inked.emit(1)

    def add_ink(self, *spots):
        """Lengthen the line being drawn by every place the pointer passed."""
        if not self.strokes or not self.drawing:
            return
        points, before = self.strokes[-1][1], len(self.strokes[-1][1])
        for spot in spots:
            if (points[-1] - spot).manhattanLength() <= .0002:
                continue
            x, y = spot.x(), spot.y()
            if len(points) % PIECE == 0:
                self.pieces.append([x, y, x, y])
            else:
                box = self.pieces[-1]
                box[0], box[1], box[2], box[3] = min(box[0], x), min(box[1], y), max(box[2], x), max(box[3], y)
            points.append(spot)
        if len(points) > before:
            self.inked.emit(len(points) - before)

    def end_ink(self):
        self.drawing = False

    def clear(self):
        """All lines go; undo brings them back."""
        self.drawing = False
        self.cleared += 1
        if self.strokes:
            self.remember()
            self.strokes = []
            self.changed.emit()

    def forget(self):
        """Another slide: its lines are gone for good."""
        self.clear()
        if self.past:
            self.past = []
            self.changed.emit()

    def toggle_timer(self):
        self.timer_on = not self.timer_on
        self.timer_start = time.monotonic()
        if self.timer_on:
            self.fade.start()
        self.changed.emit()

    def elapsed(self):
        seconds = int(time.monotonic() - self.timer_start)
        return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}" if seconds >= 3600 else \
            f"{seconds // 60:02d}:{seconds % 60:02d}"


def apart(a, b, c, d):
    """How far the stretches a-b and c-d (pairs of numbers) are from each other; 0 when they cross."""
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    def away(p, q, r):
        x, y = r[0] - q[0], r[1] - q[1]
        long = x * x + y * y
        t = max(0.0, min(1.0, ((p[0] - q[0]) * x + (p[1] - q[1]) * y) / long)) if long else 0.0
        return math.hypot(p[0] - q[0] - t * x, p[1] - q[1] - t * y)
    if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
        return 0.0
    return min(away(a, c, d), away(b, c, d), away(c, a, b), away(d, a, b))


def touched(kind, points, start, end, shape):
    """Whether the eraser, moved from start to end, comes upon this line. Measured in heights of the slide."""
    reach = RUB + INK.get(kind, INK["pen"])[1] / 2
    a, b = (start.x() * shape, start.y()), (end.x() * shape, end.y())
    left, right = min(a[0], b[0]) - reach, max(a[0], b[0]) + reach
    top, bottom = min(a[1], b[1]) - reach, max(a[1], b[1]) + reach
    before = None
    for point in points:
        now = (point.x() * shape, point.y())
        last, before = before or now, now
        if (min(last[0], now[0]) <= right and max(last[0], now[0]) >= left and min(last[1], now[1]) <= bottom
                and max(last[1], now[1]) >= top and apart(a, b, last, now) <= reach):
            return True
    return False


def tool_icon(kind, size=26, ink="#ffffff"):
    """Line icons for the tool buttons, white on the round ones."""
    if kind in ("eraser", "undo"):
        from app.widgets.slide_menu import menu_icon
        return menu_icon(kind, ink, size)
    pix = QPixmap(size * 2, size * 2)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 24, size / 24)
    white = QPen(QColor(ink), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(white)
    if kind == "pen":
        body = QPainterPath(QPointF(5, 19))
        body.lineTo(6, 15); body.lineTo(16, 5); body.lineTo(19, 8); body.lineTo(9, 18); body.closeSubpath()
        p.drawPath(body)
        p.drawLine(QPointF(14, 7), QPointF(17, 10))
        p.setPen(QPen(QColor("#ff3b4f"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(4, 21), QPointF(11, 21))
    elif kind == "highlighter":
        body = QPainterPath(QPointF(6, 17))
        body.lineTo(8, 12); body.lineTo(15, 5); body.lineTo(19, 9); body.lineTo(12, 16); body.lineTo(7, 18)
        body.closeSubpath()
        p.drawPath(body)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 222, 40, 200))
        p.drawRoundedRect(QRectF(3, 19, 15, 3.4), 1.6, 1.6)
    elif kind == "laser":
        glow = QRadialGradient(QPointF(12, 12), 9)
        glow.setColorAt(0, QColor(255, 59, 79, 230))
        glow.setColorAt(1, QColor(255, 59, 79, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(12, 12), 9, 9)
        p.setBrush(QColor(ink))
        p.drawEllipse(QPointF(12, 12), 2.6, 2.6)
    elif kind == "spotlight":
        p.drawEllipse(QPointF(12, 12), 5, 5)
        for step in range(8):
            angle = step * math.pi / 4
            p.drawLine(QPointF(12 + 7.5 * math.cos(angle), 12 + 7.5 * math.sin(angle)),
                       QPointF(12 + 10 * math.cos(angle), 12 + 10 * math.sin(angle)))
    elif kind == "magnifier":
        p.drawEllipse(QPointF(10, 10), 6, 6)
        p.drawLine(QPointF(14.5, 14.5), QPointF(20, 20))
        p.drawLine(QPointF(7.5, 10), QPointF(12.5, 10))
        p.drawLine(QPointF(10, 7.5), QPointF(10, 12.5))
    elif kind == "clear":
        p.drawLine(QPointF(5, 7), QPointF(19, 7))
        p.drawLine(QPointF(10, 4.5), QPointF(14, 4.5))
        bin_ = QPainterPath(QPointF(7, 7))
        bin_.lineTo(8, 20); bin_.lineTo(16, 20); bin_.lineTo(17, 7)
        p.drawPath(bin_)
        p.drawLine(QPointF(10.5, 10.5), QPointF(10.5, 16.5))
        p.drawLine(QPointF(13.5, 10.5), QPointF(13.5, 16.5))
    elif kind == "timer":
        p.drawEllipse(QPointF(12, 13), 7.5, 7.5)
        p.drawLine(QPointF(12, 13), QPointF(12, 9))
        p.drawLine(QPointF(12, 13), QPointF(14.6, 14.6))
        p.drawLine(QPointF(10, 3.5), QPointF(14, 3.5))
    elif kind == "close":
        p.drawLine(QPointF(7, 7), QPointF(17, 17))
        p.drawLine(QPointF(17, 7), QPointF(7, 17))
    p.end()
    return QIcon(pix)


def add_line(path, at, first, last):
    """Add a line through the points at[first..last] to the path, rounded between them.

    Each point bends only its own short stretch, from halfway before it to halfway after it, so any
    part of a line drawn on its own lies exactly where it does in the whole line."""
    end = len(at) - 1
    if first <= 0:
        path.moveTo(at[0])
        path.lineTo((at[0] + at[1]) / 2)
        first = 1
    else:
        path.moveTo((at[first - 1] + at[first]) / 2)
    for i in range(first, min(last, end - 1) + 1):
        path.quadTo(at[i], (at[i] + at[i + 1]) / 2)
    if last >= end:
        path.lineTo(at[end])


class ToolLayer(QWidget):
    """Covers a widget showing the slide and paints the toolbox's ink, laser, spotlight and lens.

    slide_rect() gives where the slide sits in this widget; source() the slide picture (for the
    magnifier). With `interactive` the layer also takes the pointer while a tool is in hand."""

    def __init__(self, host, state, slide_rect, source, interactive=True, blank=None):
        super().__init__(host)
        self.blank = blank or (lambda: False)       # a black screen or the end: only the stopwatch is shown
        self.state, self.slide_rect, self.source, self.interactive = state, slide_rect, source, interactive
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setMouseTracking(True)
        self.drawing, self.rubbing = False, None        # where the eraser was last, while it is pressed
        from app.pointer_trail import PointerTrail
        self.way = PointerTrail(self)
        self.ink = None            # picture of the finished strokes, so they are not drawn again and again
        self.ink_for = None        # what it was made for, and how many strokes it holds
        self.ink_count = 0
        self.moving = QRect()      # where the laser and the stopwatch were last painted
        state.changed.connect(self.refresh)
        state.inked.connect(self.show_ink)
        state.ticked.connect(self.show_tick)
        self.setGeometry(host.rect())
        host.installEventFilter(self)
        self.refresh()
        self.show()
        self.raise_()

    def eventFilter(self, obj, event):
        if obj is self.parentWidget() and event.type() == QEvent.Type.Resize:
            self.setGeometry(obj.rect())
        return False

    def refresh(self):
        takes_pointer = self.interactive and self.state.tool in DRAWING
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not takes_pointer)
        cursor = {"pen": Qt.CursorShape.CrossCursor, "highlighter": Qt.CursorShape.CrossCursor,
                  "eraser": Qt.CursorShape.BlankCursor, "laser": Qt.CursorShape.BlankCursor, "spotlight": Qt.CursorShape.BlankCursor,
                  "magnifier": Qt.CursorShape.BlankCursor}.get(self.state.tool)
        if takes_pointer and cursor is not None:
            self.setCursor(cursor)
        else:
            self.unsetCursor()
        self.moving = self.moving_area()
        self.update()

    def show_ink(self, count):
        """Paint only round the tip, and at once: the line has to keep up with the hand."""
        kind, points = self.state.strokes[-1]
        tip = self.all_to_screen(points[-count - 3:])
        room = self.ink_width(kind) / 2 + 3
        left, right = min(p.x() for p in tip), max(p.x() for p in tip)
        top, bottom = min(p.y() for p in tip), max(p.y() for p in tip)
        area = QRectF(left - room, top - room, right - left + 2 * room, bottom - top + 2 * room).toAlignedRect()
        if self.interactive:
            self.repaint(area)
        else:
            self.update(area)

    def show_tick(self):
        """The laser's trail and the stopwatch move by themselves: leave the rest of the slide alone."""
        now = self.moving_area()
        self.update(self.moving.united(now))
        self.moving = now

    def moving_area(self):
        state, area = self.state, QRectF()
        rect = self.slide_rect()
        if state.tool == "laser":
            room = rect.height() * .022 * 2.2 + 3
            for spot in [p for p, _ in state.trail] + ([state.pointer] if state.pointer is not None else []):
                at = self.to_screen(spot)
                area = area.united(QRectF(at.x() - room, at.y() - room, 2 * room, 2 * room))
        if state.tool == "eraser" and state.pointer is not None:
            at, room = self.to_screen(state.pointer), rect.height() * RUB + 4
            area = area.united(QRectF(at.x() - room, at.y() - room, 2 * room, 2 * room))
        if state.timer_on:
            size = max(14, round(rect.height() * .034))
            area = area.united(QRectF(rect.left() + 10, rect.top() + 10, size * 8, size * 1.9 + 16))
        return area.toAlignedRect()

    def ink_width(self, kind):
        return max(1.5, INK.get(kind, INK["pen"])[1] * self.slide_rect().height())

    def ink_pen(self, kind):
        return QPen(INK.get(kind, INK["pen"])[0], self.ink_width(kind), Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap if kind == "pen" else Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.RoundJoin)

    def paint_stroke(self, p, kind, points):
        p.setPen(self.ink_pen(kind))
        p.setBrush(Qt.BrushStyle.NoBrush)
        at = self.all_to_screen(points)
        if len(at) == 1:
            p.drawPoint(at[0])
            return
        path = QPainterPath()
        add_line(path, at, 0, len(at) - 1)
        p.drawPath(path)

    def paint_live_stroke(self, p, rect, area):
        """The line being drawn, only its pieces that reach into the area: a long one costs no more."""
        kind, points = self.state.strokes[-1]
        if len(points) <= PIECE:
            self.paint_stroke(p, kind, points)
            return
        room = self.ink_width(kind) / 2 + 3
        left, right = ((x - rect.x()) / rect.width() for x in (area.left() - room, area.right() + 1 + room))
        top, bottom = ((y - rect.y()) / rect.height() for y in (area.top() - room, area.bottom() + 1 + room))
        boxes, runs = self.state.pieces, []
        for n, box in enumerate(boxes):
            # Its stretch reaches halfway to the next piece's first point.
            after = boxes[n + 1] if n + 1 < len(boxes) else box
            if min(box[0], after[0]) <= right and max(box[2], after[2]) >= left \
                    and min(box[1], after[1]) <= bottom and max(box[3], after[3]) >= top:
                if runs and runs[-1][1] == n - 1:
                    runs[-1][1] = n
                else:
                    runs.append([n, n])
        path = QPainterPath()
        for first, last in runs:
            # One stretch more at each end, so the cut ends stay outside the area.
            first, last = max(0, first * PIECE - 2), min(len(points) - 1, (last + 1) * PIECE + 1)
            start = max(0, first - 1)
            at = self.all_to_screen(points[start:last + 2])
            if start == 0:
                add_line(path, at, 0, len(at) - 1)
            else:
                add_line(path, at, 1, len(at) - 1)
        p.setPen(self.ink_pen(kind))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

    def finished_ink(self, rect):
        """The picture of every finished stroke, made for this size of the slide."""
        strokes = self.state.strokes[:-1] if self.state.drawing else self.state.strokes
        if not strokes:
            self.ink, self.ink_count = None, 0
            return None
        ratio = self.devicePixelRatioF()
        made_for = (self.width(), self.height(), ratio, rect.getRect(), self.state.cleared)
        if self.ink is None or self.ink_for != made_for or self.ink_count > len(strokes):
            self.ink = QPixmap(round(self.width() * ratio), round(self.height() * ratio))
            self.ink.setDevicePixelRatio(ratio)
            self.ink.fill(Qt.GlobalColor.transparent)
            self.ink_for, self.ink_count = made_for, 0
        if self.ink_count < len(strokes):
            p = QPainter(self.ink)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setClipRect(rect)
            for kind, points in strokes[self.ink_count:]:
                self.paint_stroke(p, kind, points)
            p.end()
            self.ink_count = len(strokes)
        return self.ink

    def to_slide(self, position):
        rect = self.slide_rect()
        if rect.width() <= 0 or rect.height() <= 0:
            return None
        return QPointF((position.x() - rect.x()) / rect.width(), (position.y() - rect.y()) / rect.height())

    def to_screen(self, spot):
        rect = self.slide_rect()
        return QPointF(rect.x() + spot.x() * rect.width(), rect.y() + spot.y() * rect.height())

    def all_to_screen(self, spots):
        """The same for many places: where the slide sits is looked up once."""
        rect = self.slide_rect()
        x, y, width, height = rect.x(), rect.y(), rect.width(), rect.height()
        return [QPointF(x + spot.x() * width, y + spot.y() * height) for spot in spots]

    def mousePressEvent(self, event):
        spot = self.to_slide(event.position())
        if spot is None or self.blank():
            event.ignore()              # there is no slide to draw on: the show under it takes the tap
            return
        if self.state.tool in INK and event.button() == Qt.MouseButton.LeftButton:
            self.drawing = True
            self.way.start()
            self.state.begin_ink(spot)
        else:
            if self.state.tool == "eraser" and event.button() == Qt.MouseButton.LeftButton:
                self.rubbing, self.state.rubbed = spot, False
                self.rub_to(spot)
            self.state.point(spot)
        event.accept()

    def rub_to(self, spot):
        rect = self.slide_rect()
        self.state.rub(self.rubbing, spot, rect.width() / rect.height())
        self.rubbing = spot

    def mouseMoveEvent(self, event):
        spot = self.to_slide(event.position())
        if spot is None:
            return
        if self.drawing:
            self.state.add_ink(*(self.to_slide(place) for place in self.way.places(event)))
        elif self.state.tool in ("eraser", "laser", "spotlight", "magnifier"):
            if self.rubbing is not None and self.state.tool == "eraser":
                self.rub_to(spot)
            self.state.point(spot)
        event.accept()

    def mouseReleaseEvent(self, event):
        if self.blank() and not self.drawing and self.rubbing is None:
            event.ignore()
            return
        if self.drawing and event.button() == Qt.MouseButton.LeftButton:
            spot = self.to_slide(event.position())
            if spot is not None:
                self.state.add_ink(spot)
            self.drawing = False
            self.state.end_ink()
        if event.button() == Qt.MouseButton.LeftButton:
            self.rubbing = None
        event.accept()

    def leaveEvent(self, event):
        if self.interactive and self.state.tool in ("eraser", "laser", "spotlight", "magnifier"):
            self.state.point(None)
        super().leaveEvent(event)

    def paintEvent(self, event):
        state = self.state
        rect = self.slide_rect()
        if rect.width() <= 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.blank():
            if state.timer_on:
                self.paint_timer(p, rect)
            p.end()
            return
        p.setClipRect(rect)
        area = event.rect()
        ink = self.finished_ink(rect)
        if ink is not None:
            ratio = ink.devicePixelRatio()
            p.drawPixmap(QRectF(area), ink, QRectF(area.x() * ratio, area.y() * ratio, area.width() * ratio, area.height() * ratio))
        if state.drawing and state.strokes:
            self.paint_live_stroke(p, rect, area)
        spot = state.pointer
        if state.tool == "spotlight" and spot is not None:
            centre = self.to_screen(spot)
            radius = rect.height() * .16
            shade = QPainterPath()
            shade.addRect(rect)
            hole = QPainterPath()
            hole.addEllipse(centre, radius, radius)
            p.fillPath(shade.subtracted(hole), QColor(0, 0, 0, 175))
        elif state.tool == "magnifier" and spot is not None:
            self.paint_lens(p, rect, spot)
        if state.tool == "eraser" and spot is not None:
            reach = rect.height() * RUB
            p.setBrush(QColor(255, 255, 255, 60))
            for colour, wide in ((QColor(0, 0, 0, 150), 3), (QColor(255, 255, 255), 1.4)):        # seen on light and dark slides
                p.setPen(QPen(colour, wide))
                p.drawEllipse(self.to_screen(spot), reach, reach)
                p.setBrush(Qt.BrushStyle.NoBrush)
        if state.tool == "laser":
            now = time.monotonic()
            p.setPen(Qt.PenStyle.NoPen)
            for trail_spot, moment in state.trail[:-1]:
                age = max(0.0, 1 - (now - moment) / .35)
                p.setBrush(QColor(255, 59, 79, int(90 * age)))
                p.drawEllipse(self.to_screen(trail_spot), rect.height() * .006 * (.5 + age), rect.height() * .006 * (.5 + age))
            if spot is not None:
                centre = self.to_screen(spot)
                size = rect.height() * .022
                glow = QRadialGradient(centre, size * 2.2)
                glow.setColorAt(0, QColor(255, 59, 79, 210))
                glow.setColorAt(.45, QColor(255, 59, 79, 110))
                glow.setColorAt(1, QColor(255, 59, 79, 0))
                p.setBrush(glow)
                p.drawEllipse(centre, size * 2.2, size * 2.2)
                p.setBrush(QColor(255, 235, 238))
                p.drawEllipse(centre, size * .38, size * .38)
        p.setClipping(False)
        if state.timer_on:
            self.paint_timer(p, rect)
        p.end()

    def paint_lens(self, p, rect, spot):
        source = self.source() if self.source else None
        if source is None or source.isNull():
            return
        centre = self.to_screen(spot)
        radius = rect.height() * .2
        zoom = 2.2
        # The part of the slide picture under the lens, enlarged.
        scale_x = source.width() / rect.width()
        scale_y = source.height() / rect.height()
        half = radius / zoom
        piece = QRectF((centre.x() - rect.x() - half) * scale_x, (centre.y() - rect.y() - half) * scale_y,
                       2 * half * scale_x, 2 * half * scale_y)
        lens = QPainterPath()
        lens.addEllipse(centre, radius, radius)
        p.save()
        p.setClipPath(lens)
        p.fillPath(lens, QColor("#000000"))
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(QRectF(centre.x() - radius, centre.y() - radius, 2 * radius, 2 * radius), source, piece)
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 230), max(2.0, rect.height() * .004)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(centre, radius, radius)
        p.setPen(QPen(QColor(0, 0, 0, 90), 1))
        p.drawEllipse(centre, radius + 2, radius + 2)

    def paint_timer(self, p, rect):
        text = self.state.elapsed()
        font = QFont("Segoe UI", 1)
        font.setPixelSize(max(14, round(rect.height() * .034)))
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        width = p.fontMetrics().horizontalAdvance(text) + font.pixelSize() * 1.4
        height = font.pixelSize() * 1.9
        box = QRectF(rect.left() + 18, rect.top() + 18, width, height)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 20, 26, 190))
        p.drawRoundedRect(box, height / 2, height / 2)
        p.setPen(QColor("#ffffff"))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


class RoundButton(QToolButton):
    def __init__(self, icon, caption, size, parent):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setIcon(icon)
        self.setIconSize(QSize(int(size * .56), int(size * .56)))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setCheckable(True)
        set_caption(self, "setToolTip", msg(caption))
        set_caption(self, "setAccessibleName", msg(caption))
        radius = size // 2
        self.setStyleSheet(
            f"QToolButton {{background:rgba(25,27,29,215);border:1px solid rgba(255,255,255,40);border-radius:{radius}px;}}"
            f" QToolButton:hover {{background:rgba(72,77,82,235);border-color:rgba(255,255,255,90);}}"
            f" QToolButton:checked {{background:#EA3D14;border-color:#fabbab;}}")


class Toolbox(QWidget):
    """The round logo at the top right and the tools that fold out below it."""

    closed = Signal()

    def __init__(self, host, state):
        super().__init__(host)
        self.state = state
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.logo = RoundButton(brand_icon(), "Toolbox", 58, self)
        self.logo.setStyleSheet(self.logo.styleSheet().replace("rgba(25,27,29,215)", "rgba(255,255,255,235)")
                                .replace(":checked {background:#EA3D14", ":checked {background:#ffffff"))
        self.logo.setIconSize(QSize(34, 34))
        self.logo.toggled.connect(self.fold)
        self.buttons = {}
        for kind, caption in TOOLS:
            button = RoundButton(tool_icon(kind), caption, 46, self)
            button.setCheckable(kind in DRAWING or kind == "timer")
            button.clicked.connect(lambda checked=False, name=kind: self.choose(name))
            button.hide()
            self.buttons[kind] = button
        state.changed.connect(self.sync)
        host.installEventFilter(self)
        self.place()
        self.show()
        self.raise_()

    def eventFilter(self, obj, event):
        if obj is self.parentWidget() and event.type() == QEvent.Type.Resize:
            self.place()
        return False

    def fold(self, opened):
        for button in self.buttons.values():
            button.setVisible(opened)
        self.place()
        self.raise_()

    def place(self):
        """Logo at the top right; the tools fold out below it, or to its left when the view is short."""
        host = self.parentWidget()
        gap, top, step = 10, 18, 46 + 8
        count = len(self.buttons) if self.logo.isChecked() else 0
        below = 58 + gap + count * step
        if not count or top + below <= host.height() - 94:         # the show's own keys stand at the foot
            self.setGeometry(host.width() - 58 - 22, top, 58, (below if count else 58) + 4)
            self.logo.move(0, 0)
            for index, button in enumerate(self.buttons.values()):
                button.move(6, 58 + gap + index * step)
        else:
            width = count * step + gap + 58
            self.setGeometry(host.width() - width - 22, top, width, 62)
            self.logo.move(width - 58, 0)
            for index, button in enumerate(self.buttons.values()):
                button.move(index * step, 6)
        self.setMask(self.childrenRegion() if count else self.logo.geometry())

    def choose(self, kind):
        if kind == "close":
            self.state.set_tool(None)
            self.state.clear()
            if self.state.timer_on:
                self.state.toggle_timer()
            self.closed.emit()
            return
        if kind in ("clear", "undo"):
            getattr(self.state, kind)()
            return
        if kind == "timer":
            self.state.toggle_timer()
            return
        self.state.set_tool(None if self.state.tool == kind else kind)

    def sync(self):
        for kind, button in self.buttons.items():
            if kind in DRAWING:
                button.setChecked(self.state.tool == kind)
            elif kind == "timer":
                button.setChecked(self.state.timer_on)


class PresenterTools(QObject):
    """One toolbox for a showing slide, with its layer, and optional mirror layers elsewhere. Live Control has the
    tools on its own keys: there the round box is left out."""

    def __init__(self, host, slide_rect, source, mirrors=(), boxed=True, by_hand=True, blank=None):
        """`by_hand`: the pointer on this screen uses the tool; else it is moved from elsewhere (the phone's laser)."""
        super().__init__(host)
        self.state = ToolState(self)
        self.layer = ToolLayer(host, self.state, slide_rect, source, interactive=by_hand, blank=blank)
        self.mirrors = [ToolLayer(widget, self.state, rect, src, interactive=False) for widget, rect, src in mirrors]
        self.box = Toolbox(host, self.state) if boxed else None
        if boxed:
            self.box.closed.connect(self.close)
            self.box.logo.setChecked(True)
        self.closed = False

    def close(self):
        if self.closed:
            return
        self.closed = True
        for widget in filter(None, (self.box, self.layer, *self.mirrors)):
            try:
                widget.hide()
                widget.deleteLater()
            except RuntimeError:
                pass
        self.mirrors = []
        self.deleteLater()

    def new_slide(self):
        """A new slide came up: the ink belonged to the old one."""
        self.state.forget()

    def is_open(self):
        return not self.closed
