"""Turning things on the slide: any object, a line, or several chosen objects together.

Objects keep their angle in `rotation` and turn about their own centre; a line has no angle of its own,
its points move instead. Several objects turn as one, about the middle of the box around them."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPen, QTransform

from app.graphics import curve_tangents, draw_turn_handle, item_turn, line_nodes, store_line_nodes

STEM = 30           # the turn handle's distance from the object, in screen pixels
STICKY = 3          # an angle this close to upright or level settles on it


def plain_angle(angle):
    """An angle between -180 and 180, 0 when it is as good as upright."""
    angle = (angle + 180) % 360 - 180
    return 0 if abs(angle) < .05 else round(angle, 1)


def settled(angle, steps=False):
    """The angle a hand means: in steps of 15 with Shift held, else caught by the quarter turns."""
    if steps:
        return round(angle / 15) * 15
    quarter = round(angle / 90) * 90
    return quarter if abs(angle - quarter) < STICKY else angle


def about(centre, angle):
    return QTransform().translate(centre.x(), centre.y()).rotate(angle).translate(-centre.x(), -centre.y())


def box_of(item):
    return QRectF(item["x"], item["y"], item["w"], item["h"])


def seen_box(item):
    """The upright box around the object as it is seen, turned or not."""
    turn = item_turn(item)
    return box_of(item) if turn is None else turn.mapRect(box_of(item))


def line_angle(item):
    """The direction of a line, from its first point to its last."""
    first, *_, last = line_nodes(item)
    return math.degrees(math.atan2(last.y() - first.y(), last.x() - first.x()))


def turn_item(item, base, centre, angle):
    """Put `item` where `base` (how it was when the turn began) goes when turned by `angle` about `centre`."""
    turn = about(centre, angle)
    if base.get("type") == "line":
        nodes = line_nodes(base)
        store_line_nodes(item, [turn.map(point) for point in nodes])
        if base.get("shape") == "curve" and len(nodes) == 5:
            saved = base.get("tangents")
            tangents = [QPointF(x * base["w"], y * base["h"]) for x, y in saved] if saved else curve_tangents(nodes)
            only = QTransform().rotate(angle)
            item["tangents"] = [(t.x() / item["w"], t.y() / item["h"]) for t in map(only.map, tangents)]
    else:
        middle = turn.map(box_of(base).center())
        item["x"], item["y"] = middle.x() - base["w"] / 2, middle.y() - base["h"] / 2
        item["rotation"] = plain_angle(float(base.get("rotation") or 0) + angle)
        if not item["rotation"] and "rotation" not in base:
            del item["rotation"]
    item["_auto_base_x"] = item["x"]


class TurnMixin:
    group_turn = None       # while several objects are being turned
    line_grip = None        # where a line's turn handle is held

    # ---- one line ------------------------------------------------------------------------------
    def line_turn_handle(self, item):
        """Beside the middle of the line, on the side facing up (the other one at the slide's top edge)."""
        if self.line_grip is not None and self.resizing and self.active_handle == "rotate":
            return self.line_grip
        nodes = line_nodes(item)
        middle = box_of(item).center()
        if item.get("shape") == "elbow":        # clear of its middle part, which runs through the middle
            along = nodes[2] - nodes[1]
        else:
            along = nodes[-1] - nodes[0]
        length = math.hypot(along.x(), along.y()) or 1
        away = QPointF(along.y(), -along.x()) / length
        if away.y() > 0 or (abs(away.y()) < 1e-6 and away.x() < 0):
            away = -away
        reach = STEM * self.handle_unit()
        spot = middle + away * reach
        return spot if spot.y() >= 0 else middle - away * reach

    def turn_line(self, item, x, y, steps):
        base = self.turn_base
        centre = box_of(base).center()
        start = QPointF(*self.resize_mouse_start)
        pulled = math.degrees(math.atan2(y - centre.y(), x - centre.x())
                              - math.atan2(start.y() - centre.y(), start.x() - centre.x()))
        first = line_angle(base)
        angle = settled(first + pulled, steps) - first
        turn_item(item, base, centre, angle)
        self.line_grip = about(centre, angle).map(self.line_grip_start)
        self.turn_shown = plain_angle(angle)

    # ---- several objects -----------------------------------------------------------------------
    def group_can_turn(self):
        return len(self.selection_group) > 1 and not any(self.items[i].get("locked") for i in self.selection_group)

    def group_turn_handle(self):
        """The turn handle of the chosen objects, over the middle of the box around them."""
        box, unit = self.selection_bounds(), self.handle_unit()
        above = box.top() - STEM * unit
        return QPointF(box.center().x(), above if above >= 0 else box.bottom() + STEM * unit)

    def hits_group_turn(self, x, y):
        if not self.group_can_turn():
            return False
        spot, reach = self.group_turn_handle(), 11 * self.handle_unit()
        return abs(x - spot.x()) <= reach and abs(y - spot.y()) <= reach

    def start_group_turn(self, x, y):
        self.push_history()
        box = self.selection_bounds()
        self.group_turn = dict(box=box, handle=self.group_turn_handle(), angle=0, start=QPointF(x, y),
                               members=[(self.items[i], dict(self.items[i])) for i in self.selection_group])

    def move_group_turn(self, x, y, steps):
        held = self.group_turn
        centre, start = held["box"].center(), held["start"]
        angle = math.degrees(math.atan2(y - centre.y(), x - centre.x())
                             - math.atan2(start.y() - centre.y(), start.x() - centre.x()))
        held["angle"] = angle = plain_angle(settled((angle + 180) % 360 - 180, steps))
        for item, base in held["members"]:
            turn_item(item, base, centre, angle)
        self.update()

    def paint_group_frame(self, painter, unit):
        """The box around the chosen objects with its handles; while they turn, it turns with them."""
        held = self.group_turn
        box = held["box"] if held else self.selection_bounds()
        handle = held["handle"] if held else self.group_turn_handle()
        painter.save()
        if held:
            painter.setTransform(about(box.center(), held["angle"]), True)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(self.FRAME, 1.5 * unit))
        painter.drawRect(box)
        edge = box.top() if handle.y() < box.top() else box.bottom()
        painter.drawLine(QPointF(handle.x(), edge), handle)
        painter.setBrush(Qt.GlobalColor.white)
        painter.setPen(QPen(self.HANDLE, 1.2 * unit))
        for corner in (box.topLeft(), box.topRight(), box.bottomLeft(), box.bottomRight()):
            painter.drawEllipse(corner, 4.5 * unit, 4.5 * unit)
        draw_turn_handle(painter, handle, unit)
        painter.restore()

    # ---- from the menu -------------------------------------------------------------------------
    def turn_targets(self, index=None):
        chosen = list(self.selection_group) or self.members(self.selected if index is None else index)
        return [] if any(self.items[i].get("locked") for i in chosen) else chosen

    def turn_by(self, angle, index=None):
        """Turn the chosen objects by `angle` degrees, together, about their middle."""
        chosen = self.turn_targets(index)
        if not chosen:
            return
        self.push_history()
        box = QRectF()
        for i in chosen:
            box = box.united(seen_box(self.items[i]))
        centre = box.center() if len(chosen) > 1 else box_of(self.items[chosen[0]]).center()
        for i in chosen:
            turn_item(self.items[i], dict(self.items[i]), centre, angle)
        self.after_turn()

    def turn_upright(self, index=None):
        chosen = [i for i in self.turn_targets(index) if self.items[i].get("rotation")]
        if not chosen:
            return
        self.push_history()
        for i in chosen:
            self.items[i]["rotation"] = 0
        self.after_turn()

    def after_turn(self):
        self.selectionChanged.emit(self.selected)
        self.update()
