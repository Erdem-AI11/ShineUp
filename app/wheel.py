"""The name wheel: the object on a slide, its drawing, and the spinning of it in a show.

    {"type": "wheel", "x", "y", "w", "h", "names": ["Ada", ...], "colors": ["#...", ...],
     "remove": True,                 # a chosen name leaves the wheel until all have had their turn
     "sound": True, "font_family": "Segoe UI", "color": QColor, "opacity": 100,
     "text": the names, one per line (what a Shine Up without the wheel shows)}
The name is drawn by chance first and the turn is made to end there, so every name is as likely as another.
"""
import math
import random
import time

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from app.countdown import chime_wav, over
from app.font_fallback import qfont

MOST_NAMES, LONGEST_NAME = 100, 40
SECONDS, TURNS = 4.6, 6
COLORS = ("#EA3D14", "#2F80C8", "#F2A93B", "#2E9E6B", "#8A5CC9", "#D9578A")
_discs = {}                         # the last few wheels as pictures: turning one is only turning a picture


def clean_names(names):
    """One name a line; words copied from a table's cells side by side are one name."""
    if isinstance(names, str):
        names = names.replace("\r", "\n").split("\n")
    made = [" ".join(str(name).split())[:LONGEST_NAME] for name in names or []]
    return [name for name in made if name][:MOST_NAMES]


def new_wheel(names, x, y, side, colors=None, family="Segoe UI"):
    item = {"type": "wheel", "x": round(x), "y": round(y), "w": round(side), "h": round(side), "colors": list(colors or COLORS),
            "remove": True, "sound": True, "font_family": family, "font": 14, "color": QColor("#1f2328"), "opacity": 100}
    put_names(item, names)
    return item


def put_names(item, names):
    item["names"] = clean_names(names)
    item["text"] = "\n".join(item["names"])


def slice_color(colors, number, count):
    """The colours in turn; the last slice never has the colour of the first beside it."""
    if number and number == count - 1 and number % len(colors) == 0 and len(colors) > 2:
        return colors[1]
    return colors[number % len(colors)]


# ----- drawing ---------------------------------------------------------------------------------
def _draw_disc(painter, names, colors, family, radius):
    """The wheel about the origin, the first name's slice beginning on the right and going round clockwise."""
    count = max(1, len(names))
    step = 360 / count
    circle = QRectF(-radius, -radius, radius * 2, radius * 2)
    painter.setPen(Qt.PenStyle.NoPen)
    for n in range(count):
        painter.setBrush(QColor(slice_color(colors, n, count)))
        painter.drawEllipse(circle) if count == 1 else painter.drawPie(circle, round(-n * step * 16), round(-step * 16))
    if 1 < count <= 60:
        painter.setPen(QPen(QColor(255, 255, 255, 150), max(.6, radius * .006)))
        for n in range(count):
            turn = math.radians(n * step)
            painter.drawLine(QPointF(0, 0), QPointF(radius * math.cos(turn), radius * math.sin(turn)))
    # The rim looks the same however it is turned, so it is part of the picture and costs nothing on each step.
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor("#ffffff"), radius * .035))
    painter.drawEllipse(QPointF(0, 0), radius * .985, radius * .985)
    painter.setPen(QPen(QColor(0, 0, 0, 40), max(.5, radius * .006)))
    painter.drawEllipse(QPointF(0, 0), radius, radius)
    # The names end short of the pointer. One size for all, so that the longest still has room where the slices are
    # narrow near the middle; a very long one is cut instead of making all the others tiny.
    outer, inner = radius * .84, radius * .24
    narrow = 2 * math.pi / count * .85              # how high a slice is, for each unit away from the middle
    most = min(radius * .15, narrow * radius * .62)
    font = qfont(family)
    font.setBold(True)
    font.setPixelSize(100)
    long = max((QFontMetricsF(font).horizontalAdvance(name) for name in names), default=100) / 100
    size = max(most * .55, min(most, narrow * outer / (1 + narrow * long), (outer - inner) / long))
    font.setPixelSize(max(1, round(size)))
    metrics = QFontMetricsF(font)
    room = min(outer - inner, max(size * 2, outer - size / narrow)) + 1
    painter.setFont(font)
    for n, name in enumerate(names):
        painter.save()
        painter.rotate((n + .5) * step if count > 1 else 0)
        painter.setPen(over(QColor(slice_color(colors, n, count))))
        words = metrics.elidedText(name, Qt.TextElideMode.ElideRight, room)
        painter.drawText(QPointF(outer - metrics.horizontalAdvance(words), (metrics.ascent() - metrics.descent()) / 2), words)
        painter.restore()


def _disc(names, colors, family, across):
    """The turning part as a picture `across` pixels wide; made once for each wheel and size."""
    key = tuple(names), tuple(colors), family, across
    found = _discs.pop(key, None)
    if found is None:
        found = QPixmap(across, across)
        found.fill(Qt.GlobalColor.transparent)
        painter = QPainter(found)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        painter.translate(across / 2, across / 2)
        _draw_disc(painter, names, colors, family, across / 2 * .99)
        painter.end()
        while len(_discs) >= 3:
            _discs.pop(next(iter(_discs)))
    _discs[key] = found
    return found


def layout(rect):
    """(centre, radius) of the wheel in its box; the pointer stands on the right."""
    side = min(rect.width() / 1.06, rect.height())
    return QPointF(rect.center().x() - side * .03, rect.center().y()), side / 2 * .985


def paint_wheel(painter, item, rect, view=None):
    """`view`: the show's {"names", "angle", "winner", "moving"}; without it the wheel stands still with every name."""
    view = view or {}
    names = view.get("names") if view.get("names") is not None else clean_names(item.get("names"))
    colors = [c for c in item.get("colors") or [] if QColor(str(c)).isValid()] or list(COLORS)
    family = item.get("font_family") or "Segoe UI"
    middle, radius = layout(rect)
    if radius < 4:
        return
    painter.save()
    painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    scale = math.hypot(painter.transform().m11(), painter.transform().m12()) * painter.device().devicePixelRatioF()
    vector = painter.paintEngine() is not None and painter.paintEngine().type().name in ("Pdf", "Picture", "SVG")
    painter.translate(middle)
    painter.save()
    painter.rotate(view.get("angle", 0))
    if vector:
        _draw_disc(painter, names, colors, family, radius)
    else:
        half = radius / .99
        across = max(16, min(2400, 2 * math.ceil(half * scale)))
        painter.drawPixmap(QRectF(-half, -half, half * 2, half * 2), _disc(names, colors, family, across), QRectF(0, 0, across, across))
    painter.restore()
    # The pointer and the middle stay still.
    painter.setPen(QPen(QColor("#ffffff"), radius * .02, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(QColor("#1f2328"))
    painter.drawPolygon(QPolygonF([QPointF(radius * .87, 0), QPointF(radius * 1.075, -radius * .085), QPointF(radius * 1.075, radius * .085)]))
    winner = view.get("winner")
    if winner and not view.get("moving"):
        _draw_winner(painter, winner, family, radius)
    else:
        painter.setPen(QPen(QColor(0, 0, 0, 40), max(.5, radius * .006)))
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QPointF(0, 0), radius * .19, radius * .19)
        if not view.get("moving"):
            sign = QPainterPath(QPointF(-radius * .055, -radius * .085))
            sign.lineTo(radius * .095, 0)
            sign.lineTo(-radius * .055, radius * .085)
            sign.closeSubpath()
            painter.setPen(QPen(QColor("#1f2328"), radius * .02, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(QColor("#1f2328"))
            painter.drawPath(sign)
    painter.restore()


def _draw_winner(painter, name, family, radius):
    """The chosen name on a white card across the wheel, as large as it fits, on two lines if it must."""
    size, wide = radius * .34, radius * 1.62
    font = qfont(family)
    font.setBold(True)
    while True:
        font.setPixelSize(max(1, round(size)))
        metrics = QFontMetricsF(font)
        lines = [name]
        if metrics.horizontalAdvance(name) > wide and " " in name:
            words = name.split(" ")
            lines = min(([" ".join(words[:n]), " ".join(words[n:])] for n in range(1, len(words))),
                        key=lambda pair: max(metrics.horizontalAdvance(line) for line in pair))
        needed = max(metrics.horizontalAdvance(line) for line in lines)
        if needed <= wide or size < radius * .06:
            break
        size *= .92
    tall = metrics.height() * len(lines)
    box = QRectF(0, 0, max(needed + radius * .2, radius * .7), tall + radius * .12)
    box.moveCenter(QPointF(0, 0))
    painter.setPen(QPen(QColor(0, 0, 0, 40), max(.5, radius * .006)))
    painter.setBrush(QColor("#ffffff"))
    painter.drawRoundedRect(box, radius * .05, radius * .05)
    painter.setFont(font)
    painter.setPen(QColor("#1f2328"))
    for n, line in enumerate(lines):
        painter.drawText(QRectF(box.left(), -tall / 2 + n * metrics.height(), box.width(), metrics.height()), Qt.AlignmentFlag.AlignCenter, line)


# ----- spinning --------------------------------------------------------------------------------
class Spin:
    """One wheel's state: who is still on it, how it stands, who was chosen."""

    def __init__(self, item, now=time.monotonic, chance=None):
        self.now, self.chance = now, chance or random.SystemRandom()
        self.names = clean_names(item.get("names"))
        self.remove, self.sound = bool(item.get("remove", True)), bool(item.get("sound", True))
        self.reset()

    def reset(self):
        self.left = list(self.names)
        self.angle, self.winner, self.place, self.began = 0.0, None, None, None

    def moving(self):
        return self.began is not None

    def spin(self):
        if self.moving() or not self.names:
            return False
        if self.remove and self.place is not None:
            self.left.pop(self.place)
            if not self.left:
                self.left = list(self.names)        # all have had their turn: a new round
        self.winner, self.place = None, self.chance.randrange(len(self.left))
        step = 360 / len(self.left)
        # Where in the slice it stops is chance too, but never so near a line that it looks undecided.
        rest = -(self.place + .5 + self.chance.uniform(-.36, .36)) * step % 360
        self.start = self.angle % 360
        self.way = (rest - self.start) % 360 + 360 * TURNS
        self.began = self.now()
        return True

    def step(self):
        """Moves the wheel to where time has brought it; True when it has just stopped."""
        if not self.moving():
            return False
        done = min(1.0, max(0.0, (self.now() - self.began) / SECONDS))
        self.angle = (self.start + self.way * (1 - (1 - done) ** 3.4)) % 360
        if done < 1:
            return False
        self.began, self.winner = None, self.left[self.place]
        return True

    def view(self):
        return {"names": self.left, "angle": self.angle, "winner": self.winner, "moving": self.moving()}


class WheelHub(QObject):
    """The wheels of one show. `redraw(items)` draws only these objects anew, on every step of a turn; a wheel keeps
    its state when the show goes to another slide and back."""

    def __init__(self, renderer, redraw, changed=None, parent=None, now=time.monotonic, chance=None, ring=None):
        super().__init__(parent)
        self.renderer, self.redraw, self.changed = renderer, redraw, changed or (lambda: None)
        self.now, self.chance, self.ring = now, chance, ring or self.play_chime
        self.slides, self.key, self.chime = {}, None, None
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)

    @property
    def here(self):
        return self.slides.get(self.key, {})

    def enter(self, key, items=()):
        """The slide now shown (None: no slide). One left while it turned has stopped by the time it is seen again."""
        if key != self.key:
            for spin in self.here.values():
                if spin.moving():
                    spin.began = -math.inf
                    spin.step()
            self.timer.stop()
        self.key = key
        if key is not None:
            wheels = {n: item for n, item in enumerate(items) if item.get("type") == "wheel" and not item.get("hidden")}
            known = self.slides.setdefault(key, {})
            self.slides[key] = {n: known[n] if n in known and known[n].names == clean_names(item.get("names"))
                                else Spin(item, self.now, self.chance) for n, item in wheels.items()}
        self.show()
        self.changed()

    def close(self):
        self.timer.stop()
        self.slides, self.key = {}, None
        self.renderer.wheels = {}
        if self.chime is not None:
            self.chime.stop()

    def show(self):
        self.renderer.wheels = {n: spin.view() for n, spin in self.here.items()}

    def moving(self):
        return any(spin.moving() for spin in self.here.values())

    def drawn(self, numbers):
        self.show()
        self.redraw([self.renderer.items[n] for n in numbers if n < len(self.renderer.items)])

    def spin(self, number=None):
        """Turns this wheel (the slide's first one when none is named)."""
        number = next(iter(self.here), None) if number is None else number
        spin = self.here.get(number)
        if spin is None or not spin.spin():
            return False
        self.drawn([number])
        spin.began = self.now()             # a wheel with one name less is drawn first: that time is no part of the turn
        self.timer.start()
        self.changed()
        return True

    def reset(self):
        for spin in self.here.values():
            spin.reset()
        self.timer.stop()
        self.drawn(list(self.here))
        self.changed()

    def tick(self):
        moved = [n for n, spin in self.here.items() if spin.moving()]
        stopped = [n for n in moved if self.here[n].step()]
        if moved:
            self.drawn(moved)
        if not self.moving():
            self.timer.stop()
        if stopped:
            if any(self.here[n].sound for n in stopped):
                self.ring()
            self.changed()

    def at(self, x, y):
        """The number of the wheel under a slide point, or None."""
        from app.graphics import item_turn
        for n in reversed(list(self.here)):
            if n < len(self.renderer.items):
                item, point = self.renderer.items[n], QPointF(x, y)
                turn = item_turn(item)
                if turn is not None:
                    point = turn.inverted()[0].map(point)
                middle, radius = layout(QRectF(item["x"], item["y"], item["w"], item["h"]))
                if math.hypot(point.x() - middle.x(), point.y() - middle.y()) <= radius * 1.05:
                    return n
        return None

    def play_chime(self):
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QUrl
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        from app.audio_route import route
        if self.chime is None:
            self.chime_sound = QBuffer(self)
            self.chime_sound.setData(QByteArray(chime_wav()))
            self.chime_sound.open(QIODevice.OpenModeFlag.ReadOnly)
            self.chime = QMediaPlayer(self)
            self.chime_output = route().register(QAudioOutput(self))
            self.chime.setAudioOutput(self.chime_output)
            self.chime.setSourceDevice(self.chime_sound, QUrl("chime.wav"))
        self.chime.setPosition(0)
        self.chime.play()
