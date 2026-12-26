"""The bar that sets a value: a full track, what is set in the one colour, and an upright grip between the two."""
from PySide6.QtCore import QEasingCurve, QEvent, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QSizePolicy, QSlider

from app import design


class ValueBar(QSlider):
    """Drawn by hand, so it looks the same in every window whatever style sheet that window has. A press takes the
    value straight to that place."""
    TRACK, GRIP, TALL, GAP = 6, 4, 18, 3        # the track's height, the grip's width and height, the room beside it

    def __init__(self, orientation=Qt.Orientation.Horizontal, parent=None, light=None):
        super().__init__(orientation, parent)
        self.light = light                      # None: as the window
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(22)
        self.near = 0.0                         # 0 resting, 1 under the pointer or held
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(110)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.motion.valueChanged.connect(self._drawn_near)

    def _drawn_near(self, value):
        self.near = float(value)
        self.update()

    def approach(self):
        goal = 1.0 if self.isEnabled() and (self.underMouse() or self.isSliderDown() or self.hasFocus()) else 0.0
        if goal == self.near:
            return
        self.motion.stop()
        if not getattr(self.window(), "settings", {}).get("animations_enabled", True):
            self._drawn_near(goal)
            return
        self.motion.setStartValue(self.near)
        self.motion.setEndValue(goal)
        self.motion.start()

    def event(self, event):
        done = super().event(event)
        if event.type() in (QEvent.Type.HoverEnter, QEvent.Type.HoverLeave, QEvent.Type.FocusIn, QEvent.Type.FocusOut,
                            QEvent.Type.EnabledChange):
            self.approach()
        return done

    # ---- places

    def ends(self):
        """Where the grip's middle stands at the lowest and at the highest value."""
        return self.GRIP / 2 + 1, self.width() - self.GRIP / 2 - 1

    def place(self, value):
        low, high = self.ends()
        span = self.maximum() - self.minimum()
        part = (value - self.minimum()) / span if span else 0.0
        return high - part * (high - low) if self.turned() else low + part * (high - low)

    def value_at(self, x):
        low, high = self.ends()
        part = max(0.0, min(1.0, (x - low) / max(1.0, high - low)))
        if self.turned():
            part = 1 - part
        return self.minimum() + round(part * (self.maximum() - self.minimum()))

    def turned(self):
        return self.layoutDirection() == Qt.LayoutDirection.RightToLeft

    # ---- the hand

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        event.accept()
        self.setSliderDown(True)
        self.setSliderPosition(self.value_at(event.position().x()))
        self.approach()

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self.setSliderPosition(self.value_at(event.position().x()))
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isSliderDown():
            self.setSliderDown(False)
            self.approach()
        event.accept()

    # ---- the picture

    def colours(self):
        if self.light is not None:
            return design.LIGHT if self.light else design.DARK
        return design.tokens(self)

    def paintEvent(self, _event):
        c, p = self.colours(), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        ink, free = QColor(c["ink"]), QColor(c["ink"])
        free.setAlphaF(.13)
        full = QColor(c["accent"])
        if not self.isEnabled():
            full = QColor(c["ink"])
            full.setAlphaF(.22)
            ink.setAlphaF(.3)
        middle, half = self.height() / 2, self.TRACK / 2
        at = self.place(self.sliderPosition())
        side = self.GRIP / 2 + self.GAP
        # A bar that goes both ways fills from its zero.
        zero = self.place(0) if self.minimum() < 0 < self.maximum() else self.place(self.minimum())
        begin, end = 0.0, float(self.width())
        track = QRectF(begin, middle - half, end - begin, self.TRACK)

        def piece(left, right, colour):
            """The part of the track between two places: round at the track's ends, all but square at the grip."""
            if right - left <= 3:             # a crumb beside the grip says nothing
                return
            p.save()
            p.setClipRect(QRectF(left, track.top() - 1, right - left, track.height() + 2))
            p.setBrush(colour)
            p.drawRoundedRect(track, half, half)
            p.restore()

        if self.minimum() < 0 < self.maximum():
            low, high = min(at, zero), max(at, zero)
            piece(begin, min(low, at - side), free)
            piece(max(high, at + side), end, free)
            if at < zero:
                piece(at + side, zero, full)
            else:
                piece(zero, at - side, full)
        else:
            first, second = (free, full) if self.turned() else (full, free)
            piece(begin, at - side, first)
            piece(at + side, end, second)
        tall = min(self.height(), self.TALL + 2 * self.near)
        p.setBrush(ink)
        p.drawRoundedRect(QRectF(at - self.GRIP / 2, middle - tall / 2, self.GRIP, tall), self.GRIP / 2, self.GRIP / 2)
        p.end()
