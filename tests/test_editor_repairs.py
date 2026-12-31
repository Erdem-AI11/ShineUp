"""Six repairs of 2026-12-25: tool pictures, free resizing with Shift, sizes on arrival, the lights, a picture on
an upright slide, and the notification window.  Run: python tests/test_editor_repairs.py, or pytest."""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")         # names have their real width
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import apart  # noqa: E402,F401

from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QMouseEvent, QPixmap  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from app.widgets.canvas import SlideCanvas  # noqa: E402

FOLDER = Path(tempfile.mkdtemp())


def canvas_with(item):
    view = SlideCanvas()
    view.resize(960, 540)
    view.items = [{"font": 36, "opacity": 100, "color": QColor("#888888"), **item}]
    view.set_selection([0])
    view.snap_distance = 0
    return view


def photo(**box):
    path = FOLDER / "photo.png"
    if not path.exists():
        picture = QPixmap(400, 200)
        picture.fill(QColor("#336699"))
        picture.save(str(path))
    return {"type": "image", "path": str(path), "x": 300, "y": 200, "w": 200, "h": 100, **box}


def pull(view, start, end, keys=Qt.KeyboardModifier.NoModifier):
    left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
    for kind, at, button, held in ((QEvent.Type.MouseButtonPress, start, left, left), (QEvent.Type.MouseMove, end, none, left),
                                   (QEvent.Type.MouseButtonRelease, end, left, none)):
        event = QMouseEvent(kind, QPointF(*at), QPointF(*at), button, held, keys)
        {QEvent.Type.MouseButtonPress: view.mousePressEvent, QEvent.Type.MouseMove: view.mouseMoveEvent,
         QEvent.Type.MouseButtonRelease: view.mouseReleaseEvent}[kind](event)
    return view.items[0]


SHIFT = Qt.KeyboardModifier.ShiftModifier


def test_a_picture_keeps_its_proportions():
    for start, end in (((500, 300), (560, 390)), ((500, 250), (600, 250)), ((400, 300), (400, 380))):
        item = pull(canvas_with(photo()), start, end)
        assert item["w"] > 205 and abs(item["w"] / item["h"] - 2) < .02, item


def test_shift_frees_width_and_height():
    item = pull(canvas_with(photo()), (500, 300), (560, 390), SHIFT)
    assert (round(item["w"]), round(item["h"]), item["x"], item["y"]) == (260, 190, 300, 200)
    item = pull(canvas_with(photo()), (300, 200), (260, 180), SHIFT)
    assert [round(item[k]) for k in ("x", "y", "w", "h")] == [260, 180, 240, 120]
    item = pull(canvas_with(photo()), (500, 250), (600, 250), SHIFT)
    assert (round(item["w"]), round(item["h"])) == (300, 100)
    item = pull(canvas_with(photo()), (400, 300), (400, 380), SHIFT)
    assert (round(item["w"]), round(item["h"])) == (200, 180)


def test_shift_never_turns_a_picture_inside_out():
    item = pull(canvas_with(photo()), (500, 300), (100, 50), SHIFT)
    assert item["w"] == item["h"] == 12 and (item["x"], item["y"]) == (300, 200)


def test_shift_makes_a_rectangle_of_a_square():
    item = pull(canvas_with({"type": "shape", "shape": "square", "x": 300, "y": 200, "w": 100, "h": 100, "thickness": 4,
                             "dash": "Solid"}), (400, 300), (460, 320), SHIFT)
    assert item["shape"] == "rectangle" and (round(item["w"]), round(item["h"])) == (160, 120)


def test_new_objects_arrive_small_and_on_the_slide():
    for wide, tall in ((960, 540), (540, 960)):
        view = SlideCanvas()
        view.slide_w, view.slide_h = wide, tall
        for kind in ("rectangle", "circle", "arrow line"):
            view.add_shape(kind)
        path = FOLDER / "large.png"
        QPixmap(2000, 1200).save(str(path)) if not path.exists() else None
        assert view.add_image(str(path))
        for item in view.items:
            assert item["w"] <= 360 and item["h"] <= 250, item
            assert abs(item["x"] + item["w"] / 2 - wide / 2) <= 1 and abs(item["y"] + item["h"] / 2 - tall / 2) <= 1, item


def test_a_filling_picture_stays_whole_on_an_upright_slide():
    from app.slide_size import refit_items, slide_size
    flat, upright = slide_size(False), slide_size(True)
    for more in ({}, {"locked": True}):
        item = photo(x=0, y=0, w=960, h=540, **more)
        refit_items([item], flat, upright)
        assert [item[k] for k in ("x", "y", "w", "h")] == [0, 328.125, 540, 303.75]
        refit_items([item], upright, flat)
        assert [item[k] for k in ("x", "y", "w", "h")] == [0, 0, 960, 540]
    ground = {"type": "shape", "x": 0, "y": 0, "w": 960, "h": 540}
    refit_items([ground], flat, upright)
    assert (ground["w"], ground["h"]) == upright


def test_every_tool_button_knows_its_own_picture():
    """The pens once wore the pictures of the lines: buttons and names were matched by counting."""
    source = (Path(__file__).resolve().parents[1] / "app/window/editor_page.py").read_text(encoding="utf-8")
    assert "self.dock_tools.append((tool,kind))" in source and "zip(self.dock_tools" not in source


def test_taking_one_notification_away_keeps_the_rest():
    import app.widgets.notifications as notes
    from PySide6.QtWidgets import QWidget
    keeper = notes.store()
    keeper.save = lambda: None
    keeper.items = [{"id": str(n), "title": f"Note {n}", "time": 0, "read": True} for n in range(5)]
    window = QWidget()
    window.resize(800, 700)
    window.notifications = None
    bell = QWidget(window)
    bell.setGeometry(100, 650, 40, 40)
    panel = notes.NotificationPanel(window, bell)
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.show()
    panel.slide_in()
    QTest.qWait(260)
    assert panel.isVisible()                          # open within a quarter of a second
    rows = {row.item["id"]: row for row in panel.list.findChildren(notes.NotificationRow)}
    panel.let_go("1")
    QTest.qWait(60)
    panel.let_go("3")                                 # a second one while the first is still closing up
    QTest.qWait(400)
    assert [item["id"] for item in keeper.items] == ["0", "2", "4"]
    assert panel.rows.indexOf(rows["2"]) >= 0         # the same rows, not a list made anew
    panel.let_go("0")
    keeper.changed.emit()                             # something else arrives in the middle of it
    assert [item["id"] for item in keeper.items] == ["2", "4"]
    window.close()


def test_an_editor_is_not_tied_in_a_ring_with_its_spelling():
    """The highlighter was the document's child and its owner at once: with Qt 6.12.1 "All text" never came back."""
    from PySide6.QtWidgets import QTextEdit
    from app.spelling import attach
    root = Path(__file__).resolve().parents[1]
    assert "setParent" not in (root / "app" / "spelling.py").read_text(encoding="utf-8")
    assert "PySide6==" in (root / "requirements.txt").read_text(encoding="utf-8")      # what is tested is what is shipped
    editor = QTextEdit()
    marks = attach(editor)
    editor.setPlainText("One line\nand another")
    assert marks.document() is editor.document() and attach(editor) is marks
    editor.document().documentLayout().documentSize()
    editor.deleteLater()
    app.processEvents()


def test_a_remote_key_passes_a_dialog_that_keeps_a_window():
    from types import SimpleNamespace
    from PySide6.QtWidgets import QDialog, QWidget
    import app.remote as remote
    show, keep = QWidget(), remote.QApplication
    show.remote_action = lambda _action: None
    dialog = QDialog(show)
    dialog.window = show                                        # hides Qt's own window()
    remote.QApplication = SimpleNamespace(instance=lambda: SimpleNamespace(
        activeModalWidget=lambda: dialog, activePopupWidget=lambda: None, activeWindow=lambda: dialog))
    try:
        assert remote.RemoteFilter().show_target() is show
    finally:
        remote.QApplication = keep


def test_the_animation_drawer_is_not_cut_at_its_edge():
    import app.core as core
    core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE = FOLDER / "p", FOLDER, FOLDER / "s.json"
    core.PROJECTS_DIR.mkdir(exist_ok=True)
    from PySide6.QtWidgets import QScrollArea
    import app.widgets.name_dialog as name_dialog
    import app.widgets.notifications as notifications
    notifications.store().save = lambda: None
    from app.window.main_window import StageOne
    keep, name_dialog.ask_presentation_name = name_dialog.ask_presentation_name, lambda *_: "Drawer"
    window = StageOne(None)
    window.recovery_dir = FOLDER
    window.resize(1420, 860)
    window.show()
    QTest.qWait(300)
    window.start_blank_slide()
    QTest.qWait(200)
    name_dialog.ask_presentation_name = keep
    canvas = window.slide_canvas
    for _ in range(2):
        canvas.add_shape("rectangle")
        canvas.items[-1].update(entry_effect="fade", entry_start="click")
    canvas.set_selection([0])
    window.settings["look_sections"] = {f"anims.{kind}.more": True for kind in ("entr", "emph", "exit", "path")}
    window.choose_shape_animation()
    assert window.anim_pane_hint.wordWrap()
    for language in ("tr", "nl", "ru"):
        core.set_ui_language(language)
        window._arrange_chips()
        for kind in window.anim_tabs:
            window.set_anim_kind(kind)
            QTest.qWait(40)
            view = next(one for one in window.entrance_drawer.findChildren(QScrollArea) if one.widget().isAncestorOf(window.anim_pages))
            assert window.anim_pages.width() >= view.viewport().width() - 6, (language, kind)
            assert view.widget().width() <= view.viewport().width(), (language, kind, view.widget().width(), view.viewport().width())
    core.set_ui_language("en")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
    sys.stdout.flush()
    os._exit(0)
