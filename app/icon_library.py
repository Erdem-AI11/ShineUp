"""The icon library: ready-made drawings (Tabler Icons, MIT) to put on a slide, found by name.

On a slide an icon is a shape whose `shape` is "icon": `icon` its name, `icon_style` "outline" or "filled",
`icon_weight` the thickness of its lines in percent. So colour, effects, turning, animation and Morph are those of
every shape. The drawings live in one packed file, made by installer/make_icon_library.py."""
import json
import re
import zlib
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPainterPathStroker, QTransform

from app.core import APP_DIR

MIME = "application/x-shineup-icon"
LIBRARY = APP_DIR / "assets" / "icons" / "library.bin"
GRID = 24                  # every drawing's own square
FINE = 20                  # how much larger outlines are made: their joins are only as smooth as their size
LINE = 2.0                 # the lines' thickness at 100%
WEIGHTS = 40, 180          # percent
AT_ONCE = {"chess-rook"}   # joined line by line these come out with a hole; all lines together they do not


@lru_cache(maxsize=1)
def library():
    try:
        return json.loads(zlib.decompress(LIBRARY.read_bytes()).decode("utf-8"))
    except (OSError, ValueError, zlib.error):
        return {"version": "", "icons": {}, "sections": [], "words": {}}


def there(name):
    return name in library()["icons"]


def has_filled(name):
    return bool(library()["icons"].get(name, ("", "", ""))[1])


def sections():
    return library()["sections"]


# ----- drawings ----------------------------------------------------------------------------------------------
_PARTS = re.compile(r"([MmLlHhVvCcSsQqTtAaZz])|(-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?)")
_TAKES = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


def svg_path(text):
    """An SVG path's `d` as a QPainterPath."""
    from app.svg_arc import arc_to
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.WindingFill)
    marks = _PARTS.findall(text)
    at, order, here, start, last = 0, "", QPointF(), QPointF(), None      # last: the control point a smooth curve mirrors
    while at < len(marks):
        if marks[at][0]:
            order = marks[at][0]
            at += 1
        kind = order.upper()
        count = _TAKES.get(kind, 0)
        if kind == "Z":
            path.closeSubpath()
            here, last, order = QPointF(start), None, ""
            continue
        values = [float(mark[1]) for mark in marks[at:at + count] if mark[1]]
        if not count or len(values) < count:
            break
        at += count
        base = here if order.islower() else QPointF()
        if kind == "H":
            here, last = QPointF(values[0] + base.x(), here.y()), None
            path.lineTo(here)
        elif kind == "V":
            here, last = QPointF(here.x(), values[0] + base.y()), None
            path.lineTo(here)
        elif kind == "A":
            end = QPointF(values[5], values[6]) + base
            arc_to(path, here, values[0], values[1], values[2], bool(values[3]), bool(values[4]), end)
            here, last = end, None
        else:
            points = [QPointF(x, y) + base for x, y in zip(values[::2], values[1::2])]
            if kind == "M":
                path.moveTo(points[0])
                start, last = QPointF(points[0]), None
                order = "l" if order.islower() else "L"          # further pairs are lines
            elif kind == "L":
                path.lineTo(points[0])
                last = None
            elif kind in "CS":
                if kind == "S":
                    points.insert(0, here * 2 - last[1] if last and last[0] == "C" else QPointF(here))
                path.cubicTo(*points)
                last = "C", points[1]
            else:
                if kind == "T":
                    points.insert(0, here * 2 - last[1] if last and last[0] == "Q" else QPointF(here))
                path.quadTo(*points)
                last = "Q", points[0]
            here = QPointF(points[-1])
    return path


def _parts(name):
    """The lines of an icon, each with whether it is filled as well."""
    about = library()["icons"].get(name)
    if about is None:
        tile = QPainterPath()
        tile.addRoundedRect(QRectF(4, 4, 16, 16), 3, 3)       # not in this version's library: an empty tile
        return [(tile, False)]
    return [(svg_path(part.lstrip("*")), part.startswith("*")) for part in about[0].split("|")]


@lru_cache(maxsize=1200)
def drawing(name, filled=False):
    """What a pen draws and what is filled, both in the 24-unit square."""
    lines, solid = QPainterPath(), QPainterPath()
    solid.setFillRule(Qt.FillRule.WindingFill)
    about = library()["icons"].get(name)
    if filled and about and about[1]:
        for part in about[1].split("|"):
            solid.addPath(svg_path(part))
        return lines, solid
    for path, inside in _parts(name):
        lines.addPath(path)
        if inside:
            solid.addPath(path)
    return lines, solid


@lru_cache(maxsize=600)
def outline(name, filled=False, weight=100):
    """The icon as one filled outline without overlaps, FINE times its own size."""
    large = QTransform.fromScale(FINE, FINE)
    about = library()["icons"].get(name)
    if filled and about and about[1]:
        return large.map(drawing(name, True)[1]).simplified()
    pen = QPainterPathStroker()
    pen.setWidth(LINE * FINE * weight / 100)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    pen.setCurveThreshold(.05)
    whole = QPainterPath()
    if name in AT_ONCE:
        whole = pen.createStroke(large.map(drawing(name)[0]))
        whole.setFillRule(Qt.FillRule.WindingFill)
        return whole.simplified()
    for path, solid in _parts(name):          # one by one: a line and a filled part that meet leave gaps otherwise
        path = large.map(path)
        whole = whole.united(pen.createStroke(path).simplified())
        if solid:
            whole = whole.united(path)
    return whole


@lru_cache(maxsize=600)
def frame(name, filled=False):
    """The box an icon fills at 100%, in its own units: the selection frame hugs it, whatever its thickness."""
    box = outline(name, filled).boundingRect()
    return QRectF(box.x() / FINE, box.y() / FINE, max(.5, box.width() / FINE), max(.5, box.height() / FINE))


def _facts(item):
    weight = item.get("icon_weight", 100)
    weight = int(max(WEIGHTS[0], min(WEIGHTS[1], weight))) if isinstance(weight, (int, float)) else 100
    return str(item.get("icon", "")), item.get("icon_style") == "filled", weight


def item_path(item):
    """An icon on a slide, in its box."""
    name, filled, weight = _facts(item)
    box = frame(name, filled)
    place = QTransform()
    place.translate(float(item["x"]), float(item["y"]))
    place.scale(float(item["w"]) / box.width() / FINE, float(item["h"]) / box.height() / FINE)
    place.translate(-box.x() * FINE, -box.y() * FINE)
    return place.map(outline(name, filled, weight))


def size_for(name, filled=False, side=132):
    """Width and height on the slide: icons keep their sizes to each other."""
    box = frame(name, filled)
    return box.width() * side / 20, box.height() * side / 20


# ----- names and search --------------------------------------------------------------------------------------
_PLAIN = str.maketrans("ıİğĞüÜşŞöÖçÇâîû", "iigguussooccaiu")


def folded(text):
    return str(text).translate(_PLAIN).lower().strip()


@lru_cache(maxsize=4)
def _words(language):
    """The language's words, each with the English names it stands for."""
    found = {}
    for key, meanings in library()["words"].get(language, {}).items():
        if key.startswith("-"):
            continue
        for place, meaning in enumerate(meanings):
            whole = folded(meaning)
            found.setdefault(whole, {})[key] = min(place, found.get(whole, {}).get(key, 9))
            for part in whole.split():
                if len(part) > 2:
                    found.setdefault(part, {}).setdefault(key, 3 + place)
    return found


@lru_cache(maxsize=1)
def _index():
    return {name: (tuple(name.split("-")), tuple(about[2].split())) for name, about in library()["icons"].items()}


def title(name, language="en"):
    """What an icon is called, for its tip and in the list of layers."""
    words = library()["words"].get(language, {})
    plain = re.sub(r"-\d+$", "", name)
    for key in (name, plain):
        if key in words:
            return words[key][0][:1].replace("i", "İ").upper() + words[key][0][1:] if language == "tr" else words[key][0].capitalize()
    base, _, ending = plain.rpartition("-")
    if base and "-" + ending in words and (base in words or re.sub(r"-\d+$", "", base) in words):
        return f"{title(base, language)} ({words['-' + ending][0]})"
    if words:
        # Better the name of what it is about than a foreign one: "chart-ppf" is a chart.
        parts = name.split("-")
        for end in range(len(parts) - 1, 0, -1):
            if "-".join(parts[:end]) in words:
                return title("-".join(parts[:end]), language)
    return name.replace("-", " ").capitalize()


def _match(asked, name, language):
    """How well one asked word fits an icon: lower is better, None is not at all."""
    parts, tags = _index()[name]
    if asked == name:
        return 0
    if asked in parts:
        return 2
    if asked in tags:
        return 8
    if len(asked) > 1 and any(part.startswith(asked) for part in parts):
        return 5
    if len(asked) > 2 and any(tag.startswith(asked) for tag in tags):
        return 11
    return None


def _in_language(asked, language):
    """The English names a word of the interface's language stands for, the whole word before a beginning."""
    words = _words(language)
    found = {key: place for key, place in words.get(asked, {}).items()}
    if len(asked) > 1:
        for word, keys in words.items():
            if word.startswith(asked) and word != asked:
                for key, place in keys.items():
                    found[key] = min(found.get(key, 99), 6 + place)
    return found


@lru_cache(maxsize=60)
def search(text, language="en", filled=False, limit=400):
    """Names of the icons that fit what was typed, the best first."""
    whole = " ".join(folded(text).replace("-", " ").split())
    if not whole:
        return ()
    shown = {name for _title, names in sections() for name in names}
    scores = {}

    def add(asked, first):
        """`first` narrows to what earlier words left."""
        meant, made = _in_language(asked, language), {}
        for name in (_index() if first is None else first):
            best = _match(asked, name, language)
            parts = _index()[name][0]
            for key, place in meant.items():
                own = place if key == name else place + 3 if key in parts or name.startswith(key + "-") else \
                    place + 12 if key in _index()[name][1] else None
                if own is not None and (best is None or own < best):
                    best = own
            if best is not None:
                made[name] = best + (first[name] if first else 0)
        return made

    if " " in whole and _in_language(whole, language):
        scores = add(whole, None)
    if not scores:
        for asked in whole.split():
            scores = add(asked, scores or None)
            if not scores:
                break
    names = [name for name in scores if not filled or has_filled(name)]
    names.sort(key=lambda name: (scores[name] + len(_index()[name][0]) * .6 - (2 if name in shown else 0)
                                 + (6 if name.endswith("-off") else 0), name))
    return tuple(names[:limit])
