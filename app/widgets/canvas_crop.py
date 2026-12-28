"""Crop mode on the slide canvas, as in PowerPoint.

Black handles on the crop frame's edges and corners cut the picture; dragging inside moves the picture
under the frame. The part cut away is shown dimmed meanwhile. Enter, or a click outside, keeps the
crop; Esc leaves the picture as it was. Shift keeps the frame's proportions at a corner."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from app import crop as cropping


class CropModeMixin:
    crop_edit = None

    # ----- in and out -------------------------------------------------------------------------------
    def picture_size(self, item):
        """The picture's own size in pixels."""
        path = item.get("path", "")
        pixmap = self.image_cache.get(path) if hasattr(self, "image_cache") else None
        if pixmap is None:
            pixmap = QPixmap()
            if item.get("poster"):
                from PySide6.QtCore import QByteArray
                pixmap.loadFromData(QByteArray.fromBase64(item["poster"].encode("ascii")))
            else:
                pixmap.load(path)
            self.image_cache[path] = pixmap
        if pixmap.isNull():
            from PySide6.QtCore import QSizeF
            return QSizeF(max(1.0, item["w"]), max(1.0, item["h"]))
        return pixmap.size().toSizeF() if hasattr(pixmap.size(), "toSizeF") else pixmap.size()

    def croppable(self, index):
        return (0 <= index < len(self.items) and self.items[index].get("type") == "image"
                and not self.items[index].get("model") and not self.items[index].get("camera") and not self.items[index].get("web") and not self.layer_locked(index) and not self.items[index].get("locked"))

    def start_crop(self, index=None):
        index = self.selected if index is None else index
        if not self.croppable(index):
            return False
        self.finish_crop()
        self.finish_inline_edit()
        item = self.items[index]
        self.push_history()
        self.crop_edit = {"item": item, "before": {key: item.get(key) for key in ("x", "y", "w", "h", "crop")},
                          "picture": cropping.picture_rect(item), "drag": None, "changed": False}
        if self.selected != index:
            self.set_selection([index])
        self.setFocus()
        self.update()
        return True

    def finish_crop(self, cancel=False):
        edit = self.crop_edit
        if edit is None:
            return
        self.crop_edit = None
        item = edit["item"]
        if cancel or not edit["changed"]:
            for key, value in edit["before"].items():
                if value is None:
                    item.pop(key, None)
                else:
                    item[key] = value
            if self.undo_stack:
                self.undo_stack.pop()          # nothing changed: no step to undo
        self.update()
        self.previewChanged.emit()
        self.selectionChanged.emit(self.selected)

    def crop_alive(self):
        """Crop mode ends by itself when its picture leaves the canvas (another slide, undo)."""
        edit = self.crop_edit
        if edit is not None and not any(one is edit["item"] for one in self.items):
            self.crop_edit = None
        return self.crop_edit is not None

    # ----- the frame's handles -----------------------------------------------------------------------
    def crop_frame(self):
        item = self.crop_edit["item"]
        return QRectF(item["x"], item["y"], item["w"], item["h"])

    def crop_handles(self):
        frame = self.crop_frame()
        c = frame.center()
        return {"tl": frame.topLeft(), "t": QPointF(c.x(), frame.top()), "tr": frame.topRight(),
                "r": QPointF(frame.right(), c.y()), "br": frame.bottomRight(), "b": QPointF(c.x(), frame.bottom()),
                "bl": frame.bottomLeft(), "l": QPointF(frame.left(), c.y())}

    def crop_handle_at(self, point):
        reach = (22 if self.by_finger else 12) * self.handle_unit()
        for name, spot in self.crop_handles().items():
            if abs(point.x() - spot.x()) <= reach and abs(point.y() - spot.y()) <= reach:
                return name
        return None

    def _crop_point(self, event):
        x, y = self.scene_position(event.position())
        point = QPointF(x, y)
        from app.graphics import item_turn
        turn = item_turn(self.crop_edit["item"])
        if turn is not None:
            point = turn.inverted()[0].map(point)
        return point

    # ----- mouse and keys (each returns True when crop mode took the event) -----------------------------
    def crop_press(self, event):
        if not self.crop_alive():
            return False
        if event.button() != Qt.MouseButton.LeftButton:
            return True
        point = self._crop_point(event)
        handle = self.crop_handle_at(point)
        edit = self.crop_edit
        if handle or edit["picture"].contains(point) or self.crop_frame().contains(point):
            edit["drag"] = {"handle": handle or "move", "start": point, "frame": self.crop_frame(),
                            "picture": QRectF(edit["picture"])}
            return True
        self.finish_crop()                     # a click elsewhere keeps the crop
        return False

    def crop_move(self, event):
        if not self.crop_alive():
            return False
        edit = self.crop_edit
        point = self._crop_point(event)
        drag = edit["drag"]
        if drag is None:
            handle = self.crop_handle_at(point)
            cursors = {"tl": Qt.CursorShape.SizeFDiagCursor, "br": Qt.CursorShape.SizeFDiagCursor,
                       "tr": Qt.CursorShape.SizeBDiagCursor, "bl": Qt.CursorShape.SizeBDiagCursor,
                       "t": Qt.CursorShape.SizeVerCursor, "b": Qt.CursorShape.SizeVerCursor,
                       "l": Qt.CursorShape.SizeHorCursor, "r": Qt.CursorShape.SizeHorCursor}
            inside = edit["picture"].contains(point) or self.crop_frame().contains(point)
            self.setCursor(cursors.get(handle, Qt.CursorShape.SizeAllCursor if inside else Qt.CursorShape.ArrowCursor))
            return True
        dx, dy = point.x() - drag["start"].x(), point.y() - drag["start"].y()
        if drag["handle"] == "move":
            edit["picture"] = cropping.keep_covered(drag["picture"].translated(dx, dy), drag["frame"])
            frame = drag["frame"]
        else:
            keep = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            frame = cropping.drag_frame(drag["frame"], drag["picture"], drag["handle"], dx, dy, keep)
        cropping.store(edit["item"], edit["picture"], frame)
        edit["changed"] = True
        self.update()
        return True

    def crop_release(self, event):
        if not self.crop_alive():
            return False
        if self.crop_edit["drag"] is not None:
            self.crop_edit["drag"] = None
            self.previewChanged.emit()
        return True

    def crop_key(self, event):
        if not self.crop_alive():
            return False
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.finish_crop()
            return True
        if key == Qt.Key.Key_Escape:
            self.finish_crop(cancel=True)
            return True
        steps = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        if key in steps:
            # Arrows move the picture under the frame (Shift: ten at a time).
            step = 10 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            edit = self.crop_edit
            edit["picture"] = cropping.keep_covered(
                edit["picture"].translated(steps[key][0] * step, steps[key][1] * step), self.crop_frame())
            cropping.store(edit["item"], edit["picture"], self.crop_frame())
            edit["changed"] = True
            self.update()
            return True
        return True                            # other keys wait until the crop is done

    # ----- the Crop menu: PowerPoint's ---------------------------------------------------------------------
    def fill_crop_menu(self, menu, index):
        from app.core import msg
        from app.widgets.slide_menu import add_submenu
        item = self.items[index]

        def act(change):
            def run(checked=False):
                if self.crop_alive():
                    self.finish_crop()
                self.push_history()
                change(item)
                self.update()
                self.previewChanged.emit()
                self.selectionChanged.emit(self.selected)
            return run

        menu.addAction(msg("Crop"), lambda: self.start_crop(index))
        shapes = add_submenu(menu, self, None, msg("Crop to Shape"))
        for name in cropping.SHAPES:
            action = shapes.addAction(msg(name.title()))
            action.setCheckable(True)
            action.setChecked((item.get("crop_shape") or "rectangle") == name)
            action.triggered.connect(act(lambda one, name=name: one.pop("crop_shape", None) if name == "rectangle"
                                         else one.__setitem__("crop_shape", name)))
        ratios = add_submenu(menu, self, None, msg("Aspect Ratio"))
        for label, across, down in cropping.RATIOS:
            ratios.addAction(label).triggered.connect(act(lambda one, a=across, d=down: cropping.aspect(one, a, d)))
        menu.addAction(msg("Crop|Fill")).triggered.connect(act(lambda one: cropping.fill(one, self.picture_size(one))))
        menu.addAction(msg("Crop|Fit")).triggered.connect(act(lambda one: cropping.fit(one, self.picture_size(one))))
        menu.addSeparator()
        reset = menu.addAction(msg("Reset Crop"))
        reset.setEnabled(cropping.is_cropped(item))
        reset.triggered.connect(act(lambda one: cropping.reset(one, self.picture_size(one))))

    # ----- drawn over the slide ------------------------------------------------------------------------
    def paint_crop(self, painter):
        """The cut-away part dimmed, the frame and its black handles (in slide units)."""
        if not self.crop_alive():
            return
        edit = self.crop_edit
        item = edit["item"]
        frame, picture = self.crop_frame(), edit["picture"]
        unit = self.handle_unit()
        painter.save()
        from app.graphics import item_turn
        turn = item_turn(item)
        if turn is not None:
            painter.setTransform(turn, True)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        outside = QPainterPath()
        outside.addRect(picture)
        outside = outside.subtracted(cropping.outline(item, frame))
        pixmap = self.image_cache.get(item.get("path", ""))
        if pixmap is not None and not pixmap.isNull():
            painter.save()
            painter.setClipPath(outside)
            painter.setOpacity(.45)
            painter.drawPixmap(picture, pixmap, QRectF(pixmap.rect()))
            painter.restore()
        light = getattr(self.window(), "_theme_is_light", True)
        veil = QColor(255, 255, 255, 70) if light else QColor(0, 0, 0, 70)
        painter.fillPath(outside, veil)
        # The whole picture's edge, faint; the frame, clear.
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(120, 128, 140, 170), 1 * unit, Qt.PenStyle.DashLine))
        painter.drawRect(picture)
        painter.setPen(QPen(QColor("#ffffff"), 1 * unit))
        painter.drawRect(frame)
        # Black handles, PowerPoint's: an L at each corner, a bar at each edge's middle, each with a thin
        # white rim so it is seen on a dark picture too.
        long, thick = 18 * unit, 5 * unit
        painter.setPen(QPen(QColor("#ffffff"), 1 * unit, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap,
                            Qt.PenJoinStyle.MiterJoin))
        painter.setBrush(QColor("#111111"))
        for name, spot in self.crop_handles().items():
            x, y = spot.x(), spot.y()
            if len(name) == 2:
                sx = 1 if "l" in name else -1
                sy = 1 if name.startswith("t") else -1
                corner = QPolygonF([QPointF(x, y), QPointF(x + sx * long, y), QPointF(x + sx * long, y + sy * thick),
                                    QPointF(x + sx * thick, y + sy * thick), QPointF(x + sx * thick, y + sy * long),
                                    QPointF(x, y + sy * long)])
                painter.drawPolygon(corner)
            elif name in ("t", "b"):
                sy = 1 if name == "t" else -1
                painter.drawRect(QRectF(x - long / 2, min(y, y + sy * thick), long, thick))
            else:
                sx = 1 if name == "l" else -1
                painter.drawRect(QRectF(min(x, x + sx * thick), y - long / 2, thick, long))
        painter.restore()
