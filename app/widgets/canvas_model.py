"""3D models on the canvas: drawn by the graphics card, and turned with the handle in their middle."""
import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen

REACH = 15      # the handle's half width, in screen pixels


class ModelMixin:
    orbit = None        # (item, where the hand took it, its yaw and pitch then) while a model is being turned

    def paint_model(self, painter, item, rect):
        """Draws the 3D model itself; False when only its picture can be shown."""
        from app.models import models
        matrix = painter.deviceTransform()
        device = painter.device()
        ratio = max(1.0, device.devicePixelRatioF()) if device is not None and hasattr(device, "devicePixelRatioF") else 1.0
        scale = math.hypot(matrix.m11(), matrix.m12()) * ratio
        size = QSize(round(rect.width() * scale), round(rect.height() * scale))
        turning = self.motion.turning if self.motion else None
        yaw, pitch = turning.pose(item) if turning is not None else (0.0, 0.0)
        picture = models().draw(item, size, yaw, pitch)
        if picture is None:
            return False
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawPixmap(rect, picture, QRectF(picture.rect()))
        return True

    def can_orbit(self, item):
        from app.models import models
        return bool(item.get("model")) and not item.get("locked") and str(item["model"]["path"]) in models().loaded

    def orbit_reach(self, item, unit):
        return min(REACH * unit, min(item["w"], item["h"]) * .3)

    def paint_orbit(self, painter, item, unit):
        """A round handle in the model's middle: pull it to see the model from another side."""
        if not self.can_orbit(item):
            return
        middle, reach = QPointF(item["x"] + item["w"] / 2, item["y"] + item["h"] / 2), self.orbit_reach(item, unit)
        painter.save()
        painter.setOpacity(1.0 if self.orbit is None else .55)
        painter.setPen(QPen(QColor("#286BC5"), 1.2 * unit))
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(middle, reach, reach)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#286BC5"), 1.4 * unit))
        painter.drawEllipse(middle, reach * .56, reach * .22)
        painter.drawEllipse(middle, reach * .22, reach * .56)
        painter.restore()

    def grab_model(self, item, x, y, where):
        if not self.can_orbit(item):
            return False
        reach = self.orbit_reach(item, self.handle_unit())
        if math.hypot(x - item["x"] - item["w"] / 2, y - item["y"] - item["h"] / 2) > reach * 1.15:
            return False
        self.push_history()
        self.orbit = item, QPointF(where), item["model"].get("yaw", 0), item["model"].get("pitch", 0)
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.update()
        return True

    def pull_model(self, where):
        from app.models import change, turned
        item, start, yaw, pitch = self.orbit
        moved = where - start
        yaw, pitch = turned(yaw, pitch, moved.x(), moved.y())
        change(item, yaw=yaw, pitch=pitch)
        self.update()

    def drop_model(self):
        item, _, yaw, pitch = self.orbit
        self.orbit = None
        if (item["model"].get("yaw", 0), item["model"].get("pitch", 0)) == (yaw, pitch) and self.undo_stack:
            self.undo_stack.pop()           # only a click
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.selectionChanged.emit(self.selected)
        self.update()

    def show_model_from(self, index, yaw, pitch):
        from app.models import change
        self.push_history()
        change(self.items[index], yaw=yaw, pitch=pitch)
        self.selectionChanged.emit(self.selected)
        self.update()
