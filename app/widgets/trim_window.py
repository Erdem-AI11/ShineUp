"""Trim a video: it plays large, its pictures lie in a strip below, and two grips say where it starts and ends."""
from PySide6.QtCore import QObject, QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QShortcut, QValidator
from PySide6.QtWidgets import QAbstractSpinBox, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget

from app import trim
from app.core import localized_widget, msg, set_caption
from app.design import tokens
from app.widgets.choice_box import NumberBox
from app.widgets.media import MotionClip, PlayButton
from app.widgets.tool_parts import ToolWindow


class Pictures(QObject):
    """Small pictures from all over the video, one after another, from a second, silent player."""
    came = Signal(int, QPixmap)

    def __init__(self, path, parent):
        super().__init__(parent)
        from PySide6.QtMultimedia import QMediaPlayer, QVideoSink
        self.todo, self.now, self.size = [], None, QSize()
        self.player, self.sink = QMediaPlayer(self), QVideoSink(self)
        self.player.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self.take)
        self.late = QTimer(self)                # a place without a picture does not hold up the others
        self.late.setSingleShot(True)
        self.late.setInterval(1500)
        self.late.timeout.connect(self.next)
        self.player.mediaStatusChanged.connect(self.opened)
        self.soon = QTimer(self)
        self.soon.setSingleShot(True)
        self.soon.setInterval(0)
        self.soon.timeout.connect(self.next)
        self.open = False
        self.player.setSource(QUrl.fromLocalFile(path))

    def opened(self, state):
        from PySide6.QtMultimedia import QMediaPlayer
        if not self.open and state == QMediaPlayer.MediaStatus.LoadedMedia:
            self.open = True
            self.player.pause()                 # a player at rest gives no pictures
            if self.todo:
                self.next()

    def ask(self, places, size):
        self.todo, self.size = list(enumerate(places)), size
        if self.open:
            self.next()

    def next(self):
        self.now = self.todo.pop(0) if self.todo else None
        if self.now is None:
            self.stop()
            return
        self.player.setPosition(self.now[1])
        self.late.start()

    def take(self, frame):
        # Only the picture that was asked for: others may still be on their way.
        if self.now is None or not frame.isValid() or not frame.startTime() // 1000 - 2 <= self.now[1] <= frame.endTime() // 1000 + 2:
            return
        image, number = frame.toImage(), self.now[0]
        self.now = None
        if not image.isNull():
            self.came.emit(number, QPixmap.fromImage(image.scaled(self.size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                                  Qt.TransformationMode.SmoothTransformation)))
        self.soon.start()

    def stop(self):
        self.late.stop()
        self.soon.stop()
        self.todo, self.now = [], None
        self.player.stop()

    def dispose(self):
        self.stop()
        self.player.setVideoSink(None)          # before either is gone, or Qt draws into what is no longer there
        self.deleteLater()


class Picture(QWidget):
    """The video itself. A tap plays or stops it."""
    tapped = Signal()

    def __init__(self, clip):
        super().__init__()
        self.clip = clip
        self.words = ""
        self.setMinimumSize(720, 405)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.tapped.emit()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0c0d0e"))
        shown = self.clip.frame
        if self.words:
            p.setPen(QColor("#c9cdd3"))
            p.drawText(QRectF(self.rect()).adjusted(40, 0, -40, 0), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.words)
        elif not shown.isNull():
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            size = shown.deviceIndependentSize().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
            box = QRectF(QPointF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2), size)
            p.drawPixmap(box, shown, QRectF(shown.rect()))
            if not self.clip.playing():
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                middle = QPointF(self.width() / 2, self.height() / 2)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(0, 0, 0, 130))
                p.drawEllipse(middle, 28, 28)
                sign = QPainterPath(middle + QPointF(-8, -12))
                sign.lineTo(middle + QPointF(13, 0))
                sign.lineTo(middle + QPointF(-8, 12))
                sign.closeSubpath()
                p.fillPath(sign, QColor("white"))
        p.end()


class Strip(QWidget):
    """The whole video from left to right. What is outside the two grips is dimmed."""
    moved = Signal(str, int)                    # "start", "end" or "at", and the new place
    held = Signal(bool)
    GRIP, TALL, STEP = 16, 58, 100

    def __init__(self):
        super().__init__()
        self.length, self.start, self.end, self.at = 0, 0, 0, 0
        self.pictures, self.grab, self.off, self.over, self.last = {}, None, 0.0, None, "start"
        self.count = 1
        self.setFixedHeight(self.TALL + 10)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        set_caption(self, "setAccessibleName", msg("Trim video"))

    def film(self):
        return QRectF(self.GRIP, 5, max(1, self.width() - 2 * self.GRIP), self.TALL)

    def x(self, ms):
        film = self.film()
        return film.left() + film.width() * (ms / self.length if self.length else 0)

    def ms(self, x):
        film = self.film()
        return round((x - film.left()) / film.width() * self.length)

    def set_picture(self, number, picture):
        self.pictures[number] = picture
        self.update()

    def part_at(self, x):
        """A grip is easy to take: a little outside and inside it too, when the two are not close together."""
        left, right = self.x(self.start), self.x(self.end)
        inside = min(6.0, max(0.0, (right - left) / 4))
        if left - self.GRIP - 8 <= x <= left + inside:
            return "start"
        if right - inside <= x <= right + self.GRIP + 8:
            return "end"
        return "at"

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or not self.length:
            return
        x = event.position().x()
        self.grab = self.part_at(x)
        self.off = x - self.x(getattr(self, self.grab)) if self.grab != "at" else 0.0
        if self.grab != "at":
            self.last = self.grab
        self.held.emit(True)
        if self.grab == "at":
            self.pull(x)

    def mouseMoveEvent(self, event):
        x = event.position().x()
        if self.grab:
            self.pull(x)
            return
        over = self.part_at(x) if self.length else None
        if over != self.over:
            self.over = over
            self.setCursor(Qt.CursorShape.SizeHorCursor if over in ("start", "end") else Qt.CursorShape.PointingHandCursor)
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.grab:
            self.grab = None
            self.held.emit(False)
            self.update()

    def leaveEvent(self, _event):
        self.over = None
        self.update()

    def pull(self, x):
        place = self.ms(x - self.off)
        if self.grab != "at":
            # In tenths of a second, as the numbers below; the video's very end counts as well.
            place = self.length if place >= self.length - self.STEP / 2 else round(place / self.STEP) * self.STEP
        self.moved.emit(self.grab, place)

    def keyPressEvent(self, event):
        way = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(event.key())
        if way is None or not self.length:
            super().keyPressEvent(event)
            return
        step = 1000 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else self.STEP
        self.moved.emit(self.last, getattr(self, self.last) + way * step)

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        film = self.film()
        p.fillRect(film, QColor(c["field"]))
        wide = film.width() / self.count
        for number, picture in self.pictures.items():
            box = QRectF(film.left() + number * wide, film.top(), wide, film.height())
            ratio = picture.devicePixelRatioF()
            take = QRectF((picture.width() - box.width() * ratio) / 2, (picture.height() - box.height() * ratio) / 2,
                          box.width() * ratio, box.height() * ratio)
            p.drawPixmap(box, picture, take)
        if not self.length:
            p.end()
            return
        left, right = self.x(self.start), self.x(self.end)
        veil = QColor(c["panel"])
        veil.setAlphaF(.72)
        p.fillRect(QRectF(film.left(), film.top(), left - film.left(), film.height()), veil)
        p.fillRect(QRectF(right, film.top(), film.right() - right, film.height()), veil)
        accent = QColor(c["accent"])
        p.fillRect(QRectF(left, film.top(), right - left, 3), accent)
        p.fillRect(QRectF(left, film.bottom() - 3, right - left, 3), accent)
        for name, x, outward in (("start", left - self.GRIP, True), ("end", right, False)):
            box = QRectF(x, film.top(), self.GRIP, film.height())
            shape = QPainterPath()
            shape.addRoundedRect(box, 4, 4)
            shape.addRect(box.adjusted(6, 0, 0, 0) if outward else box.adjusted(0, 0, -6, 0))
            shape.setFillRule(Qt.FillRule.WindingFill)
            p.fillPath(shape, QColor(c["accent_over"]) if name in (self.grab, self.over) else accent)
            p.setPen(QPen(QColor("white"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(box.center().x(), box.center().y() - 8), QPointF(box.center().x(), box.center().y() + 8))
        if self.hasFocus():
            p.setPen(QPen(QColor(c["ink"]), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            x = left - self.GRIP if self.last == "start" else right
            p.drawRect(QRectF(x, film.top(), self.GRIP, film.height()).adjusted(-1.5, -1.5, 1.5, 1.5))
        if self.start <= self.at <= self.end:
            x = max(left + 1.5, min(right - 1.5, self.x(self.at)))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 120))
            p.drawRoundedRect(QRectF(x - 2.5, 0, 5, self.height()), 2.5, 2.5)
            p.setBrush(QColor("white"))
            p.drawRoundedRect(QRectF(x - 1.5, 1, 3, self.height() - 2), 1.5, 1.5)
        p.end()


class TimeBox(NumberBox):
    """A time that can be typed (1:05.3) or stepped by a tenth of a second."""

    def __init__(self, name):
        super().__init__()
        self.setSingleStep(100)
        self.setKeyboardTracking(False)
        self.setCorrectionMode(QAbstractSpinBox.CorrectionMode.CorrectToNearestValue)
        self.setFixedWidth(124)
        self.setAccelerated(True)
        set_caption(self, "setAccessibleName", msg(name))

    def textFromValue(self, value):
        return trim.clock(value, True)

    def valueFromText(self, words):
        value = trim.read_clock(words)
        return self.value() if value is None else max(self.minimum(), min(self.maximum(), value))

    def validate(self, words, at):
        if any(sign not in "0123456789:., " for sign in words):
            return QValidator.State.Invalid, words, at
        return (QValidator.State.Acceptable if trim.read_clock(words) is not None else QValidator.State.Intermediate), words, at


class TrimWindow(ToolWindow):
    """`kept` after OK: [start, end], or None for the whole video."""
    failed = Signal(str)

    def __init__(self, parent, item):
        super().__init__(parent, "Trim video")
        self.path, self.wanted = str(item.get("path", "")), trim.part(item)
        self.kept, self.length = None, 0
        self.gone, self.seek_to, self.after, self.near, self.back = False, None, None, 0, 30
        self.clip = MotionClip(self.path, self, False)
        self.clip.frameChanged.connect(self.frame_came)
        self.clip.player.durationChanged.connect(lambda _ms: self.ready())
        self.clip.player.mediaStatusChanged.connect(lambda _state: self.ready())
        self.clip.player.playingChanged.connect(lambda _on: self.refresh())
        self.failed.connect(self.cannot)
        self.view = Picture(self.clip)
        self.view.tapped.connect(self.play_or_stop)
        self.body.addWidget(self.view, 1)
        self.strip = Strip()
        self.strip.moved.connect(self.place)
        self.strip.held.connect(self.hold)
        self.body.addWidget(self.strip)

        line = QHBoxLayout()
        line.setSpacing(8)
        self.play = PlayButton(self.play_or_stop)
        self.boxes = {name: TimeBox(words) for name, words in (("start", "Starts at"), ("end", "Ends at"))}
        self.lasts = QLabel()
        self.lasts.setObjectName("toolMuted")
        self.lasts.setAlignment(Qt.AlignmentFlag.AlignCenter)
        line.addWidget(self.play)
        line.addSpacing(6)
        for name, words in (("start", "Starts at"), ("end", "Ends at")):
            if name == "end":
                line.addWidget(self.lasts, 1)
            line.addWidget(localized_widget(QLabel, msg(words)))
            line.addWidget(self.boxes[name])
            self.boxes[name].valueChanged.connect(lambda value, name=name: self.place(name, value))
        self.body.addLayout(line)

        foot = QHBoxLayout()
        foot.setContentsMargins(0, 6, 0, 0)
        foot.setSpacing(8)
        self.whole = localized_widget(QPushButton, msg("Whole video"))
        self.whole.clicked.connect(lambda _=False: self.take_whole())
        cancel, self.done_button = localized_widget(QPushButton, msg("Cancel")), localized_widget(QPushButton, msg("OK"))
        self.done_button.setObjectName("primary")
        cancel.clicked.connect(lambda _=False: self.reject())
        self.done_button.clicked.connect(lambda _=False: self.take())
        foot.addWidget(self.whole)
        foot.addStretch()
        foot.addWidget(cancel)
        foot.addWidget(self.done_button)
        for button in (self.whole, cancel, self.done_button):
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.body.addLayout(foot)
        for keys, call in ((Qt.Key.Key_Space, self.play_or_stop), (Qt.Key.Key_Return, self.enter), (Qt.Key.Key_Enter, self.enter)):
            QShortcut(QKeySequence(keys), self, call)

        self.tick = QTimer(self)
        self.tick.setInterval(33)
        self.tick.timeout.connect(self.follow)
        self.wait = QTimer(self)                # behind the last picture there is only sound: look a little earlier
        self.wait.setSingleShot(True)
        self.wait.setInterval(400)
        self.wait.timeout.connect(self.earlier)
        self.again = QTimer(self)               # the hand was quicker than the video
        self.again.setSingleShot(True)
        self.again.setInterval(0)
        self.again.timeout.connect(self.catch_up)
        self.pictures = Pictures(self.path, self)
        self.pictures.came.connect(self.strip.set_picture)
        self.finished.connect(lambda _result: self.leave())
        self.refresh()
        self.strip.setFocus()

    # ----- the video ---------------------------------------------------------------------------------
    def ready(self):
        """Once the file is open: its length, the part chosen before, and the small pictures."""
        from PySide6.QtMultimedia import QMediaPlayer
        player = self.clip.player
        if self.length or player.duration() <= 0 or player.mediaStatus() in (QMediaPlayer.MediaStatus.NoMedia, QMediaPlayer.MediaStatus.LoadingMedia):
            return
        if not player.hasVideo() or not player.isSeekable():
            self.cannot()
            return
        self.length = player.duration()
        start, end = self.wanted or (0, self.length)
        if start > self.length - trim.LEAST:
            start, end = 0, self.length
        self.strip.length = self.length
        self.strip.start, self.strip.end = start, min(end, self.length)
        for box in self.boxes.values():
            box.blockSignals(True)
            box.setRange(0, self.length)
            box.blockSignals(False)
        film, ratio = self.strip.film(), self.devicePixelRatioF()
        self.strip.count = max(1, round(film.width() / (film.height() * 16 / 9)))
        size = QSize(round(film.width() / self.strip.count * ratio) + 2, round(film.height() * ratio) + 2)
        self.pictures.came.disconnect()
        self.pictures.came.connect(lambda number, picture: (picture.setDevicePixelRatio(ratio), self.strip.set_picture(number, picture)))
        self.pictures.ask([round(self.length * (n + .5) / self.strip.count) for n in range(self.strip.count)], size)
        self.limit()
        player.pause()                          # a player at rest gives no pictures
        self.show_at(start, "start")
        self.refresh()

    def cannot(self, _why=""):
        if self.length and not self.clip.frame.isNull():
            return
        self.view.words = str(msg("This video could not be opened."))
        self.pictures.stop()
        self.length = 0
        self.refresh()

    def limit(self):
        self.clip.first, self.clip.last = self.strip.start, self.strip.end if self.strip.end < self.length else None

    def show_at(self, ms, what="at"):
        """Shows the picture at this place. While one is on its way, only the newest wish is kept."""
        if self.gone:
            return
        self.after, self.back = what, 30
        if self.seek_to is not None:
            self.near = ms
            return
        self.near, self.seek_to = ms, ms
        self.clip.seek(ms)
        self.wait.start()

    def frame_came(self):
        if self.seek_to is not None:
            asked, self.seek_to = self.seek_to, None
            self.wait.stop()
            if self.near != asked:
                self.again.start()
        self.view.update()

    def catch_up(self):
        if self.seek_to is None and not self.clip.playing():
            self.show_at(self.near, self.after)

    def earlier(self):
        asked, self.seek_to = self.seek_to, None
        if asked is None or self.clip.playing():
            return
        if self.near != asked:
            self.show_at(self.near, self.after)
        elif self.length and asked > self.strip.start and self.back < 10000:
            back = self.back
            self.show_at(max(self.strip.start, asked - back), self.after)
            self.back = back * 4

    def play_or_stop(self):
        if not self.length:
            return
        self.seek_to = None
        self.wait.stop()
        if not self.clip.playing() and not self.strip.start <= self.strip.at < self.strip.end - 60:
            self.clip.over = True               # from the start again
        self.clip.toggle()
        self.refresh()

    def follow(self):
        """The white line goes with the video."""
        self.strip.at = max(self.strip.start, min(self.strip.end, self.clip.position()))
        self.strip.update()

    # ----- the hand ----------------------------------------------------------------------------------
    def hold(self, on):
        if on and self.clip.playing():
            self.clip.player.pause()

    def place(self, what, ms):
        if not self.length:
            return
        if self.clip.playing():
            self.clip.player.pause()
        strip = self.strip
        if what == "start":
            strip.start = max(0, min(strip.end - trim.LEAST, ms))
            strip.at = strip.start
        elif what == "end":
            strip.end = min(self.length, max(strip.start + trim.LEAST, ms))
            strip.at = strip.end
        else:
            strip.at = max(strip.start, min(strip.end, ms))
        if what != "at":
            strip.last = what
        self.limit()
        # The end shows the last picture that is still seen, not the first one that is cut.
        self.show_at(min(strip.at, strip.end - 1), what)
        self.refresh()

    def take_whole(self):
        self.strip.start, self.strip.end = 0, self.length
        self.place("start", 0)

    def refresh(self):
        strip, there = self.strip, self.length > 0
        for name, box in self.boxes.items():
            box.setEnabled(there)
            box.blockSignals(True)
            box.setValue(getattr(strip, name))
            box.blockSignals(False)
        self.lasts.setText(str(msg("{0}: {1}", msg("Length"), trim.clock(strip.end - strip.start, True))) if there else "")
        self.whole.setEnabled(there and trim.tidy(strip.start, strip.end, self.length) is not None)
        self.done_button.setEnabled(there)
        self.play.setEnabled(there)
        self.play.setChecked(self.clip.playing())
        self.tick.start() if self.clip.playing() else self.tick.stop()
        if there and self.clip.over:
            strip.at = strip.end
        self.view.update()
        strip.update()

    # ----- the end -----------------------------------------------------------------------------------
    def enter(self):
        """Enter takes over a time being typed first; the next one closes the window."""
        for box in self.boxes.values():
            if box.hasFocus():
                box.interpretText()
                self.strip.setFocus()
                return
        self.take()

    def take(self):
        if not self.length:
            return
        for box in self.boxes.values():
            box.interpretText()
        self.kept = trim.tidy(self.strip.start, self.strip.end, self.length)
        self.accept()

    def leave(self):
        self.gone = True                        # nothing asks the video for a picture any more
        self.tick.stop()
        self.wait.stop()
        self.again.stop()
        self.pictures.dispose()
        self.clip.dispose()


def ask(parent, item):
    """(True, the part) after OK, (False, None) otherwise. The part is None for the whole video."""
    window = TrimWindow(parent, item)
    took = bool(window.exec())
    kept = window.kept
    window.deleteLater()
    return took, kept
