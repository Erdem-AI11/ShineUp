"""The laser dot a phone moves: the phone remote sends places on the slide, a few at a time; here the dot goes along
them evenly, so that ten messages a second look like a hand's own movement. The dot itself is the toolbox's laser."""
import time

from PySide6.QtCore import QObject, QPointF, QTimer

GONE = 4.0          # seconds without a word from the phone: the dot goes out
SPARE = 25          # milliseconds a message may be late without the dot waiting for it


class PhoneLaser(QObject):
    def __init__(self, parent, make):
        """make(): the layers over the slide on every screen, a PresenterTools that takes no pointer."""
        super().__init__(parent)
        self.make, self.tools = make, None
        self.way, self.lead, self.every, self.heard = [], None, 100, 0.0
        self.clock = QTimer(self)
        self.clock.setInterval(15)
        self.clock.timeout.connect(self.step)

    def shown(self):
        return self.tools is not None and self.tools.is_open()

    def message(self, message):
        """One message of the phone: {"way": [[its clock in ms, x, y in ten thousandths], ...], "every": ms} or {"off": True}."""
        if message.get("off"):
            self.stop()
            return
        try:
            way = [(float(t), min(1.0, max(0.0, float(x) / 10000)), min(1.0, max(0.0, float(y) / 10000)))
                   for t, x, y in message["way"][:24]]
            every = min(500.0, max(10.0, float(message.get("every", 100))))
        except (KeyError, TypeError, ValueError, OverflowError):
            return
        if not way or any(value != value for spot in way for value in spot):
            return
        now = time.monotonic() * 1000
        if self.way and way[0][0] < self.way[-1][0]:            # the phone's page was opened anew: its clock too
            self.way, self.lead = [], None
        self.every, self.heard = every, now
        # How far this computer's clock is ahead of the phone's, by the message that came fastest; it may slowly grow.
        lead = now - way[-1][0]
        self.lead = lead if self.lead is None or lead < self.lead else self.lead + min(1.0, (lead - self.lead) * .02)
        self.way += way
        if not self.shown():
            self.tools = self.make()
            self.tools.state.set_tool("laser")
        if not self.clock.isActive():
            self.clock.start()
            self.step()

    def step(self):
        now = time.monotonic() * 1000
        if not self.shown() or now - self.heard > GONE * 1000:
            self.stop()
            return
        at = now - self.lead - self.every - SPARE               # so late that the way there is known already
        while len(self.way) > 1 and self.way[1][0] <= at:
            self.way.pop(0)
        first = self.way[0]
        spot = QPointF(first[1], first[2])
        if len(self.way) > 1 and at > first[0]:
            after = self.way[1]
            share = (at - first[0]) / max(1.0, after[0] - first[0])
            spot += (QPointF(after[1], after[2]) - spot) * share
        state = self.tools.state
        if state.pointer is None or (state.pointer - spot).manhattanLength() > .0002:
            state.point(spot)

    def stop(self):
        self.clock.stop()
        self.way, self.lead = [], None
        tools, self.tools = self.tools, None
        if tools is not None and tools.is_open():
            tools.close()
