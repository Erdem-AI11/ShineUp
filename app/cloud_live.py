"""A live word cloud: the audience sends words from their phones and the cloud grows on the slide.

A cloud with "live": True, "question", "poll_id" and "most" (how many words one phone can send). In a show it gets a 7-digit code
and a QR code (docs/v on the web, public.cloud_* on the server). Words come back every 1.5 seconds as they were written; joining
spellings, leaving out rude ones and taking out what the presenter does not want is done here, so a phone never learns of it.
"Next" closes it and gives the slide to the cloud, "previous" right after opens it again. The server forgets the words with the show.
"""
import secrets
import time

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen

from app.core import current_language, msg
from app.word_cloud import COLORS, draw_word, gather, lay_out, readable

SHOWN, MOVE, MOST = 70, .42, (1, 3, 5)
# Words from phones need tests/clouds.sql on the server and the phone page of branch cloud-phone-page on the web. Until both are
# there nothing in the app offers them.
OPEN = False


def is_live_cloud(item):
    return OPEN and item.get("type") == "cloud" and bool(item.get("live"))


def spaced(code):
    return f"{code[:3]} {code[3:]}" if code else ""


# ----- the slide --------------------------------------------------------------------------------
def areas(item, rect=None, closed=False):
    """Where the question, the words and the card with the QR code go; without a card once it is closed."""
    rect = QRectF(item["x"], item["y"], item["w"], item["h"]) if rect is None else QRectF(rect)
    unit = min(rect.width() / 16, rect.height() / 9)
    card = QRectF()
    if not closed:
        wide = min(rect.width() * .3, rect.height() * .62)
        card = QRectF(rect.right() - wide, rect.y(), wide, min(rect.height(), wide * 1.55))
    left = QRectF(rect.x(), rect.y(), rect.width() - (card.width() + unit * .7 if card.width() else 0), rect.height())
    asked = unit * 1.9 if str(item.get("question") or "").strip() else 0
    return unit, QRectF(left.x(), left.y(), left.width(), asked), left.adjusted(0, asked, 0, 0), card


def paint_live_cloud(painter, item, rect=None, ground=None, view=None):
    """`view`: how it goes in a show (CloudHub.view). The editor, thumbnails and saved pictures have none, and so no code."""
    from app.poll_items import _font, paint_card, vote_address
    view = view or {}
    state = view.get("state", "")
    unit, asked, area, card = areas(item, rect, state == "closed")
    family = item.get("font_family") or "Segoe UI"
    ground = QColor(ground if ground is not None else "#ffffff")
    ink = readable(item.get("color") or "#1f2328", ground)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if card.width():
        paint_card(painter, card, unit, family, state, view.get("code"), vote_address(view.get("code")), spaced(view.get("code")),
                   msg("Scan to send a word"))
    if asked.height():
        painter.setPen(ink)
        size = unit * .82
        words = str(item["question"]).strip()
        flags = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap)
        while size > unit * .34:
            painter.setFont(_font(family, size, True))
            if painter.boundingRect(QRectF(0, 0, asked.width(), 9999), flags, words).height() <= asked.height() * .95:
                break
            size *= .9
        painter.drawText(asked, flags, words)
    painter.setPen(Qt.PenStyle.NoPen)
    words = view.get("words")
    if words:
        colors = [readable(color, ground) for color in item.get("colors") or COLORS]
        chosen = None
        for one in words:
            middle = area.center() + QPointF(one["x"], one["y"])
            color = colors[one["color"] % len(colors)]
            box = draw_word(painter, one["word"], family, middle, one["size"], one["stands"], color, one["strength"])
            if one["key"] == view.get("picked"):
                chosen = box, color
        if chosen:
            _paint_cross(painter, chosen[0], unit)
    else:
        _paint_waiting(painter, area, unit, ink)
    painter.restore()


def _paint_cross(painter, box, unit):
    """A frame and a cross on a word that was tapped once: the next tap takes it out."""
    box = box.adjusted(-unit * .16, -unit * .12, unit * .16, unit * .12)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor("#d92d2d"), max(1.5, unit * .07)))
    painter.drawRoundedRect(box, unit * .12, unit * .12)
    middle, half = box.topRight(), max(6.0, unit * .3)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#d92d2d"))
    painter.drawEllipse(middle, half, half)
    painter.setPen(QPen(QColor("#ffffff"), max(1.2, half * .22), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    arm = half * .4
    painter.drawLine(middle + QPointF(-arm, -arm), middle + QPointF(arm, arm))
    painter.drawLine(middle + QPointF(-arm, arm), middle + QPointF(arm, -arm))


def _paint_waiting(painter, area, unit, ink):
    """Pale bars where the words will be."""
    color = QColor(ink)
    color.setAlphaF(.1)
    painter.setBrush(color)
    high = min(area.height() / 9, area.width() / 16)
    for x, y, wide, tall in ((0, 0, 5.4, 1.5), (-3.2, -1.7, 3.6, 1), (1.6, -1.7, 4.4, 1), (-4.6, 0, 2.6, .8), (4.5, .1, 2.4, .8),
                             (-1.9, 1.7, 4.8, 1), (2.9, 1.6, 3.2, .8), (-.6, -3, 3, .7), (.7, 2.9, 3.6, .7)):
        box = QRectF(0, 0, wide * high, tall * high)
        box.moveCenter(area.center() + QPointF(x * high, y * high))
        painter.drawRoundedRect(box, high * .12, high * .12)


# ----- a show -----------------------------------------------------------------------------------
class CloudHub(QObject):
    """The live clouds of one show. `redraw(items)` draws these objects anew, `changed()` tells the presenter's keys.
    `run(work)` does something beside the drawing; `call(name, body)` asks the server."""
    answered = Signal(str, str, object)            # cloud, request, result (an Exception on failure)
    TICK_MS = 1500

    def __init__(self, renderer, redraw, call, run, changed=None, parent=None, now=time.monotonic):
        super().__init__(parent)
        self.renderer, self.redraw, self.call, self.run, self.now = renderer, redraw, call, run, now
        self.changed = changed or (lambda: None)
        self.sessions, self.items, self.closed_down, self.took = {}, {}, False, .01
        self.timer = QTimer(self)
        self.timer.setInterval(self.TICK_MS)
        self.timer.timeout.connect(self.tick)
        self.frames = QTimer(self)
        self.frames.setSingleShot(True)
        self.frames.setTimerType(Qt.TimerType.PreciseTimer)
        self.frames.timeout.connect(self.frame)
        self.answered.connect(self.received)

    # -- what the show tells
    def enter(self, items):
        here = {i["poll_id"]: i for i in items or [] if is_live_cloud(i) and i.get("poll_id") and not i.get("hidden")}
        for gone in [name for name in self.items if name not in here]:
            self.want(gone, "paused")
        self.items = here
        for name, item in here.items():
            session = self.sessions.get(name)
            if session is None:
                self.sessions[name] = {"secret": secrets.token_urlsafe(24), "code": None, "busy": False, "want": "open",
                                       "state": "connecting", "server_open": None, "raw": [], "count": -1, "people": 0, "hidden": [],
                                       "words": [], "keys": {}, "from": {}, "to": {}, "began": 0.0, "picked": None, "colors": {}}
                self.create(name)
            else:
                session["picked"] = None
                if session["want"] == "paused":
                    self.want(name, "open")
                self.arrange(name, False)
        self.renderer.clouds = {name: self.view(name) for name in here}
        self.timer.start() if here else self.timer.stop()
        if any(self.sessions[name]["words"] for name in here):
            QTimer.singleShot(0, self, lambda: self.show(*self.items))     # back on its slide, with what it had
        self.changed()

    def can_advance(self):
        return any(self.sessions[name]["state"] == "open" for name in self.items)

    def can_go_back(self):
        return any(self.sessions[name]["state"] == "closed" for name in self.items)

    def advance(self):
        return self._turn("open", "closed")

    def back(self):
        return self._turn("closed", "open")

    def _turn(self, state, to):
        names = [name for name in self.items if self.sessions[name]["state"] == state]
        for name in names:
            self.want(name, to)
        return bool(names)

    def shutdown(self):
        if self.closed_down:
            return
        self.timer.stop()
        self.frames.stop()
        for session in self.sessions.values():
            if session["code"]:
                self.run(lambda body=self.own(session): self._safe("cloud_end", body))
        self.closed_down, self.items, self.renderer.clouds = True, {}, {}

    # -- the server
    @staticmethod
    def own(session, **more):
        return {"p_code": session["code"], "p_secret": session["secret"], **more}

    def _safe(self, name, body):
        try:
            return self.call(name, body)
        except Exception as error:                 # no connection, timeout, server error
            return error

    def submit(self, cloud, name, body):
        if self.closed_down:
            return
        self.sessions[cloud]["busy"] = True

        def work():
            result = self._safe(name, body)
            try:
                self.answered.emit(cloud, name, result)
            except RuntimeError:                   # the show closed meanwhile
                pass
        self.run(work)

    def create(self, cloud):
        item, session = self.items[cloud], self.sessions[cloud]
        most = item.get("most")
        self.submit(cloud, "cloud_create", {"p_secret": session["secret"], "p_question": str(item.get("question") or "").strip()[:200],
                                            "p_most": most if most in MOST else 3})

    def want(self, cloud, state):
        session = self.sessions[cloud]
        session["want"] = state
        if session["state"] in ("connecting", "offline"):
            return
        if session["state"] != state:
            session["state"], session["picked"] = state, None
            if cloud in self.items and state != "paused":
                self.arrange(cloud)                # with the card gone the words get its room, and give it back
                self.show(cloud)
        self.sync(cloud)

    def sync(self, cloud):
        session = self.sessions[cloud]
        opened = session["want"] == "open"
        if not session["busy"] and session["code"] and session["server_open"] != opened:
            self.submit(cloud, "cloud_open", self.own(session, p_open=opened))

    def tick(self):
        for cloud in self.items:
            session = self.sessions[cloud]
            if session["busy"]:
                continue
            if session["state"] == "offline":
                self.create(cloud)
            elif session["server_open"] != (session["want"] == "open"):
                self.sync(cloud)
            elif session["state"] == "open":
                self.submit(cloud, "cloud_state", self.own(session, p_seen=session["count"]))

    def received(self, cloud, name, result):
        session = self.sessions.get(cloud)
        if session is None or self.closed_down:
            return
        session["busy"] = False
        failed = isinstance(result, Exception)
        if name == "cloud_create":
            before = session["state"]
            if failed or not result:
                session["state"] = "offline"
            else:
                session.update(code=str(result), server_open=True, state=session["want"])
                self.sync(cloud)
            if session["state"] != before:
                self.show(cloud)
            return
        if failed or not isinstance(result, dict):
            return
        if name == "cloud_open":
            session["server_open"] = bool(result.get("open"))
        if isinstance(result.get("words"), list) and result.get("count") != session["count"]:
            session["count"], session["people"] = result.get("count"), int(result.get("people") or 0)
            session["raw"] = [(str(pair[0]), int(pair[1])) for pair in result["words"] if isinstance(pair, list) and len(pair) == 2]
            self.read(cloud)
        self.sync(cloud)

    # -- the words
    def read(self, cloud):
        from app.rude_words import rude
        session = self.sessions[cloud]
        words = [(key, word, often) for key, word, often in gather(session["raw"], current_language())
                 if key not in session["hidden"] and not rude(word)][:SHOWN]
        if words != session["words"]:
            session["words"] = words
            if session["picked"] not in [key for key, _word, _often in words]:
                session["picked"] = None
            self.arrange(cloud)
            self.show(cloud)

    def arrange(self, cloud, moving=True):
        """New places for the words, near where they are now; `moving`: they glide there."""
        item, session = self.items.get(cloud), self.sessions[cloud]
        if item is None:
            return
        now = self.places(session)
        _unit, _asked, area, _card = areas(item, None, session["state"] == "closed")
        words = [(word, often) for _key, word, often in session["words"]]
        near = {word: (session["grid"][key][0] * .85, session["grid"][key][1] * .85)
                for key, word, _often in session["words"][1:] if key in session.get("grid", {})}
        placed, whole = lay_out(words, max(.3, area.width() / max(1.0, area.height())), item.get("font_family") or "Segoe UI",
                                item.get("upright"), near)
        scale = min(area.width() / whole.width(), area.height() / whole.height(), area.height() * .34 / 34)
        session["grid"] = {key: (x, y) for (key, _w, _n), (x, y, _s, _u) in zip(session["words"], placed)}
        session["to"] = {}
        for (key, word, _often), (x, y, size, stands) in zip(session["words"], placed):
            spot = (QPointF(x, y) - whole.center()) * scale
            session["colors"].setdefault(key, len(session["colors"]))
            session["to"][key] = {"key": key, "word": word, "x": spot.x(), "y": spot.y(), "size": size * scale, "stands": stands,
                                  "color": session["colors"][key], "strength": 1.0}
        session["from"] = now
        session["began"] = self.now() if moving else -9.0
        if moving and not self.frames.isActive():
            self.frames.start(0)

    def places(self, session):
        """The words as they are drawn at this moment."""
        done = min(1.0, max(0.0, (self.now() - session["began"]) / MOVE))
        done = 1 - (1 - done) ** 3
        if done >= 1:
            return session["to"]
        made = {}
        for key, to in session["to"].items():
            old = session["from"].get(key)
            if old is None:
                made[key] = {**to, "size": to["size"] * (.8 + .2 * done), "strength": done}
            else:
                made[key] = {**to, **{name: old[name] + (to[name] - old[name]) * done for name in ("x", "y", "size", "strength")}}
        for key, old in session["from"].items():
            if key not in made and done < 1:
                made[key] = {**old, "strength": old["strength"] * (1 - done)}
        return made

    def moving(self):
        now = self.now()
        return [name for name in self.items if now - self.sessions[name]["began"] < MOVE]

    def view(self, cloud):
        session = self.sessions[cloud]
        return {"state": session["state"], "code": session["code"], "words": list(self.places(session).values()),
                "picked": session["picked"]}

    def show(self, *clouds):
        clouds = [name for name in clouds if name in self.items]
        if clouds:
            self.renderer.clouds = {name: self.view(name) for name in self.items}
            self.redraw([self.items[name] for name in clouds])
            self.changed()

    def frame(self):
        """One step of the words gliding; a slow computer gets fewer of them."""
        moving = self.moving()
        began = time.perf_counter()
        self.show(*(moving or self.items))
        self.took = self.took * .6 + (time.perf_counter() - began) * .4
        if moving and not self.closed_down:
            self.frames.start(max(16, round(self.took * 1400)))

    # -- the presenter
    def at(self, x, y):
        """(cloud, word's key) under a slide point; (cloud, None) beside its words; None off every cloud."""
        from app.graphics import item_turn
        from app.word_cloud import word_path
        for name, item in reversed(list(self.items.items())):
            point, turn = QPointF(x, y), item_turn(item)
            if turn is not None:
                point = turn.inverted()[0].map(point)
            session = self.sessions[name]
            _unit, _asked, area, _card = areas(item, None, session["state"] == "closed")
            best = None
            for key, one in session["to"].items():
                box = word_path(one["word"], item.get("font_family") or "Segoe UI").boundingRect()
                wide, high = box.width() * one["size"] / 100, box.height() * one["size"] / 100
                if one["stands"]:
                    wide, high = high, wide
                middle = area.center() + QPointF(one["x"], one["y"])
                box = QRectF(middle.x() - wide / 2, middle.y() - high / 2, wide, high)
                room = 0 if box.contains(point) else 1 if box.adjusted(-6, -6, 6, 6).contains(point) else None
                if key == session["picked"] and box.adjusted(-12, -12, 12, 12).contains(point):
                    room = -1
                if room is not None and (best is None or room < best[0]):
                    best = room, key
            if best:
                return name, best[1]
            if QRectF(item["x"], item["y"], item["w"], item["h"]).contains(point):
                return name, None
        return None

    def tap(self, x, y):
        """A tap on a word marks it, a second one takes it out. True when the tap was for the cloud."""
        here = self.at(x, y)
        marked = [name for name in self.items if self.sessions[name]["picked"]]
        if here and here[1] and self.sessions[here[0]]["state"] == "open" or here and here[1] and here[1] == self.sessions[here[0]]["picked"]:
            name, key = here
            if self.sessions[name]["picked"] == key:
                self.take_out(name, key)
            else:
                for other in marked:
                    self.sessions[other]["picked"] = None
                self.sessions[name]["picked"] = key
                self.show(*{name, *marked})
            return True
        for name in marked:                        # a tap beside it only lets go of the word
            self.sessions[name]["picked"] = None
        self.show(*marked)
        return bool(marked)

    def take_out(self, cloud, key):
        session = self.sessions[cloud]
        session["hidden"].append(key)
        session["picked"] = None
        self.read(cloud)

    def taken_out(self):
        return sum(len(self.sessions[name]["hidden"]) for name in self.items)

    def bring_back(self):
        for name in self.items:
            self.sessions[name]["hidden"].clear()
            self.read(name)

    def numbers(self):
        """How many people sent something, and how many different words are there."""
        here = [self.sessions[name] for name in self.items]
        return sum(session["people"] for session in here), sum(len(session["words"]) for session in here)
