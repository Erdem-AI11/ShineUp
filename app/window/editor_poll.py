"""Live polls in the editor: the Poll button, the question and choices dialog, the panel button."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QToolButton,
                               QVBoxLayout)

from app.core import msg
from app.poll_items import LETTERS, MAX_OPTIONS, new_poll


def edit_poll(parent, item):
    """Asks for the question, the choices and (for a quiz) the right answer.
    Returns {"question", "options", "correct"} or None when cancelled."""
    from app.import_dialogs import _Card

    dialog = _Card(parent, 460)
    c = dialog.colors
    dialog.setStyleSheet(dialog.styleSheet() + f"""
        QComboBox, QLineEdit {{ background: {c['card']}; color: {c['ink']}; border: 1px solid {c['line']};
            border-radius: 3px; padding: 0 8px; min-height: 30px; max-height: 30px; font-size: 10pt; }}
        QComboBox:focus, QLineEdit:focus {{ border-color: {c['accent_hi']}; }}
        QComboBox QAbstractItemView {{ background: {c['back']}; color: {c['ink']}; border: 1px solid {c['line']};
            selection-background-color: {c['pick']}; selection-color: {c['ink']}; outline: 0; }}
        QLabel#pollLetter {{ color: {c['muted']}; font-weight: 600; min-width: 18px; }}
        QToolButton#pollRemove {{ background: transparent; border: none; color: {c['muted']}; font-size: 12pt; padding: 0 4px; }}
        QToolButton#pollRemove:hover {{ color: #d9534f; }}
        QCheckBox {{ color: {c['ink']}; }}
        QLabel#pollError {{ color: #d9534f; font-size: 9pt; }}
    """)
    layout = dialog.body_layout((24, 20, 24, 18))
    title = QLabel(str(msg("Live poll")))
    title.setObjectName("cardTitle")
    layout.addWidget(title)
    layout.addSpacing(4)
    note = QLabel(str(msg("During the show a QR code appears: phones open it and vote, and the bars fill in live.")))
    note.setObjectName("cardMuted")
    note.setWordWrap(True)
    layout.addWidget(note)
    layout.addSpacing(14)

    question = QLineEdit(str(item.get("question") or ""))
    question.setPlaceholderText(str(msg("Your question")))
    question.setMaxLength(300)
    layout.addWidget(question)
    layout.addSpacing(10)

    rows_holder = QHBoxLayout()
    rows_layout = QVBoxLayout()
    rows_layout.setSpacing(6)
    rows_holder.addLayout(rows_layout)
    layout.addLayout(rows_holder)
    fields = []

    add = QPushButton("+ " + str(msg("Add a choice")))
    add.setObjectName("cardSecondary")
    add.setCursor(Qt.CursorShape.PointingHandCursor)
    layout.addSpacing(6)
    layout.addWidget(add, 0, Qt.AlignmentFlag.AlignLeft)
    layout.addSpacing(12)

    quiz = QCheckBox(str(msg("Quiz: show the right answer when voting closes")))
    layout.addWidget(quiz)
    answer = QComboBox()
    layout.addWidget(answer)
    error = QLabel("")
    error.setObjectName("pollError")
    error.hide()
    layout.addSpacing(4)
    layout.addWidget(error)
    layout.addSpacing(14)

    buttons = QHBoxLayout()
    buttons.addStretch()
    cancel = QPushButton(str(msg("Cancel")))
    cancel.setObjectName("cardSecondary")
    done = QPushButton(str(msg("OK")))
    done.setObjectName("cardPrimary")
    done.setDefault(True)
    for button in (cancel, done):
        button.setCursor(Qt.CursorShape.PointingHandCursor)
    buttons.addWidget(cancel)
    buttons.addSpacing(8)
    buttons.addWidget(done)
    layout.addLayout(buttons)

    def fit():
        if dialog.isVisible():
            dialog.layout().invalidate()
            dialog.layout().activate()
            dialog.setFixedHeight(dialog.layout().totalHeightForWidth(dialog.width()))

    def refresh_answers():
        chosen = answer.currentIndex()
        answer.blockSignals(True)
        answer.clear()
        for i, (_, edit, _) in enumerate(fields):
            text = edit.text().strip()
            answer.addItem(f"{LETTERS[i]}  {text}" if text else LETTERS[i])
        answer.setCurrentIndex(min(max(0, chosen), answer.count() - 1))
        answer.blockSignals(False)
        add.setEnabled(len(fields) < MAX_OPTIONS)
        for _, _, remove in fields:
            remove.setEnabled(len(fields) > 2)

    def relabel():
        for i, (row, _, _) in enumerate(fields):
            row.itemAt(0).widget().setText(LETTERS[i])

    def add_row(text=""):
        if len(fields) >= MAX_OPTIONS:
            return
        row = QHBoxLayout()
        row.setSpacing(8)
        letter = QLabel(LETTERS[len(fields)])
        letter.setObjectName("pollLetter")
        edit = QLineEdit(text)
        edit.setMaxLength(120)
        edit.setPlaceholderText(str(msg("Choice {0}", LETTERS[len(fields)])))
        remove = QToolButton()
        remove.setText("✕")
        remove.setObjectName("pollRemove")
        remove.setToolTip(str(msg("Remove this choice")))
        remove.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(letter)
        row.addWidget(edit, 1)
        row.addWidget(remove)
        rows_layout.addLayout(row)
        entry = (row, edit, remove)
        fields.append(entry)
        edit.textChanged.connect(lambda _: refresh_answers())

        def drop():
            if len(fields) <= 2:
                return
            fields.remove(entry)
            for i in reversed(range(row.count())):
                row.itemAt(i).widget().deleteLater()
            rows_layout.removeItem(row)
            relabel()
            refresh_answers()
            fit()
        remove.clicked.connect(drop)
        refresh_answers()
        fit()
        return edit

    for text in list(item.get("options") or ["", ""])[:MAX_OPTIONS]:
        add_row(str(text))
    while len(fields) < 2:
        add_row()
    add.clicked.connect(lambda: (edit := add_row()) and edit.setFocus())
    correct = item.get("correct")
    quiz.setChecked(isinstance(correct, int))
    if isinstance(correct, int):
        answer.setCurrentIndex(min(correct, answer.count() - 1))
    answer.setVisible(quiz.isChecked())
    quiz.toggled.connect(lambda on: (answer.setVisible(on), fit()))

    result = {}

    def accept():
        options = [edit.text().strip() for _, edit, _ in fields]
        if not question.text().strip():
            error.setText(str(msg("Type the question")))
            error.show()
            question.setFocus()
            fit()
            return
        if sum(1 for o in options if o) < 2:
            error.setText(str(msg("Type at least two choices")))
            error.show()
            fit()
            return
        result.update(question=question.text().strip(), options=options,
                      correct=answer.currentIndex() if quiz.isChecked() else None)
        dialog.accept()
    done.clicked.connect(accept)
    cancel.clicked.connect(dialog.reject)
    question.setFocus()
    dialog.exec()
    return result or None


class EditorPollMixin:
    def add_canvas_poll(self):
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        w = min(canvas.slide_w * .86, 820)
        h = min(canvas.slide_h * .8, w * .5)
        item = new_poll((canvas.slide_w - w) / 2, (canvas.slide_h - h) / 2, w, h)
        values = edit_poll(self, item)
        if values is None:
            return
        item.update(values)
        canvas.push_history()
        canvas.items.append(item)
        canvas.draw_tool = None
        canvas.set_selection([len(canvas.items) - 1])
        canvas.previewChanged.emit()
        self.refresh_layer_list()

    def edit_canvas_poll(self, index=None):
        canvas = self.slide_canvas
        index = canvas.selected if index is None else index
        if not 0 <= index < len(canvas.items) or canvas.items[index].get("type") != "poll":
            return
        if canvas.layer_locked(index):
            return
        values = edit_poll(self, canvas.items[index])
        if values is None:
            return
        canvas.push_history()
        canvas.items[index] = {**canvas.items[index], **values}
        canvas.update()
        canvas.previewChanged.emit()
        canvas.selectionChanged.emit(canvas.selected)
        self.refresh_layer_list()
