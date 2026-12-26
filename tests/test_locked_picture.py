"""A locked picture that covers the slide: it keeps its own right-click menu, and turning the slide to 9:16
and back keeps its shape and its place.  Run: python tests/test_locked_picture.py, or pytest."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.slide_size import refit_items, slide_size  # noqa: E402


def picture(x, y, w, h, **more):
    return dict(type="image", x=x, y=y, w=w, h=h, **more)


def test_covering_picture_keeps_its_shape_and_stays_whole():
    wide, tall = slide_size(False), slide_size(True)
    item = picture(0, -49.7, 960, 639.4, locked=True)
    items = [item]
    refit_items(items, wide, tall)
    assert abs(item["w"] / item["h"] - 960 / 639.4) < 1e-6
    assert item["x"] == 0 and item["w"] == tall[0]          # as wide as the slide, nothing cut off its sides
    assert abs(item["y"] + item["h"] / 2 - tall[1] / 2) < 1
    refit_items(items, tall, wide)
    assert [round(item[k], 1) for k in ("x", "y", "w", "h")] == [0, -49.7, 960, 639.4]


def test_picture_not_covering_comes_back():
    wide, tall = slide_size(False), slide_size(True)
    item = picture(74.6, 0, 810.8, 540)
    refit_items([item], wide, tall)
    refit_items([item], tall, wide)
    assert [round(item[k], 1) for k in ("x", "y", "w", "h")] == [74.6, 0, 810.8, 540]


def test_right_click_finds_a_locked_picture():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from app.widgets.canvas import SlideCanvas
    canvas = SlideCanvas()
    canvas.items = [picture(0, 0, canvas.slide_w, canvas.slide_h, locked=True)]
    assert canvas.item_at_point(100, 100) == -1                 # a left click cannot pick it up
    assert canvas.item_at_point(100, 100, locked=True) == 0     # a right click opens its own menu


if __name__ == "__main__":         # without pytest: python tests/test_locked_picture.py
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
