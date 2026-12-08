"""Feedback: an emoji rating and a comment, sent to the same place as the website's feedback form.

Both go to the `feedback` table of Shine Up's Supabase project. The key below is the project's
publishable key, meant to be public: it can only add rows (row level security and column grants
allow insert and nothing else); reading the feedback needs the Supabase dashboard.
"""
import json
import platform
import sys
from urllib.request import Request, urlopen

from PySide6.QtCore import QThread, QTimer, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

from app.core import msg

FEEDBACK_URL = "https://fiykzrspqpibppsijkvk.supabase.co/rest/v1/feedback"
FEEDBACK_KEY = "sb_publishable_wIQdfLv8dTfVJxAgIZrRGw_QO9HQ2hA"
LIMIT = 2000
# (rating, emoji, label) from worst to best.
RATINGS = ((1, "😞", "Very bad"), (2, "🙁", "Bad"), (3, "😐", "Okay"), (4, "🙂", "Good"), (5, "😍", "Great"))


def send_feedback(rating, comment, language, source="app", timeout=15):
    """Store one piece of feedback; raises on any failure."""
    try:
        from updater import VERSION
    except Exception:
        VERSION = ""
    body = {"source": source, "rating": rating, "comment": (comment or "").strip()[:LIMIT] or None,
            "language": (language or "")[:10] or None, "app_version": VERSION[:40] or None,
            "platform": f"{platform.system()} {platform.release()} {platform.version()}"[:80]}
    request = Request(FEEDBACK_URL, data=json.dumps(body).encode("utf-8"), method="POST", headers={
        "apikey": FEEDBACK_KEY, "Content-Type": "application/json", "Prefer": "return=minimal",
        "User-Agent": "ShineUp-Feedback"})
    with urlopen(request, timeout=timeout) as response:
        if response.status not in (200, 201, 204):
            raise OSError(f"Feedback not stored ({response.status})")


class _Sender(QThread):
    done = Signal(bool)

    def __init__(self, rating, comment, language, parent=None):
        super().__init__(parent)
        self.args = (rating, comment, language)

    def run(self):
        try:
            send_feedback(*self.args)
            self.done.emit(True)
        except Exception:
            self.done.emit(False)


class FeedbackDialog(QDialog):
    """Rate Shine Up with an emoji and leave a comment."""

    def __init__(self, parent=None, language=""):
        super().__init__(parent)
        self.language = language
        self.rating = None
        self.sender_thread = None
        self.setObjectName("feedbackDialog")
        self.setWindowTitle(msg("Feedback"))
        self.setModal(True)
        self.setMinimumWidth(520)
        dark = self.palette().window().color().lightness() < 128 if parent is None else \
            parent.palette().window().color().lightness() < 128
        self.setStyleSheet(self.style_for(dark))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 22)
        layout.setSpacing(0)
        title = QLabel(msg("Feedback"))
        title.setObjectName("feedbackTitle")
        layout.addWidget(title)
        layout.addSpacing(6)
        lead = QLabel(msg("Rate us and help us improve with a comment."))
        lead.setObjectName("feedbackLead")
        lead.setWordWrap(True)
        layout.addWidget(lead)
        layout.addSpacing(20)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.faces = []
        for value, emoji, label in RATINGS:
            button = QPushButton()
            button.setObjectName("feedbackFace")
            inside = QVBoxLayout(button)
            inside.setContentsMargins(4, 8, 4, 8)
            inside.setSpacing(2)
            for text, name in ((emoji, "feedbackEmoji"), (msg(label), "feedbackFaceText")):
                part = QLabel(text)
                part.setObjectName(name)
                part.setAlignment(Qt.AlignmentFlag.AlignCenter)
                part.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                inside.addWidget(part)
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setAccessibleName(msg(label))
            button.setFixedHeight(90)
            button.clicked.connect(lambda _=False, v=value: self.pick(v))
            row.addWidget(button, 1)
            self.faces.append(button)
        layout.addLayout(row)
        layout.addSpacing(18)

        self.comment = QPlainTextEdit()
        self.comment.setObjectName("feedbackText")
        self.comment.setPlaceholderText(msg("What did you like? What should we improve?"))
        self.comment.setMinimumHeight(120)
        self.comment.textChanged.connect(self.refresh)
        layout.addWidget(self.comment)
        layout.addSpacing(6)
        self.count = QLabel()
        self.count.setObjectName("feedbackHint")
        self.count.setAlignment(Qt.AlignmentFlag.AlignRight)
        layout.addWidget(self.count)
        layout.addSpacing(14)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        self.status = QLabel()
        self.status.setObjectName("feedbackHint")
        self.status.setWordWrap(True)
        bottom.addWidget(self.status, 1)
        self.cancel_button = QPushButton(msg("Cancel"))
        self.cancel_button.setObjectName("feedbackSecondary")
        self.cancel_button.clicked.connect(self.reject)
        self.send_button = QPushButton(msg("Send"))
        self.send_button.setObjectName("feedbackPrimary")
        self.send_button.setDefault(True)
        self.send_button.clicked.connect(self.send)
        for button in (self.cancel_button, self.send_button):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            bottom.addWidget(button)
        layout.addLayout(bottom)
        self.refresh()

    @staticmethod
    def style_for(dark):
        ink, muted, field, line, face = (("#F2EFF8", "#A49CB4", "#1E1929", "#332B42", "#221C2E") if dark else
                                         ("#1F1A29", "#6B6380", "#FFFFFF", "#DDD6EA", "#F6F3FB"))
        back = "#17131F" if dark else "#FBFAFE"
        return f"""
        QDialog#feedbackDialog {{ background: {back}; }}
        QLabel {{ color: {ink}; }}
        QLabel#feedbackTitle {{ font-size: 18pt; font-weight: 600; }}
        QLabel#feedbackLead, QLabel#feedbackHint {{ color: {muted}; }}
        QLabel#feedbackLead {{ font-size: 10.5pt; }}
        QPushButton#feedbackFace {{ background: {face}; color: {ink}; border: 1.5px solid {line}; border-radius: 12px;
            padding: 0; min-height: 90px; max-height: 90px; }}
        QPushButton#feedbackFace:hover {{ border-color: #9B87FF; }}
        QLabel#feedbackEmoji {{ font-family: "Segoe UI Emoji"; font-size: 22pt; background: transparent; }}
        QLabel#feedbackFaceText {{ font-size: 9pt; background: transparent; }}
        QPushButton#feedbackFace:checked {{ border: 2px solid #8B5CF6; background: {"#2C2142" if dark else "#EDE5FF"}; }}
        QPlainTextEdit#feedbackText {{ background: {field}; color: {ink}; border: 1px solid {line}; border-radius: 10px;
            padding: 8px; font-size: 10.5pt; selection-background-color: #8B5CF6; }}
        QPlainTextEdit#feedbackText:focus {{ border-color: #8B5CF6; }}
        QPushButton#feedbackPrimary {{ background: #7357D9; color: white; border: none; border-radius: 9px;
            padding: 9px 26px; font-weight: 600; }}
        QPushButton#feedbackPrimary:hover {{ background: #8467EC; }}
        QPushButton#feedbackPrimary:disabled {{ background: {line}; color: {muted}; }}
        QPushButton#feedbackSecondary {{ background: transparent; color: {ink}; border: 1px solid {line};
            border-radius: 9px; padding: 9px 20px; font-weight: normal; }}
        QPushButton#feedbackSecondary:hover {{ border-color: #9B87FF; }}
        """

    def pick(self, value):
        self.rating = None if self.rating == value else value
        for (number, *_), button in zip(RATINGS, self.faces):
            button.setChecked(number == self.rating)
        self.refresh()

    def text(self):
        return self.comment.toPlainText().strip()

    def refresh(self):
        length = len(self.comment.toPlainText())
        if length > LIMIT:
            cursor = self.comment.textCursor()
            self.comment.setPlainText(self.comment.toPlainText()[:LIMIT])
            cursor.setPosition(LIMIT)
            self.comment.setTextCursor(cursor)
            length = LIMIT
        self.count.setText(f"{length} / {LIMIT}")
        busy = self.sender_thread is not None
        self.send_button.setEnabled(not busy and (self.rating is not None or bool(self.text())))
        if not busy and not (self.rating is not None or self.text()):
            self.status.setText(msg("Pick a face or write a few words."))
        elif not busy and self.status.property("kind") != "error":
            self.status.setText("")

    def send(self):
        if self.sender_thread is not None or not (self.rating is not None or self.text()):
            return
        self.status.setProperty("kind", "")
        self.status.setText(msg("Sending…"))
        self.sender_thread = _Sender(self.rating, self.text(), self.language, self)
        self.sender_thread.done.connect(self.sent)
        self.refresh()
        self.sender_thread.start()

    def sent(self, ok):
        thread, self.sender_thread = self.sender_thread, None
        if thread is not None:
            thread.wait()
            thread.deleteLater()
        if ok:
            self.status.setProperty("kind", "done")
            self.status.setText(msg("Thank you! Your feedback reached us."))
            self.send_button.setEnabled(False)
            self.cancel_button.setText(msg("Close"))
            QTimer.singleShot(1600, self.accept)
            return
        self.status.setProperty("kind", "error")
        self.status.setText(msg("Could not send. Check your internet connection and try again."))
        self.refresh()

    def reject(self):
        if self.sender_thread is not None:
            return
        super().reject()
