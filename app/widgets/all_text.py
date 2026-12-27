"""All text: every word of the presentation on one page, beside a small picture of each slide.

Typing changes the slide at once and its picture follows. Find and replace, the speaker notes and
splitting a slide (Ctrl+Enter) work from here too. The view covers the editor and keeps its own
undo; each slide it changed gets one step in the editor's undo.
"""
import math
import time
import uuid
from copy import deepcopy

from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPixmap, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QBoxLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QTextEdit,
    QVBoxLayout, QWidget,
)

from app.all_text import NOTES, cut_text, find_all, read, replaced, slide_fields, write
from app.core import localized_widget, msg, set_caption
from app.graphics import ui_icon_pixmap
from app.slide_size import slide_size
from app.widgets.all_text_parts import SlideCard, TextField, view_colors, view_style
from app.widgets.common import ToggleSwitch
from app.widgets.panels import FontPicker

STEPS = 100            # how far the view's undo goes back
SMALLEST = 12          # "Make it fit" stops at this letter size


def qt_index(text, index):
    return len(text[:index].encode("utf-16-le")) // 2


class Entry:
    """One slide as the view works on it."""

    def __init__(self, page):
        self.id = uuid.uuid4().hex
        self.page = page
        self.items = [dict(item) for item in page["items"]]
        self.notes = page.get("speaker_notes", "")
        self.changed = False       # waiting to be written to the presentation
        self.touched = False       # changed at least once since the view opened


class AllTextView(QWidget):
    """Covers the editor while it is open."""
    MAX_WIDTH = 960
    SIDE = 264             # as wide as the editor's own panel on the right

    def __init__(self, host):
        super().__init__(host.designer_page)
        self.host = host
        self.active = self.writing = False
        self.entries, self.known, self.cards = [], {}, {}
        self.pages, self.placed = [], []       # the presentation's slides as last written, and whose they are
        self.undo_steps, self.redo_steps = [], []
        self.burst, self.burst_at = None, 0.0
        self.matches, self.match = [], -1
        self.notes_shown = self.narrow = False
        self.current = None
        self.colors = view_colors(False)
        self.setObjectName("allTextView")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._build()
        self.hide()
        host.designer_page.installEventFilter(self)
        host.installEventFilter(self)
        self.write_timer = self._timer(350, self.flush)
        self.find_timer = self._timer(120, self.find)
        self.view_timer = self._timer(0, self._fill_next)
        self.picture_timer = self._timer(40, self._draw_next_picture)

    def _timer(self, wait, call):
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(wait)
        timer.timeout.connect(call)
        return timer

    def _build(self):
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(self._build_head())
        self.body = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.body.setSpacing(0)
        box.addLayout(self.body, 1)
        self.body.addWidget(self._build_page(), 1)
        self.body.addWidget(self._build_side())
        self._arrange()

    def _build_head(self):
        head = QFrame()
        head.setObjectName("allTextHead")
        head.setFixedHeight(57)
        row = QHBoxLayout(head)
        row.setContentsMargins(28, 0, 20, 0)
        row.setSpacing(4)
        title = localized_widget(QLabel, msg("All text"))
        title.setObjectName("allTextTitle")
        self.facts = QLabel()
        self.facts.setObjectName("allTextMuted")
        self.facts.setContentsMargins(10, 5, 0, 0)         # on the title's line
        self.undo_button = self._button(None, "allTextIcon", self.undo, msg("Undo"))
        self.redo_button = self._button(None, "allTextIcon", self.redo, msg("Redo"))
        row.addWidget(title)
        row.addWidget(self.facts)
        row.addStretch()
        self.split_button = self._button(None, "allTextIcon", self.split_here, msg("Split into a new slide"))
        self.split_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)       # the cursor stays where the slide is cut
        self.split_button.setEnabled(False)
        row.addWidget(self.split_button)
        row.addWidget(self.undo_button)
        row.addWidget(self.redo_button)
        row.addSpacing(10)
        row.addWidget(self._button(msg("Done"), "allTextDone", self.leave))
        return head

    def _build_page(self):
        self.scroll = QScrollArea()
        self.scroll.setObjectName("allTextScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.verticalScrollBar().valueChanged.connect(lambda _value: self.view_timer.start())
        holder, column = QWidget(), QWidget()
        centre = QHBoxLayout(holder)
        centre.setContentsMargins(28, 2, 28, 60)
        for widget in (holder, column):
            widget.setObjectName("allTextPlain")
        column.setMaximumWidth(self.MAX_WIDTH)
        self.column = QVBoxLayout(column)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(0)
        self.column.addStretch(1)
        centre.addWidget(column, 100)
        centre.addStretch(1)
        self.scroll.setWidget(holder)
        return self.scroll

    def _build_side(self):
        """Find and replace, the notes, and the keys. In a narrow window only the first two, on top."""
        self.side = QFrame()
        self.side.setObjectName("allTextSide")
        self.side_box = QVBoxLayout(self.side)
        self.find_field, self.new_field = QLineEdit(), QLineEdit()
        for field, caption in ((self.find_field, msg("Find")), (self.new_field, msg("Replace with"))):
            field.setObjectName("allTextSearch")
            field.setFixedHeight(34)
            field.installEventFilter(self)
            set_caption(field, "setPlaceholderText", caption)
            set_caption(field, "setAccessibleName", caption)
        self.find_field.setClearButtonEnabled(True)
        self.find_field.textChanged.connect(lambda _text: self.find_timer.start())
        self.count = QLabel()
        self.count.setObjectName("allTextMuted")
        self.back = self._button(None, "allTextIcon", lambda: self.go_to_match(-1), msg("Previous match"))
        self.forward = self._button(None, "allTextIcon", lambda: self.go_to_match(1), msg("Next match"))
        self.exact = self._button("Aa", "allTextIcon", lambda: self.find_timer.start(), msg("Match case"))
        self.exact.setCheckable(True)
        self.replace_one = self._button(msg("Replace"), "allTextButton", self.replace_match)
        self.replace_all = self._button(msg("Replace all"), "allTextButton", self.replace_matches)
        heading = localized_widget(QLabel, msg("Find and replace"))
        heading.setObjectName("allTextHeading")
        self.side_box.addWidget(heading)
        self.finder, self.changer = [], []
        for pairs, field, buttons in ((self.finder, self.find_field, (self.count, None, self.exact, self.back, self.forward)),
                                      (self.changer, self.new_field, (self.replace_one, self.replace_all))):
            line = QBoxLayout(QBoxLayout.Direction.TopToBottom)
            line.setSpacing(6)
            tools = QHBoxLayout()
            tools.setSpacing(4 if pairs is self.finder else 6)
            for widget in buttons:
                tools.addStretch(1) if widget is None else tools.addWidget(widget)
            if pairs is self.changer:
                tools.addStretch(1)
            line.addWidget(field)
            line.addLayout(tools)
            pairs.append(line)
            self.side_box.addLayout(line)
        notes = QHBoxLayout()
        words = localized_widget(QLabel, msg("Speaker notes"))
        words.setObjectName("allTextOption")
        self.notes_box = ToggleSwitch(msg("Speaker notes"))
        self.notes_box.toggled.connect(self.set_notes_shown)
        notes.addWidget(words)
        notes.addStretch()
        notes.addWidget(self.notes_box)
        fonts = QWidget()
        fonts.setObjectName("allTextPlain")
        column = QVBoxLayout(fonts)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        face = localized_widget(QLabel, msg("Font"))
        face.setObjectName("allTextHeading")
        column.addWidget(face)
        self.old_font, self.new_font = FontPicker(), FontPicker()
        for picker, caption in ((self.old_font, msg("Find")), (self.new_font, msg("Replace with"))):
            picker.setObjectName("allTextFont")
            picker.setFixedHeight(34)
            picker.setMinimumWidth(80)
            set_caption(picker, "setToolTip", caption)
            set_caption(picker, "setAccessibleName", caption)
            picker.currentIndexChanged.connect(lambda _index: self._font_ready())
            column.addWidget(picker)
        self.change_font = self._button(msg("Replace"), "allTextButton", self.replace_font)
        column.addWidget(self.change_font, 0, Qt.AlignmentFlag.AlignLeft)
        upper, lower = self._line(), self._line()
        self.side_box.addWidget(upper)
        self.side_box.addWidget(fonts)
        self.side_box.addWidget(lower)
        self.side_box.addLayout(notes)
        self.side_box.addStretch(1)
        self.wide_only = (heading, upper, fonts, lower)
        return self.side

    @staticmethod
    def _line():
        line = QFrame()
        line.setObjectName("allTextLine")
        line.setFixedHeight(1)
        return line

    @staticmethod
    def _button(text, name, call, tip=None):
        button = localized_widget(QPushButton, text) if text else QPushButton()
        button.setObjectName(name)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda _checked=False: call())
        if tip is not None:
            set_caption(button, "setToolTip", tip)
            set_caption(button, "setAccessibleName", tip)
        return button

    # ----- opening and closing ------------------------------------------------------------------
    def open(self, find=False):
        host = self.host
        if not self.active:
            self._clear()
            self.entries = [Entry(page) for page in host.design_pages]
            self.known = {entry.id: entry for entry in self.entries}
            self.pages, self.placed = list(host.design_pages), list(self.entries)
            self.current = self.entries[host.design_index]
            self.active = True
            host.dock_lift.arrive()
            self.cover()
            self.restyle()
            self._sync_cards()
            here = self._filled(self.current)
            self.show()
            self.raise_()
            self._count()
            self._show_count()
            self._refresh_history()
            self._show_fonts()
            self._show_card(here)
            field = next((f for f in here.fields if f[0] == host.slide_canvas.selected), None) or next(iter(here.fields))
            if not find and (field != NOTES or self.notes_shown):
                here.fields[field].setFocus()
                here.fields[field].moveCursor(QTextCursor.MoveOperation.End)
            else:
                find = True
        if find:
            self.find_field.setFocus()
            self.find_field.selectAll()
        if self.find_field.text():
            self.find_timer.start()

    def _clear(self):
        for timer in (self.write_timer, self.find_timer, self.view_timer, self.picture_timer):
            timer.stop()
        for card in self.cards.values():
            self.column.removeWidget(card)
            card.hide()
            card.deleteLater()
        self.entries, self.known, self.cards, self.pages, self.placed = [], {}, {}, [], []
        self.undo_steps, self.redo_steps, self.burst = [], [], None
        self.matches, self.match, self.current = [], -1, None

    def forget(self):
        """Close without writing: the presentation under the view has changed."""
        if self.active:
            self.active = False
            self.hide()
            self._clear()
            self.host.dock_lift.arrive()
            self.host.refresh_history_buttons()

    def leave(self, entry=None):
        """Back to the editor, on the slide last worked on (or the one clicked)."""
        self.flush()
        if not self.active:
            return
        host, entry = self.host, entry or self.current
        icons = host.capture_strip_icons()
        if len(icons) == len(self.entries):
            icons = [None if e.touched else icon for e, icon in zip(self.entries, icons)]
        index = self.entries.index(entry) if entry in self.entries else host.design_index
        self.active = False
        self.hide()
        host.dock_lift.arrive()
        host.show_design_page(index)
        host.rebuild_slide_strip(icons)
        self._clear()
        host.refresh_history_buttons()
        host.slide_canvas.setFocus()

    # ----- between the view and the presentation ---------------------------------------------------
    def adopt(self):
        """The editor copied its slide back into the presentation: the same slide as a new object."""
        if self.active and len(self.host.design_pages) == len(self.pages):
            self.pages = list(self.host.design_pages)

    def flush(self):
        """Put what was typed into the presentation and on the editor's canvas."""
        self.write_timer.stop()
        if not self.active or self.writing:
            return
        host = self.host
        if len(host.design_pages) != len(self.pages) or any(a is not b for a, b in zip(host.design_pages, self.pages)):
            self.forget()
            return
        moved = self.placed != self.entries
        changed = [entry for entry in self.entries if entry.changed]
        if not changed and not moved:
            return
        self.writing = True
        try:
            for entry, page in zip(self.placed, host.design_pages):
                entry.page = page
            here = self.placed[host.design_index]
            for entry in changed:
                page = entry.page
                if not entry.touched:
                    host.record_page_edit(page)
                    entry.touched = True
                page["items"] = [dict(item) for item in entry.items]
                if entry.notes or "speaker_notes" in page:
                    page["speaker_notes"] = entry.notes
                entry.changed = False
            if moved:
                # In place: the window keeps hold of this list.
                host.design_pages[:] = [entry.page for entry in self.entries]
            index = self.entries.index(here) if here in self.entries else min(host.design_index, len(self.entries) - 1)
            self.placed = list(self.entries)
            if moved or here in changed:
                host.show_design_page(index)
            if moved:
                host.rebuild_slide_strip()
            self.pages = list(host.design_pages)
        finally:
            self.writing = False
        for entry in changed:
            self.cards[entry.id].check_fit()
        self._refresh_history()

    # ----- cards -------------------------------------------------------------------------------------
    def _filled(self, entry):
        """The slide's card with its texts in place."""
        card = self.cards[entry.id]
        if not card.filled:
            card.fill()
            if self.matches:
                self._mark_matches([entry])
        return card

    def _settle(self, card):
        """Lay the page out now: a text knows its height only once it knows its width."""
        holder = self.scroll.widget()
        for _round in range(3):
            self.column.activate()
            holder.layout().activate()
            for part in (card.right.parentWidget(), card, self.column.parentWidget(), holder):
                part.layout().activate()           # from the texts outwards
                QCoreApplication.sendPostedEvents(part, QEvent.Type.LayoutRequest)
            # The scroll area would give the page its new height later; until then the cards are squeezed.
            holder.resize(holder.width(), max(self.scroll.viewport().height(), holder.minimumSizeHint().height()))

    def _near(self, spare):
        """The cards in view, and `spare` pixels above and below it."""
        view = self.scroll.viewport()
        for entry in self.entries:
            card = self.cards[entry.id]
            top = card.mapTo(view, QPoint(0, 0)).y()
            if top > view.height() + spare:
                return
            if top + card.height() >= -spare:
                yield card

    def _fill_next(self):
        """Texts of the next card near the view. One above it must not push what is being read."""
        if not self.active or not self.isVisible():
            return
        card = next((card for card in self._near(500) if not card.filled), None)
        if card is None:
            self.picture_timer.start()
            return
        above = card.mapTo(self.scroll.viewport(), QPoint(0, 0)).y() < 0
        before = card.height()
        self._filled(card.entry)
        self._settle(card)
        if above:
            bar = self.scroll.verticalScrollBar()
            bar.setValue(bar.value() + card.height() - before)
        self.view_timer.start()

    def _sync_cards(self):
        """A card for each slide, in order; those that were there stay."""
        for key in self.cards.keys() - {entry.id for entry in self.entries}:
            card = self.cards.pop(key)
            self.column.removeWidget(card)
            card.hide()
            card.deleteLater()
        for number, entry in enumerate(self.entries):
            card = self.cards.get(entry.id)
            if card is None:
                card = self.cards[entry.id] = SlideCard(self, entry)
            if self.column.indexOf(card) != number:
                self.column.removeWidget(card)
                self.column.insertWidget(number, card)
            card.set_number(number + 1)
        self._show_current()

    def _show_card(self, card, field=None):
        bar, view = self.scroll.verticalScrollBar(), self.scroll.viewport().height()
        # Those just above too: filled later, they would push this one away.
        above, room = self.entries.index(card.entry), view
        while above >= 0 and room > 0:
            near = self._filled(self.entries[above])
            self._settle(near)
            above, room = above - 1, room - (near.height() if near is not card else 0)
        target = card if field is None else card.fields[field]
        top = target.mapTo(self.scroll.widget(), QPoint(0, 0)).y()
        if field is None:
            bar.setValue(top)
        elif not bar.value() + 20 <= top <= bar.value() + view - target.height() - 20:
            bar.setValue(top - view // 3)
        self.view_timer.start()

    def _draw_next_picture(self):
        """One picture at a time, only of slides in view, so typing and scrolling never wait."""
        if not self.active or not self.isVisible():
            return
        for card in self._near(200):
            if not card.stale:
                continue
            card.stale, entry = False, card.entry
            size, ratio = card.picture.size(), self.devicePixelRatioF()
            picture = QPixmap.fromImage(self.host.render_design_page(
                {**entry.page, "items": entry.items}, round(size.width() * ratio), round(size.height() * ratio)))
            picture.setDevicePixelRatio(ratio)
            card.picture.show_picture(picture)
            self.picture_timer.start(0)
            return

    # ----- editing -------------------------------------------------------------------------------------
    def entered(self, entry):
        self.current = entry
        self._show_current()

    def _show_current(self):
        for key, card in self.cards.items():
            card.set_current(self.current is not None and key == self.current.id)

    def snapshot(self):
        return [(entry.id, list(entry.items), entry.notes) for entry in self.entries]

    def remember(self, burst=None):
        """One step back from here. Typing in one field without a pause stays one step."""
        now = time.monotonic()
        if burst is not None and burst == self.burst and now - self.burst_at < 1.2:
            self.burst_at = now
            return
        self.burst, self.burst_at = burst, now
        self.undo_steps.append(self.snapshot())
        del self.undo_steps[:-STEPS]
        self.redo_steps.clear()
        self._refresh_history()

    def _refresh_history(self):
        self.undo_button.setEnabled(bool(self.undo_steps))
        self.redo_button.setEnabled(bool(self.redo_steps))

    def change(self, entry, field, text):
        """The new text in the view's copy of the slide, with the box as tall as its words."""
        if field == NOTES:
            entry.notes = text
        else:
            write(entry.items, field, text)
            self._fit_box(entry, field)
        entry.changed = True

    def _fit_box(self, entry, field):
        item = entry.items[field[0]]
        if field[1] == "text" and item.get("type", "text") == "text" and item["text"].strip():
            item["h"] = max(50, math.ceil(self.host.slide_canvas.required_text_height(item)))

    def typed(self, card, edit):
        entry, field, text = card.entry, edit.field, edit.words()
        if text == read(entry.items, entry.notes, field):
            return
        self.remember((entry.id, field))
        self.change(entry, field, text)
        card.stale = True
        self.picture_timer.start()
        self.write_timer.start()
        self._count()
        if self.find_field.text():
            self.find_timer.start()

    def step_from(self, card, field, way):
        """Tab: the next text, over to the next slide."""
        number = self.entries.index(card.entry)
        places = [f for f in card.fields if f != NOTES or self.notes_shown]
        at = places.index(field) + way
        while not 0 <= at < len(places):
            number += way
            if not 0 <= number < len(self.entries):
                return
            card = self._filled(self.entries[number])
            places = [f for f in card.fields if f != NOTES or self.notes_shown]
            at = 0 if way > 0 else len(places) - 1
        card.fields[places[at]].setFocus()
        card.fields[places[at]].moveCursor(QTextCursor.MoveOperation.End)
        self._show_card(card, places[at])

    def runs_off(self, entry, field):
        item = entry.items[field[0]]
        if item.get("type", "text") != "text" or not item.get("text", "").strip():
            return False           # a shape shrinks its own words
        height, top = slide_size(entry.page)[1], item.get("y", 0)
        # A box ends 18 below its last line.
        return top < height - 30 and top + item.get("h", 0) - 18 > height + 2

    def make_fit(self, entry, field):
        """Smaller letters, just enough for the text to end on the slide."""
        self.remember()
        item = entry.items[field[0]] = dict(entry.items[field[0]])
        first = size = item.get("font", 36)
        runs = item.get("runs")
        while self.runs_off(entry, field) and size > SMALLEST:
            size -= 1
            item["font"] = size
            if runs:
                item["runs"] = [[a, b, {**style, "size": max(SMALLEST, style["size"] * size / first)} if "size" in style
                                 else style] for a, b, style in runs]
            self._fit_box(entry, field)
        entry.changed = True
        self.cards[entry.id].stale = True
        self.flush()
        self.picture_timer.start()

    def cursor_moved(self, edit):
        """The slide can be cut where the cursor stands: inside a text of its own box."""
        place = edit.textCursor().position()
        self.split_button.setEnabled(edit.hasFocus() and edit.field[1] == "text"
                                     and 0 < place < edit.document().characterCount() - 1)

    def split_here(self):
        edit = self.window().focusWidget()
        if isinstance(edit, TextField):
            edit.cut_here()

    def split(self, entry, field, place):
        """The text after the cursor goes to a new slide that otherwise looks the same."""
        from app.limits import room_for_slides
        first, second = cut_text(entry.items[field[0]], place)
        if not first["text"] or not second["text"] or not room_for_slides(self.host, len(self.entries)):
            return
        self.flush()
        if not self.active:
            return
        self.remember()
        left_out = ("undo", "redo", "selection", "cue_id", "master_id", "reference", "versions", "deck_master",
                    "deck_show", "speaker_notes", "bin", "bin_marks")
        page = deepcopy({key: value for key, value in entry.page.items() if key not in left_out})
        page.update(undo=[], redo=[])
        new = Entry(page)
        new.items[field[0]] = {**new.items[field[0]], **{key: second[key] for key in ("text", "runs") if key in second}}
        entry.items[field[0]] = first
        for one in (entry, new):
            self._fit_box(one, field)
            one.changed = True
        new.touched = True             # a new slide has nothing to go back to
        self.known[new.id] = new
        self.entries.insert(self.entries.index(entry) + 1, new)
        self._sync_cards()
        self.cards[entry.id].reload()
        self.flush()
        self._count()
        card = self._filled(new)
        card.fields[field].setFocus()
        card.fields[field].moveCursor(QTextCursor.MoveOperation.Start)
        self._show_card(card, field)
        if self.find_field.text():
            self.find_timer.start()

    def undo(self):
        self._travel(self.undo_steps, self.redo_steps)

    def redo(self):
        self._travel(self.redo_steps, self.undo_steps)

    def _travel(self, steps, others):
        if not steps:
            return
        others.append(self.snapshot())
        before, shown, self.entries, self.burst = self.entries, None, [], None
        self_placed = {entry.id for entry in before}
        for key, items, notes in steps.pop():
            entry = self.known[key]
            if (len(items) != len(entry.items) or any(a is not b for a, b in zip(items, entry.items))
                    or notes != entry.notes or key not in self_placed):
                entry.items, entry.notes, entry.changed = list(items), notes, True
                shown = shown or entry
            self.entries.append(entry)
        if before != self.entries:
            self._sync_cards()
        for entry in self.entries:
            if entry.changed:
                self.cards[entry.id].reload()
        if self.current not in self.entries:
            self.entered(shown or self.entries[0])
        self.flush()
        self._count()
        self._refresh_history()
        self._show_fonts()
        if shown:
            card, view = self.cards[shown.id], self.scroll.viewport()
            top = card.mapTo(view, QPoint(0, 0)).y()
            if top > view.height() - 80 or top + card.height() < 40:
                self._show_card(card)
        if self.find_field.text():
            self.find_timer.start()
        self.picture_timer.start()

    def set_notes_shown(self, shown):
        self.notes_shown = shown
        for card in self.cards.values():
            card.show_notes(shown)
        self.view_timer.start()
        if self.find_field.text():
            self.find_timer.start()

    def _count(self):
        words = sum(len(read(e.items, e.notes, field).split()) for e in self.entries for field in slide_fields(e.items))
        set_caption(self.facts, "setText", msg("{0} words", words))

    # ----- find and replace ----------------------------------------------------------------------------
    def _places(self, entry):
        return slide_fields(entry.items) + ([NOTES] if self.notes_shown else [])

    def find(self, after=None):
        """Mark every match. The current one is the first at or after `after` (slide number, field
        number, place), else the one that was current, else the first from the slide worked on."""
        self.find_timer.stop()
        if not self.active:
            return
        words, exact = self.find_field.text(), self.exact.isChecked()
        old = self.matches[self.match] if 0 <= self.match < len(self.matches) else None
        self.matches, spots = [], []
        for number, entry in enumerate(self.entries if words else ()):
            for place, field in enumerate(self._places(entry)):
                for start, end in find_all(read(entry.items, entry.notes, field), words, exact):
                    self.matches.append((entry, field, start, end))
                    spots.append((number, place, start))
        kept = next((n for n, m in enumerate(self.matches) if old and m[:3] == old[:3]), None) if after is None else None
        if after is None and self.current in self.entries:
            after = (self.entries.index(self.current), 0, 0)
        self.match = kept if kept is not None else next(
            (n for n, spot in enumerate(spots) if after is None or spot >= after), 0 if self.matches else -1)
        if self.matches and kept is None and self.find_field.hasFocus():
            self._show_match()
        self._mark_matches()
        self._show_count()

    def _show_count(self):
        if not self.find_field.text():
            self.count.setText("")
        elif not self.matches:
            set_caption(self.count, "setText", msg("No matches"))
        else:
            set_caption(self.count, "setText", f"{self.match + 1} / {len(self.matches)}")
        for button in (self.back, self.forward, self.replace_one, self.replace_all):
            button.setEnabled(bool(self.matches))

    def _mark_matches(self, entries=None):
        found = {}
        for number, (entry, field, start, end) in enumerate(self.matches):
            found.setdefault((entry.id, field), []).append((start, end, "now" if number == self.match else "found"))
        for entry in entries or self.entries:
            card = self.cards.get(entry.id)
            for field, edit in (card.fields.items() if card else ()):
                marks, places = [], found.get((entry.id, field), ())
                text = edit.words() if places else ""
                for start, end, kind in places:
                    mark = QTextEdit.ExtraSelection()
                    last = edit.document().characterCount() - 1
                    mark.cursor = QTextCursor(edit.document())
                    mark.cursor.setPosition(min(qt_index(text, start), last))
                    mark.cursor.setPosition(min(qt_index(text, end), last), QTextCursor.MoveMode.KeepAnchor)
                    look = QTextCharFormat()
                    look.setBackground(QColor(self.colors[kind]))
                    look.setForeground(QColor(self.colors[kind + "_ink"]))
                    mark.format = look
                    marks.append(mark)
                if marks or edit.extraSelections():
                    edit.setExtraSelections(marks)

    def _show_match(self):
        entry, field = self.matches[self.match][:2]
        self.entered(entry)
        self._show_card(self.cards[entry.id], field)

    def go_to_match(self, way):
        if self.find_timer.isActive():
            self.find()
        elif self.matches:
            self.match = (self.match + way) % len(self.matches)
            self._show_match()
            self._mark_matches()
            self._show_count()

    def replace_match(self):
        if self.find_timer.isActive():
            self.find()
        if not self.matches:
            return
        entry, field, start, end = self.matches[self.match]
        place = self._places(entry).index(field)
        text, new = read(entry.items, entry.notes, field), self.new_field.text()
        self.remember()
        self.change(entry, field, text[:start] + new + text[end:])
        self.cards[entry.id].reload()
        self.flush()
        # On to the match after the new words, also when those hold what was looked for.
        self.find(after=(self.entries.index(entry), place, start + len(new)))
        if self.matches:
            self._show_match()
        self._count()
        self.picture_timer.start()

    def replace_matches(self):
        if self.find_timer.isActive():
            self.find()
        if not self.matches:
            return
        words, new, exact = self.find_field.text(), self.new_field.text(), self.exact.isChecked()
        self.remember()
        done = 0
        for entry, field in dict.fromkeys((m[0], m[1]) for m in self.matches):
            text, times = replaced(read(entry.items, entry.notes, field), words, new, exact)
            self.change(entry, field, text)
            done += times
        for entry in self.entries:
            if entry.changed:
                self.cards[entry.id].reload()
        self.flush()
        self.find()
        self._count()
        set_caption(self.count, "setText", msg("{0} replaced", done))
        self.picture_timer.start()

    # ----- the typeface -----------------------------------------------------------------------------------
    @staticmethod
    def _face_of(item):
        """The typeface an object's words are in; None for one without words."""
        if item.get("from_master") or not ("font_family" in item or item.get("type", "text") == "text"):
            return None
        return item.get("font_family") or "Segoe UI"

    def _show_fonts(self, new=None):
        used = sorted({face for entry in self.entries for item in entry.items if (face := self._face_of(item))})
        before = self.old_font.currentText()
        self.old_font.blockSignals(True)
        self.old_font.clear()
        self.old_font.addItems(used)
        self.old_font.setCurrentIndex(max(0, self.old_font.findText(new or before)))
        self.old_font.blockSignals(False)
        self._font_ready()

    def _font_ready(self):
        old, new = self.old_font.currentText(), self.new_font.currentText()
        self.change_font.setEnabled(bool(old and new) and old != new)

    def replace_font(self):
        """One typeface for another, on every slide."""
        old, new = self.old_font.currentText(), self.new_font.currentText()
        if not old or not new or old == new:
            return
        self.remember()
        for entry in self.entries:
            for index, item in enumerate(entry.items):
                if self._face_of(item) != old:
                    continue
                item = entry.items[index] = {**item, "font_family": new}
                if item.get("countdown"):
                    from app.countdown import fit_box
                    fit_box(self.host.slide_canvas, item)
                elif item.get("type", "text") == "text":
                    self._fit_box(entry, (index, "text"))
                entry.changed = True
            if entry.changed:
                self.cards[entry.id].reload()
        self.flush()
        self._show_fonts(new)
        self.picture_timer.start()

    # ----- keys, size and colours ----------------------------------------------------------------------
    def keyPressEvent(self, event):
        control = event.modifiers() & Qt.KeyboardModifier.ControlModifier
        shift = event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        event.accept()             # nothing typed here reaches the slide under the view
        if event.key() == Qt.Key.Key_Escape:
            self.leave()
        elif control and (event.key() == Qt.Key.Key_Y or (event.key() == Qt.Key.Key_Z and shift)):
            self.redo()
        elif control and event.key() == Qt.Key.Key_Z:
            self.undo()
        elif control and event.key() == Qt.Key.Key_F:
            self.open(find=True)

    def event(self, event):
        if event.type() == QEvent.Type.ShortcutOverride and event.key() == Qt.Key.Key_Escape:
            event.accept()
            return True
        return super().event(event)

    def eventFilter(self, watched, event):
        if watched is self.host.designer_page or watched is self.host:
            if event.type() == QEvent.Type.Resize and self.active:
                QTimer.singleShot(0, self.cover)       # once the window has laid itself out
            return False
        if event.type() == QEvent.Type.FocusIn:
            self.split_button.setEnabled(False)
        if event.type() == QEvent.Type.ShortcutOverride and event.key() == Qt.Key.Key_Escape:
            event.accept()
            return True
        if event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if watched is self.new_field:
                    self.replace_match()
                else:
                    self.go_to_match(-1 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1)
                return True
            if event.key() == Qt.Key.Key_Escape:
                if self.find_field.text():
                    self.find_field.clear()
                else:
                    self.leave()
                return True
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()
        self.view_timer.start()

    def _arrange(self):
        """A narrow window: smaller pictures, and the panel goes on top."""
        narrow = self.width() < 880
        if narrow != self.narrow or self.side.property("narrow") is None:
            self.narrow = narrow
            way = QBoxLayout.Direction
            self.body.setDirection(way.BottomToTop if narrow else way.LeftToRight)
            for line in (*self.finder, *self.changer):
                line.setDirection(way.LeftToRight if narrow else way.TopToBottom)
                line.setStretch(0, 1 if narrow else 0)
            for widget in self.wide_only:
                widget.setVisible(not narrow)
            self.side_box.setContentsMargins(28 if narrow else 20, 12 if narrow else 22, 20, 12 if narrow else 22)
            self.side_box.setSpacing(8 if narrow else 14)
            self.side.setMinimumWidth(0 if narrow else self.SIDE)
            self.side.setMaximumWidth(16777215 if narrow else self.SIDE)
            self.side.setProperty("narrow", narrow)
            self.side.style().polish(self.side)
            for card in self.cards.values():
                card.set_narrow(narrow)
        self.facts.setVisible(self.width() >= 560)

    def cover(self):
        """Over the editor, as far as it shows: in a small window the editor is wider than the window."""
        page, host = self.host.designer_page, self.host
        shown = host.width() - page.mapTo(host, QPoint(0, 0)).x()
        self.setGeometry(0, 0, max(300, min(page.width(), shown)), page.height())

    def restyle(self):
        self.colors = view_colors(getattr(self.host, "_theme_is_light", False))
        style = view_style(self.colors)
        if style != self.styleSheet():         # setting it again goes over every card
            self.setStyleSheet(style)
        for button, kind in ((self.back, "chevron-left"), (self.forward, "chevron-right")):
            button.setIcon(QIcon(ui_icon_pixmap(kind, self.colors["ink"], 16, self.devicePixelRatioF())))
        icon = QIcon()
        from app.widgets.slide_menu import menu_icon
        for mode, colour in ((QIcon.Mode.Normal, "ink"), (QIcon.Mode.Disabled, "faint")):
            icon.addPixmap(menu_icon("split", self.colors[colour]).pixmap(36, 36), mode)
        self.split_button.setIcon(icon)
        self.split_button.setIconSize(QSize(18, 18))
        for button, forward in ((self.undo_button, False), (self.redo_button, True)):
            icon = QIcon()
            icon.addPixmap(self.host.history_icon(self.colors["ink"], forward).pixmap(48, 48), QIcon.Mode.Normal)
            icon.addPixmap(self.host.history_icon(self.colors["faint"], forward).pixmap(48, 48), QIcon.Mode.Disabled)
            button.setIcon(icon)
            button.setIconSize(QSize(18, 18))
        self._mark_matches()
