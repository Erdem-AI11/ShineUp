"""Live captions: what is said into the microphone, as text on the slides, and in another language if wanted.

Everything happens on this computer. The microphone is read on the window's thread; the speech model and the
translator each have a thread of their own, so a slow translation never holds up the captions."""
import queue
import re
import threading
from collections import deque

from PySide6.QtCore import QObject, Qt, QTimer, Signal

LANGUAGES = {"en": "English", "tr": "Türkçe", "de": "Deutsch", "fr": "Français", "es": "Español", "it": "Italiano",
             "pt": "Português", "nl": "Nederlands"}
CLEAR_MS = 7000        # captions leave the slide after this long without a word
LONGEST = 220          # a sentence longer than this is cut at a comma or a space, so its translation can begin
QUIET_MS = 6000        # a microphone that gives nothing at all for this long is not working
BEHIND = 60            # this many pieces of sound waiting: the computer is too slow, the oldest are let go

ENDS = re.compile(r"([.!?…]+[\"'”’»)]*)\s+(?=(\S))")
SHORT = {"dr", "prof", "doç", "sn", "vb", "vs", "bkz", "mr", "mrs", "ms", "st", "hr", "fr", "bzw", "sr", "sra",
         "mme", "etc", "sig", "dhr", "mevr"}


def sentences(text):
    """The finished sentences at the beginning of `text`, and the rest. "3. Sınıf" and "Dr. Kaya" stay whole."""
    done, begin = [], 0
    for end in ENDS.finditer(text):
        before = text[begin:end.start()].rsplit(None, 1)
        word = before[-1] if before else ""
        if end.group(2).islower() or end.group(1) == "." and (word.isdigit() or word.casefold() in SHORT or len(word) == 1):
            continue
        done.append(text[begin:end.end(1)].strip())
        begin = end.end()
    rest = text[begin:]
    while len(rest) > LONGEST:
        cut = rest.rfind(", ", LONGEST // 2, LONGEST) + 1 or rest.rfind(" ", 0, LONGEST)
        if cut <= 0:
            break
        done.append(rest[:cut].strip())
        rest = rest[cut:].lstrip()
    return done, rest


class Script:
    """What has been said since the last pause: finished sentences, and the one being said."""

    def __init__(self):
        self.said, self.now = [], ""           # [[number, words, translation or None, is it the last one]], the open sentence
        self.taken = 0                         # sentences of the current stretch of speech already in `said`
        self.now_other = ""                    # the open sentence in the other language, as far as it is known
        self.count = 0                         # sentences so far; the open one has this number
        self.round = 0                         # goes up each time the slide is emptied
        self.started = False

    def hear(self, text, ended=False):
        """The current stretch of speech reads `text` now. Returns the sentences that were finished: [(number, words)]."""
        self.started = self.started or bool(text)
        done, rest = sentences(text)
        if ended and rest.strip():
            done.append(rest.strip())
        fresh = []
        for words in done[self.taken:]:
            fresh.append((self.count, words))
            self.said.append([self.count, words, self.now_other or None, False])     # until the whole one is translated
            self.now_other = ""
            self.count += 1
        self.taken = 0 if ended else max(self.taken, len(done))
        self.now = "" if ended else rest.strip()
        return fresh

    def translated(self, number, words, finished=True):
        if number == self.count and not finished:
            self.now_other = words
        for line in self.said:
            if line[0] == number and not line[3]:
                line[2:] = words, finished

    def clear(self):
        """After a pause the slide is empty again; what is being said stays."""
        self.said = []
        self.round += 1

    def text(self):
        return " ".join([line[1] for line in self.said] + [self.now]).strip()

    def other(self):
        """The translation, up to the first sentence that has none yet."""
        words = []
        for line in self.said:
            if line[2] is None:
                return " ".join(words)
            words.append(line[2])
        return " ".join(words + [self.now_other]).strip()

    def waiting(self):
        return any(not line[3] for line in self.said)


class Work(threading.Thread):
    """Reads sound, writes text. `speech` is made here (it takes a few seconds to load)."""

    def __init__(self, make_speech, tell):
        super().__init__(name="shineup-captions", daemon=True)
        self.make_speech, self.tell = make_speech, tell
        self.sound, self.over = queue.Queue(), False

    def run(self):
        try:
            speech = self.make_speech()
        except Exception as error:              # a damaged model, not enough memory
            self.tell("failed", str(error))
            return
        self.tell("ready", None)
        last = ""
        while not self.over:
            piece = self.sound.get()
            if piece is None:
                break
            while self.sound.qsize() > BEHIND:
                piece = self.sound.get()
                if piece is None:
                    return
            try:
                text, ended = speech.hear(*piece)
            except Exception as error:
                self.tell("failed", str(error))
                return
            if text != last or (ended and text):
                self.tell("heard", (text, ended))
            last = "" if ended else text

    def stop(self):
        self.over = True
        self.sound.put(None)


class Translate(threading.Thread):
    """Finished sentences one after another; of the open one only its latest words."""

    def __init__(self, make_translator, tell):
        super().__init__(name="shineup-translate", daemon=True)
        self.make_translator, self.tell = make_translator, tell
        self.done, self.open, self.over = deque(), None, False
        self.wake = threading.Condition()

    def add(self, number, words, finished):
        with self.wake:
            if finished:
                self.done.append((number, words))
                if self.open and self.open[0] <= number:
                    self.open = None
            else:
                self.open = (number, words)
            self.wake.notify()

    def run(self):
        try:
            translate = self.make_translator()
        except Exception as error:
            self.tell("failed", str(error))
            return
        while True:
            with self.wake:
                while not (self.done or self.open or self.over):
                    self.wake.wait()
                if self.over:
                    return
                finished = bool(self.done)
                if finished:
                    number, words = self.done.popleft()
                else:
                    (number, words), self.open = self.open, None
            try:
                other = translate(words)
            except Exception as error:
                self.tell("failed", str(error))
                return
            self.tell("translated", (number, other, finished))

    def stop(self):
        with self.wake:
            self.over = True
            self.wake.notify()


class Microphone(QObject):
    """The chosen microphone (or Windows' own choice): `heard(bytes, format)` as long as it is open."""
    heard = Signal(object, object)
    lost = Signal()

    def __init__(self, ident="", parent=None, rate=16000):
        super().__init__(parent)
        self.rate = rate
        self.ident, self.source, self.stream, self.format = ident, None, None, None
        self.watch = QTimer(self, interval=1000)        # PySide cannot hand over the signal that tells of a change
        self.watch.timeout.connect(self.look_after)

    @staticmethod
    def every():
        """[(id, name)] of the microphones there are."""
        from PySide6.QtMultimedia import QMediaDevices
        return [(bytes(one.id()).decode("utf-8", "replace"), one.description()) for one in QMediaDevices.audioInputs()]

    def device(self):
        from PySide6.QtMultimedia import QMediaDevices
        for one in QMediaDevices.audioInputs():
            if self.ident and bytes(one.id()).decode("utf-8", "replace") == self.ident:
                return one
        return QMediaDevices.defaultAudioInput()

    def open(self):
        from PySide6.QtMultimedia import QAudioFormat, QAudioSource
        device = self.device()
        if device.isNull():
            return False
        wanted = QAudioFormat()
        wanted.setSampleRate(self.rate)
        wanted.setChannelCount(1)
        wanted.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self.format = wanted if device.isFormatSupported(wanted) else device.preferredFormat()
        self.source = QAudioSource(device, self.format, self)
        self.source.setBufferSize(self.format.bytesForDuration(1_000_000))     # a busy second loses nothing
        self.stream = self.source.start()
        if self.stream is None or broken(self.source):
            self.close()
            return False
        self.stream.readyRead.connect(self.read)
        self.watch.start()
        return True

    def read(self):
        if self.stream is not None:
            data = bytes(self.stream.readAll())
            if data:
                self.heard.emit(data, self.format)

    def look_after(self):
        """Pulled out, or taken by another program."""
        if self.source is not None and broken(self.source):
            self.close()
            self.lost.emit()

    def close(self):
        self.watch.stop()
        source, self.source, self.stream = self.source, None, None
        if source is not None:
            source.stop()
            source.deleteLater()


def broken(source):
    """By name: what error() gives is never equal to QAudio.Error.NoError, PySide has that list twice."""
    return source.error().name != "NoError"


def loudness(data, sound):
    """0 to 1, the loudest moment in a piece of sound."""
    from PySide6.QtMultimedia import QAudioFormat
    kind, full = {QAudioFormat.SampleFormat.Int16: ("h", 32768), QAudioFormat.SampleFormat.Int32: ("i", 2 ** 31),
                  QAudioFormat.SampleFormat.Float: ("f", 1.0)}.get(sound.sampleFormat(), ("B", 256))
    size = sound.bytesPerSample()
    values = memoryview(data)[:len(data) // size * size].cast(kind)[::7]
    return min(1.0, max((abs(value) for value in values), default=0) / full)


class Captions(QObject):
    """The captions of one show. `changed` whenever there is something else to see."""
    changed = Signal()
    _told = Signal(object, str, object)

    def __init__(self, make_speech, make_translator=None, microphone=None, parent=None):
        super().__init__(parent)
        self.script = Script()
        self.state = "loading"                  # "loading", "on", "silent" (nothing from the microphone), "failed" or "spent"
        self.problem = ""
        self.microphone = microphone
        self.work = self.translate = None
        self.translating = make_translator is not None
        self._told.connect(self.told, Qt.ConnectionType.QueuedConnection)
        self.pause = QTimer(self, singleShot=True, interval=CLEAR_MS)
        self.pause.timeout.connect(self.paused)
        self.quiet = QTimer(self, singleShot=True, interval=QUIET_MS)
        self.quiet.timeout.connect(lambda: self.turn("silent"))
        run = object()                          # what a stopped thread still tells is not heard
        self.run = run

        def tell(what, value):
            try:
                self._told.emit(run, what, value)
            except RuntimeError:                # the show is gone
                pass
        self.work = Work(make_speech, tell)
        if make_translator is not None:
            self.translate = Translate(make_translator, tell)
        if microphone is not None:
            microphone.setParent(self)
            microphone.heard.connect(self.sound)
            microphone.lost.connect(lambda: self.turn("silent"))

    def start(self):
        self.work.start()
        if self.translate is not None:
            self.translate.start()

    def stop(self):
        self.run = None                         # its threads may not have begun yet; stopping them is no matter
        self.pause.stop()
        self.quiet.stop()
        if self.microphone is not None:
            self.microphone.close()
        for thread in (self.work, self.translate):
            if thread is not None:
                thread.stop()

    def turn(self, state, problem=""):
        if self.state != "failed" and (state, problem) != (self.state, self.problem):
            self.state, self.problem = state, problem
            self.changed.emit()

    def sound(self, data, sound):
        if self.quiet.isActive() or self.state == "silent":
            if loudness(data, sound) > 0:       # a forbidden microphone gives exact silence, and so, between
                self.quiet.stop()               # words, does one that takes out noise: only the start counts
                self.turn("on")
        self.work.sound.put((data, sound.sampleRate(), sound.channelCount(), sound.sampleFormat().name))

    def told(self, run, what, value):
        if run is not self.run or self.run is None:
            return
        if what == "ready":
            opened = self.microphone is None or self.microphone.open()
            self.turn("on" if opened else "silent")
            if opened and self.microphone is not None:
                self.quiet.start()
        elif what == "failed":
            if self.microphone is not None:
                self.microphone.close()
            self.quiet.stop()
            self.turn("failed", value)
        elif what == "heard":
            self.heard(*value)
        elif what == "translated":
            self.script.translated(*value)
            self.changed.emit()

    def heard(self, text, ended):
        fresh = self.script.hear(text, ended)
        if self.translate is not None:
            for number, words in fresh:
                self.translate.add(number, words, True)
            if len(self.script.now.split()) > 3:
                self.translate.add(self.script.count, self.script.now, False)
        self.pause.start()
        self.changed.emit()

    def paused(self):
        if self.translate is not None and self.script.waiting():
            self.pause.start(1000)              # its translation is still on the way
            return
        self.script.clear()
        self.changed.emit()
