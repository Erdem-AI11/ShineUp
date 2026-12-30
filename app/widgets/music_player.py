"""Music during a show: the presentation's playlist window and the bar for a slide's own music.

The playlist window is as large as one pulls it: a list with the keys at its foot, or, as the mini player, a strip
of two lines that stays above other windows. All in the "Atölye" greys of the window it belongs to (app/design.py)."""
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QDialog, QFrame, QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate, QWidget

from app.core import msg, set_caption
from app.design import CORNER, NAME, NOTE, SCROLL, SMALL, face, tokens
from app.widgets.value_bar import ValueBar


def transport_icon(kind, color, size=20, badge=""):
    """Play, pause, previous, next, skip 10 s, repeat, mini player, volume, close, level and note marks."""
    ratio = 2
    pix = QPixmap(size * ratio, size * ratio)
    pix.setDevicePixelRatio(ratio)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 24, size / 24)
    ink = QColor(color)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(ink)

    def triangle(x0, x1, top=5.5, bottom=18.5):
        path = QPainterPath(QPointF(x0, top))
        path.lineTo(x1, 12)
        path.lineTo(x0, bottom)
        path.closeSubpath()
        p.drawPath(path)

    if kind == "play":
        triangle(8, 19)
    elif kind == "pause":
        p.drawRoundedRect(QRectF(6.5, 5.5, 4, 13), 1.2, 1.2)
        p.drawRoundedRect(QRectF(13.5, 5.5, 4, 13), 1.2, 1.2)
    elif kind == "next":
        triangle(5.5, 15.5, 6.5, 17.5)
        p.drawRoundedRect(QRectF(15.5, 6.5, 2.6, 11), 1, 1)
    elif kind == "previous":
        p.save()
        p.translate(24, 0)
        p.scale(-1, 1)
        triangle(5.5, 15.5, 6.5, 17.5)
        p.drawRoundedRect(QRectF(15.5, 6.5, 2.6, 11), 1, 1)
        p.restore()
    elif kind in ("volume", "muted"):
        speaker = QPainterPath(QPointF(4, 9.5))
        for x, y in ((7.5, 9.5), (12, 5.5), (12, 18.5), (7.5, 14.5), (4, 14.5)):
            speaker.lineTo(x, y)
        speaker.closeSubpath()
        p.drawPath(speaker)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(ink, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        if kind == "muted":
            p.drawLine(QPointF(15, 9.5), QPointF(20, 14.5))
            p.drawLine(QPointF(20, 9.5), QPointF(15, 14.5))
        else:
            p.drawArc(QRectF(10.5, 8.5, 6, 7), -60 * 16, 120 * 16)
            p.drawArc(QRectF(10, 5.5, 10, 13), -60 * 16, 120 * 16)
    elif kind in ("back10", "forward10"):
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(ink, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        if kind == "forward10":
            p.translate(24, 0)
            p.scale(-1, 1)
        # an open circle, its arrow at the top pointing the way the time goes
        p.drawArc(QRectF(2.5, 2.5, 19, 19), 90 * 16, 290 * 16)
        p.drawPolyline([QPointF(14.6, 0.6), QPointF(12, 2.5), QPointF(14.6, 4.6)])
        if kind == "forward10":
            p.scale(-1, 1)
            p.translate(-24, 0)
        font = p.font()
        font.setPixelSize(7)
        font.setBold(True)
        p.setFont(font)
        p.setPen(ink)
        p.drawText(QRectF(5, 7.5, 14, 9), Qt.AlignmentFlag.AlignCenter, "10")
    elif kind == "repeat":
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(ink, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline([QPointF(2.5, 12.5), QPointF(2.5, 8.5), QPointF(5, 5.5), QPointF(19.5, 5.5)])
        p.drawPolyline([QPointF(17, 3), QPointF(19.5, 5.5), QPointF(17, 8)])
        p.drawPolyline([QPointF(21.5, 11.5), QPointF(21.5, 15.5), QPointF(19, 18.5), QPointF(4.5, 18.5)])
        p.drawPolyline([QPointF(7, 16), QPointF(4.5, 18.5), QPointF(7, 21)])
        if badge:
            font = p.font()
            font.setPixelSize(9)
            font.setBold(True)
            p.setFont(font)
            p.setPen(ink)
            p.drawText(QRectF(6, 6.5, 12, 11), Qt.AlignmentFlag.AlignCenter, badge)
    elif kind in ("mini", "expand"):
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(ink, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawRoundedRect(QRectF(3, 5, 18, 14), 2.5, 2.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ink)
        if kind == "mini":
            p.drawRoundedRect(QRectF(12, 12, 7, 5), 1.2, 1.2)
        else:
            p.drawRoundedRect(QRectF(5, 7, 14, 10), 1.5, 1.5)
    elif kind == "close":
        p.setPen(QPen(ink, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
        p.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))
    elif kind == "playing":                 # three bars of a level meter: this one is on
        for x, tall in ((5, 8), (10.5, 14), (16, 10)):
            p.drawRoundedRect(QRectF(x, 19 - tall, 3.2, tall), .8, .8)
    else:   # a note
        p.setPen(QPen(ink, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(15, 5), QPointF(15, 16))
        p.drawLine(QPointF(15, 5), QPointF(19.5, 6.8))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(9, 14, 7, 5.5))
    p.end()
    return QIcon(pix)


def clock(ms):
    seconds = max(0, int(ms or 0)) // 1000
    minutes, seconds = divmod(seconds, 60)
    return f"{minutes}:{seconds:02d}"


SOUNDS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".opus", ".wma", ".aif", ".aiff", ".mp4", ".webm"}


def track_name(track):
    """A track's name as people say it: without the file's ending."""
    name = str(track.get("name") or Path(str(track.get("path", ""))).name)
    return name[:-len(Path(name).suffix)] if Path(name).suffix.lower() in SOUNDS else name


def light_of(widget):
    """Whether the app is in its light theme: a show on one screen has none of its own, its editor has."""
    for one in (widget, getattr(widget, "editor", None)):
        if hasattr(one, "_theme_is_light"):
            return bool(one._theme_is_light)
    return False


class MusicKey(QAbstractButton):
    """A symbol to press: bare, or `main` on the accent. Checked, its symbol takes the accent."""

    def __init__(self, parent, kind, caption, action, main=False, side=34):
        super().__init__(parent)
        self.kind, self.main, self.badge = kind, main, ""
        self.setFixedSize(side, side)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.tell(caption)
        self.clicked.connect(lambda _=False: action())

    def tell(self, caption):
        set_caption(self, "setToolTip", msg(caption))
        set_caption(self, "setAccessibleName", msg(caption))

    def turn_into(self, kind):
        if kind != self.kind:
            self.kind = kind
            self.update()

    def paintEvent(self, _event):
        c, p, box = tokens(self), QPainter(self), QRectF(self.rect())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        over = self.isEnabled() and (self.underMouse() or self.isDown())
        fill = c["accent_over" if over else "accent"] if self.main else c["field_over"] if over else None
        p.setOpacity(1 if self.isEnabled() else .4)
        if fill:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(fill))
            p.drawRoundedRect(box, CORNER, CORNER)
        if self.hasFocus():
            p.setPen(QPen(QColor(c["ink"] if self.main else c["mark"]), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), CORNER, CORNER)
        side = 22 if self.main else 20
        ink = "#ffffff" if self.main else c["accent"] if self.isChecked() else c["ink"]
        picture = transport_icon(self.kind, ink, side, self.badge).pixmap(QSize(side, side), self.devicePixelRatioF())
        p.drawPixmap(QPointF((box.width() - side) / 2, (box.height() - side) / 2), picture)
        p.end()


class Line(QWidget):
    """One line of words, shortened with … when its place is too narrow; whole in its tooltip then."""

    def __init__(self, parent, size, strong=False, colour="ink", align=Qt.AlignmentFlag.AlignLeft):
        super().__init__(parent)
        self.words, self.shape, self.colour, self.align = "", (size, strong), colour, align

    def text(self):
        return self.words

    def setText(self, words):
        words = str(words)
        if words != self.words:
            self.words = words
            self.setAccessibleName(words)
            self.fit()
            self.update()

    def needed(self):
        return round(QFontMetricsF(face(*self.shape)).horizontalAdvance(self.words) + 1.5)

    def fit(self):
        self.setToolTip(self.words if self.needed() > self.width() else "")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setFont(face(*self.shape))
        p.setPen(QColor(tokens(self)[self.colour]))
        words = QFontMetricsF(p.font()).elidedText(self.words, Qt.TextElideMode.ElideRight, self.width())
        p.drawText(QRectF(self.rect()), self.align | Qt.AlignmentFlag.AlignVCenter, words)
        p.end()


class Transport(QWidget):
    """The name of what plays, its seek line, the keys and the volume for one QMediaPlayer, laid out for its width.

    `shape`: "full" (three lines, in the playlist window), "mini" (two lines) or "bar" (one line, on the live desk)."""
    TALL = {"full": 112, "mini": 66, "bar": 44}

    def __init__(self, parent=None, shape="bar"):
        super().__init__(parent)
        self.player = self.output = None
        self.volume_value = self.volume_before_mute = 70
        self.title = Line(self, SMALL, True)
        self.count = Line(self, NOTE, False, "muted", Qt.AlignmentFlag.AlignRight)
        self.position = Line(self, NOTE, False, "muted")
        self.length = Line(self, NOTE, False, "muted", Qt.AlignmentFlag.AlignRight)
        key = lambda kind, words, action, **more: MusicKey(self, kind, words, action, **more)
        nothing = lambda: None
        self.play = key("play", "Play / pause", nothing, main=True, side=40)
        self.previous = key("previous", "Previous", nothing)
        self.next = key("next", "Next", nothing)
        self.back = key("back10", "Back 10 seconds", lambda: self.skip(-10000))
        self.forward = key("forward10", "Forward 10 seconds", lambda: self.skip(10000))
        self.repeat = key("repeat", "Repeat: off", nothing)
        self.repeat.setCheckable(True)
        self.speaker = key("volume", "Mute", self.toggle_mute)
        self.seek = ValueBar(parent=self)
        self.seek.setEnabled(False)
        set_caption(self.seek, "setAccessibleName", msg("Seek"))
        self.seek.sliderMoved.connect(self.jump)
        self.seek.sliderReleased.connect(lambda: self.jump(self.seek.value()))
        self.volume = ValueBar(parent=self)
        self.volume.setRange(0, 100)
        set_caption(self.volume, "setAccessibleName", msg("Volume"))
        set_caption(self.volume, "setToolTip", msg("Volume"))
        self.volume.valueChanged.connect(self.set_volume)
        self.volume.setValue(70)
        self.set_shape(shape)
        self.refresh()

    # ----- places -------------------------------------------------------------------------------------------------
    def set_shape(self, shape):
        self.shape = shape
        self.title.shape = (NAME if shape == "full" else SMALL, True)
        self.play.setFixedSize(*[{"full": 44, "mini": 34, "bar": 36}[shape]] * 2)
        self.setFixedHeight(self.TALL[shape])
        self.arrange()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        wide, shape, seen = self.width(), self.shape, set()

        def put(part, x, y, w=None, h=None):
            seen.add(part)
            if w is None:
                part.move(round(x), round(y - part.height() / 2))
                return x + part.width()
            part.setGeometry(round(x), round(y - h / 2), max(0, round(w)), h)
            return x + w

        def time_line(left, right, y):
            put(self.position, left, y, 34, 20)
            put(self.length, right - 34, y, 34, 20)
            put(self.seek, left + 38, y, right - left - 76, 22)
        if shape == "full":
            count = self.count.needed() + 12 if self.count.text() else 0
            put(self.title, 0, 12, wide - count, 24)
            if count:
                put(self.count, wide - count, 12, count, 24)
            time_line(0, wide, 43)
            y, tens = 88, wide >= 400
            keys = [self.back, self.previous, self.play, self.next, self.forward] if tens else [self.previous, self.play, self.next]
            across = sum(key.width() for key in keys) + 6 * (len(keys) - 1)
            x = (wide - across) / 2
            put(self.repeat, -7, y)
            for key in keys:
                x = put(key, x, y) + 6
            room = min(150, wide - x - 34 - 14)
            if room < 50:
                room = -7                                  # no room for its line: the key alone, in the corner
            else:
                put(self.volume, wide - room, y, room, 22)
            put(self.speaker, wide - room - (38 if room > 0 else 34), y)
        elif shape == "mini":
            put(self.title, 0, 12, wide - 70, 22)           # the window's own two keys stand beside it
            x = -5
            for key in (self.previous, self.play, self.next):
                x = put(key, x, 47) + 4
            put(self.speaker, wide - 28, 47)
            time_line(x + 6, wide - 34, 47)
        else:
            x = put(self.play, 0, 22) + 10
            named = min(self.title.needed(), max(70, wide * .26))
            x = put(self.title, x, 22, named, 22) + 12
            right = wide
            if wide >= 560:
                put(self.volume, right - 90, 22, 90, 22)
                right -= 94
            put(self.speaker, right - 34, 22)
            time_line(x, right - 40, 22)
        for part in (self.title, self.count, self.position, self.length, self.seek, self.volume, self.play, self.previous, self.next,
                     self.back, self.forward, self.repeat, self.speaker):
            part.setVisible(part in seen)

    def name(self, words, count=""):
        self.title.setText(words)
        self.count.setText(count)
        self.arrange()

    # ----- the player ----------------------------------------------------------------------------------------------
    def skip(self, delta):
        player = self.player
        if player is not None and player.isSeekable():
            player.setPosition(max(0, min(player.duration(), player.position() + delta)))

    def toggle_mute(self):
        if self.volume.value() > 0:
            self.volume_before_mute = self.volume.value()
            self.volume.setValue(0)
        else:
            self.volume.setValue(self.volume_before_mute or 70)

    def set_repeat(self, count):
        """0: no repeat, 1 or 2: the track plays that many more times."""
        self.repeat.setChecked(bool(count))
        self.repeat.badge = str(count) if count else ""
        self.repeat.tell({0: "Repeat: off", 1: "Repeat once more", 2: "Repeat twice more"}[count])
        self.repeat.update()

    def attach(self, player, output):
        if player is self.player:
            return
        self.player, self.output = player, output
        player.positionChanged.connect(self.refresh)
        player.durationChanged.connect(self.refresh)
        player.seekableChanged.connect(self.refresh)
        player.playingChanged.connect(self.show_playing)
        self.set_volume(self.volume.value())

    def show_playing(self, playing):
        self.play.turn_into("pause" if playing else "play")

    def set_volume(self, value):
        self.volume_value = value
        self.speaker.turn_into("muted" if value == 0 else "volume")
        self.speaker.tell("Unmute" if value == 0 else "Mute")
        if self.output is not None:
            self.output.setVolume(value / 100)

    def jump(self, position):
        if self.player is not None and self.player.isSeekable():
            self.player.setPosition(position)

    def refresh(self, *_):
        player = self.player
        position, duration = (player.position(), max(0, player.duration())) if player is not None else (0, 0)
        self.seek.setEnabled(duration > 0 and player.isSeekable())
        if not self.seek.isSliderDown():
            self.seek.blockSignals(True)
            self.seek.setRange(0, duration)
            self.seek.setValue(position)
            self.seek.blockSignals(False)
            self.seek.update()
        self.position.setText(clock(position))
        self.length.setText(clock(duration))

    def reset(self):
        self.refresh()
        self.show_playing(False)


# ----- the list -----------------------------------------------------------------------------------------------------
class Lengths(QObject):
    """How long tracks are, read from the files one after the other, without a sound. Known ones are kept."""
    found = Signal(str, int)            # the file, milliseconds
    known = {}

    def __init__(self, parent):
        super().__init__(parent)
        self.waiting, self.now, self.player = [], None, None
        self.late = QTimer(self)
        self.late.setSingleShot(True)
        self.late.setInterval(3000)                     # a file that says nothing does not hold up the others
        self.late.timeout.connect(self.following)

    @classmethod
    def of(cls, path):
        try:
            return cls.known.get((str(path), Path(path).stat().st_mtime_ns))
        except OSError:
            return None

    def ask(self, paths):
        self.waiting += [str(path) for path in paths if self.of(path) is None and Path(path).is_file()]
        if self.waiting and self.now is None:
            QTimer.singleShot(0, self, self.following)

    def following(self):
        self.late.stop()
        if not self.waiting:
            self.stop()
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtMultimedia import QMediaPlayer
        if self.player is None:
            self.player = QMediaPlayer(self)            # with no output: it can not be heard
            self.player.mediaStatusChanged.connect(self.read)
        self.now = self.waiting.pop(0)
        self.late.start()
        self.player.setSource(QUrl.fromLocalFile(self.now))

    def read(self, status):
        from PySide6.QtMultimedia import QMediaPlayer
        if self.now is None or status not in (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.InvalidMedia):
            return
        path, long = self.now, max(0, self.player.duration())
        if long:
            try:
                self.known[(path, Path(path).stat().st_mtime_ns)] = long
            except OSError:
                pass
            self.found.emit(path, long)
        QTimer.singleShot(0, self, self.following)

    def stop(self):
        self.late.stop()
        self.waiting, self.now = [], None
        if self.player is not None:
            self.player.deleteLater()
            self.player = None


class TrackRows(QStyledItemDelegate):
    """A track's row: its number (or a level mark while it is the one that plays), its name and how long it is."""
    TALL, LEFT, RIGHT = 38, 40, 52

    def __init__(self, view, current):
        super().__init__(view)
        self.view, self.current = view, current         # current(): the row that plays, or -1

    def sizeHint(self, _option, _index):
        return QSize(100, self.TALL)

    def mark(self, row, _over):
        """The symbol in the number's place, or None for the number."""
        return "playing" if row == self.current() else None

    def paint(self, p, option, index):
        c, row, box = tokens(self.view), index.row(), QRectF(option.rect)
        over, chosen = bool(option.state & QStyle.StateFlag.State_MouseOver), bool(option.state & QStyle.StateFlag.State_Selected)
        plays = row == self.current()
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if over or chosen or plays:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c["field"]))
            p.drawRoundedRect(box.adjusted(0, 1, 0, -1), CORNER, CORNER)
        mark = self.mark(row, over or chosen)
        place = QRectF(box.x(), box.y(), self.LEFT, box.height())
        if mark:
            picture = transport_icon(mark, c["accent"] if plays else c["ink"], 18).pixmap(QSize(18, 18), self.view.devicePixelRatioF())
            p.drawPixmap(QPointF(place.center().x() - 9, place.center().y() - 9), picture)
        else:
            p.setFont(face(NOTE))
            p.setPen(QColor(c["muted"]))
            p.drawText(place, Qt.AlignmentFlag.AlignCenter, str(row + 1))
        right = self.end(p, c, row, box, over or chosen)
        p.setFont(face(SMALL, plays))
        p.setPen(QColor(c["ink"]))
        room = QRectF(box.x() + self.LEFT + 2, box.y(), right - box.x() - self.LEFT - 10, box.height())
        words = QFontMetricsF(p.font()).elidedText(index.data(), Qt.TextElideMode.ElideRight, room.width())
        p.drawText(room, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, words)
        p.restore()

    def end(self, p, c, row, box, _over):
        """The row's right end; gives where it begins."""
        path = self.view.item(row).data(Qt.ItemDataRole.UserRole + 1)
        long = Lengths.of(path) if path else None
        if long:
            p.setFont(face(NOTE))
            p.setPen(QColor(c["muted"]))
            p.drawText(QRectF(box.right() - self.RIGHT - 10, box.y(), self.RIGHT, box.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, clock(long))
        return box.right() - self.RIGHT


def list_style():
    return "QListWidget {background:transparent;border:0;padding:0;outline:0;} QListWidget::item {padding:0;}" + SCROLL


def dress_list(rows, name):
    rows.setMouseTracking(True)
    rows.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover)
    rows.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    rows.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
    rows.setStyleSheet(list_style())
    rows.setFrameShape(QFrame.Shape.NoFrame)
    set_caption(rows, "setAccessibleName", msg(name))


class PlaylistPlayer(QDialog):
    """The presentation's music in a window of its own, to keep beside the show (or on the other screen)."""
    FULL_SIZE, LEAST = (460, 560), (340, 300)
    MINI_SIZE, MINI_LEAST, MINI_MOST = (440, 90), 320, 900
    EDGE, HEAD = 7, 46

    def __init__(self, parent, tracks, folder, light=None):
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        from app.widgets.media import SlideMusic
        self._theme_is_light = light_of(parent) if light is None else light
        self.tracks = [dict(t) for t in tracks if t and t.get("path")]
        self.folder = Path(folder) if folder else None
        self.setObjectName("playlistPlayer")
        set_caption(self, "setWindowTitle", msg("Presentation music"))
        self.setMouseTracking(True)
        self.repeat_count = 0          # 0, 1 or 2 more plays of each track
        self.repeats_left = 0
        self.compact, self.full_size, self.mini_width = False, QSize(*self.FULL_SIZE), self.MINI_SIZE[0]
        self.audio = SlideMusic(self)
        self.audio.failed.connect(self.failed)
        self.index = -1
        self.heading = Line(self, NAME, True)
        self.heading.setText(msg("Presentation music"))
        self.heading.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.rows = QListWidget(self)
        dress_list(self.rows, "Presentation music")
        self.rows.setItemDelegate(TrackRows(self.rows, lambda: self.index))
        for track in self.tracks:
            item = QListWidgetItem(track_name(track))
            item.setToolTip(track_name(track))
            item.setData(Qt.ItemDataRole.UserRole + 1, self.file_of(track))
            self.rows.addItem(item)
        self.rows.itemActivated.connect(lambda item: self.start(self.rows.row(item)))
        self.rows.itemClicked.connect(lambda item: self.start(self.rows.row(item)))
        self.transport = Transport(self, "full")
        self.transport.play.clicked.connect(lambda _=False: self.toggle())
        self.transport.previous.clicked.connect(lambda _=False: self.step(-1))
        self.transport.next.clicked.connect(lambda _=False: self.step(1))
        self.transport.repeat.clicked.connect(lambda _=False: self.cycle_repeat())
        self.now = self.transport.title
        for part in (self.rows, self.transport):          # not the arrows of the window's edges
            part.setCursor(Qt.CursorShape.ArrowCursor)
        self.mini = MusicKey(self, "mini", "Mini player", self.toggle_mini, side=30)
        self.cross = MusicKey(self, "close", "Close", self.reject, side=30)
        self.lengths = Lengths(self)
        self.lengths.found.connect(lambda *_: self.rows.viewport().update())
        self.tell_now(msg("Choose a track to play"))
        self.refresh_steps()
        self.setMinimumSize(*self.LEAST)
        self.resize(self.full_size)

    def file_of(self, track):
        from app.widgets.media import music_path
        try:
            return str(music_path(track, self.folder))
        except ValueError:
            return ""

    def restyle(self, light):
        self._theme_is_light = bool(light)
        for part in (self, *self.findChildren(QWidget)):
            part.update()

    # ----- the window: its places, its edges and its two sizes --------------------------------------------------------
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        wide, tall, side = self.width(), self.height(), 14 if self.compact else 18
        self.heading.setVisible(not self.compact)
        self.rows.setVisible(not self.compact)
        top = 8 if self.compact else 10
        self.cross.move(wide - side - 24, top)
        self.mini.move(wide - side - 56, top)
        self.cross.raise_()
        self.mini.raise_()
        if self.compact:
            self.transport.setGeometry(side, 11, wide - 2 * side, self.transport.height())
            return
        self.heading.setGeometry(side, 12, wide - 2 * side - 66, 26)
        foot = tall - 14 - self.transport.height()
        self.transport.setGeometry(side, foot, wide - 2 * side, self.transport.height())
        self.rows.setGeometry(side - 8, self.HEAD, wide - 2 * side + 16, max(0, foot - self.HEAD - 13))

    def paintEvent(self, _event):
        c, p, box = tokens(self), QPainter(self), QRectF(self.rect())
        p.fillRect(box, QColor(c["panel"]))
        if not self.compact:
            p.fillRect(QRectF(18, self.transport.y() - 8, box.width() - 36, 1), QColor(c["rule"]))
        p.setPen(QPen(QColor(c["rule"]), 1))
        p.drawRect(box.adjusted(.5, .5, -.5, -.5))
        p.end()

    def showEvent(self, event):
        super().showEvent(event)
        from app.message_style import round_corners
        round_corners(self)
        self.lengths.ask([self.file_of(track) for track in self.tracks])

    def edges_at(self, spot):
        edges, room = Qt.Edge(0), self.EDGE
        if spot.x() < room:
            edges |= Qt.Edge.LeftEdge
        elif spot.x() >= self.width() - room:
            edges |= Qt.Edge.RightEdge
        if not self.compact and spot.y() < room:
            edges |= Qt.Edge.TopEdge
        elif not self.compact and spot.y() >= self.height() - room:
            edges |= Qt.Edge.BottomEdge
        return edges

    def mouseMoveEvent(self, event):
        edges = self.edges_at(event.position()) if not event.buttons() else None
        if edges is not None:
            across, down = edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge), edges & (Qt.Edge.TopEdge | Qt.Edge.BottomEdge)
            falling = edges in (Qt.Edge.LeftEdge | Qt.Edge.TopEdge, Qt.Edge.RightEdge | Qt.Edge.BottomEdge)
            shape = Qt.CursorShape
            self.setCursor((shape.SizeFDiagCursor if falling else shape.SizeBDiagCursor) if across and down else
                           shape.SizeHorCursor if across else shape.SizeVerCursor if down else shape.ArrowCursor)
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        window = self.windowHandle()
        if event.button() == Qt.MouseButton.LeftButton and window is not None:
            edges = self.edges_at(event.position())
            if edges:
                window.startSystemResize(edges)
            elif self.compact or event.position().y() < self.HEAD:
                window.startSystemMove()
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and (self.compact or event.position().y() < self.HEAD):
            self.toggle_mini()

    def toggle_mini(self):
        """A small strip with just what is playing and the keys, kept above other windows; and back."""
        geometry, visible = self.geometry(), self.isVisible()
        if self.compact:
            self.mini_width = self.width()
        else:
            self.full_size = self.size()
        self.compact = not self.compact
        self.mini.turn_into("expand" if self.compact else "mini")
        self.mini.tell("Full player" if self.compact else "Mini player")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.compact)
        self.transport.set_shape("mini" if self.compact else "full")
        tall = self.MINI_SIZE[1]
        self.setMinimumSize(*((self.MINI_LEAST, tall) if self.compact else self.LEAST))
        self.setMaximumSize(*((self.MINI_MOST, tall) if self.compact else (16777215, 16777215)))
        size = QSize(self.mini_width, tall) if self.compact else self.full_size
        self.resize(size)
        self.arrange()
        # The corner nearest to the screen's own corner stays where it was, and all of the window on the screen.
        room = self.screen().availableGeometry()
        x = geometry.right() - size.width() + 1 if geometry.center().x() > room.center().x() else geometry.x()
        y = geometry.bottom() - size.height() + 1 if geometry.center().y() > room.center().y() else geometry.y()
        self.move(max(room.left(), min(room.right() - size.width() + 1, x)), max(room.top(), min(room.bottom() - size.height() + 1, y)))
        if visible:
            self.show()

    # ----- playing --------------------------------------------------------------------------------------------------
    def cycle_repeat(self):
        self.repeat_count = (self.repeat_count + 1) % 3
        self.repeats_left = self.repeat_count
        self.transport.set_repeat(self.repeat_count)

    def tell_now(self, words):
        self.transport.name(words, f"{self.index + 1} / {len(self.tracks)}" if self.index >= 0 else "")

    def failed(self, message):
        self.tell_now(message)

    def start(self, index):
        if not 0 <= index < len(self.tracks):
            return
        from app.widgets.media import music_path
        track = self.tracks[index]
        self.index = index
        try:
            music_path(track, self.folder)
        except ValueError:
            self.failed(msg("This track can't be found."))
            return
        self.audio.key = None
        self.repeats_left = self.repeat_count
        self.audio.enter(("playlist", index), {**track, "autoplay": True, "loop": False}, self.folder)
        if self.audio.player is not None:
            first = self.transport.player is None
            self.transport.attach(self.audio.player, self.audio.output)
            if first:
                self.audio.player.mediaStatusChanged.connect(self.status_changed)
            self.audio.output.setVolume(self.transport.volume_value / 100)
            self.audio.player.play()
        self.rows.setCurrentRow(index)
        self.mark_playing()
        self.tell_now(track_name(track))
        self.refresh_steps()

    def status_changed(self, status):
        from PySide6.QtMultimedia import QMediaPlayer
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            if self.repeats_left > 0:
                self.repeats_left -= 1
                self.audio.player.setPosition(0)
                self.audio.player.play()
            elif self.index + 1 < len(self.tracks):
                self.start(self.index + 1)
            else:
                self.transport.show_playing(False)

    def mark_playing(self):
        self.rows.viewport().update()

    def refresh_steps(self):
        self.transport.previous.setEnabled(self.index > 0)
        self.transport.next.setEnabled(self.index + 1 < len(self.tracks))
        self.transport.play.setEnabled(bool(self.tracks))

    def step(self, delta):
        self.start(max(0, min(len(self.tracks) - 1, self.index + delta)))

    def toggle(self):
        if self.index < 0 or self.audio.player is None or self.audio.player.source().isEmpty():
            self.start(max(0, self.rows.currentRow()))
        else:
            self.audio.toggle()

    def is_playing(self):
        return bool(self.audio.player and self.audio.player.isPlaying())

    def stop(self):
        self.lengths.stop()
        self.audio.clear()
        self.transport.reset()

    def closeEvent(self, event):
        self.stop()
        super().closeEvent(event)

    def reject(self):
        self.stop()
        super().reject()


class SlideMusicBar(QWidget):
    """A slide's own music on the live desk while that slide is shown: one line, like the video's above it."""

    def __init__(self, parent=None):
        super().__init__(parent)
        from app.widgets.media import SlideMusic
        self.audio = SlideMusic(self)
        self.transport = Transport(self, "bar")
        self.transport.play.clicked.connect(lambda _=False: self.toggle())
        self.name = self.transport.title
        self.setFixedHeight(self.transport.height() + 4)
        set_caption(self, "setAccessibleName", msg("Slide music"))
        self.hide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.transport.setGeometry(8, 2, self.width() - 16, self.transport.height())

    @property
    def key(self):
        return self.audio.key

    def enter(self, key, track, folder):
        """Show and load a slide's music (None hides the bar and stops it)."""
        if key == self.audio.key:
            return
        self.audio.enter(key, track, folder)
        if not track or self.audio.player is None:
            self.transport.reset()
            self.hide()
            return
        self.transport.attach(self.audio.player, self.audio.output)
        self.transport.volume.setValue(max(0, min(100, int(track.get("volume", 70)))))
        self.audio.output.setVolume(self.transport.volume_value / 100)
        self.transport.name(track_name(track))
        self.transport.show_playing(self.audio.player.isPlaying())
        self.transport.refresh()
        self.show()

    def toggle(self):
        self.audio.toggle()

    def clear(self):
        self.audio.clear()
        self.transport.reset()
        self.hide()
