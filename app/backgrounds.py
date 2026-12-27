"""Slide backgrounds beyond one colour, and the glass card fill.

A slide may carry page["background_style"], a plain dict that saves as it is:

    {"kind": "solid" | "linear" | "radial",
     "colors": ["#rrggbb", "#rrggbb"(, "#rrggbb")],     # the blend, two or three stops
     "angle": 135,                                        # linear: degrees, clockwise from "to the right"
     "pattern": {"kind": "grid" | "dots" | "lines", "size": 48, "opacity": 8},
     "glows": [{"x": .2, "y": .3, "size": .45, "color": "#ff5a2e", "strength": 60}, ...]}

Every part is optional; a slide without it is drawn exactly as before (its colour, then its
picture). The light spots are soft radial blends rather than blurred pictures, so they cost
nothing to draw at any size and look the same in the editor, the show and every export.

The glass card is a shape fill ("fill_style": "glass"): the slide behind it, blurred, under a
thin tint of the shape's colour, a faint sheen and a light hairline edge. The blurred backdrop is
the one expensive part; canvases keep it (see SlideCanvas.glass_backdrop) until what lies behind
the card changes.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

BACKGROUND_KINDS = {"solid": "Solid", "linear": "Linear gradient", "radial": "Radial gradient"}
PATTERNS = {"": "None", "grid": "Grid", "dots": "Dots", "lines": "Lines"}
PATTERN_DEFAULT = {"kind": "grid", "size": 40, "opacity": 7}
GLOW_DEFAULT = {"x": .5, "y": .5, "size": .45, "color": "#ff5a2e", "strength": 55}
MAX_GLOWS = 3

# Ready-made backgrounds. Kept calm and international: colour, light and a little structure.
BACKGROUND_PRESETS = {
    "midnight": ("Midnight", {"kind": "linear", "colors": ["#0b1026", "#14203a", "#0a2a4a"], "angle": 120,
                              "pattern": {"kind": "grid", "size": 40, "opacity": 6},
                              "glows": [{"x": .18, "y": .22, "size": .5, "color": "#3d7bff", "strength": 55},
                                        {"x": .86, "y": .8, "size": .55, "color": "#38c6ff", "strength": 40}]}),
    "aurora": ("Aurora", {"kind": "linear", "colors": ["#061a24", "#0b3b3f", "#1c1a4a"], "angle": 160,
                          "glows": [{"x": .3, "y": .15, "size": .6, "color": "#2ee6a8", "strength": 45},
                                    {"x": .75, "y": .35, "size": .5, "color": "#ff5a2e", "strength": 40}]}),
    "dusk": ("Dusk", {"kind": "linear", "colors": ["#1a1416", "#7a2a1f", "#f27a54"], "angle": 100,
                      "glows": [{"x": .8, "y": .85, "size": .45, "color": "#ffb45c", "strength": 50}]}),
    "ocean": ("Ocean", {"kind": "radial", "colors": ["#1d5fa8", "#0c2a5a", "#060f24"],
                        "pattern": {"kind": "dots", "size": 26, "opacity": 8}}),
    "studio": ("Studio", {"kind": "radial", "colors": ["#3a3d46", "#1b1c21"],
                          "pattern": {"kind": "grid", "size": 48, "opacity": 5}}),
    "paper": ("Paper", {"kind": "linear", "colors": ["#fbfaf7", "#eef0f5"], "angle": 90,
                        "pattern": {"kind": "dots", "size": 24, "opacity": 10},
                        "glows": [{"x": .85, "y": .15, "size": .45, "color": "#ffd2c2", "strength": 35}]}),
    "mint": ("Mint", {"kind": "linear", "colors": ["#e9fbf4", "#d4eefc"], "angle": 135,
                      "glows": [{"x": .15, "y": .85, "size": .5, "color": "#8ef0c8", "strength": 45}]}),
    "neon": ("Neon", {"kind": "solid", "colors": ["#08080c"],
                      "pattern": {"kind": "lines", "size": 32, "opacity": 6},
                      "glows": [{"x": .2, "y": .75, "size": .4, "color": "#ff5a2e", "strength": 55},
                                {"x": .8, "y": .25, "size": .4, "color": "#38c6ff", "strength": 55}]}),
}

GLASS_DEFAULTS = {"glass_blur": 24, "glass_tint": 18, "glass_edge": 45}


# ----- reading ------------------------------------------------------------------------------
def clean_style(style):
    """The style with only what it understands, or None when it adds nothing to the colour."""
    if not isinstance(style, dict):
        return None
    out = {}
    kind = style.get("kind", "solid")
    colors = [str(c) for c in (style.get("colors") or []) if QColor(str(c)).isValid()][:3]
    if kind in ("linear", "radial") and len(colors) >= 2:
        out.update(kind=kind, colors=colors)
        if kind == "linear":
            out["angle"] = int(style.get("angle", 90)) % 360
    pattern = style.get("pattern")
    if isinstance(pattern, dict) and pattern.get("kind") in ("grid", "dots", "lines"):
        out["pattern"] = {"kind": pattern["kind"],
                          "size": max(12, min(200, int(pattern.get("size", PATTERN_DEFAULT["size"])))),
                          "opacity": max(1, min(60, int(pattern.get("opacity", PATTERN_DEFAULT["opacity"]))))}
    glows = [dict(GLOW_DEFAULT, **g) for g in (style.get("glows") or []) if isinstance(g, dict)][:MAX_GLOWS]
    if glows:
        out["glows"] = glows
    return out or None


def base_color(style, fallback):
    """The one colour that stands for the background (text contrast, thumbnails, export fallback)."""
    style = clean_style(style)
    if style and style.get("colors"):
        colors = [QColor(c) for c in style["colors"]]
        r = sum(c.red() for c in colors) // len(colors)
        g = sum(c.green() for c in colors) // len(colors)
        b = sum(c.blue() for c in colors) // len(colors)
        return QColor(r, g, b)
    return QColor(fallback)


def preset_ground(style, fallback):
    """The slide colour a style sets: a plain style names its colour first, a blend averages."""
    if isinstance(style, dict) and style.get("kind", "solid") == "solid" and style.get("colors"):
        return QColor(style["colors"][0])
    return base_color(style, fallback)


def is_light(color):
    color = QColor(color)
    return 0.299 * color.redF() + 0.587 * color.greenF() + 0.114 * color.blueF() > 0.6


# ----- painting -----------------------------------------------------------------------------
def gradient_brush(style, rect):
    colors = [QColor(c) for c in style["colors"]]
    if style["kind"] == "radial":
        gradient = QRadialGradient(rect.center(), max(1.0, math.hypot(rect.width(), rect.height()) / 2))
    else:
        angle = math.radians(float(style.get("angle", 90)))
        reach = (abs(rect.width() * math.cos(angle)) + abs(rect.height() * math.sin(angle))) / 2
        offset = QPointF(math.cos(angle) * reach, math.sin(angle) * reach)
        gradient = QLinearGradient(rect.center() - offset, rect.center() + offset)
    for number, color in enumerate(colors):
        gradient.setColorAt(number / (len(colors) - 1), color)
    return QBrush(gradient)


def paint_gradient(painter, rect, style):
    style = clean_style(style)
    if style and style.get("colors"):
        painter.fillRect(rect, gradient_brush(style, rect))


def paint_glows(painter, rect, style):
    """Soft spots of coloured light: a radial blend with a bell-shaped falloff, no blur needed."""
    style = clean_style(style)
    if not style:
        return
    reach = max(rect.width(), rect.height())
    for glow in style.get("glows", ()):
        centre = QPointF(rect.left() + float(glow["x"]) * rect.width(), rect.top() + float(glow["y"]) * rect.height())
        radius = max(4.0, float(glow["size"]) * reach * 0.5)
        color = QColor(glow["color"])
        strength = max(0.0, min(100.0, float(glow["strength"]))) / 100
        gradient = QRadialGradient(centre, radius)
        # A blurred disc: an even middle that fades out smoothly, never a bright point.
        peak = math.erfc(-0.35 / 0.3)
        for stop in range(13):
            t = stop / 12
            shade = QColor(color)
            shade.setAlphaF(strength * math.erfc((t - 0.35) / 0.3) / peak if t < 1 else 0.0)
            gradient.setColorAt(t, shade)
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(gradient))
        painter.drawEllipse(centre, radius, radius)
        painter.restore()


def paint_pattern(painter, rect, style, ground):
    """A faint grid, dot field or diagonal lines, light on a dark slide and dark on a light one."""
    style = clean_style(style)
    if not style or "pattern" not in style:
        return
    pattern = style["pattern"]
    size = float(pattern["size"])
    ink = QColor("#000000" if is_light(ground) else "#ffffff")
    ink.setAlphaF(pattern["opacity"] / 100)
    painter.save()
    painter.setClipRect(rect, Qt.ClipOperation.IntersectClip)
    if pattern["kind"] == "dots":
        pen = QPen(ink, max(1.6, size / 14), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        points = []
        y = rect.top() + size / 2
        while y < rect.bottom():
            x = rect.left() + size / 2
            while x < rect.right():
                points.append(QPointF(x, y))
                x += size
            y += size
        painter.drawPoints(points)
    else:
        painter.setPen(QPen(ink, 1.2))
        if pattern["kind"] == "grid":
            x = rect.left() + size
            while x < rect.right():
                painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
                x += size
            y = rect.top() + size
            while y < rect.bottom():
                painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
                y += size
        else:
            step = size * 1.2
            x = rect.left() - rect.height()
            while x < rect.right():
                painter.drawLine(QPointF(x, rect.bottom()), QPointF(x + rect.height(), rect.top()))
                x += step
    painter.restore()


def style_signature(style):
    style = clean_style(style)
    return repr(sorted(style.items())) if style else ""


def style_thumbnail(style, ground, width=76, height=44, radius=7):
    """A small picture of a background style, for the preset tiles."""
    image = QImage(width * 2, height * 2, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    image.setDevicePixelRatio(2)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, width, height), radius, radius)
    painter.setClipPath(clip)
    # Drawn at slide scale so the pattern keeps its proportions, then shrunk.
    painter.scale(width / 960, height / 540)
    paper = QRectF(0, 0, 960, 540)
    ground = preset_ground(style, ground)
    painter.fillRect(paper, ground)
    paint_gradient(painter, paper, style)
    paint_glows(painter, paper, style)
    paint_pattern(painter, paper, style, base_color(style, ground))
    painter.end()
    return image


# ----- glass --------------------------------------------------------------------------------
def glass_settings(item):
    return {key: max(0, min(100, int(item.get(key, value)))) for key, value in GLASS_DEFAULTS.items()}


def blur_image(image, blur_px):
    """An even blur by shrinking smoothly and enlarging again in halves (no extra libraries)."""
    if blur_px < 1:
        return image
    width, height = image.width(), image.height()
    step = max(1.0, blur_px / 1.6)
    small = image.scaled(max(1, round(width / step)), max(1, round(height / step)),
                         Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    # A second, smaller pass softens the blocky look of one big shrink.
    smaller = small.scaled(max(1, small.width() // 2), max(1, small.height() // 2),
                           Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    out = smaller
    while out.width() < width or out.height() < height:
        out = out.scaled(min(width, out.width() * 2), min(height, out.height() * 2),
                         Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return out


def paint_glass(painter, item, path, backdrop=None, lined=True):
    """The glass fill of a shape whose outline is `path` (slide units).

    `backdrop` is (image, slide_rect): the slide behind the card, already blurred. Without one
    (a preview tile) the card is drawn as frosted tint only.
    """
    settings = glass_settings(item)
    tint = QColor(item.get("color", "#ffffff"))
    bounds = path.boundingRect()
    painter.save()
    painter.setClipPath(path, Qt.ClipOperation.IntersectClip)
    if backdrop is not None:
        image, area = backdrop
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(area, image)
        tint.setAlphaF(tint.alphaF() * settings["glass_tint"] / 100)
    else:
        tint.setAlphaF(tint.alphaF() * min(1.0, 0.25 + settings["glass_tint"] / 100))
    painter.fillPath(path, tint)
    # A faint sheen from the top-left corner, as light falling on the pane.
    sheen = QLinearGradient(bounds.topLeft(), bounds.bottomRight())
    edge = settings["glass_edge"] / 100
    sheen.setColorAt(0, QColor(255, 255, 255, round(46 * edge)))
    sheen.setColorAt(0.45, QColor(255, 255, 255, round(10 * edge)))
    sheen.setColorAt(1, QColor(255, 255, 255, 0))
    painter.fillPath(path, QBrush(sheen))
    painter.restore()
    if edge > 0 and lined:
        rim = QLinearGradient(bounds.topLeft(), bounds.bottomRight())
        rim.setColorAt(0, QColor(255, 255, 255, round(200 * edge)))
        rim.setColorAt(0.5, QColor(255, 255, 255, round(70 * edge)))
        rim.setColorAt(1, QColor(255, 255, 255, round(110 * edge)))
        pen = QPen(QBrush(rim), max(1.0, min(bounds.width(), bounds.height()) / 220 + 0.8))
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.strokePath(path, pen)


def outside_clip(painter, path):
    """Clip to everything but `path`: a glass card's shadow must not show through the glass."""
    window = QPainterPath()
    window.addRect(path.boundingRect().adjusted(-4000, -4000, 4000, 4000))
    painter.setClipPath(window.subtracted(path), Qt.ClipOperation.IntersectClip)


def scene_signature(items, background, style, image):
    """A cheap fingerprint of a slide's background and items, to know when a backdrop is stale."""
    parts = [QColor(background).name(QColor.NameFormat.HexArgb), style_signature(style), str(len(image or "")),
             (image or "")[:48]]
    for item in items:
        fields = []
        for key in sorted(item):
            value = item[key]
            if isinstance(value, QColor):
                value = value.name(QColor.NameFormat.HexArgb)
            elif isinstance(value, str) and len(value) > 160:
                value = (len(value), value[:48], value[-48:])
            elif isinstance(value, (list, dict)):
                value = repr(value)
                value = (len(value), value[:120]) if len(value) > 240 else value
            fields.append((key, value))
        parts.append(repr(fields))
    return hash("\x1f".join(parts))
