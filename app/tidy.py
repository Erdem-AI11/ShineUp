"""Python frees windows and other objects that refer to each other in a round of its own, on whichever thread
happens to be running then. Qt's objects freed on a background thread (a vote, an update, a backup under way)
take the whole app down with them, so the rounds are made here: on the window's own thread, between two events."""
import gc
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

EVERY_MS = 1000
FULL_EVERY = 120                               # seconds between two rounds over everything


class Tidy(QTimer):
    def __init__(self, parent=None):
        super().__init__(parent)
        gc.disable()
        self.full = time.monotonic()
        self.setInterval(EVERY_MS)
        self.timeout.connect(self.tidy)
        self.start()

    def tidy(self):
        if QApplication.mouseButtons():         # not in the middle of a stroke
            return
        counts, limits = gc.get_count(), gc.get_threshold()
        if counts[2] > limits[2] and time.monotonic() - self.full >= FULL_EVERY:
            gc.collect()
            self.full = time.monotonic()
        elif counts[1] > limits[1]:
            gc.collect(1)
        elif counts[0] > limits[0]:
            gc.collect(0)
