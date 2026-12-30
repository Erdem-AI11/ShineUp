"""Objects a pupil carries about while the slide is shown: on one screen, on two, by group, and back again."""
import json
import os
import sys
import tempfile
from pathlib import Path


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
core.SETTINGS_FILE.write_text(json.dumps({"animations_enabled": False, "language": "en"}))

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt                     # noqa: E402
from PySide6.QtGui import QColor, QKeyEvent                                # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication                                 # noqa: E402

app = QApplication([])
import app.widgets.board_view as board_view                                # noqa: E402
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
from app.window.main_window import StageOne                                # noqa: E402

board_view.FOLDER = ROOT / "board"
notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *_: "Move"


from app.show_move import can_move                                         # noqa: E402
from app.widgets.solo_show import SoloShow                                 # noqa: E402

Left = Qt.MouseButton.LeftButton
RED, BLUE, GREEN = "#d02020", "#2040d0", "#20a040"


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


def card(x, y, colour, **more):
    canvas.add_shape("rectangle")
    canvas.items[-1].update(x=x, y=y, w=120, h=80, color=QColor(colour), **more)
    return canvas.items[-1]


card(60, 60, RED)                                                           # 0: the one that is carried
card(300, 300, BLUE)                                                        # 1: it stays, and lies over 0
card(600, 60, GREEN, group="g")                                             # 2, 3: a group
card(730, 60, GREEN, group="g")
canvas.add_text("5:00", 700, 420, 200, 80, 40)
canvas.items[-1]["countdown"] = {"seconds": 300}
canvas.finish_inline_edit()
window.insert_design_page()
QTest.qWait(30)
window.show_design_page(0)
QTest.qWait(30)


def show_now():
    show = SoloShow(window, window.design_pages, 0)
    show.resize(1440, 810)
    show.show()
    QTest.qWait(60)
    return show


def spot(show, x, y):
    return QPoint(round(x * show.width() / 960), round(y * show.height() / 540))


def carry(widget, start, end, steps=6):
    QTest.mousePress(widget, Left, pos=start)
    for n in range(1, steps + 1):
        QTest.mouseMove(widget, start + (end - start) * n / steps)
        app.processEvents()
    QTest.mouseRelease(widget, Left, pos=end)


def seen(show, x, y):
    picture = show.pixmap.toImage()
    return picture.pixelColor(round(x * picture.width() / 960), round(y * picture.height() / 540)).name()


def test_it_is_marked_in_the_editor():
    canvas.set_selection([0])
    canvas.selectionChanged.emit(0)
    assert window.movable_row.isVisibleTo(window) and not window.movable_switch.isChecked()
    window.movable_switch.click()
    assert canvas.items[0]["movable"] is True and window.movable_switch.isChecked()
    canvas.undo()
    assert "movable" not in canvas.items[0]
    canvas.set_movable([0], True)
    canvas.set_movable(canvas.movable_targets(2), True)                     # one of the group: both
    assert [bool(item.get("movable")) for item in canvas.items] == [True, False, True, True, False]
    assert not can_move(canvas.items[4]) and canvas.movable_targets(4) == []
    canvas.release_selection()
    window.capture_design_page()


def test_one_screen():
    before = [(i["x"], i["y"]) for i in window.design_pages[0]["items"]]
    show = show_now()
    carry(show, spot(show, 120, 100), spot(show, 360, 340))                 # onto the blue one
    assert show.index == 0 and seen(show, 360, 340) == RED and seen(show, 120, 100) == "#ffffff"
    assert show.renderer.items[1]["x"] == 300 and show.renderer.items[4].get("countdown")      # their numbers stay
    whole = window.create_slide_image(show.pixmap.width(), show.pixmap.height(), show.renderer)
    part = show.pixmap.toImage()
    assert all(whole.pixelColor(x, y).name() == part.pixelColor(x, y).name() for x in range(0, whole.width(), 23) for y in range(0, whole.height(), 17))
    carry(show, spot(show, 660, 100), spot(show, 660, 200))
    assert [show.renderer.items[n]["y"] for n in (2, 3)] == [160, 160]                         # the group as one
    assert [(i["x"], i["y"]) for i in window.design_pages[0]["items"]] == before              # the presentation is as it was
    QTest.mouseClick(show, Left, pos=spot(show, 360, 340))
    assert show.index == 0                                                  # a tap on it turns no page
    carry(show, spot(show, 500, 450), spot(show, 250, 452))                 # beside them a swipe still turns the page
    assert show.index == 1
    show.go(-1)
    assert show.index == 0 and seen(show, 360, 340) == RED                  # still where it was put
    carry(show, spot(show, 360, 340), spot(show, 5, 5) - QPoint(400, 400))
    item = show.renderer.items[0]
    assert item["x"] + 60 >= -1 and item["y"] + 40 >= -1                    # it cannot get lost
    menu = show.build_menu()
    next(a for a in menu.actions() if a.text() == "Put the objects back").trigger()
    assert [(i["x"], i["y"]) for i in show.renderer.items] == before and seen(show, 360, 340) == BLUE and seen(show, 120, 100) == RED
    assert not any(a.text() == "Put the objects back" for a in show.build_menu().actions())
    show.close()
    show = show_now()
    assert [(i["x"], i["y"]) for i in show.renderer.items] == before        # a new show begins anew
    show.close()


def test_nothing_is_left_behind():
    """A wide shadow or an echo reaches far out of the object: its old place is drawn anew as well."""
    item = window.design_pages[0]["items"][0]
    for effect in ({"kind": "echo", "distance": 40, "copies": 3, "angle": 0}, {"kind": "shadow", "angle": 90, "blur": 60, "distance": 60, "opacity": 90}):
        item["effect"] = effect
        show = show_now()
        carry(show, spot(show, 120, 100), spot(show, 420, 400))
        part = show.pixmap.toImage()
        show.render_frame()
        whole = show.pixmap.toImage()
        show.close()
        assert all(abs(one - two) <= 1 for x in range(0, whole.width(), 7) for y in range(0, whole.height(), 7)       # 1: rounding
                   for one, two in zip(whole.pixelColor(x, y).getRgb(), part.pixelColor(x, y).getRgb())), effect
    item.pop("effect")


def test_a_group_goes_as_one():
    items = window.design_pages[0]["items"]
    items[3].pop("movable")                                                 # marked first, grouped later
    show = show_now()
    try:
        carry(show, spot(show, 660, 100), spot(show, 660, 200))
        carry(show, spot(show, 790, 200), spot(show, 790, 300))             # also by the part that was not marked
        assert [show.renderer.items[n]["y"] for n in (2, 3)] == [260, 260] and show.index == 0
    finally:
        items[3]["movable"] = True
        show.close()


def test_a_trembling_tap_follows_the_link():
    item = window.design_pages[0]["items"][0]
    item["link"] = {"kind": "next"}
    show = show_now()
    start = spot(show, 120, 100)
    carry(show, start, start + QPoint(7, 5), 2)
    assert show.index == 1
    show.close()
    item.pop("link")


def test_a_model_that_is_carried_is_not_turned():
    show = show_now()
    show.model_at = lambda _point: show.renderer.items[0]
    carry(show, spot(show, 120, 100), spot(show, 300, 300))
    QTest.mouseMove(show, spot(show, 700, 400))                             # the hand goes on, nothing is pressed
    assert show._model is None and show.renderer.items[0]["x"] == 240
    show.close()


def test_not_before_it_came_in():
    window.settings["animations_enabled"] = True
    item = window.design_pages[0]["items"][0]
    item.update(entry_effect="fade", entry_start="click")
    show = show_now()
    try:
        QTest.qWait(900)
        assert show.movable_at(QPointF(spot(show, 120, 100))) is None       # nobody sees it yet
        show.go(1)
        QTest.qWait(900)
        assert show.movable_at(QPointF(spot(show, 120, 100))) is not None
        carry(show, spot(show, 120, 100), spot(show, 120, 400))
        assert seen(show, 120, 400) == RED and show.index == 0
    finally:
        show.close()
        window.settings["animations_enabled"] = False
        item.pop("entry_effect"), item.pop("entry_start")


def test_two_screens():
    assert window.save_design_project()
    kept = json.loads((window.active_project_path / "project.json").read_text(encoding="utf-8"))["design_pages"][0]["items"]
    assert [bool(i.get("movable")) for i in kept] == [True, False, True, True, False]
    live = window._launch_live_presentation(window.active_project_path, tuple(app.screens()[:2]))
    live.resize(1360, 820)
    QTest.qWait(300)
    live.navigate_live(0)
    QTest.qWait(100)

    def at(view, x, y):
        box = live.shown_slide_rect(view)
        return QPoint(round(box.x() + x * box.width() / 960), round(box.y() + y * box.height() / 540))

    def wall(x, y):
        picture = live.projector.grab().toImage()
        return picture.pixelColor(round(picture.width() * x / 960), round(picture.height() * y / 540)).name()
    assert wall(120, 100) == RED
    view, label = live.current_view, live.projector.label
    carry(view, at(view, 120, 100), at(view, 360, 340))
    assert wall(360, 340) == RED and wall(120, 100) == "#ffffff" and live.selected_index == 0
    carry(label, at(label, 360, 340), at(label, 120, 450))                  # on the board itself
    assert wall(120, 450) == RED and wall(360, 340) == BLUE
    live.navigate_live(1)
    live.navigate_live(0)
    assert wall(120, 450) == RED
    live.toggle_hold()
    assert live.live_movable_at(view, QPointF(at(view, 120, 450))) is None
    live.toggle_hold()
    live.tool_keys["pen"].click()
    assert live.live_movable_at(view, QPointF(at(view, 120, 450))) is None  # the pen writes
    live.tool_keys["pen"].click()
    assert view.finger_takes(QPointF(at(view, 120, 450))) and label.finger_takes(QPointF(at(label, 120, 450)))
    assert not view.finger_takes(QPointF(at(view, 500, 450)))               # elsewhere holding opens the menu
    next(a for a in live.live_menu(slides=True).actions() if a.text() == "Put the objects back").trigger()
    assert wall(120, 100) == RED and wall(120, 450) == "#ffffff"
    assert json.loads((window.active_project_path / "project.json").read_text(encoding="utf-8"))["design_pages"][0]["items"] == kept


for name, test in list(globals().items()):
    if name.startswith("test_"):
        test()
        print("ok", name, flush=True)
os._exit(0)
