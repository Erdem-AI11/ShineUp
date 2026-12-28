"""The outlines of the ready-made shapes that are more than a polygon: arrows, signs, solids and symbols.

outline(kind, w, h) draws one at its full size, touching all four sides of the box. Where PowerPoint has the same
shape the measures are PowerPoint's own (its preset geometry), so an exported slide looks the same there."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPainterPathStroker, QPolygonF, QTransform

# How wide a new shape is for its height, where it is not the usual oblong.
ASPECT = {"up arrow": .56, "down arrow": .56, "bent arrow": 1, "u-turn arrow": 1, "minus": 4, "multiply": 1, "divide": .9,
          "equals": 1.3, "not equal": 1.1, "brace": .3, "bracket": .3, "cube": 1, "cylinder": .8, "cone": .86, "pyramid": 1.1,
          "pie": 1, "twelve-pointed star": 1, "thought bubble": 1.35, "sun": 1, "smiley": 1, "water drop": .72, "gear": 1, "no symbol": 1,
          "note": 1, "check mark": 1.2, "question mark": .62, "light bulb": .68, "book": 1.3, "school pencil": 1, "leaf": 1,
          "map pin": .74, "trophy": 1.05, "ribbon": 2.6, "wave": 1.8}


def _poly(points):
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
    path.closeSubpath()
    return path


def _oval(x, y, w, h):
    path = QPainterPath()
    path.addEllipse(QRectF(x, y, w, h))
    return path


def _box(x, y, w, h, corner=0.0):
    path = QPainterPath()
    if corner:
        path.addRoundedRect(QRectF(x, y, w, h), corner, corner)
    else:
        path.addRect(QRectF(x, y, w, h))
    return path


def _band(path, width, round_ends=True):
    pen = QPainterPathStroker()
    pen.setWidth(width)
    pen.setCurveThreshold(.05)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap if round_ends else Qt.PenCapStyle.FlatCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin if round_ends else Qt.PenJoinStyle.MiterJoin)
    return pen.createStroke(path).simplified()


def _lines(*points):
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(*point)
    return path


def _union(*parts):
    whole = QPainterPath()
    for part in parts:
        whole = whole.united(part)
    return whole


def _turned(path, angle, x, y):
    return QTransform().translate(x, y).rotate(angle).translate(-x, -y).map(path)


def _fitted(path, w, h):
    box = path.boundingRect()
    if box.width() <= 0 or box.height() <= 0:
        return path
    fit = QTransform()
    fit.scale(w / box.width(), h / box.height())
    fit.translate(-box.x(), -box.y())
    return fit.map(path)


# ----- arrows ---------------------------------------------------------------------------------------------
def _left(w, h):
    head = min(min(w, h) * .5, w)
    return _poly([(0, h / 2), (head, 0), (head, h * .25), (w, h * .25), (w, h * .75), (head, h * .75), (head, h)])


def _up(w, h):
    head = min(min(w, h) * .5, h)
    return _poly([(w / 2, 0), (w, head), (w * .75, head), (w * .75, h), (w * .25, h), (w * .25, head), (0, head)])


def _down(w, h):
    return QTransform(1, 0, 0, -1, 0, h).map(_up(w, h))


def _both(w, h):
    head = min(min(w, h) * .5, w / 2)
    return _poly([(0, h / 2), (head, 0), (head, h * .25), (w - head, h * .25), (w - head, 0), (w, h / 2),
                  (w - head, h), (w - head, h * .75), (head, h * .75), (head, h)])


def _bent(w, h):
    short = min(w, h)
    band = half = head = short * .25
    lift = half - band / 2
    turn = min(short * .4375, w - head, h - lift)
    inner = max(turn - band, 0)
    path = QPainterPath(QPointF(0, h))
    path.lineTo(0, lift + turn)
    path.arcTo(QRectF(0, lift, 2 * turn, 2 * turn), 180, -90)
    path.lineTo(w - head, lift)
    path.lineTo(w - head, 0)
    path.lineTo(w, half)
    path.lineTo(w - head, 2 * half)
    path.lineTo(w - head, lift + band)
    path.lineTo(band + inner, lift + band)
    if inner:
        path.arcTo(QRectF(band, lift + band, 2 * inner, 2 * inner), 90, 90)
    path.lineTo(band, h)
    path.closeSubpath()
    return path


def _u_turn(w, h):
    short = min(w, h)
    band = half = head = short * .25
    lift = half - band / 2
    tip = h * .75
    neck, right = tip - head, w - lift
    turn = min(short * .4375, right / 2, neck)
    inner = max(turn - band, 0)
    path = QPainterPath(QPointF(0, h))
    path.lineTo(0, turn)
    path.arcTo(QRectF(0, 0, 2 * turn, 2 * turn), 180, -90)
    path.lineTo(right - turn, 0)
    path.arcTo(QRectF(right - 2 * turn, 0, 2 * turn, 2 * turn), 90, -90)
    path.lineTo(right, neck)
    path.lineTo(w, neck)
    path.lineTo(w - half, tip)
    path.lineTo(w - 2 * half, neck)
    path.lineTo(right - band, neck)
    path.lineTo(right - band, band + inner)
    if inner:
        path.arcTo(QRectF(right - band - 2 * inner, band, 2 * inner, 2 * inner), 0, 90)
    path.lineTo(band + inner, band)
    if inner:
        path.arcTo(QRectF(band, band, 2 * inner, 2 * inner), 90, 90)
    path.lineTo(band, h)
    path.closeSubpath()
    return path


# ----- signs of arithmetic --------------------------------------------------------------------------------
def _multiply(w, h):
    bar = _box(-.36745, -.1176, .7349, .2352)
    return _fitted(_union(QTransform().rotate(45).map(bar), QTransform().rotate(-45).map(bar)), w, h)


def _divide(w, h):
    dot = h / 7                                     # its radius, as PowerPoint's
    across = min(dot, w / 2)
    return _union(_box(0, h * (.5 - 1 / 7), w, h * 2 / 7), _oval(w / 2 - across, 0, 2 * across, 2 * dot),
                  _oval(w / 2 - across, h - 2 * dot, 2 * across, 2 * dot))


def _equals(w, h):
    return _union(_box(0, 0, w, h * .4), _box(0, h * .6, w, h * .4))


def _not_equal(w, h):
    thick = h * .2352
    across, lean = min(thick, w * .5), 20            # leaning less in a narrow box, to stay inside it
    while lean and h * math.tan(math.radians(lean)) + across > w:
        lean -= 1
    slope = math.radians(lean)
    length = (h - across * math.sin(slope)) / math.cos(slope)
    slash = _turned(_box(w / 2 - across / 2, h / 2 - length / 2, across, length), lean, w / 2, h / 2)
    return _union(_box(0, h * .206, w, thick), _box(0, h * .5588, w, thick), slash)


def _brace(w, h):
    thick = min(w * .24, h * .12)
    l, r, mid = thick / 2, w - thick / 2, w / 2
    turn = min(mid - l, h * .2)
    path = QPainterPath(QPointF(r, thick / 2))
    path.quadTo(mid, thick / 2, mid, thick / 2 + turn)
    path.lineTo(mid, h / 2 - turn)
    path.quadTo(mid, h / 2, l, h / 2)
    path.quadTo(mid, h / 2, mid, h / 2 + turn)
    path.lineTo(mid, h - thick / 2 - turn)
    path.quadTo(mid, h - thick / 2, r, h - thick / 2)
    return _fitted(_band(path, thick), w, h)


def _bracket(w, h):
    thick = min(w * .3, h * .12)
    return _poly([(0, 0), (w, 0), (w, thick), (thick, thick), (thick, h - thick), (w, h - thick), (w, h), (0, h)])


# ----- solids: their faces stand apart by a thin gap, so one colour is enough -------------------------------
def _cube(w, h):
    deep, gap = min(w, h) * .25, min(w, h) * .022
    x, y = w - deep, deep
    front = _box(0, y + gap, x - gap, h - y - gap)
    top = _poly([(deep, 0), (w - gap, 0), (x - gap, y - gap), (gap, y - gap)])
    side = _poly([(w, gap), (w, h - deep), (x + gap, h), (x + gap, y)])
    path = QPainterPath()
    for face in (front, top, side):
        path.addPath(face)
    return _fitted(path, w, h)


def _cylinder(w, h):
    lid, gap = min(min(w, h) * .25, h / 2), min(w, h) * .03
    body = QPainterPath(QPointF(0, lid / 2 + gap))
    body.arcTo(QRectF(0, gap, w, lid), 180, 180)
    body.lineTo(w, h - lid / 2)
    body.arcTo(QRectF(0, h - lid, w, lid), 0, -180)
    body.closeSubpath()
    path = _oval(0, 0, w, lid)
    path.addPath(body)
    return path


def _cone(w, h):
    base, gap = min(w * .3, h * .3), min(w, h) * .022
    tip, low = (w / 2, 0), h - base / 2
    whole = _lines((0, low), tip, (w, low))
    whole.arcTo(QRectF(0, h - base, w, base), 0, -180)
    whole.closeSubpath()
    # The side in the shade, cut off along a line from the tip.
    cut = _poly([(w / 2 - gap * .2, -h * .02), (w / 2 + gap * .2, -h * .02), (w * .66 + gap, h * 1.02), (w * .66 - gap, h * 1.02)])
    return whole.subtracted(cut)


def _pyramid(w, h):
    gap = min(w, h) * .022
    foot = w * .64
    left = _poly([(w / 2 - gap * .3, 0), (foot - gap, h), (0, h * .84)])
    right = _poly([(w / 2 + gap * .3, 0), (w, h * .8), (foot + gap, h)])
    left.addPath(right)
    return _fitted(left, w, h)


# ----- symbols --------------------------------------------------------------------------------------------
def _pie(w, h):
    path = QPainterPath(QPointF(w / 2, h / 2))
    path.lineTo(w, h / 2)
    path.arcTo(QRectF(0, 0, w, h), 0, -270)
    path.closeSubpath()
    return path


def _star(w, h):
    return _poly([(w / 2 * (1 + (1 if n % 2 == 0 else .75) * math.sin(n * math.pi / 12)),
                   h / 2 * (1 - (1 if n % 2 == 0 else .75) * math.cos(n * math.pi / 12))) for n in range(24)])


def _cloud(_w, _h):
    from app.graphics import vector_path
    return vector_path({"type": "shape", "shape": "cloud", "x": 0, "y": 0, "w": 300, "h": 240})


def _thought(w, h):
    path = _drawing("cloud", _cloud, w, h * .76)
    big, small = min(w, h) * .15, min(w, h) * .09
    path.addPath(_oval(w * .17, h * .93 - big, big, big))
    path.addPath(_oval(w * .06, h - small, small, small))
    return path


def _sun(w, h):
    path = _oval(w * .25, h * .25, w * .5, h * .5)
    side = [(1, .5), (.79823, .57175), (.79823, .42825)]
    corner = [(.85355, .14645), (.76161, .33987), (.66013, .23839)]
    for quarter in range(4):
        for ray in (side, corner):
            points = []
            for x, y in ray:
                for _ in range(quarter):
                    x, y = 1 - y, x
                points.append((x * w, y * h))
            path.addPath(_poly(points))
    return path


def _smiley(w, h):
    face = _oval(0, 0, w, h)
    eye = 2250 / 21600
    for x in (6215 / 21600, 13135 / 21600):
        face = face.subtracted(_oval(x * w, 7570 / 21600 * h, eye * w, eye * h * 1.25))
    smile = QPainterPath(QPointF(23.5, 64))
    smile.quadTo(50, 97, 76.5, 64)
    return face.subtracted(QTransform.fromScale(w / 100, h / 100).map(_band(smile, 5.5)))


def _drop(w, h):
    path = QPainterPath(QPointF(.5, 0))
    path.cubicTo(.62, .2, 1, .42, 1, .65)
    path.cubicTo(1, .85, .78, 1, .5, 1)
    path.cubicTo(.22, 1, 0, .85, 0, .65)
    path.cubicTo(0, .42, .38, .2, .5, 0)
    path.closeSubpath()
    return QTransform.fromScale(w, h).map(path)


def _gear(w, h):
    teeth, points = 8, []
    for n in range(teeth):
        at = n * 2 * math.pi / teeth
        for turn, far in ((-.29, .74), (-.17, 1), (.17, 1), (.29, .74)):
            points.append((math.sin(at + turn) * far, -math.cos(at + turn) * far))
    wheel = _poly([(x * 100, y * 100) for x, y in points]).united(_oval(-77, -77, 154, 154))
    return _fitted(wheel.subtracted(_oval(-33, -33, 66, 66)), w, h)


def _ribbon(w, h):
    drop, gap = h * .2, min(w, h) * .035
    l, r = w * .2, w * .8
    fold = w * .075
    path = _box(l, 0, r - l, h - drop)
    for mirror in (False, True):
        tail = _poly([(0, drop), (l - gap, drop), (l - gap, h - drop + gap), (l + fold, h - drop + gap), (l + fold, h), (0, h), (w * .07, (h + drop) / 2)])
        path.addPath(QTransform(-1, 0, 0, 1, w, 0).map(tail) if mirror else tail)
    return path


def _wave(w, h):
    y, bend = h * .125, h * .125 * 10 / 3
    path = QPainterPath(QPointF(0, y))
    path.cubicTo(w / 3, y - bend, w * 2 / 3, y + bend, w, y)
    path.lineTo(w, h - y)
    path.cubicTo(w * 2 / 3, h - y + bend, w / 3, h - y - bend, 0, h - y)
    path.closeSubpath()
    return path


def _no(w, h):
    band = min(w, h) * .1875
    inside = QPainterPath()
    inside.addEllipse(QRectF(band, band, max(1e-3, w - 2 * band), max(1e-3, h - 2 * band)))
    bar = _turned(_box(-w, h / 2 - band / 2, 3 * w, band), math.degrees(math.atan2(h, w)), w / 2, h / 2)
    return _oval(0, 0, w, h).subtracted(inside.subtracted(bar))


def _note(w, h):
    fold, gap = min(w, h) * .24, min(w, h) * .025
    path = _poly([(0, 0), (w, 0), (w, h - fold - gap), (w - fold - gap, h - fold - gap), (w - fold - gap, h), (0, h)])
    path.addPath(_poly([(w - fold, h - fold), (w, h - fold), (w - fold, h)]))
    return path


def _check(w, h):
    return _fitted(_band(_lines((0, 52), (36, 88), (108, 8)), 24), w, h)


def _question(w, h):
    hook = QPainterPath(QPointF(10, 30))
    hook.cubicTo(10, 12, 20, 6, 33, 6)
    hook.cubicTo(48, 6, 58, 15, 58, 29)
    hook.cubicTo(58, 47, 34, 48, 34, 70)
    path = _band(hook, 17)
    path.addPath(_oval(23.5, 87, 21, 21))
    return _fitted(path, w, h)


def _bulb(w, h):
    glass = QPainterPath(QPointF(32, 88))
    glass.cubicTo(32, 70, 6, 66, 6, 38)
    glass.cubicTo(6, 14, 26, 0, 46, 0)
    glass.cubicTo(66, 0, 86, 14, 86, 38)
    glass.cubicTo(86, 66, 60, 70, 60, 88)
    glass.closeSubpath()
    path = glass
    shine = QPainterPath(QPointF(22, 38))
    shine.cubicTo(22, 25, 32, 16, 44, 15)
    path = path.subtracted(_band(shine, 6))
    path.addPath(_box(30, 95, 32, 10, 5))
    path.addPath(_box(35, 111, 22, 10, 5))
    return _fitted(path, w, h)


def _book(w, h):
    page = QPainterPath(QPointF(62, 14))
    page.cubicTo(50, 3, 26, 0, 4, 4)
    page.quadTo(0, 5, 0, 9)
    page.lineTo(0, 76)
    page.quadTo(0, 81, 5, 80)
    page.cubicTo(28, 77, 48, 80, 62, 91)
    page.closeSubpath()
    for y in (25, 41, 57):
        line = QPainterPath(QPointF(14, y))
        line.cubicTo(26, y - 2, 38, y, 49, y + 5)
        page = page.subtracted(_band(line, 5))
    path = QPainterPath(page)
    path.addPath(QTransform(-1, 0, 0, 1, 129, 0).map(page))
    return _fitted(path, w, h)


def _pencil(w, h):
    # Drawn lying flat with its point to the left, then turned.
    path = QPainterPath()
    path.addPath(_poly([(0, 14), (13, 8.4), (13, 19.6)]))
    path.addPath(_poly([(16.5, 6.8), (34, 0), (34, 28), (16.5, 21.2)]))
    path.addPath(_box(37.5, 0, 62, 12.2))
    path.addPath(_box(37.5, 15.8, 62, 12.2))
    path.addPath(_box(103, 0, 8, 28))
    path.addPath(_box(114.5, 0, 14, 28, 5).united(_box(114.5, 0, 6, 28)))
    return _fitted(QTransform().rotate(-45).map(path), w, h)


def _leaf(w, h):
    blade = QPainterPath(QPointF(100, 0))
    blade.cubicTo(104, 46, 92, 90, 48, 90)
    blade.cubicTo(22, 90, 10, 72, 12, 52)
    blade.cubicTo(15, 14, 58, 8, 100, 0)
    blade.closeSubpath()
    vein = QPainterPath(QPointF(-2, 104))
    vein.cubicTo(14, 74, 40, 50, 70, 34)
    blade = blade.subtracted(_band(vein, 5.5))
    stem = QPainterPath(QPointF(0, 100))
    stem.quadTo(5, 90, 11, 82)
    return _fitted(blade.united(_band(stem, 7)), w, h)


def _pin(w, h):
    path = QPainterPath(QPointF(50, 135))
    path.cubicTo(40, 112, 0, 86, 0, 50)
    path.arcTo(QRectF(0, 0, 100, 100), 180, -180)
    path.cubicTo(100, 86, 60, 112, 50, 135)
    path.closeSubpath()
    return _fitted(path.subtracted(_oval(30, 30, 40, 40)), w, h)


def _trophy(w, h):
    cup = QPainterPath(QPointF(28, 0))
    cup.lineTo(92, 0)
    cup.lineTo(92, 34)
    cup.cubicTo(92, 58, 78, 72, 60, 72)
    cup.cubicTo(42, 72, 28, 58, 28, 34)
    cup.closeSubpath()
    ear = QPainterPath(QPointF(28, 12))
    ear.lineTo(8, 12)
    ear.cubicTo(8, 34, 16, 46, 36, 48)
    ears = _band(ear, 9)
    ears = ears.united(QTransform(-1, 0, 0, 1, 120, 0).map(ears))
    foot = _union(_box(54, 66, 12, 24), _box(42, 86, 36, 9, 3))
    path = _union(cup, ears, foot)
    path.addPath(_box(32, 100, 56, 14, 3))
    return _fitted(path, w, h)


FORMS = {"left arrow": _left, "up arrow": _up, "down arrow": _down, "two-way arrow": _both, "bent arrow": _bent, "u-turn arrow": _u_turn,
         "minus": lambda w, h: _box(0, 0, w, h), "multiply": _multiply, "divide": _divide, "equals": _equals, "not equal": _not_equal,
         "brace": _brace, "bracket": _bracket, "cube": _cube, "cylinder": _cylinder, "cone": _cone, "pyramid": _pyramid,
         "pie": _pie, "twelve-pointed star": _star, "thought bubble": _thought, "sun": _sun, "smiley": _smiley, "water drop": _drop,
         "gear": _gear, "ribbon": _ribbon, "wave": _wave, "no symbol": _no, "note": _note, "check mark": _check,
         "question mark": _question, "light bulb": _bulb, "book": _book, "school pencil": _pencil, "leaf": _leaf,
         "map pin": _pin, "trophy": _trophy}
# These are one drawing pulled to the box; the others are measured for each box.
STRETCHED = {"multiply", "smiley", "gear", "check mark", "question mark", "light bulb", "book", "school pencil", "leaf", "map pin",
             "trophy"}
# PowerPoint leaves room around these signs inside their frame: the share of its frame the sign itself takes.
SIGN_ROOM = {"minus": (.7349, .2352), "equals": (.7349, .588), "divide": (.7349, .8232), "not equal": (.7349, 1),
             "multiply": (.68596, .68596)}
from app.more_shapes import GROUPS as MORE_GROUPS, MORE, PLACES, PULLED     # noqa: E402,F401  (it draws with the tools above)
FORMS.update({name: made[0] for name, made in MORE.items()})
ASPECT.update({name: made[1] for name, made in MORE.items()})
STRETCHED |= PULLED
_drawings, _made = {}, {}


def _drawing(name, make, w, h):
    path = _drawings.get(name)
    if path is None:
        path = _drawings[name] = make(300, 300)
    return _fitted(path, w, h)


def powerpoint_frame(kind, x, y, w, h):
    """The frame PowerPoint needs to draw the shape where this box has it."""
    if kind == "thought bubble":
        return x, y, w, h * .76                 # its bubbles hang outside the frame
    if kind in PLACES:
        left, top, wide, tall = PLACES[kind]
        return x - left * w / wide, y - top * h / tall, w / wide, h / tall
    across, down = SIGN_ROOM.get(kind, (1, 1))
    return x + w / 2 - w / across / 2, y + h / 2 - h / down / 2, w / across, h / down


def box_from_powerpoint(kind, x, y, w, h):
    if kind == "thought bubble":
        return x, y, w, h / .76
    if kind in PLACES:
        left, top, wide, tall = PLACES[kind]
        return x + left * w, y + top * h, w * wide, h * tall
    across, down = SIGN_ROOM.get(kind, (1, 1))
    return x + w / 2 - w * across / 2, y + h / 2 - h * down / 2, w * across, h * down


def outline(kind, w, h):
    """The outline at 0, 0 in a box w wide and h tall. Kept, since the unions are slow to make and drawing asks often."""
    w, h = max(1e-3, abs(float(w))), max(1e-3, abs(float(h)))
    key = kind, round(w, 2), round(h, 2)
    path = _made.get(key)
    if path is None:
        # At a good size whatever the box is: joins and cut-outs are only as smooth as the size they are made at.
        grow = 1.0 if kind in STRETCHED else max(1.0, 240 / max(w, h))
        path = _drawing(kind, FORMS[kind], w, h) if kind in STRETCHED else FORMS[kind](w * grow, h * grow)
        if grow > 1:
            path = QTransform.fromScale(1 / grow, 1 / grow).map(path)
        path.setFillRule(Qt.FillRule.OddEvenFill)
        if len(_made) > 400:
            _made.clear()
        _made[key] = path
    return QPainterPath(path)
