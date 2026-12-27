"""The whiteboard's ruler, protractor and compass: things that lie on the board and are moved by hand.

Everything is measured in slide units; one step of the ruler is one square of the squared paper. Each thing is
drawn once into a picture of its own, so moving it, or writing along it, costs next to nothing. While it is being
turned, that picture is turned with it; it is drawn anew, and sharp, once the hand lets go."""
import math

from PySide6.QtCore import QLocale, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from app import design

STEP = 30               # one square of the squared paper
FINGER = 22             # screen pixels a finger may be away from a handle's middle
LOOKS = {True: dict(body="#cdedf1f5", rim="#8a4a5460", ink="#2d343d", knob="#ffffff", metal="#8b949e", accent="#ea3d14"),
         False: dict(body="#c83a3f46", rim="#8cd5dbe2", ink="#e8ebee", knob="#4b525a", metal="#aab2bb", accent="#ff7047")}


def number(value, digits=0):
    return QLocale().toString(float(value), "f", digits)


def turn_of(x, y):
    return math.degrees(math.atan2(y, x))


def nearest(angle, step, pull):
    """The angle, drawn to the next multiple of the step when it is nearly there."""
    near = round(angle / step) * step
    return near if abs(angle - near) <= pull else angle


def between(new, old):
    """The shorter way from one direction to another."""
    return (new - old + 180) % 360 - 180


def knob(p, at, size, look, symbol):
    p.setPen(QPen(QColor(look["rim"]), 1))
    p.setBrush(QColor(look["knob"]))
    p.drawEllipse(at, size, size)
    p.setPen(QPen(QColor(look["ink"]), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    if symbol == "close":
        a = size * .34
        p.drawLine(at + QPointF(-a, -a), at + QPointF(a, a))
        p.drawLine(at + QPointF(-a, a), at + QPointF(a, -a))
        return
    r = size * .52
    p.drawArc(QRectF(at.x() - r, at.y() - r, 2 * r, 2 * r), 60 * 16, 290 * 16)
    tip = at + QPointF(r * math.cos(math.radians(60)), -r * math.sin(math.radians(60)))
    p.drawPolyline([tip + QPointF(-.5, -r * .62), tip, tip + QPointF(-r * .66, r * .2)])


class Thing:
    """What the three have in common: a place, a turn, the hands on it and its picture."""
    kind = ""

    def __init__(self, x, y):
        self.x, self.y, self.angle = x, y, 0.0
        self.raw = 0.0              # the turn as the hand asks for it, before it is drawn to a round one
        self.hands = {}             # who holds it: [part, x, y]
        self.still = 0              # lines being drawn along it: it must not slip
        self.words = ""             # what it says just now
        self.pictures = {}          # drawn upright, and as it lies
        self.wish = x, y            # where the hand has it, before the board's end stops it

    # ----- places
    def out_of(self, lx, ly):
        """A place on the thing, on the board."""
        c, s = math.cos(math.radians(self.angle)), math.sin(math.radians(self.angle))
        return self.x + lx * c - ly * s, self.y + lx * s + ly * c

    def into(self, x, y):
        c, s, dx, dy = math.cos(math.radians(self.angle)), math.sin(math.radians(self.angle)), x - self.x, y - self.y
        return dx * c + dy * s, dy * c - dx * s

    def bounds(self):
        spots = [self.out_of(*corner) for corner in self.corners()]
        xs, ys = [x for x, _ in spots], [y for _, y in spots]
        return QRectF(QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys))).adjusted(-3, -3, 3, 3)

    def middle(self):
        return self.x, self.y

    def keep_in(self, view):
        """Never pushed off the board: its middle stays in sight."""
        x, y = self.middle()
        self.x += max(view.left(), min(view.right(), x)) - x
        self.y += max(view.top(), min(view.bottom(), y)) - y

    # ----- hands
    def grab(self, who, part, x, y):
        self.hands[who] = [part, x, y]
        self.wish = self.x, self.y
        self.raw = self.angle

    def pull(self, who, x, y):
        part, ox, oy = self.hands[who]
        self.hands[who][1:] = x, y
        if self.still:
            return
        others = [hand for name, hand in self.hands.items() if name != who and hand[0] == "body"]
        if part == "body" and others and self.kind != "compass":     # two fingers turn it, like a sheet of paper
            _, qx, qy = others[0]
            if math.hypot(ox - qx, oy - qy) > 8 and math.hypot(x - qx, y - qy) > 8:
                by = between(turn_of(x - qx, y - qy), turn_of(ox - qx, oy - qy))
                c, s = math.cos(math.radians(by)), math.sin(math.radians(by))
                dx, dy = self.x - qx, self.y - qy
                self.wish = self.x, self.y = qx + dx * c - dy * s, qy + dx * s + dy * c
                self.angle = self.raw = (self.angle + by) % 360
                self.say_turn()
        elif part == "body":
            self.wish = self.x, self.y = self.wish[0] + x - ox, self.wish[1] + y - oy
        else:
            self.handle(part, x, y, ox, oy)

    def handle(self, part, x, y, ox, oy):
        if part == "turn":
            self.raw += between(turn_of(x - self.x, y - self.y), turn_of(ox - self.x, oy - self.y))
            self.angle = nearest(self.raw, 15, 1.2) % 360
            self.say_turn()

    def say_turn(self):
        self.words = number(round(-self.angle) % 360) + "°"

    def let_go(self, who):
        self.hands.pop(who, None)
        if not self.hands:
            self.words = ""

    # ----- the picture
    def state(self):
        """What its picture depends on, besides how it lies."""
        return ()

    def draw_over(self, p, look):
        """What moves on the thing itself, drawn afresh each time. The cross stays upright: aslant it is a plus."""
        p.save()
        p.translate(QPointF(*self.close_spot()))
        p.rotate(-self.angle)
        knob(p, QPointF(0, 0), 9, look, "close")
        p.restore()

    def close_spot(self):
        return self.CLOSE

    def drawn(self, angle, size, light):
        """Its picture, turned this far: (picture, left, top) in real pixels round its own place."""
        made_for, slot = (self.state(), angle, size, light), angle is not None
        if self.pictures.get(slot, (None,))[0] != made_for:
            angle, kept = angle or 0.0, self.angle
            self.angle = angle
            reach = self.bounds().translated(-self.x, -self.y)
            self.angle = kept
            left, top = math.floor(reach.left() * size) - 1, math.floor(reach.top() * size) - 1
            image = QPixmap(math.ceil(reach.right() * size) - left + 1, math.ceil(reach.bottom() * size) - top + 1)
            image.fill(Qt.GlobalColor.transparent)
            q = QPainter(image)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            q.translate(-left, -top)
            q.scale(size, size)
            q.rotate(angle)
            self.draw(q, LOOKS[light])
            q.end()
            self.pictures[slot] = made_for, image, left, top
        return self.pictures[slot][1:]

    def paint(self, p, board_spot, scale, ratio, light):
        """`board_spot` turns a place on the board into one in the window."""
        at, size, lying = board_spot(self.x, self.y), scale * ratio, self.pictures.get(True)
        turning = (self.hands or self.still) and (lying is None or lying[0] != (self.state(), self.angle, size, light))
        image, left, top = self.drawn(None if turning else self.angle, size, light)
        p.save()
        # On whole pixels: a picture between two of them would be blurred.
        p.translate(round(at.x() * ratio) / ratio, round(at.y() * ratio) / ratio)
        p.save()
        if turning:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.rotate(self.angle)
        p.scale(1 / ratio, 1 / ratio)
        p.drawPixmap(left, top, image)
        p.restore()
        p.scale(scale, scale)
        p.rotate(self.angle)
        self.draw_over(p, LOOKS[light])
        p.restore()
        if self.words:
            self.speak(p, board_spot, scale, LOOKS[light])

    def words_at(self):
        """Where the words stand on the thing, and how they are turned."""
        return *self.out_of(*self.words_spot), self.angle

    def speak(self, p, board_spot, scale, look):
        x, y, turned = self.words_at()
        turned %= 360
        p.save()
        p.translate(board_spot(x, y))
        p.scale(scale, scale)
        p.rotate(turned - 180 if 90 < turned <= 270 else turned)      # never upside down
        p.setFont(design.face(17, True))
        p.setPen(QColor(look["accent"]))
        p.drawText(QRectF(-60, -14, 120, 28), Qt.AlignmentFlag.AlignCenter, self.words)
        p.restore()




class Ruler(Thing):
    """Zero of the scale is its own place, and what it turns about: laid on a corner, it turns there."""
    kind = "ruler"
    LONG, HIGH, END = 20 * STEP, 66, 15
    CLOSE, TURN = (6, 47), (LONG - 8, 47)
    words_spot = (LONG / 2, 46)

    def corners(self):
        return (-self.END, 0), (self.LONG + self.END, 0), (-self.END, self.HIGH), (self.LONG + self.END, self.HIGH)

    def middle(self):
        return self.out_of(self.LONG / 2, self.HIGH / 2)

    def part_at(self, x, y, finger):
        lx, ly = self.into(x, y)
        if not (-self.END <= lx <= self.LONG + self.END and 0 <= ly <= self.HIGH):
            return None
        if math.hypot(lx - self.CLOSE[0], ly - self.CLOSE[1]) < min(finger, 20):
            return "close"
        if math.hypot(lx - self.TURN[0], ly - self.TURN[1]) < max(20, finger):
            return "turn"
        return "body"

    def edges(self):
        """(start, end, y, which side is outside) of the edges a line can be drawn along."""
        return (-self.END, self.LONG + self.END, 0, -1), (-self.END, self.LONG + self.END, self.HIGH, 1)

    def draw(self, p, look):
        body = QRectF(-self.END, 0, self.LONG + 2 * self.END, self.HIGH)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(look["body"]))
        p.drawRoundedRect(body, 3, 3)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(look["rim"]), 1))
        p.drawRoundedRect(body.adjusted(.5, .5, -.5, -.5), 3, 3)
        small, large = [], []
        for n in range(self.LONG // 3 + 1):
            (large if n % 5 == 0 else small).append(
                QPolygonF([QPointF(n * 3, 1), QPointF(n * 3, 15 if n % 10 == 0 else 11 if n % 5 == 0 else 7)]))
        for marks, wide in ((small, .7), (large, 1.1)):
            p.setPen(QPen(QColor(look["ink"]), wide, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            for mark in marks:
                p.drawPolyline(mark)
        p.setFont(design.face(11))
        for n in range(self.LONG // STEP + 1):
            p.drawText(QRectF(n * STEP - 15, 15, 30, 15), Qt.AlignmentFlag.AlignCenter, str(n))
        knob(p, QPointF(*self.TURN), 13, look, "turn")


class Protractor(Thing):
    """Its own place is the middle of the straight line: the corner of the angle. One arm shows the angle."""
    kind = "protractor"
    R, FOOT, ARM = 6 * STEP, 32, 6 * STEP + 20
    CLOSE, TURN = (-R + 18, 16), (R - 18, 16)
    words_spot = (0, 17)

    def __init__(self, x, y):
        super().__init__(x, y)
        self.arm = self.raw_arm = 45.0

    def corners(self):
        # The arm reaches past the rim, wherever it points.
        out = self.ARM + 14
        return (-out, -out), (out, -out), (-out, self.FOOT), (out, self.FOOT)

    def middle(self):
        return self.out_of(0, -self.R / 2)

    def arm_end(self):
        return self.ARM * math.cos(math.radians(self.arm)), -self.ARM * math.sin(math.radians(self.arm))

    def part_at(self, x, y, finger):
        lx, ly = self.into(x, y)
        ax, ay = self.arm_end()
        if math.hypot(lx - ax, ly - ay) < max(18, finger):
            return "arm"
        inside = abs(lx) <= self.R and 0 <= ly <= self.FOOT or ly < 0 and math.hypot(lx, ly) <= self.R
        if not inside:
            return None
        if math.hypot(lx - self.CLOSE[0], ly - self.CLOSE[1]) < min(finger, 20):
            return "close"
        if math.hypot(lx - self.TURN[0], ly - self.TURN[1]) < max(18, finger):
            return "turn"
        return "body"

    def edges(self):
        return ((-self.R, self.R, self.FOOT, 1),)

    def grab(self, who, part, x, y):
        super().grab(who, part, x, y)
        self.raw_arm = self.arm
        if part == "arm":
            self.say_arm()

    def say_arm(self):
        self.words = number(self.arm) + "°"

    def handle(self, part, x, y, ox, oy):
        if part != "arm":
            return super().handle(part, x, y, ox, oy)
        self.raw_arm -= between(turn_of(x - self.x, y - self.y), turn_of(ox - self.x, oy - self.y))
        # A hand that goes round below the line stays at the end it left by.
        self.raw_arm = max(-90.0, min(270.0, self.raw_arm))
        self.arm = float(round(max(0.0, min(180.0, self.raw_arm))))
        self.say_arm()

    def draw(self, p, look):
        r = self.R
        body = QPainterPath(QPointF(r, 0))
        body.arcTo(QRectF(-r, -r, 2 * r, 2 * r), 0, 180)
        body.lineTo(-r, self.FOOT)
        body.lineTo(r, self.FOOT)
        body.closeSubpath()
        p.setPen(QPen(QColor(look["rim"]), 1))
        p.setBrush(QColor(look["body"]))
        p.drawPath(body)
        ink = QColor(look["ink"])
        p.setBrush(Qt.BrushStyle.NoBrush)
        for n in range(181):
            c, s = math.cos(math.radians(n)), math.sin(math.radians(n))
            long = 13 if n % 10 == 0 else 10 if n % 5 == 0 else 6
            p.setPen(QPen(ink, 1.1 if n % 5 == 0 else .6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            p.drawLine(QPointF((r - 1) * c, -(r - 1) * s), QPointF((r - long) * c, -(r - long) * s))
        for size, out, back in ((11, r - 21, False), (9, r - 37, True)):
            p.setFont(design.face(size))
            colour = QColor(ink)
            colour.setAlpha(150 if back else 255)
            p.setPen(colour)
            for n in range(10, 180, 10):        # 0 and 180 lie on the line itself
                p.save()
                p.rotate(90 - n)
                p.drawText(QRectF(-14, -out - 8, 28, 16), Qt.AlignmentFlag.AlignCenter, str(180 - n if back else n))
                p.restore()
        p.setPen(QPen(ink, 1.1))
        p.drawLine(QPointF(-r + 1, 0), QPointF(r - 1, 0))
        p.drawLine(QPointF(0, -8), QPointF(0, 5))
        knob(p, QPointF(*self.TURN), 12, look, "turn")

    def draw_over(self, p, look):
        super().draw_over(p, look)
        accent = QColor(look["accent"])
        wedge = QColor(accent)
        wedge.setAlpha(46)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(wedge)
        p.drawPie(QRectF(-46, -46, 92, 92), 0, round(self.arm * 16))
        ax, ay = self.arm_end()
        p.setPen(QPen(accent, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(0, 0), QPointF(ax, ay))
        p.setPen(QPen(QColor(look["knob"]), 1.5))
        p.setBrush(accent)
        p.drawEllipse(QPointF(ax, ay), 11, 11)
        p.drawEllipse(QPointF(0, 0), 3.4, 3.4)


class Compass(Thing):
    """Its own place is the needle. The pencil opens it, the top turns it, and turning it draws."""
    kind = "compass"
    LEG, LEAST, MOST = 225, 15, 13 * STEP

    def __init__(self, x, y):
        super().__init__(x, y)
        self.open = 5.0 * STEP
        self.offset = None          # from the finger to the pencil's point
        self.colour = "#111827"

    def state(self):
        return self.open, self.colour

    def top(self):
        return self.open / 2, -math.sqrt(self.LEG ** 2 - self.open ** 2 / 4)

    def close_spot(self):
        tx, ty = self.top()
        return tx * .5, ty * .5

    def corners(self):
        _, ty = self.top()
        return (-14, ty - 44), (self.open + 14, ty - 44), (-14, 14), (self.open + 14, 14)

    def tip(self):
        return self.out_of(self.open, 0)

    def part_at(self, x, y, finger):
        lx, ly = self.into(x, y)
        tx, ty = self.top()
        if math.hypot(lx - tx, ly - ty) < max(24, finger) or math.hypot(lx - tx, ly - ty + 26) < 14:
            return "turn"
        cx, cy = self.close_spot()
        if math.hypot(lx - cx, ly - cy) < min(finger, 18):
            return "close"

        def beside(ax, ay):
            """How far the place is from the leg that ends at (ax, ay)."""
            vx, vy = tx - ax, ty - ay
            t = max(0.0, min(1.0, ((lx - ax) * vx + (ly - ay) * vy) / (vx * vx + vy * vy)))
            return math.hypot(lx - ax - t * vx, ly - ay - t * vy)
        needle, pencil = beside(0, 0), beside(self.open, 0)
        if min(needle, pencil) > max(12, finger * .8):
            return None
        return "body" if needle < pencil else "pencil"

    def edges(self):
        return ()

    def grab(self, who, part, x, y):
        super().grab(who, part, x, y)
        if part == "pencil":
            px, py = self.tip()
            self.offset = px - x, py - y
            self.say_open()

    def say_open(self):
        self.words = number(self.open / STEP, 1)

    def handle(self, part, x, y, ox, oy):
        if part == "pencil":
            dx, dy = x + self.offset[0] - self.x, y + self.offset[1] - self.y
            self.open = max(self.LEAST, min(self.MOST, round(math.hypot(dx, dy) / 3) * 3))      # tenths of a square
            if math.hypot(dx, dy) > 4:
                self.angle = turn_of(dx, dy) % 360
            self.say_open()

    def words_at(self):
        # Beside the line from the needle to the pencil, on the side away from the legs.
        return *self.out_of(self.open / 2, 20), self.angle

    def bounds(self):
        # The words stand below the feet.
        x, y = self.out_of(self.open / 2, 20)
        return super().bounds().united(QRectF(x - 40, y - 40, 80, 80))

    def draw(self, p, look):
        tx, ty = self.top()
        metal, rim = QColor(look["metal"]), QColor(look["rim"])

        def leg(ax, ay, start, end, wide, narrow, colour):
            """A part of the leg from the top (0) to its foot (1)."""
            vx, vy = ax - tx, ay - ty
            nx, ny = -vy / self.LEG, vx / self.LEG
            a, b = (tx + vx * start, ty + vy * start), (tx + vx * end, ty + vy * end)
            shape = QPolygonF([QPointF(a[0] + nx * wide, a[1] + ny * wide), QPointF(b[0] + nx * narrow, b[1] + ny * narrow),
                               QPointF(b[0] - nx * narrow, b[1] - ny * narrow), QPointF(a[0] - nx * wide, a[1] - ny * wide)])
            p.setPen(QPen(rim, .8))
            p.setBrush(QColor(colour))
            p.drawPolygon(shape)
        leg(0, 0, .9, 1, 1.6, .3, look["ink"])
        leg(0, 0, 0, .91, 6, 3.6, metal)
        leg(self.open, 0, .93, 1, 3.4, .5, self.colour)
        leg(self.open, 0, .56, .935, 5.4, 5.4, look["accent"])
        leg(self.open, 0, 0, .58, 6, 6, metal)
        p.setPen(QPen(rim, .8))
        p.setBrush(metal)
        p.drawRoundedRect(QRectF(tx - 4.5, ty - 38, 9, 26), 2, 2)
        knob(p, QPointF(tx, ty), 17, look, "turn")


class EdgeLine:
    """A line drawn along an edge: as straight as the edge, whatever the hand does."""

    def __init__(self, thing, edge, x, y, ink, mark, thickness):
        self.thing, self.ink, self.mark, self.thickness = thing, ink, mark, thickness
        self.start, self.stop, across, side = edge
        self.across = across + side * thickness / 2
        c, s = math.cos(math.radians(thing.angle)), math.sin(math.radians(thing.angle))
        self.along, self.root = (c, s), thing.out_of(0, self.across)
        self.low = self.high = self.first = self.where(x, y)
        self.way = self
        thing.still += 1
        self.say()

    def where(self, x, y):
        at = (x - self.root[0]) * self.along[0] + (y - self.root[1]) * self.along[1]
        whole = round(at / STEP) * STEP
        if self.thing.kind == "ruler" and abs(at - whole) < 3:
            at = whole
        return max(self.start, min(self.stop, at))

    def add(self, x, y):
        at = self.where(x, y)
        self.low, self.high = min(self.low, at), max(self.high, at)
        self.say()

    def say(self):
        if self.thing.kind == "ruler":
            self.thing.words = number((self.high - self.low) / STEP, 1)

    @property
    def points(self):
        a, b = (self.low, self.high) if self.first - self.low < self.high - self.first else (self.high, self.low)
        return [(self.root[0] + at * self.along[0], self.root[1] + at * self.along[1]) for at in (a, b)]

    def reach(self):
        (ax, ay), (bx, by) = self.points
        room = self.thickness / 2 + 2
        return QRectF(QPointF(ax, ay), QPointF(bx, by)).normalized().adjusted(-room, -room, room, room)

    def path(self, _area):
        (ax, ay), (bx, by) = self.points
        path = QPainterPath(QPointF(ax, ay))
        path.lineTo(bx + (.01 if (ax, ay) == (bx, by) else 0), by)
        return path

    def done(self):
        self.thing.still -= 1
        if not self.thing.hands:
            self.thing.words = ""
        return True


class Arc:
    """What the compass draws while its top is turned."""

    def __init__(self, compass, x, y, ink, mark, thickness):
        self.thing, self.ink, self.mark, self.thickness = compass, ink, mark, thickness
        self.last = turn_of(x - compass.x, y - compass.y)
        self.first, self.turned, self.low, self.high = compass.angle, 0.0, 0.0, 0.0
        self.centre, self.radius = (compass.x, compass.y), compass.open
        self.way = self
        compass.still += 1

    def add(self, x, y):
        if math.hypot(x - self.centre[0], y - self.centre[1]) < 6:
            return                      # on the needle a direction means nothing
        now = turn_of(x - self.centre[0], y - self.centre[1])
        self.turned += between(now, self.last)
        self.last = now
        self.low, self.high = min(self.low, self.turned), max(self.high, self.turned)
        if self.high - self.low > 356:          # nearly round is round
            self.low, self.high = (self.low, self.low + 360) if self.turned > 0 else (self.high - 360, self.high)
        self.turned = max(self.low, min(self.high, self.turned)) if self.high - self.low >= 360 else self.turned
        self.thing.angle = (self.first + self.turned) % 360
        self.thing.words = number(min(360, round(self.high - self.low))) + "°"

    @property
    def points(self):
        span = self.high - self.low
        steps = max(2, math.ceil(span / 3))
        made = []
        for n in range(steps + 1):
            a = math.radians(self.first + self.low + span * n / steps)
            made.append((self.centre[0] + self.radius * math.cos(a), self.centre[1] + self.radius * math.sin(a)))
        return made

    def reach(self):
        return QRectF()                 # it moves with the compass, and is painted with it

    def whole(self):
        room = self.radius + self.thickness / 2 + 2
        return QRectF(self.centre[0] - room, self.centre[1] - room, 2 * room, 2 * room)

    def path(self, _area):
        r = self.radius
        box = QRectF(self.centre[0] - r, self.centre[1] - r, 2 * r, 2 * r)
        path = QPainterPath()
        path.arcMoveTo(box, -(self.first + self.low))
        path.arcTo(box, -(self.first + self.low), -(self.high - self.low))
        return path

    def done(self):
        """True when something was drawn: a tap on the top is no arc."""
        self.thing.still -= 1
        if not self.thing.hands:
            self.thing.words = ""
        return self.high - self.low >= 1


KINDS = {"ruler": (Ruler, 180, 110), "protractor": (Protractor, 480, 390), "compass": (Compass, 405, 330)}


class Kit:
    """The things lying on the board now, the one touched last on top."""

    def __init__(self):
        self.out = []

    def find(self, kind):
        return next((thing for thing in self.out if thing.kind == kind), None)

    def lay(self, kind):
        """Out onto the board, or away again; what changed."""
        thing = self.find(kind)
        if thing is None:
            made, x, y = KINDS[kind]
            thing = made(x, y)
            self.out.append(thing)
        else:
            self.out.remove(thing)
        return thing

    def at(self, x, y, finger):
        for thing in reversed(self.out):
            part = thing.part_at(x, y, finger)
            if part:
                return thing, part
        return None, None

    def edge_at(self, x, y, finger):
        """The edge a line begun here runs along: just outside it, or a little over it."""
        best = None, None, 1.0
        for thing in reversed(self.out):
            lx, ly = thing.into(x, y)
            for edge in thing.edges():
                start, end, across, side = edge
                off = (ly - across) * side
                if start - 6 <= lx <= end + 6 and -7 <= off <= finger:
                    if abs(off) / finger < best[2]:
                        best = thing, edge, abs(off) / finger
        return best[:2]
