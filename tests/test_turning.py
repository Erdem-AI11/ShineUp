"""Turning every kind of object on a slide, alone and together.
Run: python tests/test_turning.py, or pytest."""
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from app.graphics import line_nodes  # noqa: E402
from app.widgets.canvas import SlideCanvas  # noqa: E402


def canvas(*kinds):
    view = SlideCanvas()
    view.setMinimumSize(1, 1)
    view.setMaximumSize(9999, 9999)
    view.resize(960, 540)
    view.show()
    app.processEvents()
    for kind in kinds:
        view.add_text("Hello", 440, 220, 150, 60, 40) if kind == "text" else view.add_shape(kind)
    return view


def drag(view, start, end):
    for kind, spot, button, held in ((QEvent.Type.MouseButtonPress, start, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton),
                                     (QEvent.Type.MouseMove, end, Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton),
                                     (QEvent.Type.MouseButtonRelease, end, Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)):
        point = QPointF(*spot)
        app.sendEvent(view, QMouseEvent(kind, point, point, button, held, Qt.KeyboardModifier.NoModifier))


def nodes(item):
    return [(p.x(), p.y()) for p in line_nodes(item)]


def lengths(item):
    spots = nodes(item)
    return [math.dist(a, b) for a, b in zip(spots, spots[1:])]


def same(first, second, room=.6):
    return len(first) == len(second) and all(math.dist(a, b) <= room for a, b in zip(first, second))


def test_every_line_has_a_handle_that_turns_it():
    for kind in ("straight", "curve", "elbow"):
        view = canvas(kind)
        view.selected = 0
        item = view.items[0]
        before, long = nodes(item), lengths(item)
        x, y = view.get_resize_handles(item)["rotate"]
        drag(view, (x, y), (x + 90, y + 60))
        assert not same(nodes(view.items[0]), before, 5), kind
        assert all(abs(a - b) < 1 for a, b in zip(lengths(view.items[0]), long)), kind


def test_a_turn_from_the_menu_can_be_undone():
    for kind in ("rectangle", "text", "straight", "curve"):
        view = canvas(kind)
        view.set_selection([0])
        before = (view.items[0].get("rotation", 0), nodes(view.items[0]) if view.items[0]["type"] == "line" else [])
        view.turn_by(90)
        if before[1]:
            assert not same(nodes(view.items[0]), before[1], 5), kind
        else:
            assert view.items[0]["rotation"] == 90, kind
        view.undo()
        assert view.items[0].get("rotation", 0) == before[0], kind
        if before[1]:
            assert same(nodes(view.items[0]), before[1]), kind


def test_four_quarter_turns_bring_a_group_back():
    view = canvas("rectangle", "text", "straight")
    view.set_selection([0, 1, 2])
    places = [(i["x"], i["y"]) for i in view.items[:2]]
    line = nodes(view.items[2])
    for _ in range(4):
        view.turn_by(90)
    assert same([(i["x"], i["y"]) for i in view.items[:2]], places, 2)
    assert same(nodes(view.items[2]), line, 2)
    assert all(not i.get("rotation") for i in view.items[:2])


def test_a_group_turns_by_its_own_handle():
    view = canvas("rectangle", "text")
    view.set_selection([0, 1])
    x, y = view.group_turn_handle().toTuple()
    drag(view, (x, y), (x + 120, y + 90))
    turned = [i.get("rotation", 0) for i in view.items]
    assert turned[0] and turned[0] == turned[1]


def test_two_fingers_turn_shapes_and_lines_alike():
    for kind in ("rectangle", "straight", "curve"):
        view = canvas(kind)
        view.set_selection([0])
        item = view.items[0]
        middle = QPointF(item["x"] + item["w"] / 2, item["y"] + item["h"] / 2)
        before = nodes(item) if item["type"] == "line" else []
        view.begin_pinch(middle - QPointF(60, 0), middle + QPointF(60, 0), [0])
        for angle in range(0, 61, 5):
            arm = QPointF(60 * math.cos(math.radians(angle)), 60 * math.sin(math.radians(angle)))
            view.update_pinch(middle - arm, middle + arm)
        view.end_pinch()
        if before:
            assert not same(nodes(view.items[0]), before, 5), kind
        else:
            assert 40 < view.items[0]["rotation"] < 70, kind


def test_a_locked_object_stays_as_it_is():
    view = canvas("rectangle")
    view.items[0]["locked"] = True
    view.set_selection([0])
    view.turn_by(90)
    assert not view.items[0].get("rotation")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
