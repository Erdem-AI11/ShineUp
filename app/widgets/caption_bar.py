"""The strip the live captions are read from, and what turns them on in a show."""
import importlib

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter
from PySide6.QtWidgets import QWidget

from app import pro
from app.core import msg
from app.design import CORNER, face

SIZES = {"small": .032, "medium": .042, "large": .056}      # the letters, as a share of the slide's height
LINES = 2


def wrapped(text, width, advance, begin=0):
    """[(from, to)] of the lines the text takes from `begin` on. Words already placed never move when more are added."""
    lines, start, end, used, at, space = [], begin, begin, 0.0, begin, advance(" ")
    for word in text[begin:].split(" "):
        wide = advance(word)
        if used and used + space + wide > width:
            lines.append((start, end))
            start, used = at, 0.0
        used += wide + (space if used else 0)
        end = at + len(word)
        at = end + 1
    if text[start:end].strip():
        lines.append((start, end))
    return lines


class Rolling:
    """The last lines of a text that grows. Lines that have rolled away are not laid out again."""

    def __init__(self):
        self.begin, self.round = 0, None

    def lines(self, text, count, width, advance, round_, settled):
        if round_ != self.round or self.begin > len(text):
            self.begin, self.round = 0, round_
        placed = wrapped(text, width, advance, self.begin)
        spare = len(placed) - count - 6
        if spare > 0 and placed[spare][0] <= settled:
            self.begin = placed[spare][0]
        return [text[a:b] for a, b in placed[-count:]]


class CaptionBar(QWidget):
    """Lies over a slide and lets every click through."""

    def __init__(self, host, area, look):
        super().__init__(host)
        self.setObjectName("captionBar")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.area, self.look = area, look       # where the slide lies in the host; the settings
        self.lift = lambda: 0                   # what stands at the slide's foot and must stay free
        self.main, self.above = Rolling(), Rolling()
        self.shown = ([], [])                   # the small lines above, the lines
        self.words = {}
        self.hide()
        host.installEventFilter(self)

    def eventFilter(self, host, event):
        if event.type() == event.Type.Resize and self.isVisible():
            self.place()
        return False

    def measure(self, size):
        kept = self.words.get(size)
        if kept is None or len(kept[1]) > 4000:
            self.words = {key: value for key, value in self.words.items() if len(self.words) < 4 and key != size}
            kept = self.words[size] = (QFontMetricsF(face(size, True)), {})
        metrics, known = kept

        def advance(word):
            if word not in known:
                known[word] = metrics.horizontalAdvance(word)
            return known[word]
        return metrics, advance

    def tell(self, captions):
        self.captions = captions
        self.place()

    def place(self):
        captions = self.captions
        slide = self.area()
        if slide.isEmpty():
            slide = QRectF(self.parentWidget().rect())
        size = max(7, round(SIZES.get(self.look.get("size"), SIZES["medium"]) * min(slide.height(), slide.width() * .75)))
        small = max(6, round(size * .7))
        pad = round(size * .55)
        width = round(slide.width() * (.8 if slide.width() > slide.height() else .92))
        script, words_instead = captions.script, note(captions)
        metrics, advance = self.measure(size)
        line = round(metrics.height() * 1.08)
        above, tall = [], 0
        if words_instead:
            words = wrapped(words_instead, width - 2 * pad, advance)
            main = [words_instead[a:b] for a, b in words]
            width = min(width, round(max(advance(words) for words in main)) + 2 * pad + 2)
        else:
            settled = len(" ".join(one[1] for one in script.said))
            if captions.translating:
                other = script.other()
                done = len(" ".join(one[2] or "" for one in script.said if one[3]))
                main = self.main.lines(other, LINES, width - 2 * pad, advance, script.round, done)
                if self.look.get("both"):
                    metrics_small, advance_small = self.measure(small)
                    tall = round(metrics_small.height() * 1.15)
                    above = self.above.lines(script.text(), 1, width - 2 * pad, advance_small, script.round, settled)
            else:
                main = self.main.lines(script.text(), LINES, width - 2 * pad, advance, script.round, settled)
        self.shown = (above, main)
        if not above and not main:
            self.hide()
            return
        height = tall + line * (len(main) if words_instead else LINES) + 2 * round(pad * .7)
        margin = round(slide.height() * .04)
        left = round(slide.center().x() - width / 2)
        if self.look.get("place") == "top":
            top = round(slide.top() + margin)
        else:
            top = round(slide.bottom() - max(margin, self.lift()) - height)
        self.sizes = (size, small, pad, line, tall)
        self.setGeometry(left, top, width, height)
        if not self.isVisible():
            self.show()
            self.raise_()
        self.update()

    def paintEvent(self, _event):
        size, small, pad, line, tall = self.sizes
        above, main = self.shown
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(14, 15, 17, 224))
        corner = max(CORNER, size * .14)
        p.drawRoundedRect(QRectF(self.rect()), corner, corner)
        top = round(pad * .7)
        flags = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine | Qt.TextFlag.TextDontClip
        if above:
            p.setFont(face(small, True))
            p.setPen(QColor("#b4b9c1"))
            p.drawText(QRectF(pad, top, self.width() - 2 * pad, tall), flags, above[-1])
        p.setFont(face(size, True))
        p.setPen(QColor("#ffffff"))
        for number, words in enumerate(main):
            p.drawText(QRectF(pad, top + tall + number * line, self.width() - 2 * pad, line), flags, words)
        p.end()


class ShowCaptions(QObject):
    """The captions of a show: `hosts` are the pictures of the slide they lie on, [(widget, where the slide is)]."""
    turned = Signal()                           # on or off

    def __init__(self, window, hosts, lift=None, parent=None):
        super().__init__(parent or window)
        self.window, self.hosts, self.lift = window, hosts, lift
        self.captions, self.bars = None, []
        self.spent = 0                          # seconds of captions in this show
        self.meter = QTimer(self, interval=1000)
        self.meter.timeout.connect(self.count)

    def look(self):
        from app.widgets.caption_window import choices
        return choices(self.window)

    def running(self):
        return self.captions is not None

    def toggle(self):
        """On and off. Without its files, or the first time, the settings come first."""
        if self.running():
            self.stop()
            return
        from app.caption_models import missing
        look = self.look()
        if not look.get("seen") or missing(look["speak"], look["into"]):
            self.settings()
        else:
            self.start()

    def settings(self, over=None):
        from app.widgets.caption_window import CaptionWindow
        before = {key: self.look()[key] for key in ("mic", "speak", "into")}
        dialog = CaptionWindow(over or self.hosts[0][0].window(), self.window, in_show=True, running=self.running())
        wanted = dialog.exec()
        dialog.deleteLater()
        if not wanted:
            return
        if self.running() and {key: self.look()[key] for key in before} == before:
            for bar in self.bars:
                bar.look = self.look()
                bar.place()
            return
        self.stop()
        self.start()

    def start(self):
        from app import caption_engines, caption_models
        from app.captions import Captions, Microphone
        look = self.look()
        ways = caption_models.ways(look["speak"], look["into"])
        speech, others = ([caption_models.folder(pack) for pack in packs]
                          for packs in (caption_models.speech(look["speak"]), ways or []))
        engine = caption_engines.Moonshine if len(speech) > 1 else caption_engines.Speech
        self.captions = Captions(lambda: engine(*speech, look["speak"]),
                                 (lambda: caption_engines.Translator(others)) if others else None,
                                 Microphone(look["mic"]), self)
        self.show_on_slides(look)
        self.turned.emit()
        if self.used_up():
            self.run_out()
            return
        self.meter.start()
        captions, needed = self.captions, caption_engines.libraries(bool(others), len(speech) > 1)
        QTimer.singleShot(60, self, lambda: self.prepare(captions, needed))      # first the strip that says so

    def used_up(self):
        return self.spent >= pro.CAPTION_MINUTES * 60 and not pro.unlimited()

    def count(self):
        if self.captions is not None and self.captions.state == "on":
            self.spent += 1
            if self.used_up():
                self.run_out()

    def run_out(self):
        """The strip says so for a moment, then it goes."""
        captions = self.captions
        self.meter.stop()
        captions.stop()
        captions.turn("spent")
        QTimer.singleShot(6000, self, lambda: self.stop() if captions is self.captions else None)

    def end_show(self):
        self.stop()
        self.spent = 0

    def prepare(self, captions, libraries):
        """Loads the libraries here, one between two frames: on a thread beside a running show Python gives them so
        little time that it took half a minute."""
        if captions is not self.captions:
            return                              # turned off meanwhile
        if not libraries:
            captions.start()
            return
        try:
            importlib.import_module(libraries[0])
        except (ImportError, OSError) as error:
            captions.turn("failed", str(error))
            return
        QTimer.singleShot(15, self, lambda: self.prepare(captions, libraries[1:]))

    def show_on_slides(self, look):
        for widget, area in self.hosts:
            bar = CaptionBar(widget, area, look)
            bar.lift = self.lift or bar.lift
            self.bars.append(bar)
        self.captions.changed.connect(self.changed)
        self.changed()

    def changed(self):
        for bar in self.bars:
            bar.tell(self.captions)

    def stop(self):
        self.meter.stop()
        captions, self.captions = self.captions, None
        if captions is not None:
            captions.stop()
            captions.deleteLater()
        for bar in self.bars:
            bar.hide()
            bar.deleteLater()
        self.bars = []
        self.turned.emit()


def note(captions):
    """What the strip says when there are no captions to show."""
    if captions.state == "loading":
        return str(msg("Getting ready…"))
    if captions.state == "silent":
        return str(msg("No sound from the microphone"))
    if captions.state == "spent":
        return str(msg("The {0} minutes of live captions are over", pro.CAPTION_MINUTES))
    if captions.state == "failed":
        return str(msg("The captions stopped working"))
    return "" if captions.script.started else str(msg("Listening…"))
