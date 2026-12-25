"""The outline of a pen line whose width changes along it: the signature pen and the calligraphy nib.

A line becomes a few long ribbons instead of a disc and a box for every point, so it paints quickly
however long it is. Saved strokes keep their outline between repaints, and LiveInk keeps the finished
part of the line being drawn, so each move of the pointer only shapes its last few points.
"""
import math
from collections import OrderedDict

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath

NIB_ANGLE = math.radians(-35)
STEP = 1.2          # slide units between two places of the outline
BEND = .03          # radians the line may turn between two places
SHAPED = ("signature", "calligraphy")


def spline_controls(p0, p1, p2, p3):
    """The Bézier handles of one centripetal Catmull–Rom span p1 → p2."""
    d1 = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) ** .5
    d2 = math.hypot(p2[0] - p1[0], p2[1] - p1[1]) ** .5
    d3 = math.hypot(p3[0] - p2[0], p3[1] - p2[1]) ** .5
    if d1 < 1e-6:
        c1 = (p1[0] + (p2[0] - p1[0]) / 3, p1[1] + (p2[1] - p1[1]) / 3)
    else:
        a, b, c = d1 * d1, d2 * d2, 2 * d1 * d1 + 3 * d1 * d2 + d2 * d2
        n = 3 * d1 * (d1 + d2)
        c1 = tuple((a * p2[k] - b * p0[k] + c * p1[k]) / n for k in (0, 1))
    if d3 < 1e-6:
        c2 = (p2[0] + (p1[0] - p2[0]) / 3, p2[1] + (p1[1] - p2[1]) / 3)
    else:
        a, b, c = d3 * d3, d2 * d2, 2 * d3 * d3 + 3 * d3 * d2 + d2 * d2
        n = 3 * d3 * (d3 + d2)
        c2 = tuple((a * p1[k] - b * p3[k] + c * p2[k]) / n for k in (0, 1))
    return c1, c2


def even_points(points):
    """One pass of a 1-2-1 average: takes out the pixel steps of a mouse or touch board, keeps the ends."""
    if len(points) < 3:
        return list(points)
    return [points[0], *[((a[0] + 2 * b[0] + c[0]) / 4, (a[1] + 2 * b[1] + c[1]) / 4)
                         for a, b, c in zip(points, points[1:], points[2:])], points[-1]]


def _taper(pressure, count, first=0):
    """Tapered start and finish, the way ink leaves a nib. `pressure` starts at point `first` of `count`."""
    for index in range(min(4, count)):
        if 0 <= index - first < len(pressure):
            pressure[index - first] *= .45 + .55 * index / 4
        end = count - 1 - index - first
        if 0 <= end < len(pressure):
            pressure[end] *= .35 + .65 * index / 4
    return pressure


def _press(level, previous, point):
    speed = math.hypot(point[0] - previous[0], point[1] - previous[1])
    return level * .6 + max(.45, min(1.3, 1.3 - speed / 28)) * .4


def ink_pressure(points):
    """Pen pressure from drawing speed: slow lines come out full, quick flicks thin. 0.45 – 1.3."""
    if len(points) < 2:
        return [1.0] * len(points)
    pressure, level = [], 1.0
    for index, point in enumerate(points):
        level = _press(level, points[index - 1] if index else points[1], point)
        pressure.append(level)
    return [round(value, 3) for value in _taper(pressure, len(pressure))]


def _curve(points, values, first, last):
    """The smooth line from point `first` to `last`, with the value (pressure) at each of its places."""
    out, carried = [points[first]], [values[first]]
    end = len(points) - 1
    for index in range(first, last):
        p1, p2 = points[index], points[index + 1]
        length = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        if length < 1e-6:
            continue
        steps = min(24, math.ceil(length / STEP))
        if steps > 1:
            c1, c2 = spline_controls(points[max(0, index - 1)], p1, p2, points[min(end, index + 2)])
            # A straight stretch needs no places in between, a bend one for every few degrees.
            along = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
            bend = sum(abs(math.remainder(math.atan2(b[1] - a[1], b[0] - a[0]) - along, 2 * math.pi))
                       for a, b in ((p1, c1), (c2, p2)))
            steps = max(1, min(steps, math.ceil(bend / BEND)))
        for step in range(1, steps):
            t = step / steps
            u = 1 - t
            a, b, c, d = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
            out.append((a * p1[0] + b * c1[0] + c * c2[0] + d * p2[0], a * p1[1] + b * c1[1] + c * c2[1] + d * p2[1]))
            carried.append(values[index] + (values[index + 1] - values[index]) * t)
        out.append(p2)
        carried.append(values[index + 1])
    return out, carried


def _add_ribbon(path, one, other):
    """A band between its two sides, always wound the same way, so bands that overlap merge."""
    outline = one + other[::-1]
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(outline, outline[1:] + outline[:1]))
    if area < 0:
        outline.reverse()
    path.moveTo(*outline[0])
    for point in outline[1:]:
        path.lineTo(*point)
    path.closeSubpath()


def _add_dot(path, centre, radius):
    sides = max(12, min(40, round(radius * 5)))
    path.moveTo(centre[0] + radius, centre[1])
    for index in range(1, sides):
        angle = 2 * math.pi * index / sides
        path.lineTo(centre[0] + radius * math.cos(angle), centre[1] + radius * math.sin(angle))
    path.closeSubpath()


def variable_ink(path, points, widths):
    """A line whose width changes along it: ribbons, cut with a round joint wherever the line turns
    more sharply than its own width allows."""
    spots, radii = [points[0]], [max(.25, widths[0] / 2)]
    for point, width in zip(points[1:], widths[1:]):
        if math.hypot(point[0] - spots[-1][0], point[1] - spots[-1][1]) > 1e-4:
            spots.append(point)
            radii.append(max(.25, width / 2))
    _add_dot(path, spots[0], radii[0])
    count = len(spots)
    if count < 2:
        return
    ways = []
    for a, b in zip(spots, spots[1:]):
        length = math.hypot(b[0] - a[0], b[1] - a[1])
        ways.append(((b[0] - a[0]) / length, (b[1] - a[1]) / length, length))

    def sides(index, way):
        (x, y), radius = spots[index], radii[index]
        return (x - way[1] * radius, y + way[0] * radius), (x + way[1] * radius, y - way[0] * radius)

    start = sides(0, ways[0])
    left, right = [start[0]], [start[1]]
    for index in range(1, count):
        before = ways[index - 1]
        after = ways[index] if index < count - 1 else before
        mx, my = before[0] + after[0], before[1] + after[1]
        size = math.hypot(mx, my)
        # Where the inner side would fold back over itself, the ribbon ends and a new one starts.
        turn = abs(before[0] * after[1] - before[1] * after[0])
        folds = size < 1.4 or turn * radii[index] > .8 * min(before[2], after[2])
        ends = sides(index, before if folds else (mx / size, my / size))
        left.append(ends[0])
        right.append(ends[1])
        if folds or index == count - 1:
            _add_ribbon(path, left, right)
            _add_dot(path, spots[index], radii[index])
            if index < count - 1:
                fresh = sides(index, after)
                left, right = [fresh[0]], [fresh[1]]


def nib_ink(path, points, width):
    """A broad, slanted nib dragged along the line: thick one way, hairline the other."""
    cos, sin = math.cos(NIB_ANGLE), math.sin(NIB_ANGLE)
    nx, ny = cos * width / 2, sin * width / 2
    # Going along the nib's own slant there is still a hairline of ink.
    thin = max(.6, width * .12) / 2
    if len(points) == 1:
        _add_dot(path, points[0], width / 2)
        return
    run, facing = [points[0]], 0
    for a, b in zip(points, points[1:]):
        across = nx * (b[1] - a[1]) - ny * (b[0] - a[0])
        side = (across > 1e-6) - (across < -1e-6)
        if side and facing and side != facing:
            _add_ribbon(path, [(x + nx, y + ny) for x, y in run], [(x - nx, y - ny) for x, y in run])
            run = [a]
        facing = side or facing
        run.append(b)
    _add_ribbon(path, [(x + nx, y + ny) for x, y in run], [(x - nx, y - ny) for x, y in run])
    variable_ink(path, points, [2 * thin] * len(points))


def _empty():
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.WindingFill)
    return path


def add_outline(path, tool, points, pressure, thickness, first=0, last=None):
    last = len(points) - 1 if last is None else last
    line, carried = _curve(points, pressure, first, last)
    if tool == "signature":
        variable_ink(path, line, [value * thickness for value in carried])
    else:
        nib_ink(path, line, thickness)


# ----- saved strokes: the outline is kept until the stroke's size or points change --------------
_outlines = OrderedDict()
KEPT = 160


def saved_outline(item, thickness):
    """The outline of a saved stroke, with its top left corner at 0, 0, and how much to scale it by."""
    tool, width, height = item["tool"], float(item["w"]), float(item["h"])
    parts = item.get("parts")
    source = parts if parts else item.get("points") or []
    levels = item.get("pressure")
    # Moved or grown as a whole, a stroke keeps its outline: only one drawn at a very different size
    # or stretched one way is shaped again.
    key = (id(source), id(levels), tool, round(height / width, 4), round(thickness / width, 5),
           round(math.log2(max(1e-3, width))))
    count = (len(source), sum(map(len, source)) if parts else 0)
    kept = _outlines.get(key)
    if kept is not None and kept[3] == count:
        _outlines.move_to_end(key)
        return kept[2], width / kept[4]
    path = _empty()
    for number, part in enumerate(parts or [source]):
        if not part:
            continue
        points = [(px * width, py * height) for px, py in part]
        stored = levels[number] if levels and number < len(levels) else None
        if tool != "signature":
            stored = [1.0] * len(points)
        elif not stored or len(stored) != len(points):
            stored = ink_pressure(points)
        add_outline(path, tool, points, stored, thickness)
    # The lists are kept with the path, so their ids cannot come to mean another stroke.
    _outlines[key] = (source, levels, path, count, width)
    while len(_outlines) > KEPT:
        _outlines.popitem(last=False)
    return path, 1.0


# ----- the line being drawn ----------------------------------------------------------------------
class LiveInk:
    """The outline of a line while it is drawn. Points before `settled` no longer change; their part of
    the outline is made once, in pieces, and only the pieces near the pointer are painted again."""
    PIECE = 12

    def __init__(self, tool, thickness):
        self.tool, self.thickness = tool, thickness
        self.points = []
        self.levels = []        # pressure of the settled points, before the taper at the end
        self.level = 1.0
        self.pieces = []        # [(path, bounds)]
        self.done = 0           # the pieces reach this point
        self.settled = 0

    def grow(self, points, settled):
        self.points, self.settled = points, settled
        if self.tool == "signature":
            while len(self.levels) < settled and len(points) > 1:
                index = len(self.levels)
                self.level = _press(self.level, points[index - 1] if index else points[1], points[index])
                self.levels.append(self.level)
        # Two points short of the settled end the curve is final; four short of the end, so is the taper.
        ready = min(settled - 2, len(points) - 6)
        while ready - self.done >= self.PIECE:
            first, last = self.done, self.done + self.PIECE
            path = self._outline(first, last)
            self.pieces.append((path, path.boundingRect()))
            self.done = last

    def _outline(self, first, last):
        start = max(0, first - 1)
        end = min(len(self.points), last + 2)
        points = self.points[start:end]
        if self.tool == "signature":
            pressure = self.levels[start:end]
            level = pressure[-1] if pressure else 1.0
            for index in range(start + len(pressure), end):
                level = _press(level, self.points[index - 1] if index else self.points[min(1, end - 1)],
                               self.points[index])
                pressure.append(level)
            if len(self.points) > 1:
                _taper(pressure, len(self.points), start)
        else:
            pressure = [1.0] * len(points)
        path = _empty()
        add_outline(path, self.tool, points, pressure, self.thickness, first - start, last - start)
        return path

    def tip_bounds(self):
        """Where a move may change the line: everything after the finished pieces."""
        near = self.points[max(0, self.done - 1):]
        if not near:
            return QRectF()
        xs, ys = [x for x, _ in near], [y for _, y in near]
        reach = self.thickness * .7 + 3
        return QRectF(QPointF(min(xs) - reach, min(ys) - reach), QPointF(max(xs) + reach, max(ys) + reach))

    def outline(self, area=None):
        """The line as one path; with an area, only what may show inside it."""
        path = _empty()
        for piece, bounds in self.pieces:
            if area is None or bounds.intersects(area):
                path.addPath(piece)
        if self.points:
            path.addPath(self._outline(self.done, len(self.points) - 1))
        return path


class SteadyLine:
    """Pointer samples as a calm pen line while it is drawn: the same evening out as steady_ink, done
    once for each point. `settled` points no longer change."""

    def __init__(self, x, y, spacing):
        self.raw, self.steady, self.spacing = [(x, y)], [(x, y)], spacing
        self.points = [(x, y)]

    @property
    def settled(self):
        return len(self.steady)

    def add(self, x, y):
        raw, steady = self.raw, self.steady
        if math.hypot(x - raw[-1][0], y - raw[-1][1]) < self.spacing:
            self.points = steady + raw[len(steady):-1] + [(x, y)] if len(raw) > 1 else [raw[0], (x, y)]
            return
        raw.append((x, y))
        while len(steady) <= len(raw) - 3:
            index = len(steady)
            near = raw[max(0, index - 2):index + 3]
            steady.append(even_points(even_points(near))[2] if index > 1 else
                          even_points(even_points(raw[:index + 3]))[index])
        self.points = steady + raw[len(steady):]
