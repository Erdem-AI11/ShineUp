"""The windows for music: choosing it while a presentation is made, and the player beside the show."""
import apart  # noqa: F401  (settings and files of the tests' own)
import os
import sys
import tempfile
import wave
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPoint, Qt                       # noqa: E402
from PySide6.QtTest import QTest                            # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget         # noqa: E402

app = QApplication.instance() or QApplication([])

from app.widgets import music_player                        # noqa: E402
from app.widgets.media import SlideMusic                    # noqa: E402
from app.widgets.music_edit import SlidePlaylist            # noqa: E402
from app.widgets.music_player import PlaylistPlayer, SlideMusicBar, track_name  # noqa: E402

folder = Path(tempfile.mkdtemp())
FILES = []
for number in range(4):
    path = folder / f"Song {number}.wav"
    with wave.open(str(path), "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(8000)
        sound.writeframes(b"\0\0" * 8000 * (number + 1))    # nothing but silence
    FILES.append(path)
TRACKS = [{"name": path.name, "path": str(path)} for path in FILES]


class Player:
    """What SlideMusic holds, without a sound device."""

    def __init__(self):
        self.on, self.place = False, 0

    def isPlaying(self): return self.on
    def play(self): self.on = True
    def pause(self): self.on = False
    def isSeekable(self): return True
    def position(self): return self.place
    def duration(self): return 60000
    def setPosition(self, place): self.place = place


owners = []


def owner():
    window = QWidget()
    owners.append(window)
    window._theme_is_light, window.active_project_path = True, None
    window.resize(900, 700)
    return window


def inside(window):
    """Every part that is seen lies whole inside its place, and none lies over another."""
    parts = [part for part in window.transport.children() if isinstance(part, QWidget) and part.isVisible()]
    for part in parts:
        assert window.transport.rect().adjusted(-7, -4, 7, 4).contains(part.geometry()), (part, part.geometry())
    for one in parts:
        for two in parts:
            assert one is two or not one.geometry().adjusted(1, 1, -1, -1).intersects(two.geometry().adjusted(1, 1, -1, -1)), \
                (one.accessibleName(), one.geometry(), two.accessibleName(), two.geometry())


def test_player_sizes():
    top = owner()
    window = PlaylistPlayer(top, TRACKS, None)
    window.show()
    for size in ((460, 560), (340, 300), (400, 400), (900, 800)):
        window.resize(*size)
        QTest.qWait(10)
        assert (window.width(), window.height()) == size
        inside(window)
        assert window.rows.geometry().bottom() < window.transport.y()
    window.toggle_mini()
    assert window.height() == 90 and not window.rows.isVisible() and window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    for wide in (320, 440, 900):
        window.resize(wide, 90)
        QTest.qWait(10)
        inside(window)
        assert window.transport.x() + window.now.geometry().right() < window.mini.x()
    window.resize(500, 90)
    window.toggle_mini()
    assert (window.width(), window.height()) == (900, 800) and window.rows.isVisible()      # as it was left
    window.toggle_mini()
    assert window.width() == 500
    window.close()


def test_player_theme_and_names():
    top = owner()
    window = PlaylistPlayer(top, TRACKS, None)
    assert window._theme_is_light
    window.restyle(False)
    assert not window._theme_is_light
    assert track_name(TRACKS[0]) == "Song 0" and track_name({"name": "Op. 9 No. 2"}) == "Op. 9 No. 2"
    assert not window.transport.previous.isEnabled() and window.transport.play.isEnabled()
    for count in (1, 2, 0):
        window.cycle_repeat()
        assert window.repeat_count == count and window.transport.repeat.isChecked() == bool(count)
    window.reject()


def test_player_keys():
    top = owner()
    window = PlaylistPlayer(top, TRACKS, None)
    asked = []
    window.audio.enter = lambda key, track, _folder: asked.append(track["path"])
    window.start(1)
    assert asked == [str(FILES[1])] and window.now.text() == "Song 1" and window.transport.count.text() == "2 / 4"
    window.transport.next.click()
    window.transport.next.click()
    assert window.index == 3 and not window.transport.next.isEnabled()
    window.transport.previous.click()
    assert window.index == 2
    window.transport.player = Player()
    window.transport.refresh()
    window.transport.forward.click()
    assert window.transport.player.place == 10000
    window.transport.speaker.click()
    assert window.transport.volume_value == 0
    window.transport.speaker.click()
    assert window.transport.volume_value == 70
    window.transport.player = None
    window.close()


def test_edit_order_and_removing():
    top = owner()
    kept = [dict(TRACKS[0], loop=True, volume=40), *TRACKS[1:]]
    window = SlidePlaylist(top, kept)
    window.show()
    assert window.tracks == kept
    assert window.rows.model().moveRow(window.rows.rootIndex(), 0, window.rows.rootIndex(), 3)      # what a drag does
    assert [t["name"] for t in window.tracks] == ["Song 1.wav", "Song 2.wav", "Song 0.wav", "Song 3.wav"]
    assert window.tracks[2]["loop"] and window.tracks[2]["volume"] == 40
    box = window.rows.visualItemRect(window.rows.item(1))
    QTest.mouseClick(window.rows.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(box.right() - 10, box.center().y()))
    assert [t["name"] for t in window.tracks] == ["Song 1.wav", "Song 0.wav", "Song 3.wav"]
    QTest.mouseClick(window.rows.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(200, box.center().y()))
    assert len(window.tracks) == 3 and window.rows.currentRow() == 1                               # the name only chooses
    QTest.keyClick(window.rows, Qt.Key.Key_Delete)
    assert [t["name"] for t in window.tracks] == ["Song 1.wav", "Song 3.wav"]
    window.append_paths([FILES[2], folder / "none.mp3", __file__])
    assert [t["name"] for t in window.tracks] == ["Song 1.wav", "Song 3.wav", "Song 2.wav"]
    window.accept()
    assert len(window.tracks) == 3


def test_edit_one_track():
    top = owner()
    window = SlidePlaylist(top, [], single_track=True)
    window.show()
    window.append_paths(FILES[:2])
    assert [t["name"] for t in window.tracks] == ["Song 0.wav"]
    window.append_paths(FILES[2:3])
    assert [t["name"] for t in window.tracks] == ["Song 2.wav"]
    window.remove(0)
    assert window.tracks == []
    window.grab()                                                                                  # the empty look
    window.reject()


def test_listening():
    top = owner()
    window = SlidePlaylist(top, TRACKS)
    window.show()
    heard = []

    def enter(key, track, _folder):
        heard.append(track["name"])
        window.audio.player = Player()
        window.audio.player.on = True
    window.audio.enter = enter
    window.audio.clear = lambda: heard.append("quiet")
    window.audio.toggle = lambda: heard.append("toggle")
    box = window.rows.visualItemRect(window.rows.item(1))
    spot = QPoint(12, box.center().y())
    QTest.mouseClick(window.rows.viewport(), Qt.MouseButton.LeftButton, pos=spot)
    assert heard[-1] == "Song 1.wav" and window.playing_row() == 1 and window.listening()
    QTest.mouseClick(window.rows.viewport(), Qt.MouseButton.LeftButton, pos=spot)
    assert heard[-1] == "toggle"
    window.remove(1)
    assert heard[-1] == "quiet" and window.playing_row() == -1
    window.listen(0)
    window.reject()
    assert heard[-1] == "quiet"
    window.audio.player = None


def test_lengths():
    top = owner()
    window = SlidePlaylist(top, TRACKS[:2])
    window.show()
    for _ in range(80):
        if all(music_player.Lengths.of(path) for path in FILES[:2]):
            break
        QTest.qWait(50)
    assert [round(music_player.Lengths.of(path) / 1000) for path in FILES[:2]] == [1, 2]
    assert getattr(window.lengths.player, "audioOutput", lambda: None)() is None                   # it can not be heard
    window.reject()
    assert window.lengths.player is None


def test_desk_bar():
    bar = SlideMusicBar()
    bar.audio.enter = lambda key, track, _folder: setattr(bar.audio, "player", None)
    bar.enter("a", None, None)
    assert bar.isHidden()
    bar.transport.name("A long name for a piece of music that does not end")
    for wide in (420, 560, 900):
        bar.resize(wide, bar.height())
        bar.show()
        inside(bar)
    bar.hide()


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            while owners:                       # as the app does: a window is deleted once it is closed, not at the very end
                owners.pop().deleteLater()
            QTest.qWait(20)
            print("ok", name, flush=True)
    sys.stdout.flush()
    os._exit(0)
