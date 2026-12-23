"""The bar's own colours: white on the light theme, graphite on the dark one. (A colour of one's own for the
bar is no longer offered; one chosen before is ignored.)

A chosen colour is shown as chosen, on both themes. Names take black or white ink, whichever reads better on it.
The symbols and the logo always keep their own colours. On a chosen colour the logo stands on a fixed plate of
its own, and a symbol that would drown in the colour gets a soft round ground of a fixed tone behind it; nothing
gets an outline."""
import math
from functools import lru_cache

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QConicalGradient, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QGridLayout, QWidget

from app import design
from app.core import msg, set_caption

# The logo's sky blue, deepened (or thinned) until the symbols and names read well on it.
# A raised key of a bar: white (a little cooler at its foot) by day, graphite by night. The symbols and the
# logo keep their own colours on it.
DARK = dict(top="#1d1f24", foot="#121316", tab=("#24272d", "#1b1d22"), ink="#eceef2", over=QColor(255, 255, 255, 18),
            on=QColor(255, 255, 255, 32), light=False, symbols=None, mark=None, bell=None,
            lip="#0b0c0e", rim=QColor(255, 255, 255, 70))
LIGHT = dict(top="#ffffff", foot="#eef2f6", tab=("#ffffff", "#f2f5f8"), ink="#1c2128", over=QColor(20, 40, 70, 14),
             on=QColor(20, 40, 70, 26), light=True, symbols=None, mark=None, bell=None,
             lip="#d3dae3", rim=QColor(255, 255, 255, 255))
READY = (("Turquoise", "#14a3a8"), ("Red orange", "#ee5a32"), ("Orchid", "#b8459c"),
         ("Royal blue", "#3461d1"), ("Emerald", "#169c6b"), ("Crimson", "#c8324a"))


def luminance(colour):
    def part(value):
        return value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4
    colour = QColor(colour)
    return .2126 * part(colour.redF()) + .7152 * part(colour.greenF()) + .0722 * part(colour.blueF())


def contrast(one, other):
    a, b = sorted((luminance(one), luminance(other)))
    return (b + .05) / (a + .05)


def blend(one, other, share):
    one, other = QColor(one), QColor(other)
    return QColor(*(round(a + (b - a) * share) for a, b in zip(one.getRgb()[:3], other.getRgb()[:3])))


def lab(colour):
    """CIE Lab: distances in it follow what the eye sees."""
    r, g, b = (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in QColor(colour).getRgbF()[:3])
    x, y, z = (v ** (1 / 3) if v > .008856 else 7.787 * v + 16 / 116 for v in (
        (.4124 * r + .3576 * g + .1805 * b) / .9505, .2126 * r + .7152 * g + .0722 * b,
        (.0193 * r + .1192 * g + .9505 * b) / 1.089))
    return 116 * y - 16, 500 * (x - y), 200 * (y - z)


def stands_out(colour, ground):
    """By being lighter or darker, or by a clearly different hue."""
    by = contrast(colour, ground)
    return by >= 1.7 or by >= 1.1 and math.dist(lab(colour), lab(ground)) >= 48


@lru_cache(maxsize=64)
def made_from(name):
    top = QColor(name)
    light = luminance(top) > .4
    foot = blend(top, "#000000", .10 if luminance(top) > .18 else .30)      # dark ink must read on it too
    middle = blend(top, foot, .5)
    ink = max("#ffffff", "#10151a", key=lambda each: contrast(each, middle))
    white = ink == "#ffffff"
    from app.widgets.rail_icons import DARK as ON_DARK, LIGHT as ON_LIGHT
    symbols = dict(ON_LIGHT if light else ON_DARK, dots=ink)
    tint = QColor(ink)
    over, on = QColor(tint), QColor(tint)
    over.setAlpha(26)
    on.setAlpha(50)
    # The open tab stands on the page's own black or white, so it must part from it even in black or white.
    tab = [blend(top, "#ffffff", .14), blend(top, "#ffffff", .04)] if white else [blend(top, "#000000", .04), blend(top, "#000000", .12)]
    return dict(top=top.name(), foot=foot.name(), tab=tuple(c.name() for c in tab), ink=ink, over=over, on=on,
                light=light, symbols=symbols, mark=None, bell=None, middle=middle.name(),
                ground="#ffffff" if light else "#10151a")      # behind a symbol that would drown: the tone its colours are made for


@lru_cache(maxsize=512)
def drowns(kind, middle, light, colour=None):
    """Whether a symbol (or a colour) can hardly be told from the bar's middle: then it gets a ground of its own.
    A symbol drowns when most of what it paints does."""
    if colour is not None:
        return not plain(colour, middle)
    from PySide6.QtGui import QImage
    from app.widgets.rail_icons import paint_symbol
    image = QImage(24, 24, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    p = QPainter(image)
    paint_symbol(p, kind, 0, 0, light, size=24)
    p.end()
    seen = lost = 0
    for y in range(0, 24, 2):
        for x in range(0, 24, 2):
            pixel = image.pixelColor(x, y)
            if pixel.alpha() > 110:
                seen += 1
                lost += not plain(pixel.name(), middle)
    return seen > 0 and lost > seen * .3


def plain(colour, ground):
    """Clearly seen at a glance, not merely told apart: a symbol is small."""
    by = contrast(colour, ground)
    return by >= 2.0 or by >= 1.3 and math.dist(lab(colour), lab(ground)) >= 75


def chosen(widget):
    """Always None now: the bar follows the theme. A "bar_color" kept in old settings is ignored."""
    return None


_READY = {value.lower() for _name, value in READY}


def bar_colours(widget):
    from app.identity import look
    trial = look(bool(getattr(widget.window(), "_theme_is_light", False)))
    if trial:
        # A trial identity: a flat sheet with one hairline, nothing lit, no shade.
        ink, rule = QColor(trial["ink"]), QColor(trial["rule"])
        hover = QColor(ink)
        hover.setAlpha(14)
        return dict(top=trial["bar"], foot=trial["bar"], tab=(trial["bar"], trial["bar"]), ink=trial["ink"], over=hover,
                    on=hover, light=trial["light"], symbols=None, mark=None, bell=None, lip=trial["bar"], rim=rule,
                    identity=trial)
    name = chosen(widget)
    return made_from(name) if name else original(widget)


def glow(widget, alpha=255):
    """The bar's colour as a thin light on the pages: lightened (or deepened) until it reads on the page's
    ground of either theme, keeping its hue. For the editor's edges, marks and its one main button."""
    light = getattr(widget.window(), "_theme_is_light", False)
    ground = QColor("#eef0f2" if light else "#060607")
    colours = bar_colours(widget)
    if colours.get("identity"):
        colour = QColor(colours["identity"]["accent"])
        colour.setAlpha(alpha)
        return colour
    colour = QColor(colours["top"])
    if not chosen(widget):
        colour = QColor("#2d8fc4" if light else "#56c8fa")      # the logo's sky blue
    toward = QColor("#101418" if light else "#ffffff")
    for step in range(12):
        if contrast(colour, ground) >= (3.2 if light else 4.0):
            break
        colour = blend(colour, toward, .12)
    colour.setAlpha(alpha)
    return colour


def original(widget):
    return LIGHT if getattr(widget.window(), "_theme_is_light", False) else DARK


class Swatch(QAbstractButton):
    SIDE = 34

    def __init__(self, name, colour, parent):
        super().__init__(parent)
        self.colour = colour                    # None: the original one; "": the person's own
        set_caption(self, "setToolTip", msg(name))
        set_caption(self, "setAccessibleName", msg(name))
        self.setCheckable(True)
        self.setFixedSize(self.SIDE, self.SIDE)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def nextCheckState(self):
        pass                                    # the picker says which one is chosen

    def paintEvent(self, _event):
        c, p = design.tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect())
        dot = box.adjusted(5, 5, -5, -5) if not (self.underMouse() or self.isDown()) else box.adjusted(4, 4, -4, -4)
        own = self.parentWidget().own
        if self.colour == "" and not own:
            fill = QConicalGradient(dot.center(), 90)
            for at, hue in ((0, 0), (.17, 60), (.33, 120), (.5, 180), (.67, 240), (.83, 300), (1, 359)):
                fill.setColorAt(at, QColor.fromHsv(hue, 190, 235))
        else:
            fill = QColor(own if self.colour == "" else self.colour or original(self)["top"])
        p.setBrush(fill)
        p.setPen(QPen(QColor(128, 134, 144, 130), 1))
        p.drawEllipse(dot)
        if self.colour == "":
            ink = "#ffffff" if not own else max("#ffffff", "#10151a", key=lambda each: contrast(each, own))
            p.setPen(QPen(QColor(ink), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            m = dot.center()
            p.drawLine(m.x() - 4.5, m.y(), m.x() + 4.5, m.y())
            p.drawLine(m.x(), m.y() - 4.5, m.x(), m.y() + 4.5)
        if self.isChecked() or self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(c["ink"] if self.isChecked() else c["mark"]), 2))
            p.drawEllipse(box.adjusted(1.5, 1.5, -1.5, -1.5))
        p.end()


class BarColourPicker(QWidget):
    """The original colour, the ready ones and the way back: no colour of one's own."""
    picked = Signal(object)                     # "#rrggbb", or None for the original colour
    ownWanted = Signal()

    def __init__(self, colour=None, parent=None):
        super().__init__(parent)
        self.own = ""
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        self.swatches = [Swatch(name, value, self) for name, value in
                         (("Original color", None), *READY)]
        for index, swatch in enumerate(self.swatches):
            grid.addWidget(swatch, index // 4, index % 4)
            swatch.clicked.connect(lambda checked=False, s=swatch: self.press(s))
        self.back = design.WorkButton("plain", self)
        set_caption(self.back, "setText", msg("Back to the original color"))
        self.back.clicked.connect(lambda: self.picked.emit(None))
        grid.addWidget(self.back, (len(self.swatches) + 3) // 4, 0, 1, 4, Qt.AlignmentFlag.AlignLeft)
        self.show_colour(colour)

    def press(self, swatch):
        if swatch.colour == "":
            self.ownWanted.emit()
        else:
            self.picked.emit(swatch.colour)

    def show_colour(self, colour):
        ready = [s.colour for s in self.swatches if s.colour]
        self.own = ""
        colour = colour if colour in ready else None        # an old colour of one's own: the original
        for swatch in self.swatches:
            swatch.setChecked(swatch.colour == colour)
            swatch.update()
