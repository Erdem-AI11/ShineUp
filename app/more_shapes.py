"""The second lot of ready-made shapes: cut and rounded rectangles, arrows, the flowchart signs, stars, banners and
callouts. The measures are PowerPoint's own where it has the same shape; app/shape_forms.py draws and keeps them."""
import math

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath, QTransform

from app.shape_forms import _band, _box, _brace, _bracket, _fitted, _oval, _poly, _ribbon, _turned, _union, _wave

GAP = .022              # the thin space that stands for an inner line, as a share of the shorter side


def _path(start, *steps):
    """Straight steps (x, y), curves (x1, y1, x2, y2, x, y) and arcs ('arc', x, y, w, h, start, sweep) in one outline."""
    path = QPainterPath(QPointF(*start))
    for step in steps:
        if step[0] == "arc":
            path.arcTo(QRectF(*step[1:5]), step[5], step[6])
        elif len(step) == 6:
            path.cubicTo(*step)
        else:
            path.lineTo(*step)
    path.closeSubpath()
    return path


def _flip(path, w=None, h=None):
    return QTransform(-1 if w else 1, 0, 0, -1 if h else 1, w or 0, h or 0).map(path)


def _quarter(make):
    """The same drawing turned from pointing right to pointing down."""
    return lambda w, h: QTransform(0, 1, 1, 0, 0, 0).map(make(h, w))


# ----- rectangles with other corners ----------------------------------------------------------------------------
def _corners(cuts, rounds=()):
    """cuts and rounds name the corners (0 top left, clockwise) that are cut off or rounded by a sixth of the shorter side."""
    def make(w, h):
        c = min(w, h) / 6
        spots = (((0, c), (c, 0), (0, 0, 2 * c, 2 * c), 180), ((w - c, 0), (w, c), (w - 2 * c, 0, 2 * c, 2 * c), 90),
                 ((w, h - c), (w - c, h), (w - 2 * c, h - 2 * c, 2 * c, 2 * c), 0), ((c, h), (0, h - c), (0, h - 2 * c, 2 * c, 2 * c), 270))
        whole, steps = ((0, 0), (w, 0), (w, h), (0, h)), []
        for n, (come, leave, box, angle) in enumerate(spots):
            if n in cuts:
                steps += [come, leave]
            elif n in rounds:
                steps += [come, ("arc", *box, angle, -90)]
            else:
                steps.append(whole[n])
        return _path(steps[0], *steps[1:])
    return make


def _plaque(w, h):
    c = min(w, h) / 6
    path = _box(0, 0, w, h)
    for x, y in ((0, 0), (w, 0), (w, h), (0, h)):
        path = path.subtracted(_oval(x - c, y - c, 2 * c, 2 * c))
    return path


def _frame(w, h):
    c = min(w, h) / 8
    path = _box(0, 0, w, h)
    path.addRect(QRectF(c, c, w - 2 * c, h - 2 * c))
    return path


def _half_frame(w, h):
    c = min(w, h) / 3
    return _poly([(0, 0), (w, 0), (w - c * w / h, c), (c, c), (c, h - c * h / w), (0, h)])


def _corner(w, h):
    c = min(w, h) / 2
    return _poly([(0, 0), (c, 0), (c, h - c), (w, h - c), (w, h), (0, h)])


def _stripe(w, h):
    return _poly([(0, h / 2), (w / 2, 0), (w, 0), (0, h)])


def _tear(w, h):
    return _path((0, h / 2), ("arc", 0, 0, w, h, 180, -90), (w * 2 / 3, 0, w * 5 / 6, 0, w, 0), (w, h / 6, w, h / 3, w, h / 2),
                 ("arc", 0, 0, w, h, 0, -180))


def _chord(w, h):
    wide = w / ((1 + math.sqrt(.5)) / 2)
    return _path((wide / 2, 0), ("arc", 0, 0, wide, h, 90, 225))


def _arch(w, h):
    c = min(w, 2 * h) / 4
    return _path((0, h), ("arc", 0, 0, w, 2 * h, 180, -180), (w - c, h), ("arc", c, c, w - 2 * c, 2 * h - 2 * c, 0, 180))


def _many_sided(corners, turn=0.0):
    points = [(math.sin(2 * math.pi * (n + turn) / corners), -math.cos(2 * math.pi * (n + turn) / corners)) for n in range(corners)]
    return lambda w, h: _fitted(_poly([(x * 100, y * 100) for x, y in points]), w, h)


def _bevel(w, h):
    c, g = min(w, h) / 8, min(w, h) * GAP / 2
    path = _box(c + g, c + g, w - 2 * c - 2 * g, h - 2 * c - 2 * g)
    for face in ([(g * 2, 0), (w - g * 2, 0), (w - c - g, c - g), (c + g, c - g)], [(g * 2, h), (w - g * 2, h), (w - c - g, h - c + g), (c + g, h - c + g)],
                 [(0, g * 2), (c - g, c + g), (c - g, h - c - g), (0, h - g * 2)], [(w, g * 2), (w - c + g, c + g), (w - c + g, h - c - g), (w, h - g * 2)]):
        path.addPath(_poly(face))
    return path


def _pair(one):
    """The left sign and its mirror image at the two ends."""
    def make(w, h):
        side = min(w * .3, h * (.3 if one is _brace else .16))
        path = one(side, h)
        path.addPath(_flip(one(side, h), w))
        return path
    return make


# ----- arrows ---------------------------------------------------------------------------------------------------
def _up_down(w, h):
    head = min(min(w, h) * .5, h / 2)
    return _poly([(w / 2, 0), (w, head), (w * .75, head), (w * .75, h - head), (w, h - head), (w / 2, h), (0, h - head), (w * .25, h - head),
                  (w * .25, head), (0, head)])


def _quad(w, h):
    a = min(w, h) * .225
    b, cx, cy = a / 2, w / 2, h / 2
    return _poly([(0, cy), (a, cy - a), (a, cy - b), (cx - b, cy - b), (cx - b, a), (cx - a, a), (cx, 0), (cx + a, a), (cx + b, a),
                  (cx + b, cy - b), (w - a, cy - b), (w - a, cy - a), (w, cy), (w - a, cy + a), (w - a, cy + b), (cx + b, cy + b),
                  (cx + b, h - a), (cx + a, h - a), (cx, h), (cx - a, h - a), (cx - b, h - a), (cx - b, cy + b), (a, cy + b), (a, cy + a)])


def _three_way(w, h):
    a = min(w, h) * .25
    b, cx, low = a / 2, w / 2, h - a
    return _poly([(0, low), (a, low - a), (a, low - b), (cx - b, low - b), (cx - b, a), (cx - a, a), (cx, 0), (cx + a, a), (cx + b, a),
                  (cx + b, low - b), (w - a, low - b), (w - a, low - a), (w, low), (w - a, h), (w - a, low + b), (a, low + b), (a, h)])


def _left_up(w, h):
    a = min(w, h) * .25
    b, x, y = a / 2, w - a, h - a
    return _poly([(0, y), (a, y - a), (a, y - b), (x - b, y - b), (x - b, a), (x - a, a), (x, 0), (w, a), (x + b, a), (x + b, y + b),
                  (a, y + b), (a, h)])


def _bent_up(w, h):
    a = min(w, h) * .25
    b, x = a / 2, w - a
    return _poly([(0, h - a), (x - b, h - a), (x - b, a), (x - a, a), (x, 0), (w, a), (x + b, a), (x + b, h), (0, h)])


def _striped(w, h):
    s = min(w, h)
    head = min(s * .5, w * .8)
    path = _box(0, h * .25, s / 32, h * .5)
    path.addPath(_box(s / 16, h * .25, s / 16, h * .5))
    path.addPath(_poly([(s * 5 / 32, h * .25), (w - head, h * .25), (w - head, 0), (w, h / 2), (w - head, h), (w - head, h * .75), (s * 5 / 32, h * .75)]))
    return path


def _notched(w, h):
    head = min(w, h) * .5
    return _poly([(0, h * .25), (w - head, h * .25), (w - head, 0), (w, h / 2), (w - head, h), (w - head, h * .75), (0, h * .75),
                  (head * .5, h / 2)])


def _home(w, h):
    head = min(min(w, h) * .5, w)
    return _poly([(0, 0), (w - head, 0), (w, h / 2), (w - head, h), (0, h)])


def _called(w, h):
    """A box with an arrow to the right."""
    s, y = min(w, h), h / 2
    a, b, x = s * .25, s * .125, w * .64977
    x = min(x, w - a)
    return _poly([(0, 0), (x, 0), (x, y - b), (w - a, y - b), (w - a, y - a), (w, y), (w - a, y + a), (w - a, y + b), (x, y + b), (x, h), (0, h)])


def _called_both(w, h):
    s, y = min(w, h), h / 2
    a, b = s * .25, s * .125
    x = max(w * (1 - .48123) / 2, a)
    return _poly([(0, y), (a, y - a), (a, y - b), (x, y - b), (x, 0), (w - x, 0), (w - x, y - b), (w - a, y - b), (w - a, y - a), (w, y),
                  (w - a, y + a), (w - a, y + b), (w - x, y + b), (w - x, h), (x, h), (x, y + b), (a, y + b), (a, y + a)])


def _called_four(w, h):
    s, cx, cy = min(w, h), w / 2, h / 2
    a, b = s * .18515, s * .18515 / 2
    x, y = max(w * (1 - .48123) / 2, a), max(h * (1 - .48123) / 2, a)
    return _poly([(0, cy), (a, cy - a), (a, cy - b), (x, cy - b), (x, y), (cx - b, y), (cx - b, a), (cx - a, a), (cx, 0), (cx + a, a),
                  (cx + b, a), (cx + b, y), (w - x, y), (w - x, cy - b), (w - a, cy - b), (w - a, cy - a), (w, cy), (w - a, cy + a),
                  (w - a, cy + b), (w - x, cy + b), (w - x, h - y), (cx + b, h - y), (cx + b, h - a), (cx + a, h - a), (cx, h), (cx - a, h - a),
                  (cx - b, h - a), (cx - b, h - y), (x, h - y), (x, cy + b), (a, cy + b), (a, cy + a)])


def _curved(w, h):
    """An arc from the bottom left over the top, coming down in an arrow head at the right."""
    s = min(w, h)
    band = half = head = s * .25
    foot = h - head
    right = w - half + band / 2                      # the outer edge where the head begins
    middle = right / 2 - band / 2                    # half the width of each arc
    tail = _path((0, h), ("arc", 0, 0, 2 * middle, 2 * h, 180, -90), (band + middle, 0), ("arc", band, 0, 2 * middle, 2 * h, 90, 90))
    stop = math.degrees(math.asin(head / h))
    near = (right - 2 * middle - band, 0, 2 * middle, 2 * h)
    sweep = _path((middle, 0), (right - middle, 0), ("arc", near[0] + band, 0, 2 * middle, 2 * h, 90, stop - 90), (w, foot), (w - half, h),
                  (w - 2 * half, foot), (near[0] + middle + middle * math.cos(math.radians(stop)), foot), ("arc", *near, stop, 90 - stop))
    return _fitted(tail.united(sweep), w, h)


def _circular(_w, _h):
    ring = QPainterPath()
    ring.arcMoveTo(QRectF(-80, -80, 160, 160), 200)
    ring.arcTo(QRectF(-80, -80, 160, 160), 200, -262)
    end = math.radians(200 - 262)
    out, on = (math.cos(end), -math.sin(end)), (math.sin(end), math.cos(end))      # away from the middle; the way it runs
    x, y = 80 * out[0], 80 * out[1]
    head = _poly([(x + out[0] * 40, y + out[1] * 40), (x + on[0] * 52, y + on[1] * 52), (x - out[0] * 40, y - out[1] * 40)])
    return _union(_band(ring, 34, False), head)


# ----- the signs of a flowchart ----------------------------------------------------------------------------------
def _data(w, h):
    return _poly([(w / 5, 0), (w, 0), (w * 4 / 5, h), (0, h)])


def _predefined(w, h):
    g = min(w, h) * GAP / 2
    path = _box(0, 0, w / 8 - g, h)
    path.addRect(QRectF(w / 8 + g, 0, w * 3 / 4 - 2 * g, h))
    path.addRect(QRectF(w * 7 / 8 + g, 0, w / 8 - g, h))
    return path


def _internal(w, h):
    g = min(w, h) * GAP / 2
    path = QPainterPath()
    for x, wide in ((0, w / 8 - g), (w / 8 + g, w * 7 / 8 - g)):
        for y, tall in ((0, h / 8 - g), (h / 8 + g, h * 7 / 8 - g)):
            path.addRect(QRectF(x, y, wide, tall))
    return path


def _document(w, h):
    return _fitted(_path((0, 0), (w, 0), (w, .8015 * h), (w / 2, .8015 * h, w / 2, 1.1077 * h, 0, .9339 * h)), w, h)


def _documents(w, h):
    g = min(w, h) * .03
    sheet = lambda: _document(w * .86, h * .83)
    front = sheet().translated(0, h * .17)
    path = QPainterPath()
    cover = front
    path.addPath(front)
    for n in (1, 2):
        behind = sheet().translated(w * .07 * n, h * (.17 - .085 * n))
        wall = _band(cover, 2 * g, True).united(cover)
        path.addPath(behind.subtracted(wall))
        cover = cover.united(behind)
    return _fitted(path, w, h)


def _terminator(w, h):
    r = w * .16088
    return _path((r, 0), (w - r, 0), ("arc", w - 2 * r, 0, 2 * r, h, 90, -180), (r, h), ("arc", 0, 0, 2 * r, h, 270, -180))


def _preparation(w, h):
    return _poly([(0, h / 2), (w / 5, 0), (w * 4 / 5, 0), (w, h / 2), (w * 4 / 5, h), (w / 5, h)])


def _collate(w, h):
    path = _poly([(0, 0), (w, 0), (w / 2, h / 2)])
    path.addPath(_poly([(w / 2, h / 2), (w, h), (0, h)]))
    return path


def _sort(w, h):
    g = min(w, h) * GAP / 2
    path = _poly([(g * w / h, h / 2 - g), (w / 2, 0), (w - g * w / h, h / 2 - g)])
    path.addPath(_poly([(g * w / h, h / 2 + g), (w - g * w / h, h / 2 + g), (w / 2, h)]))
    return _fitted(path, w, h)


def _stored(w, h):
    r = w / 6
    return _path((r, 0), (w, 0), ("arc", w - r, 0, 2 * r, h, 90, 180), (r, h), ("arc", 0, 0, 2 * r, h, 270, -180))


def _delay(w, h):
    return _path((0, 0), (w / 2, 0), ("arc", 0, 0, w, h, 90, -180), (0, h))


def _display(w, h):
    r = w / 6
    return _path((0, h / 2), (r, 0), (w - r, 0), ("arc", w - 2 * r, 0, 2 * r, h, 90, -180), (r, h))


def _tape(w, h):
    foot = h * .8536
    turn = math.degrees(math.acos((foot - h / 2) / (h / 2)))
    return _path((w / 2, h), ("arc", 0, 0, w, h, 270, -(360 - turn)), (w, foot), (w, h))


def _drum(w, h):
    r, g = w / 6, min(w, h) * GAP
    path = _oval(w - 2 * r, 0, 2 * r, h)
    path.addPath(_path((r, 0), (w - r - g, 0), ("arc", w - 2 * r - g, 0, 2 * r, h, 90, 180), (r, h), ("arc", 0, 0, 2 * r, h, 270, -180)))
    return path


def _disk(w, h):
    r, g = h / 6, min(w, h) * GAP
    path = _oval(0, 0, w, 2 * r)
    path.addPath(_path((0, r + g), ("arc", 0, g, w, 2 * r, 180, 180), (w, h - r), ("arc", 0, h - 2 * r, w, 2 * r, 0, -180)))
    return path


def _crossed(turn):
    def make(w, h):
        g = min(w, h) * GAP * 1.4
        cross = _union(_box(w / 2 - g / 2, -h, g, 3 * h), _box(-w, h / 2 - g / 2, 3 * w, g))
        if turn:
            cross = _turned(cross, 45, w / 2, h / 2)
        return _oval(0, 0, w, h).subtracted(cross)
    return make


def _punched_tape(w, h):
    return _path((0, h / 10), ("arc", 0, 0, w / 2, h / 5, 180, 180), ("arc", w / 2, 0, w / 2, h / 5, 180, -180), (w, h * .9),
                 ("arc", w / 2, h * .8, w / 2, h / 5, 0, 180), ("arc", 0, h * .8, w / 2, h / 5, 0, -180))


# ----- stars, bursts and banners ---------------------------------------------------------------------------------
def _rays(tips, inner):
    points = [(math.sin(math.pi * n / tips) * (1 if n % 2 == 0 else inner), -math.cos(math.pi * n / tips) * (1 if n % 2 == 0 else inner))
              for n in range(2 * tips)]
    return lambda w, h: _fitted(_poly([(x * 100, y * 100) for x, y in points]), w, h)


def _listed(points):
    return lambda w, h: _fitted(_poly(points), w, h)


_BANG = ((10800, 5800), (14522, 0), (14155, 5325), (18380, 4457), (16702, 7315), (21097, 8137), (17607, 10475), (21600, 13290), (16837, 12942),
         (18145, 18095), (14020, 14457), (13247, 19737), (10532, 14935), (8485, 21600), (7715, 15627), (4762, 17617), (5667, 13937), (135, 14587),
         (3722, 11775), (0, 8615), (4627, 7617), (370, 2295), (7312, 6320), (8352, 2295))
_BLAST = ((11462, 4342), (14790, 0), (14525, 5777), (18007, 3172), (16380, 6532), (21600, 6645), (16985, 9402), (18270, 11290), (16380, 12310),
          (18877, 15632), (14640, 14350), (14942, 17370), (12180, 15935), (11612, 18842), (9872, 17370), (8700, 19712), (7527, 18125), (4917, 21600),
          (4805, 18240), (1285, 17825), (3330, 15370), (0, 12877), (3935, 11592), (1172, 8270), (5372, 7817), (4502, 3625), (8550, 6382), (9722, 1887))


def _scroll(w, h):
    """A sheet rolled up at its left and right ends."""
    c, g = min(w, h) / 8, min(w, h) * GAP
    path = _box(0, c, 2 * c, h - c, c)
    path.addPath(_box(2 * c + g, c, w - 4 * c - 2 * g, h - 2 * c))
    path.addPath(_box(w - 2 * c, 0, 2 * c, h - c, c))
    return path


def _two_waves(w, h):
    y, bend = h / 16, h / 16 * 10 / 3
    return _path((0, y), (w / 6, y - bend, w / 3, y + bend, w / 2, y), (w * 2 / 3, y - bend, w * 5 / 6, y + bend, w, y), (w, h - y),
                 (w * 5 / 6, h - y + bend, w * 2 / 3, h - y - bend, w / 2, h - y), (w / 3, h - y + bend, w / 6, h - y - bend, 0, h - y))


def _bent_ribbon(w, h):
    """The ribbon with a sagging middle."""
    g, drop = min(w, h) * .03, h * .18
    l, r, sag = w * .2, w * .8, h * .3
    band = h - drop - sag * .5
    middle = _path((l, 0), (w * .4, sag * .67, w * .6, sag * .67, r, 0), (r, band), (w * .6, band + sag * .67, w * .4, band + sag * .67, l, band))
    tail = _poly([(0, drop), (l - g, drop + h * .06), (l - g, band + g * 1.4), (l + w * .07, band + g * 1.4 + h * .05), (l + w * .07, h), (0, h - h * .1),
                  (w * .07, (h + drop) / 2)])
    whole = QPainterPath(middle)
    for one in (tail, _flip(tail, w)):
        whole.addPath(one.subtracted(_band(middle, 2 * g).united(middle)))
    return _fitted(whole, w, h)


def _two_way_ribbon(w, h):
    a, lift = min(min(w, h) * .5, w * .3), h / 6
    half = (h - lift) / 2
    t, g = half * .5, min(w, h) * GAP
    left = _poly([(0, half), (a, 0), (a, half - t), (w / 2 + w / 32, half - t), (w / 2 + w / 32, half + t), (a, half + t), (a, 2 * half)])
    right = _flip(_flip(left, w), None, h)
    path = QPainterPath(left)
    path.addPath(right.subtracted(_band(left, 2 * g, False).united(left)))
    return _fitted(path, w, h)


# ----- callouts --------------------------------------------------------------------------------------------------
TAIL = .125              # how far PowerPoint's own tail hangs below its frame


def _talk_box(w, h):
    low = h / (1 + TAIL)
    return _poly([(0, 0), (w, 0), (w, low), (w * 5 / 12, low), (w * .29167, h), (w / 6, low), (0, low)])


def _talk_oval(w, h):
    low = h / (1 + TAIL)
    tip = (w * .29167, h)
    dx, dy = -.20833 * w, .625 * low
    angle = math.atan2(dy * w, dx * low)
    points = [(w / 2 + w / 2 * math.cos(angle + turn), low / 2 + low / 2 * math.sin(angle + turn)) for turn in (-math.radians(11), math.radians(11))]
    return _oval(0, 0, w, low).united(_poly([points[0], tip, points[1]]))


# ----- a few more things to draw with ----------------------------------------------------------------------------
def _house(w, h):
    return _path((w / 2, 0), (w, h * .46), (w * .87, h * .46), (w * .87, h), (w * .6, h), (w * .6, h * .64), (w * .4, h * .64), (w * .4, h),
                 (w * .13, h), (w * .13, h * .46), (0, h * .46))


def _flag(w, h):
    pole = _box(0, 0, w * .07, h, w * .035)
    pole.addPath(_wave(w * .88, h * .66).translated(w * .12, h * .02))
    return pole


def _shield(w, h):
    half = w / 2
    return _path((half, 0), (w * .66, h * .1, w * .83, h * .14, w, h * .14), (w, h * .6, w * .84, h * .86, half, h),
                 (w * .16, h * .86, 0, h * .6, 0, h * .14), (w * .17, h * .14, w * .34, h * .1, half, 0))


def _crown(w, h):
    path = _poly([(0, h * .14), (w * .27, h * .42), (w / 2, 0), (w * .73, h * .42), (w, h * .14), (w * .9, h * .76), (w * .1, h * .76)])
    path.addPath(_box(w * .1, h * .84, w * .8, h * .16))
    return path


def _bell(_w, _h):
    path = _path((50, 0), (54, 0, 57, 3, 57, 8), (74, 12, 82, 26, 82, 44), (82, 66, 88, 72, 98, 82), (2, 82), (12, 72, 18, 66, 18, 44),
                 (18, 26, 26, 12, 43, 8), (43, 3, 46, 0, 50, 0))
    path.addPath(_path((36, 88), (64, 88), (62, 104, 38, 104, 36, 88)))
    return path


def _key(_w, _h):
    ring = _oval(0, 0, 56, 56).subtracted(_oval(16, 20, 16, 16))
    return _union(ring, _poly([(50, 21), (128, 21), (136, 28), (128, 36), (122, 36), (122, 48), (110, 48), (110, 36), (102, 36), (102, 44),
                               (92, 44), (92, 36), (50, 36)]))


def _puzzle(_w, _h):
    path = _box(0, 22, 78, 78)
    path = path.united(_oval(27, 0, 24, 24)).united(_box(33, 14, 12, 12))
    path = path.united(_oval(76, 49, 24, 24)).united(_box(74, 55, 12, 12))
    path = path.subtracted(_oval(2, 49, 24, 24).united(_box(-4, 55, 12, 12)))
    return path.subtracted(_oval(27, 74, 24, 24).united(_box(33, 92, 12, 12)))


def _funnel(w, h):
    lid = h * .24
    path = _path((0, lid / 2), ("arc", 0, 0, w, lid, 180, -180), (w * .6, h * .72), (w * .6, h - h * .05), ("arc", w * .4, h * .9, w * .2, h * .1, 0, -180),
                 (w * .4, h * .72))
    return path.subtracted(_oval(w * .07, lid * .16, w * .86, lid * .68))


# name: (drawing, width for height, PowerPoint's name, does PowerPoint's own look the same)
MORE = {
    "one cut corner": (_corners((1,)), 1.7, "SNIP_1_RECTANGLE", True), "two cut corners": (_corners((0, 1)), 1.7, "SNIP_2_SAME_RECTANGLE", True),
    "cut across": (_corners((1, 3)), 1.7, "SNIP_2_DIAG_RECTANGLE", True), "cut and round": (_corners((1,), (0,)), 1.7, "SNIP_ROUND_RECTANGLE", True),
    "one round corner": (_corners((), (1,)), 1.7, "ROUND_1_RECTANGLE", True), "two round corners": (_corners((), (0, 1)), 1.7, "ROUND_2_SAME_RECTANGLE", True),
    "round across": (_corners((), (0, 2)), 1.7, "ROUND_2_DIAG_RECTANGLE", True), "plaque": (_plaque, 1.6, "PLAQUE", True),
    "frame": (_frame, 1.4, "FRAME", True), "half frame": (_half_frame, 1, "HALF_FRAME", True), "l shape": (_corner, 1, "CORNER", True),
    "diagonal stripe": (_stripe, 1, "DIAGONAL_STRIPE", True), "bevel": (_bevel, 1.4, "BEVEL", False),
    "heptagon": (_many_sided(7), 1, "HEPTAGON", True), "decagon": (_many_sided(10, .5), 1, "DECAGON", True),
    "dodecagon": (_many_sided(12, .5), 1, "DODECAGON", True), "teardrop": (_tear, 1, "TEAR", True), "chord": (_chord, .86, "CHORD", True),
    "arch": (_arch, 2, "BLOCK_ARC", True), "funnel": (_funnel, 1.1, "FUNNEL", False),

    "right bracket": (lambda w, h: _flip(_bracket(w, h), w), .3, "RIGHT_BRACKET", False), "bracket pair": (_pair(_bracket), 1.3, "DOUBLE_BRACKET", False),
    "right brace": (lambda w, h: _flip(_brace(w, h), w), .3, "RIGHT_BRACE", False), "brace pair": (_pair(_brace), 1.4, "DOUBLE_BRACE", False),

    "up-down arrow": (_up_down, .5, "UP_DOWN_ARROW", True), "four-way arrow": (_quad, 1, "QUAD_ARROW", True),
    "three-way arrow": (_three_way, 1.3, "LEFT_RIGHT_UP_ARROW", True), "corner arrow": (_left_up, 1, "LEFT_UP_ARROW", True),
    "bent-up arrow": (_bent_up, 1.2, "BENT_UP_ARROW", True), "striped arrow": (_striped, 1.7, "STRIPED_RIGHT_ARROW", True),
    "notched arrow": (_notched, 1.7, "NOTCHED_RIGHT_ARROW", True), "signpost": (_home, 1.7, "PENTAGON", True),
    "arrow curving down": (_curved, 1.7, "CURVED_DOWN_ARROW", False), "arrow curving up": (lambda w, h: _flip(_curved(w, h), None, h), 1.7, "CURVED_UP_ARROW", False),
    "arrow curving right": (_quarter(_curved), .6, "CURVED_RIGHT_ARROW", False),
    "arrow curving left": (lambda w, h: _flip(_quarter(_curved)(w, h), w), .6, "CURVED_LEFT_ARROW", False), "round arrow": (_circular, 1, "CIRCULAR_ARROW", False),
    "box with right arrow": (_called, 1.5, "RIGHT_ARROW_CALLOUT", True), "box with left arrow": (lambda w, h: _flip(_called(w, h), w), 1.5, "LEFT_ARROW_CALLOUT", True),
    "box with down arrow": (_quarter(_called), 1, "DOWN_ARROW_CALLOUT", True),
    "box with up arrow": (lambda w, h: _flip(_quarter(_called)(w, h), None, h), 1, "UP_ARROW_CALLOUT", True),
    "box with two arrows": (_called_both, 1.8, "LEFT_RIGHT_ARROW_CALLOUT", True), "box with four arrows": (_called_four, 1, "QUAD_ARROW_CALLOUT", True),

    "flow data": (_data, 1.5, "FLOWCHART_DATA", True), "flow subprocess": (_predefined, 1.5, "FLOWCHART_PREDEFINED_PROCESS", False),
    "flow internal storage": (_internal, 1.4, "FLOWCHART_INTERNAL_STORAGE", False), "flow document": (_document, 1.5, "FLOWCHART_DOCUMENT", True),
    "flow documents": (_documents, 1.4, "FLOWCHART_MULTIDOCUMENT", False), "flow start or end": (_terminator, 2.6, "FLOWCHART_TERMINATOR", True),
    "flow preparation": (_preparation, 1.7, "FLOWCHART_PREPARATION", True),
    "flow manual input": (lambda w, h: _poly([(0, h / 5), (w, 0), (w, h), (0, h)]), 1.5, "FLOWCHART_MANUAL_INPUT", True),
    "flow manual operation": (lambda w, h: _poly([(0, 0), (w, 0), (w * .8, h), (w * .2, h)]), 1.4, "FLOWCHART_MANUAL_OPERATION", True),
    "flow off-page": (lambda w, h: _poly([(0, 0), (w, 0), (w, h * .8), (w / 2, h), (0, h * .8)]), 1, "FLOWCHART_OFFPAGE_CONNECTOR", True),
    "flow card": (lambda w, h: _poly([(w / 5, 0), (w, 0), (w, h), (0, h), (0, h / 5)]), 1.4, "FLOWCHART_CARD", True),
    "flow punched tape": (_punched_tape, 1.4, "FLOWCHART_PUNCHED_TAPE", True), "flow junction": (_crossed(True), 1, "FLOWCHART_SUMMING_JUNCTION", False),
    "flow or": (_crossed(False), 1, "FLOWCHART_OR", False), "flow collate": (_collate, .8, "FLOWCHART_COLLATE", True),
    "flow sort": (_sort, .9, "FLOWCHART_SORT", False), "flow merge": (lambda w, h: _poly([(0, 0), (w, 0), (w / 2, h)]), 1.15, "FLOWCHART_MERGE", True),
    "flow stored data": (_stored, 1.5, "FLOWCHART_STORED_DATA", True), "flow delay": (_delay, 1.2, "FLOWCHART_DELAY", True),
    "flow tape": (_tape, 1, "FLOWCHART_SEQUENTIAL_ACCESS_STORAGE", True), "flow disk": (_disk, 1.1, "FLOWCHART_MAGNETIC_DISK", False),
    "flow drum": (_drum, 1.5, "FLOWCHART_DIRECT_ACCESS_STORAGE", False), "flow display": (_display, 1.5, "FLOWCHART_DISPLAY", True),

    "six-pointed star": (_rays(6, .57735), .866, "STAR_6_POINT", True), "seven-pointed star": (_rays(7, .69202), 1, "STAR_7_POINT", True),
    "ten-pointed star": (_rays(10, .85066), 1, "STAR_10_POINT", True), "sixteen-pointed star": (_rays(16, .75), 1, "STAR_16_POINT", True),
    "twenty-four-pointed star": (_rays(24, .75), 1, "STAR_24_POINT", True), "thirty-two-pointed star": (_rays(32, .75), 1, "STAR_32_POINT", True),
    "explosion": (_listed(_BANG), 1.1, "EXPLOSION1", True), "big explosion": (_listed(_BLAST), 1.1, "EXPLOSION2", True),
    "down ribbon": (lambda w, h: _flip(_ribbon(w, h), None, h), 2.6, "DOWN_RIBBON", False),
    "curved ribbon": (_bent_ribbon, 2.4, "CURVED_DOWN_RIBBON", False),
    "curved up ribbon": (lambda w, h: _flip(_bent_ribbon(w, h), None, h), 2.4, "CURVED_UP_RIBBON", False),
    "two-way ribbon": (_two_way_ribbon, 2.4, "LEFT_RIGHT_RIBBON", False), "double wave": (_two_waves, 1.8, "DOUBLE_WAVE", True),
    "scroll": (_scroll, 1.6, "HORIZONTAL_SCROLL", False), "tall scroll": (_quarter(_scroll), .8, "VERTICAL_SCROLL", False),

    "square speech bubble": (_talk_box, 1.6, "RECTANGULAR_CALLOUT", True), "round speech bubble": (_talk_oval, 1.5, "OVAL_CALLOUT", True),

    "house": (_house, 1.1, None, False), "flag": (_flag, 1.1, None, False), "shield": (_shield, .84, None, False), "crown": (_crown, 1.3, None, False),
    "bell": (_bell, .94, None, False), "key": (_key, 2.3, None, False), "puzzle piece": (_puzzle, 1, None, False),
}
# Where a shape does not fill PowerPoint's frame: the left, top, width and height it takes there, as shares of it.
PLACES = {"chord": (0, 0, (1 + math.sqrt(.5)) / 2, 1), "arch": (0, 0, 1, .5), "flow document": (0, 0, 1, .9716),
          "square speech bubble": (0, 0, 1, 1 + TAIL), "round speech bubble": (0, 0, 1, 1 + TAIL)}
# These are one drawing pulled to the box.
PULLED = {"round arrow", "bell", "key", "puzzle piece"}
GROUPS = (
    ("Basic shapes", ("heptagon", "decagon", "dodecagon", "teardrop", "chord", "arch", "frame", "half frame", "l shape", "diagonal stripe",
                      "plaque", "bevel", "one cut corner", "two cut corners", "cut across", "cut and round", "one round corner",
                      "two round corners", "round across")),
    ("Arrows", ("up-down arrow", "three-way arrow", "four-way arrow", "corner arrow", "bent-up arrow", "striped arrow", "notched arrow", "signpost",
                "arrow curving right", "arrow curving left", "arrow curving up", "arrow curving down", "round arrow", "box with right arrow",
                "box with left arrow", "box with up arrow", "box with down arrow", "box with two arrows", "box with four arrows")),
    ("Math", ("right bracket", "bracket pair", "right brace", "brace pair")),
    ("Solids", ()),
    ("Flowchart", tuple(name for name in MORE if name.startswith("flow "))),
    ("Stars and banners", ("six-pointed star", "seven-pointed star", "ten-pointed star", "sixteen-pointed star", "twenty-four-pointed star",
                           "thirty-two-pointed star", "explosion", "big explosion", "down ribbon", "curved ribbon", "curved up ribbon",
                           "two-way ribbon", "double wave", "scroll", "tall scroll")),
    ("Symbols", ("square speech bubble", "round speech bubble", "house", "flag", "shield", "crown", "bell", "key", "puzzle piece", "funnel")))
