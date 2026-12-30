"""A box of program code on a slide: the object, its drawing and the lines the show points at.

    {"type": "code", "x", "y", "w", "h", "text": the code, "lang": "python", "look": "dark" | "light",
     "numbers": True, "font": the largest size of its letters, "focus": "1-3, 5" (each part one click in the
     show), "color": QColor (as every object has), "opacity": 100}

The code is only text to look at. Its letters become smaller when it does not fit; code too long even for the
smallest letters is cut at the foot, and the show moves it to the lines it points at."""
import re
from collections import OrderedDict

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QTextCharFormat, QTextLayout, QTextOption

from app.code_colours import LANGUAGES, clean, parts

FACE, PAD, ROW, SIZE = "Consolas", 14, 1.36, 20
SMALLEST, READABLE = 8, 12                    # the smallest letters one can choose; those the code itself goes down to
MAX_TEXT, MAX_FOCUS = 200_000, 60
FOCUS_MS, FOCUS_READ_MS = 350, 1800           # the move from one part to the next; how long a video stays on one
LOOKS = {
    "dark": dict(paper="#1b1e23", ink="#e3e6ea", number_ink="#6c737d", band="#2b3037", comment="#8b939e", string="#9fd08c", number="#f0b36a",
                 keyword="#ff8a66", call="#7fb8f5", type="#6fd0c3", tag="#ff8a66", attr="#e3c07a"),
    "light": dict(paper="#f4f5f7", ink="#1f2328", number_ink="#8a9099", band="#e2e5ea", comment="#68707a", string="#2f7a33", number="#9a5b00",
                  keyword="#c2330d", call="#1a5fb4", type="#0f766e", tag="#c2330d", attr="#7d5700"),
}
_layouts = OrderedDict()


def new_code(x, y, w, h, text="", lang="python", look="dark"):
    return {"type": "code", "x": int(x), "y": int(y), "w": int(w), "h": int(h), "text": clean(text)[:MAX_TEXT],
            "lang": lang if lang in LANGUAGES else "text", "look": look, "numbers": True, "font": SIZE, "focus": "",
            "color": QColor(LOOKS[look]["ink"]), "opacity": 100}


def colours(item):
    return LOOKS.get(item.get("look"), LOOKS["dark"])


def focus_parts(item):
    """The parts the show points at: [(first line, last line), ...], counted from 1."""
    return read_focus(item.get("focus"), str(item.get("text", "")).count("\n") + 1)


def read_focus(words, rows=10 ** 6):
    found = []
    for first, last in re.findall(r"(\d{1,6})(?:\s*[-–]\s*(\d{1,6}))?", str(words or "")[:2000]):
        first, last = int(first), int(last or first)
        first, last = min(first, last), min(rows, max(first, last))
        if 1 <= first <= last and len(found) < MAX_FOCUS:
            found.append((first, last))
    return found


def _unit_font():
    font = QFont(FACE)
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setPixelSize(100)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


class Laid:
    """The code laid out for one box: the size of its letters, its lines and where they stand."""

    def __init__(self, item):
        text, self.w, self.h = str(item.get("text", "")), float(item.get("w", 1)), float(item.get("h", 1))
        self.rows = text.split("\n")
        metrics = QFontMetricsF(_unit_font())
        one = metrics.horizontalAdvance("0") / 100
        longest = max((metrics.horizontalAdvance(row) for row in sorted(self.rows, key=len)[-12:]), default=0) / 100
        digits = max(2, len(str(len(self.rows)))) + 2 if item.get("numbers", True) else 0
        self.pad = min(PAD, self.w * .08, self.h * .12)
        wide, tall = max(1, self.w - 2 * self.pad), max(1, self.h - 2 * self.pad)
        wanted = max(4.0, min(200.0, float(item.get("font", SIZE) or SIZE)))
        fits = min(wide / max(.1, longest + digits * one + .05), tall / (len(self.rows) * ROW))
        self.size = max(min(wanted, READABLE), min(wanted, fits))
        self.row, self.gutter = self.size * ROW, digits * one * self.size
        self.left = self.pad + self.gutter
        self.tall = self.row * len(self.rows)
        self.starts, at = [], 0
        for row in self.rows:
            self.starts.append(at)
            at += len(row) + 1
        self.look, self.lang, self.text, self.made = colours(item), item.get("lang", "text"), text, {}
        self.font = _unit_font()
        self.font.setPixelSize(100)
        self.marks = [[] for _ in self.rows]
        line = 0
        for start, end, kind in parts(text, self.lang):
            while line + 1 < len(self.starts) and self.starts[line + 1] <= start:
                line += 1
            spot = line
            while spot < len(self.rows) and self.starts[spot] < end:
                first, last = max(0, start - self.starts[spot]), min(len(self.rows[spot]), end - self.starts[spot])
                if last > first:
                    self.marks[spot].append((first, last, kind))
                spot += 1

    def line(self, number):
        """One line as a text layout in letters of 100, drawn smaller (so its width grows evenly with its size)."""
        layout = self.made.get(number)
        if layout is None:
            row = self.rows[number][:4000]
            layout = QTextLayout(row, self.font)
            option = QTextOption()
            option.setWrapMode(QTextOption.WrapMode.NoWrap)
            layout.setTextOption(option)
            ranges, wide = [], len(row) != len(row.encode("utf-16-le")) // 2
            unit = (lambda n: len(row[:n].encode("utf-16-le")) // 2) if wide else (lambda n: n)
            for first, last, kind in self.marks[number]:
                span, form = QTextLayout.FormatRange(), QTextCharFormat()
                form.setForeground(QColor(self.look[kind]))
                span.start, span.length, span.format = unit(first), unit(last) - unit(first), form
                ranges.append(span)
            layout.setFormats(ranges)
            layout.beginLayout()
            layout.createLine()
            layout.endLayout()
            self.made[number] = layout
        return layout

    def scroll(self, part):
        """How far the code moves up so that lines `part` stand in the box."""
        room = self.h - 2 * self.pad
        if self.tall <= room + .5 or part is None:
            return 0.0
        middle = (part[0] - 1 + part[1]) / 2 * self.row
        top = middle - room / 2 if (part[1] - part[0] + 1) * self.row <= room else (part[0] - 1) * self.row
        return max(0.0, min(self.tall - room, top))


def laid(item):
    key = (item.get("text"), item.get("lang"), item.get("look"), bool(item.get("numbers", True)), item.get("font"),
           round(float(item.get("w", 1)), 2), round(float(item.get("h", 1)), 2))
    made = _layouts.get(key)
    if made is None:
        made = _layouts[key] = Laid(item)
        while len(_layouts) > 24:
            _layouts.popitem(last=False)
    _layouts.move_to_end(key)
    return made


def paint_code(painter, item, rect, focus=0.0, writing=None):
    """`focus`: how far the show has come through the parts it points at (1.5: half way from the first to the
    second). `writing`: the typing box laid over it, which holds the code itself; the numbers follow it."""
    made, look = laid(item), colours(item)
    painter.save()
    painter.setRenderHint(painter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(look["paper"]))
    painter.drawRoundedRect(rect, 6, 6)
    steps = [None, *focus_parts(item)]
    now = max(0.0, min(float(focus), len(steps) - 1))
    before, share = steps[int(now)], now - int(now)
    after = steps[min(len(steps) - 1, int(now) + 1)]
    share = share * share * (3 - 2 * share)
    up = writing.moved_up() if writing else made.scroll(before) * (1 - share) + made.scroll(after) * share
    painter.setClipRect(rect.adjusted(0, made.pad * .5, 0, -made.pad * .5), Qt.ClipOperation.IntersectClip)
    painter.translate(rect.x(), rect.y() + made.pad - up)
    first = max(0, int((up - made.pad) / made.row))
    last = min(len(made.rows), int((up + rect.height()) / made.row) + 1)
    lit = lambda part, number: part is None or part[0] <= number + 1 <= part[1]
    whole = painter.opacity()
    for part, weight in ((before, 1 - share), (after, share)):
        if part is not None and weight > 0:
            painter.setOpacity(whole * weight)
            painter.setBrush(QColor(look["band"]))
            painter.drawRect(QRectF(0, (part[0] - 1) * made.row, rect.width(), (part[1] - part[0] + 1) * made.row))
    scale = made.size / 100
    for number in range(first, last):
        light = (1.0 if lit(before, number) else .3) * (1 - share) + (1.0 if lit(after, number) else .3) * share
        painter.setOpacity(whole * light)
        layout = made.line(number)
        painter.save()
        painter.translate(0, number * made.row + (made.row - layout.boundingRect().height() * scale) / 2)
        painter.scale(scale, scale)
        if made.gutter:
            words = str(number + 1)
            painter.setFont(made.font)
            painter.setPen(QColor(look["number_ink"]))
            line = layout.lineAt(0)
            wide = QFontMetricsF(made.font).horizontalAdvance(words)
            digit = made.gutter / scale - QFontMetricsF(made.font).horizontalAdvance("00")
            painter.drawText(QPointF(made.pad / scale + digit - wide, line.ascent()), words)
        if not writing:
            painter.setPen(QColor(look["ink"]))
            layout.draw(painter, QPointF(made.left / scale, 0))
        painter.restore()
    painter.restore()


def fitted_box(text, slide_w, slide_h, least=120):
    """(width, height) for new code: as large as it needs at the usual size, inside the slide."""
    rows = str(text).split("\n")
    one = QFontMetricsF(_unit_font()).horizontalAdvance("0") / 100 * SIZE
    wide = 2 * PAD + (max(map(len, rows)) + max(2, len(str(len(rows)))) + 3) * one
    width = max(min(320, slide_w * .8), min(slide_w * .86, wide))
    size = max(READABLE, SIZE * min(1, (width - 2 * PAD) / max(1, wide - 2 * PAD)))      # long lines come smaller
    return round(width), round(max(least, min(slide_h * .84, 2 * PAD + len(rows) * size * ROW + 2)))
