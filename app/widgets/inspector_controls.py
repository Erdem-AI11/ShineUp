"""Controls for the design inspector (the right-hand panel): a labelled slider with its value,
and small line icons for the panel's action rows."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.core import localized_widget, msg
from app.widgets.value_bar import ValueBar


class SliderField(QWidget):
    """Caption on the left, the value on the right, a slider below: one setting, at a glance.

    Speaks the QSpinBox calls the inspector uses (value, setValue, setRange, setMaximum,
    valueChanged), so it drops in where a number box used to be."""

    valueChanged = Signal(int)

    def __init__(self, caption, minimum, maximum, suffix="", parent=None):
        super().__init__(parent)
        self.setObjectName("sliderField")
        self.suffix = suffix
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.caption = localized_widget(QLabel, msg(caption))
        self.caption.setObjectName("sectionTitle")
        self.readout = QLabel()
        self.readout.setObjectName("fieldValue")
        self.readout.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.caption, 1)
        top.addWidget(self.readout)
        layout.addLayout(top)
        self.slider = ValueBar()
        self.slider.setRange(minimum, maximum)
        self.slider.setMinimumHeight(22)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.setAccessibleName(str(msg(caption)))
        self.slider.valueChanged.connect(self._moved)
        layout.addWidget(self.slider)
        self._show(self.slider.value())

    def _show(self, value):
        self.readout.setText(f"{value}{self.suffix}")

    def _moved(self, value):
        self._show(value)
        self.valueChanged.emit(value)

    def value(self):
        return self.slider.value()

    def setValue(self, value):
        blocked = self.slider.blockSignals(self.signalsBlocked())
        self.slider.setValue(int(round(float(value))))
        self.slider.blockSignals(blocked)
        self._show(self.slider.value())

    def setRange(self, minimum, maximum):
        self.slider.setRange(minimum, maximum)
        self._show(self.slider.value())

    def setMaximum(self, maximum):
        self.slider.setMaximum(maximum)
        self._show(self.slider.value())

    def maximum(self):
        return self.slider.maximum()


def inspector_icon(kind, color, size=18):
    """Thin line icons for the inspector's rows, in the panel's ink colour."""
    pix = QPixmap(size * 2, size * 2)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 18, size / 18)
    pen = QPen(QColor(color), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if kind == "background":
        p.drawRoundedRect(QRectF(2.5, 3.5, 13, 11), 2, 2)
        p.setBrush(QColor(color))
        tri = QPainterPath(QPointF(2.5, 14.5))
        tri.lineTo(15.5, 3.5)
        tri.lineTo(15.5, 12.5)
        tri.quadTo(15.5, 14.5, 13.5, 14.5)
        tri.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(tri)
    elif kind == "icon":
        from app.icon_library import drawing
        p.scale(18 / 24, 18 / 24)
        p.setPen(QPen(QColor(color), 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(drawing("star")[0])
    elif kind == "formula":
        p.drawPolyline([QPointF(1.5, 10), QPointF(3.5, 9), QPointF(6, 15), QPointF(9, 3.5), QPointF(16.5, 3.5)])
        p.drawLine(QPointF(10, 8), QPointF(15, 14.5))
        p.drawLine(QPointF(15, 8), QPointF(10, 14.5))
    elif kind == "effects":
        # A square with a shadow falling to its lower right.
        p.drawRect(QRectF(2.5, 2.5, 10, 10))
        shadow = QPainterPath(QPointF(14.5, 5.5))
        shadow.lineTo(15.5, 5.5)
        shadow.lineTo(15.5, 15.5)
        shadow.lineTo(5.5, 15.5)
        shadow.lineTo(5.5, 14.5)
        shadow.lineTo(14.5, 14.5)
        shadow.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        p.drawPath(shadow)
    elif kind == "image":
        p.drawRoundedRect(QRectF(2.5, 3.5, 13, 11), 2, 2)
        p.drawEllipse(QPointF(6.5, 7.3), 1.4, 1.4)
        hill = QPainterPath(QPointF(3, 13.5))
        hill.lineTo(7.5, 9.5)
        hill.lineTo(10, 11.5)
        hill.lineTo(12.5, 8.8)
        hill.lineTo(15, 11.5)
        p.drawPath(hill)
    elif kind == "settings":
        for y, knob in ((5, 11.5), (9, 6), (13, 10)):
            p.drawLine(QPointF(2.5, y), QPointF(15.5, y))
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(knob, y), 1.6, 1.6)
            p.setBrush(Qt.BrushStyle.NoBrush)
    elif kind == "music":
        p.drawLine(QPointF(7, 13), QPointF(7, 3.5))
        p.drawLine(QPointF(7, 3.5), QPointF(14, 2.5))
        p.drawLine(QPointF(14, 2.5), QPointF(14, 11.5))
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(5.2, 13.2), 2, 1.6)
        p.drawEllipse(QPointF(12.2, 11.8), 2, 1.6)
    elif kind == "size":
        p.drawRoundedRect(QRectF(2, 5, 9, 9), 1.5, 1.5)
        p.drawRoundedRect(QRectF(12, 3, 4, 12), 1.2, 1.2)
    elif kind == "theme":
        blob = QPainterPath(QPointF(9, 2.5))
        blob.cubicTo(13.5, 2.5, 16, 5.5, 15.5, 9)
        blob.cubicTo(15, 12, 11.5, 11, 11, 13)
        blob.cubicTo(10.5, 15.5, 8, 15.5, 6.5, 15)
        blob.cubicTo(3.5, 14, 2, 11.5, 2.5, 8)
        blob.cubicTo(3, 5, 5.5, 2.5, 9, 2.5)
        p.drawPath(blob)
        p.setBrush(QColor(color))
        p.setPen(Qt.PenStyle.NoPen)
        for x, y in ((6, 7), (9.5, 5.5), (12.5, 7.5)):
            p.drawEllipse(QPointF(x, y), 1.2, 1.2)
    elif kind == "align":
        p.drawLine(QPointF(3, 2.5), QPointF(3, 15.5))
        p.drawRoundedRect(QRectF(5.5, 4, 9.5, 3.6), 1, 1)
        p.drawRoundedRect(QRectF(5.5, 10.4, 6, 3.6), 1, 1)
    elif kind == "group":
        p.drawRoundedRect(QRectF(2.5, 2.5, 8, 8), 1.5, 1.5)
        p.drawRoundedRect(QRectF(7.5, 7.5, 8, 8), 1.5, 1.5)
    elif kind == "wheel":
        p.drawEllipse(QPointF(8, 9), 6, 6)
        for x, y in ((6, 0), (3, 5.2), (-3, 5.2)):
            p.drawLine(QPointF(8 - x, 9 - y), QPointF(8 + x, 9 + y))
        p.drawPolyline([QPointF(17, 7.4), QPointF(15.3, 9), QPointF(17, 10.6)])
    elif kind == "cloud":
        shape = QPainterPath(QPointF(5, 14))
        shape.cubicTo(.8, 14, .6, 8.6, 4.2, 8.2)
        shape.cubicTo(4.2, 3, 10.8, 2, 12.2, 6.2)
        shape.cubicTo(17, 5.6, 18, 14, 13, 14)
        shape.closeSubpath()
        p.drawPath(shape)
    elif kind == "diagram":
        p.drawRect(QRectF(6, 2.5, 6, 4.5))
        p.drawRect(QRectF(2, 11, 6, 4.5))
        p.drawRect(QRectF(10, 11, 6, 4.5))
        p.drawPolyline([QPointF(5, 11), QPointF(5, 9), QPointF(13, 9), QPointF(13, 11)])
        p.drawLine(QPointF(9, 7), QPointF(9, 9))
    elif kind == "chart-pie":
        p.drawEllipse(QRectF(2.5, 2.5, 13, 13))
        p.drawLine(QPointF(9, 2.5), QPointF(9, 9))
        p.drawLine(QPointF(9, 9), QPointF(15.5, 9))
    elif kind == "chart":
        p.drawLine(QPointF(2.5, 15.5), QPointF(15.5, 15.5))
        for x, top in ((4.5, 9), (8.5, 4.5), (12.5, 7)):
            p.drawRoundedRect(QRectF(x - 1.4, top, 2.8, 15.5 - top - 1.5), .8, .8)
    elif kind == "animation":
        p.drawEllipse(QPointF(9, 9), 6.5, 6.5)
        play = QPainterPath(QPointF(7.5, 6))
        play.lineTo(12, 9)
        play.lineTo(7.5, 12)
        play.closeSubpath()
        p.setBrush(QColor(color))
        p.drawPath(play)
    elif kind == "transition":
        p.drawRoundedRect(QRectF(2.5, 5.5, 8, 9), 1.5, 1.5)
        p.drawPolyline([QPointF(6.5, 3.5), QPointF(15.5, 3.5), QPointF(15.5, 12.5), QPointF(13, 12.5)])
    elif kind == "swap":
        p.drawLine(QPointF(3, 6), QPointF(14, 6))
        p.drawLine(QPointF(11, 3), QPointF(14, 6))
        p.drawLine(QPointF(15, 12), QPointF(4, 12))
        p.drawLine(QPointF(7, 15), QPointF(4, 12))
    elif kind == "code":
        p.drawPolyline([QPointF(5.6, 5), QPointF(1.8, 9), QPointF(5.6, 13)])
        p.drawPolyline([QPointF(12.4, 5), QPointF(16.2, 9), QPointF(12.4, 13)])
        p.drawLine(QPointF(10.3, 3.8), QPointF(7.7, 14.2))
    elif kind == "camera":
        p.drawRoundedRect(QRectF(1.8, 4.6, 10.4, 8.8), 1.2, 1.2)
        p.drawPolygon([QPointF(12.2, 8.1), QPointF(16.2, 5.6), QPointF(16.2, 12.4), QPointF(12.2, 9.9)])
    elif kind == "model":
        p.drawPolygon([QPointF(9, 1.8), QPointF(15.2, 5.2), QPointF(15.2, 12.6), QPointF(9, 16.2), QPointF(2.8, 12.6), QPointF(2.8, 5.2)])
        p.drawPolyline([QPointF(2.8, 5.2), QPointF(9, 8.8), QPointF(15.2, 5.2)])
        p.drawLine(QPointF(9, 8.8), QPointF(9, 16.2))
    elif kind == "cutout":
        p.drawEllipse(QPointF(9, 6.6), 2.7, 2.7)
        body = QPainterPath(QPointF(4.2, 15.5))
        body.cubicTo(QPointF(4.2, 9.6), QPointF(13.8, 9.6), QPointF(13.8, 15.5))
        p.drawPath(body)
        for x, dx in ((2, 2.8), (16, -2.8)):
            p.drawLine(QPointF(x, 2), QPointF(x + dx, 2))
            p.drawLine(QPointF(x, 2), QPointF(x, 4.8))
    elif kind == "trim":
        for side in (-1, 1):
            p.drawEllipse(QPointF(4.4, 9 + side * 3.8), 2.3, 2.3)
            p.drawLine(QPointF(6.3, 9 + side * 2.5), QPointF(15.8, 9 - side * 4.4))
    elif kind == "crop":
        p.drawLine(QPointF(5, 1.5), QPointF(5, 13))
        p.drawLine(QPointF(5, 13), QPointF(16.5, 13))
        p.drawLine(QPointF(1.5, 5), QPointF(13, 5))
        p.drawLine(QPointF(13, 5), QPointF(13, 16.5))
    elif kind == "pen":
        body = QPainterPath(QPointF(3.5, 14.5))
        body.lineTo(4.3, 11.4)
        body.lineTo(12, 3.7)
        body.lineTo(14.3, 6)
        body.lineTo(6.6, 13.7)
        body.closeSubpath()
        p.drawPath(body)
    p.end()
    return QIcon(pix)


def swatch_icon(color, size=18):
    """A round colour chip for a "Color" row."""
    pix = QPixmap(size * 2, size * 2)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(128, 132, 148, 200), 1))
    p.setBrush(QColor(color))
    p.drawEllipse(QRectF(1.5, 1.5, size - 3, size - 3))
    p.end()
    return QIcon(pix)
