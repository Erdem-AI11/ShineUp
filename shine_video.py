"""Write a Shine Up presentation as an MP4 video.

Every shown slide stays for its own time (page["advance_after"]) or the chosen seconds, with its
transition and entrance effects as the show plays them, and the presentation's music and each
slide's own music underneath. Frames and sound go to Qt Multimedia's recorder (QVideoFrameInput
and QAudioBufferInput), which encodes them with the FFmpeg that ships with Qt: nothing else has
to be installed.
"""
import math
from array import array

from PySide6.QtCore import QByteArray, QEasingCurve, QEventLoop, QObject, QRectF, QSize, QTimer, QUrl, Signal
from PySide6.QtGui import QImage, QPainter, QPixmap

FPS = 30
RATE, CHANNELS = 48000, 2
CHUNK = RATE // 10      # sound goes to the recorder a tenth of a second at a time
AHEAD = 8               # frames handed over before the recorder has written them: it holds about ten
SIZES = {"720": (1280, 720), "1080": (1920, 1080), "2160": (3840, 2160)}


def video_size(page, quality):
    """Width and height of the video: the slide's own shape, 720, 1080 or 2160 pixels on its short side."""
    wide, short = SIZES.get(str(quality), SIZES["1080"])
    from app.slide_size import fit, slide_size
    w, h = slide_size(page)
    width, height = fit((w, h), wide if w >= h else short, short if w >= h else wide)
    return width // 2 * 2, height // 2 * 2       # encoders want even sizes


def entry_length(page):
    """Milliseconds the slide's entrances take; those that wait for a click follow by themselves."""
    from app.entrances import entry_plan
    return entry_plan(page.get("items", []), True)[1][0]


def transition_length(style, number, count, page=None):
    """Milliseconds of the transition into slide `number` of `count`."""
    from app.graphics import transition_timing
    if style == "map":
        from app.deck_map import flight_time
        return flight_time(count, number - 1, number)
    if style == "morph" and page:
        from app.morph import length_of
        return length_of(page)
    return transition_timing(style)[0]


def plan(pages, seconds, motion=True):
    """[(page, seconds on screen, transition)] for the slides the show would play."""
    from app.graphics import TRANSITIONS
    from app.show_timing import advance_seconds
    slides = []
    for page in pages:
        if page.get("skipped"):
            continue
        own = advance_seconds(page, {"kiosk": False})
        style = page.get("transition") if motion and slides else None
        if style == "morph":
            from app.morph import settled_page
            page = settled_page(slides[-1][0], page)
        stay = own or float(seconds)
        if motion:                       # never leave before everything has come in
            stay = max(stay, entry_length(page) / 1000)
        slides.append((page, stay, style if style in TRANSITIONS and style != "none" else None))
    return slides


def timeline(slides, fps=FPS):
    """Frame counts of each slide: (transition frames, frames on screen), and the total."""
    counts = []
    for number, (page, seconds, style) in enumerate(slides):
        moving = round(transition_length(style, number, len(slides), page) * fps / 1000) if style else 0
        counts.append((moving, max(1, round(seconds * fps))))
    return counts, sum(a + b for a, b in counts)


def frames(slides, render, motion=True, fps=FPS, live=None):
    """Every frame of the video as a QImage. render(page, ms) draws a slide with its entrances ms
    into their sequence, or finished when ms is None. A frame that repeats is the same QImage
    object, so the writer can send it again without copying it.

    live(number, ms its transition takes) may give a slide a course of its own (recorded voices, Shine Up Pro):
    (draw(ms), moves(before, now)) with times from the slide's beginning."""
    from app.graphics import paint_transition, transition_timing
    previous = None
    counts, _ = timeline(slides, fps)
    for number, ((page, seconds, style), (moving, still)) in enumerate(zip(slides, counts)):
        length = entry_length(page) if motion else 0
        own = live(number, moving * 1000 / fps) if live else None
        full = render(page, None) if own is None else None
        first = own[0](moving * 1000 / fps) if own else render(page, 0.0) if length else full
        if moving and previous is not None:
            flight = morph = None
            if style == "morph":
                from app.morph import Morph, Scene
                try:
                    morph = Morph(Scene.of_page(slides[number - 1][0]), first.width(), bool(page.get("morph_only"))).meet(Scene.of_page(page, coming=True))
                except ValueError:
                    style = "fade"
            if style == "map":
                from app.deck_map import MapFlight
                flight = MapFlight(first.size(), len(slides), number - 1, number, QPixmap.fromImage(previous),
                                   QPixmap.fromImage(first), lambda i: QPixmap.fromImage(render(slides[i][0], None)))
            curve = QEasingCurve(QEasingCurve.Type.InOutSine if flight else transition_timing(style)[1])
            for step in range(1, moving + 1):
                image = first.copy()
                painter = QPainter(image)
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                t = curve.valueForProgress(step / moving)
                if flight:
                    flight.paint(painter, t)
                elif morph:
                    morph.paint(painter, t, QRectF(image.rect()))
                else:
                    paint_transition(painter, style, t, previous, first, QRectF(image.rect()))
                painter.end()
                yield image
        if own:
            shown = first
            for step in range(moving + 1, moving + still + 1):
                if own[1]((step - 1) * 1000 / fps, step * 1000 / fps):
                    shown = own[0](step * 1000 / fps)
                yield shown
            previous = shown
            continue
        entering = min(still, math.ceil(length * fps / 1000))
        for step in range(1, entering + 1):
            yield render(page, step * 1000 / fps)
        for _ in range(still - entering):
            yield full
        previous = full


# ----- sound ----------------------------------------------------------------------------------
def audio_format():
    from PySide6.QtMultimedia import QAudioFormat
    fmt = QAudioFormat()
    fmt.setSampleRate(RATE)
    fmt.setChannelCount(CHANNELS)
    fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    return fmt


def decode(path, cancelled=lambda: False):
    """The whole sound of an audio file as 16-bit stereo samples at RATE, or None."""
    from PySide6.QtMultimedia import QAudioDecoder
    decoder = QAudioDecoder()
    decoder.setAudioFormat(audio_format())
    decoder.setSource(QUrl.fromLocalFile(str(path)))
    samples, failed = array("h"), []
    loop = QEventLoop()

    def take():
        while decoder.bufferAvailable():
            buffer = decoder.read()
            fmt = buffer.format()
            data = bytes(buffer.constData() if hasattr(buffer, "constData") else buffer.data())
            if fmt.sampleRate() == RATE and fmt.channelCount() == CHANNELS and \
                    fmt.sampleFormat() == audio_format().sampleFormat():
                samples.frombytes(data[:len(data) // 2 * 2])
        if cancelled():
            decoder.stop()
            loop.quit()

    decoder.bufferReady.connect(take)
    decoder.finished.connect(loop.quit)
    decoder.error.connect(lambda error: (failed.append(error), loop.quit()))
    decoder.start()
    if decoder.isDecoding() or decoder.bufferAvailable():
        loop.exec()
    take()
    decoder.stop()
    return None if (failed and not samples) or cancelled() else samples


STEP = 1 << 18          # samples handled at a time, so a long song never becomes one huge list


def _scaled(samples, volume):
    if volume >= 100:
        return samples
    factor = max(0, volume) / 100
    out = array("h")
    for start in range(0, len(samples), STEP):
        out.extend(array("h", [int(value * factor) for value in samples[start:start + STEP]]))
    return out


def _mix_into(out, start, samples):
    """Adds samples to out from sample start, clipped to 16 bits and to the length of out."""
    end = min(len(out), start + len(samples))
    for at in range(start, end, STEP):
        stop = min(end, at + STEP)
        part = samples[at - start:stop - start]
        if not any(out[at:stop]):
            out[at:stop] = part
        else:
            out[at:stop] = array("h", [max(-32768, min(32767, a + b)) for a, b in zip(out[at:stop], part)])


def soundtrack(slides, playlist, folder, fps=FPS, cancelled=lambda: False):
    """The video's sound as 16-bit stereo samples, or None when there is no music.

    The presentation's music plays its tracks in turn from the first frame; a slide's own music
    starts when the slide comes in (as in the show) and stops when it leaves, again if it loops."""
    from app.widgets.media import music_path
    counts, total = timeline(slides, fps)
    length = round(total / fps * RATE) * CHANNELS
    out = None

    def sound(track):
        try:
            path = music_path(track, folder)
        except ValueError:
            return None
        samples = decode(path, cancelled) if path.is_file() else None
        return _scaled(samples, int(track.get("volume", 70))) if samples else None

    position = 0
    for track in playlist or []:
        if position >= length or cancelled():
            break
        if not track or not track.get("path"):
            continue
        samples = sound(track)
        if samples:
            out = out if out is not None else array("h", bytes(length * 2))
            _mix_into(out, position, samples)
            position += len(samples)
    frame = 0
    for (page, _seconds, _style), (moving, still) in zip(slides, counts):
        track = page.get("slide_audio")
        if track and track.get("path") and not cancelled():
            samples = sound(track)
            if samples:
                out = out if out is not None else array("h", bytes(length * 2))
                start = round(frame / fps * RATE) * CHANNELS
                stop = round((frame + moving + still) / fps * RATE) * CHANNELS
                place = start
                while place < stop:
                    _mix_into(out, place, samples[:stop - place])
                    place += len(samples)
                    if not track.get("loop"):
                        break
        frame += moving + still
    return None if cancelled() else out


# ----- writing --------------------------------------------------------------------------------
def best_video_codec():
    """H.264 where this computer can encode it (Windows has it built in), else what Qt offers."""
    from PySide6.QtMultimedia import QMediaFormat
    fmt = QMediaFormat(QMediaFormat.FileFormat.MPEG4)
    offered = fmt.supportedVideoCodecs(QMediaFormat.ConversionMode.Encode)
    for codec in (QMediaFormat.VideoCodec.H264, QMediaFormat.VideoCodec.H265, QMediaFormat.VideoCodec.MPEG4):
        if codec in offered:
            return codec
    return QMediaFormat.VideoCodec.Unspecified


class VideoWriter(QObject):
    """Feeds frames (and sound) to Qt's recorder as fast as it takes them.

    progress(done, total) follows the frames; finished(error) comes once, with "" on success."""
    progress = Signal(int, int)
    finished = Signal(str)

    def __init__(self, path, frames, total, size, sound=None, fps=FPS, parent=None):
        super().__init__(parent)
        from PySide6.QtMultimedia import (QAudioBufferInput, QMediaCaptureSession, QMediaFormat,
                                          QMediaRecorder, QVideoFrameFormat, QVideoFrameInput)
        self.frames, self.total, self.fps, self.sound = iter(frames), total, fps, sound
        self.sent, self.sound_at, self.ended, self.error = 0, 0, False, ""
        self.last_image, self.last_picture = None, None
        self.held = None        # a frame the recorder had no room for yet
        self.sound_done = sound is None
        # The recorder does not always say that it is full: it then takes every frame and silently
        # drops most. So frames follow the length it has really written (durationChanged).
        self.allow_one = False
        self.stall = QTimer(self)       # an encoder that wants more pictures before it writes any
        self.stall.setSingleShot(True)
        self.stall.setInterval(250)
        self.stall.timeout.connect(self.nudge)
        video = QVideoFrameFormat(QSize(*size), QVideoFrameFormat.PixelFormat.Format_BGRX8888)
        video.setStreamFrameRate(fps)
        self.video = QVideoFrameInput(video, self)
        self.session = QMediaCaptureSession(self)
        self.recorder = QMediaRecorder(self)
        self.session.setRecorder(self.recorder)
        self.session.setVideoFrameInput(self.video)
        container = QMediaFormat(QMediaFormat.FileFormat.MPEG4)
        container.setVideoCodec(best_video_codec())
        if sound is not None:
            container.setAudioCodec(QMediaFormat.AudioCodec.AAC)
            self.audio = QAudioBufferInput(audio_format(), self)
            self.session.setAudioBufferInput(self.audio)
            self.audio.readyToSendAudioBuffer.connect(self.send_sound)
            self.recorder.setAudioSampleRate(RATE)
            self.recorder.setAudioChannelCount(CHANNELS)
            self.recorder.setAudioBitRate(192000)
        self.recorder.setMediaFormat(container)
        self.recorder.setVideoResolution(*size)
        self.recorder.setVideoFrameRate(fps)
        # Slides are sharp text on flat colour: plenty of bits keep letters clean.
        self.recorder.setEncodingMode(QMediaRecorder.EncodingMode.AverageBitRateEncoding)
        self.recorder.setVideoBitRate(max(4_000_000, round(size[0] * size[1] * fps * 0.15)))
        self.recorder.setAutoStop(True)
        self.recorder.setOutputLocation(QUrl.fromLocalFile(str(path)))
        self.video.readyToSendVideoFrame.connect(self.send_frames)
        self.recorder.errorOccurred.connect(self.failed)
        self.recorder.recorderStateChanged.connect(self.state_changed)
        self.recorder.durationChanged.connect(self.written)

    def start(self):
        self.recorder.record()
        QTimer.singleShot(0, self.send_frames)
        if self.sound is not None:
            QTimer.singleShot(0, self.send_sound)

    def written(self, _ms):
        self.stall.stop()
        self.send_frames()

    def nudge(self):
        self.allow_one = True
        self.send_frames()

    def room(self):
        """Whether the recorder has written enough to be handed another frame."""
        if self.allow_one or self.sent - self.recorder.duration() * self.fps / 1000 < AHEAD:
            self.allow_one = False
            return True
        if not self.stall.isActive():
            self.stall.start()
        return False

    def cancel(self):
        self.error = self.error or "cancelled"
        self.recorder.stop()

    def failed(self, _error, text):
        self.error = text or "error"
        self.recorder.stop()

    def state_changed(self, state):
        from PySide6.QtMultimedia import QMediaRecorder
        if state == QMediaRecorder.RecorderState.StoppedState and not self.ended:
            self.ended = True
            self.stall.stop()
            short = self.recorder.duration() < self.total * 1000 / self.fps - 500
            if not self.error and (self.sent < self.total or short):
                self.error = "stopped early"
            self.finished.emit(self.error)

    def send_frames(self):
        from PySide6.QtMultimedia import QVideoFrame
        while not self.error and self.sent <= self.total:
            if self.sent == self.total:
                if self.video.sendVideoFrame(QVideoFrame()):      # an empty frame ends the video
                    self.sent += 1
                return
            if not self.room():
                return
            image, self.held = self.held, None
            if image is None:
                try:
                    image = next(self.frames)
                except StopIteration:
                    self.total = self.sent
                    continue
            if image is not self.last_image:
                picture = image if image.format() == QImage.Format.Format_RGB32 else \
                    image.convertToFormat(QImage.Format.Format_RGB32)
                self.last_image, self.last_picture = image, picture
            # A new QVideoFrame each time: copies of one share their times. The picture behind
            # it is shared (QImage), so a slide that stays costs no copying.
            frame = QVideoFrame(self.last_picture)
            frame.setStartTime(self.sent * 1_000_000 // self.fps)
            frame.setEndTime((self.sent + 1) * 1_000_000 // self.fps)
            if not self.video.sendVideoFrame(frame):
                self.held = image                                 # sent next time there is room
                return
            self.sent += 1
            if self.sound is not None:
                self.send_sound()
            if self.sent % 5 == 0 or self.sent == self.total:
                self.progress.emit(self.sent, self.total)

    def send_sound(self):
        from PySide6.QtMultimedia import QAudioBuffer
        while not self.error and not self.sound_done:
            if self.sound_at >= len(self.sound):
                if self.audio.sendAudioBuffer(QAudioBuffer()):    # an empty buffer ends the sound
                    self.sound_done = True
                return
            # The sound stays just behind the pictures, so the written length is that of the pictures.
            if self.sent < self.total and self.sound_at // CHANNELS > max(0, self.sent - AHEAD) / self.fps * RATE:
                return
            part = self.sound[self.sound_at:self.sound_at + CHUNK * CHANNELS]
            start = self.sound_at // CHANNELS * 1_000_000 // RATE
            if not self.audio.sendAudioBuffer(QAudioBuffer(QByteArray(part.tobytes()), audio_format(), start)):
                return
            self.sound_at += len(part)
