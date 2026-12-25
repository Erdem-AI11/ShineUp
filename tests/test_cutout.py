"""Taking the background out of a picture: the mask, the edges, the item on the slide and the window.
The model itself is not run. Run: python tests/test_cutout.py, or pytest."""
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])

from app import cutout  # noqa: E402
from app.widgets import cutout_window  # noqa: E402
from app.widgets.cutout_window import CutoutWindow  # noqa: E402


def sample():
    """A red disc on green, and its mask."""
    image, mask = QImage(200, 160, QImage.Format.Format_RGB32), QImage(200, 160, QImage.Format.Format_Grayscale8)
    for one, ground, ink in ((image, "#00ff00", "#ff0000"), (mask, "black", "white")):
        one.fill(QColor(ground))
        p = QPainter(one)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ink))
        p.drawEllipse(QPointF(100, 80), 50, 50)
        p.end()
    return image, mask


def test_a_half_seen_inside_becomes_whole_and_true_holes_stay():
    seen = np.zeros((1024, 1024), np.float32)
    seen[200:800, 200:800] = 1
    seen[300:400, 300:400] = .2                 # the model is not sure
    seen[500:600, 500:600] = 0                  # a hole
    seen[200:800, 780:800] = .5                 # the edge
    whole = cutout.solid(seen)
    assert whole[350, 350] == 1 and whole[550, 550] == 0 and whole[100, 100] == 0 and 0 < whole[500, 795] < 1


def test_the_old_background_does_not_shine_through_the_edge():
    image, mask = sample()
    result = cutout.cut(image, mask)
    assert result.pixelColor(100, 80) == QColor("#ff0000") and result.pixelColor(5, 5).alpha() == 0
    edge = [result.pixelColor(x, y) for x in range(200) for y in range(160) if 40 < result.pixelColor(x, y).alpha() < 215]
    assert edge and max(one.green() for one in edge) < 130
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    image.setPixelColor(100, 80, QColor(0, 0, 0, 0))
    assert cutout.cut(image, mask).pixelColor(100, 80).alpha() == 0     # clear before, clear after


def test_the_item_keeps_what_it_was():
    image, mask = sample()
    with tempfile.TemporaryDirectory() as folder:
        path = str(Path(folder) / "disc.png")
        image.save(path)
        item = {"type": "image", "path": path, "x": 3, "crop": [.1, 0, 0, 0], "image_colors": {"#ff0000": "#0000ff"}}
        before, cache = dict(item), {}
        cutout.put(item, cutout.cut(cutout.original(item), mask), cache)
        assert item["path"] in cache and item["uncut"]["path"] == path and item["crop"] == [.1, 0, 0, 0] and item["x"] == 3
        assert json.loads(json.dumps(item)) == item
        assert cutout.original(item).pixelColor(5, 5) == QColor("#00ff00")
        cutout.put(item, cutout.cut(cutout.original(item), mask))       # once more: still the first picture behind it
        assert item["uncut"]["path"] == path and "uncut" not in item["uncut"]
        cutout.back(item)
        assert item == before


def test_swapped_pictures_take_their_pixels_with_them():
    from app.window.editor_deck import EditorDeckMixin
    a = {"type": "image", "path": "cutout-1", "poster": "AA", "uncut": {"path": "a.png"}}
    b = {"type": "image", "path": "b.png"}
    canvas = SimpleNamespace(selection_group=[0, 1], items=[a, b], push_history=lambda: None, update=lambda: None)
    EditorDeckMixin.swap_images(SimpleNamespace(slide_canvas=canvas))
    assert (a["path"], b["path"]) == ("b.png", "cutout-1") and "poster" not in a and "uncut" not in a
    assert b["poster"] == "AA" and b["uncut"] == {"path": "a.png"}


def mouse(view, kind, at, button=Qt.MouseButton.LeftButton):
    QApplication.sendEvent(view, QMouseEvent(kind, at, view.mapToGlobal(at), button, button, Qt.KeyboardModifier.NoModifier))


def window(item, lacking=()):
    host = QWidget()
    host.resize(1200, 800)
    kept, cutout.missing = cutout.missing, lambda: list(lacking)
    started, start = [], cutout.Finder.start
    cutout.Finder.start = lambda self, image: started.append(image)
    try:
        dialog = CutoutWindow(host, item)
    finally:
        cutout.missing, cutout.Finder.start = kept, start
    dialog.host, dialog.started = host, started
    dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    dialog.show()
    app.processEvents()
    return dialog


def test_the_window_erases_brings_back_and_undoes():
    image, mask = sample()
    with tempfile.TemporaryDirectory() as folder:
        path = str(Path(folder) / "disc.png")
        image.save(path)
        dialog = window({"type": "image", "path": path})
        view = dialog.view
        assert dialog.started and not dialog.main.isEnabled()
        mouse(view, QEvent.Type.MouseButtonPress, view.place().center())        # not before the mask is there
        assert view.mask is None
        dialog.found(mask)
        assert dialog.main.isEnabled() and dialog.undo.isHidden() and dialog.note.isHidden()

        def stroke(at):
            for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease):
                mouse(view, kind, at)
        stroke(view.place().center())
        assert view.result.pixelColor(100, 80).alpha() == 0 and not dialog.undo.isHidden()
        dialog.undo.click()
        assert view.result.pixelColor(100, 80).alpha() == 255 and dialog.undo.isHidden()
        dialog.group.buttons()[1].click()
        stroke(view.place().topLeft() + QPointF(8, 8))
        assert view.result.pixelColor(3, 3) == QColor("#00ff00")
        dialog.main.click()
        assert dialog.result() and dialog.image.size() == image.size()
        assert dialog.image.pixelColor(3, 3).alpha() == 255 and dialog.image.pixelColor(195, 80).alpha() == 0


def test_a_cut_out_picture_is_taken_up_where_it_was_left():
    image, mask = sample()
    item = {"type": "image", "path": "x", "poster": __import__("base64").b64encode(cutout.png(image)).decode()}
    cutout.put(item, cutout.cut(image, mask))
    dialog = window(item, lacking=["cut"])
    assert not dialog.started and dialog.main.isEnabled() and not dialog.whole.isHidden()
    assert dialog.view.result.pixelColor(5, 5).alpha() == 0 and dialog.view.result.pixelColor(100, 80).alpha() == 255
    dialog.whole.click()
    assert dialog.result() and dialog.image is None


def test_without_its_files_it_says_what_it_needs_and_a_failure_leaves_the_brush():
    image, _mask = sample()
    item = {"type": "image", "path": "x", "poster": __import__("base64").b64encode(cutout.png(image)).decode()}
    dialog = window(item, lacking=["hear", "cut"])
    assert "61 MB" in dialog.note.text() and not dialog.started and dialog.tools.isHidden() and dialog.main.isEnabled()
    dialog = window(item)
    dialog.found(None)
    assert dialog.note.text() and dialog.main.isEnabled() and dialog.view.result.pixelColor(5, 5).alpha() == 255


def test_every_language_has_the_words():
    from app.core import APP_DIR
    keys = {line.split("\t")[0] for line in (APP_DIR / "assets" / "ui_languages.tsv").read_text(encoding="utf-8-sig").splitlines()}
    assert {"Remove background", "Restore background", "Erase", "Bring back", "Brush size", "Apply",
            *cutout_window.PROBLEMS.values()} <= keys


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
