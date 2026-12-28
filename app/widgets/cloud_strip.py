"""Under the slide in Live Control while a live word cloud is on it: how much came, and the way back for words taken out."""
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel

from app.core import msg
from app.design import face, tokens
from app.widgets.countdown_panel import StripKey


class CloudStrip(QFrame):
    def __init__(self):
        super().__init__()
        self.hub = None
        self.setObjectName("cloudStrip")
        self.setFixedHeight(48)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 0, 7, 0)
        row.setSpacing(12)
        self.name, self.hint = QLabel(), QLabel()
        self.name.setFont(face(13, True))
        self.hint.setFont(face(13))
        self.back = StripKey(msg("Bring back removed words"))
        self.back.clicked.connect(lambda _=False: self.hub is not None and self.hub.bring_back())
        row.addWidget(self.name)
        row.addWidget(self.hint)
        row.addStretch(1)
        row.addWidget(self.back)
        self.hide()

    def refresh(self, hub):
        self.hub = hub
        shown = hub is not None and bool(hub.items)
        if self.isHidden() == shown:
            self.setVisible(shown)
        if not shown:
            return
        people, words = hub.numbers()
        self.name.setText(f"{msg('{0} people', people)}  ·  {msg('{0} words', words)}")
        self.hint.setText(str(msg("Tap a word twice to remove it")) if words else "")
        self.back.setVisible(hub.taken_out() > 0)
        c = tokens(self)
        look = f"QFrame#cloudStrip {{background:transparent;border:0;}}QLabel {{color:{c['ink']};background:transparent;}}"
        if self.styleSheet() != look:
            self.setStyleSheet(look)
            self.hint.setStyleSheet(f"color:{c['muted']};background:transparent;")
