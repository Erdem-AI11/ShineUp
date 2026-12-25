"""A 3D model's own settings in the panel on the right: from which side it is seen, how close, and whether it
turns by itself in the show."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.core import localized_widget, msg
from app.models import VIEWS
from app.widgets.common import ToggleSwitch
from app.widgets.inspector_controls import SliderField


class ModelPanel(QWidget):
    changed = Signal(dict)

    def __init__(self, view_button):
        super().__init__()
        self.setObjectName("contextField")
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        self.view = view_button
        self.view.clicked.connect(self.choose_view)
        column.addWidget(self.view)
        self.zoom = SliderField("Zoom", 40, 300, "%")
        self.zoom.valueChanged.connect(lambda value: self.changed.emit({"zoom": value}))
        column.addWidget(self.zoom)
        row = QHBoxLayout()
        words = localized_widget(QLabel, msg("Turns in the show"))
        words.setObjectName("sectionTitle")
        words.setWordWrap(True)
        self.spin = ToggleSwitch(msg("Turns in the show"))
        self.spin.toggled.connect(lambda on: self.changed.emit({"spin": bool(on)}))
        row.addWidget(words, 1)
        row.addWidget(self.spin)
        column.addLayout(row)

    def choose_view(self):
        from app.widgets.slide_menu import styled_menu
        menu = styled_menu(self)
        for name, yaw, pitch in VIEWS:
            menu.addAction(msg(name), lambda y=yaw, p=pitch: self.changed.emit({"yaw": y, "pitch": p}))
        menu.exec(self.view.mapToGlobal(self.view.rect().bottomLeft()))
        menu.deleteLater()

    def show_item(self, item):
        about = item["model"]
        for control, value in ((self.zoom, about.get("zoom", 100)), (self.spin, None)):
            blocked = control.blockSignals(True)
            if value is None:
                control.setChecked(bool(about.get("spin")))
                control._position = float(control.isChecked())      # no sliding when another object is chosen
                control.update()
            else:
                control.setValue(value)
            control.blockSignals(blocked)
        self.setEnabled(not item.get("locked"))
