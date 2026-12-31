"""The windows of editing together: the code for a friend, and the place to type one."""
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QLineEdit, QPushButton, QWidget

from app.widgets.choice_box import ChoiceBox
from app.core import localized_widget, msg
from app.widgets.tool_parts import ToolWindow

PROBLEMS = {"code": "This code is not right.",
            "reach": "The other computer did not answer. Both computers must be on the same network.",
            "full": "Ten people are already editing this presentation.",
            "version": "Both computers need the same version of Shine Up."}


class CodePicture(QWidget):
    """The code as a square to scan."""
    SIDE = 176

    def __init__(self):
        super().__init__()
        self.setFixedSize(self.SIDE, self.SIDE)
        self.text = ""

    def show_text(self, text):
        if text != self.text:
            self.text = text
            self.update()

    def paintEvent(self, _event):
        from app.qr import paint_qr
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#ffffff"))
        if self.text:
            paint_qr(p, QRectF(self.rect()), self.text, "#111111", "#ffffff")


class ShareWindow(ToolWindow):
    """Shown over the editor, which stays usable: closing it does not stop the sharing."""

    def __init__(self, parent, session):
        super().__init__(parent, "Edit together")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.session = session
        self.setFixedWidth(400)
        hosting = hasattr(session, "codes")
        self.picture = self.code = self.network = None
        if hosting:
            row = QHBoxLayout()
            row.addStretch()
            self.picture = CodePicture()
            row.addWidget(self.picture)
            row.addStretch()
            self.body.addLayout(row)
            self.code = QLabel()
            self.code.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.code.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.code.setStyleSheet(f"font-size:26px;font-weight:600;letter-spacing:1px;color:{self.colors['ink']};")
            self.body.addWidget(self.code)
            self.network = ChoiceBox()                  # the Wi-Fi or, say, a Hamachi network
            self.network.activated.connect(self.choose_network)
            self.body.addWidget(self.network)
            self.hint = localized_widget(QLabel, msg("Your friends choose “Join with a code and edit” on Home. "
                                                     "All computers must be on the same network."))
            self.hint.setObjectName("toolMuted")
            self.hint.setWordWrap(True)
            self.body.addWidget(self.hint)
        self.people = QLabel()
        self.people.setWordWrap(True)
        self.body.addWidget(self.people)
        foot = QHBoxLayout()
        self.stop = localized_widget(QPushButton, msg("Stop sharing") if hosting else msg("Leave"))
        self.stop.clicked.connect(self.finish)
        foot.addWidget(self.stop)
        foot.addStretch()
        if hosting:
            self.copy = localized_widget(QPushButton, msg("Copy code"))
            self.copy.setObjectName("primary")
            self.copy.clicked.connect(self.copy_code)
            foot.addWidget(self.copy)
        self.body.addLayout(foot)
        session.changed.connect(self.refresh)
        self.looking = QTimer(self, interval=3000)      # another Wi-Fi, or Hamachi started meanwhile
        self.looking.timeout.connect(self.look_for_networks)
        if hosting:
            self.looking.start()
            self.look_for_networks()
        self.refresh()

    def look_for_networks(self):
        from app.window.together_link import networks
        found = networks()
        if [address for address, _ in found] != list(self.session.codes):
            self.session.meet_at([address for address, _ in found])
        if [(self.network.itemData(i), self.network.itemText(i)) for i in range(self.network.count())] != found:
            self.network.clear()
            for address, name in found:
                self.network.addItem(name, address)
            self.network.setCurrentIndex(max(0, self.network.findData(self.session.address)))
            self.network.setVisible(len(found) > 1)

    def choose_network(self, _index):
        self.session.address = self.network.currentData()
        self.refresh()

    def refresh(self):
        session = self.session
        if session.status == "ended":
            self.close()
            return
        if self.code is not None:
            self.code.setText(session.code or str(msg("No network")))
            self.picture.show_text(session.code)
            self.copy.setEnabled(bool(session.code))
        if session.status == "together":
            self.people.setText("\n".join(str(msg("{0} is on slide {1}", name, at) if at else msg("{0} is here", name))
                                          for name, at in session.people))
        else:
            self.people.setText(str(msg("Reconnecting…") if session.status == "lost" else msg("Waiting for your friend…")))

    def copy_code(self):
        QApplication.clipboard().setText(self.session.code)
        self.copy.setText(str(msg("Copied")))
        QTimer.singleShot(1500, self.copy, lambda: self.copy.setText(str(msg("Copy code"))))

    def finish(self):
        self.session.end()
        self.close()


class JoinWindow(ToolWindow):
    def __init__(self, parent, name):
        super().__init__(parent, "Join with a code and edit")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.host, self.name, self.session = parent, name, None
        self.setFixedWidth(360)
        self.field = QLineEdit()
        self.field.setMaxLength(24)
        self.field.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.field.setStyleSheet("font-size:20px;font-weight:600;min-height:42px;")
        self.field.setAccessibleName(str(msg("Code")))
        self.field.setPlaceholderText(str(msg("Code")))
        self.field.textEdited.connect(self.typed)
        self.field.returnPressed.connect(self.join)
        self.body.addWidget(self.field)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.hide()
        self.body.addWidget(self.note)
        foot = QHBoxLayout()
        foot.addStretch()
        self.button = localized_widget(QPushButton, msg("Join"))
        self.button.setObjectName("primary")
        self.button.setEnabled(False)
        self.button.clicked.connect(self.join)
        foot.addWidget(self.button)
        self.body.addLayout(foot)
        self.field.setFocus()

    def typed(self, text):
        if text != text.upper():
            at = self.field.cursorPosition()
            self.field.setText(text.upper())
            self.field.setCursorPosition(at)
        self.button.setEnabled(bool(text.strip()) and self.session is None)
        self.note.hide()

    def say(self, words, wrong=False):
        self.note.setObjectName("toolError" if wrong else "toolMuted")
        self.note.style().unpolish(self.note)
        self.note.style().polish(self.note)
        self.note.setText(str(words))
        self.note.show()
        self.adjustSize()

    def join(self):
        from app.together import read_code
        if self.session is not None or not self.field.text().strip():
            return
        if read_code(self.field.text()) is None:
            self.say(msg(PROBLEMS["code"]), True)
            return
        self.field.setEnabled(False)
        self.button.setEnabled(False)
        self.say(msg("Connecting…"))
        session = self.session = self.host.start_joining(self.field.text(), self.name)
        session.changed.connect(self.answered)
        session.open()

    def answered(self):
        session = self.session
        if session is None:
            return
        if session.status == "together":
            self.session = None
            self.close()
        elif session.status == "ended":
            self.session = None
            self.field.setEnabled(True)
            self.button.setEnabled(True)
            self.field.setFocus()
            self.say(msg(PROBLEMS.get(session.why, PROBLEMS["reach"])), True)
            session.deleteLater()

    def closeEvent(self, event):
        if self.session is not None:
            session, self.session = self.session, None
            session.end()
            session.deleteLater()
        super().closeEvent(event)

    def reject(self):
        self.close()
