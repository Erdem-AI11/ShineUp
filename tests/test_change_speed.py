"""Slide changes: nothing is drawn or read twice, entrances wait for the slide, and slow computers draw smaller."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(tempfile.mkdtemp())
(ROOT / "screens.json").write_text(json.dumps({"screens": [
    {"name": "desk", "x": 0, "y": 0, "width": 1600, "height": 1000, "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1},
    {"name": "wall", "x": 1600, "y": 0, "width": 1920, "height": 1080, "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["QT_QPA_PLATFORM"] = "offscreen:configfile=screens.json"
os.chdir(ROOT)
import apart  # noqa: E402,F401  (first: keeps the user's own files out of it)
import app.core as core                                                    # noqa: E402

core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE, core.MEDIA_DIR = ROOT / "p", ROOT, ROOT / "s.json", ROOT / "assets" / "media"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE.write_text(json.dumps({"animations_enabled": True, "language": "en"}))

from PySide6.QtCore import QAbstractAnimation, QRectF, Qt                  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap                # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel                         # noqa: E402

app = QApplication([])
import app.graphics as graphics                                            # noqa: E402
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
from app.widgets.solo_show import SoloShow                                 # noqa: E402
from app.window.main_window import StageOne                                # noqa: E402

notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *_: "Change"
COLOURS = ("#204060", "#602040", "#206040")
RUNNING, PAUSED = QAbstractAnimation.State.Running, QAbstractAnimation.State.Paused
editor = StageOne(None)
editor.recovery_dir = ROOT
editor.show()
QTest.qWait(300)
editor.start_blank_slide()
QTest.qWait(300)
for number, colour in enumerate(COLOURS):
    if number:
        editor.insert_design_page()
        QTest.qWait(20)
    editor.slide_canvas.background = QColor(colour)
    editor.slide_canvas.add_shape("rectangle")
    editor.slide_canvas.items[-1].update(entry_effect="fade", entry_duration=300)
editor.capture_design_page()
for page in editor.design_pages:
    page["transition"] = "fade"
assert editor.save_design_project()
keep = StageOne.new_workspace_window


def quiet(self, **more):
    window = keep(self, **more)
    window.recovery_dir = ROOT
    return window


StageOne.new_workspace_window = quiet
made = []


def desk():
    if not made:
        made.append(editor._launch_live_presentation(editor.active_project_path, tuple(app.screens()[:2])))
        QTest.qWait(400)
    window = made[0]
    window.navigate_live(0)
    settle(window.projector.label)
    QTest.qWait(400)
    return window


def settle(widget):
    end = time.monotonic() + 4
    while getattr(widget, "_transition_layer", None) is not None and time.monotonic() < end:
        QTest.qWait(10)
    assert getattr(widget, "_transition_layer", None) is None


def test_the_saved_pictures_and_the_file_are_not_read_at_a_change():
    window = desk()
    QTest.qWait(1600)                                       # the next pictures are fetched when it is quiet
    read = []
    window._project_manifest = lambda folder: read.append(folder) or StageOne._project_manifest(window, folder)
    whole = []
    window.projector.set_image = whole.append
    window.current_view.set_image = whole.append
    try:
        kept = set(window._small_pictures)
        window.navigate_live(1)
    finally:
        del window._project_manifest, window.projector.set_image, window.current_view.set_image
    assert not read and not whole and set(window._small_pictures) == kept
    settle(window.projector.label)
    shown = window.projector.grab().toImage()
    assert shown.pixelColor(30, 30).name() == COLOURS[1]
    file = window.active_project_path / "project.json"
    text = json.loads(file.read_text(encoding="utf-8"))
    text["design_pages"][2]["background"] = "#123456"
    file.write_text(json.dumps(text), encoding="utf-8")     # changed meanwhile: seen at the next change
    window.navigate_live(2)
    settle(window.projector.label)
    assert window.projector.grab().toImage().pixelColor(30, 30).name() == "#123456"


def test_entrances_wait_until_the_slide_is_there():
    window = desk()
    entrances = window.live_renderer.shape_animation
    window.navigate_live(1)
    states = set()
    while getattr(window.projector.label, "_transition_layer", None) is not None:
        QTest.qWait(10)
        if window.projector.label._transition_layer is not None and window.projector.label._transition_layer.t > 0 \
                and window.current_view._transition_layer is not None:
            states.add(entrances.state())
    assert states == {PAUSED}, states
    settle(window.current_view)
    assert entrances.state() == RUNNING
    QTest.qWait(700)
    assert entrances.state() == QAbstractAnimation.State.Stopped
    picture = window.projector.grab().toImage()
    item = window.live_renderer.items[0]
    middle = picture.pixelColor(round((item["x"] + item["w"] * .1) * 2), round((item["y"] + item["h"] * .1) * 2))
    assert middle.name() != COLOURS[1], "the object has come in"


def test_a_quick_second_change_leaves_nothing_waiting():
    window = desk()
    window.navigate_live(1)
    QTest.qWait(60)
    window.navigate_live(2)
    settle(window.projector.label)
    settle(window.current_view)
    QTest.qWait(700)
    assert window.live_renderer.shape_animation.state() == QAbstractAnimation.State.Stopped and window.selected_index == 2


def test_the_window_underneath_is_not_drawn_in_every_frame():
    pages = editor.capture_design_page()
    for page in pages:
        page["transition"] = "push"
    show = SoloShow(editor, pages, 0)
    show.setGeometry(app.screens()[1].geometry())
    show.show()
    QTest.qWait(200)
    under = []
    drawn = SoloShow.paintEvent
    SoloShow.paintEvent = lambda self, event: (under.append(self.__dict__.get("_transition_layer") is not None), drawn(self, event))[1]
    try:
        show.go(1)
        settle(show)
    finally:
        SoloShow.paintEvent = drawn
    assert sum(under) <= 3, under
    QTest.qWait(600)
    show.close()


def test_a_views_picture_is_what_it_shows():
    label = QLabel()
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setStyleSheet("background: #000000;")
    label.resize(500, 300)
    picture = QPixmap(400, 300)
    picture.fill(QColor("#3377aa"))
    label.setPixmap(picture)
    label.show()
    app.processEvents()
    quick = graphics._bare(label).toImage().convertToFormat(QImage.Format.Format_RGB32)
    assert quick == label.grab().toImage().convertToFormat(QImage.Format.Format_RGB32) and not graphics._bare(label).hasAlphaChannel()


def test_every_style_covers_the_view_and_arrives():
    old, new = QPixmap(640, 360), QPixmap(640, 360)
    old.fill(QColor("#aa3322"))
    new.fill(QColor("#2233aa"))
    view = QLabel()
    view.resize(640, 360)
    for style in graphics.TRANSITIONS:
        if style in ("none", "map", "morph"):
            continue
        for small in (False, True):
            layer = graphics._TransitionLayer(view, style, old)
            layer.ready(new)
            layer.quality = .6 if small else 1.0
            for t in (0.0, .3, .5, .8, 1.0):
                layer.t = t
                frame = QImage(640, 360, QImage.Format.Format_RGB32)
                frame.fill(QColor("#00ff00"))                   # must never be seen
                layer.render(frame)
                for x in range(5, 640, 35):
                    for y in (5, 180, 354):
                        c = frame.pixelColor(x, y)
                        assert not (c.green() > 200 and c.red() < 60 and c.blue() < 60), (style, small, t, x, y)
            assert abs(frame.pixelColor(320, 180).blue() - 0xaa) < 12, (style, small, frame.pixelColor(320, 180).name())
            layer.deleteLater()


def test_a_slow_computer_draws_the_turning_styles_smaller():
    old, new = QPixmap(1920, 1080), QPixmap(1920, 1080)
    old.fill(QColor("#aa3322"))
    new.fill(QColor("#2233aa"))
    view = QLabel()
    view.resize(1920, 1080)
    layer = graphics._TransitionLayer(view, "cube", old)
    layer.ready(new)
    assert layer.quality == 1.0
    before, graphics.FRAME_MS = graphics.FRAME_MS, .001
    try:
        layer.t = .4
        for _ in range(6):
            layer.grab()
        assert .55 < layer.quality <= .67, layer.quality
    finally:
        graphics.FRAME_MS = before
    wide = QLabel()
    wide.resize(3840, 2160)
    layer = graphics._TransitionLayer(wide, "cube", QPixmap(old))
    layer.ready(new)
    assert layer.quality == .5


def test_pushed_slides_lie_on_whole_pixels():
    picture = QImage(1000, 10, QImage.Format.Format_RGB32)
    old, new = QImage(picture), QImage(picture)
    old.fill(QColor("#ffffff"))
    new.fill(QColor("#000000"))
    for t in (.1234, .5005, .8769):
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        graphics.paint_transition(painter, "push", t, old, new, QRectF(picture.rect()))
        painter.end()
        assert {picture.pixelColor(x, 5).name() for x in range(1000)} == {"#ffffff", "#000000"}


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print(name, "ok", flush=True)
    os._exit(0)
