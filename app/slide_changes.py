"""The simple slide changes: the slide that leaves is taken away piece by piece over the one that comes.

paint(painter, style, t, old, new, rect, draw) draws one frame, called by app.graphics.paint_transition. All but the
ones in NEEDS_NEW are drawn over the incoming slide."""
import math

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainterPath, QPolygonF, QRegion

NAMES = {"wipe": "Wipe", "split": "Open from the middle", "doors": "Doors", "rise": "Push up", "black": "Through black", "card": "Card",
         "circle": "Circle", "diamond": "Diamond", "plus": "Plus", "clock": "Clock hand", "wedge": "Fan", "strips": "Diagonal",
         "blinds": "Blinds", "bars": "Bars", "comb": "Comb", "checker": "Checkerboard", "dissolve": "Dissolve"}
NEEDS_NEW = {"rise", "card"}
MS = {"wipe": 600, "split": 600, "doors": 700, "rise": 520, "black": 800, "card": 800, "clock": 800, "wedge": 700, "dissolve": 700}
USUAL = 650
SOFT = 14            # steps of the wipe's soft edge


def _part(painter, picture, target, source):
    if isinstance(picture, QImage):
        painter.drawImage(target, picture, source)
    else:
        painter.drawPixmap(target, picture, source)


def _tiles(rect, across, down):
    """Whole-numbered tiles that meet without a gap."""
    xs = [round(rect.x() + rect.width() * n / across) for n in range(across + 1)]
    ys = [round(rect.y() + rect.height() * n / down) for n in range(down + 1)]
    return xs, ys


def _fan(center, reach, start, sweep):
    """A pie piece: degrees clockwise from twelve o'clock."""
    steps = max(2, math.ceil(abs(sweep) / 6))
    points = [center]
    for n in range(steps + 1):
        angle = math.radians(start + sweep * n / steps)
        points.append(QPointF(center.x() + reach * math.sin(angle), center.y() - reach * math.cos(angle)))
    path = QPainterPath()
    path.addPolygon(QPolygonF(points))
    path.closeSubpath()
    return path


def _left(style, t, rect):
    """What is still seen of the old slide: a path or a region."""
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    middle, reach = rect.center(), math.hypot(w, h) / 2 + 1
    whole = QPainterPath()
    whole.addRect(rect)
    hole = QPainterPath()
    if style == "split":
        hole.addRect(QRectF(middle.x() - w / 2 * t, y, w * t, h))
    elif style == "circle":
        hole.addEllipse(middle, reach * t, reach * t)
    elif style == "diamond":
        far = (w + h) / 2 * t
        hole.addPolygon(QPolygonF([QPointF(middle.x(), middle.y() - far), QPointF(middle.x() + far, middle.y()),
                                   QPointF(middle.x(), middle.y() + far), QPointF(middle.x() - far, middle.y())]))
        hole.closeSubpath()
    elif style == "plus":
        hole.setFillRule(Qt.FillRule.WindingFill)
        hole.addRect(QRectF(middle.x() - w / 2 * t, y, w * t, h))
        hole.addRect(QRectF(x, middle.y() - h / 2 * t, w, h * t))
    elif style == "clock":
        return _fan(middle, reach, 360 * t, 360 * (1 - t)).intersected(whole)
    elif style == "wedge":
        return _fan(middle, reach, 180 * t, 360 * (1 - t)).intersected(whole)
    elif style == "strips":
        rows = 12
        xs, ys = _tiles(rect, 1, rows)
        region, step = QRegion(), h / rows
        for row in range(rows):
            edge = round(x + (w + h) * t - row * step)
            region += QRect(max(edge, xs[0]), ys[row], max(0, xs[1] - max(edge, xs[0])), ys[row + 1] - ys[row])
        return region
    elif style == "blinds":
        count = 8
        xs, ys = _tiles(rect, count, 1)
        region = QRegion()
        for n in range(count):
            gone = round((xs[n + 1] - xs[n]) * t)
            region += QRect(xs[n] + gone, ys[0], xs[n + 1] - xs[n] - gone, ys[1] - ys[0])
        return region
    elif style == "checker":
        across, down = 12, 7
        xs, ys = _tiles(rect, across, down)
        region = QRegion()
        for row in range(down):
            for col in range(across):
                own = min(1.0, max(0.0, t * 2 - (row + col) % 2))        # the white squares first, then the black ones
                gone = round((xs[col + 1] - xs[col]) * own)
                region += QRect(xs[col] + gone, ys[row], xs[col + 1] - xs[col] - gone, ys[row + 1] - ys[row])
        return region
    elif style == "bars":
        count = 48
        xs, ys = _tiles(rect, count, 1)
        region = QRegion()
        for n in range(count):
            if (n * 29 + 11) % count >= t * count:
                region += QRect(xs[n], ys[0], xs[n + 1] - xs[n], ys[1] - ys[0])
        return region
    elif style == "dissolve":
        across, down = 40, 23
        xs, ys = _tiles(rect, across, down)
        region, count = QRegion(), across * down
        for row in range(down):
            for col in range(across):
                if ((row * across + col) * 523 + 77) % count >= t * count:      # 523 shares no factor with 920: every tile once
                    region += QRect(xs[col], ys[row], xs[col + 1] - xs[col], ys[row + 1] - ys[row])
        return region
    return whole.subtracted(hole)


def paint(painter, style, t, old, new, rect, draw):
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    width, height = old.width(), old.height()
    painter.save()
    if style == "rise":
        draw(rect.translated(0, -t * h), old)
        draw(rect.translated(0, h - t * h), new)
    elif style == "black":
        if t < .5:
            draw(rect, old)
        painter.fillRect(rect, QColor(0, 0, 0, round(255 * (1 - abs(1 - 2 * t)))))
    elif style == "wipe":
        band = w * .16
        edge = (w + band) * t - band                    # before it the new slide, after it and the band the old one
        for n in range(SOFT):
            left = max(0.0, edge + band * n / SOFT)
            right = min(w, edge + band * (n + 1) / SOFT)
            if right > left:
                painter.setOpacity((n + .5) / SOFT)
                _part(painter, old, QRectF(x + left, y, right - left, h), QRectF(left / w * width, 0, (right - left) / w * width, height))
        painter.setOpacity(1)
        rest = max(0.0, edge + band)
        if rest < w:
            _part(painter, old, QRectF(x + rest, y, w - rest, h), QRectF(rest / w * width, 0, (w - rest) / w * width, height))
    elif style == "doors":
        half = w / 2 * (1 - t)
        if half > .5:
            _part(painter, old, QRectF(x, y, half, h), QRectF((w / 2 - half) / w * width, 0, half / w * width, height))
            _part(painter, old, QRectF(x + w - half, y, half, h), QRectF(width / 2, 0, half / w * width, height))
    elif style == "comb":
        rows = 10
        _xs, ys = _tiles(rect, 1, rows)
        for row in range(rows):
            tall = ys[row + 1] - ys[row]
            source = QRectF(0, (ys[row] - y) / h * height, width, tall / h * height)
            _part(painter, old, QRectF(x + (w if row % 2 else -w) * t, ys[row], w, tall), source)
    elif style == "card":
        from app.graphics import _draw_on, _quad
        painter.fillRect(rect, QColor("#000000"))
        turned = t >= .5
        angle = math.radians(180 * t - (180 if turned else 0))
        depth, middle = w * 2.2, rect.center()
        shrink = 1 - .12 * math.sin(math.pi * t)

        def edge(side):
            near = depth / (depth + side * w / 2 * math.sin(angle))
            return middle.x() + side * w / 2 * math.cos(angle) * near * shrink, h / 2 * near * shrink
        (x1, h1), (x2, h2) = edge(-1), edge(1)
        if x2 - x1 > .5:
            _draw_on(painter, new if turned else old, draw, _quad(((x1, middle.y() - h1), (x2, middle.y() - h2), (x2, middle.y() + h2),
                                                                    (x1, middle.y() + h1))), .5 * abs(math.sin(angle)))
    else:
        left = _left(style, t, rect)
        if isinstance(left, QRegion):
            painter.setClipRegion(left, Qt.ClipOperation.IntersectClip)
            empty = left.isEmpty()
        else:
            painter.setRenderHint(painter.RenderHint.Antialiasing)
            painter.setClipPath(left, Qt.ClipOperation.IntersectClip)
            empty = left.isEmpty()
        if not empty:
            draw(rect, old)
    painter.restore()
