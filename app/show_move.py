"""Objects that are carried about on the slide while it is shown: matching, sorting, filling gaps.

While the slide is made, item["movable"] marks them. In the show they lie on copies, so the presentation itself never changes:
where they were put is kept for as long as the show runs, also when the slide is left and comes back."""
from PySide6.QtCore import QPointF, QRectF

SLOP = 14               # a finger may tremble this far, in the window's own units, before it carries
ROOM = 48               # around a carried object, in slide units: its outline and letters that reach out of it
FIXED = ("poll", "wheel")


def can_move(item):
    """Whether this kind of object can be marked at all."""
    return item.get("type") not in FIXED and not item.get("live") and not item.get("web") and not item.get("countdown") and not item.get("from_master")


def movable(item):
    return item.get("movable") is True and can_move(item)


def standing(renderer, item):
    """How far from its own place it stands now (a motion path carries it), or None while it cannot be seen."""
    if item.get("hidden"):
        return None
    entered = renderer.entry_progress(item)
    if entered is not None and entered < 1:
        return None
    from app.animations import anims_of, path_offset
    across = down = 0.0
    for anim in anims_of(item):
        played = renderer.anim_progress(item, anim)
        if not played:
            continue
        if anim.get("class") == "exit":
            return None
        if anim.get("class") == "path":
            dx, dy = path_offset(anim, QRectF(0, 0, renderer.slide_w, renderer.slide_h), played)
            across, down = across + dx, down + dy
    return across, down


class ShowMoves:
    """The hand on one show's movable objects."""

    def __init__(self, renderer):
        self.renderer = renderer
        self.key, self.places = None, {}         # slide -> {number of the object: (its own place, where it was put, how high it lies)}
        self.clicked = {}                        # slide -> {uid: how many of its steps clicks on this object have played}
        self.numbers, self.homes, self.tops = {}, {}, 0
        self.held, self.shift, self.box, self.room = [], QPointF(), QRectF(), ROOM

    def enter(self, key, items):
        """The objects to show for this slide: copies, each where it was last put. Their order stays, as the countdowns
        and wheels go by it; what was put on top is only drawn later (SlideCanvas.layered)."""
        if self.key is not None and self.renderer.trigger_steps:
            self.clicked[self.key] = {uid: played for uid, (played, _began) in self.renderer.triggered.items()}
        self.key, self.held, self.shift = key, [], QPointF()
        self.numbers, self.homes, self.renderer.raised = {}, {}, {}
        if not any(movable(item) for item in items):
            return items
        kept, copies = self.places.get(key, {}), [dict(item) for item in items]
        # A group goes as one, also when only a part of it was marked before it was grouped.
        groups = {item["group"] for item in items if item.get("group") and movable(item)}
        for number, copy in enumerate(copies):
            if not (movable(copy) or copy.get("group") in groups and can_move(copy)):
                continue
            self.numbers[id(copy)] = number
            self.homes[number] = home = (copy["x"], copy["y"])
            if number in kept and kept[number][0] == home:
                (copy["x"], copy["y"]), self.renderer.raised[id(copy)] = kept[number][1:]
        return copies

    def recall(self):
        """Back from a later slide: what clicks on its objects had brought is there again."""
        for uid, played in self.clicked.get(self.key, {}).items():
            if uid in self.renderer.trigger_steps:
                self.renderer.triggered[uid] = [min(played, len(self.renderer.trigger_steps[uid])), None]

    def at(self, x, y):
        """The movable object that is seen under a slide point; anything lying over it covers it."""
        from app.slide_links import item_hit
        if not self.numbers:
            return None
        for _number, item in reversed(self.renderer.layered()):
            place = standing(self.renderer, item)
            if place is not None and item_hit(item, x - place[0], y - place[1]):
                return item if id(item) in self.numbers else None
        return None

    def grab(self, item):
        """Takes it, with its group, and lays it on top."""
        self.held = [one for one in self.renderer.items if id(one) in self.numbers
                     and (one is item or item.get("group") and one.get("group") == item["group"])]
        self.tops += 1
        self.renderer.raised.update({id(one): self.tops for one in self.held})
        self.starts = [(one["x"], one["y"]) for one in self.held]
        from app.graphics import effect_reach
        self.box, self.room = QRectF(), ROOM
        for one in self.held:
            self.box = self.box.united(self.seen(one))
            self.room = max(self.room, effect_reach(one) + float(one.get("outline_width", 0) or 0) + 8)    # a wide shadow, an echo

    def seen(self, item):
        from app.graphics import item_turn
        across, down = standing(self.renderer, item) or (0, 0)
        box, turn = QRectF(item["x"], item["y"], item["w"], item["h"]).normalized(), item_turn(item)
        return (turn.mapRect(box) if turn is not None else box).translated(across, down)

    def carry(self, dx, dy):
        """Puts it dx, dy from where it was taken; its middle stays on the slide. The area to draw anew."""
        middle, wide, tall = self.box.center(), self.renderer.slide_w, self.renderer.slide_h
        dx = max(min(0, -middle.x()), min(max(0, wide - middle.x()), dx))
        dy = max(min(0, -middle.y()), min(max(0, tall - middle.y()), dy))
        before, self.shift = self.box.translated(self.shift), QPointF(dx, dy)
        for one, (x, y) in zip(self.held, self.starts):
            one["x"], one["y"] = x + dx, y + dy
        area = before.united(self.box.translated(self.shift)).adjusted(-self.room, -self.room, self.room, self.room)
        return {"x": area.x(), "y": area.y(), "w": area.width(), "h": area.height()}

    def drop(self):
        kept = self.places.setdefault(self.key, {})
        for one in self.held:
            number = self.numbers[id(one)]
            kept[number] = (self.homes[number], (one["x"], one["y"]), self.tops)
        self.held, self.shift = [], QPointF()

    def moved(self):
        return bool(self.places.get(self.key))

    def put_back(self):
        """Every object of this slide back where the presentation has it."""
        self.places.pop(self.key, None)
        self.held, self.shift = [], QPointF()
        self.renderer.raised = {}
        for one in self.renderer.items:
            if id(one) in self.numbers:
                one["x"], one["y"] = self.homes[self.numbers[id(one)]]


class Carry:
    """One press of the hand: from where it took an object to where it lets go. `spot` turns a window point into a slide
    point, `draw(area)` shows the object at its new place."""

    def __init__(self, moves, item, start, place, draw):
        self.moves, self.item, self.start, self.place, self.draw = moves, item, QPointF(start), QRectF(place), draw
        self.pulled = False

    def alive(self):
        return any(self.item is one for one in self.moves.renderer.items)

    def pull(self, point):
        """True once it really carries."""
        moved = QPointF(point) - self.start
        if not self.pulled:
            if moved.manhattanLength() <= SLOP:
                return False
            self.pulled = True
            self.moves.grab(self.item)
        renderer = self.moves.renderer
        self.draw(self.moves.carry(moved.x() * renderer.slide_w / self.place.width(), moved.y() * renderer.slide_h / self.place.height()))
        return True

    def let_go(self):
        if self.pulled:
            self.moves.drop()
        return self.pulled
