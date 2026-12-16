"""Countdowns on slides: the object, its drawing, and the clock that runs it in a show.

A countdown is a text box (its typeface, colour, size and animation work as for any text) that also has
    "countdown": {"kind": "time" | "clock", "seconds": 300, "at": "10:30", "look": one of LOOKS,
                  "gap": space between the figures in % of their size,
                  "auto": True, "warn": True, "sound": True, "end": "stay" | "message" | "next", "message": ""}
Its "text" is what it shows at rest, so an older Shine Up, a PDF and PowerPoint show a plain time.
"""
import math
import re
import time
from datetime import datetime

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainterPath, QPen, QPolygonF

LOOKS = ("plain", "ring", "bar", "dial", "pie", "blocks", "flip", "digital", "filled")
ENDS = ("stay", "message", "next")
LONGEST = 599 * 60 + 59
WARN_SECONDS = 10
WARN = QColor("#e5484d")
MESSAGE_LIMIT = 80
GAPS = (-10, 40)


def new_countdown(seconds=300, at=None):
    return {"kind": "clock" if at else "time", "seconds": int(seconds), "at": at or "", "look": "plain",
            "gap": 0, "auto": True, "warn": True, "sound": True, "end": "stay", "message": ""}


def settings(item):
    """The countdown's settings with every value in its range, whatever the file holds."""
    raw = item.get("countdown")
    raw = raw if isinstance(raw, dict) else {}
    clean = new_countdown()
    try:
        clean["seconds"] = max(1, min(LONGEST, int(raw.get("seconds", 300))))
    except (TypeError, ValueError, OverflowError):
        pass
    found = re.fullmatch(r"(\d{1,2}):(\d{2})", str(raw.get("at", "")))
    if found and int(found[1]) < 24 and int(found[2]) < 60:
        clean["at"] = f"{int(found[1]):02d}:{found[2]}"
    if raw.get("kind") == "clock" and clean["at"]:
        clean["kind"] = "clock"
    for key, choices in (("look", LOOKS), ("end", ENDS)):
        if raw.get(key) in choices:
            clean[key] = raw[key]
    try:
        # One made before the setting existed keeps the letter spacing it had.
        gap = raw["gap"] if "gap" in raw else float(item.get("letter_spacing", 0) or 0) / max(1, item.get("font", 36)) * 100
        clean["gap"] = max(GAPS[0], min(GAPS[1], round(float(gap))))
    except (TypeError, ValueError, OverflowError):
        pass
    for key in ("auto", "warn", "sound"):
        clean[key] = bool(raw.get(key, True))
    clean["message"] = str(raw.get("message") or "")[:MESSAGE_LIMIT]
    return clean


def clock_text(seconds):
    seconds = max(0, int(seconds))
    hours, minutes = seconds // 3600, seconds // 60 % 60
    return f"{hours}:{minutes:02d}:{seconds % 60:02d}" if hours else f"{minutes}:{seconds % 60:02d}"


def resting_text(values):
    return values["at"] if values["kind"] == "clock" else clock_text(values["seconds"])


def seconds_until(at, now):
    """Until that time of day. More than half a day ahead means it has already passed today."""
    hour, minute = (int(part) for part in at.split(":"))
    left = ((hour * 60 + minute) * 60 - (now.hour * 3600 + now.minute * 60 + now.second)) % 86400
    return left if left <= 43200 else 0


# ----- the designs --------------------------------------------------------------------------------
# Every design brings the figures it was drawn with; "digital" draws its own.
FACES = {
    "plain": ("Segoe UI", 600), "ring": ("Segoe UI", 300), "bar": ("Bahnschrift", 600),
    "dial": ("Bahnschrift", 400), "pie": ("Segoe UI", 600), "blocks": ("Bahnschrift", 700),
    "flip": ("Bahnschrift", 600), "digital": ("Bahnschrift", 600), "filled": ("Segoe UI", 700),
}
ROUND = {"ring": .66, "dial": .56}         # how much of the circle the figures take
BLOCKS = 10
SEGMENTS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc",
            "7": "abc", "8": "abcdefg", "9": "abcdfg"}


def wear(item, look):
    """The design with its own figures, free of anything a text style left on them."""
    item["font_family"], item["font_weight"] = FACES[look]
    item.update(bold=False, italic=False, underline=False, strikeout=False, outline_width=0, line_spacing=0.0)


def cell_sizes(look, font):
    """(figure width, sign width, height, space between) for the designs that set each figure by itself."""
    if look == "flip":
        return font * .84, font * .34, font * 1.3, font * .07
    return font * .6, font * .2, font * 1.06, font * .17


def cells_width(look, font, text, gap):
    wide, sign, _tall, space = cell_sizes(look, font)
    return sum(sign if letter == ":" else wide for letter in text) + (len(text) - 1) * max(0, space + font * gap / 100)


def needed_size(canvas, item):
    """How wide and tall the box has to be for its design."""
    values = settings(item)
    look, font, gap = values["look"], item.get("font", 36), values["gap"]
    text = resting_text(values)
    if look in ("flip", "digital"):
        return math.ceil(cells_width(look, font, text, gap) + 2), math.ceil(cell_sizes(look, font)[2] + 2)
    layout = canvas.text_layout({**item, "text": re.sub(r"\d", "0", text), "w": 100000, "runs": None,
                                 "letter_spacing": font * gap / 100})
    digits = (layout.lineAt(0).naturalTextWidth() if layout.lineCount() else 0) - font * gap / 100
    tall = layout.boundingRect().height()
    if look in ROUND:
        side = math.ceil(digits / ROUND[look])
        return side, side
    if look == "pie":
        return math.ceil(max(digits + 12, font * 2)), math.ceil(font * 2 + tall)
    if look == "filled":
        return math.ceil(digits + font * 1.1), math.ceil(tall + font * .3)
    return math.ceil(digits + 12), math.ceil(tall + font * {"bar": .2, "blocks": .34}.get(look, 0))


def fit_box(canvas, item):
    """The box as its digits need it, about the same centre."""
    width, height = needed_size(canvas, item)
    if not item.get("locked"):
        item["x"] += (item["w"] - width) / 2
        item["y"] += (item["h"] - height) / 2
    item["w"], item["h"] = width, height
    item["letter_spacing"] = round(item.get("font", 36) * settings(item)["gap"] / 100, 1)
    item.pop("_auto_base_w", None)
    item.pop("_auto_base_x", None)


def apply_settings(canvas, item, **changes):
    item["countdown"] = {**settings(item), **changes}
    item["text"] = resting_text(settings(item))
    item.pop("runs", None)
    if "look" in changes:
        wear(item, settings(item)["look"])
    fit_box(canvas, item)


# ----- drawing --------------------------------------------------------------------------------------
def over(color):
    """Figures that read well on a field of this colour."""
    light = .299 * color.redF() + .587 * color.greenF() + .114 * color.blueF()
    return QColor("#16181d") if light > .6 else QColor("#ffffff")


def draw_digit(painter, box, figure, on, off):
    """One figure of a digital clock: seven bars with pointed ends, the unlit ones barely there."""
    thick, w, h = box.width() * .2, box.width(), box.height()
    half, slit = thick / 2, thick * .12
    middle = h / 2
    lines = {"a": (half, half, w - half, half), "g": (half, middle, w - half, middle), "d": (half, h - half, w - half, h - half),
             "f": (half, half, half, middle), "b": (w - half, half, w - half, middle),
             "e": (half, middle, half, h - half), "c": (w - half, middle, w - half, h - half)}
    for name, (x1, y1, x2, y2) in lines.items():
        if y1 == y2:
            x1, x2 = x1 + slit, x2 - slit
            points = ((x1, y1), (x1 + half, y1 - half), (x2 - half, y1 - half), (x2, y1), (x2 - half, y1 + half), (x1 + half, y1 + half))
        else:
            y1, y2 = y1 + slit, y2 - slit
            points = ((x1, y1), (x1 + half, y1 + half), (x1 + half, y2 - half), (x1, y2), (x1 - half, y2 - half), (x1 - half, y1 + half))
        painter.setBrush(on if name in SEGMENTS.get(figure, "") else off)
        painter.drawPolygon(QPolygonF([QPointF(box.x() + x, box.y() + y) for x, y in points]))


def draw_cells(painter, canvas, item, look, text, area, ink, gap):
    """The designs whose figures each have their own place: flip cards and the digital clock."""
    font = item.get("font", 36)
    font *= min(1, area.width() / cells_width(look, font, text, gap), area.height() / cell_sizes(look, font)[2])
    wide, sign, tall, space = cell_sizes(look, font)
    space = max(0, space + font * gap / 100)
    left = area.center().x() - cells_width(look, font, text, gap) / 2
    top = area.center().y() - tall / 2
    off = QColor(ink)
    off.setAlphaF(ink.alphaF() * .09)
    for letter in text:
        box = QRectF(left, top, sign if letter == ":" else wide, tall)
        left += box.width() + space
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ink)
        if letter == ":":
            dot = font * (.13 if look == "flip" else .12)
            for part in (.34, .66):
                spot = QRectF(0, 0, dot, dot)
                spot.moveCenter(QPointF(box.center().x(), box.top() + tall * part))
                painter.drawEllipse(spot) if look == "flip" else painter.drawRect(spot)
        elif look == "digital":
            draw_digit(painter, box, letter, ink, off)
        else:
            painter.drawRoundedRect(box, font * .11, font * .11)
            figure = over(ink)
            draw_line(painter, canvas, {**item, "font": max(4, round(font)), "letter_spacing": 0.0}, letter, box, figure)
            # The fold: the card is two halves, the upper one a little in the light.
            shade = QColor("#000000")
            shade.setAlphaF(.1)
            lower = QPainterPath()
            lower.addRoundedRect(box, font * .11, font * .11)
            half = QPainterPath()
            half.addRect(QRectF(box.left(), box.center().y(), box.width(), box.height() / 2))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.fillPath(lower.intersected(half), shade)
            shade.setAlphaF(.45)
            painter.fillRect(QRectF(box.left(), box.center().y() - font * .008, box.width(), max(1.0, font * .016)), shade)


def draw_line(painter, canvas, item, text, area, ink, rows=1, gap=0, centred=True):
    """Figures (or closing words) in the middle of the area, in smaller letters when they need more room."""
    size = item.get("font", 36)
    drawn = {**item, "text": text, "color": ink, "runs": None}
    if centred:
        drawn["alignment"] = "center"
    while True:
        # A longer time (1:20:00) or the closing words take smaller letters, never a second box.
        space = size * gap / 100 if rows == 1 else 0
        drawn.update(font=max(4, round(size)), letter_spacing=space, w=area.width() + abs(space) + 2)
        layout = canvas.text_layout(drawn)
        if size <= 6 or (layout.lineCount() <= rows and (rows == 1 or layout.boundingRect().height() <= area.height() + 2)):
            break
        size *= .92
    top = area.center().y() - layout.boundingRect().height() / 2
    if rows == 1 and layout.lineCount() == 1:
        # Figures have nothing below the line: centred by their own height, not by the line's.
        line = layout.lineAt(0)
        top = area.center().y() - line.y() - line.ascent() + QFontMetricsF(layout.font()).capHeight() / 2
    painter.setPen(ink)
    # The space after the last figure is not part of the time.
    layout.draw(painter, QPointF(area.center().x() - drawn["w"] / 2 + space / 2, top))


def paint_countdown(painter, canvas, item, rect, view=None):
    """`view` is what a running show tells: {"text", "share", "warn", "message"}; None is at rest."""
    values, view = settings(item), view or {}
    look, gap, font = values["look"], values["gap"], item.get("font", 36)
    ink = QColor(WARN) if view.get("warn") else QColor(item.get("color", QColor("#ffffff")))
    share = max(0.0, min(1.0, view.get("share", 1.0)))
    quiet = QColor(ink)
    quiet.setAlphaF(ink.alphaF() * .18)
    text, rows = view.get("text") or resting_text(values), 3 if view.get("message") else 1
    area, middle = QRectF(rect), rect.center()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if look in ROUND:
        side = min(rect.width(), rect.height())
        if look == "ring":
            line = max(2.0, side * .024)
            ring = QRectF(0, 0, side - line, side - line)
            ring.moveCenter(middle)
            painter.setPen(QPen(quiet, line))
            painter.drawEllipse(ring)
            if share > 0:
                painter.setPen(QPen(ink, line, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawArc(ring, 90 * 16, round(360 * 16 * share))
        else:
            for tick in range(60):
                # Like the ring, it empties clockwise from the top.
                lit = tick >= round(60 * (1 - share))
                long = tick % 5 == 0
                painter.setPen(QPen(ink if lit else quiet, side * (.014 if long else .008), Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
                angle = math.radians(tick * 6 - 90)
                way = QPointF(math.cos(angle), math.sin(angle))
                painter.drawLine(middle + way * side * .5, middle + way * side * (.43 if long else .455))
        area = QRectF(0, 0, side * (.76 if look == "ring" else .7), side * .6)
        area.moveCenter(middle)
    elif look == "pie":
        size = min(rect.width(), rect.height() * .6, font * 1.9)
        disc = QRectF(0, 0, size, size)
        disc.moveCenter(QPointF(middle.x(), rect.top() + size / 2))
        painter.setBrush(quiet)
        painter.drawEllipse(disc)
        painter.setBrush(ink)
        if share >= 1:
            painter.drawEllipse(disc)
        elif share > 0:
            painter.drawPie(disc, 90 * 16, round(360 * 16 * share))
        area.setTop(disc.bottom() + font * .1)
    elif look == "bar":
        line = max(2.0, font * .05)
        track = QRectF(rect.left(), rect.bottom() - line, rect.width(), line)
        painter.setBrush(quiet)
        painter.drawRoundedRect(track, line / 2, line / 2)
        if share > 0:
            painter.setBrush(ink)
            painter.drawRoundedRect(QRectF(track.x(), track.y(), max(line, track.width() * share), line), line / 2, line / 2)
        area.setBottom(max(area.top() + 1, track.top() - font * .1))
    elif look == "blocks":
        tall, space = font * .17, font * .055
        wide = (rect.width() - space * (BLOCKS - 1)) / BLOCKS
        for number in range(BLOCKS):
            painter.setBrush(ink if number < math.ceil(share * BLOCKS - .001) else quiet)
            painter.drawRoundedRect(QRectF(rect.left() + number * (wide + space), rect.bottom() - tall, wide, tall), font * .025, font * .025)
        area.setBottom(max(area.top() + 1, rect.bottom() - tall - font * .1))
    elif look == "filled":
        field, gone = QPainterPath(), QPainterPath()
        field.addRoundedRect(area, font * .2, font * .2)
        gone.addRect(QRectF(area.left(), area.top(), area.width() * (0 if view.get("message") else share), area.height()))
        if view.get("message"):
            gone.addRect(area)          # the closing words stand on the full field
        painter.fillPath(field, quiet)
        painter.fillPath(field.intersected(gone), ink)
        inside = area.adjusted(font * .3, font * .12, -font * .3, -font * .12)
        for clip, color in ((gone, over(ink)), (field.subtracted(gone), ink)):
            # Where the field has run out, the figures take its colour.
            if clip.isEmpty():
                continue
            painter.save()
            painter.setClipPath(clip, Qt.ClipOperation.IntersectClip)
            draw_line(painter, canvas, item, text, inside, color, rows, gap)
            painter.restore()
        return
    if look in ("flip", "digital") and rows == 1:
        draw_cells(painter, canvas, item, look, text, area, ink, gap)
    else:
        draw_line(painter, canvas, item, text, area, ink, rows, gap, centred=look != "plain")


# ----- the clock of a show ----------------------------------------------------------------------------
class CountdownHub(QObject):
    """The countdowns of one show. `redraw()` is called whenever what they show has changed.

    A countdown starts with its slide and goes on when the show moves to another one, so coming
    back finds the right time. Only the one on screen rings or turns the page."""

    def __init__(self, renderer, redraw, advance=None, parent=None, now=time.monotonic, wall=datetime.now, ring=None):
        super().__init__(parent)
        self.renderer, self.redraw, self.advance = renderer, redraw, advance
        self.now, self.wall = now, wall
        self.ring = ring or self.play_chime
        self.slides, self.key = {}, None           # slide -> {object number: its state}
        self.chime = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)

    # -- what is on screen
    @property
    def here(self):
        return self.slides.get(self.key, {})

    def enter(self, key, items=()):
        """The slide now shown (None: no slide). Its countdowns start, or are found as time left them."""
        self.key = key
        if key is not None and key not in self.slides:
            states = {}
            for number, item in enumerate(items):
                if item.get("countdown") and item.get("type", "text") == "text" and not item.get("hidden"):
                    state = states[number] = {"set": settings(item), "until": None, "left": 0.0, "total": 1.0, "over": False}
                    self.start(state, run=state["set"]["auto"])
            if states:
                self.slides[key] = states
        self.tick()

    def forget_over(self, key):
        """A slide whose countdowns have all ended starts them anew when it is shown again."""
        states = self.slides.get(key, {})
        if key != self.key and states and all(state["over"] for state in states.values()):
            del self.slides[key]

    def close(self):
        self.timer.stop()
        self.slides, self.key = {}, None
        self.renderer.countdowns = {}
        if self.chime is not None:
            self.chime.stop()

    def start(self, state, run=True):
        values = state["set"]
        left = seconds_until(values["at"], self.wall()) if values["kind"] == "clock" else values["seconds"]
        # A time of day that has passed is simply over: nothing rings, and the slide stays.
        state.update(left=float(left), total=float(max(1, left)), over=left <= 0,
                     until=self.now() + left if run and left > 0 else None)

    def left(self, state):
        return state["left"] if state["until"] is None else max(0.0, state["until"] - self.now())

    # -- the presenter
    def running(self):
        return any(state["until"] is not None for state in self.here.values())

    def over(self):
        return bool(self.here) and all(state["over"] for state in self.here.values())

    def toggle(self):
        """Pauses, or goes on; one that is over starts again."""
        if self.running():
            for state in self.here.values():
                state["left"], state["until"] = self.left(state), None
        else:
            for state in self.here.values():
                if state["over"]:
                    if self.over():
                        self.start(state)
                else:
                    state["until"] = self.now() + state["left"]
        self.tick()

    def add(self, seconds=60):
        for state in self.here.values():
            left = self.left(state) + seconds
            go = state["until"] is not None or state["over"]
            state.update(left=left, total=max(state["total"], left), over=False, until=self.now() + left if go else None)
        self.tick()

    def restart(self):
        for state in self.here.values():
            self.start(state)
        self.tick()

    # -- time
    def tick(self):
        self.timer.stop()
        ended, wait = [], []
        for key, states in self.slides.items():
            for state in states.values():
                if state["until"] is None:
                    continue
                left = self.left(state)
                if left <= .002:
                    state.update(left=0.0, until=None, over=True)
                    if key == self.key:
                        ended.append(state)
                else:
                    wait.append(left - (math.ceil(left) - 1))      # until the next whole second
        self.renderer.countdowns = {number: self.view(state) for number, state in self.here.items()}
        if wait:
            self.timer.start(max(1, math.ceil(min(wait) * 1000)))
        self.redraw()
        if any(state["set"]["sound"] for state in ended):
            self.ring()
        if any(state["set"]["end"] == "next" for state in ended) and self.advance is not None:
            key = self.key
            QTimer.singleShot(1200, self, lambda: self.advance() if self.key == key and self.over() else None)

    def view(self, state):
        left, values = math.ceil(self.left(state) - .001), state["set"]
        message = values["message"].strip() if state["over"] and values["end"] == "message" else ""
        return {"text": message or clock_text(left), "share": min(1.0, left / state["total"]), "message": bool(message),
                "warn": not message and values["warn"] and left <= WARN_SECONDS and state["total"] > WARN_SECONDS}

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


def chime_wav():
    """Three soft bell strokes, made here: no sound file to carry along."""
    import struct
    from array import array
    rate, length = 22050, 2.4
    notes = ((0.0, 659.26), (.28, 783.99), (.56, 1046.5))
    samples = array("h")
    for n in range(int(rate * length)):
        at, value = n / rate, 0.0
        for begin, pitch in notes:
            t = at - begin
            if t >= 0:
                rise = min(1.0, t / .006)
                value += rise * (math.exp(-3.2 * t) * math.sin(2 * math.pi * pitch * t)
                                 + .35 * math.exp(-6 * t) * math.sin(2 * math.pi * pitch * 2.0 * t))
        samples.append(int(max(-1.0, min(1.0, value * .26)) * 32767))
    body = samples.tobytes()
    return (b"RIFF" + struct.pack("<I", 36 + len(body)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
            + b"data" + struct.pack("<I", len(body)) + body)
