"""The insert bar under the slide: a flat, square bar with a thin edge, the tools in groups with
thin dividers between them."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame

SHADOW = 0    # flat: no shadow around the bar
LIFT = 0
RADIUS = 0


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
        from app.widgets.common import hairline
        painter = QPainter(self)
        body = QRectF(self.rect())
        painter.fillRect(body, self.surface)
        width = hairline(self)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.edge)
        for edge in (QRectF(0, 0, body.width(), width), QRectF(0, body.height() - width, body.width(), width),
                     QRectF(0, 0, width, body.height()), QRectF(body.width() - width, 0, width, body.height())):
            painter.drawRect(edge)
        painter.end()
