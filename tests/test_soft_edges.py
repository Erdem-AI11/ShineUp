"""Soft edges: every shape stays itself, full in the middle and clear at its outline.
Run: python tests/test_soft_edges.py, or pytest."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from app.core import SHAPES  # noqa: E402
from app.graphics import _soft_mask, soft_depth, soft_outline, vector_path  # noqa: E402
from app.widgets.canvas import SlideCanvas  # noqa: E402


def shape(kind, **more):
    return {"type": "shape", "shape": kind, "x": 100, "y": 100, "w": 300, "h": 240, "color": QColor("#000000"), "opacity": 100,
            "text": "", "font": 24, **more}


def drawn(item):
    canvas = SlideCanvas()
    canvas.items, canvas.background = [item], QColor("white")
    image = QImage(500, 440, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    canvas.draw_scene(painter, False, still=True)
    painter.end()
    return image


def test_every_shape_is_full_inside_and_clear_at_its_outline():
    for kind in SHAPES:
        path = vector_path(shape(kind))
        for amount in (10, 40, 100):
            mask, area = _soft_mask(path, soft_depth(path) * amount / 100, 1.0, ("test", kind, amount))
            cover = [mask.pixelColor(x, y).alpha() for y in range(0, mask.height(), 3) for x in range(0, mask.width(), 3)]
            assert max(cover) >= 215, (kind, amount, max(cover))
            for n in range(0, 100, 4):
                at = path.pointAtPercent(n / 100) - area.topLeft()
                edge = mask.pixelColor(min(mask.width() - 1, round(at.x())), min(mask.height() - 1, round(at.y()))).alpha()
                assert amount == 10 or edge <= 72, (kind, amount, n, edge)


def test_the_depth_is_that_of_the_thickest_part():
    assert abs(soft_depth(vector_path(shape("rectangle"))) - 120) < 5
    assert soft_depth(vector_path(shape("ring"))) < 60 and soft_depth(vector_path(shape("sparkle"))) < 60


def test_no_spikes_run_into_the_corners():
    path = vector_path(shape("rectangle"))
    mask, area = _soft_mask(path, soft_depth(path) * .6, 1.0, ("test", "corner"))
    side = mask.pixelColor(round(mask.width() / 2), 32).alpha()
    assert mask.pixelColor(32, 32).alpha() < side


def test_words_stay_and_no_ring_is_left():
    faded = drawn(shape("rectangle", soft_edge=100, text="Wide words", font=60, color=QColor("white"),
                        text_color="#000000", outline_width=10, outline_color="#000000"))
    assert min(faded.pixelColor(x, 102).lightness() for x in range(100, 400)) > 250


def test_effects_that_add_lines_or_copies_keep_them():
    for kind in ("hollow", "splice", "split", "echo", "neon"):
        image = drawn(shape("star", soft_edge=40, effect={"kind": kind}))
        dark = sum(image.pixelColor(x, y).lightness() < 150 for x in range(0, 500, 4) for y in range(0, 440, 4))
        assert dark > 20, (kind, dark)
    assert soft_outline(shape("star", effect={"kind": "neon"})) is None
    assert soft_outline(shape("star")).contains(QPointF(250, 220))


def test_powerpoint_reads_back_the_same_amount():
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE

    import shine_export
    import shine_import
    slide = Presentation().slides.add_slide(Presentation().slide_layouts[6])
    made = slide.shapes.add_shape(MSO_SHAPE.STAR_5_POINT, 0, 0, 100, 100)
    shine_export._soft_edge(made._element, shape("star", soft_edge=40))
    back = shape("star")
    shine_import.read_soft_edge(made._element, back, 1 / shine_export._emu(1))
    assert abs(back["soft_edge"] - 40) <= 1


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
