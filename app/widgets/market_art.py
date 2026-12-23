"""The pictures of the features in the market, painted at whatever size they are shown."""
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient

from app.themes import TEMPLATE_PHOTOS, THEMES

BACKS = {"cloud": ("#7cc4ff", "#3f6fe8", "#b63312"), "share": ("#5fe3b4", "#129a8c", "#0b4a63"),
         "polls": ("#ffae9a", "#ea532e", "#a92f11"), "themes": ("#ffd071", "#f5793a", "#b42b52")}


@lru_cache(maxsize=4)
def _photo(name):
    return QPixmap(str(TEMPLATE_PHOTOS / name))


def _font(pixels, weight=QFont.Weight.Bold):
    font = QFont("Segoe UI")
    font.setPixelSize(pixels)
    font.setWeight(weight)
    return font


def _block(painter, rect, radius, fill):
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(fill)
    painter.drawRoundedRect(rect, radius, radius)


def _shadow(painter, rect, radius, strength=15):
    for grow in range(16, 0, -3):
        _block(painter, rect.adjusted(-grow, -grow + 12, grow, grow + 12), radius + grow, QColor(10, 12, 16, strength))


def _slide(painter, x, y, width, turn, photo=None, colours=None):
    """A small slide, `width` wide, its middle at x, y: a photo, or a theme's own colours."""
    painter.save()
    painter.translate(x, y)
    painter.rotate(turn)
    rect = QRectF(-width / 2, -width * 9 / 32, width, width * 9 / 16)
    _shadow(painter, rect, 14)
    shape = QPainterPath()
    shape.addRoundedRect(rect, 14, 14)
    painter.setClipPath(shape)
    ink, soft = QColor("#ffffff"), QColor(255, 255, 255, 170)
    if photo:
        picture = _photo(photo)
        tall = picture.width() * 9 / 16
        painter.drawPixmap(rect, picture, QRectF(0, (picture.height() - tall) * .45, picture.width(), tall))
        shade = QLinearGradient(0, rect.top(), 0, rect.bottom())
        shade.setColorAt(.3, QColor(0, 0, 0, 0))
        shade.setColorAt(1, QColor(0, 0, 0, 170))
        painter.fillRect(rect, shade)
    else:
        painter.fillRect(rect, QColor(colours["background"]))
        ink, soft = QColor(colours["title"]), QColor(colours["body"])
        _block(painter, QRectF(rect.left() + width * .08, rect.bottom() - width * .27, width * .12, width * .022),
               width * .011, QColor(colours["accent"]))
    _block(painter, QRectF(rect.left() + width * .08, rect.bottom() - width * .2, width * .5, width * .055), width * .02, ink)
    _block(painter, QRectF(rect.left() + width * .08, rect.bottom() - width * .115, width * .34, width * .032), width * .015, soft)
    painter.restore()


def _cloud(painter):
    _slide(painter, 118, 118, 170, -10, "alpine-peak.jpg")
    _slide(painter, 284, 92, 170, 9, "galaxies.jpg")
    cloud = QPainterPath()
    cloud.setFillRule(Qt.FillRule.WindingFill)
    cloud.addRoundedRect(QRectF(62, 290, 276, 100), 50, 50)
    for x, y, r in ((146, 284, 58), (222, 254, 78), (286, 312, 48)):
        cloud.addEllipse(QPointF(x, y), r, r)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(15, 15, 90, 60))
    painter.drawPath(cloud.simplified().translated(0, 16))
    white = QLinearGradient(0, 180, 0, 400)
    white.setColorAt(0, QColor("#ffffff"))
    white.setColorAt(1, QColor("#cfe2ff"))
    painter.setBrush(white)
    painter.drawPath(cloud.simplified())
    arrow = QPen(QColor("#3f6fe8"), 20, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(arrow)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawLine(QPointF(205, 350), QPointF(205, 266))
    head = QPainterPath(QPointF(170, 298))
    head.lineTo(205, 262)
    head.lineTo(240, 298)
    painter.drawPath(head)


def _share(painter):
    _slide(painter, 200, 138, 258, -5, "skyline.jpg")
    painter.save()
    painter.translate(200, 318)
    painter.rotate(5)
    ticket = QRectF(-148, -66, 296, 132)
    _shadow(painter, ticket, 24)
    shape = QPainterPath()
    shape.addRoundedRect(ticket, 24, 24)
    bites = QPainterPath()
    for x in (ticket.left(), ticket.right()):
        bites.addEllipse(QPointF(x, 0), 17, 17)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#ffffff"))
    painter.drawPath(shape.subtracted(bites))
    painter.setFont(_font(60))
    painter.setPen(QColor("#0b5d63"))
    painter.drawText(ticket.adjusted(0, -4, 0, 0), Qt.AlignmentFlag.AlignCenter, "7K4Q9")
    painter.restore()


def _polls(painter):
    card = QRectF(46, 70, 308, 300)
    _shadow(painter, card, 28)
    _block(painter, card, 28, QColor("#ffffff"))
    _block(painter, QRectF(74, 100, 190, 18), 9, QColor("#313437"))
    _block(painter, QRectF(74, 130, 120, 12), 6, QColor("#f7bdaf"))
    for number, (height, top, low) in enumerate(((84, "#ffc24d", "#ff8a3c"), (164, "#ff957a", "#e94b24"),
                                                 (118, "#7ea2ff", "#4a5cf0"), (56, "#5fe0c0", "#15a88c"))):
        bar = QRectF(76 + number * 64, 342 - height, 50, height)
        fill = QLinearGradient(0, bar.top(), 0, bar.bottom())
        fill.setColorAt(0, QColor(top))
        fill.setColorAt(1, QColor(low))
        _block(painter, bar, 12, fill)
    badge = QPointF(112, 366)
    _shadow(painter, QRectF(badge.x() - 46, badge.y() - 46, 92, 92), 46, 11)
    _block(painter, QRectF(badge.x() - 46, badge.y() - 46, 92, 92), 46, QColor("#313437"))
    painter.setPen(QPen(QColor("#ffffff"), 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawLine(QPointF(112, 342), QPointF(112, 372))
    head = QPainterPath(QPointF(98, 360))
    head.lineTo(112, 374)
    head.lineTo(126, 360)
    painter.drawPath(head)
    painter.drawLine(QPointF(94, 389), QPointF(130, 389))


def _themes(painter):
    for number, name in enumerate(("sunrise", "forest", "ocean", "paper")):
        _slide(painter, 176 + number * 16, 92 + number * 84, 248, -8 + number * 5, colours=THEMES[name])


PAINTERS = {"cloud": _cloud, "share": _share, "polls": _polls, "themes": _themes}


def feature_picture(kind, width, height):
    """The picture of a feature: its scene (400 x 440) in the middle of a soft, deep colour."""
    image = QPixmap(width, height)
    painter = QPainter(image)
    painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    light, middle, deep = (QColor(c) for c in BACKS[kind])
    back = QLinearGradient(0, 0, width * .6, height)
    for place, colour in ((0, light), (.55, middle), (1, deep)):
        back.setColorAt(place, colour)
    painter.fillRect(image.rect(), back)
    glow = QRadialGradient(width * .5, height * .42, max(width, height) * .55)
    glow.setColorAt(0, QColor(255, 255, 255, 70))
    glow.setColorAt(1, QColor(255, 255, 255, 0))
    painter.fillRect(image.rect(), glow)
    scale = min(width / 400, height / 470)
    painter.translate((width - 400 * scale) / 2, (height - 440 * scale) / 2)
    painter.scale(scale, scale)
    PAINTERS[kind](painter)
    painter.end()
    return image
