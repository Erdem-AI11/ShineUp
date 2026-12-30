"""Animations that start when an object of the slide is clicked: the rules, the show on one screen and on two, the editor, PowerPoint."""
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
name_dialog.ask_presentation_name = lambda *_: "Click"

from app.entrances import (by_uid, entry_plan, name_trigger, nearest_trigger, place_new, set_trigger, start_with, timeline,   # noqa: E402
                           trigger_plan, triggers_for)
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


def plain(name, x=0, y=0, **more):
    return {"type": "shape", "uid": name, "x": x, "y": y, "w": 100, "h": 40, **more}


def names(items):
    return ["".join([item["uid"], ":" + anim["effect"] if anim else ""]) for item, anim in timeline(items)]


# ----- the rules --------------------------------------------------------------------------------------------------
def test_each_object_has_steps_of_its_own():
    q, a, b, c, d = plain("q"), plain("a", entry_effect="fade"), plain("b", entry_effect="fade", entry_start="object", entry_trigger="q"), \
        plain("c", entry_effect="fade", entry_start="after"), plain("d", entry_effect="fade", entry_start="click")
    items = [q, a, b, c, d]
    main, lengths = entry_plan(items)
    assert set(main) == {id(a), id(d)} and main[id(d)][0] == 1 and lengths == [500, 500]
    plan, steps = trigger_plan(items)
    assert plan[id(b)] == ("q", 0, 0, 500) and plan[id(c)] == ("q", 0, 500, 500) and steps == {"q": [1000]}
    c.update(entry_start="object", entry_trigger="q")
    assert trigger_plan(items)[1] == {"q": [500, 500]}                      # a click each
    everything, length = entry_plan(items, True)                            # the preview and the video show all of it
    assert set(everything) == {id(one) for one in (a, b, c, d)} and len(length) == 1


def test_nothing_stays_out_of_reach():
    b = plain("b", entry_effect="fade", entry_start="object", entry_trigger="gone")
    assert entry_plan([plain("q"), b])[0][id(b)][0] == 1 and not trigger_plan([b])[1]       # it is not there: the next click
    b["entry_trigger"] = "q"
    assert not entry_plan([plain("q"), b])[0]
    assert entry_plan([plain("q", hidden=True), b])[0][id(b)][0] == 1
    b["entry_trigger"] = "b"
    assert entry_plan([b])[0][id(b)][0] == 1                                # itself: it could never be clicked
    a = plain("a", entry_effect="fade", entry_start="object", entry_trigger="b")
    b["entry_trigger"] = "a"
    assert sorted(entry[0] for entry in entry_plan([a, b])[0].values()) == [1, 2]           # each waits for the other
    q = plain("q")
    a["entry_trigger"], b["entry_trigger"] = "q", "a"
    assert set(trigger_plan([q, a, b])[1]) == {"q", "a"}                    # one after the other is fine
    assert [one["uid"] for one in triggers_for([q, a, b], a, None)] == ["q"]
    assert [one["uid"] for one in triggers_for([q, a, b], b, None)] == ["q", "a"]
    assert len(triggers_for([q, a, b], a, {"class": "emph"})) == 3          # there, it can be clicked itself


def test_the_others_begin_as_before():
    a, b, c, d = (plain(name, entry_effect="fade") for name in "abcd")
    q = plain("q")
    items = [q, a, b, c, d]
    b["entry_start"], d["entry_start"] = "click", "click"                   # a | b c | d
    start_with(items, b, None, "object", "q")                               # what came with it still does
    assert names(items) == ["a", "d", "b", "c"] and {key for key in trigger_plan(items)[0]} == {id(b), id(c)}
    assert {key: entry[0] for key, entry in entry_plan(items)[0].items()} == {id(a): 0, id(d): 1}
    start_with(items, d, None, "object", "q")
    assert names(items) == ["a", "b", "c", "d"] and trigger_plan(items)[1] == {"q": [500, 500]}
    start_with(items, d, None, "with")                                      # with the one above it, on the same click
    assert trigger_plan(items)[0][id(d)][:2] == ("q", 0) and "entry_trigger" not in d
    start_with(items, b, None, "with")                                      # the first of them: back to the slide itself
    assert not trigger_plan(items)[1] and names(items) == ["a", "b", "c", "d"] and "entry_start" not in b
    start_with(items, a, None, "object", "q")
    new = plain("n", entry_effect="fade")
    items.append(new)
    place_new(items, [(new, None)])
    assert id(new) in entry_plan(items)[0] and names(items)[-1] == "a"      # a new one does not wait for the click
    set_trigger(a, None, None)
    assert "entry_start" not in a and "entry_trigger" not in a


def test_the_nearest_is_offered():
    question, other, answer = plain("q", 100, 100), plain("o", 700, 400), plain("a", 100, 150, entry_effect="fade")
    items = [other, answer, question]
    assert nearest_trigger(items, answer, None) is question
    assert nearest_trigger(items, answer, {"class": "emph"}) is answer
    assert nearest_trigger([answer], answer, None) is None
    twin = dict(question)
    assert name_trigger([question, twin], twin) != "q" and by_uid([question, twin])["q"] is question


# ----- the show ---------------------------------------------------------------------------------------------------
question = card(60, 60, RED, uid="q1")
answer = card(60, 200, BLUE, uid="a1", entry_effect="fade", entry_start="object", entry_trigger="q1")
second = card(260, 200, GREEN, uid="a2", entry_effect="fade", entry_start="object", entry_trigger="q1")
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


def items_now():
    return {item.get("uid"): item for item in window.design_pages[0]["items"]}


def click(show, x, y):
    QTest.mouseClick(show, Left, pos=spot(show, x, y))
    app.processEvents()


WHITE = "#ffffff"


def test_one_screen():
    show = show_now()
    assert seen(show, 120, 240) == WHITE and seen(show, 120, 100) == RED
    assert not show.renderer.entry_click_steps()                            # "next" does not wait for them
    click(show, 120, 100)
    assert seen(show, 120, 240) == BLUE and seen(show, 320, 240) == WHITE and show.index == 0
    click(show, 120, 100)
    assert seen(show, 320, 240) == GREEN and show.index == 0
    click(show, 120, 100)                                                   # and from the beginning
    assert seen(show, 120, 240) == BLUE and seen(show, 320, 240) == WHITE and show.index == 0
    click(show, 800, 450)
    assert show.index == 1                                                  # beside it: the next slide
    show.go(-1)
    assert show.index == 0 and seen(show, 120, 240) == BLUE                 # as it was left
    show.go(1), show.go_to(0)
    assert seen(show, 120, 240) == WHITE                                    # shown anew
    show.close()
    again = show_now()
    assert seen(again, 120, 240) == WHITE and "triggered" not in items_now()["q1"]
    again.close()


def test_it_moves():
    window.settings["animations_enabled"] = True
    items = items_now()
    items["q1"]["anims"] = [{"class": "path", "effect": "line", "start": "object", "trigger": "q1", "direction": "right", "duration": 300, "order": 9}]
    show = show_now()
    try:
        QTest.qWait(100)
        renderer = show.renderer
        assert not renderer.entering() and seen(show, 120, 240) == WHITE
        click(show, 120, 100)
        assert renderer.entering()
        for _ in range(100):
            if not renderer.entering():
                break
            QTest.qWait(20)
        assert not renderer.entering() and seen(show, 120, 240) == BLUE and renderer.entry_progress(renderer.items[1]) is None
        click(show, 120, 100)
        renderer.triggered["q1"][1] -= 60
        click(show, 120, 100)                                               # its own path: it goes to the right
        renderer.triggered["q1"][1] -= 60
        renderer.trigger_tick()
        assert not renderer.entering() and seen(show, 70, 100) == WHITE and show.index == 0
        from app.show_move import standing
        across = standing(renderer, renderer.items[0])[0]
        assert across > 60
        click(show, 70, 100)                                                # it is not there any more: that is the page
        assert show.index == 0 and renderer.triggered["q1"][0] == 3
        click(show, 120 + across, 100)                                      # but here: from the beginning
        assert show.index == 0 and renderer.triggered["q1"][0] == 1
    finally:
        show.close()
        window.settings["animations_enabled"] = False
        items["q1"].pop("anims")


def test_a_hasty_second_click():
    window.settings["animations_enabled"] = True
    items = items_now()
    second = {key: items["a2"].pop(key) for key in ("entry_effect", "entry_start", "entry_trigger")}
    show = show_now()
    try:
        click(show, 120, 100)
        QTest.mouseDClick(show, Left, pos=spot(show, 120, 100))
        QTest.mouseRelease(show, Left, pos=spot(show, 120, 100))
        assert show.index == 0 and show.renderer.triggered["q1"][0] == 1 and show.renderer.entering()
        QTest.mousePress(show, Left, pos=spot(show, 120, 100))
    finally:
        show.close()
        window.settings["animations_enabled"] = False
        items["a2"].update(second)
    QTest.qWait(900)                                                        # closed under the hand: no menu opens any more


def test_with_a_link_a_cover_a_group_and_the_hand():
    items = items_now()
    q, page = items["q1"], window.design_pages[0]["items"]
    q["link"] = {"kind": "next"}
    show = show_now()
    click(show, 120, 100), click(show, 120, 100)
    assert show.index == 0 and seen(show, 320, 240) == GREEN
    click(show, 120, 100)                                                   # nothing waits any more: its link
    assert show.index == 1
    show.close()
    q.pop("link")
    label = {**q, "uid": "l", "x": 80, "y": 80, "w": 60, "h": 30, "color": QColor("#101010")}
    page.append(label)
    show = show_now()
    click(show, 100, 95)                                                    # a label on the card is a part of the card
    assert show.index == 0 and seen(show, 120, 240) == BLUE
    show.close()
    label.update(x=100, y=80, w=300, h=60)
    show = show_now()
    click(show, 150, 100)                                                   # something else that lies over it
    assert not show.renderer.triggered and seen(show, 120, 240) == WHITE
    show.close()
    label.update(x=500, y=60, w=100, h=60, group="g")
    q["group"] = "g"
    show = show_now()
    click(show, 550, 90)                                                    # the rest of its group
    assert show.index == 0 and seen(show, 120, 240) == BLUE
    show.close()
    page.remove(label)
    q.pop("group")
    q["movable"] = True
    show = show_now()
    carry(show, spot(show, 120, 100), spot(show, 520, 400))
    assert seen(show, 520, 400) == RED and seen(show, 120, 240) == WHITE     # carried, not clicked
    click(show, 520, 400)
    assert seen(show, 120, 240) == BLUE and seen(show, 520, 400) == RED and show.index == 0
    show.close()
    q.pop("movable")


def test_two_screens():
    window.settings["animations_enabled"] = False
    assert window.save_design_project()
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
    view, label = live.current_view, live.projector.label
    assert wall(120, 100) == RED and wall(120, 240) == WHITE
    QTest.mouseClick(view, Left, pos=at(view, 120, 100))
    assert wall(120, 240) == BLUE and wall(320, 240) == WHITE and live.selected_index == 0
    QTest.mouseClick(label, Left, pos=at(label, 120, 100))                  # on the board itself
    assert wall(320, 240) == GREEN and live.selected_index == 0
    live.navigate_live(1)
    live.previous_slide()
    assert live.selected_index == 0 and wall(320, 240) == GREEN             # as it was left
    live.navigate_live(1)
    live.navigate_live(0)
    assert wall(120, 240) == WHITE
    live.toggle_hold()
    QTest.mouseClick(view, Left, pos=at(view, 120, 100))
    live.toggle_hold()
    assert wall(120, 240) == WHITE                                          # held: nothing changes over there
    live.close()


# ----- PowerPoint -------------------------------------------------------------------------------------------------
def powerpoint_page():
    def box(name, x, y, **more):
        return {"type": "shape", "shape": "rectangle", "uid": name, "x": x, "y": y, "w": 160, "h": 60, "color": QColor(BLUE),
                "opacity": 100, "thickness": 0, "dash": "Solid", "text": name, **more}
    items = [box("q", 60, 60, group="g"), box("beside", 240, 60, group="g"), box("third", 430, 60, group="g"),
             box("a", 60, 160, entry_effect="fade", entry_start="object", entry_trigger="q", entry_duration=700),
             box("b", 60, 260, entry_effect="fade", entry_start="after"),
             box("c", 60, 360, entry_effect="fade", entry_start="object", entry_trigger="q"),
             box("d", 460, 360, entry_effect="fade", entry_start="click"),
             box("card", 460, 200, anims=[{"class": "emph", "effect": "pulse", "start": "object", "trigger": "card", "order": 9}])]
    return {"background": QColor("#ffffff"), "items": items}


def test_powerpoint_files():
    import shine_export
    import shine_import
    path = ROOT / "clicks.pptx"
    page = powerpoint_page()
    assert shine_export.write_presentation(str(path), [page], lambda item: (None, 0, 0, 0, 0), lambda item: (18, QColor("#ffffff"))) == 0
    back, _warnings = shine_import.read_presentation(str(path))
    items = back[0]["items"]
    named = {item["text"]: item for item in items}
    uid, card_uid = named["q"]["uid"], named["card"]["uid"]
    plan, steps = trigger_plan(items)
    assert steps == {uid: [1200, 500], card_uid: [1000]}, steps
    assert [plan[id(named[one])] for one in "abc"] == [(uid, 0, 0, 700), (uid, 0, 700, 500), (uid, 1, 0, 500)]
    assert entry_plan(items)[0] == {id(named["d"]): (1, 0, 500)}
    # Only what waits: no empty sequence of the slide's own, which PowerPoint would call damaged.
    page["items"][6].pop("entry_effect")
    shine_export.write_presentation(str(path), [page], lambda item: (None, 0, 0, 0, 0), lambda item: (18, QColor("#ffffff")))
    import zipfile
    written = zipfile.ZipFile(path).read("ppt/slides/slide1.xml").decode()
    assert "mainSeq" not in written and written.count("interactiveSeq") == 2
    # The object is not in the file: a click anywhere brings it.
    items[0]["hidden"] = True
    assert entry_plan(items)[0][id(named["a"])][0] == 2                     # after "d"


# ----- the editor -------------------------------------------------------------------------------------------------
def test_the_drawer():
    window.show_design_page(0)
    QTest.qWait(30)
    here = canvas.items
    at = {item.get("uid"): n for n, item in enumerate(here)}
    canvas.set_selection([at["a2"]])
    window.choose_shape_animation()
    QTest.qWait(50)
    start, chooser = window.entrance_start, window.entrance_trigger
    assert start.currentData() == "object" and canvas.trigger_shown is here[at["q1"]] and chooser.isVisibleTo(window.entrance_drawer)
    start.setCurrentIndex(start.findData("click"))
    assert here[at["a2"]].get("entry_start") == "click" and "entry_trigger" not in here[at["a2"]]
    assert canvas.trigger_shown is None and not window.trigger_on_slide.isVisibleTo(window.entrance_drawer)
    start.setCurrentIndex(start.findData("object"))
    assert here[at["a2"]]["entry_trigger"] == "q1" or here[at["a2"]]["entry_trigger"] == here[at["a1"]]["uid"]     # what is next to it
    window.trigger_on_slide.click()
    point = lambda x, y: QPoint(round(x * canvas.width() / 960), round(y * canvas.height() / 540))
    QTest.mouseClick(canvas, Left, pos=point(900, 500))                     # nothing there: it still asks
    assert canvas.trigger_pick is not None
    QTest.keyClick(canvas, Qt.Key.Key_Escape)
    assert canvas.trigger_pick is None and canvas.selected == at["a2"]
    window.trigger_on_slide.click()
    QTest.mouseClick(canvas, Left, pos=point(120, 100))
    assert here[at["a2"]]["entry_trigger"] == "q1" and canvas.selected == at["a2"] and canvas.trigger_shown is here[at["q1"]]
    assert window.entrance_order.count() == 2
    # Undo takes the choice back.
    canvas.undo()
    QTest.qWait(20)
    canvas.redo()
    # Taking away the first of a click leaves the click to what came with it.
    here = canvas.items
    first, other = here[at["a1"]], here[at["a2"]]
    start_with(here, other, None, "with")
    assert trigger_plan(here)[1] == {"q1": [500]}
    canvas.set_selection([at["a1"]])
    window._pane_entry = None
    window.remove_animation()
    assert "entry_effect" not in first and other["entry_start"] == "object" and other["entry_trigger"] == "q1"
    # Copies wait for the copy of the object, and a copy of the answer alone for the same one.
    canvas.set_selection([at["q1"], at["a2"]])
    canvas.paste_items([here[at["q1"]], here[at["a2"]]], 500, 60)
    question, copied = canvas.items[-2:]
    assert question["uid"] != "q1" and copied["entry_trigger"] == question["uid"] and copied["uid"] != "a2"
    canvas.paste_items([here[at["a2"]]], 700, 400)
    assert canvas.items[-1]["entry_trigger"] == "q1"
    window.close_look_drawers()
    assert canvas.trigger_shown is None


for name, test in list(globals().items()):
    if name.startswith("test_"):
        test()
        print("ok", name, flush=True)
os._exit(0)
