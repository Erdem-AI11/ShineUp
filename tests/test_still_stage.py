"""A show on a 4K board: what stands still is drawn once, only what moves is painted, and the picture stays the same."""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(tempfile.mkdtemp())
(ROOT / "screens.json").write_text(json.dumps({"screens": [
    {"name": "desk", "x": 0, "y": 0, "width": 1600, "height": 1000, "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1},
    {"name": "wall", "x": 1600, "y": 0, "width": 3840, "height": 2160, "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["QT_QPA_PLATFORM"] = "offscreen:configfile=screens.json"
os.chdir(ROOT)
import apart  # noqa: E402,F401  (first: keeps the user's own files out of it)
import app.core as core                                                    # noqa: E402

core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE, core.MEDIA_DIR = ROOT / "p", ROOT, ROOT / "s.json", ROOT / "assets" / "media"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE.write_text(json.dumps({"animations_enabled": True, "language": "en"}))

from PySide6.QtCore import QPoint                         # noqa: E402
from PySide6.QtGui import QColor, QImage                # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication                         # noqa: E402

app = QApplication([])
import app.still_stage as still_stage                                      # noqa: E402
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
from app.animations import new_anim                                        # noqa: E402
from app.widgets.common import ShownSlide                                  # noqa: E402
from app.widgets.solo_show import SoloShow                                 # noqa: E402
from app.window.main_window import StageOne                                # noqa: E402

notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *_: "Still"
editor = StageOne(None)
editor.recovery_dir = ROOT
editor.show()
QTest.qWait(300)
editor.start_blank_slide()
QTest.qWait(300)
keep = StageOne.new_workspace_window


def quiet(self, **more):
    window = keep(self, **more)
    window.recovery_dir = ROOT
    return window


StageOne.new_workspace_window = quiet
WIDE, HIGH = 1920, 1080


def box(x, y, colour="#cc3311", **more):
    return {"type": "shape", "shape": "rectangle", "x": x, "y": y, "w": 150, "h": 90, "color": QColor(colour), "opacity": 100,
            "thickness": 0, "dash": "Solid", **more}


def words(y, **more):
    return {"type": "text", "text": "Words that stay", "x": 60, "y": y, "w": 700, "h": 60, "font": 40, "color": QColor("#202020"),
            "opacity": 100, **more}


def slide():
    line = {"type": "line", "shape": "line", "x": 600, "y": 300, "w": 200, "h": 60, "thickness": 5, "color": QColor("#228833"),
            "dash": "Solid", "opacity": 100}
    return [words(30), box(300.3, 200.7), words(120, rotation=12), box(520, 180, "#2040d0", rotation=30, opacity=70), line,
            box(700, 380, "#ffaa00", outline_width=4, outline_color="#111111"), words(420)]


def show_of(items, size=(WIDE, HIGH)):
    pages = [{"background": QColor("#f4f6fb"), "items": items, "transition": "none"}]
    show = SoloShow(editor, pages, 0)
    show.setGeometry(0, 0, *size)
    show.show()
    show.renderer.play_shape_entrance()
    return show


def at(show, ms):
    clock = show.renderer.shape_animation
    clock.blockSignals(True)
    clock.setCurrentTime(ms)
    clock.blockSignals(False)


def bytes_of(picture):
    image = (picture if isinstance(picture, QImage) else picture.toImage()).convertToFormat(QImage.Format.Format_RGB32)
    return bytes(image.constBits())


def apart_by(one, two, limit=0):
    """How many colour values differ by more than `limit`."""
    return sum(abs(a - b) > limit for a, b in zip(one, two)) if one != two else 0


def test_nothing_of_an_earlier_frame_is_left():
    for effect in ("fly", "grow_turn", "swivel", "typewriter", "rise", "drop"):
        items = slide()
        for number in (1, 2, 3, 6):
            items[number].update(entry_effect=effect, entry_duration=600, entry_start="with")
        items[4]["anims"] = [{**new_anim("emph", "spin"), "start": "with", "duration": 600}]
        show = show_of(items)
        fresh = still_stage.StillStage(show.renderer)
        for ms in (1, 150, 300, 450, 599):
            at(show, ms)
            part = show.stage.draw(WIDE, HIGH)[0]
            fresh.forget()
            assert bytes_of(part) == bytes_of(fresh.draw(WIDE, HIGH)[0]), (effect, ms)
        show.close()


def test_it_looks_as_the_slide_drawn_whole():
    show = show_of(slide())
    whole = bytes_of(editor.create_slide_image(WIDE, HIGH, show.renderer))
    for wide, high in ((960, 540), (WIDE, HIGH)):                            # also one pixel for one unit
        show.stage.forget()
        pieces = bytes_of(show.stage.draw(wide, high)[0])
    assert apart_by(whole, pieces, 60) < 200, apart_by(whole, pieces, 60)      # of eight million: rounding at a few edges
    show.close()


def test_only_what_moves_is_drawn():
    items = slide()
    items[1].update(entry_effect="fly", entry_duration=600, entry_start="with")
    show = show_of(items)
    canvas, drawn, whole = show.renderer, [], []
    body, picture = canvas.draw_body, editor.create_slide_image
    canvas.draw_body = lambda painter, item, *more: (drawn.append(item["type"]), body(painter, item, *more))
    editor.create_slide_image = lambda *more: (whole.append(1), picture(*more))[1]
    try:
        at(show, 200)
        show.stage.draw(WIDE, HIGH)
        drawn.clear()
        for ms in (300, 400, 500):
            at(show, ms)
            _frame, region = show.stage.draw(WIDE, HIGH)
            space = sum(piece.width() * piece.height() for piece in region)
            assert 0 < space < WIDE * HIGH / 5, space
        assert drawn == [] and whole == []
    finally:
        del canvas.draw_body, editor.create_slide_image
        show.close()


def test_a_slow_computer_draws_smaller_until_it_stands_still():
    items = slide()
    items[0].update(entry_effect="fade", entry_duration=5000, entry_start="with")
    show, usual = show_of(items, (3840, 2160)), still_stage.SLOW
    still_stage.SLOW = 0
    try:
        sizes = []
        for ms in range(100, 1100, 100):
            at(show, ms)
            sizes.append(show.stage.draw(3840, 2160)[0].width())
        assert sizes[0] == 3840 and sizes[-1] == 1920
        show.renderer.shape_animation.stop()
        assert show.stage.draw(3840, 2160)[0].width() == 3840
    finally:
        still_stage.SLOW = usual
        show.close()


def test_what_cannot_be_put_together_is_drawn_whole():
    items = slide()
    items[1].update(entry_effect="fade", entry_duration=600, entry_start="with")
    items.append(box(320, 210, fill_style="glass"))                          # shows what moves under it
    show = show_of(items)
    at(show, 300)
    assert show.stage.draw(WIDE, HIGH) is None
    show.render_moving()
    assert not show.pixmap.isNull()
    show.close()


def test_a_line_changes_its_colour_and_bars_leave_no_stripes():
    items = [box(100, 100), slide()[4]]
    items[0].update(entry_effect="random_bars", entry_duration=600, entry_start="with")
    items[1]["anims"] = [{**new_anim("emph", "line_color"), "start": "with", "duration": 600}]
    show = show_of(items)
    at(show, 599)
    image = editor.create_slide_image(WIDE, HIGH, show.renderer)
    seen = [image.pixelColor(300, y).name() for y in range(210, 370)]
    assert seen.count("#cc3311") > 150, set(seen)
    show.close()


def test_the_second_screen_gets_only_what_moves():
    editor.slide_canvas.items = [words(30), box(300, 200, entry_effect="fly", entry_duration=600, entry_start="click")]
    editor.capture_design_page()
    assert editor.save_design_project()
    live = editor._launch_live_presentation(editor.active_project_path, tuple(app.screens()[:2]))
    live.settings["animations_enabled"] = True
    live.resize(1360, 820)
    QTest.qWait(300)
    live.navigate_live(0)
    QTest.qWait(400)
    label, painted, whole, keep_picture = live.projector.label, [], [], live.create_slide_image
    assert isinstance(label, ShownSlide) and live.projector.pixmap.width() == 3840
    move = label.show_moving
    label.show_moving = lambda frame, fresh: (painted.append(fresh.boundingRect()), move(frame, fresh))[1]
    live.create_slide_image = lambda *more: (whole.append(1), keep_picture(*more))[1]
    live.live_renderer.play_shape_entrance(step=1)
    QTest.qWait(1000)
    assert len(painted) > 10 and whole == [], (len(painted), len(whole))
    assert all(area.width() * area.height() < 3840 * 2160 / 3 for area in painted[2:]), painted
    shown = live.projector.grab().toImage()
    assert shown.pixelColor(QPoint(1500, 980)).name() == "#cc3311" and label.frame is None     # whole again at rest
    live.close()


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print(name, "ok", flush=True)
    os._exit(0)
