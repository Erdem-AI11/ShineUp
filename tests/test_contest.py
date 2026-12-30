"""A contest from the joining page to the podium, against the server kept in tests/contest_server.py.
Run: python tests/test_contest.py, or pytest."""
import gc
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
gc.disable()                                    # as in the app (app/tidy.py): only on this thread, in Game.settle

from contest_server import ContestServer  # noqa: E402
import apart  # noqa: E402,F401  (first: keeps the user's own files out of it)
from app.contest import ContestHub, contest_order, fresh_poll_ids, is_contest  # noqa: E402
from app.poll_items import new_poll  # noqa: E402
from app.widgets.canvas import SlideCanvas  # noqa: E402

NAMES = ("Ece", "Mert", "Zeynep", "Can", "Elif", "Deniz", "Ali", "Selin", "Kerem", "Ada")


class Clock:
    """The show and the server share one clock that the test moves."""
    def __init__(self):
        self.value = 1000.0

    def __call__(self):
        return self.value


def question(n, right=1, seconds=20, options=4):
    item = new_poll(48, 38, 864, 464, f"Question {n}", [f"Answer {k}" for k in range(1, options + 1)])
    item.update(contest=True, correct=right, seconds=seconds)
    return item


class Game:
    def __init__(self, questions=3, **kinds):
        self.clock = Clock()
        self.server = ContestServer(self.clock)
        self.pages = [{"items": [question(n + 1, **kinds)]} for n in range(questions)]
        self.view = SlideCanvas()
        self.view.background = QColor("#ffffff")
        self.view.live_polls = True
        self.hub = self.view.contest = ContestHub(lambda: None, lambda: contest_order(self.pages), self.server, now=self.clock, sounds=False)

    def show(self, n):
        self.view.items = self.pages[n]["items"]
        self.hub.enter(self.view.items)
        self.settle()

    def settle(self):
        """Until every request was answered."""
        gc.collect()
        until = time.monotonic() + 5
        while time.monotonic() < until:
            app.processEvents()
            if self.hub.busy or self.hub.jobs and not self.server.down:
                self.hub.pump()
                time.sleep(.002)
            elif not self.hub.busy:
                return
        raise AssertionError(f"still waiting for {self.hub.jobs}")

    def after(self, seconds):
        self.clock.value += seconds
        self.hub.frame()
        self.hub.tick()
        self.settle()

    def join(self, *names):
        for name in names:
            assert self.server.contest_join(self.hub.code, name * 8, name) == "ok"
        self.after(1)

    def answer(self, name, choice):
        return self.server.contest_answer(self.hub.code, name * 8, self.hub.current["q"], choice)

    def next(self):
        stayed = self.hub.advance()
        self.settle()
        return stayed

    def picture(self, width=1920):
        image = QImage(width, round(width * self.view.slide_h / self.view.slide_w), QImage.Format.Format_RGB32)
        p = QPainter(image)
        p.scale(width / self.view.slide_w, width / self.view.slide_w)
        self.view.draw_scene(p)
        p.end()
        return image

    def scores(self):
        return [(p["name"], p["score"]) for p in self.hub.players]


def test_a_whole_contest():
    game = Game(2)
    hub = game.hub
    game.show(0)
    assert hub.scene == "lobby" and hub.code
    game.join("Ece", "Mert", "Can")
    assert [p["name"] for p in hub.players] == ["Ece", "Mert", "Can"]
    assert game.next() and hub.current["state"] == "ready" and hub.scene == ""
    assert game.answer("Ece", 1) == "late"             # not before the answers open
    assert game.next() and hub.current["state"] == "ready"      # a hasty second press does no harm
    game.after(4)
    assert hub.current["state"] == "open" and hub.left() == 20
    game.after(1)
    assert game.answer("Mert", 1) == "ok"
    game.after(9)
    assert game.answer("Ece", 1) == "ok" and game.answer("Ece", 0) == "ok"        # the first answer counts
    assert game.answer("Can", 0) == "ok"
    game.after(1)
    game.after(0)
    assert hub.current["state"] == "closed" and hub.current["counts"] == [1, 2, 0, 0]       # all answered: no waiting
    assert game.scores() == [("Mert", 975), ("Ece", 750), ("Can", 0)]
    assert game.next() and hub.scene == "board"
    assert not game.next()                              # now the show goes on
    game.show(1)
    assert hub.current["state"] == "ready"              # the second question needs no extra press
    game.after(4)
    game.answer("Can", 1)
    game.after(20)
    assert hub.current["state"] == "over"
    game.after(1.4)
    game.after(0)
    assert hub.current["state"] == "closed" and game.scores()[0] == ("Can", 1000)
    assert game.next() and hub.scene == "podium"        # after the last one
    assert game.next() and hub.age() >= 4.4             # everyone at once
    assert not game.next()
    hub.shutdown()
    hub.pool.shutdown(wait=True)
    assert not game.server.contests                     # no names left behind


def test_points_and_places():
    game = Game(3, seconds=0)
    game.show(0)
    game.join(*NAMES)
    game.next()
    game.after(4)
    for n, name in enumerate(NAMES):
        game.after(.1)
        game.answer(name, 1 if n % 2 else 0)
    game.after(1)
    game.after(0)
    # Without a time limit every right answer is worth the same; the quicker one stands first.
    assert game.scores()[:5] == [(name, 1000) for name in NAMES[1::2]]
    assert game.hub.before and [p["name"] for p in game.hub.before] == list(NAMES)


def test_names():
    server = ContestServer()
    code = server.contest_create("s" * 24)
    assert server.contest_join(code, "a" * 16, "  Ece \u202e Su\n") == "ok"
    assert server.contest_state(code, "s" * 24)["players"][0]["name"] == "Ece Su"
    assert server.contest_join(code, "b" * 16, "ece su") == "taken"
    assert server.contest_join(code, "b" * 16, "x" * 19) == "bad" and server.contest_join(code, "b" * 16, " ") == "bad"
    assert server.contest_join("99999x", "b" * 16, "Can") == "gone"
    assert server.contest_state(code, "wrong") is None


def test_a_name_is_taken_out_by_two_taps():
    game = Game()
    game.show(0)
    game.join("Ece", "Bad name")
    game.picture()
    spot = next(box for box, player in game.hub.spots if player == 2).center()
    assert game.hub.tap(spot.x(), spot.y()) and len(game.hub.players) == 2
    assert game.hub.tap(spot.x(), spot.y())
    game.settle()
    assert [p["name"] for p in game.hub.players] == ["Ece"]
    assert not game.hub.tap(5, 5)                       # anywhere else the tap turns the page


def test_a_removed_name_stays_out():
    game = Game()
    game.show(0)
    game.join("Ece", "Bad name", "Can")
    game.hub.remove(2)
    game.settle()
    code, bad = game.hub.code, "Bad name" * 8
    assert game.server.contest_me(code, bad)["joined"] is False
    assert game.server.contest_join(code, bad, "BAD NAME") == "removed"
    assert game.server.contest_join(code, bad, "Mert") == "ok"
    # On the scoreboard only where a tap does not turn the page.
    game.next()
    game.after(5)
    game.answer("Ece", 1)
    game.next()
    game.next()
    game.after(4)
    game.picture()
    spot = next(box for box, player in game.hub.spots if player == 3).center()
    assert game.hub.scene == "board" and not game.hub.tap(spot.x(), spot.y())
    assert game.hub.tap(spot.x(), spot.y(), board=True) and game.hub.tap(spot.x(), spot.y(), board=True)
    game.settle()
    assert sorted(p["name"] for p in game.hub.players) == ["Ece", "Mert"]


def test_a_name_is_corrected_before_the_first_question():
    game = Game()
    game.show(0)
    game.join("Ecee", "Can")
    code, token = game.hub.code, "Ecee" * 8
    assert game.server.contest_join(code, token, "can") == "taken"
    assert game.server.contest_join(code, token, "Ece") == "ok"
    game.after(1)
    assert [p["name"] for p in game.hub.players] == ["Ece", "Can"]
    game.next()
    game.after(4)
    game.server.contest_join(code, token, "Late")
    game.server.contest_answer(code, token, 1, 1)
    game.after(1)
    game.next()
    seen = game.server.contest_me(code, token)
    assert seen["name"] == "Ece" and seen["hits"] == 1 and game.server.contest_me(code, "Can" * 8)["hits"] == 0


def test_a_contest_under_way_is_not_closed_unasked():
    game = Game(1)
    game.show(0)
    assert not game.hub.running()                       # nobody is in yet
    game.join("Ece")
    assert game.hub.running()
    game.next()
    game.after(5)
    game.answer("Ece", 1)
    game.next()
    assert game.hub.running()
    game.next()
    assert game.hub.scene == "podium" and not game.hub.running()


def test_the_next_question_starts_like_the_one_before():
    from PySide6.QtWidgets import QWidget

    from app.window.editor_poll import CONTEST, POLL, PollWindow
    host = QWidget()
    window = PollWindow(host, {"contest": True, "seconds": 30, "options": [""] * 4, "correct": None}, adding=True)
    assert window.mode == CONTEST and len(window.rows) == 4 and not window.another.isHidden()
    window.question.setText("Q")
    for row in window.rows:
        row.text.setText("a")
    window.take(True)
    assert window.values is None                        # no right answer yet
    window.rows[2].right.click()
    window.another.click()
    assert window.step == 1 and window.values["seconds"] == 30 and window.values["correct"] == 2
    window = PollWindow(host, new_poll(0, 0, 10, 10), adding=True)
    assert window.mode == POLL and window.another.isHidden()


def played():
    """Two questions: Ece knows both, Mert one, Can none, and "=1+1" does not answer."""
    game = Game(2)
    game.show(0)
    assert game.hub.results() is None
    game.join("Ece", "Mert", "Can", "=1+1")
    game.next()
    assert game.hub.results() is None                   # nothing is over yet
    for n, given in enumerate(({"Ece": 1, "Mert": 1, "Can": 0}, {"Ece": 1, "Mert": 2, "Can": 2})):
        if n:
            game.show(n)
        game.after(5)
        for name, choice in given.items():
            game.answer(name, choice)
        game.next()
        game.next()
    return game


def ask_one(item, answers, seconds=0):
    """One question, answered 10 seconds after it opened; returns the game."""
    game = Game(1)
    item.update(seconds=seconds)
    game.pages = [{"items": [item]}]
    game.show(0)
    game.join(*answers)
    game.next()
    game.after(4)
    game.after(10)
    for name, given in answers.items():
        if given is not None:
            assert game.answer(name, given) == "ok", (name, given)
    game.picture()
    game.next()
    game.picture()
    return game


def test_several_right_answers():
    item = question(1)
    item.update(correct=[0, 2])
    assert is_contest(item) and not is_contest({**item, "correct": []})
    game = ask_one(item, {"Ece": [2, 0], "Mert": [0], "Can": [0, 1], "Ali": [0, 1, 2, 3], "Ada": [0, 1, 2], "Elif": None}, seconds=20)
    # 750 for the time: half of it for one of the two, and a wrong one takes a right one away.
    assert dict(game.scores()) == {"Ece": 750, "Mert": 375, "Ada": 375, "Can": 0, "Ali": 0, "Elif": 0}
    state = game.hub.current
    assert state["counts"] == [5, 3, 3, 1] and state["right"] == 1 and state["answered"] == 5
    seen = {name: game.server.contest_me(game.hub.code, name * 8) for name in ("Ece", "Mert", "Can")}
    assert seen["Ece"]["right"] and not seen["Mert"]["right"] and [seen[n]["share"] for n in seen] == [1, .5, 0]
    assert seen["Mert"]["answer"] == "Answer 1 / Answer 3" and [seen[n]["hits"] for n in seen] == [1, 0, 0]


def test_the_phone_is_told_what_kind_it_is_but_not_the_answer():
    for change, kind in (({"correct": [1, 3]}, "many"), ({}, "one"), ({"typed": True, "options": ["Secret"]}, "typed")):
        item = question(1)
        item.update(change, shuffle=True)
        game = Game(1)
        game.pages = [{"items": [item]}]
        game.show(0)
        game.join("Ece")
        game.next()
        game.after(5)
        seen = game.server.contest_me(game.hub.code, "Ece" * 8)
        assert seen["kind"] == kind and seen["shuffled"] is (kind != "typed")
        assert "Secret" not in str(seen) and not {"answer", "right", "share", "correct"} & set(seen)
        for bad in ([9], [], [True], ["a"], None, 9, " "):
            assert game.answer("Ece", bad) == "bad", (kind, bad)


SAME = (("Istanbul", "\u0130stanbul"), ("ISPARTA", "\u0131sparta"), ("\u015eeker", "seker"), ("Ankara.", " ankara "), ("3,5", "3.5"),
        ("Stra\u00dfe", "STRASSE"), ("T\u00fcrkiye\u2019nin", "Turkiye'nin"), ("New  York", "new york"), ("e\u0301t\u00e9", "ete"), ("?", "?"))
OTHER = (("a lot", "alot"), ("-5", "5"), ("35", "3.5"), ("Ankara", "Angara"), ("?", "!"))


def test_typed_answers():
    import contest_server
    from app.contest import fold, share_of
    for a, b in SAME:
        assert fold(a) == fold(b) and contest_server.fold(a) == contest_server.fold(b), (a, b)
    for a, b in OTHER:
        assert fold(a) != fold(b) and contest_server.fold(a) != contest_server.fold(b), (a, b)
    item = question(1)
    item.update(typed=True, correct=None, options=["Ankara", " ", "Ankara city"])
    assert is_contest(item) and not is_contest({**item, "options": ["", " "]}) and share_of({**item}, "ANKARA CITY") == 1
    game = ask_one(item, {"Ece": "ankara", "Mert": "Angara", "Can": "angara!", "Ali": " Ankara  City. ", "Ada": None})
    assert dict(game.scores()) == {"Ece": 1000, "Ali": 1000, "Mert": 0, "Can": 0, "Ada": 0}
    assert game.hub.current["right"] == 2 and game.server.contest_me(game.hub.code, "Mert" * 8)["answer"] == "Ankara"
    results = game.hub.results()
    from app import contest_results as store
    assert store.common_mistake(results, 0) == ("Angara", 2) and store.right_share(results, 0) == (2, 4)


def test_the_server_that_knows_only_one_right_answer_still_does():
    game = Game(1)
    asked, plain = [], game.server

    def old(name, body):
        if name == "contest_ask":
            asked.append(body)
        result = plain(name, body)
        for player in result.get("players", ()) if isinstance(result, dict) else ():
            player.pop("share", None)
        return result
    game.hub.call = old
    game.show(0)
    game.join("Ece", "Mert")
    game.next()
    game.after(5)
    game.answer("Ece", 1)
    game.answer("Mert", 0)
    game.next()
    assert set(asked[0]) == {"p_code", "p_secret", "p_q", "p_question", "p_options", "p_correct", "p_seconds", "p_lead"}
    assert game.hub.current["right"] == 1 and [p["shares"] for p in game.hub.results()["players"]] == [[1], [0]]


def test_the_window_makes_every_kind():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QWidget

    from app.contest import MANY, ONE, TYPED
    from app.window.editor_poll import CONTEST, POLL, PollWindow
    host = QWidget()

    def texts():
        return [row.text.text() for row in window.rows]
    window = PollWindow(host, {**question(1), "correct": 2})
    assert window.kind == ONE
    window.kinds.button(MANY).click()
    assert [row.right.isChecked() for row in window.rows] == [False, False, True, False]
    window.take()
    assert window.values is None                        # one is not several
    window.rows[0].right.click()
    window.kinds.button(TYPED).click()
    assert texts() == ["Answer 1", "Answer 3"] and window.shuffle.isHidden()        # only the right ones are accepted
    window.kinds.button(MANY).click()
    assert texts() == [f"Answer {n}" for n in range(1, 5)] and [row.right.isChecked() for row in window.rows] == [True, False, True, False]
    window.shuffle.click()
    window.take()
    assert window.values["correct"] == [0, 2] and window.values["shuffle"] and not window.values["typed"]
    window.kinds.button(ONE).click()
    assert sum(row.right.isChecked() for row in window.rows) == 1
    window.rows[3].right.click()
    assert [n for n, row in enumerate(window.rows) if row.right.isChecked()] == [3]        # one at a time again
    window = PollWindow(host, {**question(1), "typed": True, "correct": None, "options": ["35"]})
    assert window.mode == CONTEST and window.kind == TYPED and texts() == ["35"] and window.rows[0].remove.isHidden()
    window.add.click()
    window.take()
    assert window.values["options"] == ["35"] and window.values["typed"] and window.values["correct"] is None
    window.modes.button(POLL).click()                   # a poll has choices
    assert window.kind == ONE and len(window.rows) == 2 and window.kinds_line.isHidden()
    window.take()
    assert window.values is not None
    window = PollWindow(host, question(1))
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.show()
    for button in (window.kinds.button(MANY), window.add, window.kinds.button(TYPED), window.kinds.button(ONE), window.add):
        button.click()
        app.processEvents()
        assert {row.height() for row in window.rows} == {34}        # the window grew with its rows
    window.hide()


class Editor:
    """The slides of the editor, with the question window's answers given by a script."""
    def __new__(cls, *pages):
        from PySide6.QtWidgets import QListWidget, QWidget

        from app.widgets.canvas import SlideCanvas
        from app.window.editor_poll import EditorPollMixin

        class Deck(QWidget, EditorPollMixin):
            refresh_layer_list = rebuild_slide_strip = show_new_slide = lambda self, *_: None

            def capture_design_page(self):
                self.design_pages[self.design_index]["items"] = [dict(item) for item in self.slide_canvas.items]

            def show_design_page(self, index):
                self.design_index = index
                self.slide_canvas.items = [dict(item) for item in self.design_pages[index]["items"]]
                self.slide_canvas.undo_stack = []

            def switch_design_page(self, index):
                self.capture_design_page()
                self.show_design_page(index)

            def questions(self):
                self.capture_design_page()
                return [[item["question"] for item in page["items"]] for page in self.design_pages]
        deck = Deck()
        deck.slide_canvas, deck.slide_strip = SlideCanvas(), QListWidget()
        deck.design_pages = [{"items": items, "background": QColor("#ffffff")} for items in pages]
        deck.show_design_page(0)
        return deck


def scripted(deck, steps, call):
    """`steps`: (what the window must show, what is done in it), one for each time it opens."""
    from app.window.editor_poll import PollWindow
    steps, kept = list(steps), PollWindow.exec

    def run(window):
        shown, act = steps.pop(0)
        count = None if window.count.isHidden() else window.count.text()
        assert (window.question.text(), count, deck.design_index) == shown
        act(window)
    PollWindow.exec = run
    try:
        call()
    finally:
        PollWindow.exec = kept
    assert not steps


def test_going_back_to_the_question_before():
    def write(text, button, whole=True):
        def act(window):
            window.modes.button(2).click()
            window.question.setText(text)
            if whole:
                for row in window.rows:
                    row.text.setText("a")
                window.rows[0].right.click()
            button(window).click()
        return act
    before, following, done = (lambda w: w.before), (lambda w: w.another), (lambda w: next(b for b in w.findChildren(type(w.add)) if b.objectName() == "primary"))
    deck = Editor([], [question(9)])
    later = deck.design_pages[1]["items"][0]["question"]
    scripted(deck, (
        (("", None, 0), write("one", following)),
        (("", "2 / 2", 0), write("two", following)),
        (("", "3 / 3", 1), write("thr", before, False)),                # half-written, and back
        (("two", "2 / 3", 1), lambda w: w.before.click()),
        (("one", "1 / 3", 0), lambda w: (w.question.setText("ONE"), w.shuffle.click(), w.another.click())),
        (("two", "2 / 3", 1), lambda w: done(w).click()),
        (("thr", "3 / 3", 1), lambda w: (w.error.isHidden() and 1 / 0, w.shuffle.isChecked() or 1 / 0,        # what is missing is said
                                         write("three", following)(w))),
        (("", "4 / 4", 2), lambda w: w.before.click()),                  # nothing written: nothing kept
        (("three", "3 / 3", 2), lambda w: done(w).click()),
    ), deck.add_canvas_poll)
    assert deck.questions() == [["ONE"], ["two"], ["three"], [later]]
    assert all(page["items"][0].get("shuffle") for page in deck.design_pages)
    # A question that is there already leads to the others, too, and after the last one to a new one.
    deck.switch_design_page(2)
    ready = deck.slide_canvas.items[0]
    scripted(deck, (
        (("three", "3 / 4", 2), lambda w: w.before.click()),
        (("two", "2 / 4", 1), lambda w: (w.before.isEnabled() or 1 / 0, w.another.click())),
        (("three", "3 / 4", 2), lambda w: w.another.click()),
        ((later, "4 / 4", 3), lambda w: w.another.click()),
        (("", "5 / 5", 3), lambda w: w.reject()),
    ), lambda: deck.edit_canvas_poll(0))
    assert deck.questions() == [["ONE"], ["two"], ["three"], [later]] and not deck.slide_canvas.undo_stack
    deck.switch_design_page(2)
    assert deck.slide_canvas.items[0] == ready
    # A poll has no way to other questions.
    deck = Editor([new_poll(0, 0, 10, 10)], [question(1)])
    scripted(deck, [(("", None, 0), lambda w: (w.before.isHidden() and w.another.isHidden() or 1 / 0, w.reject()))], lambda: deck.edit_canvas_poll(0))
    deck.design_pages[1]["items"][0]["locked"] = True
    assert deck.contest_questions() == []


def test_live_control_goes_on_to_the_end_after_the_podium():
    from types import SimpleNamespace

    from PySide6.QtWidgets import QPushButton

    from app.window.live import LiveMixin
    game = Game(1)
    hub = game.hub

    class Live(LiveMixin):
        live_designed, held, is_black, selected_index, slides, output_path = True, False, False, 0, ["1.png"], "1.png"
        live_renderer = SimpleNamespace(entry_click_steps=lambda: 0, entry_step=0)
        moved = 0
        live_build_step = live_web_press = lambda self, step: False

        def navigate_live(self, index):
            self.moved += 1

        def toggle_blackout(self):
            self.is_black = not self.is_black
            if not self.is_black:
                self._ended_at = None
    live = Live()
    live.next_button, live.previous_button = QPushButton(), QPushButton()
    live._live_polls = SimpleNamespace(contest=hub, advance=hub.advance, back=hub.back, can_advance=hub.can_advance,
                                       can_go_back=hub.can_go_back)

    def steps():
        live.refresh_step_buttons()
        return live.next_button.isEnabled(), live.previous_button.isEnabled()
    game.show(0)
    game.join("Ece")
    assert steps() == (True, False) and hub.scene == "lobby"
    live.next_slide()
    game.settle()
    game.after(5)
    assert steps() == (True, True) and hub.current["state"] == "open"
    game.answer("Ece", 1)
    live.next_slide()
    game.settle()
    assert steps() == (True, False) and hub.current["state"] == "closed"
    live.next_slide()
    assert hub.scene == "podium" and hub.can_advance()
    live.next_slide()                                   # everyone is up at once
    game.after(.1)
    assert not hub.can_advance() and steps() == (True, True) and not live.is_black
    live.next_slide()
    assert live.is_black and live.show_ended() and steps() == (False, True)
    live.next_slide()
    assert live.is_black
    live.previous_slide()
    assert not live.is_black and hub.scene == "podium" and steps() == (True, True)
    live.slides = ["1.png", "2.png"]                    # with a slide after it there is no black end
    moved = live.moved
    live.next_slide()
    assert live.moved == moved + 1 and not live.is_black


def test_teams_play_for_their_average():
    game = Game(2)
    game.show(0)
    hub, server = game.hub, game.server
    game.join(*NAMES[:5])
    game.picture()
    box = next(box for box, count in hub.team_spots if count == 2)
    assert hub.tap(box.center().x(), box.center().y())
    game.settle()
    assert sorted(t["players"] for t in hub.teams) == [2, 3] and {p["team"] for p in hub.players} == {0, 1}
    game.join("Ali")                                    # to the smaller one
    assert [t["players"] for t in hub.teams] == [3, 3]
    for name in NAMES[:5] + ("Ali",):                   # Ece alone against everyone else
        assert server.contest_team(hub.code, name * 8, 0 if name == "Ece" else 1) == "ok"
    assert server.contest_team(hub.code, "Ece" * 8, 2) == "bad"
    game.after(1)
    assert [t["players"] for t in hub.teams] == [1, 5]
    game.picture()
    game.next()
    assert server.contest_team(hub.code, "Ece" * 8, 1) == "late"
    game.after(5)
    game.answer("Ece", 1)
    game.answer("Mert", 1)
    game.next()
    ece, mert = (next(p for p in hub.players if p["name"] == name) for name in ("Ece", "Mert"))
    assert hub.teams[0]["score"] == ece["score"] and hub.teams[1]["score"] == int(mert["score"] / 5 + .5)
    now, before = hub.standing()
    assert [row["id"] for row in now] == [0, 1] and len(before) == 2
    game.next()
    game.after(5)
    game.picture()
    mine = server.contest_me(hub.code, "Mert" * 8)
    assert (mine["team"], mine["team_place"], mine["team_total"]) == (1, 2, 2)
    game.show(1)
    game.after(5)
    for name in NAMES[1:5] + ("Ali",):
        game.answer(name, 1)
    game.next()
    now, before = hub.standing()
    assert [row["id"] for row in now] == [1, 0] and [row["id"] for row in before] == [0, 1]      # overtaken
    game.next()
    game.after(6)
    game.picture()
    results = hub.results()
    assert [one["team"] for one in results["teams"]] == [1, 0] and {p["name"]: p["team"] for p in results["players"]}["Ece"] == 0


def test_a_tap_finds_only_the_rows_now_drawn():
    game = Game(2)
    game.show(0)
    game.join("Ece", "Mert")
    game.picture()
    game.next()
    game.after(5)
    game.answer("Mert", 1)
    game.next()
    game.next()
    for _ in range(4):                                  # Mert passes Ece
        game.after(1)
        game.picture()
    assert len(game.hub.spots) == 2
    box = min((box for box, _ in game.hub.spots), key=lambda box: box.y())
    assert game.hub.tap(box.center().x(), box.center().y(), board=True)
    assert next(p["name"] for p in game.hub.players if p["id"] == game.hub.picked_name) == "Mert"


def test_the_presenter_keeps_the_teams_in_order():
    game = Game(3)
    game.show(0)
    hub, server = game.hub, game.server
    game.join(*NAMES[:4])
    hub.set_teams(2)
    game.settle()
    game.picture()
    spot = {what: box.center() for box, what in hub.team_spots}
    assert hub.tap(spot["lock"].x(), spot["lock"].y()) and hub.team_lock
    game.settle()
    assert server.contest_me(hub.code, "Ece" * 8)["locked"]
    assert server.contest_team(hub.code, "Ece" * 8, 0) == server.contest_team(hub.code, "Ece" * 8, 1) == "late"
    assert hub.tap(spot["shuffle"].x(), spot["shuffle"].y())        # dealt out again, and still locked
    game.settle()
    assert [t["players"] for t in hub.teams] == [2, 2] and server.contest_me(hub.code, "Ece" * 8)["locked"]
    game.picture()
    box, who = hub.spots[0]
    was = next(p["team"] for p in hub.players if p["id"] == who)
    cell = next(cell for cell, team in hub.team_cells if team != was)
    assert hub.tap(box.center().x(), box.center().y()) and hub.picked_name == who
    game.picture()
    assert hub.tap(cell.center().x(), cell.top() + 3) and hub.picked_name is None      # moved, not taken out
    game.settle()
    assert next(p["team"] for p in hub.players if p["id"] == who) == 1 - was and len(hub.players) == 4


def test_who_is_gone_does_not_pull_the_team_down():
    game = Game(3, seconds=0)
    game.show(0)
    hub, server = game.hub, game.server
    game.join("Ece", "Mert", "Can", "Ali")
    hub.set_teams(2)
    game.settle()
    for name in ("Ece", "Mert", "Can", "Ali"):
        server.contest_team(hub.code, name * 8, 0 if name in ("Ece", "Mert") else 1)
    game.after(1)
    game.next()
    gains = []
    for n in range(3):                                  # Mert's phone is off; Can and Ali always know it
        if n:
            game.show(n)
        game.after(5)
        for name in ("Ece", "Can", "Ali"):
            game.answer(name, 1)
        game.next()
        gains.append([team["gain"] for team in hub.teams])
        game.next()
    assert gains == [[500, 1000], [1000, 1000], [1000, 1000]]


def test_the_same_points_are_the_same_place():
    game = Game(1, seconds=0)
    game.show(0)
    game.join("Ece", "Mert", "Can")
    game.hub.set_teams(3)
    game.settle()
    game.next()
    game.after(5)
    game.answer("Ece", 1)
    game.answer("Mert", 1)
    game.next()
    rows = game.hub.standing()[0]
    assert [row["place"] for row in rows] == [1, 1, 3]
    assert [game.server.contest_me(game.hub.code, name * 8)["team_place"] for name in ("Ece", "Mert", "Can")] == [1, 1, 3]
    game.next()
    game.after(6)
    game.picture()


def test_teams_can_be_taken_back():
    game = Game(1)
    game.show(0)
    game.join(*NAMES)
    for count in (4, 6, 0):
        game.hub.set_teams(count)
        game.settle()
        assert len(game.hub.teams) == count and game.hub.team_count == count
        game.picture()
    assert all(p["team"] is None for p in game.hub.players) and game.hub.standing()[0] is game.hub.players


def test_results_say_who_answered_what():
    game = played()
    game.hub.shutdown()                                 # the server has forgotten it, the show has not
    results = game.hub.results()
    assert [(p["name"], p["answers"]) for p in results["players"]] == [
        ("Ece", [1, 1]), ("Mert", [1, 2]), ("Can", [0, 2]), ("=1+1", [None, None])]
    assert [q["counts"] for q in results["questions"]] == [[1, 2, 0, 0], [0, 1, 2, 0]]


def test_results_are_kept_shown_saved_and_deleted():
    import tempfile
    import zipfile

    from PySide6.QtWidgets import QMessageBox, QWidget

    from app import contest_results as store
    from app.widgets.contest_results import ResultsWindow, keep_results
    old_folder, old_question = store.results_folder, QMessageBox.question
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        store.results_folder = lambda: folder / "contests"
        QMessageBox.question = staticmethod(lambda *_: QMessageBox.StandardButton.Yes)
        try:
            host = QWidget()
            assert store.kept() == [] and ResultsWindow(host).results is None
            polls = type("Polls", (), {"contest": played().hub})
            results = keep_results(polls, "Ders 5/A")
            (store.results_folder() / "broken.json").write_text("{", encoding="utf-8")
            assert store.kept() == [results]
            assert [store.hits(results, p) for p in results["players"]] == [2, 1, 0, 0]
            assert store.common_mistake(results, 1) == ("Answer 3", 2) and store.right_share(results, 0) == (2, 3)
            window = ResultsWindow(host, results)
            assert window.choice.count() == 1 and [n for n, _ in window.sheets[1].lines()] == [2, 1]      # the hardest first
            assert window.write(folder / "a.xlsx") and not window.write(folder / "no such folder" / "a.xlsx")
            with zipfile.ZipFile(folder / "a.xlsx") as book:
                words = book.read("xl/sharedStrings.xml").decode()
                assert "=1+1" in words and "Ece" in words and b"<f>" not in book.read("xl/worksheets/sheet1.xml")
            window.delete()
            assert window.results is None and store.kept() == []
            item = question(1)
            item.update(correct=[0, 2])
            kinds = [ask_one(item, {"Ece": [0, 2], "Mert": [0], "Can": [1]}),
                     ask_one({**question(2), "typed": True, "correct": None, "options": ["35"]}, {"Ece": "35", "=1+1": "=1+1"})]
            for n, one in enumerate(kinds):
                kept = keep_results(type("Polls", (), {"contest": one.hub}), "Ders")
                assert store.kept() == [kept]
                window = ResultsWindow(host, kept)
                for sheet in window.sheets[:2]:
                    sheet.resize(700, 300)
                    sheet.grab()
                x = window.sheets[0].width() - 20
                assert window.sheets[0].cell_words(x, 50).endswith(("Answer 1 / Answer 3", "35")[n])
                assert window.write(folder / "b.xlsx")
                with zipfile.ZipFile(folder / "b.xlsx") as book:
                    words = book.read("xl/sharedStrings.xml").decode()
                    assert ("A, C", "=1+1")[n] in words and b"<f>" not in book.read("xl/worksheets/sheet1.xml")
                kept["path"].unlink()
        finally:
            store.results_folder, QMessageBox.question = old_folder, old_question


def test_what_is_thrown_away_is_freed_on_the_windows_thread():
    import threading

    from PySide6.QtWidgets import QWidget

    from app.tidy import Tidy
    threads, tidy = [], Tidy()
    try:
        assert not gc.isenabled()
        for _ in range(3000):
            window = QWidget()
            window.me = window
        gc.callbacks.append(lambda phase, _: threads.append(threading.current_thread()))
        worker = threading.Thread(target=lambda: [[] for _ in range(5000)] and [[[]] for _ in range(5000)])
        worker.start()
        worker.join()
        assert not threads
        tidy.tidy()
        assert set(threads) == {threading.main_thread()}
    finally:
        tidy.stop()
        gc.callbacks.clear()


def test_without_internet_the_show_goes_on():
    game = Game(1)
    game.server.down = True
    game.show(0)
    for _ in range(3):
        game.after(1)
    assert game.hub.offline and game.hub.scene == "lobby"
    assert game.next()                                  # the question
    game.after(1)
    assert game.next() and game.hub.current["state"] == "closed"      # its answer
    game.picture()
    assert not game.next()                              # the next slide


def test_a_lost_connection_comes_back():
    game = Game(2)
    game.show(0)
    game.join("Ece")
    game.server.down = True
    game.hub.advance()
    game.after(1)
    game.after(1)
    assert game.hub.offline and game.hub.current["state"] == "asking"
    game.server.down = False
    game.after(1)
    assert not game.hub.offline and game.hub.current["state"] == "ready"


def test_leaving_a_question_counts_its_answers():
    game = Game(2)
    game.show(0)
    game.join("Ece")
    game.next()
    game.after(5)
    game.answer("Ece", 1)
    game.show(1)
    assert game.scores() == [("Ece", 975)] or game.scores()[0][1] > 900


def test_copies_are_questions_of_their_own():
    pages = [{"items": [question(1)]}]
    copy = [dict(pages[0]["items"][0])]
    fresh_poll_ids(copy, contest_order(pages))
    assert copy[0]["poll_id"] != pages[0]["items"][0]["poll_id"]
    view = SlideCanvas()
    view.items = [question(1)]
    view.selected = 0
    view.duplicate_selected()
    assert len({i["poll_id"] for i in view.items}) == 2
    plain = new_poll(0, 0, 100, 100)
    assert not is_contest(plain) and not is_contest({**question(1), "correct": None})


def test_every_page_is_drawn():
    game = Game(2, options=6)
    game.show(0)
    empty = game.picture(960)
    game.join(*NAMES)
    game.after(1)
    assert game.picture(960) != empty
    game.next()
    seen = [game.picture(960)]
    for wait in (2, 3, 1):
        game.after(wait)
        seen.append(game.picture(960))
    game.answer("Mert", 1)
    game.next()
    seen.append(game.picture(960))
    game.next()
    for wait in (.5, .7, 1.3):
        game.after(wait)
        seen.append(game.picture(960))
    same = [n for n, (a, b) in enumerate(zip(seen, seen[1:])) if a == b]
    assert not same, same


if __name__ == "__main__":
    for name, check in list(globals().items()):
        if name.startswith("test_"):
            check()
            print("ok", name[5:])
    sys.stdout.flush()
    os._exit(0)
