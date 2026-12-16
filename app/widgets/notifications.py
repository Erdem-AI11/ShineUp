"""Shine Up's notifications: a small bell at the bottom right, a notice that slides in, and the
notification window that slides in from the right with everything that has arrived.

A notice slides in from the right edge. When its left edge reaches the bell, it carries the bell
along, so the bell ends up on the notice's bottom-left corner. When the notice leaves, the bell
goes back to its place. Clicking the notice opens what it is about; clicking the bell opens the
notification window.
"""
import json
import time
import uuid
from pathlib import Path

from PySide6.QtCore import (QEasingCurve, QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QToolButton,
                               QVBoxLayout, QWidget)

from app.core import msg

BELL = 40           # the bell button, px
BELL_INSET = 14     # the bell inside the notification window's (and a notice's) bottom-left corner
TOAST_MIN_HEIGHT = 14 + 32 + 10 + BELL + BELL_INSET   # room for the mark above the bell
MARGIN = 18         # from the window's right and bottom edges
TOAST_WIDTH = 340
PANEL_WIDTH = 380
KEEP = 60           # notifications kept


def see_through(widget):
    """No square background behind a widget that paints its own round shape.

    The window's style sheet gives every QWidget a dark background; behind a rounded card or a
    round button that showed as dark square corners."""
    name = widget.objectName() or "seeThrough"
    widget.setObjectName(name)
    widget.setStyleSheet((widget.styleSheet() or "") +
                         f" #{name} {{ background: transparent; border: none; }}")
    widget.setAutoFillBackground(False)
    return widget


def _colors(widget):
    """The shell's own flat greys, so the bell, notices and notification window match the window."""
    light = bool(getattr(widget.window() if widget else None, "_theme_is_light", False))
    if light:
        return dict(light=True, back="#f7f8f9", card="#ffffff", line="#d9dce0", ink="#1f2328", muted="#656b74",
                    accent="#6f4f88", accent_hi="#7d5c99", pick="#eceef1", track="#e6e8eb")
    return dict(light=False, back="#191a1d", card="#1f2024", line="#303236", ink="#e6e8eb", muted="#9298a1",
                accent="#7c5fa8", accent_hi="#a58bc9", pick="#26282c", track="#2a2c30")


def notifications_file():
    from app import core
    return Path(core.SETTINGS_FILE).with_name("notifications.json")


def when_text(stamp):
    seconds = max(0, time.time() - float(stamp or 0))
    if seconds < 60:
        return str(msg("Just now"))
    if seconds < 3600:
        return str(msg("{0} min ago", int(seconds // 60)))
    if seconds < 86400:
        return str(msg("{0} h ago", int(seconds // 3600)))
    return time.strftime("%d.%m.%Y", time.localtime(float(stamp)))


class NotificationStore(QObject):
    """Every notification, shared by all Shine Up windows and kept between runs."""
    changed = Signal()
    posted = Signal(dict)

    def __init__(self):
        super().__init__()
        self.items = []
        self.load()
        self.saved_stamp = self.file_stamp()
        # A notification written into the file from outside (shown: false) slides in like any other:
        # straight away while Shine Up is open, or at the next start.
        from PySide6.QtCore import QFileSystemWatcher
        self.watcher = QFileSystemWatcher(self)
        folder = notifications_file().parent
        if folder.is_dir():
            self.watcher.addPath(str(folder))
        self.watch_timer = QTimer(self)
        self.watch_timer.setSingleShot(True)
        self.watch_timer.setInterval(300)
        self.watch_timer.timeout.connect(self.pick_up_new)
        self.watcher.directoryChanged.connect(lambda _path: self.watch_timer.start())
        self.watcher.fileChanged.connect(lambda _path: self.watch_timer.start())

    @staticmethod
    def file_stamp():
        try:
            stat = notifications_file().stat()
            return stat.st_mtime_ns, stat.st_size
        except OSError:
            return None

    def pick_up_new(self):
        """Reload when someone else changed the file, and announce what has not been shown yet."""
        stamp = self.file_stamp()
        if stamp is None or stamp == self.saved_stamp:
            return
        known = {item["id"] for item in self.items}
        self.load()
        self.saved_stamp = stamp
        fresh = [item for item in self.items if item["id"] not in known and item.get("shown") is False]
        self.changed.emit()
        self.announce(fresh)

    def announce_unseen(self):
        """At start: notifications that arrived while Shine Up was closed."""
        self.announce([item for item in self.items if item.get("shown") is False])

    def announce(self, items):
        if not items:
            return
        for item in items:
            item["shown"] = True
        self.save()
        for item in reversed(items[:3]):
            self.posted.emit(item)

    def load(self):
        try:
            data = json.loads(notifications_file().read_text(encoding="utf-8"))
            self.items = [i for i in data if isinstance(i, dict) and i.get("id") and i.get("title")][:KEEP]
        except (OSError, ValueError, TypeError):
            self.items = []

    def save(self):
        try:
            path = notifications_file()
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(".tmp")
            temp.write_text(json.dumps(self.items[:KEEP], ensure_ascii=False, indent=1), encoding="utf-8")
            temp.replace(path)
            self.saved_stamp = self.file_stamp()
        except OSError:
            pass

    def post(self, kind, title, body="", action="", data=None, key="", when=None):
        """Add a notification (once per key) and announce it. Returns it, or None if it was already there.
        `when` is the time it is about (a release's publication), when that is not now."""
        if key and any(item.get("key") == key for item in self.items):
            return None
        item = {"id": uuid.uuid4().hex[:12], "key": key, "kind": kind, "title": str(title), "body": str(body),
                "time": min(time.time(), float(when)) if when else time.time(), "read": False, "shown": True, "action": action, "data": data or {}}
        self.items.insert(0, item)
        del self.items[KEEP:]
        self.save()
        self.changed.emit()
        self.posted.emit(item)
        return item

    def unread(self):
        return sum(1 for item in self.items if not item.get("read"))

    def mark_read(self, item_id=None):
        for item in self.items:
            if item_id is None or item["id"] == item_id:
                item["read"] = True
        self.save()
        self.changed.emit()

    def remove(self, item_id):
        self.items = [item for item in self.items if item["id"] != item_id]
        self.save()
        self.changed.emit()

    def clear(self):
        self.items = []
        self.save()
        self.changed.emit()


_store = None


def store():
    global _store
    if _store is None:
        _store = NotificationStore()
    return _store


def paint_kind(p, rect, kind, colors):
    """The round mark at the start of a notice: what it is about."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    tint = {"update": "#7357D9", "cloud": "#3E8EDE", "warning": "#E5484D"}.get(kind, "#7357D9")
    p.setBrush(QColor(tint))
    p.drawEllipse(rect)
    s = rect.width() / 24
    p.translate(rect.topLeft())
    p.scale(s, s)
    pen = QPen(QColor("#ffffff"), 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if kind == "update":
        # an arrow coming down onto a line
        p.drawLine(QPointF(12, 6), QPointF(12, 15))
        p.drawPolyline([QPointF(8, 11.5), QPointF(12, 15.5), QPointF(16, 11.5)])
        p.drawLine(QPointF(7.5, 18.5), QPointF(16.5, 18.5))
    elif kind == "cloud":
        path = QPainterPath(QPointF(8, 17))
        path.cubicTo(4, 17, 4, 11.5, 8, 11.5)
        path.cubicTo(8.5, 7, 15, 6.5, 16, 10.5)
        path.cubicTo(20, 10.5, 20, 17, 16, 17)
        path.closeSubpath()
        p.drawPath(path)
    elif kind == "warning":
        p.drawLine(QPointF(12, 7), QPointF(12, 13.5))
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(12, 17), .8, .8)
    else:
        bell_shape(p, QColor("#ffffff"), 1.6)
    p.restore()


def bell_shape(p, color, width=1.7):
    """A bell on a 24 unit square."""
    pen = QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath(QPointF(5.5, 16.5))
    path.lineTo(6.8, 14.6)
    path.lineTo(6.8, 10.5)
    path.cubicTo(6.8, 7.2, 9.2, 5.2, 12, 5.2)
    path.cubicTo(14.8, 5.2, 17.2, 7.2, 17.2, 10.5)
    path.lineTo(17.2, 14.6)
    path.lineTo(18.5, 16.5)
    path.closeSubpath()
    p.drawPath(path)
    p.drawArc(QRectF(10, 16.8, 4, 3.6), 180 * 16, 180 * 16)
    p.drawLine(QPointF(12, 3.6), QPointF(12, 5.2))


class NotificationBell(QWidget):
    """The round bell button; a purple badge shows how many notifications are unread."""
    clicked = Signal()

    def __init__(self, parent, compact=False):
        super().__init__(parent)
        self.setObjectName("notificationBell")
        see_through(self)
        # compact: a plain bell in the status line, as in desktop editors; else the round button.
        self.compact = compact
        self.setFixedSize(*((28, 22) if compact else (BELL, BELL)))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setToolTip(str(msg("Notifications")))
        self.setAccessibleName(str(msg("Notifications")))
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.count = 0
        self.hover = False
        self.ring = 0.0
        self.swing = QVariantAnimation(self)
        self.swing.setDuration(900)
        self.swing.setStartValue(0.0)
        self.swing.setEndValue(1.0)
        self.swing.valueChanged.connect(self._ring)

    def _ring(self, value):
        import math
        value = float(value)
        self.ring = math.sin(value * math.pi * 5) * (1 - value) * 16
        self.update()

    def ring_once(self):
        self.swing.stop()
        self.swing.start()

    def set_count(self, count):
        self.count = count
        tip = str(msg("Notifications"))
        if count:
            tip += f" · {count}"
        self.setToolTip(tip)
        self.update()

    def event(self, event):
        if event.type() == QEvent.Type.HoverEnter:
            self.hover = True
            self.update()
        elif event.type() == QEvent.Type.HoverLeave:
            self.hover = False
            self.update()
        return super().event(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(event)

    def paint_compact(self, c):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.hover or self.hasFocus():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c["pick"]))
            p.drawRoundedRect(QRectF(self.rect()), 4, 4)
        center = QRectF(self.rect()).center()
        p.save()
        p.translate(center)
        p.rotate(self.ring)
        p.scale(15 / 24, 15 / 24)
        p.translate(-12, -12)
        bell_shape(p, QColor(c["ink"] if self.hover else c["muted"]), 2.0)
        p.restore()
        if self.count:
            # Unread: a small dot on the bell's shoulder; the tooltip says how many.
            p.setPen(QPen(QColor(c["back"]), 1.5))
            p.setBrush(QColor(c["accent_hi"]))
            p.drawEllipse(QPointF(center.x() + 5, center.y() - 4.5), 3.2, 3.2)
        p.end()

    def paintEvent(self, event):
        c = _colors(self)
        if self.compact:
            self.paint_compact(c)
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        circle = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(QColor(c["pick"] if self.hover else c["card"]))
        p.setPen(QPen(QColor(c["accent"] if self.hasFocus() else c["line"]), 1))
        p.drawEllipse(circle)
        p.save()
        p.translate(circle.center())
        p.rotate(self.ring)
        p.translate(-12, -12)
        bell_shape(p, QColor(c["ink"]))
        p.restore()
        if self.count:
            text = "9+" if self.count > 9 else str(self.count)
            font = QFont(self.font())
            font.setPixelSize(10)
            font.setBold(True)
            p.setFont(font)
            width = max(16, QFontMetrics(font).horizontalAdvance(text) + 8)
            badge = QRectF(self.width() - width + 1, 0, width, 16)
            p.setPen(QPen(QColor(c["back"]), 2))
            p.setBrush(QColor(c["accent"]))
            p.drawRoundedRect(badge, 8, 8)
            p.setPen(QColor("#ffffff"))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, text)
        p.end()


class _Card(QFrame):
    """A rounded card painted by hand: smooth corners, no shadow, theme colours."""

    def __init__(self, parent, radius=4):
        super().__init__(parent)
        self.radius = radius
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, event):
        c = _colors(self)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(c["back"]))
        p.setPen(QPen(QColor(c["line"]), 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), self.radius, self.radius)
        p.end()


class NotificationToast(_Card):
    """One notice sliding in at the bottom right."""
    opened = Signal(dict)
    closed = Signal()

    def __init__(self, parent, item):
        super().__init__(parent, 4)
        self.item = item
        self.setObjectName("notificationToast")
        see_through(self)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedWidth(TOAST_WIDTH)
        self.setAccessibleName(item["title"])
        c = _colors(self)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 14, 10, 18)
        layout.setSpacing(12)
        self.mark = see_through(QWidget())
        self.mark.setObjectName("notificationMark")
        see_through(self.mark)
        self.mark.setFixedSize(32, 32)
        self.mark.paintEvent = self._paint_mark
        layout.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(3)
        head = QHBoxLayout()
        head.setSpacing(6)
        app_name = QLabel("Shine Up · " + str(msg("Just now")))
        app_name.setStyleSheet(f"color:{c['muted']};font-size:8.5pt;background:transparent;")
        head.addWidget(app_name)
        head.addStretch(1)
        text.addLayout(head)
        title = QLabel(item["title"])
        title.setWordWrap(True)
        title.setStyleSheet(f"color:{c['ink']};font-size:10.5pt;font-weight:600;background:transparent;")
        text.addWidget(title)
        if item.get("body"):
            body = QLabel(item["body"])
            body.setWordWrap(True)
            body.setMaximumHeight(QFontMetrics(body.font()).lineSpacing() * 2 + 6)
            body.setStyleSheet(f"color:{c['muted']};font-size:9.5pt;background:transparent;")
            text.addWidget(body)
        layout.addLayout(text, 1)
        close = QToolButton()
        close.setText("✕")
        close.setFixedSize(24, 24)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setToolTip(str(msg("Close")))
        close.setAccessibleName(str(msg("Close")))
        close.setStyleSheet(f"QToolButton{{background:transparent;border:none;border-radius:12px;color:{c['muted']};"
                            f"font-size:9pt;}} QToolButton:hover{{background:{c['pick']};color:{c['ink']};}}")
        close.clicked.connect(self.closed.emit)
        layout.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        self.adjustSize()

    def _paint_mark(self, event):
        p = QPainter(self.mark)
        paint_kind(p, QRectF(0, 0, 32, 32), self.item.get("kind", ""), _colors(self))
        p.end()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.opened.emit(self.item)


class NotificationRow(QFrame):
    """One notification in the notification window."""
    opened = Signal(dict)
    removed = Signal(str)

    def __init__(self, item, colors):
        super().__init__()
        self.setObjectName("notificationRow")
        see_through(self)
        self.item = item
        self.c = colors
        self.hover = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(item["title"])
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 12, 8, 12)
        layout.setSpacing(12)
        self.mark = QWidget()
        self.mark.setObjectName("notificationMark")
        see_through(self.mark)
        self.mark.setFixedSize(30, 30)
        self.mark.paintEvent = self._paint_mark
        layout.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(3)
        title = QLabel(item["title"])
        title.setWordWrap(True)
        weight = 600 if not item.get("read") else 500
        title.setStyleSheet(f"color:{colors['ink']};font-size:10pt;font-weight:{weight};background:transparent;")
        text.addWidget(title)
        if item.get("body"):
            body = QLabel(item["body"])
            body.setWordWrap(True)
            body.setStyleSheet(f"color:{colors['muted']};font-size:9pt;background:transparent;")
            text.addWidget(body)
        stamp = QLabel(when_text(item.get("time")))
        stamp.setStyleSheet(f"color:{colors['muted']};font-size:8.5pt;background:transparent;")
        text.addWidget(stamp)
        layout.addLayout(text, 1)
        side = QVBoxLayout()
        side.setSpacing(6)
        remove = QToolButton()
        remove.setText("✕")
        remove.setFixedSize(24, 24)
        remove.setToolTip(str(msg("Remove")))
        remove.setAccessibleName(str(msg("Remove")))
        remove.setCursor(Qt.CursorShape.PointingHandCursor)
        remove.setStyleSheet(f"QToolButton{{background:transparent;border:none;border-radius:12px;color:{colors['muted']};"
                             f"font-size:8.5pt;}} QToolButton:hover{{background:{colors['pick']};color:{colors['ink']};}}")
        remove.clicked.connect(lambda: self.removed.emit(item["id"]))
        side.addWidget(remove)
        side.addStretch(1)
        layout.addLayout(side)

    def _paint_mark(self, event):
        p = QPainter(self.mark)
        paint_kind(p, QRectF(0, 0, 30, 30), self.item.get("kind", ""), self.c)
        p.end()

    def event(self, event):
        if event.type() in (QEvent.Type.HoverEnter, QEvent.Type.HoverLeave):
            self.hover = event.type() == QEvent.Type.HoverEnter
            self.update()
        return super().event(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.opened.emit(self.item)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(QPen(QColor(self.c["line"]), 1))
        p.setBrush(QColor(self.c["pick"] if self.hover else self.c["card"]))
        p.drawRoundedRect(rect, 4, 4)
        if not self.item.get("read"):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self.c["accent"]))
            p.drawEllipse(QPointF(5.5, rect.center().y()), 3, 3)
        p.end()


class NotificationPanel(_Card):
    """The notification window: a flat side panel along the window's right edge, beside the pages,
    set off by one thin line, like the side bars of desktop editors. It opens and closes at once."""
    opened = Signal(dict)
    slid = Signal()          # opened or closed

    def __init__(self, parent, bell_inside=True):
        super().__init__(parent, 0)
        self.setObjectName("notificationPanel")
        see_through(self)
        self.setAccessibleName(str(msg("Notifications")))
        self.setFixedWidth(PANEL_WIDTH)
        self.hide()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 14, 14)
        layout.setSpacing(10)
        head = QHBoxLayout()
        title = self.title = QLabel(str(msg("Notifications")))
        head.addWidget(title)
        head.addStretch(1)
        close = self.close_button = QToolButton()
        close.setText("✕")
        close.setFixedSize(28, 26)
        close.setToolTip(str(msg("Close")))
        close.setAccessibleName(str(msg("Close")))
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.slide_out)
        head.addWidget(close)
        layout.addLayout(head)
        tools = QHBoxLayout()
        tools.setSpacing(6)
        self.read_all = QPushButton(str(msg("Mark all as read")))
        self.read_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.read_all.clicked.connect(lambda: store().mark_read())
        tools.addWidget(self.read_all)
        tools.addStretch(1)
        self.clear_all = QPushButton(str(msg("Clear all")))
        self.clear_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_all.clicked.connect(lambda: store().clear())
        tools.addWidget(self.clear_all)
        layout.addLayout(tools)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list = QWidget()
        self.list.setObjectName("notificationList")
        self.list.setStyleSheet("QWidget#notificationList{background:transparent;}")
        self.rows = QVBoxLayout(self.list)
        self.rows.setContentsMargins(0, 0, 4, 0)
        self.rows.setSpacing(8)
        self.scroll.setWidget(self.list)
        self.scroll.viewport().setStyleSheet("background:transparent;")
        layout.addWidget(self.scroll, 1)
        # The bottom row is the bell's: the window carries it there, fully inside.
        if bell_inside:
            layout.addSpacing(BELL_INSET + BELL - 14)
        self.closing = False
        self.colour()
        store().changed.connect(self.refill)
        self.refill()

    def colour(self):
        """The window's colours; called again when the theme was changed since."""
        c = self.c = _colors(self)
        self.title.setStyleSheet(f"color:{c['ink']};font-size:11pt;font-weight:600;background:transparent;")
        self.close_button.setStyleSheet(f"QToolButton{{background:transparent;border:none;border-radius:4px;color:{c['muted']};"
                                        f"font-size:10pt;}} QToolButton:hover{{background:{c['pick']};color:{c['ink']};}}")
        link = (f"QPushButton{{background:transparent;border:none;color:{c['accent_hi'] if not c['light'] else c['accent']};"
                f"font-size:9pt;font-weight:600;padding:2px 0;}} QPushButton:hover{{text-decoration:underline;}}"
                f" QPushButton:disabled{{color:{c['muted']};}}")
        self.read_all.setStyleSheet(link)
        self.clear_all.setStyleSheet(link)
        self.scroll.setStyleSheet(
            "QScrollArea{background:transparent;border:none;}"
            f"QScrollBar:vertical{{background:transparent;width:8px;margin:2px;}}"
            f"QScrollBar::handle:vertical{{background:{c['line']};border-radius:3px;min-height:30px;}}"
            "QScrollBar::add-line,QScrollBar::sub-line{height:0;}"
            "QScrollBar::add-page,QScrollBar::sub-page{background:transparent;}")

    def refill(self):
        if _colors(self) != self.c:
            self.colour()
        while self.rows.count():
            child = self.rows.takeAt(0).widget()
            if child is not None:
                child.hide()   # gone at once, not left on screen until it is deleted
                child.deleteLater()
        items = store().items
        if not items:
            empty = QWidget()
            empty.setStyleSheet("background:transparent;")
            box = QVBoxLayout(empty)
            box.setContentsMargins(10, 60, 10, 10)
            box.setSpacing(8)
            mark = QWidget()
            mark.setObjectName("notificationMark")
            see_through(mark)
            mark.setFixedSize(52, 52)

            def paint(event, mark=mark):
                p = QPainter(mark)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(self.c["card"]))
                p.drawEllipse(QRectF(0, 0, 52, 52))
                p.translate(8, 8)
                p.scale(36 / 24, 36 / 24)
                bell_shape(p, QColor(self.c["muted"]), 1.4)
                p.end()
            mark.paintEvent = paint
            box.addWidget(mark, 0, Qt.AlignmentFlag.AlignHCenter)
            text = QLabel(str(msg("No notifications yet")))
            text.setAlignment(Qt.AlignmentFlag.AlignCenter)
            text.setStyleSheet(f"color:{self.c['ink']};font-size:10.5pt;font-weight:600;background:transparent;")
            box.addWidget(text)
            hint = QLabel(str(msg("New versions of Shine Up and other news show up here.")))
            hint.setWordWrap(True)
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hint.setStyleSheet(f"color:{self.c['muted']};font-size:9pt;background:transparent;")
            box.addWidget(hint)
            self.rows.addWidget(empty)
        for item in items:
            row = NotificationRow(item, self.c)
            row.opened.connect(self.opened.emit)
            row.removed.connect(store().remove)
            self.rows.addWidget(row)
        self.rows.addStretch(1)
        self.read_all.setEnabled(store().unread() > 0)
        self.clear_all.setEnabled(bool(items))

    # ----- opening and closing -------------------------------------------------------------------
    def paintEvent(self, event):
        from app.widgets.common import hairline
        c = _colors(self)
        if c != self.c:
            QTimer.singleShot(0, self.refill)      # the theme changed while the window is open
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(c["back"]))
        p.fillRect(QRectF(0, 0, hairline(self), self.height()), QColor(c["line"]))
        p.end()

    def target_rect(self):
        area = self.parentWidget().rect()
        top = getattr(self.parentWidget(), "notification_top", lambda: 0)()
        floor = floor_of(self.parentWidget())
        return QRect(area.width() - PANEL_WIDTH, top, PANEL_WIDTH, max(200, floor - top))

    def place(self):
        self.setGeometry(self.target_rect())

    def slide_in(self):
        self.closing = False
        self.place()
        self.show()
        self.raise_()
        self.setFocus()
        self.slid.emit()

    def slide_out(self):
        if not self.isVisible():
            return
        self.hide()
        self.closing = False
        self.slid.emit()
        QApplication.instance().removeEventFilter(self.parentWidget().notifications)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.slide_out()
            return
        super().keyPressEvent(event)


def animations_on(widget):
    window = widget.window()
    settings = getattr(window, "settings", None)
    return bool(settings.get("animations_enabled", True)) if isinstance(settings, dict) else True


def floor_of(window):
    """Where the window's usable area ends: above its status line, so the bell sits inside the page card."""
    floor = getattr(window, "notification_floor", None)
    return floor() if floor is not None else window.rect().height()


class NotificationLayer(QObject):
    """Places the bell, the notices and the notification window on one Shine Up window."""
    TOAST_MS = 7000

    def __init__(self, window, open_item):
        super().__init__(window)
        self.window = window
        self.open_item = open_item
        strip = getattr(window, "library_footer", None)
        # Where the window has a status line, the bell is a plain button at its right end.
        self.docked = strip is not None and hasattr(strip, "add_trailing")
        if self.docked:
            self.bell = NotificationBell(strip, compact=True)
            strip.add_trailing(self.bell)
        else:
            self.bell = NotificationBell(window)
        self.bell.clicked.connect(self.toggle_panel)
        self.panel = NotificationPanel(window, bell_inside=not self.docked)
        self.panel.opened.connect(self.open_from_panel)
        self.panel.slid.connect(self.follow_panel)
        self.toast = None
        self.toast_offset = 0.0   # 0 = in place, 1 = off to the right
        self.toast_motion = QVariantAnimation(self)
        self.toast_motion.valueChanged.connect(self._toast_step)
        self.toast_motion.finished.connect(self._toast_done)
        self.toast_leaving = False
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self.dismiss_toast)
        self.queue = []
        self.enabled = True
        store().changed.connect(self.refresh_count)
        window.installEventFilter(self)
        frame = getattr(window, "library_frame", None)
        if frame is not None:
            frame.installEventFilter(self)
        self.refresh_count()
        self.place()

    # ----- placing ------------------------------------------------------------------------------
    def bell_home(self):
        # The same distance from the page card's right and bottom edges, so it sits square in the corner.
        right = getattr(self.window, "notification_right", lambda: self.window.rect().width())()
        return QPoint(right - MARGIN - BELL, floor_of(self.window) - MARGIN - BELL)

    def place(self):
        visible = self.enabled
        self.bell.setVisible(visible)
        if not visible:
            self.panel.hide()
            self.drop_toast()
            return
        if self.toast is not None:
            self._toast_step(self.toast_offset)
        else:
            self.move_bell(self.bell_home())
        if self.panel.isVisible():
            self.panel.place()
            self.follow_panel()
        self.raise_all()

    def move_bell(self, point):
        """The floating bell goes where it is told; one in the status line stays there."""
        if not self.docked:
            self.bell.move(point)

    def raise_all(self):
        if self.toast is not None:
            self.toast.raise_()
        if self.panel.isVisible():
            self.panel.raise_()
        self.bell.raise_()

    def follow_panel(self):
        """The notification window carries the bell like a notice does: on its bottom-left corner."""
        reserve = getattr(self.window, "reserve_notification_room", None)
        if reserve is not None:
            # The pages make room, so the window sits beside them, not over them.
            reserve(PANEL_WIDTH if self.panel.isVisible() else 0)
        if self.panel.isVisible() or self.toast is None:
            # The bell keeps its place in the corner; with the window open that is inside it.
            self.move_bell(self.bell_home())

    def set_enabled(self, enabled):
        if enabled != self.enabled:
            self.enabled = enabled
            self.place()

    def refresh_count(self):
        self.bell.set_count(store().unread())

    def eventFilter(self, obj, event):
        kind = event.type()
        if obj is self.window or obj is getattr(self.window, "library_frame", None):
            # The window, or the pages' card above the status line, changed size.
            if kind == QEvent.Type.Resize:
                self.place()
            elif kind == QEvent.Type.ChildAdded:
                QTimer.singleShot(0, self.raise_all)
        elif obj is self.toast:
            # Reading the notice keeps it; it leaves a little after the pointer does.
            if kind == QEvent.Type.Enter:
                self.toast_timer.stop()
            elif kind == QEvent.Type.Leave and not self.toast_leaving:
                self.toast_timer.start(2500)
        if kind == QEvent.Type.MouseButtonPress and self.panel.isVisible() and not self.panel.closing:
            # A click anywhere else in this window closes the notification window.
            widget = obj if isinstance(obj, QWidget) else None
            if widget is not None and widget.window() is self.window:
                point = widget.mapTo(self.window, event.position().toPoint())
                on_bell = self.bell.rect().contains(self.bell.mapFrom(self.window, point))
                if not self.panel.geometry().contains(point) and not on_bell:
                    self.panel.slide_out()
        return False

    # ----- the notification window ----------------------------------------------------------------
    def toggle_panel(self):
        if self.panel.isVisible() and not self.panel.closing:
            self.panel.slide_out()
            return
        self.drop_toast()
        self.panel.refill()
        self.panel.slide_in()
        self.raise_all()
        QApplication.instance().installEventFilter(self)

    def open_from_panel(self, item):
        self.panel.slide_out()
        self.open(item)

    def open(self, item):
        store().mark_read(item["id"])
        self.open_item(item)

    # ----- a notice sliding in ------------------------------------------------------------------
    def show_toast(self, item):
        if not self.enabled or self.panel.isVisible():
            return
        if self.toast is not None:
            self.queue.append(item)
            return
        toast = self.toast = NotificationToast(self.window, item)
        toast.opened.connect(self.open_from_toast)
        toast.closed.connect(self.dismiss_toast)
        toast.installEventFilter(self)
        toast.show()
        self.toast_leaving = False
        self.toast_offset = 1.0
        self._toast_step(1.0)
        self.raise_all()
        self.bell.ring_once()
        self._animate_toast(1.0, 0.0, 620, QEasingCurve.Type.OutCubic)
        self.toast_timer.start(self.TOAST_MS)

    def toast_rect(self, offset):
        """Where the notice is: offset 0 in place at the bottom right, 1 just past the right edge."""
        area = self.window.rect()
        height = max(TOAST_MIN_HEIGHT, self.toast.sizeHint().height() if self.toast else 90)
        bottom = floor_of(self.window) - 12    # low enough for the bell to sit inside its corner
        right = area.width() - MARGIN
        x = right - TOAST_WIDTH
        x += round(offset * (area.width() - x + 8))
        return QRect(x, bottom - height, TOAST_WIDTH, height)

    def _toast_step(self, value):
        self.toast_offset = float(value)
        if self.toast is None:
            return
        rect = self.toast_rect(self.toast_offset)
        self.toast.setGeometry(rect)
        home = self.bell_home()
        # As with the notification window: the bell rises to its row while the notice comes in,
        # then rides fully inside the notice's bottom-left corner.
        final = self.toast_rect(0.0)
        start = self.toast_rect(1.0).x()
        pickup = home.x() - BELL_INSET
        rise = max(0.0, min(1.0, (start - rect.x()) / max(1, start - pickup)))
        rise = 1 - (1 - rise) ** 2
        inside = final.bottom() + 1 - BELL_INSET - BELL
        x = min(home.x(), rect.x() + BELL_INSET)
        self.move_bell(QPoint(x, round(home.y() + (inside - home.y()) * rise)))

    def _animate_toast(self, start, end, duration, curve):
        self.toast_motion.stop()
        self.toast_motion.setStartValue(float(start))
        self.toast_motion.setEndValue(float(end))
        self.toast_motion.setEasingCurve(curve)
        self.toast_motion.setDuration(duration if animations_on(self.window) else 1)
        self.toast_motion.start()

    def _toast_done(self):
        if self.toast_leaving:
            self.drop_toast()
            if self.queue:
                QTimer.singleShot(250, lambda: self.show_toast(self.queue.pop(0)) if self.queue else None)

    def dismiss_toast(self):
        if self.toast is None or self.toast_leaving:
            return
        self.toast_timer.stop()
        self.toast_leaving = True
        self._animate_toast(self.toast_offset, 1.0, 420, QEasingCurve.Type.InCubic)

    def drop_toast(self):
        self.toast_timer.stop()
        self.toast_motion.stop()
        if self.toast is not None:
            self.toast.hide()
            self.toast.deleteLater()
            self.toast = None
        self.toast_leaving = False
        self.toast_offset = 0.0
        self.move_bell(self.bell_home())

    def open_from_toast(self, item):
        self.queue.clear()
        self.drop_toast()
        self.open(item)
