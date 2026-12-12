"""The insert bar under the slide, drawn like the floating tool docks of design apps.

A rounded surface lifted off the stage by a soft shadow, a faint light edge along its top, and the
tools in groups with thin dividers between them. The shadow is painted inside the widget's own
margins, so nothing behind it needs to be see-through.
"""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame

SHADOW = 12   # room around the surface for the shadow
LIFT = 4      # the shadow falls a little lower than the surface
RADIUS = 16


class ToolDock(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("designerToolDock")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.surface = QColor("#1f2024")
        self.edge = QColor("#34363c")
        self.highlight = QColor(255, 255, 255, 18)
        self.shadow = 120

    def set_colors(self, surface, edge, light):
        self.surface = QColor(surface)
        self.edge = QColor(edge)
        self.highlight = QColor(255, 255, 255, 150 if light else 20)
        self.shadow = 34 if light else 130
        self.update()

    def surface_rect(self):
        return QRectF(self.rect()).adjusted(SHADOW, SHADOW - LIFT, -SHADOW, -SHADOW - LIFT)

    @staticmethod
    def margins():
        """Layout margins that keep the tools on the surface."""
        return SHADOW + 8, SHADOW - LIFT + 6, SHADOW + 8, SHADOW + LIFT + 6

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = self.surface_rect()
        # Soft shadow: rings growing outward and fading, a little lower than the surface.
        painter.setPen(Qt.PenStyle.NoPen)
        for step in range(SHADOW, 0, -1):
            share = 1 - step / (SHADOW + 1)
            color = QColor(0, 0, 0, round(self.shadow * share * share / SHADOW * 2.2))
            ring = QPainterPath()
            ring.addRoundedRect(body.adjusted(-step, -step + LIFT, step, step + LIFT), RADIUS + step, RADIUS + step)
            painter.fillPath(ring, color)
        path = QPainterPath()
        path.addRoundedRect(body, RADIUS, RADIUS)
        painter.fillPath(path, self.surface)
        # A faint light edge along the top, darkening into the border below: the surface catches light.
        edge = QLinearGradient(body.topLeft(), body.bottomLeft())
        edge.setColorAt(0, self.highlight)
        edge.setColorAt(.35, self.edge)
        edge.setColorAt(1, self.edge)
        painter.setPen(QPen(edge, 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(body.adjusted(.5, .5, -.5, -.5), RADIUS, RADIUS)
        painter.end()
