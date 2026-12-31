"""What a hand does on the phone remote: turning a 3D model, the short way to the computer, and the slide's picture step by step.
Run: python tests/test_phone_hand.py, or pytest."""
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(tempfile.mkdtemp())
SCREENS = ROOT / "screens.json"
SCREENS.write_text(json.dumps({"screens": [
    {"name": "desk", "x": 0, "y": 0, "width": 1600, "height": 1000, "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1},
    {"name": "wall", "x": 1600, "y": 0, "width": 1920, "height": 1080, "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["QT_QPA_PLATFORM"] = "offscreen:configfile=screens.json"       # a colon in the path ends it, so from its folder
os.chdir(ROOT)
import apart  # noqa: E402,F401  (first: keeps the user's own files out of it)
import app.core as core                                                    # noqa: E402

core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE, core.MEDIA_DIR = ROOT / "p", ROOT, ROOT / "s.json", ROOT / "assets" / "media"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE.write_text(json.dumps({"animations_enabled": True, "language": "en"}))

from PySide6.QtGui import QColor                                           # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication                                 # noqa: E402

app = QApplication([])
import app.widgets.board_view as board_view                                # noqa: E402
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
from app.window.main_window import StageOne                                # noqa: E402

board_view.FOLDER = ROOT / "board"
notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *_: "Hand"

from app import models, phone_remote                                       # noqa: E402
from app.phone_models import SILENT, PhoneModels                           # noqa: E402
from app.phone_picture import seen_picture                                 # noqa: E402
from app.widgets.solo_show import SoloShow                                 # noqa: E402

RED, GREEN = QColor("#d02020"), QColor("#20a040")


def quiet(self, _keep=StageOne.new_workspace_window, **more):
    window = _keep(self, **more)
    window.recovery_dir = ROOT
    return window


StageOne.new_workspace_window = quiet
window = StageOne(None)
window.recovery_dir = ROOT
window.show()
QTest.qWait(300)
window.start_blank_slide()
QTest.qWait(300)
canvas = window.slide_canvas
for place, colour in ((100, RED), (500, GREEN)):                            # two that come one after the other, each with a click
    canvas.add_shape("rectangle")
    canvas.items[-1].update(x=place, y=100, w=200, h=200, color=QColor(colour), entry_effect="fade", entry_start="click", entry_duration=150)
assert window.save_design_project()


def reds_and_greens(image):
    """Which of the two are on the small picture."""
    wide, high = image.width() / 960, image.height() / 540
    return tuple(abs(image.pixelColor(round(x * wide), round(200 * high)).hue() - colour.hue()) < 12
                 and image.pixelColor(round(x * wide), round(200 * high)).saturation() > 100
                 for x, colour in ((200, RED), (600, GREEN)))


def walk(host):
    """Forward and back again: the phone's picture is what the audience sees, and is sent anew at every step."""
    pictures, keys = [], []
    for action in (None, "next", "next", "previous", "previous"):
        if action:
            host.phone_action(action)
        # at once, while the animation still runs: the picture is that of the step
        pictures.append(reds_and_greens(host.phone_thumbnail()))
        keys.append(host.phone_state()["thumb_key"])
        QTest.qWait(250)
        assert reds_and_greens(host.phone_thumbnail()) == pictures[-1]
        assert host.phone_state()["thumb_key"] == keys[-1]
    assert pictures == [(False, False), (True, False), (True, True), (True, False), (False, False)], pictures
    assert keys[0] != keys[1] != keys[2] != keys[3] and keys[1] == keys[3] and keys[0] == keys[4]
    # The editor's own small pictures still show everything.
    assert reds_and_greens(window.render_design_page(window.design_pages[0], 480, 480)) == (True, True)


def test_the_show_on_one_screen_gives_the_phone_what_is_seen():
    show = SoloShow(window, window.design_pages, 0)
    show.resize(960, 540)
    show.show()
    QTest.qWait(200)
    walk(show)
    # A model on the real slide: the phone gets its place, and a finger there turns it.
    model = {**show.renderer.items[0], "type": "image", "model": {"path": "here", "pitch": 0}, "x": 0, "y": 0, "w": 480, "h": 270}
    model.pop("entry_effect")
    models.models().loaded["here"] = object()
    kept, before = show.renderer.items, show.renderer.motion.turning
    turning = show.renderer.motion.turning = models.Turning(lambda: None)
    show.renderer.items = [model]
    try:
        turning.sync([model], False)
        assert show.phone_models.places() == [[0, 0, 0, 5000, 5000]]
        show.phone_action("black")
        assert show.phone_models.places() == []
        show.phone_action("black")
        show.render_frame = lambda: None                # there is no such file to draw
        show._phone_models = None
        show.phone_models.message({"turn": 1, "model": 0, "x": 90, "y": 0, "direct": True})
        show.phone_models.message({"turn": 1, "model": 0, "x": 90, "y": 0, "end": True})
        QTest.qWait(400)
        assert round(turning.moved[id(model)][0]) == 90 and turning.held is None
    finally:
        show.renderer.items, show.renderer.motion.turning = kept, before
        del show.render_frame
    show.close()
    show.deleteLater()
    QTest.qWait(50)


def test_live_control_gives_the_phone_what_is_seen():
    live = window._launch_live_presentation(window.active_project_path, tuple(app.screens()[:2]))
    QTest.qWait(600)
    if live.is_black:
        live.toggle_blackout()
    live.navigate_live(0)
    QTest.qWait(300)
    assert live.phone_sees_live(live.phone_slide_path())
    walk(live)
    assert live.phone_models.places() == []


def test_what_was_started_by_a_click_on_an_object_is_there_too():
    shown = SimpleNamespace(slide_w=960, slide_h=540, items=window.design_pages[0]["items"], background=QColor("white"), background_image="",
                            background_style=None, entry_step=None, triggered={})
    assert reds_and_greens(seen_picture(window, shown)) == (True, True)
    assert window.page_renderer.entry_step is None


class Canvas:
    """A slide with one model on its right half."""
    slide_w, slide_h = 960, 540

    def __init__(self):
        self.items = [{"type": "shape"}, {"model": {"path": "here", "pitch": 0}, "x": 480, "y": 54, "w": 600, "h": 270}]
        self.motion = SimpleNamespace(turning=models.Turning(lambda: None))
        self.motion.turning.sync(self.items, False)

    def entry_progress(self, item):
        return None


def hand():
    shown, seen, done = Canvas(), [True], []
    models.models().loaded["here"] = object()
    made = PhoneModels(app, lambda: shown, lambda: seen[0], lambda: done.append(1))
    return made, shown, seen, done


def test_a_finger_on_the_phone_turns_a_model():
    made, shown, seen, done = hand()
    item, turning = shown.items[1], shown.motion.turning
    assert made.places() == [[1, 5000, 1000, 10000, 6000]]
    made.message({"turn": 1, "model": 0, "x": 5})
    assert made.item is None, "only a model"
    made.message({"turn": 2, "model": 1, "x": 0, "y": 0, "direct": True})
    assert turning.held == id(item)
    made.message({"turn": 2, "model": 1, "x": 30, "y": 10, "direct": True})
    made.message({"turn": 2, "model": 1, "x": 60, "y": 20, "direct": True})
    QTest.qWait(40)
    part = turning.moved[id(item)][0]
    assert 0 < part <= 60
    made.message({"turn": 2, "model": 1, "x": 60, "y": 20, "end": True})
    QTest.qWait(500)
    assert [round(value, 3) for value in turning.moved[id(item)]] == [60, 20], "it comes to rest where the finger left it"
    assert turning.held is None and done == [1] and not made.clock.isActive()
    made.message({"turn": 2, "model": 1, "x": 60, "y": 20, "end": True})        # the last word came both ways
    assert made.item is None
    made.message({"turn": 3, "model": 1, "x": -20, "y": 0})
    made.heard -= SILENT + 1                                                    # the phone went away with the finger on it
    QTest.qWait(60)
    assert made.item is None and turning.held is None


def test_nothing_to_turn_on_a_dark_screen_and_no_nonsense():
    made, shown, seen, _done = hand()
    for nonsense in ({}, {"turn": 1}, {"turn": "a", "model": 1}, {"turn": 1, "model": 1, "x": float("nan")},
                     {"turn": 1, "model": 1, "x": 1e12}, {"turn": 1, "model": [1]}):
        made.message(nonsense)
        assert made.item is None, nonsense
    made.message({"turn": 5, "model": 1, "x": 5, "y": 5})
    shown.items = [{"type": "shape"}]                                           # another slide
    QTest.qWait(60)
    assert made.item is None and not made.clock.isActive()
    seen[0] = False
    shown.items = Canvas().items
    assert made.places() == []


def test_the_short_way_carries_only_what_a_hand_moves():
    from PySide6.QtCore import QObject
    from app import phone_direct
    heard, sent, offers = [], [], []

    class Host(QObject):
        phone_laser = SimpleNamespace(message=lambda message: heard.append(("laser", message["direct"])))
        phone_models = SimpleNamespace(message=lambda message: heard.append(("turn", message["direct"])), places=lambda: [[1, 0, 0, 5, 5]])

        def phone_state(self):
            return {"slide": 1, "total": 1}

        def phone_action(self, action):
            heard.append(action)

    keep = phone_remote.PhoneRemote.connect_socket, phone_remote.PhoneRemote.check_internet, phone_direct.DirectLine.start
    phone_remote.PhoneRemote.connect_socket = phone_remote.PhoneRemote.check_internet = lambda self: None
    phone_direct.DirectLine.start = lambda self, offer: offers.append(offer)
    try:
        host = Host()
        remote = phone_remote.PhoneRemote(host)
        remote.joined, remote.write = True, lambda data: sent.append(data["payload"]["payload"])
        remote.handle({"t": "direct", "id": "one", "offer": "v=0"})
        assert not offers, "no phone is the remote yet"
        remote.handle({"t": "hello", "id": "one"})
        state = [message for message in sent if message["t"] == "state"][-1]
        assert state["direct"] is True and state["models"] == [[1, 0, 0, 5, 5]]
        remote.handle({"t": "direct", "id": "two", "offer": "v=0"})
        assert not offers
        remote.handle({"t": "direct", "id": "one", "offer": "v=0"})
        assert offers == ["v=0"]
        remote.direct.answered.emit("found")
        assert sent[-1] == {"t": "direct", "to": "one", "answer": "found"}
        remote.direct.read(json.dumps({"t": "laser", "id": "one"}))
        remote.direct.read(json.dumps({"t": "turn", "id": "one"}))
        remote.handle({"t": "turn", "id": "one"})
        for other in ({"t": "laser", "id": "two"}, {"t": "cmd", "do": "next", "id": "one"}, {"t": "hello", "id": "one"}, [], 5):
            remote.direct.read(json.dumps(other))
        assert heard == [("laser", True), ("turn", True), ("turn", False)], heard
        remote.stop()
        remote.direct.read(json.dumps({"t": "laser", "id": "one"}))
        assert len(heard) == 3
    finally:
        phone_remote.PhoneRemote.connect_socket, phone_remote.PhoneRemote.check_internet, phone_direct.DirectLine.start = keep


def test_a_phone_that_cannot_look_up_names_is_told_the_addresses():
    from app.phone_direct import named
    line = "a=candidate:7 1 udp 2113937151 abc.local 5000 typ host generation 0"
    other = "a=candidate:8 1 udp 2113937151 10.0.0.9 5001 typ host"
    told = named("\r\n".join(["v=0", line, other, ""]), ["192.168.1.5", "10.0.0.2"]).split("\r\n")
    assert told[0] == "v=0" and line in told and told.count(other) == 1 and told[-1] == ""
    assert [part.split(" ")[4:6] for part in told[1:3]] == [["192.168.1.5", "5000"], ["10.0.0.2", "5000"]]
    assert len({part.split(" ")[0] for part in told if "candidate" in part}) == 4


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print(name, "ok", flush=True)
    os._exit(0)
