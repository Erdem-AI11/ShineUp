"""Ready-made diagrams: a list of lines laid out as ordinary shapes and texts in one group.

Nothing on the slide is a special object, so a diagram moves, animates and goes to PowerPoint like any other shapes.
Each part remembers the diagram it belongs to in item["diagram"] = {"kind": ..., "line": n} (line -1: an arrow or a rail),
and the list is read back from the parts themselves: words changed on the slide are never lost."""
import math
import re

from PySide6.QtGui import QColor, QPainterPath

from app.diagram_kinds import MORE, WHOLE, around as _around, edge as _edge, rows_of as _rows
from app.themes import _block, _text

NAMES = {"process": "Process", "steps": "Steps", "stairs": "Stairs", "timeline": "Timeline", "list": "List", "grid": "Boxes",
         "cycle": "Cycle", "radial": "Centre and around", "tree": "Organisation chart", "pyramid": "Pyramid", "venn": "Venn diagram",
         "matrix": "Matrix"}
MOST = {"process": 10, "steps": 10, "stairs": 7, "timeline": 7, "list": 7, "grid": 12, "cycle": 8, "radial": 9, "tree": 24,
        "pyramid": 6, "venn": 4, "matrix": 4}
NAMES.update({kind: name for kind, (_, name, _, _) in MORE.items()})
MOST.update({kind: most for kind, (_, _, most, _) in MORE.items()})
GROUPS = (
    ("Process", ("process", "steps", "zigzag", "stairs", "rising", "bigarrow", "snake", "timeline", "milestones", "funnel")),
    ("List", ("list", "grid", "cards", "honeycomb", "curved", "arrows", "checklist")),
    ("Cycle", ("cycle", "ring", "slices", "gears")),
    ("Relationship", ("radial", "venn", "target", "versus", "balance", "merging", "fishbone", "matrix", "centred")),
    ("Hierarchy", ("tree", "sidetree", "mindmap", "layers", "pyramid")),
    ("Pictures", ("piccards", "piclist", "picround", "picwords", "picturns", "picbig")))
KINDS = tuple(kind for _, kinds in GROUPS for kind in kinds)
PICTURED = set(GROUPS[-1][1])
STYLES = {"theme": "Theme", "colours": "Colourful", "shades": "Shades", "blend": "Gradient", "light": "Light", "lines": "Outlines", "dark": "Dark"}
LARGEST, SMALLEST = 26, 9
BULLET = re.compile(r"^(?:[•▪‣●○◦]\s*|[-–*]\s+)")
PAINT = ("color", "fill_style", "fill2", "outline_width", "outline_color")
STYLE = ("effect", "radius", "opacity", "soft_edge",
         "font_family", "font_weight", "entry_effect", "anims", "link", "uid", "morph_id")


def read_lines(text):
    """[(level, words)] of a written list. A tab, or two spaces, is one level; bullets of a pasted list go."""
    out = []
    for line in str(text).replace("\r", "").split("\n"):
        words = BULLET.sub("", line.strip())
        if not words:
            continue
        lead = line[:len(line) - len(line.lstrip())].replace("\t", "  ")
        level = min(len(lead) // 2, out[-1][0] + 1 if out else 0)
        out.append((level, words[:200]))
    return out


def write_lines(lines):
    return "\n".join("\t" * level + words for level, words in lines)


def heads(lines):
    """[(words, [the lines under it])]: every diagram but the tree shows deeper lines inside their heading's part."""
    out = []
    for level, words in lines:
        if level and out:
            out[-1][1].append(words)
        else:
            out.append((words, []))
    return out


def count(kind, lines):
    return len(lines) if kind in WHOLE else len(heads(lines))


def lines_of(items):
    """The list of a diagram that is on the slide, in the order it was written."""
    parts = sorted((item for item in items if (item.get("diagram") or {}).get("line", -1) >= 0), key=lambda i: i["diagram"]["line"])
    out = []
    for item in parts:
        words = [w.strip() for w in str(item.get("text", "")).split("\n") if w.strip()]
        level = int(item["diagram"].get("level", 0))
        for n, one in enumerate(words):
            out.append((level + (1 if n and not item["diagram"].get("flat") else 0), one))
    return out


def bounds(items):
    left, top = min(i["x"] for i in items), min(i["y"] for i in items)
    return left, top, max(i["x"] + i["w"] for i in items) - left, max(i["y"] + i["h"] for i in items) - top


def room(items):
    """The place the diagram was laid out in. Many kinds fill only a part of it; a moved or resized diagram takes it along."""
    x, y, w, h = bounds(items)
    left, top, wide, high = next((item["diagram"]["room"] for item in items if item["diagram"].get("room")), (0, 0, 1, 1))
    return x + left * w, y + top * h, wide * w, high * h


class _Sheet:
    """Collects the parts of one diagram."""

    def __init__(self, theme, kind):
        self.theme, self.kind, self.items = theme, kind, []

    def _keep(self, item, line, level, of=None, flat=False, keep=""):
        """`of`: which heading's colour it takes; `flat`: every line in it is of this one level; `keep`: where the words stand in the room."""
        item["diagram"] = {"kind": self.kind, "line": line, "level": level}
        of = of if of is not None else int(line) if line >= 0 else None
        for key, value in (("of", of), ("flat", flat), ("keep", keep)):
            if value or value == 0 and key == "of":
                item["diagram"][key] = value
        self.items.append(item)
        return item

    def _words(self, item, words, under):
        item["text"] = "\n".join([words, *under])
        if under:
            item["font_weight"] = 400
            item["runs"] = [[0, len(words), {"bold": True}]]

    def shape(self, shape, x, y, w, h, words="", under=(), line=-1, level=0, role="accent", of=None, flat=False, **more):
        item = _block(self.theme, role, x, y, w, h, size=LARGEST, shape=shape)
        item["font_weight"] = 700
        if words:
            self._words(item, words, under)
        item.update(more)
        return self._keep(item, line, level, of, flat)

    def path(self, path, words="", under=(), **more):
        """A shape of its own form, given where it lies on the slide."""
        from app.preset_shapes import to_text
        box = path.boundingRect()
        return self.shape("outline", box.x(), box.y(), box.width(), box.height(), words, under,
                          outline_path=to_text(path.translated(-box.x(), -box.y()), box.width(), box.height()), **more)

    def body(self, x, y, w, h, under, n, text_box=None):
        """The field of a heading's own lines."""
        told = {"line": n + .5, "level": 1, "flat": True} if under else {}
        return self.shape("rectangle", x, y, w, h, "\n".join(under), of=n, role="soft", font_weight=400, text_side="left",
                          text_box=text_box or [.07, .07, .86, .86], **told)

    def line(self, a, b, thick):
        """A straight bar from one point to the other."""
        far = math.dist(a, b)
        if far < .5:
            return
        turn = round(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180, 2)
        x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        if turn == 90:
            self.shape("rectangle", x - thick / 2, y - far / 2, thick, far, role="body")
        else:
            self.shape("rectangle", x - far / 2, y - thick / 2, far, thick, role="body", **({"rotation": turn} if turn else {}))

    def link(self, a, b, thick, of=None):
        """A bar that leaves level and arrives level, bent in between."""
        half, t = (a[0] + b[0]) / 2, thick / 2
        path = QPainterPath()
        path.moveTo(a[0], a[1] - t)
        path.cubicTo(half, a[1] - t, half, b[1] - t, b[0], b[1] - t)
        path.lineTo(b[0], b[1] + t)
        path.cubicTo(half, b[1] + t, half, a[1] + t, a[0], a[1] + t)
        path.closeSubpath()
        self.path(path, role="body")

    def picture(self, n, x, y, w, h, shape="rectangle", seen=1):
        """A place for a picture. It is a plain field until one is chosen."""
        place = self.shape(shape, x, y, w, h, role="soft", of=n)
        place["diagram"]["picture"] = n
        if seen < 1:                                # the share of its height that no words cover
            place["diagram"]["seen"] = seen
        place["color"] = mixed(self.theme["soft"], self.theme["title"], .09)       # apart from the fields beside it

    def text(self, x, y, w, h, words, under=(), line=-1, align="center", role="title", keep="", level=0, flat=False):
        item = _text(self.theme, role, "", x, y, w, h, LARGEST, align=align)
        item["font_weight"] = 700
        if flat:
            item["font_weight"] = 400
        self._words(item, words, under)
        return self._keep(item, line, level, None, flat, keep)

    def arrow(self, a, b, size):
        """A small block arrow in the middle between two points, pointing at the second."""
        x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        turn = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 360
        self.shape("arrow", x - size / 2, y - size * .45, size, size * .9, role="body", rotation=round(turn, 2))


def _process(s, parts, x, y, w, h):
    rows = _rows(len(parts), 5)
    gap, tall = h * .06, min(h * .5, (h - h * .06 * (len(rows) - 1)) / len(rows))
    top, n = y + (h - tall * len(rows) - gap * (len(rows) - 1)) / 2, 0
    wide = rows[0]
    for row, many in enumerate(rows):
        lap = 0 if wide == 1 else min(tall * .22, w / wide * .16)
        step = (w + lap * (wide - 1)) / wide
        # The point of a chevron is half its shorter side: a long one keeps a short point by being no taller than that.
        for column in range(many):
            words, under = parts[n]
            s.shape("chevron", x + column * (step - lap), top + row * (tall + gap), step, tall, words, under, n, point=lap * 1.35 / step if step else 0)
            n += 1


def _steps(s, parts, x, y, w, h):
    rows = _rows(len(parts), 5 if w > h else 3)
    wide, n = rows[0], 0
    between = w * .055 if wide > 1 else 0
    box = (w - between * (wide - 1)) / wide
    gap = h * .1
    tall = min(h * .5, (h - gap * (len(rows) - 1)) / len(rows))
    top = y + (h - tall * len(rows) - gap * (len(rows) - 1)) / 2
    for row, many in enumerate(rows):
        for column in range(many):
            left, up = x + column * (box + between), top + row * (tall + gap)
            if column:
                s.arrow((left - between, up + tall / 2), (left, up + tall / 2), between * .62)
            s.shape("rectangle", left, up, box, tall, *parts[n], line=n, radius=.06)
            n += 1


def _stairs(s, parts, x, y, w, h):
    many = len(parts)
    step, gap = w / many, w * .012
    for n, (words, under) in enumerate(parts):
        tall = h * (.34 + .66 * (n + 1) / many) if many > 1 else h * .6
        s.shape("rectangle", x + n * step, y + h - tall, step - (gap if n < many - 1 else 0), tall, words, under, n)


def _timeline(s, parts, x, y, w, h):
    many = len(parts)
    step, dot = w / many, min(h * .1, w / many * .3)
    rail = y + h * .32
    s.shape("rectangle", x, rail - dot * .09, w, dot * .18, role="body")
    for n, (words, under) in enumerate(parts):
        middle = x + step * (n + .5)
        s.shape("circle", middle - dot / 2, rail - dot / 2, dot, dot, of=n)
        s.text(middle - step * .46, rail + dot, step * .92, h * .68 - dot, words, under, n)


def _list(s, parts, x, y, w, h):
    many = len(parts)
    gap = h * .035
    tall = min(h * .26, (h - gap * (many - 1)) / many)
    top = y + (h - tall * many - gap * (many - 1)) / 2
    for n, (words, under) in enumerate(parts):
        up = top + n * (tall + gap)
        s.shape("rectangle", x, up, tall, tall, str(n + 1), of=n)
        s.shape("rectangle", x + tall + gap * .6, up, w - tall - gap * .6, tall, words, under, n, role="soft")


def _grid(s, parts, x, y, w, h):
    many = len(parts)
    rows = _rows(many, max(1, min(4, math.ceil(math.sqrt(many * w / h * .75)))))
    gap, n = w * .02, 0
    box, tall = (w - gap * (rows[0] - 1)) / rows[0], min(h * .5, (h - gap * (len(rows) - 1)) / len(rows))
    top = y + (h - tall * len(rows) - gap * (len(rows) - 1)) / 2
    for row, on in enumerate(rows):
        left = x + (w - on * box - (on - 1) * gap) / 2
        for column in range(on):
            s.shape("rectangle", left + column * (box + gap), top + row * (tall + gap), box, tall, *parts[n], line=n, radius=.06)
            n += 1


def _cycle(s, parts, x, y, w, h):
    many = len(parts)
    if many == 1:
        return _steps(s, parts, x, y, w, h)
    box, tall = w * (.3 if many < 5 else .24 if many < 7 else .2), h * (.24 if many < 7 else .19)
    if many == 2:
        spots = [(x + box / 2, y + h / 2), (x + w - box / 2, y + h / 2)]
        for up, (a, b) in ((-1, spots), (1, spots[::-1])):
            s.arrow((a[0], a[1] + up * tall * .3), (b[0], b[1] + up * tall * .3), tall * .4)
    else:
        spots = _around(many, x, y, w, h, box, tall)
        for n, a in enumerate(spots):
            b = spots[(n + 1) % many]
            a, b = _edge(a, b, box, tall), _edge(b, a, box, tall)
            space = math.dist(a, b)
            s.arrow(a, b, max(tall * .16, min(tall * .4, space * .7)))
    for n, (words, under) in enumerate(parts):
        s.shape("rectangle", spots[n][0] - box / 2, spots[n][1] - tall / 2, box, tall, words, under, n, radius=.14)


def _radial(s, parts, x, y, w, h):
    many = len(parts) - 1
    core = min(w, h) * .34
    if many < 1:
        s.shape("circle", x + w / 2 - core / 2, y + h / 2 - core / 2, core, core, *parts[0], line=0)
        return
    box, tall = w * (.27 if many < 6 else .22), h * (.24 if many < 7 else .18)
    if many <= 2:
        spots = [(x + box / 2, y + h / 2), (x + w - box / 2, y + h / 2)][:many]
    else:
        spots = _around(many, x, y, w, h, box, tall)
    middle, thick = (x + w / 2, y + h / 2), max(2, h * .008)
    for spot in spots:
        far = math.dist(middle, spot)
        turn = math.degrees(math.atan2(spot[1] - middle[1], spot[0] - middle[0])) % 360
        s.shape("rectangle", (middle[0] + spot[0]) / 2 - far / 2, (middle[1] + spot[1]) / 2 - thick / 2, far, thick, role="body",
                rotation=round(turn, 2))
    s.shape("circle", middle[0] - core / 2, middle[1] - core / 2, core, core, *parts[0], line=0)
    for n, spot in enumerate(spots, 1):
        s.shape("rectangle", spot[0] - box / 2, spot[1] - tall / 2, box, tall, *parts[n], line=n, radius=.14, role="soft")


def _tree(s, lines, x, y, w, h):
    """Boxes under one another. The lowest level hangs in a column under its parent when a row would be too crowded."""
    nodes = [{"line": n, "level": level, "words": words, "below": []} for n, (level, words) in enumerate(lines)]
    tops, last = [], {}
    for node in nodes:
        parent = last.get(node["level"] - 1) if node["level"] else None
        (parent["below"] if parent else tops).append(node)
        last[node["level"]] = node
        for deeper in [key for key in last if key > node["level"]]:
            del last[deeper]
    leaves = sum(1 for node in nodes if not node["below"])
    hang = leaves > 6

    def hangs(node):
        return hang and node["level"] > 0 and len(node["below"]) > 1 and not any(one["below"] for one in node["below"])

    def size(node):
        """(columns, rows) the branch takes."""
        if not node["below"]:
            return 1, 1
        if hangs(node):
            return 1, 1 + len(node["below"])
        inner = [size(one) for one in node["below"]]
        return sum(c for c, _ in inner), 1 + max(r for _, r in inner)
    sizes = [size(node) for node in tops]
    columns, rows = sum(c for c, _ in sizes), max(r for _, r in sizes)
    column, row = w / columns, h / rows
    box, tall = min(column * .88, w * .34), min(row * .66, h * .24)
    thick = max(2, h * .006)
    boxes = []

    def rail(x1, y1, x2, y2):
        s.shape("rectangle", min(x1, x2) - thick / 2, min(y1, y2) - thick / 2, abs(x2 - x1) + thick, abs(y2 - y1) + thick, role="body")

    def place(node, left, depth):
        up = y + depth * row + (row - tall) / 2
        wide = size(node)[0]
        middle = left + wide * column / 2
        if hangs(node):
            for n, one in enumerate(node["below"], 1):
                level = up + n * row + tall / 2
                rail(middle - box * .42, level, middle - box * .3, level)
                boxes.append((one, middle - box * .32, up + n * row, box * .82))
            rail(middle - box * .42, up + tall, middle - box * .42, up + len(node["below"]) * row + tall / 2)
        elif node["below"]:
            spots, at = [], left
            for one in node["below"]:
                spots.append(place(one, at, depth + 1))
                at += size(one)[0] * column
            half = up + tall + (row - tall) / 2
            rail(middle, up + tall, middle, half)
            if len(spots) > 1:
                rail(spots[0], half, spots[-1], half)
            for spot in spots:
                rail(spot, half, spot, up + row)
        boxes.append((node, middle - box / 2, up, box))
        return middle
    left = x
    for node, (wide, _) in zip(tops, sizes):
        place(node, left, 0)
        left += wide * column
    for node, at, up, wide in sorted(boxes, key=lambda one: one[0]["line"]):
        s.shape("rectangle", at, up, wide, tall, node["words"], (), node["line"], node["level"], "accent" if node["level"] < 2 else "soft", radius=.08, of=node["level"])


def _pyramid(s, parts, x, y, w, h):
    many = len(parts)
    base, gap = min(w * .46, h * 1.05), h * .014
    tall = (h - gap * (many - 1)) / many
    middle, right = x + base / 2, x + base + w * .04
    for n, (words, under) in enumerate(parts):
        up = n * (tall + gap)
        above, below = base * up / h, base * (up + tall) / h
        s.shape("trapezoid", middle - below / 2, y + up, below, tall, slant=(below - above) / 2 / below, of=n)
        edge = middle + (above + below) / 4
        s.shape("rectangle", edge, y + up + tall / 2 - 1, right - edge, 2, role="body")
        s.text(right + w * .01, y + up, x + w - right - w * .01, tall, words, under, n, "left", keep="middle")


def _venn(s, parts, x, y, w, h):
    many = len(parts)
    spots = {1: [(0, 0)], 2: [(-.62, 0), (.62, 0)], 3: [(0, -.6), (.62, .48), (-.62, .48)],
             4: [(0, -.66), (.66, 0), (0, .66), (-.66, 0)]}[many]
    reach_x, reach_y = 1 + max(abs(a) for a, _ in spots), 1 + (max(b for _, b in spots) - min(b for _, b in spots)) / 2
    r = min(w / 2 / reach_x, h / 2 / reach_y)
    cx, cy = x + w / 2, y + h / 2 - r * (max(b for _, b in spots) + min(b for _, b in spots)) / 2
    for n, (a, b) in enumerate(spots):
        s.shape("circle", cx + a * r - r, cy + b * r - r, 2 * r, 2 * r, opacity=38, of=n)
    for n, ((words, under), (a, b)) in enumerate(zip(parts, spots)):
        out = (1.6 if many == 4 else 1.42) if many > 1 else 0          # away from where the circles meet
        wide, tall = r * (1.0 if many > 1 else 1.4), r * (.62 if many > 2 else .9)
        s.text(cx + a * r * out - wide / 2, cy + b * r * out - tall / 2, wide, tall, words, under, n, keep="middle")


def _matrix(s, parts, x, y, w, h):
    gap = w * .015
    box, tall = (w - gap) / 2, (h - gap) / 2
    for n, (words, under) in enumerate(parts):
        s.shape("rectangle", x + n % 2 * (box + gap), y + n // 2 * (tall + gap), box, tall, words, under, n,
                role="accent" if n in (0, 3) else "soft")


LAYOUT = {"process": _process, "steps": _steps, "stairs": _stairs, "timeline": _timeline, "list": _list, "grid": _grid, "cycle": _cycle,
          "radial": _radial, "pyramid": _pyramid, "venn": _venn, "matrix": _matrix,
          **{kind: layout for kind, (_, _, _, layout) in MORE.items() if kind not in WHOLE}}


def build(kind, lines, theme, box, canvas=None, before=(), style="theme", pictures=None):
    """The parts of the diagram inside `box` (x, y, w, h). With a canvas the writing gets one size that fits every part;
    `before` are the parts it had: colours and effects chosen by hand stay when only the words changed.
    `pictures`: {place: the picture's item, or its file}."""
    sheet = _Sheet(theme, kind)
    if not lines:
        return []
    if kind == "tree":
        _tree(sheet, lines[:MOST[kind]], *box)
    elif kind in WHOLE:
        MORE[kind][3](sheet, lines[:MOST[kind]], *box)
    else:
        LAYOUT[kind](sheet, heads(lines)[:MOST[kind]], *box)
    items = sheet.items
    if canvas is not None:
        fit_words(items, canvas)
    paint(items, style, theme)
    keep_style(items, before)
    x, y, w, h = bounds(items)
    room = [round(v, 4) for v in ((box[0] - x) / w, (box[1] - y) / h, box[2] / w, box[3] / h)]
    for n, item in enumerate(items):
        keep = item["diagram"].pop("keep", None)
        if keep and canvas is None:
            item["diagram"]["way"] = keep            # for the small pictures of the kinds
        item["diagram"]["room"] = room
        chosen = (pictures or {}).get(item["diagram"].get("picture"))
        if chosen:
            items[n] = pictured(item, chosen) or item
    return items


def pictured(place, chosen):
    """The picture item that fills a picture place, or None when the file is no picture."""
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QImageReader
    from app.crop import fill
    path = str(chosen if not isinstance(chosen, dict) else chosen.get("path", ""))
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isEmpty():
        size = reader.read().size()
    elif reader.transformation().value & 4:                    # a photo kept on its side
        size = QSize(size.height(), size.width())
    if size.isEmpty():
        return None
    was = chosen if isinstance(chosen, dict) else {}
    item = {**was, "type": "image", "path": path, "font": 36, "color": QColor("#FFFFFF"), "opacity": was.get("opacity", 100),
            **{key: place[key] for key in ("x", "y", "w", "h")}, "diagram": dict(place["diagram"])}
    if place["shape"] == "circle":
        item["crop_shape"] = "circle"
    elif was.get("crop_shape") == "circle":
        item.pop("crop_shape")
    same = was.get("w") and abs(was["w"] / was["h"] - item["w"] / item["h"]) < .01
    if not same:                                               # a cut made by hand stays while the place keeps its form
        fill(item, size)
    return item


def paint_place(painter, item):
    """The sign on a place still without its picture; only the editor shows it."""
    from PySide6.QtCore import Qt
    from app.icon_library import item_path
    high = item["h"] * item["diagram"].get("seen", 1)
    size = max(8, min(44, min(item["w"], high) * .42))
    ink = QColor("#000000" if QColor(item["color"]).lightnessF() > .5 else "#FFFFFF")
    ink.setAlpha(150)
    painter.fillPath(item_path({"icon": "photo-plus", "icon_style": "outline", "icon_weight": 80, "w": size, "h": size,
                                "x": item["x"] + (item["w"] - size) / 2, "y": item["y"] + (high - size) / 2}), ink)
    painter.setBrush(Qt.BrushStyle.NoBrush)


def empty_place(item):
    return item.get("type") == "shape" and "picture" in (item.get("diagram") or {})


def follow(pictures, before, now):
    """The pictures at the headings they belonged to, after lines were added, removed or moved."""
    from difflib import SequenceMatcher
    if before == now or not pictures:
        return pictures
    out, left = {}, dict(pictures)
    for kind, a, b, c, d in SequenceMatcher(None, before, now, False).get_opcodes():
        for n in range(b - a):
            if a + n in left and (kind == "equal" or kind == "replace" and n < d - c):
                out[c + n] = left.pop(a + n)
    for place, one in left.items():                  # a heading written somewhere else takes its picture along
        words = before[place] if place < len(before) else None
        spot = next((n for n, other in enumerate(now) if other == words and n not in out), None)
        if spot is not None:
            out[spot] = one
    return out


# ----- colours ----------------------------------------------------------------------------------------------
def mixed(a, b, share):
    a, b = QColor(a), QColor(b)
    return QColor(*(round(p + (q - p) * share) for p, q in zip(a.getRgb()[:3], b.getRgb()[:3])))


def paint(items, style, theme):
    """The colours of a style on every part that has a heading's colour. Rails, arrows and words stay as they are."""
    from app.charts import theme_chart_colors
    accent, ground, ink = QColor(theme["accent"]), QColor(theme["background"]), QColor(theme["title"])
    colours = [QColor(one) for one in theme_chart_colors(theme)]
    many = max((item["diagram"].get("of") or 0 for item in items), default=0) + 1
    for item in items:
        mark = item["diagram"]
        mark.pop("look", None)
        mark.pop("style", None)
        if style != "theme":
            mark["style"] = style
        if item["type"] != "shape" or item.get("role") not in ("accent", "soft") or style == "theme" or "picture" in mark:
            continue
        strong, n = item["role"] == "accent", mark.get("of")
        colour, more = accent if strong else QColor(theme["soft"]), {}
        if style == "colours" and n is not None:
            own = colours[n % len(colours)]
            colour = own if strong else mixed(own, ground, .8)
        elif style == "shades" and n is not None and strong:
            colour = mixed(accent, ground, .62 * n / max(1, many - 1))
        elif style == "blend":
            colour = accent if strong else mixed(accent, ground, .82)
            more = {"fill_style": "linear", "fill2": (mixed(accent, ink, .45) if strong else mixed(accent, ground, .6)).name()}
        elif style == "light":
            colour = mixed(accent, ground, .72 if strong else .88)
        elif style == "lines":
            colour = ground
            more = {"outline_width": 2.5 if strong else 1.5, "outline_color": (accent if strong else mixed(accent, ground, .4)).name()}
        elif style == "dark":
            colour = mixed(ink, ground, .12) if strong else mixed(ink, ground, .8)
        if item.get("outline_color"):               # a line that parts it from what is behind
            item["outline_color"] = ground.name()
        item.update(color=colour, **more)
        mark["look"] = _look(item)


def _look(item):
    return [QColor(item["color"]).name(), *(str(item.get(key, "")) for key in PAINT[1:])]


def repaint(items, theme):
    """The parts of diagrams with a style of their own, in another theme's colours."""
    groups = {}
    for item in items:
        if (item.get("diagram") or {}).get("style"):
            groups.setdefault((item.get("group"), item["diagram"]["style"]), []).append(item)
    for (_, style), parts in groups.items():
        paint(parts, style, theme)


def fit_words(items, canvas):
    written = [item for item in items if item.get("text")]
    main = [item for item in written if item["diagram"]["line"] >= 0]
    size = min((fitted(item, canvas) for item in main), default=LARGEST)
    for item in written:
        item["font"] = size
        where = item["diagram"].get("keep")
        if item["type"] == "text" and where:     # in the middle of its place, or on its lower edge
            tall = min(item["h"], canvas.text_layout(item).boundingRect().height())
            item["y"] += (item["h"] - tall) * (.5 if where == "middle" else 1)
            item["h"] = tall


def fitted(item, canvas):
    from app.widgets.canvas import words_place
    left, top, wide, high = words_place(item) if item["type"] == "shape" else (0, 0, 1, 1)
    w, h = item["w"] * wide, item["h"] * high
    size = LARGEST
    while size > SMALLEST:
        trial = {**item, "type": "text", "font": size, "w": w, "h": h, "alignment": "center"}
        if canvas.text_layout(trial).boundingRect().height() <= h:
            break
        size -= 1
    # No word is broken over two lines.
    return max(SMALLEST, min(size, whole_words(item, size, w)))


def whole_words(item, size, w):
    from PySide6.QtGui import QFont, QFontMetricsF
    from app.font_fallback import qfont
    while size > SMALLEST:
        font = qfont(item["font_family"])
        font.setPixelSize(size)
        font.setWeight(QFont.Weight(700 if item.get("runs") else item.get("font_weight", 400)))
        metrics = QFontMetricsF(font)
        if max((metrics.horizontalAdvance(word) for word in item["text"].split()), default=0) <= w - 6:
            break
        size -= 1
    return size


def keep_style(items, before):
    old = [item for item in before if item.get("diagram")]
    if not old or not items or old[0]["diagram"]["kind"] != items[0]["diagram"]["kind"]:
        return
    first = lambda item: str(item.get("text", "")).split("\n")[0].strip()
    lines = [item for item in old if item["diagram"]["line"] >= 0]
    rest = [item for item in old if item["diagram"]["line"] < 0]
    used, pairs, new = set(), [], [item for item in items if item["diagram"]["line"] >= 0]
    for match in (lambda a, b: first(a) == first(b), lambda a, b: a["diagram"]["line"] == b["diagram"]["line"]):
        for item in new:
            if any(item is one for one, _ in pairs):
                continue
            found = next((one for one in lines if id(one) not in used and match(item, one)), None)
            if found is not None:
                used.add(id(found))
                pairs.append((item, found))
    pairs += zip([item for item in items if item["diagram"]["line"] < 0], rest)
    restyled = old[0]["diagram"].get("style", "theme") != items[0]["diagram"].get("style", "theme")
    for item, was in pairs:
        if item["type"] != was["type"] or item.get("shape") != was.get("shape"):
            continue
        for key in STYLE:
            if key == "font_weight" and ("runs" in item) != ("runs" in was):
                continue
            if key in was:
                item[key] = was[key]
            elif key not in ("font_family", "font_weight"):
                item.pop(key, None)
        # Colours: those of the style unless they were changed by hand since, and those of a newly chosen style always.
        look = was["diagram"].get("look")
        if restyled or look and look == _look(was):
            continue
        for key in (*PAINT, "role"):
            if key in was:
                item[key] = was[key]
            elif key not in ("color", "role"):
                item.pop(key, None)
