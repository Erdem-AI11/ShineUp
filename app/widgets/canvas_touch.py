"""Fingers on the slide editor: a touch screen or smart board, and a laptop touchpad.

One finger works exactly like the mouse (tap, drag, draw, double tap to edit text, hold for the
menu). Two fingers on a selected object resize and turn it; anywhere else they zoom the
slide. A touchpad pinch over the selected object resizes it too."""
import math
import time

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QEventPoint, QMouseEvent
from PySide6.QtWidgets import QApplication

from app.widgets.canvas_turn import line_angle, settled, turn_item

HOLD_MS = 600
HOLD_SLOP = 12
ROTATE_AFTER = 7.0      # degrees a pinch must turn before the shape starts turning with it
MIN_SIDE = 8.0


class CanvasTouchMixin:
    def setup_touch(self):
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents)
        self.pinch = None
        self.touch_mode = None          # None, "mouse", "pinch", "spent"
        self.touch_start = None
        self.last_tap = (0.0, QPointF())
        self.touch_hold = QTimer(self)
        self.touch_hold.setSingleShot(True)
        self.touch_hold.setInterval(HOLD_MS)
        self.touch_hold.timeout.connect(self.touch_held)

    # ---- events ------------------------------------------------------------------------------
    def touch_spot(self, point):
        """Where a finger is on the canvas (from its screen position, which every source fills in)."""
        return self.mapFromGlobal(point.globalPosition())

    def touch_event(self, event):
        kind = event.type()
        down = [point for point in event.points() if point.state() != QEventPoint.State.Released]
        if kind == QEvent.Type.TouchCancel:
            self.touch_hold.stop()
            if self.touch_mode == "pinch":
                self.end_pinch()
            elif self.touch_mode == "mouse":
                self.cancel_pointer()
            self.touch_mode = None
            event.accept()
            return True
        if len(down) >= 2 and self.touch_mode != "spent":
            self.touch_hold.stop()
            if self.touch_mode != "pinch":
                if self.touch_mode == "mouse":
                    self.cancel_pointer()
                self.touch_mode = "pinch"
                self.begin_pinch(self.touch_spot(down[0]), self.touch_spot(down[1]))
            else:
                self.update_pinch(self.touch_spot(down[0]), self.touch_spot(down[1]))
            event.accept()
            return True
        if self.touch_mode == "pinch":
            # A finger lifted: the gesture is over; the other finger does nothing until it lifts too.
            self.end_pinch()
            self.touch_mode = "spent"
        if kind == QEvent.Type.TouchEnd or not down:
            if self.touch_mode == "mouse" and event.points():
                self.touch_mouse(QEvent.Type.MouseButtonRelease, self.touch_spot(event.points()[0]))
            self.touch_hold.stop()
            self.touch_mode = None
            event.accept()
            return True
        if self.touch_mode == "spent":
            event.accept()
            return True
        spot = self.touch_spot(down[0])
        if kind == QEvent.Type.TouchBegin or self.touch_mode is None:
            self.touch_mode = "mouse"
            self.touch_start = spot
            now = time.monotonic()
            then, where = self.last_tap
            double = ((now - then) * 1000 <= QApplication.doubleClickInterval()
                      and (spot - where).manhattanLength() < 30)
            self.last_tap = (0.0, QPointF()) if double else (now, spot)
            self.touch_mouse(QEvent.Type.MouseButtonDblClick if double else QEvent.Type.MouseButtonPress, spot)
            if not self.draw_tool:
                self.touch_hold.start()
        elif self.touch_mode == "mouse":
            if (spot - self.touch_start).manhattanLength() > HOLD_SLOP:
                self.touch_hold.stop()
            self.touch_mouse(QEvent.Type.MouseMove, spot)
        event.accept()
        return True

    def touch_mouse(self, kind, position):
        pressed = kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseMove)
        button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
        event = QMouseEvent(kind, QPointF(position), self.mapToGlobal(QPointF(position)), button,
                            Qt.MouseButton.LeftButton if pressed else Qt.MouseButton.NoButton,
                            Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(self, event)

    def touch_held(self):
        """Press and hold: the right-click menu, as on a phone or a smart board."""
        if self.touch_mode != "mouse" or self.touch_start is None:
            return
        position = self.touch_start
        self.touch_mouse(QEvent.Type.MouseButtonRelease, position)
        self.touch_mode = "spent"
        x, y = self.scene_position(position)
        self.open_item_menu(x, y, self.mapToGlobal(position).toPoint(), self.item_at_point(x, y, locked=True))

    def cancel_pointer(self):
        """Drop whatever one finger had started, so the second finger can take over."""
        if self.stroke_points:
            self.stroke_points = []
            self.ink_backdrop = None
        self.erasing = False
        self.dragging = self.resizing = False
        self.drag_origin = None
        self.resize_start = None
        self.active_handle = None
        self.guides = []
        self.update()

    # ---- pinch -------------------------------------------------------------------------------
    def pinch_members(self, anchors):
        """The objects two fingers act on: the selection, when the fingers are on or around it."""
        if self.draw_tool or self.selection_group:
            chosen = list(self.selection_group) if not self.draw_tool else []
        else:
            chosen = self.members(self.selected) if 0 <= self.selected < len(self.items) else []
        if not chosen:
            for x, y in anchors:
                hit = self.item_at_point(x, y)
                if hit is not None and hit >= 0 and not self.draw_tool:
                    self.selected = hit
                    self.selectionChanged.emit(hit)
                    chosen = self.members(hit)
                    break
        if not chosen or any(self.items[i].get("locked") for i in chosen):
            return []
        box = self.members_box(chosen).adjusted(-40, -40, 40, 40)
        return chosen if any(box.contains(QPointF(x, y)) for x, y in anchors) else []

    def members_box(self, chosen):
        box = QRectF()
        for index in chosen:
            item = self.items[index]
            box = box.united(QRectF(item["x"], item["y"], item["w"], item["h"]))
        return box

    def begin_pinch(self, first, second, members=None):
        a, b = self.scene_position(first), self.scene_position(second)
        middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        members = self.pinch_members([a, b, middle]) if members is None else members
        if not members:
            surface = self.parentWidget()
            self.pinch = {"zoom": getattr(surface, "zoom", 1.0), "distance": max(1.0, math.dist(first.toTuple(), second.toTuple()))}
            return
        self.push_history()
        box = self.members_box(members)
        self.pinch = {
            "members": members,
            "items": {index: dict(self.items[index]) for index in members},
            "centre": box.center(),
            "distance": max(1.0, math.dist(a, b)),
            "angle": math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])),
            "middle": middle,
            "turning": False,
        }

    def update_pinch(self, first, second):
        pinch = self.pinch
        if pinch is None:
            return
        if "members" not in pinch:
            surface = self.parentWidget()
            if hasattr(surface, "zoom_at"):
                distance = max(1.0, math.dist(first.toTuple(), second.toTuple()))
                middle = self.mapTo(surface, (first + second) / 2)
                surface.zoom_at(pinch["zoom"] * distance / pinch["distance"], middle)
            return
        a, b = self.scene_position(first), self.scene_position(second)
        scale = math.dist(a, b) / pinch["distance"]
        angle = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) - pinch["angle"]
        angle = (angle + 180) % 360 - 180
        middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        shift = QPointF(middle[0] - pinch["middle"][0], middle[1] - pinch["middle"][1])
        if abs(angle) >= ROTATE_AFTER:
            pinch["turning"] = True
        self.apply_pinch(scale, angle if pinch["turning"] else 0.0, shift)

    def apply_pinch(self, scale, turn=0.0, shift=QPointF()):
        pinch = self.pinch
        start = pinch["items"]
        smallest = min(min(values["w"], values["h"]) for values in start.values())
        scale = max(MIN_SIDE / max(.01, smallest), min(scale, 2400 / max(1.0, max(
            max(values["w"], values["h"]) for values in start.values()))))
        centre = pinch["centre"] + shift
        if turn:
            # One object is caught by its own quarter turns, several by those of the turn itself.
            alone = next(iter(start.values())) if len(start) == 1 else None
            first = 0 if alone is None else line_angle(alone) if alone.get("type") == "line" \
                else float(alone.get("rotation") or 0)
            turn = settled(first + turn) - first
        for index, values in start.items():
            if index >= len(self.items):
                continue
            item = self.items[index]
            old_centre = QPointF(values["x"] + values["w"] / 2, values["y"] + values["h"] / 2)
            new_centre = centre + (old_centre - pinch["centre"]) * scale
            item["w"], item["h"] = values["w"] * scale, values["h"] * scale
            item["x"], item["y"] = new_centre.x() - item["w"] / 2, new_centre.y() - item["h"] / 2
            item["_auto_base_w"], item["_auto_base_x"] = item["w"], item["x"]
            if item.get("type", "text") == "text" and values.get("font"):
                item["font"] = max(6, round(values["font"] * scale, 1))
            if item.get("type") == "stroke" and values.get("thickness"):
                item["thickness"] = values["thickness"] * scale      # a drawing grows as a whole
            turned = dict(values, x=item["x"], y=item["y"], w=item["w"], h=item["h"])
            turn_item(item, turned, centre, turn)
        self.update()
        self.selectionChanged.emit(self.selected)

    def end_pinch(self):
        self.pinch = None
        self.update()

    # ---- touchpad ----------------------------------------------------------------------------
    def native_pinch(self, event):
        """A touchpad pinch over the selected object resizes it; True when it was used."""
        if event.gestureType() == Qt.NativeGestureType.BeginNativeGesture:
            return False
        if event.gestureType() == Qt.NativeGestureType.EndNativeGesture:
            if self.pinch is not None and "members" in self.pinch:
                self.end_pinch()
                return True
            return False
        if event.gestureType() not in (Qt.NativeGestureType.ZoomNativeGesture, Qt.NativeGestureType.RotateNativeGesture):
            return False
        x, y = self.scene_position(event.position())
        if self.pinch is None or not self.pinch.get("native"):
            members = self.pinch_members([(x, y)])
            if not members:
                self.pinch = None
                return False
            self.pinch = None
            self.begin_pinch(event.position(), event.position() + QPointF(100, 0), members)
            self.pinch.update(scale=1.0, turn=0.0, native=True)
        pinch = self.pinch
        if event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
            pinch["scale"] *= 1 + event.value()
        else:
            pinch["turn"] += event.value()
        self.apply_pinch(pinch["scale"], pinch["turn"])
        event.accept()
        return True

    def wheel_pinch(self, event):
        """Windows turns a touchpad pinch into Ctrl + wheel; over the selected object it resizes it.
        Each burst of wheel steps is one undo step."""
        x, y = self.scene_position(event.position())
        now = time.monotonic()
        pinch = self.pinch
        members = [] if self.draw_tool else (list(self.selection_group) or self.members(self.selected))
        if (not members or any(self.items[i].get("locked") for i in members)
                or not self.members_box(members).contains(QPointF(x, y))):
            # Only over the selected object; elsewhere a pinch zooms the slide.
            if pinch is not None and pinch.get("wheel"):
                self.pinch = None
            return False
        if (pinch is None or not pinch.get("wheel") or now - pinch.get("last", 0) > .6
                or sorted(pinch["members"]) != sorted(members)):
            self.pinch = None
            self.begin_pinch(event.position(), event.position() + QPointF(100, 0), members)
            self.pinch.update(scale=1.0, wheel=True)
            pinch = self.pinch
        steps = event.angleDelta().y() / 120 or event.pixelDelta().y() / 60
        pinch["scale"] *= 1.1 ** steps
        pinch["last"] = now
        self.apply_pinch(pinch["scale"])
        event.accept()
        return True
