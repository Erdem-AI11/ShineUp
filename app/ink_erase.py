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


def _dense(points, levels, step=STEP):
    """Extra points along long segments, so the eraser can cut between the drawn ones."""
    if len(points) < 2:
        return points, levels
    out, out_levels = [points[0]], [levels[0]] if levels else None
    for index in range(1, len(points)):
        (ax, ay), (bx, by) = points[index - 1], points[index]
        count = max(1, int(math.hypot(bx - ax, by - ay) / step))
        for k in range(1, count + 1):
            t = k / count
            out.append((ax + (bx - ax) * t, ay + (by - ay) * t))
            if out_levels is not None:
                a, b = levels[index - 1], levels[index]
                out_levels.append(a + (b - a) * t)
    return out, out_levels


def cut_stroke(item, gone):
    """Remove the ink where gone(x, y) is true. Returns None if nothing was touched, [] if the whole
    stroke went, or the new stroke dict (same look, the pieces that are left)."""
    parts = _parts(item)
    if not parts:
        return None
    pressures = _pressures(item, parts)
    pieces, piece_levels, touched = [], [], False
    for number, part in enumerate(parts):
        points = _absolute(item, part)
        levels = pressures[number] if pressures else None
        if not any(gone(px, py) for px, py in points) and not any(
                gone(px, py) for px, py in _dense(points, None, STEP * 2)[0]):
            pieces.append(points)
            piece_levels.append(levels)
            continue
        touched = True
        points, levels = _dense(points, levels)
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
    return gone


def inside_area(outline):
    """gone() for the region drawn round with the area eraser."""
    polygon = QPolygonF([QPointF(x, y) for x, y in outline])
    return lambda px, py: polygon.containsPoint(QPointF(px, py), Qt.FillRule.WindingFill)


def erase(items, gone_for):
    """Rub out ink in every visible, unlocked stroke (in place). gone_for(item) gives the test for
    that stroke (a thick line is caught a little sooner). Returns True if any ink changed."""
    changed = False
    for index in range(len(items) - 1, -1, -1):
        item = items[index]
        if item.get("hidden") or item.get("locked") or item.get("type") != "stroke":
            continue
        result = cut_stroke(item, gone_for(item))
        if result is None:
            continue
        changed = True
        if result == []:
            items.pop(index)
        else:
            items[index] = result
    return changed
