"""The theme's switch: a small star while it is light, a small black hole while it is dark."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen

from app.widgets.common import ToggleSwitch


class ThemeSwitch(ToggleSwitch):
    """On is dark. `turned` comes when the knob has arrived: the window in its new theme takes a moment, and the knob would stop
    on the way."""
    turned = Signal(bool)

    def __init__(self, caption=None, parent=None):
        super().__init__(caption, parent)
        self.setFixedSize(self.sizeHint())
        self.slide.setDuration(180)
        self.slide.finished.connect(lambda: self.turned.emit(self.isChecked()))
        self.clicked.connect(self._clicked)

    def sizeHint(self):
        return QSize(52, 28)

    def _clicked(self, on):
        if self.slide.state() != self.slide.State.Running:         # without animations it is there at once
            self.turned.emit(on)

    def show_dark(self, dark):
        """As the window is, without a word to anyone."""
        if self.slide.state() == self.slide.State.Running or self.isChecked() == dark:
            return
        self.blockSignals(True)
        self.setChecked(dark)
        self.blockSignals(False)

    def paintEvent(self, _event):
        light = getattr(self.window(), "_theme_is_light", True)
        track, edge, face = ("#e4e6ea", "#c3c6cc", "#ffffff") if light else ("#303338", "#4a4e55", "#17181a")
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        radius, size = body.height() / 2, body.height() - 6
        p.setPen(QPen(QColor("#ff7a52" if self.hasFocus() else "#8d939c" if self.underMouse() else edge), 1.4 if self.hasFocus() else 1))
        p.setBrush(QColor(track))
        p.drawRoundedRect(body.adjusted(.5, .5, -.5, -.5), radius - .5, radius - .5)
        middle = QPointF(body.left() + 3 + size / 2 + (body.width() - 6 - size) * self._position, body.center().y())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(face))
        p.drawEllipse(middle, size / 2, size / 2)
        p.translate(middle)
        p.setOpacity(1 - self._position)
        self.star(p)
        p.setOpacity(self._position)
        self.hole(p)

    @staticmethod
    def star(p):
        p.save()
        p.setBrush(QColor("#f0631f"))
        p.drawEllipse(QPointF(0, 0), 3.8, 3.8)
        p.setPen(QPen(QColor("#f0631f"), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for _ in range(8):
            p.drawLine(QPointF(0, -6.2), QPointF(0, -7.6))
            p.rotate(45)
        p.restore()

    @staticmethod
    def hole(p):
        p.save()
        p.rotate(-20)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#ff8a55"), 1.5))
        disc = QRectF(-8.2, -2.6, 16.4, 5.2)
        p.drawEllipse(disc)
        p.setBrush(QColor("#000000"))
        p.setPen(QPen(QColor("#ffc9a3"), 1.2))
        p.drawEllipse(QPointF(0, 0), 4.6, 4.6)
        p.setPen(QPen(QColor("#ff8a55"), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        p.drawArc(disc, 180 * 16, 180 * 16)           # the disc in front of the hole
        p.restore()
