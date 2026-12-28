"""The ready-made shapes: each has a drawing, a name, a place in the menu, and goes to PowerPoint and back.
Run: python tests/test_shapes.py, or pytest."""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

import shine_export  # noqa: E402
import shine_import  # noqa: E402
from app import core  # noqa: E402
from app.graphics import vector_path  # noqa: E402
from app.shape_forms import FORMS, box_from_powerpoint, outline, powerpoint_frame  # noqa: E402
from app.widgets.canvas import SlideCanvas  # noqa: E402


def shape(kind, **more):
    return {"type": "shape", "shape": kind, "x": 100, "y": 80, "w": 160, "h": 160, "font": 24, "color": QColor("#EA3D14"), "opacity": 100, **more}


def test_all_shapes_each_once_in_the_menu_and_named():
    listed = [kind for _title, kinds in core.SHAPE_GROUPS for kind in kinds]
    assert len(listed) == 150 and sorted(listed) == sorted(core.SHAPES)
    assert set(FORMS) < set(core.SHAPES)
    for words in [title for title, _kinds in core.SHAPE_GROUPS] + [kind.title() for kind in listed]:
        assert words in core.LANGUAGE_TABLE, words


def test_drawings_fill_their_box_whatever_its_form():
    for kind in FORMS:
        for w, h in ((160, 160), (300, 40), (40, 300), (12, 12), (900, 500)):
            box = outline(kind, w, h).boundingRect()
            near = max(1, .011 * h)          # PowerPoint's own wave stops just short of its frame
            assert abs(box.x()) < 1 and abs(box.y()) < near and abs(box.width() - w) < 1 and abs(box.height() - h) < near, (kind, w, h, box)


def test_pulling_a_shape_stays_quick():
    for kind in FORMS:
        outline(kind, 200, 150)
        start = time.perf_counter()
        for step in range(20):
            outline(kind, 201 + step, 150 + step)
        assert (time.perf_counter() - start) / 20 < .02, (kind, (time.perf_counter() - start) / 20)


def test_added_shapes_have_a_fitting_size():
    canvas = SlideCanvas()
    for kind in core.SHAPES:
        canvas.add_shape(kind)
        item = canvas.items[-1]
        assert 20 <= item["w"] <= 260 and 20 <= item["h"] <= 130, (kind, item["w"], item["h"])


def test_powerpoint_and_back():
    items = [shape(kind, x=40 + 15 * n, w=160 if kind == "multiply" else 170, h=160 if kind == "multiply" else 120) for n, kind in enumerate(core.SHAPES)]
    items += [shape("thought bubble", rotation=30), shape("arch", rotation=20), shape("round speech bubble", flip_v=True), shape("multiply", w=300, h=90), shape("gear", flip_h=True, outline_width=4, outline_color="#112233")]
    with tempfile.TemporaryDirectory() as room:
        file = Path(room) / "shapes.pptx"
        pictures = shine_export.write_presentation(file, [{"items": items, "background": "#FFFFFF"}],
                                                   lambda *_: (None, 0, 0, 0, 0), lambda item: (24, QColor("black")))
        assert not pictures
        pages = shine_import.read_presentation(str(file))
        pages = pages[0] if isinstance(pages, tuple) else pages
    alike = {"square": "rectangle", "circle": "ellipse"}
    for one, other in zip(items, pages[0]["items"], strict=True):
        assert other["shape"] == alike.get(one["shape"], one["shape"]), (one["shape"], other.get("shape"))
        assert all(abs(one[key] - other[key]) <= 1.6 for key in ("x", "y", "w", "h")), (one["shape"], [(one[k], other[k]) for k in "xywh"])
        assert QColor(one["color"]).name() == QColor(other["color"]).name()


def test_the_frame_goes_there_and_back():
    for kind in FORMS:
        assert all(abs(a - b) < 1e-6 for a, b in zip(box_from_powerpoint(kind, *powerpoint_frame(kind, 10, 20, 300, 200)), (10, 20, 300, 200)))


def test_words_and_turns_work_on_them():
    for kind in FORMS:
        assert not vector_path(shape(kind, rotation=40, flip_h=True)).isEmpty()


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
