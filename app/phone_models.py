"""The 3D models of the slide on the phone: where they stand on its small picture, and a finger there turning them.

The phone sends how far its finger has come since it touched, in degrees, not each little move: a message that is lost or
late changes nothing. Between two messages the model goes on towards the last word evenly."""
import math
import time

from PySide6.QtCore import QObject, Qt, QTimer

SILENT = 3.0                # seconds without a word: the finger is gone
SOFT = {True: 14, False: 45}        # milliseconds the model takes for most of a step; more over the internet
A_PIXEL = 2                 # app.models.Turning takes pixels, half a degree each


class PhoneModels(QObject):
    def __init__(self, parent, canvas, seen, done):
        """canvas(): the canvas of the show. seen(): whether its slide can be seen now. done(): draw it once more, at full sharpness."""
        super().__init__(parent)
        self.canvas, self.seen, self.done = canvas, seen, done
        self.item = self.turn = None
        self.want, self.at, self.over = (0.0, 0.0), (0.0, 0.0), False
        self.soft, self.heard, self.last = 14, 0.0, 0.0
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.TimerType.PreciseTimer)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.step)

    def standing(self):
        """The models a hand may turn now, with their places: [(number on the slide, item, x, y)]."""
        canvas = self.canvas()
        turning = canvas.motion.turning
        if turning is None or not turning.moved or not self.seen():
            return []
        from app.models import models
        from app.show_move import standing
        found = []
        for number, item in enumerate(canvas.items):
            if item.get("model") and id(item) in turning.moved and str(item["model"]["path"]) in models().loaded:
                place = standing(canvas, item)
                if place is not None:
                    found.append((number, item, item["x"] + place[0], item["y"] + place[1]))
        return found

    def places(self):
        """For the phone: [[number, left, top, right, bottom], ...] in ten thousandths of the slide."""
        canvas, places = self.canvas(), []
        for number, item, x, y in self.standing():
            box = [max(0, min(10000, round(value * 10000 / size))) for value, size in (
                (x, canvas.slide_w), (y, canvas.slide_h), (x + item["w"], canvas.slide_w), (y + item["h"], canvas.slide_h))]
            if box[2] > box[0] and box[3] > box[1]:
                places.append([number, *box])
        return places

    def message(self, message):
        """{"turn": number of the touch, "model": its number on the slide, "x", "y": degrees since the touch, "end": the finger is up}"""
        try:
            turn, number = int(message["turn"]), int(message["model"])
            want = float(message.get("x", 0)), float(message.get("y", 0))
        except (KeyError, TypeError, ValueError, OverflowError):
            return
        if not all(abs(value) < 100_000 for value in want):         # also not a number, or endless
            return
        if turn != self.turn:
            if message.get("end"):
                return                                  # the end of a touch that is over already, or never came
            item = next((item for here, item, _x, _y in self.standing() if here == number), None)
            self.let_go()
            if item is None:
                return
            self.turn, self.item, self.at, self.over = turn, item, (0.0, 0.0), False
            self.canvas().motion.turning.grab(item)
            self.last = time.monotonic()
            self.clock.start()
        elif self.item is None or self.over:
            return
        self.want, self.heard = want, time.monotonic()
        self.soft = SOFT[bool(message.get("direct"))]
        self.over = bool(message.get("end"))

    def step(self):
        now = time.monotonic()
        canvas = self.canvas()
        if self.item is None or canvas.motion.turning is None or not any(self.item is one for one in canvas.items):
            self.item = None                            # another slide came up
            self.clock.stop()
            return
        share = 1 - math.exp(-(now - self.last) * 1000 / self.soft)
        self.last = now
        left = [want - at for want, at in zip(self.want, self.at)]
        near = max(map(abs, left)) < .1
        if any(left):
            going = left if near else [value * share for value in left]
            self.at = tuple(at + go for at, go in zip(self.at, going))
            canvas.motion.turning.pull(self.item, going[0] * A_PIXEL, going[1] * A_PIXEL)
        if self.over and near or now - self.heard > SILENT:
            self.let_go()

    def let_go(self):
        self.clock.stop()
        item, self.item = self.item, None
        canvas = self.canvas()
        if item is not None and canvas.motion.turning is not None and any(item is one for one in canvas.items):
            canvas.motion.turning.drop(item)
            self.done()
