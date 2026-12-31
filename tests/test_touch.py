"""Fingers, sent the way a touch screen sends them: on the slide, in what is written there, and on the pages, lists and
panels around it.  Run: python tests/test_touch.py"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app.core as core                                                    # noqa: E402

ROOT = Path(tempfile.mkdtemp())
# A screen of its own that nobody sees, as large as a board's.
(ROOT / "screen.json").write_text(json.dumps({"screens": [{"name": "board", "x": 0, "y": 0, "width": 1920, "height": 1080,
                                                           "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}))
os.chdir(ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen:configfile=screen.json"
core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE = ROOT / "p", ROOT, ROOT / "s.json"
core.MEDIA_DIR = ROOT / "assets" / "media"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE.write_text(json.dumps({"language": "en", "theme_mode": "light", "animations_enabled": False}))

from PySide6.QtCore import QPoint, QPointF, Qt, QTimer                     # noqa: E402
from PySide6.QtGui import QColor                                           # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QListWidget, QPlainTextEdit, QPushButton,  # noqa: E402
                               QScrollArea, QTextEdit, QVBoxLayout, QWidget)

app = QApplication([])
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *k, **m: "Touch"
from app import touch                                                      # noqa: E402
from app.widgets.common import ToggleSwitch                                # noqa: E402
from app.widgets.home_list import RecentCard                               # noqa: E402
from app.widgets.tab_bar import WorkspaceTabBar                            # noqa: E402
from app.widgets.value_bar import ValueBar                                 # noqa: E402
from app.window.main_window import StageOne                                # noqa: E402

screen = QTest.createTouchDevice()
HOLD = touch.HOLD_MS + 150


class Hand:
    """fingers: {number: a point on the desktop}. Each call is one report of the screen."""

    def __init__(self, window):
        self.window, self.down = window.window(), {}
        touch.watch_fingers()

    def report(self, down=None, move=None, up=()):
        touch.watch_fingers()
        handle, sequence = self.window.windowHandle(), QTest.touchEvent(self.window.windowHandle(), screen, False)
        for finger, spot in (down or {}).items():
            self.down[finger] = spot
            sequence.press(finger, self.window.mapFromGlobal(spot), handle)
        for finger, spot in (move or {}).items():
            self.down[finger] = spot
            sequence.move(finger, self.window.mapFromGlobal(spot), handle)
        for finger in up:
            sequence.release(finger, self.window.mapFromGlobal(self.down.pop(finger)), handle)
        for finger in self.down:
            if finger not in (down or {}) and finger not in (move or {}):
                sequence.move(finger, self.window.mapFromGlobal(self.down[finger]), handle)
        sequence.commit()
        app.processEvents()

    def tap(self, spot, wait=450):
        self.report(down={0: spot})
        self.report(up=[0])
        QTest.qWait(wait)

    def hold(self, spot):
        self.report(down={0: spot})
        QTest.qWait(HOLD)
        self.report(up=[0])
        QTest.qWait(60)

    def swipe(self, spot, way, steps=6):
        self.report(down={0: spot})
        for n in range(1, steps + 1):
            QTest.qWait(8)
            self.report(move={0: spot + QPoint(way.x() * n // steps, way.y() * n // steps)})
        self.report(up=[0])


window = StageOne(None)
window.recovery_dir = ROOT / "r"
window.resize(1300, 760)
window.show()
QTest.qWait(200)
window.apply_theme()
window.start_blank_slide()
QTest.qWait(300)
canvas = window.slide_canvas
hand = Hand(window)
asked = []
canvas.open_item_menu = lambda x, y, spot, index: asked.append(index)


def at(x, y):
    return canvas.mapToGlobal(QPointF(x * canvas.width() / canvas.slide_w, y * canvas.height() / canvas.slide_h)).toPoint()


def middle(item):
    return at(item["x"] + item["w"] / 2, item["y"] + item["h"] / 2)


def clear(shape=False):
    canvas.finish_inline_edit()
    canvas.items.clear()
    canvas.release_selection()
    canvas.undo_stack.clear()
    canvas.last_tap = (0.0, QPointF())
    asked.clear()
    if shape:
        canvas.add_shape("rectangle", 300, 200)
        canvas.items[0].update(x=300, y=200, w=220, h=124)
        canvas.undo_stack.clear()
        return canvas.items[0]


def test_what_is_being_written_keeps_its_touches():
    clear()
    code = canvas.add_code()
    hand.tap(middle(code))
    assert canvas.items == [code] and canvas.code_writing() is code          # it used to vanish here
    QTest.keyClicks(canvas.code_editor, "x")
    hand.tap(at(20, 20))
    assert canvas.code_writing() is None and code["text"] == "x"
    canvas.start_code_edit(0)
    canvas.code_editor.selectAll()
    QTest.keyClick(canvas.code_editor, Qt.Key.Key_Delete)
    hand.tap(at(20, 20))
    assert canvas.items == [code]                                            # empty again, still there
    clear()
    canvas.place_text(300, 200)
    text = canvas.items[0]
    if canvas.inline_editor is None:
        canvas.start_inline_edit(text, QPoint())
    QTest.qWait(80)
    hand.tap(canvas.inline_editor.mapToGlobal(canvas.inline_editor.rect().center()))
    assert canvas.inline_editor is not None
    clear()


def test_a_text_box_by_finger():
    clear()
    window.arm_text_box()
    hand.tap(at(200, 120))
    box = canvas.items[0]
    assert canvas.inline_editor is not None and abs(box["x"] - 200) < 3
    QTest.keyClicks(canvas.inline_editor, "Su dongusu nedir")
    assert box["text"] == "Su dongusu nedir"
    hand.tap(at(700, 450))
    assert canvas.items == [box] and canvas.inline_editor is None
    window.arm_text_box()
    hand.tap(at(500, 350))
    hand.tap(at(100, 480))
    assert len(canvas.items) == 2 and canvas.items[1]["unwritten"]            # nothing written: it waits where it was put
    canvas.items.pop()
    window.arm_text_box()
    start, end = at(100, 300), at(500, 380)
    hand.report(down={0: start})
    for part in (.2, .5, .8, 1):
        hand.report(move={0: start + (end - start) * part})
    hand.report(up=[0])
    QTest.qWait(60)
    assert len(canvas.items) == 2 and abs(canvas.items[1]["w"] - 400) < 8, canvas.items[1:]
    QTest.keyClicks(canvas.inline_editor, "Genis")
    hand.tap(at(800, 480))
    window.arm_text_box()
    hand.report(down={0: at(650, 200)})
    QTest.qWait(HOLD)
    hand.report(up=[0])
    QTest.qWait(60)
    assert len(canvas.items) <= 3
    clear()


def test_hold_tap_and_a_trembling_finger():
    box = clear(shape=True)
    spot = middle(box)
    hand.report(down={0: spot})
    for way in (QPoint(7, 5), QPoint(-6, 4), QPoint(3, -8)):
        hand.report(move={0: spot + way})
    QTest.qWait(HOLD)
    assert asked == [0] and box["x"] == 300 and not canvas.undo_stack
    hand.report(move={0: spot + QPoint(80, 0)})                              # the menu is open: nothing moves any more
    hand.report(up=[0])
    assert box["x"] == 300 and len(asked) == 1
    hand.tap(spot)
    assert canvas.selected == 0 and len(asked) == 1
    canvas.draw_tool = "pen"
    hand.hold(at(100, 100))
    assert len(asked) == 1                                                   # a resting pen wants no menu
    canvas.draw_tool = None
    canvas.touch_mode = "spent"                                              # the lift went to a menu and never came back
    hand.tap(at(850, 500))
    hand.tap(spot)
    assert canvas.selected == 0
    clear()


def test_a_second_finger():
    box = clear(shape=True)
    spot = middle(box)
    hand.report(down={0: spot})
    hand.report(move={0: spot + QPoint(60, 0)})
    moved = canvas.items[0]["x"]
    assert moved > 300
    hand.report(down={1: spot + QPoint(200, 150)})                           # a palm, while it is being carried
    hand.report(move={0: spot + QPoint(100, 0)}, up=[1])
    assert canvas.items[0]["x"] > moved and canvas.pinch is None
    hand.report(up=[0])
    QTest.qWait(HOLD)
    assert canvas.touch_mode is None and not canvas.dragging and not asked
    box = clear(shape=True)
    hand.report(down={0: spot - QPoint(30, 0)})
    hand.report(down={1: spot + QPoint(30, 0)})
    hand.report(move={0: spot - QPoint(60, 0), 1: spot + QPoint(60, 0)})
    assert canvas.items[0]["w"] > 400 and len(canvas.undo_stack) == 1
    hand.report(up=[0])
    hand.report(move={1: spot + QPoint(200, 0)})
    hand.report(up=[1])
    assert abs(canvas.items[0]["w"] - 440) < 5 and canvas.touch_mode is None
    clear()
    canvas.draw_tool = "pen"
    hand.report(down={0: at(100, 100)})
    for n in range(8):
        hand.report(move={0: at(110 + 10 * n, 100 + n)})
    hand.report(down={1: at(500, 400)})
    hand.report(move={0: at(230, 110)}, up=[1])
    hand.report(up=[0])
    canvas.draw_tool = None
    assert len(canvas.items) == 1 and canvas.items[0]["w"] > 110
    clear()


def test_handles_wait_for_a_broad_finger():
    clear(shape=True)
    canvas.set_selection([0])
    corner = at(520, 324) + QPoint(11, 9)
    hand.swipe(corner, QPoint(60, 40))
    assert canvas.items[0]["w"] > 240 and canvas.items[0]["x"] == 300
    canvas.items[0].update(x=300, y=200, w=30, h=30)
    hand.swipe(at(315, 215), QPoint(80, 0))
    assert canvas.items[0]["w"] == 30 and canvas.items[0]["x"] > 330         # a small thing can still be carried
    clear()


def test_slides_in_the_strip():
    for _ in range(12):
        window.insert_design_page()
    strip, got = window.slide_strip, []
    strip.customContextMenuRequested.disconnect()
    strip.customContextMenuRequested.connect(got.append)
    strip.scrollToTop()
    QTest.qWait(100)

    def row(n):
        return strip.viewport().mapToGlobal(strip.visualItemRect(strip.item(n)).center())
    open_now = strip.currentRow()
    hand.swipe(row(1), QPoint(0, -90))
    assert strip.verticalScrollBar().value() >= 80 and strip.currentRow() in (open_now, 1)
    touch._fingers.glide.stop()
    strip.scrollToTop()
    hand.hold(row(1))
    assert len(got) == 1 and strip.count() == 13
    hand.tap(row(0))
    assert strip.currentRow() == 0 and len(got) == 1


def shown(widget, width=320, height=300):
    widget.resize(width, height)
    widget.show()
    QTest.qWait(60)
    return Hand(widget)


def test_pages_scroll_under_a_finger_and_nothing_on_them_is_pressed():
    page, inside = QScrollArea(), QWidget()
    lines = QVBoxLayout(inside)
    button, switch, bar, box, card = QPushButton("a"), ToggleSwitch(), ValueBar(), QComboBox(), RecentCard("a", "b")
    box.addItems("abc")
    card.setFixedHeight(120)
    for one in (button, switch, bar, box, card):
        lines.addWidget(one)
    lines.addSpacing(900)
    page.setWidget(inside)
    page.setWidgetResizable(True)
    fingers, pressed, menus = shown(page), [], []
    button.clicked.connect(lambda: pressed.append("button"))
    card.opened.connect(lambda: pressed.append("card"))
    card.menuAsked.connect(menus.append)
    up = page.verticalScrollBar()

    def on(one):
        touch._fingers.glide.stop()
        up.setValue(0)
        app.processEvents()
        return one.mapToGlobal(one.rect().center())
    for one in (button, switch, box, card):
        fingers.swipe(on(one), QPoint(0, -60))
        assert up.value() >= 55, one
        QTest.qWait(30)
        assert not pressed and not switch.isChecked() and not box.view().isVisible() and not button.isDown(), one
    fingers.tap(on(button) + QPoint(0, 0))
    fingers.tap(on(switch))
    fingers.tap(on(card))
    assert pressed == ["button", "card"] and switch.isChecked() and not menus
    fingers.hold(on(card))
    assert len(menus) == 1 and pressed == ["button", "card"]
    fingers.hold(on(button))
    assert pressed == ["button", "card", "button"]                           # nothing to open there: a slow press
    spot = on(bar)
    bar.setValue(bar.minimum())
    fingers.swipe(spot, QPoint(60, 0))
    assert bar.value() > bar.minimum() and up.value() == 0                   # a bar is pulled, the page stays
    fingers.report(down={0: on(button)})
    fingers.report(down={1: on(card)})
    fingers.report(up=[1])
    fingers.report(up=[0])
    assert len(pressed) == 3                                                 # a palm presses nothing
    fingers.tap(on(button))
    assert len(pressed) == 4
    page.close()


def test_running_on_and_stopping():
    rows = QListWidget()
    rows.addItems([str(n) for n in range(300)])
    rows.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerItem)
    fingers, clicked = shown(rows), []
    rows.itemClicked.connect(clicked.append)
    spot = rows.viewport().mapToGlobal(QPoint(60, 200))
    fingers.swipe(spot, QPoint(0, -120))
    let_go = rows.verticalScrollBar().value()
    assert 2 <= let_go <= 14                                                 # rows, not pixels
    QTest.qWait(150)
    assert rows.verticalScrollBar().value() > let_go and touch._fingers.glide.isActive()
    fingers.tap(spot)
    stopped = rows.verticalScrollBar().value()
    QTest.qWait(100)
    assert rows.verticalScrollBar().value() == stopped and not clicked       # that touch only stopped it
    fingers.tap(spot)
    assert len(clicked) == 1
    rows.close()


def test_text_is_held_to_select_and_for_its_menu():
    for kind in (QTextEdit, QPlainTextEdit):
        text = kind()
        text.setPlainText("some words here\n" * 60)
        fingers = shown(text)
        spot = text.viewport().mapToGlobal(QPoint(20, 60))
        fingers.swipe(spot, QPoint(0, -45))
        assert text.verticalScrollBar().value() > 0 and not text.textCursor().hasSelection()
        touch._fingers.glide.stop()
        text.verticalScrollBar().setValue(0)
        fingers.report(down={0: spot})
        QTest.qWait(HOLD)
        fingers.report(move={0: spot + QPoint(0, 70)})     # (this screen has no letters to be as wide as)
        fingers.report(up=[0])
        QTest.qWait(50)
        chosen = text.textCursor().selectedText()
        assert chosen and text.verticalScrollBar().value() == 0
        seen = []

        def look():
            seen.append(QApplication.activePopupWidget() is not None)
            if seen[-1]:
                QApplication.activePopupWidget().close()
        QTimer.singleShot(HOLD + 400, look)
        fingers.hold(spot + QPoint(0, 100))
        QTest.qWait(500)
        assert seen == [True]
        text.close()


def test_a_held_tab_is_not_torn_off():
    tabs, torn = next(one for one in window.findChildren(WorkspaceTabBar)), []
    tabs.detachRequested.connect(torn.append)
    opened, old = [], WorkspaceTabBar.contextMenuEvent
    WorkspaceTabBar.contextMenuEvent = lambda self, event: opened.append(1)
    try:
        hand.hold(tabs.mapToGlobal(tabs.tabRect(1).center()))
    finally:
        WorkspaceTabBar.contextMenuEvent = old
    assert opened == [1] and not torn and tabs.held is None


def test_the_show():
    from app.widgets.solo_show import SoloShow
    while len(window.design_pages) < 4:
        window.insert_design_page()
    show = SoloShow(window, window.design_pages, 0)
    fingers, menus = shown(show, 1200, 675), []
    show.run_menu = lambda menu, spot: menus.append(spot)

    def on(x, y=.5):
        return show.mapToGlobal(QPoint(int(show.width() * x), int(show.height() * y)))
    fingers.tap(on(.8), 60)
    assert show.index == 1
    fingers.tap(on(.2), 60)
    assert show.index == 0
    fingers.swipe(on(.3), QPoint(-250, 0))
    assert show.index == 1
    fingers.hold(on(.7))
    assert len(menus) == 1 and show.index == 1
    QTest.qWait(500)
    fingers.tap(on(.8), 60)
    assert show.index == 2 and len(menus) == 1
    show.open_toolbox()
    show.tools.state.set_tool("pen")
    QTest.qWait(60)
    fingers.hold(on(.6))
    assert len(menus) == 1 and show.index == 2                               # a pen that rests asks for no menu
    show.close()


def test_an_object_chosen_in_the_layers_moves_under_others():
    """Reported on 2026-12-29: chosen in the Layers list, an object is dragged even where others cover it."""
    rows, left = window.layer_list, Qt.MouseButton.LeftButton

    def shape(x, y, w, h, **more):
        return {"type": "shape", "shape": "rectangle", "x": x, "y": y, "w": w, "h": h, "color": QColor("#d02020"), "thickness": 0,
                "dash": "Solid", "opacity": 100, "font": 36, **more}

    def choose(index):
        row = next(rows.item(n) for n in range(rows.count()) if rows.item(n).data(Qt.ItemDataRole.UserRole) in canvas.layer_members(index))
        QTest.mouseClick(rows.viewport(), left, pos=rows.visualItemRect(row).center())

    def drag(finger):
        if finger:
            hand.swipe(at(370, 250), at(470, 310) - at(370, 250))
            return
        start, end = (canvas.mapFromGlobal(at(*spot)) for spot in ((370, 250), (470, 310)))
        QTest.mousePress(canvas, left, pos=start)
        QTest.mouseMove(canvas, (start + end) / 2)
        QTest.mouseMove(canvas, end)
        QTest.mouseRelease(canvas, left, pos=end)

    def moved(items, before=lambda: None, finger=False):
        clear()
        canvas.items = items
        window.refresh_layer_list()
        was = [(item["x"], item["y"]) for item in items]
        before()
        choose(0)
        drag(finger)
        return [(item["x"], item["y"]) != old for item, old in zip(canvas.items, was)]

    low, cover = (lambda **more: shape(300, 200, 150, 100, **more)), (lambda **more: shape(200, 100, 500, 350, **more))
    for finger in (False, True):
        assert moved([low(), cover()], finger=finger) == [True, False]
        assert moved([low(), cover(group="g"), shape(320, 220, 200, 60, group="g")], finger=finger) == [True, False, False]
        assert moved([low(group="g"), shape(320, 320, 120, 50, group="g"), cover()], finger=finger) == [True, True, False]
        # Its row is marked already, because the object was chosen on the slide.
        assert moved([low(), cover()], lambda: canvas.set_selection([0]), finger) == [True, False]
    line = {"type": "line", "shape": "line", "x": 300, "y": 250, "w": 200, "h": .01, "points": [(0, 0), (1, 0)], "color": QColor("red"),
            "thickness": 4, "dash": "Solid", "opacity": 100, "font": 36}
    assert moved([line, cover()]) == [True, False]
    moved([low(), cover()])
    canvas.undo()
    drag(False)                                                              # still the chosen one after a step back
    assert canvas.items[0]["x"] != 300 and canvas.items[1]["x"] == 200
    QTest.mouseClick(canvas, left, pos=canvas.mapFromGlobal(at(680, 430)))   # another object chosen: the top one counts again
    drag(False)
    assert canvas.items[1]["x"] != 200
    clear()


def test_a_finger_carries_an_object_in_the_show():
    from app.widgets.solo_show import SoloShow
    page = {**window.design_pages[0], "items": [{"type": "shape", "shape": "rectangle", "x": 100, "y": 100, "w": 200, "h": 120, "movable": True,
                                                 "color": QColor("#d02020"), "thickness": 0, "dash": "Solid", "opacity": 100}]}
    show = SoloShow(window, [page, page], 0)
    fingers, menus = shown(show, 1200, 675), []
    show.run_menu = lambda menu, spot: menus.append(spot)
    start = show.mapToGlobal(QPoint(250, 200))
    fingers.hold(start)                                                      # resting on it opens nothing
    assert not menus and show.index == 0
    fingers.swipe(start, QPoint(400, 250))                                   # far enough to turn a page elsewhere
    item = show.renderer.items[0]
    assert show.index == 0 and abs(item["x"] - 420) < 12 and abs(item["y"] - 300) < 12 and page["items"][0]["x"] == 100, (item["x"], item["y"])
    show.close()


for name, test in list(globals().items()):
    if name.startswith("test_") and (len(sys.argv) < 2 or sys.argv[1] in name):
        test()
        print("ok", name, flush=True)
os._exit(0)
