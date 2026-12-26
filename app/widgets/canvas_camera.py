"""A camera's box on the canvas, and drawing a box where something new will be. The camera itself is part of Shine Up Pro
(shineup_pro/camera.py); without that part its kept picture is shown, like any other."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPen

from app import pro


class CameraMixin:
    edit_web = None             # set by the editor: opens the code of the page of HTML that is chosen
    area_wanted = None          # gets the box (x, y, w, h) that is drawn next
    area_from = area_to = None
    covered = None              # while a camera's next frame is drawn: the camera nothing shows through

    def hides_below(self, item):
        """Is this camera a full, plain rectangle just now?"""
        feed = self.motion.feeds.get(str(item["camera"].get("id") or "")) if self.motion else None
        from app.animations import anims_of
        return (feed is not None and not feed.picture.isNull() and not item.get("crop_shape") and not item.get("rotation")
                and not item.get("hidden") and not item.get("group") and int(item.get("opacity", 100)) >= 100
                and not item.get("soft_edge") and not anims_of(item) and self.entry_progress(item) is None)

    def paint_camera(self, painter, item, rect):
        camera = pro.part("camera")
        if camera is None:
            return False
        camera.paint(painter, item, rect, self.motion.feeds.get(str(item["camera"].get("id") or "")) if self.motion else None)
        return True

    @staticmethod
    def settle_cameras(items):
        camera = pro.part("camera") if any(item.get("camera") for item in items) else None
        for item in items if camera is not None else ():
            if item.get("camera"):
                camera.settle(item)

    # ----- where is it to be? ---------------------------------------------------------------------------
    def ask_area(self, then):
        self.release_selection()
        self.area_wanted = then
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocus()

    def forget_area(self):
        if self.area_wanted is not None:
            self.area_wanted = self.area_from = self.area_to = None
            self.unsetCursor()
            self.update()

    def area_press(self, event, x, y):
        if self.area_wanted is None:
            return False
        if event.button() != Qt.MouseButton.LeftButton:
            self.forget_area()
            return event.button() == Qt.MouseButton.RightButton
        self.area_from = self.area_to = (x, y)
        return True

    def area_move(self, event):
        if self.area_from is None:
            return False
        self.area_to = self.scene_position(event.position())
        self.update()
        return True

    def area_drawn(self):
        (x, y), (a, b) = self.area_from, self.area_to
        return min(x, a), min(y, b), abs(a - x), abs(b - y)

    def area_release(self, event):
        if self.area_from is None or event.button() != Qt.MouseButton.LeftButton:
            return False
        box, then = self.area_drawn(), self.area_wanted
        self.forget_area()
        then(box)
        return True

    def paint_area_drawn(self, painter):
        if self.area_from is None:
            return
        painter.save()
        pen = QPen(QColor("#286BC5"), 1.4)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.setBrush(QColor(40, 107, 197, 40))
        painter.drawRect(QRectF(*self.area_drawn()))
        painter.restore()
