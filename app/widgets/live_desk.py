"""The parts of Live Control: its keys, the row of tools under the slide, and the hand on the live slide."""
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from app.core import msg, set_caption
from app.design import CORNER, face, tokens

SLOP = 14           # a press may wander this far and is still a click


def desk_symbol(kind, colour, side, ratio=1.0):
    """The symbol of a key, `side` px large. The pen and the marker keep the stripe of their colour."""
    from app.widgets.slide_menu import menu_icon
    from app.widgets.toolbox import DRAWING, tool_icon
    if kind in (*DRAWING, "clear", "timer"):
        return tool_icon(kind, side, colour).pixmap(QSize(side, side), ratio)
    if kind not in ("hold", "more", "pause", "play"):
        return menu_icon(kind, colour, side).pixmap(QSize(side, side), ratio)
    pixmap = QPixmap(round(side * ratio), round(side * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(side / 24, side / 24)
    p.setPen(QPen(QColor(colour), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    if kind == "hold":
        p.drawRoundedRect(QRectF(3, 5, 18, 14), 2.5, 2.5)
        p.drawLine(QPointF(10, 9.5), QPointF(10, 14.5))
        p.drawLine(QPointF(14, 9.5), QPointF(14, 14.5))
    elif kind == "pause":
        p.drawLine(QPointF(9, 6.5), QPointF(9, 17.5))
        p.drawLine(QPointF(15, 6.5), QPointF(15, 17.5))
    elif kind == "play":
        p.setBrush(QColor(colour))
        p.drawPolygon([QPointF(8, 6), QPointF(18, 12), QPointF(8, 18)])
    else:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(colour))
        for x in (5.5, 12, 18.5):
            p.drawEllipse(QPointF(x, 12), 1.7, 1.7)
    p.end()
    return pixmap


class DeskKey(QAbstractButton):
    """One key of the desk. `look`: "bare" (grey only under the pointer), "field" (always on grey), "raised"
    (on a card that is itself that grey) or "main"."""

    def __init__(self, kind, caption, action=None, look="bare", words=None, hint="", checkable=False, side=20):
        super().__init__()
        self.kind, self.look, self.side, self.hint = kind, look, side, hint
        self.caption = msg(caption)
        self.stacked = False                    # the words under the symbol instead of beside it
        self.show_words = words is not None
        self.menu = None
        self.setText(str(msg(words)) if words else "")
        self.words = msg(words) if words else None
        self.setCheckable(checkable)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)         # the arrow keys and Space stay with the slides
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(36)
        self.tell(self.caption)
        if words:
            set_caption(self, "setText", self.words)
        if action is not None:
            self.clicked.connect(lambda _on=False: action())

    def tell(self, caption):
        self.caption = caption
        set_caption(self, "setAccessibleName", caption)
        set_caption(self, "setToolTip", msg("{0}  ({1})", caption, self.hint) if self.hint else caption)

    def setText(self, text):
        super().setText(text)
        self.updateGeometry()

    def turn_into(self, kind):
        if kind != self.kind:
            self.kind = kind
            self.update()

    def font_of(self):
        return face(11) if self.stacked else face(13, True)

    def sizeHint(self):
        words = QFontMetricsF(self.font_of()).horizontalAdvance(self.text()) if self.show_words else 0
        if self.stacked:
            return QSize(max(50, round(words) + 14), 48)
        wide = (self.side if self.kind else 0) + (words + (7 if self.kind else 0) if words else 0) + (14 if self.menu else 0)
        return QSize(max(36, round(wide) + (22 if words else 14)), self.height())

    minimumSizeHint = sizeHint

    def paintEvent(self, _event):
        c, p, box = tokens(self), QPainter(self), QRectF(self.rect())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on, over, live = self.isChecked(), self.underMouse() or self.isDown(), self.isEnabled()
        main = live and (self.look == "main" or on)
        rest, touched = {"bare": (None, "field_over"), "raised": ("field_over", "rule")}.get(self.look, ("field", "field_over"))
        fill = ("accent_over" if over else "accent") if main else touched if over and live else rest
        if not live:
            p.setOpacity(.45)
        if fill:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c[fill]))
            p.drawRoundedRect(box, CORNER, CORNER)
        ink = "#ffffff" if main else c["ink"]
        p.setFont(self.font_of())
        words = self.text() if self.show_words else ""
        kind = self.kind
        if kind in ("screen-black", "screen-white") and QColor(ink).lightness() > 128:
            kind = "screen-white" if kind == "screen-black" else "screen-black"     # filled is the light one here
        symbol = desk_symbol(kind, ink, self.side, self.devicePixelRatioF()) if self.kind else None
        middle = box.center()
        if self.stacked and words:
            p.drawPixmap(QPointF(round(middle.x() - self.side / 2), 6), symbol)
            p.setPen(QColor(ink if main or over else c["muted"]))
            p.drawText(QRectF(2, 27, box.width() - 4, 17), Qt.AlignmentFlag.AlignCenter, words)
            p.end()
            return
        metrics = p.fontMetrics()
        room = box.width() - (self.side + 7 if symbol else 0) - (14 if self.menu else 0) - 12
        if words and symbol and not self.menu and room < metrics.horizontalAdvance(words) <= box.width() - 12:
            symbol, room = None, box.width() - 12       # a narrow key: the whole name before the symbol
        words = metrics.elidedText(words, Qt.TextElideMode.ElideRight, max(0, round(room)))
        wide = metrics.horizontalAdvance(words)
        whole = (self.side if symbol else 0) + (7 if symbol and words else 0) + wide + (14 if self.menu else 0)
        x = middle.x() - whole / 2
        if symbol:
            p.drawPixmap(QPointF(round(x), round(middle.y() - self.side / 2)), symbol)
            x += self.side + (7 if words else 0)
        p.setPen(QColor(ink))
        if words:
            p.drawText(QRectF(x, 0, wide + 2, box.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, words)
        if self.menu:
            tip = QPointF(x + wide + 9, middle.y() + 2)
            p.setPen(QPen(QColor(ink), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPolyline([tip + QPointF(-3.5, -3.5), tip, tip + QPointF(3.5, -3.5)])
        p.end()


class DeskBar(QWidget):
    """The tools in one row: with their names where there is room, else as symbols; the last ones step aside in a
    very narrow window (the desk's menu offers those)."""

    def __init__(self):
        super().__init__()
        self.groups, self.left_out = [[]], []
        self.lines = []
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(48)

    def add(self, key):
        key.setParent(self)
        key.stacked = key.show_words = True
        self.groups[-1].append(key)
        key.away = False
        return key

    def gap(self):
        self.groups.append([])

    def set_away(self, key, away):
        """A key that is of no use on this computer or slide."""
        if key.away != away:
            key.away = away
            self.arrange()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        width, gap = self.width(), 21
        groups = [[key for key in group if not key.away] for group in self.groups]
        groups = [group for group in groups if group]
        keys = [key for group in groups for key in group]
        gaps = gap * (len(groups) - 1)
        for key in keys:
            key.stacked = key.show_words = True
        named = sum(key.sizeHint().width() for key in keys) + gaps <= width
        small = 36
        if not named:
            for key in keys:
                key.stacked = key.show_words = False
            small = max(34, min(46, (width - gaps) // max(1, len(keys))))
        self.left_out = []
        while not named and len(keys) > 1 and len(keys) * small + gap * (len(groups) - 1) > width:
            gone = keys.pop()
            self.left_out.append(gone)
            groups = [group for group in ([key for key in group if key is not gone] for group in groups) if group]
        tall = 48 if named else 36
        if self.height() != tall:
            self.setFixedHeight(tall)
        whole = sum(key.sizeHint().width() if named else small for key in keys) + gap * (len(groups) - 1)
        x, self.lines = max(0, (width - whole) // 2), []
        for number, group in enumerate(groups):
            if number:
                self.lines.append(x + gap // 2)
                x += gap
            for key in group:
                wide = key.sizeHint().width() if named else small
                key.setFixedSize(wide, tall)
                key.move(x, 0)
                x += wide
        for group in self.groups:
            for key in group:
                key.setVisible(key in keys)
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        for x in self.lines:
            p.fillRect(QRectF(x, 8, 1, self.height() - 16), QColor(tokens(self)["rule"]))
        p.end()


class AirSign(QWidget):
    """What the audience sees now: a dot and a word."""

    def __init__(self):
        super().__init__()
        self.words, self.live = msg("On air"), True
        self.setFixedHeight(30)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def tell(self, words, live):
        if (str(words), live) != (str(self.words), self.live):
            self.words, self.live = words, live
            self.setAccessibleName(str(words))
            self.update()

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c["mark"] if self.live else c["muted"]))
        p.drawEllipse(QPointF(5, self.height() / 2), 4, 4)
        p.setFont(face(13, True))
        p.setPen(QColor(c["ink"]))
        p.drawText(QRectF(17, 0, self.width() - 17, self.height()), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(str(self.words), Qt.TextElideMode.ElideRight, max(0, self.width() - 17)))
        p.end()


class LiveHand(QObject):
    """The mouse, a finger or the pen on the live slide, as in the show on one screen: carries the objects marked for it
    and turns 3D models."""

    def __init__(self, desk):
        super().__init__(desk)
        self.desk, self.item, self.start, self.last = desk, None, None, None
        self.carry = None

    def watch(self, view):
        view.installEventFilter(self)
        view.finger_takes = lambda point: self.desk.live_movable_at(view, point) is not None

    def eventFilter(self, view, event):
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self.item = self.carry = None
            taken = self.desk.live_movable_at(view, event.position())
            if taken is not None:
                from app.show_move import Carry
                self.carry = Carry(self.desk.live_moves, taken, event.position(), self.desk.shown_slide_rect(view), self.desk.draw_carried)
                return False
            self.item, self.start, self.last = self.desk.live_model_at(view, event.position()), event.position(), None
        elif kind == QEvent.Type.MouseMove and self.carry is not None:
            if self.carry.alive():
                return self.carry.pull(event.position())
            self.carry = None                       # another slide came up under the hand
        elif kind == QEvent.Type.MouseButtonRelease and self.carry is not None:
            carry, self.carry = self.carry, None
            if carry.let_go():
                self.desk.draw_live_motion()
                return True                         # it was carried: no click
        elif kind == QEvent.Type.MouseMove and self.item is not None:
            turning = self.desk.live_renderer.motion.turning
            if not any(self.item is one for one in self.desk.live_renderer.items):
                self.item = None                    # another slide came up under the hand
                return False
            if self.last is None:
                if (event.position() - self.start).manhattanLength() <= SLOP:
                    return False
                turning.grab(self.item)
                self.last = self.start
            moved, self.last = event.position() - self.last, event.position()
            turning.pull(self.item, moved.x(), moved.y())
            return True
        elif kind == QEvent.Type.MouseButtonRelease and self.item is not None:
            item, self.item = self.item, None
            if self.last is not None:
                self.last = None
                self.desk.live_renderer.motion.turning.drop(item)
                self.desk.draw_live_motion()
                return True                         # a model was turned: no click
        return False
