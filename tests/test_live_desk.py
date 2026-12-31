"""Live Control: every tool of the show on one screen is on the desk too, and the audience's screen shows it."""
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
core.SETTINGS_FILE.write_text(json.dumps({"animations_enabled": False, "language": "en"}))

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer             # noqa: E402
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
name_dialog.ask_presentation_name = lambda *_: "Desk"
COLOURS = ("#204060", "#602040", "#206040")
made = []


def saved():
    window = StageOne(None)
    window.recovery_dir = ROOT
    window.show()
    QTest.qWait(300)
    window.start_blank_slide()
    QTest.qWait(300)
    for number, colour in enumerate(COLOURS):
        if number:
            window.insert_design_page()
            QTest.qWait(20)
        window.slide_canvas.background = QColor(colour)
        if number == 1:
            window.slide_canvas.add_shape("rectangle")
    assert window.save_design_project()
    return window


keep = StageOne.new_workspace_window


def quiet(self, **more):
    window = keep(self, **more)
    window.recovery_dir = ROOT
    return window


StageOne.new_workspace_window = quiet
editor = saved()


def desk(size=(1360, 820)):
    """A show on two screens, on its first slide."""
    if not made:
        made.append(editor._launch_live_presentation(editor.active_project_path, tuple(app.screens()[:2])))
    window = made[0]
    window.resize(*size)
    QTest.qWait(120)
    if window.is_black:
        window.toggle_blackout()
    if window.held:
        window.toggle_hold()
    window.leave_live_board()
    window.close_live_toolbox()
    window.live_options = {"loop": False, "kiosk": False, "seconds": 10}
    window.navigate_live(0)
    return window


def press(window, key):
    window.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))


def wall(window, x, y):
    QTest.qWait(30)
    picture = window.projector.grab().toImage()
    return picture.pixelColor(round(picture.width() * x), round(picture.height() * y)).name()


def test_two_screens_are_there():
    window = desk()
    assert len(app.screens()) == 2 and window.has_projector and window.projector.width() == 1920
    assert wall(window, .1, .1) == COLOURS[0] and window.air_sign.live


def test_every_tool_of_the_single_screen_show_is_on_the_desk():
    from app.widgets.toolbox import TOOLS
    window = desk()
    assert set(window.tool_keys) == {kind for kind, _ in TOOLS} - {"close"}
    for key in (*window.tool_keys.values(), window.board_key, window.black_button, window.white_button, window.hold_button,
                window.phone_key, window.counter, window.next_button, window.previous_button, window.more_key, window.end_key):
        assert key.isVisible() and str(key.accessibleName()), key.kind
    words = [action.text().split("\t")[0] for action in window.live_menu(slides=True).actions()]
    for wanted in ("Whiteboard", "White screen", "Black screen", "Pen", "Laser pointer", "Exit presentation", "Next slide"):
        assert wanted in words, (wanted, words)


def test_ink_reaches_the_wall_and_goes_with_the_slide():
    window = desk()
    window.tool_keys["pen"].click()
    assert window.tool_keys["pen"].isChecked() and window.live_tool() == "pen" and not window.tool_keys["clear"].isEnabled()
    state = window.live_tools.state
    state.begin_ink(QPointF(.3, .5))
    state.add_ink(*[QPointF(.3 + n * .02, .5) for n in range(20)])
    state.end_ink()
    state.changed.emit()
    drawn = wall(window, .5, .5)
    assert drawn != COLOURS[0] and window.tool_keys["clear"].isEnabled()
    for key in (window.black_button, window.black_button, window.hold_button, window.hold_button):
        key.click()
    assert wall(window, .5, .5) == drawn                        # a black or held screen does not take it away
    window.tool_keys["clear"].click()
    assert wall(window, .5, .5) == COLOURS[0]
    window.tool_keys["pen"].click()
    assert window.live_tool() is None and not window.tool_keys["pen"].isChecked()


def test_what_was_drawn_can_be_erased_and_taken_back():
    window = desk()
    keys = window.tool_keys
    window.tool_keys["pen"].click()
    layer, rect = window.live_tools.layer, window.live_tools.layer.slide_rect()

    def drag(button, *spots):
        at = [QPoint(round(rect.x() + x * rect.width()), round(rect.y() + y * rect.height())) for x, y in spots]
        QTest.mousePress(layer, button, pos=at[0])
        for spot in at[1:]:
            QTest.mouseMove(layer, spot)
        QTest.mouseRelease(layer, button, pos=at[-1])
    left, state = Qt.MouseButton.LeftButton, window.live_tools.state
    for y in (.3, .5, .7):
        drag(left, (.2, y), (.8, y))
    ink = lambda: [wall(window, .5, y) != COLOURS[0] for y in (.3, .5, .7)]
    assert ink() == [True] * 3 and keys["undo"].isEnabled()
    keys["undo"].click()
    assert ink() == [True, True, False]
    keys["eraser"].click()
    assert window.live_tool() == "eraser" and keys["eraser"].isChecked() and not keys["pen"].isChecked()
    drag(left, (.4, .4), (.42, .41))
    assert ink() == [True, True, False], "beside the lines nothing goes"
    drag(left, (.5, .4), (.5, .6))                              # across the middle one, between its two points
    state.point(None)
    assert ink() == [True, False, False]
    press(window, Qt.Key.Key_Z)                                 # without Ctrl it is no undo
    assert ink() == [True, False, False]
    window.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier))
    assert ink() == [True, True, False]
    keys["clear"].click()
    assert ink() == [False] * 3 and keys["undo"].isEnabled() and not keys["clear"].isEnabled()
    keys["undo"].click()
    assert ink() == [True, True, False]
    window.next_slide()
    assert not state.strokes and not keys["undo"].isEnabled(), "another slide: nothing to bring back"
    window.close_live_toolbox()


def test_the_presenters_view_moves_with_the_wall():
    """While something moves, only the new places are painted into the presenter's smaller picture: it looks like the wall's."""
    window = desk()
    renderer, view = window.live_renderer, window.current_view
    box = {"type": "shape", "shape": "rectangle", "x": 300, "y": 200, "w": 150, "h": 90, "color": QColor("#ea3d14"), "opacity": 100,
           "thickness": 0, "dash": "Solid", "entry_effect": "rise", "entry_duration": 1500, "entry_start": "click"}
    renderer.items[:] = [box]
    pictures, moving = [], view.show_moving
    view.show_moving = lambda frame, fresh: (moving(frame, fresh), pictures.append((view.pixmap().toImage(), frame.toImage())))
    window.view_took = 0
    try:
        window.draw_live_motion()
        renderer.play_shape_entrance(step=1)
        QTest.qWait(700)
        assert len(pictures) > 12, len(pictures)
        window.view_took = 1                    # a very slow computer: about ten pictures a second, nothing lost
        slow = len(pictures)
        QTest.qWait(500)
        assert 2 <= len(pictures) - slow <= 6, len(pictures) - slow
    finally:
        del view.show_moving
    from PySide6.QtGui import QImage
    for small, frame in (pictures[5], pictures[-1]):
        small.setDevicePixelRatio(1)
        small = small.convertToFormat(QImage.Format.Format_RGB32)
        should = frame.scaled(small.size(), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        for x in range(4, small.width() - 4, 9):
            for y in range(4, small.height() - 4, 9):
                a, near = small.pixelColor(x, y), [should.pixelColor(x + n, y + m) for n in (-2, 0, 2) for m in (-2, 0, 2)]
                assert min(abs(a.red() - b.red()) + abs(a.green() - b.green()) for b in near) < 40, (x, y, a.name())


def test_the_whiteboard_is_written_on_both():
    window = desk()
    window.board_key.click()
    board = window._desk_board
    assert window.live_board_shown() and wall(window, .5, .2) == "#ffffff" and window.board_key.isChecked()
    middle = board.height() // 2
    QTest.mousePress(board, Qt.MouseButton.LeftButton, pos=QPoint(board.width() // 4, middle))
    for step in range(1, 31):
        QTest.mouseMove(board, QPoint(board.width() // 4 + step * board.width() // 60, middle))
    app.processEvents()
    assert any(wall(window, .4, .5 + n / 400) != "#ffffff" for n in range(-3, 4)), "the line shows while it is drawn"
    QTest.mouseRelease(board, Qt.MouseButton.LeftButton, pos=QPoint(board.width() * 3 // 4, middle))
    assert any(wall(window, .6, .5 + n / 400) != "#ffffff" for n in range(-3, 4))
    board.step(True)
    assert all(wall(window, .4, .5 + n / 400) == "#ffffff" for n in range(-3, 4)), "undone on both"
    window.next_slide()                                         # only brings the slide back
    assert not window.live_board_shown() and window.selected_index == 0 and wall(window, .5, .2) == COLOURS[0]
    press(window, Qt.Key.Key_D)
    assert window.live_board_shown()
    window.restore_output()                                     # Esc
    assert not window.live_board_shown() and not window.board_key.isChecked()


def test_black_white_and_hold():
    window = desk()
    window.white_button.click()
    assert wall(window, .5, .5) == "#ffffff" and window.white_button.isChecked() and not window.black_button.isChecked()
    window.black_button.click()
    assert wall(window, .5, .5) == "#000000" and window.black_button.isChecked() and not window.white_button.isChecked()
    window.black_button.click()
    assert wall(window, .5, .5) == COLOURS[0] and window.air_sign.live
    window.hold_button.click()
    window.next_slide()
    assert wall(window, .1, .1) == COLOURS[0] and not window.air_sign.live and window.hold_button.isChecked()
    window.hold_button.click()
    assert wall(window, .1, .1) == COLOURS[1]


def test_keys_move_as_in_the_single_screen_show():
    window = desk()
    press(window, Qt.Key.Key_End)
    assert window.selected_index == 2
    press(window, Qt.Key.Key_Backspace)
    assert window.selected_index == 1
    press(window, Qt.Key.Key_Home)
    press(window, Qt.Key.Key_Space)
    assert window.selected_index == 1
    window.take_prepared()                                      # Enter with nothing picked out: next
    assert window.selected_index == 2
    window.select_slide(0)
    assert not window.take_button.isHidden() and window.next_button.look == "field"
    window.take_prepared()
    assert window.selected_index == 0 and window.take_button.isHidden() and window.next_button.look == "main"


def test_slides_move_on_by_themselves_and_start_again():
    window = desk()
    for page in window.live_page_meta.values():
        page["advance_after"] = .2
    try:
        window.live_options["loop"] = True
        window._live_waits = None
        window.schedule_live_advance()
        seen = set()
        for _ in range(60):
            QTest.qWait(20)
            seen.add(window.selected_index)
        assert seen == {0, 1, 2}, seen
        window.black_button.click()
        stays = window.selected_index
        QTest.qWait(400)
        assert window.selected_index == stays and not window.live_advance.isActive(), "a black screen waits"
    finally:
        for page in window.live_page_meta.values():
            page.pop("advance_after")
    window = desk()
    QTest.qWait(300)
    assert window.selected_index == 0


def test_a_tap_turns_the_wheel_and_the_hand_a_model():
    window = desk()
    spun, calls = [], []
    view = window.current_view
    window.navigate_live(1)
    window.__dict__["_live_wheels"] = SimpleNamespace(at=lambda x, y: 4, here={4: 1}, spin=spun.append)
    try:
        assert window.follow_live_link(view, QPointF(view.rect().center())) and spun == [4]
    finally:
        window.__dict__.pop("_live_wheels")
    item = window.live_renderer.items[0]
    window.live_model_at = lambda *_: item
    motion = window.live_renderer.motion
    before, motion.turning = motion.turning, SimpleNamespace(clock=QTimer(), held=None,
        grab=lambda one: calls.append("grab"), drop=lambda one: calls.append("drop"), pull=lambda one, x, y: calls.append(round(x)))
    try:
        QTest.mousePress(view, Qt.MouseButton.LeftButton, pos=QPoint(100, 100))
        QTest.mouseMove(view, QPoint(140, 100))
        QTest.mouseRelease(view, Qt.MouseButton.LeftButton, pos=QPoint(140, 100))
    finally:
        del window.live_model_at
        motion.turning = before
    assert calls == ["grab", 40, "drop"], calls


def test_a_contests_teams_and_names_are_at_hand():
    window, done = desk(), []
    contest = SimpleNamespace(scene="lobby", team_count=2, team_lock=False, players=[{"id": 7, "name": "Ada"}],
                              set_teams=done.append, shuffle_teams=lambda: done.append("mix"), lock_teams=lambda: None,
                              remove=lambda one: done.append(("out", one)))
    strip = window.contest_strip
    strip.refresh(contest)
    assert not strip.isHidden()
    strip.run_menu = lambda menu, spot: [action.trigger() for action in menu.actions() if action.text() in ("Ada", "3", "Shuffle teams")]
    strip.teams.click()
    strip.names.click()
    assert done == [3, "mix", ("out", 7)], done
    strip.refresh(None)
    assert strip.isHidden()


def test_the_desk_fits_every_window():
    for size in ((1920, 990), (1360, 820), (1100, 680), (1000, 560), (820, 560), (700, 820), (640, 400), (460, 700), (330, 270)):
        window = desk(size)
        page, room = window.live_page, window.library_viewport
        assert page.width() <= room.width() and page.height() <= room.height(), (size, page.size(), room.size())
        for key in (window.previous_button, window.next_button, window.more_key, window.end_key, window.tool_keys["pen"]):
            box = key.rect().translated(key.mapTo(page, QPoint(0, 0)))
            assert key.isVisible() and page.rect().contains(box), (size, key.kind, box)
        shown = [key for group in window.desk_bar.groups for key in group if not key.isHidden()]
        for key in shown:
            assert window.desk_bar.rect().contains(key.geometry()), (size, key.kind)
        out = [str(key.caption) for key in window.desk_bar.left_out]
        words = [action.text().split("\t")[0] for action in window.live_menu().actions()]
        assert all(one in words or one == "Live captions" for one in out), (size, out, words)
        window.open_live_board()
        board = window._desk_board
        assert board.rect().contains(board.bar.geometry()) or board.width() < 300, (size, board.bar.geometry(), board.size())
        window.leave_live_board()


def test_a_narrow_key_keeps_its_symbol_or_its_whole_name():
    from app.widgets.live_desk import DeskKey
    ink = lambda key: len({key.grab().toImage().pixelColor(x, y).name() for x in range(4, key.width() - 4) for y in range(6, 28)})
    for kind, words in (("pause", None), ("play", "Next slide")):
        key = DeskKey(kind, "Next slide", None, "field", words)
        for width in (34, 90, 200):
            key.resize(width, 34)
            assert ink(key) > 1, (kind, words, width)           # never an empty key


def test_fingers_on_the_desk():
    from PySide6.QtTest import QTest
    from app import touch
    window = desk()
    touch.watch_fingers()
    screen, handle, asked = QTest.createTouchDevice(), window.windowHandle(), []
    window.show_live_output_menu = lambda *_: asked.append(1)
    window.current_view.customContextMenuRequested.disconnect()
    window.current_view.customContextMenuRequested.connect(lambda spot: asked.append(spot))
    spot = window.mapFromGlobal(window.current_view.mapToGlobal(window.current_view.rect().center()))

    def hold():
        sequence = QTest.touchEvent(handle, screen, False)
        sequence.press(0, spot, handle).commit()
        QTest.qWait(touch.HOLD_MS + 150)
        sequence.release(0, spot, handle).commit()
        QTest.qWait(50)
    hold()
    assert len(asked) == 1
    window.open_live_toolbox().state.set_tool("pen")
    QTest.qWait(50)
    hold()
    assert len(asked) == 1                               # a pen that rests asks for no menu
    window.close_live_toolbox()


def test_a_black_screen_gives_the_slide_back_first():
    window = desk()
    window.black_button.click()
    assert window.next_button.isEnabled() and window.previous_button.isEnabled()
    window.next_slide()
    assert not window.is_black and window.selected_index == 0 and wall(window, .1, .1) == COLOURS[0]
    window.next_slide()
    window.white_button.click()
    window.previous_slide()
    assert not window.is_black and window.selected_index == 1


def test_a_vote_nobody_sees_is_left_alone():
    window, calls = desk(), []
    hub = SimpleNamespace(contest=None, clouds=None, can_advance=lambda: True, can_go_back=lambda: True, enter=lambda *_: None, leave=lambda: None,
                          advance=lambda: calls.append("on") or True, back=lambda: calls.append("back") or True)
    window.__dict__["_live_polls"] = hub
    try:
        window.toggle_blackout()
        window.next_slide()
        assert not calls and not window.is_black
        window.toggle_hold()
        window.next_slide()
        window.previous_slide()
        assert not calls
    finally:
        window.__dict__.pop("_live_polls")


def test_a_held_picture_stays_as_the_audience_saw_it():
    """Also after a black screen, and on a screen connected again: what waits for a click must not show."""
    window = desk()
    window.navigate_live(1)
    screen, item = window.live_output_screen(), window.live_renderer.items[0]
    item.update(x=300, y=150, w=360, h=240, color=QColor("#ffee00"), entry_effect="fade", entry_start="click")
    window.live_renderer.show_entry_step(0)
    window.draw_live_motion()
    assert wall(window, .5, .5) == COLOURS[1]
    saved_picture = window.slides[1].read_bytes()
    picture = window.projector.grab().toImage()
    picture.fill(QColor("#ffee00"))
    picture.save(str(window.slides[1]))                         # the saved picture shows every object
    try:
        window.toggle_hold()
        window.toggle_blackout()
        window.toggle_blackout()
        assert wall(window, .5, .5) == COLOURS[1] and window.held
        window.set_live_output_screen(None)
        window.set_live_output_screen(screen)
        assert wall(window, .5, .5) == COLOURS[1]
        window.toggle_hold()
        assert wall(window, .5, .5) == COLOURS[1]
    finally:
        window.slides[1].write_bytes(saved_picture)
        window.live_motion_key = None


def test_a_white_screen_stays_white_on_a_screen_connected_again():
    window = desk()
    screen = window.live_output_screen()
    window.blank_screen(True)
    window.set_live_output_screen(None)
    window.set_live_output_screen(screen)
    assert wall(window, .5, .5) == "#ffffff"
    window.toggle_blackout()
    assert wall(window, .1, .1) == COLOURS[0]


def test_a_stopped_clock_goes_back_to_zero():
    window = desk()
    clock = window.stopwatches[0]
    if clock["started"] is not None:
        window.toggle_live_stopwatch(clock)
    clock["elapsed"] = 65
    window.tick_session()
    assert window.clock_summary.text() == "01:05"
    window.reset_live_stopwatch(clock)
    assert window.clock_summary.text() == "00:00" and str(clock["toggle"].text()) == "Start"
    window.toggle_live_stopwatch(clock)


def test_the_show_on_one_screen_at_its_end_and_on_black():
    from app.widgets.solo_show import SoloShow
    pages = [dict(page) for page in editor.design_pages]
    show = SoloShow(editor, pages, len(pages) - 1)
    show.resize(960, 540)
    show.show()
    QTest.qWait(80)
    at = lambda: show.grab().toImage().pixelColor(480, 270).name()
    built = []
    keep_page = show.show_page
    show.show_page = lambda built_=False, **more: (built.append(more.get("built", built_)), keep_page(**more))
    show.go(1)
    assert show.at_end
    show.go(-1)
    assert not show.at_end and built == [True]                  # complete, as it was left
    state = show.open_toolbox().state
    state.set_tool("pen")
    state.begin_ink(QPointF(.3, .5))
    state.add_ink(*[QPointF(.3 + n * .02, .5) for n in range(20)])
    state.end_ink()
    state.changed.emit()
    QTest.qWait(20)
    drawn = at()
    assert drawn != COLOURS[2]
    show.set_screen_mode("black")
    assert at() == "#000000"
    QTest.mouseClick(show.tools.layer, Qt.MouseButton.LeftButton, pos=QPoint(700, 300))
    assert not show.screen_mode and at() == drawn               # the tap brought the slide back, with its ink
    show.close_toolbox()
    show.reject()


def test_the_end_closes_the_window():
    window = desk()
    window.open_live_board()
    window.end_key.click()
    QTest.qWait(50)
    from shiboken6 import isValid
    assert not isValid(window) or not window.isVisible()
    assert editor.isVisible()
    made.clear()


def test_a_slide_zoom_flies_in_and_back():
    from app.slide_zoom import make
    w = desk()
    w.navigate_live(0)
    name = w.slides[2].name
    page = next(p for f, p in zip(w.live_manifest()["design_files"], w.live_manifest()["design_pages"]) if f == name)
    zoom = make({**page, "background": QColor(page["background"]), "items": []}, (100, 100, 320, 180), w.render_design_page)
    seen = []
    keep_send = w.send_to_output
    w.send_to_output = lambda index: (seen.append((index, getattr(w, "_live_zoom", None))), keep_send(index))[1]
    try:
        w.live_renderer.items = [zoom]
        box = w.shown_slide_rect(w.projector.label)
        assert w.follow_live_link(w.projector.label, QPointF(box.x() + box.width() * .25, box.y() + box.height() * .3))
        assert w.selected_index == 2 and seen[-1][1][1] is False
        w.next_slide()
        assert w.selected_index == 0 and seen[-1][1][1] is True and w._live_zoom is None
        w.next_slide()
        assert w.selected_index == 1 and seen[-1][1] is None
    finally:
        del w.send_to_output
        w.navigate_live(0)


def test_the_boards_menus_leave_the_window_and_the_phone_alone():
    """The board's menu is as light or dark as the board; everything else, the phone too, keeps the app's theme."""
    w = desk()
    keep = w.settings.get("theme_mode")
    board = w.open_live_board()
    try:
        for mode, light in (("dark", False), ("light", True)):
            w.settings["theme_mode"] = mode
            w.apply_theme()
            for ground, surface in (("white", "#ffffff"), ("black", "#1f2125"), ("green", "#1f2125")):
                board.look(ground=ground)
                seen = []

                def shown(menu, _spot):
                    menu.aboutToShow.emit()
                    seen.append((w._theme_is_light, w.phone_state()["light"], surface in menu.styleSheet()))
                board.run_menu = shown
                board.open_looks()
                board.open_kit()
                assert seen == [(light, light, True)] * 2, (mode, ground, seen)
                assert w.phone_state()["light"] is light
        w.leave_live_board()
        assert w.phone_state()["light"] is light
    finally:
        del board.run_menu
        board.look(ground="white")
        w.leave_live_board()
        w.settings["theme_mode"] = keep
        w.apply_theme()


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print(name, "ok", flush=True)
    os._exit(0)
