"""The slide's eraser among many drawings: nothing is skipped, and only what changed is painted.
Run: python tests/test_eraser.py, or pytest."""
import math
import os
import random
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, QPointF, QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QMouseEvent, QRegion  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])

from app import board  # noqa: E402
from app.graphics import vector_path  # noqa: E402
from app.widgets.canvas import SlideCanvas  # noqa: E402


def line(points, **more):
    made = board.stroke(points, 0, False, 4, "white")
    return {**made, "color": QColor(made["color"]), **more}


def scribbles(count, seed=1):
    chance, made = random.Random(seed), []
    for _ in range(count):
        x, y, a, points = chance.uniform(60, 900), chance.uniform(60, 480), chance.uniform(0, 6), []
        for _ in range(100):
            a += chance.uniform(-.5, .5)
            x, y = max(20, min(940, x + 4 * math.cos(a))), max(20, min(520, y + 4 * math.sin(a)))
            points.append((x, y))
        made.append(line(points, tool=chance.choice(("pen", "highlighter")), rotation=chance.choice((0, 0, 0, 30))))
    return made


def slide(items, mode, size=20):
    canvas = SlideCanvas()
    canvas.resize(960, 540)
    canvas.items = items
    canvas.show()
    app.processEvents()
    canvas.draw_tool = "eraser"
    canvas.pen_settings["eraser"].update(mode=mode, thickness=size)
    return canvas


def swipe(canvas, *places):
    def send(kind, at):
        button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
        QApplication.sendEvent(canvas, QMouseEvent(kind, QPointF(*at), canvas.mapToGlobal(QPointF(*at)), button,
                                                   Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    send(QEvent.Type.MouseButtonPress, places[0])
    for at in places[1:]:
        send(QEvent.Type.MouseMove, at)
    send(QEvent.Type.MouseButtonRelease, places[-1])


def test_a_fast_hand_skips_no_line():
    canvas = slide([line([(100 + 40 * n, 100), (100 + 40 * n, 400)]) for n in range(15)], "stroke")
    canvas.items[4]["locked"] = True
    swipe(canvas, (50, 250), (800, 250))                    # one single move across all of them
    assert len(canvas.items) == 1 and canvas.items[0]["locked"]
    canvas.undo()
    assert len(canvas.items) == 15                          # one swipe, one step back


def test_lines_on_top_of_each_other_all_go():
    canvas = slide([line([(100, 100), (300, 100)]) for _ in range(6)], "stroke")
    swipe(canvas, (200, 100))
    assert not canvas.items


def test_the_rubber_cuts_and_leaves_the_far_points_alone():
    canvas = slide([line([(100 + 8 * n, 200 + 5 * (n % 2)) for n in range(80)])], "rub")
    for _ in range(12):
        swipe(canvas, (400, 150), (400, 250))
    kept = canvas.items[0]
    assert len(kept["parts"]) == 2 and sum(map(len, kept["parts"])) < 110       # it does not grow with each rub


def test_what_is_painted_is_what_a_fresh_slide_shows():
    for mode in ("stroke", "rub"):
        canvas = slide(scribbles(70), mode)
        picture = canvas.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
        parts = []
        update = QWidget.update
        canvas.update = lambda *area: (parts.append(QRect(*area) if area else canvas.rect()), update(canvas, *area))
        chance = random.Random(4)
        for _ in range(6):
            swipe(canvas, *[(chance.uniform(100, 860), chance.uniform(80, 460)) for _ in range(5)])
        canvas.move_eraser_ring(None)
        assert parts
        for area in parts[-400:]:
            area = area.intersected(canvas.rect())
            if not area.isEmpty():
                canvas.render(picture, area.topLeft(), QRegion(area))
        fresh = canvas.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
        wrong = [(x, y) for x in range(0, 960, 2) for y in range(0, 540, 2)
                 if abs((picture.pixel(x, y) & 255) - (fresh.pixel(x, y) & 255)) > 40]
        assert not wrong, (mode, len(wrong), wrong[:5])
        del canvas.update


def test_a_kept_line_shape_follows_its_points():
    one = line([(10, 10), (50, 60), (90, 10)])
    first = vector_path(one).boundingRect()
    one["x"] += 100
    assert abs(vector_path(one).boundingRect().x() - first.x() - 100) < 1e-6
    one["points"] = [(0, 0), (1, 0)]
    assert vector_path(one).boundingRect().height() < 1e-6


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
