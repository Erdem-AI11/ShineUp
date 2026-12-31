"""PySide6.QtMultimedia for the page: sound and video by the browser's own players, under Qt's names."""
import hashlib
import os
import weakref
from enum import Enum, IntEnum

import js
from pyodide.ffi import create_proxy, to_js
from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QImage

_waiting = []


def later(job):
    """What the browser says comes from outside Qt; it goes on in Qt's own turn."""
    _waiting.append(job)
    if len(_waiting) == 1:
        QTimer.singleShot(0, _work)


def _work():
    jobs = _waiting[:]
    _waiting.clear()
    for number, job in enumerate(jobs):
        try:
            job()
        except RuntimeError as error:          # its window is gone
            if "already deleted" not in str(error):
                raise


def _said(player, word, value):
    mine = player()
    if mine is not None:
        mine._heard(word, value)


class _Device:
    def __init__(self, ident=b"", name=""):
        self._ident, self._name = ident, name

    def id(self):
        return self._ident

    def description(self):
        return self._name

    def isNull(self):
        return not self._ident

    isDefault = isNull


class QMediaDevices(QObject):
    audioOutputsChanged = Signal()
    audioInputsChanged = Signal()
    videoInputsChanged = Signal()
    # The browser plays where the computer plays; it names other speakers only to pages allowed to use the microphone.
    audioOutputs = audioInputs = videoInputs = staticmethod(lambda: [])
    defaultAudioOutput = defaultAudioInput = defaultVideoInput = staticmethod(_Device)


class QAudioOutput(QObject):
    volumeChanged = Signal(float)
    mutedChanged = Signal(bool)
    deviceChanged = Signal()

    def __init__(self, *about):
        super().__init__(next((one for one in about if isinstance(one, QObject)), None))
        self._volume, self._muted, self._player = 1.0, False, None

    def _apply(self):
        player = self._player and self._player()
        if player is not None:
            js.shine.media.loud(player._number, self._volume, self._muted)

    def volume(self):
        return self._volume

    def setVolume(self, volume):
        volume = max(0.0, min(1.0, float(volume)))
        if volume != self._volume:
            self._volume = volume
            self._apply()
            self.volumeChanged.emit(volume)

    def isMuted(self):
        return self._muted

    def setMuted(self, muted):
        if bool(muted) != self._muted:
            self._muted = bool(muted)
            self._apply()
            self.mutedChanged.emit(self._muted)

    def device(self):
        return _Device()

    def setDevice(self, _device):
        pass


class QVideoFrame:
    """One picture of a video; its colours are fetched when somebody asks."""
    def __init__(self, player=None, start=-1, end=-1, wide=0, tall=0):
        self._player, self._start, self._end, self._wide, self._tall, self._image = player, start, end, wide, tall, None

    def isValid(self):
        return self._player is not None

    def startTime(self):
        return self._start

    def endTime(self):
        return self._end

    def width(self):
        return self._wide

    def height(self):
        return self._tall

    def size(self):
        from PySide6.QtCore import QSize
        return QSize(self._wide, self._tall)

    def toImage(self):
        if self._image is None and self._player is not None:
            got = js.shine.media.picture(self._player._number)
            if not got:
                return QImage()
            data = got.data.to_bytes()
            self._image = QImage(data, got.width, got.height, got.width * 4, QImage.Format.Format_RGBX8888)
            self._image._data = data                        # QImage only borrows it
        return self._image or QImage()


class QVideoSink(QObject):
    videoFrameChanged = Signal(object)
    videoSizeChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._frame = QVideoFrame()

    def videoFrame(self):
        return self._frame

    def videoSize(self):
        return self._frame.size()


class QMediaPlayer(QObject):
    class MediaStatus(Enum):
        NoMedia, LoadingMedia, LoadedMedia, StalledMedia, BufferingMedia, BufferedMedia, EndOfMedia, InvalidMedia = range(8)

    class PlaybackState(Enum):
        StoppedState, PlayingState, PausedState = range(3)

    class Error(Enum):
        NoError, ResourceError, FormatError, NetworkError, AccessDeniedError = range(5)

    class Loops(IntEnum):
        Infinite, Once = -1, 1

    sourceChanged = Signal(QUrl)
    playbackStateChanged = Signal(object)
    playingChanged = Signal(bool)
    mediaStatusChanged = Signal(object)
    durationChanged = Signal("qlonglong")
    positionChanged = Signal("qlonglong")
    seekableChanged = Signal(bool)
    hasAudioChanged = Signal(bool)
    hasVideoChanged = Signal(bool)
    errorOccurred = Signal(object, str)
    errorChanged = Signal()
    loopsChanged = Signal()
    playbackRateChanged = Signal(float)

    def __init__(self, *about):
        super().__init__(next((one for one in about if isinstance(one, QObject)), None))
        self._url, self._status, self._state = QUrl(), self.MediaStatus.NoMedia, self.PlaybackState.StoppedState
        self._loops, self._left, self._duration, self._video, self._wanted, self._rate = 1, 1, 0, False, False, 1.0
        self._sink = self._output = None
        self._error, self._words = self.Error.NoError, ""
        mine = weakref.ref(self)
        tell = create_proxy(lambda word, value=None: later(lambda: _said(mine, word, value)))
        self._number = number = js.shine.media.make(tell)
        self._close = weakref.finalize(self, lambda: (js.shine.media.close(number), tell.destroy()))
        self.destroyed.connect(self._close)
        self._clock = QTimer(self)
        self._clock.setInterval(50)
        self._clock.timeout.connect(lambda: self.positionChanged.emit(self.position()))

    # ----- what the browser says
    def _heard(self, word, value):
        Status = self.MediaStatus
        if word == "loaded":
            self._duration, wide, tall = value.to_py() if hasattr(value, "to_py") else value
            self._video = bool(wide)
            self.durationChanged.emit(self._duration)
            self.seekableChanged.emit(True)
            self.hasVideoChanged.emit(self._video)
            self.hasAudioChanged.emit(True)
            self._become(Status.LoadedMedia)
            if self._wanted and self._status != Status.NoMedia:
                self._become(Status.BufferedMedia)
        elif word == "frame":
            sink = self._sink and self._sink()
            if sink is not None:
                start, end, wide, tall = value.to_py()
                sink._frame = QVideoFrame(self, start, end, wide, tall)
                sink.videoFrameChanged.emit(sink._frame)
            js.shine.media.seen(self._number)
        elif word == "ended":
            self._left -= 1
            if self._loops < 0 or self._left > 0:
                js.shine.media.seek(self._number, 0)
                js.shine.media.play(self._number)
                return
            self._wanted = False
            self.positionChanged.emit(self._duration)
            self._become(Status.EndOfMedia)
            self._stand(self.PlaybackState.StoppedState)
        elif word == "failed":
            self._wanted = False
            self._error, self._words = self.Error.FormatError, str(value or "")
            self._become(Status.InvalidMedia)
            self._stand(self.PlaybackState.StoppedState)
            self.errorChanged.emit()
            self.errorOccurred.emit(self._error, self._words)
        elif word == "refused":                # the browser wants a click before the first sound
            if self._wanted:
                self._wanted = False
                self._stand(self.PlaybackState.PausedState)

    def _become(self, status):
        if status != self._status:
            self._status = status
            self.mediaStatusChanged.emit(status)

    def _stand(self, state):
        if state == self._state:
            return
        playing, self._state = self._state == self.PlaybackState.PlayingState, state
        now = state == self.PlaybackState.PlayingState
        self._clock.start() if now else self._clock.stop()
        self.playbackStateChanged.emit(state)
        if now != playing:
            self.playingChanged.emit(now)

    # ----- what the app says
    def setSource(self, url):
        self._url, self._wanted, self._video = QUrl(url), False, False
        self._stand(self.PlaybackState.StoppedState)
        self._error, self._words = self.Error.NoError, ""
        self._duration = 0
        self.sourceChanged.emit(self._url)
        path = url.toLocalFile() if url.isLocalFile() else ""
        if url.isEmpty():
            js.shine.media.load(self._number, "")
            self._become(self.MediaStatus.NoMedia)
            return
        self._become(self.MediaStatus.LoadingMedia)
        try:
            js.shine.media.load(self._number, _address(path) if path else url.toString())
        except OSError as error:
            words = str(error)
            later(lambda: self._heard("failed", words))

    def setSourceDevice(self, device, name=QUrl()):
        """A sound the app made itself, such as the bell of the countdown and the name wheel."""
        device.seek(0)
        data = bytes(device.readAll())
        path = f"/tmp/{hashlib.sha256(data).hexdigest()[:16]}{os.path.splitext(name.path())[1]}"
        with open(path, "wb") as file:
            file.write(data)
        self.setSource(QUrl.fromLocalFile(path))

    def source(self):
        return QUrl(self._url)

    def play(self):
        if self._url.isEmpty() or self._status == self.MediaStatus.InvalidMedia:
            return
        if self._state != self.PlaybackState.PlayingState:
            self._left = self._loops
        self._wanted = True
        js.shine.media.play(self._number)
        if self._status in (self.MediaStatus.LoadedMedia, self.MediaStatus.EndOfMedia):
            self._become(self.MediaStatus.BufferedMedia)
        self._stand(self.PlaybackState.PlayingState)

    def pause(self):
        if self._url.isEmpty():
            return
        self._wanted = False
        js.shine.media.pause(self._number)
        self._stand(self.PlaybackState.PausedState)

    def stop(self):
        self._wanted = False
        if self._url.isEmpty():
            return
        js.shine.media.pause(self._number)
        js.shine.media.seek(self._number, 0)
        self._stand(self.PlaybackState.StoppedState)
        if self._status in (self.MediaStatus.BufferedMedia, self.MediaStatus.EndOfMedia):
            self._become(self.MediaStatus.LoadedMedia)
        self.positionChanged.emit(0)

    def setPosition(self, position):
        if self._status in (self.MediaStatus.NoMedia, self.MediaStatus.LoadingMedia, self.MediaStatus.InvalidMedia):
            return
        if self._status == self.MediaStatus.EndOfMedia:
            self._become(self.MediaStatus.LoadedMedia)
        js.shine.media.seek(self._number, max(0, min(int(position), self._duration)))
        self.positionChanged.emit(self.position())

    def position(self):
        return self._duration if self._status == self.MediaStatus.EndOfMedia else int(js.shine.media.at(self._number))

    def duration(self):
        return self._duration

    def isPlaying(self):
        return self._state == self.PlaybackState.PlayingState

    def playbackState(self):
        return self._state

    def mediaStatus(self):
        return self._status

    def isSeekable(self):
        return self._duration > 0

    def hasVideo(self):
        return self._video

    def hasAudio(self):
        return self._duration > 0

    def isAvailable(self):
        return True

    def error(self):
        return self._error

    def errorString(self):
        return self._words

    def loops(self):
        return self._loops

    def setLoops(self, loops):
        self._loops = self._left = int(loops)
        self.loopsChanged.emit()

    def playbackRate(self):
        return self._rate

    def setPlaybackRate(self, rate):
        self._rate = float(rate)
        js.shine.media.rate(self._number, self._rate)
        self.playbackRateChanged.emit(self._rate)

    def audioOutput(self):
        return self._output

    def setAudioOutput(self, output):
        self._output = output
        js.shine.media.loud(self._number, 1, output is None)
        if output is not None:
            output._player = weakref.ref(self)
            output._apply()

    def videoSink(self):
        return self._sink and self._sink()

    def setVideoSink(self, sink):
        self._sink = weakref.ref(sink) if sink is not None else None
        js.shine.media.watch(self._number, sink is not None)

    setVideoOutput = setVideoSink


class QSoundEffect(QObject):
    playingChanged = Signal()

    def __init__(self, *about):
        super().__init__(next((one for one in about if isinstance(one, QObject)), None))
        self._number, self._volume, self._url = js.shine.media.make(None), 1.0, QUrl()
        number = self._number
        self._close = weakref.finalize(self, lambda: js.shine.media.close(number))

    def setSource(self, url):
        self._url = QUrl(url)
        js.shine.media.load(self._number, _address(url.toLocalFile()))
        js.shine.media.loud(self._number, self._volume, False)

    def source(self):
        return self._url

    def isLoaded(self):
        return not self._url.isEmpty()

    def setVolume(self, volume):
        self._volume = max(0.0, min(1.0, float(volume)))
        js.shine.media.loud(self._number, self._volume, False)

    def volume(self):
        return self._volume

    def setLoopCount(self, count):
        js.shine.media.loop(self._number, count < 0)

    def setAudioDevice(self, _device):
        pass

    def play(self):
        js.shine.media.seek(self._number, 0)
        js.shine.media.play(self._number)

    def stop(self):
        js.shine.media.pause(self._number)


_KINDS = {"mp4": "video/mp4", "m4v": "video/mp4", "mov": "video/mp4", "webm": "video/webm", "mkv": "video/webm", "ogv": "video/ogg", "mp3": "audio/mpeg",
          "wav": "audio/wav", "m4a": "audio/mp4", "aac": "audio/aac", "ogg": "audio/ogg", "opus": "audio/ogg", "flac": "audio/flac"}


def _address(path):
    """The file as something the browser can play. The same file is handed over once."""
    about = os.stat(path)
    key = f"{path}|{about.st_size}|{about.st_mtime_ns}"
    found = js.shine.media.known(key)
    if found:
        return found
    with open(path, "rb") as file:
        return js.shine.media.keep(key, to_js(file.read()), _KINDS.get(path.rsplit(".", 1)[-1].lower(), ""))
