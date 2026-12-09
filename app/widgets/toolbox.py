"""The presenter's toolbox: a round Shine Up button at the top right of a showing slide.

Right-click the slide (or press and hold) and choose "Open toolbox". The round logo appears at the
top right; tap it and the tools fold out below it:

pen, highlighter, laser pointer, spotlight, magnifier, clear ink, stopwatch, close.

What the tools draw is kept in slide coordinates (0..1) in one ToolState, so the same ink, laser
dot and spotlight can be shown on a second screen too (Live Control's audience screen): every
ToolLayer paints the shared state over its own picture of the slide.
"""
import math
import time

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QToolButton, QWidget

from app.core import brand_logo, msg, set_caption

TOOLS = (("pen", "Pen"), ("highlighter", "Highlighter"), ("laser", "Laser pointer"),
         ("spotlight", "Spotlight"), ("magnifier", "Magnifier"), ("clear", "Clear drawings"),
         ("timer", "Stopwatch"), ("close", "Close toolbox"))
DRAWING = ("pen", "highlighter", "laser", "spotlight", "magnifier")
INK = {"pen": (QColor("#ff3b4f"), .006), "highlighter": (QColor(255, 222, 40, 120), .028)}


class ToolState(QObject):
    """What the tools show, in slide coordinates, shared by every screen showing the slide."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tool = None
        self.strokes = []          # [(kind, [QPointF, ...])]
        self.pointer = None        # QPointF in 0..1, for laser, spotlight and magnifier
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
        self.changed.emit()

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
        self.changed.emit()

    def begin_ink(self, spot):
        self.strokes.append((self.tool, [spot]))
        self.changed.emit()

    def add_ink(self, spot):
        if self.strokes:
            points = self.strokes[-1][1]
            if (points[-1] - spot).manhattanLength() > .0008:
                points.append(spot)
                self.changed.emit()

    def clear(self):
        if self.strokes:
            self.strokes = []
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


def tool_icon(kind, size=26):
    """White line icons for the round tool buttons."""
    pix = QPixmap(size * 2, size * 2)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 24, size / 24)
    white = QPen(QColor("#ffffff"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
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
        p.setBrush(QColor("#ffffff"))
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


class ToolLayer(QWidget):
    """Covers a widget showing the slide and paints the toolbox's ink, laser, spotlight and lens.

    slide_rect() gives where the slide sits in this widget; source() the slide picture (for the
    magnifier). With `interactive` the layer also takes the pointer while a tool is in hand."""

    def __init__(self, host, state, slide_rect, source, interactive=True):
        super().__init__(host)
        self.state, self.slide_rect, self.source, self.interactive = state, slide_rect, source, interactive
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setMouseTracking(True)
        self.drawing = False
        state.changed.connect(self.refresh)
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
                  "laser": Qt.CursorShape.BlankCursor, "spotlight": Qt.CursorShape.BlankCursor,
                  "magnifier": Qt.CursorShape.BlankCursor}.get(self.state.tool)
        if takes_pointer and cursor is not None:
            self.setCursor(cursor)
        else:
            self.unsetCursor()
        self.update()

    def to_slide(self, position):
        rect = self.slide_rect()
        if rect.width() <= 0 or rect.height() <= 0:
            return None
        return QPointF((position.x() - rect.x()) / rect.width(), (position.y() - rect.y()) / rect.height())

    def to_screen(self, spot):
        rect = self.slide_rect()
        return QPointF(rect.x() + spot.x() * rect.width(), rect.y() + spot.y() * rect.height())

    def mousePressEvent(self, event):
        spot = self.to_slide(event.position())
        if spot is None:
            return
        if self.state.tool in INK and event.button() == Qt.MouseButton.LeftButton:
            self.drawing = True
            self.state.begin_ink(spot)
        else:
            self.state.point(spot)
        event.accept()

    def mouseMoveEvent(self, event):
        spot = self.to_slide(event.position())
        if spot is None:
            return
        if self.drawing:
            self.state.add_ink(spot)
        elif self.state.tool in ("laser", "spotlight", "magnifier"):
            self.state.point(spot)
        event.accept()

    def mouseReleaseEvent(self, event):
        self.drawing = False
        event.accept()

    def leaveEvent(self, event):
        if self.interactive and self.state.tool in ("laser", "spotlight", "magnifier"):
            self.state.point(None)
        super().leaveEvent(event)

    def paintEvent(self, event):
        state = self.state
        rect = self.slide_rect()
        if rect.width() <= 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setClipRect(rect)
        for kind, points in state.strokes:
            color, width = INK.get(kind, INK["pen"])
            pen = QPen(color, max(1.5, width * rect.height()), Qt.PenStyle.SolidLine,
                       Qt.PenCapStyle.RoundCap if kind == "pen" else Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            path = QPainterPath(self.to_screen(points[0]))
            for spot in points[1:]:
                path.lineTo(self.to_screen(spot))
            if len(points) == 1:
                p.drawPoint(self.to_screen(points[0]))
            else:
                p.drawPath(path)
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
            f"QToolButton {{background:rgba(24,24,30,215);border:1px solid rgba(255,255,255,40);border-radius:{radius}px;}}"
            f" QToolButton:hover {{background:rgba(70,56,98,235);border-color:rgba(255,255,255,90);}}"
            f" QToolButton:checked {{background:#7357D9;border-color:#b9a6ff;}}")


class Toolbox(QWidget):
    """The round logo at the top right and the tools that fold out below it."""

    closed = Signal()

    def __init__(self, host, state):
        super().__init__(host)
        self.state = state
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.logo = RoundButton(QIcon(brand_logo()), "Toolbox", 58, self)
        self.logo.setStyleSheet(self.logo.styleSheet().replace("rgba(24,24,30,215)", "rgba(255,255,255,235)")
                                .replace(":checked {background:#7357D9", ":checked {background:#ffffff"))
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
        if not count or top + below <= host.height() - 8:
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
        if kind == "clear":
            self.state.clear()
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
    """One toolbox for a showing slide, with its layer, and optional mirror layers elsewhere."""

    def __init__(self, host, slide_rect, source, mirrors=()):
        super().__init__(host)
        self.state = ToolState(self)
        self.layer = ToolLayer(host, self.state, slide_rect, source)
        self.mirrors = [ToolLayer(widget, self.state, rect, src, interactive=False) for widget, rect, src in mirrors]
        self.box = Toolbox(host, self.state)
        self.box.closed.connect(self.close)
        self.box.logo.setChecked(True)
        self.closed = False

    def close(self):
        if self.closed:
            return
        self.closed = True
        for widget in (self.box, self.layer, *self.mirrors):
            try:
                widget.hide()
                widget.deleteLater()
            except RuntimeError:
                pass
        self.mirrors = []
        self.deleteLater()

    def new_slide(self):
        """A new slide came up: the ink belonged to the old one."""
        self.state.clear()

    def is_open(self):
        return not self.closed
