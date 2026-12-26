"""The window before a live show: which screen has the controls and which the slide.
Run: python tests/test_screens.py, or pytest."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtGui import QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])
from app import displays  # noqa: E402
from app.audio_route import route  # noqa: E402
from app.widgets import screens_window as sw  # noqa: E402


class Screen:
    def __init__(self, x, w=1920, h=1080, ratio=1.0, name="TV"):
        self.geometry = lambda: QRect(x, 0, round(w / ratio), round(h / ratio))
        self.devicePixelRatio = lambda: ratio
        self.name = self.model = lambda: name
        self.manufacturer = lambda: ""


def monitors(*screens, here=0):
    row = sw.Monitors(QPixmap())
    row.set_screens(screens, screens[here])
    return row


def test_the_other_screen_gets_the_slide():
    a, b, c = Screen(0), Screen(1920), Screen(3840)
    row = monitors(a, b)
    assert row.chosen() == (a, b) and row.tiles[0].role == "control" and row.tiles[1].role == "slides"
    row.tiles[0].click()                                    # the slide here: the controls go over there
    assert row.chosen() == (b, a)
    row.groups[0].button(0).click()                         # and back, with the other button
    assert row.chosen() == (a, b)
    row.set_screens([a, b, c], a)                           # one more came: nothing chosen is taken away
    assert row.chosen() == (a, b)
    row.tiles[2].click()
    assert row.chosen() == (a, c)
    row.set_screens([a, b], a)                              # and its screen went
    assert row.chosen() == (a, b)


def test_the_slide_can_stay_in_live_control():
    a, b = Screen(0), Screen(1920)
    row = monitors(a, b)
    row.groups[1].button(1).click()
    assert row.chosen() == (a, None) and not row.groups[1].button(1).isChecked()
    row.set_screens([a, b], a)
    assert row.chosen() == (a, None)
    row.tiles[0].click()
    assert row.chosen() == (b, a)


def test_one_screen_and_then_a_second():
    a, b = Screen(0), Screen(-1920)
    row = monitors(a)
    assert row.chosen() == (a, None) and not row.groups and row.tiles[0].role == "slides"
    row.set_screens([a, b], a)
    assert row.chosen() == (a, b)
    left = [row.row.itemAt(n).widget() for n in range(row.row.count()) if row.row.itemAt(n).widget()]
    assert left[0].findChild(sw.Monitor) is row.tiles[1]    # drawn on the left, where it stands


def test_the_sound_follows_the_slide_until_it_is_chosen():
    kept = displays.windows_screen_info, displays.displays_mirrored, displays.soft_displays, route().available, route().match_screen
    displays.windows_screen_info = lambda screen: None
    displays.displays_mirrored, displays.soft_displays = lambda: False, lambda *_: []
    route().available = lambda: [("tv", "TV speakers"), ("pc", "Headphones")]
    route().match_screen = lambda name: "tv" if name == "TV" else None
    host = QWidget()
    try:
        window = sw.ScreensWindow(host, "A name")
        assert not window.help.isHidden() and window.here.objectName() == "primary"       # one screen here
        window.sound_touched = False
        window.monitors.set_screens([Screen(0, name="PC"), Screen(1920)], None)
        window.suggest_sound()
        assert window.sound.currentData() == "tv"
        window.monitors.tiles[0].click()
        assert window.sound.currentData() is None
        window.sound.setCurrentIndex(2)
        window.sound.activated.emit(2)
        window.monitors.tiles[1].click()
        assert window.sound.currentData() == "pc"
        window.reject()
    finally:
        displays.windows_screen_info, displays.displays_mirrored, displays.soft_displays, route().available, route().match_screen = kept


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
