"""The layouts of the ready-made diagrams that are more than rows of boxes: honeycomb, fishbone, gears, mind map, pictures and so on.

Each takes the sheet of app.diagrams (it collects ordinary shapes, texts and picture places), the headings with the lines under them,
and the box to stay in."""
import math

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath


def rows_of(number, most):
    """How many go on each row, as even as can be."""
    rows = math.ceil(number / most)
    base, more = divmod(number, rows)
    return [base + (row < more) for row in range(rows)]


def around(many, x, y, w, h, box, tall):
    """The middles of `many` boxes round an oval, the first one on top."""
    return [(x + w / 2 + (w - box) / 2 * math.sin(2 * math.pi * n / many),
             y + h / 2 - (h - tall) / 2 * math.cos(2 * math.pi * n / many)) for n in range(many)]


def edge(a, b, box, tall):
    """Where the line from the middle of box `a` to `b` leaves that box."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    share = min(box / 2 / abs(dx) if dx else 9, tall / 2 / abs(dy) if dy else 9, 1)
    return a[0] + dx * share, a[1] + dy * share


def polygon(*points):
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(*point)
    path.closeSubpath()
    return path


def any_under(parts):
    return any(under for _, under in parts)


# ----- process ----------------------------------------------------------------------------------------------
def zigzag(s, parts, x, y, w, h):
    """Circles by turns high and low on one line."""
    many = len(parts)
    # Neighbours may stand partly above each other: the drop between them is what keeps them apart.
    size, step = min(w, h), 0
    while True:
        drop = h - size
        step = (w - size) / (many - 1) if many > 1 else 0
        if many == 1 or math.hypot(step, drop) >= size * 1.06 and (many < 3 or 2 * step >= size * 1.04):
            break
        size *= .97
    size = min(size, h * .62)
    step = min((w - size) / (many - 1), size * 1.5) if many > 1 else 0
    left = x + (w - step * (many - 1)) / 2
    spots = [(left + n * step, y + (h - size / 2 if n % 2 == 0 else size / 2) if many > 1 else y + h / 2) for n in range(many)]
    for a, b in zip(spots, spots[1:]):
        s.line(a, b, max(2, size * .05))
    for n, (a, b) in enumerate(spots):
        s.shape("circle", a - size / 2, b - size / 2, size, size, *parts[n], line=n)


def rising(s, parts, x, y, w, h):
    """An arrow that sweeps upwards, a dot and the words under it for each step."""
    many = len(parts)
    head = min(h * .3, w * .16)
    a, b, c = (x, y + h * .74), (x + w * .45, y + h * .6), (x + w - head * .75, y + head * .64)
    curve = lambda t: tuple((1 - t) ** 2 * p + 2 * t * (1 - t) * q + t * t * r for p, q, r in zip(a, b, c))
    path = QPainterPath(QPointF(*a))
    thick = head * .2
    for t in range(1, 25):                      # thin where it starts, full where the head is
        px, py = curve(t / 24)
        path.lineTo(px, py - thick * t / 24)
    way = math.atan2(c[1] - b[1], c[0] - b[0])
    along, across = (math.cos(way), math.sin(way)), (-math.sin(way), math.cos(way))
    put = lambda f, side: path.lineTo(c[0] + along[0] * f + across[0] * side, c[1] + along[1] * f + across[1] * side)
    put(0, -head * .42)
    put(head * .62, 0)
    put(0, head * .42)
    for t in range(24, 0, -1):
        px, py = curve(t / 24)
        path.lineTo(px, py + thick * t / 24)
    path.closeSubpath()
    s.path(path, role="soft")
    for n, (words, under) in enumerate(parts):
        t = (n + .35) / many * .93
        px, py = curve(t)
        dot = min(h * .09, w / many * .3) * (.7 + .3 * t)
        s.shape("circle", px - dot / 2, py - dot / 2, dot, dot, of=n)
        wide = (curve((n + 1.35) / many * .93)[0] - px) * .92 if n < many - 1 else x + w - px
        s.text(px, py + dot * .8, wide, y + h - py - dot * .8, words, under, n, "left")


def big_arrow(s, parts, x, y, w, h):
    many = len(parts)
    point = min(h * .5, w * .16)
    s.path(polygon((x, y + h * .18), (x + w - point, y + h * .18), (x + w - point, y), (x + w, y + h / 2), (x + w - point, y + h),
                   (x + w - point, y + h * .82), (x, y + h * .82)), role="soft")
    room, gap = w - point * 1.1 - w * .03, w * .016
    box = (room - gap * (many - 1)) / many
    for n, part in enumerate(parts):
        s.shape("rectangle", x + w * .03 + n * (box + gap), y + h * .3, box, h * .4, *part, line=n, radius=.1)


def snake(s, parts, x, y, w, h):
    """A path that turns back at the end of every row."""
    many = len(parts)
    on = min(many, (2 if many <= 4 else 3 if many <= 9 else 4) if w > h * .9 else 2)
    rows = math.ceil(many / on)
    across, down = w * .06, h * .12 if rows < 4 else h * .06
    box, tall = (w - across * (on - 1)) / on, min(h * .5, (h - down * (rows - 1)) / rows)
    top = y + (h - tall * rows - down * (rows - 1)) / 2
    spot = lambda n: ((n % on if n // on % 2 == 0 else on - 1 - n % on), n // on)
    middle = lambda n: (x + spot(n)[0] * (box + across) + box / 2, top + spot(n)[1] * (tall + down) + tall / 2)
    for n in range(many - 1):
        a, b = middle(n), middle(n + 1)
        s.arrow(edge(a, b, box, tall), edge(b, a, box, tall), min(across, down) * .72)
    for n, part in enumerate(parts):
        a, b = middle(n)
        s.shape("rectangle", a - box / 2, b - tall / 2, box, tall, *part, line=n, radius=.18)


def milestones(s, parts, x, y, w, h):
    """A line in the middle, the words by turns above and below it."""
    many = len(parts)
    bar, rail = max(4, h * .035), y + h / 2
    s.shape("rectangle", x, rail - bar / 2, w, bar, role="body")
    dot, stem = min(h * .09, w / many * .4), h * .1
    step = w / (many + 1) if many > 1 else w / 2
    wide = min(step * 1.84, w) if many > 1 else w * .6
    for n, (words, under) in enumerate(parts):
        middle, up = x + step * (n + 1), n % 2 == 0
        thin = max(2, h * .006)
        s.shape("rectangle", middle - thin / 2, rail - stem - dot / 2 if up else rail + dot / 2, thin, stem, role="body")
        s.shape("circle", middle - dot / 2, rail - dot / 2, dot, dot, of=n)
        high = h / 2 - stem - dot / 2 - h * .015
        s.text(middle - wide / 2, y if up else y + h - high, wide, high, words, under, n, keep="bottom" if up else "")


def funnel(s, parts, x, y, w, h):
    many = len(parts)
    top, end, gap = min(w, h * 2.2), .34, h * .016
    tall = (h - gap * (many - 1)) / many
    middle = x + w / 2
    share = lambda at: 1 - (1 - end) * at / h
    for n, part in enumerate(parts):
        up = n * (tall + gap)
        a, b = top / 2 * share(up), top / 2 * share(up + tall)
        inner = b / a
        s.path(polygon((middle - a, y + up), (middle + a, y + up), (middle + b, y + up + tall), (middle - b, y + up + tall)), *part, line=n,
               text_box=[round((1 - inner) / 2 + .02, 4), .06, round(inner - .04, 4), .88])


# ----- lists ------------------------------------------------------------------------------------------------
def cards(s, parts, x, y, w, h):
    many = len(parts)
    rows = rows_of(many, 4 if w > h else 2)
    gap, n = w * .022, 0
    box, tall = (w - gap * (rows[0] - 1)) / rows[0], (h - gap * (len(rows) - 1)) / len(rows)
    told, head = any_under(parts), tall * (.3 if any_under(parts) else .42)
    for row, on in enumerate(rows):
        left = x + (w - on * box - (on - 1) * gap) / 2
        for column in range(on):
            words, under = parts[n]
            a, b = left + column * (box + gap), y + row * (tall + gap)
            s.shape("rectangle", a, b, box, head, words, line=n)
            if told:
                s.body(a, b + head, box, tall - head, under, n)["text_anchor"] = "top"
            else:
                s.shape("rectangle", a, b + head, box, tall - head, str(n + 1), of=n, role="soft")
            n += 1


def honeycomb(s, parts, x, y, w, h):
    many = len(parts)
    best = None
    for rows in (1, 2, 3, 4):
        columns = math.ceil(many / rows)
        side = min(w / (1.5 * (columns - 1) + 2), h / (math.sqrt(3) * (rows + (.5 if columns > 1 else 0))))
        if best is None or side > best[0] * 1.02:
            best = side, rows, columns
    side, rows, columns = best
    high = math.sqrt(3) * side
    left = x + (w - side * (1.5 * (columns - 1) + 2)) / 2 + side
    top = y + (h - high * (rows + (.5 if columns > 1 else 0))) / 2 + high / 2
    for n, part in enumerate(parts):
        row, column = divmod(n, columns)
        a, b, r = left + column * 1.5 * side, top + row * high + (high / 2 if column % 2 else 0), side * .955
        s.path(polygon(*[(a + r * math.cos(math.pi / 3 * k), b + r * math.sin(math.pi / 3 * k)) for k in range(6)]), *part, line=n,
               text_box=[.14, .14, .72, .72])


def curved_list(s, parts, x, y, w, h):
    """Bars that start from circles standing on an arc."""
    many = len(parts)
    gap = h * .045
    tall = min(h * .24, (h - gap * (many - 1)) / many)
    step = (h - tall) / (many - 1) if many > 1 else 0
    bend, thin = min(w * .12, h * .3), max(2, h * .012)
    path = QPainterPath(QPointF(x, y))
    path.cubicTo(x + bend * 1.33, y + h * .3, x + bend * 1.33, y + h * .7, x, y + h)
    path.lineTo(x + thin * 1.5, y + h)
    path.cubicTo(x + bend * 1.33 + thin, y + h * .7, x + bend * 1.33 + thin, y + h * .3, x + thin * 1.5, y)
    path.closeSubpath()
    s.path(path, role="body")
    for n, part in enumerate(parts):
        up = y + n * step if many > 1 else y + (h - tall) / 2
        t = (up + tall / 2 - y) / h
        out = x + bend * 4 * t * (1 - t)
        s.shape("rectangle", out + tall / 2, up, x + w - out - tall / 2, tall, *part, line=n, role="soft",
                text_box=[round(tall * .62 / (x + w - out - tall / 2), 4), .07, round(1 - tall * .72 / (x + w - out - tall / 2), 4), .86], text_side="left")
        s.shape("circle", out, up, tall, tall, str(n + 1), of=n)


def arrow_list(s, parts, x, y, w, h):
    many, told = len(parts), any_under(parts)
    gap = h * .035
    tall = min(h * .3, (h - gap * (many - 1)) / many)
    top = y + (h - tall * many - gap * (many - 1)) / 2
    for n, (words, under) in enumerate(parts):
        up, wide = top + n * (tall + gap), w * (.36 if told else 1)
        tip = min(tall * .5, wide * .2)
        if told:
            s.body(x + wide - tip, up, w - wide + tip, tall, under, n, text_box=[round((tip * 1.3) / (w - wide + tip), 4), .07,
                                                                               round(1 - tip * 1.7 / (w - wide + tip), 4), .86])
        s.path(polygon((x, up), (x + wide - tip, up), (x + wide, up + tall / 2), (x + wide - tip, up + tall), (x, up + tall)), words, line=n,
               text_box=[.04, .07, round(.94 - tip / wide, 4), .86])


def checklist(s, parts, x, y, w, h):
    many = len(parts)
    tall = min(h * .24, h / many)
    top, thin = y + (h - tall * many) / 2, max(1, h * .004)
    for n, (words, under) in enumerate(parts):
        up = top + n * tall
        size = min(tall * .62, w * .12)
        s.shape("circle", x, up + (tall - size) / 2, size, size, of=n)
        s.shape("check mark", x + size * .25, up + (tall - size) / 2 + size * .27, size * .5, size * .46, role="paper", of=n)
        s.text(x + size * 1.4, up + tall * .05, w - size * 1.4, tall * .9, words, under, n, "left", keep="middle")
        if n:
            s.shape("rectangle", x, up - thin / 2, w, thin, role="soft")


# ----- cycles -----------------------------------------------------------------------------------------------
def sector(cx, cy, outer, inner, start, sweep):
    """A slice of a ring; the angles in degrees, clockwise from the top."""
    path = QPainterPath()
    whole, hole = QRectF(cx - outer, cy - outer, 2 * outer, 2 * outer), QRectF(cx - inner, cy - inner, 2 * inner, 2 * inner)
    if sweep >= 359.9:
        path.addEllipse(whole)
        if inner:
            path.addEllipse(hole)
        return path
    path.arcMoveTo(whole, 90 - start)
    path.arcTo(whole, 90 - start, -sweep)
    if inner:
        path.arcTo(hole, 90 - start - sweep, sweep)
    else:
        path.lineTo(cx, cy)
    path.closeSubpath()
    return path


def ring(s, parts, x, y, w, h):
    """A ring cut into parts; the words stand beside their own part."""
    many = len(parts)
    size = min(h * .94, w * .42)
    cx, cy, r = x + w / 2, y + h / 2, size / 2
    each, gap = 360 / many, 3 if many > 1 else 0
    sides = ([], [])
    for n in range(many):
        s.path(sector(cx, cy, r, r * .58, n * each + gap / 2, each - gap), of=n)
        middle = math.radians((n + .5) * each)
        sides[0 if many > 1 and math.sin(middle) < -1e-6 else 1].append(((-math.cos(middle)), n))
    space, bar = w * .035, max(3, w * .006)
    wide = (w - size) / 2 - space - bar * 3
    for left, side in zip((True, False), sides):
        tall = min(h * .5, h / len(side)) if side else 0
        for k, (_, n) in enumerate(sorted(side)):
            up = y + (h - tall * len(side)) / 2 + k * tall
            at = x + wide if left else x + w - wide
            s.shape("rectangle", at + bar if left else at - 2 * bar, up + tall * .16, bar, tall * .68, of=n)
            s.text(x if left else at, up + tall * .04, wide, tall * .92, *parts[n], n, "right" if left else "left", keep="middle")


def slices(s, parts, x, y, w, h):
    many = len(parts)
    size = min(w, h) * .97
    cx, cy, r, each = x + w / 2, y + h / 2, size / 2, 360 / many
    for n, part in enumerate(parts):
        middle = math.radians((n + .5) * each)
        out = r * .03 if many > 1 else 0
        a, b = cx + math.sin(middle) * out, cy - math.cos(middle) * out
        path = sector(a, b, r, 0, n * each, each)
        box = path.boundingRect()
        far = r * (.5 if many < 3 else .58 if many < 5 else .66) if many > 1 else 0
        half = {1: .7, 2: .42, 3: .42, 4: .37, 5: .32}.get(many, .25) * r
        px, py, tall = a + math.sin(middle) * far, b - math.cos(middle) * far, half * (.7 if many > 2 else 1.1)
        s.path(path, *part, line=n, text_box=[round((px - half - box.x()) / box.width(), 4), round((py - tall - box.y()) / box.height(), 4),
                                              round(2 * half / box.width(), 4), round(2 * tall / box.height(), 4)])


def gear_path(cx, cy, r, teeth, turn):
    """A gear whose teeth reach `r`; its hollows are where another gear's teeth go."""
    inner, points, each = r * .84, [], 2 * math.pi / teeth
    for n in range(teeth):
        at = turn + n * each
        for part, far in ((-.29, inner), (-.17, r), (.17, r), (.29, inner)):
            points.append((cx + far * math.sin(at + part * each), cy - far * math.cos(at + part * each)))
    return polygon(*points)


def gears(s, parts, x, y, w, h):
    """Gears that touch, by turns low and high."""
    many = len(parts)
    slope = {1: 0, 2: .3, 3: .55, 4: .62}[many]                    # the drop between neighbours, in distances between middles
    along = math.sqrt(1 - slope * slope)
    reach = 1.86                                                   # middle to middle in outer radii: the teeth interlock
    r = min(w / (2 + reach * along * (many - 1)), h / (2 + reach * slope * (many > 1)))
    left, low = x + (w - r * (2 + reach * along * (many - 1))) / 2 + r, y + h / 2 + (r * reach * slope / 2 if many > 1 else 0)
    teeth, turn = 12, 0.0
    each = 2 * math.pi / teeth
    for n, part in enumerate(parts):
        a, b = left + n * reach * along * r, low - (r * reach * slope if n % 2 else 0)
        if n:                                                     # a tooth of the last one meets a hollow of this one
            toward = math.atan2(a - was[0], was[1] - b)
            turn = 2 * toward + math.pi - turn + each / 2
        s.path(gear_path(a, b, r, teeth, turn), *part, line=n, text_box=[.2, .22, .6, .56])
        was = a, b


# ----- relationships ----------------------------------------------------------------------------------------
def target(s, parts, x, y, w, h):
    """Rings inside each other, the first line in the middle."""
    many = len(parts)
    size = min(h, w * .46)
    cx, cy, r = x + size / 2, y + h / 2, size / 2
    right, tall = x + size + w * .06, min(h / many, h * .34)
    top, thin = y + (h - tall * many) / 2, max(1.5, h * .005)
    for n in reversed(range(many)):
        far = r * (n + 1) / many
        s.shape("circle", cx - far, cy - far, 2 * far, 2 * far, of=n, opacity=100 if n == 0 else round(80 - 58 * n / many),
                outline_width=2, outline_color=s.theme["background"])
    for n, (words, under) in enumerate(parts):
        up = top + n * tall + tall / 2
        far = r * (n + .5) / many if n else 0
        # From the ring it speaks of to its words.
        lean = max(-far, min(far, up - cy)) * .8
        s.line((cx + math.sqrt(max(0, far * far - lean * lean)), cy + lean), (right - w * .012, up), thin)
        s.text(right, up - tall * .47, x + w - right, tall * .94, words, under, n, "left", keep="middle")


def versus(s, parts, x, y, w, h):
    """Two sides against each other."""
    many, size = len(parts), min(w * .1, h * .26)
    gap = size * 1.24
    box, head = (w - gap * (many - 1)) / many, h * .24
    for n, (words, under) in enumerate(parts):
        a = x + n * (box + gap)
        s.shape("rectangle", a, y, box, head, words, line=n)
        s.body(a, y + head, box, h - head, under, n)
    if many == 2:
        s.shape("two-way arrow", x + w / 2 - size / 2, y + h / 2 - size * .3, size, size * .6, role="body")


def balance(s, parts, x, y, w, h):
    """Scales: each side's lines are its weights, and the side with more of them goes down."""
    most = 4
    loads = [[*under[:most - 1], "\n".join(under[most - 1:])] if len(under) > most else list(under) for _, under in parts]
    tilt = 0 if len(parts) < 2 else max(-1, min(1, len(loads[1]) - len(loads[0])))
    drop, bar = h * .035 * tilt, max(5, h * .03)
    level, box, foot = y + h * .82, w * .4, min(w * .1, h * .17)
    middle = x + w / 2
    s.shape("triangle", middle - foot / 2, level + bar / 2, foot, y + h - level - bar / 2, role="body")
    s.line((x + w * .02, level - drop), (x + w * .98, level + drop), bar)
    high = h * .82 - bar / 2 - abs(drop)
    head = high * .2
    tall = min((high - head) / max(1, *map(len, loads)), high * .26)
    for n, ((words, _), load) in enumerate(zip(parts, loads)):
        a = x + w * .04 if n == 0 else x + w * .96 - box
        base = level - bar / 2 + drop * (-1 if n == 0 else 1) * .52
        s.shape("rectangle", a, y, box, head, words, line=n, radius=.12)
        for k, one in enumerate(load):
            s.shape("rectangle", a + box * .06, base - (k + 1) * tall, box * .88, tall * .92, one, line=n + (k + 1) / 100, level=1, role="soft",
                    flat=True, of=n, radius=.08, font_weight=400)


def merging(s, parts, x, y, w, h):
    """Several things that lead to one: the last line."""
    many = len(parts) - 1
    if many < 1:
        size = min(w, h) * .7
        return s.shape("circle", x + w / 2 - size / 2, y + h / 2 - size / 2, size, size, *parts[0], line=0)
    size = min(h * .8, w * .36)
    gap = h * .04
    box, tall = w * .38, min(h * .34, (h - gap * (many - 1)) / many)
    top, end = y + (h - tall * many - gap * (many - 1)) / 2, (x + w - size, y + h / 2)
    for n, part in enumerate(parts[:-1]):
        up = top + n * (tall + gap)
        s.link((x + box, up + tall / 2), (end[0] - size * .16, y + h / 2), max(2, h * .012))
        s.shape("rectangle", x, up, box, tall, *part, line=n, role="soft", radius=.14)
    tip = size * .16
    s.path(polygon((end[0] - tip * 1.3, end[1] - tip * .7), (end[0] + tip * .1, end[1]), (end[0] - tip * 1.3, end[1] + tip * .7)), role="body")
    s.shape("circle", x + w - size, y + h / 2 - size / 2, size, size, *parts[-1], line=many)


def fishbone(s, parts, x, y, w, h):
    """The first line is the outcome at the head; the others are its causes, their own lines along the bone."""
    many = len(parts) - 1
    head = min(w * .24, h * .6)
    spine, thick = y + h / 2, max(3, h * .014)
    tall = min(h * .3, head * .9)
    if many > 0:
        s.line((x, spine), (x + w - head, spine), thick)
    s.path(polygon((x + w - head, spine - tall / 2), (x + w - head * .3, spine - tall / 2), (x + w, spine), (x + w - head * .3, spine + tall / 2),
                   (x + w - head, spine + tall / 2)), *parts[0], line=0, text_box=[.05, .07, .72, .86])
    if many < 1:
        return
    pairs = math.ceil(many / 2)
    step = (w - head) / pairs
    lean, box, high = step * .22, step * .74, h * .13
    for n in range(many):
        up, column = n % 2 == 0, n // 2
        foot = x + (column + 1) * step - step * .06
        words, under = parts[n + 1]
        top = foot - lean
        edge_y = y + high if up else y + h - high
        s.line((top, edge_y), (foot, spine), thick * .7)
        left = max(x, top - box / 2)
        s.shape("rectangle", left, y if up else y + h - high, min(box, x + w - left), high, words, line=n + 1, radius=.14)
        if under:
            a, b = (edge_y + h * .015, spine - h * .025) if up else (spine + h * .025, edge_y - h * .015)
            s.text(x + column * step + step * .02, a, top - x - column * step - step * .06, b - a, "\n".join(under), (), n + 1.5, "right", role="body",
                   level=1, flat=True, keep="middle")


def centred(s, parts, x, y, w, h):
    """Four fields round the first line."""
    gap = w * .012
    box, tall = (w - gap) / 2, (h - gap) / 2
    for n, part in enumerate(parts[1:5]):
        right, low = n % 2, n // 2
        s.shape("rectangle", x + right * (box + gap), y + low * (tall + gap), box, tall, *part, line=n + 1, role="soft",
                text_box=[.18 if right else .05, .26 if low else .06, .77, .68])
    wide, high = w * .34, min(h * .27, w * .2)
    s.shape("rectangle", x + (w - wide) / 2, y + (h - high) / 2, wide, high, *parts[0], line=0, radius=.5, text_box=[.1, .08, .8, .84], outline_width=4,
            outline_color=s.theme["background"])


# ----- hierarchies ------------------------------------------------------------------------------------------
def branches(lines):
    """The lines as nodes under one another."""
    tops, last = [], {}
    for n, (level, words) in enumerate(lines):
        node = {"line": n, "level": level, "words": words, "below": []}
        (last[level - 1]["below"] if level and level - 1 in last else tops).append(node)
        last = {key: one for key, one in last.items() if key < level}
        last[level] = node
    return tops


def leaves(node):
    return sum(map(leaves, node["below"])) or 1


def depth(node):
    return 1 + max(map(depth, node["below"]), default=0)


def spread(s, nodes, x, y, h, column, box, tall, way, curved, start=None, of=None, top=0):
    """Nodes in a column from y down over h, what is under each beyond it; `way` 1 goes right, -1 left."""
    row = h / sum(map(leaves, nodes))
    thick, spots = max(2, tall * .05), []
    for k, node in enumerate(nodes):
        mine, high = of if of is not None else k, leaves(node) * row
        spot = x + way * box / 2, y + high / 2
        if node["below"]:
            spread(s, node["below"], x + way * column, y, high, column, box, tall, way, curved, (spot[0] + way * box / 2, spot[1]), mine, top + 1)
        if start and curved:
            s.link(start, (x, spot[1]), thick, of=mine)
        spots.append((node, spot, mine))
        y += high
    if start and not curved:
        half = (start[0] + x) / 2
        s.line(start, (half, start[1]), thick)
        for _, spot, _ in spots:
            s.line((half, spot[1]), (x, spot[1]), thick)
        highs = [start[1], *(spot[1] for _, spot, _ in spots)]
        if max(highs) - min(highs) > .5:
            s.line((half, min(highs) - thick / 2), (half, max(highs) + thick / 2), thick)
    for node, spot, mine in spots:
        s.shape("rectangle", spot[0] - box / 2, spot[1] - tall / 2, box, tall, node["words"], line=node["line"], level=node["level"], of=mine,
                role="accent" if top == 0 else "soft", radius=.12 if not curved else .3)


def side_tree(s, lines, x, y, w, h):
    tops = branches(lines)
    deep, row = max(map(depth, tops)), h / sum(map(leaves, tops))
    column = w / (deep - .22)
    spread(s, tops, x, y, h, column, column * .78, min(row * .82, h * .26), 1, False)


def mind_map(s, lines, x, y, w, h):
    """The first line in the middle, its branches on both sides."""
    tops = branches(lines)
    middle, arms = tops[0], tops[0]["below"] + tops[1:]
    if not arms:
        wide, tall = w * .4, h * .3
        return s.shape("rectangle", x + (w - wide) / 2, y + (h - tall) / 2, wide, tall, middle["words"], line=0, radius=.5)
    total, right, count = sum(map(leaves, arms)), [], 0
    for arm in arms:                                # the right side first, until it has half
        if right and count + leaves(arm) / 2 > total / 2:
            break
        right.append(arm)
        count += leaves(arm)
    left = arms[len(right):]
    deep = max(map(depth, arms))
    core, tall = w * (.24 if deep < 3 else .18), h * .2
    if left:
        side, cx = (w - core) / 2, x + w / 2
    else:
        side, cx = w - core, x + core / 2
    column = side / deep
    row = h / max(sum(map(leaves, side)) for side in (right, left) if side)
    for way, side_arms, first in ((1, right, 0), (-1, left, len(right))):
        if side_arms:
            spot = cx + way * core / 2
            high = min(h, row * 1.3 * sum(map(leaves, side_arms)))
            holder = [dict(arm) for arm in side_arms]
            box = column * .74
            start = y + (h - high) / 2
            each = high / sum(map(leaves, holder))
            for k, arm in enumerate(holder):
                part = each * leaves(arm)
                spread(s, [arm], spot + way * (column - box), start, part, column, box, min(row * .8, h * .2), way, True, (spot, y + h / 2), first + k)
                start += part
    s.shape("rectangle", cx - core / 2, y + (h - tall) / 2, core, tall, middle["words"], line=0, radius=.5, of=len(arms))


def layers(s, lines, x, y, w, h):
    """Bars standing on one another, each as wide as what is under it."""
    tops = branches(lines)
    gap, deep = w * .008, max(map(depth, tops))
    tall = min(h * .3, (h - gap * (deep - 1)) / deep)
    top = y + (h - tall * deep - gap * (deep - 1)) / 2

    def place(nodes, left, wide, row):
        each = (wide - gap * (len(nodes) - 1)) / sum(map(leaves, nodes))
        for node in nodes:
            mine = each * leaves(node)
            s.shape("rectangle", left, top + row * (tall + gap), mine, tall, node["words"], line=node["line"], level=node["level"], of=row,
                    role="accent" if row < 2 else "soft")
            if node["below"]:
                place(node["below"], left, mine, row + 1)
            left += mine + gap
    place(tops, x, w, 0)


# ----- with pictures ----------------------------------------------------------------------------------------
def picture_cards(s, parts, x, y, w, h):
    rows = rows_of(len(parts), 4 if w > h else 2)
    gap, n = w * .025, 0
    box, tall = (w - gap * (rows[0] - 1)) / rows[0], (h - gap * (len(rows) - 1)) / len(rows)
    for row, on in enumerate(rows):
        left = x + (w - on * box - (on - 1) * gap) / 2
        for column in range(on):
            a, b = left + column * (box + gap), y + row * (tall + gap)
            s.picture(n, a, b, box, tall * .64)
            s.shape("rectangle", a, b + tall * .64, box, tall * .36, *parts[n], line=n)
            n += 1


def picture_list(s, parts, x, y, w, h):
    many = len(parts)
    gap = h * .035
    tall = min(h * .32, (h - gap * (many - 1)) / many)
    top, wide = y + (h - tall * many - gap * (many - 1)) / 2, min(tall * 1.4, w * .34)
    for n, part in enumerate(parts):
        up = top + n * (tall + gap)
        s.shape("rectangle", x + wide + w * .008, up, w * .992 - wide, tall, *part, line=n, role="soft", text_side="left", text_box=[.03, .07, .94, .86])
        s.picture(n, x, up, wide, tall)


def round_pictures(s, parts, x, y, w, h):
    rows = rows_of(len(parts), 5 if w > h else 2)
    gap, n = w * .03, 0
    box, tall = (w - gap * (rows[0] - 1)) / rows[0], h / len(rows)
    size = min(box, tall * .62)
    for row, on in enumerate(rows):
        left = x + (w - on * box - (on - 1) * gap) / 2
        for column in range(on):
            a, b = left + column * (box + gap), y + row * tall
            s.picture(n, a + (box - size) / 2, b, size, size, "circle")
            s.text(a, b + size + tall * .035, box, tall - size - tall * .05, *parts[n], n)
            n += 1


def captioned(s, parts, x, y, w, h):
    """Pictures side by side without a gap to speak of, the words on their lower edge."""
    rows = rows_of(len(parts), 3 if w > h else 2)
    gap, n = w * .01, 0
    tall, strip = (h - gap * (len(rows) - 1)) / len(rows), .46 if any_under(parts) else .28
    for row, on in enumerate(rows):
        box = (w - gap * (on - 1)) / on
        for column in range(on):
            a, b = x + column * (box + gap), y + row * (tall + gap)
            s.picture(n, a, b, box, tall, seen=round(1 - strip, 2))
            s.shape("rectangle", a, b + tall * (1 - strip), box, tall * strip, *parts[n], line=n, opacity=88)
            n += 1


def turns(s, parts, x, y, w, h):
    """Picture and words change sides on every row."""
    many = len(parts)
    tall = min(h * .5, h / many)
    top, wide = y + (h - tall * many) / 2, w * .42
    for n, part in enumerate(parts):
        up, left = top + n * tall, n % 2 == 0
        s.picture(n, x if left else x + w - wide, up, wide, tall)
        s.shape("rectangle", x + wide if left else x, up, w - wide, tall, *part, line=n, role="accent" if left else "soft")


def large_picture(s, parts, x, y, w, h):
    many = len(parts)
    gap, wide = h * .03, w * .46
    s.picture(0, x, y, wide, h)
    tall = (h - gap * (many - 1)) / many
    left, bar = x + wide + w * .03, max(4, w * .008)
    for n, (words, under) in enumerate(parts):
        up = y + n * (tall + gap)
        s.shape("rectangle", left, up, bar, tall, of=n)
        s.text(left + bar * 2.4, up, x + w - left - bar * 2.4, tall, words, under, n, "left", keep="middle")




# kind: (group, name, the most lines, layout). Layouts of "whole" kinds take every line with its level.
MORE = {
    "zigzag": ("Process", "Zigzag", 8, zigzag), "rising": ("Process", "Rising arrow", 6, rising),
    "bigarrow": ("Process", "Large arrow", 6, big_arrow), "snake": ("Process", "Winding path", 12, snake),
    "milestones": ("Process", "Milestones", 8, milestones), "funnel": ("Process", "Funnel", 6, funnel),
    "cards": ("List", "Cards", 8, cards), "honeycomb": ("List", "Honeycomb", 12, honeycomb),
    "curved": ("List", "Curved list", 6, curved_list), "arrows": ("List", "Arrow list", 6, arrow_list),
    "checklist": ("List", "Checklist", 8, checklist),
    "ring": ("Cycle", "Ring", 8, ring), "slices": ("Cycle", "Slices", 6, slices), "gears": ("Cycle", "Gears", 4, gears),
    "target": ("Relationship", "Target", 5, target), "versus": ("Relationship", "Comparison", 2, versus),
    "balance": ("Relationship", "Scales", 2, balance), "merging": ("Relationship", "Many to one", 6, merging),
    "fishbone": ("Relationship", "Fishbone", 9, fishbone), "centred": ("Relationship", "Matrix with a centre", 5, centred),
    "sidetree": ("Hierarchy", "Sideways tree", 24, side_tree), "mindmap": ("Hierarchy", "Mind map", 24, mind_map),
    "layers": ("Hierarchy", "Layers", 24, layers),
    "piccards": ("Pictures", "Picture cards", 8, picture_cards), "piclist": ("Pictures", "Picture list", 6, picture_list),
    "picround": ("Pictures", "Round pictures", 8, round_pictures), "picwords": ("Pictures", "Words on pictures", 6, captioned),
    "picturns": ("Pictures", "Alternating", 4, turns), "picbig": ("Pictures", "Large picture", 6, large_picture),
}
WHOLE = {"tree", "sidetree", "mindmap", "layers"}
