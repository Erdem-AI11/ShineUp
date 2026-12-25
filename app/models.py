"""3D models on slides.

On a slide a model is a picture (`poster`) with a `model` beside it: the file, from which side it is seen and
whether it turns in the show. A computer that cannot draw 3D, an older Shine Up, PowerPoint and the phone
show the picture; one that can draws the model itself, sharp at any size, and lets it be turned by hand."""
import base64
import ctypes
import hashlib
import importlib.util
import time
from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QObject, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication

SUFFIXES = {".glb", ".gltf", ".obj", ".stl"}
VIEWS = (("From the front", 0, 0), ("From behind", 180, 0), ("From the left", 90, 0), ("From the right", -90, 0),
         ("From above", 0, 90), ("From a corner", -35, 22))
START = VIEWS[-1][1:]
SPEED = 24              # degrees a second, in the show
POSTER = 1280           # the longer side of the picture kept in the presentation
MEMORY = 3.5            # GB a computer needs
SLOWEST = 40            # ms the trial picture may take: 25 pictures a second
QUICK = 14              # and what counts as a strong computer


class Power:
    """What this computer can do. reason: '', 'card', 'memory' or 'slow'."""

    def __init__(self, reason="", strong=False, took=0.0, card=""):
        self.reason, self.strong, self.took, self.card = reason, strong, took, card
        self.triangles = 3_000_000 if strong else 600_000
        self.sharpest = 2048 if strong else 1024        # of a model's own pictures
        self.side = 2160 if strong else 1080            # of what is drawn

    def __bool__(self):
        return not self.reason


def memory():
    """GB of memory in this computer."""
    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong) for name in ("total", "free", "pages", "free_pages", "space", "free_space", "more")]
    status = Status(length=ctypes.sizeof(Status))
    try:
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    except (AttributeError, OSError):
        return 0
    return status.total / 2 ** 30


def ball():
    """The trial model: 100 000 triangles, about what a detailed model has."""
    import numpy as np
    from app.model_file import Material, Part, fitted
    n = 158
    u, v = np.meshgrid(np.linspace(0, 1, 2 * n + 1), np.linspace(0, 1, n + 1))
    a, b = u * 2 * np.pi, v * np.pi
    places = np.stack([-np.cos(a) * np.sin(b), np.cos(b), np.sin(a) * np.sin(b)], -1).reshape(-1, 3)
    i = (np.arange(n * (2 * n + 1)).reshape(n, -1)[:, :-1]).ravel()
    w = 2 * n + 1
    order = np.stack([i, i + w, i + 1, i + 1, i + w, i + w + 1], 1).ravel().astype(np.uint32)
    vertices = np.concatenate([places, places, np.zeros((len(places), 2)), np.ones((len(places), 3))], 1).astype(np.float32)
    return fitted([Part(Material(), vertices, order)], [])


class Reader(QThread):
    def __init__(self, path, parent):
        super().__init__(parent)
        self.path, self.model, self.error = path, None, None

    def run(self):
        from app.model_file import read
        try:
            self.model = read(self.path)
        except Exception as error:
            self.error = error


class Models(QObject):
    """Every model in use, on the graphics card. Lives on the interface's thread."""
    ready = Signal()                # a model that was being read can be drawn now

    def __init__(self):
        super().__init__(QApplication.instance())
        self.painter = self._power = None
        self.loaded, self.reading, self.refused = OrderedDict(), {}, set()
        self.pictures = OrderedDict()
        self.falls = 0
        QApplication.instance().aboutToQuit.connect(self.close)

    def close(self):
        for reader in self.reading.values():
            reader.finished.disconnect()
            reader.wait(5000)
        self.reading.clear()
        self.pictures.clear()
        for one in self.loaded.values():
            one.free()
        self.loaded.clear()
        if self.painter is not None:
            self.painter.close()
        self.painter, self._power = None, Power("card")

    def power(self):
        """Measured once, when a model is first needed: a card of its own, enough memory, fast enough."""
        if self._power is None:
            self._power = self.measure()
        return self._power

    def measure(self):
        if importlib.util.find_spec("numpy") is None:
            return Power("card")
        if memory() < MEMORY:
            return Power("memory")
        from app import model_paint
        try:
            self.painter = model_paint.Painter()
            card = self.painter.card
            if self.painter.imitated or self.painter.largest < 4096:
                self.painter = None
                return Power("card", card=card)
            trial = model_paint.Loaded(self.painter, ball())
            size, took = QSize(1280, 720), []
            for turn in range(6):
                began = time.perf_counter()
                model_paint.draw(self.painter, trial, size, yaw=turn * 20)
                took.append((time.perf_counter() - began) * 1000)
            trial.free()
        except Exception:
            self.painter = None
            return Power("card")
        typical = sorted(took[1:])[2]
        if typical > SLOWEST:
            self.painter = None
            return Power("slow", took=typical, card=card)
        return Power(strong=typical <= QUICK, took=typical, card=card)

    def usable(self):
        return QThread.currentThread() is self.thread() and bool(self.power())

    def take(self, path, model):
        """A model just read from its file."""
        from app.model_paint import Loaded
        path = str(path)
        if path in self.loaded:
            self.loaded.pop(path).free()
        self.loaded[path] = Loaded(self.painter, model, self.power().sharpest)
        while len(self.loaded) > 1 and (len(self.loaded) > 8 or sum(one.bytes for one in self.loaded.values()) > 700 << 20):
            self.loaded.popitem(last=False)[1].free()

    def find(self, path):
        """The model when it is ready; otherwise it is fetched, and `ready` tells when it came."""
        path = str(path)
        if path in self.loaded:
            self.loaded.move_to_end(path)
            return self.loaded[path]
        if path in self.refused or path in self.reading:
            return None
        if not Path(path).is_file():
            return None
        reader = self.reading[path] = Reader(path, self)
        reader.finished.connect(lambda: self.arrived(path))
        reader.start(QThread.Priority.LowPriority)
        return None

    def arrived(self, path):
        reader = self.reading.pop(path, None)
        if reader is None:
            return
        model = reader.model
        reader.deleteLater()
        try:
            if model is None or model.triangles > self.power().triangles or not self.power():
                self.refused.add(path)
                return
            self.take(path, model)
        except Exception:
            self.fallen()
            return
        self.ready.emit()

    def fallen(self):
        """The graphics card went away (a driver update, sleep, no memory left): once more from the start, then
        never again in this run; the slides show their pictures."""
        self.falls += 1
        self.loaded.clear()
        self.pictures.clear()
        self.painter = None
        self._power = None if self.falls < 3 else Power("card")
        if self.falls < 3:
            QTimer.singleShot(500, self.ready.emit)

    def draw(self, item, size, yaw=0.0, pitch=0.0):
        """The model of a slide's object in this many pixels, or None. yaw and pitch come on top of its own."""
        about = item["model"]
        if not self.usable():
            return None
        one = self.find(about["path"])
        if one is None:
            return None
        most = self.power().side
        if max(size.width(), size.height()) > most:
            size = size.scaled(most, most, Qt.AspectRatioMode.KeepAspectRatio)
        size = QSize(max(8, size.width()), max(8, size.height()))
        pose = (round(about.get("yaw", 0) + yaw, 2), round(about.get("pitch", 0) + pitch, 2), about.get("zoom", 100) / 100)
        key = (about["path"], size.width(), size.height(), *pose)
        if key in self.pictures:
            self.pictures.move_to_end(key)
            return self.pictures[key]
        from app.model_paint import draw
        try:
            image = draw(self.painter, one, size, pose[0], pose[1], zoom=pose[2])
        except Exception:
            self.fallen()
            return None
        picture = self.pictures[key] = QPixmap.fromImage(image)
        while len(self.pictures) > 6:
            self.pictures.popitem(last=False)
        return picture


_models = None


def models():
    global _models
    if _models is None:
        _models = Models()
    return _models


def new_item(path, name, width, height):
    side = round(min(width, height) * .66)
    item = {"type": "image", "path": "model", "x": (width - side) // 2, "y": (height - side) // 2, "w": side, "h": side, "font": 36,
            "color": QColor("#FFFFFF"), "opacity": 100,
            "model": {"path": str(path), "name": name, "yaw": START[0], "pitch": START[1], "zoom": 100, "spin": False}}
    settle(item)
    return item


def look(item):
    """What the kept picture has to show: the side it is seen from and the shape of its box."""
    about = item["model"]
    return [about.get("yaw", 0), about.get("pitch", 0), about.get("zoom", 100), round(item["w"] / max(1, item["h"]), 2)]


def settle(item):
    """Bring the kept picture up to date with how the model is seen now. False when it could not be."""
    about = item["model"]
    if about.get("drawn") == look(item) and item.get("poster"):
        return True
    wide, high = max(1, item["w"]), max(1, item["h"])
    scale = min(POSTER, models().power().side) / max(wide, high)
    picture = models().draw(item, QSize(round(wide * scale), round(high * scale)))
    if picture is None:
        return False
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    picture.toImage().save(buffer, "PNG", 60)
    data = bytes(buffer.data())
    item["poster"] = base64.b64encode(data).decode("ascii")
    item["path"] = "model-" + hashlib.sha256(data).hexdigest()[:16]
    item["model"] = {**about, "drawn": look(item)}
    return True


def change(item, **values):
    """Another side, size or habit. The undo history keeps the old `model`, so it is replaced, not altered."""
    item["model"] = {**item["model"], **values}


def turned(yaw, pitch, across, down):
    """How a model is seen after a hand moved this far over it, in screen pixels."""
    return round((yaw + across * .5 + 180) % 360 - 180, 1), round(max(-90, min(90, pitch + down * .5)), 1)


class Turning:
    """The models on the slide being shown: which turn by themselves, and which a hand turned."""

    def __init__(self, changed):
        self.moved, self.began, self.held = {}, {}, None
        self.changed = changed
        self.clock = QTimer()
        self.clock.setInterval(33)
        self.clock.timeout.connect(changed)

    def sync(self, items, alive):
        here = {id(item): item for item in items if item.get("model") and not item.get("hidden")}
        for old in set(self.moved) - set(here):
            del self.moved[old], self.began[old]
        for key in here:
            self.moved.setdefault(key, [0.0, 0.0])
            self.began.setdefault(key, time.monotonic())
        self.held = self.held if self.held in here else None
        spins = alive and any(item["model"].get("spin") for item in here.values()) and bool(models().power())
        if spins != self.clock.isActive():
            self.clock.start() if spins else self.clock.stop()

    def pose(self, item):
        """What comes on top of the item's own yaw and pitch now."""
        yaw, pitch = self.moved.get(id(item), (0.0, 0.0))
        if self.clock.isActive() and item["model"].get("spin") and self.held != id(item):
            yaw += (time.monotonic() - self.began[id(item)]) * SPEED % 360
        return yaw, pitch

    def grab(self, item):
        yaw, pitch = self.pose(item)
        self.moved[id(item)] = [yaw, pitch]
        self.held = id(item)

    def pull(self, item, across, down):
        yaw, pitch = self.moved[id(item)]
        own = item["model"].get("pitch", 0)
        self.moved[id(item)] = [yaw + across * .5, max(-90 - own, min(90 - own, pitch + down * .5))]
        self.changed()

    def drop(self, item):
        self.began[id(item)] = time.monotonic()
        self.held = None
