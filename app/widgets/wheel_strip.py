"""Under the slide in Live Control while a name wheel is on it: who was chosen, and the key that turns it."""
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel

from app.core import msg
from app.design import face
from app.import_dialogs import colors_for
from app.widgets.countdown_panel import StripKey


class WheelStrip(QFrame):
    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        self.setObjectName("wheelStrip")
        self.setFixedHeight(52)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 0, 12, 0)
        row.setSpacing(6)
        self.name, self.left = QLabel(), QLabel()
        self.name.setFont(face(18, True))
        self.left.setFont(face(13))
        self.back = StripKey(msg("All names back"))
        self.turn = StripKey(msg("Spin the wheel"))
        row.addWidget(self.name)
        row.addSpacing(8)
        row.addWidget(self.left)
        row.addStretch(1)
        for key, call in ((self.back, hub.reset), (self.turn, hub.spin)):
            key.clicked.connect(lambda _=False, fn=call: fn())
            row.addWidget(key)
        self.hide()

    def refresh(self):
        here = self.hub.here
        self.setVisible(bool(here))
        if not here:
            return
        c = colors_for(self)
        spin = next(iter(here.values()))
        self.name.setText(spin.winner or str(msg("Name wheel")))
        self.left.setText(f"{len(spin.left) - (spin.place is not None and not spin.moving())} / {len(spin.names)}" if spin.remove else "")
        self.back.setVisible(spin.remove and (len(spin.left) < len(spin.names) or spin.winner is not None))
        self.turn.setEnabled(not spin.moving())
        self.back.setEnabled(not spin.moving())
        self.setStyleSheet(f"QFrame#wheelStrip {{background:transparent;border:0;}}"
                           f"QLabel {{background:transparent;color:{c['muted']};}}")
        self.name.setStyleSheet(f"color:{c['ink']};background:transparent;")
