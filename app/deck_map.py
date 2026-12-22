"""The map transition: every slide of the deck laid out on one wide sheet. The camera rises off the slide
it shows, glides over the sheet and settles on the next one.

The sheet needs nothing stored in the presentation: slides sit in rows of three, the second row running
back the other way, so slides that follow each other always sit side by side."""
import math
from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImageReader, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient

COLUMNS = 3
GAP = .18            # room between slides, a share of a slide's width
THUMB = 640          # how wide the far slides are kept: never more than a third of the screen at the top
SHEET = QColor("#11161d")
ROUTE = QColor("#38c6ff")


def map_cell(index, count, columns=COLUMNS):
    """The column and row of a slide on the sheet."""
    columns = max(1, min(columns, count))
    row, column = divmod(index, columns)
    if row % 2:
        column = columns - 1 - column
    return column, row


def flight_time(count, src, dst):
    """Longer for slides far apart, never slow enough to wait for."""
    (c0, r0), (c1, r1) = map_cell(src, count), map_cell(dst, count)
    return int(min(1150, 640 + 120 * math.hypot(c1 - c0, r1 - r0)))


_files = OrderedDict()


def file_picture(path):
    """A small copy of a slide picture on disk, kept while the file stays the same."""
    path = Path(path)
    try:
        key = (str(path), path.stat().st_mtime_ns)
    except OSError:
        return None
    if key in _files:
        _files.move_to_end(key)
        return _files[key]
    reader = QImageReader(str(path))
    size = reader.size()
    if size.isValid() and size.width() > THUMB:
        reader.setScaledSize(QSize(THUMB, max(1, round(size.height() * THUMB / size.width()))))
    image = reader.read()
    picture = QPixmap.fromImage(image) if not image.isNull() else None
    _files[key] = picture
    while len(_files) > 160:
        _files.popitem(last=False)
    return picture


def _small(pixmap):
    if pixmap is None or pixmap.isNull() or pixmap.width() <= THUMB:
        return pixmap
    return pixmap.scaledToWidth(THUMB, Qt.TransformationMode.SmoothTransformation)


class MapFlight:
    """One flight from slide src to slide dst over a screen of the given size.

    old and new are pictures of the whole screen before and after; picture(i) gives a slide's picture
    (any size) or None. The slide is assumed to be drawn as large as fits, in the middle of the screen,
    as every view of a show draws it."""

    def __init__(self, size, count, src, dst, old, new, picture):
        self.w, self.h = size.width(), size.height()
        self.count, self.src, self.dst = count, src, dst
        first = picture(dst) or picture(src)
        aspect = first.width() / max(1, first.height()) if first is not None and not first.isNull() else 16 / 9
        card_w = min(self.w, self.h * aspect)
        card_h = card_w / aspect
        self.card = QRectF((self.w - card_w) / 2, (self.h - card_h) / 2, card_w, card_h)
        self.step_x, self.step_y = card_w * (1 + GAP), card_h + card_w * GAP
        self.ground = QColor(old.toImage().pixel(0, 0)) if not old.isNull() else SHEET
        # The two ends as they really look, sharp; small copies for when they are far away.
        self.ends = {src: old.copy(self.card.toRect()), dst: new.copy(self.card.toRect())}
        self.small_ends = {i: _small(p) for i, p in self.ends.items()}
        c0, c1 = self.centre(src), self.centre(dst)
        self.c0, self.c1 = c0, c1
        span_w = abs(c1.x() - c0.x()) + card_w
        span_h = abs(c1.y() - c0.y()) + card_h
        peak = min(self.w * .84 / span_w, self.h * .78 / span_h, .6)
        self.lift = -math.log(max(.02, peak))
        # Every slide the camera can see on the way, fetched now so no frame waits for one.
        middle = (c0 + c1) / 2
        seen = QRectF(0, 0, self.w / peak, self.h / peak)
        seen.moveCenter(middle)
        seen = seen.united(self.cell_rect(src)).united(self.cell_rect(dst))
        self.pictures = {}
        for i in range(count):
            if i not in self.ends and self.cell_rect(i).intersects(seen):
                self.pictures[i] = _small(picture(i))
        self.route = [self.centre(i) for i in range(count)]

    # ----- the sheet, in screen units at the slide's own size ---------------------------------
    def centre(self, index):
        column, row = map_cell(index, self.count)
        return QPointF(column * self.step_x, row * self.step_y)

    def cell_rect(self, index):
        rect = QRectF(0, 0, self.card.width(), self.card.height())
        rect.moveCenter(self.centre(index))
        return rect

    def camera(self, t):
        """Zoom and the sheet point in the middle of the screen at moment t (0..1)."""
        zoom = math.exp(-self.lift * math.sin(math.pi * t))
        share = .5 - .5 * math.cos(math.pi * t)
        return zoom, self.c0 + (self.c1 - self.c0) * share

    # ----- drawing -----------------------------------------------------------------------------
    def paint(self, painter, t):
        zoom, look = self.camera(t)
        away = math.sin(math.pi * t)                 # 0 at both ends, 1 high over the sheet
        sheet = min(1.0, away * 2.4)
        middle = self.card.center()

        def place(point):
            return middle + (point - look) * zoom

        def rect_of(index):
            rect = self.cell_rect(index)
            return QRectF(place(rect.topLeft()), place(rect.bottomRight()))

        mix = lambda a, b, s: QColor(*(round(x + (y - x) * s) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])))
        painter.fillRect(QRectF(0, 0, self.w, self.h), mix(self.ground, SHEET, sheet))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        # A faint grid on the sheet, only while it is far enough to read as a grid.
        spacing = self.card.width() * .125 * zoom
        if sheet > .02 and spacing >= 7:
            painter.setPen(QPen(QColor(255, 255, 255, round(14 * sheet)), 1))
            origin = place(QPointF(0, 0))
            x = origin.x() % spacing
            while x < self.w:
                painter.drawLine(QPointF(x, 0), QPointF(x, self.h))
                x += spacing
            y = origin.y() % spacing
            while y < self.h:
                painter.drawLine(QPointF(0, y), QPointF(self.w, y))
                y += spacing
        # The route from slide to slide, moving along as the camera flies.
        if sheet > .02 and len(self.route) > 1:
            path = QPainterPath(place(self.route[0]))
            for point in self.route[1:]:
                path.lineTo(place(point))
            colour = QColor(ROUTE)
            colour.setAlpha(round(150 * sheet))
            pen = QPen(colour, max(1.5, 5 * zoom), Qt.PenStyle.CustomDashLine, Qt.PenCapStyle.RoundCap)
            pen.setDashPattern([3, 2.4])
            pen.setDashOffset(-t * 12)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
        view = QRectF(0, 0, self.w, self.h)
        radius = 16 * zoom * sheet
        far = zoom < .55
        order = [i for i in self.pictures] + [i for i in (self.src, self.dst) if i != self.dst] + [self.dst]
        painter.setPen(Qt.PenStyle.NoPen)
        for index in order:
            rect = rect_of(index)
            if not rect.intersects(view):
                continue
            if index in self.ends:
                picture = (self.small_ends if far else self.ends)[index]
            else:
                picture = self.pictures.get(index)
            if sheet > .02:
                shadow = rect.translated(0, 8 * zoom)
                painter.setBrush(QColor(0, 0, 0, round(70 * sheet)))
                painter.drawRoundedRect(shadow.adjusted(-2, -2, 2, 2), radius + 2, radius + 2)
            painter.save()
            if radius > .5:
                clip = QPainterPath()
                clip.addRoundedRect(rect, radius, radius)
                painter.setClipPath(clip)
            if picture is None or picture.isNull():
                painter.fillRect(rect, QColor("#2a313b"))
            else:
                painter.drawPixmap(rect, picture, QRectF(picture.rect()))
            painter.restore()
        # The edges darken a little while the camera is up.
        if away > .02:
            shade = QRadialGradient(middle, math.hypot(self.w, self.h) * .62)
            shade.setColorAt(.55, QColor(0, 0, 0, 0))
            shade.setColorAt(1, QColor(0, 0, 0, round(110 * away)))
            painter.fillRect(view, shade)
