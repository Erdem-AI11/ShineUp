"""The ready-made presentations on the home and create pages, each with a look and slides of its own.

Slides are 960 x 540. Every coloured item names its part in the theme (`role`), so choosing another
presentation theme later recolours the whole deck; "fixed" items (the quiz's answer colours) keep theirs."""
import uuid

from PySide6.QtCore import QDate, QLocale
from PySide6.QtGui import QColor

from app.charts import sample_chart
from app.core import msg
from app.countdown import new_countdown
from app.table_items import new_table
from app.themes import ROLE_COLOR, TEMPLATE_PHOTOS, fitting, page, theme

PHOTO_SIZE = (800, 1000)        # every template photo; shown upright, never stretched past its own size

TEMPLATES = {
    "pitch": dict(name="Business pitch", description="Problem, solution and results for investors or clients.", theme="cobalt", slides=8),
    "lesson": dict(name="Lesson", description="Learning goals, topics and a short quiz for a class.", theme="chalk", slides=8),
    "quiz": dict(name="Quiz night", description="Questions with four answers, ready for a live game.", theme="arcade", slides=8),
    "report": dict(name="Report", description="Clear sections and key figures for a status update.", theme="ledger", slides=8),
    "event": dict(name="Event", description="A photo cover, the programme and practical details.", theme="marquee", slides=8),
    "portfolio": dict(name="Portfolio", description="A bold photo cover and space to show your work.", theme="granite", slides=7),
}


def number(value):
    return QLocale().toString(value)


def percent(value, sign=""):
    """A share as the language writes it: %38 in Turkish, 38% elsewhere."""
    return f"{sign}%{value}" if QLocale().language() == QLocale.Language.Turkish else f"{sign}{value}%"


class Sheet:
    """One slide being laid out in a theme."""

    def __init__(self, theme_id):
        self.theme_id, self.t, self.items = theme_id, theme(theme_id), []

    def done(self, layout="content"):
        return page(self.t, self.theme_id, layout, self.items)

    def _colour(self, role, colour):
        return QColor(colour or self.t[ROLE_COLOR[role]])

    def text(self, words, x, y, w, h, size, role="body", weight=None, align="left", heading=None, line=0.0,
             letters=0.0, colour=None, italic=False):
        """Writing; titles and figures in the title face, the rest in the text face."""
        heading = role in ("title", "accent") if heading is None else heading
        family = self.t["title_font" if heading else "body_font"]
        weight = weight or (self.t["title_weight"] if heading else 400)
        size = fitting(words, family, weight, size, w, h, line, letters)
        item = {"type": "text", "role": role, "text": str(words), "x": x, "y": y, "w": w, "h": h, "font": size,
                "font_family": family, "font_weight": weight, "bold": False,
                "italic": italic, "underline": False, "strikeout": False, "alignment": align, "opacity": 100,
                "letter_spacing": letters, "line_spacing": line, "color": self._colour(role, colour)}
        if heading and role in ("body", "paper"):
            item["heading"] = True
        self.items.append(item)
        return item

    def shape(self, kind, x, y, w, h, role="accent", colour=None, **more):
        item = {"type": "shape", "role": role, "shape": kind, "x": x, "y": y, "w": w, "h": h, "thickness": 0,
                "dash": "Solid", "opacity": 100, "font": 24, "font_family": self.t["body_font"], "font_weight": 600,
                "bold": False, "text": "", "color": self._colour(role, colour), **more}
        self.items.append(item)
        return item

    def block(self, x, y, w, h, role="accent", colour=None, **more):
        return self.shape("rectangle", x, y, w, h, role, colour, **more)

    def contest(self, question, answers, right, x, y, w, h, seconds=20):
        """A question of a contest, played live (app/contest.py)."""
        from app.poll_items import dress_poll, new_poll
        item = new_poll(x, y, w, h, str(question), [str(answer) for answer in answers])
        dress_poll(item, self.t)
        item.update(contest=True, correct=right, seconds=seconds)
        self.items.append(item)
        return item

    def photo(self, name, x, y, w, h, across=.5, down=.5, shape=None):
        """A photo filling its box; `across` and `down` say which part of it stays in sight."""
        wide, tall = PHOTO_SIZE
        scale = max(w / wide, h / tall)
        spare_x, spare_y = 1 - w / (wide * scale), 1 - h / (tall * scale)
        item = {"type": "image", "path": str(TEMPLATE_PHOTOS / name), "x": x, "y": y, "w": w, "h": h, "font": 36,
                "color": QColor("#FFFFFF"), "opacity": 100}
        if spare_x > 1e-6 or spare_y > 1e-6:
            item["crop"] = [spare_x * across, spare_y * down, spare_x * (1 - across), spare_y * (1 - down)]
        if shape:
            item["crop_shape"] = shape
        self.items.append(item)
        return item

    def chart(self, kind, x, y, w, h, labels, series, size=15, legend=None, values=True, colours=()):
        item = sample_chart(kind, self.t)
        item["colors"] = [self.t["accent"], *colours] if colours else item["colors"]
        item.update(x=x, y=y, w=w, h=h, font=size, labels=[str(label) for label in labels],
                    series=[{"name": str(name), "values": list(numbers)} for name, numbers in series],
                    show_values=values, show_legend=len(series) > 1 if legend is None else legend)
        self.items.append(item)
        return item

    def table(self, x, y, w, h, rows, widths, size=15):
        item = new_table(len(rows), len(rows[0]), x, y, w, h)
        t = self.t
        item.update(cells=[[str(cell) for cell in row] for row in rows], col_widths=list(widths), font=size,
                    font_family=t["body_font"], color=QColor(t["title"]), fill=t["background"], header_fill=t["accent"],
                    border=t["soft"], border_width=1.5)
        self.items.append(item)
        return item

    def countdown(self, seconds, x, y, w, h, size, role="title", heading=True):
        minutes, rest = divmod(seconds, 60)
        item = self.text(f"{minutes}:{rest:02d}", x, y, w, h, size, role, 700 if not heading else None, "center", heading)
        item["countdown"] = new_countdown(seconds)
        return item

    def together(self, first):
        """Everything laid out since item number `first` moves as one."""
        name = uuid.uuid4().hex
        for item in self.items[first:]:
            item["group"] = name


# ---- Business pitch: bars that climb from slide to slide ----------------------------------------
def _bars(s, x, heights, wide, gap, last="accent", rest="soft", foot=540):
    first = len(s.items)
    for n, tall in enumerate(heights):
        s.block(x + n * (wide + gap), foot - tall, wide, tall, last if n == len(heights) - 1 else rest)
    s.together(first)


def _pitch():
    slides = []

    def new():
        s = Sheet("cobalt")
        slides.append(s)
        return s
    s = new()
    _bars(s, 398, (54, 96, 150, 212, 290, 376, 478), 70, 12)
    s.text(msg("Presentation title"), 56, 44, 540, 200, 82, "title", line=-10, letters=-2)
    s.text(msg("Your name"), 56, 444, 320, 32, 21, "title", heading=False, weight=600)
    s.text(msg("Company or team"), 56, 474, 320, 30, 18)

    s = new()
    _bars(s, 612, (170, 128, 88, 52, 24), 60, 12)
    s.text(msg("The problem"), 56, 48, 500, 40, 24, "accent")
    s.text(msg("Say in one sentence what is not working for your customers today."), 56, 100, 780, 200, 50, "title", line=-4, letters=-1)
    s.text(msg("Add the number or the story that proves it."), 56, 440, 480, 60, 20)

    s = new()
    s.text(msg("Our solution"), 56, 48, 560, 60, 46, "title", letters=-1)
    for n, (head, body) in enumerate(((msg("Simple"), msg("What becomes easier from the first day.")),
                                      (msg("Fast"), msg("How much time your customers win back.")),
                                      (msg("Proven"), msg("Who already uses it, and with what result.")))):
        x, top, last = 56 + n * 288, 320 - n * 90, n == 2
        s.block(x, top, 272, 540 - top, "accent" if last else "soft")
        s.text(head, x + 22, top + 20, 230, 44, 30, "paper" if last else "title", heading=True)
        s.text(body, x + 22, top + 66, 230, 90, 18, "paper" if last else "body")

    s = new()
    s.text(msg("The market"), 56, 48, 560, 60, 46, "title", letters=-1)
    s.text(percent(38), 48, 150, 440, 190, 150, "accent", letters=-6)
    s.text(msg("of the people in our market look for a better way every year."), 56, 346, 380, 110, 24, "title", heading=False)
    s.chart("donut", 500, 120, 410, 340, (msg("Our customers"), msg("Reachable"), msg("The rest")), ((msg("Share"), (38, 34, 28)),), 16,
            legend=True, colours=("#FFFFFF", "#8C9EFF"))

    s = new()
    s.text(msg("Growth so far"), 56, 48, 700, 60, 46, "title", letters=-1)
    s.chart("column", 48, 130, 580, 360, [msg("Quarter {0}", n) for n in range(1, 5)],
            ((msg("Customers"), (120, 260, 520, 880)),), 16)
    for n, (figure, what) in enumerate((("880", msg("customers")), ("7×", msg("growth in one year")), (percent(94), msg("stay with us")))):
        s.text(figure, 676, 128 + n * 122, 240, 66, 50, "accent", letters=-1)
        s.text(what, 676, 190 + n * 122, 240, 32, 18)

    s = new()
    s.text(msg("The road ahead"), 56, 48, 560, 60, 46, "title", letters=-1)
    for n, step in enumerate((msg("Finish the product"), msg("First 1,000 customers"), msg("Open a second market"), msg("Turn a profit"))):
        x, y = 56 + n * 214, 400 - n * 76
        s.block(x, y, 214, 10, "accent" if n == 3 else "soft")
        s.text(msg("Quarter {0}", n + 1), x, y - 40, 206, 32, 20, "accent")
        s.text(step, x, y + 20, 200, 60, 20, "title", heading=False)

    s = new()
    s.text(msg("What we need"), 56, 48, 560, 60, 46, "title", letters=-1)
    s.text("500K", 50, 116, 520, 150, 118, "accent", letters=-5)
    for n, (what, share) in enumerate(((msg("Product"), 50), (msg("Sales and marketing"), 30), (msg("Team"), 20))):
        y = 300 + n * 72
        s.block(56, y + 34, 848, 14, "soft")
        s.block(56, y + 34, round(848 * share / 100), 14, "accent")
        s.text(what, 56, y, 600, 30, 20, "title", heading=False)
        s.text(percent(share), 784, y, 120, 30, 20, "title", heading=False, weight=600, align="right")

    s = new()
    s.block(0, 0, 960, 540, "accent")
    _bars(s, 574, (96, 160, 240, 336, 450), 66, 14, last="paper", rest="paper")
    s.text(msg("Thank you"), 56, 44, 520, 200, 88, "paper", heading=True, line=-10, letters=-2)
    s.text(msg("Your name"), 56, 410, 440, 34, 22, "paper", weight=600)
    s.text("name@example.com", 56, 442, 440, 30, 20, "paper")
    s.text("+00 000 000 00 00", 56, 470, 440, 30, 20, "paper")
    return slides


# ---- Lesson: a ruler along the foot that shows how far the lesson has come ------------------------
def _ruler(s, step, steps=8):
    s.block(0, 496, 960, 44, "soft")
    parts = []
    for n in range(1, 64):
        x = n / 64
        parts.append([(x, 0.0), (x, 1.0 if n % 8 == 0 else .55)])
    s.items.append({"type": "stroke", "role": "body", "tool": "pen", "x": 0, "y": 496, "w": 960, "h": 20, "thickness": 1.5,
                    "points": [point for part in parts for point in part], "parts": parts, "font": 36, "opacity": 100,
                    "color": QColor(s.t["body"])})
    s.block(0, 496, round(960 * step / steps), 6, "accent")


def _lesson():
    slides = []

    def new(ruler=True):
        s = Sheet("chalk")
        slides.append(s)
        if ruler:
            _ruler(s, len(slides))
        return s
    s = new(False)
    first = len(s.items)
    s.shape("circle", 540, -70, 330, 330, "soft")
    s.shape("right triangle", 600, 150, 360, 346, "title")
    s.shape("circle", 520, 306, 190, 190, "accent")
    s.together(first)
    _ruler(s, 1)
    s.text(msg("Lesson title"), 56, 120, 480, 190, 76, "title", line=-8)
    s.text(msg("Class and subject"), 58, 322, 420, 40, 24)
    s.text(msg("Your name"), 58, 440, 420, 34, 20, "title", heading=False, weight=600)

    s = new()
    s.text(msg("What will we learn today?"), 56, 44, 820, 70, 46, "title")
    for n, goal in enumerate((msg("Explain the topic in our own words"), msg("Solve one example together"), msg("Try it alone and check the result"))):
        y = 158 + n * 100
        s.block(58, y, 48, 48, "paper", outline_width=3, outline_color=s.t["accent"])
        s.text(goal, 134, y - 1, 760, 50, 30, "title", heading=False)

    s = new(False)
    s.block(0, 0, 960, 540, "title")
    s.shape("circle", 690, 250, 420, 420, "accent")
    s.text(msg("What question will we answer today?"), 56, 60, 780, 230, 66, "paper", heading=True, line=-4)
    s.text(msg("Let the class guess first."), 58, 446, 560, 40, 24, "paper")

    s = new()
    s.text(msg("Two ideas, one connection"), 56, 44, 840, 66, 44, "title")
    s.text(msg("Explain the first idea, then the second. The middle is what they share, and what students should remember."),
           58, 150, 350, 260, 24, line=5)
    s.shape("circle", 452, 134, 320, 320, "accent", opacity=88)
    s.shape("circle", 612, 134, 320, 320, "title", opacity=88)
    s.text(msg("First idea"), 466, 274, 136, 60, 22, "paper", weight=600, align="center")
    s.text(msg("Shared"), 620, 274, 146, 60, 22, "paper", weight=600, align="center")
    s.text(msg("Second idea"), 780, 274, 142, 60, 22, "paper", weight=600, align="center")

    s = new()
    s.text(msg("Solve it step by step"), 56, 44, 840, 66, 44, "title")
    for n, (head, body) in enumerate(((msg("Read"), msg("Write down what is given and what is asked.")),
                                      (msg("Plan"), msg("Choose the rule or formula that fits.")),
                                      (msg("Check"), msg("Put the result back and see if it holds.")))):
        x = 56 + n * 292
        s.text(str(n + 1), x - 4, 126, 200, 160, 128, "accent", 700, heading=False)
        s.text(head, x, 298, 264, 44, 30, "title")
        s.text(body, x, 346, 254, 100, 21, line=3)

    s = new()
    s.block(500, 0, 460, 496, "accent")
    s.text(msg("Your turn"), 56, 44, 420, 70, 46, "title")
    s.text(msg("Work in pairs. Solve the exercise on the sheet and compare your answers."), 58, 146, 390, 180, 26, line=5)
    s.countdown(300, 530, 150, 400, 200, 150, "paper", heading=False)

    s = new()
    s.text(msg("Quick check"), 56, 40, 840, 60, 44, "title")
    s.text(msg("Write your question here"), 58, 112, 840, 50, 28)
    for n, letter in enumerate("ABCD"):
        x, y = 56 + n % 2 * 432, 194 + n // 2 * 138
        s.block(x, y, 416, 122, "soft")
        s.text(letter, x + 24, y + 32, 60, 62, 44, "accent")
        s.text(msg("Answer {0}", letter), x + 92, y + 41, 304, 46, 25, "title", heading=False)

    s = new()
    s.block(588, 0, 372, 496, "title")
    s.text(msg("What did we learn?"), 56, 44, 510, 120, 44, "title")
    for n, line in enumerate((msg("First key point"), msg("Second key point"), msg("Third key point"))):
        s.shape("circle", 58, 200 + n * 78, 18, 18, "accent")
        s.text(line, 96, 188 + n * 78, 460, 44, 27, "title", heading=False)
    s.text(msg("Homework"), 620, 44, 310, 60, 38, "paper", heading=True)
    s.text(msg("Pages, exercises and the day it is due."), 620, 116, 306, 150, 24, "paper", line=4)
    return slides


# ---- Quiz night: four colours and four shapes, one for each answer --------------------------------
ANSWERS = (("#D92B48", "triangle"), ("#2563EB", "diamond"), ("#C47200", "circle"), ("#12825A", "square"))


def _quiz():
    slides = []

    def new():
        s = Sheet("arcade")
        slides.append(s)
        return s

    def ask(question, answers, right=0):
        s = new()
        s.contest(question, answers, right, 40, 34, 880, 472)
        return s
    s = new()
    for n, (colour, glyph) in enumerate(ANSWERS):
        x, y = 420 + n % 2 * 270, n // 2 * 270
        s.block(x, y, 270, 270, "fixed", colour)
        s.shape(glyph, x + 70, y + 70, 130, 130, "fixed", "#FFFFFF")
    s.text(msg("Quiz night"), 40, 40, 360, 240, 70, "title", line=-10, letters=-1)
    s.text(msg("Pick your nickname and get ready."), 42, 436, 340, 70, 23)

    s = new()
    s.text(msg("How we play"), 40, 36, 700, 70, 56, "title")
    for n, (colour, glyph, title, body) in enumerate((
            (*ANSWERS[0], msg("Read"), msg("The question stays on the screen.")),
            (*ANSWERS[1], msg("Choose"), msg("You have 20 seconds to answer.")),
            (*ANSWERS[2], msg("Score"), msg("Quicker answers earn more points.")))):
        x = 40 + n * 298
        s.block(x, 150, 284, 340, "fixed", colour, radius=.04)
        s.shape(glyph, x + 28, 180, 76, 76, "fixed", "#FFFFFF")
        s.text(title, x + 28, 300, 230, 50, 36, "fixed", 700, heading=True, colour="#FFFFFF")
        s.text(body, x + 28, 354, 230, 110, 22, "fixed", colour="#FFFFFF")

    ask(msg("Write your question here"), [msg("Answer {0}", letter) for letter in "ABCD"])
    s = new()
    s.photo("alpine-peak.jpg", 600, 0, 360, 540, .5, .42)
    s.contest(msg("What do you see in the picture?"), [msg("Answer {0}", letter) for letter in "ABCD"], 0, 32, 34, 540, 472)
    ask(msg("Write a sentence: is it true or false?"), (msg("True"), msg("False")))
    ask(msg("Write your question here"), [msg("Answer {0}", letter) for letter in "ABCDEF"])
    ask(msg("Write your question here"), [msg("Answer {0}", letter) for letter in "ABCD"])

    s = new()
    s.shape("burst", 500, 10, 520, 520, "accent")
    s.shape("star", 644, 158, 232, 221, "paper")
    s.text(msg("Thank you"), 40, 170, 470, 200, 84, "title", line=-8, letters=-2)
    return slides


# ---- Report: white pages, one colour, the figures first --------------------------------------------
def _report():
    slides, year = [], QDate.currentDate().year()

    def new(title=None):
        s = Sheet("ledger")
        slides.append(s)
        if title is not None:
            s.block(0, 44, 40, 40, "accent")
            s.text(title, 64, 38, 820, 56, 36, "title")
        return s
    s = new()
    s.photo("facade.jpg", 528, 0, 432, 540)
    s.block(408, 420, 120, 120, "accent")
    s.text(year, 408, 459, 120, 46, 32, "paper", heading=True, align="center")
    s.text(msg("Company or team"), 56, 48, 420, 34, 20, "accent")
    s.text(msg("Report title"), 54, 128, 450, 190, 72, "title", line=-10, letters=-2)
    s.text(msg("Prepared by"), 56, 446, 320, 26, 16)
    s.text(msg("Your name"), 56, 470, 320, 34, 22, "title", heading=False, weight=600)

    s = new(msg("The year in three figures"))
    for n, (figure, what, note) in enumerate(((percent(18, "+"), msg("Revenue"), msg("Above the target of 12%.")),
                                              (number(1240), msg("New customers"), msg("Most came in the last quarter.")),
                                              (percent(92), msg("Satisfaction"), msg("Two points higher than last year.")))):
        x = 64 + n * 288
        s.block(x, 190, 260, 4, "accent" if n == 0 else "soft")
        s.text(figure, x - 3, 216, 276, 100, 72, "accent" if n == 0 else "title", letters=-2)
        s.text(what, x, 326, 256, 36, 24, "title", heading=False, weight=600)
        s.text(note, x, 364, 250, 80, 19, line=3)

    s = new(msg("Revenue by month"))
    s.chart("line", 56, 116, 580, 380, [QLocale().standaloneMonthName(n, QLocale.FormatType.ShortFormat) for n in range(1, 9)],
            ((year, (42, 45, 44, 51, 55, 60, 63, 71)), (year - 1, (38, 39, 41, 42, 46, 48, 50, 52))), 15, values=False,
            colours=("#A7B7BD",))
    s.block(668, 116, 236, 380, "soft")
    s.text("71", 690, 132, 196, 86, 66, "accent", letters=-2)
    s.text(msg("The best month so far"), 692, 220, 192, 60, 20, "title", heading=False, weight=600)
    s.text(msg("Explain what changed and why it is likely to last."), 692, 290, 192, 170, 18, line=3)

    s = new(msg("Where the revenue comes from"))
    s.chart("donut", 48, 122, 400, 370, (msg("Products"), msg("Services"), msg("Support")), ((msg("Share"), (52, 31, 17)),), 16, legend=False,
            colours=("#7DB1B5", "#BFD3D5"))
    for n, (share, what, note) in enumerate(((percent(52), msg("Products"), msg("Steady, with a strong end of the year.")),
                                             (percent(31), msg("Services"), msg("The fastest growing part.")),
                                             (percent(17), msg("Support"), msg("Small, but it keeps customers with us.")))):
        y = 136 + n * 118
        s.text(share, 500, y, 150, 60, 44, "accent" if n == 0 else "title", letters=-1)
        s.text(what, 650, y + 4, 260, 34, 22, "title", heading=False, weight=600)
        s.text(note, 650, y + 36, 256, 60, 17)

    s = new(msg("Targets and results"))
    s.table(64, 124, 840, 340, ((msg("Department"), msg("Target"), msg("Result"), msg("Difference")),
                                (msg("Sales"), number(1000), number(1240), percent(24, "+")), (msg("Marketing"), "300", "310", percent(3, "+")),
                                (msg("Product"), "12", "11", percent(8, "−")), (msg("Support"), percent(90), percent(92), percent(2, "+"))), (.4, .2, .2, .2), 20)

    s = new(msg("What went well, what did not"))
    for x, role, head, lines in ((64, "soft", msg("Keep doing"), (msg("First key point"), msg("Second key point"), msg("Third key point"))),
                                 (492, "accent", msg("Change"), (msg("First key point"), msg("Second key point"), msg("Third key point")))):
        ink = "paper" if role == "accent" else "title"
        s.block(x, 124, 412, 352, role)
        s.text(head, x + 28, 148, 350, 50, 32, ink, heading=True)
        for n, line in enumerate(lines):
            s.text(line, x + 28, 226 + n * 72, 356, 60, 23, ink if role == "accent" else "body")

    s = new(msg("Next steps"))
    s.table(64, 124, 840, 290, ((msg("Task"), msg("Who"), msg("By when")), (msg("Describe the first task"), msg("Name"), msg("Date")),
                                (msg("Describe the second task"), msg("Name"), msg("Date")),
                                (msg("Describe the third task"), msg("Name"), msg("Date"))), (.56, .24, .2), 20)

    s = new()
    s.photo("skyline.jpg", 0, 0, 432, 540, .5, .6)
    s.block(432, 420, 120, 120, "accent")
    s.text(msg("Questions?"), 500, 128, 430, 110, 68, "title", letters=-2)
    s.text(msg("Your name"), 580, 436, 340, 34, 22, "title", heading=False, weight=600)
    s.text("name@example.com", 580, 468, 340, 32, 19)
    return slides


# ---- Event: a poster ----------------------------------------------------------------------------------
def _event():
    slides = []

    def new():
        s = Sheet("marquee")
        slides.append(s)
        return s
    s = new()
    s.photo("galaxies.jpg", 470, 36, 580, 580, .5, .4, "ellipse")
    s.text(msg("Event name"), 44, 24, 460, 290, 118, "title", line=-14)
    s.text(msg("24 May, 19:00"), 46, 420, 420, 56, 40, "title")
    s.text(msg("Venue, city"), 48, 474, 420, 36, 22, "title", heading=False, weight=600)

    s = new()
    s.block(0, 0, 960, 540, "title")
    s.text(msg("One evening, one big idea."), 44, 40, 720, 280, 96, "paper", heading=True, line=-8)
    s.text(msg("Tell in two sentences what guests will see, hear and take home."), 48, 416, 560, 90, 24, "paper")

    s = new()
    s.text(msg("Programme"), 44, 24, 700, 90, 66, "title")
    for n, (hour, what, who) in enumerate((("19:00", msg("Doors open"), msg("Welcome drinks")), ("19:30", msg("Opening talk"), msg("Speaker name")),
                                           ("20:15", msg("Panel"), msg("Three guests, one question")), ("21:00", msg("Music"), msg("Until midnight")))):
        y = 132 + n * 96
        s.block(48, y, 864, 4, "title")
        s.text(hour, 46, y + 16, 200, 66, 48, "title")
        s.text(what, 270, y + 14, 330, 44, 30, "title", heading=False, weight=700)
        s.text(who, 610, y + 20, 302, 40, 21)

    s = new()
    s.text(msg("Speakers"), 44, 24, 700, 90, 66, "title")
    for n, role in enumerate(("accent", "title", "paper")):
        x = 48 + n * 296
        s.shape("circle", x, 140, 232, 232, role, outline_width=4 if role == "paper" else 0, outline_color=s.t["title"])
        s.text("ABC"[n], x, 184, 232, 150, 112, "title" if role == "paper" else "paper", heading=True, align="center")
        s.text(msg("Speaker name"), x, 392, 268, 40, 26, "title", heading=False, weight=700)
        s.text(msg("What the talk is about"), x, 430, 262, 60, 19)

    s = new()
    s.photo("skyline.jpg", 528, 0, 432, 540, .5, .5)
    s.text(msg("How to get there"), 44, 24, 460, 170, 66, "title", line=-8)
    for n, (head, body) in enumerate(((msg("Address"), msg("Street, number, city")), (msg("Public transport"), msg("Line and stop")), (msg("Parking"), msg("Where to park, and until when")))):
        s.text(head, 48, 214 + n * 98, 440, 36, 24, "title", heading=False, weight=700)
        s.text(body, 48, 248 + n * 98, 440, 36, 21)

    s = new()
    s.text(msg("Good to know"), 44, 24, 800, 90, 66, "title")
    for n, (head, body) in enumerate(((msg("Tickets"), msg("Price, and where to buy them.")), (msg("Food and drinks"), msg("What is served, and when.")),
                                      (msg("Contact"), msg("Who to call on the day.")))):
        x = 48 + n * 294
        s.block(x, 150, 276, 330, "title" if n == 0 else "soft")
        ink = "paper" if n == 0 else "title"
        s.text(head, x + 24, 170, 236, 100, 40, ink, heading=True, line=-4)
        s.text(body, x + 24, 370, 230, 90, 22, ink, heading=False)

    s = new()
    s.block(0, 0, 960, 540, "accent")
    s.text(msg("We start in"), 44, 24, 860, 90, 66, "paper", heading=True)
    s.countdown(600, 130, 150, 700, 330, 270, "paper")

    s = new()
    s.photo("galaxies.jpg", -90, -36, 580, 580, .5, .4, "ellipse")
    s.text(msg("Thank you"), 530, 60, 410, 280, 110, "title", line=-14)
    s.text(msg("See you next year."), 534, 424, 390, 40, 26, "title", heading=False, weight=700)
    s.text("example.com", 534, 462, 390, 36, 21)
    return slides


# ---- Portfolio: the colour of the page is the sky of its cover photo ----------------------------------
def _portfolio():
    slides = []

    def new():
        s = Sheet("granite")
        slides.append(s)
        return s

    def facts(s, x, y, rows):
        for n, (name, value) in enumerate(rows):
            s.text(name, x, y + n * 38, 110, 30, 18)
            s.text(value, x + 112, y + n * 38, 270, 30, 18, "title", heading=False, weight=600)
    s = new()
    s.photo("mountain-forest.jpg", 500, 0, 460, 540, .5, .1)
    s.text(msg("Your name"), 54, 52, 440, 220, 82, "title", line=-12, letters=-2)
    s.text(msg("Photography and design"), 58, 440, 420, 36, 23, "title", heading=False)
    s.text(QDate.currentDate().year(), 58, 474, 300, 32, 20)

    s = new()
    s.text(msg("I look for quiet places and show how large they are."), 54, 52, 800, 210, 58, "title", line=-4, letters=-1)
    for n, (head, body) in enumerate(((msg("My path"), msg("Where you studied and who you worked with.")),
                                      (msg("Services"), msg("What people hire you for.")), (msg("Awards"), msg("Prizes, exhibitions and press.")))):
        s.text(head, 58 + n * 290, 356, 250, 36, 22, "title", heading=False, weight=600)
        s.text(body, 58 + n * 290, 390, 244, 90, 19, line=3)

    s = new()
    s.text(msg("Selected work"), 54, 34, 700, 70, 46, "title", letters=-1)
    for n, (photo, name) in enumerate((("alpine-peak.jpg", msg("Above the clouds")), ("facade.jpg", msg("Glass and light")), ("skyline.jpg", msg("City in fog")))):
        x = 58 + n * 290
        s.photo(photo, x, 118, 264, 330)
        s.text(name, x, 460, 264, 36, 21, "title", heading=False, weight=600)

    for photo, left, name, client in (("alpine-peak.jpg", True, msg("Above the clouds"), msg("Travel magazine")),
                                      ("facade.jpg", False, msg("Glass and light"), msg("Architecture office"))):
        s = new()
        x = 484 if left else 56
        s.photo(photo, 0 if left else 528, 0, 432, 540)
        s.text(name, x - 2, 44, 430, 160, 60, "title", line=-6, letters=-1)
        s.text(msg("Say what the client wanted, what you did and what came of it."), x, 214, 400, 130, 22, line=4)
        facts(s, x, 392, ((msg("Client"), client), (msg("Role"), msg("Photographer")), (msg("Year"), QDate.currentDate().year())))

    s = new()
    s.block(0, 0, 960, 540, "title")
    s.text(msg("“They saw in one morning what we had missed for years.”"), 54, 60, 830, 290, 58, "paper", heading=True, line=0, letters=-1)
    s.text(msg("Client name"), 58, 440, 500, 36, 22, "paper", weight=600)
    s.text(msg("Company"), 58, 470, 500, 34, 20, "paper")

    s = new()
    s.photo("mountain-forest.jpg", 0, 0, 460, 540, .5, .1)
    s.text(msg("Let’s work together"), 504, 44, 420, 220, 62, "title", line=-6, letters=-1)
    for n, line in enumerate(("name@example.com", "+00 000 000 00 00", "example.com")):
        s.text(line, 508, 396 + n * 36, 420, 32, 21, "title", heading=False)
    return slides


DECKS = {"pitch": _pitch, "lesson": _lesson, "quiz": _quiz, "report": _report, "event": _event, "portfolio": _portfolio}
from app.more_templates import MORE_DECKS, MORE_TEMPLATES     # noqa: E402  (they are laid out with the Sheet above)
TEMPLATES.update(MORE_TEMPLATES)
DECKS.update(MORE_DECKS)


def build_template(template_id):
    """All slides of a template, worded in the current interface language."""
    return [sheet.done() for sheet in DECKS[template_id]()]
