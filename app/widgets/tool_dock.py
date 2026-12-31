"""The docks that stand on the big bar under a page, as if they grew out of it: same colour, round at the top,
curving out into the bar at their feet. Where the big bar is hidden they float as plain rounded bars."""
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import QFrame

SHADOW = 0
LIFT = 0
RADIUS = 14       # the round top corners
FLARE = 12        # the curve out into the big bar at the foot, each side
SINK = 2          # how far the foot reaches under the big bar, so no seam shows


class ToolDock(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("designerToolDock")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.surface = QColor("#1f2024")
        self.edge = QColor("#34363c")
        self.highlight = QColor(255, 255, 255, 18)
        self.shadow = 120
        self.attached = None          # the big bar's colours while standing on it, else None
        self.recolour = None          # called when the big bar's colours change under it

    def set_colors(self, surface, edge, light):
        self.surface = QColor(surface)
        self.edge = QColor(edge)
        self.highlight = QColor(255, 255, 255, 150 if light else 20)
        self.shadow = 34 if light else 130
        self.update()

    def surface_rect(self):
        return QRectF(self.rect()).adjusted(FLARE, 0, -FLARE, 0)

    @staticmethod
    def margins():
        """Layout margins that keep the tools on the surface."""
        return FLARE + 8, 6, FLARE + 8, 6 + SINK

    def outline(self):
        w, h, r, f = self.width(), self.height(), RADIUS, FLARE
        path = QPainterPath()
        if self.attached is None:
            path.addRoundedRect(QRectF(f, 0, w - 2 * f, h), r, r)
            return path
        path.moveTo(0, h)
        path.quadTo(f, h, f, h - f)
        path.lineTo(f, r)
        path.arcTo(QRectF(f, 0, 2 * r, 2 * r), 180, -90)
        path.lineTo(w - f - r, 0)
        path.arcTo(QRectF(w - f - 2 * r, 0, 2 * r, 2 * r), 90, -90)
        path.lineTo(w - f, h - f)
        path.quadTo(w - f, h, w, h)
        path.closeSubpath()
        return path

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        from app.identity import look
        trial = look(bool(getattr(self.window(), "_theme_is_light", False)))
        if trial and self.attached is None:
            # Shine Up's look: a flat sheet on a hairline.
            from PySide6.QtGui import QPen
            ratio = self.devicePixelRatioF() or 1.0
            width = max(1, round(ratio)) / ratio
            painter.setPen(QPen(QColor(trial["rule"]), width))
            painter.setBrush(QColor(trial["sheet"]))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(FLARE + width / 2, width / 2, -FLARE - width / 2, -width / 2),
                                    trial["radius"], trial["radius"])
            painter.end()
            return
        if self.attached is None:
            # Floating: the same frosted glass as the side panels, its edge brightest along the top.
            light = self.highlight.alpha() > 60
            fill = QLinearGradient(0, 0, 0, self.height())
            if light:
                fill.setColorAt(0, QColor(255, 255, 255, 236))
                fill.setColorAt(1, QColor(250, 252, 254, 214))
            else:
                fill.setColorAt(0, QColor(26, 29, 36, 236))
                fill.setColorAt(1, QColor(16, 18, 23, 228))
            outline = self.outline()
            painter.fillPath(outline, fill)
            edge = QLinearGradient(0, 0, 0, self.height())
            edge.setColorAt(0, QColor(255, 255, 255, 255) if light else QColor(255, 255, 255, 44))
            edge.setColorAt(.3, QColor(206, 214, 224, 190) if light else QColor(255, 255, 255, 16))
            edge.setColorAt(1, QColor(206, 214, 224, 150) if light else QColor(255, 255, 255, 12))
            from PySide6.QtGui import QPen
            ratio = self.devicePixelRatioF() or 1.0
            width = max(1, round(ratio)) / ratio
            painter.setPen(QPen(edge, width))
            painter.drawPath(outline.translated(0, 0))
        else:
            from app.widgets.bar_colour import bar_colours
            colours = bar_colours(self)
            if (colours["ink"], colours["top"]) != (self.attached.get("ink"), self.attached.get("top")) and self.recolour:
                QTimer.singleShot(0, self.recolour)
            top, below = self.attached.get("start", self.attached["top"]), self.attached["below"]
            # The big bar runs from its top colour to its foot colour; the bar's own top edge has already
            # gone part of the way, so this one ends there and the two meet without a line.
            fill = QLinearGradient(0, 0, 0, self.height())
            fill.setColorAt(0, QColor(top))
            fill.setColorAt(1, below)
            painter.fillPath(self.outline(), fill)
            # Its top edge catches the light, as the bar's does.
            rim = QColor(colours.get("rim", QColor(255, 255, 255, 40)))
            gone = QColor(rim)
            gone.setAlpha(0)
            edge = QLinearGradient(0, 0, 0, self.height())
            edge.setColorAt(0, rim)
            edge.setColorAt(min(.99, 12 / max(1, self.height())), gone)
            edge.setColorAt(1, gone)
            from PySide6.QtGui import QPen
            painter.setPen(QPen(edge, 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(self.outline().translated(0, .5))
        painter.end()


def glyph_icon(kind, colour, side=16):
    """Small crisp symbols for the slide's place and the zoom: back, forward, minus, plus."""
    from PySide6.QtGui import QIcon, QPen, QPixmap
    from PySide6.QtWidgets import QApplication
    ratio = max(1.0, QApplication.primaryScreen().devicePixelRatio() if QApplication.primaryScreen() else 1.0)
    pixmap = QPixmap(round(side * ratio * 2), round(side * ratio * 2))
    pixmap.setDevicePixelRatio(ratio * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(colour), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                        Qt.PenJoinStyle.RoundJoin))
    m = side / 2
    if kind == "back":
        painter.drawPolyline([QPointF(m + 2, m - 4.5), QPointF(m - 2.5, m), QPointF(m + 2, m + 4.5)])
    elif kind == "forward":
        painter.drawPolyline([QPointF(m - 2, m - 4.5), QPointF(m + 2.5, m), QPointF(m - 2, m + 4.5)])
    else:
        painter.drawLine(QPointF(m - 4.5, m), QPointF(m + 4.5, m))
        if kind == "plus":
            painter.drawLine(QPointF(m, m - 4.5), QPointF(m, m + 4.5))
    painter.end()
    return QIcon(pixmap)
