"""The name wheel's window: the names on the left, the wheel itself on the right, ready to be tried."""
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from app.core import localized_widget, msg, set_caption
from app.widgets.common import ToggleSwitch
from app.widgets.countdown_panel import StripKey
from app.widgets.tool_parts import ToolWindow
from app.wheel import MOST_NAMES, Spin, clean_names, paint_wheel


class WheelView(QWidget):
    """A wheel that turns when it is clicked."""

    def __init__(self, item):
        super().__init__()
        self.item, self.state = item, Spin(item)
        self.setMinimumSize(360, 340)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(self, "setAccessibleName", msg("Spin the wheel"))
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)

    def put(self, **changes):
        self.item = {**self.item, **changes}
        self.state = Spin(self.item)
        self.timer.stop()
        self.update()

    def spin(self):
        if self.state.spin():
            self.timer.start()
            self.update()

    def tick(self):
        self.state.step()
        if not self.state.moving():
            self.timer.stop()
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.spin()

    def paintEvent(self, _event):
        painter = QPainter(self)
        paint_wheel(painter, self.item, QRectF(self.rect()).adjusted(2, 2, -2, -2), self.state.view())
        painter.end()


class WheelWindow(ToolWindow):
    def __init__(self, parent, item, fresh):
        super().__init__(parent, "Name wheel")
        self.setObjectName("wheelWindow")
        pair = QHBoxLayout()
        pair.setSpacing(24)
        left = QVBoxLayout()
        left.setSpacing(10)
        self.names = QPlainTextEdit()
        self.names.setObjectName("wheelNames")
        self.names.setFixedWidth(270)
        self.names.setMinimumHeight(250)
        self.names.setTabChangesFocus(True)
        self.names.setPlainText("\n".join(item["names"]))
        set_caption(self.names, "setPlaceholderText", msg("One name on each line"))
        set_caption(self.names, "setAccessibleName", msg("Names"))
        left.addWidget(self.names, 1)
        self.count = QLabel()
        self.count.setObjectName("toolMuted")
        left.addWidget(self.count)
        self.switches = {}
        for key, words in (("remove", "A chosen name leaves the wheel"), ("sound", "Ring at the end")):
            row = QHBoxLayout()
            label = localized_widget(QLabel, msg(words))
            label.setWordWrap(True)
            switch = self.switches[key] = ToggleSwitch(msg(words))
            switch.setChecked(bool(item.get(key, True)))
            row.addWidget(label, 1)
            row.addWidget(switch)
            left.addLayout(row)
            switch.toggled.connect(lambda _on: self.changed())
        pair.addLayout(left)
        right = QVBoxLayout()
        self.view = WheelView(item)
        right.addWidget(self.view, 1)
        spin = StripKey(msg("Spin the wheel"))
        spin.setObjectName("wheelSpin")
        spin.clicked.connect(lambda _=False: self.view.spin())
        right.addWidget(spin, 0, Qt.AlignmentFlag.AlignHCenter)
        pair.addLayout(right, 1)
        self.body.addLayout(pair)
        foot = QHBoxLayout()
        foot.addStretch()
        self.finish = localized_widget(QPushButton, msg("Add to slide" if fresh else "Apply"))
        self.finish.setObjectName("primary")
        self.finish.clicked.connect(self.accept)
        cancel = localized_widget(QPushButton, msg("Cancel"))
        cancel.clicked.connect(self.reject)
        for button in (self.finish, cancel):
            button.setAutoDefault(False)
            foot.addWidget(button)
        self.body.addLayout(foot)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(120)
        self.wait.timeout.connect(self.changed)
        self.names.textChanged.connect(self.wait.start)
        self.changed()
        self.names.setFocus()

    def values(self):
        return {"names": clean_names(self.names.toPlainText()), **{key: switch.isChecked() for key, switch in self.switches.items()}}

    def changed(self):
        values = self.values()
        written = len([line for line in self.names.toPlainText().split("\n") if line.strip()])
        words = msg("{0} names", len(values["names"]))
        self.count.setText(f"{words}. {msg('At most {0}.', MOST_NAMES)}" if written > MOST_NAMES else str(words))
        self.finish.setEnabled(len(values["names"]) > 1)
        self.view.put(**values)
