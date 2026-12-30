"""Every entrance Shine Up knows: its name (PowerPoint's own, where PowerPoint has it), the directions it
can take, how it is drawn at a given moment, and which PowerPoint preset it is in a .pptx.

An effect is drawn by `paint_entrance(painter, item, rect, paper, t)` before the object itself, while
the object is coming in: `t` runs from 0 (not yet there) to 1 (in place) in plain time, and each effect
eases it in its own way. The painter is moved, scaled, clipped or made see-through, so every kind of
object (text, picture, shape, chart, drawing) comes in the same way.

Older files keep working: "fade", "rise", "grow", "slide" and "typewriter" are kept under their keys;
"rise" is PowerPoint's Float In, "grow" its Zoom, "slide" stays our own gentle Slide in.
"""
import math
import random

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath, QPolygonF, QTransform

# (key, English name, group). Groups as PowerPoint's "More entrance effects": the gallery's own first.
ENTRANCES = (
    ("appear", "Appear", "basic"), ("fade", "Fade In", "basic"), ("fly", "Fly In", "basic"),
    ("rise", "Float In", "basic"), ("split", "Animation|Split", "basic"), ("wipe", "Wipe", "basic"),
    ("shape", "Animation|Shape", "basic"), ("wheel", "Wheel", "basic"), ("random_bars", "Random Bars", "basic"),
    ("grow_turn", "Grow & Turn", "basic"), ("grow", "Animation|Zoom", "basic"), ("swivel", "Swivel", "basic"),
    ("bounce", "Bounce", "basic"),
    ("basic_zoom", "Basic Zoom", "more"), ("blinds", "Blinds", "more"), ("box", "Box", "more"),
    ("checkerboard", "Checkerboard", "more"), ("dissolve", "Dissolve In", "more"), ("expand", "Expand", "more"),
    ("peek", "Peek In", "more"), ("rise_up", "Rise Up", "more"), ("stretch", "Stretch", "more"),
    ("strips", "Strips", "more"),
    ("typewriter", "Typewriter", "ours"), ("slide", "Slide in", "ours"), ("pop", "Pop", "ours"),
    ("elastic", "Elastic", "ours"), ("glitch", "Glitch", "ours"), ("neon", "Neon flicker", "ours"),
    ("drop", "Drop", "ours"),
)
ENTRANCE_NAMES = {key: name for key, name, _group in ENTRANCES}
GROUPS = (("basic", "Basic"), ("more", "More effects"))   # "ours" (not in PowerPoint) is shown under More effects

# The directions an effect can take ("Effect options" in PowerPoint), the first being its default.
SIDES = ("bottom", "left", "right", "top")
DIRECTIONS = {
    "fly": SIDES + ("bottom-left", "bottom-right", "top-left", "top-right"),
    "rise": ("up", "down"),
    "split": ("vertical-out", "vertical-in", "horizontal-out", "horizontal-in"),
    "wipe": SIDES,
    "shape": ("circle-out", "circle-in", "box-out", "box-in", "diamond-out", "diamond-in", "plus-out", "plus-in"),
    "wheel": ("1", "2", "3", "4", "8"),
    "random_bars": ("horizontal", "vertical"),
    "blinds": ("horizontal", "vertical"),
    "box": ("out", "in"),
    "checkerboard": ("across", "down"),
    "peek": SIDES,
    "stretch": ("across", "bottom", "left", "right", "top"),
    "strips": ("down-right", "down-left", "up-right", "up-left"),
}
DIRECTION_NAMES = {
    "bottom": "From Bottom", "left": "From Left", "right": "From Right", "top": "From Top",
    "bottom-left": "From Bottom-Left", "bottom-right": "From Bottom-Right",
    "top-left": "From Top-Left", "top-right": "From Top-Right",
    "up": "Float Up", "down": "Float Down",
    "vertical-out": "Vertical Out", "vertical-in": "Vertical In",
    "horizontal-out": "Horizontal Out", "horizontal-in": "Horizontal In",
    "circle-out": "Circle Out", "circle-in": "Circle In", "box-out": "Box Out", "box-in": "Box In",
    "diamond-out": "Diamond Out", "diamond-in": "Diamond In", "plus-out": "Plus Out", "plus-in": "Plus In",
    "1": "1 Spoke", "2": "2 Spokes", "3": "3 Spokes", "4": "4 Spokes", "8": "8 Spokes",
    "horizontal": "Horizontal", "vertical": "Vertical", "out": "Out", "in": "In",
    "across": "Across", "down-right": "Right Down", "down-left": "Left Down",
    "up-right": "Right Up", "up-left": "Left Up",
}
# Older items saved before directions existed keep the look they had.
_LEGACY = {"rise": "up"}


def direction(item):
    key = item.get("entry_effect")
    options = DIRECTIONS.get(key)
    if not options:
        return None
    chosen = item.get("entry_direction")
    return chosen if chosen in options else _LEGACY.get(key, options[0])


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def bounce_out(t):
    t = max(0.0, min(1.0, t))
    if t < 1 / 2.75:
        return 7.5625 * t * t
    if t < 2 / 2.75:
        t -= 1.5 / 2.75
        return 7.5625 * t * t + .75
    if t < 2.5 / 2.75:
        t -= 2.25 / 2.75
        return 7.5625 * t * t + .9375
    t -= 2.625 / 2.75
    return 7.5625 * t * t + .984375


def back_out(t, overshoot=1.9):
    t = max(0.0, min(1.0, t)) - 1
    return t * t * ((overshoot + 1) * t + overshoot) + 1


def elastic_out(t):
    t = max(0.0, min(1.0, t))
    if t in (0.0, 1.0):
        return t
    return 2 ** (-10 * t) * math.sin((t * 10 - .75) * (2 * math.pi) / 3) + 1


def _scale_about(painter, centre, sx, sy):
    painter.translate(centre)
    painter.scale(max(sx, 1e-4), max(sy, 1e-4))
    painter.translate(-centre)


def _clip(painter, path, parts=False):
    """`parts`: stripes or squares that overlap a little; counted twice, their seams would be holes."""
    from PySide6.QtCore import Qt
    if parts:
        path.setFillRule(Qt.FillRule.WindingFill)
    painter.setClipPath(path, Qt.ClipOperation.IntersectClip)


def _rect_path(*rects):
    path = QPainterPath()
    for rect in rects:
        if rect.width() > 0 and rect.height() > 0:
            path.addRect(rect)
    return path


def _bounds(rect):
    """A little room round the object, so a shadow or a thick outline is revealed with it."""
    pad = max(6.0, min(rect.width(), rect.height()) * .08)
    return rect.adjusted(-pad, -pad, pad, pad)


def _seed(item):
    return hash((round(float(item.get("x", 0))), round(float(item.get("y", 0))), item.get("type", ""))) & 0xFFFF


def _off_paper(rect, paper, side):
    """How far an object must move to stand just outside the slide on that side."""
    dx = dy = 0.0
    if "left" in side:
        dx = -(rect.right() - paper.left()) - 4
    if "right" in side:
        dx = paper.right() - rect.left() + 4
    if "top" in side:
        dy = -(rect.bottom() - paper.top()) - 4
    if "bottom" in side:
        dy = paper.bottom() - rect.top() + 4
    return dx, dy


def _wipe_rect(area, side, e):
    """The part of `area` shown when a wipe from `side` has come `e` of the way."""
    if side == "left":
        return QRectF(area.left(), area.top(), area.width() * e, area.height())
    if side == "right":
        return QRectF(area.right() - area.width() * e, area.top(), area.width() * e, area.height())
    if side == "top":
        return QRectF(area.left(), area.top(), area.width(), area.height() * e)
    return QRectF(area.left(), area.bottom() - area.height() * e, area.width(), area.height() * e)


def _shape_path(kind, centre, half_w, half_h):
    path = QPainterPath()
    if kind == "circle":
        path.addEllipse(centre, half_w, half_h)
    elif kind == "box":
        path.addRect(QRectF(centre.x() - half_w, centre.y() - half_h, 2 * half_w, 2 * half_h))
    elif kind == "diamond":
        path.addPolygon(QPolygonF([QPointF(centre.x(), centre.y() - half_h), QPointF(centre.x() + half_w, centre.y()),
                                   QPointF(centre.x(), centre.y() + half_h), QPointF(centre.x() - half_w, centre.y())]))
        path.closeSubpath()
    else:   # plus
        arm_w, arm_h = half_w * .42, half_h * .42
        path.addRect(QRectF(centre.x() - half_w, centre.y() - arm_h, 2 * half_w, 2 * arm_h))
        path.addRect(QRectF(centre.x() - arm_w, centre.y() - half_h, 2 * arm_w, 2 * half_h))
        from PySide6.QtCore import Qt
        path.setFillRule(Qt.FillRule.WindingFill)
    return path


def _shape_reveal(painter, area, kind, inward, e):
    """Out: the shape grows from the middle. In: it closes in from round the object."""
    centre = area.center()
    reach = {"circle": 1.45, "diamond": 2.05, "plus": 2.4, "box": 1.0}[kind]
    if not inward:
        _clip(painter, _shape_path(kind, centre, area.width() / 2 * reach * e, area.height() / 2 * reach * e))
        return
    whole = _rect_path(area.adjusted(-2, -2, 2, 2))
    hole = _shape_path(kind, centre, area.width() / 2 * reach * (1 - e), area.height() / 2 * reach * (1 - e))
    _clip(painter, whole.subtracted(hole))


def paint_entrance(painter, item, rect, paper, t, typewriter=None):
    """Set the painter up for `item` while it comes in. `t` is plain time, 0..1. Returns False while the
    object is not to be drawn at all."""
    key = item.get("entry_effect")
    side = direction(item)
    if t <= 0:
        return False
    if t >= 1:
        return True
    e = ease_out(t)
    centre = rect.center()
    area = _bounds(rect)
    fade = lambda amount: painter.setOpacity(painter.opacity() * max(0.0, min(1.0, amount)))

    if key == "appear":
        return True
    if key == "fade":
        fade(e)
    elif key == "rise":                       # Float In
        fade(e)
        painter.translate(0, (28 if side == "up" else -28) * (1 - e))
    elif key == "grow":                       # Zoom
        fade(e)
        scale = .76 + .24 * e
        _scale_about(painter, centre, scale, scale)
    elif key == "slide":
        fade(e)
        painter.translate(-64 * (1 - e), 0)
    elif key == "fly":
        dx, dy = _off_paper(rect, paper, side)
        painter.translate(dx * (1 - e), dy * (1 - e))
    elif key == "split":
        vertical = side.startswith("vertical")
        if side.endswith("out"):
            if vertical:
                shown = QRectF(centre.x() - area.width() / 2 * e, area.top(), area.width() * e, area.height())
            else:
                shown = QRectF(area.left(), centre.y() - area.height() / 2 * e, area.width(), area.height() * e)
            _clip(painter, _rect_path(shown))
        else:
            if vertical:
                half = area.width() / 2 * e
                _clip(painter, _rect_path(QRectF(area.left(), area.top(), half, area.height()),
                                          QRectF(area.right() - half, area.top(), half, area.height())))
            else:
                half = area.height() / 2 * e
                _clip(painter, _rect_path(QRectF(area.left(), area.top(), area.width(), half),
                                          QRectF(area.left(), area.bottom() - half, area.width(), half)))
    elif key == "wipe":
        _clip(painter, _rect_path(_wipe_rect(area, side, ease_in_out(t))))
    elif key == "peek":
        _clip(painter, _rect_path(area))
        shift = {"bottom": (0, area.height()), "top": (0, -area.height()),
                 "left": (-area.width(), 0), "right": (area.width(), 0)}[side]
        painter.translate(shift[0] * (1 - e), shift[1] * (1 - e))
    elif key in ("shape", "box"):
        kind, inward = ("box", side == "in") if key == "box" else (side.split("-")[0], side.endswith("in"))
        _shape_reveal(painter, area, kind, inward, ease_in_out(t))
    elif key == "wheel":
        spokes = int(side)
        radius = math.hypot(area.width(), area.height())
        path = QPainterPath()
        sweep = 360.0 / spokes * ease_in_out(t)
        for spoke in range(spokes):
            start = 90 - spoke * 360.0 / spokes
            path.moveTo(centre)
            path.arcTo(QRectF(centre.x() - radius, centre.y() - radius, 2 * radius, 2 * radius), start, -sweep)
            path.closeSubpath()
        _clip(painter, path)
    elif key in ("random_bars", "dissolve"):
        rng = random.Random(_seed(item))
        path = QPainterPath()
        if key == "random_bars":
            count = 48
            for bar in range(count):
                if rng.random() < t:
                    if side == "vertical":
                        w = area.width() / count
                        path.addRect(QRectF(area.left() + bar * w, area.top(), w + .6, area.height()))
                    else:
                        h = area.height() / count
                        path.addRect(QRectF(area.left(), area.top() + bar * h, area.width(), h + .6))
        else:
            cols = max(6, round(area.width() / 14))
            rows = max(4, round(area.height() / 14))
            w, h = area.width() / cols, area.height() / rows
            for row in range(rows):
                for col in range(cols):
                    if rng.random() < t:
                        path.addRect(QRectF(area.left() + col * w, area.top() + row * h, w + .6, h + .6))
        _clip(painter, path, parts=True)
    elif key == "blinds":
        slats = 6
        path = QPainterPath()
        for slat in range(slats):
            if side == "vertical":
                w = area.width() / slats
                path.addRect(QRectF(area.left() + slat * w, area.top(), w * e + .4, area.height()))
            else:
                h = area.height() / slats
                path.addRect(QRectF(area.left(), area.top() + slat * h, area.width(), h * e + .4))
        _clip(painter, path, parts=True)
    elif key == "checkerboard":
        # Every square fills at once, each line of squares half a square out of step with the next.
        across = side == "across"
        count, lines = 8, 6
        length = area.width() if across else area.height()
        cell = length / count
        shown = cell * 2 * ease_in_out(t)          # a square and the gap beside it
        path = QPainterPath()
        for line in range(lines):
            offset = cell if line % 2 else 0.0
            for number in range(-1, count // 2 + 1):
                start = number * 2 * cell + offset
                lo, hi = max(0.0, start), min(length, start + shown)
                if hi <= lo:
                    continue
                if across:
                    h = area.height() / lines
                    path.addRect(QRectF(area.left() + lo, area.top() + line * h, hi - lo + .4, h + .4))
                else:
                    w = area.width() / lines
                    path.addRect(QRectF(area.left() + line * w, area.top() + lo, w + .4, hi - lo + .4))
        _clip(painter, path, parts=True)
    elif key == "strips":
        down = side.startswith("down")
        right = side.endswith("right")
        span = area.width() + area.height()
        reach = span * ease_in_out(t)
        # A diagonal edge sweeping from the corner the strips start in.
        corner = QPointF(area.left() if right else area.right(), area.top() if down else area.bottom())
        sx, sy = (1 if right else -1), (1 if down else -1)
        polygon = QPolygonF([corner, QPointF(corner.x() + sx * reach, corner.y()),
                             QPointF(corner.x(), corner.y() + sy * reach)])
        path = QPainterPath()
        path.addPolygon(polygon)
        path.closeSubpath()
        _clip(painter, path)
    elif key == "grow_turn":
        fade(e)
        scale = .15 + .85 * e
        _scale_about(painter, centre, scale, scale)
        painter.translate(centre)
        painter.rotate(-90 * (1 - e))
        painter.translate(-centre)
    elif key == "swivel":
        fade(min(1.0, t * 2))
        turn = math.cos(2 * math.pi * 2.25 * (1 - e))
        _scale_about(painter, centre, abs(turn) * (.25 + .75 * e) + .02, 1)
    elif key == "bounce":
        fade(min(1.0, t * 3))
        fall = paper.top() - rect.bottom() - 4 if rect.height() < paper.height() else -rect.height()
        painter.translate(0, max(fall, -rect.height() * 2.2) * (1 - bounce_out(t)))
    elif key == "basic_zoom":
        scale = ease_in_out(t)
        _scale_about(painter, centre, scale, scale)
    elif key == "expand":
        fade(e)
        _scale_about(painter, centre, .7 + .3 * e, 1)
    elif key == "rise_up":
        fade(e)
        rise = back_out(t, 1.2)
        painter.translate(0, (paper.bottom() - rect.top() + 4) * (1 - rise))
    elif key == "stretch":
        if side == "across":
            _scale_about(painter, centre, e, 1)
        else:
            anchor = {"bottom": rect.bottomLeft(), "top": rect.topLeft(),
                      "left": rect.topLeft(), "right": rect.topRight()}[side]
            sx, sy = (e, 1) if side in ("left", "right") else (1, e)
            _scale_about(painter, anchor, sx, sy)
    elif key == "pop":
        fade(min(1.0, t * 4))
        scale = back_out(t)
        _scale_about(painter, centre, scale, scale)
    elif key == "elastic":
        fade(min(1.0, t * 5))
        scale = elastic_out(t)
        _scale_about(painter, centre, scale, scale)
    elif key == "drop":
        fade(min(1.0, t * 2.5))
        painter.translate(0, -min(rect.height() * .9, 120) * (1 - back_out(t, 1.4)))
    elif key == "glitch":
        rng = random.Random(_seed(item) + int(t * 18))
        if t < .82:
            fade(.35 + .65 * rng.random())
            painter.translate((rng.random() - .5) * 18 * (1 - t), (rng.random() - .5) * 4 * (1 - t))
            path = QPainterPath()
            bands = 12
            h = area.height() / bands
            for band in range(bands):
                if rng.random() < .35 + .65 * t:
                    path.addRect(QRectF(area.left(), area.top() + band * h, area.width(), h + .4))
            _clip(painter, path)
    elif key == "neon":
        # A tube lighting up: a few stutters, then steady.
        flicker = (0, .55, .08, .9, .2, 1, .45, 1, 1, 1)
        fade(flicker[min(len(flicker) - 1, int(t * len(flicker)))])
    elif key == "typewriter":
        if typewriter is not None:
            typewriter(e)
        else:
            fade(e)
    else:
        fade(e)
    return True


# PowerPoint presets: key → (presetID, presetSubtype per direction (or one for all)).
_SIDE_SUBTYPES = {"top": "1", "right": "2", "bottom": "4", "left": "8",
                  "top-right": "3", "bottom-right": "6", "bottom-left": "12", "top-left": "9"}
PRESETS = {
    "appear": "1", "fly": "2", "blinds": "3", "box": "4", "checkerboard": "5", "shape": "6",
    "dissolve": "9", "fade": "10", "peek": "12", "random_bars": "14", "split": "16", "stretch": "17",
    "strips": "18", "wheel": "21", "wipe": "22", "basic_zoom": "23", "bounce": "26", "grow_turn": "31",
    "rise_up": "37", "rise": "42", "swivel": "45", "grow": "53", "expand": "55",
    # Our own, as their nearest PowerPoint entrance.
    "typewriter": "10", "slide": "2", "pop": "53", "elastic": "53", "drop": "26", "glitch": "10", "neon": "10",
}


def preset_of(item):
    """(presetID, presetSubtype, filter or None) for PowerPoint."""
    key = item.get("entry_effect")
    side = direction(item) or ""
    preset = PRESETS.get(key, "10")
    if key == "rise" and side == "down":
        return "47", "0", "fade"
    if key == "slide":
        return "2", "8", None
    if key in ("fly", "peek", "wipe"):
        subtype = _SIDE_SUBTYPES.get(side, "4")
        if key == "wipe":
            return preset, subtype, {"bottom": "wipe(up)", "top": "wipe(down)", "left": "wipe(right)",
                                     "right": "wipe(left)"}[side]
        if key == "peek":
            return preset, subtype, "wipe(%s)" % {"bottom": "up", "top": "down", "left": "right", "right": "left"}[side]
        return preset, subtype, None
    if key == "split":
        subtype = {"horizontal-in": "21", "horizontal-out": "42", "vertical-in": "26", "vertical-out": "37"}[side]
        return preset, subtype, "barn(%s%s)" % ("in" if side.endswith("in") else "out",
                                                "Vertical" if side.startswith("vertical") else "Horizontal")
    if key in ("shape", "box"):
        kind, inward = ("box", side == "in") if key == "box" else (side.split("-")[0], side.endswith("in"))
        preset = {"circle": "6", "box": "4", "diamond": "8", "plus": "13"}[kind]
        return preset, "16" if inward else "32", "%s(%s)" % (kind, "in" if inward else "out")
    if key == "wheel":
        return preset, side, "wheel(%s)" % side
    if key in ("random_bars", "blinds"):
        name = "randombar" if key == "random_bars" else "blinds"
        return preset, "10" if side == "horizontal" else "5", "%s(%s)" % (name, side)
    if key == "checkerboard":
        return preset, "10" if side == "across" else "5", "checkerboard(%s)" % side
    if key == "strips":
        subtype = {"down-right": "12", "down-left": "6", "up-right": "9", "up-left": "3"}[side]
        return preset, subtype, "strips(%s)" % {"down-right": "downRight", "down-left": "downLeft",
                                                "up-right": "upRight", "up-left": "upLeft"}[side]
    if key == "stretch":
        return preset, {"across": "10", "bottom": "4", "left": "8", "right": "2", "top": "1"}[side], None
    if key == "dissolve":
        return preset, "0", "dissolve"
    return preset, "16" if key in ("grow", "basic_zoom", "pop", "elastic") else "0", None


_SUBTYPE_SIDES = {value: key for key, value in _SIDE_SUBTYPES.items()}
_BY_PRESET = {"1": "appear", "2": "fly", "3": "blinds", "4": "box", "5": "checkerboard", "6": "shape",
              "8": "shape", "13": "shape", "9": "dissolve", "10": "fade", "12": "peek", "14": "random_bars",
              "16": "split", "17": "stretch", "18": "strips", "21": "wheel", "22": "wipe", "23": "basic_zoom",
              "26": "bounce", "31": "grow_turn", "37": "rise_up", "42": "rise", "47": "rise", "30": "rise",
              "45": "swivel", "53": "grow", "55": "expand", "19": "swivel", "25": "bounce", "52": "rise_up",
              "7": "peek", "29": "rise", "38": "fly", "41": "fly", "50": "basic_zoom", "15": "grow_turn",
              "11": "appear", "20": "wheel", "24": "dissolve", "35": "grow_turn", "49": "grow_turn",
              "43": "grow_turn", "56": "swivel", "28": "rise_up", "34": "fly", "54": "wipe", "51": "basic_zoom",
              "40": "stretch", "39": "split", "58": "expand", "48": "peek"}


def from_preset(preset, subtype, filters=(), letters=False):
    """{"entry_effect": key, "entry_direction": …} for a PowerPoint entrance."""
    if preset == "27" or letters:
        return {"entry_effect": "typewriter"}
    key = _BY_PRESET.get(preset, "fade")
    found = {"entry_effect": key}
    filters = [f for f in filters if f]
    first = filters[0] if filters else ""

    def inside(name):
        return first.startswith(name + "(") and first[len(name) + 1:-1]

    side = None
    if key in ("fly", "peek", "wipe") and preset in ("2", "12", "22"):
        side = _SUBTYPE_SIDES.get(subtype or "", "bottom")
        if key != "fly" and side not in SIDES:
            side = "bottom"
    elif key == "rise":
        side = "down" if preset == "47" else "up"
    elif key == "split":
        part = inside("barn") or ""
        side = ("vertical" if "Vertical" in part else "horizontal") + ("-in" if part.startswith("in") else "-out")
    elif key == "shape":
        kind = {"6": "circle", "8": "diamond", "13": "plus"}.get(preset, "circle")
        side = kind + ("-in" if subtype == "16" or "(in)" in first else "-out")
    elif key == "box":
        side = "in" if subtype == "16" or "(in)" in first else "out"
    elif key == "wheel":
        side = subtype if subtype in DIRECTIONS["wheel"] else "1"
    elif key in ("random_bars", "blinds"):
        side = "vertical" if subtype == "5" or "vertical" in first else "horizontal"
    elif key == "checkerboard":
        side = "down" if subtype == "5" or "down" in first else "across"
    elif key == "strips":
        side = {"12": "down-right", "6": "down-left", "9": "up-right", "3": "up-left"}.get(subtype or "", "down-right")
    elif key == "stretch":
        side = {"10": "across", "4": "bottom", "8": "left", "2": "right", "1": "top"}.get(subtype or "", "across")
    if side and side != DIRECTIONS[key][0] or key == "rise" and side:
        found["entry_direction"] = side
    return found


# ===== Emphasis, exit and motion paths ==================================================================
# Besides its entrance ("entry_effect" and the entry_* fields, as before), an object may carry more
# animations, played in the slide's one sequence with the entrances:
#     item["anims"] = [{"class": "emph" | "exit" | "path", "effect": key, "order": n,
#                       "start": "with" | "after" | "click", "delay": ms, "duration": ms,
#                       "direction": option, "color": "#rrggbb"}, ...]
# An emphasis plays while it runs and, where PowerPoint keeps it (a spin, a new colour), stays after;
# an exit takes the object away; a motion path moves it, and it stays where the path ends.

EMPHASES = (
    ("pulse", "Pulse", "basic"), ("color_pulse", "Color Pulse", "basic"), ("teeter", "Teeter", "basic"),
    ("spin", "Spin", "basic"), ("grow_shrink", "Grow/Shrink", "basic"), ("desaturate", "Desaturate", "basic"),
    ("darken", "Darken", "basic"), ("lighten", "Lighten", "basic"), ("transparency", "Transparency", "basic"),
    ("object_color", "Object Color", "basic"), ("line_color", "Line Color", "basic"),
    ("fill_color", "Fill Color", "basic"), ("brush_color", "Brush Color", "basic"),
    ("font_color", "Font Color", "basic"), ("underline", "Animation|Underline", "basic"),
    ("bold_flash", "Bold Flash", "basic"), ("bold_reveal", "Bold Reveal", "basic"), ("wave", "Wave", "basic"),
    ("shake", "Shake", "ours"), ("heartbeat", "Heartbeat", "ours"), ("jello", "Jelly", "ours"),
    ("glow", "Glow flash", "ours"),
)
EXITS = (
    ("disappear", "Disappear", "basic"), ("fade", "Exit|Fade", "basic"), ("fly", "Fly Out", "basic"),
    ("rise", "Float Out", "basic"), ("split", "Animation|Split", "basic"), ("wipe", "Wipe", "basic"),
    ("shape", "Animation|Shape", "basic"), ("wheel", "Wheel", "basic"), ("random_bars", "Random Bars", "basic"),
    ("grow_turn", "Shrink & Turn", "basic"), ("grow", "Animation|Zoom", "basic"), ("swivel", "Swivel", "basic"),
    ("bounce", "Bounce", "basic"),
    ("basic_zoom", "Basic Zoom", "more"), ("blinds", "Blinds", "more"), ("box", "Box", "more"),
    ("checkerboard", "Checkerboard", "more"), ("dissolve", "Dissolve Out", "more"), ("collapse", "Collapse", "more"),
    ("peek", "Peek Out", "more"), ("sink_down", "Sink Down", "more"), ("stretch", "Stretchy", "more"),
    ("strips", "Strips", "more"),
    ("glitch", "Glitch", "ours"), ("neon", "Neon flicker", "ours"), ("pop", "Pop", "ours"), ("drop", "Drop", "ours"),
)
PATHS = (
    ("line", "Lines", "basic"), ("arc", "Arcs", "basic"), ("turn", "Turns", "basic"),
    ("shapes", "Animation|Shapes", "basic"), ("loop", "Loops", "basic"), ("custom", "Custom Path", "basic"),
)
CLASSES = (("entr", "Entrance"), ("emph", "Emphasis"), ("exit", "Exit"), ("path", "Motion Paths"))
CATALOGUE = {"entr": ENTRANCES, "emph": EMPHASES, "exit": EXITS, "path": PATHS}
NAMES = {kind: {key: name for key, name, _g in entries} for kind, entries in CATALOGUE.items()}

# The entrance each exit plays backwards.
_EXIT_MIRROR = {"disappear": "appear", "collapse": "expand", "sink_down": "rise_up"}
_COLOURED = {"color_pulse": "#ffd23f", "object_color": "#e5484d", "line_color": "#2f80ed",
             "fill_color": "#e5484d", "brush_color": "#f2b705", "font_color": "#e5484d"}
_TO_SIDES = {"bottom": "To Bottom", "left": "To Left", "right": "To Right", "top": "To Top",
             "bottom-left": "To Bottom-Left", "bottom-right": "To Bottom-Right",
             "top-left": "To Top-Left", "top-right": "To Top-Right"}
EMPHASIS_OPTIONS = {
    "spin": ("cw-full", "ccw-full", "cw-half", "cw-quarter", "cw-two"),
    "grow_shrink": ("150", "50", "25", "400"),
    "transparency": ("50", "25", "75", "100"),
    "pulse": ("105", "120"),
    "teeter": ("5", "12"),
}
PATH_OPTIONS = {
    "line": ("down", "up", "left", "right"),
    "arc": ("down", "up", "left", "right"),
    "turn": ("down", "down-right", "up", "up-right"),
    "shapes": ("circle", "square", "triangle", "diamond", "hexagon", "heart", "star"),
    "loop": ("loop", "figure8", "bounce", "sine"),
}
OPTION_NAMES = dict(DIRECTION_NAMES)
OPTION_NAMES.update({
    "cw-full": "Clockwise", "ccw-full": "Counterclockwise", "cw-half": "Half Spin", "cw-quarter": "Quarter Spin",
    "cw-two": "Two Spins", "150": "Larger", "50": "Smaller", "25": "Tiny", "400": "Huge",
    "105": "Soft", "120": "Strong", "5": "Soft", "12": "Strong",
    "down-right": "Down and Right", "up-right": "Up and Right",
    "circle": "Path|Circle", "square": "Path|Square", "triangle": "Path|Triangle", "diamond": "Path|Diamond",
    "hexagon": "Path|Hexagon", "heart": "Path|Heart", "star": "Path|Star",
    "loop": "Loop de Loop", "figure8": "Figure 8", "sine": "Sine Wave",
})
_PATH_SIDES = {"down": "Down", "up": "Up", "left": "Left", "right": "Right"}


def options_of(kind, effect):
    """The choices for an animation's "Effect Options", the first being its default."""
    if kind == "entr":
        return DIRECTIONS.get(effect, ())
    if kind == "exit":
        return DIRECTIONS.get(_EXIT_MIRROR.get(effect, effect), ())
    if kind == "emph":
        return EMPHASIS_OPTIONS.get(effect, ())
    return PATH_OPTIONS.get(effect, ())


def option_name(kind, effect, value):
    if kind == "exit" and value in _TO_SIDES:
        return _TO_SIDES[value]
    if kind == "path" and value in _PATH_SIDES:
        return "Path|" + _PATH_SIDES[value]
    if kind == "exit" and value in ("up", "down"):
        return {"up": "Float Up", "down": "Float Down"}[value]
    return OPTION_NAMES.get(value, value)


def option(anim):
    choices = options_of(anim.get("class"), anim.get("effect"))
    value = anim.get("direction")
    return value if value in choices else (choices[0] if choices else None)


def colour_of(anim):
    return anim.get("color") or _COLOURED.get(anim.get("effect"))


def is_coloured(anim):
    return anim.get("effect") in _COLOURED


def anims_of(item):
    """The object's animations besides its entrance, as stored (a list, maybe empty)."""
    anims = item.get("anims")
    return anims if isinstance(anims, list) else []


def new_anim(kind, effect):
    anim = {"class": kind, "effect": effect}
    if effect in ("custom",):
        anim["points"] = [[0, 0], [.12, -.08], [.25, 0]]
    return anim


def paint_exit(painter, anim, item, rect, paper, t):
    """An exit at plain time t (0 = still there, 1 = gone). Returns False once it is gone."""
    if t >= 1:
        return False
    if t <= 0:
        return True
    key = anim.get("effect")
    mirror = {"entry_effect": _EXIT_MIRROR.get(key, key), "x": item.get("x", 0), "y": item.get("y", 0),
              "type": item.get("type", "")}
    side = option(anim)
    if side:
        mirror["entry_direction"] = side
    if key == "disappear":
        return t < .999
    if key == "drop":          # falls away
        painter.setOpacity(painter.opacity() * (1 - ease_in_out(t)))
        painter.translate(0, (paper.bottom() - rect.top()) * t * t)
        return True
    return paint_entrance(painter, mirror, rect, paper, 1 - t)


def _turn_about(painter, centre, degrees):
    painter.translate(centre)
    painter.rotate(degrees)
    painter.translate(-centre)


def emphasis_state(anim, t):
    """What an emphasis does at plain time t (0..1; 1 once over): a dict of
    scale, turn, opacity, colour (with how much of it), dark/light/grey amounts, bold, underline,
    shift."""
    key, value = anim.get("effect"), option(anim)
    t = max(0.0, min(1.0, t))
    wave = math.sin(math.pi * t)            # there and back
    e = ease_in_out(t)
    state = {}
    if key == "pulse":
        state["scale"] = 1 + (int(value) / 100 - 1) * wave
    elif key == "heartbeat":
        beat = max(0.0, math.sin(2 * math.pi * 2 * t)) ** 3
        state["scale"] = 1 + .14 * beat * (1 - t * .3)
    elif key == "teeter":
        state["turn"] = int(value) * math.sin(4 * math.pi * t) * (1 - t)
    elif key == "spin":
        amount = {"full": 360, "half": 180, "quarter": 90, "two": 720}[value.split("-")[1]]
        state["turn"] = (-1 if value.startswith("ccw") else 1) * amount * e
    elif key == "grow_shrink":
        state["scale"] = 1 + (int(value) / 100 - 1) * e
    elif key == "transparency":
        state["opacity"] = 1 - (int(value) / 100) * (e if t < 1 else 1)
    elif key == "color_pulse":
        state["colour"] = (colour_of(anim), wave * .85)
    elif key in ("object_color", "fill_color", "line_color", "brush_color", "font_color"):
        state["colour"] = (colour_of(anim), e)
        state["parts"] = key
    elif key == "desaturate":
        state["grey"] = e
    elif key == "darken":
        state["dark"] = .45 * e
    elif key == "lighten":
        state["light"] = .5 * e
    elif key == "underline":
        state["underline"] = t > .02
    elif key == "bold_flash":
        state["bold"] = .1 < t < .9
    elif key == "bold_reveal":
        state["bold"] = t > .05
    elif key == "wave":
        state["shift"] = (0, -10 * math.sin(2 * math.pi * t) * (1 - t))
        state["turn"] = 3 * math.sin(2 * math.pi * t) * (1 - t)
    elif key == "shake":
        state["shift"] = (14 * math.sin(10 * math.pi * t) * (1 - t), 0)
    elif key == "jello":
        squash = math.sin(3 * math.pi * t) * (1 - t)
        state["stretch"] = (1 + .18 * squash, 1 - .18 * squash)
    elif key == "glow":
        state["light"] = .55 * wave
        state["scale"] = 1 + .03 * wave
    return state


# Kept once an emphasis is over (as PowerPoint keeps them); the others go back as they were.
_STAYS = {"spin", "grow_shrink", "transparency", "object_color", "fill_color", "line_color", "brush_color",
          "font_color", "desaturate", "darken", "lighten", "underline", "bold_reveal"}


def emphasis_stays(anim):
    return anim.get("effect") in _STAYS


def apply_emphasis(painter, rect, state):
    centre = rect.center()
    if "shift" in state:
        painter.translate(*state["shift"])
    if "turn" in state:
        _turn_about(painter, centre, state["turn"])
    if "scale" in state:
        _scale_about(painter, centre, state["scale"], state["scale"])
    if "stretch" in state:
        _scale_about(painter, QPointF(centre.x(), rect.bottom()), *state["stretch"])
    if "opacity" in state:
        painter.setOpacity(painter.opacity() * max(0.0, state["opacity"]))


def _mix(colour, other, amount):
    from PySide6.QtGui import QColor
    a, b = QColor(colour), QColor(other)
    if not a.isValid() or not b.isValid():
        return colour
    alpha = a.alpha()
    mixed = QColor(round(a.red() + (b.red() - a.red()) * amount), round(a.green() + (b.green() - a.green()) * amount),
                   round(a.blue() + (b.blue() - a.blue()) * amount), alpha)
    return mixed.name(QColor.NameFormat.HexArgb) if alpha < 255 else mixed.name()


def _grey(colour, amount):
    from PySide6.QtGui import QColor
    c = QColor(colour)
    if not c.isValid():
        return colour
    level = round(.299 * c.red() + .587 * c.green() + .114 * c.blue())
    return _mix(colour, QColor(level, level, level).name(), amount)


_COLOUR_FIELDS = ("color", "fill2", "outline_color", "bar")    # bar: a poll's bars


def _colour_value(value):
    """A colour field as "#rrggbb" (objects keep QColor or text), else None."""
    from PySide6.QtGui import QColor
    if isinstance(value, QColor):
        return value.name(QColor.NameFormat.HexArgb) if value.alpha() < 255 else value.name()
    if isinstance(value, str) and value.startswith("#"):
        return value
    return None


def recoloured(item, states):
    """A copy of the object as the colour emphases show it (None when none of them changes it)."""
    changes = [s for s in states if s.keys() & {"colour", "grey", "dark", "light", "bold", "underline"}]
    if not changes:
        return None
    copy = dict(item)
    kind = item.get("type", "text")
    for state in changes:
        def each(fn, fields=_COLOUR_FIELDS):
            for field in fields:
                value = _colour_value(copy.get(field))
                if value is not None:
                    copy[field] = fn(value)
            if copy.get("runs") and "color" in fields:
                copy["runs"] = [dict(run, color=fn(run["color"])) if isinstance(run, dict) and
                                isinstance(run.get("color"), str) and run["color"].startswith("#") else run
                                for run in copy["runs"]]
        if "colour" in state:
            target, amount = state["colour"]
            part = state.get("parts", "object_color")
            fields = {"object_color": _COLOUR_FIELDS, "fill_color": ("color", "fill2") if kind != "text" else (),
                      "line_color": ("outline_color",) if kind != "stroke" else ("color",),
                      "brush_color": ("color",) if kind == "stroke" else ("outline_color",),
                      "font_color": ("color",) if kind == "text" else ()}.get(part, _COLOUR_FIELDS)
            if not any(_colour_value(copy.get(field)) for field in fields):
                fields = _COLOUR_FIELDS        # nothing of that part (a text box's fill): its own colour changes
            if part == "line_color" and kind == "shape" and not copy.get("outline_color"):
                copy["outline_color"] = copy.get("color", "#000000")
                copy.setdefault("outline_width", 4)
            each(lambda c: _mix(c, target, amount), fields)
        if state.get("grey"):
            each(lambda c: _grey(c, state["grey"]))
        if state.get("dark"):
            each(lambda c: _mix(c, "#000000", state["dark"]))
        if state.get("light"):
            each(lambda c: _mix(c, "#ffffff", state["light"]))
        if state.get("bold"):
            copy["bold"] = True
            copy.pop("weight", None)
        if state.get("underline"):
            copy["underline"] = True
    return copy


def picture_overlay(painter, item, rect, states):
    """Darken, lighten, grey and colour for a picture, which has no colours of its own to change."""
    from PySide6.QtGui import QColor
    if item.get("type") not in ("image", "chart", "table", "code"):
        return
    for state in states:
        tint = None
        if state.get("dark"):
            tint = QColor(0, 0, 0, round(255 * state["dark"]))
        elif state.get("light"):
            tint = QColor(255, 255, 255, round(255 * state["light"]))
        elif state.get("grey"):
            tint = QColor(128, 128, 128, round(170 * state["grey"]))
        elif "colour" in state and state.get("parts") in (None, "object_color", "fill_color"):
            colour = QColor(state["colour"][0])
            colour.setAlpha(round(150 * state["colour"][1]))
            tint = colour
        if tint is not None and tint.alpha() > 0:
            painter.fillRect(rect, tint)


def _polyline(points):
    total, lengths = 0.0, [0.0]
    for a, b in zip(points, points[1:]):
        total += math.hypot(b[0] - a[0], b[1] - a[1])
        lengths.append(total)
    return total, lengths


def path_points(anim, paper):
    """The path as offsets in slide units from where the object stands, first point (0, 0)."""
    key, value = anim.get("effect"), option(anim)
    w, h = paper.width(), paper.height()
    reach = min(w, h) * .3
    steps = 48
    pts = []
    if key == "line":
        dx, dy = {"down": (0, 1), "up": (0, -1), "left": (-1, 0), "right": (1, 0)}[value]
        pts = [(0, 0), (dx * reach, dy * reach)]
    elif key == "arc":
        # Half an ellipse bulging the way it is named, from start to end.
        for n in range(steps + 1):
            a = math.pi * n / steps
            if value in ("down", "up"):
                pts.append((reach * (1 - math.cos(a)) / 2 * 1.6, (1 if value == "down" else -1) * reach * .5 * math.sin(a)))
            else:
                pts.append(((1 if value == "right" else -1) * reach * .5 * math.sin(a), reach * (1 - math.cos(a)) / 2 * 1.6))
    elif key == "turn":
        down = value.startswith("down")
        sy = 1 if down else -1
        pts = [(0, 0), (0, sy * reach * .55)]
        r = reach * .45
        for n in range(1, steps // 2 + 1):
            a = math.pi / 2 * n / (steps // 2)
            pts.append((r * (1 - math.cos(a)), sy * (reach * .55 + r * math.sin(a))))
        if value.endswith("right"):
            pts.append((r + reach * .45, sy * (reach * .55 + r)))
    elif key == "shapes":
        r = reach * .5
        if value == "circle":
            pts = [(r * math.sin(2 * math.pi * n / steps), -r + r * math.cos(2 * math.pi * n / steps)) for n in range(steps + 1)]
            pts = [(x, y + r) for x, y in pts]
            pts = [(x, y - pts[0][1]) for x, y in pts]
        elif value == "heart":
            raw = []
            for n in range(steps + 1):
                a = 2 * math.pi * n / steps
                raw.append((16 * math.sin(a) ** 3, -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))))
            s = r / 16
            pts = [((x - raw[0][0]) * s, (y - raw[0][1]) * s) for x, y in raw]
        else:
            corners = {"square": 4, "triangle": 3, "diamond": 4, "hexagon": 6, "star": 10}[value]
            start = {"square": -math.pi * .75, "diamond": -math.pi / 2, "triangle": -math.pi / 2,
                     "hexagon": -math.pi / 2, "star": -math.pi / 2}[value]
            ring = []
            for n in range(corners + 1):
                a = start + 2 * math.pi * n / corners
                rr = r * (.45 if value == "star" and n % 2 else 1)
                ring.append((rr * math.cos(a), rr * math.sin(a)))
            pts = [(x - ring[0][0], y - ring[0][1]) for x, y in ring]
    elif key == "loop":
        if value == "loop":
            for n in range(steps + 1):
                a = 2 * math.pi * n / steps
                pts.append((reach * n / steps + reach * .25 * math.sin(a), -reach * .25 * (1 - math.cos(a))))
        elif value == "figure8":
            for n in range(steps + 1):
                a = 2 * math.pi * n / steps
                pts.append((reach * .4 * math.sin(a), reach * .25 * math.sin(2 * a)))
        elif value == "bounce":
            for n in range(steps + 1):
                x = n / steps
                pts.append((reach * 1.2 * x, -reach * .5 * abs(math.sin(3 * math.pi * x)) * (1 - x * .5)))
        else:
            for n in range(steps + 1):
                x = n / steps
                pts.append((reach * 1.2 * x, -reach * .25 * math.sin(2 * math.pi * x)))
    elif key == "custom":
        raw = anim.get("points") or [[0, 0], [.25, 0]]
        pts = [(float(x) * w, float(y) * h) for x, y in raw]
        pts = [(x - pts[0][0], y - pts[0][1]) for x, y in pts]
    return pts or [(0, 0)]


def path_offset(anim, paper, t):
    """Where the object stands along its path at plain time t (0..1)."""
    pts = path_points(anim, paper)
    if len(pts) < 2:
        return pts[0]
    total, lengths = _polyline(pts)
    if total <= 0:
        return pts[0]
    at = total * ease_in_out(t)
    for n in range(1, len(pts)):
        if lengths[n] >= at:
            span = lengths[n] - lengths[n - 1] or 1
            k = (at - lengths[n - 1]) / span
            a, b = pts[n - 1], pts[n]
            return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
    return pts[-1]


# PowerPoint presets of the other classes (ours as their nearest).
EMPHASIS_PRESETS = {"fill_color": "1", "font_color": "3", "grow_shrink": "6", "line_color": "7", "spin": "8",
                    "transparency": "9", "bold_flash": "10", "bold_reveal": "15", "brush_color": "16",
                    "underline": "18", "object_color": "19", "darken": "24", "desaturate": "25", "pulse": "26",
                    "color_pulse": "27", "lighten": "30", "teeter": "32", "wave": "34",
                    "shake": "32", "heartbeat": "26", "jello": "6", "glow": "27"}
EXIT_PRESETS = {"disappear": "1", "fly": "2", "blinds": "3", "box": "4", "checkerboard": "5", "shape": "6",
                "dissolve": "9", "fade": "10", "peek": "12", "random_bars": "14", "split": "16", "stretch": "17",
                "strips": "18", "wheel": "21", "wipe": "22", "basic_zoom": "23", "bounce": "26", "grow_turn": "31",
                "sink_down": "37", "rise": "42", "swivel": "45", "grow": "53", "collapse": "55",
                "glitch": "10", "neon": "10", "pop": "53", "drop": "26"}
PATH_PRESETS = {"line": "42", "arc": "37", "turn": "35", "shapes": "1", "loop": "40", "custom": "0"}
_EMPH_BY_PRESET = {v: k for k, v in EMPHASIS_PRESETS.items() if k not in ("shake", "heartbeat", "jello", "glow")}
_EXIT_BY_PRESET = {v: k for k, v in EXIT_PRESETS.items() if k not in ("glitch", "neon", "pop", "drop")}
_EXIT_BY_PRESET.update({"8": "shape", "13": "shape", "47": "rise"})
_PATH_BY_PRESET = {v: k for k, v in PATH_PRESETS.items()}


def exit_preset(anim):
    """(presetID, subtype, filter) for an exit: the entrance's own numbers and filters, played out."""
    key = anim.get("effect")
    probe = {"entry_effect": _EXIT_MIRROR.get(key, key)}
    side = option(anim)
    if side:
        probe["entry_direction"] = side
    if probe["entry_effect"] not in PRESETS:
        probe["entry_effect"] = "fade"
    preset, subtype, wipe = preset_of(probe)
    if wipe and "(" in wipe:
        name, inner = wipe[:-1].split("(", 1)
        flips = {"up": "down", "down": "up", "left": "right", "right": "left", "in": "out", "out": "in"}
        if name == "wipe":
            inner = flips.get(inner, inner)
        elif name in ("circle", "box", "diamond", "plus"):
            inner = flips.get(inner, inner)
        elif name == "barn":
            inner = ("out" if inner.startswith("in") else "in") + inner[2 if inner.startswith("in") else 3:]
        wipe = f"{name}({inner})"
    if key == "rise":
        return preset, subtype, wipe          # Float Up and Float Down are two presets
    return EXIT_PRESETS.get(key, preset), subtype, wipe


def anim_preset(anim):
    """(presetID, presetSubtype, filter or None) for any of our animations besides an entrance."""
    kind, key = anim.get("class"), anim.get("effect")
    if kind == "exit":
        return exit_preset(anim)
    choices = options_of(kind, key)
    value = option(anim)
    subtype = str(choices.index(value) + 1) if value in choices else "0"
    if kind == "emph":
        return EMPHASIS_PRESETS.get(key, "26"), subtype, None
    return PATH_PRESETS.get(key, "0"), subtype, None


def anim_from_preset(kind, preset, subtype, filters=(), path=None):
    """One of our animations for PowerPoint's emphasis, exit or motion path: the one whose preset,
    subtype and filter are these (ours as written by anim_preset), else the nearest."""
    filters = [f for f in filters if f]
    first = filters[0] if filters else None
    entries = EMPHASES if kind == "emph" else EXITS if kind == "exit" else PATHS
    best = None
    for key, _name, group in entries:
        if group == "ours":
            continue
        for value in (options_of(kind, key) or (None,)):
            anim = {"class": kind, "effect": key}
            if value:
                anim["direction"] = value
            p, sub, flt = anim_preset(anim)
            if p != preset:
                continue
            score = (sub == subtype) + (flt == first) * 2
            if best is None or score > best[0]:
                best = (score, anim)
    if kind == "path" and path and (best is None or best[1]["effect"] == "custom"):
        return {"class": "path", "effect": "custom", "points": path}
    if best is not None:
        anim = best[1]
        if anim.get("direction") == (options_of(kind, anim["effect"]) or (None,))[0]:
            anim.pop("direction", None)
        return anim
    fallback = {"emph": "pulse", "exit": "fade", "path": "custom"}[kind]
    anim = {"class": kind, "effect": fallback}
    if kind == "path":
        anim["points"] = path or [[0, 0], [.25, 0]]
    return anim
