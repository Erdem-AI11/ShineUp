"""The Comments page of the panel on the right: writing one, the slide's comments with their answers, and what is
left to look at on other slides."""
import html
import re

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from app.comments import LONGEST, initials, tags, threads
from app.core import localized_widget, msg, set_caption
from app.design import CORNER, SCROLL, face, tokens

DISCS = ("#c2410c", "#1d6fb8", "#2e7d4f", "#7a4fb5", "#b0406f", "#8a6410")


class Disc(QWidget):
    """Whose comment: initials on a colour that stays the same for the name."""

    def __init__(self, name, side=26):
        super().__init__()
        self.name, self.side = name, side
        self.setFixedSize(side, side)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(DISCS[sum(self.name.encode("utf-8")) % len(DISCS)]))
        p.drawEllipse(self.rect())
        p.setPen(QColor("#ffffff"))
        p.setFont(face(10, True))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, initials(self.name))
        p.end()


class Sign(QPushButton):
    """A small key with a drawn sign: tick, pencil or bin."""

    def __init__(self, kind, words, call):
        super().__init__()
        self.kind = kind
        self.setObjectName("commentSign")
        self.setFixedSize(26, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(self, "setToolTip", msg(words))
        set_caption(self, "setAccessibleName", msg(words))
        self.clicked.connect(lambda _=False: call())

    def paintEvent(self, event):
        super().paintEvent(event)
        c, p = tokens(self), QPainter(self)
        ink = c["ink"] if self.underMouse() or self.hasFocus() else c["muted"]
        if self.kind == "tick":
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(ink), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawEllipse(QRectF(5.5, 5.5, 15, 15))
            p.drawPolyline([QPointF(9.5, 13.2), QPointF(12, 15.6), QPointF(16.6, 10.6)])
        else:
            from app.widgets.slide_menu import menu_icon
            menu_icon(self.kind, ink, 18).paint(p, self.rect().adjusted(4, 4, -4, -4))
        p.end()


class Writing(QPlainTextEdit):
    """A field that grows with its text. Enter sends, Shift+Enter starts a line, Esc gives up."""
    sent = Signal(str)
    left = Signal()
    names = None                            # the list that offers people after an "@"

    def __init__(self, hint, text="", names=None):
        super().__init__()
        self.names = names
        self.cursorPositionChanged.connect(self.offer)
        self.textChanged.connect(self.offer)
        self.setObjectName("commentField")
        set_caption(self, "setPlaceholderText", msg(hint))
        set_caption(self, "setAccessibleName", msg(hint))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTabChangesFocus(True)
        self.document().setDocumentMargin(0)
        self.setPlainText(text)
        self.textChanged.connect(self.grow)
        self.grow()

    def grow(self):
        if len(self.toPlainText()) > LONGEST:
            self.setPlainText(self.toPlainText()[:LONGEST])
            self.moveCursor(self.textCursor().MoveOperation.End)
        lines = max(1, min(8, round(self.document().size().height())))
        self.setFixedHeight(round(lines * self.fontMetrics().lineSpacing()) + 18)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.grow()

    def begun(self):
        """What is written of a name after the "@" before the cursor; None when there is none."""
        cursor = self.textCursor()
        found = None if cursor.hasSelection() else re.search(r"(?<![\w.@])@([^\s@]{0,40})$", cursor.block().text()[:cursor.positionInBlock()])
        return found.group(1) if found else None

    def offer(self):
        if self.names is not None:
            begun = self.begun() if self.hasFocus() else None
            self.names.close_for(self) if begun is None else self.names.offer(self, begun)

    def put_name(self, name):
        cursor, begun = self.textCursor(), self.begun()
        if begun is not None:
            cursor.movePosition(cursor.MoveOperation.Left, cursor.MoveMode.KeepAnchor, len(begun.encode("utf-16-le")) // 2)
            cursor.insertText(name + " ")
            self.setTextCursor(cursor)
        self.names.close_for(self)
        self.setFocus()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if self.names is not None:
            self.names.close_for(self)

    def keyPressEvent(self, event):
        if self.names is not None and self.names.field is self:
            if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                self.names.step(1 if event.key() == Qt.Key.Key_Down else -1)
                return
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Tab):
                self.put_name(self.names.currentItem().text())
                return
            if event.key() == Qt.Key.Key_Escape:
                self.names.close_for(self)
                return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            if self.toPlainText().strip():
                self.sent.emit(self.toPlainText())
            return
        if event.key() == Qt.Key.Key_Escape:
            self.left.emit()
            return
        super().keyPressEvent(event)


class Names(QListWidget):
    """The people to choose from while a name is written after an "@"."""
    ROW, MOST = 28, 6

    def __init__(self, panel):
        super().__init__(panel)
        self.panel, self.field = panel, None
        self.setObjectName("commentNames")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.itemPressed.connect(lambda item: self.field and self.field.put_name(item.text()))
        self.hide()

    def offer(self, field, begun):
        begun = begun.casefold()
        found = [name for name in self.panel.people if name.casefold() != self.panel.me.casefold()
                 and any(name.casefold()[at:].startswith(begun) for at in (0, *(m.end() for m in re.finditer(r"\s", name))))]
        if not found or [name.casefold() for name in found] == [begun]:
            return self.close_for(field)
        self.field = field
        self.clear()
        for name in found[:self.MOST]:
            item = QListWidgetItem(name, self)
            item.setSizeHint(QSize(10, self.ROW))
        self.setCurrentRow(0)
        height = self.count() * self.ROW + 10
        top = field.mapTo(self.panel, QPoint(0, 0))
        below = top.y() + field.height() + 4
        self.setGeometry(top.x(), below if below + height <= self.panel.height() else max(0, top.y() - height - 4), field.width(), height)
        self.show()
        self.raise_()

    def step(self, by):
        self.setCurrentRow((self.currentRow() + by) % self.count())

    def close_for(self, field):
        if self.field is field:
            self.field = None
            self.hide()


def words(text, name="commentText", names=(), ink=""):
    label = QLabel()
    label.setObjectName(name)
    label.setWordWrap(True)
    # A long word without a space (a web address) must not widen the panel.
    found = tags(text, names) if ink else []
    if found:
        label.setTextFormat(Qt.TextFormat.RichText)
        parts, at = [], 0
        for start, end, _name in found:
            parts += [_marked(text[at:start]), f'<span style="color:{ink};font-weight:600">{_marked(text[start:end])}</span>']
            at = end
        label.setText('<div style="white-space:pre-wrap">' + "".join(parts) + _marked(text[at:]) + "</div>")
    else:
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setText("\u200b".join(_split(text)))
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
    return label


def _marked(text):
    return html.escape("\u200b".join(_split(text))).replace("\n", "<br>")


def _split(text):
    run, piece = 0, ""
    for letter in text:
        run = 0 if letter.isspace() else run + 1
        piece += letter
        if run == 18:
            yield piece
            run, piece = 0, ""
    yield piece


class Card(QFrame):
    """One comment with its answers. The chosen one has the field to answer in; one that is settled is cut short."""

    def __init__(self, panel, root, answers, chosen):
        super().__init__()
        self.panel, self.number, self.times = panel, root["id"], []
        self.setObjectName("commentCard")
        self.setProperty("chosen", chosen)
        self.setCursor(Qt.CursorShape.ArrowCursor if chosen else Qt.CursorShape.PointingHandCursor)
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(10, 9, 6, 10)
        self.column.setSpacing(8)
        done = bool(root.get("done"))
        self.reply = None
        self.put(root, root, chosen)
        if done and not chosen:
            return
        for answer in answers:
            self.put(answer, root, chosen)
        if chosen and done:
            again = localized_widget(QPushButton, msg("Open again"))
            again.setObjectName("commentPlain")
            again.clicked.connect(lambda _=False: panel.settled.emit(self.number, False))
            self.column.addWidget(again, 0, Qt.AlignmentFlag.AlignLeft)
        elif chosen:
            self.reply = Writing("Reply", panel.drafts.get(self.number, ""), panel.names)
            self.reply.textChanged.connect(lambda: panel.drafts.__setitem__(self.number, self.reply.toPlainText()))
            self.reply.sent.connect(self.answer)
            self.reply.left.connect(lambda: panel.choose(None))
            self.column.addWidget(self.reply)

    def put(self, entry, root, chosen):
        name, done = entry.get("author") or "?", bool(root.get("done"))
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(Disc(name))
        who = QVBoxLayout()
        who.setSpacing(0)
        label = QLabel(name)
        label.setObjectName("commentName")
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        label.setToolTip(name if len(name) > 18 else "")
        stamp = QLabel()
        stamp.setObjectName("commentTime")
        self.times.append((stamp, entry.get("at") or 0, done and entry is root))
        who.addWidget(label)
        who.addWidget(stamp)
        head.addLayout(who, 1)
        if chosen and self.panel.edited != entry["id"]:
            keys = []
            if entry is root and not done:
                keys.append(Sign("tick", "Resolve", lambda: self.panel.settled.emit(entry["id"], True)))
            if not done and entry.get("author") == self.panel.me:
                keys.append(Sign("edit", "Edit", lambda: self.panel.edit(entry["id"])))
            keys.append(Sign("delete", "Delete", lambda: self.panel.deleted.emit(entry["id"])))
            for key in keys:
                head.addWidget(key, 0, Qt.AlignmentFlag.AlignTop)
            head.setSpacing(2)
            head.insertSpacing(1, 6)
        self.column.addLayout(head)
        if self.panel.edited == entry["id"]:
            field = self.panel.editing = Writing("Edit", self.panel.edit_text if self.panel.edit_text is not None else entry.get("text", ""), self.panel.names)
            field.textChanged.connect(lambda: setattr(self.panel, "edit_text", field.toPlainText()))
            field.sent.connect(lambda text: self.panel.finish_edit(entry["id"], text))
            field.left.connect(lambda: self.panel.edit(None))
            self.column.addWidget(field)
        elif not done or chosen:
            self.column.addWidget(words(entry.get("text", ""), names=self.panel.people, ink=tokens(self.panel)["accent"]))
        else:
            line = " ".join(entry.get("text", "").split())
            self.column.addWidget(words(line if len(line) <= 34 else line[:33].rstrip() + "…", "commentTime"))

    def answer(self, text):
        self.panel.drafts.pop(self.number, None)
        self.panel.answered.emit(self.number, text)

    def tell_time(self):
        from app.widgets.notifications import when_text
        for label, at, done in self.times:
            label.setText(str(msg("Resolved")) if done else when_text(at) if at else "")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.panel.picked.emit(self.number)


class CommentPanel(QWidget):
    written = Signal(str)                   # a new comment
    answered = Signal(str, str)
    changed = Signal(str, str)
    settled = Signal(str, bool)
    deleted = Signal(str)
    picked = Signal(object)                 # the comment that is chosen now, or None
    restored = Signal()
    onward = Signal()                       # to the next slide with something open
    named = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("commentPanel")
        self.me, self.chosen, self.edited, self.editing, self.edit_text = "", None, None, None, None
        self.drafts, self.cards, self.shown, self.people = {}, [], None, []
        self.names = Names(self)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 10, 0, 0)
        column.setSpacing(8)
        self.target = QLabel()
        self.target.setObjectName("commentTime")
        column.addWidget(self.target)
        self.field = Writing("Write a comment", names=self.names)
        self.field.sent.connect(self.write)
        self.field.left.connect(self.field.clear)
        self.field.textChanged.connect(self.typing)
        column.addWidget(self.field)
        self.foot = QWidget()
        row = QHBoxLayout(self.foot)
        row.setContentsMargins(0, 0, 0, 0)
        self.name = QLineEdit()
        self.name.setObjectName("commentWho")
        self.name.setMaxLength(60)
        set_caption(self.name, "setToolTip", msg("Your name"))
        set_caption(self.name, "setAccessibleName", msg("Your name"))
        self.name.editingFinished.connect(lambda: self.named.emit(self.name.text().strip()))
        send = localized_widget(QPushButton, msg("Send"))
        send.setObjectName("commentSend")
        send.setCursor(Qt.CursorShape.PointingHandCursor)
        send.clicked.connect(lambda _=False: self.write(self.field.toPlainText()))
        row.addWidget(self.name, 1)
        row.addWidget(send)
        self.foot.hide()
        column.addWidget(self.foot)
        self.gone = QWidget()
        row = QHBoxLayout(self.gone)
        row.setContentsMargins(0, 0, 0, 0)
        label = localized_widget(QLabel, msg("Comment deleted"))
        label.setObjectName("commentTime")
        back = localized_widget(QPushButton, msg("Undo"))
        back.setObjectName("commentPlain")
        back.clicked.connect(lambda _=False: self.restored.emit())
        row.addWidget(label, 1)
        row.addWidget(back)
        self.gone.hide()
        column.addWidget(self.gone)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("commentScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        column.addWidget(self.scroll, 1)
        self.more = QPushButton()
        self.more.setObjectName("commentPlain")
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more.clicked.connect(lambda _=False: self.onward.emit())
        self.more.hide()
        column.addWidget(self.more)
        self.clock = QTimer(self)
        self.clock.setInterval(30000)
        self.clock.timeout.connect(self.tell_time)

    # ----- writing -----------------------------------------------------------------------------------
    def typing(self):
        self.foot.setVisible(bool(self.field.toPlainText().strip()))

    def write(self, text):
        if self.name.text().strip() != self.me:
            self.named.emit(self.name.text().strip())
        self.field.clear()
        self.written.emit(text)

    def edit(self, number):
        self.edited, self.edit_text = number, None
        self.rebuild()
        if self.editing is not None:
            self.editing.setFocus()
            self.editing.moveCursor(self.editing.textCursor().MoveOperation.End)

    def finish_edit(self, number, text):
        self.edited = self.edit_text = None
        self.changed.emit(number, text)

    def choose(self, number):
        self.picked.emit(number)

    # ----- showing -----------------------------------------------------------------------------------
    def put(self, page, chosen, me, about_item, others, undo, fixed_name, people=()):
        """`page`: the slide's comments; `others`: how many are open on the other slides."""
        found = threads(page)
        ids = {root["id"] for root, _ in found}
        self.chosen, self.me = chosen if chosen in ids else None, me
        if self.edited not in {one["id"] for root, answers in found for one in (root, *answers)}:
            self.edited = self.edit_text = None
        self.target.setText(str(msg("On the selected object") if about_item else msg("On this slide")))
        if not self.name.hasFocus():
            self.name.setText(me)
        self.name.setReadOnly(fixed_name)
        self.gone.setVisible(undo)
        self.more.setVisible(others > 0)
        self.more.setText(str(msg("On other slides: {0}", others)))
        self.people = list(people)
        state = found, self.chosen, me, self.people
        if state != self.shown:
            self.shown = state
            self.rebuild()

    def rebuild(self):
        found, chosen, _me, _people = self.shown or ([], None, "", [])
        focused = next((card.number for card in self.cards if card.reply is not None and card.reply.hasFocus()), None)
        editing = self.editing is not None and self.editing.hasFocus()
        place = self.scroll.verticalScrollBar().value()
        self.editing = None
        self.names.field = None                     # the field it stood under may go
        self.names.hide()
        body = QWidget()
        body.setObjectName("commentBody")
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        self.cards = [Card(self, root, answers, root["id"] == chosen) for root, answers in found]
        for card in self.cards:
            column.addWidget(card)
        column.addStretch(1)
        old = self.scroll.takeWidget()
        self.scroll.setWidget(body)
        if old is not None:
            old.hide()
            old.deleteLater()                       # it may be the one whose click is being answered
        self.tell_time()
        self.restyle()
        self.scroll.verticalScrollBar().setValue(place)
        for card in self.cards:
            if card.number == focused and card.reply is not None:
                card.reply.setFocus()
                card.reply.moveCursor(card.reply.textCursor().MoveOperation.End)
        if editing and self.editing is not None:
            self.editing.setFocus()

    def show_chosen(self, focus):
        card = next((card for card in self.cards if card.number == self.chosen), None)
        if card is None:
            return
        self.scroll.widget().layout().activate()
        QTimer.singleShot(0, card, lambda: self.scroll.ensureWidgetVisible(card, 0, 12))
        if focus and card.reply is not None:
            card.reply.setFocus()

    def tell_time(self):
        for card in self.cards:
            card.tell_time()

    def showEvent(self, event):
        super().showEvent(event)
        self.tell_time()
        self.clock.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.clock.stop()

    def restyle(self):
        c = tokens(self)
        for button in self.findChildren(QPushButton):
            button.setStyleSheet("")                # the editor gives every button on its page a style of its own
        self.setStyleSheet(f"""
            QWidget {{background:transparent;}}
            QWidget#commentPanel,QWidget#commentBody,QScrollArea#commentScroll {{border:0;}}
            QLabel {{background:transparent;border:0;color:{c['ink']};}}
            QLabel#commentName {{font-size:13px;font-weight:600;}}
            QLabel#commentTime {{font-size:12px;color:{c['muted']};}}
            QLabel#commentText {{font-size:13px;}}
            QFrame#commentCard {{background:{c['field']};border:1px solid {c['field']};border-radius:{CORNER}px;}}
            QFrame#commentCard:hover {{background:{c['field_over']};border-color:{c['field_over']};}}
            QFrame#commentCard[chosen="true"] {{background:{c['page']};border-color:{c['accent']};}}
            QPlainTextEdit#commentField {{background:{c['page'] if c['light'] else c['field']};color:{c['ink']};border:1px solid {c['rule']};
                border-radius:{CORNER}px;padding:7px 8px;font-size:13px;selection-background-color:{c['accent']};selection-color:#ffffff;}}
            QPlainTextEdit#commentField:focus {{border-color:{c['accent']};}}
            QListWidget#commentNames {{background:{c['page']};color:{c['ink']};border:1px solid {c['rule']};border-radius:{CORNER}px;
                padding:4px;font-size:13px;outline:0;}}
            QListWidget#commentNames::item {{border:0;border-radius:{CORNER}px;padding:0 8px;color:{c['ink']};}}
            QListWidget#commentNames::item:selected {{background:{c['field_over']};color:{c['ink']};}}
            QLineEdit#commentWho {{background:transparent;color:{c['muted']};border:0;padding:0;font-size:12px;}}
            QLineEdit#commentWho:focus {{color:{c['ink']};}}
            QPushButton#commentSend {{background:{c['accent']};color:#ffffff;border:0;border-radius:{CORNER}px;padding:0 14px;
                min-height:28px;max-height:28px;font-size:13px;font-weight:600;}}
            QPushButton#commentSend:hover {{background:{c['accent_over']};}}
            QPushButton#commentPlain {{background:{c['field']};color:{c['ink']};border:0;border-radius:{CORNER}px;padding:0 12px;
                min-height:28px;max-height:28px;font-size:13px;font-weight:400;}}
            QPushButton#commentPlain:hover {{background:{c['field_over']};}}
            QPushButton#commentSign {{background:transparent;border:0;border-radius:{CORNER}px;padding:0;}}
            QPushButton#commentSign:hover {{background:{c['field_over']};}}
            {SCROLL}""")
        for field in self.findChildren(Writing):
            field.grow()
