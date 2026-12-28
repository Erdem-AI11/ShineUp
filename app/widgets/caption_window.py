"""The settings of the live captions: the microphone, the languages, how the strip looks, and fetching the files once."""
import functools
import importlib.util
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton,
    QStyledItemDelegate, QWidget,
)

from app import caption_models, pro
from app.captions import LANGUAGES, Microphone, loudness
from app.core import localized_widget, msg, set_caption
from app.design import tokens
from app.widgets.tool_parts import ToolWindow

PROBLEMS = {"disk": "There is not enough space for the files, or they could not be saved.",
            "network": "The connection was lost. The download goes on from where it stopped.",
            "damaged": "A file arrived damaged. Try again."}


@functools.cache
def available():
    """Whether this Shine Up came with what the captions run on. Sherpa is only for spoken languages that are not
    offered yet, so the setup leaves it out. Looked up once: a show asks each time it draws, and searching the disk
    took longer than the drawing."""
    return all(importlib.util.find_spec(name) for name in ("numpy", "ctranslate2", "sentencepiece"))


def choices(window):
    """The settings, whole and valid whatever was stored."""
    stored = window.settings.get("captions")
    stored = stored if isinstance(stored, dict) else {}
    speak = stored.get("speak") if stored.get("speak") in LANGUAGES else window.settings.get("language", "en")
    speak = speak if caption_models.spoken(speak) else "en"
    into = stored.get("into") if caption_models.ways(speak, stored.get("into")) else ""
    return {"mic": str(stored.get("mic") or ""), "speak": speak, "into": into, "both": bool(stored.get("both")),
            "size": stored.get("size") if stored.get("size") in ("small", "medium", "large") else "medium",
            "place": "top" if stored.get("place") == "top" else "bottom", "seen": bool(stored.get("seen"))}


class Soon(QStyledItemDelegate):
    """Says beside the languages that cannot be chosen yet that they are coming."""

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if not index.flags() & Qt.ItemFlag.ItemIsEnabled:
            painter.save()
            painter.setFont(option.font)
            painter.setPen(QColor(tokens(self.parent())["muted"]))
            painter.drawText(option.rect.adjusted(0, 0, -12, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                             str(msg("Coming soon")))
            painter.restore()


class Level(QWidget):
    """How loud the microphone hears, as a thin bar."""

    def __init__(self):
        super().__init__()
        self.value = 0.0
        self.setFixedHeight(4)

    def hear(self, value):
        self.value = max(value ** .5, self.value * .8)      # speech lies low on a straight scale
        self.update()

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.fillRect(self.rect(), QColor(c["field_over"]))
        p.fillRect(QRectF(0, 0, self.width() * min(1.0, self.value), self.height()), QColor(c["accent"]))
        p.end()


class CaptionWindow(ToolWindow):
    def __init__(self, parent, window, in_show=False, running=False, listen=True):
        super().__init__(parent, "Live captions")
        mark = QLabel(pro.MARK)
        mark.setObjectName("toolMuted")
        self.head.insertWidget(1, mark)
        self.window_, self.in_show, self.running, self.listen = window, in_show, running, listen
        self.look = choices(window)
        self.fetch = self.microphone = None
        self.setFixedWidth(500)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        self.body.addLayout(grid)

        def row(number, words, widget):
            label = localized_widget(QLabel, msg(words))
            label.setWordWrap(True)
            label.setFixedWidth(150)
            grid.addWidget(label, number, 0)
            grid.addWidget(widget, number, 1)
            widget.setAccessibleName(str(msg(words)))
            return widget

        self.mic = row(0, "Microphone", QComboBox())
        self.mic.addItem(str(msg("System default")), "")
        for ident, name in Microphone.every():
            self.mic.addItem(name, ident)
        self.mic.setCurrentIndex(max(0, self.mic.findData(self.look["mic"])))
        self.level = Level()
        grid.addWidget(self.level, 1, 1)
        self.speak = row(2, "Spoken language", QComboBox())
        for code, name in sorted(LANGUAGES.items(), key=lambda one: not caption_models.spoken(one[0])):
            self.speak.addItem(name, code)
            if not caption_models.spoken(code):
                item = self.speak.model().item(self.speak.count() - 1)
                item.setEnabled(False)
                item.setData(f"{name}, {msg('Coming soon')}", Qt.ItemDataRole.AccessibleTextRole)
        self.speak.setItemDelegate(Soon(self.speak))
        self.speak.setCurrentIndex(self.speak.findData(self.look["speak"]))
        self.into = row(3, "Translate to", QComboBox())
        self.both = localized_widget(QCheckBox, msg("Show the spoken language as well"))
        self.both.setChecked(self.look["both"])
        grid.addWidget(self.both, 4, 1)
        self.size_ = row(5, "Text size", self.picks((("small", "Small"), ("medium", "Medium"), ("large", "Large")), self.look["size"]))
        self.place = row(6, "Place", self.picks((("bottom", "At the bottom"), ("top", "At the top")), self.look["place"]))
        for box in (self.mic, self.speak, self.into):
            box.setMinimumContentsLength(12)
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)

        self.files = QWidget()
        self.files.setObjectName("toolPlain")
        files = QGridLayout(self.files)
        files.setContentsMargins(0, 8, 0, 0)
        files.setHorizontalSpacing(12)
        files.setColumnStretch(0, 1)
        self.need = QLabel()
        self.need.setWordWrap(True)
        files.addWidget(self.need, 0, 0, 1, 2)
        self.where = QLabel()
        self.where.setObjectName("toolMuted")
        files.addWidget(self.where, 1, 0)
        self.change = localized_widget(QPushButton, msg("Change folder"))
        self.change.clicked.connect(lambda _=False: self.choose_folder())
        files.addWidget(self.change, 1, 1)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(4)
        c = self.colors
        self.bar.setStyleSheet(f"QProgressBar {{background:{c['field_over']};border:0;border-radius:0;}}"
                               f"QProgressBar::chunk {{background:{c['accent']};}}")
        files.addWidget(self.bar, 2, 0, 1, 2)
        self.body.addWidget(self.files)
        self.problem = QLabel()
        self.problem.setObjectName("toolError")
        self.problem.setWordWrap(True)
        self.body.addWidget(self.problem)

        foot = QHBoxLayout()
        foot.setContentsMargins(0, 8, 0, 0)
        foot.setSpacing(8)
        foot.addStretch()
        self.cancel = localized_widget(QPushButton, msg("Cancel"))
        self.cancel.clicked.connect(lambda _=False: self.reject())
        self.main = QPushButton()
        self.main.setObjectName("primary")
        self.main.setDefault(True)
        self.main.clicked.connect(lambda _=False: self.go_on())
        for button in (self.cancel, self.main, self.change):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        foot.addWidget(self.cancel)
        foot.addWidget(self.main)
        self.body.addLayout(foot)

        self.fill_into()
        self.speak.currentIndexChanged.connect(lambda _: self.fill_into())
        self.into.currentIndexChanged.connect(lambda _: self.refresh())
        self.mic.currentIndexChanged.connect(lambda _: self.open_microphone())
        self.finished.connect(lambda _: self.let_go())
        QTimer.singleShot(0, self.open_microphone)

    def picks(self, options, chosen):
        holder = QWidget()
        holder.setObjectName("toolPlain")
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        holder.group = QButtonGroup(holder)
        for value, words in options:
            button = localized_widget(QPushButton, msg(words))
            button.setObjectName("pick")
            button.setCheckable(True)
            button.setChecked(value == chosen)
            button.setProperty("value", value)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            holder.group.addButton(button)
            row.addWidget(button, 1)
        return holder

    def fill_into(self):
        speak, wanted = self.speak.currentData(), self.into.currentData() if self.into.count() else self.look["into"]
        self.into.blockSignals(True)
        self.into.clear()
        self.into.addItem(str(msg("No translation")), "")
        for code, name in LANGUAGES.items():
            if caption_models.ways(speak, code):
                self.into.addItem(name, code)
        self.into.setCurrentIndex(max(0, self.into.findData(wanted)))
        self.into.setEnabled(self.into.count() > 1)
        self.into.blockSignals(False)
        self.refresh()

    def lacking(self):
        return caption_models.missing(self.speak.currentData(), self.into.currentData())

    def refresh(self):
        self.both.setEnabled(bool(self.into.currentData()))
        lacking, busy = self.lacking(), self.fetch is not None
        self.files.setVisible(bool(lacking))
        if lacking:
            amount = caption_models.size(lacking)
            amount = f"{amount / 1e9:.1f} GB" if amount >= 1e9 else f"{round(amount / 1e6)} MB"
            set_caption(self.need, "setText", msg("Needs a one-time download of {0}. Captions then work without the internet.", amount))
            folder = str(caption_models.models_folder())
            self.where.setText(self.where.fontMetrics().elidedText(folder, Qt.TextElideMode.ElideMiddle, 300))
            self.where.setToolTip(folder)
        self.bar.setVisible(busy)
        self.where.setVisible(not busy)
        self.change.setVisible(not busy)
        for box in (self.speak, self.into):
            box.setEnabled(not busy and box.count() > 1)
        self.main.setEnabled(not busy)
        set_caption(self.main, "setText", msg("Download") if lacking else
                    msg("Turn on captions") if self.in_show and not self.running else msg("OK"))
        self.adjustSize()

    def open_microphone(self):
        """Only to show that it hears; nothing is kept."""
        if self.microphone is not None:
            self.microphone.close()
            self.microphone.deleteLater()
            self.microphone = None
        self.level.value = 0.0
        self.level.update()
        if not self.listen or not self.isVisible():
            return
        self.microphone = Microphone(self.mic.currentData(), self)
        self.microphone.heard.connect(lambda data, sound: self.level.hear(loudness(data, sound)))
        self.microphone.open()

    def choose_folder(self):
        chosen = QFileDialog.getExistingDirectory(self, str(msg("Change folder")), str(caption_models.models_folder()))
        if chosen:
            caption_models.keep_in(Path(chosen))
            self.refresh()

    def go_on(self):
        self.tell("")
        self.keep()
        lacking = self.lacking()
        if not lacking:
            self.accept()
            return
        self.fetch = caption_models.Fetch(lacking, self)
        self.fetch.progress.connect(lambda part: self.bar.setValue(round(part * 1000)))
        self.fetch.finished.connect(self.fetched)
        self.bar.setValue(0)
        self.refresh()
        self.fetch.start()

    def fetched(self, problem):
        self.fetch.deleteLater()
        self.fetch = None
        self.refresh()
        self.tell(PROBLEMS.get(problem, ""))

    def tell(self, words):
        set_caption(self.problem, "setText", msg(words) if words else "")
        self.problem.setVisible(bool(words))
        self.adjustSize()

    def showEvent(self, event):
        self.problem.setVisible(bool(self.problem.text()))
        super().showEvent(event)

    def keep(self):
        self.window_.settings["captions"] = {
            "mic": self.mic.currentData(), "speak": self.speak.currentData(), "into": self.into.currentData(),
            "both": self.both.isChecked(), "size": self.size_.group.checkedButton().property("value"),
            "place": self.place.group.checkedButton().property("value"), "seen": True}
        self.window_.save_settings()

    def let_go(self):
        if self.microphone is not None:
            self.microphone.close()
        if self.fetch is not None:
            self.fetch.cancel()
