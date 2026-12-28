"""Printing: which slide goes where on which sheet, and drawing a sheet. The preview, the printer and the PDF all use this.

Everything is laid out in points (1/72 inch) from the paper's own corner."""
import math
import unicodedata

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPen, QTextLayout, QTextOption

from app.slide_size import slide_size

KINDS = ("slides", "handout", "notes")
PER_SHEET = (2, 3, 4, 6, 9)
MARGIN = 30                         # about 10 mm: no printer in use needs more
BAND, GAP = 20, 16                  # the line with title and date, the room between slides
NOTE_SIZE, SMALL = 12, 9
INK, SOFT, LINE = "#1b1d20", "#5d636b", "#a7adb5"


def read_range(words, count):
    """The slides meant by "1-3, 5, 8-" (counted from 0, in the order of the deck), or None when it cannot be read."""
    chosen = set()
    for part in words.replace(";", ",").replace("–", "-").split(","):
        part = part.strip()
        if not part:
            continue
        first, dash, last = (piece.strip() for piece in part.partition("-"))
        if not (first or last) or any(piece and not (piece.isascii() and piece.isdigit()) for piece in (first, last)):
            return None
        start = int(first) if first else 1
        end = (int(last) if last else count) if dash else start
        if start < 1 or end > count or start > end:
            return None
        chosen.update(range(start - 1, end))
    return sorted(chosen) or None


def upright(kind, per, page):
    """Whether the paper stands: the way that leaves the slides largest."""
    if kind == "notes" or (kind == "handout" and per == 3):
        return True
    wide, tall = slide_size(page)
    if kind == "slides":
        return tall > wide
    paper = 595, 842
    ways = [size_in((w - 2 * MARGIN, h - 2 * MARGIN - 2 * BAND), (wide, tall), per)[2] for w, h in (paper, paper[::-1])]
    return ways[0] >= ways[1]


def size_in(room, sides, count):
    """(columns, rows, scale) with the largest slides for `count` of them in a room (width, height)."""
    best = (1, count, 0.0)
    for columns in range(1, count + 1):
        rows = math.ceil(count / columns)
        across = (room[0] - (columns - 1) * GAP) / columns
        down = (room[1] - (rows - 1) * GAP) / rows - BAND * .8
        scale = min(across / sides[0], down / sides[1])
        if scale > best[2] + 1e-9:
            best = (columns, rows, scale)
    return best


def note_font():
    font = QFont("Segoe UI")
    font.setPixelSize(NOTE_SIZE)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


def small_font():
    font = QFont("Segoe UI")
    font.setPixelSize(SMALL)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


class Job:
    """What is printed. pages: the whole deck; chosen: the slides' places in it."""

    def __init__(self, pages, chosen, kind="slides", per=6, paper=(595, 842), standing=None, frame=True, details=True,
                 title="", date=""):
        self.pages, self.chosen, self.kind, self.per = pages, list(chosen), kind, per
        first = pages[self.chosen[0]] if self.chosen else {}
        self.standing = upright(kind, per, first) if standing is None else standing
        short, long = sorted(paper)
        self.paper = (short, long) if self.standing else (long, short)
        self.frame, self.details, self.title, self.date = frame, details, title, date
        self.sheets = self.lay_out()

    def room(self):
        """The part of the paper that is used."""
        band = BAND if self.details else 0
        return QRectF(MARGIN, MARGIN + band, self.paper[0] - 2 * MARGIN, self.paper[1] - 2 * MARGIN - 2 * band)

    def lay_out(self):
        """Each sheet: a list of ("slide", place in the deck, QRectF), ("lines", QRectF) and ("text", [lines], QRectF)."""
        return {"slides": self.whole_slides, "handout": self.handout, "notes": self.notes}[self.kind]()

    def fitted(self, index, box, top=False):
        wide, tall = slide_size(self.pages[index])
        scale = min(box.width() / wide, box.height() / tall)
        size = wide * scale, tall * scale
        return QRectF(box.center().x() - size[0] / 2, box.top() if top else box.center().y() - size[1] / 2, *size)

    def whole_slides(self):
        return [[("slide", index, self.fitted(index, self.room()))] for index in self.chosen]

    def handout(self):
        room, sheets = self.room(), []
        for start in range(0, len(self.chosen), self.per):
            group, sheet = self.chosen[start:start + self.per], []
            if self.per == 3:
                tall = (room.height() - 2 * GAP) / 3
                for row, index in enumerate(group):
                    cell = QRectF(room.x(), room.y() + row * (tall + GAP), room.width() * .52, tall - BAND * .8)
                    place = self.fitted(index, cell, True)
                    place.moveLeft(cell.left())
                    sheet.append(("slide", index, place))
                    sheet.append(("lines", QRectF(room.x() + room.width() * .52 + GAP, place.top(),
                                                  room.width() * .48 - GAP, tall - BAND * .8)))
            else:
                columns, rows, _scale = size_in((room.width(), room.height()), slide_size(self.pages[self.chosen[0]]), self.per)
                across = (room.width() - (columns - 1) * GAP) / columns
                down = (room.height() - (rows - 1) * GAP) / rows
                for number, index in enumerate(group):
                    row, column = divmod(number, columns)
                    sheet.append(("slide", index, self.fitted(index, QRectF(
                        room.x() + column * (across + GAP), room.y() + row * (down + GAP), across, down - BAND * .8))))
            sheets.append(sheet)
        return sheets

    def notes(self):
        """The slide above, its notes below. Long notes go on on further sheets."""
        room, sheets = self.room(), []
        for index in self.chosen:
            place = self.fitted(index, QRectF(room.x(), room.y(), room.width(), room.height() * .45), True)
            sheet, top = [("slide", index, place)], place.bottom() + BAND * .8 + 10
            words = str(self.pages[index].get("speaker_notes") or "").strip()
            lines = broken(words, room.width()) if words else []
            tall = QFontMetricsF(note_font()).lineSpacing() * 1.18
            while True:
                fits = max(1, int((room.bottom() - top) / tall))
                if lines:
                    sheet.append(("text", lines[:fits], QRectF(room.x(), top, room.width(), room.bottom() - top)))
                sheets.append(sheet)
                lines = lines[fits:]
                if not lines:
                    break
                sheet, top = [], room.y()
        return sheets

    def paint(self, painter, number, slide):
        """Sheet `number`, the painter being in points. slide(painter, place in the deck, QRectF) draws one slide."""
        painter.setRenderHints(painter.RenderHint.Antialiasing | painter.RenderHint.TextAntialiasing | painter.RenderHint.SmoothPixmapTransform)
        room = self.room()
        for part in self.sheets[number]:
            if part[0] == "slide":
                _kind, index, place = part
                painter.save()
                slide(painter, index, place)
                painter.restore()
                if self.frame:
                    painter.setPen(QPen(QColor(LINE), .75, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap, Qt.PenJoinStyle.MiterJoin))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRect(place)
                if self.details and self.kind != "slides":
                    painter.setFont(small_font())
                    painter.setPen(QColor(SOFT))
                    painter.drawText(QRectF(place.x(), place.bottom() + 2, place.width(), 13), Qt.AlignmentFlag.AlignCenter, str(index + 1))
            elif part[0] == "lines":
                painter.setPen(QPen(QColor(LINE), .6))
                y = part[1].top() + 22
                while y <= part[1].bottom() + .5:
                    painter.drawLine(QPointF(part[1].left(), y), QPointF(part[1].right(), y))
                    y += 22
            else:
                font = note_font()
                measure = QFontMetricsF(font)
                painter.setFont(font)
                painter.setPen(QColor(INK))
                y = part[2].top()
                for line, backwards in part[1]:
                    painter.drawText(QRectF(part[2].x(), y, part[2].width(), measure.height() + 2),
                                     (Qt.AlignmentFlag.AlignRight if backwards else Qt.AlignmentFlag.AlignLeft) | Qt.TextFlag.TextSingleLine
                                     | Qt.TextFlag.TextDontClip, line)
                    y += measure.lineSpacing() * 1.18
        if self.details:
            painter.setFont(small_font())
            painter.setPen(QColor(SOFT))
            measure = QFontMetricsF(small_font())
            date = measure.horizontalAdvance(self.date) + 12 if self.date else 0
            top = QRectF(room.x(), MARGIN, room.width(), 13)
            painter.drawText(top.adjusted(0, 0, -date, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                             measure.elidedText(self.title, Qt.TextElideMode.ElideRight, room.width() - date))
            painter.drawText(top, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.date)
            painter.drawText(QRectF(room.x(), self.paper[1] - MARGIN - 13, room.width(), 13),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{number + 1} / {len(self.sheets)}")


def broken(words, width):
    """(line, written from the right) for each line of the notes at this width."""
    lines, option = [], QTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    for paragraph in words.replace("\r\n", "\n").replace("\t", "    ").split("\n"):
        if not paragraph.strip():
            lines.append(("", False))
            continue
        utf = paragraph.encode("utf-16-le")               # Qt counts a sign such as 🙂 as two
        backwards = next((unicodedata.bidirectional(sign) != "L" for sign in paragraph
                          if unicodedata.bidirectional(sign) in ("L", "R", "AL")), False)
        layout = QTextLayout(paragraph, note_font())
        layout.setTextOption(option)
        layout.beginLayout()
        while (line := layout.createLine()).isValid():
            line.setLineWidth(width)
            start = line.textStart()
            lines.append((utf[2 * start:2 * (start + line.textLength())].decode("utf-16-le").rstrip(), backwards))
        layout.endLayout()
    return lines
