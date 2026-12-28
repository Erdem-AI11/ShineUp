"""The charts that stand without a row of columns: half donut, radar, scatter, funnel, treemap, radial bars.

Each function paints into `rect` (slide units); `app/charts.py` picks the one a chart asks for. An item with
"bare" set is drawn without any words: the small pictures in the menus are the charts themselves.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainterPath, QPen, QPolygonF

from app import charts

CENTRE = Qt.AlignmentFlag.AlignCenter
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def faint(ink, share):
    color = QColor(ink)
    color.setAlphaF(share)
    return color


def _amounts(entry):
    return [max(0.0, v or 0.0) for v in entry["values"]]


def _nothing(painter, ink, box):
    painter.setPen(QPen(ink, 1.2, Qt.PenStyle.DashLine))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(box, 6, 6)


def _text(painter, metrics, box, how, words):
    painter.drawText(box, how, metrics.elidedText(words, Qt.TextElideMode.ElideRight, box.width()))


def draw_half(painter, item, rect, labels, entry, colors, ink):
    values, area = _amounts(entry), QRectF(rect)
    total = sum(values)
    if item.get("show_legend", True) and not item.get("bare"):
        entries = [(label, colors[n % len(colors)]) for n, label in enumerate(labels)]
        area.setBottom(area.bottom() - charts._legend(painter, item, rect, entries, ink))
    radius = min(area.width() / 2, area.height()) - 4
    if radius <= 10:
        return
    centre = QPointF(area.center().x(), area.center().y() + radius / 2)
    circle = QRectF(centre.x() - radius, centre.y() - radius, 2 * radius, 2 * radius)
    if total <= 0:
        return _nothing(painter, ink, QRectF(circle.left(), circle.top(), 2 * radius, radius))
    hole = circle.adjusted(radius * .45, radius * .45, -radius * .45, -radius * .45)
    font = charts._font(item, .8, bold=True)
    metrics = QFontMetricsF(font)
    angle = 180.0
    for n, value in enumerate(values):
        if value <= 0:
            continue
        span = -180.0 * value / total
        path = QPainterPath()
        hair = min(math.degrees(max(.8, radius * .009) / (radius * .775)), -span / 4) if value < total else 0
        path.arcMoveTo(circle, angle - hair)
        path.arcTo(circle, angle - hair, span + 2 * hair)
        path.arcTo(hole, angle + span + hair, -span - 2 * hair)
        path.closeSubpath()
        color = colors[n % len(colors)]
        painter.fillPath(path, color)
        if item.get("show_values", True) and -span >= 11:
            middle, reach = math.radians(angle + span / 2), radius * .775
            painter.setFont(font)
            painter.setPen(charts._contrast(color))
            painter.drawText(QRectF(centre.x() + reach * math.cos(middle) - 40, centre.y() - reach * math.sin(middle) - metrics.height() / 2,
                                    80, metrics.height()), CENTRE, f"{round(100 * value / total)}%")
        angle += span
    if not item.get("bare"):
        painter.setPen(ink)
        size, words = 1.5, charts.number_text(total)
        while size > .5 and QFontMetricsF(charts._font(item, size, bold=True)).horizontalAdvance(words) > hole.width() * .74:
            size -= .1
        painter.setFont(charts._font(item, size, bold=True))
        painter.drawText(QRectF(hole.left(), centre.y() - radius * .4, hole.width(), radius * .4), CENTRE, words)


def draw_radar(painter, item, rect, labels, series, colors, ink):
    bare, area = item.get("bare"), QRectF(rect)
    if item.get("show_legend", True) and len(series) > 1 and not bare:
        area.setBottom(area.bottom() - charts._legend(painter, item, rect, [(s["name"], colors[n % len(colors)])
                                                                             for n, s in enumerate(series)], ink))
    small = charts._font(item, .86)
    metrics = QFontMetricsF(small)
    painter.setFont(small)
    count = len(labels)
    names = 0 if bare else min(area.width() * .24, max(metrics.horizontalAdvance(l) for l in labels) + 8)
    tall = 0 if bare else metrics.height() * 1.25
    radius = min(area.width() / 2 - names, area.height() / 2 - tall) - 3
    if radius <= 10:
        return
    values = [v for s in series for v in s["values"] if v is not None]
    ticks = charts.nice_ticks(min(values, default=0), max(values, default=1), 4)
    low, high = ticks[0], ticks[-1]
    centre = area.center()

    def spot(n, share):
        angle = 2 * math.pi * n / count - math.pi / 2
        return QPointF(centre.x() + radius * share * math.cos(angle), centre.y() + radius * share * math.sin(angle))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    for tick in ticks[1:] if not bare else ticks[-1:]:
        painter.setPen(QPen(faint(ink, .4 if tick == high else .18), 1))
        painter.drawPolygon(QPolygonF([spot(n, (tick - low) / (high - low)) for n in range(count)]))
    for n, label in enumerate(labels):
        painter.setPen(QPen(faint(ink, .18), 1))
        painter.drawLine(centre, spot(n, 1))
        if bare:
            continue
        end = spot(n, 1)
        side = (end.x() - centre.x()) / radius
        width = area.width() * .5 if abs(side) < .2 else names - 6
        left = end.x() - width / 2 if abs(side) < .2 else end.x() + 6 if side > 0 else end.x() - width - 6
        top = end.y() - metrics.height() / 2 + (end.y() - centre.y()) / radius * metrics.height() * .62
        painter.setPen(ink)
        _text(painter, metrics, QRectF(left, top, width, metrics.height()), CENTRE if abs(side) < .2 else LEFT if side > 0 else RIGHT, label)
    dots = max(2.6, item.get("font", 16) * .2)
    for s, entry in enumerate(series):
        color = colors[s % len(colors)]
        points = [spot(n, ((v if v is not None else max(0, low)) - low) / (high - low)) for n, v in enumerate(entry["values"])]
        painter.setPen(QPen(color, max(1.8, item.get("font", 16) * .15), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(faint(color, .16))
        painter.drawPolygon(QPolygonF(points))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        for point in points if not bare else ():
            painter.drawEllipse(point, dots, dots)
    if item.get("show_values", True) and not bare:
        painter.setFont(charts._font(item, .72))
        painter.setPen(faint(ink, .85))
        roomy = radius / (len(ticks) - 1) > metrics.height() * .8
        for tick in ticks[1:] if roomy else ticks[-1::-2]:
            if tick == low:
                continue
            at = spot(0, (tick - low) / (high - low))
            painter.drawText(QRectF(at.x() + 4, at.y() + 1, 80, metrics.height()), LEFT, charts.number_text(tick))


def scatter_axes(series):
    """(across, [up, ...]): the first column of numbers runs along the bottom, the others stand up from it."""
    if len(series) > 1:
        return series[0], series[1:]
    return {"name": "", "values": [n + 1.0 for n in range(len(series[0]["values"]))]}, series


def draw_scatter(painter, item, rect, labels, series, colors, ink):
    bare, area = item.get("bare"), QRectF(rect)
    across, ups = scatter_axes(series)
    if item.get("show_legend", True) and len(ups) > 1 and not bare:
        area.setBottom(area.bottom() - charts._legend(painter, item, rect, [(s["name"], colors[n % len(colors)])
                                                                             for n, s in enumerate(ups)], ink))
    dots = [(x, y, s, label) for s, up in enumerate(ups) for x, y, label in zip(across["values"], up["values"], labels)
            if x is not None and y is not None]
    small = charts._font(item, .86)
    metrics = QFontMetricsF(small)
    painter.setFont(small)
    line = metrics.height()
    flat = charts.nice_ticks(min((d[0] for d in dots), default=0), max((d[0] for d in dots), default=1), 6, zero=False)
    tall = charts.nice_ticks(min((d[1] for d in dots), default=0), max((d[1] for d in dots), default=1), 5, zero=False)
    if bare:
        plot = QRectF(area.adjusted(1, 1, -1, -1))
    else:
        side = max(metrics.horizontalAdvance(charts.number_text(t)) for t in tall) + 10
        up_name = line * 1.4 if len(ups) == 1 and ups[0]["name"] else line * .5
        plot = QRectF(area.left() + side, area.top() + up_name, area.width() - side - metrics.horizontalAdvance(charts.number_text(flat[-1])) / 2 - 4,
                      area.height() - up_name - line - 8 - (line * 1.1 if across["name"] else 0))
    if plot.width() < 10 or plot.height() < 10:
        return
    place = lambda x, y: QPointF(plot.left() + (x - flat[0]) / (flat[-1] - flat[0]) * plot.width(),
                                 plot.bottom() - (y - tall[0]) / (tall[-1] - tall[0]) * plot.height())
    if not bare:
        for tick in flat:
            at = place(tick, tall[0])
            painter.setPen(QPen(faint(ink, .13), 1))
            painter.drawLine(at, place(tick, tall[-1]))
            painter.setPen(ink)
            painter.drawText(QRectF(at.x() - 40, plot.bottom() + 5, 80, line), CENTRE, charts.number_text(tick))
        for tick in tall:
            at = place(flat[0], tick)
            painter.setPen(QPen(faint(ink, .13), 1))
            painter.drawLine(at, place(flat[-1], tick))
            painter.setPen(ink)
            painter.drawText(QRectF(area.left(), at.y() - line / 2, plot.left() - area.left() - 8, line), RIGHT, charts.number_text(tick))
        if across["name"]:
            _text(painter, metrics, QRectF(plot.left(), plot.bottom() + 5 + line * 1.05, plot.width(), line), CENTRE, across["name"])
        if len(ups) == 1 and ups[0]["name"]:
            _text(painter, metrics, QRectF(area.left(), area.top(), area.width(), line), LEFT, ups[0]["name"])
    painter.setPen(QPen(faint(ink, .45), 1))
    painter.drawLine(plot.bottomLeft(), plot.bottomRight())
    painter.drawLine(plot.bottomLeft(), plot.topLeft())
    size = max(3.6, item.get("font", 16) * .32)
    for x, y, s, label in dots:
        at, color = place(x, y), colors[s % len(colors)]
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(faint(color, .82))
        painter.drawEllipse(at, size, size)
        if item.get("show_values", True) and not bare and label:
            wide = metrics.horizontalAdvance(label) + 2
            right = at.x() + size + 4
            if right + wide > rect.right():
                right = at.x() - size - 4 - wide
            painter.setPen(ink)
            painter.drawText(QRectF(right, at.y() - line / 2, wide, line), LEFT, label)


def draw_funnel(painter, item, rect, labels, entry, colors, ink):
    bare, values = item.get("bare"), _amounts(entry)
    top = max(values, default=0)
    if top <= 0:
        return _nothing(painter, ink, rect.adjusted(2, 2, -2, -2))
    for size in (.92, .8, .68, .56):        # no taller than the steps
        font = charts._font(item, size)
        metrics = QFontMetricsF(font)
        if metrics.height() * .8 <= rect.height() / len(values) * .74:
            break
    painter.setFont(font)
    names = 0 if bare else min(rect.width() * .34, max(metrics.horizontalAdvance(l) for l in labels) + 16)
    plot = QRectF(rect.left() + names, rect.top() + 1, rect.width() - names - 1, rect.height() - 2)
    band = plot.height() / len(values)
    bar, middle = band * .74, plot.center().x()
    color = colors[0]
    for n, (label, value) in enumerate(zip(labels, values)):
        y, width = plot.top() + band * n + (band - bar) / 2, max(2.0, plot.width() * value / top)
        box = QRectF(middle - width / 2, y, width, bar)
        if n + 1 < len(values):         # a soft slope down to the next step
            after = max(2.0, plot.width() * values[n + 1] / top)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(faint(color, .2))
            painter.drawPolygon(QPolygonF([QPointF(box.left(), box.bottom()), QPointF(box.right(), box.bottom()),
                                           QPointF(middle + after / 2, y + band), QPointF(middle - after / 2, y + band)]))
        path = QPainterPath()
        corner = min(4.0, bar / 4, width / 2)
        path.addRoundedRect(box, corner, corner)
        painter.fillPath(path, color)
        if bare:
            continue
        painter.setPen(ink)
        _text(painter, metrics, QRectF(rect.left(), y, names - 12, bar), RIGHT, label)
        if item.get("show_values", True):
            words = charts.number_text(value)
            wide = metrics.horizontalAdvance(words)
            inside = wide + 12 <= width
            painter.setPen(charts._contrast(color) if inside else ink)
            painter.drawText(box if inside else QRectF(box.right() + 6, y, wide + 4, bar), CENTRE, words)


def tiles(values, box):
    """One box for each value, their areas in proportion and as square as they can be (values: largest first)."""
    placed, left, room = [], list(values), QRectF(box)
    while left:
        side = min(room.width(), room.height())
        whole = room.width() * room.height() / sum(left)

        def worst(row):
            depth = sum(row) * whole / side
            return max(max(depth * depth / (v * whole), v * whole / (depth * depth)) for v in row)

        row = 1
        while row < len(left) and worst(left[:row + 1]) <= worst(left[:row]):
            row += 1
        depth, along = sum(left[:row]) * whole / side, 0.0
        for value in left[:row]:
            long = value * whole / depth
            placed.append(QRectF(room.left(), room.top() + along, depth, long) if room.width() >= room.height() else
                          QRectF(room.left() + along, room.top(), long, depth))
            along += long
        if room.width() >= room.height():
            room.setLeft(min(room.right(), room.left() + depth))
        else:
            room.setTop(min(room.bottom(), room.top() + depth))
        left = left[row:]
        if left and min(room.width(), room.height()) < 1e-3:
            placed += [QRectF(room.topLeft(), room.topLeft())] * len(left)
            break
    return placed


def draw_treemap(painter, item, rect, labels, entry, colors, ink):
    values = _amounts(entry)
    order = sorted((n for n, v in enumerate(values) if v > 0), key=lambda n: -values[n])
    if not order:
        return _nothing(painter, ink, rect.adjusted(2, 2, -2, -2))
    total = sum(values)
    for n, box in zip(order, tiles([values[n] for n in order], rect)):
        box = box.adjusted(1.2, 1.2, -1.2, -1.2)
        if box.width() < 1 or box.height() < 1:
            continue
        color = colors[n % len(colors)]
        path = QPainterPath()
        path.addRoundedRect(box, 3, 3)
        painter.fillPath(path, color)
        inner = box.adjusted(8, 7, -6, -7)
        for size in (.95, .82, .7):
            name_font, value_font = charts._font(item, size, bold=True), charts._font(item, size * .9)
            names, numbers = QFontMetricsF(name_font), QFontMetricsF(value_font)
            if names.horizontalAdvance(labels[n]) <= inner.width() and names.height() <= inner.height():
                break
        if item.get("bare") or inner.width() < names.averageCharWidth() * 3 or inner.height() < names.height() * .9:
            continue
        painter.setPen(charts._contrast(color))
        painter.setFont(name_font)
        _text(painter, names, QRectF(inner.left(), inner.top(), inner.width(), names.height()), LEFT, labels[n])
        if item.get("show_values", True) and inner.height() >= names.height() + numbers.height():
            painter.setFont(value_font)
            words = f"{charts.number_text(values[n])}  ({round(100 * values[n] / total)}%)"
            if numbers.horizontalAdvance(words) > inner.width():
                words = charts.number_text(values[n])
            _text(painter, numbers, QRectF(inner.left(), inner.top() + names.height() * 1.05, inner.width(), numbers.height()), LEFT, words)


def draw_radial(painter, item, rect, labels, entry, colors, ink):
    bare, values = item.get("bare"), _amounts(entry)
    radius = min(rect.width(), rect.height()) / 2 - 2
    if radius <= 10:
        return
    high = charts.nice_ticks(0, max(values, default=0))[-1]
    step = radius * .74 / len(values)
    thick = step * .72
    font = charts._font(item, min(.9, step * .74 / max(1.0, float(item.get("font", 16)))))
    metrics = QFontMetricsF(font)
    painter.setFont(font)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    room = rect.center().x() - rect.left() - 8
    for n, (label, value) in enumerate(zip(labels, values)):
        r = radius - step * n - step / 2
        ring = QRectF(rect.center().x() - r, rect.center().y() - r, 2 * r, 2 * r)
        pen = QPen(faint(ink, .1), thick, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)
        painter.setPen(pen)
        painter.drawArc(ring, 90 * 16, -270 * 16)
        color = colors[n % len(colors)]
        if value > 0:
            pen.setColor(color)
            painter.setPen(pen)
            painter.drawArc(ring, 90 * 16, -round(270 * 16 * value / high))
        if bare:
            continue
        # The empty quarter holds the names, each at the start of its own ring.
        words = f"{label}  {charts.number_text(value)}" if item.get("show_values", True) else label
        painter.setPen(ink)
        _text(painter, metrics, QRectF(rect.center().x() - 8 - room, ring.top() - step / 2, room, step), RIGHT, words)
