"""The eraser's three ways of rubbing out ink (pen, pencil, brush, marker... strokes).

stroke - touch a line and the whole line goes, in one go (the original eraser);
rub    - like a real eraser: only the ink under it goes, so a line can be cut in two;
area   - draw round a region and the ink inside it goes.

Strokes keep their points in a unit box ((px - x) / w): these helpers work in slide units and
write the pieces that are left back as a stroke with fresh bounds.
"""
import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPolygonF

MODES = ("area", "rub", "stroke")
STEP = 2.0   # slide units between points once a stroke is cut, so a cut lands where the eraser is


def _parts(item):
    return [list(part) for part in (item.get("parts") or [item.get("points") or []]) if part]


def _pressures(item, parts):
    pressure = item.get("pressure")
    if isinstance(pressure, list) and len(pressure) == len(parts) and all(
            isinstance(p, list) and len(p) == len(part) for p, part in zip(pressure, parts)):
        return pressure
    return None


def _absolute(item, part):
    """Points on the slide, where they are seen (a turned drawing included)."""
    x, y, w, h = item["x"], item["y"], item["w"], item["h"]
    points = [(x + px * w, y + py * h) for px, py in part]
    angle = float(item.get("rotation", 0) or 0)
    if angle:
        cx, cy = x + w / 2, y + h / 2
        cos, sin = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        points = [(cx + (px - cx) * cos - (py - cy) * sin, cy + (px - cx) * sin + (py - cy) * cos) for px, py in points]
    return points


def _dense(points, levels, box=None, step=STEP):
    """Extra points along long segments, so the eraser can cut between the drawn ones. Only inside `box`, when
    it is given: a line rubbed again and again would otherwise grow heavier each time."""
    if len(points) < 2:
        return points, levels
    out, out_levels = [points[0]], [levels[0]] if levels else None
    for index in range(1, len(points)):
        (ax, ay), (bx, by) = points[index - 1], points[index]
        count = max(1, int(math.hypot(bx - ax, by - ay) / step))
        if box is not None and (max(ax, bx) < box[0] or min(ax, bx) > box[2] or max(ay, by) < box[1] or min(ay, by) > box[3]):
            count = 1
        for k in range(1, count + 1):
            t = k / count
            out.append((ax + (bx - ax) * t, ay + (by - ay) * t))
            if out_levels is not None:
                a, b = levels[index - 1], levels[index]
                out_levels.append(a + (b - a) * t)
    return out, out_levels


def _missed(item, gone):
    """A quick look: the eraser is nowhere near this stroke."""
    box = getattr(gone, "box", None)
    if box is None or item.get("rotation"):
        return False
    return (item["x"] > box[2] or item["x"] + item["w"] < box[0] or item["y"] > box[3] or item["y"] + item["h"] < box[1])


def _reached(points, gone):
    """Whether the eraser touches the line through the points, between them too."""
    if len(points) == 1:
        return gone(*points[0])
    left, top, right, bottom = getattr(gone, "box", None) or (-math.inf, -math.inf, math.inf, math.inf)
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        if (ax < left and bx < left) or (ax > right and bx > right) or (ay < top and by < top) or (ay > bottom and by > bottom):
            continue
        count = max(1, int(math.hypot(bx - ax, by - ay) / STEP))
        if any(gone(ax + (bx - ax) * k / count, ay + (by - ay) * k / count) for k in range(count + 1)):
            return True
    return False


def bent(item, gone):
    """Where a rub may have changed the look of this stroke: (left, top, right, bottom). A smooth line bends
    a little up to two points away from a cut."""
    left, top, right, bottom = gone.box
    xs, ys = [left, right], [top, bottom]
    for part in _parts(item):
        points = _absolute(item, part)
        for k, ((ax, ay), (bx, by)) in enumerate(zip(points, points[1:])):
            if max(ax, bx) >= left and min(ax, bx) <= right and max(ay, by) >= top and min(ay, by) <= bottom:
                for x, y in points[max(0, k - 2):k + 4]:
                    xs.append(x)
                    ys.append(y)
    return min(xs), min(ys), max(xs), max(ys)


def touches(item, gone):
    return not _missed(item, gone) and any(_reached(_absolute(item, part), gone) for part in _parts(item))


def cut_stroke(item, gone):
    """Remove the ink where gone(x, y) is true. Returns None if nothing was touched, [] if the whole
    stroke went, or the new stroke dict (same look, the pieces that are left)."""
    parts = _parts(item)
    if not parts or _missed(item, gone):
        return None
    pressures = _pressures(item, parts)
    pieces, piece_levels, touched = [], [], False
    for number, part in enumerate(parts):
        points = _absolute(item, part)
        levels = pressures[number] if pressures else None
        if not _reached(points, gone):
            pieces.append(points)
            piece_levels.append(levels)
            continue
        touched = True
        points, levels = _dense(points, levels, getattr(gone, "box", None))
        run, run_levels = [], []
        for index, (px, py) in enumerate(points):
            if gone(px, py):
                if len(run) >= 2:
                    pieces.append(run)
                    piece_levels.append(run_levels if levels else None)
                run, run_levels = [], []
            else:
                run.append((px, py))
                if levels:
                    run_levels.append(levels[index])
        if len(run) >= 2:
            pieces.append(run)
            piece_levels.append(run_levels if levels else None)
    if not touched:
        return None
    if not pieces:
        return []
    xs = [px for piece in pieces for px, _ in piece]
    ys = [py for piece in pieces for _, py in piece]
    left, top = min(xs), min(ys)
    width, height = max(1.0, max(xs) - left), max(1.0, max(ys) - top)
    relative = [[((px - left) / width, (py - top) / height) for px, py in piece] for piece in pieces]
    # What is left is stored upright, as it is seen: the turn is baked into the points.
    stroke = {**item, "x": left, "y": top, "w": width, "h": height, "points": relative[0]}
    stroke.pop("rotation", None)
    if len(relative) > 1 or item.get("parts"):
        stroke["parts"] = relative
    else:
        stroke.pop("parts", None)
    if pressures and all(level is not None for level in piece_levels):
        stroke["pressure"] = piece_levels
    else:
        stroke.pop("pressure", None)
    return stroke


def near_segment(start, end, reach):
    """gone() for a rub from start to end (slide units) with an eraser `reach` across."""
    (ax, ay), (bx, by) = start, end
    dx, dy = bx - ax, by - ay
    length = dx * dx + dy * dy

    def gone(px, py):
        t = 0.0 if not length else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length))
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy)) <= reach
    gone.box = min(ax, bx) - reach, min(ay, by) - reach, max(ax, bx) + reach, max(ay, by) + reach
    return gone


def inside_area(outline):
    """gone() for the region drawn round with the area eraser."""
    polygon = QPolygonF([QPointF(x, y) for x, y in outline])
    bounds = polygon.boundingRect()

    def gone(px, py):
        return polygon.containsPoint(QPointF(px, py), Qt.FillRule.WindingFill)
    gone.box = bounds.left(), bounds.top(), bounds.right(), bounds.bottom()
    return gone


def erase(items, gone_for, fixed=None, whole=False):
    """Rub out ink in every visible, unlocked stroke (in place). gone_for(item) gives the test for
    that stroke (a thick line is caught a little sooner). fixed(index): one that must stay. With `whole`
    a line that is touched goes altogether. Returns True if any ink changed."""
    changed = False
    for index in range(len(items) - 1, -1, -1):
        item = items[index]
        if item.get("type") != "stroke" or item.get("hidden") or item.get("locked"):
            continue
        gone = gone_for(item)
        if _missed(item, gone) or (fixed is not None and fixed(index)):
            continue
        result = cut_stroke(item, gone) if not whole else [] if touches(item, gone) else None
        if result is None:
            continue
        changed = True
        if result == []:
            items.pop(index)
        else:
            items[index] = result
    return changed
