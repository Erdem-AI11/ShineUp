"""A code box's settings in the panel on the right."""
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget
from PySide6.QtCore import Signal

from app.widgets.choice_box import ChoiceBox
from app.code_colours import LANGUAGES
from app.code_items import SIZE, SMALLEST
from app.core import localized_widget, msg, set_caption
from app.widgets.common import ToggleSwitch
from app.widgets.countdown_panel import TwoWay, _Track
from app.widgets.inspector_controls import SliderField


class CodePanel(QWidget):
    """`changed` carries only what was changed."""
    changed = Signal(dict)
    LOOKS = ("dark", "light")

    def __init__(self):
        super().__init__()
        self.filling = False
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 6, 0, 6)
        column.setSpacing(0)
        self._heading(column, "Code language")
        self.language = ChoiceBox()
        self.language.setFixedHeight(34)
        for key, name in LANGUAGES.items():
            self.language.addItem(msg(name) if key == "text" else name, key)
        set_caption(self.language, "setAccessibleName", msg("Code language"))
        self.language.currentIndexChanged.connect(lambda _: self._tell(lang=self.language.currentData()))
        column.addWidget(self.language)
        column.addSpacing(14)
        track = _Track()
        pair = QHBoxLayout(track)
        pair.setContentsMargins(2, 2, 2, 2)
        pair.setSpacing(2)
        self.looks = QButtonGroup(self)
        self.looks.setExclusive(True)
        for number, name in enumerate(("Dark", "Light")):
            word = TwoWay(msg(name))
            self.looks.addButton(word, number)
            pair.addWidget(word)
        self.looks.idClicked.connect(lambda number: self._tell(look=self.LOOKS[number]))
        column.addWidget(track)
        column.addSpacing(14)
        self.size = SliderField("Size", SMALLEST, 60, " px")
        self.size.valueChanged.connect(lambda value: self._tell(font=value))
        column.addWidget(self.size)
        column.addSpacing(10)
        line = QHBoxLayout()
        line.setContentsMargins(0, 4, 0, 4)
        label = localized_widget(QLabel, msg("Line numbers"))
        label.setWordWrap(True)
        self.numbers = ToggleSwitch(msg("Line numbers"))
        self.numbers.toggled.connect(lambda on: self._tell(numbers=bool(on)))
        line.addWidget(label, 1)
        line.addWidget(self.numbers)
        column.addLayout(line)
        column.addSpacing(10)
        self._heading(column, "Lines to highlight, one part per click")
        self.focus = QLineEdit()
        self.focus.setFixedHeight(32)
        self.focus.setMaxLength(400)
        self.focus.setPlaceholderText("1-3, 5")
        set_caption(self.focus, "setAccessibleName", msg("Lines to highlight, one part per click"))
        self.focus.textEdited.connect(lambda text: self._tell(focus=text))
        column.addWidget(self.focus)

    def _heading(self, column, text):
        heading = localized_widget(QLabel, msg(text))
        heading.setObjectName("sectionTitle")
        heading.setWordWrap(True)
        column.addWidget(heading)
        column.addSpacing(5)

    def _tell(self, **changes):
        if not self.filling:
            self.changed.emit(changes)

    def show_item(self, item):
        self.filling = True
        self.language.setCurrentIndex(max(0, self.language.findData(item.get("lang", "text"))))
        self.looks.button(int(item.get("look") == "light")).setChecked(True)
        self.size.setValue(item.get("font", SIZE))
        self.numbers.setChecked(bool(item.get("numbers", True)))
        if self.focus.text() != item.get("focus", ""):
            self.focus.setText(item.get("focus", ""))
        self.setEnabled(not item.get("locked"))
        self.filling = False

    def restyle(self, light):
        ink, field, edge = ("#111214", "#ffffff", "#c9cdd3") if light else ("#eceef0", "#1d1f22", "#3c4046")
        self.focus.setStyleSheet(f"QLineEdit {{background:{field};color:{ink};border:1px solid {edge};border-radius:3px;padding:0 8px;}}"
                                 f"QLineEdit:focus {{border-color:{'#ea3d14' if light else '#ff5a2e'};}}")
