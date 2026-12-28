"""Live polls on slides: the object, its drawing, and the link to the voting server.

A poll is one slide object:
    {"type": "poll", "poll_id": "<hex>", "x", "y", "w", "h",
     "question": "...", "options": ["...", ...] (2-6), "correct": None or the right option's index,
     "bar": "#ea3d14", "color": QColor (text), "font_family": "Segoe UI", "opacity": 100}
With "contest": True and "seconds" beside the right answer it is a contest question, played for points
under nicknames; it can also have several right answers or a typed one: see app/contest.py.

During a show the slide's polls go live: each gets a 6-digit code on the server and a QR code that
opens the voting page on a phone. Votes come back every 1.5 seconds and the bars grow. The next
"next slide" on that slide closes the voting (a quiz then shows its right answer); the one after
moves on. Leaving the slide closes it too.
"""
import json
import secrets
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainterPath, QPen

from app.core import msg
from app.formula import Sentence, has_formula

VOTE_PAGE = "https://erdem-ai11.github.io/ShineUp/v/"
API = "https://fiykzrspqpibppsijkvk.supabase.co/rest/v1/rpc/"
KEY = "sb_publishable_wIQdfLv8dTfVJxAgIZrRGw_QO9HQ2hA"
LETTERS = "ABCDEF"
MAX_OPTIONS = 6
RIGHT = QColor("#22a861")

# poll_id -> {"state": "connecting" | "open" | "closed" | "offline", "code": "123456", "counts": [...]}
LIVE = {}


def new_poll(x, y, w, h, question="", options=None):
    return {"type": "poll", "poll_id": uuid.uuid4().hex, "x": int(x), "y": int(y), "w": int(w), "h": int(h),
            "question": question, "options": list(options or ["", ""]), "correct": None,
            "bar": "#ea3d14", "color": QColor("#1f2328"), "font_family": "Segoe UI", "opacity": 100, "font": 24}


def dress_poll(item, t):
    """The question in a theme's colours and typeface."""
    item.update(color=QColor(t["title"]), bar=QColor(t["accent"]).name(), font_family=t["body_font"])


def option_labels(item):
    """The poll's choices as they are shown: 2 to 6, an empty one named by its letter."""
    options = [str(o).strip() for o in (item.get("options") or [])][:MAX_OPTIONS]
    while len(options) < 2:
        options.append("")
    return [text or LETTERS[i] for i, text in enumerate(options)]


def asks_phones(item):
    """What a show has to open for phones: a poll, a contest's question or a live word cloud."""
    from app.cloud_live import is_live_cloud
    return item.get("type") == "poll" or is_live_cloud(item)


def vote_address(code=None):
    return f"{VOTE_PAGE}?c={code}" if code else VOTE_PAGE


def spaced(code):
    return f"{code[:3]} {code[3:]}" if code and len(code) == 6 else (code or "")


# ----- drawing ---------------------------------------------------------------------------------
def _font(family, size, bold=False):
    from app.font_fallback import qfont
    font = qfont(family)
    font.setPixelSize(max(1, round(size)))
    font.setBold(bold)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


def paint_card(painter, card, unit, family, state, code, address, written, invite):
    """The white card with the QR code for `address`, the code as it is `written`, and where to type it."""
    from app.qr import paint_qr
    pad = unit * .6
    path = QPainterPath()
    path.addRoundedRect(card, unit * .5, unit * .5)
    painter.fillPath(path, QColor("#ffffff"))
    painter.setPen(QPen(QColor(0, 0, 0, 40), max(.5, unit * .04)))
    painter.drawPath(path)
    inner = card.adjusted(pad, pad, -pad, -pad)
    qr_side = min(inner.width(), inner.height() * .62)
    qr_box = QRectF(inner.center().x() - qr_side / 2, inner.y(), qr_side, qr_side)
    if state == "offline":
        painter.setPen(QColor("#8a8f98"))
        painter.setFont(_font(family, unit * .55, True))
        painter.drawText(qr_box, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, msg("No internet connection"))
    elif code:
        paint_qr(painter, qr_box, address, "#111111", "#ffffff")
    else:
        # Before the show there is no code yet: a place for the QR code, not one to scan.
        _paint_qr_place(painter, qr_box, unit)
    below = QRectF(inner.x(), qr_box.bottom() + unit * .25, inner.width(), inner.bottom() - qr_box.bottom() - unit * .25)
    painter.setPen(QColor("#5b6068"))
    painter.setFont(_font(family, unit * .36))
    hint = msg("Voting has closed") if state == "closed" else invite if code else ""
    painter.drawText(QRectF(below.x(), below.y(), below.width(), unit * .55), Qt.AlignmentFlag.AlignCenter, hint)
    painter.setPen(QColor("#111111"))
    if code:
        painter.setFont(_font(family, unit * .85, True))
        painter.drawText(QRectF(below.x(), below.y() + unit * .5, below.width(), unit * 1.1), Qt.AlignmentFlag.AlignCenter, written)
        painter.setPen(QColor("#5b6068"))
        painter.setFont(_font(family, unit * .3))
        painter.drawText(QRectF(below.x() - pad * .5, below.y() + unit * 1.55, below.width() + pad, unit * .5),
                         Qt.AlignmentFlag.AlignCenter, VOTE_PAGE.replace("https://", "").rstrip("/"))
    else:
        painter.setFont(_font(family, unit * .4, True))
        text = msg("Connecting…") if state == "connecting" else msg("The QR code and the code appear in the Shine Up show")
        painter.drawText(QRectF(below.x(), below.y() + unit * .55, below.width(), unit * 1.2),
                         Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, text)


def paint_poll(painter, item, rect=None, live=False, contest=None):
    """The question, one bar per choice and, on the right, the card with the QR code.
    Only a show passes `live`: the editor, thumbnails and saved slide pictures never carry
    a show's code, so no stale QR code ends up on a picture of the slide."""
    from app.contest import is_contest
    if is_contest(item):
        from app.contest_paint import paint_question
        paint_question(painter, item, contest if live else None)
        return
    from app.contest_paint import on
    x, y, w, h = float(item["x"]), float(item["y"]), float(item["w"]), float(item["h"])
    live = (LIVE.get(item.get("poll_id")) or {}) if live else {}
    state = live.get("state", "")
    options = option_labels(item)
    counts = list(live.get("counts") or [])[:len(options)]
    counts += [0] * (len(options) - len(counts))
    total = sum(counts)
    ink = QColor(item.get("color", QColor("#1f2328")))
    bar = QColor(item.get("bar") or "#ea3d14")
    family = item.get("font_family") or "Segoe UI"
    correct = item.get("correct")
    reveal = state == "closed" and isinstance(correct, int) and 0 <= correct < len(options)
    unit = min(w / 16, h / 9)

    painter.save()
    painter.setRenderHint(painter.RenderHint.Antialiasing)
    # The card on the right: the QR code, the code and where to type it.
    card_w = min(w * .34, h * .78)
    card = QRectF(x + w - card_w, y, card_w, h)
    code = live.get("code")
    paint_card(painter, card, unit, family, state, code, vote_address(code), spaced(code), msg("Scan to vote"))

    # The question and the bars on the left.
    left = QRectF(x, y, w - card_w - unit * .8, h)
    question = str(item.get("question") or "").strip() or msg("Your question")
    painter.setPen(ink)
    title_font = _font(family, unit * .82, True)
    painter.setFont(title_font)
    metrics = QFontMetricsF(title_font)
    if has_formula(question):
        made = Sentence.inside(question, title_font, QRectF(0, 0, left.width(), h * .34))
        title_h = min(made.height, h * .34)
        made.draw(painter, QRectF(left.x(), left.y(), left.width(), title_h), ink, 0, 0)
    else:
        title_box = metrics.boundingRect(QRectF(0, 0, left.width(), h), int(Qt.TextFlag.TextWordWrap), question)
        title_h = min(title_box.height(), h * .34)
        painter.drawText(QRectF(left.x(), left.y(), left.width(), title_h),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, question)
    foot_h = unit * .7
    rows_top = left.y() + title_h + unit * .45
    rows_h = left.bottom() - foot_h - rows_top
    row_h = rows_h / len(options)
    gap = min(row_h * .22, unit * .3)
    label_font = _font(family, min(unit * .5, row_h * .36))
    letter_font = _font(family, min(unit * .46, row_h * .34), True)
    most = max(counts) if counts else 0
    for i, label in enumerate(options):
        top = rows_top + i * row_h
        box = QRectF(left.x(), top, left.width(), row_h - gap)
        badge = QRectF(box.x(), box.y(), box.height(), box.height())
        tone = RIGHT if reveal and i == correct else bar
        if reveal and i != correct:
            tone = QColor(ink)
            tone.setAlphaF(.35)
        painter.fillRect(badge, tone)
        painter.setPen(on(tone) if tone.alpha() == 255 else QColor("#ffffff"))
        painter.setFont(letter_font)
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, LETTERS[i])
        track = QRectF(badge.right() + unit * .2, box.y(), box.right() - badge.right() - unit * .2, box.height())
        empty = QColor(ink)
        empty.setAlphaF(.08)
        painter.fillRect(track, empty)
        share = counts[i] / most if most else 0
        if share:
            fill = QColor(tone)
            fill.setAlphaF(.85 if not reveal or i == correct else .25)
            painter.fillRect(QRectF(track.x(), track.y(), track.width() * share, track.height()), fill)
        painter.setFont(label_font)
        painter.setPen(ink)
        number = f"{counts[i]}  ·  {round(100 * counts[i] / total)}%" if total else ("0" if state else "")
        number_w = QFontMetricsF(label_font).horizontalAdvance(number) + unit * .3 if number else 0
        text_box = track.adjusted(unit * .25, 0, -number_w - unit * .1, 0)
        words = ("✓ " if reveal and i == correct else "") + label
        if has_formula(words):
            Sentence.inside(words, label_font, text_box.adjusted(0, unit * .03, 0, -unit * .03), wrap=False).draw(painter, text_box, ink)
        else:
            shown = QFontMetricsF(label_font).elidedText(words, Qt.TextElideMode.ElideRight, max(1.0, text_box.width()))
            painter.drawText(text_box, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, shown)
        if number:
            painter.drawText(track.adjusted(0, 0, -unit * .25, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, number)
    painter.setFont(_font(family, unit * .36))
    muted = QColor(ink)
    muted.setAlphaF(.65)
    painter.setPen(muted)
    if state:
        footer = msg("{0} votes", total) if state != "connecting" else ""
        if state == "open":
            footer += "  ·  " + msg("Next slide closes the voting")
        elif state == "closed":
            footer += "  ·  " + msg("Previous slide opens it again")
    else:
        footer = msg("Live poll: phones vote in the Shine Up show")
    painter.drawText(QRectF(left.x(), left.bottom() - foot_h, left.width(), foot_h),
                     Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, footer)
    painter.restore()


def _paint_qr_place(painter, box, unit):
    """A dashed square with three corner marks: says where the QR code will be, and cannot be scanned."""
    grey = QColor("#b8bcc4")
    pen = QPen(grey, max(.6, unit * .05))
    pen.setStyle(Qt.PenStyle.DashLine)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(box, unit * .25, unit * .25)
    mark = box.width() * .2
    inset = box.width() * .1
    painter.setPen(QPen(grey, max(.8, unit * .1)))
    for left, top in ((box.left() + inset, box.top() + inset), (box.right() - inset - mark, box.top() + inset),
                      (box.left() + inset, box.bottom() - inset - mark)):
        painter.drawRect(QRectF(left, top, mark, mark))
    painter.setFont(_font("Segoe UI", unit * .6, True))
    painter.drawText(QRectF(box.center().x(), box.center().y(), box.width() / 2 - inset, box.height() / 2 - inset),
                     Qt.AlignmentFlag.AlignCenter, "QR")


# ----- the server --------------------------------------------------------------------------------
def _call(name, body, timeout=8, token=None):
    request = Request(API + name, data=json.dumps(body).encode("utf-8"), method="POST", headers={
        "apikey": KEY, "Content-Type": "application/json", "User-Agent": "ShineUp-Poll",
        **({"Authorization": f"Bearer {token}"} if token else {})})
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8") or "null")


class PollHub(QObject):
    """The polls of one show. `redraw()` is called whenever a poll's code or votes change. `renderer` is
    the slide it draws and `order()` gives the show's contest questions; the contest has a hub of its own.

    A poll on screen is open. Leaving its slide pauses it (it opens again on coming back);
    "next" on its slide closes it, and "previous" right after opens it again. When the show
    ends the server keeps only the counts."""
    answered = Signal(str, str, object)          # poll id, request, result (an Exception on failure)
    TICK_MS = 1500

    def __init__(self, redraw, parent=None, call=None, renderer=None, order=None, part=None, changed=None):
        """`part(items)` draws only these objects anew; `changed()` is told when a live word cloud has something new."""
        super().__init__(parent)
        self.renderer, self.order, self.contest, self.clouds = renderer, order, None, None
        self.part, self.changed = part or (lambda _items: redraw()), changed
        self.redraw = redraw
        self.call = call or (lambda name, body: _call(name, body))
        self.sessions = {}                         # poll id -> {"code", "secret", "busy", "want", ...}
        self.active = []                           # poll ids on the slide being shown
        self.pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="shineup-poll")
        self.timer = QTimer(self)
        self.timer.setInterval(self.TICK_MS)
        self.timer.timeout.connect(self.tick)
        self.answered.connect(self.received)
        self.closed_down = False

    # -- what the show tells the hub
    def enter(self, items):
        """The slide now shown: its polls are open; the polls of the slide before pause."""
        from app.contest import ContestHub, is_contest
        if self.contest is None and any(is_contest(i) for i in items or []):
            self.contest = ContestHub(self.redraw, self.order, parent=self)
            if self.renderer is not None:
                self.renderer.contest = self.contest
        if self.contest is not None:
            self.contest.enter(items)
        from app.cloud_live import CloudHub, is_live_cloud
        if self.clouds is None and self.renderer is not None and any(is_live_cloud(i) for i in items or []):
            self.clouds = CloudHub(self.renderer, self.part, self.call, self.pool.submit, self.changed, self)
        if self.clouds is not None:
            self.clouds.enter(items)
        polls = [i for i in items or [] if i.get("type") == "poll" and not i.get("hidden") and not is_contest(i)]
        ids = [p["poll_id"] for p in polls if p.get("poll_id")]
        for gone in [p for p in self.active if p not in ids]:
            self.want(gone, "paused")
        self.active = ids
        for item in polls:
            poll_id = item.get("poll_id")
            if not poll_id:
                continue
            if poll_id not in self.sessions:
                self.sessions[poll_id] = {"secret": secrets.token_urlsafe(24), "busy": False, "code": None,
                                          "want": "open", "question": str(item.get("question") or "")[:300],
                                          "options": [o[:120] for o in option_labels(item)]}
                LIVE[poll_id] = {"state": "connecting", "code": None, "counts": []}
                self.create(poll_id)
            elif LIVE.get(poll_id, {}).get("state") == "paused" or self.sessions[poll_id]["want"] == "paused":
                self.want(poll_id, "open")         # back on its slide: voting goes on
        if self.active:
            self.timer.start()
        else:
            self.timer.stop()

    def leave(self):
        self.enter([])

    def can_advance(self):
        """Whether "next" still has something to do on this slide."""
        return bool(self.contest is not None and self.contest.can_advance() or self.clouds is not None and self.clouds.can_advance()
                    or any(LIVE.get(p, {}).get("state") == "open" for p in self.active))

    def can_go_back(self):
        return bool(self.contest is not None and self.contest.can_go_back() or self.clouds is not None and self.clouds.can_go_back()
                    or any(LIVE.get(p, {}).get("state") == "closed" for p in self.active))

    def advance(self):
        """The presenter asked for the next slide: closes the open polls on this slide first.
        True when that happened (the slide stays)."""
        if self.contest is not None and self.contest.advance():
            return True
        open_ids = [p for p in self.active if LIVE.get(p, {}).get("state") == "open"]
        for poll_id in open_ids:
            self.want(poll_id, "closed")
        return bool(self.clouds is not None and self.clouds.advance() or open_ids)

    def back(self):
        """The presenter asked for the slide before: opens again a poll closed on this slide.
        True when that happened (the slide stays)."""
        if self.contest is not None and self.contest.back():
            return True
        closed = [p for p in self.active if LIVE.get(p, {}).get("state") == "closed"]
        for poll_id in closed:
            self.want(poll_id, "open")
        return bool(self.clouds is not None and self.clouds.back() or closed)

    def shutdown(self):
        """The show is over: the server keeps the counts and deletes the votes."""
        if self.closed_down:
            return
        if self.contest is not None:
            self.contest.shutdown()
            if self.renderer is not None:
                self.renderer.contest = None
        if self.clouds is not None:
            self.clouds.shutdown()
        self.timer.stop()
        for poll_id, session in self.sessions.items():
            if session.get("code"):
                body = {"p_code": session["code"], "p_secret": session["secret"]}
                self.pool.submit(self._safe, "poll_end", body)
            LIVE.pop(poll_id, None)
        self.closed_down = True
        self.active = []
        self.pool.shutdown(wait=False, cancel_futures=False)

    # -- requests
    def submit(self, poll_id, name, body):
        if self.closed_down:
            return
        self.sessions[poll_id]["busy"] = True

        def work():
            result = self._safe(name, body)
            try:
                self.answered.emit(poll_id, name, result)
            except RuntimeError:                   # the show closed meanwhile
                pass
        self.pool.submit(work)

    def _safe(self, name, body):
        try:
            return self.call(name, body)
        except Exception as error:                 # no connection, timeout, server error
            return error

    def create(self, poll_id):
        session = self.sessions[poll_id]
        self.submit(poll_id, "poll_create", {"p_question": session["question"], "p_options": session["options"],
                                             "p_secret": session["secret"]})

    def want(self, poll_id, state):
        """Sets what a poll should be ("open", "paused" or "closed"); shown at once, the server follows."""
        session, live = self.sessions.get(poll_id), LIVE.get(poll_id)
        if session is None or live is None:
            return
        session["want"] = state
        if live["state"] in ("connecting", "offline"):
            return                                 # applied when the poll gets its code
        if live["state"] != state:
            live["state"] = state
            self.redraw()
        self.sync(poll_id)

    def sync(self, poll_id):
        """Tells the server whether the poll takes votes, unless a request for it is under way."""
        session = self.sessions[poll_id]
        if session.get("busy") or not session.get("code"):
            return
        wanted_open = session["want"] == "open"
        if session.get("server_open") != wanted_open:
            self.submit(poll_id, "poll_open" if wanted_open else "poll_close",
                        {"p_code": session["code"], "p_secret": session["secret"]})

    def tick(self):
        for poll_id in self.active:
            session, live = self.sessions.get(poll_id), LIVE.get(poll_id, {})
            if not session or session.get("busy"):
                continue
            if live.get("state") == "offline":
                self.create(poll_id)               # try again: the connection may be back
            elif session.get("code") and session.get("server_open") != (session["want"] == "open"):
                self.sync(poll_id)                 # an open or close that did not get through
            elif live.get("state") == "open":
                self.submit(poll_id, "poll_results", {"p_code": session["code"], "p_secret": session["secret"]})

    def received(self, poll_id, name, result):
        session, live = self.sessions.get(poll_id), LIVE.get(poll_id)
        if session is None or live is None or self.closed_down:
            return
        session["busy"] = False
        failed = isinstance(result, Exception)
        if name == "poll_create":
            if failed or not result:
                live.update(state="offline")
            else:
                session["code"] = str(result)
                session["server_open"] = True
                live.update(code=session["code"], counts=[0] * len(session["options"]), state=session["want"])
                self.sync(poll_id)                 # paused or closed while it was being made
        elif not failed and isinstance(result, dict):
            if name in ("poll_open", "poll_close"):
                session["server_open"] = name == "poll_open"
            live["counts"] = [int(n) for n in result.get("counts") or []]
            self.sync(poll_id)                     # the presenter may have changed it meanwhile
        self.redraw()
