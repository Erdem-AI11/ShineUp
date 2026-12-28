"""The window that takes a YouTube address and brings the video's name and picture."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QLineEdit, QPushButton

from app import video_links
from app.core import localized_widget, msg
from app.widgets.tool_parts import ToolWindow


class VideoLinkWindow(ToolWindow):
    def __init__(self, parent, link="", at_once=False):
        super().__init__(parent, "YouTube video")
        self.setFixedWidth(440)
        self.answer = self.asked = None
        self.field = QLineEdit()
        self.field.setMaxLength(2000)
        self.field.setPlaceholderText(str(msg("Paste the video's link")))
        self.field.setAccessibleName(str(msg("Paste the video's link")))
        if not link:
            mime = QApplication.clipboard().mimeData()
            copied = mime.text() if mime is not None and mime.hasText() else ""
            link = copied.strip() if video_links.read(copied) else ""
        self.field.setText(link)
        self.field.selectAll()
        self.body.addWidget(self.field)
        self.note = QLabel()
        self.note.setObjectName("toolMuted")
        self.note.setWordWrap(True)
        self.note.setText(str(msg("The video plays from YouTube, so the show needs the internet.")))
        self.body.addWidget(self.note)
        foot = QHBoxLayout()
        foot.addStretch()
        self.add = localized_widget(QPushButton, msg("Add"))
        self.add.setObjectName("primary")
        self.add.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add.setDefault(True)
        self.add.clicked.connect(self.fetch)
        foot.addWidget(self.add)
        self.body.addLayout(foot)
        self.field.textChanged.connect(self.changed)
        self.changed()
        if at_once and self.add.isEnabled():
            self.fetch()

    def changed(self):
        self.asked = None
        self.add.setEnabled(bool(self.field.text().strip()))

    def say(self, words, wrong=False):
        self.note.setObjectName("toolError" if wrong else "toolMuted")
        self.note.style().unpolish(self.note)
        self.note.style().polish(self.note)
        self.note.setText(str(msg(words)))

    def fetch(self):
        found = video_links.read(self.field.text())
        if found is None:
            self.say("This is not the link of a YouTube video.", True)
            return
        from app.account import run_async
        self.asked = found
        self.add.setEnabled(False)
        self.say("Getting the video…")

        def ask():
            try:
                return video_links.look_up(found[0])
            except video_links.NotShared:
                return "This video cannot be shown outside YouTube, or it is no longer there."
            except OSError:
                return "YouTube could not be reached. Check your internet connection."

        run_async(self, ask, lambda answer: self.take(found, answer),
                  lambda _why: self.take(found, "YouTube could not be reached. Check your internet connection."))

    def take(self, found, answer):
        if self.asked is not found:                # another address was typed meanwhile
            return
        self.add.setEnabled(True)
        if isinstance(answer, str):
            self.say(answer, True)
            return
        self.answer = (*found, *answer)
        self.accept()
