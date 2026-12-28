"""How a contest looks: the question with its answer tiles, and the pages over the slide (joining, the
scoreboard, the podium). They stand on the slide's own background, in the question's typeface and colour.
app/contest.py says what is happening."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainterPath, QPen, QPolygonF

from app import formula
from app.contest import (
    BOARD_ROWS, BOARD_TIMES, CONFETTI_END, MANY, PODIUM_STEPS, TEAM_COUNTS, TEAMS, choices_of, kind_of, rights_of, seconds_of,
)
from app.core import msg

# One colour for each answer, the same on the phones (docs/v/vote.css); white reads well on all of them.
TILES = ("#cf3a14", "#1c6acb", "#96600a", "#08776c", "#7446bd", "#b92d6b")
PLAIN = "#46505c"                                     # choices that stand in another order on every phone have no colour
RIGHT = QColor("#14804a")
PLACES = ("#e0a11b", "#8b97a6", "#b26a3c")           # first, second, third
FLAG = Qt.AlignmentFlag


def ease_out(t):
    return 1 - (1 - max(0.0, min(1.0, t))) ** 3


def ease_both(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def spring(t):
    """0 to 1 with a small overshoot."""
    t = max(0.0, min(1.0, t))
    return 1 + 2.1 * (t - 1) ** 3 + 1.1 * (t - 1) ** 2


def faded(colour, share):
    colour = QColor(colour)
    colour.setAlphaF(max(0.0, min(1.0, colour.alphaF() * share)))
    return colour


def on(colour):
    """What reads on a colour: white, or near black on a light one."""
    from app.window.deck_tools import contrast
    return QColor("#ffffff") if contrast(QColor("#ffffff"), QColor(colour)) >= 3 else QColor("#15171a")


def face(family, size, weight=600):
    from app.font_fallback import qfont
    font = qfont(family)
    font.setPixelSize(max(1, round(size)))
    font.setWeight(QFont.Weight(weight))
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


def number(value):
    from PySide6.QtCore import QLocale
    return QLocale().toString(int(round(value)))


def write(p, box, text, font, colour, align=FLAG.AlignCenter, wrap=False):
    text = str(text)
    if formula.has_formula(text):
        across = 1 if align & FLAG.AlignRight else .5 if align & FLAG.AlignHCenter else 0
        formula.Sentence.inside(text, font, box, wrap=wrap).draw(p, box, colour, across, 0 if align & FLAG.AlignTop else .5)
        return
    p.setFont(font)
    p.setPen(QColor(colour))
    if not wrap:
        text = QFontMetricsF(font).elidedText(text, Qt.TextElideMode.ElideRight, box.width() + .5)
    p.drawText(box, int(align) | (int(Qt.TextFlag.TextWordWrap) if wrap else int(Qt.TextFlag.TextSingleLine)), text)


def fitted(family, text, box, largest, weight=600, smallest=.45):
    """The largest font in which the words stay inside the box, over as many lines as fit; no word is cut."""
    size = largest
    while size > largest * smallest:
        font = face(family, size, weight)
        if formula.has_formula(text):
            made = formula.Sentence(text, font, box.width())
            if made.height <= box.height() and made.widest <= box.width():
                return font
            size *= .93
            continue
        metrics = QFontMetricsF(font)
        area = metrics.boundingRect(QRectF(0, 0, box.width(), 1e5), int(Qt.TextFlag.TextWordWrap), text)
        if area.height() <= box.height() and max((metrics.horizontalAdvance(word) for word in text.split()), default=0) <= box.width():
            return font
        size *= .93
    return face(family, largest * smallest, weight)


def slab(p, box, colour, radius):
    path = QPainterPath()
    path.addRoundedRect(box, radius, radius)
    p.fillPath(path, QColor(colour))


def tick(p, box, colour, width):
    pen = QPen(QColor(colour), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPolyline(QPolygonF([QPointF(box.left() + box.width() * .16, box.top() + box.height() * .54),
                              QPointF(box.left() + box.width() * .4, box.top() + box.height() * .76),
                              QPointF(box.left() + box.width() * .84, box.top() + box.height() * .26)]))


# ----- the question ------------------------------------------------------------------------------------------
def paint_question(p, item, hub=None):
    """The question, its time and one tile for each answer. Without a show: as it will begin."""
    from app.poll_items import LETTERS, vote_address
    x, y, w, h = (float(item[k]) for k in "xywh")
    unit = min(w / 16, h / 9)
    family, ink = item.get("font_family") or "Segoe UI", QColor(item.get("color", "#1f2328"))
    accent, options = QColor(item.get("bar") or "#ea3d14"), choices_of(item)
    state = hub.asked.get(item.get("poll_id")) if hub is not None else None
    step = state["state"] if state else ""
    p.save()
    p.setRenderHint(p.RenderHint.Antialiasing)

    # The time, at the top right: a ring that runs out.
    side = unit * 2.1
    ring = QRectF(x + w - side, y, side, side).adjusted(unit * .12, unit * .12, -unit * .12, -unit * .12)
    seconds = state["seconds"] if state else seconds_of(item)
    ready = step in ("asking", "ready")
    ahead = max(0.0, state["starts"] - hub.now()) if step == "ready" else 0.0
    if step not in ("closing", "closed"):
        left = hub.left() if state and state is hub.current else seconds or None
        hurry = step in ("open", "over") and left is not None and left <= 5
        tone = QColor("#d92d2d") if hurry else accent
        if seconds or ready:
            share = 1.0 if left is None or ready else left / max(1, seconds)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(faded(ink, .14), unit * .2))
            p.drawEllipse(ring)
            if share > 0:
                p.setPen(QPen(tone, unit * .2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawArc(ring, 90 * 16, round(share * 360 * 16))
            if seconds:
                write(p, ring, math.ceil((seconds if left is None or ready else left) - .001), face(family, unit * .92, 700),
                      tone if hurry else ink)
    title = QRectF(x, y, w - side - unit * .5, unit * 2.3)
    question = str(item.get("question") or "").strip() or str(msg("Your question"))
    write(p, title, question, fitted(family, question, title, unit * .95, 700), ink, FLAG.AlignLeft | FLAG.AlignVCenter, True)

    foot = QRectF(x, y + h - unit * .62, w, unit * .62)
    area = QRectF(x, title.bottom() + unit * .3, w, foot.top() - title.bottom() - unit * .55)
    if kind_of(item) == MANY:
        write(p, QRectF(x, area.top() - unit * .25, w, unit * .8), msg("More than one answer is right"), face(family, unit * .5), ink,
              FLAG.AlignLeft | FLAG.AlignVCenter)
        area.setTop(area.top() + unit * .75)
    if ready:
        _get_ready(p, area, unit, family, ink, accent, ahead)
    elif item.get("typed"):
        _typed(p, area, unit, family, ink, options, step == "closed")
    else:
        _tiles(p, area, unit, family, ink, item, options, LETTERS, state if step == "closed" else None)
    small, muted = face(family, unit * .4, 400), faded(ink, .72)
    if hub is not None and state:
        if hub.offline:
            write(p, foot, msg("No internet connection"), small, muted, FLAG.AlignLeft | FLAG.AlignVCenter)
        elif hub.code and step != "closed":
            address = vote_address().replace("https://", "").rstrip("/")
            write(p, foot.adjusted(0, 0, -w * .3, 0), f"{address}  ·  {hub.code}", small, muted, FLAG.AlignLeft | FLAG.AlignVCenter)
        if not ready:
            text = (msg("{0} of {1} got it right", state["right"], state["answered"]) if step == "closed" and state.get("counts") is not None
                    else msg("Time is up") if step in ("over", "closing") and state["seconds"] and not hub.left()
                    else msg("{0} of {1} answered", state["answered"], len(hub.players)) if step != "closed" else "")
            write(p, foot, text, face(family, unit * .44, 600), ink, FLAG.AlignRight | FLAG.AlignVCenter)
    p.restore()


def _get_ready(p, area, unit, family, ink, accent, ahead):
    """3, 2, 1: each figure lands and fades into the next."""
    if not 0 < ahead <= 3:
        write(p, area, msg("Get ready"), face(family, unit * 1.1, 700), ink)
        return
    figure, gone = math.ceil(ahead), math.ceil(ahead) - ahead
    p.save()
    p.translate(area.center())
    size = 1.35 - .35 * ease_out(gone / .28)
    p.scale(size, size)
    p.setOpacity(p.opacity() * min(1.0, gone / .12) * (1 - max(0.0, gone - .8) / .2 * .7))
    reach = min(area.height() * .46, unit * 2.4)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(accent)
    p.drawEllipse(QPointF(0, 0), reach, reach)
    write(p, QRectF(-reach, -reach, reach * 2, reach * 2), figure, face(family, reach * 1.15, 700), on(accent))
    p.restore()


def _typed(p, area, unit, family, ink, accepted, told):
    """Nothing to choose from: a line to write on; then the right answer."""
    box = QRectF(area.x(), 0, area.width(), min(area.height() * .62, unit * 2.6))
    box.moveCenter(area.center())
    if not told:
        p.setPen(QPen(faded(ink, .35), unit * .06))
        p.setBrush(faded(ink, .06))
        p.drawRoundedRect(box, unit * .1, unit * .1)
        inner, words = box.adjusted(unit * .6, 0, -unit * .6, 0), str(msg("Type the answer on your phone"))
        write(p, inner, words, fitted(family, words, inner, unit * .8, 400), faded(ink, .75), FLAG.AlignCenter, True)
        return
    slab(p, box, RIGHT, unit * .1)
    badge, words = unit * 1.0, " / ".join(accepted)
    mark = QRectF(box.x() + unit * .5, box.center().y() - badge / 2, badge, badge)
    slab(p, mark, QColor(255, 255, 255, 46), unit * .08)
    tick(p, mark.adjusted(badge * .14, badge * .14, -badge * .14, -badge * .14), "#ffffff", badge * .13)
    label = QRectF(mark.right() + unit * .5, box.y() + unit * .15, box.right() - mark.right() - unit * 1.0, box.height() - unit * .3)
    write(p, label, words, fitted(family, words, label, unit * 1.3, 700, .3), "#ffffff", FLAG.AlignLeft | FLAG.AlignVCenter, True)


def _tiles(p, area, unit, family, ink, item, options, letters, result):
    rights, shuffled = rights_of(item), bool(item.get("shuffle"))
    rows, gap = math.ceil(len(options) / 2), unit * .24
    wide, tall = (area.width() - gap) / 2, (area.height() - gap * (rows - 1)) / rows
    counts = (result.get("counts") if result else None) or [0] * len(options)
    total = result["answered"] if result else 0          # with several right answers one phone counts in more than one
    badge = min(tall * .56, unit * 1.0)
    room = QRectF(0, 0, wide - badge - unit * 2.1, tall - unit * .3)      # with room for the count that comes later
    size = min(fitted(family, text, room, min(unit * .74, tall * .42)).pixelSize() for text in options)
    for i, text in enumerate(options):
        alone = i == len(options) - 1 and len(options) % 2
        box = QRectF(area.x() + (i % 2) * (wide + gap), area.y() + (i // 2) * (tall + gap), area.width() if alone else wide, tall)
        right, colour = i in rights, QColor(PLAIN if shuffled else TILES[i])
        if result:
            colour = RIGHT if right else faded(ink, .1)
        slab(p, box, colour, unit * .1)
        words = QColor("#ffffff") if not result or right else faded(ink, .75)
        if result and total and not right:             # how many fell for it, as a line along the foot
            share = min(1.0, counts[i] / total)
            p.fillRect(QRectF(box.x(), box.bottom() - unit * .12, box.width() * share, unit * .12), faded(ink, .35))
        mark = QRectF(box.x() + unit * .3, box.center().y() - badge / 2, badge, badge)
        if shuffled and not (result and right):
            mark.setWidth(0)
        else:
            slab(p, mark, QColor(255, 255, 255, 46) if not result or right else faded(ink, .1), unit * .08)
        if shuffled and not (result and right):
            pass
        elif result and right:
            tick(p, mark.adjusted(badge * .14, badge * .14, -badge * .14, -badge * .14), "#ffffff", badge * .13)
        else:
            write(p, mark, letters[i], face(family, badge * .58, 700), words)
        label = QRectF(mark.right() + unit * .3, box.y(), box.right() - mark.right() - unit * 1.7, tall)
        write(p, label, text, face(family, size), words, FLAG.AlignLeft | FLAG.AlignVCenter, True)
        if result and result.get("counts") is not None:
            write(p, QRectF(box.right() - unit * 1.5, box.y(), unit * 1.2, tall), counts[i], face(family, unit * .62, 700), words,
                  FLAG.AlignRight | FLAG.AlignVCenter)


# ----- the pages over the slide ------------------------------------------------------------------------------
def page_colours(canvas, item):
    """(paper, ink): the slide's background under the page and what reads on it."""
    from app.backgrounds import base_color
    from app.window.deck_tools import contrast
    paper = base_color(canvas.background_style, canvas.background)
    sample = getattr(canvas, "_background_sample", None)
    if canvas.background_image and sample is not None and not sample.isNull():
        paper = sample.scaled(1, 1, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation).pixelColor(0, 0)
    ink = QColor(item.get("color", "#1f2328"))
    if contrast(ink, paper) < 5:
        ink = max((QColor("#15171a"), QColor("#ffffff")), key=lambda c: contrast(c, paper))
    return paper, ink


def paint_page(p, canvas, hub):
    """The joining page, the scoreboard or the podium, over the slide's background."""
    item, w, h = hub.item, float(canvas.slide_w), float(canvas.slide_h)
    if item is None:
        return
    paper, ink = page_colours(canvas, item)
    hub.spots, hub.team_spots, hub.team_cells = [], [], []                    # what can be tapped is what is drawn now
    p.save()
    p.setRenderHint(p.RenderHint.Antialiasing)
    if canvas.background_image or canvas.backdrop_count():        # a photograph steps back behind the names
        p.fillRect(QRectF(0, 0, w, h), faded(paper, .86))
    look = dict(ink=ink, paper=paper, accent=QColor(item.get("bar") or "#ea3d14"), family=item.get("font_family") or "Segoe UI",
                unit=min(w / (32 if w >= h else 24), h / 18), box=QRectF(0, 0, w, h), tall=h > w)
    {"lobby": _lobby, "board": _board, "podium": _podium}[hub.scene](p, hub, look)
    p.restore()


def _lobby(p, hub, look):
    from app.poll_items import vote_address
    from app.qr import paint_qr
    u, ink, family = look["unit"], look["ink"], look["family"]
    page = look["box"].adjusted(u * 1.6, u * 1.5, -u * 1.6, -u * 1.3)
    if look["tall"]:
        side = min(page.width() * .5, page.height() * .26)
        card = QRectF(page.center().x() - side / 2, page.top(), side, side)
        words = QRectF(page.left(), card.bottom() + u * .6, page.width(), u * 4.6)
        names = QRectF(page.left(), words.bottom() + u * .8, page.width(), page.bottom() - words.bottom() - u * .8)
    else:
        side = min(page.width() * .34, page.height() * .62)
        card = QRectF(page.left(), page.top(), side, side)
        words = QRectF(page.left(), card.bottom() + u * .6, side, page.bottom() - card.bottom() - u * .6)
        names = QRectF(card.right() + u * 1.7, page.top(), page.right() - card.right() - u * 1.7, page.height())
    slab(p, card, "#ffffff", u * .15)
    p.setPen(QPen(QColor(0, 0, 0, 30), max(.5, u * .04)))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(card, u * .15, u * .15)
    inner = card.adjusted(u * .6, u * .6, -u * .6, -u * .6)
    if hub.code:
        paint_qr(p, inner, vote_address(hub.code), "#111111", "#ffffff")
    else:
        write(p, inner, msg("No internet connection") if hub.offline else msg("Connecting…"), face(family, u * .8), "#5b6068",
              FLAG.AlignCenter, True)
    write(p, QRectF(words.x(), words.y(), words.width(), u * 1.0), vote_address().replace("https://", "").rstrip("/"),
          fitted(family, vote_address().replace("https://", "").rstrip("/"), QRectF(0, 0, words.width(), u), u * .78, 400), faded(ink, .75))
    if hub.code:
        write(p, QRectF(words.x(), words.y() + u * .9, words.width(), u * 2.7), hub.code, face(family, u * 2.3, 700), ink)

    count = len(hub.players)
    write(p, QRectF(names.x(), names.y(), names.width(), u * 2), msg("Join the contest"), face(family, u * 1.5, 700), ink,
          FLAG.AlignLeft | FLAG.AlignVCenter)
    if count:
        write(p, QRectF(names.x(), names.y(), names.width(), u * 2), f"{number(count)} / {hub.places}" if hub.places else number(count), face(family, u * 1.5, 700), look["accent"],
              FLAG.AlignRight | FLAG.AlignVCenter)
    grid = QRectF(names.x(), names.y() + u * 2.7, names.width(), names.height() - u * 2.7)
    if hub.code:
        _team_counts(p, hub, look, QRectF(grid.x(), grid.bottom() - u * 1.4, grid.width(), u * 1.4))
        grid.setBottom(grid.bottom() - u * 2)
    if not count and not hub.teams:
        write(p, QRectF(grid.x(), grid.y(), grid.width(), u * 4), msg("Scan the code and type a nickname"), face(family, u * .85, 400),
              faded(ink, .75), FLAG.AlignLeft | FLAG.AlignTop, True)
        return
    players = sorted(hub.players, key=lambda player: player["id"])
    if not hub.teams:
        _names(p, hub, look, [(grid, players)])
        return
    teams, across = len(hub.teams), 2 if len(hub.teams) in (2, 4) else 3
    marked = next((player for player in players if player["id"] == hub.picked_name), None)
    down, gap, areas = math.ceil(teams / across), u * .6, []
    wide, tall = (grid.width() - gap * (across - 1)) / across, (grid.height() - gap * (down - 1)) / down
    for n, team in enumerate(hub.teams):
        cell = QRectF(grid.x() + n % across * (wide + gap), grid.y() + n // across * (tall + gap), wide, tall)
        name, colour = TEAMS[n]
        hub.team_cells.append((cell, n))
        head = QRectF(cell.x(), cell.y(), wide, u * 1.4)
        slab(p, head, colour, u * .12)
        inside = head.adjusted(u * .45, 0, -u * .45, 0)
        words = inside.adjusted(0, 0, -u * 1.5, 0)
        write(p, words, msg(name), fitted(family, str(msg(name)), words, u * .8, 700), on(colour), FLAG.AlignLeft | FLAG.AlignVCenter)
        if marked is not None and marked.get("team") != n:    # the marked name can go here
            p.setPen(QPen(ink, u * .1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(head.adjusted(-u * .16, -u * .16, u * .16, u * .16), u * .2, u * .2)
        write(p, inside, number(team["players"]), face(family, u * .8, 700), on(colour), FLAG.AlignRight | FLAG.AlignVCenter)
        areas.append((cell.adjusted(0, u * 1.75, 0, 0), [player for player in players if player.get("team") == n]))
    _names(p, hub, look, areas)


def _team_counts(p, hub, look, line):
    """How many teams: a row to tap. With teams, also to deal them out again and to lock them."""
    u, ink, family, label = look["unit"], look["ink"], look["family"], str(msg("Teams"))
    while True:                                           # a long language gets a slightly smaller row
        font = face(family, u * .7)
        metrics = QFontMetricsF(font)
        first = max(line.height(), metrics.horizontalAdvance(str(msg("Off"))) + u * .9)
        need = metrics.horizontalAdvance(label) + u * .7 + first + 7 * line.height() + 6 * u * .2 + u * .5
        if need <= line.width() or u < look["unit"] * .6:
            break
        u *= .96
        line = QRectF(line.x(), line.center().y() - u * .7, line.width(), u * 1.4)
    write(p, line, label, font, faded(ink, .75), FLAG.AlignLeft | FLAG.AlignVCenter)
    x = line.x() + metrics.horizontalAdvance(label) + u * .7
    for count in TEAM_COUNTS:
        words = str(count or msg("Off"))
        box = QRectF(x, line.y(), max(line.height(), metrics.horizontalAdvance(words) + u * .9), line.height())
        chosen = count == hub.team_count
        slab(p, box, look["accent"] if chosen else faded(ink, .1), u * .12)
        write(p, box, words, font, on(look["accent"]) if chosen else ink)
        hub.team_spots.append((box, count))
        x = box.right() + u * .2
    if not hub.team_count:
        return
    x += u * .3
    for what in ("shuffle", "lock"):
        box = QRectF(x, line.y(), line.height(), line.height())
        chosen = what == "lock" and hub.team_lock
        slab(p, box, look["accent"] if chosen else faded(ink, .1), u * .12)
        _sign(p, box, what, on(look["accent"]) if chosen else ink, chosen)
        hub.team_spots.append((box, what))
        x = box.right() + u * .2


def _sign(p, box, what, colour, closed):
    """Two arrows that cross, or a padlock, drawn on a field of 24."""
    p.save()
    p.translate(box.topLeft())
    p.scale(box.width() / 24, box.height() / 24)
    p.setPen(QPen(QColor(colour), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    if what == "shuffle":
        for a, b in ((8.2, 15.8), (15.8, 8.2)):
            path.moveTo(5.5, a)
            path.cubicTo(11.5, a, 11, b, 17.8, b)
            path.moveTo(15.6, b - 2.4)
            path.lineTo(18.2, b)
            path.lineTo(15.6, b + 2.4)
    else:
        path.addRoundedRect(QRectF(6.8, 11, 10.4, 7.6), 1, 1)
        path.moveTo(9, 11)
        path.lineTo(9, 8.6)
        path.arcTo(QRectF(9, 5.4, 6, 6.2), 180, -180)
        path.lineTo(15, 11 if closed else 8.8)
    p.drawPath(path)
    p.restore()


def _names(p, hub, look, areas):
    """Every name on its own tile, in rows, as large as they all fit; each lands as it comes in.
    `areas`: [(where, the players there)], all in one size."""
    u, ink, family = look["unit"], look["ink"], look["family"]
    size = u * 1.15
    while True:
        font = face(family, size)
        metrics, pad, tall, gap = QFontMetricsF(font), size * .62, size * 1.95, size * .34
        placed, fits = [], True
        for grid, players in areas:
            x, y = 0.0, 0.0
            for player in players:
                wide = min(grid.width(), metrics.horizontalAdvance(player["name"]) + pad * 2)
                if x and x + wide > grid.width():
                    x, y = 0.0, y + tall + gap
                box = QRectF(grid.x() + x, grid.y() + y, wide, tall)
                if box.bottom() > grid.bottom() + 1:
                    fits = False
                else:
                    placed.append((player, box))
                x += wide + gap
        if fits or size < u * .4:
            break
        size *= .94
    now = hub.now()
    for player, box in placed:
        hub.spots.append((box, player["id"]))
        grown = spring((now - hub.seen.get(player["id"], 0)) / .4)
        marked = player["id"] == hub.picked_name
        p.save()
        p.translate(box.center())
        p.scale(grown, grown)
        p.translate(-box.center())
        slab(p, box, QColor("#d92d2d") if marked else faded(ink, .1), size * .12)
        write(p, box.adjusted(pad * .8, 0, -pad * .8, 0), player["name"], font, "#ffffff" if marked else ink)
        if marked:                                     # the next tap takes it out
            badge = QRectF(0, 0, size * 1.05, size * 1.05)
            badge.moveCenter(box.topRight() + QPointF(-size * .12, size * .12))
            p.setPen(QPen(QColor("#d92d2d"), size * .1))
            p.setBrush(QColor("#ffffff"))
            p.drawEllipse(badge)
            _cross(p, badge, size * .19, "#d92d2d")
        p.restore()


def _cross(p, box, arm, colour="#ffffff"):
    p.setPen(QPen(QColor(colour), arm * .43, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for way in (1, -1):
        p.drawLine(box.center() + QPointF(-arm, -arm * way), box.center() + QPointF(arm, arm * way))


def _board(p, hub, look):
    """The best players: first as they stood, then their points count up, then they change places."""
    u, ink, family, accent = look["unit"], look["ink"], look["family"], look["accent"]
    page = look["box"].adjusted(u * 1.6, u * 1.3, -u * 1.6, -u * 1.1)
    stand, count, move = BOARD_TIMES
    age = hub.age()
    filled, moved = ease_both((age - stand) / count), ease_both((age - stand - count) / move)
    write(p, QRectF(page.x(), page.y(), page.width(), u * 2), msg("Scoreboard"), face(family, u * 1.5, 700), ink,
          FLAG.AlignLeft | FLAG.AlignVCenter)
    total = len(hub.players)
    write(p, QRectF(page.x(), page.y(), page.width(), u * 2), msg("{0} players", total), face(family, u * .8, 400), faded(ink, .75),
          FLAG.AlignRight | FLAG.AlignVCenter)
    rows = QRectF(page.x(), page.y() + u * 2.5, page.width(), page.height() - u * 2.5)
    fit = BOARD_ROWS if not look["tall"] else 10          # a tall slide has room for more of them
    if hub.teams:                                         # few rows: larger ones
        fit = max(3, len(hub.teams))
    step = min(rows.height() / fit, u * (3.9 if hub.teams else 3.2))
    tall = step * .84
    players, before = hub.standing()                      # or the teams, in their colours
    last = len(players)
    was = {player["id"]: n for n, player in enumerate(before)}
    best = max(1, max((player["score"] for player in players), default=1))
    everyone = accent
    p.save()
    p.setClipRect(QRectF(0, rows.top() - 1, look["box"].width(), step * (fit - .1)))
    # Those on their way down are drawn first, so the climbers pass in front of them.
    order = sorted(enumerate(players), key=lambda pair: was.get(pair[1]["id"], last) - pair[0])
    for place, player in order:
        old, accent = was.get(player["id"], last), QColor(player.get("colour") or everyone)
        if min(place, old) >= fit:
            continue
        spot = min(old, fit + .3) + (min(place, fit + .3) - min(old, fit + .3)) * moved
        box = QRectF(rows.x(), rows.y() + spot * step, rows.width(), tall)
        gain = player["gain"]
        score = player["score"] - gain + gain * filled
        first = player.get("place", place + 1) == 1 and moved >= 1
        climbing = old > place and 0 < moved < 1
        ground = _over(look["paper"], ink, .15 if climbing else .09)
        slab(p, box, ground, u * .12)
        bar = QRectF(box.x(), box.y(), box.width() * (.1 + .9 * score / best) if score else 0, tall)
        if bar.width():
            slab(p, bar, accent if first else _over(ground, accent, .24), u * .12)
            if first:
                bar = box
        words = on(accent) if first else ink
        shown = player["place"] if "place" in player and moved >= 1 else round(old + (place - old) * moved) + 1
        medal = QRectF(box.x() + tall * .2, box.y() + tall * .16, tall * .68, tall * .68)
        if place < fit and not hub.teams:
            hub.spots.append((box, player["id"]))
        if player["id"] == hub.picked_name and not hub.teams:            # the next tap takes it out
            slab(p, medal, QColor("#d92d2d"), u * .12)
            _cross(p, medal, tall * .16)
        elif hub.teams:
            slab(p, medal, words if first else accent, u * .12)
            write(p, medal, shown, face(family, tall * .4, 700), accent if first else on(accent))
        elif shown <= 3 and player["score"]:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(words if first else QColor(PLACES[shown - 1]))
            p.drawEllipse(medal)
            write(p, medal, shown, face(family, tall * .4, 700), accent if first else "#15171a")
        else:
            write(p, medal, shown, face(family, tall * .4, 700), faded(words, .8))
        figures = face(family, tall * .46, 700)
        room = QFontMetricsF(figures).horizontalAdvance(number(best)) + u * .4
        write(p, QRectF(box.right() - room - u * .5, box.y(), room, tall), number(score), figures, words, FLAG.AlignRight | FLAG.AlignVCenter)
        extra = box.right() - room - u * .9
        if gain and age > stand * .4:
            slot = QRectF(extra - u * 3.6, box.y(), u * 3.6, tall)
            p.setOpacity(min(1.0, (age - stand * .4) / .25) * (1 - .35 * moved))
            write(p, slot, f"+{number(gain)}", face(family, tall * .36, 600), words, FLAG.AlignRight | FLAG.AlignVCenter)
            p.setOpacity(1)
        name = QRectF(medal.right() + u * .5, box.y(), extra - u * 3.9 - medal.right(), tall)
        font = face(family, tall * .46)
        write(p, name, player["name"], font, words, FLAG.AlignLeft | FLAG.AlignVCenter)
        if player.get("streak", 0) >= 3 and moved > 0:
            begin = name.x() + min(name.width() - u * 4, QFontMetricsF(font).horizontalAdvance(player["name"]) + u * .5)
            tag = QRectF(begin, box.center().y() - tall * .2, u * 3.4, tall * .4)
            p.setOpacity(moved)
            slab(p, tag, faded(words, .2) if first else faded(accent, .22), tag.height() * .16)
            write(p, tag, msg("{0} in a row", player["streak"]), face(family, tall * .24, 600), words)
            p.setOpacity(1)
    p.restore()


def _over(paper, ink, share):
    """The ink laid thinly on the paper, as one solid colour: rows that pass each other do not show through."""
    a, b = QColor(paper), QColor(ink)
    return QColor(*(round(x + (y - x) * share) for x, y in ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


def _podium(p, hub, look):
    u, ink, family = look["unit"], look["ink"], look["family"]
    page = look["box"].adjusted(u * 1.6, u * 1.2, -u * 1.6, 0)
    age, everyone = hub.age(), hub.standing()[0]
    players = [player for player in everyone if player["score"]] or everyone
    rest = [(player.get("place", n), player) for n, player in enumerate(players[3:8], 4)]
    if hub.teams:                                         # beside the teams, the best players of all
        rest += [(None, None)] + [(n, player) for n, player in enumerate(hub.players[:3], 1) if player["score"]]
        rest = rest if rest[-1][1] else rest[:-1]
    beside = bool(rest) and not look["tall"]
    stage = QRectF(page.x(), page.y(), page.width() * (.66 if beside else 1), page.height())
    wide, gap = min(stage.width() / 3.25, u * 8.2), u * .35
    left = stage.center().x() - wide * 1.5 - gap
    floor = look["box"].bottom()
    if rest and look["tall"]:
        floor -= u * 1.5 * len(rest) + u * 1.6
    room = floor - stage.top()
    heights = (room * .6, room * .48, room * .38)
    for place, column, starts in ((2, 2, PODIUM_STEPS[0]), (1, 0, PODIUM_STEPS[1]), (0, 1, PODIUM_STEPS[2])):
        if place >= len(players):
            continue
        rise = ease_out((age - starts) / .9)
        if rise <= 0:
            continue
        player = players[place]
        shared = player.get("place", place + 1) - 1       # two teams with the same points stand equally high
        tall = heights[shared] * rise
        block = QRectF(left + column * (wide + gap), floor - tall, wide, tall)
        colour = QColor(player.get("colour") or PLACES[place])
        path = QPainterPath()
        path.addRoundedRect(block.adjusted(0, 0, 0, u), u * .15, u * .15)
        p.save()
        p.setClipRect(QRectF(block.x() - 1, block.y() - 1, wide + 2, tall + 1))
        p.fillPath(path, colour)
        write(p, QRectF(block.x(), block.y() + u * .5, wide, u * 3.2), shared + 1, face(family, u * (3 if shared == 0 else 2.5), 700), on(colour) if hub.teams else "#15171a")
        write(p, QRectF(block.x(), block.y() + u * 3.7, wide, u * 1.2), number(player["score"]), face(family, u * .95, 600),
              on(colour) if hub.teams else "#15171a")
        p.restore()
        shown = ease_out((age - starts - .55) / .4)
        if shown > 0:
            p.setOpacity(shown)
            label = QRectF(block.x() - gap * .3, block.y() - u * 2.1 - (1 - shown) * u * .6, wide + gap * .6, u * 1.8)
            font = fitted(family, player["name"], QRectF(0, 0, label.width(), u * 1.8), u * (1.5 if shared == 0 else 1.2), 700, .5)
            write(p, label, player["name"], font, ink)
            if shared == 0:
                _star(p, QPointF(block.center().x(), label.top() - u * 1.0), u * 1.05 * spring((age - starts - .7) / .5), PLACES[0])
            p.setOpacity(1)
    listed = ease_out((age - PODIUM_STEPS[2] - .9) / .6)
    if rest and listed > 0:
        p.setOpacity(listed)
        line = u * 1.5 if look["tall"] else u * 1.75
        aside = u * (1.4 if hub.teams else .8)
        area = QRectF(stage.right() + aside, page.center().y() - line * len(rest) / 2, page.right() - stage.right() - aside, line) \
            if beside else QRectF(page.x() + page.width() * .12, floor + u * .7, page.width() * .76, line)
        for n, (place, player) in enumerate(rest):
            row = area.translated(0, n * line)
            if player is None:
                write(p, row, msg("Best players"), face(family, u * .7), faded(ink, .75), FLAG.AlignLeft | FLAG.AlignVCenter)
                continue
            if hub.teams:                                 # a strip in the team's colour
                strip = player.get("colour") or (TEAMS[player["team"]][1] if player.get("team") is not None else None)
                if strip:
                    slab(p, QRectF(row.x() - u * .45, row.y() + line * .22, u * .18, line * .56), strip, u * .05)
            write(p, QRectF(row.x(), row.y(), u * 1.2, line), place, face(family, u * .8, 700), faded(ink, .7), FLAG.AlignLeft | FLAG.AlignVCenter)
            write(p, row.adjusted(u * 1.4, 0, -u * 3.2, 0), player["name"], face(family, u * .85), ink, FLAG.AlignLeft | FLAG.AlignVCenter)
            write(p, row, number(player["score"]), face(family, u * .85, 400), ink, FLAG.AlignRight | FLAG.AlignVCenter)
        p.setOpacity(1)
    if PODIUM_STEPS[2] + .5 < age < CONFETTI_END:
        _confetti(p, look, age - PODIUM_STEPS[2] - .5)


def _star(p, centre, reach, colour):
    if reach <= 0:
        return
    points = [QPointF(centre.x() + math.sin(n * math.pi / 5) * reach * (1 if n % 2 == 0 else .46),
                      centre.y() - math.cos(n * math.pi / 5) * reach * (1 if n % 2 == 0 else .46)) for n in range(10)]
    p.setPen(QPen(QColor(colour), reach * .16, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(QColor(colour))
    p.drawPolygon(QPolygonF(points))


def _confetti(p, look, age):
    """Paper from both sides: the same flight every time, worked out from the moment alone."""
    u, box = look["unit"], look["box"]
    span = CONFETTI_END - PODIUM_STEPS[2] - .5
    p.setPen(Qt.PenStyle.NoPen)
    for n in range(110):
        a, b, c = ((n * k % 97) / 97 for k in (37, 59, 83))
        side = -1 if n % 2 else 1
        t = age - a * .35
        if t <= 0:
            continue
        drag = (1 - math.exp(-1.7 * t)) / 1.7
        x = (box.left() if side > 0 else box.right()) + side * u * (9 + 30 * b) * drag + math.sin(t * 3 + n) * u * .35
        y = box.height() * .78 - u * (26 + 22 * c) * drag + u * 4.3 * t * t * (.55 + .2 * a)
        if y > box.bottom() + u:
            continue
        p.save()
        p.setOpacity(min(1.0, max(0.0, (span - age) / .8)))
        p.translate(x, y)
        p.rotate(n * 47 + t * (140 + 220 * c) * side)
        p.scale(1, math.cos(t * (5 + 4 * b) + n))        # it turns over as it falls
        p.setBrush(QColor((*TILES[:2], *PLACES[:1], *TILES[3:])[n % 6]))
        p.drawRect(QRectF(-u * .22, -u * .14, u * .44, u * .28))
        p.restore()
