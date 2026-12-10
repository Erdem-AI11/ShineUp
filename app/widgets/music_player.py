"""Music during a show: the presentation's playlist window and the bar for a slide's own music.

Both look the same in the live control panel and in a show on one screen: a card with what is
playing, a round play button, previous / next, a seek line with the time, and the volume.
"""
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.core import msg

DARK = {"back": "#17181c", "card": "#202227", "ink": "#eceef2", "muted": "#9095a0", "line": "#33363d",
        "hover": "#2a2c32", "accent": "#7357D9", "accent_hi": "#8468e6", "pick": "#2e2740"}
LIGHT = {"back": "#f6f7f9", "card": "#ffffff", "ink": "#22252b", "muted": "#6b7079", "line": "#dcdfe4",
         "hover": "#eef0f3", "accent": "#7357D9", "accent_hi": "#8468e6", "pick": "#ece7fb"}


def palette_for(light):
    return LIGHT if light else DARK


def transport_icon(kind, color, size=20, badge=""):
    """Play, pause, previous, next, skip 10 s, repeat, mini player, volume and note marks."""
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
    elif kind in ("minus", "plus"):
        p.setPen(QPen(ink, 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(7, 12), QPointF(17, 12))
        if kind == "plus":
            p.drawLine(QPointF(12, 7), QPointF(12, 17))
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


def track_name(track):
    return str(track.get("name") or Path(str(track.get("path", ""))).name)


def _style(c):
    return f"""
        QWidget#musicTransport {{ background: transparent; }}
        QSlider {{ background: transparent; border: none; }}
        QLabel {{ background: transparent; color: {c['ink']}; }}
        QLabel#musicTitle {{ font-size: 13pt; font-weight: 600; }}
        QLabel#musicKicker {{ color: {c['muted']}; font-size: 8.5pt; font-weight: 600; letter-spacing: .4px; }}
        QLabel#musicNow {{ font-size: 10.5pt; font-weight: 600; }}
        QLabel#musicTime {{ color: {c['muted']}; font-size: 9pt; }}
        QListWidget#musicList {{ background: {c['card']}; color: {c['ink']}; border: 1px solid {c['line']};
            border-radius: 10px; padding: 4px; outline: 0; font-size: 10pt; }}
        QListWidget#musicList::item {{ padding: 7px 8px; border-radius: 7px; }}
        QListWidget#musicList::item:hover {{ background: {c['hover']}; }}
        QListWidget#musicList::item:selected {{ background: {c['pick']}; color: {c['ink']}; }}
        QToolButton#musicButton {{ background: transparent; border: none; border-radius: 17px; }}
        QToolButton#musicButton:hover {{ background: {c['hover']}; }}
        QToolButton#musicButton:disabled {{ background: transparent; }}
        QToolButton#musicButton:checked {{ background: {c['pick']}; }}
        QToolButton#musicPlay {{ background: {c['accent']}; border: none; border-radius: 24px; }}
        QToolButton#musicPlay:hover {{ background: {c['accent_hi']}; }}
        QToolButton#musicPlay:disabled {{ background: {c['line']}; }}
        QSlider::groove:horizontal {{ background: {c['line']}; height: 4px; border-radius: 2px; }}
        QSlider::sub-page:horizontal {{ background: {c['accent']}; height: 4px; border-radius: 2px; }}
        QSlider::add-page:horizontal {{ background: {c['line']}; height: 4px; border-radius: 2px; }}
        QSlider::handle:horizontal {{ background: {c['ink']}; width: 12px; height: 12px; margin: -4px 0;
            border-radius: 6px; }}
        QSlider::handle:horizontal:disabled {{ background: {c['line']}; }}
    """


class _Transport(QWidget):
    """Seek line, play button, 10 s back / forward and the volume for one QMediaPlayer.

    full: the playlist window's set, with previous / next, repeat and the mini player switch."""
    playRequested = Signal()
    previousRequested = Signal()
    nextRequested = Signal()
    repeatRequested = Signal()
    miniRequested = Signal()

    def __init__(self, colors, steps=False, parent=None, full=False):
        super().__init__(parent)
        self.setObjectName("musicTransport")
        self.c = colors
        self.player = self.output = None
        self.volume_value = 70
        self.volume_before_mute = 70
        rows = QVBoxLayout(self)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(8)
        seek_row = QHBoxLayout()
        seek_row.setSpacing(10)
        self.position = QLabel("0:00")
        self.position.setObjectName("musicTime")
        self.seek = QSlider(Qt.Orientation.Horizontal)
        self.seek.setAccessibleName(str(msg("Seek")))
        self.seek.setEnabled(False)
        self.seek.sliderMoved.connect(self.jump)
        self.seek.sliderReleased.connect(lambda: self.jump(self.seek.value()))
        self.length = QLabel("0:00")
        self.length.setObjectName("musicTime")
        seek_row.addWidget(self.position)
        seek_row.addWidget(self.seek, 1)
        seek_row.addWidget(self.length)
        rows.addLayout(seek_row)

        buttons = QHBoxLayout()
        buttons.setSpacing(4)
        self.previous = self.next = self.repeat = self.mini = None
        if full:
            buttons.addStretch(1)
            self.repeat = self._button("repeat", str(msg("Repeat: off")), self.repeatRequested.emit)
            self.repeat.setCheckable(True)
            buttons.addWidget(self.repeat)
            buttons.addSpacing(6)
        self.back = self._button("back10", str(msg("Back 10 seconds")), lambda: self.skip(-10000))
        buttons.addWidget(self.back)
        if steps:
            self.previous = self._button("previous", str(msg("Previous")), self.previousRequested.emit)
            buttons.addWidget(self.previous)
        self.play = QToolButton()
        self.play.setObjectName("musicPlay")
        self.play.setFixedSize(48, 48)
        self.play.setIconSize(QSize(22, 22))
        self.play.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play.setAccessibleName(str(msg("Play / pause")))
        self.play.setToolTip(str(msg("Play / pause")))
        self.play.clicked.connect(self.playRequested.emit)
        buttons.addSpacing(4)
        buttons.addWidget(self.play)
        buttons.addSpacing(4)
        if steps:
            self.next = self._button("next", str(msg("Next")), self.nextRequested.emit)
            buttons.addWidget(self.next)
        self.forward = self._button("forward10", str(msg("Forward 10 seconds")), lambda: self.skip(10000))
        buttons.addWidget(self.forward)
        if full:
            buttons.addSpacing(6)
            self.mini = self._button("mini", str(msg("Mini player")), self.miniRequested.emit)
            buttons.addWidget(self.mini)
            buttons.addStretch(1)
            rows.addLayout(buttons)
            volume_row = QHBoxLayout()
            volume_row.setSpacing(4)
            self.volume_box = volume_row
        else:
            buttons.addStretch(1)
            volume_row = buttons
        self.speaker = self._button("volume", str(msg("Mute")), self.toggle_mute)
        volume_row.addWidget(self.speaker)
        self.quieter = self._button("minus", str(msg("Quieter")), lambda: self.volume.setValue(self.volume.value() - 10))
        volume_row.addWidget(self.quieter)
        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setMinimumWidth(90)
        if not full:
            self.volume.setFixedWidth(110)
        self.volume.setAccessibleName(str(msg("Volume")))
        self.volume.setToolTip(str(msg("Volume")))
        self.volume.valueChanged.connect(self.set_volume)
        volume_row.addWidget(self.volume, 1 if full else 0)
        self.louder = self._button("plus", str(msg("Louder")), lambda: self.volume.setValue(self.volume.value() + 10))
        volume_row.addWidget(self.louder)
        self.volume_label = QLabel("70%")
        self.volume_label.setObjectName("musicTime")
        self.volume_label.setFixedWidth(36)
        self.volume_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        volume_row.addWidget(self.volume_label)
        rows.addLayout(volume_row if full else buttons)
        self.volume.setValue(70)
        self.show_playing(False)

    def _button(self, kind, tip, slot):
        button = QToolButton()
        button.setObjectName("musicButton")
        button.setFixedSize(36, 36)
        button.setIcon(transport_icon(kind, self.c["ink"]))
        button.setIconSize(QSize(20, 20))
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(slot)
        return button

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
        tips = {0: "Repeat: off", 1: "Repeat once more", 2: "Repeat twice more"}
        self.repeat.setChecked(bool(count))
        self.repeat.setIcon(transport_icon("repeat", self.c["accent"] if count else self.c["ink"], 20,
                                           str(count) if count else ""))
        self.repeat.setToolTip(str(msg(tips[count])))
        self.repeat.setAccessibleName(str(msg(tips[count])))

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
        self.play.setIcon(transport_icon("pause" if playing else "play", "#ffffff"))

    def set_volume(self, value):
        self.volume_value = value
        self.volume_label.setText(f"{value}%")
        self.speaker.setIcon(transport_icon("muted" if value == 0 else "volume", self.c["ink"]))
        self.speaker.setToolTip(str(msg("Unmute" if value == 0 else "Mute")))
        self.quieter.setEnabled(value > 0)
        self.louder.setEnabled(value < 100)
        if self.output is not None:
            self.output.setVolume(value / 100)

    def jump(self, position):
        if self.player is not None and self.player.isSeekable():
            self.player.setPosition(position)

    def refresh(self, *_):
        player = self.player
        if player is None:
            self.seek.setEnabled(False)
            self.position.setText("0:00")
            self.length.setText("0:00")
            return
        position, duration = player.position(), max(0, player.duration())
        self.seek.setRange(0, duration)
        self.seek.setEnabled(player.isSeekable() and duration > 0)
        if not self.seek.isSliderDown():
            self.seek.blockSignals(True)
            self.seek.setValue(position)
            self.seek.blockSignals(False)
        self.position.setText(clock(position))
        self.length.setText(clock(duration))

    def reset(self):
        self.seek.setRange(0, 0)
        self.refresh()
        self.show_playing(False)


class PlaylistPlayer(QDialog):
    """The presentation's music in its own small window, to keep beside the show (or on the other screen)."""

    def __init__(self, parent, tracks, folder, light=False):
        super().__init__(parent, Qt.WindowType.Tool)
        from app.widgets.media import SlideMusic
        self.tracks = [dict(t) for t in tracks if t and t.get("path")]
        self.folder = Path(folder) if folder else None
        self.c = palette_for(light)
        self.setObjectName("playlistPlayer")
        self.setWindowTitle(str(msg("Presentation music")))
        self.repeat_count = 0          # 0, 1 or 2 more plays of each track
        self.repeats_left = 0
        self.compact = False
        self.setStyleSheet(f"QDialog#playlistPlayer {{ background: {self.c['back']}; }}" + _style(self.c))
        self.audio = SlideMusic(self)
        self.audio.failed.connect(self.failed)
        self.index = -1
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        kicker = QLabel(str(msg("Presentation music")))
        kicker.setObjectName("musicKicker")
        layout.addWidget(kicker)
        self.now = QLabel(str(msg("Choose a track to play")))
        self.now.setObjectName("musicTitle")
        self.now.setMinimumWidth(10)
        layout.addWidget(self.now)
        self.rows = QListWidget()
        self.rows.setObjectName("musicList")
        self.rows.setIconSize(QSize(16, 16))
        for number, track in enumerate(self.tracks, 1):
            item = QListWidgetItem(f"{number}.  {track_name(track)}")
            item.setToolTip(track_name(track))
            self.rows.addItem(item)
        self.rows.itemActivated.connect(lambda item: self.start(self.rows.row(item)))
        self.rows.itemClicked.connect(lambda item: self.start(self.rows.row(item)))
        layout.addWidget(self.rows, 1)
        self.transport = _Transport(self.c, steps=True, full=True)
        self.transport.repeatRequested.connect(self.cycle_repeat)
        self.transport.miniRequested.connect(self.toggle_mini)
        self.transport.set_repeat(0)
        self.transport.playRequested.connect(self.toggle)
        self.transport.previousRequested.connect(lambda: self.step(-1))
        self.transport.nextRequested.connect(lambda: self.step(1))
        layout.addWidget(self.transport)
        self.kicker = kicker
        self.refresh_steps()
        self.setFixedSize(*self.FULL_SIZE)

    FULL_SIZE = (460, 600)
    MINI_SIZE = (460, 196)

    def cycle_repeat(self):
        self.repeat_count = (self.repeat_count + 1) % 3
        self.repeats_left = self.repeat_count
        self.transport.set_repeat(self.repeat_count)

    def toggle_mini(self):
        """A small strip with just what is playing and the buttons, kept above other windows."""
        self.compact = not self.compact
        self.rows.setVisible(not self.compact)
        self.kicker.setVisible(not self.compact)
        mini = self.transport.mini
        mini.setIcon(transport_icon("expand" if self.compact else "mini", self.c["ink"]))
        tip = str(msg("Full player" if self.compact else "Mini player"))
        mini.setToolTip(tip)
        mini.setAccessibleName(tip)
        geometry = self.geometry()
        visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.compact)
        width, height = self.MINI_SIZE if self.compact else self.FULL_SIZE
        self.setFixedSize(width, height)
        # Keep the bottom edge where it was, so the buttons stay under the pointer.
        self.move(geometry.x(), geometry.bottom() - height + 1)
        if visible:
            self.show()

    def failed(self, message):
        self.now.setText(str(message))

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
        self.now.setText(track_name(track))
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
        for row in range(self.rows.count()):
            item = self.rows.item(row)
            font = item.font()
            font.setBold(row == self.index)
            item.setFont(font)
            item.setIcon(transport_icon("note", self.c["accent"], 16) if row == self.index else QIcon())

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
        self.audio.clear()
        self.transport.reset()

    def closeEvent(self, event):
        self.stop()
        super().closeEvent(event)

    def reject(self):
        self.stop()
        super().reject()


class SlideMusicBar(QFrame):
    """A slide's own music while that slide is shown: its name, play / pause, seek and volume."""

    def __init__(self, colors, parent=None):
        super().__init__(parent)
        from app.widgets.media import SlideMusic
        self.setObjectName("slideMusicBar")
        self.c = colors
        self.audio = SlideMusic(self)
        self.apply_colors(colors)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(12)
        self.note = QLabel()
        self.note.setPixmap(transport_icon("note", colors["accent"], 22).pixmap(22, 22))
        row.addWidget(self.note, 0, Qt.AlignmentFlag.AlignTop)
        body = QVBoxLayout()
        body.setSpacing(4)
        self.kicker = QLabel(str(msg("Slide music")))
        self.kicker.setObjectName("musicKicker")
        self.name = QLabel()
        self.name.setObjectName("musicNow")
        self.name.setMinimumWidth(10)
        body.addWidget(self.kicker)
        body.addWidget(self.name)
        self.transport = _Transport(colors)
        self.transport.playRequested.connect(self.toggle)
        body.addWidget(self.transport)
        row.addLayout(body, 1)
        self.hide()

    def apply_colors(self, colors):
        self.c = colors
        self.setStyleSheet(f"QFrame#slideMusicBar {{ background: {colors['card']}; border: 1px solid {colors['line']};"
                           f" border-radius: 12px; }}" + _style(colors))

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
        self.name.setText(track_name(track))
        self.transport.show_playing(self.audio.player.isPlaying())
        self.transport.refresh()
        self.show()

    def toggle(self):
        self.audio.toggle()

    def clear(self):
        self.audio.clear()
        self.transport.reset()
        self.hide()
