"""The whiteboard's pages: what is written on each, how they look and where they are kept.

A page's ink is ordinary slide ink in slide units (960 × 540), so a board becomes slides as it is.
Every page is a small file of its own; only the one written on is saved again."""
import base64
import json
import time
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QLineF, QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QPen

WIDE, TALL = 960, 540
GROUNDS = {"white": "#ffffff", "black": "#17191c", "green": "#1f4a3c"}
LINES = ("", "squares", "lines")
# The same six places in both sets, so ink keeps its meaning when the ground turns dark.
INKS = {True: ("#111827", "#e5484d", "#f97316", "#16a34a", "#2563eb", "#9333ea"),
        False: ("#ffffff", "#ff7a7a", "#fde047", "#5ee08d", "#7ab8ff", "#d3a4ff")}
MARKS = ("#ffe028", "#ff8fd8", "#ffb347", "#7ff2b4", "#5ee6f0", "#c9b6ff")
SEEN = 80           # how much a highlighter covers, in percent; on a dark ground less, for it cannot darken
SEEN_DARK = 38


def is_light(ground):
    return ground == "white"


def dressed(item, ground):
    """The stroke in the colours of this ground."""
    light, number = is_light(ground), item.get("ink", 0) % 6
    if item.get("mark"):
        look = {"tool": "highlighter" if light else "pen", "color": MARKS[number], "opacity": SEEN if light else SEEN_DARK}
    else:
        look = {"tool": "pen", "color": INKS[light][number], "opacity": 100}
    return item if all(item.get(key) == value for key, value in look.items()) else {**item, **look}


def stroke(points, ink, mark, thickness, ground):
    """A finished line as slide ink."""
    xs, ys = [x for x, _ in points], [y for _, y in points]
    x, y = min(xs), min(ys)
    if max(max(xs) - x, max(ys) - y) < .3:
        points = points[:1]         # a dot: a line of no length would not be painted
    w, h = max(1.0, max(xs) - x), max(1.0, max(ys) - y)
    return dressed({"type": "stroke", "font": 36, "smooth": True, "x": x, "y": y, "w": w, "h": h, "thickness": thickness,
                    "points": [(round((px - x) / w, 5), round((py - y) / h, 5)) for px, py in points],
                    "ink": ink, "mark": mark}, ground)


def paint_ground(painter, area, ground, lines):
    """The board without its ink, inside the area (slide units)."""
    painter.fillRect(area, QColor(GROUNDS[ground]))
    if not lines:
        return
    painter.setPen(QPen(QColor("#d7dfea") if is_light(ground) else QColor(255, 255, 255, 26), 1))
    step = 30 if lines == "squares" else 36
    drawn = [QLineF(area.left(), row * step, area.right(), row * step)
             for row in range(int(area.top() // step), int(area.bottom() // step) + 2)]
    if lines == "squares":
        drawn += [QLineF(column * step, area.top(), column * step, area.bottom())
                  for column in range(int(area.left() // step), int(area.right() // step) + 2)]
    painter.drawLines(drawn)


class Page:
    def __init__(self, name, ground="white", lines="", items=None):
        self.name, self.ground, self.lines, self.items = name, ground, lines, items if items is not None else []
        self.undo, self.redo = [], []

    def state(self):
        return list(self.items), self.ground, self.lines

    def remember(self):
        self.undo.append(self.state())
        del self.undo[:-100]
        self.redo.clear()

    def step(self, back=True):
        source, other = (self.undo, self.redo) if back else (self.redo, self.undo)
        if not source:
            return False
        other.append(self.state())
        self.items, self.ground, self.lines = source.pop()
        return True

    def turn_ground(self, ground):
        self.ground = ground
        self.items = [dressed(item, ground) for item in self.items]


class Notebook:
    """The pages in the order they were begun. Pages left empty are not kept."""

    def __init__(self, folder):
        self.folder = Path(folder)
        try:
            names = sorted(path.stem for path in self.folder.glob("*.json"))
        except OSError:
            names = []
        self.names, self.read = names, {}
        self.at = 0
        last = self.page(len(names) - 1) if names else None
        self.add(last)

    def __len__(self):
        return len(self.names)

    @property
    def now(self):
        return self.page(self.at)

    def page(self, number):
        name = self.names[number]
        if name not in self.read:
            try:
                kept = json.loads((self.folder / f"{name}.json").read_text(encoding="utf-8"))
                items = [item for item in kept["items"] if item.get("type") == "stroke" and item.get("points")]
                self.read[name] = Page(name, kept["ground"] if kept.get("ground") in GROUNDS else "white",
                                       kept["lines"] if kept.get("lines") in LINES else "", items)
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                self.read[name] = Page(name)
                self.read[name].broken = True       # never written over unless something is drawn on it
        return self.read[name]

    def add(self, like=None):
        """An empty page at the end, on the same ground as the one before."""
        name = f"{int(time.time() * 1000):014d}"
        while self.names and name <= self.names[-1]:
            name = f"{int(self.names[-1]) + 1:014d}" if self.names[-1].isdigit() else self.names[-1] + "0"
        self.names.append(name)
        self.read[name] = Page(name, *((like.ground, like.lines) if like is not None else ()))
        self.at = len(self.names) - 1

    def save(self):
        """Writes the page shown now; an empty one has no file."""
        page = self.now
        path = self.folder / f"{page.name}.json"
        if not page.items:
            if not getattr(page, "broken", False):
                path.unlink(missing_ok=True)
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        part.write_text(json.dumps({"ground": page.ground, "lines": page.lines, "items": page.items}, separators=(",", ":")),
                        encoding="utf-8")
        part.replace(path)


def as_slide(page):
    """The page as a slide of the editor."""
    items = []
    bounds = QRectF(0, 0, WIDE, TALL)
    for item in page.items:
        bounds = bounds.united(QRectF(item["x"], item["y"], item["w"], item["h"]))
    # A screen that is not 16:9 leaves room beside the slide; what was written there is brought in.
    size = min(1.0, WIDE / bounds.width(), TALL / bounds.height())
    left, top = (WIDE - bounds.width() * size) / 2, (TALL - bounds.height() * size) / 2
    for item in page.items:
        made = {key: value for key, value in item.items() if key not in ("ink", "mark")}
        if size < 1:
            made.update(x=left + (item["x"] - bounds.x()) * size, y=top + (item["y"] - bounds.y()) * size,
                        w=item["w"] * size, h=item["h"] * size, thickness=item["thickness"] * size)
        items.append({**made, "color": QColor(item["color"])})
    picture = ""
    if page.lines:
        image = QImage(WIDE * 2, TALL * 2, QImage.Format.Format_RGB32)
        painter = QPainter(image)
        painter.scale(2, 2)
        paint_ground(painter, QRectF(0, 0, WIDE, TALL), page.ground, page.lines)
        painter.end()
        store = QBuffer()
        store.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(store, "PNG")
        picture = base64.b64encode(bytes(store.data())).decode("ascii")
    return {"background": QColor(GROUNDS[page.ground]), "background_image": picture, "items": items,
            "transition": "fade", "skipped": False}
