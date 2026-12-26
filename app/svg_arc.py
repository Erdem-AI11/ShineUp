"""SVG's elliptical arc as cubic curves (the way from its end points to its centre is in SVG 1.1, F.6)."""
import math

from PySide6.QtCore import QPointF


def arc_to(path, start, rx, ry, turn, large, sweep, end):
    rx, ry = abs(rx), abs(ry)
    if (start - end).manhattanLength() < 1e-9:
        return
    if rx < 1e-9 or ry < 1e-9:
        path.lineTo(end)
        return
    cos, sin = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    dx, dy = (start.x() - end.x()) / 2, (start.y() - end.y()) / 2
    x, y = cos * dx + sin * dy, -sin * dx + cos * dy
    grow = (x / rx) ** 2 + (y / ry) ** 2
    if grow > 1:                              # too small to reach: grown until it just does
        rx, ry = rx * math.sqrt(grow), ry * math.sqrt(grow)
    under = (rx * y) ** 2 + (ry * x) ** 2
    share = math.sqrt(max(0.0, ((rx * ry) ** 2 - under) / under)) * (-1 if large == sweep else 1)
    cx, cy = share * rx * y / ry, -share * ry * x / rx
    middle = QPointF(cos * cx - sin * cy + (start.x() + end.x()) / 2, sin * cx + cos * cy + (start.y() + end.y()) / 2)
    first = math.atan2((y - cy) / ry, (x - cx) / rx)
    span = math.atan2((-y - cy) / ry, (-x - cx) / rx) - first
    if sweep and span < 0:
        span += 2 * math.pi
    elif not sweep and span > 0:
        span -= 2 * math.pi
    pieces = max(1, math.ceil(abs(span) / (math.pi / 2) - 1e-6))
    step = span / pieces
    reach = 4 / 3 * math.tan(step / 4)

    def at(px, py):
        return QPointF(middle.x() + cos * rx * px - sin * ry * py, middle.y() + sin * rx * px + cos * ry * py)

    for piece in range(pieces):
        a, b = first + piece * step, first + (piece + 1) * step
        path.cubicTo(at(math.cos(a) - reach * math.sin(a), math.sin(a) + reach * math.cos(a)),
                     at(math.cos(b) + reach * math.sin(b), math.sin(b) - reach * math.cos(b)),
                     end if piece == pieces - 1 else at(math.cos(b), math.sin(b)))
