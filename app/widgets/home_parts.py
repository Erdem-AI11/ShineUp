"""The home screen's quiet parts: the flush navigation rail, action rows with their shortcuts,
recent-presentation rows and the status strip along the window's foot.

All of them paint themselves, so corners stay smooth and every edge lands on whole pixels."""
from datetime import datetime, timedelta

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.core import msg

ACCENT_DARK, ACCENT_LIGHT = "#a58bc9", "#6f4f88"


def palette(widget):
    """The few colours the home screen uses, for the window's current theme."""
    light = getattr(widget.window(), "_theme_is_light", False)
    if light:
        return dict(light=True, ink="#1f2328", muted="#656b74", faint="#8b9098", hover="#eceef1",
                    press="#e2e5e9", edge="#dcdfe3", key="#f3f4f6", accent=ACCENT_LIGHT)
    return dict(light=False, ink="#e6e8eb", muted="#9298a1", faint="#6f747c", hover="#24262a",
                press="#2c2e33", edge="#33363b", key="#1d1f22", accent=ACCENT_DARK)


def short_time(stamp, now=None):
    """'Today 14:02', 'Yesterday 22:27', or a date: how people say when they last touched something."""
    when = datetime.fromtimestamp(float(stamp))
    now = now or datetime.now()
    clock = when.strftime("%H:%M")
    if when.date() == now.date():
        return str(msg("Today {0}", clock))
    if when.date() == (now - timedelta(days=1)).date():
        return str(msg("Yesterday {0}", clock))
    return when.strftime("%d.%m.%Y")


class RailFrame(QFrame):
    """The navigation rail, flush with the window: the open page is marked by a thin bar at the left edge."""

    def paintEvent(self, event):
        active = next((button for button in self.findChildren(QAbstractButton)
                       if button.objectName() == "homeActive" and button.isVisible()), None)
        if active is None:
            return
        area = active.geometry()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(palette(self)["accent"]))
        painter.drawRoundedRect(QRectF(0, area.top() + 9, 2.5, area.height() - 18), 1.25, 1.25)


class ActionRow(QAbstractButton):
    """One line of the home screen's start list: an icon, what it does, and its keyboard shortcut."""
    HEIGHT = 32

    def __init__(self, icon, text, keys=(), parent=None):
        super().__init__(parent)
        self.icon_kind = icon
        self.keys = list(keys)
        self.setText(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedHeight(self.HEIGHT)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def sizeHint(self):
        return QSize(220, self.HEIGHT)

    def key_font(self):
        font = QFont(self.font())
        font.setPixelSize(11)
        return font

    def paintEvent(self, event):
        from app.graphics import ui_icon_pixmap
        c = palette(self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect())
        if self.isDown() or self.underMouse() or self.hasFocus():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(c["press"] if self.isDown() else c["hover"]))
            painter.drawRoundedRect(area, 6, 6)
        ratio = self.devicePixelRatioF()
        icon = ui_icon_pixmap(self.icon_kind, c["ink"] if self.underMouse() else c["muted"], 16, ratio, crisp=True)
        side = icon.width() / icon.devicePixelRatio()
        painter.drawPixmap(QPointF(8, (area.height() - side) / 2), icon)
        # The shortcut's keys, right-aligned, each in a small key cap.
        font = self.key_font()
        metrics = QFontMetrics(font)
        right = area.width() - 8
        caps = []
        for key in reversed(self.keys):
            width = max(18, metrics.horizontalAdvance(key) + 10)
            caps.append((QRectF(right - width, (area.height() - 18) / 2, width, 18), key))
            right -= width + 3
        painter.setFont(font)
        for cap, key in caps:
            painter.setPen(QPen(QColor(c["edge"]), 1))
            painter.setBrush(QColor(c["key"]))
            painter.drawRoundedRect(cap.adjusted(.5, .5, -.5, -.5), 4, 4)
            painter.setPen(QColor(c["muted"]))
            painter.drawText(cap, Qt.AlignmentFlag.AlignCenter, key)
        text_font = QFont(self.font())
        text_font.setPixelSize(13)
        painter.setFont(text_font)
        painter.setPen(QColor(c["ink"]))
        text_box = QRectF(34, 0, right - 34 - 6, area.height())
        text = QFontMetrics(text_font).elidedText(self.text(), Qt.TextElideMode.ElideRight, int(text_box.width()))
        painter.drawText(text_box, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)


class RecentRow(QWidget):
    """A recent presentation: first slide, name, how far you got, and when. Pin on hover."""
    HEIGHT = 54
    THUMB = QSize(72, 40)
    opened = Signal()
    pinToggled = Signal()

    def __init__(self, name, details, when, thumbnail=None, pinned=False, parent=None):
        super().__init__(parent)
        self.name, self.details, self.when = name, details, when
        self.thumbnail = thumbnail
        self.pinned = pinned
        self.setFixedHeight(self.HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setMouseTracking(True)
        self.setAccessibleName(name)

    def pin_rect(self):
        return QRectF(self.width() - 34, (self.height() - 26) / 2, 26, 26)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            if (self.pinned or self.underMouse()) and self.pin_rect().contains(event.position()):
                self.pinToggled.emit()
            else:
                self.opened.emit()
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        self.update()
        super().mouseMoveEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.opened.emit()
        else:
            super().keyPressEvent(event)

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        from app.graphics import ui_icon_pixmap
        c = palette(self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        area = QRectF(self.rect())
        hovered = self.underMouse()
        if hovered or self.hasFocus():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(c["hover"]))
            painter.drawRoundedRect(area, 7, 7)

        thumb = QRectF(8, (area.height() - self.THUMB.height()) / 2, self.THUMB.width(), self.THUMB.height())
        frame = QPainterPath()
        frame.addRoundedRect(thumb, 4, 4)
        painter.save()
        painter.setClipPath(frame)
        if isinstance(self.thumbnail, QPixmap) and not self.thumbnail.isNull():
            painter.drawPixmap(thumb, self.thumbnail, QRectF(self.thumbnail.rect()))
        else:
            painter.fillPath(frame, QColor(c["press"]))
        painter.restore()
        painter.setPen(QPen(QColor(c["edge"]), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(frame)

        show_pin = self.pinned or hovered
        right = area.width() - (40 if show_pin else 10)
        small = QFont(self.font())
        small.setPixelSize(12)
        when_width = QFontMetrics(small).horizontalAdvance(self.when)
        painter.setFont(small)
        painter.setPen(QColor(c["faint"]))
        painter.drawText(QRectF(right - when_width, 0, when_width, area.height()),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, self.when)
        text_left = thumb.right() + 12
        text_width = max(10, right - when_width - 16 - text_left)
        title = QFont(self.font())
        title.setPixelSize(13)
        title.setWeight(QFont.Weight.Medium)
        painter.setFont(title)
        painter.setPen(QColor(c["ink"]))
        painter.drawText(QRectF(text_left, area.height() / 2 - 19, text_width, 19),
                         Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft,
                         QFontMetrics(title).elidedText(self.name, Qt.TextElideMode.ElideRight, int(text_width)))
        painter.setFont(small)
        painter.setPen(QColor(c["muted"]))
        painter.drawText(QRectF(text_left, area.height() / 2 + 2, text_width, 17),
                         Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
                         QFontMetrics(small).elidedText(self.details, Qt.TextElideMode.ElideRight, int(text_width)))

        if show_pin:
            spot = self.pin_rect()
            pointer = self.mapFromGlobal(self.cursor().pos())
            if hovered and spot.contains(QPointF(pointer)):
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(c["press"]))
                painter.drawRoundedRect(spot, 6, 6)
            color = c["accent"] if self.pinned else c["faint"]
            icon = ui_icon_pixmap("pin", color, 14, self.devicePixelRatioF())
            side = icon.width() / icon.devicePixelRatio()
            painter.drawPixmap(QPointF(spot.center().x() - side / 2, spot.center().y() - side / 2), icon)


class RecentList(QWidget):
    """The recent presentations, one row each, closely stacked."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 8, 0, 0)
        self.column.setSpacing(2)
        self.rows = []

    def clear(self):
        for row in self.rows:
            row.hide()
            row.deleteLater()
        self.rows = []

    def add_row(self, row):
        self.column.addWidget(row)
        self.rows.append(row)


class StatusStrip(QWidget):
    """A quiet line along the window's foot: what is open, which screen, which speakers."""
    HEIGHT = 26

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("statusStrip")
        self.setFixedHeight(self.HEIGHT)
        self.setStyleSheet("QWidget {background:transparent;border:0;}")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 0, 8, 0)
        row.setSpacing(18)
        self.items = {}
        for key in ("presentation", "screen", "sound"):
            item = QWidget(self)
            line = QHBoxLayout(item)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(6)
            icon = QLabel(item)
            icon.setFixedSize(14, 14)
            text = QLabel(item)
            text.setObjectName("statusText")
            line.addWidget(icon)
            line.addWidget(text)
            row.addWidget(item)
            self.items[key] = (item, icon, text)
        row.addStretch(1)
        self.row = row

    def add_trailing(self, widget):
        """A small control at the line's right end (the notification bell)."""
        self.row.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_item(self, key, icon_kind, text, tooltip=""):
        from app.graphics import ui_icon_pixmap
        item, icon, label = self.items[key]
        c = palette(self)
        icon.setPixmap(ui_icon_pixmap(icon_kind, c["muted"], 14, self.devicePixelRatioF()))
        label.setText(text)
        label.setStyleSheet(f"color:{c['muted']};font-size:12px;background:transparent;")
        item.setToolTip(tooltip or text)
        item.setVisible(bool(text))
