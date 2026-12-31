"""Choosing a slide's size: the usual shapes and one of one's own."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from app.widgets.choice_box import NumberBox
from app.core import msg, presentation_menu
from app.slide_size import CHOICES, LONGEST, size_value, slide_size
from app.widgets.tool_parts import ToolWindow


def size_name(size):
    """What the size is called: "Standard (4:3)", or its two sides."""
    here = slide_size({"size": size})
    for name, value in CHOICES:
        if slide_size({"size": value}) == here:
            return str(msg(name))
    return f"{here[0]} × {here[1]}"


def size_menu(owner, size, choose):
    """The menu of sizes; `choose(size)` is called with the one taken."""
    menu, here, known = presentation_menu(owner), slide_size({"size": size}), False
    menu.aboutToHide.connect(menu.deleteLater)
    for name, value in CHOICES:
        action = menu.addAction(str(msg(name)))
        action.setCheckable(True)
        action.setChecked(slide_size({"size": value}) == here)
        known = known or action.isChecked()
        action.triggered.connect(lambda _=False, value=value: choose(value))
    own = menu.addAction(str(msg("Custom size…")))
    own.setCheckable(True)
    own.setChecked(not known)

    def ask():
        picked = ask_size(owner, here)
        if picked is not None:
            choose(picked[0])
    own.triggered.connect(lambda _=False: ask())
    return menu


class SizeDialog(ToolWindow):
    def __init__(self, parent, sides):
        super().__init__(parent, "Custom size")
        column = self.body
        row = QHBoxLayout()
        row.setSpacing(12)
        self.sides = []
        for name, value in zip(("Width", "Height"), sides):
            part = QVBoxLayout()
            part.setSpacing(5)
            label, field = QLabel(str(msg(name))), NumberBox()
            field.setRange(1, 9999)
            field.setValue(value)
            field.setFixedWidth(130)
            field.setAccessibleName(str(msg(name)))
            field.valueChanged.connect(self.check)
            part.addWidget(label)
            part.addWidget(field)
            row.addLayout(part)
            self.sides.append(field)
        column.addLayout(row)
        self.note = QLabel(str(msg("One side can be at most {0} times the other.", LONGEST)))
        self.note.setWordWrap(True)
        column.addWidget(self.note)
        keys = QHBoxLayout()
        keys.setSpacing(10)
        keys.addStretch()
        cancel, self.done_key = QPushButton(str(msg("Cancel"))), QPushButton(str(msg("OK")))
        for key, call in ((cancel, self.reject), (self.done_key, self.accept)):
            key.setCursor(Qt.CursorShape.PointingHandCursor)
            key.clicked.connect(call)
            keys.addWidget(key)
        cancel.setAutoDefault(False)
        self.done_key.setObjectName("primary")
        self.done_key.setDefault(True)
        column.addLayout(keys)
        self.sides[0].selectAll()
        self.check()

    def check(self):
        wide, tall = (field.value() for field in self.sides)
        fits = max(wide, tall) <= LONGEST * min(wide, tall)
        self.done_key.setEnabled(fits)
        self.note.setVisible(not fits)


def ask_size(parent, sides):
    """(size,) as a page carries it, or None when nothing was chosen."""
    dialog = SizeDialog(parent, sides)
    try:
        return (size_value(*(field.value() for field in dialog.sides)),) if dialog.exec() else None
    finally:
        dialog.deleteLater()
