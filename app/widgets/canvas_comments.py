"""The comments' marks on the slide being made: small speech bubbles that keep one size on the screen at any zoom.
Only the editor's canvas gets any; shows, exports and small pictures are drawn without them."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen


class CommentMarks:
    comment_marks = ()          # (id, uid of its object or None, x, y, how many wrote, done)
    comment_chosen = None
    SIDE = 24                   # on the screen

    def comment_boxes(self):
        """{id: its box in slide units}. A mark goes with its object; where two would meet they stand under one another."""
        if not self.comment_marks:
            return {}
        unit = self.handle_unit()
        side, boxes = self.SIDE * unit, {}
        places = {item["uid"]: item for item in reversed(self.items) if item.get("uid")}
        for number, uid, x, y, _count, _done in self.comment_marks:
            item = places.get(uid)
            if item is not None:
                if item.get("hidden"):
                    continue
                from app.graphics import item_turn
                box, turn = QRectF(item["x"], item["y"], item["w"], item["h"]), item_turn(item)
                box = turn.mapRect(box) if turn is not None else box
                x, y = box.right() + 5 * unit, box.top() - side - 5 * unit
            box = QRectF(max(2 * unit, min(self.slide_w - side - 2 * unit, x)),
                         max(2 * unit, min(self.slide_h - side - 2 * unit, y)), side, side)
            while any(box.intersects(other) for other in boxes.values()) and box.bottom() + side < self.slide_h:
                box.translate(0, side + 3 * unit)
            boxes[number] = box
        return boxes

    def draw_comments(self, painter):
        boxes = self.comment_boxes()
        if not boxes:
            return
        from app.design import face, tokens
        colours, unit = tokens(self), self.handle_unit()
        for number, _uid, _x, _y, count, done in self.comment_marks:
            box = boxes.get(number)
            if box is None:
                continue
            chosen = number == self.comment_chosen
            painter.save()
            painter.translate(box.topLeft())
            painter.scale(unit, unit)
            bubble = QPainterPath()
            bubble.addRoundedRect(QRectF(1.5, 1.5, 21, 17), 4, 4)
            tail = QPainterPath(QPointF(5.5, 17))
            tail.lineTo(5.5, 23)
            tail.lineTo(12, 17.5)
            tail.closeSubpath()
            fill = QColor("#7b828b") if done else QColor(colours["accent"])
            painter.setPen(QPen(QColor("#ffffff"), 2.6 if chosen else 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(fill)
            painter.drawPath(bubble.united(tail))
            if chosen:
                painter.setPen(QPen(fill, 1.4))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(QRectF(-1, -1, 26, 25.5), 6, 6)
            painter.setPen(QColor("#ffffff"))
            painter.setFont(face(11, True))
            painter.drawText(QRectF(1.5, 1.5, 21, 17), Qt.AlignmentFlag.AlignCenter, str(count))
            painter.restore()

    def comment_at(self, x, y):
        return next((number for number, box in reversed(self.comment_boxes().items()) if box.contains(QPointF(x, y))), None)

    def comment_press(self, event):
        """A click on a mark opens its comment. A pen in hand draws over marks, and an object's handles come first."""
        if event.button() != Qt.MouseButton.LeftButton or self.draw_tool or not self.comment_marks:
            return False
        x, y = self.scene_position(event.position())
        number = self.comment_at(x, y)
        if number is None or 0 <= self.selected < len(self.items) and self.hit_resize_handle(self.items[self.selected], x, y):
            return False
        self.commentPressed.emit(number)
        return True
