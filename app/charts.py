"""Charts on slides: column, bar, line, pie and donut, drawn from a small data table.

A chart item is {"type": "chart", "chart": kind, "labels": [...], "series": [{"name", "values"}],
"colors": [hex, ...], "color": ink QColor, "font": base size, "font_family", "show_values",
"show_legend"} plus the usual x, y, w, h and opacity. Lists are always replaced, never changed in
place, because undo snapshots share them.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainterPath, QPen
from app.font_fallback import qfont

CHART_KINDS = ("column", "bar", "line", "pie", "donut")
CHART_NAMES = {"column": "Column chart", "bar": "Bar chart", "line": "Line chart",
               "pie": "Pie chart", "donut": "Donut chart"}
DEFAULT_COLORS = ["#4F6BED", "#2BB3A3", "#F2A541", "#E35D6A", "#7C8591", "#5AA9E6"]


def theme_chart_colors(t):
    """Series colours that sit well in a theme: its accent first, then calm companions."""
    if t.get("chart_colors"):
        return list(t["chart_colors"])
    accent = QColor(t["accent"])
    background = QColor(t["background"])
    dark = background.lightnessF() < 0.5
    colors = [accent.name()]
    hue = accent.hslHueF() if accent.hslHueF() >= 0 else 0.0
    saturation = max(0.45, min(0.62, accent.hslSaturationF()))
    lightness = 0.64 if dark else 0.52
    for shift in (0.45, 0.12, 0.78, 0.33, 0.6):
        colors.append(QColor.fromHslF((hue + shift) % 1.0, saturation, lightness).name())
    return [c.upper() for c in colors]


def sample_chart(kind, t=None):
    """A new chart with example data, styled for theme `t` (or neutral colours)."""
    from app.core import msg
    pie = kind in ("pie", "donut")
    labels = [str(msg("Category {0}", n)) for n in range(1, 5)]
    series = ([{"name": str(msg("Share")), "values": [42, 26, 18, 14]}] if pie else
              [{"name": str(msg("Series {0}", 1)), "values": [32, 45, 38, 56]},
               {"name": str(msg("Series {0}", 2)), "values": [24, 30, 41, 47]}])
    if t:
        colors, ink, family = theme_chart_colors(t), QColor(t["body"]), t["body_font"]
    else:
        colors, ink, family = list(DEFAULT_COLORS), QColor("#4A515B"), "Segoe UI"
    return {"type": "chart", "chart": kind, "labels": labels, "series": series, "colors": colors,
            "color": ink, "font": 16, "font_family": family, "show_values": True, "show_legend": True,
            "x": 200, "y": 120, "w": 560, "h": 320, "opacity": 100, "role": "chart"}


def chart_colors(item):
    colors = [QColor(c) for c in item.get("colors") or DEFAULT_COLORS if QColor(c).isValid()]
    return colors or [QColor(c) for c in DEFAULT_COLORS]


def number_text(value):
    """Short numbers: 1200 -> 1.2K style is avoided; whole values lose their '.0'."""
    if value is None:
        return ""
    if abs(value - round(value)) < 1e-9:
        return f"{int(round(value)):,}".replace(",", " ")
    return f"{value:.2f}".rstrip("0").rstrip(".")


def nice_ticks(low, high, count=5):
    """Round axis steps (1, 2, 2.5, 5 x 10^n) covering low..high, always including zero."""
    low, high = min(0.0, low), max(0.0, high)
    if high - low < 1e-9:
        high = low + 1
    raw = (high - low) / count
    power = 10 ** math.floor(math.log10(raw))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= raw)
    start = math.floor(low / step) * step
    stop = math.ceil(high / step) * step
    ticks = []
    value = start
    while value <= stop + step / 1000:
        ticks.append(round(value, 10))
        value += step
    return ticks


def clean_values(item):
    """Series values as floats (missing cells become None), padded to the label count."""
    labels = list(item.get("labels") or [])
    series = []
    for entry in item.get("series") or []:
        values = []
        for value in list(entry.get("values") or [])[:len(labels)]:
            try:
                values.append(float(value))
            except (TypeError, ValueError):
                values.append(None)
        values += [None] * (len(labels) - len(values))
        series.append({"name": str(entry.get("name", "")), "values": values})
    return labels, series


def _font(item, scale=1.0, bold=False):
    font = qfont(item.get("font_family"))
    font.setPixelSize(max(6, round(float(item.get("font", 16)) * scale)))
    font.setBold(bold)
    return font


def _contrast(color):
    return QColor("#FFFFFF") if color.lightnessF() < 0.62 else QColor("#1F2328")


def draw_chart(painter, item, rect):
    """Paint `item` into `rect` (slide units)."""
    labels, series = clean_values(item)
    kind = item.get("chart", "column")
    ink = QColor(item.get("color", QColor("#4A515B")))
    colors = chart_colors(item)
    painter.save()
    painter.setRenderHint(painter.RenderHint.Antialiasing)
    painter.setClipRect(rect.adjusted(-2, -2, 2, 2), Qt.ClipOperation.IntersectClip)
    if not labels or not series:
        painter.setPen(QPen(ink, 1.2, Qt.PenStyle.DashLine))
        painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 8, 8)
        painter.restore()
        return
    if kind in ("pie", "donut"):
        _draw_pie(painter, item, rect, labels, series[0], colors, ink, kind == "donut")
    else:
        _draw_axes_chart(painter, item, rect, labels, series, colors, ink, kind)
    painter.restore()


def legend_width(item, entries, rect):
    metrics = QFontMetricsF(_font(item, 0.9))
    swatch = metrics.height() * 0.62
    return min(rect.width() * 0.42, max(swatch + 6 + metrics.horizontalAdvance(name) for name, _ in entries) + 4)


def _legend(painter, item, rect, entries, ink, vertical=False):
    """Swatch + name rows; returns the space they take (height, or width when vertical)."""
    font = _font(item, 0.9)
    metrics = QFontMetricsF(font)
    painter.setFont(font)
    swatch = metrics.height() * 0.62
    gap = metrics.height() * 0.9
    widths = [swatch + 6 + metrics.horizontalAdvance(name) for name, _ in entries]
    if vertical:
        # The caller sizes the legend's box with legend_width().
        width = rect.width()
        left = rect.left()
        top = rect.center().y() - len(entries) * metrics.height() * 1.45 / 2
        for n, (name, color) in enumerate(entries):
            y = top + n * metrics.height() * 1.45
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(QRectF(left, y + (metrics.height() - swatch) / 2, swatch, swatch), 2, 2)
            painter.setPen(ink)
            text_rect = QRectF(left + swatch + 6, y, width - swatch - 6, metrics.height())
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                             metrics.elidedText(name, Qt.TextElideMode.ElideRight, text_rect.width()))
        return width + gap
    total = sum(widths) + gap * (len(entries) - 1)
    x = rect.center().x() - min(total, rect.width()) / 2
    y = rect.bottom() - metrics.height()
    for (name, color), width in zip(entries, widths):
        if x + width > rect.right() + 1:
            break
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(x, y + (metrics.height() - swatch) / 2, swatch, swatch), 2, 2)
        painter.setPen(ink)
        painter.drawText(QRectF(x + swatch + 6, y, width, metrics.height()),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)
        x += width + gap
    return metrics.height() * 1.9


def _draw_axes_chart(painter, item, rect, labels, series, colors, ink, kind):
    horizontal = kind == "bar"
    area = QRectF(rect)
    if item.get("show_legend", True) and len(series) > 1:
        area.setBottom(area.bottom() - _legend(painter, item, rect,
                                              [(s["name"], colors[n % len(colors)]) for n, s in enumerate(series)], ink))
    values = [v for s in series for v in s["values"] if v is not None]
    ticks = nice_ticks(min(values, default=0), max(values, default=1))
    low, high = ticks[0], ticks[-1]
    small = _font(item, 0.86)
    metrics = QFontMetricsF(small)
    painter.setFont(small)
    tick_texts = [number_text(t) for t in ticks]
    value_room = metrics.height() * 1.2 if item.get("show_values", True) else metrics.height() * 0.5
    if horizontal:
        label_width = min(area.width() * 0.32, max(metrics.horizontalAdvance(l) for l in labels) + 10)
        plot = QRectF(area.left() + label_width, area.top() + 4,
                      area.width() - label_width - metrics.horizontalAdvance(tick_texts[-1]) / 2 - 4,
                      area.height() - metrics.height() - 10)
    else:
        tick_width = max(metrics.horizontalAdvance(t) for t in tick_texts) + 10
        plot = QRectF(area.left() + tick_width, area.top() + value_room,
                      area.width() - tick_width - 4, area.height() - value_room - metrics.height() - 10)
    if plot.width() < 10 or plot.height() < 10:
        return

    def scale(value):
        share = (value - low) / (high - low)
        return plot.left() + share * plot.width() if horizontal else plot.bottom() - share * plot.height()

    grid = QColor(ink)
    grid.setAlphaF(0.16)
    axis = QColor(ink)
    axis.setAlphaF(0.45)
    for tick, text in zip(ticks, tick_texts):
        pos = scale(tick)
        painter.setPen(QPen(axis if tick == 0 else grid, 1))
        if horizontal:
            painter.drawLine(QPointF(pos, plot.top()), QPointF(pos, plot.bottom()))
            painter.setPen(ink)
            painter.drawText(QRectF(pos - 40, plot.bottom() + 4, 80, metrics.height()), Qt.AlignmentFlag.AlignCenter, text)
        else:
            painter.drawLine(QPointF(plot.left(), pos), QPointF(plot.right(), pos))
            painter.setPen(ink)
            painter.drawText(QRectF(area.left(), pos - metrics.height() / 2, plot.left() - area.left() - 8, metrics.height()),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, text)

    count = len(labels)
    band = (plot.height() if horizontal else plot.width()) / count
    for n, label in enumerate(labels):
        center = (plot.top() if horizontal else plot.left()) + band * (n + 0.5)
        painter.setPen(ink)
        if horizontal:
            box = QRectF(area.left(), center - band / 2, plot.left() - area.left() - 8, band)
            painter.drawText(box, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                             metrics.elidedText(label, Qt.TextElideMode.ElideRight, box.width()))
        else:
            box = QRectF(center - band / 2, plot.bottom() + 5, band, metrics.height())
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter,
                             metrics.elidedText(label, Qt.TextElideMode.ElideRight, box.width()))

    zero = scale(max(low, min(high, 0)))
    show_values = item.get("show_values", True)
    if kind == "line":
        for s_index, entry in enumerate(series):
            color = colors[s_index % len(colors)]
            points = [(QPointF(plot.left() + band * (n + 0.5), scale(v)) if v is not None else None)
                      for n, v in enumerate(entry["values"])]
            path = QPainterPath()
            started = False
            for point in points:
                if point is None:
                    started = False
                elif started:
                    path.lineTo(point)
                else:
                    path.moveTo(point)
                    started = True
            if len(series) == 1:
                fill = QPainterPath(path)
                valid = [p for p in points if p is not None]
                if len(valid) > 1:
                    fill.lineTo(valid[-1].x(), zero)
                    fill.lineTo(valid[0].x(), zero)
                    fill.closeSubpath()
                    shade = QColor(color)
                    shade.setAlphaF(0.14)
                    painter.fillPath(fill, shade)
            painter.setPen(QPen(color, max(2.0, item.get("font", 16) * 0.19), Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
            radius = max(3.0, item.get("font", 16) * 0.26)
            for point, value in zip(points, entry["values"]):
                if point is None:
                    continue
                painter.setPen(QPen(color, 2))
                painter.setBrush(QColor(255, 255, 255))
                painter.drawEllipse(point, radius, radius)
                if show_values:
                    painter.setPen(ink)
                    painter.drawText(QRectF(point.x() - 50, point.y() - radius - metrics.height() - 2, 100, metrics.height()),
                                     Qt.AlignmentFlag.AlignCenter, number_text(value))
        return

    groups = len(series)
    inner = band * 0.72
    thickness = inner / groups
    for s_index, entry in enumerate(series):
        color = colors[s_index % len(colors)]
        for n, value in enumerate(entry["values"]):
            if value is None:
                continue
            start = (plot.top() if horizontal else plot.left()) + band * n + (band - inner) / 2 + thickness * s_index
            end = scale(value)
            gap = min(3.0, thickness * 0.12)
            if horizontal:
                bar = QRectF(min(zero, end), start + gap / 2, abs(end - zero), thickness - gap)
            else:
                bar = QRectF(start + gap / 2, min(zero, end), thickness - gap, abs(end - zero))
            corner = min(4.0, bar.width() / 3 if not horizontal else bar.height() / 3)
            path = QPainterPath()
            path.setFillRule(Qt.FillRule.WindingFill)       # the two parts overlap; both are filled
            path.addRoundedRect(bar, corner, corner)
            # Square off the end that sits on the axis.
            if horizontal:
                path.addRect(QRectF(bar.left() if value >= 0 else bar.right() - corner, bar.top(), corner, bar.height()))
            else:
                path.addRect(QRectF(bar.left(), bar.bottom() - corner if value >= 0 else bar.top(), bar.width(), corner))
            painter.fillPath(path.simplified(), color)
            if show_values:
                text = number_text(value)
                painter.setPen(ink)
                if horizontal:
                    room = QRectF(bar.right() + 5 if value >= 0 else bar.left() - 85, bar.top(), 80, bar.height())
                    painter.drawText(room, (Qt.AlignmentFlag.AlignLeft if value >= 0 else Qt.AlignmentFlag.AlignRight)
                                     | Qt.AlignmentFlag.AlignVCenter, text)
                else:
                    top = bar.top() - metrics.height() - 2 if value >= 0 else bar.bottom() + 2
                    painter.drawText(QRectF(bar.center().x() - 50, top, 100, metrics.height()),
                                     Qt.AlignmentFlag.AlignCenter, text)


def _draw_pie(painter, item, rect, labels, entry, colors, ink, donut):
    values = [max(0.0, v or 0.0) for v in entry["values"]]
    total = sum(values)
    area = QRectF(rect)
    entries = [(label, colors[n % len(colors)]) for n, label in enumerate(labels)]
    if item.get("show_legend", True):
        if rect.width() > rect.height() * 1.25:
            # Pie and legend sit together in the middle, not at opposite edges.
            width = legend_width(item, entries, rect)
            gap = item.get("font", 16) * 2
            side = min(rect.height() - 6, rect.width() - width - gap)
            left = rect.center().x() - (side + gap + width) / 2
            area = QRectF(left, rect.top(), side + 6, rect.height())
            _legend(painter, item, QRectF(left + side + gap, rect.top(), width, rect.height()), entries, ink, vertical=True)
        else:
            area.setBottom(area.bottom() - _legend(painter, item, rect, entries, ink))
    side = min(area.width(), area.height()) - 6
    if side <= 10:
        return
    circle = QRectF(area.center().x() - side / 2, area.center().y() - side / 2, side, side)
    if total <= 0:
        painter.setPen(QPen(ink, 1.2, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(circle)
        return
    hole = circle.adjusted(side * 0.22, side * 0.22, -side * 0.22, -side * 0.22) if donut else QRectF()
    small = _font(item, 0.8, bold=True)
    painter.setFont(small)
    metrics = QFontMetricsF(small)
    angle = 90.0
    labels_to_draw = []
    for n, value in enumerate(values):
        if value <= 0:
            continue
        span = -360.0 * value / total
        path = QPainterPath()
        path.moveTo(circle.center())
        path.arcTo(circle, angle, span)
        path.closeSubpath()
        if donut:
            ring = QPainterPath()
            ring.addEllipse(hole)
            path = path.subtracted(ring)
        color = colors[n % len(colors)]
        painter.fillPath(path, color)
        middle = math.radians(angle + span / 2)
        reach = side * (0.39 if donut else 0.32)
        labels_to_draw.append((QPointF(circle.center().x() + reach * math.cos(middle),
                                       circle.center().y() - reach * math.sin(middle)), value, color, abs(span)))
        angle += span
    if item.get("show_values", True):
        for point, value, color, span in labels_to_draw:
            if span < 14:
                continue
            text = f"{round(100 * value / total)}%"
            painter.setPen(_contrast(color))
            painter.drawText(QRectF(point.x() - 40, point.y() - metrics.height() / 2, 80, metrics.height()),
                             Qt.AlignmentFlag.AlignCenter, text)
    if donut:
        painter.setPen(ink)
        painter.setFont(_font(item, 1.25, bold=True))
        painter.drawText(hole, Qt.AlignmentFlag.AlignCenter, number_text(total))
