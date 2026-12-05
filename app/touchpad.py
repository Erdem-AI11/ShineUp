"""Touchpad and wheel helpers: smooth pinch zoom, two-finger panning and swipe paging."""
from PySide6.QtCore import QElapsedTimer, QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QInputDevice

WHEEL_NOTCH = 120          # angleDelta units for one mouse-wheel click
NOTCH_PIXELS = 60          # how far one wheel click pans


def scroll_pixels(event):
    """Return the scroll of a wheel event in pixels (x, y), touchpad or mouse."""
    pixels = event.pixelDelta()
    if not pixels.isNull():
        return QPointF(pixels)
    angle = event.angleDelta()
    return QPointF(angle.x(), angle.y()) * (NOTCH_PIXELS / WHEEL_NOTCH)


def zoom_factor(event):
    """Multiplicative zoom for a Ctrl+wheel event; Windows sends touchpad pinches this way."""
    delta = event.angleDelta().y() or event.angleDelta().x() or event.pixelDelta().y()
    return 1.2 ** (max(-480, min(480, delta)) / WHEEL_NOTCH)


def from_touchpad(event):
    device = event.pointingDevice() if hasattr(event, "pointingDevice") else None
    if device is not None and device.type() == QInputDevice.DeviceType.TouchPad:
        return True
    angle = event.angleDelta()
    return not event.pixelDelta().isNull() or angle.x() % WHEEL_NOTCH != 0 or angle.y() % WHEEL_NOTCH != 0


class SwipePager(QObject):
    """Turns a two-finger swipe or a wheel click over a widget into next/previous calls.

    One gesture moves one slide: the swipe must travel `distance` pixels, and the
    gesture's trailing momentum is ignored until the fingers rest for `rest_ms`.
    """

    def __init__(self, forward, back, distance=90, rest_ms=260, parent=None):
        super().__init__(parent)
        self.forward, self.back = forward, back
        self.distance, self.rest_ms = distance, rest_ms
        self.travel = 0.0
        self.spent = False
        self.clock = QElapsedTimer()

    def watch(self, *widgets):
        for widget in widgets:
            widget.installEventFilter(self)
        return self

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Wheel and not event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.feed(event)
            event.accept()
            return True
        return super().eventFilter(watched, event)

    def feed(self, event):
        phase = event.phase()
        resting = not self.clock.isValid() or self.clock.elapsed() > self.rest_ms
        if phase == Qt.ScrollPhase.ScrollBegin or (phase == Qt.ScrollPhase.NoScrollPhase and resting):
            self.travel, self.spent = 0.0, False
        self.clock.restart()
        if phase == Qt.ScrollPhase.ScrollMomentum or self.spent:
            return
        move = scroll_pixels(event)
        # Natural direction: fingers left / wheel down = next slide.
        step = -(move.x() if abs(move.x()) > abs(move.y()) else move.y())
        if not step:
            return
        if not from_touchpad(event):
            self.spent = False
            (self.forward if step > 0 else self.back)()
            return
        self.travel += step
        if abs(self.travel) >= self.distance:
            self.spent = True
            (self.forward if self.travel > 0 else self.back)()
