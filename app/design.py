"""The "Atölye" rule every page follows: the greys, corners, sizes and faces, and the button made of them.

Compact, everything at hand, nothing decorated. Three greys that can be told apart (page, panel, field),
corners that are nearly square, and purple only on the one main button of a screen. Areas part by their
grey, never by a drawn line, and a picture has no frame."""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy

DARK = dict(light=False, page="#141517", panel="#1d1f22", field="#2a2d31", field_over="#34373c", hover="#232528",
            press="#2c2f33", ink="#eceef0", muted="#979ca4",
            accent="#ff5a2e", accent_over="#ff7047", mark="#ff5a2e", rule="#33363b")
LIGHT = dict(light=True, page="#ffffff", panel="#f4f5f6", field="#e9ebee", field_over="#dfe2e6", hover="#f2f3f5",
             press="#e6e8eb", ink="#111214", muted="#5d636b",
             accent="#ea3d14", accent_over="#d23510", mark="#ea3d14", rule="#dfe2e6")

PATTERN_DARK, PATTERN_LIGHT = QColor(160, 166, 176, 30), QColor(44, 54, 84, 20)     # the lines behind empty pages

CORNER = 3                                       # controls, rows, covers
BAR, CONTROL = 56, 30                            # heights: a page's top line, a button
EDGE, GAP, SIDE = 16, 8, 264                     # a page's margin, between neighbours, the panel on the right
TITLE, NAME, TEXT, SMALL, NOTE = 20, 15, 14, 13, 12   # a page, a subject, a line, details, small headings

MEDIUM = '"Segoe UI Variable","Segoe UI"'        # for style sheets: text that is neither bold nor thin
# A thin scroll bar with no arrows; its grey reads on both themes.
SCROLL = """QScrollBar:vertical {background:transparent;border:0;width:10px;margin:0;}
QScrollBar::handle:vertical {background:rgba(134,140,150,110);border:0;border-radius:3px;min-height:36px;margin:2px 2px;}
QScrollBar::handle:vertical:hover {background:rgba(134,140,150,190);}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;border:0;background:transparent;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;}"""


def tokens(widget):
    """The colours for the window's theme (with a trial identity's one colour, when one is chosen)."""
    light = bool(getattr(widget.window(), "_theme_is_light", False))
    from app.identity import look
    trial = look(light)
    if trial:
        made = dict(LIGHT if light else DARK)
        made.update(accent=trial["accent"], accent_over=trial["accent"], mark=trial["accent"], page=trial["paper"])
        return made
    return LIGHT if light else DARK


def face(size, strong=False, display=False):
    """Windows 11's variable face at the weight asked for; Windows 10 falls back to the older ones.

    The weight is set on the face's own axis: asking for its "Semibold" by name comes out thin.
    Figures share one width."""
    if QFontDatabase.hasFamily("Segoe UI Variable"):
        font = QFont("Segoe UI Variable")
        font.setVariableAxis(QFont.Tag("wght"), (680 if display else 640) if strong else 500)
        font.setVariableAxis(QFont.Tag("opsz"), max(8, min(36, size)))
    else:
        font = QFont("Segoe UI Semibold" if strong else "Segoe UI")
    font.setPixelSize(size)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    font.setFeature(QFont.Tag("tnum"), 1)
    return font


def dress(widget):
    """The same drawing for the texts inside a strip of the interface that style sheets set. One that names MEDIUM
    gets the fuller weight; the other faces ignore it.

    Never the whole application: slides are drawn with its font underneath, and must not depend on it."""
    font = widget.font()
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    font.setVariableAxis(QFont.Tag("wght"), 500)
    font.setVariableAxis(QFont.Tag("opsz"), SMALL)
    widget.setFont(font)


class WorkButton(QAbstractButton):
    """A button of the rule: the field's grey, purple for the page's main one, or bare words."""

    def __init__(self, kind="plain", parent=None):
        super().__init__(parent)
        self.kind = kind                       # "main", "plain" or "bare"
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFixedHeight(CONTROL)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        words = QFontMetricsF(face(SMALL, True)).horizontalAdvance(self.text())
        return QSize(round(words) + (14 if self.kind == "bare" else 24), CONTROL)

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        over, box = self.underMouse() or self.isDown(), QRectF(self.rect())
        from app.identity import look
        trial = look(c["light"])
        corner = trial["radius"] if trial else box.height() / 2 if getattr(self, "pill", False) else CORNER
        fill = {"main": c["accent_over" if over else "accent"], "plain": c["field_over" if over else "field"],
                "bare": c["hover"] if over else None}[self.kind]
        if fill:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(fill))
            p.drawRoundedRect(box, corner, corner)
        if self.hasFocus():
            p.setPen(QPen(QColor(c["mark"]), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), corner, corner)
        p.setFont(face(SMALL, True))
        p.setPen(QColor("#ffffff" if self.kind == "main" else c["muted"] if self.kind == "bare" and not over else c["ink"]))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, self.text())
        p.end()


# ----- the surfaces of the bar, the tabs and the home page: one family -----------------------------------------
ROUND = 18                                       # the bar's corners, a card on the page
COVER = 12                                       # a slide's picture shown as a card of its own
STIFF, DAMP, FIRM = 520.0, 9.5, 24.0             # the spring things swell on: ~3.6 swings a second, gone in ~0.6 s
ENTER_MS, STAGGER_MS = 420, 45                   # a part coming in as a page opens, and the wait before the next


def shade(colour, other, share):
    """`colour` moved `share` of the way to `other`."""
    one, two = QColor(colour), QColor(other)
    return QColor(*(round(a + (b - a) * share) for a, b in zip(one.getRgb()[:3], two.getRgb()[:3])))


def wash(widget):
    """The page's ground: its grey, turning faintly towards the bar's colour as it nears the bar. In the dark
    theme it stays near black, only a breath of the bar's colour at its foot."""
    from app.widgets.bar_colour import bar_colours
    page, bar = tokens(widget)["page"], bar_colours(widget)["top"]
    light = tokens(widget)["light"]
    from app.identity import look
    if look(light):
        return QColor(page), QColor(page)          # Shine Up's look: the page is one plain white (or charcoal)
    return shade(page, bar, .10 if light else .02), shade(page, bar, .55 if light else .12)


def paint_shadow(p, box, corner, lift=0.0, light=False):
    """A soft shadow under a card that floats: wider and fainter the higher it is lifted (0 resting, 1 lifted).
    A trial identity has no shadows: a resting card gets a hairline instead, a lifted one a firmer line."""
    from app.identity import look
    trial = look(bool(light))
    if trial:
        p.save()
        p.setPen(QPen(QColor(trial["ink"] if lift > .3 else trial["rule"]), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(box).adjusted(-.5, -.5, .5, .5), corner, corner)
        p.restore()
        return
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    steps, reach, drop = 7, 7 + 5 * lift, 3 + 4 * lift
    strength = (.10 if light else .34) * (1 + .4 * lift)
    for step in range(steps, 0, -1):
        grow = reach * step / steps
        tone = QColor(10, 20, 35) if light else QColor(0, 0, 0)
        tone.setAlphaF(strength * (1 - step / (steps + 1)) / steps * 2.2)
        p.setBrush(tone)
        p.drawRoundedRect(box.adjusted(-grow, -grow + drop, grow, grow + drop), corner + grow, corner + grow)
    p.restore()
