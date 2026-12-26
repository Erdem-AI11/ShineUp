"""The navigation bar's symbols: one soft duotone language, each in colours of its own.

Drawn on a 24-unit grid shown at 24 pixels, straight onto the screen, so they stay sharp on every monitor."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF

VIOLET, SKY = ("#ff7a52", "#ea3d14"), ("#8fe6ff", "#35b6ff")       # each from its top left to its bottom right
DARK = dict(violet=VIOLET, sky=SKY, white="#ffffff", red="#ff3347", pink="#ff5c9a", pink_soft="#ffd0e1",
            mint="#34d3a6", mint_soft="#a5f3dc", mint_deep="#0c4a3a", amber="#ffb02e", amber_soft="#ffe0a3",
            folder="#ffd27a", dots="#eaf5fa", gold=("#ffe9a6", "#f5a524"))
LIGHT = dict(violet=("#ff6a3d", "#d23510"), sky=("#5fd0ff", "#1597ea"), white="#ffffff", red="#e8203a", pink="#f0347c",
             pink_soft="#8f0f43", mint="#14b588", mint_soft="#0b8a66", mint_deep="#d8fff3", amber="#f59b0b",
             amber_soft="#a86500", folder="#ffd27a", dots="#12303d", gold=("#f6c443", "#d4820a"))


def _blend(colors, box):
    fill = QLinearGradient(box.topLeft(), box.bottomRight())
    fill.setColorAt(0, QColor(colors[0]))
    fill.setColorAt(1, QColor(colors[1]))
    return fill


def _pen(color, width=None):
    """A round-ended pen in one colour or in a blend."""
    width = LINE if width is None else width
    if _mono[0] is not None:
        color = QColor(_mono[0])            # one line colour for every symbol
    return QPen(QBrush(QColor(color) if isinstance(color, str) else color), width, Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)


# One language for every symbol of the bar: a soft duotone. The shape is filled with a light wash of its own
# colour and drawn round in that colour at one weight; its details are in the full colour.
LINE = 1.9          # the one weight of every line
WASH = .26          # how strong the wash inside a shape is


_night = [False]    # set while a symbol is drawn for the dark bar
_mono = [None]      # one ink colour: every symbol as a single line, no wash (the trial identities)


def _tint(colour, alpha=WASH):
    """A colour, or the first of a pair, as a see-through wash. On the dark bar a plain wash of a colour
    sinks into a muddy dark; there it is lifted towards white and laid a little thicker."""
    if _mono[0] is not None:
        return QColor(0, 0, 0, 0)
    tint = QColor(colour if isinstance(colour, str) else colour[0])
    if _night[0]:
        lift = .56
        tint = QColor.fromRgbF(tint.redF() + (1 - tint.redF()) * lift, tint.greenF() + (1 - tint.greenF()) * lift,
                               tint.blueF() + (1 - tint.blueF()) * lift)
        alpha = min(1.0, alpha * 1.6)
    tint.setAlphaF(alpha)
    return tint


def _ink(colour, box=QRectF(3, 3, 18, 18)):
    if _mono[0] is not None:
        return QColor(_mono[0])
    return QColor(colour) if isinstance(colour, str) else _blend(colour, box)


def _duo(p, path, colour, wash=WASH):
    """A shape: washed inside, drawn round."""
    p.setBrush(_tint(colour, wash))
    p.setPen(_pen(_ink(colour)))
    p.drawPath(path)


def _solid(p, path, colour):
    if _mono[0] is not None:
        # In one line, a solid detail is drawn round, so nothing sits on it unseen.
        p.setPen(_pen(_ink(colour), LINE * .8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        return
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(_ink(colour))
    p.drawPath(path)


def _rounded(x, y, w, h, r):
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, w, h), r, r)
    return path


def _polygon(points):
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(*point) for point in points]))
    path.closeSubpath()
    return path


def _home(p, c, _light):
    house = QPainterPath(QPointF(4, 10.6))
    house.lineTo(10.7, 4.6)
    house.quadTo(12, 3.5, 13.3, 4.6)
    house.lineTo(20, 10.6)
    house.lineTo(20, 18.4)
    house.quadTo(20, 20.6, 17.8, 20.6)
    house.lineTo(6.2, 20.6)
    house.quadTo(4, 20.6, 4, 18.4)
    house.closeSubpath()
    _duo(p, house, c["violet"])
    _solid(p, _rounded(9.9, 13.6, 4.2, 7, 1.6), c["violet"])


def _presentations(p, c, _light):
    for x, y, name, full in ((3.6, 3.6, "violet", True), (13.2, 3.6, "sky", False),
                             (3.6, 13.2, "sky", False), (13.2, 13.2, "violet", True)):
        tile = _rounded(x, y, 7.2, 7.2, 2.4)
        if full:
            _solid(p, tile, c[name])
        else:
            _duo(p, tile, c[name])


def _launch(p, c, _light):
    _duo(p, _rounded(3, 4, 18, 13, 3), c["violet"])
    p.setPen(_pen(_ink(c["violet"])))
    p.drawLine(QPointF(8.5, 20.6), QPointF(15.5, 20.6))
    play = QPainterPath(QPointF(10.2, 8))
    play.lineTo(14.8, 10.5)
    play.lineTo(10.2, 13)
    play.closeSubpath()
    p.setPen(_pen(c["red"], 1.4))
    p.setBrush(QColor(_mono[0] or c["red"]))
    p.drawPath(play)


def _market(p, c, _light):
    bag = QPainterPath(QPointF(6.4, 8.4))
    bag.lineTo(17.6, 8.4)
    bag.quadTo(18.9, 8.4, 19, 9.7)
    bag.lineTo(19.8, 18.6)
    bag.quadTo(20, 20.6, 18, 20.6)
    bag.lineTo(6, 20.6)
    bag.quadTo(4, 20.6, 4.2, 18.6)
    bag.lineTo(5, 9.7)
    bag.quadTo(5.1, 8.4, 6.4, 8.4)
    _duo(p, bag, c["pink"])
    handle = QPainterPath(QPointF(9, 11.4))
    handle.lineTo(9, 7.2)
    handle.cubicTo(9, 3, 15, 3, 15, 7.2)
    handle.lineTo(15, 11.4)
    p.setPen(_pen(c["pink"]))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(handle)


# Shine Up Pro's cut stone on a 64-unit grid: each facet's corners and how much light falls on it.
STONE = ((((21, 5), (43, 5), (38, 19), (26, 19)), .45), (((43, 5), (54, 16), (41, 22), (38, 19)), .6),
         (((54, 16), (54, 48), (41, 42), (41, 22)), .3), (((54, 48), (43, 59), (38, 45), (41, 42)), .15),
         (((43, 59), (21, 59), (26, 45), (38, 45)), 0), (((21, 59), (10, 48), (23, 42), (26, 45)), 0),
         (((10, 48), (10, 16), (23, 22), (23, 42)), .15), (((10, 16), (21, 5), (26, 19), (23, 22)), .3),
         (((26, 19), (38, 19), (41, 22), (41, 42), (38, 45), (26, 45), (23, 42), (23, 22)), .72))


def _pro(p, _c, light):
    """Shine Up Pro: a cut stone. In the brand's orange its facets go towards white; in the bar's one ink
    towards the bar."""
    full = QColor(_mono[0] or ("#ea3d14" if light else "#ff5a2e"))
    other = QColor("#ffffff" if light or full.hslSaturationF() > .3 else "#1d1f22")
    p.save()
    p.scale(24 / 64, 24 / 64)
    whole = ((21, 5), (43, 5), (54, 16), (54, 48), (43, 59), (21, 59), (10, 48), (10, 16))
    for corners, lit in ((whole, .3), *STONE):          # the whole stone lies under the facets: no seams between them
        colour = QColor.fromRgbF(*(x + (y - x) * lit for x, y in zip(full.getRgbF()[:3], other.getRgbF()[:3])))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour)
        p.drawPolygon(QPolygonF([QPointF(*corner) for corner in corners]))
    p.restore()


def _bin(p, c, _light):
    body = QPainterPath(QPointF(6.2, 8.6))
    body.lineTo(17.8, 8.6)
    body.lineTo(17, 18.8)
    body.quadTo(16.8, 20.6, 15, 20.6)
    body.lineTo(9, 20.6)
    body.quadTo(7.2, 20.6, 7, 18.8)
    body.closeSubpath()
    _duo(p, body, c["mint"])
    p.setPen(_pen(c["mint"]))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawLine(QPointF(4.4, 6), QPointF(19.6, 6))
    p.drawPolyline(QPolygonF([QPointF(9.6, 6), QPointF(9.6, 4.4), QPointF(14.4, 4.4), QPointF(14.4, 6)]))
    for x in (10.4, 13.6):
        p.drawLine(QPointF(x, 11.6), QPointF(x, 17.4))


def _settings(p, c, _light):
    points = []
    for tooth in range(8):
        for angle, radius in ((-16, 6.8), (-9, 8.9), (9, 8.9), (16, 6.8)):
            turn = math.radians(tooth * 45 + angle + 22.5)
            points.append(QPointF(12 + radius * math.cos(turn), 12 + radius * math.sin(turn)))
    gear = QPainterPath()
    gear.addPolygon(QPolygonF(points))
    gear.closeSubpath()
    _duo(p, gear, c["amber"])
    hole = QPainterPath()
    hole.addEllipse(QPointF(12, 12), 2.9, 2.9)
    _solid(p, hole, c["amber"])


def _help(p, c, _light):
    ring = QPainterPath()
    ring.addEllipse(QPointF(12, 12), 8.6, 8.6)
    _duo(p, ring, c["sky"])
    p.setPen(_pen(_ink(c["sky"]), 2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    hook = QPainterPath(QPointF(9.5, 9.8))
    hook.cubicTo(9.6, 6.8, 14.5, 6.9, 14.4, 9.9)
    hook.cubicTo(14.3, 11.6, 12, 11.7, 12, 13.6)
    p.drawPath(hook)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(_ink(c["sky"]))
    p.drawEllipse(QPointF(12, 16.7), 1.25, 1.25)


def _project(p, c, _light):
    """A folder: its back with the tab, the front leaning on it."""
    back = QPainterPath(QPointF(3.6, 7))
    back.quadTo(3.6, 5, 5.6, 5)
    back.lineTo(9.2, 5)
    back.lineTo(11.4, 7.4)
    back.lineTo(18.4, 7.4)
    back.quadTo(20.4, 7.4, 20.4, 9.4)
    back.lineTo(20.4, 18.6)
    back.quadTo(20.4, 20.6, 18.4, 20.6)
    back.lineTo(5.6, 20.6)
    back.quadTo(3.6, 20.6, 3.6, 18.6)
    back.closeSubpath()
    _duo(p, back, c["amber"])
    p.setPen(_pen(c["amber"]))
    p.drawLine(QPointF(3.8, 11), QPointF(20.2, 11))


def _more(p, c, _light):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(_mono[0] or c["dots"]))
    for x in (5.5, 12, 18.5):
        p.drawEllipse(QPointF(x, 12), 2, 2)


def _bell(p, c, _light, clapper=0.0):
    body = QPainterPath(QPointF(4.2, 17.2))
    body.cubicTo(5.8, 15.6, 6, 13.8, 6, 10.8)
    body.cubicTo(6, 7, 8.6, 4.6, 12, 4.6)
    body.cubicTo(15.4, 4.6, 18, 7, 18, 10.8)
    body.cubicTo(18, 13.8, 18.2, 15.6, 19.8, 17.2)
    body.lineTo(4.2, 17.2)
    _duo(p, body, c["amber"])
    p.setPen(_pen(c["amber"]))
    p.drawLine(QPointF(12, 2.8), QPointF(12, 4.4))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(_mono[0] or c["amber"]))
    p.drawEllipse(QPointF(12 - clapper, 20), 2.3, 1.9)


def _person(p, c, _light):
    disc = QPainterPath()
    disc.addEllipse(QPointF(12, 12), 8.8, 8.8)
    p.setBrush(_tint(c["sky"]))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawPath(disc)
    p.save()
    p.setClipPath(disc)
    head = QPainterPath()
    head.addEllipse(QPointF(12, 10), 3.3, 3.3)
    shoulders = QPainterPath(QPointF(5.4, 20.6))
    shoulders.cubicTo(6.4, 15.6, 17.6, 15.6, 18.6, 20.6)
    shoulders.closeSubpath()
    _solid(p, head, c["sky"])
    _solid(p, shoulders, c["sky"])
    p.restore()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(_pen(_ink(c["sky"])))
    p.drawPath(disc)


SYMBOLS = {"bell": _bell, "person": _person, "help": _help, "project": _project, "more": _more, "home": _home, "presentations": _presentations, "launch": _launch, "market": _market, "pro": _pro, "bin": _bin, "settings": _settings}


SIZE = 26           # shown a little larger than the 24-unit grid it is drawn on


def paint_symbol(p, kind, x, y, light, colours=None, size=SIZE, mono=None, **extra):
    """One symbol with its top left corner at (x, y), `size` pixels square, in the colours for the theme or in
    the given ones. mono: one ink for all of it; "" for its own colours even where the bar has one ink."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(x, y)
    p.scale(size / 24, size / 24)
    _night[0] = not light
    if mono is None:
        from app.identity import look
        trial = look(bool(light))
        mono = trial["ink"] if trial else None       # a trial identity draws every symbol in one line
    _mono[0] = mono
    try:
        SYMBOLS[kind](p, colours or (LIGHT if light else DARK), light, **extra)
    finally:
        _mono[0] = None
    p.restore()
