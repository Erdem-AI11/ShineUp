"""PowerPoint's shapes with measures of their own (a thin ring, a star with short tips) and drawn ones (freeforms), for reading
.pptx files. Both become an outline kept in the object: item["shape"] = "outline", item["outline_path"] = "M x y L x y
C x y x y x y Z" as shares of its box, so it can be pulled, coloured and animated like every other shape."""
import math
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QTransform

from app.shape_forms import _poly


# ----- the outline in an object ------------------------------------------------------------------------------
def to_text(path, w, h):
    w, h = max(1e-6, w), max(1e-6, h)
    parts, at, start = [], 0, None

    def pair(element):
        return f"{element.x / w:.5g} {element.y / h:.5g}"
    while at < path.elementCount():
        element = path.elementAt(at)
        if element.isMoveTo():
            start = element.x, element.y
            parts.append("M " + pair(element))
        elif element.isLineTo():
            parts.append("L " + pair(element))
        else:
            parts.append("C " + " ".join(pair(path.elementAt(at + n)) for n in range(3)))
            at += 2
        last = path.elementAt(at)
        if start and not element.isMoveTo() and abs(last.x - start[0]) < 1e-4 and abs(last.y - start[1]) < 1e-4:
            parts.append("Z")
            start = None
        at += 1
    return " ".join(parts)


@lru_cache(300)
def _unit(text):
    path, words, at = QPainterPath(), str(text).split(), 0
    path.setFillRule(Qt.FillRule.OddEvenFill)
    try:
        while at < len(words):
            sign = words[at]
            count = {"M": 2, "L": 2, "C": 6, "Z": 0}[sign]
            v = [max(-50.0, min(50.0, float(word))) for word in words[at + 1:at + 1 + count]]
            if any(math.isnan(one) for one in v):
                raise ValueError(text)
            if sign == "M":
                path.moveTo(*v)
            elif sign == "L":
                path.lineTo(*v)
            elif sign == "C":
                path.cubicTo(*v)
            else:
                path.closeSubpath()
            at += 1 + count
    except (KeyError, ValueError, TypeError):
        path = QPainterPath()
        path.addRect(QRectF(0, 0, 1, 1))
    return path


def item_path(item):
    transform = QTransform()
    transform.translate(item["x"], item["y"])
    transform.scale(item["w"], item["h"])
    return transform.map(_unit(item.get("outline_path") or ""))


# ----- drawing by PowerPoint's rules --------------------------------------------------------------------------------
def _round(angle, wr, hr):
    """The ellipse's own angle for the direction `angle` (degrees), as DrawingML means it."""
    if not wr or not hr:
        return angle
    a = math.radians(angle)
    found = math.degrees(math.atan2(wr * math.sin(a), hr * math.cos(a)))
    return found + 360 * round((angle - found) / 360)


def arc_to(path, wr, hr, start, sweep):
    if not wr or not hr or not sweep:
        return
    first = _round(start, wr, hr)
    by = sweep if abs(sweep) >= 360 else _round(start + sweep, wr, hr) - first
    if by * sweep < 0:
        by += math.copysign(360, sweep)
    at, a = path.currentPosition(), math.radians(first)
    box = QRectF(at.x() - wr * math.cos(a) - wr, at.y() - hr * math.sin(a) - hr, 2 * wr, 2 * hr)
    path.arcTo(box, -first, -by)


def _ellipse(cx, cy, rx, ry):
    path = QPainterPath()
    path.addEllipse(QPointF(cx, cy), rx, ry)
    return path


def _holes(*paths):
    whole = QPainterPath()
    whole.setFillRule(Qt.FillRule.OddEvenFill)
    for one in paths:
        whole.addPath(one)
    return whole


def _corners(w, h, sizes, kinds):
    """A box with its corners (tl, tr, br, bl) round "r", cut "s" or hollowed "h"."""
    tl, tr, br, bl = (max(0.0, size) for size in sizes)
    path = QPainterPath(QPointF(0, tl))

    def corner(kind, size, x, y, start):
        if not size:
            path.lineTo(x, y)
        elif kind == "r":
            arc_to(path, size, size, start, 90)
        elif kind == "h":
            arc_to(path, size, size, {180: 90, 270: 180, 0: 270, 90: 0}[start], -90)
        else:
            path.lineTo(x, y)
    corner(kinds[0], tl, tl, 0, 180)
    path.lineTo(w - tr, 0)
    corner(kinds[1], tr, w, tr, 270)
    path.lineTo(w, h - br)
    corner(kinds[2], br, w - br, h, 0)
    path.lineTo(bl, h)
    corner(kinds[3], bl, 0, h - bl, 90)
    path.closeSubpath()
    return path


# Each: the measures it has when none are written, and its drawing from them. a: the measures as shares, s: the shorter side.
PRESETS = {}


def preset(name, *defaults):
    def keep(make):
        for one in name.split():
            PRESETS[one] = defaults, make
        return make
    return keep


def _cap(value, most, least=0.0):
    return max(least, min(most, value))


for _name, _first, _where, _kinds in (
        ("round1Rect", (.16667,), (None, 0, None, None), "rrrr"), ("round2SameRect", (.16667, 0), (0, 0, 1, 1), "rrrr"),
        ("round2DiagRect", (.16667, 0), (0, 1, 0, 1), "rrrr"), ("snip1Rect", (.16667,), (None, 0, None, None), "ssss"),
        ("snip2SameRect", (.16667, 0), (0, 0, 1, 1), "ssss"), ("snip2DiagRect", (0, .16667), (0, 1, 0, 1), "ssss"),
        ("snipRoundRect", (.16667, .16667), (0, 1, None, None), "rsss"), ("roundRect flowChartAlternateProcess", (.16667,), (0, 0, 0, 0), "rrrr"),
        ("plaque", (.16667,), (0, 0, 0, 0), "hhhh"), ("octagon", (.29289,), (0, 0, 0, 0), "ssss")):
    preset(_name, *_first)(lambda w, h, s, a, where=_where, kinds=_kinds: _corners(
        w, h, [0 if n is None else s * _cap(a[n], .5) for n in where], kinds))


@preset("triangle", .5)
def _triangle(w, h, s, a):
    return _poly([(w * _cap(a[0], 1), 0), (w, h), (0, h)])


@preset("parallelogram", .25)
def _parallelogram(w, h, s, a):
    x = s * _cap(a[0], w / s)
    return _poly([(0, h), (x, 0), (w, 0), (w - x, h)])


@preset("trapezoid", .25)
def _trapezoid(w, h, s, a):
    x = s * _cap(a[0], w / s / 2)
    return _poly([(0, h), (x, 0), (w - x, 0), (w, h)])


@preset("hexagon", .25, 1.1547)
def _hexagon(w, h, s, a):
    x, dy = s * _cap(a[0], w / s / 2), h / 2 * a[1] * math.sin(math.pi / 3)
    return _poly([(0, h / 2), (x, h / 2 - dy), (w - x, h / 2 - dy), (w, h / 2), (w - x, h / 2 + dy), (x, h / 2 + dy)])


@preset("plus", .25)
def _plus(w, h, s, a):
    x = s * _cap(a[0], .5)
    return _poly([(0, x), (x, x), (x, 0), (w - x, 0), (w - x, x), (w, x), (w, h - x), (w - x, h - x), (w - x, h), (x, h), (x, h - x), (0, h - x)])


@preset("frame", .125)
def _frame(w, h, s, a):
    x = s * _cap(a[0], .5)
    return _holes(_poly([(0, 0), (w, 0), (w, h), (0, h)]), _poly([(x, x), (x, h - x), (w - x, h - x), (w - x, x)]))


@preset("bevel", .125)
def _bevel(w, h, s, a):
    x = s * _cap(a[0], .5)
    line = max(.4, s * .006)                         # its edges show as thin gaps
    i = [(x, x), (w - x, x), (w - x, h - x), (x, h - x)]
    o = [(0, 0), (w, 0), (w, h), (0, h)]
    cx, cy = w / 2, h / 2
    paths = [_poly([(p[0] + math.copysign(line, cx - p[0]), p[1] + math.copysign(line, cy - p[1])) for p in i])]
    for n in range(4):
        m = (n + 1) % 4
        dx, dy = ((line, 0), (0, line), (-line, 0), (0, -line))[n]
        paths.append(_poly([(o[n][0] + dx, o[n][1] + dy), (o[m][0] - dx, o[m][1] - dy), (i[m][0] - dx, i[m][1] - dy), (i[n][0] + dx, i[n][1] + dy)]))
    return _holes(*paths)


@preset("halfFrame", .33333, .33333)
def _half_frame(w, h, s, a):
    x = s * _cap(a[1], w / s)
    y = s * _cap(a[0], (h - h * x / w) / s if w else 0)
    return _poly([(0, 0), (w, 0), (w - y * w / h, y), (x, y), (x, h - x * h / w), (0, h)])


@preset("corner", .5, .5)
def _corner(w, h, s, a):
    y, x = s * _cap(a[0], h / s), s * _cap(a[1], w / s)
    return _poly([(0, 0), (x, 0), (x, h - y), (w, h - y), (w, h), (0, h)])


@preset("diagStripe", .5)
def _stripe(w, h, s, a):
    return _poly([(0, h * _cap(a[0], 1)), (w * _cap(a[0], 1), 0), (w, 0), (0, h)])


@preset("foldedCorner", .16667)
def _folded(w, h, s, a):
    d = s * _cap(a[0], .5)
    return _poly([(0, 0), (w, 0), (w, h - d), (w - d, h), (0, h)])


@preset("donut", .25)
def _donut(w, h, s, a):
    d = s * _cap(a[0], .5)
    return _holes(_ellipse(w / 2, h / 2, w / 2, h / 2), _ellipse(w / 2, h / 2, w / 2 - d, h / 2 - d))


@preset("noSmoking", .1875)
def _no(w, h, s, a):
    d = s * _cap(a[0], .5)
    hole = _ellipse(w / 2, h / 2, w / 2 - d, h / 2 - d)
    bar = QTransform().translate(w / 2, h / 2).rotate(math.degrees(math.atan2(h, w))).map(_poly([(-w - h, -d / 2), (w + h, -d / 2), (w + h, d / 2), (-w - h, d / 2)]))
    return _holes(_ellipse(w / 2, h / 2, w / 2, h / 2), hole.subtracted(bar))


def _sweep(start, end):
    return (end - start) % 360 or 360


def _around(w, h, start, end, close):
    path, t = QPainterPath(), math.radians(_round(start, w / 2, h / 2))
    path.moveTo(w / 2 + w / 2 * math.cos(t), h / 2 + h / 2 * math.sin(t))
    arc_to(path, w / 2, h / 2, start, _sweep(start, end))
    if close == "pie":
        path.lineTo(w / 2, h / 2)
    if close:
        path.closeSubpath()
    return path


# Angles come as shares too (100000ths, as everything): 60000ths of a degree they are.
def _degrees(value):
    return value * 100000 / 60000


preset("pie", 0, 162.0)(lambda w, h, s, a: _around(w, h, _degrees(a[0]), _degrees(a[1]), "pie"))
preset("chord", 27.0, 162.0)(lambda w, h, s, a: _around(w, h, _degrees(a[0]), _degrees(a[1]), "chord"))
preset("arc", 162.0, 0)(lambda w, h, s, a: _around(w, h, _degrees(a[0]), _degrees(a[1]), ""))


@preset("blockArc", 108.0, 0, .25)
def _block_arc(w, h, s, a):
    start, end, d = _degrees(a[0]), _degrees(a[1]), s * _cap(a[2], .5)
    sweep, rx, ry = _sweep(start, end), w / 2 - d, h / 2 - d
    path, t = QPainterPath(), math.radians(_round(start, w / 2, h / 2))
    path.moveTo(w / 2 + w / 2 * math.cos(t), h / 2 + h / 2 * math.sin(t))
    arc_to(path, w / 2, h / 2, start, sweep)
    t = math.radians(_round(end, rx, ry)) if rx > 0 and ry > 0 else 0
    path.lineTo(w / 2 + rx * math.cos(t), h / 2 + ry * math.sin(t))
    arc_to(path, max(0, rx), max(0, ry), end, -sweep)
    path.closeSubpath()
    return path


@preset("teardrop", 1.0)
def _tear(w, h, s, a):
    r = _cap(a[0], 2)
    x, y = w / 2 + w / 2 * r, h / 2 - h / 2 * r
    path = QPainterPath(QPointF(0, h / 2))
    arc_to(path, w / 2, h / 2, 180, 90)
    path.quadTo((w / 2 + x) / 2, 0, x, y)
    path.quadTo(w, (h / 2 + y) / 2, w, h / 2)
    arc_to(path, w / 2, h / 2, 0, 180)
    path.closeSubpath()
    return path


@preset("can", .25)
def _can(w, h, s, a):
    y = s * _cap(a[0], h / s / 2) / 2
    path = QPainterPath(QPointF(0, y))
    arc_to(path, w / 2, y, 180, 180)
    path.lineTo(w, h - y)
    arc_to(path, w / 2, y, 0, 180)
    path.closeSubpath()
    gap = max(.4, s * .006)
    rim = QPainterPath(QPointF(0, y))
    arc_to(rim, w / 2, y, 180, -180)
    rim.lineTo(w, y + 2 * gap)
    back = QPainterPath(QPointF(w, y + 2 * gap))
    arc_to(back, w / 2, y, 0, 180)
    rim.connectPath(back)
    rim.closeSubpath()
    return _holes(path, rim)


@preset("cube", .25)
def _cube(w, h, s, a):
    y, g = s * _cap(a[0], 1), max(.4, s * .006)
    return _holes(_poly([(0, y + g), (w - y - g, y + g), (w - y - g, h), (0, h)]), _poly([(g, y - g), (y, 0), (w - g, 0), (w - y - g, y - g)]),
                  _poly([(w - y + g, y), (w, g), (w, h - y), (w - y + g, h - g)]))


@preset("moon", .5)
def _moon(w, h, s, a):
    x = s * _cap(a[0], .875)
    path = QPainterPath(QPointF(w, h))
    arc_to(path, w, h / 2, 90, 180)
    arc_to(path, max(1e-3, w - x), h / 2, 270, -180)              # and back through (x, middle)
    path.closeSubpath()
    return path


@preset("sun", .25)
def _sun(w, h, s, a):
    a0 = _cap(a[0], .46875, .125)
    g0 = .5 - a0
    path = [_ellipse(w / 2, h / 2, w * g0, h * g0)]
    for n in range(8):
        t = n * math.pi / 4
        far, near, wide = .5, g0 + (.5 - g0) * .25, g0 * .32
        c, d = math.cos(t), math.sin(t)
        path.append(_poly([(w * (.5 + far * c), h * (.5 + far * d)), (w * (.5 + near * c - wide * d), h * (.5 + near * d + wide * c)),
                           (w * (.5 + near * c + wide * d), h * (.5 + near * d - wide * c))]))
    return _holes(*path)


# ----- arrows ----------------------------------------------------------------------------------------------------
def _turned(path, side, w, h):
    """A drawing that points right in a box (long, wide), turned to point the given way in a box w x h."""
    if side == "left":
        return QTransform(-1, 0, 0, 1, w, 0).map(path)
    if side == "up":
        return QTransform(0, -1, 1, 0, 0, h).map(path)
    if side == "down":
        return QTransform(0, 1, 1, 0, 0, 0).map(path)
    return path


def _facing(names, *defaults):
    """The same drawing for "xRight xLeft xUp xDown"."""
    def keep(make):
        for one, side in zip(names.split(), ("right", "left", "up", "down")):
            tall = side in ("up", "down")
            preset(one, *defaults)(lambda w, h, s, a, side=side, tall=tall: _turned(make(h if tall else w, w if tall else h, s, a), side, w, h))
        return make
    return keep


@_facing("rightArrow leftArrow upArrow downArrow", .5, .5)
def _arrow(w, h, s, a):
    y, x = h * _cap(a[0], 1) / 2, w - s * _cap(a[1], w / s)
    m = h / 2
    return _poly([(0, m - y), (x, m - y), (x, 0), (w, m), (x, h), (x, m + y), (0, m + y)])


@_facing("notchedRightArrow", .5, .5)
def _notched(w, h, s, a):
    dx, y, m = s * _cap(a[1], w / s), h * _cap(a[0], 1) / 2, h / 2
    x, cut = w - dx, y * dx / m if m else 0
    return _poly([(0, m - y), (x, m - y), (x, 0), (w, m), (x, h), (x, m + y), (0, m + y), (cut, m)])


@_facing("stripedRightArrow", .5, .5)
def _striped(w, h, s, a):
    x, y, m = w - s * _cap(a[1], .84375 * w / s), h * _cap(a[0], 1) / 2, h / 2
    band = lambda x0, x1: _poly([(x0, m - y), (x1, m - y), (x1, m + y), (x0, m + y)])
    return _holes(band(0, s / 32), band(s / 16, s / 8), _poly([(s * 5 / 32, m - y), (x, m - y), (x, 0), (w, m), (x, h), (x, m + y), (s * 5 / 32, m + y)]))


@_facing("leftRightArrow _ upDownArrow", .5, .5)
def _two_way(w, h, s, a):
    x, y, m = s * _cap(a[1], w / s / 2), h * _cap(a[0], 1) / 2, h / 2
    return _poly([(0, m), (x, 0), (x, m - y), (w - x, m - y), (w - x, 0), (w, m), (w - x, h), (w - x, m + y), (x, m + y), (x, h)])


@preset("upDownArrow", .5, .5)
def _up_down(w, h, s, a):
    return _turned(_two_way(h, w, s, a), "down", w, h)


@_facing("homePlate", .5)
def _home(w, h, s, a):
    x = w - s * _cap(a[0], w / s)
    return _poly([(0, 0), (x, 0), (w, h / 2), (x, h), (0, h)])


@_facing("chevron", .5)
def _chevron(w, h, s, a):
    d = s * _cap(a[0], w / s)
    return _poly([(0, 0), (w - d, 0), (w, h / 2), (w - d, h), (0, h), (d, h / 2)])


@preset("quadArrow", .225, .225, .225)
def _quad(w, h, s, a):
    a2 = _cap(a[1], .5)
    a1 = _cap(a[0], 2 * a2)
    x, half, wide = s * _cap(a[2], (1 - 2 * a2) / 2), s * a1 / 2, s * a2
    cx, cy = w / 2, h / 2
    return _poly([(0, cy), (x, cy - wide), (x, cy - half), (cx - half, cy - half), (cx - half, x), (cx - wide, x), (cx, 0), (cx + wide, x), (cx + half, x),
                  (cx + half, cy - half), (w - x, cy - half), (w - x, cy - wide), (w, cy), (w - x, cy + wide), (w - x, cy + half), (cx + half, cy + half),
                  (cx + half, h - x), (cx + wide, h - x), (cx, h), (cx - wide, h - x), (cx - half, h - x), (cx - half, cy + half), (x, cy + half), (x, cy + wide)])


@preset("leftRightUpArrow", .25, .25, .25)
def _three(w, h, s, a):
    a2 = _cap(a[1], .5)
    half, wide, x = s * _cap(a[0], 2 * a2) / 2, s * a2, s * _cap(a[2], (1 - 2 * a2) / 2)
    cx, cy = w / 2, h - wide
    return _poly([(0, cy), (x, cy - wide), (x, cy - half), (cx - half, cy - half), (cx - half, x), (cx - wide, x), (cx, 0), (cx + wide, x), (cx + half, x),
                  (cx + half, cy - half), (w - x, cy - half), (w - x, cy - wide), (w, cy), (w - x, h), (w - x, cy + half), (x, cy + half), (x, h)])


@preset("leftUpArrow", .25, .25, .25)
def _left_up(w, h, s, a):
    a2 = _cap(a[1], .5)
    half, wide, x = s * _cap(a[0], 2 * a2) / 2, s * a2, s * _cap(a[2], 1 - 2 * a2)
    cx, cy = w - wide, h - wide
    return _poly([(0, cy), (x, cy - wide), (x, cy - half), (cx - half, cy - half), (cx - half, x), (cx - wide, x), (cx, 0), (w, x), (cx + half, x),
                  (cx + half, cy + half), (x, cy + half), (x, h)])


@preset("bentUpArrow", .25, .25, .25)
def _bent_up(w, h, s, a):
    thick, wide, y = s * _cap(a[0], .5), s * _cap(a[1], .5), s * _cap(a[2], .5)
    cx = w - wide
    return _poly([(0, h - thick), (cx - thick / 2, h - thick), (cx - thick / 2, y), (cx - wide, y), (cx, 0), (w, y), (cx + thick / 2, y), (cx + thick / 2, h), (0, h)])


@preset("bentArrow", .25, .25, .25, .4375)
def _bent(w, h, s, a):
    a2 = _cap(a[1], .5)
    thick, wide, head = s * _cap(a[0], 2 * a2), s * a2, s * _cap(a[2], .5)
    gap = wide - thick / 2
    bend = s * _cap(a[3], min(w - head, h - gap) / s)
    inner = max(0, bend - thick)
    path = QPainterPath(QPointF(0, h))
    path.lineTo(0, gap + bend)
    arc_to(path, bend, bend, 180, 90)
    for point in ((w - head, gap), (w - head, 0), (w, wide), (w - head, 2 * wide), (w - head, gap + thick), (thick + inner, gap + thick)):
        path.lineTo(*point)
    arc_to(path, inner, inner, 270, -90)
    path.lineTo(thick, h)
    path.closeSubpath()
    return path


@preset("uturnArrow", .25, .25, .25, .4375, .75)
def _u_turn(w, h, s, a):
    a2 = _cap(a[1], .25)
    thick, wide = s * _cap(a[0], 2 * a2), s * a2
    head = s * _cap(a[2], h / s)
    gap, tip = wide - thick / 2, h * _cap(a[4], 1, (head + thick) / h)
    right = w - gap
    bend = s * _cap(a[3], min(right, tip - head) / s) if tip > head else 0
    bend = min(bend, right / 2)
    inner = max(0, bend - thick)
    path = QPainterPath(QPointF(0, h))
    path.lineTo(0, bend)
    arc_to(path, bend, bend, 180, 90)
    path.lineTo(right - bend, 0)
    arc_to(path, bend, bend, 270, 90)
    for point in ((right, tip - head), (w, tip - head), (w - wide, tip), (w - 2 * wide, tip - head), (right - thick, tip - head), (right - thick, thick + inner)):
        path.lineTo(*point)
    arc_to(path, inner, inner, 0, -90)
    path.lineTo(thick + inner, thick)
    arc_to(path, inner, inner, 270, -90)
    path.lineTo(thick, h)
    path.closeSubpath()
    return path


@_facing("rightArrowCallout leftArrowCallout upArrowCallout downArrowCallout", .25, .25, .25, .64977)
def _boxed(w, h, s, a):
    a2 = _cap(a[1], h / s / 2)
    half, wide, head = s * _cap(a[0], 2 * a2) / 2, s * a2, s * _cap(a[2], w / s)
    box, m = w * _cap(a[3], 1 - head / w), h / 2
    return _poly([(0, 0), (box, 0), (box, m - half), (w - head, m - half), (w - head, m - wide), (w, m), (w - head, m + wide), (w - head, m + half),
                  (box, m + half), (box, h), (0, h)])


@preset("circularArrow", .125, 11.42319, 204.57681, 108.0, .125)
def _circular(w, h, s, a):
    a5 = _cap(a[4], .25)
    thick, wide = s * _cap(a[0], 2 * a5), s * a5
    rx, ry = w / 2 - wide, h / 2 - wide               # the middle line of the ring
    if rx <= 0 or ry <= 0:
        return _ellipse(w / 2, h / 2, w / 2, h / 2)
    end, start, tip = _degrees(a[2]), _degrees(a[3]), _degrees(a[1])
    at = lambda r, angle: (w / 2 + (rx + r) * math.cos(math.radians(_round(angle, rx + r, ry + r))), h / 2 + (ry + r) * math.sin(math.radians(_round(angle, rx + r, ry + r))))
    sweep = _sweep(start, end)
    path = QPainterPath(QPointF(*at(thick / 2, start)))
    arc_to(path, rx + thick / 2, ry + thick / 2, start, sweep)
    path.lineTo(*at(wide, end))
    path.lineTo(*at(0, end + tip))
    path.lineTo(*at(-wide, end))
    path.lineTo(*at(-thick / 2, end))
    arc_to(path, rx - thick / 2, ry - thick / 2, end, -sweep)
    path.closeSubpath()
    return path


# ----- stars, speech, brackets, waves ----------------------------------------------------------------------------------
def _star(count, most, hf=1.0, vf=1.0):
    def make(w, h, s, a):
        inner = _cap(a[0], .5) / .5
        rx, ry = w / 2 * hf, h / 2 * vf
        cy = h / 2 * vf if count in (5, 7) else h / 2
        return _poly([(w / 2 + rx * (1 if n % 2 == 0 else inner) * math.sin(n * math.pi / count),
                       cy - ry * (1 if n % 2 == 0 else inner) * math.cos(n * math.pi / count)) for n in range(2 * count)])
    return make


for _count, _inner, _hf, _vf in ((4, .125, 1, 1), (5, .19098, 1.05146, 1.10557), (6, .28868, 1.1547, 1), (7, .34601, 1.02572, 1.0521), (8, .375, 1, 1),
                                 (10, .42533, 1.05146, 1), (12, .375, 1, 1), (16, .375, 1, 1), (24, .375, 1, 1), (32, .375, 1, 1)):
    preset(f"star{_count}", _inner)(_star(_count, .5, _hf, _vf))


def _talk(w, h, body, a, round_body=False):
    """`body` with a tip: where it points to is told from the middle, as shares of the box."""
    tx, ty = w / 2 + w * a[0], h / 2 + h * a[1]
    if round_body:
        angle = math.degrees(math.atan2(a[1], a[0]))          # in the round, before the box squashes it
        ends = [(w / 2 + w / 2 * math.cos(math.radians(angle + by)), h / 2 + h / 2 * math.sin(math.radians(angle + by))) for by in (-11, 11)]
        inside = w / 2, h / 2
    else:
        if abs(a[0]) > abs(a[1]):
            x, inside = (0 if a[0] < 0 else w), None
            y = h * (2 / 12 if a[1] < 0 else 7 / 12)
            ends = [(x, y), (x, y + h * 3 / 12)]
        else:
            y = 0 if a[1] < 0 else h
            x = w * (2 / 12 if a[0] < 0 else 7 / 12)
            ends = [(x, y), (x + w * 3 / 12, y)]
        inside = (ends[0][0] + ends[1][0]) / 2 + (w / 2 - (ends[0][0] + ends[1][0]) / 2) * .02, (ends[0][1] + ends[1][1]) / 2 + (h / 2 - (ends[0][1] + ends[1][1]) / 2) * .02
    return body.united(_poly([ends[0], (tx, ty), ends[1], inside]))


preset("wedgeRectCallout", -.20833, .625)(lambda w, h, s, a: _talk(w, h, _poly([(0, 0), (w, 0), (w, h), (0, h)]), a))
preset("wedgeRoundRectCallout", -.20833, .625, .16667)(lambda w, h, s, a: _talk(w, h, _corners(w, h, [s * _cap(a[2], .5)] * 4, "rrrr"), a))
preset("wedgeEllipseCallout", -.20833, .625)(lambda w, h, s, a: _talk(w, h, _ellipse(w / 2, h / 2, w / 2, h / 2), a, True))


def _line_callout(w, h, s, a):
    path = _poly([(0, 0), (w, 0), (w, h), (0, h)])
    points = [QPointF(w * a[n + 1], h * a[n]) for n in range(0, len(a) - 1, 2)]
    for one, other in zip(points, points[1:]):
        across = other - one
        length = math.hypot(across.x(), across.y()) or 1
        side = QPointF(-across.y(), across.x()) * (max(.6, s * .008) / length)
        path = path.united(_poly([((one + side).x(), (one + side).y()), ((other + side).x(), (other + side).y()), ((other - side).x(), (other - side).y()),
                                  ((one - side).x(), (one - side).y())]))
    return path


preset("borderCallout1 callout1 accentCallout1 accentBorderCallout1", .1875, -.08333, 1.125, -.38333)(_line_callout)
preset("borderCallout2 callout2 accentCallout2 accentBorderCallout2", .1875, -.08333, .1875, -.16667, 1.125, -.46667)(_line_callout)
preset("borderCallout3 callout3 accentCallout3 accentBorderCallout3", .1875, -.08333, .1875, -.16667, 1, -.16667, 1.12963, -.08333)(_line_callout)


def _bracket(w, h, s, a):
    r = s * _cap(a[0], h / s / 2)
    path = QPainterPath(QPointF(w, h))
    arc_to(path, w, r, 90, 90)
    path.lineTo(0, r)
    arc_to(path, w, r, 180, 90)
    return path


def _brace(w, h, s, a):
    a2 = _cap(a[1], 1)
    r, y = s * _cap(a[0], min(1 - a2, a2) / 2 * h / s), h * a2
    path = QPainterPath(QPointF(w, h))
    arc_to(path, w / 2, r, 90, 90)
    path.lineTo(w / 2, y + r)
    arc_to(path, w / 2, r, 0, -90)
    arc_to(path, w / 2, r, 90, -90)
    path.lineTo(w / 2, r)
    arc_to(path, w / 2, r, 180, 90)
    return path


def _mirrored(make):
    return lambda w, h, s, a: QTransform(-1, 0, 0, 1, w, 0).map(make(w, h, s, a))


def _both_sides(make):
    def pair(w, h, s, a):
        wide = s * _cap(a[0], .5) * (2 if make is _brace else 1)
        side = make(wide, h, s, [a[0], .5])
        return _holes(side, QTransform(-1, 0, 0, 1, w, 0).map(side))
    return pair


preset("leftBracket", .08333)(_bracket)
preset("rightBracket", .08333)(_mirrored(_bracket))
preset("leftBrace", .08333, .5)(_brace)
preset("rightBrace", .08333, .5)(_mirrored(_brace))
preset("bracketPair", .16667)(_both_sides(_bracket))
preset("bracePair", .08333)(_both_sides(_brace))
OPEN = {"leftBracket", "rightBracket", "leftBrace", "rightBrace", "bracketPair", "bracePair", "arc"}       # lines, never filled


def _waves(count, most):
    def make(w, h, s, a):
        y, dx = h * _cap(a[0], most), w * _cap(a[1], .1, -.1)
        left, right, up = max(0, -2 * dx), w - max(0, 2 * dx), 10 * y / 3
        path, step = QPainterPath(QPointF(left, y)), (right - left) / count
        for n in range(count):
            x = left + n * step
            path.cubicTo(x + step / 3, y - up, x + step * 2 / 3, y + up, x + step, y)
        shift = w - right - left
        path.lineTo(right + shift, h - y)
        for n in reversed(range(count)):
            x = left + shift + n * step
            path.cubicTo(x + step * 2 / 3, h - y + up, x + step / 3, h - y - up, x, h - y)
        path.closeSubpath()
        return path
    return make


preset("wave", .125, 0)(_waves(1, .2))
preset("doubleWave", .0625, 0)(_waves(2, .125))


def preset_path(name, measures, w, h):
    """The preset in a box w x h with the measures written in the file ({"adj1": 50000}); None when it is not known here."""
    if name not in PRESETS:
        return None
    defaults, make = PRESETS[name]
    values = [measures.get(f"adj{n}", measures.get("adj") if n == 1 else None) for n in range(1, len(defaults) + 1)]
    values = [default if value is None else value / 100000 for value, default in zip(values, defaults)]
    w, h = max(1e-3, w), max(1e-3, h)
    path = make(w, h, min(w, h), values)
    return path


def is_usual(name, measures):
    """Whether these are the measures the shape has by itself."""
    if name not in PRESETS:
        return True
    defaults = PRESETS[name][0]
    return all(abs(measures.get(f"adj{n}", measures.get("adj", d * 100000) if n == 1 else d * 100000) - d * 100000) < 150
               for n, d in enumerate(defaults, 1))


@lru_cache(600)
def _differ(kind, name, w, h, measures=()):
    from PySide6.QtGui import QColor, QImage, QPainter
    from app.graphics import _vector_path
    seen = []
    for path in (preset_path(kind, dict(measures), w, h), _vector_path({"type": "shape", "shape": name, "x": 0, "y": 0, "w": w, "h": h})):
        image = QImage(72, 72, QImage.Format.Format_Grayscale8)
        image.fill(0)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(4, 4)
        painter.scale(64 / w, 64 / h)
        painter.fillPath(path, QColor("white"))
        painter.end()
        seen.append(bytes(image.constBits()))
    whole = max(1, sum(seen[0]))
    return sum(abs(a - b) for a, b in zip(*seen)) / whole


def same_drawing(kind, name, w, h, measures):
    """Whether Shine Up's shape looks like PowerPoint's in a box this wide and tall."""
    if kind not in PRESETS or kind in ("sun", "cube", "can", "bevel") and is_usual(kind, measures):
        return True
    long = max(w, h, 1e-3)
    return _differ(kind, name, round(200 * w / long) or 1, round(200 * h / long) or 1, tuple(sorted(measures.items()))) < .035


# ----- drawn shapes (a:custGeom) -----------------------------------------------------------------------------------------
def custom_path(node, w, h):
    """(outline in a box w x h, whether it is filled) of an a:custGeom element, or None."""
    local = lambda one: one.tag.rsplit("}", 1)[-1] if isinstance(one.tag, str) else ""
    part = {local(child): child for child in node}
    s = min(w, h)
    known = {"w": w, "h": h, "l": 0, "t": 0, "r": w, "b": h, "hc": w / 2, "vc": h / 2, "ss": s, "ls": max(w, h), "cd2": 10800000, "cd4": 5400000,
             "cd8": 2700000, "3cd4": 16200000, "3cd8": 8100000, "5cd8": 13500000, "7cd8": 18900000}
    for n in (2, 3, 4, 5, 6, 8, 10, 12, 16, 32):
        known.update({f"wd{n}": w / n, f"hd{n}": h / n, f"ssd{n}": s / n})

    def value(word):
        try:
            return float(word)
        except (TypeError, ValueError):
            return known.get(word, 0.0)

    def solve(formula):
        op, *words = str(formula).split()
        x, y, z = ([value(word) for word in words] + [0, 0, 0])[:3]
        angle = lambda v: math.radians(v / 60000)
        return {"val": lambda: x, "*/": lambda: x * y / z if z else 0, "+-": lambda: x + y - z, "+/": lambda: (x + y) / z if z else 0,
                "?:": lambda: y if x > 0 else z, "abs": lambda: abs(x), "max": lambda: max(x, y), "min": lambda: min(x, y),
                "mod": lambda: math.sqrt(x * x + y * y + z * z), "pin": lambda: x if y < x else z if y > z else y, "sqrt": lambda: math.sqrt(max(0, x)),
                "sin": lambda: x * math.sin(angle(y)), "cos": lambda: x * math.cos(angle(y)), "tan": lambda: x * math.tan(angle(y)),
                "at2": lambda: math.degrees(math.atan2(y, x)) * 60000, "cat2": lambda: x * math.cos(math.atan2(z, y)),
                "sat2": lambda: x * math.sin(math.atan2(z, y))}.get(op, lambda: 0.0)()
    # Guides count in the shape's own units; without a path size those are the box's, in EMU.
    emu = 12700.0
    for key in list(known):
        if "cd" not in key:
            known[key] *= emu
    for table in ("avLst", "gdLst"):
        for guide in part.get(table, ()):
            if local(guide) == "gd":
                known[guide.get("name")] = solve(guide.get("fmla", "val 0"))
    filled, lined = [], []
    for one in part.get("pathLst", ()):
        if local(one) != "path":
            continue
        wide, tall = float(one.get("w") or 0), float(one.get("h") or 0)
        kx = w / wide if wide else 1 / emu
        ky = h / tall if tall else 1 / emu
        path = QPainterPath()
        point = lambda node: (value(node.get("x")) * kx, value(node.get("y")) * ky)
        for step in one:
            kind = local(step)
            points = [point(child) for child in step if local(child) == "pt"]
            if kind == "moveTo" and points:
                path.moveTo(*points[0])
            elif kind == "lnTo" and points:
                path.lineTo(*points[0])
            elif kind == "cubicBezTo" and len(points) == 3:
                path.cubicTo(*points[0], *points[1], *points[2])
            elif kind == "quadBezTo" and len(points) == 2:
                path.quadTo(*points[0], *points[1])
            elif kind == "arcTo":
                arc_to(path, value(step.get("wR")) * kx, value(step.get("hR")) * ky, value(step.get("stAng")) / 60000, value(step.get("swAng")) / 60000)
            elif kind == "close":
                path.closeSubpath()
        if path.elementCount() > 1:
            (lined if one.get("fill") == "none" else filled).append(path)
    chosen = filled or lined
    if not chosen:
        return None
    if len(chosen) == 1 or not filled:
        whole = _holes(*chosen)
    else:
        whole = chosen[0]
        for path in chosen[1:]:
            whole = whole.united(path)
    return whole, bool(filled)
