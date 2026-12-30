"""Video playback, slide music and the presentation playlist."""
from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, QTimer, QVariantAnimation, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPixmap, QRegion
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStyle,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
)

from app.core import localized_widget, msg, set_caption
from app import design,trim
from app.graphics import item_turn, motion_item, playback_mode
from app.widgets.common import LiveIconButton
from app.widgets.value_bar import ValueBar


class MotionClip(QObject):
    """A video or GIF that plays. Of a trimmed video (app/trim.py) only the part from `first` to `last` is seen and heard."""
    frameChanged = Signal()
    def __init__(self,path,parent,autoplay,part=None):
        super().__init__(parent)
        self.first,self.last = part or (0,None)
        self.opening = None                 # the first picture of a trimmed video, small
        self.waits,self.over,self.autoplay = bool(part),False,autoplay
        self._frame = QPixmap()
        self.pending_frame = None
        self.player = self.movie = None
        if Path(path).suffix.lower()==".gif":
            from PySide6.QtGui import QMovie
            self.movie = QMovie(path,parent=self)
            self.movie.frameChanged.connect(self.gif_frame)
            self.movie.start()
        else:
            from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput,QVideoSink
            from PySide6.QtCore import QUrl
            self.player = QMediaPlayer(self)
            self.audio = QAudioOutput(self)
            from app.audio_route import route
            route().register(self.audio)
            self.sink = QVideoSink(self)
            self.player.setAudioOutput(self.audio)
            self.player.setVideoSink(self.sink)
            self.sink.videoFrameChanged.connect(self.video_frame)
            self.player.errorOccurred.connect(lambda _,message:parent.failed.emit(message))
            self.player.positionChanged.connect(self.moved)
            self.player.mediaStatusChanged.connect(self.opened)
            self.player.setSource(QUrl.fromLocalFile(path))
            if autoplay and not self.waits:
                self.player.play()

    def opened(self,state):
        """A trimmed video can go to its start only once the file is open."""
        from PySide6.QtMultimedia import QMediaPlayer
        if state==QMediaPlayer.MediaStatus.EndOfMedia:
            self.over = True
        elif self.waits and state in (QMediaPlayer.MediaStatus.LoadedMedia,QMediaPlayer.MediaStatus.BufferedMedia):
            self.waits = False
            length = self.player.duration()
            if length and self.first>=length:          # another, shorter file under this name
                self.first,self.last = 0,None
            elif length and self.last is not None and self.last>=length:
                self.last = None
            self.seek(self.first)
            if self.autoplay:
                self.player.play()
            else:
                self.player.pause()

    def moved(self,position):
        if self.last is not None and position>=self.last and self.playing():
            self.finish()

    def finish(self):
        self.over = True
        self.player.pause()

    def playing(self):
        return bool(self.player) and self.player.isPlaying()

    def seek(self,position):
        """One thousandth further: exactly on the border between two pictures the earlier one would come."""
        self.over = False
        self.player.setPosition(position+1 if position else 0)

    def toggle(self):
        if self.waits:
            self.autoplay = not self.autoplay
        elif self.playing():
            self.player.pause()
        else:
            again = self.over
            if again:
                self.seek(self.first)
            self.player.play()
            if again and self.first and self.player.position()<self.first:
                self.seek(self.first)

    def position(self):
        end = self.player.duration() if self.last is None else self.last
        if self.over:
            return end
        return max(self.first,min(end,self.player.position()))

    def length(self):
        return max(0,(self.player.duration() if self.last is None else self.last)-self.first)

    def gif_frame(self,*_):
        self._frame = self.movie.currentPixmap()
        self.frameChanged.emit()

    def video_frame(self,frame):
        if frame.isValid():
            if self.first and 0<=frame.endTime()<=self.first*1000:
                return
            if self.last is not None and frame.startTime()>=self.last*1000:
                if self.playing():
                    self.finish()
                return
            if self.first and self.opening is None:
                self.opening = QPixmap.fromImage(frame.toImage().scaled(640,480,Qt.KeepAspectRatio,Qt.SmoothTransformation))
            self.pending_frame = frame
            self.frameChanged.emit()

    @property
    def frame(self):
        if self.pending_frame is not None:
            image = self.pending_frame.toImage()
            self.pending_frame = None
            if not image.isNull():
                self._frame = QPixmap.fromImage(image)
        return self._frame

    def dispose(self):
        if self.player:
            self.player.stop()
            self.player.setVideoSink(None)
        if self.movie:
            self.movie.stop()
        self.deleteLater()


def paint_area(pixmap, canvas, items):
    """Draw only these objects' part of the slide anew on its finished picture: a camera's next frame comes sooner
    than with the whole slide."""
    across, down = pixmap.width() / canvas.slide_w, pixmap.height() / canvas.slide_h
    area = QRegion()
    for item in items:
        box = QRectF(item["x"], item["y"], item["w"], item["h"])
        turn = item_turn(item)
        box = turn.mapRect(box) if turn is not None else box
        area += QRectF(box.x() * across, box.y() * down, box.width() * across, box.height() * down).toAlignedRect().adjusted(-2, -2, 2, 2)
    if len(items) == 1 and items[0].get("camera") and canvas.hides_below(items[0]):
        # Nothing under a camera shows through it: only itself and what lies over it are drawn.
        canvas.covered = next(n for n, item in enumerate(canvas.items) if item is items[0])
        area = QRegion(area.boundingRect().adjusted(3, 3, -3, -3))
    whole, aside = area.boundingRect() & pixmap.rect(), None
    if canvas.covered is None and not whole.isEmpty():
        # On a picture with see-through pixels letters get grey edges, as everywhere in the show (app/still_stage.py).
        aside = QImage(whole.size(), QImage.Format.Format_ARGB32_Premultiplied)
        painter = QPainter(aside)
        painter.drawPixmap(aside.rect(), pixmap, whole)
        painter.translate(-whole.topLeft())
    else:
        painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    painter.setClipRegion(area)
    painter.scale(across, down)
    try:
        if canvas.covered is None:
            painter.fillRect(QRectF(0, 0, canvas.slide_w, canvas.slide_h), canvas.background)
        canvas.draw_scene(painter, False)
    finally:
        canvas.covered = None
        painter.end()
    if aside is not None:
        painter = QPainter(pixmap)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.drawImage(whole.topLeft(), aside)
        painter.end()
    return QRectF(area.boundingRect())


class SlideMotion(QObject):
    changed = Signal()
    cameraFrame = Signal()              # only a camera has something new
    frameWaits = Signal()
    tracksChanged = Signal()
    failed = Signal(str)
    def __init__(self,parent,alive=True):
        """alive: 3D models turn by themselves (in the show, not while the slide is being made)."""
        super().__init__(parent)
        self.clips = {}
        self.alive,self.turning = alive,None
        self.feeds,self.frame_asked = {},False
        self.frameWaits.connect(self.pass_frame,Qt.ConnectionType.QueuedConnection)
        self.redraw = QTimer(self)
        self.redraw.setSingleShot(True)
        self.redraw.setInterval(33)
        self.redraw.timeout.connect(self.changed)

    def keep_pace(self,took):
        """The next picture of a video may come soon after this one if drawing it took this short (milliseconds)."""
        rest = max(6,min(33,round(took)))
        self.redraw.setInterval(rest)
        if self.turning is not None and self.turning.clock.interval()!=(pace := 16 if took<11 else 33):
            self.turning.clock.setInterval(pace)

    def request_frame(self):
        if not self.redraw.isActive():
            self.redraw.start()

    def sync_models(self,items):
        if self.turning is None:
            if not any(i.get("model") for i in items):
                return
            from app.models import Turning,models
            self.turning = Turning(self.changed.emit)
            models().ready.connect(self.request_frame)
        self.turning.sync(items,self.alive)

    def sync_cameras(self,items):
        """The cameras of the slide on show are on, all others off. Never while slides are made."""
        shown = [i for i in items if i.get("camera") and not i.get("hidden")] if self.alive else []
        if not shown and not self.feeds:
            return
        from app import pro
        camera = pro.part("camera")
        if camera is None:
            return
        wanted,canvas = {},self.parent()
        screens = [s.size()*s.devicePixelRatio() for s in QGuiApplication.screens()]
        sharp = max((min(s.width()/canvas.slide_w,s.height()/canvas.slide_h) for s in screens),default=1)
        for item in shown:
            ident = str(item["camera"].get("id") or "")
            wanted[ident] = wanted.get(ident,QSize()).expandedTo(QSize(round(item["w"]*sharp),round(item["h"]*sharp)))
        if wanted.keys()==self.feeds.keys():
            return
        for ident in [i for i in self.feeds if i not in wanted]:
            self.feeds.pop(ident).changed.disconnect(self.camera_came)
            camera.cameras().leave(ident,self)
        for ident,need in wanted.items():
            if ident not in self.feeds:
                feed = self.feeds[ident] = camera.cameras().join(ident,self,need)
                feed.changed.connect(self.camera_came)

    def camera_came(self):
        if not self.frame_asked:
            self.frame_asked = True
            self.frameWaits.emit()              # queued: frames that wait already count as one

    def pass_frame(self):
        self.frame_asked = False
        if self.feeds:
            self.cameraFrame.emit()

    def camera_drawn(self,took):
        for feed in self.feeds.values():
            feed.drawn(took)

    def models_move(self):
        return self.turning is not None and (self.turning.clock.isActive() or self.turning.held is not None)

    def sync(self,items):
        self.sync_models(items)
        self.sync_cameras(items)
        paths = {trim.key(i):i for i in items if motion_item(i) and not i.get("hidden")}
        if paths.keys()==self.clips.keys():
            return
        for path in list(self.clips):
            if path not in paths:
                self.clips.pop(path).dispose()
        for path in paths:
            if path not in self.clips:
                item = paths[path]
                clip = self.clips[path] = MotionClip(item["path"],self,item.get("video_autoplay",True),trim.part(item))
                clip.name = item.get("media_name") or Path(item["path"]).stem
                clip.frameChanged.connect(self.request_frame)
        self.tracksChanged.emit()
        self.request_frame()


class PlayButton(QPushButton):
    def __init__(self, call):
        super().__init__()
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setFixedWidth(44)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        for setter in ("setToolTip", "setAccessibleName"):
            set_caption(self, setter, msg("Play / pause video"))
        self.clicked.connect(lambda _=False: call())

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width() / 2, self.height() / 2)
        ink = QColor(design.tokens(self)["ink"])
        if not self.isEnabled():
            ink.setAlphaF(.35)
        if self.isChecked():
            p.fillRect(QRectF(-5, -6, 3.4, 12), ink)
            p.fillRect(QRectF(1.6, -6, 3.4, 12), ink)
        else:
            sign = QPainterPath(QPointF(-4, -7))
            sign.lineTo(7, 0)
            sign.lineTo(-4, 7)
            sign.closeSubpath()
            p.fillPath(sign, ink)
        p.end()


class VideoTransport(QFrame):
    def __init__(self,motion,canvas=None):
        super().__init__()
        self.motion = motion
        self.canvas = canvas
        row = QHBoxLayout()
        self.tracks = QComboBox()
        self.tracks.setMaximumWidth(200)
        self.play = PlayButton(self.toggle) if canvas else LiveIconButton("playback",msg("Play / pause video"),self.toggle)
        self.mode = playback_mode() if canvas else None
        self.slider = ValueBar()
        self.clock = QLabel()
        # In the show a bar with every video of the slide; in the editor part of the chosen video's panel.
        for control in (self.play,self.slider,self.clock) if canvas else (self.tracks,self.play,self.slider,self.clock):
            row.addWidget(control,1 if control is self.slider else 0)
        if self.mode:
            self.setObjectName("contextField")
            self.tracks.setParent(self)
            self.tracks.hide()
            self.play.setObjectName("inspectorAction")
            self.play.setFixedSize(34,34)
            row.setSpacing(8)
            self.mode.setFixedHeight(34)
            both = QVBoxLayout(self)
            both.setContentsMargins(0,2,0,2)
            both.setSpacing(8)
            both.addLayout(row)
            both.addWidget(self.mode)
        else:
            row.setContentsMargins(8,3,8,3)
            self.setLayout(row)
        if self.mode:
            self.mode.activated.connect(self.set_start_mode)
            self.tracks.currentIndexChanged.connect(self.sync_start_mode)
        self.slider.valueChanged.connect(self.seek)
        self.tracks.currentIndexChanged.connect(self.refresh)
        motion.tracksChanged.connect(self.populate)
        self.poll = QTimer(self)
        self.poll.setInterval(150)
        self.poll.timeout.connect(self.refresh)
        set_caption(self.slider,"setAccessibleName",msg("Video position"))
        set_caption(self.play,"setAccessibleName",msg("Play / pause video"))
        set_caption(self.play,"setToolTip",msg("Play / pause video"))
        self.hide()

    def populate(self):
        last = self.tracks.currentData()
        self.tracks.blockSignals(True)
        self.tracks.clear()
        for path,clip in self.motion.clips.items():
            if clip.player:
                self.tracks.addItem(clip.name,path)
        self.tracks.setCurrentIndex(max(0,self.tracks.findData(last)))
        self.tracks.blockSignals(False)
        self.setVisible(bool(self.tracks.count()) or bool(self.canvas))
        if self.tracks.count():
            self.poll.start()
        else:
            self.poll.stop()
        self.refresh()
        self.sync_start_mode()

    def sync_start_mode(self,*_):
        if self.mode:
            item = next((i for i in self.canvas.items if trim.key(i)==self.tracks.currentData()),{})
            self.mode.setCurrentIndex(0 if item.get("video_autoplay",True) else 1)

    def set_start_mode(self,index):
        self.canvas.push_history()
        for item in self.canvas.items:
            if trim.key(item)==self.tracks.currentData():
                item["video_autoplay"] = index==0

    def clip(self):
        return self.motion.clips.get(self.tracks.currentData())

    def player(self):
        clip = self.clip()
        return clip.player if clip else None

    def toggle(self):
        if self.player():
            self.clip().toggle()
            self.refresh()

    def seek(self,position):
        if self.player() and self.player().isSeekable():
            self.clip().seek(self.clip().first+position)

    def refresh(self,*_):
        player = self.player()
        if not player:
            return
        clip = self.clip()
        duration,position = clip.length(),clip.position()-clip.first       # of a trimmed video only its part
        self.slider.blockSignals(True)
        self.slider.setRange(0,duration)
        if not self.slider.isSliderDown():
            self.slider.setValue(position)
        self.slider.blockSignals(False)
        self.slider.setEnabled(player.isSeekable())
        self.play.setChecked(player.isPlaying())
        self.clock.setText(f"{trim.clock(position)} / {trim.clock(duration)}")


def music_path(track,folder):
    source = Path(track["path"])
    if source.is_absolute():
        return source
    if folder is None or len(source.parts)!=2 or source.parts[0]!="audio":
        raise ValueError("Invalid audio path")
    return folder/source


class SlideMusic(QObject):
    def __init__(self,parent):
        super().__init__(parent)
        self.player = None
        self.key = None

    def clear(self):
        from PySide6.QtCore import QUrl
        if self.player:
            self.player.stop()
            self.player.setSource(QUrl())
        self.key = None

    def enter(self,key,track,folder):
        if key==self.key:
            return
        self.clear()
        self.key = key
        if not track or not track.get("path"):
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtMultimedia import QAudioOutput,QMediaPlayer
        if self.player is None:
            self.player = QMediaPlayer(self)
            self.player.playingChanged.connect(self.playingChanged)
            self.output = QAudioOutput(self)
            from app.audio_route import route
            route().register(self.output)
            self.player.setAudioOutput(self.output)
            self.player.errorOccurred.connect(lambda error,message: self.failed.emit(message))
        self.output.setVolume(max(0,min(100,track.get("volume",70)))/100)
        self.player.setLoops(-1 if track.get("loop") else 1)
        self.player.setSource(QUrl.fromLocalFile(str(music_path(track,folder))))
        if track.get("autoplay",True):
            self.player.play()

    failed = Signal(str)
    playingChanged = Signal(bool)

    def toggle(self):
        if self.player and not self.player.source().isEmpty():
            if self.player.isPlaying():
                self.player.pause()
            else:
                self.player.play()


class SlidePlaylist(QDialog):
    extensions = {".mp3",".wav",".m4a",".aac",".ogg",".flac",".opus",".wma",".aif",".aiff",".mp4",".webm"}

    def __init__(self, owner, tracks, editable=False, single_track=False):
        super().__init__(owner, Qt.Window)
        self.setWindowTitle(msg("Slide music" if single_track else "Presentation music"))
        self.single_track = single_track
        self.resize(348,268)
        self.tracks = deepcopy(tracks)
        self.owner = owner
        self.editable = editable
        layout = QVBoxLayout(self)
        self.rows = QListWidget()
        self.rows.addItems([t.get("name",Path(t["path"]).name) for t in self.tracks])
        layout.addWidget(self.rows)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        def button(label, callback):
            b = QPushButton(label)
            b.clicked.connect(callback)
            controls.addWidget(b)
            return b
        if editable:
            button("+",self.browse).setToolTip(msg("Choose music"))
            button("−",self.remove).setToolTip(msg("Remove"))
            button(str(msg("Apply")),self.accept)
            self.setAcceptDrops(True)
            self.rows.viewport().setAcceptDrops(False)
        self.rows.setSelectionMode(QListWidget.SingleSelection)
        if not editable:
            self.audio = SlideMusic(self)
            self.slider = ValueBar(light=owner._theme_is_light)
            self.slider.setAccessibleName(msg("Seek"))
            self.slider.setEnabled(False)
            layout.insertWidget(1,self.slider)
            self.slider.sliderMoved.connect(self.seek)
            self.slider.sliderReleased.connect(lambda:self.seek(self.slider.value()))
            self.play = button("▶",self.toggle)
            self.play.setAccessibleName(msg("Play / pause"))
            button("−10 s",lambda:self.seek(max(0,self.slider.value()-10000)))
            self.time = QLabel("0:00 / 0:00")
            controls.addWidget(self.time)
            controls.addStretch()
            self.rows.itemClicked.connect(lambda item:self.start(self.rows.row(item)))
            self.rows.itemActivated.connect(lambda item:self.start(self.rows.row(item)))
            self.audio.failed.connect(lambda error:QMessageBox.warning(self,msg("Slide playlist"),error))
            self.audio.playingChanged.connect(lambda playing:self.play.setText("Ⅱ" if playing else "▶"))
            self.finished.connect(lambda _:self.audio.clear())
        light = owner._theme_is_light
        bg,card,ink,edge = ("#f6f7f8","#ffffff","#252830","#d9dce1") if light else ("#191b1f","#23262b","#e2e5eb","#373b42")
        self.setStyleSheet(owner.borderless_buttons(f"QDialog {{background:{bg};}} QListWidget,QPushButton {{background:{card};color:{ink};border:1px solid {edge};border-radius:6px;padding:4px;}} QListWidget::item {{padding:5px;}} QLabel {{color:{ink};}}"))

    def closeEvent(self,event):
        if not self.editable:
            self.audio.clear()
        super().closeEvent(event)

    def seek(self,position):
        if self.audio.player and self.audio.player.isSeekable():
            self.audio.player.setPosition(position)

    def refresh_time(self,*_):
        player = self.audio.player
        position,duration = player.position(),max(0,player.duration())
        self.slider.setRange(0,duration)
        self.slider.setEnabled(player.isSeekable() and duration>0)
        if not self.slider.isSliderDown():
            self.slider.setValue(position)
        def stamp(ms):
            minutes,seconds = divmod(ms//1000,60)
            return f"{minutes}:{seconds:02d}"
        self.time.setText(f"{stamp(position)} / {stamp(duration)}")

    def start(self,index):
        if not 0 <= index < len(self.tracks):
            return
        track = self.tracks[index]
        key = track["path"]
        first = self.audio.player is None
        self.audio.enter(key,{**track,"autoplay":True,"loop":False},self.owner.active_project_path)
        if first:
            self.audio.player.positionChanged.connect(self.refresh_time)
            self.audio.player.durationChanged.connect(self.refresh_time)
            self.audio.player.seekableChanged.connect(self.refresh_time)
        self.audio.player.play()
        self.refresh_time()

    def toggle(self):
        if self.audio.key is None and self.tracks:
            index = max(0,self.rows.currentRow())
            self.rows.setCurrentRow(index)
            self.start(index)
        else:
            self.audio.toggle()

    def append_paths(self,paths):
        eligible = [p for p in map(Path,paths) if p.is_file() and p.suffix.lower() in self.extensions]
        if self.single_track and eligible:
            self.tracks.clear()
            self.rows.clear()
            eligible = eligible[:1]
        for path in eligible:
            self.tracks.append({"name":path.name,"path":str(path)})
            self.rows.addItem(path.name)

    def browse(self):
        pattern = " ".join("*"+s for s in sorted(self.extensions))
        filters = f"{msg('Audio files')} ({pattern});;{msg('All files')} (*)"
        if self.single_track:
            path,_ = QFileDialog.getOpenFileName(self,msg("Choose music"),str(Path.home()/"Downloads"),filters)
            self.append_paths([path] if path else [])
        else:
            paths,_ = QFileDialog.getOpenFileNames(self,msg("Choose music"),str(Path.home()/"Downloads"),filters)
            self.append_paths(paths)

    def dragEnterEvent(self,event):
        if self.editable and event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self,event):
        if self.editable:
            self.append_paths(url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile())
            event.acceptProposedAction()

    def remove(self):
        index = self.rows.currentRow()
        if index >= 0:
            del self.tracks[index]
            self.rows.takeItem(index)


class OperatorNote(QTextEdit):
    def event(self,event):
        if event.type()==QEvent.ShortcutOverride and (event.text() or event.key() in (Qt.Key_Left,Qt.Key_Right,Qt.Key_PageUp,Qt.Key_PageDown)):
            event.accept()
            return True
        return super().event(event)


class StageAudio(QFrame):
    def __init__(self,window):
        super().__init__()
        self.setObjectName("controlDeck")
        self.audio = SlideMusic(self)
        self.audio.failed.connect(lambda error:window.show_status(error,8000))
        self.fade = QVariantAnimation(self)
        self.fade.valueChanged.connect(lambda value:self.audio.output.setVolume(float(value)))
        self.fade.finished.connect(self.finish_fade)
        self.stop_after_fade = False
        row = QHBoxLayout(self)
        row.setContentsMargins(12,5,12,5)
        row.addWidget(localized_widget(QLabel,msg("Stage music")))
        choose = localized_widget(QPushButton,msg("Choose music"))
        choose.clicked.connect(self.choose)
        row.addWidget(choose)
        self.name = QLabel()
        self.name.setTextFormat(Qt.PlainText)
        self.name.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        row.addWidget(self.name,1)
        self.play = QToolButton()
        self.play.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        set_caption(self.play,"setToolTip",msg("Play / pause music"))
        set_caption(self.play,"setAccessibleName",msg("Play / pause music"))
        self.play.clicked.connect(self.toggle)
        self.audio.playingChanged.connect(self.reflect_playback,Qt.QueuedConnection)
        row.addWidget(self.play)
        self.volume = ValueBar()
        self.volume.setRange(0,100)
        self.volume.setValue(70)
        self.volume.setMaximumWidth(130)
        set_caption(self.volume,"setAccessibleName",msg("Volume"))
        self.volume.valueChanged.connect(self.adjust)
        row.addWidget(self.volume)
        self.duck = localized_widget(QPushButton,msg("Lower music"))
        self.duck.setCheckable(True)
        self.duck.toggled.connect(lambda _:self.ramp(self.level(),650))
        row.addWidget(self.duck)
        self.end = localized_widget(QPushButton,msg("Fade out"))
        self.end.clicked.connect(lambda:self.ramp(0,1500,True))
        row.addWidget(self.end)
        self.clear()

    def reflect_playback(self,playing):
        self.play.setIcon(self.style().standardIcon(QStyle.SP_MediaPause if playing else QStyle.SP_MediaPlay))

    def choose(self):
        from PySide6.QtCore import QStandardPaths
        name,_ = QFileDialog.getOpenFileName(self,msg("Choose music"),QStandardPaths.writableLocation(QStandardPaths.DownloadLocation),
                                              f"{msg('Audio files')} (*.mp3 *.wav *.m4a *.aac *.ogg *.flac *.opus *.wma);;{msg('All files')} (*)")
        if name:
            self.load_track(name)

    def load_track(self,path):
        self.clear()
        self.audio.enter(path,{"path":str(path),"autoplay":False,"volume":self.volume.value()},None)
        self.name.setText(Path(path).stem)
        for control in (self.play,self.volume,self.duck,self.end):
            control.setEnabled(True)

    def level(self):
        return self.volume.value()/100 * (0.25 if self.duck.isChecked() else 1)

    def adjust(self,*_):
        self.fade.stop()
        if self.audio.player:
            self.audio.output.setVolume(self.level())

    def toggle(self):
        self.adjust()
        self.audio.toggle()

    def ramp(self,target,duration,stop=False):
        if not self.audio.key:
            return
        self.fade.stop()
        self.stop_after_fade = stop
        self.fade.setDuration(duration)
        self.fade.setStartValue(self.audio.output.volume())
        self.fade.setEndValue(float(target))
        self.fade.start()

    def finish_fade(self):
        if self.stop_after_fade:
            self.audio.player.pause()
            self.audio.player.setPosition(0)

    def clear(self):
        self.fade.stop()
        self.audio.clear()
        self.duck.setChecked(False)
        self.name.clear()
        for control in (self.play,self.volume,self.duck,self.end):
            control.setEnabled(False)
