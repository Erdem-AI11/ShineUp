"""The short signals of a contest. They are made here, so there is no sound file to carry along, and played
with QSoundEffect, which starts at once."""
import math
import struct
from array import array
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QDir, QObject, QTemporaryDir, QUrl

RATE = 22050
enabled = True                                 # Settings > Presenting > Contest sounds
TUNES = {                                      # name: (length, loudness, the notes: (begins at, pitch, how quickly it fades))
    "go": (.5, .24, ((0.0, 880.0, 9),)),
    "over": (.9, .24, ((0.0, 523.25, 6), (.14, 392.0, 5))),
    "answer": (1.3, .24, ((0.0, 659.26, 6), (.11, 783.99, 6), (.22, 1046.5, 4))),
    "podium": (5.2, .24, ((.5, 392.0, 5), (.6, 493.88, 5), (1.7, 440.0, 5), (1.8, 554.37, 5), (3.1, 523.25, 2.4),
                          (3.1, 659.26, 2.4), (3.22, 783.99, 2.2), (3.4, 1046.5, 1.8), (3.75, 1318.5, 1.6))),
}


def tune_wav(name):
    """Soft bell strokes, as the bytes of a sound file."""
    length, loud, notes = TUNES[name]
    values = [0.0] * int(RATE * length)
    for begin, pitch, fade in notes:
        first = int(begin * RATE)
        for n in range(first, min(len(values), first + int(RATE * 5 / fade))):
            t = (n - first) / RATE
            values[n] += min(1.0, t / .006) * (math.exp(-fade * t) * math.sin(2 * math.pi * pitch * t)
                                               + .33 * math.exp(-1.9 * fade * t) * math.sin(4 * math.pi * pitch * t))
    last = min(len(values), RATE // 50)        # no click where the sound ends
    for n in range(last):
        values[-1 - n] *= n / last
    body = array("h", (int(max(-1.0, min(1.0, v * loud)) * 32767) for v in values)).tobytes()
    return (b"RIFF" + struct.pack("<I", 36 + len(body)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, RATE, RATE * 2, 2, 16)
            + b"data" + struct.pack("<I", len(body)) + body)


class Sounds(QObject):
    def __init__(self, names, parent=None):
        super().__init__(parent)
        self.effects = {}
        self.folder = QTemporaryDir(QDir.tempPath() + "/shineup-sounds-XXXXXX")     # gone with the app
        maker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="shineup-sounds")
        self.waves = {name: maker.submit(tune_wav, name) for name in names}         # ready before they are needed
        maker.shutdown(wait=False)

    def play(self, name):
        if not enabled:
            return
        from app.audio_route import route
        effect = self.effects.get(name)
        if effect is None:
            path = self.folder.filePath(name + ".wav")
            try:
                with open(path, "wb") as file:
                    file.write(self.waves[name].result())
            except OSError:
                return                         # a full or locked disk: the show goes on without the sound
            effect = self.effects[name] = _effect(self)
            route().register(effect)
            effect.setSource(QUrl.fromLocalFile(path))
        effect.play()

    def stop(self):
        for effect in self.effects.values():
            effect.stop()


def _effect(parent):
    from PySide6.QtMultimedia import QSoundEffect

    class Effect(QSoundEffect):
        setDevice = QSoundEffect.setAudioDevice             # what the audio route calls its outputs by
    return Effect(parent)
