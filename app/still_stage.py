"""The slide of a running show while something on it moves: what stands still is drawn once.

On a 4K board drawing the whole slide takes many times longer than a sixtieth of a second, most of it for words and pictures
that do not move at all. Here every object is drawn once, as a picture of its own at the screen's resolution. What stands still
goes into one picture of the slide; in each frame only the places where something moves are put together anew."""
import time
from collections import OrderedDict

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPixmap, QRegion, QTransform

from app.graphics import effect_reach, item_turn, motion_item

MOST = 220_000_000          # bytes of kept pictures; what does not fit is drawn directly
SLOW = 13                   # milliseconds: when frames keep taking longer, they are drawn half as large until nothing moves
PIECES = 4                  # places painted one by one; nearer ones are taken together
_NONE = object()
_NO_LOOK = {"x", "y", "opacity", "anims", "triggers", "group", "locked", "name", "comments"}     # changes nothing on its own picture


def changes_by_itself(item):
    """Drawn anew every time: it changes without an animation, or blends with what lies under it."""
    kind = item.get("type")
    return bool(motion_item(item) or item.get("camera") or item.get("model") or item.get("countdown") or item.get("live")
                or item.get("web") or kind in ("poll", "wheel", "code") or kind == "stroke" and item.get("tool") == "highlighter")


def runs_by_itself(canvas, item):
    """It may look different in the next frame although no animation plays: a video, a turning model or one just loaded."""
    return bool(not item.get("hidden") and (motion_item(item) or item.get("model")))


def together(places):
    """The same places as a few rectangles that do not touch each other."""
    kept = []
    for place in places:
        while not place.isEmpty():
            near = next((other for other in kept if other.intersects(place)), None)
            if near is None and len(kept) == PIECES:
                near = min(kept, key=lambda other: (other | place).width() * (other | place).height() - other.width() * other.height())
            if near is None:
                kept.append(place)
                break
            kept.remove(near)
            place = place | near
    return kept


class StillStage:
    def __init__(self, canvas):
        self.canvas = canvas
        canvas.even_letters = True
        # what an object looks like -> (its picture and place in pixels, or None; the slide it was used on last)
        self.pictures, self.weight, self.round = OrderedDict(), 0, 0
        self.forget()
        self.ahead, self.share, self.late = None, 1, 0
        self.ground, self.only, self.measuring, self.areas = True, (), False, []

    def forget(self):
        """The slide changed: the next frame begins from nothing. Pictures of objects that stayed as they are remain."""
        self.key = self.base = self.frame = None
        self.before, self.looks, self.places = [], {}, {}

    def clear(self):
        self.pictures.clear()               # the stage for the next slide looks at the same ones
        self.weight = 0
        self.forget()

    # ----- what moves ------------------------------------------------------------------------------------------------
    def moving(self, order):
        """Ids of the objects that an animation of this moment moves, or that move by themselves."""
        from app.animations import anims_of
        canvas, ids = self.canvas, set()
        running = canvas.shape_animation.state() == canvas.shape_animation.State.Running
        for _number, item in order:
            keys = [id(item), *map(id, anims_of(item))]
            plays = running and any(key in canvas.entry_plan and canvas.entry_plan[key][0] == canvas.entry_step for key in keys)
            if not plays and canvas.triggers_running():
                for key in keys:
                    entry = canvas.trigger_plan.get(key)
                    played, began = canvas.triggered.get(entry[0], (0, None)) if entry else (0, None)
                    plays = plays or began is not None and entry[1] == played - 1
            if not plays and running and item.get("type") == "code":
                plays = any(key[1] == id(item) and entry[0] == canvas.entry_step for key, entry in canvas.entry_plan.items()
                            if isinstance(key, tuple))
            if plays or runs_by_itself(canvas, item):
                ids.add(id(item))
        return ids

    def possible(self, order, moving):
        """Whether this slide can be put together from pieces at all."""
        canvas = self.canvas
        contest = getattr(canvas, "contest", None)
        if contest is not None and contest.scene or canvas.covered is not None or canvas.blends_as_picture \
                or canvas.shape_target is not None or canvas.entry_clock is not None:
            return False
        first = next((place for place, (_number, item) in enumerate(order) if id(item) in moving), None)
        if first is None:
            return True
        # Glass shows what moves under it, and the slide's lights lie over the pictures at its bottom.
        return first >= canvas.backdrop_count() and not any(
            item.get("fill_style") == "glass" for _number, item in order[first:])

    def look(self, item):
        """What its picture depends on, but not where it stands."""
        kept = self.looks.get(id(item))
        if kept is None:
            kept = self.looked(item)
            if item.get("type") == "cloud":             # its words take a colour that is read on this background
                kept = kept, self.canvas.background.rgba(), repr(self.canvas.background_style), self.canvas.background_image[:99]
            self.looks[id(item)] = kept
        return kept

    @staticmethod
    def looked(item):
        return tuple((key, value if isinstance(value, (str, int, float, bool, type(None))) else repr(value))
                     for key, value in item.items() if key not in _NO_LOOK)

    # ----- beforehand ------------------------------------------------------------------------------------------------------
    def next_slide(self, page):
        """Pictures for another slide, made with a canvas of its own while this one stands still."""
        from app.widgets.canvas import SlideCanvas
        ahead = self.ahead
        if ahead is None:
            canvas = SlideCanvas()
            canvas.setParent(self.canvas.parent())
            canvas.hide()
            ahead = self.ahead = StillStage(canvas)
        canvas = ahead.canvas
        canvas.set_slide_size(page)
        canvas.items, canvas.background = page["items"], QColor(page["background"])
        canvas.background_image, canvas.background_style = page.get("background_image", ""), page.get("background_style")
        ahead.pictures, ahead.weight, ahead.round = self.pictures, self.weight, self.round
        return ahead

    def ready(self, width, height, one=False):
        """Makes the pictures that are missing, all of them or only the next one. True when there may be more."""
        canvas = self.canvas
        if one and QGuiApplication.mouseButtons():
            return True                     # somebody writes or drags: later
        self.width, self.height, self.looks, self.places = width, height, {}, {}
        self.key = None                      # the next frame looks at the objects anew
        self.across, self.down = width / canvas.slide_w, height / canvas.slide_h
        for item in canvas.items:
            if one and item.get("model") and not item.get("hidden"):
                from app.models import models
                first = models()._power is None
                if models().usable():       # the graphics card is started and the model read before it is on show
                    models().find(item["model"]["path"])
                if first:
                    return True
            if item.get("hidden") or changes_by_itself(item) or item.get("fill_style") == "glass":
                continue
            before = len(self.pictures)
            turn = item_turn(item) if item.get("type") != "shape" else None
            self.picture(item, turn is not None)
            if one and len(self.pictures) > before:
                return True
        return False

    # ----- one frame ---------------------------------------------------------------------------------------------------
    def draw(self, width, height):
        """(the slide's picture, the part of it that is new), or None when the slide has to be drawn whole."""
        began = time.perf_counter()
        order = self.canvas.layered()
        moving = self.moving(order)
        if not moving or width < 2000:
            self.share, self.late = 1, 0
        elif self.late > 3:
            self.share = 2
        before = self.key
        drawn = self.put_together(order, moving, round(width / self.share), round(height / self.share))
        if self.key == before:              # not the first frame, which has more to do
            self.late = self.late + 1 if (time.perf_counter() - began) * 1000 > SLOW else max(0, self.late - 1)
        return drawn

    def put_together(self, order, moving, width, height):
        canvas = self.canvas
        if not self.possible(order, moving):
            self.forget()
            return None
        places = [place for place, (_number, item) in enumerate(order) if id(item) in moving]
        first = places[0] if places else len(order)
        self.width, self.height = width, height
        self.across, self.down = width / canvas.slide_w, height / canvas.slide_h
        steps = (canvas.entry_step, tuple((uid, state[0], state[1] is None) for uid, state in canvas.triggered.items()))
        stands = tuple((id(item), item["x"], item["y"], item["w"], item["h"], item.get("rotation"), item.get("opacity"),
                        item.get("hidden")) for _number, item in order)
        key = (width, height, frozenset(moving), steps, stands)
        whole = key != self.key
        self.moving_ids = moving
        if whole:
            self.looks, self.places = {}, {}
            if self.base is None or self.base.size().toTuple() != (width, height):
                self.base = QPixmap.fromImage(QImage(width, height, QImage.Format.Format_RGB32))
                self.frame = QPixmap.fromImage(QImage(width, height, QImage.Format.Format_RGB32))
            self.base.fill(canvas.background)
            self.scene(self.base, True, {id(item) for _number, item in order[:first]}, None)
            self.key, self.before = key, []
        now = self.measure(moving) if moving else []
        fresh = [QRect(0, 0, width, height)] if whole else together(self.before + now)
        self.before = now
        above = {id(item) for _number, item in order[first:]}
        for piece in fresh:                 # one after the other: several at once made some effects lose stripes
            painter = QPainter(self.frame)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            painter.drawPixmap(piece, self.base, piece)
            painter.end()
            if above:
                self.scene(self.frame, False, above, piece)
        region = QRegion()
        for piece in fresh:
            region += piece
        return self.frame, region

    def scene(self, picture, ground, only, clip):
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        if clip is not None:
            painter.setClipRect(clip)
        painter.scale(self.across, self.down)
        self.ground, self.only, self.clip = ground, only, clip
        self.canvas.stage = self
        try:
            self.canvas.draw_scene(painter, False)
        finally:
            self.canvas.stage = None
            painter.end()

    def measure(self, moving):
        """Where the moving objects are in this frame: the scene is gone through without drawing them."""
        self.measuring, self.areas = True, []
        try:
            self.scene(self.nothing(), False, moving, None)
        finally:
            self.measuring = False
        slide = QRect(0, 0, self.width, self.height)
        return together([area & slide for area in self.areas])

    def nothing(self):
        """Something to paint on that keeps nothing: only the places are asked for."""
        kept = self.__dict__.get("_nothing")
        if kept is None:
            from PySide6.QtGui import QPicture
            kept = self._nothing = QPicture()
        return kept

    # ----- asked by SlideCanvas.draw_scene ------------------------------------------------------------------------------
    def paint(self, painter, item, shown):
        """True when the object (as `shown` by its emphasis) is dealt with; False when the canvas has to draw it."""
        now = painter.combinedTransform()
        turn = item_turn(item) if item.get("type") != "shape" else None         # a shape's own picture is turned already
        home = QTransform.fromScale(self.across, self.down) if turn is None else turn * QTransform.fromScale(self.across, self.down)
        # Only pushed aside, or not even that: its picture lies on the screen's own pixels. Else it is turned or grown now.
        still = abs(now.m11() - home.m11()) + abs(now.m22() - home.m22()) + abs(now.m12() - home.m12()) + abs(now.m21() - home.m21()) < 1e-4
        turned = still and turn is not None
        corner = QPointF(item["x"], item["y"])
        if self.measuring or self.clip is not None and id(item) not in self.moving_ids:
            kept = self.places.get((id(item), turned))
            if kept is None:
                area = now.mapRect(self.room(item))
            elif still:
                area = QRectF(kept[0].rect()).translated(now.map(corner) + QPointF(kept[1], kept[2]))
            else:
                area = now.mapRect(QRectF(item["x"] + kept[1] / self.across, item["y"] + kept[2] / self.down,
                                          kept[0].width() / self.across, kept[0].height() / self.down))
            area = area.toAlignedRect().adjusted(-3, -3, 3, 3)
            if not self.measuring:
                if not self.clip.intersects(area):
                    return True
            else:
                if painter.hasClipping():
                    area = area.intersected(now.mapRect(painter.clipBoundingRect()).toAlignedRect().adjusted(-3, -3, 3, 3))
                self.areas.append(area)
                return True
        if changes_by_itself(item) or not still and id(item) not in self.moving_ids:
            return False                    # what stays turned or grown by an animation is drawn sharp, once
        # In other colours for this one frame; words drawn right on the frame would have other edges than the kept ones.
        picture = self.picture(item, turned) if shown is item else self.make(item, turned, shown)
        if picture is None:
            return False
        pixmap, left, top = picture
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, not still)
        if still:
            place = now.map(corner) + QPointF(left, top)
            painter.setWorldTransform(QTransform())
            painter.drawPixmap(QPoint(round(place.x()), round(place.y())), pixmap)
        else:
            painter.translate(corner)
            painter.scale(1 / self.across, 1 / self.down)
            painter.drawPixmap(QPointF(left, top), pixmap)
        painter.restore()
        return True

    def room(self, item):
        """Surely enough room round an object."""
        box = QRectF(item["x"], item["y"], item["w"], item["h"]).normalized()
        if item.get("type") == "text" and not item.get("countdown"):
            words = self.canvas.text_layout(item).boundingRect()
            box = box.united(words.translated(item["x"], item["y"]))
        if item.get("type") == "shape" and item.get("rotation"):
            middle, half = box.center(), (box.width() ** 2 + box.height() ** 2) ** .5 / 2
            box = box.united(QRectF(middle.x() - half, middle.y() - half, 2 * half, 2 * half))
        more = 40 + float(item.get("outline_width", 0) or 0) + float(item.get("thickness", 0) or 0) * 3
        if item.get("type") == "shape":
            more += effect_reach(item)
        return box.adjusted(-more, -more, more, more)

    def picture(self, item, turned=False):
        """(its picture, left, top): drawn once, with left and top in pixels from the object's own corner. `turned`: as it
        lies on the slide by its own rotation."""
        # Where between two pixels it stands counts too: its edges would else be softer or sharper than on the whole slide.
        corner = self.corner(item, turned)
        part = (round(corner.x() % 1, 2), round(corner.y() % 1, 2))
        key = (self.look(item), self.width, self.height, part, turned)
        kept = self.pictures.get(key, _NONE)
        if kept is not _NONE:
            self.pictures.move_to_end(key)
            self.pictures[key] = (kept[0], self.round)
            self.places[id(item), turned] = kept[0]
            return kept[0]
        made = self.make(item, turned)
        if made is not None:
            size = made[0].width() * made[0].height() * 4
            while self.weight + size > MOST and self.pictures and next(iter(self.pictures.values()))[1] < self.round - 1:
                self.weigh(self.pictures.popitem(last=False)[1][0], -1)      # of slides that were shown before
            if self.weight + size > MOST:
                made = None
        self.weigh(made, 1)
        self.pictures[key] = (made, self.round)
        self.places[id(item), turned] = made
        return made

    def weigh(self, made, sign):
        if made is not None:
            self.weight += sign * made[0].width() * made[0].height() * 4

    def corner(self, item, turned):
        """Where the object's own corner lies, in pixels."""
        corner = QPointF(item["x"], item["y"])
        if turned:
            corner = item_turn(item).map(corner)
        return QPointF(corner.x() * self.across, corner.y() * self.down)

    def alone(self, item, area, across, down, size, turned, shown=None):
        """Only this object, as it stands without any animation, on nothing."""
        image = QImage(size[0], size[1], QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.scale(across, down)
        painter.translate(-area.topLeft())
        if turned:
            painter.setTransform(item_turn(item), True)
        self.canvas.draw_body(painter, shown or item, next(n for n, one in enumerate(self.canvas.items) if one is item))
        painter.end()
        return image

    def make(self, item, turned, shown=None):
        room, corner = self.room(item), self.corner(item, turned)
        if turned:
            room = item_turn(item).mapRect(room)
        # First small, to see how far it really reaches: a line of words needs a tenth of its box.
        share = min(1.0, 240 / max(room.width(), room.height(), 1))
        size = max(1, round(room.width() * share)), max(1, round(room.height() * share))
        small = self.alone(item, room, share, share, size, turned, shown).convertToFormat(QImage.Format.Format_Alpha8)
        wide, tall, line = small.width(), small.height(), small.bytesPerLine()
        data = bytes(small.constBits())
        rows = [y for y in range(tall) if data[y * line:y * line + wide].strip(b"\0")]
        if not rows:
            return None
        columns = [x for x in range(wide) if data[x::line].strip(b"\0")]
        if rows[0] == 0 or rows[-1] == tall - 1 or columns[0] == 0 or columns[-1] == wide - 1:
            return None                     # it reaches further than thought: drawn directly
        used = QRectF(room.x() + (columns[0] - 2) / share, room.y() + (rows[0] - 2) / share,
                      (columns[-1] - columns[0] + 5) / share, (rows[-1] - rows[0] + 5) / share).intersected(room)
        # On whole pixels of the slide's picture, so at rest it is the same as drawn there.
        place = QRectF(used.x() * self.across, used.y() * self.down, used.width() * self.across, used.height() * self.down).toAlignedRect()
        if place.width() * place.height() * 4 > MOST / 2:
            return None
        area = QRectF(place.x() / self.across, place.y() / self.down, place.width() / self.across, place.height() / self.down)
        image = self.alone(item, area, self.across, self.down, (place.width(), place.height()), turned, shown)
        return QPixmap.fromImage(image), place.x() - corner.x(), place.y() - corner.y()
