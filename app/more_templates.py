"""Six more ready-made presentations. Like those in app/templates.py each has one idea that runs through its slides."""
from PySide6.QtCore import QDate, QLocale

from app.core import msg
from app.templates import Sheet, number, percent

MORE_TEMPLATES = {
    "plan": dict(name="Project plan", description="Goal, timeline, tasks and risks for a team.", theme="harbor", slides=8),
    "meeting": dict(name="Meeting", description="Agenda, topics, decisions and who does what.", theme="linen", slides=7),
    "thesis": dict(name="Thesis defence", description="Question, method, findings and conclusion.", theme="archive", slides=9),
    "launch": dict(name="Product launch", description="One product, shown in big and simple slides.", theme="ember", slides=8),
    "trip": dict(name="Travel album", description="Full-page photos with short captions.", theme="lagoon", slides=8),
    "resume": dict(name="About me", description="Experience, skills and contact for an application.", theme="plum", slides=7),
}


def _month(n):
    return QLocale().standaloneMonthName((QDate.currentDate().month() + n - 1) % 12 + 1, QLocale.FormatType.ShortFormat)


# ---- Project plan: one line runs through every slide, with the marker moving along it ----------------
def _plan():
    slides, steps = [], 8

    def new(title=None):
        s = Sheet("harbor")
        slides.append(s)
        at = round(960 * len(slides) / steps)
        s.block(0, 494, 960, 4, "soft")
        s.block(0, 494, at - 40, 4, "accent")
        s.shape("circle", at - 52, 484, 24, 24, "accent")
        if title is not None:
            s.text(title, 56, 40, 840, 62, 44, "title", letters=-1)
        return s
    s = new()
    s.text(msg("Project name"), 54, 120, 800, 200, 96, "title", line=-10, letters=-3)
    s.text(msg("What we will do, by when and with whom"), 58, 330, 760, 40, 25)
    s.text(msg("Your name"), 58, 420, 420, 34, 20, "title", heading=False, weight=600)

    s = new(msg("The goal"))
    s.text(msg("Say in one sentence what will be different when the project is done."), 56, 132, 800, 190, 48, "accent", line=-2, letters=-1)
    s.text(msg("How we will know"), 58, 356, 400, 32, 21, "title", heading=False, weight=600)
    s.text(msg("Write the figure or the result that shows it worked."), 58, 390, 560, 64, 21)

    s = new(msg("Timeline"))
    first = len(s.items)
    for n in range(6):
        x = 264 + n * 106
        s.text(_month(n), x, 118, 100, 30, 18)
        s.block(x, 152, 2, 300, "soft")
    for n, (what, start, length) in enumerate(((msg("Preparation"), 0, 1.6), (msg("Design"), 1, 1.8), (msg("Building"), 2.2, 2.4), (msg("Testing"), 4, 1.2), (msg("Opening"), 5.1, .8))):
        y = 166 + n * 58
        s.text(what, 56, y + 5, 204, 34, 20, "title", heading=False, weight=600)
        s.block(round(264 + start * 106), y, round(length * 106), 42, "accent" if n == 2 else "title", radius=.5)
    s.together(first)

    s = new(msg("The team"))
    for n in range(4):
        x = 58 + n * 218
        s.shape("circle", x, 136, 148, 148, "accent" if n == 0 else "title")
        s.text("ABCD"[n], x, 170, 148, 84, 60, "paper", heading=True, align="center")
        s.text(msg("Name"), x, 304, 196, 34, 24, "title", heading=False, weight=600)
        s.text(msg("What this person is responsible for"), x, 340, 196, 90, 18, line=2)

    s = new(msg("Tasks"))
    s.table(58, 120, 844, 340, ((msg("Task"), msg("Who"), msg("By when"), msg("Status")),
                                (msg("Describe the first task"), msg("Name"), msg("Date"), msg("Done")),
                                (msg("Describe the second task"), msg("Name"), msg("Date"), msg("In progress")),
                                (msg("Describe the third task"), msg("Name"), msg("Date"), msg("Waiting")),), (.46, .18, .18, .18), 20)

    s = new(msg("What could go wrong"))
    for n, (head, body) in enumerate(((msg("Time"), msg("What could be late, and what we do then.")), (msg("Budget"), msg("What could cost more, and where the reserve is.")),
                                      (msg("People"), msg("Who we cannot do without, and who steps in.")))):
        y = 124 + n * 114
        s.block(58, y, 8, 92, "accent")
        s.text(head, 92, y + 20, 230, 52, 34, "title")
        s.text(body, 340, y + 14, 550, 70, 23, line=2)

    s = new(msg("Budget"))
    s.chart("bar", 48, 112, 560, 350, (msg("Team"), msg("Materials"), msg("Venue"), msg("Reserve")), ((msg("Cost"), (48, 27, 15, 10)),), 17)
    s.text(number(100000), 630, 128, 290, 90, 62, "accent", letters=-2)
    s.text(msg("in total"), 634, 214, 270, 34, 22, "title", heading=False, weight=600)
    s.text(msg("Say what is agreed and what still needs a yes."), 634, 262, 270, 110, 20, line=3)

    s = new()
    s.text(msg("What happens next"), 54, 60, 840, 150, 76, "title", line=-8, letters=-2)
    for n, line in enumerate((msg("Describe the first task"), msg("Describe the second task"), msg("Describe the third task"))):
        s.text(str(n + 1), 58, 246 + n * 68, 50, 54, 40, "accent")
        s.text(line, 118, 254 + n * 68, 740, 42, 27, "title", heading=False)
    return slides


# ---- Meeting: the number of the topic fills the left side ------------------------------------------------
def _meeting():
    slides = []

    def new(mark=None, colour="accent"):
        s = Sheet("linen")
        slides.append(s)
        if mark is not None:
            s.block(0, 0, 300, 540, colour)
            s.text(mark, 0, 98, 300, 326, 230, "paper", heading=True, align="center", letters=-8)
        return s

    def topic(n, minutes):
        s = new(str(n), "accent" if n % 2 else "title")
        s.text(msg("{0} min", minutes), 0, 470, 300, 36, 22, "paper", align="center", weight=600)
        s.text(msg("Topic {0}", n), 344, 44, 560, 80, 54, "title", letters=-1)
        s.text(msg("Say why this is on the table and what has to be decided."), 346, 140, 540, 100, 25, line=4)
        for k, line in enumerate((msg("First key point"), msg("Second key point"), msg("Third key point"))):
            s.block(346, 282 + k * 68, 14, 14, "accent")
            s.text(line, 380, 270 + k * 68, 520, 42, 25, "title", heading=False)
        return s
    s = new()
    s.block(0, 0, 960, 540, "accent")
    s.text(msg("Meeting title"), 54, 60, 820, 290, 100, "paper", heading=True, line=-10, letters=-3)
    s.text(msg("Date and time"), 58, 418, 420, 36, 24, "paper", weight=600)
    s.text(msg("Company or team"), 58, 452, 420, 34, 20, "paper")

    s = new()
    s.text(msg("Agenda"), 54, 40, 500, 80, 56, "title", letters=-1)
    for n, (what, minutes) in enumerate(((msg("Topic {0}", 1), 15), (msg("Topic {0}", 2), 20), (msg("Topic {0}", 3), 10), (msg("Questions?"), 5))):
        y = 140 + n * 90
        s.text(str(n + 1), 56, y - 9, 70, 84, 50, "accent")
        s.text(what, 140, y + 14, 560, 42, 29, "title", heading=False, weight=600)
        s.text(msg("{0} min", minutes), 730, y + 16, 170, 38, 24, align="right")
        s.block(56, y + 74, 848, 2, "soft")
    topic(1, 15)
    topic(2, 20)
    topic(3, 10)

    s = new()
    s.text(msg("Decisions"), 54, 40, 700, 80, 56, "title", letters=-1)
    s.table(56, 140, 848, 340, ((msg("What we decided"), msg("Who"), msg("By when")), (msg("Write the decision here"), msg("Name"), msg("Date")),
                                (msg("Write the decision here"), msg("Name"), msg("Date")), (msg("Write the decision here"), msg("Name"), msg("Date"))),
            (.58, .22, .2), 22)

    s = new()
    s.block(0, 0, 960, 540, "title")
    s.text(msg("Next meeting"), 54, 60, 820, 130, 80, "paper", heading=True, letters=-2)
    s.text(msg("Date and time"), 58, 222, 620, 60, 40, "paper", heading=True)
    s.text(msg("Bring what you promised to finish by then."), 58, 420, 620, 70, 24, "paper")
    return slides


# ---- Thesis defence: a page of a book, with its margin and its page number -------------------------------
def _thesis():
    slides = []

    def new(title=None):
        s = Sheet("archive")
        slides.append(s)
        s.block(120, 0, 2, 540, "accent")
        if len(slides) > 1:
            s.text(str(len(slides)), 40, 470, 56, 36, 22, "accent", align="right")
        if title is not None:
            s.text(title, 160, 44, 740, 66, 44, "title")
        return s
    s = new()
    s.text(msg("The title of your thesis goes here"), 160, 84, 740, 230, 66, "title", line=-2)
    s.text(msg("Your name"), 162, 356, 500, 38, 26, "title", heading=False, weight=600)
    s.text(msg("Department, university"), 162, 394, 600, 34, 21)
    s.text(QDate.currentDate().year(), 162, 450, 300, 34, 21)

    s = new(msg("Contents"))
    for n, part in enumerate((msg("Research question"), msg("Earlier work"), msg("Method"), msg("Findings"), msg("Conclusion"))):
        y = 134 + n * 66
        s.text(part, 160, y, 600, 44, 29, "title", heading=False)
        s.text(str(n + 3), 800, y, 100, 44, 29, "accent", align="right")
        s.block(160, y + 52, 740, 1, "soft")

    s = new(msg("Research question"))
    s.text(msg("Write the question your thesis answers, in one sentence."), 160, 150, 730, 200, 50, "accent", italic=True, line=2)
    s.text(msg("Say in a line or two why nobody has answered it yet."), 162, 388, 640, 80, 23, line=4)

    s = new(msg("Earlier work"))
    s.table(160, 134, 740, 320, ((msg("Author"), msg("Year"), msg("Finding")), (msg("Name"), "2019", msg("What this work showed")),
                                 (msg("Name"), "2021", msg("What this work showed")), (msg("Name"), "2024", msg("What this work showed"))), (.26, .16, .58), 21)

    s = new(msg("Method"))
    for n, (head, body) in enumerate(((msg("Data"), msg("Where it comes from and how much there is.")), (msg("Steps"), msg("What you did with it, in order.")),
                                      (msg("Limits"), msg("What this method cannot show.")))):
        x = 160 + n * 254
        s.block(x, 150, 226, 4, "accent")
        s.text(head, x, 168, 226, 50, 32, "title")
        s.text(body, x, 226, 222, 180, 22, line=5)

    s = new(msg("Findings"))
    s.chart("column", 150, 118, 500, 360, [msg("Group {0}", n) for n in (1, 2, 3, 4)], ((msg("Before"), (42, 38, 45, 40)), (msg("After"), (58, 61, 49, 72))), 16,
            legend=True)["colors"] = ["#C9B5B8", s.t["accent"]]
    s.text(percent(32, "+"), 676, 130, 230, 90, 62, "accent")
    s.text(msg("Say what the figure means for your question."), 678, 226, 224, 160, 22, line=5)

    s = new(msg("What it means"))
    for n, line in enumerate((msg("First key point"), msg("Second key point"), msg("Third key point"))):
        s.text("abc"[n] + ")", 160, 142 + n * 104, 60, 50, 34, "accent", italic=True)
        s.text(line, 226, 146 + n * 104, 660, 80, 29, "title", heading=False)

    s = new(msg("Conclusion"))
    s.text(msg("Answer the question from the third slide in one sentence."), 160, 146, 730, 200, 48, "title", line=2)
    s.text(msg("Name what is still open for the next researcher."), 162, 390, 640, 80, 23, line=4)

    s = new()
    s.text(msg("Thank you"), 160, 130, 740, 130, 92, "title")
    s.text(msg("Questions?"), 162, 268, 600, 56, 36, "accent", italic=True)
    s.text("name@example.com", 162, 450, 600, 34, 21)
    return slides


# ---- Product launch: one disc that grows from slide to slide until it is the page -------------------------
def _launch():
    slides = []

    def new(disc=None, role="accent"):
        s = Sheet("ember")
        slides.append(s)
        if disc:
            x, y, size = disc
            s.shape("circle", x - size // 2, y - size // 2, size, size, role)
        return s
    s = new((480, 176, 60))
    s.text(msg("Something new is coming"), 80, 260, 800, 190, 62, "title", align="center", line=-4, letters=-1)

    s = new((480, 200, 220))
    s.text(msg("Product name"), 60, 324, 840, 142, 92, "title", align="center", letters=-3)
    s.text(msg("What it is, in five words"), 60, 452, 840, 44, 27, align="center")

    s = new((960, 270, 760))
    s.text(msg("Today it is hard."), 54, 56, 500, 230, 74, "title", line=-8, letters=-2)
    s.text(msg("Describe the moment everybody knows and nobody likes."), 58, 380, 460, 110, 25, line=4)

    s = new((960, 270, 1000))
    s.text(msg("With this it is easy."), 44, 56, 400, 230, 62, "title", line=-8, letters=-2)
    s.text(msg("Product name"), 520, 200, 420, 70, 50, "paper", heading=True, align="center")
    s.text(msg("Put a picture of the product here"), 540, 290, 380, 70, 22, "paper", align="center")

    s = new()
    for n, (figure, what) in enumerate((("3×", msg("faster than before")), ("48", msg("hours on one charge")), ("120", msg("grams, no more")))):
        x = 54 + n * 292
        s.shape("circle", x, 110, 260, 260, "accent" if n == 0 else "soft")
        s.text(figure, x, 178, 260, 120, 88, "paper" if n == 0 else "title", heading=True, align="center", letters=-3)
        s.text(what, x, 392, 260, 70, 24, "title", heading=False, align="center", weight=600)

    s = new()
    s.text(msg("Choose yours"), 54, 40, 700, 80, 58, "title", letters=-2)
    for n, (name, price) in enumerate(((msg("Basic"), "199"), (msg("Plus"), "299"), ("Max", "399"))):
        x, chosen = 54 + n * 292, n == 1
        s.block(x, 150, 268, 336, "accent" if chosen else "soft", radius=.05)
        s.text(name, x + 26, 172, 216, 50, 34, "paper" if chosen else "title", heading=True)
        s.text(price, x + 24, 215, 220, 112, 70, "paper" if chosen else "accent", heading=True, letters=-2)
        s.text(msg("For whom, and what is in the box."), x + 26, 340, 216, 120, 21, "paper" if chosen else "body", line=4)

    s = new((480, 270, 1160))
    s.text(msg("On sale from 24 May"), 80, 130, 800, 230, 88, "paper", heading=True, align="center", line=-8, letters=-2)
    s.text("example.com", 80, 404, 800, 50, 30, "paper", align="center", weight=600)

    s = new((480, 176, 60))
    s.text(msg("Thank you"), 80, 260, 800, 130, 84, "title", align="center", letters=-2)
    s.text(msg("Questions?"), 80, 400, 800, 44, 27, align="center")
    return slides


# ---- Travel album: photos to the edge, a paper label on each ----------------------------------------------
def _trip():
    slides = []

    def new():
        s = Sheet("lagoon")
        slides.append(s)
        return s

    def label(s, x, y, wide, place, words):
        first = len(s.items)
        s.block(x, y, wide, 128, "paper")
        s.text(place, x + 24, y + 16, wide - 48, 50, 34, "title")
        s.text(words, x + 25, y + 68, wide - 48, 50, 19)
        s.together(first)
    s = new()
    s.photo("mountain-forest.jpg", 0, 0, 960, 540, .5, .3)
    s.block(54, 250, 520, 236, "paper")
    s.text(msg("Where we went"), 82, 262, 470, 158, 62, "title", line=-8, letters=-1)
    s.text(msg("Country, month and year"), 85, 426, 460, 40, 23)

    s = new()
    s.text(msg("The route"), 54, 40, 700, 80, 56, "title")
    stops = ((150, 390), (350, 230), (570, 330), (790, 180))
    s.items.append({"type": "stroke", "role": "accent", "tool": "pen", "x": 150, "y": 180, "w": 640, "h": 210, "thickness": 4, "smooth": True,
                    "points": [((x - 150) / 640, (y - 180) / 210) for x, y in stops], "font": 36, "opacity": 100, "color": s._colour("accent", None)})
    for n, (x, y) in enumerate(stops):
        s.shape("circle", x - 17, y - 17, 34, 34, "accent")
        over = -100 if n % 2 else 26                 # over a peak, under a valley: clear of the line
        s.text(msg("Stop {0}", n + 1), x - 90, y + over, 180, 38, 25, "title", align="center")
        s.text(msg("Name of the place"), x - 100, y + over + 36, 200, 32, 18, align="center")

    s = new()
    s.photo("alpine-peak.jpg", 0, 0, 960, 540, .5, .4)
    label(s, 54, 368, 460, msg("Stop {0}", 1), msg("What you remember most from here"))

    s = new()
    s.photo("skyline.jpg", 0, 0, 470, 540, .5, .5)
    s.photo("facade.jpg", 490, 0, 470, 540, .5, .5)
    label(s, 250, 206, 460, msg("Stop {0}", 2), msg("What you remember most from here"))

    s = new()
    s.photo("galaxies.jpg", 0, 0, 960, 540, .5, .4)
    label(s, 446, 368, 460, msg("Stop {0}", 3), msg("What you remember most from here"))

    s = new()
    s.block(0, 0, 960, 540, "accent")
    s.text(msg("“The sentence we kept saying all week.”"), 80, 110, 800, 260, 64, "paper", heading=True, align="center", line=2)
    s.text(msg("Who said it, and when"), 80, 420, 800, 40, 24, "paper", align="center")

    s = new()
    s.text(msg("If you go too"), 54, 40, 800, 80, 56, "title")
    for n, (head, body) in enumerate(((msg("When"), msg("The best month and why.")), (msg("Budget"), msg("What a day costs.")), (msg("Do not miss"), msg("The one thing you would do again.")))):
        x = 54 + n * 292
        s.block(x, 150, 268, 320, "soft")
        s.text(head, x + 26, 172, 220, 100, 36, "accent", line=-2)
        s.text(body, x + 26, 330, 218, 120, 23, "title", heading=False, line=4)

    s = new()
    s.photo("alpine-peak.jpg", 520, 40, 400, 460, .5, .5)
    s.text(msg("Until the next trip"), 54, 60, 440, 280, 72, "title", line=-6)
    s.text(msg("Your name"), 58, 440, 420, 40, 24)
    return slides


# ---- About me: a large initial that steps aside ------------------------------------------------------------
def _resume():
    slides = []

    def new(title=None):
        s = Sheet("plum")
        slides.append(s)
        if title is not None:
            s.block(0, 0, 200, 540, "accent")
            s.text("A", 0, 24, 200, 170, 130, "paper", heading=True, align="center")
            s.text(title, 244, 40, 670, 72, 48, "title")
        return s
    s = new()
    s.block(560, 0, 400, 540, "accent")
    s.text("A", 560, 60, 400, 420, 340, "paper", heading=True, align="center")
    s.text(msg("Your name"), 54, 130, 480, 190, 84, "title", line=-10, letters=-1)
    s.text(msg("What you do, in one line"), 58, 344, 460, 70, 25, line=2)

    s = new(msg("In short"))
    s.text(msg("Write three sentences: who you are, what you are good at and what you are looking for."), 246, 140, 650, 230, 36, "title", heading=False, line=6)
    for n, (figure, what) in enumerate((("8", msg("years of work")), ("24", msg("projects")), ("3", msg("languages")))):
        s.text(figure, 246 + n * 224, 392, 200, 72, 56, "accent")
        s.text(what, 248 + n * 224, 462, 204, 34, 20)

    s = new(msg("Experience"))
    year = QDate.currentDate().year()
    s.block(258, 150, 3, 246, "soft")
    for n in range(3):
        y = 140 + n * 118
        s.shape("circle", 249, y + 8, 21, 21, "accent")
        s.text(f"{year - n * 3 - 3} – {year - n * 3}", 296, y, 170, 34, 21, "accent", heading=False, weight=600)
        s.text(msg("Your role, company"), 474, y - 2, 430, 38, 26, "title", heading=False, weight=600)
        s.text(msg("What you did there and what came of it."), 474, y + 36, 430, 60, 19, line=2)

    s = new(msg("Skills"))
    for n, share in enumerate((90, 80, 70, 55)):
        y = 140 + n * 88
        s.text(msg("Skill {0}", n + 1), 246, y, 420, 38, 25, "title", heading=False, weight=600)
        s.block(246, y + 46, 660, 12, "soft", radius=.5)
        s.block(246, y + 46, round(660 * share / 100), 12, "accent", radius=.5)

    s = new(msg("Work I am proud of"))
    for n, photo in enumerate(("facade.jpg", "skyline.jpg")):
        x = 246 + n * 340
        s.photo(photo, x, 134, 316, 240)
        s.text(msg("Project {0}", n + 1), x, 390, 316, 40, 27, "title")
        s.text(msg("One line about your part in it."), x, 430, 312, 60, 20)

    s = new(msg("Education"))
    s.table(246, 140, 660, 250, ((msg("Year"), msg("School"), msg("Subject")), (year - 9, msg("Name of the school"), msg("Subject")),
                                 (year - 13, msg("Name of the school"), msg("Subject"))), (.18, .46, .36), 21)
    s.text(msg("Courses and certificates"), 246, 418, 660, 34, 22, "title", heading=False, weight=600)
    s.text(msg("List them in one line."), 246, 452, 660, 34, 20)

    s = new()
    s.block(0, 0, 960, 540, "accent")
    s.text(msg("Let’s talk"), 54, 70, 800, 180, 120, "paper", heading=True, letters=-2)
    for n, line in enumerate(("name@example.com", "+00 000 000 00 00", "example.com")):
        s.text(line, 60, 366 + n * 40, 600, 36, 25, "paper", weight=600)
    return slides


MORE_DECKS = {"plan": _plan, "meeting": _meeting, "thesis": _thesis, "launch": _launch, "trip": _trip, "resume": _resume}
