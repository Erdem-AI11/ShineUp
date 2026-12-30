"""The morph transition: what two slides share flows to its new place, size, turn and colour; the rest fades.

Usual way: copy a slide, move things on the copy, give the copy this transition. Objects are paired by what they
are (the same text, picture, drawing, shape ...), so slides made apart from each other work as well.

A plain shape is drawn anew at every moment, so its corners and lines stay sharp while it grows, and one shape can
flow into another. Everything else moves as a picture of itself; where its look differs, one picture turns into the
other. Whatever stands still is one picture together."""
import math
from difflib import SequenceMatcher
from types import SimpleNamespace

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPolygonF, QTransform

from app import trim

# What says nothing about how an object looks.
SILENT = {"uid", "morph_id", "name", "group", "movable", "link", "slide_zoom", "locked", "role", "hidden", "from_master", "master_ref", "heading", "anims", "poster", "trim",
          "poll_id", "entry_effect", "entry_order", "entry_start", "entry_trigger", "entry_delay", "entry_duration", "entry_direction", "alt", "alt_text"}
PLACE = {"x", "y", "w", "h", "rotation", "opacity"}
MOST = 4096             # pixels along one side of an object's picture


# ----- what a slide shows --------------------------------------------------------------------------------------
class Scene:
    """A slide as it stands on the screen: its objects without those still to come or already gone."""

    def __init__(self, items, background, image, style, size, canvas=None):
        self.items, self.background, self.image, self.style, self.size = items, QColor(background), image, style, size
        self.views = {}
        self.canvas = canvas

    @classmethod
    def of_canvas(cls, canvas, coming=False):
        """coming: the slide that comes now; what has only begun to enter is not there yet."""
        contest = getattr(canvas, "contest", None)
        if contest is not None and contest.scene:
            raise ValueError("a contest's own page")
        items, views, clocks = [], {}, getattr(canvas, "countdowns", None) or {}
        for index, item in canvas.layered():
            entered = canvas.entry_progress(item)
            if entered is not None and (entered < 1 if coming else entered <= 0):
                continue
            item = _after(item, canvas.slide_w, canvas.slide_h, lambda anim: canvas.anim_progress(item, anim) or 0)
            if item is not None:
                if index in clocks:
                    views[len(items)] = clocks[index]
                items.append(item)
        scene = cls(items, canvas.background, canvas.background_image, canvas.background_style,
                    (canvas.slide_w, canvas.slide_h), canvas)
        scene.views = views
        return scene

    @classmethod
    def of_page(cls, page, coming=False):
        from app.entrances import animated_shape
        from app.slide_size import slide_size
        size = slide_size(page)
        items = [item if coming else _after(item, *size, lambda anim: 1) for item in page["items"]
                 if not (coming and animated_shape(item))]
        return cls([item for item in items if item is not None], page["background"], page.get("background_image", ""),
                   page.get("background_style"), size)


def _after(item, across, down, progress):
    """The object where its motion paths have brought it, or None when it has left."""
    from app.animations import anims_of, path_offset
    for anim in anims_of(item):
        done = progress(anim) if isinstance(anim, dict) else 0
        if done and anim.get("class") == "exit" and done >= 1:
            return None
        if done and anim.get("class") == "path":
            dx, dy = path_offset(anim, QRectF(0, 0, across, down), done)
            item = {**item, "x": item["x"] + dx, "y": item["y"] + dy}
    return item


# ----- which object is which -----------------------------------------------------------------------------------
def family(item):
    kind = item.get("type", "text")
    if kind == "image":
        return "web" if item.get("web") else "camera" if item.get("camera") else "model" if item.get("model") else "image"
    return "countdown" if kind == "text" and item.get("countdown") else kind


def _ink(item):
    points = item.get("parts") or item.get("points") or []
    return len(points), str(points[:3])[:300], str(points[-2:])[-300:]


def likeness(a, b, sole_role=False):
    """How surely two objects of one kind are the same one; under 50 they are not."""
    kind = family(a)
    if a.get("uid") and a.get("uid") == b.get("uid") or a.get("master_ref") and a.get("master_ref") == b.get("master_ref"):
        return 1000
    sure = 0
    if kind == "text":
        one, two = a.get("text", "").strip(), b.get("text", "").strip()
        if one and one == two:
            sure = 200
        elif one and two:
            match = SequenceMatcher(None, one[:300], two[:300], False)
            alike = match.ratio() if match.real_quick_ratio() > .6 and match.quick_ratio() > .6 else 0
            sure = 100 * alike if alike > .6 else 0
        if sole_role and sure < 60:
            sure = 60
    elif kind == "image":
        sure = 200 if a.get("path") == b.get("path") else 0
    elif kind == "model":
        sure = 200 if a["model"].get("path") == b["model"].get("path") else 0
    elif kind == "web":
        sure = 200 if a["web"].get("id") == b["web"].get("id") else 0
    elif kind == "camera":
        sure = 200 if a["camera"].get("id") == b["camera"].get("id") else 60
    elif kind == "stroke":
        sure = 200 if _ink(a) == _ink(b) else 0
    elif kind == "code":
        sure = 200 if a.get("text") == b.get("text") else 90 if a.get("lang") == b.get("lang") else 60
    elif kind == "poll":
        sure = 200 if a.get("question") == b.get("question") else 0
    elif kind == "shape":
        words = a.get("text", "").strip()
        sure = 60 if a.get("shape") == b.get("shape") and a.get("icon") == b.get("icon") and a.get("formula") == b.get("formula") else 0
        if sure and (a.get("icon") or a.get("formula")):
            sure = 160                # the same drawing among thousands: surely the same thing
        if words and words == b.get("text", "").strip():
            sure += 100
        elif words and b.get("text", "").strip():
            sure -= 20
    else:                                              # charts, tables, countdowns, lines
        sure = 60 if a.get("shape") == b.get("shape") and a.get("chart") == b.get("chart") else 40
    near = _overlap(a, b)
    if not sure and near > .7:
        sure = 50                                      # another one in the very same place
    if not sure:
        return 0
    if a.get("name") and a.get("name") == b.get("name"):
        sure += 40
    far = math.hypot(_middle(a).x() - _middle(b).x(), _middle(a).y() - _middle(b).y())
    return sure + (12 if QColor(a.get("color", "")) == QColor(b.get("color", "")) else 0) + 10 * near \
        + 8 * _alike(abs(a["w"] * a["h"]), abs(b["w"] * b["h"])) + 6 * max(0, 1 - far / 900)


def _middle(item):
    return QRectF(item["x"], item["y"], item["w"], item["h"]).center()


def _alike(one, two):
    return min(one, two) / max(one, two, 1e-6)


def _overlap(a, b):
    one, two = (QRectF(i["x"], i["y"], i["w"], i["h"]).normalized() for i in (a, b))
    shared = one.intersected(two)
    common = shared.width() * shared.height()
    return common / max(1e-6, one.width() * one.height() + two.width() * two.height() - common)


def pairs(old, new, only=False):
    """[(number in old, number in new)]: the pairs the user made, then what the slides share. With `only` nothing
    but the user's pairs flows; what is the same on both slides stands still."""
    chosen = {item["morph_id"]: i for i, item in enumerate(old) if item.get("morph_id")}
    made = [(chosen.pop(item["morph_id"]), j) for j, item in enumerate(new)
            if item.get("morph_id") in chosen and family(old[chosen[item["morph_id"]]]) == family(item)]
    if not made and not only:
        return shared(old, new)
    rest_a = [i for i in range(len(old)) if i not in {i for i, _j in made}]
    rest_b = [j for j in range(len(new)) if j not in {j for _i, j in made}]
    others = [(rest_a[i], rest_b[j]) for i, j in shared([old[i] for i in rest_a], [new[j] for j in rest_b])]
    return made + [(i, j) for i, j in others if not only or not differing(old[i], new[j])]


def shared(old, new):
    """What is the same thing on both slides, the surest first; every object at most once."""
    def by_kind(items):
        found = {}
        for number, item in enumerate(items):
            found.setdefault(family(item), []).append(number)
        return found

    def sole(items, item):
        role = item.get("role")
        return bool(role) and sum(o.get("role") == role and family(o) == "text" for o in items) == 1

    made, before, after = [], by_kind(old), by_kind(new)
    for kind, first in before.items():
        second = after.get(kind, [])
        if kind == "stroke":                           # a page full of ink: by what they are, not one against all
            waiting = {}
            for j in second:
                waiting.setdefault(_ink(new[j]), []).append(j)
            for i in first:
                same = waiting.get(_ink(old[i]))
                if same:
                    made.append((i, same.pop(0)))
            continue
        first, second = first[:200], second[:200]
        roles = {j: sole(new, new[j]) for j in second} if kind == "text" else {}
        options = []
        for i in first:
            alone = kind == "text" and sole(old, old[i])
            for j in second:
                sure = likeness(old[i], new[j], alone and roles[j] and old[i].get("role") == new[j].get("role"))
                if sure >= 50:
                    options.append((-sure, abs(i - j), i, j))
        used, taken = set(), set()
        for _sure, _apart, i, j in sorted(options):
            if i not in used and j not in taken:
                used.add(i)
                taken.add(j)
                made.append((i, j))
        left, right = [i for i in first if i not in used], [j for j in second if j not in taken]
        if kind == "shape" and len(left) == len(right) == 1 and len(first) > 1:
            made.append((left[0], right[0]))           # all others have found theirs: this one became that one
    return made


def settle(old, new, only=False):
    """The new slide's objects, those already on the old one without the entrance that would play by itself:
    what is there does not come in again. One that waits for a click still does."""
    from app.entrances import animated_shape, entry_plan
    if not any(animated_shape(item) for item in new):
        return new
    steps = entry_plan(new)[0]
    here = {j for _i, j in pairs(old, new, only) if animated_shape(new[j]) and steps.get(id(new[j]), (1,))[0] == 0}
    return [{key: value for key, value in item.items() if key != "entry_effect"} if n in here else item for n, item in enumerate(new)]


def settled_page(old, page):
    return {**page, "items": settle(Scene.of_page(old).items, page["items"], bool(page.get("morph_only")))}


# ----- between two values --------------------------------------------------------------------------------------
def between(a, b, t):
    return a + (b - a) * t


def _colour(value):
    if isinstance(value, QColor):
        return value
    return QColor(value) if isinstance(value, str) and value.startswith("#") and QColor(value).isValid() else None


def mix_colour(a, b, t):
    return QColor.fromRgbF(*(max(0.0, min(1.0, between(x, y, t))) for x, y in zip(a.getRgbF(), b.getRgbF())))


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def mix(a, b, t):
    """The object between two looks of it: numbers and colours flow, the rest is the new one's."""
    made = dict(b)
    for key, value in b.items():
        other = a.get(key)
        if key in SILENT or other is value:
            continue
        if _number(value) and _number(other):
            made[key] = _turned(other, value, t) if key == "rotation" else between(other, value, t)
        elif _colour(value) is not None and _colour(other) is not None:
            made[key] = mix_colour(_colour(other), _colour(value), t)
    for key in ("radius", "outline_width", "rotation"):
        if key in a and key not in b:
            made[key] = _turned(a[key], 0, t) if key == "rotation" else between(a[key], 0, t)
        elif key in b and key not in a:
            made[key] = _turned(0, b[key], t) if key == "rotation" else between(0, b[key], t)
    return made


def _turned(a, b, t):
    """The short way round."""
    return a + ((b - a + 180) % 360 - 180) * t


def differing(a, b, ignore=()):
    empty = (None, "", 0, False, [], {})
    return {key for key in set(a) | set(b) if key not in SILENT and key not in ignore and a.get(key) != b.get(key)
            and not (a.get(key) in empty and b.get(key) in empty)}


def flows(a, b, keys):
    """Can all of these be mixed?"""
    return all(_number(a.get(k, 0) or 0) and _number(b.get(k, 0) or 0)
               or _colour(a.get(k)) is not None and _colour(b.get(k)) is not None for k in keys)


def plain(item):
    """A shape that can be drawn anew at every moment: no blur, no glass."""
    from app.graphics import shape_effect, soft_edge_amount
    return item.get("fill_style") != "glass" and shape_effect(item) is None and soft_edge_amount(item) <= 0


# ----- pictures of objects ------------------------------------------------------------------------------------
class Stage:
    """Draws a scene's objects, some at a time and on nothing, with the canvas the slides are drawn with."""

    def __init__(self, scene, scale):
        from app.widgets.canvas import SlideCanvas
        self.scene, self.scale = scene, scale
        self.canvas = canvas = SlideCanvas()
        real = scene.canvas
        if real is not None:
            canvas.image_cache = real.image_cache
            canvas.motion = real.motion
            canvas.live_polls = getattr(real, "live_polls", False)
        canvas.background, canvas.background_image, canvas.background_style = scene.background, scene.image, scene.style
        canvas.slide_w, canvas.slide_h = scene.size

    def draw(self, items, area, scale, size=None, covered=0, views=None):
        """`area` (slide units, on whole pixels) as a picture. covered None: with the background."""
        image = QImage(max(1, round(area.width() * scale)), max(1, round(area.height() * scale)),
                       QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent if covered is not None else self.canvas.background)
        canvas, kept = self.canvas, (self.canvas.slide_w, self.canvas.slide_h)
        painter = QPainter(image)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        painter.scale(scale, scale)
        painter.translate(-area.topLeft())
        canvas.items, canvas.covered, canvas.countdowns = items, covered, views or {}
        if size is not None:
            canvas.slide_w, canvas.slide_h = size
        try:
            canvas.draw_scene(painter, False, still=True)
        finally:
            painter.end()
            canvas.covered = None
            canvas.slide_w, canvas.slide_h = kept
        return image

    def ground(self):
        """The background, with the locked pictures that belong to it."""
        self.canvas.items = self.scene.items
        count = self.canvas.backdrop_count()
        picture = self.draw(self.scene.items[:count], QRectF(0, 0, *self.scene.size), self.scale, covered=None)
        return picture.convertToFormat(QImage.Format.Format_RGB32), count

    def grid(self, rect, scale):
        """The rectangle grown to whole pixels."""
        x, y = math.floor(rect.left() * scale), math.floor(rect.top() * scale)
        return QRectF(x / scale, y / scale, (math.ceil(rect.right() * scale) - x) / scale, (math.ceil(rect.bottom() * scale) - y) / scale)

    def run(self, numbers):
        """Objects that stay where they are, together: (picture, its place in slide units)."""
        items = [self.scene.items[n] for n in numbers]
        views = {place: self.scene.views[n] for place, n in enumerate(numbers) if n in self.scene.views}
        if len(items) == 1 and items[0].get("fill_style") == "glass":
            return self.glass(items[0], numbers[0])
        area = QRectF()
        for item in items:
            area = area.united(self.area(item))
        area = self.grid(area.intersected(QRectF(0, 0, *self.scene.size)), self.scale)
        return self.draw(items, area, self.scale, views=views), area

    def glass(self, item, number):
        """A card of glass with what shines through it where it lies."""
        from app.backgrounds import glass_settings
        below = self.scene.items[:number] + [item]
        self.canvas.items, self.canvas.covered = below, None     # what is behind it, before the rest is left out
        self.canvas.glass_backdrop(number, float(glass_settings(item)["glass_blur"]))
        area = self.area(item)
        return self.draw(below, area, self.scale, covered=number), area

    def caption(self, shape):
        """The words on a shape as a text of its own, or None."""
        if not shape.get("text"):
            return None
        box = self.canvas.shape_caption(shape)[0]
        return {**{key: value for key, value in box.items() if key not in ("fill_style", "effect", "countdown")},
                "type": "text", "rotation": 0}

    def area(self, item):
        from app.graphics import item_turn
        box = QRectF(item["x"], item["y"], item["w"], item["h"]).normalized()
        reach = self.reach(item)
        box = box.united(self.ink(item)).adjusted(-reach, -reach, reach, reach)
        turn = item_turn(item)
        return self.grid(turn.mapRect(box) if turn is not None else box, self.scale)

    def reach(self, item):
        from app.graphics import effect_reach
        kind = item.get("type", "text")
        reach = 3 + float(item.get("outline_width", 0) or 0)
        if kind == "shape":
            reach += effect_reach(item)
        elif kind in ("line", "stroke"):
            reach += float(item.get("thickness", 3)) * 2 + abs(item["w"]) * .2 + abs(item["h"]) * .2
        elif kind == "text":
            reach += 40 + float(item.get("font", 36)) * .5
        return reach

    def ink(self, item):
        """Where the letters really are; for the rest its box."""
        box = QRectF(item["x"], item["y"], item["w"], item["h"]).normalized()
        if family(item) != "text":
            return box
        layout, found = self.canvas.text_layout(item), QRectF()
        for row in range(layout.lineCount()):
            line = layout.lineAt(row)
            text = line.naturalTextRect()
            found = found.united(QRectF(text.x(), line.y(), max(text.width(), 1), line.height()))
        return found.translated(item["x"], item["y"]) if not found.isNull() else box

    def rows(self, item):
        layout = self.canvas.text_layout(item)
        return [layout.lineAt(row).textStart() for row in range(layout.lineCount())]

    def one(self, item, number=None, larger=1.0):
        """One object upright and by itself, off the slide's edges too: (picture, place)."""
        if item.get("fill_style") == "glass":
            return self.glass({**item, "rotation": 0, "opacity": 100}, number)
        item = {**item, "rotation": 0} if item.get("type") != "line" else item
        reach = self.reach(item)
        whole = self.ink(item).united(QRectF(item["x"], item["y"], item["w"], item["h"]).normalized())
        whole = whole.adjusted(-reach, -reach, reach, reach)
        scale = self.scale * max(1.0, larger)
        scale = min(scale, MOST / max(whole.width(), whole.height(), 1))
        area = self.grid(whole, scale)
        shown = {**item, "x": item["x"] - area.x(), "y": item["y"] - area.y()}
        if item.get("tool") != "highlighter":
            shown["opacity"] = 100
        views = {0: self.scene.views[number]} if number in self.scene.views else None
        return self.draw([shown], QRectF(0, 0, area.width(), area.height()), scale, (area.width(), area.height()), views=views), area


# ----- what is drawn at a moment --------------------------------------------------------------------------------
def lay(painter, area, picture):
    """A picture on its place. Pixel on pixel, as nearly always, it is only copied: on a 4K screen that is what
    keeps the change flowing."""
    place = painter.worldTransform().mapRect(area)
    if abs(place.width() - picture.width()) < .1 and abs(place.height() - picture.height()) < .1 \
            and abs(place.x() - round(place.x())) < .05 and abs(place.y() - round(place.y())) < .05:
        painter.save()
        painter.resetTransform()
        painter.drawImage(QPoint(round(place.x()), round(place.y())), picture)
        painter.restore()
    else:
        painter.drawImage(area, picture, QRectF(picture.rect()))


class Still:
    """Objects in their own place: standing, going or coming."""

    def __init__(self, picture, area, way, ink=False):
        self.picture, self.area, self.way, self.ink = picture, area, way, ink

    def draw(self, painter, t):
        shown = {"stays": 1.0, "goes": 1 - t / .55, "comes": (t - .45) / .55}[self.way]
        if shown <= 0 or self.picture.isNull():
            return
        painter.save()
        if self.ink:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
        painter.setOpacity(min(1.0, shown))
        lay(painter, self.area, self.picture)
        painter.restore()


class Look:
    """One picture of an object and what of it goes to the object's place: a box, or for text a corner and a size."""

    def __init__(self, picture, area, box, words=None):
        self.picture, self.area, self.box, self.words = picture, area, box, words

    def place(self, target, size):
        """Where the whole picture lies when its box lies on `target` (for text: when its letters are `size`)."""
        if self.words:
            side, own = self.words
            across = down = size / own
            x = target.x() + target.width() * side - (self.box.x() + self.box.width() * side - self.area.x()) * across
        else:
            across, down = target.width() / max(self.box.width(), .01), target.height() / max(self.box.height(), .01)
            x = target.x() - (self.box.x() - self.area.x()) * across
        return QRectF(x, target.y() - (self.box.y() - self.area.y()) * down, self.area.width() * across, self.area.height() * down)


class Moving:
    """An object on its way as a picture, or as two that turn into each other."""

    def __init__(self, a, b, ends, sizes=(1, 1), ink=False):
        self.a, self.b, self.ink, self.sizes = a, b, ink, sizes
        (self.middle_a, self.turn_a, self.box_a, self.shown_a), (self.middle_b, self.turn_b, self.box_b, self.shown_b) = ends

    def draw(self, painter, t):
        middle = QPointF(between(self.middle_a.x(), self.middle_b.x(), t), between(self.middle_a.y(), self.middle_b.y(), t))
        one, two = self.box_a, self.box_b
        box = QRectF(*(between(p, q, t) for p, q in zip(one.getRect(), two.getRect())))
        size = between(self.sizes[0], self.sizes[1], t)
        painter.save()
        painter.translate(middle)
        turn = _turned(self.turn_a, self.turn_b, t)
        if turn:
            painter.rotate(turn)
        painter.setOpacity(max(0.0, min(1.0, between(self.shown_a, self.shown_b, t))))
        if self.ink:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
        if self.a is None or self.b is None:
            look = self.a or self.b
            painter.drawImage(look.place(box, size), look.picture, QRectF(look.picture.rect()))
        else:
            self.blend(painter, box, size, t)
        painter.restore()

    def blend(self, painter, box, size, t):
        """Both together as one picture first: drawn one over the other they would let the slide shine through."""
        places = self.a.place(box, size), self.b.place(box, size)
        view = painter.deviceTransform()
        area = view.mapRect(places[0].united(places[1])).toAlignedRect().intersected(
            QRect(0, 0, painter.device().width(), painter.device().height()))
        if area.isEmpty():
            return
        both = QImage(area.size(), QImage.Format.Format_ARGB32_Premultiplied)
        both.fill(Qt.GlobalColor.transparent)
        layer = QPainter(both)
        layer.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.Antialiasing)
        layer.setTransform(view * QTransform.fromTranslate(-area.x(), -area.y()))
        for look, place, share in ((self.a, places[0], 1 - t), (self.b, places[1], t)):
            layer.setOpacity(share)
            layer.drawImage(place, look.picture, QRectF(look.picture.rect()))
            layer.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        layer.end()
        painter.resetTransform()
        painter.drawImage(area.topLeft(), both)


class Drawn:
    """A plain shape, line or drawing, made anew at every moment."""

    def __init__(self, stage, a, b):
        self.stage, self.a, self.b = stage, a, b

    def draw(self, painter, t):
        canvas = self.stage.canvas
        item = mix(self.a, self.b, t)
        item["opacity"] = between(self.a.get("opacity", 100), self.b.get("opacity", 100), t)
        reach = 4000
        canvas.items, canvas.covered = [{**item, "x": item["x"] + reach, "y": item["y"] + reach}], 0
        kept = canvas.slide_w, canvas.slide_h
        canvas.slide_w = canvas.slide_h = 3 * reach    # its own edges do not cut a shape that comes from outside
        painter.save()
        painter.translate(-reach, -reach)
        try:
            canvas.draw_scene(painter, False, still=True)
        finally:
            painter.restore()
            canvas.covered = None
            canvas.slide_w, canvas.slide_h = kept


class Reshaped:
    """One plain shape flowing into another: both outlines as rings of points that pair up."""

    def __init__(self, a, b):
        self.a, self.b = a, b
        self.rings = _rings(_ring(a), _ring(b))

    def draw(self, painter, t):
        from app.graphics import _outline_pen, shape_brush
        item = {**mix(self.a, self.b, t), "rotation": 0}
        middle = QRectF(item["x"], item["y"], item["w"], item["h"]).center()
        ring = QPolygonF([QPointF(middle.x() + between(p[0], q[0], t), middle.y() + between(p[1], q[1], t)) for p, q in zip(*self.rings)])
        path = QPainterPath()
        path.addPolygon(ring)
        path.closeSubpath()
        painter.save()
        turn = _turned(float(self.a.get("rotation", 0) or 0), float(self.b.get("rotation", 0) or 0), t)
        painter.translate(middle)
        painter.rotate(turn)
        painter.translate(-middle)
        painter.setOpacity(max(0.0, min(1.0, between(self.a.get("opacity", 100), self.b.get("opacity", 100), t) / 100)))
        painter.fillPath(path, shape_brush({**item, "flip_h": False, "flip_v": False}))
        width = float(item.get("outline_width", 0) or 0)
        if width > 0:
            ink = (self.b if self.b.get("outline_width") else self.a).get("outline_color") or "#2a2d31"
            painter.strokePath(path, _outline_pen(item, _colour(item.get("outline_color")) or QColor(ink), width))
        painter.restore()


def _ring(item):
    """The outline about the shape's middle, or None when it is not one ring."""
    from app.graphics import vector_path
    upright = {**item, "rotation": 0}
    middle = _middle(item)
    grown = QTransform.fromScale(8, 8)                # curves in fine steps
    found = [p for p in vector_path(upright).toSubpathPolygons(grown) if p.count() > 2]
    if len(found) != 1:
        return None
    points = [(p.x() / 8 - middle.x(), p.y() / 8 - middle.y()) for p in found[0]]
    if math.dist(points[0], points[-1]) < .01:
        points.pop()
    area = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]))
    points = points if area > 0 else points[::-1]
    start = min(range(len(points)), key=lambda n: abs(math.atan2(points[n][1], points[n][0]) + math.pi / 2))
    return points[start:] + points[:start]            # both begin at the top and go the same way round


def _rings(one, two):
    def marks(points):
        lengths = [0.0]
        for p, q in zip(points, points[1:] + points[:1]):
            lengths.append(lengths[-1] + math.dist(p, q))
        return [length / max(lengths[-1], 1e-6) for length in lengths]

    def along(points, places, at):
        points, made, n = points + points[:1], [], 0
        for place in at:
            while n < len(places) - 2 and places[n + 1] < place:
                n += 1
            share = (place - places[n]) / max(places[n + 1] - places[n], 1e-9)
            made.append((between(points[n][0], points[n + 1][0], share), between(points[n][1], points[n + 1][1], share)))
        return made
    first, second = marks(one), marks(two)
    at = sorted({round(place, 7) for place in first[:-1] + second[:-1]})
    return along(one, first, at), along(two, second, at)


# ----- the change itself -----------------------------------------------------------------------------------------
def stacked(both, own, others):
    """The order from bottom to top as (number here, number there), None where it is on one slide only. `both` is
    sorted by the number here; what is only there lies over everything that it lay on there."""
    rows = sorted([(here, there) for here, there in both] + [(here, None) for here in own])
    held = {}
    for there in others:
        below = max((here for here, other in both if other < there), default=None)
        held.setdefault(below, []).append((None, there))
    made = held.get(None, [])[:]
    for row in rows:
        made.append(row)
        made += held.get(row[0], []) if row[1] is not None else []
    return made


class Morph:
    """Morph(what the canvas shows now, pixels across), then meet(the new slide), then paint(painter, t, where)."""

    def __init__(self, scene, width, only=False):
        self.old, self.width, self.only = scene, max(2, round(width)), only
        self.scale = self.width / scene.size[0]
        self.first = Stage(scene, self.scale)
        self.early = {}
        motion = getattr(scene.canvas, "motion", None)
        for number, item in enumerate(scene.items):    # a video or camera has its picture only while it runs
            if motion is not None and (item.get("camera") or trim.key(item) in motion.clips):
                self.early[number] = self.first.one(item, number)
        self.grounds = [self.first.ground()]
        self.first.canvas.motion = SimpleNamespace(clips={}, feeds={})

    @classmethod
    def begin(cls, canvas, width, only=False):
        """From what the canvas shows, or None when that cannot flow anywhere."""
        try:
            return cls(Scene.of_canvas(canvas), width, only)
        except Exception:                              # the show goes on, with a fade
            return None

    def meet(self, scene):
        if scene.size != self.old.size:
            raise ValueError("another slide shape")
        self.new = scene
        self.second = Stage(scene, self.scale)
        self.grounds.append(self.second.ground())
        (under, low_a), (over, low_b) = self.grounds
        self.grounds = [under] if under == over else [under, over]
        found = [(i + low_a, j + low_b) for i, j in pairs(self.old.items[low_a:], scene.items[low_b:], self.only)]
        self.ways = {}
        going = [n for n in range(low_a, len(self.old.items)) if n not in {i for i, _j in found}]
        coming = [n for n in range(low_b, len(scene.items)) if n not in {j for _i, j in found}]
        after = [("goes", i, None) if j is None else ("comes", None, j) if i is None else ("pair", i, j)
                 for j, i in stacked(sorted((j, i) for i, j in found), coming, going)]
        self.tracks = self.late = self.build(after)
        if [i for i, _j in sorted(found)] != [i for i, _j in sorted(found, key=lambda pair: pair[1])]:
            # Something changes places with what it lay on: that happens halfway.
            before = [("comes", None, j) if i is None else ("goes", i, None) if j is None else ("pair", i, j)
                      for i, j in stacked(sorted(found), going, coming)]
            self.tracks = self.build(before)
        return self

    def build(self, order):
        tracks, run, way = [], [], None

        def close():
            if run:
                stage = self.first if way == "goes" else self.second
                alone = stage.scene.items[run[0]] if len(run) == 1 else {}
                tracks.append(Still(*stage.run(run), way, alone.get("tool") == "highlighter"))
            run.clear()
        for kind, i, j in order:
            number = i if kind == "goes" else j
            item = (self.old if kind == "goes" else self.new).items[number]
            if kind == "goes" and i in self.early:
                close()
                there = self.end(item, self.first.ink(item))
                tracks.append(Moving(self.look(self.first, item, i), None, (there, (*there[:3], 0.0)), self.sizes(item, item)))
                continue
            if kind == "pair":
                a = self.old.items[i]
                kind = "stays" if i not in self.early and self.same(a, item) and not differing(a, item, ()) else "pair"
            by_itself = item.get("tool") == "highlighter" or item.get("fill_style") == "glass"
            if kind == "pair" or kind != way or by_itself or run and self.lonely(kind, run[-1]):
                close()
            way = kind
            if kind == "pair":
                if j not in self.ways:
                    self.ways[j] = self.moving(i, j)
                tracks += self.ways[j]
            else:
                run.append(number)
        close()
        return tracks

    def lonely(self, way, number):
        item = (self.old if way == "goes" else self.new).items[number]
        return item.get("tool") == "highlighter" or item.get("fill_style") == "glass"

    def same(self, a, b):
        """Does one picture do for both, only at another place, turn or size?"""
        kind = family(a)
        if kind in ("poll", "countdown"):
            return not differing(a, b, PLACE - {"w", "h"})
        if a.get("fill_style") == "glass" or b.get("fill_style") == "glass":
            return False                               # what shines through it changes with its place
        if kind == "text":
            if differing(a, b, PLACE | {"font", "alignment"}) or a.get("runs") and a.get("font") != b.get("font"):
                return False
            if a.get("alignment") != b.get("alignment") and len(self.first.rows(a)) > 1:
                return False
            return (a.get("font") == b.get("font") or not a.get("letter_spacing") and not a.get("line_spacing")) \
                and self.first.rows(a) == self.second.rows(b)
        if kind in ("image", "camera", "model", "web"):
            from app.crop import is_cropped
            if differing(a, b, PLACE | ({"path"} if kind == "camera" else set())):
                return False
            straight = kind == "image" and not is_cropped(a) and not a.get("soft_edge")
            return straight or _alike(a["w"] * b["h"], b["w"] * a["h"]) > .985
        return not differing(a, b, PLACE - {"w", "h"}) and a["w"] == b["w"] and a["h"] == b["h"]

    def moving(self, i, j):
        a, b = self.old.items[i], self.new.items[j]
        kind, ink = family(a), a.get("tool") == "highlighter" and b.get("tool") == "highlighter"
        if self.same(a, b):
            if kind == "text" and a.get("font") != b.get("font"):
                # Letters of one size are not quite those of another enlarged: each is itself at its own end.
                looks = self.look(self.first, a, i), self.look(self.second, b, j)
                for look in looks:
                    look.words = None
                return [Moving(*looks, self.ends(a, b), ink=ink)]
            grown = abs(b["w"]) / max(abs(a["w"]), 1)
            if i in self.early or kind == "camera" or grown <= 1 and kind not in ("poll", "countdown"):
                look = self.look(self.first, a, i)
            else:
                look = self.look(self.second, b, j)
            return [Moving(look, None, self.ends(a, b), self.sizes(a, b), ink)]
        if kind in ("line", "stroke") and not ink:
            keys = differing(a, b, PLACE)
            if flows(a, b, keys):
                return [Drawn(self.second, a, b)]
        if kind == "shape":
            return self.shape(a, b, i, j)
        return [Moving(self.look(self.first, a, i), self.look(self.second, b, j), self.ends(a, b), self.sizes(a, b), ink)]

    def shape(self, a, b, i, j):
        """The shape, and the words on it by themselves: they do not stretch with it."""
        bare = [{**item, "text": ""} for item in (a, b)]
        words = [self.first.caption(a), self.second.caption(b)]
        made = None
        if plain(a) and plain(b) and flows(a, b, differing(a, b, PLACE | {"shape", "text", "font", "font_family", "font_weight",
                                                                         "bold", "italic", "thickness", "dash", "alignment", "runs",
                                                                         "flip_h", "flip_v", "outline_color"})):
            if a.get("shape") == b.get("shape") and all(bool(a.get(k)) == bool(b.get(k)) for k in ("flip_h", "flip_v")):
                made = Drawn(self.second, *bare)
            elif _ring(a) and _ring(b):
                made = Reshaped(*bare)
        if made is None:
            made = Moving(self.look(self.first, bare[0], i), self.look(self.second, bare[1], j), self.ends(a, b))
        tracks = [made]
        looks = [self.look(stage, text, None) if text else None
                 for stage, text in ((self.first, words[0]), (self.second, words[1]))]
        if any(looks):
            one, two = words[0] or words[1], words[1] or words[0]
            ends = [self.end(item, stage.ink(text), text, there) for item, stage, text, there in
                    ((a, self.first if words[0] else self.second, one, bool(words[0])),
                     (b, self.second if words[1] else self.first, two, bool(words[1])))]
            tracks.append(Moving(*looks, ends, (one["font"], two["font"])))
        return tracks

    def look(self, stage, item, number):
        if number in self.early and stage is self.first:
            picture, area = self.early[number]
        else:
            picture, area = stage.one(item, number)
        words = None
        if family(item) == "text":
            from app.graphics import resolved_text_alignment
            words = {"left": 0.0, "right": 1.0}.get(resolved_text_alignment(item), .5), float(item.get("font", 36))
        return Look(picture, area, stage.ink(item), words)

    def end(self, item, ink, words=None, there=True):
        middle = _middle(item)
        return (middle, float(item.get("rotation", 0) or 0) if item.get("type") != "line" else 0.0, ink.translated(-middle),
                (min(100, float(item.get("opacity", 100))) / 100 if item.get("tool") != "highlighter" else 1.0) if there else 0.0)

    def ends(self, a, b):
        return self.end(a, self.first.ink(a)), self.end(b, self.second.ink(b))

    @staticmethod
    def sizes(a, b):
        return float(a.get("font", 36) or 36), float(b.get("font", 36) or 36)

    def paint(self, painter, t, where):
        """The moment t (0..1) on `where`, a rectangle of the painter's own units."""
        painter.save()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        painter.setClipRect(where, Qt.ClipOperation.IntersectClip)
        painter.translate(where.topLeft())
        painter.scale(where.width() / self.old.size[0], where.height() / self.old.size[1])
        for number, ground in enumerate(self.grounds):
            painter.setOpacity(1.0 if not number else t)
            lay(painter, QRectF(0, 0, *self.old.size), ground)
        painter.setOpacity(1.0)
        for track in self.tracks if t < .5 else self.late:
            track.draw(painter, t)
        painter.restore()


# ----- in a show ---------------------------------------------------------------------------------------------------
def length_of(page):
    """Milliseconds the morph to this slide takes."""
    try:
        return max(200, min(5000, int(page.get("morph_ms") or 900)))
    except (TypeError, ValueError):
        return 900


def style_of(pages, shown, index):
    """The transition from slide `shown` to slide `index`. One step back from a slide that morphed in, the morph
    runs backwards."""
    if shown == index + 1 and pages[shown].get("transition") == "morph":
        return "morph"
    return pages[index].get("transition")


def page_of(pages, shown, index):
    """The slide whose settings the morph between these two has: the later one."""
    return pages[shown if shown == index + 1 else index]


class ShowMorph:
    """The morph of one view of a show. where() is the slide's place on the view, in the view's own units; `redraw`
    draws the slide as it is now; `page` has the settings (see page_of)."""

    def __init__(self, canvas, where, ratio, redraw, page=None):
        from app.graphics import MORPH_MOST
        self.canvas, self.where, self.redraw = canvas, where, redraw
        self.ms, self.only = length_of(page or {}), bool((page or {}).get("morph_only"))
        place = where()
        self.morph = Morph.begin(canvas, min(MORPH_MOST, place.width() * ratio), self.only) if place.width() > 1 else None

    def meet(self, layer):
        """The new slide is there: False when nothing can flow to it."""
        try:
            self.morph.meet(Scene.of_canvas(self.canvas, coming=True))
        except Exception:                              # the show goes on, with a fade
            return False
        layer.morph, layer.where = self.morph, self.where()
        entrances = self.canvas.shape_animation        # they wait until everything has arrived
        if entrances.state() == entrances.State.Running:
            entrances.pause()
        return True

    def over(self):
        entrances = self.canvas.shape_animation
        if entrances.state() == entrances.State.Paused:
            entrances.resume()
            self.redraw()
