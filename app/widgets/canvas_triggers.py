"""Animations that play when an object of the slide is clicked in the show (app/entrances.py, "object").

Each object that is clicked has steps of its own: a click plays the next one, and after the last they begin anew,
as in PowerPoint. They run beside the slide's own sequence, so "next" never waits for them."""
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen

FRAME_MS = 16


class TriggerMixin:
    def init_triggers(self):
        self.trigger_plan, self.trigger_steps = {}, {}      # see app.entrances.trigger_plan
        self.triggered = {}                                 # uid -> [steps played, when the last began or None once it is over]
        self.trigger_timer = QTimer(self)
        self.trigger_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.trigger_timer.setInterval(FRAME_MS)
        self.trigger_timer.timeout.connect(self.trigger_tick)
        self.trigger_shown = None                           # the editor: the object the chosen animation waits for
        self.trigger_pick = None                            # the editor asks for one: {"choices", "done", "over"}

    def plan_triggers(self):
        from app.entrances import trigger_plan
        self.trigger_plan, self.trigger_steps = trigger_plan(self.items)

    def forget_triggers(self):
        self.trigger_timer.stop()
        self.trigger_plan, self.trigger_steps, self.triggered = {}, {}, {}

    def triggers_running(self):
        return self.trigger_timer.isActive()

    def trigger_tick(self):
        now = time.monotonic()
        for uid, state in self.triggered.items():
            if state[1] is not None and (now - state[1]) * 1000 >= self.trigger_steps[uid][state[0] - 1]:
                state[1] = None
        if all(state[1] is None for state in self.triggered.values()):
            self.trigger_timer.stop()                       # the last picture, at full sharpness
        self.triggerFrame.emit()

    def trigger_progress(self, key):
        """How far something that waits for a click on an object has played, 0..1; None when it does not wait for one."""
        entry = self.trigger_plan.get(key) if self.entry_step is not None and self.shape_target is None else None
        if entry is None:
            return None
        uid, step, start, duration = entry
        played, began = self.triggered.get(uid, (0, None))
        if step != played - 1:
            return 1.0 if step < played else 0.0
        return 1.0 if began is None else max(0.0, min(1.0, ((time.monotonic() - began) * 1000 - start) / duration))

    def trigger_at(self, x, y):
        """The uid of the object seen under a slide point that starts something, or None.

        A label lying within it counts as a part of it, and so does everything grouped with it; anything else over
        it covers it."""
        if not self.trigger_steps or self.entry_step is None:
            return None
        from app.entrances import by_uid
        from app.show_move import standing
        from app.slide_links import item_hit
        here = by_uid(self.items)
        starts = {id(here[uid]): uid for uid in self.trigger_steps if uid in here}
        groups = {here[uid]["group"]: uid for uid in self.trigger_steps if uid in here and here[uid].get("group")}
        over = []
        for _number, item in reversed(self.layered()):
            place = standing(self, item)
            if place is None or not item_hit(item, x - place[0], y - place[1]):
                continue
            box = QRectF(item["x"], item["y"], item["w"], item["h"]).normalized().translated(*place)
            uid = starts.get(id(item)) or groups.get(item.get("group"))
            if uid is None:
                over.append(box)
            elif all(box.adjusted(-4, -4, 4, 4).contains(one) for one in over):
                return uid
            else:
                return None
        return None

    def trigger_waits(self, uid):
        """Whether it still has a step that was not played."""
        return self.triggered.get(uid, (0, None))[0] < len(self.trigger_steps[uid])

    def play_trigger(self, uid, moving=True):
        """The next step of the object that was clicked. While its last one still runs, a hasty second click does nothing."""
        steps, (played, began) = self.trigger_steps[uid], self.triggered.get(uid, (0, None))
        if played >= len(steps):
            if began is not None:
                return
            played = 0
        if moving and self.get_ready is not None:
            self.get_ready()
        self.triggered[uid] = [played + 1, time.monotonic() if moving else None]
        if moving:
            self.trigger_timer.start()
        self.triggerFrame.emit()

    # ----- the editor: which object it is ----------------------------------------------------------------------------
    def pick_trigger(self, choices, done):
        """The next click on one of these objects chooses it; Esc or a right click gives up."""
        self.finish_inline_edit()
        self.draw_tool = None
        self.trigger_pick = {"choices": choices, "done": done, "over": None}
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocus()
        self.update()

    def end_trigger_pick(self, item=None):
        pick, self.trigger_pick = self.trigger_pick, None
        self.unsetCursor()
        self.update()
        if pick is not None and item is not None:
            pick["done"](item)

    def trigger_pick_at(self, point):
        from app.slide_links import item_hit
        choices = self.trigger_pick["choices"]
        x, y = self.scene_position(point)
        for item in reversed(self.items):
            if not item.get("hidden") and item_hit(item, x, y):
                return next((one for one in choices if one is item), None)
        return None

    def trigger_pick_press(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self.end_trigger_pick()
        elif event.button() == Qt.MouseButton.LeftButton:
            item = self.trigger_pick_at(event.position())
            if item is not None:
                self.end_trigger_pick(item)

    def trigger_pick_move(self, event):
        over = self.trigger_pick_at(event.position())
        if over is not self.trigger_pick["over"]:
            self.trigger_pick["over"] = over
            self.update()

    def paint_trigger_mark(self, painter):
        """A dashed frame round the object that starts the chosen animation, with a mouse at its corner."""
        pick = self.trigger_pick
        item = pick["over"] if pick is not None else self.trigger_shown
        if self.entry_step is not None or self.shape_animation.state() == self.shape_animation.State.Running:
            return
        if item is not None and any(one is item for one in self.items):
            from app.graphics import item_turn
            unit, accent = self.handle_unit(), QColor("#ea3d14")
            box = QRectF(item["x"], item["y"], item["w"], item["h"]).normalized().adjusted(-5 * unit, -5 * unit, 5 * unit, 5 * unit)
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            turn = item_turn(item)
            if turn is not None:
                painter.setTransform(turn, True)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 200), 3.6 * unit))
            painter.drawRect(box)
            pen = QPen(accent, 1.6 * unit)
            pen.setDashPattern([4, 3])
            painter.setPen(pen)
            painter.drawRect(box)
            at = QPointF(max(box.left(), 11 * unit), max(box.top(), 11 * unit))
            painter.setPen(QPen(QColor("#ffffff"), 1.4 * unit))
            painter.setBrush(accent)
            painter.drawEllipse(at, 10 * unit, 10 * unit)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(at.x() - 3.6 * unit, at.y() - 5.4 * unit, 7.2 * unit, 10.8 * unit), 3.6 * unit, 3.6 * unit)
            painter.drawLine(QPointF(at.x(), at.y() - 5.4 * unit), QPointF(at.x(), at.y() - 1.6 * unit))
            painter.restore()
        if pick is not None:
            from app.core import msg
            painter.save()
            painter.resetTransform()
            self.draw_badge(painter, str(msg("Click the object that starts it · Esc to cancel")), QPointF(-6, -4))
            painter.restore()
