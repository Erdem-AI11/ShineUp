"""Shine Up's notifications: a yellow bell at the left end of the bar below, and the rounded window that rises
out of it with everything that has arrived.

A new notification makes the bell swing, as a real one that was struck; nothing slides in over the pages."""
import json
import math
import time
import uuid
from pathlib import Path

from PySide6.QtCore import (QEasingCurve, QEvent, QObject, QPoint, QPointF, QRectF, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QScrollArea, QToolButton,
                               QVBoxLayout, QWidget)

from app.core import msg

PANEL_WIDTH, PANEL_HEIGHT = 372, 500     # the window over the bell, at its largest
TAIL, CORNER = 10, 18                    # its point towards the bell, and its corners
YELLOW, YELLOW_OVER = "#ffc83d", "#ffd873"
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
                    accent="#ea3d14", accent_hi="#f2552d", pick="#eceef1", track="#e6e8eb")
    return dict(light=False, back="#131316", card="#1f2024", line="#303236", ink="#e6e8eb", muted="#9298a1",
                accent="#ea3d14", accent_hi="#ff7a52", pick="#26282c", track="#2a2c30")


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
    tint = {"update": "#EA3D14", "cloud": "#DE5E3E", "warning": "#E5484D", "people": "#0F8F7E"}.get(kind, "#EA3D14")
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
    elif kind == "people":
        from app.widgets.menu_symbols import draw_symbol
        p.translate(4.6, 4.2)
        p.scale(.62, .62)
        p.setPen(QPen(QColor("#ffffff"), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        draw_symbol(p, "people", QColor("#ffffff"))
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
    """The yellow bell in the bar; a red badge shows how many notifications are unread."""
    clicked = Signal()
    SWING_MS, REACH, SPEED = 1900, 30, 3.4      # how long it swings, how far (degrees), swings a second

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("notificationBell")
        see_through(self)
        self.setFixedSize(40, 40)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setToolTip(str(msg("Notifications")))
        self.setAccessibleName(str(msg("Notifications")))
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.count = 0
        self.hover = False
        self.turn = self.clapper = 0.0
        self.swing = QVariantAnimation(self)
        self.swing.setDuration(self.SWING_MS)
        self.swing.setStartValue(0.0)
        self.swing.setEndValue(1.0)
        self.swing.valueChanged.connect(self._swing)

    def _swing(self, value):
        # A struck bell: a fast swing that dies away; the clapper trails behind it.
        value = float(value)
        phase = value * self.SWING_MS / 1000 * self.SPEED * 2 * math.pi
        fade = (1 - value) ** 1.6
        self.turn = math.sin(phase) * fade * self.REACH
        self.clapper = math.sin(phase - .9) * fade * 3.2
        self.update()

    def ring(self):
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
        if event.type() in (QEvent.Type.HoverEnter, QEvent.Type.HoverLeave):
            self.hover = event.type() == QEvent.Type.HoverEnter
            self.update()
        return super().event(event)

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        from app.widgets.bar_colour import bar_colours
        bar = bar_colours(self)
        light = bar["light"]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if self.hover or self.hasFocus():
            # As the bar's places: no field behind it, a faint sky line under it.
            line = QColor("#e0461f" if light else "#ff7a52")
            line.setAlpha(110)
            p.setBrush(line)
            p.drawRoundedRect(QRectF(self.width() / 2 - 6, self.height() - 5, 12, 3), 1.5, 1.5)
        p.save()
        p.translate(7, 6)                       # a 26 pixel square
        p.translate(13, 3)                      # it hangs from its top
        p.rotate(self.turn)
        p.translate(-13, -3)
        from app.widgets.rail_icons import DARK as SYMBOL_DARK, LIGHT as SYMBOL_LIGHT, paint_symbol
        colours = dict(SYMBOL_LIGHT if light else SYMBOL_DARK)
        colours["amber"] = "#f2a900" if light else (YELLOW_OVER if self.hover else YELLOW)     # always its own yellow
        from app.identity import look
        trial = look(bool(light))
        paint_symbol(p, "bell", 0, 0, light, colours, clapper=self.clapper, mono=trial["ink"] if trial else None)
        p.restore()
        if self.count:
            text = "9+" if self.count > 9 else str(self.count)
            font = QFont(self.font())
            font.setPixelSize(10)
            font.setBold(True)
            p.setFont(font)
            width = max(15, QFontMetrics(font).horizontalAdvance(text) + 8)
            badge = QRectF(self.width() - width - 1, 2, width, 15)
            p.setBrush(QColor("#e5384a"))
            p.drawRoundedRect(badge, 7.5, 7.5)
            p.setPen(QColor("#ffffff"))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, text)
        p.end()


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
        self.lit = 0.0                # how far the pointer's light has come up
        self.glide = QVariantAnimation(self)
        self.glide.setDuration(130)
        self.glide.valueChanged.connect(self._light)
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
        stamp = self.stamp = QLabel(when_text(item.get("time")))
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

    def _light(self, value):
        self.lit = float(value)
        self.update()

    def event(self, event):
        if event.type() in (QEvent.Type.HoverEnter, QEvent.Type.HoverLeave):
            goal = 1.0 if event.type() == QEvent.Type.HoverEnter else 0.0
            self.glide.stop()
            if animations_on(self):
                self.glide.setStartValue(self.lit)
                self.glide.setEndValue(goal)
                self.glide.start()
            else:
                self._light(goal)
        return super().event(event)

    def fold_away(self, step, done):
        """The row fades and closes up, and the rows below move into its place."""
        self.setEnabled(False)
        fade = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(fade)
        height = self.height()
        self.folding = QVariantAnimation(self)
        self.folding.setDuration(170)
        self.folding.setStartValue(1.0)
        self.folding.setEndValue(0.0)
        self.folding.setEasingCurve(QEasingCurve.Type.InOutCubic)

        def fold(value):
            fade.setOpacity(max(0.0, float(value) * 1.6 - .6))
            self.setFixedHeight(max(0, round(height * float(value))))
            step()
        self.folding.valueChanged.connect(fold)
        self.folding.finished.connect(done)
        self.folding.start()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.opened.emit(self.item)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(Qt.PenStyle.NoPen)
        rest, over = QColor(self.c["card"]), QColor(self.c["pick"])
        p.setBrush(QColor.fromRgbF(*(a + (b - a) * self.lit for a, b in zip(rest.getRgbF()[:3], over.getRgbF()[:3]))))
        p.drawRoundedRect(rect, 10, 10)
        if not self.item.get("read"):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self.c["accent"]))
            p.drawEllipse(QPointF(5.5, rect.center().y()), 3, 3)
        p.end()


class SmoothScroll(QScrollArea):
    """A list whose mouse wheel glides instead of jumping."""
    def __init__(self):
        super().__init__()
        self.goal = 0
        self.glide = QVariantAnimation(self)
        self.glide.setDuration(190)
        self.glide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.glide.valueChanged.connect(lambda value: self.verticalScrollBar().setValue(round(value)))

    def wheelEvent(self, event):
        bar, turn = self.verticalScrollBar(), event.angleDelta().y()
        if not event.pixelDelta().isNull() or not turn or not animations_on(self):
            self.glide.stop()
            super().wheelEvent(event)         # a touchpad is smooth by itself
            return
        moving = self.glide.state() == QVariantAnimation.State.Running
        self.goal = max(bar.minimum(), min(bar.maximum(), (self.goal if moving else bar.value()) - turn * .8))
        self.glide.stop()
        self.glide.setStartValue(float(bar.value()))
        self.glide.setEndValue(float(self.goal))
        self.glide.start()
        event.accept()


class RisingPicture(QWidget):
    """The notification window while it opens or closes: a picture of it that comes up out of the bell, or
    goes back into it. Short: it must never be waited for."""
    ROOM = 0
    top_room = 0
    finished = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("notificationRising")
        see_through(self)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()
        self.grown = 0.0
        self.motion = QVariantAnimation(self)
        self.motion.valueChanged.connect(self._step)
        self.motion.finished.connect(self._done)

    def _step(self, value):
        self.grown = float(value)
        self.update()

    def _done(self):
        self.hide()
        self.finished.emit()

    def run(self, picture, box, tip, opening):
        """`tip`: the point over the bell that it grows out of, in the picture."""
        self.picture, self.tip = picture, QPointF(tip)
        below = self.tip.y() < 1      # it grows down out of a bell above it (the masthead)
        self.setGeometry(box.adjusted(-self.ROOM, 0 if below else -self.ROOM, self.ROOM, self.ROOM if below else 0))
        self.top_room = 0 if below else self.ROOM
        self.grown = 0.0 if opening else 1.0
        self.motion.stop()
        self.motion.setStartValue(self.grown)
        self.motion.setEndValue(1.0 - self.grown)
        self.motion.setDuration(150 if opening else 100)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.show()
        self.raise_()
        self.motion.start()

    def paintEvent(self, _event):
        grown = max(0.0, self.grown)
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.setOpacity(min(1.0, grown * 1.4))
        p.translate(self.tip + QPointF(self.ROOM, self.top_room))
        p.scale(.9 + .1 * grown, .9 + .1 * grown)
        p.translate(-self.tip)
        p.drawPixmap(0, 0, self.picture)
        p.end()


class NotificationPanel(QFrame):
    """The notification window: a rounded card right above the bell, inside the Shine Up window; it stays there."""
    opened = Signal(dict)

    def __init__(self, parent, bell):
        super().__init__(parent)
        self.bell = bell
        self.tip = 30
        self.below = False               # under a bell in the masthead, its point upwards
        self.setObjectName("notificationPanel")
        see_through(self)
        self.setAccessibleName(str(msg("Notifications")))
        self.hide()
        self.rising = RisingPicture(parent)
        self.rising.finished.connect(self._risen)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 14, 12 + TAIL)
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
        self.scroll = SmoothScroll()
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
        self.closing = False
        self.leaving = set()             # rows closing up, not yet out of the store
        self.quiet = False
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

    def let_go(self, item_id):
        """One notification taken away: its row closes up, the others stay where they are."""
        row = next((r for r in self.list.findChildren(NotificationRow) if r.item["id"] == item_id), None)
        if row is None or item_id in self.leaving:
            return
        if not self.isVisible() or not animations_on(self) or len(store().items) == 1:
            store().remove(item_id)
            return
        self.leaving.add(item_id)

        def done():
            self.leaving.discard(item_id)
            self.rows.removeWidget(row)
            row.hide()
            row.deleteLater()
            self.quiet = True
            store().remove(item_id)
            self.quiet = False
            if store().items:
                self.freshen()
                self.place()
            else:
                self.refill()
        row.fold_away(self.place, done)

    def freshen(self):
        """What changes by itself while the rows stay: how long ago each one came, and the two links."""
        for row in self.list.findChildren(NotificationRow):
            row.stamp.setText(when_text(row.item.get("time")))
        self.read_all.setEnabled(store().unread() > 0)
        self.clear_all.setEnabled(bool(store().items))

    def refill(self):
        if self.quiet:
            return
        if self.leaving:                 # the list is made anew under a row that was closing up
            gone, self.leaving = self.leaving, set()
            store().items = [item for item in store().items if item["id"] not in gone]
            store().save()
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
            box.setContentsMargins(10, 22, 10, 10)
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
            self.rows.addWidget(empty)
        for item in items:
            row = NotificationRow(item, self.c)
            row.opened.connect(self.opened.emit)
            row.removed.connect(self.let_go)
            self.rows.addWidget(row)
        self.rows.addStretch(1)
        self.read_all.setEnabled(store().unread() > 0)
        self.clear_all.setEnabled(bool(items))
        if self.isVisible():
            QTimer.singleShot(0, self.place)      # as tall as what it holds

    # ----- opening and closing -------------------------------------------------------------------
    def paintEvent(self, event):
        c = _colors(self)
        if c != self.c:
            QTimer.singleShot(0, self.refill)      # the theme changed while the window is open
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.below:
            box = QRectF(self.rect()).adjusted(.5, TAIL + .5, -.5, -.5)
            card, tail = QPainterPath(), QPainterPath(QPointF(self.tip - 11, box.top() + 1))
            card.addRoundedRect(box, CORNER, CORNER)
            tail.quadTo(self.tip - 3, box.top() - 1, self.tip, box.top() - TAIL + 1)
            tail.quadTo(self.tip + 3, box.top() - 1, self.tip + 11, box.top() + 1)
        else:
            box = QRectF(self.rect()).adjusted(.5, .5, -.5, -TAIL - .5)
            card, tail = QPainterPath(), QPainterPath(QPointF(self.tip - 11, box.bottom() - 1))
            card.addRoundedRect(box, CORNER, CORNER)
            tail.quadTo(self.tip - 3, box.bottom() + 1, self.tip, box.bottom() + TAIL - 1)
            tail.quadTo(self.tip + 3, box.bottom() + 1, self.tip + 11, box.bottom() - 1)
        p.setPen(QPen(QColor(c["line"]), 1))
        p.setBrush(QColor(c["back"]))
        p.drawPath(card.united(tail))
        p.end()

    def place(self):
        """Right above the bell, its point over the bell's middle; right under it when the bell is in the
        masthead at the top of the window."""
        window = self.parentWidget()
        over = self.bell.mapTo(window, QPoint(self.bell.width() // 2, 0))
        below = over.y() < window.height() / 2
        if below != self.below:
            self.below = below
            self.layout().setContentsMargins(18, 14 + TAIL, 14, 12) if below else \
                self.layout().setContentsMargins(18, 14, 14, 12 + TAIL)
        width = min(PANEL_WIDTH, window.width() - 16)
        left = max(8, min(over.x() - width + 40, window.width() - width - 8)) if below else \
            max(8, min(over.x() - 40, window.width() - width - 8))
        self.tip = max(CORNER + 12, over.x() - left)
        self.list.layout().activate()
        wide = width - 36
        rows = self.list.layout()
        wanted = 112 + TAIL + (rows.heightForWidth(wide) if rows.hasHeightForWidth() else self.list.sizeHint().height())
        if below:
            top = over.y() + self.bell.height() + 2
            height = max(140, min(PANEL_HEIGHT, wanted, window.height() - top - 8))
            self.setGeometry(left, top, width, height)
            return
        bottom = over.y() - 6
        height = max(140, min(PANEL_HEIGHT, wanted, bottom - 8))
        self.setGeometry(left, bottom - height, width, height)

    def slide_in(self):
        self.closing = False
        self.place()
        if not animations_on(self):
            self._open()
            return
        self.layout().activate()
        self.rising.run(self.grab(), self.geometry(), QPoint(self.tip, 0 if self.below else self.height()), True)

    def _open(self):
        self.show()
        self.raise_()
        self.setFocus()

    def _risen(self):
        if not self.closing:
            self._open()

    def is_open(self):
        return self.isVisible() or (self.rising.isVisible() and not self.closing)

    def slide_out(self):
        if not self.is_open():
            return
        QApplication.instance().removeEventFilter(self.parentWidget().notifications)
        self.closing = True
        self.rising.motion.stop()
        picture = self.grab()
        self.hide()
        if animations_on(self):
            self.rising.run(picture, self.geometry(), QPoint(self.tip, 0 if self.below else self.height()), False)
        else:
            self.rising.hide()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.slide_out()
            return
        super().keyPressEvent(event)


def animations_on(widget):
    window = widget.window()
    settings = getattr(window, "settings", None)
    return bool(settings.get("animations_enabled", True)) if isinstance(settings, dict) else True


class NotificationLayer(QObject):
    """The bell in one Shine Up window's bar, and the notification window above it."""

    def __init__(self, window, open_item):
        super().__init__(window)
        self.window = window
        self.open_item = open_item
        self.enabled = True
        self.bell = NotificationBell(window)
        window.nav_bar.add_left(self.bell, 0)
        self.bell.clicked.connect(self.toggle_panel)
        self.panel = NotificationPanel(window, self.bell)
        self.panel.opened.connect(self.open_from_panel)
        store().changed.connect(self.refresh_count)
        window.installEventFilter(self)
        window.nav_bar.installEventFilter(self)
        self.refresh_count()

    def ring(self):
        if self.enabled and animations_on(self.window):
            self.bell.ring()

    def set_enabled(self, enabled):
        self.enabled = enabled

    def refresh_count(self):
        self.bell.set_count(store().unread())

    def eventFilter(self, obj, event):
        kind = event.type()
        if obj is self.window and kind == QEvent.Type.Resize and self.panel.isVisible():
            QTimer.singleShot(0, self.panel.place)
        elif obj is self.window.nav_bar and kind == QEvent.Type.Hide:
            self.panel.slide_out()
        if kind == QEvent.Type.MouseButtonPress and self.panel.is_open():
            # A click anywhere else in this window closes the notification window.
            widget = obj if isinstance(obj, QWidget) else None
            if widget is not None and widget.window() is self.window:
                point = widget.mapTo(self.window, event.position().toPoint())
                on_bell = self.bell.rect().contains(self.bell.mapFrom(self.window, point))
                if not self.panel.geometry().contains(point) and not on_bell:
                    self.panel.slide_out()
        return False

    def toggle_panel(self):
        if self.panel.is_open():
            self.panel.slide_out()
            return
        # The rows follow the store by themselves; made anew here, they were what kept the window waiting.
        if _colors(self.panel) != self.panel.c:
            self.panel.refill()
        else:
            self.panel.freshen()
        self.panel.slide_in()
        QApplication.instance().installEventFilter(self)

    def open_from_panel(self, item):
        self.panel.slide_out()
        store().mark_read(item["id"])
        self.open_item(item)
