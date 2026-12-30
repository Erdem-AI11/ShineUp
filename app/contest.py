"""A contest: the polls marked as one ("contest" and "seconds" beside the right answer), played for points.

"correct" is the index of the right choice, or a list of them when several are right (each right one counts, a
wrong one takes away). With "typed" the answer is typed on the phone and "options" are what is accepted. With
"shuffle" every phone shows the choices in an order of its own; the board then shows them without letters.

The first contest question of a show opens with a page to join: a QR code, and the nicknames as they come
in. Each question then counts 3-2-1, takes answers for its time, shows the right one, and is followed by
the scoreboard; the last one is followed by the podium. "Next" goes through all of it, so nothing but the
question slides has to be made. On the joining page the players can be split into teams; the scoreboard and
the podium are then the teams', and a team gets what its players got on average (not counting who left two
questions in a row without an answer). The presenter can deal them out again, move one, and lock the teams.

ContestHub runs it. It keeps what is happening (`state` of a question: "asking", "ready", "open", "over",
"closing", "closed"; `scene`: a whole page over the slide), talks to the server one request at a time and
asks for a redraw whenever something moves. app/contest_paint.py draws it. The server keeps the time and
gives the points (public.contest_* on Supabase); it forgets the nicknames when the show ends.
"""
import re
import secrets
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, Qt, QTimer, Signal

from app import pro
from app.formula import plain
from app.sounds import Sounds

SECONDS = (10, 20, 30, 60, 0)              # 0: no time limit
DEFAULT_SECONDS = 20
LEAD_MS = 4000                             # "get ready" before the answers open
GRACE = 1.3                                # an answer tapped in the last moment still arrives
BOARD_ROWS = 7
BOARD_TIMES = (.7, 1.0, .9)                # scoreboard: stand still, points count up, rows change places
PODIUM_STEPS = (.5, 1.7, 3.1)              # when the third, the second and the first rise
PODIUM_END, CONFETTI_END = 4.4, 9.0


# In teams: called by their colours, which are the same on the phones (docs/v/vote.css).
TEAMS = (("Red", "#d92d2d"), ("Blue", "#1c6acb"), ("Green", "#14804a"), ("Yellow", "#f0b429"), ("Purple", "#7446bd"), ("Pink", "#e0559b"))
TEAM_COUNTS = (0, 2, 3, 4, 5, 6)


ONE, MANY, TYPED = range(3)                # one right choice, several of them, or typed


def kind_of(question):
    return TYPED if question.get("typed") else MANY if isinstance(question.get("correct"), list) else ONE


def rights_of(question):
    """The indexes of the right choices; none for a typed answer."""
    correct = None if question.get("typed") else question.get("correct")
    return correct if isinstance(correct, list) else [correct] if isinstance(correct, int) else []


def choices_of(item):
    """What the phones choose from; for a typed answer what is accepted, without the empty lines."""
    from app.poll_items import MAX_OPTIONS, option_labels
    if not item.get("typed"):
        return [text[:120] for text in option_labels(item)]
    return [text[:120] for text in (str(o).strip() for o in item.get("options") or []) if text][:MAX_OPTIONS]


def right_words(question):
    """The right answer in words."""
    options = question["options"]
    return " / ".join(options if question.get("typed") else [options[n] for n in rights_of(question)])


def fold(words):
    """Typed answers are the same without regard to capitals, accents, quotation marks and a full stop at the end;
    the server does it in the same way (public._contest_fold)."""
    plain = re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFKD", str(words))).replace("\u0131", "i").replace("\u00df", "ss").lower()
    plain = re.sub("['\u2019\u2018\"\u201c\u201d]", "", plain).replace(",", ".")
    return re.sub(r"\s+", " ", plain).strip(" .!?;:") or str(words).strip()


def share_of(question, given):
    """How much of the answer was right, 0 to 1."""
    if given is None:
        return 0.0
    if question.get("typed"):
        return float(fold(given) in {fold(text) for text in question["options"]})
    rights, given = rights_of(question), given if isinstance(given, list) else [given]
    good = sum(n in rights for n in given)
    return max(0.0, (2 * good - len(given)) / len(rights)) if rights else 0.0


def is_contest(item):
    if item.get("type") != "poll" or not item.get("contest") or item.get("hidden"):
        return False
    return bool(choices_of(item) if item.get("typed") else rights_of(item))


def seconds_of(item):
    value = item.get("seconds", DEFAULT_SECONDS)
    return value if isinstance(value, int) and 0 <= value <= 600 else DEFAULT_SECONDS


def contest_order(pages):
    """The contest questions of a show, in the order they come."""
    return [item.get("poll_id") for page in pages
            for item in [next((i for i in page.get("items") or [] if is_contest(i)), None)] if item]


def fresh_poll_ids(items, taken=()):
    """Copies of a slide or an object are polls of their own. `taken`: ids that others already have."""
    import uuid
    seen = set(taken)
    for item in items:
        if item.get("type") == "poll":
            if not item.get("poll_id") or item["poll_id"] in seen:
                item["poll_id"] = uuid.uuid4().hex
            seen.add(item["poll_id"])
    return seen


def may_end(parent, polls):
    """Asks before a show with a contest under way is closed: nobody can go on with it.
    `polls`: the show's PollHub, or None."""
    contest = getattr(polls, "contest", None)
    if contest is None or not contest.running():
        return True
    from PySide6.QtWidgets import QMessageBox

    from app.core import msg
    answer = QMessageBox.question(parent, str(msg("Contest")), str(msg("The contest is not over. End it?")),
                                  QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
    return answer == QMessageBox.StandardButton.Yes


def ask_server(name, body):
    """A new contest of an account with Pro is asked for in its name: the server gives it more places."""
    from app.account import AccountError, account
    from app.poll_items import _call
    token = None
    if name == "contest_create" and pro.ENFORCED and account().signed_in:
        try:
            token = account().token()
        except AccountError:
            pass                               # then it is a contest like any other
    return _call(name, body, token=token)


class ContestHub(QObject):
    answered = Signal(str, object, object)     # request, what it was sent with, result (an Exception on failure)
    TICK_MS = 1000

    def __init__(self, redraw, order=None, call=None, parent=None, now=time.monotonic, sounds=True):
        super().__init__(parent)
        self.redraw, self.order, self.now = redraw, order or (lambda: []), now
        self.call = call or ask_server
        self.places = None                     # how many can join, where that is worth saying
        self.secret, self.code = secrets.token_urlsafe(24), None
        self.item, self.asked = None, {}       # the question on this slide; poll id -> how it went
        self.players, self.before = [], []     # best first; and as they were before the last question
        self.teams, self.team_count = [], 0    # [{"score", "gain", "players"}] by team; and how many were asked for
        self.given = {}                        # (player id, question number) -> what was answered, or None; and how
        self.shares = {}                       # much of it was right, 0 to 1
        self.seen = {}                         # player id -> when the name came in
        self.scene, self.began = "", 0.0       # "", "lobby", "board" or "podium", and since when
        self.picked_name = None                # tapped once on the joining page: a second tap removes it
        self.spots = []                        # [(QRectF, player id)] of the names drawn there
        self.team_lock = False                 # the phones cannot change their team
        self.team_spots = []                   # [(QRectF, how many teams, "shuffle" or "lock")] beneath them
        self.team_cells = []                   # [(QRectF, team)]: where a marked name can be moved to
        self.jobs, self.busy, self.failures, self.closed_down = [], False, 0, False
        self.finished = False                  # the podium was shown
        self.sounds = Sounds(("go", "over", "answer", "podium"), self) if sounds else None
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="shineup-contest")
        self.timer = QTimer(self)
        self.timer.setInterval(self.TICK_MS)
        self.timer.timeout.connect(self.tick)
        self.frames = QTimer(self)
        self.frames.setSingleShot(True)
        self.frames.setTimerType(Qt.TimerType.PreciseTimer)
        self.frames.timeout.connect(self.frame)
        self.took = .02
        self.answered.connect(self.received)

    # ----- what is happening ----------------------------------------------------------------------
    @property
    def offline(self):
        return self.failures >= 2

    @property
    def current(self):
        """How the question on this slide goes, or None before it is asked."""
        return self.asked.get(self.item.get("poll_id")) if self.item else None

    def age(self):
        return self.now() - self.began

    def left(self):
        """Seconds left to answer; None without a time limit."""
        state = self.current
        if not state or not state["seconds"]:
            return None
        return max(0.0, min(state["seconds"], state["starts"] + state["seconds"] - self.now())) if state["starts"] else state["seconds"]

    def last(self):
        """No question that was not asked yet comes after this one."""
        order = list(self.order())
        here = self.item.get("poll_id") if self.item else None
        after = order[order.index(here) + 1:] if here in order else []
        return not any(name not in self.asked for name in after)

    def standing(self):
        """(rows, rows before the last question) of the scoreboard, best first: the players, or their teams."""
        if not self.teams:
            return self.players, self.before
        from app.core import msg
        rows = [{"id": n, "name": str(msg(TEAMS[n][0])), "colour": TEAMS[n][1], "score": team["score"], "gain": team["gain"]}
                for n, team in enumerate(self.teams) if team["players"] or team["score"]]
        for row in rows:                       # the same points are the same place
            row["place"] = 1 + sum(other["score"] > row["score"] for other in rows)
        return (sorted(rows, key=lambda row: (-row["score"], row["id"])),
                sorted(rows, key=lambda row: (row["gain"] - row["score"], row["id"])))

    def set_teams(self, count, shuffle=False, lock=None):
        """Until the first question: everyone is dealt out to so many teams (0 for none), or once more with `shuffle`."""
        lock = bool(count) and (self.team_lock if lock is None else lock)
        if self.scene != "lobby" or count not in TEAM_COUNTS or not shuffle and (count, lock) == (self.team_count, self.team_lock):
            return
        self.team_count, self.team_lock, self.picked_name = count, lock, None
        self.send("contest_teams", {"p_count": count, "p_shuffle": shuffle, "p_lock": lock})
        self.redraw()

    def shuffle_teams(self):
        self.set_teams(self.team_count, shuffle=True)

    def lock_teams(self):
        self.set_teams(self.team_count, lock=not self.team_lock)

    def move(self, player, team):
        """Puts a player into another team."""
        self.picked_name = None
        self.players = [{**p, "team": team} if p["id"] == player else p for p in self.players]
        self.send("contest_move", {"p_player": player, "p_team": team})
        self.redraw()

    def running(self):
        """Ending the show now would throw away players or points before the podium."""
        return bool(not self.closed_down and not self.finished and (self.players or self.asked))

    def moving(self):
        """Something on the page is on its way: it is drawn smaller, so that every frame keeps up."""
        if self.scene == "lobby":
            return any(self.now() - at < .45 for at in self.seen.values())
        if self.scene == "board":
            return self.age() < sum(BOARD_TIMES) + .1
        if self.scene == "podium":
            return self.age() < CONFETTI_END
        return False

    # ----- the show ---------------------------------------------------------------------------------
    def enter(self, items):
        """The slide now shown."""
        item = next((i for i in items or [] if is_contest(i)), None)
        if self.item is not None and (item is None or item.get("poll_id") != self.item.get("poll_id")):
            state = self.current
            if state and state["state"] in ("asking", "ready", "open", "over"):
                self.close()                   # left in the middle: what was answered counts
        self.scene, self.picked_name, self.item = "", None, item
        if item is None:
            if not self.jobs:
                self.timer.stop()
            self.redraw()
            return
        if self.code is None and not self.jobs:
            self.places = None if pro.unlimited() or not (pro.CONTEST_LIMITED or pro.ENFORCED) else pro.CONTEST_PLAYERS
            self.send("contest_create", {})
        if not self.asked:
            self.stage("lobby")
        elif self.current is None:
            self.ask()
        self.timer.start()
        self.wake()

    def can_advance(self):
        """Whether `advance` still has a step to take."""
        state = self.current
        if self.item is None:
            return False
        if self.scene:
            return self.scene == "lobby" or self.scene == "podium" and self.age() < PODIUM_END
        return bool(state and (state["state"] != "closed" or self.players))

    def can_go_back(self):
        state = self.current
        return bool(self.item is not None and (self.scene in ("board", "podium")
                                               or state and state["state"] != "closed" and not self.offline))

    def advance(self):
        """The presenter asked for the next slide. True when the contest had a step to take instead."""
        if self.item is None:
            return False
        state = self.current
        if self.scene == "lobby":
            self.scene = ""
            self.ask()
            return True
        if self.scene == "podium" and self.age() < PODIUM_END:
            self.began = self.now() - PODIUM_END          # in a hurry: everyone is up at once
            self.wake()
            return True
        if self.scene or state is None:
            return False
        if state["state"] in ("open", "over"):
            self.close()
            return True
        if state["state"] != "closed":
            if self.offline:                   # no connection: the right answer is shown all the same
                state.update(state="closed", counts=None)
                self.redraw()
            return True
        if not self.players:
            return False
        self.stage("podium" if self.last() else "board")
        self.send("contest_show", {"p_phase": "end" if self.scene == "podium" else "board"})
        return True

    def back(self):
        """The presenter asked for the slide before. True when the slide stays."""
        if self.item is None:
            return False
        if self.scene in ("board", "podium"):
            self.scene = ""
            self.redraw()
            return True
        state = self.current
        return bool(state and state["state"] != "closed" and not self.offline)

    def tap(self, x, y, board=False):
        """A tap on a name on the joining page marks it, a second one takes it out of the contest; a tap on
        another team moves it there.
        `board`: on the scoreboard too, where a tap does not turn the page."""
        if self.scene != "lobby" and not (board and self.scene == "board" and not self.moving()):
            return False
        if self.scene == "lobby":
            what = next((what for box, what in self.team_spots if box.contains(x, y)), None)
            if what is not None:
                self.picked_name = None
                {"shuffle": self.shuffle_teams, "lock": self.lock_teams}.get(what, lambda: self.set_teams(what))()
                self.redraw()
                return True
        hit = next((player for box, player in self.spots if box.contains(x, y)), None)
        if hit is None and self.picked_name is not None:
            team = next((team for box, team in self.team_cells if box.contains(x, y)), None)
            if team is not None and self.scene == "lobby":
                self.move(self.picked_name, team)
                return True
        if hit is None:
            had, self.picked_name = self.picked_name, None
            if had is not None:
                self.redraw()
            return had is not None
        if hit == self.picked_name:
            self.remove(hit)
        else:
            self.picked_name = hit
            self.redraw()
        return True

    def remove(self, player):
        """Takes a player out; the server does not let the same name in again."""
        self.picked_name = None
        self.players = [p for p in self.players if p["id"] != player]
        self.before = [p for p in self.before if p["id"] != player]
        self.send("contest_remove", {"p_player": player})
        self.redraw()

    def shutdown(self):
        """The show is over: the server deletes the contest with its names."""
        if self.closed_down:
            return
        self.timer.stop()
        self.frames.stop()
        if self.sounds:
            self.sounds.stop()
        self.closed_down, self.scene, self.item = True, "", None
        if self.code:
            body = {"p_code": self.code, "p_secret": self.secret}
            self.pool.submit(self._safe, "contest_end", body)
        self.pool.shutdown(wait=False, cancel_futures=False)

    def results(self):
        """Who answered what, for the presenter to keep (app/contest_results.py); None when nobody answered anything."""
        over = sorted((s for s in self.asked.values() if s["counts"] is not None and (s["typed"] or len(s["counts"]) == len(s["options"]))),
                      key=lambda s: s["q"])
        results = {"questions": [{**{key: s[key] for key in ("correct", "typed", "counts")}, "question": plain(s["question"]),
                                  "options": [plain(text) for text in s["options"]]} for s in over],       # formulas on one line
                   "players": [{"name": p["name"], "score": p["score"], "answers": [self.given.get((p["id"], s["q"])) for s in over],
                                "shares": [self.shares.get((p["id"], s["q"]), 0) for s in over]} for p in self.players]}
        if all(given is None for p in results["players"] for given in p["answers"]):
            return None
        if self.teams:
            results["teams"] = [{"team": row["id"], "score": row["score"]} for row in self.standing()[0]]
            for player, one in zip(self.players, results["players"]):
                one["team"] = player.get("team")
        return results

    # ----- steps ------------------------------------------------------------------------------------
    def stage(self, scene):
        self.scene, self.began, self.picked_name = scene, self.now(), None
        self.finished = self.finished or scene == "podium"
        if scene == "podium" and self.sounds:
            self.sounds.play("podium")
        self.wake()

    def ask(self):
        item = self.item
        number, kind = len(self.asked) + 1, kind_of(item)
        question, options = str(item.get("question") or "")[:300], choices_of(item)
        rights = sorted({max(0, min(n, len(options) - 1)) for n in rights_of(item)})
        correct = rights if kind == MANY else rights[0] if kind == ONE else None
        self.asked[item["poll_id"]] = {"q": number, "state": "asking", "seconds": seconds_of(item), "starts": 0.0,
                                       "answered": 0, "right": 0, "counts": None, "question": question, "options": options,
                                       "correct": correct, "typed": kind == TYPED}
        body = {"p_q": number, "p_question": question, "p_options": options, "p_correct": correct,
                "p_seconds": seconds_of(item), "p_lead": LEAD_MS}
        if kind == TYPED:
            body["p_typed"] = True
        elif item.get("shuffle"):
            body["p_shuffled"] = True
        self.send("contest_ask", body)
        self.wake()

    def close(self):
        state = self.current
        if state is None or state["state"] in ("closing", "closed"):
            return
        state["state"] = "closing"
        self.send("contest_close", {"p_q": state["q"]})
        self.wake()

    # ----- time ---------------------------------------------------------------------------------------
    def wake(self):
        """Draws now, and again as long as something moves."""
        self.frames.stop()
        self.frame()

    def frame(self):
        if self.closed_down:
            return
        state, now = self.current, self.now()
        if state and not self.scene:
            if state["state"] == "ready" and now >= state["starts"]:
                state["state"] = "open"
                if self.sounds:
                    self.sounds.play("go")
            if state["state"] == "open" and state["seconds"] and now >= state["starts"] + state["seconds"]:
                state["state"] = "over"
                if self.sounds:
                    self.sounds.play("over")
            if state["state"] == "over" and now >= state["starts"] + state["seconds"] + GRACE:
                self.close()
        began = time.perf_counter()
        self.redraw()
        self.took = self.took * .6 + (time.perf_counter() - began) * .4
        wait = None
        if self.moving():
            wait = 16
        elif not self.scene and state and state["state"] in ("ready", "open", "over", "closing") \
                and (state["seconds"] or state["state"] != "open"):
            wait = 40
        if wait is not None:                   # never more than about half of the time spent on drawing
            self.frames.start(max(wait, min(250, round(self.took * 1000))))

    def tick(self):
        """Every second: who joined and how many answered; or once more what did not get through."""
        if self.busy or self.closed_down:
            return
        if self.jobs:
            self.pump()
            return
        state = self.current
        if self.code and self.item and (self.scene == "lobby" or not self.scene and state
                                        and state["state"] in ("ready", "open", "over")):
            self.send("contest_state", {})
        elif self.item is None:
            self.timer.stop()

    # ----- the server ---------------------------------------------------------------------------------
    def send(self, name, body):
        self.jobs.append((name, body))
        self.timer.start()
        self.pump()

    def pump(self):
        if self.busy or self.closed_down or not self.jobs:
            return
        name, body = self.jobs[0]
        if name != "contest_create":
            if self.code is None:
                return
            body = {"p_code": self.code, **body}
        body = {"p_secret": self.secret, **body}
        self.busy = True

        def work():
            result = self._safe(name, body)
            try:
                self.answered.emit(name, body, result)
            except RuntimeError:               # the show closed meanwhile
                pass
        self.pool.submit(work)

    def _safe(self, name, body):
        try:
            return self.call(name, body)
        except Exception as error:             # no connection, timeout, server error
            return error

    def received(self, name, body, result):
        if self.closed_down:
            return
        self.busy = False
        if isinstance(result, Exception) or result is None:
            self.failures += 1
            if name == "contest_state" and self.jobs:
                self.jobs.pop(0)               # only news: the next second asks again
            if self.failures <= 2:
                self.redraw()
            return                             # the rest stays first in line, for the next tick
        self.failures = 0
        self.jobs.pop(0)
        if name == "contest_create":
            self.code = str(result)
        elif isinstance(result, dict):
            self.news(name, body, result)
        self.pump()
        self.wake()

    def news(self, name, body, result):
        now, players = self.now(), result.get("players") or []
        if name == "contest_close":
            self.before = self.players
        for player in players:
            self.seen.setdefault(player["id"], now)
        waiting = {b.get("p_player") for n, b in self.jobs if n == "contest_remove"}
        self.players = [p for p in players if p["id"] not in waiting]
        self.teams = result.get("teams") or []
        state = next((s for s in self.asked.values() if s["q"] == result.get("q")), None)
        if state is None:
            return
        state["answered"] = int(result.get("answered") or 0)
        if name == "contest_ask" and state["state"] == "asking":
            state.update(state="ready", starts=now + (result.get("starts_in") or 0) / 1000)
        elif name == "contest_close" and state["q"] == body.get("p_q"):
            state.update(state="closed", counts=[int(n) for n in result.get("counts") or []])
            for p in players:
                given = p.get("choice")
                share = p["share"] if p.get("share") is not None else share_of(state, given)
                self.given[p["id"], state["q"]], self.shares[p["id"], state["q"]] = given, share
            state["right"] = sum(p.get("choice") is not None and self.shares[p["id"], state["q"]] >= 1 for p in players)
            if self.sounds and state is self.current:
                self.sounds.play("answer")
        elif state is self.current and state["state"] == "open" and self.players and state["answered"] >= len(self.players):
            self.close()                       # nobody left to wait for
