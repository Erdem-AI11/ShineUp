"""Choosing music while a presentation is made: the presentation's list, or one slide's track.

Rows are heard with the key at their left, put in order by dragging, and taken out with the cross at their right."""
from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import QRectF, QPointF, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton

from app.core import localized_widget, msg
from app.design import SMALL, face, tokens
from app.widgets.media import SlideMusic, music_path
from app.widgets.music_player import SOUNDS, Lengths, TrackRows, dress_list, track_name, transport_icon
from app.widgets.tool_parts import ToolWindow

ID, FILE = Qt.ItemDataRole.UserRole, Qt.ItemDataRole.UserRole + 1


class EditRows(TrackRows):
    """The player's rows, with a key to listen at the left and a cross at the right under the pointer."""
    CROSS = 34

    def mark(self, row, over):
        if row == self.current():
            return "pause" if self.view.owner.listening() else "play"
        return "play" if over else "note" if self.view.owner.single_track else None

    def end(self, p, c, row, box, over):
        if over:
            picture = transport_icon("close", c["ink"], 16).pixmap(QSize(16, 16), self.view.devicePixelRatioF())
            p.drawPixmap(QPointF(box.right() - self.CROSS / 2 - 8, box.center().y() - 8), picture)
        return super().end(p, c, row, box.adjusted(0, 0, -self.CROSS + 8, 0), over)


class TrackList(QListWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        dress_list(self, "Presentation music")
        self.setItemDelegate(EditRows(self, owner.playing_row))
        self.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.pressed_part = None

    def part_at(self, spot):
        """(row, "listen" / "remove" / "name") under a place, or None."""
        item = self.itemAt(spot)
        if item is None:
            return None
        box = self.visualItemRect(item)
        part = "listen" if spot.x() < box.left() + EditRows.LEFT else "remove" if spot.x() > box.right() - EditRows.CROSS else "name"
        return self.row(item), part

    def mousePressEvent(self, event):
        self.pressed_part = self.part_at(event.position().toPoint()) if event.button() == Qt.MouseButton.LeftButton else None
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        part, self.pressed_part = self.pressed_part, None
        if part is None or part != self.part_at(event.position().toPoint()):
            return
        if part[1] == "listen":
            self.owner.listen(part[0])
        elif part[1] == "remove":
            self.owner.remove(part[0])

    def startDrag(self, actions):
        self.pressed_part = None
        super().startDrag(actions)

    def keyPressEvent(self, event):
        row = self.currentRow()
        if row >= 0 and event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.owner.remove(row)
        elif row >= 0 and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.owner.listen(row)
        else:
            super().keyPressEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            self.owner.dropEvent(event)
        else:
            super().dropEvent(event)
            self.viewport().update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.count():
            return
        c, p, box = tokens(self), QPainter(self.viewport()), QRectF(self.viewport().rect())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        middle = box.center()
        picture = transport_icon("note", c["muted"], 30).pixmap(QSize(30, 30), self.devicePixelRatioF())
        p.drawPixmap(QPointF(middle.x() - 15, middle.y() - 32), picture)
        p.setFont(face(SMALL))
        p.setPen(QColor(c["muted"]))
        p.drawText(QRectF(box.x(), middle.y() + 6, box.width(), 22), Qt.AlignmentFlag.AlignCenter, str(msg("No music selected")))
        p.end()


class SlidePlaylist(ToolWindow):
    extensions = SOUNDS
    LEAST_ROWS, MOST_ROWS = 4, 10

    def __init__(self, owner, tracks, single_track=False):
        super().__init__(owner, "Slide music" if single_track else "Presentation music")
        self.owner, self.single_track = owner, single_track
        self.folder = getattr(owner, "active_project_path", None)
        self.known, self.playing = {}, None          # a row's number -> its track; the number being heard
        self.audio = SlideMusic(self)
        self.audio.failed.connect(lambda _words: self.hush())
        self.audio.playingChanged.connect(lambda _on: self.rows.viewport().update())
        self.rows = TrackList(self)
        self.rows.setMinimumWidth(420)
        self.body.addWidget(self.rows, 1)
        self.lengths = Lengths(self)
        self.lengths.found.connect(lambda *_: self.rows.viewport().update())
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.choose = localized_widget(QPushButton, msg("Choose music"))
        self.choose.clicked.connect(lambda _=False: self.browse())
        foot.addWidget(self.choose)
        foot.addStretch()
        self.finish = localized_widget(QPushButton, msg("Apply"))
        self.finish.setObjectName("primary")
        self.finish.clicked.connect(lambda _=False: self.accept())
        cancel = localized_widget(QPushButton, msg("Cancel"))
        cancel.clicked.connect(lambda _=False: self.reject())
        for button in (self.finish, cancel):
            foot.addWidget(button)
        for button in (self.choose, self.finish, cancel):
            button.setAutoDefault(False)
        self.body.addLayout(foot)
        self.setAcceptDrops(True)
        for track in tracks:
            self.put(deepcopy(track))
        self.fit()
        self.finished.connect(lambda _=0: self.quiet())

    @property
    def tracks(self):
        return [self.known[self.rows.item(row).data(ID)] for row in range(self.rows.count())]

    def file_of(self, track):
        try:
            return str(music_path(track, self.folder))
        except ValueError:
            return ""

    def put(self, track):
        number = len(self.known)
        self.known[number] = track
        name = track_name(track)
        item = QListWidgetItem(name)
        item.setToolTip(name)
        item.setData(ID, number)
        item.setData(FILE, self.file_of(track))
        self.rows.addItem(item)

    def fit(self):
        rows = 2 if self.single_track else max(self.LEAST_ROWS, min(self.MOST_ROWS, self.rows.count()))
        tall = rows * EditRows.TALL + 4
        if tall != self.rows.minimumHeight():
            grown = tall - self.rows.minimumHeight()
            self.rows.setMinimumHeight(tall)
            if self.isVisible() and grown > 0:
                self.resize(self.width(), self.height() + grown)
        self.lengths.ask([self.rows.item(row).data(FILE) for row in range(self.rows.count())])

    # ----- listening ------------------------------------------------------------------------------------------------
    def playing_row(self):
        for row in range(self.rows.count()):
            if self.playing is not None and self.rows.item(row).data(ID) == self.playing:
                return row
        return -1

    def listening(self):
        return bool(self.audio.player and self.audio.player.isPlaying())

    def listen(self, row):
        number = self.rows.item(row).data(ID)
        if number == self.playing:
            self.audio.toggle()
            return
        self.hush()
        try:
            self.audio.enter(number, {**self.known[number], "autoplay": True, "loop": False}, self.folder)
        except ValueError:
            self.hush()
            return
        self.playing = number
        self.rows.viewport().update()

    def hush(self):
        self.audio.clear()
        self.playing = None
        self.rows.viewport().update()

    def quiet(self):
        self.lengths.stop()
        self.hush()

    # ----- the list ---------------------------------------------------------------------------------------------------
    def append_paths(self, paths):
        eligible = [p for p in map(Path, paths) if p.is_file() and p.suffix.lower() in self.extensions]
        if self.single_track and eligible:
            self.hush()
            self.rows.clear()
            eligible = eligible[:1]
        for path in eligible:
            self.put({"name": path.name, "path": str(path)})
        self.fit()

    def remove(self, row=None):
        row = self.rows.currentRow() if row is None else row
        if 0 <= row < self.rows.count():
            if row == self.playing_row():
                self.hush()
            self.rows.takeItem(row)

    def browse(self):
        pattern = " ".join("*" + s for s in sorted(self.extensions))
        filters = f"{msg('Audio files')} ({pattern});;{msg('All files')} (*)"
        ask = QFileDialog.getOpenFileName if self.single_track else QFileDialog.getOpenFileNames
        found, _ = ask(self, str(msg("Choose music")), str(Path.home() / "Downloads"), filters)
        self.append_paths([found] if isinstance(found, str) and found else found or [])

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.append_paths(url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile())
        event.acceptProposedAction()
