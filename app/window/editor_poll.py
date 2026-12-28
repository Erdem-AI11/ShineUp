"""Live polls in the editor: the Poll button, the window with the question and its choices, the panel button."""
from PySide6.QtCore import QEvent, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget)

from app.contest import DEFAULT_SECONDS, MANY, ONE, SECONDS, TYPED, kind_of, rights_of, seconds_of
from app.contest_paint import RIGHT, TILES, tick
from app.core import localized_widget, msg, set_caption
from app.design import CORNER, face, tokens
from app.formula import plain
from app.poll_items import LETTERS, MAX_OPTIONS, new_poll, option_labels
from app.widgets.sentence_field import ScriptButton, SentenceField
from app.widgets.tool_parts import ToolWindow, icon_button

POLL, QUIZ, CONTEST = range(3)


class Letter(QWidget):
    """A, B, C before its choice; in the contest's own colours when it is one."""
    def __init__(self):
        super().__init__()
        self.index, self.coloured = 0, False
        self.setFixedSize(34, 34)

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(TILES[self.index]) if self.coloured else QColor(c["field"]))
        p.drawRoundedRect(QRectF(self.rect()), CORNER, CORNER)
        p.setPen(QColor("#ffffff") if self.coloured else QColor(c["muted"]))
        p.setFont(face(13, True))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, LETTERS[self.index])


class RightMark(QAbstractButton):
    """The round mark behind a choice: what is ticked is the right answer."""
    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedSize(34, 34)
        set_caption(self, "setToolTip", msg("Right answer"))
        set_caption(self, "setAccessibleName", msg("Right answer"))

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(6, 6, 22, 22)
        if self.isChecked():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(RIGHT)
            p.drawEllipse(box)
            tick(p, box.adjusted(5, 5, -5, -5), "#ffffff", 2)
        else:
            over = self.underMouse()
            p.setPen(QPen(RIGHT if over else QColor(c["muted"]), 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(box.adjusted(.7, .7, -.7, -.7))
            if over:
                tick(p, box.adjusted(5, 5, -5, -5), RIGHT, 2)
        if self.hasFocus():
            p.setPen(QPen(QColor(c["accent"]), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), CORNER, CORNER)


class PollWindow(ToolWindow):
    """The question, its choices, and whether it is a poll, a quiz or a question of a contest."""
    def __init__(self, parent, item, adding=False, place=(0, 1), unfinished=False):
        """`place`: which of the contest's questions it is, and how many there are.
        `unfinished`: it was left half-written, and says at once what is missing."""
        super().__init__(parent, "Live poll")
        self.setFixedWidth(500)
        self.values, self.step = None, 0           # `step`: 1 when the next question is wanted, -1 for the one before
        self.ready = self.empty = False            # a new question may be left unfinished to look at the one before
        self.place = place
        self.count = QLabel("{} / {}".format(place[0] + 1, place[1]))
        self.count.setObjectName("toolMuted")
        self.head.insertSpacing(1, 4)
        self.head.insertWidget(2, self.count)
        self.rows = []

        self.modes = self.picks(("Poll", "Quiz", "Contest"), self.show_mode)
        self.body.addLayout(self.modes.row)
        self.kinds_line = QWidget()
        self.kinds_line.setObjectName("toolPlain")
        self.kinds = self.picks(("One right answer", "Several right answers", "Typed answer"), self.show_mode)
        self.kinds.row.setContentsMargins(0, 0, 0, 0)
        self.kinds_line.setLayout(self.kinds.row)
        self.body.addWidget(self.kinds_line)
        # What the fields under it can write besides letters; it works on the one being written in.
        self.writing, signs = None, QHBoxLayout()
        signs.setSpacing(2)
        signs.addStretch()
        self.signs = {}
        for kind, tip, keys in (("up", "Superscript", "Ctrl++"), ("down", "Subscript", "Ctrl+="), ("formula", "Formula", "Alt+=")):
            button = self.signs[kind] = ScriptButton(kind, tip, keys)
            button.clicked.connect(lambda _=False, kind=kind: self.use_sign(kind))
            signs.addWidget(button)
        self.question = self.sentence(str(item.get("question") or ""), 300)
        self.question.setPlaceholderText(str(msg("Your question")))
        asked = QVBoxLayout()
        asked.setSpacing(4)
        asked.addLayout(signs)
        asked.addWidget(self.question)
        self.body.addLayout(asked)
        self.list = QVBoxLayout()
        self.list.setSpacing(6)
        self.body.addLayout(self.list)
        self.rights = QButtonGroup(self)
        self.shown_kind, self.aside = ONE, []      # the kind the rows are for; the choices, while the answer is a typed one
        self.add = localized_widget(QPushButton, msg("Add a choice"))
        self.add.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add.clicked.connect(lambda: self.add_row().setFocus())
        self.body.addWidget(self.add, 0, Qt.AlignmentFlag.AlignLeft)

        self.shuffle = localized_widget(QCheckBox, msg("Shuffle the choices on each phone"))
        self.shuffle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.shuffled = bool(item.get("shuffle"))
        self.shuffle.setChecked(self.shuffled)
        self.body.addWidget(self.shuffle)

        self.time = QWidget()
        self.time.setObjectName("toolPlain")
        inside = QVBoxLayout(self.time)
        inside.setContentsMargins(0, 2, 0, 0)
        inside.setSpacing(8)
        inside.addWidget(localized_widget(QLabel, msg("Time to answer")))
        self.times = self.picks([msg("{0} s", n) if n else msg("No limit") for n in SECONDS])
        inside.addLayout(self.times.row)
        self.body.addWidget(self.time)

        self.error = QLabel()
        self.error.setObjectName("toolError")
        self.error.hide()
        self.body.addWidget(self.error)
        foot = QHBoxLayout()
        foot.setContentsMargins(0, 6, 0, 0)
        foot.setSpacing(8)
        self.before = localized_widget(QPushButton, msg("Previous question"))
        self.another = localized_widget(QPushButton, msg("Next question"))
        for button, step in ((self.before, -1), (self.another, 1)):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, step=step: self.take(step))
            foot.addWidget(button)
        self.before.setEnabled(place[0] > 0)
        self.adding = adding
        foot.addStretch()
        cancel, done = localized_widget(QPushButton, msg("Cancel")), localized_widget(QPushButton, msg("OK"))
        done.setObjectName("primary")
        done.setDefault(True)
        cancel.setAutoDefault(False)
        for button, call in ((cancel, self.reject), (done, self.take)):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, call=call: call())
            foot.addWidget(button)
        self.body.addLayout(foot)

        kind, least = kind_of(item), 1 if item.get("typed") else 2
        self.rights.setExclusive(kind == ONE)
        for text in [*(item.get("options") or []), "", ""][:max(least, min(MAX_OPTIONS, len(item.get("options") or [])))]:
            self.add_row(str(text))
        self.shown_kind = kind
        self.kinds.button(kind).setChecked(True)
        for n in rights_of(item):
            self.rows[min(max(0, n), len(self.rows) - 1)].right.setChecked(True)
        seconds = seconds_of(item)
        self.times.button(SECONDS.index(seconds if seconds in SECONDS else DEFAULT_SECONDS)).setChecked(True)
        self.other_seconds = None if seconds in SECONDS else seconds
        self.times.idClicked.connect(lambda _: setattr(self, "other_seconds", None))
        self.modes.button(CONTEST if item.get("contest") else QUIZ if rights_of(item) else POLL).setChecked(True)
        self.show_mode()
        self.question.setFocus()
        if unfinished and self.wrong():
            self.complain(*self.wrong())

    def sentence(self, text, longest):
        field = SentenceField(text, longest)
        field.entered.connect(self.take)
        field.grown.connect(self.fit_soon)
        field.scriptChanged.connect(lambda name: [self.signs[kind].setChecked(kind == name) for kind in ("up", "down")])
        field.installEventFilter(self)
        return field

    def eventFilter(self, field, event):
        if event.type() == QEvent.Type.FocusIn and isinstance(field, SentenceField):
            self.writing = field
            self.signs["formula"].setEnabled(field.formulas)
        return super().eventFilter(field, event)

    def use_sign(self, kind):
        field = self.writing if self.writing is not None and self.writing.isVisible() else self.question
        field.setFocus()
        if kind == "formula":
            field.open_formula()
        else:
            field.set_script(kind)
            for name in ("up", "down"):
                self.signs[name].setChecked(field.script == name)

    def fit_soon(self):
        if self.isVisible():
            QTimer.singleShot(0, self, self.fit)

    def picks(self, names, changed=None):
        """A row of buttons of which one is on."""
        group = QButtonGroup(self)
        group.row = QHBoxLayout()
        group.row.setSpacing(6)
        for n, name in enumerate(names):
            button = localized_widget(QPushButton, name if not isinstance(name, str) or hasattr(name, "key") else msg(name))
            button.setObjectName("pick")
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            group.addButton(button, n)
            group.row.addWidget(button, 1)
        if changed:
            group.idClicked.connect(lambda _: changed())
        return group

    @property
    def mode(self):
        return self.modes.checkedId()

    @property
    def kind(self):
        """Only a contest has more than the one right answer."""
        return self.kinds.checkedId() if self.mode == CONTEST else ONE

    @property
    def least(self):
        return 1 if self.kind == TYPED else 2

    def change_kind(self):
        """The rows are choices with their marks, or the answers that are accepted when typed."""
        old, self.shown_kind = self.shown_kind, self.kind
        if old == self.kind:
            return
        rows = [(row.text.text(), row.right.isChecked()) for row in self.rows]
        if self.kind == TYPED:
            self.aside = rows
            self.fill([(plain(text)[:120], False) for text, right in rows if right and text.strip()] or [("", False)])
        elif old == TYPED:                         # with the choices as they were; or made of what was typed
            typed = [(text, n == 0) for n, (text, _) in enumerate(rows)]
            self.fill(self.aside or typed + [("", False)] * (2 - len(typed)))
        self.rights.setExclusive(False)
        if self.kind == ONE:
            for row in [row for row in self.rows if row.right.isChecked()][1:]:
                row.right.setChecked(False)
        self.rights.setExclusive(self.kind == ONE)

    def fill(self, rows):
        for row in self.rows:
            self.forget(row)
        self.rows = []
        self.rights.setExclusive(False)
        for text, right in rows:
            self.add_row(text)
            self.rows[-1].right.setChecked(right)

    def fit(self):
        self.layout().activate()
        self.setFixedHeight(self.layout().totalSizeHint().height())

    def show_mode(self):
        self.error.hide()
        self.change_kind()
        self.kinds_line.setVisible(self.mode == CONTEST)
        self.shuffle.setVisible(self.mode == CONTEST and self.kind != TYPED)
        self.time.setVisible(self.mode == CONTEST)
        self.another.setVisible(self.mode == CONTEST)
        for part in (self.before, self.count):
            part.setVisible(self.mode == CONTEST and self.place[1] > 1)
        self.refresh()

    def refresh(self):
        for n, row in enumerate(self.rows):
            row.letter.index, row.letter.coloured = n, self.mode == CONTEST
            row.letter.update()
            typed = self.kind == TYPED
            row.text.formulas = not typed          # a phone's keyboard has no formulas
            row.text.setPlaceholderText(str(msg("Choice {0}", LETTERS[n]) if not typed else msg("Also accepted") if n else msg("Right answer")))
            row.letter.setVisible(not typed)
            row.right.setVisible(self.mode != POLL and not typed)
            row.remove.setVisible(len(self.rows) > self.least)
        set_caption(self.add, "setText", msg("Add another accepted answer") if self.kind == TYPED else msg("Add a choice"))
        self.add.setVisible(len(self.rows) < MAX_OPTIONS)
        self.fit()

    def add_row(self, text=""):
        row = QWidget()
        row.setObjectName("toolPlain")
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(6)
        row.letter, row.text, row.right = Letter(), self.sentence(text, 120), RightMark()
        row.remove = icon_button("close", msg("Remove this choice"), lambda: self.drop(row))
        row.remove.setAutoDefault(False)
        self.rights.addButton(row.right)
        for part in (row.letter, row.text, row.right, row.remove):
            line.addWidget(part, 1 if part is row.text else 0, Qt.AlignmentFlag(0) if part is row.text else Qt.AlignmentFlag.AlignVCenter)
        self.rows.append(row)
        self.list.addWidget(row)
        row.show()                              # a layout shows it only later, and counts no room for it until then
        row.remove.draw()
        if self.modes.checkedId() >= 0:
            self.refresh()
        return row.text

    def drop(self, row):
        if len(self.rows) <= self.least:
            return
        self.rows.remove(row)
        self.writing = None if self.writing is row.text else self.writing
        self.forget(row)
        self.refresh()

    def forget(self, row):
        self.rights.removeButton(row.right)
        self.list.removeWidget(row)
        row.hide()
        row.deleteLater()

    def complain(self, text, field=None):
        self.error.setText(str(msg(text)))
        self.error.show()
        self.fit()
        if field is not None:
            field.setFocus()

    def marked(self):
        return [n for n, row in enumerate(self.rows) if row.right.isChecked()] if self.mode != POLL and self.kind != TYPED else []

    def wrong(self):
        """What is missing, and where to type it; None when the question is complete."""
        options, marked = [row.text.text().strip() for row in self.rows], self.marked()
        if not self.question.text().strip():
            return "Type the question", self.question
        if self.kind == TYPED:
            return None if any(options) else ("Type the right answer", self.rows[0].text)
        if sum(1 for text in options if text) < 2:
            return "Type at least two choices", next(row.text for row in self.rows if not row.text.text().strip())
        if self.kind == MANY and len(marked) < 2:
            return "Mark at least two right answers", None
        if self.mode != POLL and self.kind == ONE and not marked:
            return "Mark the right answer", None
        return None

    def take(self, step=0):
        problem = self.wrong()
        if problem and not (self.adding and step < 0):
            return self.complain(*problem)
        options, marked = [row.text.text().strip() for row in self.rows], self.marked()
        self.ready, self.step = problem is None, step
        self.empty = not self.question.text().strip() and not any(options)
        if self.kind == TYPED:
            options = [text for text in options if text]
        self.values = {"question": self.question.text().strip(), "options": options,
                       "correct": marked if self.kind == MANY else marked[0] if marked else None, "contest": self.mode == CONTEST,
                       "typed": self.kind == TYPED, "shuffle": self.mode == CONTEST and self.shuffle.isChecked(),
                       "seconds": SECONDS[self.times.checkedId()] if self.other_seconds is None else self.other_seconds}
        self.accept()


class EditorPollMixin:
    def add_canvas_poll(self):
        self.ask_questions()

    def contest_questions(self):
        """(slide, poll_id) of the contest's questions that may be changed, in the order they come."""
        self.capture_design_page()
        found = []
        for n, page in enumerate(self.design_pages):
            held = {item["group"] for item in page["items"] if item.get("group") and item.get("locked")}
            found += [(n, item["poll_id"]) for item in page["items"]
                      if item.get("type") == "poll" and item.get("contest") and item.get("poll_id")
                      and not item.get("locked") and item.get("group") not in held]
        return found

    def ask_questions(self, poll_id=None):
        """The window with the question `poll_id`, or with a new one for this slide. In a contest it goes on to the
        question before or the next one; after the last one the next is new, on a slide of its own."""
        canvas, start = self.slide_canvas, self.design_index
        canvas.finish_inline_edit()
        following = poll_id is not None            # a new question gets a slide of its own
        behind = 0 if following else sum(1 for slide, _ in self.contest_questions() if slide > start)
        draft, unfinished = None, False            # a new question that was left half-written to look at those before
        while True:
            known = self.contest_questions()
            last = len(known) - behind
            if poll_id is None:
                self.show_question_slide(known[last - 1][0] if following and last else start)
                item, place = draft or self.like_the_last_question(new_poll(0, 0, 0, 0)), (last, last + 1)
            else:
                at = next((n for n, (_, one) in enumerate(known) if one == poll_id), None)
                if at is None:                     # not a contest question yet
                    place = sum(1 for slide, _ in known if slide <= start), last + 1
                else:
                    self.show_question_slide(known[at][0])
                    place = at, last + (draft is not None)
                index = next(n for n, one in enumerate(canvas.items) if one.get("poll_id") == poll_id)
                canvas.set_selection([index])
                item = canvas.items[index]
            window = PollWindow(self, item, poll_id is None, place, unfinished)
            window.exec()
            window.deleteLater()
            values, step, unfinished = window.values, window.step, False
            if values is None:
                return
            if poll_id is not None:
                self.change_poll(index, values)
                if draft:
                    draft["shuffle"] = values["shuffle"]
            elif window.ready:
                if following and not self.add_question_slide():
                    return
                self.place_poll(values)
                poll_id, following, draft = canvas.items[-1]["poll_id"], True, None
            else:                                  # back from a question that is not finished
                draft = None if window.empty else {**item, **values}
                poll_id = known[last - 1][1]
                continue
            if not step:
                if draft is None:
                    return
                poll_id, unfinished = None, True   # not lost without a word
                continue
            known = self.contest_questions()
            at = next(n for n, (_, one) in enumerate(known) if one == poll_id) + step
            poll_id = known[at][1] if at < len(known) - behind else None

    def show_question_slide(self, index):
        if index != self.design_index:
            self.slide_strip.setCurrentRow(index)
            self.switch_design_page(index)

    def like_the_last_question(self, item):
        """In a contest the next question is of the same kind, with the same time and as many choices, as the one before."""
        self.capture_design_page()
        polls = [i for page in self.design_pages[:self.design_index + 1] for i in page["items"] if i.get("type") == "poll"]
        if polls and polls[-1].get("contest"):
            last = polls[-1]
            item.update(contest=True, seconds=seconds_of(last), shuffle=bool(last.get("shuffle")), typed=bool(last.get("typed")),
                        correct=[] if kind_of(last) == MANY else None,
                        options=[""] if last.get("typed") else [""] * len(option_labels(last)))
        return item

    def shuffle_the_contest(self, values):
        """Whether the choices are shuffled is one thing for the whole contest: the other questions follow."""
        self.capture_design_page()
        others = [item for n, page in enumerate(self.design_pages) if n != self.design_index for item in page["items"]
                  if item.get("type") == "poll" and item.get("contest") and bool(item.get("shuffle")) != values["shuffle"]]
        for item in others:
            item["shuffle"] = values["shuffle"]
        if others:
            self.rebuild_slide_strip()

    def add_question_slide(self):
        """An empty slide after this one, with the same background."""
        from copy import deepcopy

        from app.limits import room_for_slides
        if not room_for_slides(self, len(self.design_pages)):
            return False
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        here = self.design_pages[self.design_index]
        page = {key: deepcopy(here[key]) for key in ("background", "background_image", "background_style", "theme", "size")
                if key in here}
        self.design_pages.insert(self.design_index + 1, {**page, "items": []})
        self.show_design_page(self.design_index + 1)
        self.rebuild_slide_strip()
        self.show_new_slide()
        return True

    def place_poll(self, values):
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        w = min(canvas.slide_w * .86, 820)
        h = min(canvas.slide_h * .8, w * .5)
        item = new_poll((canvas.slide_w - w) / 2, (canvas.slide_h - h) / 2, w, h)
        item.update(values)
        self.dress_new_poll(item)
        canvas.push_history()
        canvas.items.append(item)
        canvas.draw_tool = None
        canvas.set_selection([len(canvas.items) - 1])
        canvas.previewChanged.emit()
        self.refresh_layer_list()
        if values["contest"]:
            self.shuffle_the_contest(values)

    def dress_new_poll(self, item):
        """A new question in the slide's own theme, and readable on its background."""
        from app.contest_paint import page_colours
        from app.poll_items import dress_poll
        from app.themes import THEMES, theme
        name = self.design_pages[self.design_index].get("theme") if self.design_pages else None
        if name in THEMES:
            dress_poll(item, theme(name))
        item["color"] = page_colours(self.slide_canvas, item)[1]

    def contest_results(self):
        from app.widgets.contest_results import show_results
        show_results(self)

    def edit_canvas_poll(self, index=None):
        canvas = self.slide_canvas
        index = canvas.selected if index is None else index
        if not 0 <= index < len(canvas.items) or canvas.items[index].get("type") != "poll":
            return
        if canvas.layer_locked(index):
            return
        canvas.items[index].setdefault("poll_id", new_poll(0, 0, 0, 0)["poll_id"])
        self.ask_questions(canvas.items[index]["poll_id"])

    def change_poll(self, index, values):
        canvas = self.slide_canvas
        item = canvas.items[index]
        before = {**{key: item.get(key) or False for key in ("contest", "typed", "shuffle")}, "correct": item.get("correct"),
                  "question": item.get("question") or "", "options": item.get("options") or [], "seconds": seconds_of(item)}
        if before == values:
            return
        had = bool(canvas.items[index].get("contest")), bool(canvas.items[index].get("shuffle"))
        canvas.push_history()
        canvas.items[index] = {**canvas.items[index], **values}
        canvas.update()
        canvas.previewChanged.emit()
        canvas.selectionChanged.emit(canvas.selected)
        self.refresh_layer_list()
        if values["contest"] and had != (True, values["shuffle"]):
            self.shuffle_the_contest(values)
