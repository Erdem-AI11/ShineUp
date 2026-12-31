"""The laser a phone moves: a few places a second become an even way, on every screen, and it goes out with the phone.
Run: python tests/test_phone_laser.py, or pytest."""
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(tempfile.mkdtemp())
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apart  # noqa: E402,F401
import app.core as core  # noqa: E402

core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE = ROOT / "p", ROOT, ROOT / "s.json"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE.write_text(json.dumps({"animations_enabled": False, "language": "en"}))

from PySide6.QtCore import QObject, QRectF  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication([])
import app.phone_laser as phone_laser  # noqa: E402
from app import phone_remote  # noqa: E402
from app.phone_laser import PhoneLaser  # noqa: E402
from app.widgets.toolbox import PresenterTools  # noqa: E402


class Clock:
    now = 100.0

    def monotonic(self):
        return self.now


def laser():
    wall = QWidget()
    wall.resize(960, 540)
    made = PhoneLaser(wall, lambda: PresenterTools(wall, lambda: QRectF(wall.rect()), lambda: None, boxed=False, by_hand=False))
    made.wall = wall
    return made


def test_the_dot_goes_evenly_between_a_few_places():
    clock = phone_laser.time = Clock()
    dot = laser()
    places = []
    for step in range(1, 101):                          # a phone that crosses the slide in a second, heard ten times
        clock.now = 100 + step / 100
        if step % 10 == 0:
            dot.message({"way": [[5000 + (step - back) * 10, (step - back) * 100, 5000] for back in (8, 6, 4, 2, 0)], "every": 100})
        if dot.shown():
            dot.step()
            places.append(dot.tools.state.pointer.x())
    ways = [b - a for a, b in zip(places[15:], places[16:])]
    assert min(ways) > .005 and max(ways) < .015, (min(ways), max(ways))
    assert places[-1] > .85, "and stays close behind the hand"
    dot.stop()
    assert not dot.shown() and not dot.clock.isActive()


def test_it_goes_out_when_the_phone_is_silent_and_takes_no_nonsense():
    clock = phone_laser.time = Clock()
    dot = laser()
    for nonsense in ({}, {"way": []}, {"way": 5}, {"way": [[1, 2]]}, {"way": [["a", 1, 2]]}, {"way": [[1, None, 2]]},
                     {"way": [[float("nan"), 1, 2]]}, {"way": [[1, 1, 1]], "every": "x"}):
        dot.message(nonsense)
        assert not dot.shown(), nonsense
    dot.message({"way": [[9000, 99999, -5]], "every": 100})
    assert dot.shown() and dot.tools.state.pointer.toTuple() == (1.0, 0.0), "never beside the slide"
    dot.message({"way": [[10, 5000, 5000]], "every": 100})          # the page was opened anew
    clock.now += .2
    dot.step()
    assert dot.tools.state.pointer.toTuple() == (.5, .5)
    clock.now += phone_laser.GONE + .1
    dot.step()
    assert not dot.shown()
    dot.message({"way": [[10, 5000, 5000]]})
    dot.message({"off": True})
    assert not dot.shown()


def test_the_short_way_is_close_behind_and_a_stumbling_network_never_takes_the_dot_back():
    clock = phone_laser.time = Clock()
    dot = laser()
    places, late, waiting = [], (0, 3, 1, 30, 2, 0, 12, 1), []
    for step in range(1, 1001):                         # a millisecond each; a place every 16
        clock.now = 100 + step / 1000
        if step % 16 == 0:
            arrives = max(step + late[step // 16 % 8], waiting[-1][0] if waiting else 0)
            waiting.append((arrives, {"way": [[5000 + step, step * 10, 5000]], "every": 16, "direct": True}))
        while waiting and waiting[0][0] <= step:
            dot.message(waiting.pop(0)[1])
        if step % 16 == 5 and dot.shown():
            dot.step()
            places.append((step / 1000, dot.tools.state.pointer.x()))
    behind = [now - place for now, place in places[10:]]
    assert max(behind) < .07, max(behind)
    assert all(b[1] >= a[1] for a, b in zip(places, places[1:]))
    # A message that went the long way comes after its time: nothing happens.
    before = list(dot.way)
    dot.message({"way": [[5900, 100, 100]], "every": 66})
    assert dot.way == before and dot.direct
    dot.stop()


def test_the_layer_leaves_the_mouse_alone():
    from PySide6.QtCore import Qt
    dot = laser()
    dot.message({"way": [[10, 5000, 5000]]})
    layer = dot.tools.layer
    assert dot.tools.box is None and layer.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    dot.wall.show()
    app.processEvents()
    picture = dot.wall.grab().toImage()
    assert picture.pixelColor(picture.width() // 2, picture.height() // 2) != QColor(picture.pixelColor(5, 5))
    dot.stop()


def test_only_the_paired_phone_moves_it():
    heard = []

    class Host(QObject):
        phone_laser = SimpleNamespace(message=heard.append, stop=lambda: heard.append("stop"))

        def phone_state(self):
            return {"slide": 1, "total": 1}
    host = Host()
    keep = phone_remote.PhoneRemote.connect_socket, phone_remote.PhoneRemote.check_internet
    phone_remote.PhoneRemote.connect_socket = phone_remote.PhoneRemote.check_internet = lambda self: None
    try:
        remote = phone_remote.PhoneRemote(host)
        sent = []
        remote.joined, remote.write = True, sent.append
        remote.handle({"t": "laser", "id": "one", "way": [[1, 2, 3]]})
        assert not heard
        remote.handle({"t": "hello", "id": "one"})
        states = [m["payload"]["payload"] for m in sent if m["payload"]["payload"]["t"] == "state"]
        assert states and states[-1]["laser"] is True
        remote.handle({"t": "laser", "id": "two", "way": [[1, 2, 3]]})
        assert not heard
        remote.handle({"t": "laser", "id": "one", "way": [[1, 2, 3]]})
        assert len(heard) == 1
        host._phone_laser = host.phone_laser
        remote.stop()
        assert heard[-1] == "stop"
    finally:
        phone_remote.PhoneRemote.connect_socket, phone_remote.PhoneRemote.check_internet = keep


def test_the_page_on_the_website_is_the_one_served_here():
    root = Path(__file__).resolve().parents[1]
    for name in ("index.html", "remote.css", "remote.js"):
        assert (root / "docs" / "r" / name).read_bytes() == (root / "assets" / "remote" / name).read_bytes(), name


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print(name, "ok", flush=True)
    os._exit(0)
