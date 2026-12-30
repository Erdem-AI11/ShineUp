"""The two small windows of a presentation's password: asking for it, and giving, changing or removing it."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

from app.core import localized_widget, msg, set_caption
from app.widgets.tool_parts import ToolWindow

EDGE = 20            # the window's inner edge


class PasswordWindow(ToolWindow):
    """try_it(password) does the work and returns "" or what to say. With `fresh` a new password is written twice."""

    def __init__(self, parent, title, about, button, try_it, fresh=False, remove=None):
        super().__init__(parent, title)
        self.try_it, self.fresh = try_it, fresh
        self.setFixedWidth(460 if remove is not None else 420)
        box = QVBoxLayout()
        box.setSpacing(8)
        if about:
            name = QLabel(str(about))
            name.setWordWrap(True)
            box.addWidget(name)
        self.fields = []
        for words in (("New password", "Repeat the password") if fresh else ("Password",)):
            field = QLineEdit()
            field.setEchoMode(QLineEdit.EchoMode.Password)
            field.setMaxLength(200)
            set_caption(field, "setPlaceholderText", msg(words))
            set_caption(field, "setAccessibleName", msg(words))
            field.textChanged.connect(self.changed)
            field.returnPressed.connect(self.go)
            self.fields.append(field)
            box.addWidget(field)
        show = localized_widget(QCheckBox, msg("Show password"))
        show.toggled.connect(lambda on: [field.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password) for field in self.fields])
        box.addWidget(show)
        self.said = QLabel()
        self.said.setWordWrap(True)
        self.said.setStyleSheet(f"color:{self.colors['accent']};")
        box.addWidget(self.said)
        if fresh:
            warning = localized_widget(QLabel, msg("If the password is forgotten, nobody can open this presentation again, not even we can. Write it down somewhere safe."))
            warning.setWordWrap(True)
            box.addWidget(warning)
        self.body.addLayout(box)
        self.body.addStretch()
        foot = QHBoxLayout()
        if remove is not None:
            away = localized_widget(QPushButton, msg("Remove password"))
            away.setAutoDefault(False)
            away.clicked.connect(lambda: (remove(), self.accept()))
            foot.addWidget(away)
        foot.addStretch()
        self.finish = localized_widget(QPushButton, msg(button))
        self.finish.setObjectName("primary")
        self.finish.clicked.connect(self.go)
        cancel = localized_widget(QPushButton, msg("Cancel"))
        cancel.clicked.connect(self.reject)
        for one in (self.finish, cancel):
            one.setAutoDefault(False)
            foot.addWidget(one)
        self.body.addLayout(foot)
        self.changed()
        self.fields[0].setFocus()

    def fit(self):
        """As tall as its words need; they wrap."""
        for label in self.findChildren(QLabel):
            if label.wordWrap():
                label.setMinimumHeight(max(0, label.heightForWidth(self.width() - 2 * EDGE)))   # -1: nothing in it
        self.layout().activate()
        self.setFixedHeight(self.layout().minimumSize().height())

    def showEvent(self, event):
        super().showEvent(event)
        self.fit()

    def changed(self, _text=""):
        self.said.setText("")
        self.said.hide()
        self.fit()
        self.finish.setEnabled(all(field.text() for field in self.fields))

    def say(self, words):
        self.said.setText(str(words))
        self.said.setVisible(bool(words))
        self.fit()

    def go(self):
        if not self.finish.isEnabled():
            return
        if self.fresh and self.fields[0].text() != self.fields[1].text():
            self.say(msg("The two passwords are not the same."))
            return
        from PySide6.QtWidgets import QApplication
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            wrong = self.try_it(self.fields[0].text())
        finally:
            QApplication.restoreOverrideCursor()
        if not wrong:
            self.accept()
            return
        self.say(wrong)
        self.fields[0].selectAll()
        self.fields[0].setFocus()

    def forget(self):
        for field in self.fields:
            field.clear()
        self.deleteLater()
