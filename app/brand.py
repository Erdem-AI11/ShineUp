"""Shine Up's mark: two drops, each the other turned half round, with an S in the gap between them.

Drawn from two circles and straight lines instead of a picture, so it is sharp at every size. Flat
colours only. `installer/make_icons.py` writes the icon files from the same shapes."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap, QTransform

VIOLET, SKY = "#ea3d14", "#f6a28a"      # the one colour: the front drop in it, the other a lighter step
COLOURS = (VIOLET, SKY)
GOLD = ("#f2b035", "#ffd67a")      # what belongs to Shine Up Pro
WIDTH, HEIGHT = 94.0, 72.0         # the mark's own grid; its edges touch all four sides
CENTRE, RADIUS, TIP = (23.5, 21.5), 21.5, (94.0, 0.0)


def mark_pieces():
    """The upper drop and the lower one."""
    (x, y), (tip_x, tip_y) = CENTRE, TIP
    toward = math.atan2(tip_y - y, tip_x - x)
    spread = math.acos(RADIUS / math.dist(CENTRE, TIP))
    start = toward + spread                       # where the long edge leaves the circle
    path = QPainterPath(QPointF(*TIP))
    path.lineTo(x + RADIUS * math.cos(start), y + RADIUS * math.sin(start))
    path.arcTo(QRectF(x - RADIUS, y - RADIUS, RADIUS * 2, RADIUS * 2), -math.degrees(start),
               -(360 - math.degrees(2 * spread)))
    path.closeSubpath()
    return path, QTransform(-1, 0, 0, -1, WIDTH, HEIGHT).map(path)


def paint_mark(painter, rect, colours=COLOURS):
    """The mark in the middle of `rect`, as large as fits."""
    rect = QRectF(rect)
    scale = min(rect.width() / WIDTH, rect.height() / HEIGHT)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(rect.center() - QPointF(WIDTH, HEIGHT) * (scale / 2))
    painter.scale(scale, scale)
    for piece, colour in zip(mark_pieces(), colours):
        painter.fillPath(piece, QColor(colour))
    painter.restore()


def gold_logo(height, ratio=1.0):
    """The mark in gold, cut to its edges: it stands on what belongs to Shine Up Pro."""
    ratio = max(1.0, float(ratio or 1.0))
    width = height * WIDTH / HEIGHT
    pixmap = QPixmap(math.ceil(width * ratio), math.ceil(height * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    paint_mark(painter, QRectF(0, 0, width, height), GOLD)
    painter.end()
    return pixmap


def brand_icon():
    """The mark as an icon, drawn anew for each size Windows asks for."""
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        paint_mark(painter, QRectF(0, 0, size, size))
        painter.end()
        icon.addPixmap(pixmap)
    return icon
