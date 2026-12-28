"""Charts on slides, drawn from a small data table; those without a row of columns are in chart_forms.py.

A chart item is {"type": "chart", "chart": kind, "labels": [...], "series": [{"name", "values"}],
"colors": [hex, ...], "color": ink QColor, "font": base size, "font_family", "show_values",
"show_legend"} plus the usual x, y, w, h and opacity. Lists are always replaced, never changed in
place, because undo snapshots share them.
"""
import math

from PySide6.QtCore import QLocale, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainterPath, QPainterPathStroker, QPen, QPolygonF, QTransform
from app.font_fallback import qfont

CHART_NAMES = {"column": "Column chart", "stacked": "Stacked columns", "percent": "100% stacked columns",
               "bar": "Bar chart", "stacked_bar": "Stacked bars", "waterfall": "Waterfall chart",
               "line": "Line chart", "area": "Area chart", "stacked_area": "Stacked area", "combo": "Columns and line",
               "scatter": "Scatter chart", "radar": "Radar chart",
               "pie": "Pie chart", "donut": "Donut chart", "half": "Half donut", "radial": "Radial bars",
               "funnel": "Funnel chart", "treemap": "Treemap"}
CHART_KINDS = tuple(CHART_NAMES)
FIRST_ONLY = ("pie", "donut", "half", "radial", "funnel", "treemap", "waterfall")     # one column of numbers is all they show
NO_LEGEND = ("radial", "funnel", "treemap", "waterfall")                             # the names stand beside the marks
STACKED = ("stacked", "percent", "stacked_bar", "stacked_area")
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
    single = {"funnel": [100, 64, 38, 21], "waterfall": [40, 25, -15, 20], "treemap": [42, 26, 18, 14, 9, 6],
              "radial": [84, 66, 52, 35]}.get(kind, [42, 26, 18, 14])
    several = {"radar": ([70, 85, 60, 75, 90], [55, 60, 80, 65, 50]),
               "scatter": ([12, 18, 25, 31, 38, 44, 52, 60], [20, 34, 30, 46, 41, 58, 63, 72])}.get(
                   kind, ([32, 45, 38, 56], [24, 30, 41, 47], [18, 22, 16, 27])[:3 if kind in STACKED else 2])
    columns = [single] if kind in FIRST_ONLY else several
    labels = [str(msg("Category {0}", n)) for n in range(1, len(columns[0]) + 1)]
    series = [{"name": str(msg("Share")) if kind in FIRST_ONLY else str(msg("Series {0}", n)), "values": list(values)}
              for n, values in enumerate(columns, 1)]
    if t:
        colors, ink, family = theme_chart_colors(t), QColor(t["body"]), t["body_font"]
    else:
        colors, ink, family = list(DEFAULT_COLORS), QColor("#4A515B"), "Segoe UI"
    return {"type": "chart", "chart": kind, "labels": labels, "series": series, "colors": colors,
            "color": ink, "font": 16, "font_family": family, "show_values": kind != "scatter", "show_legend": True,
            "x": 200, "y": 120, "w": 560, "h": 320, "opacity": 100, "role": "chart"}


def chart_colors(item, count=0):
    """The chart's colours; past the end of the list they come again lighter, then darker, so no two look the same."""
    colors = [QColor(c) for c in item.get("colors") or DEFAULT_COLORS if QColor(c).isValid()] or [QColor(c) for c in DEFAULT_COLORS]
    own, turn = list(colors), 0
    while len(colors) < count:
        turn += 1
        other, share = ((255, 255, 255), .42) if turn % 2 else ((20, 24, 30), .34)
        colors += [QColor(*(round(a * (1 - share) + b * share) for a, b in zip(c.getRgb()[:3], other))) for c in own]
    return colors


def number_text(value):
    """Short numbers: 1200 -> 1.2K style is avoided; whole values lose their '.0'. Written as the language does: 23,1 in Turkish."""
    if value is None:
        return ""
    if abs(value - round(value)) < 1e-9:
        return f"{int(round(value)):,}".replace(",", " ")
    return f"{value:.2f}".rstrip("0").rstrip(".").replace(".", QLocale().decimalPoint())


def nice_ticks(low, high, count=5, zero=True):
    """Round axis steps (1, 2, 2.5, 5 x 10^n) covering low..high, including zero unless told otherwise."""
    if zero or 0 <= low <= (high - low) or 0 >= high >= -(high - low):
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
    """White or near black, whichever reads better on `color`."""
    parts = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in (color.redF(), color.greenF(), color.blueF())]
    light = .2126 * parts[0] + .7152 * parts[1] + .0722 * parts[2]
    return QColor("#FFFFFF") if 1.05 / (light + .05) >= 2.9 else QColor("#1F2328")


def draw_chart(painter, item, rect):
    """Paint `item` into `rect` (slide units)."""
    labels, series = clean_values(item)
    kind = item.get("chart", "column")
    ink = QColor(item.get("color", QColor("#4A515B")))
    colors = chart_colors(item, max(len(labels), len(series)))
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
    elif kind in ("half", "radar", "scatter", "funnel", "treemap", "radial"):
        from app import chart_forms
        draw = getattr(chart_forms, f"draw_{kind}")
        draw(painter, item, rect, labels, series[0] if kind in FIRST_ONLY else series, colors, ink)
    else:
        _draw_axes_chart(painter, item, rect, labels, series, colors, ink, kind)
    painter.restore()


def _legend_font(item, entries, tall):
    """(font, line height) of a standing legend whose names all fit into `tall`."""
    for scale in (.9, .8, .7, .6, .5):
        font = _font(item, scale)
        height = QFontMetricsF(font).height()
        for pitch in (1.45, 1.2, 1.0):
            if len(entries) * height * pitch <= tall:
                return font, height * pitch
    return font, tall / len(entries)


def legend_width(item, entries, rect):
    metrics = QFontMetricsF(_legend_font(item, entries, rect.height())[0])
    swatch = metrics.height() * 0.62
    return min(rect.width() * 0.42, max(swatch + 6 + metrics.horizontalAdvance(name) for name, _ in entries) + 4)


def _legend(painter, item, rect, entries, ink, vertical=False):
    """Swatch + name; returns the space they take (height, or width when vertical). Every name is shown: the row
    breaks into more rows when it is too long."""
    def entry(name, color, x, y, width, metrics, height):
        swatch = metrics.height() * 0.62
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(x, y + (height - swatch) / 2, swatch, swatch), swatch * .3, swatch * .3)
        painter.setPen(ink)
        painter.drawText(QRectF(x + swatch + 6, y, width - swatch - 6, height), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                         metrics.elidedText(name, Qt.TextElideMode.ElideRight, width - swatch - 5))

    if vertical:        # the caller sizes the legend's box with legend_width()
        font, pitch = _legend_font(item, entries, rect.height())
        metrics = QFontMetricsF(font)
        painter.setFont(font)
        top = rect.center().y() - len(entries) * pitch / 2
        for n, (name, color) in enumerate(entries):
            entry(name, color, rect.left(), top + n * pitch, rect.width(), metrics, pitch)
        return rect.width() + metrics.height() * 0.9
    for scale in (.9, .8, .7, .6):
        font = _font(item, scale)
        metrics = QFontMetricsF(font)
        gap, rows, wide = metrics.height() * 0.9, [[]], 0.0
        for name, color in entries:
            width = min(rect.width(), metrics.height() * .62 + 7 + metrics.horizontalAdvance(name))
            if rows[-1] and wide + gap + width > rect.width():
                rows.append([])
                wide = 0.0
            wide += width + (gap if rows[-1] else 0)
            rows[-1].append((name, color, width))
        if len(rows) * metrics.height() * 1.25 <= rect.height() * .26:
            break
    painter.setFont(font)
    line = metrics.height() * 1.25
    for r, row in enumerate(rows):
        x = rect.center().x() - (sum(width for *_, width in row) + gap * (len(row) - 1)) / 2
        for name, color, width in row:
            entry(name, color, x, rect.bottom() - (len(rows) - r) * line, width, metrics, line)
            x += width + gap
    return len(rows) * line + metrics.height() * .6


SLANT = math.radians(40)


def _two_lines(label, metrics, width):
    """`label` in at most two lines that fit `width`, or None."""
    if metrics.horizontalAdvance(label) <= width:
        return label
    words = label.split()
    for n in range(1, len(words)):
        lines = " ".join(words[:n]), " ".join(words[n:])
        if max(map(metrics.horizontalAdvance, lines)) <= width:
            return "\n".join(lines)
    return None


def _names_below(item, labels, band, area):
    """How the names under a chart fit: (font, their lines or None when they lean, room they take)."""
    for scale, lines in ((.86, 1), (.86, 2), (.74, 1), (.74, 2)):
        font = _font(item, scale)
        metrics = QFontMetricsF(font)
        fitted = [_two_lines(label, metrics, band - 5) for label in labels]
        if None not in fitted and max(t.count("\n") + 1 for t in fitted) <= lines:
            return font, fitted, metrics.height() * max(t.count("\n") + 1 for t in fitted)
    longest = max(metrics.horizontalAdvance(label) for label in labels)
    return font, None, min(area.height() * .34, longest * math.sin(SLANT) + metrics.height() * math.cos(SLANT))


def _draw_names_below(painter, font, fitted, room, labels, places, top, left):
    painter.setFont(font)
    metrics = QFontMetricsF(font)
    if fitted:
        for x, text in zip(places, fitted):
            painter.drawText(QRectF(x - 300, top, 600, room + 2), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, text)
        return
    step = places[1] - places[0] if len(places) > 1 else 1e9
    every = max(1, math.ceil(metrics.height() * .95 / max(.1, step * math.sin(SLANT))))
    longest = (room - metrics.height() * math.cos(SLANT)) / math.sin(SLANT)
    for x, label in list(zip(places, labels))[::every]:
        width = max(8.0, min(longest, (x - left) / math.cos(SLANT))) + 1
        painter.save()
        painter.translate(x + metrics.height() * .3, top)
        painter.rotate(-math.degrees(SLANT))
        painter.drawText(QRectF(-width, 0, width, metrics.height()), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                         metrics.elidedText(label, Qt.TextElideMode.ElideRight, width))
        painter.restore()


def _draw_axes_chart(painter, item, rect, labels, series, colors, ink, kind):
    horizontal = kind in ("bar", "stacked_bar")
    edge = kind in ("area", "stacked_area") and len(labels) > 1      # areas run from edge to edge
    bare = item.get("bare")
    area = QRectF(rect)
    if kind == "waterfall":
        from app.core import msg
        labels, series = labels + [str(msg("Total"))], series[:1]
    if item.get("show_legend", True) and len(series) > 1 and not bare:
        area.setBottom(area.bottom() - _legend(painter, item, rect,
                                              [(s["name"], colors[n % len(colors)]) for n, s in enumerate(series)], ink))
    spans = _spans(series, len(labels), kind) if kind in STACKED or kind == "waterfall" else None
    values = ([edge_ for row in spans for span in row if span for edge_ in span] if spans else
              [v for s in series for v in s["values"] if v is not None])
    ticks = nice_ticks(min(values, default=0), max(values, default=1))
    low, high = ticks[0], ticks[-1]
    small = _font(item, 0.86)
    metrics = QFontMetricsF(small)
    line = metrics.height()
    tick_texts = ["" if bare else number_text(t) + ("%" if kind == "percent" else "") for t in ticks]
    show_values = item.get("show_values", True) and not bare
    count = len(labels)
    combo = kind == "combo" and len(series) > 1       # the last series is the line
    groups = len(series) - combo
    beside = show_values and not spans and kind == "bar"
    value_font, value_words = small, max((metrics.horizontalAdvance(number_text(v)) for v in values), default=0)
    names = None
    if bare:
        plot = area.adjusted(1, 1, -1, -1)
    elif horizontal:
        label_width = min(area.width() * 0.32, max(metrics.horizontalAdvance(l) for l in labels) + 10)
        plot = QRectF(area.left() + label_width, area.top() + 4,
                      area.width() - label_width - metrics.horizontalAdvance(tick_texts[-1]) / 2 - 4, area.height() - line - 10)
        if beside and plot.height() > 0:
            for scale_ in (.86, .74, .64):      # numbers no taller than their bars
                value_font = _font(item, scale_)
                if QFontMetricsF(value_font).height() * .62 <= plot.height() / count * .68 / groups:
                    break
            else:
                beside = False
            value_words = max(QFontMetricsF(value_font).horizontalAdvance(number_text(v)) for v in values or [0])
            share = (max(max(values, default=0), 0) - low) / (high - low)
            if beside and share > 0:        # the longest bar leaves room for its number
                plot.setWidth(min(plot.width(), (area.right() - plot.left() - value_words - 8) / share))
    else:
        tick_width = max(metrics.horizontalAdvance(t) for t in tick_texts) + 10
        top = line * (1.25 if show_values else .5)
        wide = area.width() - tick_width - 4
        names = _names_below(item, labels, wide / (count - 1 if edge else count), area)
        if edge:            # the first and the last name stand under the very edges
            across = QFontMetricsF(names[0])
            ends = [across.horizontalAdvance(max(labels[n].split("\n") or [""], key=len)) / 2 if names[1] else line * .7 * n * n for n in (0, -1)]
            tick_width = max(tick_width, min(ends[0], area.width() * .15))
            wide = area.width() - tick_width - 4 - min(ends[1], area.width() * .15)
            names = _names_below(item, labels, wide / (count - 1), area)
        plot = QRectF(area.left() + tick_width, area.top() + top, wide, area.height() - top - names[2] - 9)
    if plot.width() < 10 or plot.height() < 10:
        return

    def scale(value):
        share = (value - low) / (high - low)
        return plot.left() + share * plot.width() if horizontal else plot.bottom() - share * plot.height()

    grid = QColor(ink)
    grid.setAlphaF(0.12)
    axis = QColor(ink)
    axis.setAlphaF(0.42)
    quiet = QColor(ink)
    quiet.setAlphaF(0.78 * ink.alphaF())
    painter.setFont(small)
    # As many axis numbers as there is room for.
    room = plot.width() / (len(ticks) - 1) / (max(metrics.horizontalAdvance(t) for t in tick_texts) + 10) if horizontal else (
        plot.height() / (len(ticks) - 1) / (line * .95))
    every = max(1, math.ceil(1 / max(room, .01)))
    zero_at = ticks.index(0) if 0 in ticks else 0
    for n, (tick, text) in enumerate(zip(ticks, tick_texts)):
        if (bare and tick) or (n - zero_at) % every:
            continue
        pos = scale(tick)
        painter.setPen(QPen(axis if tick == 0 else grid, 1))
        if horizontal:
            painter.drawLine(QPointF(pos, plot.top()), QPointF(pos, plot.bottom()))
            painter.setPen(quiet)
            painter.drawText(QRectF(pos - 60, plot.bottom() + 4, 120, line), Qt.AlignmentFlag.AlignCenter, text)
        else:
            painter.drawLine(QPointF(plot.left(), pos), QPointF(plot.right(), pos))
            painter.setPen(quiet)
            painter.drawText(QRectF(area.left(), pos - line / 2, plot.left() - area.left() - 8, line),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, text)

    band = (plot.height() if horizontal else plot.width()) / (count - 1 if edge else count)
    first = 0.0 if edge else 0.5
    painter.setPen(ink)
    if names:
        _draw_names_below(painter, *names, labels, [plot.left() + band * (n + first) for n in range(count)], plot.bottom() + 6, rect.left())
    elif not bare:
        for scale_ in (.86, .74, .64):
            font = _font(item, scale_)
            small_metrics = QFontMetricsF(font)
            box = plot.left() - area.left() - 8
            fitted = [_two_lines(label, small_metrics, box) if band > small_metrics.height() * 1.7 else
                      label if small_metrics.horizontalAdvance(label) <= box else None for label in labels]
            if small_metrics.height() <= band and None not in fitted:
                break
        skip = max(1, math.ceil(small_metrics.height() * .9 / band))
        painter.setFont(font)
        for n, (label, text) in list(enumerate(zip(labels, fitted)))[::skip]:
            box = QRectF(area.left(), plot.top() + band * n - 20, plot.left() - area.left() - 8, band + 40)
            painter.drawText(box, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                             text or small_metrics.elidedText(label, Qt.TextElideMode.ElideRight, box.width()))
    painter.setFont(small)

    zero = scale(max(low, min(high, 0)))
    if spans:
        _draw_spans(painter, item, plot, scale, band, first, series, spans, colors, ink, kind, metrics if show_values else None)
        return
    if kind in ("line", "area"):
        _draw_lines(painter, item, rect, plot, scale, band, first, series, colors, ink, zero, 0, kind == "area", metrics if show_values else None)
        return

    inner = band * (0.68 if groups > 1 else 0.58)
    thickness = inner / groups
    upright = False
    if show_values and not horizontal and not combo:
        # Numbers over the columns: smaller, then standing upright, before two of them would touch.
        own = band - 6 if groups == 1 else thickness - 2
        for scale_ in (.86, .74, .66):
            value_font = _font(item, scale_)
            if max((QFontMetricsF(value_font).horizontalAdvance(number_text(v)) for v in values), default=0) <= own:
                break
        else:
            upright, value_font = True, _font(item, .74)
    numbers = QFontMetricsF(value_font)
    painter.setFont(value_font)
    for s_index, entry in enumerate(series[:groups]):
        color = colors[s_index % len(colors)]
        for n, value in enumerate(entry["values"]):
            if value is None:
                continue
            start = (plot.top() if horizontal else plot.left()) + band * n + (band - inner) / 2 + thickness * s_index
            end = scale(value)
            gap = min(3.0, thickness * 0.14) if groups > 1 else 0
            if horizontal:
                bar = QRectF(min(zero, end), start + gap / 2, abs(end - zero), thickness - gap)
            else:
                bar = QRectF(start + gap / 2, min(zero, end), thickness - gap, abs(end - zero))
            painter.fillPath(_bar_path(bar, horizontal, value >= 0), color)
            text = number_text(value)
            if not show_values:
                continue
            painter.setPen(ink)
            if combo:       # inside the foot of the column, away from the line
                dot = series[-1]["values"][n]
                near = dot is not None and abs(scale(dot) - (zero - line / 2 - 3 if value >= 0 else zero + line / 2 + 3)) < line * 2.1
                if not near and bar.height() > line * 1.3 and metrics.horizontalAdvance(text) <= bar.width():
                    painter.setPen(_contrast(color))
                    painter.drawText(QRectF(bar.left(), zero - line - 3 if value >= 0 else zero + 3, bar.width(), line),
                                     Qt.AlignmentFlag.AlignCenter, text)
            elif horizontal:
                if beside:
                    wide = numbers.horizontalAdvance(text) + 2
                    left = bar.right() + 5 if value >= 0 else bar.left() - 5 - wide
                    if left < plot.left() - 2:
                        left = zero + 5
                    painter.drawText(QRectF(left, bar.center().y() - 20, wide, 40), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
            elif upright:
                long = numbers.horizontalAdvance(text) + 2
                if numbers.height() * .62 > thickness:
                    continue
                inside = bar.height() >= long + 8
                if inside:
                    painter.setPen(_contrast(color))
                reach = (bar.top() + 5 if inside else bar.top() - 3 - long) if value >= 0 else (bar.bottom() - 5 - long if inside else bar.bottom() + 3)
                painter.save()
                painter.translate(bar.center().x(), reach + long / 2)
                painter.rotate(-90)
                painter.drawText(QRectF(-long / 2, -20, long, 40), Qt.AlignmentFlag.AlignCenter, text)
                painter.restore()
            else:
                top = bar.top() - numbers.height() - 1 if value >= 0 else bar.bottom() + 1
                painter.drawText(QRectF(bar.center().x() - 80, top, 160, numbers.height()), Qt.AlignmentFlag.AlignCenter, text)
    painter.setFont(small)
    if combo:
        _draw_lines(painter, item, rect, plot, scale, band, first, series, colors, ink, zero, groups, False, metrics if show_values else None)


def _bar_path(bar, horizontal, up):
    """A bar with its far end rounded; the end on the axis stays square."""
    corner = min(5.0, (bar.height() if horizontal else bar.width()) * .28, bar.width() if horizontal else bar.height())
    path = QPainterPath()
    if corner < .5:
        path.addRect(bar)
        return path
    # Drawn standing on its foot from (0, 0), then laid where it belongs.
    long, wide = (bar.width(), bar.height()) if horizontal else (bar.height(), bar.width())
    path.moveTo(0, 0)
    path.lineTo(long - corner, 0)
    path.quadTo(long, 0, long, corner)
    path.lineTo(long, wide - corner)
    path.quadTo(long, wide, long - corner, wide)
    path.lineTo(0, wide)
    path.closeSubpath()
    if horizontal:
        place = QTransform(1, 0, 0, 1, bar.left(), bar.top()) if up else QTransform(-1, 0, 0, 1, bar.right(), bar.top())
    else:
        place = QTransform(0, -1, 1, 0, bar.left(), bar.bottom()) if up else QTransform(0, 1, 1, 0, bar.left(), bar.top())
    return place.map(path)


def _draw_lines(painter, item, rect, plot, scale, band, first, series, colors, ink, zero, start, filled, metrics):
    """The series from `start` on as lines; `metrics` is None when no numbers are shown."""
    bare = item.get("bare")
    thick = max(2.0, item.get("font", 16) * 0.17)
    radius = max(2.6, item.get("font", 16) * 0.22)
    lines = []
    for s in range(start, len(series)):
        lines.append((s, [(QPointF(plot.left() + band * (n + first), scale(v)) if v is not None else None)
                          for n, v in enumerate(series[s]["values"])]))
    if filled or (len(series) == 1 and not start):
        for s, points in lines:
            for run in _runs(points):
                fill = QPainterPath()
                fill.addPolygon(QPolygonF([QPointF(run[0].x(), zero), *run, QPointF(run[-1].x(), zero)]))
                fill.closeSubpath()
                shade, end = QColor(colors[s % len(colors)]), QColor(colors[s % len(colors)])
                shade.setAlphaF(.34 if filled else .26)
                end.setAlphaF(.2 if filled else .02)
                fade = QLinearGradient(0, min(p.y() for p in run), 0, zero)
                fade.setColorAt(0, shade)
                fade.setColorAt(1, end)
                if min(p.y() for p in run) < zero - 1 and max(p.y() for p in run) <= zero + 1:
                    painter.fillPath(fill, fade)
                else:
                    painter.fillPath(fill, shade)
    taken = []
    for s, points in lines:
        color = colors[s % len(colors)]
        painter.setPen(QPen(color, thick, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for run in _runs(points):
            painter.drawPolyline(QPolygonF(run))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        for point in points:
            if point is not None and not bare and (band > radius * 3 or len(_runs(points)[0]) == 1):
                painter.drawEllipse(point, radius, radius)
                taken.append(QRectF(point.x() - radius, point.y() - radius, 2 * radius, 2 * radius))
    if metrics is None:
        return
    high = metrics.height()
    for s, points in lines:
        color = colors[s % len(colors)]
        for n, point in enumerate(points):
            if point is None:
                continue
            text = number_text(series[s]["values"][n])
            wide = metrics.horizontalAdvance(text) + (10 if start else 4)
            left = max(plot.left() + 2, min(rect.right() - wide, point.x() - wide / 2))
            above = QRectF(left, point.y() - radius - high - 2, wide, high)
            below = QRectF(left, point.y() + radius + 2, wide, high)
            # A number goes above its dot, or below it, or stays away: never over another one.
            lower = any(other is not points and other[n] is not None and 0 < point.y() - other[n].y() < high * 2 for _s, other in lines)
            beside_it = [points[m] for m in (n - 1, n + 1) if 0 <= m < len(points) and points[m] is not None]
            lower = lower or beside_it and all(p.y() < point.y() - 3 for p in beside_it)      # the foot of a dip
            for box in (below, above) if lower else (above, below):
                if (box.top() >= rect.top() - 1 and box.bottom() <= plot.bottom() + 1
                        and not any(box.adjusted(1, 2, -1, -2).intersects(other) for other in taken)):
                    break
            else:
                continue
            taken.append(box)
            if start:       # over the columns the number needs a ground of its own
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
                painter.drawRoundedRect(box, 3, 3)
            painter.setPen(_contrast(color) if start else ink)
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


def _runs(points):
    """The unbroken stretches of a line that has gaps in it."""
    runs = [[]]
    for point in points:
        if point is None:
            runs.append([])
        else:
            runs[-1].append(point)
    return [run for run in runs if run] or [[QPointF()]] if any(points) else []


def _spans(series, count, kind):
    """Where each part of a stack starts and ends: spans[series][category] = (from, to), or None for no number."""
    if kind == "waterfall":
        row, level = [], 0.0
        for value in series[0]["values"]:
            row.append(None if value is None else (level, level + value))
            level += value or 0.0
        return [row + [(0.0, level)]]
    ups, downs = [0.0] * count, [0.0] * count
    totals = [sum(abs(s["values"][n] or 0) for s in series) or 1 for n in range(count)]
    spans = []
    for entry in series:
        row = []
        for n, value in enumerate(entry["values"]):
            if value is None and kind != "stacked_area":
                row.append(None)
                continue
            value = max(0.0, value or 0.0) if kind == "stacked_area" else value * 100 / totals[n] if kind == "percent" else value
            side = ups if value >= 0 else downs
            row.append((side[n], side[n] + value))
            side[n] += value
        spans.append(row)
    return spans


def _draw_spans(painter, item, plot, scale, band, first, series, spans, colors, ink, kind, metrics):
    """Stacked columns, bars and areas, and the steps of a waterfall. `metrics` is None when no numbers are shown."""
    if kind == "stacked_area":
        for s, row in enumerate(spans):
            across = [plot.left() + band * (n + first) for n in range(len(row))]
            path = QPainterPath()
            path.addPolygon(QPolygonF([QPointF(x, scale(top)) for x, (_low, top) in zip(across, row)]
                                      + [QPointF(x, scale(low)) for x, (low, _top) in reversed(list(zip(across, row)))]))
            path.closeSubpath()
            color = colors[s % len(colors)]
            painter.fillPath(path, color)
        taken = []
        if metrics:
            for s, row in enumerate(spans):
                painter.setPen(_contrast(colors[s % len(colors)]))
                for n, (low, top) in enumerate(row):
                    if abs(scale(low) - scale(top)) < metrics.height() * 1.1 or series[s]["values"][n] is None:
                        continue
                    text = number_text(series[s]["values"][n])
                    wide = metrics.horizontalAdvance(text) + 8
                    x = plot.left() + band * (n + first)
                    left = max(plot.left(), min(plot.right() - wide, x - wide / 2))
                    box = QRectF(left, (scale(low) + scale(top) - metrics.height()) / 2, wide, metrics.height())
                    # The whole number stands on its own colour, also where the area narrows beside it.
                    held = True
                    for edge in (box.left() + 4, box.right() - 4):
                        at = max(0.0, min(len(row) - 1.0, (edge - plot.left()) / band - first))
                        one, two = row[int(at)], row[min(int(at) + 1, len(row) - 1)]
                        foot, head = (scale(a + (b - a) * (at - int(at))) for a, b in zip(one, two))
                        held = held and head <= box.top() + metrics.height() * .2 and foot >= box.bottom() - metrics.height() * .2
                    if not held or any(box.adjusted(2, 2, -2, -2).intersects(other) for other in taken):
                        continue
                    taken.append(box)
                    painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        return
    horizontal, steps = kind == "stacked_bar", kind == "waterfall"
    inner = band * (0.66 if not steps else 0.72)
    faint = QColor(ink)
    faint.setAlphaF(0.4)
    upright = False
    if metrics:         # one size for all the numbers: smaller, then standing upright, when the parts are narrow
        words = [number_text(v) for s in series for v in s["values"] if v is not None] or [""]
        for size in (.86, .74, .64):
            font = _font(item, size)
            metrics = QFontMetricsF(font)
            if metrics.height() * .74 <= inner if horizontal else max(map(metrics.horizontalAdvance, words)) + 2 <= (band if steps else inner):
                break
        else:
            upright = not horizontal and not steps
        painter.setFont(font)
    for s, row in enumerate(spans):
        for n, span in enumerate(row):
            if span is None:
                continue
            low, high = scale(span[0]), scale(span[1])
            start = (plot.top() if horizontal else plot.left()) + band * n + (band - inner) / 2
            last = n == len(row) - 1
            color = colors[s % len(colors)]
            if steps:
                color = QColor(ink) if last else colors[0] if span[1] >= span[0] else colors[1 % len(colors)]
                if last:
                    color.setAlphaF(0.62)
                else:
                    painter.setPen(QPen(faint, 1, Qt.PenStyle.DashLine))
                    painter.drawLine(QPointF(start + inner, high), QPointF(start + band, high))
            gap = 1.0 if not steps and span[0] and abs(high - low) > 3 else 0.0      # a hair of the slide between the parts
            low += math.copysign(gap, high - low)
            box = (QRectF(min(low, high), start, abs(high - low), inner) if horizontal else
                   QRectF(start, min(low, high), inner, abs(high - low)))
            if steps:
                path = QPainterPath()
                path.addRoundedRect(box, min(3.0, box.height() / 3), min(3.0, box.height() / 3))
                painter.fillPath(path, color)
            else:
                painter.fillRect(box, color)
            if not metrics:
                continue
            value = span[1] if steps and last else series[s]["values"][n]
            text = ("+" if steps and not last and value > 0 and n else "") + number_text(value)
            if steps:
                painter.setPen(ink)
                top = box.top() - metrics.height() - 2 if value >= 0 else box.bottom() + 2
                painter.drawText(QRectF(box.center().x() - 60, top, 120, metrics.height()), Qt.AlignmentFlag.AlignCenter, text)
            elif upright:
                if metrics.horizontalAdvance(text) + 4 <= box.height() and metrics.height() * .62 <= box.width():
                    painter.save()
                    painter.translate(box.center())
                    painter.rotate(-90)
                    painter.setPen(_contrast(color))
                    painter.drawText(QRectF(-box.height() / 2, -20, box.height(), 40), Qt.AlignmentFlag.AlignCenter, text)
                    painter.restore()
            elif metrics.horizontalAdvance(text) + 2 <= box.width() and metrics.height() * .74 <= box.height():
                painter.setPen(_contrast(color))
                painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


def _draw_pie(painter, item, rect, labels, entry, colors, ink, donut):
    values = [max(0.0, v or 0.0) for v in entry["values"]]
    total = sum(values)
    bare, area = item.get("bare"), QRectF(rect)
    entries = [(label, colors[n % len(colors)]) for n, label in enumerate(labels)]
    small = _font(item, 0.82, bold=True)
    metrics = QFontMetricsF(small)
    show = item.get("show_values", True) and not bare
    # Slices too thin for their share have it outside, beside the edge.
    outside = metrics.horizontalAdvance("00%") + 6 if show and total and any(0 < v * 360 / total < 20 for v in values) else 0
    if item.get("show_legend", True) and not bare:
        if rect.width() > rect.height() * 1.25:
            # Pie and legend sit together in the middle, not at opposite edges.
            width = legend_width(item, entries, rect)
            gap = item.get("font", 16) * 1.8
            side = min(rect.height() - 6, rect.width() - width - gap)
            left = rect.center().x() - (side + gap + width) / 2
            area = QRectF(left, rect.top(), side + 6, rect.height())
            _legend(painter, item, QRectF(left + side + gap, rect.top(), width, rect.height()), entries, ink, vertical=True)
        else:
            area.setBottom(area.bottom() - _legend(painter, item, rect, entries, ink))
    side = min(area.width(), area.height()) - 6 - (min(outside, min(area.width(), area.height()) * .14) * 1.5)
    if side <= 10:
        return
    centre = area.center()
    circle = QRectF(centre.x() - side / 2, centre.y() - side / 2, side, side)
    if total <= 0:
        painter.setPen(QPen(ink, 1.2, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(circle)
        return
    deep = side * (0.19 if donut else 0.5)         # how wide the ring is
    hole = circle.adjusted(deep, deep, -deep, -deep)
    parts = sum(v > 0 for v in values)
    split = max(1.6, side * .009) if parts > 1 else 0      # a hair of the slide between the slices
    painter.setFont(small)
    angle = 90.0
    words = []
    for n, value in enumerate(values):
        if value <= 0:
            continue
        span = -360.0 * value / total
        path = QPainterPath()
        if parts == 1:
            path.addEllipse(circle)
        else:
            path.moveTo(centre)
            path.arcTo(circle, angle, span)
            path.closeSubpath()
        if donut:
            ring = QPainterPath()
            ring.addEllipse(hole)
            path = path.subtracted(ring)
        color = colors[n % len(colors)]
        if split:
            cut = QPainterPath()
            for turn in (angle, angle + span):
                line = QPainterPath(centre)
                line.lineTo(centre.x() + side * math.cos(math.radians(turn)), centre.y() - side * math.sin(math.radians(turn)))
                stroke = QPainterPathStroker()
                stroke.setWidth(min(split, side * math.pi * -span / 360 * .4))
                cut = cut.united(stroke.createStroke(line))
            path = path.subtracted(cut)
        painter.fillPath(path, color)
        words.append((math.radians(angle + span / 2), value, color, -span))
        angle += span
    last = None
    for middle, value, color, span in words if show else ():
        share = 100 * value / total
        text = f"{round(share)}%" if share >= 1 else "<1%"
        wide = metrics.horizontalAdvance(text) + 2
        inside = span >= 20 and (not donut or deep > metrics.horizontalAdvance("00%"))
        reach = side / 2 - deep / 2 if inside and donut else side * .335 if inside else side / 2 + 4 + (
            abs(math.cos(middle)) * wide + abs(math.sin(middle)) * metrics.height()) / 2
        box = QRectF(0, 0, wide, metrics.height())
        box.moveCenter(QPointF(centre.x() + reach * math.cos(middle), centre.y() - reach * math.sin(middle)))
        if not inside:
            if last is not None and last.adjusted(0, 2, 0, -2).intersects(box) or not rect.adjusted(-2, -2, 2, 2).contains(box):
                continue
            last = box
        painter.setPen(_contrast(color) if inside else ink)
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
    if donut and not bare:
        text = number_text(total)
        size = 1.6
        while size > .6 and QFontMetricsF(_font(item, size, bold=True)).horizontalAdvance(text) > hole.width() * .8:
            size -= .1
        painter.setPen(ink)
        painter.setFont(_font(item, size, bold=True))
        painter.drawText(hole, Qt.AlignmentFlag.AlignCenter, text)
